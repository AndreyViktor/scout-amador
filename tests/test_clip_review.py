"""Labelling attack clips in the browser: what is served, what is saved, and what is refused."""

import json
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pytest

from scout_amador.core.errors import ScoutError
from scout_amador.pipeline.clip_review import open_clips
from scout_amador.pipeline.register import register
from scout_amador.review import corrections
from scout_amador.review.clip_review.server import make_server
from scout_amador.review.local_server import byte_range

LIST = "file,start_s,end_s,goals,attacks\na.mp4,1.0,9.5,left,1\nb.mp4,20.0,28.0,right,1\n"
DRAFT = 'file,start_s,end_s,label,sure,note\na.mp4,1.0,9.5,shot,no,"Low, wide"\nb.mp4,21.0,28.0,goal,yes,\n'


@pytest.fixture
def game(video, tmp_path):
    ws = register(tmp_path / "data", "dot", video, "clip")
    ws.attacks_dir.mkdir()
    (ws.attacks_dir / "attacks.csv").write_text(LIST)
    (ws.attacks_dir / "a.mp4").write_bytes(b"0123456789")
    return ws


@pytest.fixture
def call(game):
    game.clip_draft_path.write_text(DRAFT)
    server = make_server(open_clips(game), 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def ask(path, data=None, **headers):
        body = None if data is None else json.dumps(data).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(base + path, body, headers)) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    yield ask
    server.shutdown()
    server.server_close()


def test_the_page_gets_the_clips_and_the_drafts_that_still_fit(call):
    assert b"Review the clips" in call("/")[1]
    a, b = json.loads(call("/api/data")[1])["clips"]
    assert (a["draft"], a["sure"], a["note"], a["label"]) == ("shot", False, "Low, wide", None)
    assert b["draft"] is None  # drafted for other times


def test_a_label_is_saved_at_once_and_survives_a_restart(game, call):
    assert call("/api/label", {"file": "b.mp4", "label": "out"})[0] == 200
    assert call("/api/label", {"file": "a.mp4", "label": "shot"})[0] == 200
    assert call("/api/label", {"file": "a.mp4", "label": "goal"})[0] == 200
    assert game.clip_labels_path.read_text().splitlines() == [
        "file,start_s,end_s,label,draft",
        "a.mp4,1.0,9.5,goal,shot",
        "b.mp4,20.0,28.0,out,",
    ]
    assert [c["label"] for c in open_clips(game).clips] == ["goal", "out"]


def test_a_clip_cut_again_needs_a_new_label_and_the_old_one_is_kept(game, call):
    call("/api/label", {"file": "a.mp4", "label": "goal"})
    (game.attacks_dir / "attacks.csv").write_text(LIST.replace("9.5", "12.0"))
    session = open_clips(game)
    assert session.clips[0]["label"] is None
    session.update({"file": "a.mp4", "label": "shot"})
    assert "a.mp4,1.0,9.5,goal,shot" in game.clip_labels_path.read_text()


def test_drafts_and_labels_follow_a_clip_whose_number_changes(game, call):
    call("/api/label", {"file": "b.mp4", "label": "out"})
    (game.attacks_dir / "attacks.csv").write_text(LIST.replace("a.mp4", "c.mp4").replace("b.mp4", "d.mp4"))
    session = open_clips(game)
    assert [(c["file"], c["draft"], c["label"]) for c in session.clips] == [
        ("c.mp4", "shot", None),
        ("d.mp4", None, "out"),
    ]
    session.update({"file": "c.mp4", "label": "goal"})
    assert game.clip_labels_path.read_text().splitlines()[1:] == [
        "c.mp4,1.0,9.5,goal,shot",
        "d.mp4,20.0,28.0,out,",
    ]


def test_every_change_is_logged_once(game, call):
    for label in ("shot", "shot", "goal"):
        assert call("/api/label", {"file": "a.mp4", "label": label})[0] == 200
    clip = {"kind": "clip_label", "file": "a.mp4", "start_s": 1.0, "end_s": 9.5}
    log = [{k: v for k, v in line.items() if k != "at"} for line in corrections.read(game.corrections_path)]
    assert log == [clip | {"before": None, "after": "shot"}, clip | {"before": "shot", "after": "goal"}]


def test_labels_saved_at_the_same_moment_are_all_kept(game):
    names = [f"{n:02}.mp4" for n in range(30)]
    rows = [f"{name},{n * 10}.0,{n * 10 + 8}.0,left,1" for n, name in enumerate(names)]
    (game.attacks_dir / "attacks.csv").write_text("\n".join([LIST.splitlines()[0], *rows]))
    session, together = open_clips(game), threading.Barrier(len(names))

    def label(name):
        together.wait()
        session.update({"file": name, "label": "goal"})

    with ThreadPoolExecutor(len(names)) as pool:
        list(pool.map(label, names))
    assert [c["label"] for c in open_clips(game).clips] == ["goal"] * len(names)
    assert sorted(c["file"] for c in corrections.read(game.corrections_path)) == names


@pytest.mark.parametrize("bad", [[], {}, {"file": "c.mp4", "label": "goal"}, {"file": "a.mp4", "label": "x"}])
def test_bad_labels_are_refused(game, call, bad):
    assert call("/api/label", bad)[0] == 400
    assert not game.clip_labels_path.exists()
    assert not game.corrections_path.exists()


def test_other_websites_and_other_files_are_refused(game, call):
    assert call("/api/label", {"file": "a.mp4", "label": "goal"}, Origin="http://evil.example")[0] == 403
    assert call("/clips/a.mp4", Origin="http://evil.example")[0] == 403
    for path in (
        "/clips/attacks.csv",
        "/clips/../game.json",
        "/clips/%2e%2e/game.json",
        "/clips/b.mp4",
        "/x",
    ):
        assert call(path)[0] == 404


def test_no_reply_can_be_embedded_by_another_website(call):
    clip = "/clips/a.mp4"
    replies = [call("/"), call("/api/data"), call(clip), call("/x")]
    replies += [call(clip, Range="bytes=2-4"), call(clip, Range="bytes=10-")]
    assert [status for status, _, _ in replies] == [200, 200, 200, 404, 206, 416]
    assert {headers["Cross-Origin-Resource-Policy"] for _, _, headers in replies} == {"same-origin"}


def test_clips_are_served_whole_or_in_parts(call):
    assert call("/clips/a.mp4")[:2] == (200, b"0123456789")
    status, body, headers = call("/clips/a.mp4", Range="bytes=2-4")
    assert (status, body, headers["Content-Range"]) == (206, b"234", "bytes 2-4/10")
    assert call("/clips/a.mp4", Range="bytes=10-")[0] == 416


def test_byte_ranges():
    assert [byte_range(h, 10) for h in (None, "bytes=-", "items=1-2")] == [None] * 3
    assert [byte_range(h, 10) for h in ("bytes=0-", "bytes=3-99", "bytes=-4")] == [(0, 9), (3, 9), (6, 9)]


def test_problems_are_said_before_the_page_opens(game):
    game.clip_draft_path.write_text(DRAFT.replace("shot", "corner"))
    with pytest.raises(ScoutError, match="corner"):
        open_clips(game)
    for bad in ("0:21", ""):
        game.clip_draft_path.write_text(DRAFT.replace("21.0", bad))
        with pytest.raises(ScoutError, match=r"clip-draft\.csv, line 3: start_s and end_s must be seconds"):
            open_clips(game)
    game.clip_draft_path.write_text("file,label\n")
    with pytest.raises(ScoutError, match="columns"):
        open_clips(game)
    (game.attacks_dir / "attacks.csv").unlink()
    with pytest.raises(ScoutError, match="scout attacks"):
        open_clips(game)
