"""Run stages in order, skipping those whose artifacts are still valid (ADR-003).

A run folder is named by a key: stage version, settings, the keys of the stages before it,
and the corrections it applies, if there are any.
Its manifest is written last and records the run ids it was built from. A stage is up to date
when that manifest exists, every output is there, and those run ids are still the current ones.
"""

import hashlib
import json
import shutil
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from scout_amador import __version__
from scout_amador.core.config import EngineConfig
from scout_amador.core.errors import ScoutError
from scout_amador.review import corrections
from scout_amador.storage.workspace import Workspace

from .stage import Context, Stage

MANIFEST = "manifest.json"


@dataclass(frozen=True)
class StageRun:
    stage: str
    key: str
    run_id: str
    dir: Path
    cached: bool
    seconds: float


def _digest(data: object) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]


def stage_key(
    stage: Stage,
    config: EngineConfig,
    workspace: Workspace,
    upstream: dict[str, str],
    corrected: Sequence[dict] = (),
) -> str:
    source = [f.fingerprint for f in workspace.info.files] if stage.reads_video else None
    parts = [stage.name, stage.version, stage.settings(config), upstream, source]
    # Only when there are some, so a game without corrections keeps its runs.
    return _digest([*parts, list(corrected)] if corrected else parts)


def _valid_manifest(folder: Path, upstream: dict[str, str]) -> dict | None:
    path = folder / MANIFEST
    if not path.exists():
        return None
    manifest = json.loads(path.read_text())
    intact = all((folder / name).exists() for name in manifest["outputs"])
    return manifest if intact and manifest["inputs"] == upstream else None


def _outputs(folder: Path) -> dict[str, int]:
    files = (p for p in sorted(folder.rglob("*")) if p.is_file() and p.name != MANIFEST)
    return {str(p.relative_to(folder)): p.stat().st_size for p in files if p.suffix != ".tmp"}


def _execute(stage: Stage, ctx: Context, key: str, upstream: dict[str, str]) -> dict:
    (ctx.out / MANIFEST).unlink(missing_ok=True)
    if ctx.out.exists() and not stage.resumable:
        shutil.rmtree(ctx.out)
    ctx.out.mkdir(parents=True, exist_ok=True)
    started, t0 = datetime.now(UTC), time.perf_counter()
    stage.run(ctx)
    manifest = {
        "run_id": uuid.uuid4().hex[:12],
        "key": key,
        "stage": stage.name,
        "stage_version": stage.version,
        "engine_version": __version__,
        "game": ctx.workspace.id,
        "source": [f.model_dump() for f in ctx.workspace.info.files],
        "settings": stage.settings(ctx.config),
        "inputs": upstream,
        "started_at": started.isoformat(timespec="seconds"),
        "seconds": round(time.perf_counter() - t0, 3),
        "notes": ctx.notes,
        "outputs": _outputs(ctx.out),
    }
    tmp = ctx.out / "manifest.tmp"
    tmp.write_text(json.dumps(manifest, indent=2) + "\n")
    tmp.replace(ctx.out / MANIFEST)
    return manifest


def run_pipeline(
    stages: Sequence[Stage],
    workspace: Workspace,
    config: EngineConfig,
    say: Callable[[str], None] = lambda _: None,
    record: str = "latest",
) -> dict[str, StageRun]:
    """Run every stage that isn't up to date. Stages must be listed after the ones they read.

    `record` names the list of current runs, so one pipeline doesn't hide another's results.
    """
    done: dict[str, StageRun] = {}
    # Read once, so the key and the stage always see the same lines.
    log = corrections.read(workspace.corrections_path) if any(s.corrections for s in stages) else []
    for stage in stages:
        missing = [n for n in stage.after if n not in done]
        if missing:
            raise ScoutError(f"stage {stage.name!r} needs {missing}, which must come before it")
        corrected = [c for c in log if stage.corrections and c.get("kind") == stage.corrections]
        key = stage_key(stage, config, workspace, {n: done[n].key for n in stage.after}, corrected)
        upstream = {n: done[n].run_id for n in stage.after}
        folder = workspace.runs_dir / stage.name / key
        manifest = _valid_manifest(folder, upstream)
        cached = manifest is not None
        if manifest is None:
            say(f"{stage.name}: running")
            inputs = {n: done[n].dir for n in stage.after}
            ctx = Context(workspace, config, folder, inputs, say, corrections=corrected)
            manifest = _execute(stage, ctx, key, upstream)
        seconds = 0.0 if cached else manifest["seconds"]
        say(f"{stage.name}: {'up to date' if cached else f'done in {seconds:.1f} s'}")
        done[stage.name] = StageRun(stage.name, key, manifest["run_id"], folder, cached, seconds)
    _save_latest(workspace, done, record)
    return done


def _save_latest(workspace: Workspace, done: dict[str, StageRun], record: str) -> None:
    latest = {n: f"{r.stage}/{r.key}" for n, r in done.items()}
    tmp = workspace.runs_dir / f"{record}.tmp"
    tmp.write_text(json.dumps(latest, indent=2) + "\n")
    tmp.replace(workspace.runs_dir / f"{record}.json")


def latest_runs(workspace: Workspace, record: str = "latest") -> dict[str, Path]:
    """The artifact folder of each stage in the last complete run."""
    path = workspace.runs_dir / f"{record}.json"
    if not path.exists():
        raise ScoutError(f"{workspace.id!r} has no complete run yet; use `scout run {workspace.id}`")
    return {n: workspace.runs_dir / rel for n, rel in json.loads(path.read_text()).items()}
