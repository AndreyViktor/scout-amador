"""Local web server behind the ball label tool. index.html lists the clips, and ui.html is the page of one."""

import re
import threading
from collections.abc import Callable, Sequence
from http.server import ThreadingHTTPServer
from pathlib import Path

from scout_amador.core.errors import ScoutError
from scout_amador.core.types import LabelStatus, Visibility

from .. import corrections
from ..local_server import LocalHandler

INDEX, UI = (Path(__file__).with_name(name) for name in ("index.html", "ui.html"))
_CLIP = re.compile(r"/c/([a-z0-9_-]+)(/.*)")
_FRAME = re.compile(r"/frames/([0-9]{1,9})\.jpg")
FIELDS = ("frame", "time_s", "x", "y", "visibility", "status", "source")


class LabelSession:
    """The labels of one clip being edited. Every change is saved and logged at once.

    `static` is what the page needs and never changes. It has `clip`, the id, and may have `said`: what the
    draft says of each frame, or None. `video` gives the video that shows the clip, or None if there is none.
    """

    def __init__(
        self,
        labels: list[dict],
        static: dict,
        save: Callable[[list[dict]], None],
        log: Path,
        frames_dir: Path,
        video: Callable[[], Path | None] | None = None,
    ):
        self.labels, self.static, self.frames_dir = labels, static, frames_dir
        self.video = video or (lambda: None)
        self._save, self._log, self._lock = save, log, threading.Lock()

    def payload(self) -> dict:
        with self._lock:
            return {**self.static, "labels": self.labels}

    def progress(self) -> dict:
        with self._lock:
            reviewed = sum(r["status"] != LabelStatus.DRAFT for r in self.labels)
            return {"id": self.static["clip"], "frames": len(self.labels), "reviewed": reviewed}

    def update(self, new: object) -> int:
        """Replace the labels, log what changed, and return the number of changed frames."""
        clean = self._check(new)
        with self._lock:
            return self._replace(clean)

    def confirm_rest(self) -> int:
        """Confirm every frame not reviewed yet as the draft says, and return how many changed."""
        with self._lock:
            said = self.static.get("said") or [None] * len(self.labels)
            return self._replace([_confirmed(r, s) for r, s in zip(self.labels, said, strict=True)])

    def _replace(self, new: list[dict]) -> int:
        """Save, log and keep the new labels. The caller holds the lock."""
        changes = [
            {"frame": a["frame"], "before": a, "after": b}
            for a, b in zip(self.labels, new, strict=True)
            if a != b
        ]
        if changes:
            self._save(new)
            corrections.append(self._log, "ball_label", changes)
            self.labels = new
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


def _confirmed(row: dict, said: str | None) -> dict:
    """The row as the draft says, unless a person reviewed it or nothing is known.

    `seen` in ui.html shows a frame by the same rule: change both together.
    """
    if row["status"] != LabelStatus.DRAFT:
        return row
    placed = row["x"] != ""
    from_draft = placed and ":" in row["source"]  # `Fill gaps` also places the ball, but names no draft
    if said == Visibility.OUT and not from_draft:
        new = {"x": "", "y": "", "visibility": Visibility.OUT.value, "source": "manual"}
    elif said == Visibility.HIDDEN and not from_draft:
        new = {"visibility": Visibility.HIDDEN.value}
    elif placed:
        new = {"visibility": Visibility.VISIBLE.value}
    else:
        return row
    return {**row, **new, "status": LabelStatus.CONFIRMED.value}


def make_server(sessions: Sequence[LabelSession], port: int) -> ThreadingHTTPServer:
    """Serve the list of clips at /, and each clip under /c/<id>/."""
    by_id = {s.static["clip"]: s for s in sessions}

    class Handler(LocalHandler):
        def asked(self) -> tuple[LabelSession | None, str]:
            """The clip that the address names, and the rest of the address."""
            m = _CLIP.fullmatch(self.path)
            return (by_id.get(m[1]), m[2]) if m else (None, "")

        def do_GET(self) -> None:
            if not self.local():
                return self.reply(403, b"forbidden", "text/plain")
            if self.path == "/":
                return self.reply(200, INDEX.read_bytes(), "text/html; charset=utf-8")
            if self.path == "/api/clips":
                return self.reply_json(200, [s.progress() for s in sessions])
            session, rest = self.asked()
            if session is None:
                return self.reply(404, b"not found", "text/plain")
            if rest == "/":
                return self.reply(200, UI.read_bytes(), "text/html; charset=utf-8")
            if rest == "/api/data":
                return self.reply_json(200, session.payload())
            if rest == "/video.mp4":
                return self.send_video(session)
            m = _FRAME.fullmatch(rest)
            image = session.frames_dir / f"{int(m[1])}.jpg" if m else None
            if image and image.exists():
                return self.reply(200, image.read_bytes(), "image/jpeg", "max-age=3600")
            return self.reply(404, b"not found", "text/plain")

        def send_video(self, session: LabelSession) -> None:
            try:
                video = session.video()
            except (ScoutError, OSError) as e:
                return self.reply_json(500, {"error": str(e)})
            if video is None:
                return self.reply_json(404, {"error": "this clip has no video"})
            return self.send_clip(video)

        def do_POST(self) -> None:
            if not self.local():
                return self.reply(403, b"forbidden", "text/plain")
            session, rest = self.asked()
            if session is None or rest not in ("/api/labels", "/api/confirm"):
                return self.reply(404, b"not found", "text/plain")
            if rest == "/api/confirm":
                changed = session.confirm_rest()
                return self.reply_json(200, {"changed": changed, "labels": session.payload()["labels"]})
            try:
                changed = session.update(self.read_json())
            except (ValueError, TypeError) as e:
                return self.reply_json(400, {"error": str(e)})
            return self.reply_json(200, {"ok": True, "changed": changed})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
