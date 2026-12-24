"""Draft the ball labels of clips with Claude, and import what passes the check."""

import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from scout_amador.core.config import DraftConfig
from scout_amador.core.errors import ScoutError
from scout_amador.labels.drafting import DRAFT_FILE, FRAMES_DIR, Reply, find_claude, prompt, run_claude
from scout_amador.labels.importer import read_draft
from scout_amador.labels.store import LabelMeta, LabelStore, check_draft_name
from scout_amador.storage.workspace import Workspace

from .label import extract_missing_frames, label_meta


def draft_clips(clips: list[Workspace], config: DraftConfig, say: Callable[[str], None]) -> None:
    """Draft each clip that has no draft with this name yet.

    A refused draft doesn't stop the others. A run that doesn't finish does: a usage limit or a lost login
    would stop the next ones too. Both end in a ScoutError, and the drafts already saved stay.
    """
    check_draft_name(config.name)
    clips = list({ws.id: ws for ws in clips}.values())
    for ws in clips:
        if ws.info.kind != "clip":
            raise ScoutError(f"{ws.id!r} is a full game; only clips are drafted (ADR-015)")
    todo = []
    for ws in clips:
        if config.name in LabelStore(ws.labels_dir).drafts():
            say(f"{ws.id}: already has a draft named {config.name}")
        else:
            todo.append(ws)
    if not todo:
        return
    claude = find_claude()
    metas = {ws.id: label_meta(ws) for ws in todo}
    for ws in todo:  # all of them first: a missing video shouldn't show up after hours of drafting
        extract_missing_frames(ws, metas[ws.id], say)

    refused: list[str] = []
    for i, ws in enumerate(todo):
        meta, store = metas[ws.id], LabelStore(ws.labels_dir)
        say(f"{ws.id}: drafting {meta.frames} frames, clip {i + 1} of {len(todo)}")
        reply, csv_file = _run(claude, ws, meta, config)
        if reply.stopped is not None:
            left = ", ".join([*refused, *(w.id for w in todo[i:])])
            raise ScoutError(f"{ws.id}: claude didn't finish: {reply.stopped}\nstill without a draft: {left}")
        try:
            if csv_file is None:
                raise ScoutError(f"claude finished without writing {DRAFT_FILE}")
            path = store.save_draft(config.name, read_draft(csv_file, meta))
        except ScoutError as e:
            refused.append(ws.id)
            say(f"{ws.id}: {e}" + (f"\n  the file is kept in {csv_file}" if csv_file else ""))
        else:
            say(f"{ws.id}: saved {path}")
    if refused:
        raise ScoutError(f"{len(refused)} of {len(todo)} drafts refused: {', '.join(refused)}")


def _run(claude: str, ws: Workspace, meta: LabelMeta, config: DraftConfig) -> tuple[Reply, Path | None]:
    """Run Claude on copies of the frames. Its reply and its CSV, if any, are kept next to the drafts."""
    drafts = LabelStore(ws.labels_dir).drafts_dir
    kept = drafts / f"{config.name}.csv"
    with tempfile.TemporaryDirectory(prefix="draft-") as tmp:
        folder = Path(tmp)
        (folder / FRAMES_DIR).mkdir()
        for n in range(meta.frames):  # copies, because a link would lead to the clip's labels
            shutil.copyfile(ws.frames_dir / f"{n}.jpg", folder / FRAMES_DIR / f"{n}.jpg")
        reply = run_claude(claude, folder, prompt(meta), config)
        drafts.mkdir(parents=True, exist_ok=True)
        if reply.text:
            (drafts / f"{config.name}.json").write_text(reply.text, encoding="utf-8")
        written = (folder / DRAFT_FILE).is_file()
        if written:
            shutil.copyfile(folder / DRAFT_FILE, kept)
    return reply, kept if written else None
