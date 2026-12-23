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
