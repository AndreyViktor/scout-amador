"""`scout moments`: the moments of a game to label, cut as clips (T109).

The game here is made up: 2027-01-04, 32 s at 30 fps, with a registry written by hand. The moments are
worked out by hand from the rule in the plan: the middle of each of as many equal parts as there are moments.
"""

import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest
from typer.testing import CliRunner

from scout_amador.pipeline.register import register
from scout_amador.storage.games import GameFile, RegisteredGame, Registry
from scout_amador.storage.workspace import Workspace, fingerprint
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
