import numpy as np
import pytest

from scout_amador.core.schemas import table
from scout_amador.render import overlay
from scout_amador.review import corrections
from scout_amador.review.flags import review_queue


def track(tid, first, last, x=100.0):
    box = {"x1": x - 20, "y1": 100, "x2": x + 20, "y2": 200, "foot_x": x, "foot_y": 200}
    return [
        {
            "frame": f,
            "time_s": f / 10,
            "tracklet_id": tid,
            "det_id": f,
            **box,
            "score": 0.9,
            "state": "detected",
        }
        for f in range(first, last + 1)
    ]


def ball(seen: set[int], n: int = 60):
    return table("ball", [{"frame": f, "time_s": f / 10, "x": 5 if f in seen else None} for f in range(n)])


def queue(rows, config, seen=frozenset(range(60))):
    return review_queue(table("events"), table("tracklets", rows), ball(seen), config.review).to_dicts()


def test_a_track_that_restarts_nearby_is_a_likely_id_switch(config):
    items = queue(track(1, 0, 20) + track(2, 25, 50, x=120) + track(3, 25, 50, x=900), config)
    assert [(i["kind"], i["tracklets"]) for i in items] == [("id_switch", "1->2")]


def test_a_track_that_starts_late_can_still_be_an_id_switch(config):
    # Nobody is tracked for the first second; the grace period counts from the start of the video.
    items = queue(track(1, 10, 11) + track(2, 13, 50), config)
    assert [i["kind"] for i in items] == ["short_track", "id_switch"]


def test_short_tracks_are_flagged(config):
    items = queue(track(1, 0, 50) + track(2, 30, 33, x=900), config)
    assert [(i["kind"], i["tracklets"]) for i in items] == [("short_track", "2")]


def test_a_long_stretch_without_the_ball_is_flagged(config):
    items = queue(track(1, 0, 59), config, seen=set(range(10)) | set(range(45, 60)))
    assert [(i["kind"], i["time_s"], i["end_s"]) for i in items] == [("ball_gap", 1.0, 4.4)]


def test_corrections_are_only_ever_added(tmp_path):
    log = tmp_path / "log.jsonl"
    assert corrections.read(log) == []
    corrections.append(log, "ball_label", [{"frame": 1}])
    before = log.read_text()
    assert corrections.append(log, "ball_label", []) == 0
    corrections.append(log, "ball_label", [{"frame": 2}])
    assert log.read_text().startswith(before)
    assert [c["frame"] for c in corrections.read(log)] == [1, 2]


@pytest.mark.parametrize(
    ("score", "texts"), [(0.5, ("0.50", "ball=yes")), (None, ("inferred", "ball=inferred"))]
)
def test_the_overlay_says_when_a_position_was_filled_in(monkeypatch, score, texts):
    written = []
    monkeypatch.setattr(overlay.cv2, "putText", lambda image, text, *a: written.append(text))
    image = np.zeros((100, 200, 3), np.uint8)
    overlay.draw(image, 0.0, [], [], {"x": 50.0, "y": 60.0, "score": score}, None)
    assert written[0] == f"ball {texts[0]}" and texts[1] in written[1]
    assert image[60, 40].any()  # the circle around the ball
