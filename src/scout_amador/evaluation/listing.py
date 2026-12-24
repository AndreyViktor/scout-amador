"""Read a CSV that a person writes by hand. A mistake is refused with its line number, never skipped."""

import csv
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

from scout_amador.core.errors import ScoutError


def read_rows[T](
    path: Path, columns: Sequence[str], parse: Callable[[dict[str, str]], T], what: str
) -> list[T]:
    """Each row as `parse` returns it. Stops at the first row where `parse` raises a ValueError.

    Extra columns are passed on too, and a short row lacks its last ones. `what` names the rows, for the error
    when there are none.
    """
    rows = []
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            header = next(_cells(path, 1, f.readline()), [])
            if not set(columns) <= set(header):
                needed = f"{', '.join(columns[:-1])} and {columns[-1]}"
                raise ScoutError(f"{path} needs the columns {needed}, separated by commas")
            for number, line in enumerate(f, 2):
                for cells in _cells(path, number, line):
                    try:
                        rows.append(parse(dict(zip(header, cells, strict=False))))
                    except ValueError as e:
                        raise ScoutError(f"{path}, line {number}: {e}") from None
    except (OSError, UnicodeDecodeError) as e:
        raise ScoutError(f"cannot read the list {path}: {e}") from e
    if not rows:
        raise ScoutError(f"{path} has no {what}")
    return rows


def _cells(path: Path, number: int, line: str) -> Iterator[list[str]]:
    """One line's cells, or nothing if it is blank. Alone, so an open quote can't take in the rows below."""
    try:
        yield from filter(None, csv.reader([line], strict=True))
    except csv.Error as e:
        problem = "a quote must close on its own line, right before a comma or the end"
        raise ScoutError(f"{path}, line {number}: {problem} ({e})") from e
