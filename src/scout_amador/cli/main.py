"""The scout command."""

import json
import tempfile
import webbrowser
from enum import StrEnum
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Annotated

import typer

from scout_amador.core.config import EngineConfig, load_config
from scout_amador.core.errors import ScoutError
from scout_amador.storage.workspace import Workspace, data_root

app = typer.Typer(no_args_is_help=True, add_completion=False, help=__doc__, pretty_exceptions_enable=False)
games = typer.Typer(no_args_is_help=True, help="List and add games and clips.")
app.add_typer(games, name="games")

GameId = Annotated[str, typer.Argument(help="Game or clip id, as in `scout games list`.")]
ConfigFile = Annotated[Path | None, typer.Option("--config", help="Settings on top of the game's own.")]


def _open(game: str, config: Path | None = None) -> tuple[Workspace, EngineConfig]:
    ws = Workspace.open(data_root(), game)
    goals = ws.goals_path if ws.goals_path.exists() else None
    return ws, load_config(ws.config_path, goals, config)


def _serve(server: ThreadingHTTPServer, browser: bool) -> None:
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    typer.echo(f"open {url}  (Ctrl+C to stop)")
    if browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        typer.echo("stopped")
    finally:
        server.server_close()


def _to_watch(clips_s: float, length_s: float) -> str:
    return f"{clips_s / 60:.1f} of {length_s / 60:.1f} minutes to watch ({clips_s / length_s:.0%})"


@games.command("list")
def games_list() -> None:
    """Show every game and clip in the data folder."""
    for game_id in Workspace.ids(data_root()):
        i = Workspace.open(data_root(), game_id).info
        typer.echo(f"{i.id:<20} {i.kind:<5} {i.frames / i.fps:8.1f} s  {i.width}x{i.height} @ {i.fps:g} fps")


@games.command("add")
def games_add(
    game: GameId,
    videos: Annotated[
        list[Path],
        typer.Argument(
            metavar="VIDEO", help="The video. If it is in several files, all of them, in playing order."
        ),
    ],
    clip: Annotated[bool, typer.Option("--clip", help="A short sample, not a full game.")] = False,
    copy: Annotated[bool, typer.Option("--copy", help="Copy the files into the data folder.")] = False,
) -> None:
    """Add a constant-frame-rate video, in one file or several."""
    from scout_amador.pipeline.register import register

    ws = register(data_root(), game, videos, "clip" if clip else "game", copy)
    typer.echo(f"added {ws.dir}")


@games.command("split")
def games_split() -> None:
    """Give every game in incoming/ its place: train, tune or holdout. A saved place never changes."""
    from scout_amador.pipeline.split import split_games

    split_games(data_root(), load_config().split, typer.echo)


@app.command()
def run(
    game: GameId,
    config: ConfigFile = None,
    overlay: Annotated[bool, typer.Option("--overlay", help="Also render an annotated video.")] = False,
    start: Annotated[float, typer.Option(help="Overlay start, in seconds.")] = 0.0,
    stop: Annotated[float | None, typer.Option(help="Overlay end, in seconds.")] = None,
) -> None:
    """Analyse a game. Stages whose results are still valid are skipped."""
    from scout_amador.pipeline.dag import DEFAULT_STAGES
    from scout_amador.pipeline.overlay import render_overlay
    from scout_amador.pipeline.runner import run_pipeline

    ws, settings = _open(game, config)
    if settings.detect.every != 1:
        raise ScoutError("tracking and possession need every frame: set detect.every to 1")
    done = run_pipeline(DEFAULT_STAGES, ws, settings, typer.echo)
    typer.echo((done["report"].dir / "summary.json").read_text())
    if overlay:
        out = ws.dir / "overlay.mp4"
        render_overlay(ws, settings, out, start, stop)
        typer.echo(f"wrote {out}")


@app.command()
def clip(
    game: GameId,
    at: Annotated[float, typer.Option(help="Second of the game to start at.")],
    seconds: Annotated[float, typer.Option(help="Length of the clip.")],
) -> None:
    """Cut a clip for labelling, at a constant 30 fps and without sound."""
    from scout_amador.pipeline.clip import cut_clip

    info = cut_clip(data_root(), game, at, seconds).info
    typer.echo(
        f"added {info.id}: {info.frames} frames from {info.cut_from.start_s:.3f} s of {game}\n"
        f"label it with: scout label {info.id}"
    )


@app.command()
def moments(game: GameId) -> None:
    """Cut the moments to label in a game, spread evenly over it. Those already cut are skipped."""
    from scout_amador.pipeline.moments import cut_moments

    cut_moments(data_root(), game, load_config().moments, typer.echo)


@app.command()
def label(
    clips: Annotated[list[str], typer.Argument(metavar="CLIP", help="One clip id, or several.")],
    draft: Annotated[str | None, typer.Option(help="Draft to start from when nothing is labelled.")] = None,
    port: int = 8765,
    browser: Annotated[bool, typer.Option(help="Open the page.")] = True,
) -> None:
    """Review ball labels in the browser."""
    from scout_amador.pipeline.label import open_labels
    from scout_amador.review.label_server.server import make_server
    from scout_amador.review.made_clips import MadeClips

    opened = [Workspace.open(data_root(), c) for c in clips]
    # The videos are footage: they go when the page is closed.
    with tempfile.TemporaryDirectory(prefix="scout-label-") as folder:
        made = MadeClips(Path(folder))
        try:
            sessions = open_labels(opened, draft, load_config().label_page, made, typer.echo)
            _serve(make_server(sessions, port), browser)
        finally:
            made.close()


@app.command("mark-goals")
def mark_goals(
    game: GameId,
    at: Annotated[float, typer.Option(help="Second of the video to show.")] = 0.0,
    port: int = 8766,
    browser: Annotated[bool, typer.Option(help="Open the page.")] = True,
) -> None:
    """Draw a region around each goal, once per video."""
    from scout_amador.pipeline.goals import open_goals
    from scout_amador.review.goal_marker.server import make_server

    ws, settings = _open(game)
    _serve(make_server(open_goals(ws, settings, at), port), browser)


@app.command()
def attacks(game: GameId, config: ConfigFile = None) -> None:
    """Cut a clip each time the ball gets near a goal."""
    from scout_amador.pipeline.attacks import find_attacks, write_clips

    ws, settings = _open(game, config)
    clips = find_attacks(ws, settings, typer.echo)
    cut = write_clips(ws, clips, typer.echo)
    total = float((clips["end_s"] - clips["start_s"]).sum())
    typer.echo(
        f"{len(clips)} clips ({cut} new) in {ws.attacks_dir}\n"
        f"{_to_watch(total, ws.info.frames / ws.info.fps)}"
    )


@app.command("score-attacks")
def score_attacks(
    game: GameId,
    known: Annotated[Path, typer.Argument(metavar="LIST", help="CSV with the columns time and type.")],
    config: ConfigFile = None,
) -> None:
    """Check which goals and shots on a list have a clip."""
    from scout_amador.evaluation.attacks import TYPES
    from scout_amador.pipeline import score

    ws, settings = _open(game, config)
    r = score.score_attacks(ws, known, settings)
    for row in r["rows"]:
        clip = {
            "yes": row["file"],
            "near": f"near {row['file']}, {row['away_s']} s away: check it",
            "no": "no clip",
        }[row["result"]]
        typer.echo(f"{row['time']:>8}  {row['type']}  {clip}")
    for kind in TYPES:
        results = [row["result"] for row in r["rows"] if row["type"] == kind]
        if not results:
            typer.echo(f"{kind}s: none on the list")
            continue
        near = f", {results.count('near')} near one" if "near" in results else ""
        typer.echo(f"{kind}s: {results.count('yes')} of {len(results)} have a clip{near}")
    typer.echo(f"{r['clips']} clips: {_to_watch(r['watch_s'], r['length_s'])}")


@app.command("score-possession")
def score_possession(
    game: GameId,
    labels: Annotated[
        Path, typer.Argument(metavar="LABELS", help="CSV with the columns start_s, end_s, team and player.")
    ],
    players: Annotated[
        Path | None,
        typer.Option(help="CSV with the columns tracklet and player: who is who in the last run."),
    ] = None,
) -> None:
    """Score who had the ball in the last run, by team and by player."""
    from scout_amador.pipeline.possession_score import score_game

    ws, _ = _open(game)
    r = score_game(ws, labels, players)
    _echo_possession("team", r["teams"])
    if r["players"] is None:
        typer.echo("by player: not scored; say who each tracklet is with --players")
    else:
        _echo_possession("player", r["players"])


def _echo_possession(what: str, score: dict) -> None:
    def line(s: dict) -> str:
        recall, precision = ("-" if s[k] is None else f"{s[k]:.1%}" for k in ("recall", "precision"))
        return (
            f"labelled {s['labelled_s']:.1f} s, reported {s['reported_s']:.1f} s, "
            f"right {s['right_s']:.1f} s, recall {recall}, precision {precision}"
        )

    typer.echo(f"by {what}: {line(score)}")
    for row in score["each"]:
        typer.echo(f"  {row['name']:<12} {line(row)}")


@app.command("score-players")
def score_players(game: GameId, config: ConfigFile = None) -> None:
    """Score how well the last run follows each person, against labels/players.json. Prints no names."""
    from scout_amador.pipeline.player_score import score_run

    ws, settings = _open(game, config)
    r = score_run(ws, settings)

    def share(value: float | None) -> str:
        return "-" if value is None else f"{value:.1%}"

    def each(value: float | None) -> str:
        return "-" if value is None else f"{value:.2f}"

    typer.echo(f"scored: the last run, {'the one' if r['own_run'] else 'not the one'} the list was made on")
    typer.echo(
        f"boxes: {share(r['list_found'])} of the list's named ones found, "
        f"{share(r['named'])} of the run's have a name"
    )
    typer.echo(f"people: {r['people']} of {r['people_listed']} found")
    typer.echo(f"tracklets: {r['tracklets']}, {each(r['tracklets_per_person'])} per person")
    typer.echo(f"players: {r['players']}, {each(r['players_per_person'])} per person")
    typer.echo(f"changes of person inside a tracklet: {len(r['changes'])}")
    for c in r["changes"]:
        typer.echo(f"  #{c['tracklet']} at {c['time_s']:.1f} s")
    if cuts := r["cuts"]:
        typer.echo(
            f"cuts where the shirt changes colour: {cuts['right']} right, {cuts['wrong']} wrong, "
            f"{cuts['unjudged']} not judged"
        )
    for c in r["wrong_cuts"]:
        typer.echo(f"  #{c['from_tracklet']} -> #{c['to_tracklet']} at {c['time_s']:.1f} s")
    joins = r["joins"]
    typer.echo(f"joins: {joins['right']} right, {joins['wrong']} wrong, {joins['unjudged']} not judged")
    for j in r["wrong_joins"]:
        typer.echo(
            f"  #{j['from_tracklet']} -> #{j['to_tracklet']}, from {j['end_s']:.1f} to {j['start_s']:.1f} s"
        )


@app.command("review-clips")
def review_clips(
    game: GameId,
    port: int = 8767,
    browser: Annotated[bool, typer.Option(help="Open the page.")] = True,
) -> None:
    """Say what each attack clip shows, in the browser."""
    from scout_amador.pipeline.clip_review import open_clips
    from scout_amador.review.clip_review.server import make_server

    ws, _ = _open(game)
    _serve(make_server(open_clips(ws), port), browser)


@app.command()
def review(
    game: GameId,
    config: ConfigFile = None,
    port: int = 8768,
    browser: Annotated[bool, typer.Option(help="Open the page.")] = True,
) -> None:
    """Watch the seconds behind each doubt of the last run and answer it, in the browser."""
    from scout_amador.pipeline.doubt_review import open_doubts
    from scout_amador.review.doubt_review.server import make_server

    ws, settings = _open(game, config)
    # The clips are footage, and show this run's numbers: they go when the page is closed.
    with tempfile.TemporaryDirectory(prefix="scout-review-") as folder:
        session = open_doubts(ws, settings, Path(folder))
        if not session.doubts:
            typer.echo(f"nothing to review: the last run of {ws.id} left no doubts")
            return
        try:
            _serve(make_server(session, port), browser)
        finally:
            session.close()
    typer.echo(f"apply the answers with: scout run {ws.id}")


@app.command()
def draft(
    clips: Annotated[list[str], typer.Argument(metavar="CLIP", help="One clip id, or several.")],
    name: Annotated[str | None, typer.Option(help="Name to save the drafts under.")] = None,
    config: Annotated[Path | None, typer.Option("--config", help="Settings on top of the defaults.")] = None,
) -> None:
    """Let Opus draft ball labels. Clips that already have a draft with this name are skipped."""
    from scout_amador.pipeline.draft import draft_clips

    settings = load_config(config, {"draft": {"name": name}} if name is not None else None)
    draft_clips([Workspace.open(data_root(), c) for c in clips], settings.draft, typer.echo)


@app.command("import-draft")
def import_draft(
    game: GameId, csv_file: Path, name: Annotated[str, typer.Option(help="Such as opus56.")]
) -> None:
    """Check a model's ball draft and add it to a clip."""
    from scout_amador.labels.importer import read_draft
    from scout_amador.labels.store import LabelStore, check_draft_name
    from scout_amador.pipeline.label import label_meta

    check_draft_name(name)
    ws, _ = _open(game)
    path = LabelStore(ws.labels_dir).save_draft(name, read_draft(csv_file, label_meta(ws)))
    typer.echo(f"imported {path}")


class ExportFormat(StrEnum):
    COCO = "coco"
    WASB = "wasb"


@app.command()
def export(
    clip: GameId,
    format: Annotated[
        ExportFormat, typer.Option(help="coco for box detectors, wasb for WASB's tennis reader.")
    ] = ExportFormat.COCO,
    config: ConfigFile = None,
) -> None:
    """Write a clip's reviewed ball labels and their frames, to train a detector."""
    from scout_amador.pipeline.export import export_coco, export_wasb

    ws, settings = _open(clip, config)
    folder = ws.export_dir / format.value
    if format is ExportFormat.WASB:
        done = export_wasb(ws, folder, typer.echo)
        what = f"{len(done.images)} images, {done.balls} with a ball, in {len(done.tables)} stretches"
    else:
        done = export_coco(ws, settings.export, folder, typer.echo)
        what = f"{len(done.images)} images and {len(done.content['annotations'])} boxes"
    typer.echo(f"wrote {what} to {folder}")
    if done.left_out:
        why = ", ".join(f"{n} {reason}" for reason, n in done.left_out.items())
        typer.echo(f"left out {sum(done.left_out.values())} frames: {why}")


@app.command("training-set")
def training_set(
    format: Annotated[
        ExportFormat, typer.Option(help="coco to train RF-DETR, wasb to train WASB on the same clips.")
    ] = ExportFormat.COCO,
    config: ConfigFile = None,
) -> None:
    """Write crops of every train game's reviewed ball labels, to train a model with `scout train`."""
    from scout_amador.pipeline.training import build_training_set

    wasb = format is ExportFormat.WASB
    folder = data_root() / "training" / ("ball-wasb" if wasb else "ball")
    record = build_training_set(data_root(), folder, load_config(config), typer.echo, format.value)
    for side, s in record["sides"].items():
        what = f"{s['samples']} samples of 3 images" if wasb else f"{s['images']} crops"
        balls = f"{s['balls']} images with a ball" if wasb else f"{s['balls']} with a ball"
        typer.echo(f"{side}: {what}, {balls}, from {len(s['clips'])} clips of {len(s['games'])} games")
    typer.echo(f"wrote {folder}. It holds footage: send it only to a GPU we rent")


@app.command()
def train(
    training_set: Annotated[
        Path, typer.Argument(metavar="SET", help="The folder that `scout training-set` wrote.")
    ],
    out: Annotated[Path, typer.Argument(help="A new folder for the weights and what is behind them.")],
    config: ConfigFile = None,
) -> None:
    """Train RF-DETR Small or WASB, whichever the set is for, to find the ball. Slow without an NVIDIA GPU.

    RF-DETR also needs the training packages.
    """
    from scout_amador.pipeline.training import train as run

    weights, model = run(training_set, out, load_config(config), typer.echo)
    typer.echo(f"wrote {weights}. To score it: scout bench <clip> --model {model}")


@app.command()
def bench(
    game: GameId,
    model: Annotated[
        list[str],
        typer.Option(
            help="Such as rfdetr-small@1280, rfdetr-small@1280+5tiles for tiles, or wasb@900:<weights> for "
            "WASB on windows 900 pixels wide. Repeatable."
        ),
    ],
    config: ConfigFile = None,
) -> None:
    """Score ball detectors, and the tracker on their candidates, on a labelled clip."""
    from scout_amador.pipeline.bench import run_benchmark

    ws, settings = _open(game, config)
    for spec in model:
        r = run_benchmark(ws, spec, settings, typer.echo)
        b, people = r["best"], r["persons_per_frame"]
        typer.echo(
            f"  best score {b['score']}: recall {b['recall']:.1%}, precision {b['precision']:.1%} "
            f"({b['tp']} right, {b['fp']} wrong)\n"
            f"  reachable {r['reachable']:.1%}, after filters {r['reachable_after_filters']:.1%}, "
            f"after the cap {r['reachable_after_cap']:.1%}\n"
            f"  {r['ms_per_frame']:.0f} ms per frame"
            + (f", {people:.1f} people per frame" if people is not None else "")
        )
        for z in r["zones"]:
            typer.echo(f"    {z['zone']:<20} {z['recall']:.0%} of {z['frames']}")
        t = r["tracker"]
        typer.echo(
            f"  tracker: recall {t['recall']:.1%}, precision {t['precision']:.1%} "
            f"({t['tp']} right, {t['fp']} wrong), unavailable {t['unavailable']:.1%}"
        )
        for z in t["zones"]:
            typer.echo(
                f"    {z['zone']:<20} recall {z['recall']:.0%} of {z['frames']}, "
                f"precision {z['precision']:.0%}, unavailable {z['unavailable']:.0%}"
            )
        typer.echo(
            "  by source, on the clip's settings. Reachable: found > saved > after filters > after the cap"
        )
        for name, by_step in r["sources"].items():
            steps = [by_step[k] for k in ("found", "saved", "after_filters", "after_cap")]
            t = by_step["tracker"]
            typer.echo(
                f"  {name}: reachable {' > '.join(f'{s["reachable"]:.1%}' for s in steps)}; "
                f"tracker recall {t['recall']:.1%}, precision {t['precision']:.1%}, "
                f"unavailable {t['unavailable']:.1%}"
            )
            for i, z in enumerate(t["zones"]):
                typer.echo(
                    f"    {z['zone']:<20} {' > '.join(f'{s["zones"][i]["reachable"]:.0%}' for s in steps)} "
                    f"of {z['frames']}; recall {z['recall']:.0%}, precision {z['precision']:.0%}, "
                    f"unavailable {z['unavailable']:.0%}"
                )


@app.command()
def speed(game: GameId, config: ConfigFile = None) -> None:
    """Time the detector on this machine: batches, half precision, TensorRT, and the wait for frames."""
    import polars as pl

    from scout_amador.pipeline.speed import FILE, run_speed

    ws, settings = _open(game, config)
    df = run_speed(ws, settings, typer.echo)
    with pl.Config(
        tbl_formatting="ASCII_MARKDOWN",
        tbl_hide_column_data_types=True,
        tbl_hide_dataframe_shape=True,
        tbl_rows=-1,
        tbl_cols=-1,
        tbl_width_chars=1000,
        fmt_str_lengths=300,
        float_precision=1,
    ):
        typer.echo(str(df))
    engine = df.row(by_predicate=pl.col("measure") == "engine", named=True)
    typer.echo(
        f"in the engine's loop, the detector waits {engine['wait_ms'] / engine['ms_per_frame']:.0%} "
        "of the time for frames: "
        f"{engine['wait_ms']:.1f} of {engine['ms_per_frame']:.1f} ms per frame\n"
        f"wrote {ws.benchmark_dir / FILE}"
    )


@app.command()
def inspect(
    game: GameId,
    table: Annotated[str | None, typer.Argument(help="Table to show; leave out to list them.")] = None,
    csv: Annotated[Path | None, typer.Option(help="Save the whole table as CSV.")] = None,
    rows: int = 20,
) -> None:
    """Look at the tables of the last run, and of the last `scout attacks`."""
    import polars as pl

    from scout_amador.pipeline.attacks import RECORD
    from scout_amador.pipeline.runner import MANIFEST, latest_runs
    from scout_amador.pipeline.stage import read_table

    ws, _ = _open(game)
    where: dict[str, tuple[str, Path]] = {}
    found = (ws.runs_dir / f"{RECORD}.json").exists()
    runs = latest_runs(ws, RECORD) if found else {}
    if not found or (ws.runs_dir / "latest.json").exists():
        runs |= latest_runs(ws)  # a table in both comes from the full run
    for stage, folder in runs.items():
        outputs = json.loads((folder / MANIFEST).read_text())["outputs"]
        names = {Path(o).parts[0].removesuffix(".parquet") for o in outputs if o.endswith(".parquet")}
        where |= {n: (stage, folder) for n in names}
    if table is None:
        for name, (stage, _) in where.items():
            typer.echo(f"{name:<20} from {stage}")
        return
    if table not in where:
        raise ScoutError(f"no table {table!r}; known: {', '.join(where)}")
    df = read_table(where[table][1], table)
    df = df.select(pl.exclude(pl.Binary))
    if csv:
        df.write_csv(csv)
        typer.echo(f"wrote {len(df)} rows to {csv}")
    else:
        with pl.Config(tbl_rows=rows, tbl_cols=-1, tbl_width_chars=160):
            typer.echo(str(df))


@app.command()
def clean(
    game: GameId,
    remove: Annotated[bool, typer.Option("--remove", help="Remove them. Without it, only list.")] = False,
) -> None:
    """List the old run folders, which no current run uses, and remove them only with --remove."""
    from scout_amador.pipeline.clean import old_runs, remove_runs

    ws, _ = _open(game)
    old, unfinished = old_runs(ws)
    for r in old:
        typer.echo(
            f"{r.dir.relative_to(ws.runs_dir)!s:<30} {r.made.astimezone():%Y-%m-%d %H:%M}  "
            f"took {r.seconds:.1f} s  {r.bytes / 1e6:.1f} MB"
        )
    for folder in unfinished:
        typer.echo(f"{folder.relative_to(ws.runs_dir)!s:<30} kept: unfinished, may be running or resumed")
    total = f"{len(old)} old run folders, {sum(r.bytes for r in old) / 1e6:.1f} MB"
    if not old:
        typer.echo("no old run folders to remove")
    elif remove:
        remove_runs(old)
        typer.echo(f"removed {total}")
    else:
        typer.echo(f"{total}. Nothing was removed; use --remove to remove them")


def main() -> None:
    try:
        app()
    except ScoutError as e:
        typer.echo(f"error: {e}", err=True)
        raise SystemExit(1) from e


if __name__ == "__main__":
    main()
