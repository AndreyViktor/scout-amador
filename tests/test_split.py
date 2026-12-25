"""`scout games split`: every game in incoming/ gets a place, and the same games always get the same places.

The games here are made up, so their places say nothing about the real split. The places are worked out
by hand from the SHA-256 of each id, with the defaults of configs/default.yaml (5 tune, 5 holdout, the rest
train). The real dates are left out on purpose: the repo never says which real games are holdout or tune.
"""

import json
from pathlib import Path

from typer.testing import CliRunner

# Thirteen made-up games. Ordered by the SHA-256 of their id, the first five are holdout,
# the next five tune, and the last three train.
GAMES = [f"2027-01-{day:02d}" for day in range(1, 14)]
PLACES = {
    "2027-01-11": "holdout",
    "2027-01-07": "holdout",
    "2027-01-02": "holdout",
    "2027-01-09": "holdout",
    "2027-01-13": "holdout",
    "2027-01-01": "tune",
    "2027-01-06": "tune",
    "2027-01-05": "tune",
    "2027-01-08": "tune",
    "2027-01-12": "tune",
    "2027-01-04": "train",
    "2027-01-03": "train",
    "2027-01-10": "train",
}


def test_one_command_gives_every_game_its_place(tmp_path: Path, monkeypatch):
    from scout_amador.cli.main import app

    for game in GAMES:
        folder = tmp_path / "incoming" / game
        folder.mkdir(parents=True)
        (folder / "GOPR0001.MP4").write_bytes(f"video of {game}".encode())
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))

    result = CliRunner().invoke(app, ["games", "split"])

    assert result.exit_code == 0, f"scout games split exited {result.exit_code}: {result.output!r}"
    registry = json.loads((tmp_path / "registry.json").read_text())
    places = {game["id"]: game["place"] for game in registry["games"]}
    assert places == PLACES
