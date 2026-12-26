import json
import threading
import urllib.error
import urllib.request

import pytest

from scout_amador.core.config import load_config
from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import table
from scout_amador.labels.importer import read_draft
from scout_amador.labels.store import LabelMeta, LabelStore, blank_labels, for_tool
from scout_amador.pipeline.label import open_session
from scout_amador.pipeline.register import register
from scout_amador.pipeline.runner import run_pipeline
from scout_amador.pipeline.stage import Stage
from scout_amador.review import corrections
from scout_amador.review.label_server.server import LabelSession, make_server

META = LabelMeta(frames=4, fps=10, width=200, height=100, hit_px=20)
GOOD = [
    "frame,time_s,x,y,visibility,source",
    "0,0.0,10,20,visible,detected",
    "1,0.1,12.5,20,visible,interpolated",
    "2,0.2,,,hidden,",
    "3,0.3,14,20,visible,manual",
]


def draft(tmp_path, lines):
    path = tmp_path / "draft.csv"
    path.write_text("\n".join(lines) + "\n")
    return read_draft(path, META)


def test_a_good_draft_keeps_estimates_apart_from_detections(tmp_path):
    df = draft(tmp_path, GOOD)
    assert df["state"].to_list() == ["detected", "inferred", "unavailable", "inferred"]
    assert set(df["status"]) == {"draft"}


@pytest.mark.parametrize(
    ("line", "text", "message"),
    [
        (0, "time_s,x,y,conf,source", "columns must be"),
        (2, None, "expected 4 rows, got 3"),
        (2, "2,0.2,12,20,visible,detected", "expected frame 1"),
        (2, "1,0.2,12,20,visible,detected", "doesn't match"),
        (2, "1,0.1,,,visible,", "needs a position"),
        (2, "1,0.1,12,20,hidden,detected", "can't have one"),
        (2, "1,0.1,12,,visible,detected", "given together"),
        (2, "1,0.1,900,20,visible,detected", "outside"),
        (2, "1,0.1,nan,20,visible,detected", "outside"),
        (2, "1,0.1,12,20,visible,guess", "source must be"),
        (2, "1,0.1,abc,20,visible,detected", "must be numbers"),
    ],
)
def test_a_draft_that_breaks_the_format_is_rejected(tmp_path, line, text, message):
    lines = [*GOOD]
    if text is None:
        del lines[line]
    else:
        lines[line] = text
    with pytest.raises(ScoutError, match=message):
        draft(tmp_path, lines)


@pytest.fixture
def session(tmp_path):
    store = LabelStore(tmp_path / "labels")
    rows = blank_labels(META, draft(tmp_path, GOOD), "opus")
    (tmp_path / "frames").mkdir()
    (tmp_path / "frames" / "0.jpg").write_bytes(b"jpeg")
    return LabelSession(
        rows, {"clip": "clip1", "n": 4}, store.save_labels, tmp_path / "log.jsonl", tmp_path / "frames"
    ), store


def test_an_edit_is_saved_and_logged_once(session, tmp_path):
    s, store = session
    new = [dict(r) for r in s.labels]
    new[1] |= {"x": 50, "y": 60, "visibility": "visible", "status": "corrected", "source": "manual"}
    assert s.update(new) == 1
    assert s.update(new) == 0
    saved = store.labels()
    assert saved["state"].to_list() == ["detected", "reviewed", "unavailable", "inferred"]
    assert for_tool(saved) == s.labels
    log = corrections.read(tmp_path / "log.jsonl")
    assert [(c["frame"], c["before"]["x"], c["after"]["x"]) for c in log] == [(1, 12.5, 50.0)]


def test_the_tool_does_not_show_filled_positions_as_the_detectors(video, tmp_path):
    game = register(tmp_path / "data", "dot", video, "clip")
    row = {"y": 20.0, "score": 0.5, "source": "detector", "state": "detected"}
    filled = {"y": 20.0, "state": "inferred"}
    rows = [{"frame": n, "time_s": n / 10, "x": 10.0 + n, **(filled if n == 1 else row)} for n in range(3)]
    run_pipeline([Stage("ball", 1, (), lambda c: {}, lambda ctx: ctx.write("ball", table("ball", rows)))],
                 game, load_config())  # fmt: skip
    session = open_session(game, None, lambda _: None)
    assert session.static["detector"][:4] == [[10.0, 20.0], None, [12.0, 20.0], None]


@pytest.mark.parametrize("change", [{"frame": 9}, {"x": ""}, {"visibility": "maybe"}, {"status": "done"}])
def test_bad_edits_change_nothing(session, tmp_path, change):
    s, store = session
    new = [dict(r) for r in s.labels]
    new[0] |= change
    with pytest.raises(ValueError):
        s.update(new)
    assert store.labels() is None
    assert not (tmp_path / "log.jsonl").exists()


def test_the_server_serves_the_tool_and_refuses_other_sites(session):
    s, _ = session
    server = make_server([s], 0)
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
        assert b"Clips to label" in call("/")[1]
        page = call("/c/clip1/")[1]
        parts = [b"Ball label review", b'<video id="vid"', b'id="toVideo"', b'id="toFrames"', b'id="slow"']
        for part in [*parts, b'data-loop="all"', b'data-loop="clip"', b'id="rest"']:
            assert part in page
        assert len(json.loads(call("/c/clip1/api/data")[1])["labels"]) == 4
        assert call("/c/clip1/frames/0.jpg") == (200, b"jpeg")
        assert call("/c/clip1/frames/99.jpg")[0] == 404
        assert call("/c/clip1/api/labels", [])[0] == 400
        assert call("/c/clip1/api/labels", s.labels, Origin="http://evil.example")[0] == 403
        assert call("/c/clip1/api/data", Host="evil.example")[0] == 403
        saved = call("/c/clip1/api/labels", s.labels, Origin=base)[1]
        assert json.loads(saved) == {"ok": True, "changed": 0}
    finally:
        server.shutdown()
        server.server_close()
