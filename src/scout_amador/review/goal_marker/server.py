"""Local web server behind the page for marking the goals. The page itself is ui.html."""

from collections.abc import Callable
from http.server import ThreadingHTTPServer
from pathlib import Path

from scout_amador.core.errors import ScoutError

from ..local_server import LocalHandler

UI = Path(__file__).with_name("ui.html")
GOALS = ("left", "right")

Goals = dict[str, list[list[float]]]


class GoalSession:
    """One still image, and the regions drawn on it."""

    def __init__(
        self, game: str, jpeg: bytes, width: int, height: int, goals: Goals, save: Callable[[Goals], None]
    ):
        self.game, self.jpeg, self.width, self.height = game, jpeg, width, height
        self.goals, self._save = goals, save

    def payload(self) -> dict:
        return {"game": self.game, "width": self.width, "height": self.height, "goals": self.goals}

    def update(self, new: object) -> None:
        if not isinstance(new, dict) or set(new) != set(GOALS):
            raise ValueError("mark both goals")
        clean = {}
        for goal in GOALS:
            if not isinstance(new[goal], list) or len(new[goal]) < 3:
                raise ValueError(f"the {goal} goal needs at least 3 points")
            points = [[round(float(x), 1), round(float(y), 1)] for x, y in new[goal]]
            if not all(0 <= x <= self.width and 0 <= y <= self.height for x, y in points):
                raise ValueError(f"the {goal} goal has a point outside the image")
            clean[goal] = points
        self._save(clean)
        self.goals = clean


def make_server(session: GoalSession, port: int) -> ThreadingHTTPServer:
    class Handler(LocalHandler):
        def do_GET(self) -> None:
            if not self.local():
                return self.reply(403, b"forbidden", "text/plain")
            if self.path == "/":
                return self.reply(200, UI.read_bytes(), "text/html; charset=utf-8")
            if self.path == "/api/data":
                return self.reply_json(200, session.payload())
            if self.path == "/image.jpg":
                return self.reply(200, session.jpeg, "image/jpeg")
            return self.reply(404, b"not found", "text/plain")

        def do_POST(self) -> None:
            if not self.local():
                return self.reply(403, b"forbidden", "text/plain")
            if self.path != "/api/goals":
                return self.reply(404, b"not found", "text/plain")
            try:
                session.update(self.read_json())
            except (ValueError, TypeError, ScoutError) as e:
                return self.reply_json(400, {"error": str(e)})
            return self.reply_json(200, {"ok": True})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
