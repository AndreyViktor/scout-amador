"""Give every game its place in the split, and refuse the games a command may not use (ADR-023).

Holdout games are kept out of tuning and training, and tune games out of training.
"""

from collections.abc import Callable
from pathlib import Path

from scout_amador.core.config import SplitConfig
from scout_amador.core.errors import ScoutError
from scout_amador.storage.games import (
    GameFile,
    Place,
    RegisteredGame,
    Registry,
    choose_places,
    find_games,
    playing_order,
)
from scout_amador.storage.workspace import Workspace


def split_games(root: Path, config: SplitConfig, say: Callable[[str], None] = lambda _: None) -> Registry:
    """Update data/registry.json with the games in incoming/. Nothing is written if anything is refused."""
    found, skipped = find_games(root)
    if not found:
        raise ScoutError(f"no game in {root / 'incoming'}; put each game's videos in incoming/<date>/")
    old = Registry.load(root)
    saved = {g.id: g for g in old.games} if old else {}
    places = choose_places(found, {i: g.place for i, g in saved.items()}, config)
    games, missing, replaced = [], [], []
    for game_id in sorted(places):
        here = found.get(game_id, [])
        gone = _gone(saved[game_id].files if game_id in saved else [], here)
        paths = {f.path for f in here}
        if any(f.path not in paths for f in gone):
            missing.append(game_id)
        if any(f.path in paths for f in gone):
            replaced.append(game_id)
        games.append(RegisteredGame(id=game_id, place=places[game_id], files=_in_order(here, gone)))
    _refuse_shared_videos(games)
    registry = Registry(games=games)
    registry.save(root)

    for g in games:
        say(f"{g.id}  {len(g.files)} files  {g.place}")
    count = list(places.values()).count
    say(f"{len(games)} games: {count('train')} train, {count('tune')} tune, {count('holdout')} holdout")
    if skipped:
        say(f"skipped, not a date or no video in it: {', '.join(skipped)}")
    if missing:
        say(f"files missing, place kept: {', '.join(missing)}")
    if replaced:
        say(f"files replaced, the earlier ones stay in the list: {', '.join(replaced)}")
    return registry


def _gone(before: list[GameFile], here: list[GameFile]) -> list[GameFile]:
    """The saved files whose content is no longer there, also if another file now has their name.

    They still identify the game: a workspace may have been made from them.
    """
    prints = {f.fingerprint for f in here}
    return [f for f in before if f.fingerprint not in prints]


def _in_order(here: list[GameFile], gone: list[GameFile]) -> list[GameFile]:
    if not gone or not here:
        return here or gone
    last = (10**4, 0)  # after any recording number
    return sorted([*here, *gone], key=lambda f: playing_order(Path(f.path).name) or last)


def _refuse_shared_videos(games: list[RegisteredGame]) -> None:
    """The same video in two games could be on both sides of the split."""
    seen: dict[str, str] = {}
    for f in (f for g in games for f in g.files):
        if f.fingerprint in seen:
            raise ScoutError(f"{f.path} is the same video as {seen[f.fingerprint]}")
        seen[f.fingerprint] = f.path


def refuse_holdout(ws: Workspace) -> None:
    """Stop if the game or clip is from a holdout game. Whatever tunes calls this first."""
    if game := _origin(ws, "holdout"):
        raise ScoutError(f"{ws.id!r} is from {game.id}, a holdout game: never tune or train on it")


def refuse_unless_train(ws: Workspace) -> None:
    """Stop if the game or clip is from a holdout or tune game. Whatever makes training data calls this first.

    What isn't from any game in the split is allowed, such as clip01.
    """
    refuse_holdout(ws)
    if game := _origin(ws, "tune"):
        raise ScoutError(
            f"{ws.id!r} is from {game.id}, a tune game: training labels come only from train games"
        )


def train_game(ws: Workspace) -> str | None:
    """The train game that the game or clip is from. None if it is from any other game."""
    if _origin(ws, "holdout") or _origin(ws, "tune"):
        return None
    game = _origin(ws, "train")
    return game.id if game else None


def _origin(ws: Workspace, place: Place) -> RegisteredGame | None:
    """The game with this place in the split that the game or clip is from, also through other clips."""
    registry = Registry.load(ws.root)
    if registry is None:
        return None
    games = [g for g in registry.games if g.place == place]
    known = Workspace.ids(ws.root)
    name, seen = ws.id, set()
    while name not in seen:
        seen.add(name)
        info = Workspace.open(ws.root, name).info if name in known else None
        prints = {f.fingerprint for f in info.files} if info else set()
        for game in games:
            # The id also covers a game that was encoded again, or that is no longer in games/.
            named = name == game.id or name.startswith(f"{game.id}-")
            if named or prints & {f.fingerprint for f in game.files}:
                return game
        if info is None or info.cut_from is None:
            return None
        name = info.cut_from.game
    return None
