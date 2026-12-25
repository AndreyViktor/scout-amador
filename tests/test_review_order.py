import re

from scout_amador.core.schemas import SCHEMAS, table
from scout_amador.pipeline.stage import read_table
from scout_amador.review.flags import review_queue


def test_doubts_that_could_change_the_most_events_come_first(video, tmp_path, monkeypatch):
    from test_linking_stage import SceneWithBall, run_ball_scene

    runs = run_ball_scene(video, tmp_path, monkeypatch, SceneWithBall([100.0], [50.0, 150.0]))
    queue = read_table(runs["review"], "review_queue")
    assert [(r["kind"], r["tracklets"]) for r in queue.to_dicts()] == [
        ("event", "P0->P1"),
        ("id_switch", "0->1"),
        ("short_track", "1"),
        ("short_track", "0"),
        ("id_switch", "0->2"),
        ("short_track", "2"),
    ]
    assert all(queue["why"].str.len_chars() > 0)


def test_a_joined_short_track_whose_player_has_an_event_says_the_event_may_depend_on_it(
    video, tmp_path, monkeypatch
):
    from test_linking_stage import SceneWithBall, run_ball_scene

    runs = run_ball_scene(video, tmp_path, monkeypatch, SceneWithBall([280.0, 100.0], [140.0, 280.0]))
    queue = read_table(runs["review"], "review_queue")
    [row] = queue.filter(kind="short_track", tracklets="2").to_dicts()
    assert "1 event of P1 may depend on it" in row["why"], row["why"]
    assert "no known event depends on it" not in row["why"], row["why"]


RED, BLUE, UNKNOWN = "red", "blue", "uncertain"


def event(time_s, a, b, teams=(RED, BLUE), gap_s=0.5, confidence="low", state="inferred"):
    return {
        "time_s": time_s,
        "type": "possession_change",
        "from_player": a,
        "from_team": teams[0],
        "to_player": b,
        "to_team": teams[1],
        "gap_s": gap_s,
        "confidence": confidence,
        "flags": "long_gap",
        "state": state,
    }


def sure(time_s, a, b, **more):
    """An event that isn't in doubt: it only counts for its players."""
    return event(time_s, a, b, confidence="medium", **more)


def doubt(start_s, end_s, a, b):
    return {"start_s": start_s, "end_s": end_s, "from_tracklet": a, "to_tracklet": b, "reason": "tie"}


def tables_of(events=(), tracks=(), players=None, doubts=(), lost=()):
    """The tables that review_queue reads.

    `tracks` has (tracklet, start, end), `players` the player of each tracklet, and `lost` the stretches
    without a ball, in tenths of a second.
    """
    rows = [{"tracklet_id": t, "time_s": s} for t, *ends in tracks for s in ends]
    gone = {f for first, last in lost for f in range(first, last + 1)}
    ball = [{"frame": f, "time_s": f / 10, "x": None if f in gone else 5} for f in range(300)]
    return [
        table("events", list(events)),
        table("tracklets", rows),
        table("tracklet_players", [{"tracklet_id": t, "player_id": p} for t, p in (players or {}).items()]),
        table("link_doubts", list(doubts)),
        table("ball", ball),
    ]


def rows_of(config, **scene):
    return review_queue(*tables_of(**scene), config.review).to_dicts()


def test_an_event_with_an_unknown_team_counts_every_event_waiting_for_that_team(config):
    events = [
        event(1.0, 8, 9),
        event(2.0, 0, 3, (UNKNOWN, RED)),
        sure(3.0, 4, 0, teams=(BLUE, UNKNOWN)),
        # The person already said what this one is, so it isn't waiting.
        sure(4.0, 0, 5, teams=(UNKNOWN, RED), state="reviewed"),
        # Player 0's team is known here, so this doesn't wait for it.
        sure(5.0, 0, 6),
    ]
    rows = rows_of(config, events=events)
    assert [(r["tracklets"], r["why"]) for r in rows] == [
        ("P0->P3", "2 events could change: the team of P0 is unknown; lasts 0.5 s"),
        ("P8->P9", "1 event could change: this one; lasts 0.5 s"),
    ]


def test_with_both_teams_unknown_the_player_with_more_waiting_events_counts(config):
    both = (UNKNOWN, UNKNOWN)
    waiting = [sure(5.0 + i, 7, 1, teams=(UNKNOWN, RED)) for i in range(2)]
    for pair in ((2, 7), (7, 2)):
        [row] = rows_of(config, events=[event(1.0, *pair, both), *waiting])
        assert row["why"] == "3 events could change: the team of P7 is unknown; lasts 0.5 s"


def test_an_event_with_known_teams_counts_only_itself(config):
    [row] = rows_of(config, events=[event(1.0, 1, 2), *(sure(2.0 + i, 1, 2) for i in range(4))])
    assert row["why"] == "1 event could change: this one; lasts 0.5 s"


def test_a_link_doubt_counts_the_events_of_the_player_with_fewer(config):
    # Tracklets 5 and 6 belong to players 2 and 0. Going by tracklet numbers would find no events.
    players = {2: 2, 5: 2, 0: 0, 6: 0, 9: 9}
    events = [sure(1.0, 2, 0), sure(2.0, 0, 3), sure(3.0, 0, 3), sure(4.0, 3, 2, state="reviewed")]
    doubts = [doubt(1.0, 1.4, 5, 9), doubt(2.0, 2.3, 5, 6)]
    rows = rows_of(config, events=events, players=players, doubts=doubts)
    assert [(r["tracklets"], r["why"]) for r in rows] == [
        ("5->6", "2 events could change: those of P2, if P2 and P0 are one player; lasts 0.3 s"),
        ("5->9", "no known event would move to another player: P9 has none; lasts 0.4 s"),
    ]
    [row] = rows_of(config, events=events[:1], players=players, doubts=doubts[1:])
    assert row["why"].startswith("1 event could change: those of P2,")


def test_a_short_track_counts_its_events_only_if_the_player_is_that_track_alone(config):
    tracks = [(1, 1.0, 1.5), (2, 2.0, 2.4), (5, 3.0, 3.3), (0, 4.0, 4.2)]
    players = {1: 1, 2: 2, 4: 4, 5: 4, 0: 0}
    events = [sure(1.0, 4, 0), sure(2.0, 0, 4), sure(3.0, 4, 2)]
    rows = rows_of(config, events=events, tracks=tracks, players=players)
    assert [(r["tracklets"], r["why"]) for r in rows] == [
        ("0", "2 events could change: P0 is this track alone; lasts 0.2 s"),
        ("2", "1 event could change: P2 is this track alone; lasts 0.4 s"),
        ("1", "no known event depends on it: P1 has none; lasts 0.5 s"),
        (
            "5",
            "no known event is counted: linking already joined it to other tracks, as P4, "
            "but 3 events of P4 may depend on it; lasts 0.3 s",
        ),
    ]


def test_a_joined_short_track_whose_player_has_no_event_says_so(config):
    rows = rows_of(config, tracks=[(1, 1.0, 1.5), (2, 2.0, 2.4)], players={1: 6, 2: 6})
    assert [(r["tracklets"], r["why"]) for r in rows] == [
        ("1", "no known event depends on it: P6 has none; lasts 0.5 s"),
        ("2", "no known event depends on it: P6 has none; lasts 0.4 s"),
    ]


def test_a_reviewed_event_counts_once_for_a_player_on_both_sides_and_never_for_nobody(config):
    events = [sure(1.0, 1, 1, state="reviewed"), sure(2.0, None, 1, state="reviewed")]
    [row] = rows_of(config, events=events, tracks=[(1, 1.0, 1.5)], players={1: 1})
    assert row["why"].startswith("2 events could change")


def test_equal_counts_go_by_kind(config):
    scene = {
        "tracks": [(1, 1.0, 1.9)],
        "players": {1: 1, 2: 2, 3: 3},
        "doubts": [doubt(2.0, 2.5, 2, 3)],
        "lost": [(100, 140)],
    }
    rows = rows_of(config, **scene)
    assert [r["kind"] for r in rows] == ["ball_gap", "id_switch", "short_track"]
    assert rows[0]["why"] == "no known event would change, but play may be missing here; lasts 4.0 s"
    # One event each: the event comes first, though it is the latest and the shortest.
    events = [event(20.0, 1, 2, gap_s=0.1), sure(21.0, 3, 8)]
    rows = rows_of(config, events=events, **scene)
    assert [r["kind"] for r in rows] == ["event", "id_switch", "short_track", "ball_gap"]


def test_then_the_longer_one_goes_first(config):
    rows = rows_of(config, events=[event(1.0, 1, 2, gap_s=0.5), event(3.0, 3, 4, gap_s=0.7)])
    assert [r["time_s"] for r in rows] == [3.0, 1.0]


def test_lengths_that_look_the_same_go_by_time(config):
    # 0.54 s is longer than 0.51 s, but both show as 0.5 s.
    rows = rows_of(config, events=[event(3.0, 3, 4, gap_s=0.54), event(1.0, 1, 2, gap_s=0.51)])
    assert [r["time_s"] for r in rows] == [1.0, 3.0]
    [row] = rows_of(config, events=[event(1.0, 1, 2, gap_s=0.04)])
    assert row["why"].endswith("; lasts 0.0 s")


def mixed():
    """Every kind of doubt, with several counts, lengths and ties."""
    return tables_of(
        events=[
            event(1.0, 1, 2, (UNKNOWN, RED)),
            event(6.0, 3, 1, (RED, UNKNOWN), gap_s=1.2),
            event(8.0, 3, 4, gap_s=0.3),
            event(9.0, 4, 3, gap_s=0.3),
            sure(12.0, 7, 3),
        ],
        tracks=[(1, 0.0, 9.0), (6, 0.2, 0.6), (7, 12.0, 12.4), (8, 13.0, 13.8)],
        players={1: 1, 3: 3, 4: 4, 6: 3, 7: 7, 8: 8},
        doubts=[doubt(5.0, 5.5, 3, 4), doubt(0.5, 1.5, 6, 8)],
        lost=[(150, 190), (210, 270)],
    )


def test_what_each_row_says_gives_its_place(config):
    rows = review_queue(*mixed(), config.review).to_dicts()
    kinds = ["event", "ball_gap", "id_switch", "short_track"]

    def place(row):
        count = re.match(r"(\d+) events? could change: ", row["why"])
        assert count or row["why"].startswith("no known event ")
        length = re.search(r"; lasts (\d+\.\d) s$", row["why"])
        return -int(count[1]) if count else 0, kinds.index(row["kind"]), -float(length[1]), row["time_s"]

    places = [place(r) for r in rows]
    assert len(rows) == 11 and {r["kind"] for r in rows} == set(kinds)
    assert places == sorted(places)


def test_the_order_of_the_tables_does_not_matter(config):
    tables = mixed()
    want = review_queue(*tables, config.review)
    for seed in range(5):
        shuffled = [t.sample(fraction=1, shuffle=True, seed=seed) for t in tables]
        assert review_queue(*shuffled, config.review).equals(want)


def test_a_game_with_nothing_gets_an_empty_queue_with_every_column(config):
    names = ("events", "tracklets", "tracklet_players", "link_doubts", "ball")
    queue = review_queue(*(table(n) for n in names), config.review)
    assert queue.is_empty() and dict(queue.schema) == SCHEMAS["review_queue"]
