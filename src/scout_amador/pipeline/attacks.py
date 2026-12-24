"""Find attacks in a game and cut a clip of each one."""

import csv
import json
from collections.abc import Callable

import polars as pl

from scout_amador.core.config import EngineConfig
from scout_amador.core.errors import ScoutError
from scout_amador.storage.workspace import Workspace
from scout_amador.video.encode import cut

from .dag import ATTACK_STAGES
from .runner import run_pipeline
from .stage import read_table

RECORD = "latest-attacks"


def attack_config(config: EngineConfig, fps: float) -> EngineConfig:
    """The same settings, looking for the ball a few times a second and without motion candidates.

    A sighting earns its score once per look, but starting a path has one price, set for every frame. So the
    price is divided by the frames stepped over, or a short visit to a goal couldn't pay for it.
    """
    every = max(1, round(fps / config.attacks.looks_per_second))
    motion = config.detect.motion.model_copy(update={"enabled": False})
    detect = config.detect.model_copy(update={"every": every, "motion": motion})
    path = config.ball_path.model_copy(update={"start_cost": config.ball_path.start_cost / every})
    return config.model_copy(update={"detect": detect, "ball_path": path})


def clip_name(clip: dict) -> str:
    minutes, seconds = divmod(int(clip["start_s"]), 60)
    return f"{clip['clip']:04d}_{minutes:02d}m{seconds:02d}s_{clip['goals']}.mp4"


def find_attacks(ws: Workspace, config: EngineConfig, say: Callable[[str], None]) -> pl.DataFrame:
    if not config.attacks.goals:  # said now, not after an hour of detection
        raise ScoutError(f"no goals marked; use `scout mark-goals {ws.id}`")
    done = run_pipeline(ATTACK_STAGES, ws, attack_config(config, ws.info.fps), say, RECORD)
    return read_table(done["attacks"].dir, "attack_clips")


def write_clips(ws: Workspace, clips: pl.DataFrame, say: Callable[[str], None]) -> int:
    """Bring attacks/ in line with the table, and return how many clips were cut.

    made.json lists the clips this tool cut and their times. Only those are ever replaced or removed.
    """
    folder, wanted = ws.attacks_dir, {clip_name(c): c for c in clips.iter_rows(named=True)}
    log = folder / "made.json"
    made: dict[str, list[float]] = json.loads(log.read_text()) if log.exists() else {}
    folder.mkdir(exist_ok=True)

    def save() -> None:
        tmp = log.with_suffix(".tmp")
        tmp.write_text(json.dumps(made, indent=1) + "\n")
        tmp.replace(log)

    for name in [n for n in made if n not in wanted]:
        (folder / name).unlink(missing_ok=True)
        del made[name]
    save()
    todo = {
        name: c
        for name, c in wanted.items()
        if made.get(name) != [c["start_s"], c["end_s"]] or not (folder / name).exists()
    }
    for i, (name, c) in enumerate(todo.items(), 1):
        cut(ws.videos(), folder / name, c["start_s"], c["end_s"])
        made[name] = [c["start_s"], c["end_s"]]
        save()
        say(f"  clip {i}/{len(todo)}: {name}")
    with open(folder / "attacks.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["file", "start_s", "end_s", "goals", "attacks"])
        for name, c in wanted.items():
            out.writerow([name, round(c["start_s"], 1), round(c["end_s"], 1), c["goals"], c["attacks"]])
    return len(todo)
