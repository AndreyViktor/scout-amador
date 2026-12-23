"""Local web server behind the ball label tool. The page itself is ui.html."""

import re
import threading
from collections.abc import Callable
from http.server import ThreadingHTTPServer
from pathlib import Path

from scout_amador.core.types import LabelStatus, Visibility

from .. import corrections
from ..local_server import LocalHandler

UI = Path(__file__).with_name("ui.html")
FIELDS = ("frame", "time_s", "x", "y", "visibility", "status", "source")


class LabelSession:
    """The labels being edited. Every change is saved and logged at once."""

    def __init__(
        self,
        labels: list[dict],
        static: dict,
        save: Callable[[list[dict]], None],
        log: Path,
        frames_dir: Path,
    ):
        self.labels, self.static, self.frames_dir = labels, static, frames_dir
        self._save, self._log, self._lock = save, log, threading.Lock()

    def payload(self) -> dict:
        with self._lock:
            return {**self.static, "labels": self.labels}

    def update(self, new: object) -> int:
        """Replace the labels, log what changed, and return the number of changed frames."""
        clean = self._check(new)
        with self._lock:
            changes = [
                {"frame": a["frame"], "before": a, "after": b}
                for a, b in zip(self.labels, clean, strict=True)
                if a != b
            ]
            if changes:
                self._save(clean)
                corrections.append(self._log, "ball_label", changes)
                self.labels = clean
            return len(changes)

    def _check(self, new: object) -> list[dict]:
        if not isinstance(new, list) or len(new) != len(self.labels):
            raise ValueError(f"expected one label for each of the {len(self.labels)} frames")
        clean = []
        for old, r in zip(self.labels, new, strict=True):
            if not isinstance(r, dict) or r.get("frame") != old["frame"]:
                raise ValueError(f"expected frame {old['frame']}")
            row = {k: r.get(k) for k in FIELDS}
            row["time_s"] = old["time_s"]
            for k in ("x", "y"):
                row[k] = "" if row[k] in ("", None) else float(row[k])
            if (row["x"] == "") != (row["y"] == ""):
                raise ValueError(f"frame {row['frame']}: x and y must be given together")
            row["visibility"] = Visibility(row["visibility"]).value
            row["status"] = LabelStatus(row["status"]).value
            row["source"] = str(row["source"] or "")
            clean.append(row)
        return clean


def make_server(session: LabelSession, port: int) -> ThreadingHTTPServer:
    class Handler(LocalHandler):
        def do_GET(self) -> None:
            if not self.local():
                return self.reply(403, b"forbidden", "text/plain")
            if self.path in ("/", "/index.html"):
                return self.reply(200, UI.read_bytes(), "text/html; charset=utf-8")
            if self.path == "/api/data":
                return self.reply_json(200, session.payload())
            m = re.fullmatch(r"/frames/(\d+)\.jpg", self.path)
            image = session.frames_dir / f"{int(m[1])}.jpg" if m else None
            if image and image.exists():
                return self.reply(200, image.read_bytes(), "image/jpeg", "max-age=3600")
            return self.reply(404, b"not found", "text/plain")

        def do_POST(self) -> None:
            if not self.local():
                return self.reply(403, b"forbidden", "text/plain")
            if self.path != "/api/labels":
                return self.reply(404, b"not found", "text/plain")
            try:
                changed = session.update(self.read_json())
            except (ValueError, TypeError) as e:
                return self.reply_json(400, {"error": str(e)})
            return self.reply_json(200, {"ok": True, "changed": changed})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
