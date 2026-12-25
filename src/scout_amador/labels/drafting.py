"""Ask Claude to draft a clip's ball labels, in a folder that holds only the clip's frames (ADR-015)."""

import contextlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

from scout_amador.core.config import DraftConfig
from scout_amador.core.errors import ScoutError

from .importer import COLUMNS, SOURCES, VISIBILITIES
from .store import LabelMeta

FRAMES_DIR = "frames"
#: For temporary files. It is inside the draft's folder, so it is removed with it.
TMP_DIR = "tmp"
DRAFT_FILE = "draft.csv"
#: CLAUDE* and ANTHROPIC_* could change the account, the price or where the frames go.
#: The others would tell the model where the clip's labels are.
_HIDDEN = ("CLAUDE", "ANTHROPIC_", "SCOUT_")
_HIDDEN_NAMES = {"PWD", "OLDPWD"}
#: How long `claude` has to stop its own commands before it is killed.
STOP_SECONDS = 5.0


class Reply(NamedTuple):
    text: str
    #: Why the run didn't finish, or None if it did.
    stopped: str | None


def prompt(meta: LabelMeta) -> str:
    """What the model is asked. The format is the one `read_draft` checks."""
    last = meta.frames - 1
    return f"""\
Find the ball in every frame of a clip of an amateur football match, filmed by a single camera.

The frames are {FRAMES_DIR}/0.jpg to {FRAMES_DIR}/{last}.jpg, in order: {meta.frames} frames at \
{meta.fps:.9g} fps, each {meta.width}x{meta.height} pixels.

Write {DRAFT_FILE} in the current folder, with exactly this header:

{",".join(COLUMNS)}

Then one row for every frame, in order, from 0 to {last}: {meta.frames} rows. Skip none.

- frame: the number in the file name.
- time_s: frame / {meta.fps:.9g}, with 3 decimals.
- x, y: the centre of the ball, in pixels of the full image. 0,0 is the top left corner.
- visibility: one of {", ".join(VISIBILITIES)}. "visible" is a ball with a position. "hidden" is a ball in \
play that can't be seen, such as behind a player. "out" is a ball outside the image.
- source: one of {", ".join(SOURCES)}. "detected" is only for a ball seen in that very frame. \
"interpolated" is an estimate between two frames where it was seen. "manual" is a position you placed by eye.
- When visibility isn't "visible", leave x, y and source empty.

The format of a visible and of a hidden ball, with made-up values:

0,0.000,{meta.width // 2},{meta.height // 2},visible,detected
1,{1 / meta.fps:.3f},,,hidden,

A person will review every position. Don't guess: "hidden" or "out" is better than a made-up position, and \
an estimate must never be called "detected". Lights, shoes, heads and spare balls are easy to mistake for \
the ball, so look at the images to check your result.

`python` has OpenCV, NumPy and SciPy, and ffmpeg is installed. Work only in this folder, and install nothing.
Every temporary file goes in {TMP_DIR}, inside this folder, which is also $TMPDIR. Never write in /tmp or \
any other place: this folder is removed at the end, and other places are not.
Before you finish, check that {DRAFT_FILE} has the header and {meta.frames} rows.
"""


def find_claude() -> str:
    found = shutil.which("claude")
    if found is None:
        raise ScoutError("`claude` isn't installed, or isn't on the PATH: https://claude.com/claude-code")
    return found


def run_claude(claude: str, folder: Path, text: str, config: DraftConfig) -> Reply:
    """Run it in the folder, with the command from docs/evidence/2026-12-opus-drafting.md."""
    args = [claude, "-p", "--model", config.model, "--effort", config.effort, "--safe-mode"]
    args += ["--permission-mode", "acceptEdits", "--allowedTools", "Bash,Read,Write,Edit"]
    args += ["--disallowedTools", "WebSearch,WebFetch"]
    args += ["--max-budget-usd", f"{config.max_budget_usd:g}", "--output-format", "json"]
    try:
        with subprocess.Popen(
            args,
            cwd=folder,
            env=_environment(folder),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            errors="replace",
        ) as process:
            try:
                stdout, stderr = process.communicate(text)
            except BaseException:  # Ctrl+C and SystemExit too
                _stop(process)
                raise
    except OSError as e:
        return Reply("", str(e))
    done = subprocess.CompletedProcess(args, process.returncode, stdout, stderr)
    return Reply(stdout, _why_stopped(done))


def _stop(process: subprocess.Popen[str]) -> None:
    """Ask first: `claude` runs its commands in other sessions, so only it can stop them."""
    process.terminate()
    try:
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(STOP_SECONDS)
    finally:  # also when a second Ctrl+C cuts the wait short
        process.kill()  # does nothing if it has already ended
        process.wait()


def _environment(folder: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(_HIDDEN) and k not in _HIDDEN_NAMES}
    # The Python that runs this has OpenCV, however scout was started.
    env["PATH"] = os.pathsep.join([str(Path(sys.executable).parent), env.get("PATH", os.defpath)])
    # Claude Code has its own variable, and its commands use TMPDIR.
    env["TMPDIR"] = env["CLAUDE_CODE_TMPDIR"] = str(folder / TMP_DIR)
    return env


def _why_stopped(done: subprocess.CompletedProcess[str]) -> str | None:
    """None only for exit code 0 and a JSON object that says there was no error."""
    try:
        reply = json.loads(done.stdout)
    except ValueError:
        reply = None
    known = isinstance(reply, dict)
    if done.returncode == 0 and known and reply.get("is_error") is False:
        return None
    said = [reply.get("result"), reply.get("subtype")] if known else [done.stdout.strip()[:500]]
    if done.returncode:
        fallback = f"exit code {done.returncode}"
    else:
        fallback = "it reported an error" if known else "its reply isn't JSON"
    reasons = [str(s) for s in (*said, done.stderr.strip()) if s and s != "success"]
    return f"{fallback}: {reasons[0]}" if reasons else fallback
