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


def queue(rows, config, seen=frozenset(range(60)), doubts=()):
    named = {r["tracklet_id"] for r in rows} | {
        d[k] for d in doubts for k in ("from_tracklet", "to_tracklet")
    }
    players = table("tracklet_players", [{"tracklet_id": t, "player_id": t} for t in sorted(named)])
    links = table("link_doubts", list(doubts))
    tables = table("events"), table("tracklets", rows), players, links, ball(seen)
    return review_queue(*tables, config.review).to_dicts()


def doubt(before, after, reason, start_s=2.0, end_s=2.5):
    return {
        "start_s": start_s,
        "end_s": end_s,
        "from_tracklet": before,
        "to_tracklet": after,
        "reason": reason,
    }


def test_each_doubt_of_linking_is_listed_once_with_its_own_reason(config):
    from scout_amador.tracking.linking import DoubtReason

    doubts = [doubt(0, i, reason.value) for i, reason in enumerate(DoubtReason, 1)]
    items = queue([], config, doubts=doubts)
    assert [(i["kind"], i["tracklets"], i["time_s"], i["end_s"]) for i in items] == [
        ("id_switch", f"0->{i}", 2.0, 2.5) for i in range(1, len(doubts) + 1)
    ]
    whys = [i["reason"].split(", but ")[1] for i in items]
    assert len(set(whys)) == len(DoubtReason)
    assert all(f"#0 ended and #{i} started" in item["reason"] for i, item in enumerate(items, 1))


def test_tracks_that_linking_did_not_doubt_are_not_listed(config):
    # The second starts right where the first ended: whether that is a doubt is for linking to say.
    assert queue(track(1, 0, 20) + track(2, 25, 50, x=120), config) == []


def test_a_weak_event_names_its_players_as_the_overlay_does(config):
    event = {"time_s": 1.0, "type": "possession_change", "from_player": 3, "to_player": 7, "gap_s": 0.5}
    rows = [{**event, "confidence": c, "flags": "team_unknown"} for c in ("low", "medium")]
    empty = [table(name) for name in ("tracklets", "tracklet_players", "link_doubts")]
    [item] = review_queue(table("events", rows), *empty, ball(set(range(60))), config.review).to_dicts()
    assert (item["kind"], item["tracklets"]) == ("event", "P3->P7")
    assert (item["time_s"], item["end_s"]) == (1.0, 1.5)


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


@pytest.mark.parametrize(("possessor", "label"), [(None, "#29 P0"), (29, "#29 P0 *")])
def test_the_overlay_shows_the_player_beside_the_tracklet(monkeypatch, possessor, label):
    written = []
    monkeypatch.setattr(overlay.cv2, "putText", lambda image, text, *a: written.append(text))
    player = {"x1": 50, "y1": 40, "x2": 70, "y2": 90, "tracklet_id": 29, "player_id": 0, "team": "red"}
    overlay.draw(np.zeros((100, 200, 3), np.uint8), 0.0, [player], [], None, possessor)
    assert set(written[:-1]) == {label}
