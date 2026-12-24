import numpy as np
import pytest

from scout_amador.core.config import load_config
from scout_amador.core.schemas import table
from scout_amador.core.types import State
from scout_amador.teams.color import BINS


def track(tracklet_id, frames, foot_x, height=100.0):
    # One box per frame, at 10 looks a second. The foot is the bottom middle of the box.
    return [
        {
            "frame": f,
            "time_s": f / 10,
            "tracklet_id": tracklet_id,
            "det_id": f,
            "x1": foot_x - 20,
            "y1": 200.0,
            "x2": foot_x + 20,
            "y2": 200.0 + height,
            "foot_x": foot_x,
            "foot_y": 200.0 + height,
            "score": 0.9,
            "state": State.DETECTED.value,
        }
        for f in frames
    ]


def teams(*rows):
    return table(
        "tracklet_teams",
        [
            {
                "tracklet_id": tid,
                "team": team,
                "votes": 10,
                "frames": 10,
                "basis": "colour",
                "state": State.INFERRED.value,
            }
            for tid, team in rows
        ],
    )


def test_two_pieces_of_one_red_player_are_joined():
    # Imported inside the test: the module does not exist yet, and pytest should name this test.
    from scout_amador.tracking.linking import link_tracklets

    tracklets = table(
        "tracklets", track(1, range(0, 10), foot_x=100.0) + track(2, range(14, 24), foot_x=110.0)
    )
    # Tracklet 1 ends 0.5 s before tracklet 2 starts; the feet are 10 px apart on 100 px boxes.
    colour = np.full(BINS, 1 / BINS)

    linking = link_tracklets(
        tracklets, teams((1, "red"), (2, "red")), {1: colour, 2: colour}, load_config().linking
    )

    assert linking.players[1] == linking.players[2]


FLAT = np.full(BINS, 1 / BINS)


def flat_colour(first, last):
    """A colour spread evenly over some of the bins."""
    colour = np.zeros(BINS)
    colour[first:last] = 1 / (last - first)
    return colour


def link(rows, team_of, colours=None, order=None, **settings):
    """link_tracklets on the given tracks. Everyone has the same colour unless `colours` says otherwise."""
    from scout_amador.tracking.linking import link_tracklets

    tracklets = table("tracklets", rows)
    if order is not None:
        tracklets = tracklets[order]
    colours = {t: FLAT for t in team_of} | (colours or {})
    c = load_config({"linking": settings}).linking
    return link_tracklets(tracklets, teams(*team_of.items()), colours, c)


def doubts(linking):
    return [(d.before, d.after, d.reason.value) for d in linking.doubts]


def pair(gap_frames=5, away=10.0):
    """Tracklet 1 ends at 0.9 s, and tracklet 2 starts gap_frames later, `away` px to the side."""
    start = 9 + gap_frames
    return track(1, range(0, 10), 100.0) + track(2, range(start, start + 10), 100.0 + away)


def test_the_reach_grows_with_the_gap():
    # 300 px is 3 player heights. The reach is 1.07 of them after 0.1 s, and 4.85 after 1.5 s.
    team_of = {1: "red", 2: "red"}
    assert link(pair(gap_frames=15, away=300), team_of).players == {1: 1, 2: 1}
    assert link(pair(gap_frames=1, away=300), team_of).players == {1: 1, 2: 2}


@pytest.mark.parametrize(
    "team_of",
    [
        {1: "red", 2: "uncertain"},
        {1: "uncertain", 2: "red"},
        {1: "uncertain", 2: "uncertain"},
        {1: "red"},  # no row in the table: uncertain too
    ],
)
def test_an_uncertain_team_does_not_forbid_a_join(team_of):
    linking = link(pair(), team_of, colours={2: FLAT})
    assert linking.players == {1: 1, 2: 1}
    assert linking.doubts == []


def test_a_gap_of_exactly_the_limit_is_joined():
    assert link(pair(gap_frames=20), {1: "red", 2: "red"}, max_gap_s=2.0).players == {1: 1, 2: 1}


def test_several_pieces_become_one_player_in_any_row_order():
    rows = (
        track(7, range(0, 10), 100.0)
        + track(3, range(12, 13), 105.0)  # a single frame
        + track(9, range(15, 25), 110.0)
        + track(1, range(28, 40), 115.0)
        + track(5, range(0, 40), 900.0)  # someone else, far away
    )
    team_of = dict.fromkeys([7, 3, 9, 1, 5], "red")
    # From 7 to 9 is possible too. A small margin keeps that rival from making a tie.
    expected = link(rows, team_of, tie_margin=0.02)
    assert expected.players == {7: 7, 3: 7, 9: 7, 1: 7, 5: 5}
    order = np.random.default_rng(0).permutation(len(rows))
    assert link(rows, team_of, order=order, tie_margin=0.02) == expected


OTHER = flat_colour(0, BINS // 2)


@pytest.mark.parametrize(
    ("rows", "team_of", "colours"),
    [
        pytest.param(pair(gap_frames=-3), {}, {}, id="they share time"),
        pytest.param(pair(gap_frames=0), {}, {}, id="they share one frame"),
        pytest.param(pair(gap_frames=21), {}, {}, id="the gap is too long"),
        pytest.param(pair(away=250), {}, {}, id="too far for the gap"),
        pytest.param(pair(), {2: "black"}, {}, id="teams differ"),
        pytest.param(pair(), {}, {1: OTHER, 2: flat_colour(BINS // 2, BINS)}, id="colours differ"),
    ],
)
def test_a_plain_refusal_joins_nothing_and_is_no_doubt(rows, team_of, colours):
    linking = link(rows, {1: "red", 2: "red"} | team_of, colours)
    assert linking.players == {1: 1, 2: 2}
    assert linking.doubts == []


@pytest.mark.parametrize("without", [1, 2])
def test_a_missing_colour_is_a_doubt(without):
    linking = link(pair(), {1: "red", 2: "red"}, {without: None})
    assert linking.players == {1: 1, 2: 2}
    assert doubts(linking) == [(1, 2, "no_colour")]


def test_a_tracklet_missing_from_the_colours_has_no_colour():
    assert doubts(link(pair(), {1: "red"})) == [(1, 2, "no_colour")]


def test_a_rival_without_colour_still_makes_a_tie():
    rows = pair() + track(3, range(14, 24), 90.0)
    linking = link(rows, dict.fromkeys([1, 2, 3], "red"), {3: None})
    assert linking.players == {1: 1, 2: 2, 3: 3}
    assert doubts(linking) == [(1, 2, "tie"), (1, 3, "no_colour")]


def test_a_chain_never_mixes_two_teams():
    rows = (
        track(1, range(0, 10), 100.0)
        + track(2, range(12, 32), 100.0)
        + track(3, range(34, 54), 100.0)
        + track(4, range(56, 76), 100.0)
    )
    # 1 and 2 are both red, so that join stays. Either of the other two may be the wrong one.
    linking = link(rows, {1: "red", 2: "red", 3: "uncertain", 4: "black"})
    assert linking.players == {1: 1, 2: 1, 3: 3, 4: 4}
    assert doubts(linking) == [(2, 3, "teams"), (3, 4, "teams")]


def test_red_uncertain_black_joins_none_of_the_three():
    rows = track(1, range(0, 10), 100.0) + track(2, range(12, 32), 100.0) + track(3, range(34, 44), 100.0)
    linking = link(rows, {1: "red", 2: "uncertain", 3: "black"})
    assert linking.players == {1: 1, 2: 2, 3: 3}
    assert doubts(linking) == [(1, 2, "teams"), (2, 3, "teams")]


ONE_END = track(1, range(0, 10), 100.0)
ONE_START = track(3, range(14, 24), 100.0)


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        pytest.param(
            ONE_END + track(2, range(14, 24), 110.0) + track(3, range(14, 24), 90.0),
            [(1, 2, "tie"), (1, 3, "tie")],
            id="two equal starts",
        ),
        pytest.param(
            track(1, range(0, 10), 110.0) + track(2, range(0, 10), 90.0) + ONE_START,
            [(1, 3, "tie"), (2, 3, "tie")],
            id="two equal ends",
        ),
        pytest.param(
            ONE_END + track(2, range(14, 24), 110.0) + track(3, range(14, 24), 70.0),
            [(1, 2, "tie"), (1, 3, "tie")],
            id="a bit better, but inside the margin",
        ),
    ],
)
def test_a_tie_joins_nothing(rows, expected):
    linking = link(rows, dict.fromkeys([1, 2, 3], "red"), tie_margin=0.2)
    assert linking.players == {1: 1, 2: 2, 3: 3}
    assert doubts(linking) == expected


def test_an_exact_tie_joins_nothing_even_without_a_margin():
    rows = ONE_END + track(2, range(14, 24), 110.0) + track(3, range(14, 24), 90.0)
    assert link(rows, dict.fromkeys([1, 2, 3], "red"), tie_margin=0).players == {1: 1, 2: 2, 3: 3}


def test_a_clear_winner_is_joined_and_leaves_no_doubt():
    rows = ONE_END + track(2, range(14, 24), 110.0) + track(3, range(14, 24), 250.0)
    linking = link(rows, dict.fromkeys([1, 2, 3], "red"), tie_margin=0.2)
    assert linking.players == {1: 1, 2: 1, 3: 3}
    assert linking.doubts == []


def test_no_tracklets_and_a_single_one():
    assert link([], {}).players == {}
    assert link(ONE_END, {1: "red"}).players == {1: 1}
