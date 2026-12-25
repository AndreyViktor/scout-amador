"""Local web server behind the page for labelling attack clips. The page itself is ui.html."""

import threading
from collections.abc import Callable
from http.server import ThreadingHTTPServer
from pathlib import Path

from scout_amador.core.errors import ScoutError

from .. import corrections
from ..local_server import LocalHandler

UI = Path(__file__).with_name("ui.html")
LABELS = ("goal", "shot", "defense", "out", "nothing", "unsure")


class ClipSession:
    """The clips of one game, with their drafts and labels. Every change is saved and logged at once."""

    def __init__(
        self, game: str, folder: Path, clips: list[dict], save: Callable[[dict, str], None], log: Path
    ):
        self.game, self.folder, self.clips = game, folder, clips
        self._save, self._log, self._lock = save, log, threading.Lock()
        self._by_file = {c["file"]: c for c in clips}

    def payload(self) -> dict:
        return {"game": self.game, "labels": LABELS, "clips": self.clips}

    def path(self, name: str) -> Path | None:
        """Only clips on the list are served, so a request can't reach other files."""
        return self.folder / name if name in self._by_file else None

    def update(self, new: object) -> None:
        if not isinstance(new, dict) or new.get("file") not in self._by_file:
            raise ValueError("no such clip")
        if new.get("label") not in LABELS:
            raise ValueError(f"the label must be one of: {', '.join(LABELS)}")
        clip, label = self._by_file[new["file"]], new["label"]
        with self._lock:
            if label == clip["label"]:
                return
            self._save(clip, label)
            change = {k: clip[k] for k in ("file", "start_s", "end_s")}
            corrections.append(self._log, "clip_label", [{**change, "before": clip["label"], "after": label}])
            clip["label"] = label


def make_server(session: ClipSession, port: int) -> ThreadingHTTPServer:
    class Handler(LocalHandler):
        def do_GET(self) -> None:
            if not self.local():
                return self.reply(403, b"forbidden", "text/plain")
            if self.path == "/":
                return self.reply(200, UI.read_bytes(), "text/html; charset=utf-8")
            if self.path == "/api/data":
                return self.reply_json(200, session.payload())
            clip = (
                session.path(self.path.removeprefix("/clips/")) if self.path.startswith("/clips/") else None
            )
            if clip is None or not clip.exists():
                return self.reply(404, b"not found", "text/plain")
            return self.send_clip(clip)

        def do_POST(self) -> None:
            if not self.local():
                return self.reply(403, b"forbidden", "text/plain")
            if self.path != "/api/label":
                return self.reply(404, b"not found", "text/plain")
            try:
                session.update(self.read_json())
            except (ValueError, TypeError, ScoutError) as e:
                return self.reply_json(400, {"error": str(e)})
            return self.reply_json(200, {"ok": True})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
