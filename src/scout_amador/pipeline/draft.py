"""Draft the ball labels of clips with Claude, and import what passes the check."""

import contextlib
import shutil
import signal
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

from scout_amador.core.config import DraftConfig
from scout_amador.core.errors import ScoutError
from scout_amador.labels.drafting import (
    DRAFT_FILE,
    FRAMES_DIR,
    TMP_DIR,
    Reply,
    find_claude,
    prompt,
    run_claude,
)
from scout_amador.labels.importer import read_draft
from scout_amador.labels.store import LabelMeta, LabelStore, check_draft_name
from scout_amador.storage.workspace import Workspace

from .label import extract_missing_frames, label_meta

#: How long to go on trying to remove a draft's folder, if something still writes in it.
REMOVE_SECONDS = 3.0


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
        reply, csv_file = _run(claude, ws, meta, config, say)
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


@contextlib.contextmanager
def exit_on_signals() -> Iterator[None]:
    """Make `kill` and a closed terminal raise SystemExit, as Ctrl+C raises KeyboardInterrupt.

    By default they end Python on the spot, which would leave the footage's copies and `claude` behind.
    A signal that is ignored or already handled stays so: `nohup` still works.
    """
    replaced: list[signal.Signals] = []

    def leave(number: int, _frame: object) -> None:
        for s in replaced:  # a closed terminal can send more than one, which would cut the cleaning short
            signal.signal(s, signal.SIG_IGN)
        raise SystemExit(128 + number)

    try:
        if threading.current_thread() is threading.main_thread():  # Python allows it nowhere else
            for s in (signal.SIGTERM, signal.SIGHUP):
                if signal.getsignal(s) is signal.SIG_DFL:
                    replaced.append(s)
                    signal.signal(s, leave)
        yield
    finally:
        for s in replaced:
            signal.signal(s, signal.SIG_DFL)


@contextlib.contextmanager
def hold_signals() -> Iterator[None]:
    """Let Ctrl+C, `kill` and a closed terminal wait until the block ends. Then the first one takes effect.

    An ignored signal stays ignored.
    """
    held: list[int] = []
    before = {}
    try:
        if threading.current_thread() is threading.main_thread():  # Python allows it nowhere else
            for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                if callable(handler := signal.getsignal(s)):
                    before[s] = handler
                    signal.signal(s, lambda number, _frame: held.append(number))
        yield
    finally:
        for s, handler in before.items():
            signal.signal(s, handler)
        if held:
            signal.raise_signal(held[0])


def _remove(tmp: tempfile.TemporaryDirectory[str], say: Callable[[str], None]) -> None:
    """Remove the draft's folder. If something goes on writing there, say which folder stays."""
    deadline = time.monotonic() + REMOVE_SECONDS
    while True:
        try:
            return tmp.cleanup()
        except OSError as e:
            if time.monotonic() >= deadline:
                say(f"can't remove {tmp.name}: {e}\n  it holds copies of the footage: remove it by hand")
                return None
        time.sleep(0.1)


def _run(
    claude: str, ws: Workspace, meta: LabelMeta, config: DraftConfig, say: Callable[[str], None]
) -> tuple[Reply, Path | None]:
    """Run Claude on copies of the frames. Its reply and its CSV, if any, are kept next to the drafts."""
    drafts = LabelStore(ws.labels_dir).drafts_dir
    kept = drafts / f"{config.name}.csv"
    with exit_on_signals():
        tmp = tempfile.TemporaryDirectory(prefix="draft-")
        try:
            folder = Path(tmp.name)
            (folder / FRAMES_DIR).mkdir()
            (folder / TMP_DIR).mkdir()
            for n in range(meta.frames):  # copies, because a link would lead to the clip's labels
                shutil.copyfile(ws.frames_dir / f"{n}.jpg", folder / FRAMES_DIR / f"{n}.jpg")
            reply = run_claude(claude, folder, prompt(meta), config)
            drafts.mkdir(parents=True, exist_ok=True)
            if reply.text:
                (drafts / f"{config.name}.json").write_text(reply.text, encoding="utf-8")
            written = (folder / DRAFT_FILE).is_file()
            if written:
                shutil.copyfile(folder / DRAFT_FILE, kept)
        finally:
            with hold_signals():
                _remove(tmp, say)
    return reply, kept if written else None
