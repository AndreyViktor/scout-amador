from scout_amador.core.config import load_config
from scout_amador.core.schemas import table
from scout_amador.core.types import State


def boxes(tracklet_id, frames):
    # One box per frame, at 10 looks a second. The det_id is the frame, so the votes below can name frames.
    return [
        {
            "frame": f,
            "time_s": f / 10,
            "tracklet_id": tracklet_id,
            "det_id": f,
            "x1": 80.0,
            "y1": 200.0,
            "x2": 120.0,
            "y2": 300.0,
            "foot_x": 100.0,
            "foot_y": 300.0,
            "score": 0.9,
            "state": State.DETECTED.value,
        }
        for f in frames
    ]


def votes(*runs):
    # Each run is (frames, team): every frame in it gets a vote for that team.
    return {f: team for frames, team in runs for f in frames}


def test_a_tracklet_is_cut_where_the_shirt_changes_colour_for_good():
    # Imported inside the test: the module does not exist yet, and pytest should name this test.
    from scout_amador.tracking.cuts import cut_tracklets

    # The hand example of T216: at 10 looks a second, each side of a cut needs 5 votes.
    # 1 turns from red to blue for good at frame 20. 2 is blue for only 5 frames. 7 stays red.
    tracklets = table(
        "tracklets",
        boxes(1, range(0, 40)) + boxes(2, range(100, 145)) + boxes(7, range(200, 240)),
    )
    team_votes = votes(
        (range(0, 20), "red"),
        (range(20, 40), "blue"),
        (range(100, 120), "red"),
        (range(120, 125), "blue"),
        (range(125, 145), "red"),
        (range(200, 240), "red"),
    )

    result, cuts = cut_tracklets(tracklets, team_votes, 10, load_config().cuts)

    # Only tracklet 1 is cut. Its second part is the first number above every old one, 8.
    assert cuts.rows(named=True) == [{"time_s": 2.0, "from_tracklet": 1, "to_tracklet": 8}]
    number_of_frame = dict(zip(result["frame"].to_list(), result["tracklet_id"].to_list(), strict=True))
    assert number_of_frame[19] == 1
    assert number_of_frame[20] == 8
    assert number_of_frame[124] == 2
    assert number_of_frame[200] == 7
