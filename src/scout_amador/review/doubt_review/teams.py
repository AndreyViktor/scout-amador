"""Which team each person in a doubt is shown with, by tracklet (ADR-025)."""

from collections.abc import Mapping

from scout_amador.core.types import UNCERTAIN


class KnownTeams:
    """The team of each tracklet, or, if nothing says it, that of the player's other tracklets.

    Linking can join two people into one player. So a team said about one tracklet never replaces what is
    known about another: it only fills in one that nothing says, while the player's teams agree.
    """

    def __init__(self, player_of: Mapping[int, int], known: Mapping[int, str]):
        self._player_of, self._own = player_of, dict(known)

    def of(self, tracklet: int) -> str:
        if tracklet in self._own:
            return self._own[tracklet]
        player = self._player_of[tracklet]
        others = {team for t, team in self._own.items() if self._player_of[t] == player} - {UNCERTAIN}
        return others.pop() if len(others) == 1 else UNCERTAIN

    def say(self, tracklet: int, team: str) -> None:
        """A person gave this team, or saw and kept it. UNCERTAIN counts too, so nothing fills it in."""
        self._own[tracklet] = team
