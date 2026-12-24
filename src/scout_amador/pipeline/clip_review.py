"""Prepare a game's attack clips for the review page, and save the labels a person gives them."""

import csv
from pathlib import Path

from scout_amador.core.errors import ScoutError
from scout_amador.review.clip_review.server import LABELS, ClipSession
from scout_amador.storage.workspace import Workspace

COLUMNS = ["file", "start_s", "end_s", "label", "draft"]


def clip_rows(path: Path, needed: set[str]) -> list[dict]:
    """The rows of a CSV about clips, with their times as numbers. No rows if the file isn't there."""
    if not path.exists():
        return []
    rows = []
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        if not needed <= set(reader.fieldnames or []):
            raise ScoutError(f"{path} needs the columns {', '.join(sorted(needed))}")
        for row in reader:
            where = f"{path}, line {reader.line_num}"
            try:
                row["start_s"], row["end_s"] = float(row["start_s"]), float(row["end_s"])
            except (TypeError, ValueError):
                raise ScoutError(f"{where}: start_s and end_s must be seconds, such as 12.5") from None
            if "label" in needed and row["label"] not in LABELS:
                raise ScoutError(f"{where}: the label {row['label']!r} isn't one of: {', '.join(LABELS)}")
            rows.append(row)
    return rows


def _key(row: dict) -> tuple[float, float]:
    """A clip is known by its times: its name holds a number that changes when earlier clips come or go."""
    return row["start_s"], row["end_s"]


def open_clips(ws: Workspace) -> ClipSession:
    listed = clip_rows(ws.attacks_dir / "attacks.csv", {"file", "start_s", "end_s"})
    if not listed:
        raise ScoutError(f"no attack clips; run `scout attacks {ws.id}` first")
    drafts = {_key(r): r for r in clip_rows(ws.clip_draft_path, {"file", "start_s", "end_s", "label"})}
    labels = {_key(r): r for r in clip_rows(ws.clip_labels_path, set(COLUMNS))}
    clips = []
    for row in listed:
        draft, given = drafts.get(_key(row), {}), labels.get(_key(row), {})
        if given:
            given["file"] = row["file"]  # so the next save writes the name the clip has now
        clips.append(
            {
                "file": row["file"],
                "start_s": row["start_s"],
                "end_s": row["end_s"],
                "draft": draft.get("label"),
                "sure": draft.get("sure") == "yes",
                "note": draft.get("note") or "",
                "label": given.get("label"),
            }
        )

    def save(clip: dict, label: str) -> None:
        labels[_key(clip)] = {c: clip[c] for c in COLUMNS if c != "label"} | {"label": label}
        tmp = ws.clip_labels_path.with_suffix(".tmp")
        with open(tmp, "w", newline="") as f:
            out = csv.DictWriter(f, COLUMNS)
            out.writeheader()
            out.writerows(sorted(labels.values(), key=_key))
        tmp.replace(ws.clip_labels_path)

    return ClipSession(ws.id, ws.attacks_dir, clips, save, ws.corrections_path)
