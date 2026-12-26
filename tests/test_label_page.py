"""The label page: confirming the rest as the draft says, the video of a clip, and several clips."""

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


def clip_with_draft(root, tmp_path):
    ws = Workspace(root, "clip1")
    source = SourceFile(path="missing.mp4", frames=META.frames, fingerprint="abc")
    size = {"fps": META.fps, "width": META.width, "height": META.height}
    ws.create(GameInfo(id="clip1", kind="clip", files=[source], **size))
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
