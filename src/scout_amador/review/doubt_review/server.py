"""Local web server behind the page that reviews the doubts of a run. The page itself is ui.html."""

import re
import threading
from collections.abc import Callable, Sequence
from http.server import ThreadingHTTPServer
from pathlib import Path

from scout_amador.core.errors import ScoutError
from scout_amador.core.types import UNCERTAIN

from .. import corrections
from ..corrections import ANSWERS, DOUBT, EVENT, NO, TEAM, UNKNOWN, YES
from ..local_server import LocalHandler
from .teams import KnownTeams

UI = Path(__file__).with_name("ui.html")
_CLIP = re.compile(r"/clips/([0-9]{1,9})/([0-9]{1,9})")


class DoubtSession:
    """The doubts of one run, with their answers. Every answer is logged at once, and applied by the next run.

    Each doubt has `kind`, `time_s`, `end_s`, `question`, `reason`, `why`, `parts` (how many clips it plays
    in), `answer` (None if there is none yet) and `people`, each with a `name` and a `place`. For an event,
    each person also has a `tracklet`, `before` is the event as the table has it, and `said` holds the two
    teams of the last yes. `teams` says the team of each of those tracklets.
    """

    def __init__(
        self,
        game: str,
        names: Sequence[str],
        doubts: list[dict],
        teams: KnownTeams,
        make: Callable[[int, int, Path], None],
        folder: Path,
        log: Path,
    ):
        self.game, self.doubts, self.teams = game, doubts, teams
        self.choices = [*names, UNCERTAIN]
        self._make, self._folder, self._log = make, folder, log
        self._saving, self._making = threading.Lock(), threading.Lock()
        self._closed = False

    def payload(self) -> dict:
        shown = ("kind", "time_s", "end_s", "question", "reason", "why", "parts", "answer")
        with self._saving:
            doubts = [
                {k: d[k] for k in shown}
                | {"people": [{"name": p["name"], "team": self._team(p)} for p in d["people"]]}
                for d in self.doubts
            ]
        return {"game": self.game, "choices": self.choices, "doubts": doubts}

    def _team(self, person: dict) -> str | None:
        """None if the doubt isn't about a team."""
        return self.teams.of(person["tracklet"]) if "tracklet" in person else None

    def clip(self, doubt: int, part: int) -> Path | None:
        """One part of the seconds behind a doubt, made the first time. None if there is no such part."""
        if not (0 <= doubt < len(self.doubts) and 0 <= part < self.doubts[doubt]["parts"]):
            return None
        out = self._folder / f"{doubt}-{part}.mp4"
        if out.exists():
            return out
        with self._making:
            if self._closed:
                raise ScoutError("the command has stopped")
            if not out.exists():
                tmp = self._folder / f".{doubt}-{part}.part.mp4"  # half a clip never looks finished
                try:
                    self._make(doubt, part, tmp)
                    tmp.replace(out)
                except BrokenPipeError as e:
                    raise ScoutError("ffmpeg stopped while making the clip: see the terminal") from e
                finally:
                    tmp.unlink(missing_ok=True)
        return out

    def close(self) -> None:
        """Wait for the clip being made, and make no more, so that the folder can go."""
        self._closed = True
        with self._making:
            pass

    def update(self, new: object) -> None:
        """Save answers: a list of {doubt, answer, teams}. If any is wrong, none is saved."""
        if not isinstance(new, list) or not new:
            raise ValueError("expected a list of answers")
        with self._saving:
            checked = [self._check(item) for item in new]
            for doubt, answer, teams in checked:
                if doubt["kind"] == "event":
                    self._save_event(doubt, answer, teams)
                elif answer != doubt["answer"]:
                    self._save_other(doubt, answer)

    def _check(self, item: object) -> tuple[dict, str, list[str] | None]:
        if not isinstance(item, dict):
            raise ValueError("an answer needs a doubt and an answer")
        number, answer, teams = item.get("doubt"), item.get("answer"), item.get("teams")
        if type(number) is not int or not 0 <= number < len(self.doubts):
            raise ValueError("no such doubt")
        if answer not in ANSWERS:
            raise ValueError(f"the answer must be one of: {', '.join(ANSWERS)}")
        doubt = self.doubts[number]
        if teams is not None:
            if doubt["kind"] != "event":
                raise ValueError("only a doubt about an event takes teams")
            if not isinstance(teams, list) or len(teams) != 2:
                raise ValueError("teams must be the two teams of the event")
            if any(t not in self.choices for t in teams):
                raise ValueError(f"a team must be one of: {', '.join(self.choices)}")
        return doubt, answer, teams

    def _save_event(self, doubt: dict, answer: str, teams: list[str] | None) -> None:
        changed = set()
        for person, team in zip(doubt["people"], teams or (), strict=teams is not None):
            before = self._team(person)
            if team != before:
                changed.add(person["tracklet"])
                corrections.append(self._log, TEAM, [{**person["place"], "before": before, "after": team}])
                self.teams.say(person["tracklet"], team)
        if answer == YES:
            for person in doubt["people"]:  # what they kept stays, whatever is said later of another tracklet
                self.teams.say(person["tracklet"], self._team(person))

        # A yes about the same tracklet is said again, or it would contradict the team. One about another
        # tracklet of the player isn't: it may be somebody else, whom linking joined by mistake.
        others = [
            d
            for d in self.doubts
            if d is not doubt
            and d["kind"] == "event"
            and d["answer"] == YES
            and any(p["tracklet"] in changed for p in d["people"])
        ]
        for d, said in [(doubt, answer), *((d, YES) for d in others)]:
            now = [self._team(p) for p in d["people"]] if said == YES else None
            if (said, now) == (d["answer"], d["said"]):
                continue
            after = self._event(d) if said == YES else None if said == NO else UNKNOWN
            corrections.append(self._log, EVENT, [{"before": d["before"], "after": after}])
            d["answer"], d["said"] = said, now

    def _event(self, doubt: dict) -> dict:
        """The event as a yes says it. Its type follows from the teams, as in the rules for candidates."""
        a, b = ({**p["place"], "team": self._team(p)} for p in doubt["people"])
        if UNCERTAIN in (a["team"], b["team"]):
            kind = "possession_change"
        else:
            kind = "pass" if a["team"] == b["team"] else "turnover"
        return {"type": kind, "from": a, "to": b}

    def _save_other(self, doubt: dict, answer: str) -> None:
        line = {"doubt": doubt["kind"], "time_s": doubt["time_s"], "end_s": doubt["end_s"]}
        people = [p["place"] for p in doubt["people"]]
        change = {**line, "people": people, "before": doubt["answer"], "after": answer}
        corrections.append(self._log, DOUBT, [change])
        doubt["answer"] = answer


def make_server(session: DoubtSession, port: int) -> ThreadingHTTPServer:
    class Handler(LocalHandler):
        def do_GET(self) -> None:
            if not self.local():
                return self.reply(403, b"forbidden", "text/plain")
            if self.path == "/":
                return self.reply(200, UI.read_bytes(), "text/html; charset=utf-8")
            if self.path == "/api/data":
                return self.reply_json(200, session.payload())
            asked = _CLIP.fullmatch(self.path)
            try:
                clip = session.clip(int(asked[1]), int(asked[2])) if asked else None
            except (ScoutError, OSError) as e:
                return self.reply_json(500, {"error": str(e)})
            if clip is None:
                return self.reply_json(404, {"error": "not found"})
            return self.send_clip(clip)

        def do_POST(self) -> None:
            if not self.local():
                return self.reply(403, b"forbidden", "text/plain")
            if self.path != "/api/answer":
                return self.reply(404, b"not found", "text/plain")
            try:
                session.update(self.read_json())
            except (ValueError, TypeError, ScoutError, OSError) as e:
                return self.reply_json(400, {"error": str(e)})
            # A team reaches other doubts too, so the page gets all of them again.
            return self.reply_json(200, session.payload())

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
