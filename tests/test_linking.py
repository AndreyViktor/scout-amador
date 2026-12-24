import numpy as np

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
