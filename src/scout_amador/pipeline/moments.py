"""Choose the moments to label in a game and cut them as clips, without looking at the video (ADR-024)."""

from collections.abc import Callable
from pathlib import Path

from scout_amador.core.config import MomentsConfig
from scout_amador.core.errors import ScoutError
from scout_amador.storage.games import RegisteredGame, Registry
from scout_amador.storage.workspace import Workspace
from scout_amador.video.encode import STEADY_FPS, frame_at

from .clip import clip_frames, clip_id, cut_clip


def choose_moments(frames: int, fps: float, count: int, seconds: float) -> list[int]:
    """The first frame of each moment: one in the middle of each of `count` equal parts of the game."""
    length = frame_at(clip_frames(seconds) / STEADY_FPS, fps)
    if length > frames // count:
        raise ScoutError(
            f"the game is too short: {frames / fps:.1f} s can't hold {count} moments of {seconds:g} s"
        )
    return [(2 * i + 1) * frames // (2 * count) - length // 2 for i in range(count)]


def cut_moments(
    root: Path, game_id: str, config: MomentsConfig, say: Callable[[str], None] = lambda _: None
) -> list[Workspace]:
    """Add the game's moments as clips, skipping those already there. A refusal comes before any cut."""
    ws = Workspace.open(root, game_id)
    registry = Registry.load(root)
    if registry is None:
        raise ScoutError(f"no game registry in {root}; run `scout games split` first")
    game = next((g for g in registry.games if g.id == game_id), None)
    if game is None:
        raise ScoutError(f"{game_id!r} isn't a game in the registry: add the whole game under its date")
    missing = _missing_files(ws, game)

    train = game.place == "train"
    count, seconds = (config.bursts, config.burst_s) if train else (config.clips, config.clip_s)
    info = ws.info
    moments = {clip_id(game_id, n): n for n in choose_moments(info.frames, info.fps, count, seconds)}
    there = set(moments) & set(Workspace.ids(root))
    for name in sorted(there):
        _check_same(Workspace.open(root, name), game_id, moments[name], info.fps, clip_frames(seconds))

    if missing:
        say(f"not in {game_id}, so no moment comes from them: {', '.join(missing)}")
    clips = []
    for name, first in moments.items():
        clips.append(
            Workspace.open(root, name)
            if name in there
            else cut_clip(root, game_id, first / info.fps, seconds)
        )
        say(f"{name}  {first / info.fps:8.1f} s  {'already there' if name in there else 'cut'}")
    say(f"{game_id} is {game.place}: {count} clips of {seconds:g} s, {count - len(there)} new")
    return clips


def _missing_files(ws: Workspace, game: RegisteredGame) -> list[str]:
    """The registry's files that the workspace lacks. Refuses files of another game, or in another order.

    A replaced file and the one that replaced it share a path. With either of them, none is missing.
    """
    order = [f.fingerprint for f in game.files]
    here = [f.fingerprint for f in ws.info.files]
    if foreign := [f.path for f in ws.info.files if f.fingerprint not in order]:
        raise ScoutError(f"not a video of {game.id} in the registry: {', '.join(foreign)}")
    if here != [p for p in order if p in here]:
        names = ", ".join(dict.fromkeys(Path(f.path).name for f in game.files))
        raise ScoutError(f"the videos of {game.id} aren't in playing order: add them as {names}")
    there = {f.path for f in game.files if f.fingerprint in here}
    return list(dict.fromkeys(f.path for f in game.files if f.path not in there))


def _check_same(clip: Workspace, game_id: str, first: int, fps: float, frames: int) -> None:
    info = clip.info
    origin = info.cut_from
    same = origin is not None and origin.game == game_id and frame_at(origin.start_s, fps) == first
    if not same or info.frames != frames:
        raise ScoutError(
            f"{clip.id!r} already exists, but isn't the {frames} frames of {game_id} from frame {first}"
        )
