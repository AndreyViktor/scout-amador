"""Append-only log of what people changed (ADR-005): the audit trail, and future training data."""

import json
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path


def append(log: Path, kind: str, changes: Iterable[dict]) -> int:
    """Add one line per change. Existing lines are never rewritten."""
    now = datetime.now(UTC).isoformat(timespec="seconds")
    lines = [json.dumps({"at": now, "kind": kind, **c}, ensure_ascii=False) for c in changes]
    if lines:
        with open(log, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return len(lines)


def read(log: Path) -> list[dict]:
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line]
