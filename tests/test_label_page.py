"""The label page: confirming the rest as the draft says, the video of a clip, and several clips."""

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from test_clip import numbered
from typer.testing import CliRunner

from scout_amador.core.config import load_config
from scout_amador.core.errors import ScoutError
from scout_amador.labels.importer import read_draft
from scout_amador.labels.store import LabelMeta, LabelStore, blank_labels
from scout_amador.pipeline.label import open_session
from scout_amador.review import corrections
from scout_amador.storage.workspace import GameInfo, SourceFile, Workspace

META = LabelMeta(frames=4, fps=10, width=200, height=100, hit_px=20)
# Frame 0 detected, frame 1 interpolated, frame 2 hidden, frame 3 out of the frame.
DRAFT = [
    "frame,time_s,x,y,visibility,source",
    "0,0.0,10,20,visible,detected",
    "1,0.1,12,20,visible,interpolated",
    "2,0.2,,,hidden,",
    "3,0.3,,,out,",
]


def clip_with_draft(root, tmp_path, name="clip1"):
    ws = Workspace(root, name)
    source = SourceFile(path="missing.mp4", frames=META.frames, fingerprint="abc")
    size = {"fps": META.fps, "width": META.width, "height": META.height}
    ws.create(GameInfo(id=name, kind="clip", files=[source], **size))
    ws.frames_dir.mkdir(parents=True)
    for n in range(META.frames):
        (ws.frames_dir / f"{n}.jpg").write_bytes(b"jpeg")
    path = tmp_path / "draft.csv"
    path.write_text("\n".join(DRAFT) + "\n")
    store = LabelStore(ws.labels_dir)
    store.save_draft("opus", read_draft(path, META))
    rows = blank_labels(META, store.drafts()["opus"], "opus")
    # A person corrected frame 0 and marked frame 2 hidden. Frames 1 and 3 are still the draft's.
    rows[0] |= {"x": 11.0, "y": 21.0, "visibility": "visible", "status": "corrected", "source": "manual"}
    rows[2] |= {"visibility": "hidden", "status": "corrected"}
    store.save_labels(rows)
    return ws


def test_confirm_rest_gives_each_unreviewed_frame_the_drafts_word(tmp_path):
    ws = clip_with_draft(tmp_path / "data", tmp_path)
    session = open_session(ws, None, lambda _: None)
    before = session.payload()["labels"]

    assert session.confirm_rest() == 2

    after = session.payload()["labels"]
    assert [r["visibility"] for r in after] == ["visible", "visible", "hidden", "out"]
    assert after[0] == before[0] and after[2] == before[2]
    assert [c["frame"] for c in corrections.read(ws.corrections_path)] == [1, 3]
    assert session.confirm_rest() == 0
    assert len(corrections.read(ws.corrections_path)) == 2


def test_a_frame_the_draft_says_nothing_about_stays_unreviewed(tmp_path):
    ws = clip_with_draft(tmp_path / "data", tmp_path)
    store = LabelStore(ws.labels_dir)
    draft = store.drafts()["opus"]
    store.save_draft("opus", draft.filter(draft["frame"] != 3))
    session = open_session(ws, None, lambda _: None)
    assert session.payload()["said"] == ["visible", "visible", "hidden", None]
    assert session.confirm_rest() == 1
    assert session.payload()["labels"][3]["status"] == "draft"
    assert session.progress() == {"id": "clip1", "frames": 4, "reviewed": 3}


def test_without_a_draft_nothing_is_confirmed(tmp_path):
    ws = clip_with_draft(tmp_path / "data", tmp_path)
    store = LabelStore(ws.labels_dir)
    store.labels_path.unlink()
    (store.drafts_dir / "opus.parquet").unlink()
    session = open_session(ws, None, lambda _: None)
    assert session.confirm_rest() == 0
    assert not store.labels_path.exists() and not ws.corrections_path.exists()


def test_labels_never_saved_take_the_word_of_each_frame(tmp_path):
    ws = clip_with_draft(tmp_path / "data", tmp_path)
    LabelStore(ws.labels_dir).labels_path.unlink()
    session = open_session(ws, "opus", lambda _: None)
    assert session.confirm_rest() == 4
    rows = session.payload()["labels"]
    assert [(r["x"], r["visibility"], r["status"], r["source"]) for r in rows] == [
        (10.0, "visible", "confirmed", "opus:detected"),
        (12.0, "visible", "confirmed", "opus:interpolated"),
        ("", "hidden", "confirmed", ""),
        ("", "out", "confirmed", "manual"),
    ]
    saved = LabelStore(ws.labels_dir).labels()
    assert set(saved["state"]) == {"reviewed"}


def test_the_drafts_hidden_and_out_win_over_a_position_filled_in_between(tmp_path):
    ws = clip_with_draft(tmp_path / "data", tmp_path)
    LabelStore(ws.labels_dir).labels_path.unlink()
    session = open_session(ws, None, lambda _: None)
    rows = [dict(r) for r in session.labels]
    for f in (1, 2, 3):  # as `Fill gaps` leaves them
        rows[f] |= {"x": 30.0, "y": 40.0, "source": "interp_from_review"}
    session.update(rows)
    session.confirm_rest()
    after = [(r["x"], r["visibility"]) for r in session.payload()["labels"][1:]]
    assert after == [(30.0, "visible"), (30.0, "hidden"), ("", "out")]


# The video of a clip.


@pytest.fixture
def libx264(monkeypatch):
    """The Mac's encoder is blocked in the sandbox."""
    from scout_amador.video import encode

    monkeypatch.setattr(encode, "_h264", lambda: ["-c:v", "libx264", "-crf", "23"])


def numbers(path: Path) -> list[int]:
    """The number each picture of a `numbered` video shows."""
    from scout_amador.video.reader import read_frames

    pictures = (i[8:24].mean(axis=(0, 2)).reshape(10, 16)[:, 4:12] for _, i in read_frames(path))
    return [sum(1 << b for b, block in enumerate(p) if block.mean() > 127) for p in pictures]


def add_game(root: Path, tmp_path: Path, frames: int) -> Workspace:
    from scout_amador.pipeline.register import register

    return register(root, "game", numbered(tmp_path / "game.mp4", "30000/1001", frames), "game")


def opened(clips, folder: Path, say=lambda _: None, draft=None, **settings):
    from scout_amador.pipeline.label import open_labels
    from scout_amador.review.made_clips import MadeClips

    folder.mkdir(exist_ok=True)
    config = load_config({"label_page": settings} if settings else None).label_page
    return open_labels(clips, draft, config, MadeClips(folder), say)


@pytest.mark.parametrize(
    ("first", "seconds", "before", "after"),
    [
        (50, 0.5, 6, 3),
        (0, 0.5, 0, 3),  # the game starts with the clip
        (4, 0.5, 4, 3),
        (104, 0.5, 6, 1),  # 120 frames: one is left after the clip
        (105, 0.5, 6, 0),
    ],
)
def test_the_video_has_the_game_around_the_clip(tmp_path, libx264, first, seconds, before, after):
    from scout_amador.pipeline.clip import cut_clip

    game = add_game(tmp_path / "data", tmp_path, 120)
    clip = cut_clip(tmp_path / "data", "game", first / game.info.fps, seconds)
    (session,) = opened([clip], tmp_path / "made", before_s=0.2, after_s=0.1)
    at = session.payload()["clip_at_s"]
    assert round(at * 30) == before
    assert not list((tmp_path / "made").iterdir())  # made only when the page asks
    found = numbers(session.video())
    assert found[before : before + 15] == numbers(clip.videos()[0][0]) == list(range(first, first + 15))
    assert found == list(range(first - before, first + 15 + after))
    assert [p.name for p in (tmp_path / "made").iterdir()] == [f"{clip.id}.mp4"]


def test_a_long_clip_keeps_its_place_with_the_default_seconds_around_it(tmp_path, libx264):
    from scout_amador.pipeline.clip import cut_clip

    game = add_game(tmp_path / "data", tmp_path, 640)
    clip = cut_clip(tmp_path / "data", "game", 100 / game.info.fps, 15)
    (session,) = opened([clip], tmp_path / "made")
    assert session.payload()["clip_at_s"] == 3
    assert numbers(session.video()) == list(range(10, 610))


def test_no_seconds_around_the_clip_can_be_asked_for(tmp_path, libx264):
    from scout_amador.pipeline.clip import cut_clip

    clip = cut_clip(add_game(tmp_path / "data", tmp_path, 60).root, "game", 1, 0.5)
    (session,) = opened([clip], tmp_path / "made", before_s=0, after_s=0)
    assert session.payload()["clip_at_s"] == 0
    assert numbers(session.video()) == list(range(30, 45))


@pytest.mark.parametrize("missing", ["video", "folder"])
def test_a_clip_without_its_game_plays_alone(tmp_path, libx264, missing):
    import shutil

    from scout_amador.pipeline.clip import cut_clip

    game = add_game(tmp_path / "data", tmp_path, 60)
    clip = cut_clip(game.root, "game", 1, 0.5)
    if missing == "video":
        game.videos()[0][0].unlink()
    else:
        shutil.rmtree(game.dir)
    said = []
    (session,) = opened([clip], tmp_path / "made", said.append)
    assert any(clip.id in line and "game isn't here" in line for line in said)
    assert session.payload()["clip_at_s"] == 0
    assert numbers(session.video()) == list(range(30, 45))
    assert len(session.payload()["labels"]) == 15


def test_a_clip_that_was_not_cut_from_a_game_plays_alone(tmp_path, libx264):
    from scout_amador.pipeline.register import register

    clip = register(tmp_path / "data", "own", numbered(tmp_path / "own.mp4", "30", 20), "clip")
    (session,) = opened([clip], tmp_path / "made")
    assert session.payload()["clip_at_s"] == 0
    assert numbers(session.video()) == list(range(20))


def test_a_clip_without_its_own_video_still_opens(tmp_path):
    clip = clip_with_draft(tmp_path / "data", tmp_path)
    (session,) = opened([clip], tmp_path / "made")
    assert session.payload()["clip_at_s"] is None and session.video() is None
    assert len(session.payload()["labels"]) == 4


def test_a_game_that_goes_away_after_opening_is_an_error_with_its_reason(tmp_path, libx264):
    from scout_amador.pipeline.clip import cut_clip

    game = add_game(tmp_path / "data", tmp_path, 60)
    (session,) = opened([cut_clip(game.root, "game", 1, 0.5)], tmp_path / "made")
    game.videos()[0][0].unlink()
    with pytest.raises(ScoutError, match="the source video of 'game' isn't here"):
        session.video()
    assert not list((tmp_path / "made").iterdir())


# Several clips.


def test_an_unknown_draft_names_its_clip(tmp_path):
    clip = clip_with_draft(tmp_path / "data", tmp_path)
    with pytest.raises(ScoutError, match="clip1: no draft 'other'; known: opus"):
        opened([clip], tmp_path / "made", draft="other")


def test_the_command_opens_clips_in_order_and_removes_the_videos(tmp_path, monkeypatch):
    from scout_amador.cli import main
    from scout_amador.review import made_clips
    from scout_amador.review.label_server import server

    data = tmp_path / "data"
    for name in ("clip1", "clip2"):
        clip_with_draft(data, tmp_path, name)
    folders, served = [], []

    class Seen(made_clips.MadeClips):
        def __init__(self, folder):
            super().__init__(folder)
            folders.append(folder)

    def serve(sessions, browser):
        assert folders[0].exists() and browser is False
        served.append([s.payload()["clip"] for s in sessions])

    monkeypatch.setenv("SCOUT_DATA", str(data))
    monkeypatch.setattr(made_clips, "MadeClips", Seen)
    monkeypatch.setattr(server, "make_server", lambda sessions, port: sessions)
    monkeypatch.setattr(main, "_serve", serve)
    result = CliRunner().invoke(main.app, ["label", "clip2", "clip1", "clip2", "--no-browser"])
    assert result.exit_code == 0, result.output
    assert served == [["clip2", "clip1"]]
    assert not folders[0].exists()


def test_an_unknown_clip_is_refused_before_any_frame_is_extracted(video, tmp_path, monkeypatch):
    from scout_amador.cli.main import app
    from scout_amador.pipeline.register import register

    ws = register(tmp_path / "data", "dot", video, "clip")
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path / "data"))
    result = CliRunner().invoke(app, ["label", "dot", "nope", "--no-browser"])
    assert isinstance(result.exception, ScoutError) and "'nope'" in str(result.exception)
    assert not ws.frames_dir.exists()


def test_the_server_keeps_the_clips_apart_and_refuses_other_websites(tmp_path):
    from scout_amador.review.label_server.server import make_server

    clips = [clip_with_draft(tmp_path / "data", tmp_path, name) for name in ("clip1", "clip2")]
    sessions = opened(clips, tmp_path / "made")
    video = tmp_path / "video.mp4"
    video.write_bytes(b"0123")
    sessions[0].video = lambda: video

    def fails():
        raise ScoutError("the drive is gone")

    server = make_server(sessions, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def call(path, data=None, **headers):
        body = None if data is None else json.dumps(data).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(base + path, body, headers)) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    try:
        counts = [{"id": name, "frames": 4, "reviewed": 2} for name in ("clip1", "clip2")]
        assert json.loads(call("/api/clips")[1]) == counts
        assert call("/c/clip1/video.mp4", Range="bytes=1-2") == (206, b"12")
        assert call("/c/clip2/video.mp4")[0] == 404
        sessions[1].video = fails
        status, body = call("/c/clip2/video.mp4")
        assert (status, json.loads(body)) == (500, {"error": "the drive is gone"})

        evil = {"Origin": "http://evil.example"}
        gets = ["/", "/api/clips", *(f"/c/clip1/{p}" for p in ("", "api/data", "video.mp4", "frames/0.jpg"))]
        assert [call(path, **evil)[0] for path in gets] == [403] * 6
        assert [call(f"/c/clip1/api/{p}", [], **evil)[0] for p in ("labels", "confirm")] == [403] * 2
        for path in ("/c/nope/", "/c/nope/video.mp4", "/c/../clip1/", "/c/clip1", "/c/clip1/x", "/api/data"):
            assert call(path)[0] == 404
        assert call("/c/nope/api/confirm", [])[0] == 404

        other = LabelStore(clips[1].labels_dir).labels_path.read_bytes()
        reply = json.loads(call("/c/clip1/api/confirm", [])[1])
        assert reply["changed"] == 2 and all(r["status"] != "draft" for r in reply["labels"])
        assert [c["reviewed"] for c in json.loads(call("/api/clips")[1])] == [4, 2]
        assert LabelStore(clips[1].labels_dir).labels_path.read_bytes() == other
        assert not clips[1].corrections_path.exists()
    finally:
        server.shutdown()
        server.server_close()
