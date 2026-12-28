"""`scout moments`: the moments of a game to label, cut as clips (T109).

The game here is made up: 2027-01-04, 32 s at 30 fps, with a registry written by hand. The moments are
worked out by hand from the rule in the plan: the middle of each of as many equal parts as there are moments.
"""

import subprocess
from itertools import pairwise
from pathlib import Path

import cv2
import numpy as np
import pytest
from typer.testing import CliRunner

from scout_amador.core.config import load_config
from scout_amador.core.errors import ScoutError
from scout_amador.pipeline.clip import cut_clip
from scout_amador.pipeline.register import register
from scout_amador.storage.games import GameFile, RegisteredGame, Registry
from scout_amador.storage.workspace import CutFrom, GameInfo, SourceFile, Workspace, fingerprint
from scout_amador.video.encode import frame_at
from scout_amador.video.reader import read_frames

GAME = "2027-01-04"
FRAMES = 960  # 32 s at 30 fps


def ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-loglevel", "error", *map(str, args)], check=True)


def numbered(path: Path, rate: str, frames: int) -> Path:
    """A video whose pictures show their own number: ten blocks, one per bit, white for 1."""
    plain = path.with_name("plain.avi")
    writer = cv2.VideoWriter(str(plain), cv2.VideoWriter_fourcc(*"MJPG"), 30, (160, 32))
    for n in range(frames):
        bits = np.array([n >> b & 1 for b in range(10)], np.uint8) * 255
        writer.write(cv2.cvtColor(np.tile(np.repeat(bits, 16), (32, 1)), cv2.COLOR_GRAY2BGR))
    writer.release()
    codec = ["mjpeg"] if path.suffix == ".avi" else ["libx264", "-pix_fmt", "yuv420p"]
    ffmpeg("-r", rate, "-i", plain, "-c:v", *codec, path)
    return path


def numbers(ws: Workspace) -> list[int]:
    pictures = (
        image[8:24].mean(axis=(0, 2)).reshape(10, 16)[:, 4:12] for _, image in read_frames(ws.videos())
    )
    return [sum(1 << b for b, block in enumerate(p) if block.mean() > 127) for p in pictures]


def game_in(data: Path, place: str) -> None:
    """The made-up game, added as a game with its one file, and a registry that gives it `place`."""
    video = numbered(data.parent / "game.avi", "30", FRAMES)
    register(data, GAME, video, "game")
    file = GameFile(path=f"incoming/{GAME}/GOPR0001.MP4", fingerprint=fingerprint(video))
    Registry(games=[RegisteredGame(id=GAME, place=place, files=[file])]).save(data)


def clips_of_game(data: Path) -> list[Workspace]:
    return [Workspace.open(data, i) for i in sorted(Workspace.ids(data)) if i != GAME]


def test_a_train_game_gives_four_one_second_bursts(tmp_path, monkeypatch):
    from scout_amador.cli.main import app

    data = tmp_path / "data"
    game_in(data, "train")
    monkeypatch.setenv("SCOUT_DATA", str(data))

    result = CliRunner().invoke(app, ["moments", GAME])

    assert result.exit_code == 0, result.output
    clips = clips_of_game(data)
    assert [c.id for c in clips] == [f"{GAME}-{first:06d}" for first in (105, 345, 585, 825)]
    assert all(c.info.frames == 30 for c in clips)
    assert numbers(clips[0]) == list(range(105, 135))
    assert all(c.id in result.output for c in clips)
    assert f"{GAME} is train: 4 clips of 1 s, 4 new" in result.output


@pytest.mark.parametrize("place", ["tune", "holdout"])
def test_a_tune_or_holdout_game_gives_two_fifteen_second_clips(tmp_path, monkeypatch, place):
    from scout_amador.cli.main import app

    data = tmp_path / "data"
    game_in(data, place)
    monkeypatch.setenv("SCOUT_DATA", str(data))

    result = CliRunner().invoke(app, ["moments", GAME])

    assert result.exit_code == 0, result.output
    clips = clips_of_game(data)
    assert [c.id for c in clips] == [f"{GAME}-{first:06d}" for first in (15, 495)]
    assert all(c.info.frames == 450 for c in clips)
    assert numbers(clips[1])[:3] == [495, 496, 497]


# The choice alone, without a video


@pytest.mark.parametrize("fps", [10.0, 25.0, 30000 / 1001, 30.0, 60000 / 1001, 120.0])
@pytest.mark.parametrize(("count", "seconds"), [(1, 1.0), (2, 15.0), (3, 0.5), (4, 1.0), (7, 1.01)])
def test_each_moment_is_in_its_own_part_of_the_game(fps, count, seconds):
    from scout_amador.pipeline.moments import choose_moments

    length = frame_at(round(seconds * 30) / 30, fps)  # what cutting the clip reads
    shortest = length * count
    for frames in [*range(shortest, shortest + 3 * count), 91_992, 200_003]:
        firsts = choose_moments(frames, fps, count, seconds)
        assert len(firsts) == count
        for i, first in enumerate(firsts):
            assert i * frames / count - 1 <= first  # to the frame, as parts needn't be whole frames
            assert first + length <= (i + 1) * frames / count + 1
        assert firsts[0] >= 0
        assert all(b - a >= length for a, b in pairwise(firsts))
        assert firsts[-1] + length <= frames


def test_a_real_length_gives_the_moments_worked_out_in_the_plan():
    from scout_amador.pipeline.moments import choose_moments

    assert choose_moments(91_992, 30000 / 1001, 4, 1.0) == [11484, 34482, 57480, 80478]
    assert choose_moments(91_992, 30000 / 1001, 2, 15.0) == [22773, 68769]


def test_a_game_one_frame_too_short_is_refused():
    from scout_amador.pipeline.moments import choose_moments

    assert choose_moments(120, 30.0, 4, 1.0) == [0, 30, 60, 90]  # they touch
    with pytest.raises(ScoutError, match="too short"):
        choose_moments(119, 30.0, 4, 1.0)


@pytest.mark.parametrize("bad", [{"bursts": 0}, {"clips": 0}, {"burst_s": 0}, {"clip_s": float("inf")}])
def test_wrong_amounts_are_refused(bad):
    with pytest.raises(ScoutError):
        load_config({"moments": bad})


# Cutting them


def contents(data: Path) -> dict[str, tuple[bytes, int]]:
    files = (p for p in data.rglob("*") if p.is_file())
    return {str(p.relative_to(data)): (p.read_bytes(), p.stat().st_mtime_ns) for p in files}


def test_a_second_run_changes_nothing_and_a_lost_clip_is_cut_again(tmp_path):
    from scout_amador.pipeline.moments import cut_moments

    data, config = tmp_path / "data", load_config().moments
    game_in(data, "train")
    ids = [c.id for c in cut_moments(data, GAME, config)]
    before = contents(data)

    said = []
    assert [c.id for c in cut_moments(data, GAME, config, said.append)] == ids
    assert contents(data) == before
    assert "4 clips of 1 s, 0 new" in said[-1]

    # As an interrupted run leaves it: a folder without game.json.
    lost = data / "games" / ids[2]
    (lost / "game.json").unlink()
    said.clear()
    assert [c.id for c in cut_moments(data, GAME, config, said.append)] == ids
    after = contents(data)
    mine = f"games/{ids[2]}/"
    assert {k: v for k, v in after.items() if not k.startswith(mine)} == {
        k: v for k, v in before.items() if not k.startswith(mine)
    }
    assert numbers(Workspace.open(data, ids[2])) == list(range(585, 615))
    assert [line.split()[-1] == "cut" for line in said[:4]] == [False, False, True, False]


def test_a_moment_already_cut_by_hand_is_kept(tmp_path):
    from scout_amador.pipeline.moments import cut_moments

    data = tmp_path / "data"
    game_in(data, "train")
    by_hand = cut_clip(data, GAME, 345 / 30, 1.0)
    before = contents(by_hand.dir)

    assert by_hand.id in [c.id for c in cut_moments(data, GAME, load_config().moments)]
    assert contents(by_hand.dir) == before


def test_only_the_length_of_the_game_counts(tmp_path):
    """Another picture, settings, goals and runs, in another data folder: the same first frames."""
    from scout_amador.pipeline.moments import cut_moments

    plain, other = tmp_path / "a" / "data", tmp_path / "b" / "data"
    config = load_config().moments
    plain.parent.mkdir()
    other.parent.mkdir()
    game_in(plain, "train")

    video = other.parent / "ball.avi"
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=160x32:rate=30", "-frames:v", FRAMES, "-c:v", "mjpeg", video)
    ws = register(other, GAME, video, "game")
    file = GameFile(path="incoming/other.MP4", fingerprint=fingerprint(video))
    Registry(games=[RegisteredGame(id=GAME, place="train", files=[file])]).save(other)
    (ws.dir / "config.yaml").write_text("moments: {bursts: 1, burst_s: 2.0}\n")
    ws.goals_path.write_text("attacks: {goals: {left: [[0, 0], [9, 0], [9, 9]]}}\n")
    ws.runs_dir.mkdir()
    (ws.runs_dir / "latest.json").write_text("{}")

    assert ws.info.files[0].fingerprint != Workspace.open(plain, GAME).info.files[0].fingerprint
    assert [c.id for c in cut_moments(plain, GAME, config)] == [
        c.id for c in cut_moments(other, GAME, config)
    ]


def test_moments_are_spread_over_all_the_files_of_a_game(tmp_path):
    from scout_amador.pipeline.moments import cut_moments

    data = tmp_path / "data"
    whole = numbered(tmp_path / "whole.avi", "30", 240)
    first, second = tmp_path / "first.avi", tmp_path / "second.avi"
    ffmpeg("-i", whole, "-c", "copy", "-frames:v", 150, first)
    ffmpeg("-ss", 5, "-i", whole, "-c", "copy", second)
    assert register(data, GAME, [first, second], "game").info.frames == 240
    files = [GameFile(path=p.name, fingerprint=fingerprint(p)) for p in (first, second)]
    Registry(games=[RegisteredGame(id=GAME, place="train", files=files)]).save(data)

    clips = cut_moments(data, GAME, load_config().moments)

    assert [numbers(c)[0] for c in clips] == [15, 75, 135, 195]
    assert numbers(clips[2]) == list(range(135, 165))  # over the join at 150


# What is refused, before the video is opened. So the games here have no video.


def bare(root: Path, name: str, prints: list[str], frames: int = FRAMES, cut_from: CutFrom | None = None):
    ws = Workspace(root, name)
    each = frames // len(prints)
    files = [SourceFile(path=f"{p}.mp4", frames=each, fingerprint=p) for p in prints]
    kind = "clip" if cut_from else "game"
    ws.create(GameInfo(id=name, kind=kind, fps=30, width=160, height=32, files=files, cut_from=cut_from))
    return ws


def registry_in(root: Path, prints: list[str]) -> None:
    files = [GameFile(path=f"incoming/{GAME}/{p}.MP4", fingerprint=p) for p in prints]
    Registry(games=[RegisteredGame(id=GAME, place="train", files=files)]).save(root)


def _part(root):
    bare(root, f"{GAME}-part1", ["one"])
    return f"{GAME}-part1"


def _clip(root):
    bare(root, f"{GAME}-000105", ["cut"], 30, CutFrom(game=GAME, start_s=3.5))
    return f"{GAME}-000105"


def _no_registry(root):
    Registry.path(root).unlink()
    bare(root, GAME, ["one", "two"])


def _taken(frames=30, game=GAME, start_s=11.5):
    def make(root):
        bare(root, GAME, ["one", "two"])
        bare(root, f"{GAME}-000345", ["cut"], frames, CutFrom(game=game, start_s=start_s))

    return make


@pytest.mark.parametrize(
    ("make", "reason"),
    [
        (_no_registry, "no game registry"),
        (_part, "isn't a game in the registry"),
        (_clip, "isn't a game in the registry"),
        (lambda root: bare(root, GAME, ["one", "else"]), "not a video of .*else.mp4"),
        (lambda root: bare(root, GAME, ["two", "one"]), "playing order: add them as one.MP4, two.MP4"),
        (lambda root: bare(root, GAME, ["one", "two"], 100), "too short"),
        (_taken(frames=60), "already exists"),
        (_taken(game="friday"), "already exists"),
        (_taken(start_s=11.0), "already exists"),
    ],
    ids=["no registry", "part", "clip", "other video", "order", "short", "length", "other game", "start"],
)
def test_what_is_refused_cuts_nothing(tmp_path, make, reason):
    from scout_amador.pipeline.moments import cut_moments

    registry_in(tmp_path, ["one", "two"])
    name = make(tmp_path)
    before = contents(tmp_path)

    with pytest.raises(ScoutError, match=reason):
        cut_moments(tmp_path, name if isinstance(name, str) else GAME, load_config().moments)
    assert contents(tmp_path) == before


def test_a_game_without_one_of_its_files_goes_on_and_names_it(tmp_path):
    from scout_amador.pipeline.moments import cut_moments

    data = tmp_path / "data"
    game_in(data, "train")
    registry = Registry.load(data)
    broken = GameFile(path=f"incoming/{GAME}/GO010001.MP4", fingerprint="broken")
    game = registry.games[0].model_copy(update={"files": [*registry.games[0].files, broken]})
    Registry(games=[game]).save(data)

    said = []
    assert len(cut_moments(data, GAME, load_config().moments, said.append)) == 4
    assert broken.path in said[0]


def test_a_replaced_file_is_not_called_missing(tmp_path):
    from scout_amador.pipeline.moments import cut_moments

    data = tmp_path / "data"
    game_in(data, "train")
    registry = Registry.load(data)
    file = registry.games[0].files[0]
    earlier = GameFile(path=file.path, fingerprint="earlier")  # as split keeps it
    game = registry.games[0].model_copy(update={"files": [file, earlier]})
    Registry(games=[game]).save(data)

    said = []
    assert len(cut_moments(data, GAME, load_config().moments, said.append)) == 4
    assert file.path not in "\n".join(said)
