import pytest

from scout_amador.core.schemas import table
from scout_amador.evaluation.ball import score_top
from scout_amador.labels.store import Zone


def labels(n=10, hidden=()):
    return table(
        "ball_labels",
        [
            {
                "frame": f,
                "time_s": f / 10,
                "x": 100.0,
                "y": 100.0,
                "visibility": "hidden" if f in hidden else "visible",
            }
            for f in range(n)
        ],
    )


def found(*rows):
    names = ("frame", "x", "y", "score")
    return table("ball_candidates", [dict(zip(names, r, strict=True)) for r in rows])


def test_only_the_strongest_candidate_counts_but_any_makes_it_reachable():
    r = score_top(found((0, 110, 100, 0.5), (1, 100, 100, 0.2), (1, 500, 100, 0.4)), labels(), 20, 10)
    assert (r["best"]["tp"], r["best"]["fp"]) == (1, 0)
    assert r["best"]["score"] == 0.5
    assert r["reachable"] == pytest.approx(0.2)


def test_a_hit_is_within_the_distance_and_on_a_visible_ball():
    r = score_top(
        found((0, 120, 100, 0.5), (1, 121, 100, 0.5), (2, 100, 100, 0.5)), labels(hidden={2}), 20, 10
    )
    assert r["labelled_visible_frames"] == 9
    assert (r["best"]["tp"], r["best"]["fp"]) == (1, 2)


def test_zones_are_scored_apart():
    zones = [Zone(name="far", start_s=0, end_s=0.5), Zone(name="near", start_s=0.5, end_s=9)]
    r = score_top(found(*[(f, 100, 100, 0.5) for f in range(5, 10)]), labels(), 20, 10, zones)
    assert [(z["zone"], z["frames"], z["recall"]) for z in r["zones"]] == [("far", 5, 0), ("near", 5, 1)]


def test_nothing_found():
    r = score_top(found(), labels(), 20, 10)
    assert r["best"]["recall"] == r["best"]["precision"] == r["reachable"] == 0


def tracked(*rows):
    names = ("frame", "x", "y", "state")
    return table("ball", [dict(zip(names, r, strict=True)) for r in rows])


def test_a_tracker_is_scored_overall_and_by_zone():
    from scout_amador.evaluation.ball import score_tracker

    zones = [Zone(name="far", start_s=0, end_s=0.4), Zone(name="near", start_s=0.4, end_s=9)]
    ball = tracked(
        (0, 120, 100, "detected"),  # a hit: the distance itself is included
        (1, 121, 100, "detected"),  # wrong: too far
        (2, 100, 100, "detected"),  # wrong: the ball is hidden
        (3, None, None, "unavailable"),  # visible, and not found
        (4, None, None, "unavailable"),  # hidden, and rightly not reported
        (5, 100, 100, "inferred"),  # a hit: a filled position is a reported ball
        (6, 100, 100, "detected"),
        (7, 100, 100, "detected"),
    )
    r = score_tracker(ball, labels(8, hidden={2, 4}), 20, 10, zones)
    assert (r["frames"], r["tp"], r["fp"]) == (6, 4, 2)
    assert r["recall"] == r["precision"] == pytest.approx(4 / 6)
    assert r["unavailable"] == pytest.approx(2 / 8)

    far, near = r["zones"]
    assert (far["zone"], far["frames"], far["tp"], far["fp"]) == ("far", 3, 1, 2)
    assert far["recall"] == far["precision"] == pytest.approx(1 / 3)
    assert far["unavailable"] == pytest.approx(1 / 4)
    assert (near["zone"], near["frames"], near["tp"], near["fp"]) == ("near", 3, 3, 0)
    assert (near["recall"], near["precision"], near["unavailable"]) == (1, 1, 0.25)


def test_a_tracker_that_never_reports_a_ball():
    from scout_amador.evaluation.ball import score_tracker

    ball = tracked(*[(f, None, None, "unavailable") for f in range(10)])
    empty = [Zone(name="after the end", start_s=5, end_s=9)]
    r = score_tracker(ball, labels(), 20, 10, empty)
    assert (r["recall"], r["precision"], r["unavailable"]) == (0, 0, 1)
    zone = r["zones"][0]
    assert (zone["frames"], zone["recall"], zone["precision"], zone["unavailable"]) == (0, 0, 0, 0)


def test_reachable_by_zone():
    from scout_amador.evaluation.ball import reachable_by_zone

    zones = [
        Zone(name="far", start_s=0, end_s=0.4),
        Zone(name="near", start_s=0.4, end_s=1),
        Zone(name="after the end", start_s=5, end_s=9),
    ]
    # Frame 5 is hidden, so the candidate there doesn't count. In frame 0 the weaker one is on the ball.
    df = found((0, 100, 100, 0.1), (0, 500, 100, 0.9), (4, 100, 100, 0.5), (5, 100, 100, 0.5))
    r = reachable_by_zone(df, labels(hidden={5}), 20, 10, zones)
    assert r["reachable"] == pytest.approx(2 / 9)
    assert [(z["zone"], z["frames"], z["reachable"]) for z in r["zones"]] == [
        ("far", 4, 0.25),
        ("near", 5, 0.2),
        ("after the end", 0, 0),
    ]

    nothing = reachable_by_zone(found(), labels(), 20, 10, zones)
    assert [nothing["reachable"], *(z["reachable"] for z in nothing["zones"])] == [0, 0, 0, 0]
    assert reachable_by_zone(df, labels(), 20, 10)["zones"] == []
