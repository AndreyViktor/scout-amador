import polars as pl

from scout_amador.core.schemas import table
from scout_amador.tracking.players import track_players


def scene(gap: range = range(0)):
    frames = table("frames", [{"frame": f, "time_s": f / 10} for f in range(30)])
    people = []
    for f in range(30):
        for k, x in enumerate((100 + 3 * f, 600 - 3 * f)):
            if k == 1 and f in gap:
                continue
            box = {"x1": x, "y1": 100, "x2": x + 40, "y2": 200}
            people.append(
                {"frame": f, "time_s": f / 10, "det_id": f * 1000 + k, **box, "score": 0.9, "torso": b""}
            )
    return frames, table("persons", people)


def test_two_players_keep_their_ids(config):
    out = track_players(*scene(), 10.0, config.players, None)
    assert out["tracklet_id"].n_unique() == 2
    for _, t in out.group_by("tracklet_id"):
        assert (t["det_id"] % 1000).n_unique() == 1


def test_a_short_gap_does_not_break_the_track(config):
    out = track_players(*scene(gap=range(10, 13)), 10.0, config.players, None)
    assert out["tracklet_id"].n_unique() == 2


def test_people_off_the_pitch_and_weak_boxes_are_ignored(config):
    frames, persons = scene()
    left = [(0, 0), (300, 0), (300, 400), (0, 400)]
    out = track_players(frames, persons, 10.0, config.players, left)
    assert (out["det_id"] % 1000).unique().to_list() == [0]
    weak = persons.with_columns(score=pl.lit(0.2, pl.Float32))
    assert track_players(frames, weak, 10.0, config.players, None).is_empty()
