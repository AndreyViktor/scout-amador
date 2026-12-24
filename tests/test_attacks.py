"""Attack clips: the rule, detection on fewer frames, the cutter, and marking the goals."""

import json
import subprocess
import threading
import urllib.error
import urllib.request

import numpy as np
import pytest

from scout_amador.core.config import load_config
from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import table
from scout_amador.detection.base import Detections
from scout_amador.events.attacks import attack_clips, goal_visits
from scout_amador.pipeline import detect
from scout_amador.pipeline.attacks import attack_config, find_attacks, write_clips
from scout_amador.pipeline.dag import DEFAULT_STAGES
from scout_amador.pipeline.goals import open_goals
from scout_amador.pipeline.register import register
from scout_amador.pipeline.runner import latest_runs, run_pipeline
from scout_amador.pipeline.stage import read_table
from scout_amador.review.goal_marker.server import make_server
from scout_amador.video.encode import cut
from scout_amador.video.probe import probe
from scout_amador.video.reader import read_frames

LEFT, RIGHT = [[0, 0], [100, 0], [100, 500], [0, 500]], [[900, 0], [1000, 0], [1000, 500], [900, 500]]


def rule(**more):
    return load_config({"attacks": {"goals": {"left": LEFT, "right": RIGHT}, **more}}).attacks


def ball(*rows):
    """Rows of time, x, and optionally size and score. x None means the ball wasn't seen."""
    out = []
    for t, x, *rest in rows:
        size, score = (*rest, *(10.0, 0.5)[len(rest) :])
        seen = {"x": x, "y": 200.0, "size": size, "score": score, "source": "detector", "state": "detected"}
        nothing = dict.fromkeys(seen) | {"state": "unavailable"}
        out.append({"frame": round(t * 10), "time_s": t, **(nothing if x is None else seen)})
    return table("ball", out)


def near(goal_x, *times):
    return [(t, goal_x) for t in times]


def visits(*rows, **more):
    return [(v["goal"], v["start_s"], v["end_s"]) for v in goal_visits(ball(*rows), 1000, rule(**more))]


def test_a_ball_lost_for_a_moment_is_still_one_visit():
    assert visits((10, 50), (10.2, None), (10.4, 50), (12.4, 50)) == [("left", 10, 12.4)]


def test_a_longer_absence_makes_two_visits():
    rows = near(50, 10, 10.2, 10.4, 12.6, 12.8, 13)
    assert visits(*rows) == [("left", 10, 10.4), ("left", 12.6, 13)]


def test_too_few_sightings_and_midfield_balls_are_ignored():
    assert visits(*near(50, 10, 10.2), *near(500, 20, 20.2, 20.4, 20.6)) == []


def test_a_big_ball_is_close_to_the_camera_and_does_not_count():
    assert visits(*[(t, 950, 75) for t in (5, 5.2, 5.4)]) == []
    assert visits(*[(t, 950, 29) for t in (5, 5.2, 5.4)]) == [("right", 5, 5.4)]


def test_weak_sightings_do_not_count():
    assert visits(*[(t, 50, 10, 0.12) for t in (5, 5.2, 5.4)]) == []


def test_the_margin_reaches_just_outside_the_region():
    assert visits(*near(119, 5, 5.2, 5.4)) == [("left", 5, 5.4)]
    assert visits(*near(121, 5, 5.2, 5.4)) == []


def test_no_ball_at_all():
    assert visits((1, None), (2, None)) == []
    attacks, clips = attack_clips([], 60, rule())
    assert attacks.is_empty() and clips.is_empty()


def test_clips_stay_inside_the_game_and_overlaps_are_merged():
    rows = [*near(50, 1, 1.2, 1.4), *near(50, 30, 30.2, 30.4), *near(950, 36, 36.2, 36.4)]
    rows += near(50, 58, 58.2, 58.4)
    attacks, clips = attack_clips(goal_visits(ball(*rows), 1000, rule()), 60, rule())
    assert attacks["clip"].to_list() == [1, 2, 2, 3]
    assert [(round(a, 1), round(b, 1)) for a, b in clips.select("start_s", "end_s").rows()] == [
        (0, 4.4),
        (25, 39.4),
        (53, 60),
    ]
    assert clips["goals"].to_list() == ["left", "left-right", "left"]


@pytest.mark.parametrize("bad", [{"middle": LEFT}, {"left": LEFT[:2]}])
def test_wrong_goals_are_refused(bad):
    with pytest.raises(ScoutError):
        load_config({"attacks": {"goals": bad}})


# Detection on fewer frames. The test video has 25 frames at 10 fps, with a dot moving 8 px a frame.


class DotDetector:
    seen = 0

    def __call__(self, rgb):
        DotDetector.seen += 1
        x = 60 + 8 * round(rgb[10, 10].mean() / 10)
        return Detections(
            np.array([[x - 3.0, 116, x + 3, 124]]), np.ones(1), np.zeros(1, bool), np.ones(1, bool)
        )

    def describe(self):
        return {"model": "dot"}


@pytest.fixture
def game(video, tmp_path, monkeypatch):
    monkeypatch.setattr(detect, "make_detector", lambda *a: DotDetector())
    DotDetector.seen = 0
    return register(tmp_path / "data", "dot", video, "clip")


GOALS = {"right": [[180, 60], [260, 60], [260, 180], [180, 180]]}  # the dot is inside from 1.5 s
FAST = {"looks_per_second": 5, "max_ball_size": 0.05, "margin": 0, "before_s": 0.5, "after_s": 0.2}


def settings(**attacks):
    return load_config({"detect": {"chunk_seconds": 0.7}, "attacks": {"goals": GOALS, **FAST, **attacks}})


def quiet(_):
    pass


@pytest.mark.parametrize("motion", [True, False])
def test_fewer_frames_give_the_same_boxes_on_those_frames(game, motion):
    def candidates(every):
        c = load_config({"detect": {"every": every, "chunk_seconds": 0.7, "motion": {"enabled": motion}}})
        run_pipeline(DEFAULT_STAGES[:1], game, c)
        folder = latest_runs(game)["detect"]
        return read_table(folder, "frames"), read_table(folder, "ball_candidates")

    (_, every_frame), (frames, some) = candidates(1), candidates(3)
    assert frames["frame"].to_list() == list(range(0, 25, 3))
    assert some.equals(every_frame.filter(every_frame["frame"] % 3 == 0))
    assert some.filter(source="detector")["size"].unique().to_list() == [8]


def test_attacks_look_at_few_frames_and_leave_the_full_run_alone(game):
    run_pipeline(DEFAULT_STAGES, game, settings())
    full, DotDetector.seen = latest_runs(game), 0
    clips = find_attacks(game, settings(), quiet)
    assert DotDetector.seen == 13
    assert clips["goals"].to_list() == ["right"]
    assert clips["start_s"][0] == pytest.approx(1.1) and clips["end_s"][0] == pytest.approx(2.5)
    assert latest_runs(game) == full


class ThreeSingleLooks:
    """A ball in the goal on frames 0, 8 and 16 only: too far apart to link, close enough for one visit."""

    def __call__(self, rgb):
        n = round(rgb[10, 10].mean() / 10)
        if n not in (0, 8, 16):
            return Detections(np.zeros((0, 4)), np.zeros(0), np.zeros(0, bool), np.zeros(0, bool))
        x = 190 + 3 * n
        return Detections(
            np.array([[x - 3.0, 116, x + 3, 124]]), np.array([0.3]), np.zeros(1, bool), np.ones(1, bool)
        )

    def describe(self):
        return {"model": "three-looks"}


def test_a_short_visit_is_not_dropped_for_looking_less_often(game, monkeypatch):
    # Each look is worth 0.4: less than start_cost (0.5), more than its half, the price at every 2nd frame.
    monkeypatch.setattr(detect, "make_detector", lambda *a: ThreeSingleLooks())
    assert find_attacks(game, settings(), quiet)["goals"].to_list() == ["right"]


def test_the_price_of_a_start_follows_the_looks_per_second():
    def cost(looks, start_cost=0.5):
        c = load_config({"attacks": {"looks_per_second": looks}, "ball_path": {"start_cost": start_cost}})
        return attack_config(c, 30).ball_path.start_cost

    assert cost(5) == pytest.approx(0.5 / 6)
    assert cost(30) == cost(60) == 0.5
    assert cost(5, start_cost=0) == 0


def test_filled_positions_in_a_goal_are_not_sightings():
    guess = {"y": 200.0, "state": "inferred"}
    rows = [{"frame": n, "time_s": n / 10, "x": 50.0, **guess} for n in range(10)]
    assert goal_visits(table("ball", rows), 1000, rule()) == []


def test_goals_must_be_marked_before_anything_runs(game):
    with pytest.raises(ScoutError, match="mark-goals"):
        find_attacks(game, load_config(), quiet)
    assert DotDetector.seen == 0


def test_clips_are_cut_once_and_kept_in_line_with_the_settings(game):
    def attacks(**more):
        return write_clips(game, find_attacks(game, settings(**more), quiet), quiet)

    folder = game.attacks_dir
    assert attacks() == 1
    first = folder / "0001_00m01s_right.mp4"
    assert probe(first).frames == 14
    assert "0001_00m01s_right.mp4,1.1,2.5,right,1" in (folder / "attacks.csv").read_text()
    assert attacks() == 0

    first.unlink()
    assert attacks() == 1

    mine = folder / "my best goal.mp4"
    mine.write_bytes(b"kept")
    assert attacks(before_s=1.0) == 1  # starts at 0.6 s, so it has a new name
    assert sorted(p.name for p in folder.glob("*.mp4")) == ["0001_00m00s_right.mp4", mine.name]


def test_a_cut_starts_on_the_right_frame_and_keeps_the_sound(video, tmp_path):
    with_sound, out = tmp_path / "sound.mp4", tmp_path / "out" / "cut.mp4"
    tone = ["-f", "lavfi", "-i", "sine=duration=2.5"]
    make = ["ffmpeg", "-loglevel", "error", "-i", str(video), *tone, "-pix_fmt", "yuv420p", str(with_sound)]
    subprocess.run(make, check=True)
    cut(with_sound, out, 0.7, 1.9)
    levels = [image[10:30, 10:30].mean() / 10 for _, image in read_frames(out)]
    assert levels == pytest.approx(range(7, 19), abs=0.45)
    kinds = ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(out)]
    assert subprocess.run(kinds, capture_output=True, text=True).stdout.split() == ["video", "audio"]


def test_marking_goals_saves_them_and_refuses_bad_ones(game):
    (game.dir / "config.yaml").write_text("# my notes\nteams:\n  names: [blue, yellow]\n")
    server = make_server(open_goals(game, load_config(), 1.0), 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def call(path, data=None, **headers):
        body = None if data is None else json.dumps(data).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(base + path, body, headers)) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    ok = {"left": [[0, 0], [50, 0], [50, 90.5]], "right": [[200, 0], [320, 0], [320, 240]]}
    try:
        assert b"Mark the goals" in call("/")[1]
        assert call("/image.jpg")[1][:2] == b"\xff\xd8"
        assert json.loads(call("/api/data")[1]) == {"game": "dot", "width": 320, "height": 240, "goals": {}}
        for bad in (
            [],
            {"left": ok["left"]},
            ok | {"left": [[0, 0]]},
            ok | {"left": [[0, 0], [1, 1], [999, 1]]},
        ):
            assert call("/api/goals", bad)[0] == 400
        assert call("/api/goals", ok, Origin="http://evil.example")[0] == 403
        assert not game.goals_path.exists()
        assert call("/api/goals", ok, Origin=base)[0] == 200
    finally:
        server.shutdown()
        server.server_close()
    loaded = load_config(game.config_path, game.goals_path)
    assert loaded.attacks.goals["left"] == [(0, 0), (50, 0), (50, 90.5)]
    assert loaded.teams.names == ["blue", "yellow"]
    assert "# my notes" in game.config_path.read_text()
