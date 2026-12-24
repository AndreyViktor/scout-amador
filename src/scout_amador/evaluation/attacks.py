"""Score attack clips against a list of a game's goals and shots, written down by a person."""

import csv
import re
from pathlib import Path

from scout_amador.core.errors import ScoutError

#: As in the clip labels, a shot is one that wasn't a goal.
TYPES = ("goal", "shot")
_TIME = re.compile(r"(?:([0-9]+):(?=[0-9]{2}:))?([0-9]+):([0-5][0-9])")


def read_known(path: Path, length_s: float) -> list[dict]:
    """The list's rows, with `time` as written, `time_s` and `type`. Stops at the first bad line."""
    rows = []
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            if not {"time", "type"} <= set(reader.fieldnames or []):
                raise ScoutError(f"{path} needs the columns time and type, separated by commas")
            for row in reader:
                try:
                    rows.append(_known(row, length_s))
                except ValueError as e:
                    raise ScoutError(f"{path}, line {reader.line_num}: {e}") from None
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise ScoutError(f"cannot read the list {path}: {e}") from e
    if not rows:
        raise ScoutError(f"{path} has no goals or shots")
    return rows


def _known(row: dict, length_s: float) -> dict:
    time, kind = (row["time"] or "").strip(), (row["type"] or "").strip().lower()
    time_s = _seconds(time)
    if time_s is None:
        raise ValueError(f"the time {time!r} must look like 5:57 or 1:05:57")
    if time_s > length_s:
        raise ValueError(f"the time {time} is after the end of the game, {length_s / 60:.1f} minutes long")
    if kind not in TYPES:
        raise ValueError(f"the type {kind!r} isn't one of: {', '.join(TYPES)}")
    return {"time": time, "time_s": time_s, "type": kind}


def _seconds(text: str) -> int | None:
    found = _TIME.fullmatch(text)
    if not found:
        return None
    hours, minutes, seconds = (int(part or 0) for part in found.groups())
    if found[1] and minutes > 59:
        return None
    return 3600 * hours + 60 * minutes + seconds


def match_clips(known: list[dict], clips: list[dict], near_s: float) -> list[dict]:
    """Each known row with its nearest clip: `result` is yes (inside it), near (within near_s) or no."""
    return [{**k, **_match(k["time_s"], clips, near_s)} for k in known]


def _match(time_s: float, clips: list[dict], near_s: float) -> dict:
    def away(clip: dict) -> float:
        # Rounded, so that 351.8 - 342 is 9.8 and not a hair more.
        return round(max(clip["start_s"] - time_s, time_s - clip["end_s"], 0.0), 3)

    nearest = min(clips, key=away, default=None)
    if nearest is None or away(nearest) > near_s:
        return {"result": "no", "file": None, "away_s": None}
    away_s = away(nearest)
    return {"result": "near" if away_s else "yes", "file": nearest["file"], "away_s": away_s}
