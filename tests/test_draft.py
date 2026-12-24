"""`scout draft`: Opus drafts a clip's ball labels in an empty folder; the importer checks the CSV (ADR-015).

No test runs the real `claude`: a fake one comes first on the PATH and writes what the test gives it.
"""

import json
import os
import stat
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from scout_amador.storage.workspace import GameInfo, SourceFile, Workspace

FRAMES = 4
# Frame 0 detected, frame 1 interpolated, frame 2 hidden, frame 3 placed by hand.
GOOD = [
    "frame,time_s,x,y,visibility,source",
    "0,0.0,10,20,visible,detected",
    "1,0.1,12,20,visible,interpolated",
    "2,0.2,,,hidden,",
    "3,0.3,14,20,visible,manual",
]
DONE = '{"type": "result", "is_error": false, "result": "done"}'
# Copies draft.csv to the working folder, then replies as `claude --output-format json` does.
# Logs each run in log.jsonl. Run n does what runs.json says in place n, if it is there.
FAKE_CLAUDE = """#!PYTHON
import json, os, pathlib, sys
here = pathlib.Path(__file__).resolve().parent
folder = pathlib.Path.cwd()
files = {str(p.relative_to(folder)): p.is_symlink() for p in folder.rglob("*") if not p.is_dir()}
call = {"args": sys.argv[1:], "folder": str(folder), "files": files, "stdin": sys.stdin.read()}
log = here / "log.jsonl"
n = len(log.read_text().splitlines()) if log.exists() else 0
with open(log, "a") as f:
    f.write(json.dumps({**call, "env": dict(os.environ)}) + "\\n")
runs = json.loads((here / "runs.json").read_text()) if (here / "runs.json").exists() else []
run = runs[n] if n < len(runs) else {}
csv = run.get("csv", (here / "draft.csv").read_text() if (here / "draft.csv").exists() else None)
if csv is not None:
    pathlib.Path("draft.csv").write_text(csv)
print(run.get("reply", 'DONE'))
print(run.get("stderr", ""), file=sys.stderr)
sys.exit(run.get("exit", 0))
"""


@pytest.fixture
def fake_claude(tmp_path: Path, monkeypatch) -> Path:
    """A `claude` on the PATH. Put the CSV it should write in draft.csv next to it."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "claude"
    script.write_text(FAKE_CLAUDE.replace("PYTHON", sys.executable).replace("DONE", DONE))
    script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return bin_dir


def add(root: Path, name: str, kind: str = "clip", frames: int = FRAMES, fps: float = 10.0) -> Workspace:
    ws = Workspace(root, name)
    source = SourceFile(path="missing.mp4", frames=frames, fingerprint="abc")
    ws.create(GameInfo(id=name, kind=kind, fps=fps, width=320, height=240, files=[source]))
    ws.frames_dir.mkdir()
    for n in range(frames):
        (ws.frames_dir / f"{n}.jpg").write_bytes(b"jpeg")
    return ws


@pytest.fixture
def clip(tmp_path: Path, monkeypatch) -> Workspace:
    """A registered clip with its frames already extracted, so no test needs ffmpeg."""
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))
    return add(tmp_path, "clip1")


@pytest.fixture
def three(clip, tmp_path: Path) -> list[Workspace]:
    return [clip, add(tmp_path, "clip2"), add(tmp_path, "clip3")]


@pytest.fixture
def scout(monkeypatch, capsys):
    """Run the command as a shell would: its exit code, and all it printed."""
    from scout_amador.cli.main import main

    def call(*args: str) -> tuple[int, str]:
        monkeypatch.setattr(sys, "argv", ["scout", *args])
        with pytest.raises(SystemExit) as stop:
            main()
        printed = capsys.readouterr()
        return stop.value.code or 0, printed.out + printed.err

    return call


def calls(fake: Path) -> list[dict]:
    log = fake / "log.jsonl"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def drafts(ws: Workspace) -> set[str]:
    from scout_amador.labels.store import LabelStore

    return set(LabelStore(ws.labels_dir).drafts())


GOOD_CSV = "\n".join(GOOD) + "\n"
SHORT_CSV = "\n".join(GOOD[:-1]) + "\n"


def test_a_good_draft_is_saved_as_a_draft_of_the_clip(clip, fake_claude):
    from scout_amador.cli.main import app
    from scout_amador.labels.store import LabelStore

    (fake_claude / "draft.csv").write_text("\n".join(GOOD) + "\n")

    result = CliRunner().invoke(app, ["draft", "clip1"])

    assert result.exit_code == 0, result.output
    drafts = LabelStore(clip.labels_dir).drafts()
    assert set(drafts) == {"opus56"}
    assert set(drafts["opus56"]["state"]) == {"detected", "inferred", "unavailable"}


def test_claude_gets_the_command_that_worked_and_only_the_frames(
    clip, fake_claude, scout, tmp_path, monkeypatch
):
    monkeypatch.setenv("CLAUDE_X", "1")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key")
    (fake_claude / "draft.csv").write_text(GOOD_CSV)

    assert scout("draft", "clip1")[0] == 0

    (call,) = calls(fake_claude)
    command = (
        "-p --model claude-opus-5-6 --effort low --safe-mode --permission-mode acceptEdits "
        "--allowedTools Bash,Read,Write,Edit --disallowedTools WebSearch,WebFetch "
        "--max-budget-usd 10 --output-format json"
    )
    assert " ".join(call["args"]) == command
    assert call["files"] == {f"frames/{n}.jpg": False for n in range(FRAMES)}  # False: not a link
    assert not [k for k in call["env"] if k.startswith(("CLAUDE", "ANTHROPIC_", "SCOUT_"))]
    repo = Path(__file__).resolve().parents[1]
    folder = Path(call["folder"])
    assert not folder.is_relative_to(repo) and not folder.is_relative_to(tmp_path.resolve())
    assert not folder.exists()  # the copies of the footage are gone
    seen = " ".join([*call["args"], call["folder"], call["stdin"]])
    assert "clip1" not in seen and str(tmp_path) not in seen


def test_the_prompt_states_the_format_for_this_clip(fake_claude, scout, tmp_path, monkeypatch):
    from scout_amador.labels.importer import COLUMNS, SOURCES, VISIBILITIES

    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))
    add(tmp_path, "odd", frames=7, fps=30000 / 1001)

    scout("draft", "odd")

    text = calls(fake_claude)[0]["stdin"]
    assert ",".join(COLUMNS) in text.splitlines()
    assert all(f'"{v}"' in text for v in (*VISIBILITIES, *SOURCES))
    assert "7 frames at 29.97003 fps, each 320x240 pixels" in text
    assert "frames/0.jpg to frames/6.jpg" in text and "one row for every frame, in order, from 0 to 6" in text
    assert "leave x, y and source empty" in text


def test_the_example_rows_in_the_prompt_pass_the_importer(tmp_path):
    from scout_amador.labels.drafting import prompt
    from scout_amador.labels.importer import COLUMNS, read_draft
    from scout_amador.labels.store import LabelMeta

    meta = LabelMeta(frames=2, fps=30000 / 1001, width=1921, height=1081, hit_px=20)
    rows = [line for line in prompt(meta).splitlines() if line.startswith(("0,0.", "1,0."))]
    path = tmp_path / "draft.csv"
    path.write_text("\n".join([",".join(COLUMNS), *rows]) + "\n")
    assert read_draft(path, meta)["visibility"].to_list() == ["visible", "hidden"]


@pytest.mark.parametrize(
    ("csv", "reason"),
    [(SHORT_CSV, "expected 4 rows, got 3"), (None, "claude finished without writing draft.csv")],
)
def test_a_refused_draft_is_kept_and_the_next_clip_still_drafted(three, fake_claude, scout, csv, reason):
    (fake_claude / "runs.json").write_text(json.dumps([{"csv": csv}, {"csv": GOOD_CSV}]))

    code, printed = scout("draft", "clip1", "clip1", "clip2")

    assert code == 1
    assert "clip1: " in printed and reason in printed
    assert "1 of 2 drafts refused: clip1" in printed
    assert len(calls(fake_claude)) == 2  # clip1 was given twice, and drafted once
    assert (drafts(three[0]), drafts(three[1])) == (set(), {"opus56"})
    folder = three[0].labels_dir / "drafts"
    assert (folder / "opus56.json").read_text().strip() == DONE
    kept = folder / "opus56.csv"
    assert (kept.read_text() if kept.exists() else None) == csv


STOPS = [
    ({"exit": 1, "reply": "", "stderr": "not logged in"}, "exit code 1: not logged in"),
    ({"exit": 1}, "exit code 1: done"),
    ({"reply": '{"is_error": true, "result": "usage limit reached"}'}, "usage limit reached"),
    ({"reply": '{"is_error": true, "subtype": "error_max_budget_usd"}'}, "error_max_budget_usd"),
    ({"reply": '{"result": "no is_error"}'}, "no is_error"),
    ({"reply": "Segmentation fault"}, "its reply isn't JSON: Segmentation fault"),
    ({"reply": "[]"}, "its reply isn't JSON"),
]


@pytest.mark.parametrize(("run", "reason"), STOPS)
def test_a_run_that_stops_ends_the_batch_and_the_next_call_goes_on(three, fake_claude, scout, run, reason):
    (fake_claude / "draft.csv").write_text(GOOD_CSV)
    (fake_claude / "runs.json").write_text(json.dumps([{}, run]))
    ids = ["clip1", "clip2", "clip3"]

    code, printed = scout("draft", *ids)

    assert code == 1
    assert "clip2: claude didn't finish: " in printed and reason in printed
    assert "still without a draft: clip2, clip3" in printed
    assert len(calls(fake_claude)) == 2
    assert [drafts(ws) for ws in three] == [{"opus56"}, set(), set()]

    assert scout("draft", *ids)[0] == 0
    assert len(calls(fake_claude)) == 4  # clip2 and clip3 only
    assert [drafts(ws) for ws in three] == [{"opus56"}] * 3

    code, printed = scout("draft", *ids)
    assert (code, len(calls(fake_claude))) == (0, 4)
    assert "clip3: already has a draft named opus56" in printed


def test_a_refused_clip_is_named_when_a_later_run_stops(three, fake_claude, scout):
    (fake_claude / "runs.json").write_text(json.dumps([{"csv": SHORT_CSV}, {"exit": 1}]))
    code, printed = scout("draft", "clip1", "clip2")
    assert code == 1
    assert "expected 4 rows, got 3" in printed
    assert "still without a draft: clip1, clip2" in printed


def test_a_draft_with_another_name_does_not_count(clip, fake_claude, scout):
    (fake_claude / "draft.csv").write_text(GOOD_CSV)
    assert scout("draft", "clip1", "--name", "astra63")[0] == 0
    assert scout("draft", "clip1")[0] == 0
    assert drafts(clip) == {"astra63", "opus56"}
    assert not clip.labels_dir.joinpath("ball.parquet").exists()  # a draft is never a label


def test_settings_come_from_the_config_file(clip, fake_claude, scout, tmp_path):
    (fake_claude / "draft.csv").write_text(GOOD_CSV)
    config = tmp_path / "other.yaml"
    config.write_text("draft: {name: other, model: some-model, effort: high, max_budget_usd: 2.5}\n")
    assert scout("draft", "clip1", "--config", str(config))[0] == 0
    args = calls(fake_claude)[0]["args"]
    assert [args[args.index(a) + 1] for a in ("--model", "--effort", "--max-budget-usd")] == [
        "some-model",
        "high",
        "2.5",
    ]
    assert drafts(clip) == {"other"}


@pytest.mark.parametrize(
    ("args", "reason"),
    [
        (["clip1", "nope"], "no game 'nope'"),
        (["clip1", "full"], "'full' is a full game"),
        (["clip1", "--name", "../x"], "a draft name may only have"),
        (["clip1", "--name", ""], "a draft name may only have"),
        (["clip1", "unseen"], "the source video of 'unseen' isn't here"),
    ],
)
def test_what_is_wrong_beforehand_is_refused_before_any_run(clip, fake_claude, scout, tmp_path, args, reason):
    add(tmp_path, "full", kind="game")
    (add(tmp_path, "unseen").frames_dir / "0.jpg").unlink()
    code, printed = scout("draft", *args)
    assert code == 1
    assert reason in printed
    assert calls(fake_claude) == []


def test_claude_that_is_not_installed_is_an_error(clip, scout, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    code, printed = scout("draft", "clip1")
    assert code == 1
    assert "`claude` isn't installed" in printed
    assert drafts(clip) == set()


def test_an_interrupted_run_leaves_no_draft_and_no_copies(clip, fake_claude, tmp_path, monkeypatch):
    from scout_amador.core.config import load_config
    from scout_amador.labels import drafting
    from scout_amador.pipeline.draft import draft_clips

    folders = []

    def interrupted(*_, cwd, **__):
        folders.append(cwd)
        (cwd / "draft.csv").write_text(GOOD_CSV)
        raise KeyboardInterrupt

    monkeypatch.setattr(drafting.subprocess, "run", interrupted)
    with pytest.raises(KeyboardInterrupt):
        draft_clips([clip], load_config().draft, print)
    assert drafts(clip) == set()
    assert len(folders) == 1 and not folders[0].exists()
