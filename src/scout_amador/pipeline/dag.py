"""The default pipeline. A new analysis is a new stage here, not a change to an existing one."""

from scout_amador.core.config import EngineConfig
from scout_amador.core.errors import ScoutError
from scout_amador.events.attacks import attack_clips, goal_visits
from scout_amador.events.possession import possession_by_frame, possession_segments
from scout_amador.events.rules import candidate_events
from scout_amador.review.corrections import EVENT, TEAM, read_events
from scout_amador.review.flags import review_queue
from scout_amador.tracking.ball import track_ball
from scout_amador.tracking.players import track_players

from .corrections import correct_events
from .cuts import run_cuts
from .detect import run_detect
from .linking import run_linking
from .report import run_report
from .stage import Context, Stage
from .teams import run_teams


def _sections(*names: str):
    return lambda c: {n: getattr(c, n).model_dump(mode="json") for n in names}


def _detect_settings(c: EngineConfig) -> dict:
    # The device is left out: the same run on a Mac or on CUDA is the same run (ADR-002).
    return {"detect": c.detect.model_dump(mode="json", exclude={"device"})}


def _cuts_settings(c: EngineConfig) -> dict:
    # Of the team settings, only those that the colour of one box depends on.
    vote = {"names", "colors", "min_share", "min_ratio"}
    return {"cuts": c.cuts.model_dump(mode="json"), "teams": c.teams.model_dump(mode="json", include=vote)}


def _events_settings(c: EngineConfig) -> dict:
    # The team names are only for checking the corrections.
    return {"events": c.events.model_dump(mode="json"), "teams": {"names": c.teams.names}}


def _players(ctx: Context) -> None:
    c = ctx.config
    frames, persons = ctx.read("detect", "frames"), ctx.read("detect", "persons")
    fps = ctx.workspace.info.fps
    ctx.write("tracklets", track_players(frames, persons, fps, c.players, c.pitch.polygon))


def _ball(ctx: Context) -> None:
    c, info = ctx.config, ctx.workspace.info
    frames, candidates = ctx.read("detect", "frames"), ctx.read("detect", "ball_candidates")
    pitch = c.pitch
    ball = track_ball(frames, candidates, info.height, c.ball, pitch.polygon, pitch.ball_margin, c.ball_path)
    ctx.write("ball", ball)


def _possession(ctx: Context) -> None:
    c = ctx.config.possession
    by_frame = possession_by_frame(ctx.read("cuts", "tracklets"), ctx.read("ball", "ball"), c)
    players, teams = ctx.read("linking", "tracklet_players"), ctx.read("teams", "tracklet_teams")
    player_of = dict(zip(players["tracklet_id"], players["player_id"], strict=True))
    team_of = dict(zip(teams["tracklet_id"], teams["team"], strict=True))
    ctx.write("possession_frames", by_frame)
    fps = ctx.workspace.info.fps
    ctx.write("possessions", possession_segments(by_frame, player_of, team_of, fps, c))


def _events(ctx: Context) -> None:
    possessions = ctx.read("possession", "possessions")
    by_frame = ctx.read("possession", "possession_frames")
    events = candidate_events(possessions, by_frame, ctx.config.events)
    if ctx.corrections:
        said = read_events(ctx.corrections, ctx.config.teams.names)
        tracklets = ctx.read("cuts", "tracklets")
        linked = ctx.read("linking", "tracklet_players")
        player_of = dict(linked.select("tracklet_id", "player_id").iter_rows())
        events, unplaced = correct_events(events, said, tracklets, player_of, by_frame)
        ctx.note_corrections(unplaced, "event(s) with a person who isn't tracked at that time and place")
    ctx.write("events", events)


def _review(ctx: Context) -> None:
    events, tracklets = ctx.read("events", "events"), ctx.read("cuts", "tracklets")
    players, doubts = ctx.read("linking", "tracklet_players"), ctx.read("linking", "link_doubts")
    ball = ctx.read("ball", "ball")
    ctx.write("review_queue", review_queue(events, tracklets, players, doubts, ball, ctx.config.review))


def _attacks(ctx: Context) -> None:
    c, info = ctx.config.attacks, ctx.workspace.info
    if not c.goals:
        raise ScoutError(f"no goals marked; use `scout mark-goals {info.id}`")
    visits = goal_visits(ctx.read("ball", "ball"), info.height, c)
    attacks, clips = attack_clips(visits, info.frames / info.fps, c)
    ctx.write("attacks", attacks)
    ctx.write("attack_clips", clips)


DEFAULT_STAGES = (
    Stage("detect", 2, (), _detect_settings, run_detect, resumable=True, reads_video=True),
    Stage("players", 1, ("detect",), _sections("players", "pitch"), _players),
    Stage("cuts", 1, ("detect", "players"), _cuts_settings, run_cuts),
    Stage("teams", 1, ("detect", "cuts"), _sections("teams"), run_teams, corrections=TEAM),
    Stage("linking", 1, ("detect", "cuts", "teams"), _sections("linking"), run_linking),
    Stage("ball", 4, ("detect",), _sections("ball", "ball_path", "pitch"), _ball),
    Stage("possession", 3, ("cuts", "teams", "linking", "ball"), _sections("possession"), _possession),
    Stage("events", 2, ("cuts", "linking", "possession"), _events_settings, _events, corrections=EVENT),
    Stage("review", 4, ("events", "cuts", "linking", "ball"), _sections("review"), _review),
    Stage("report", 2, ("teams", "ball", "possession", "events", "review"), _detect_settings, run_report),
)

#: What `scout attacks` runs, on fewer frames: only the ball is needed.
ATTACK_STAGES = (
    *(s for s in DEFAULT_STAGES if s.name in ("detect", "ball")),
    Stage("attacks", 1, ("ball",), _sections("attacks"), _attacks),
)
