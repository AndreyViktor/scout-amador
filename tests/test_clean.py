"""Cleaning old run folders: `scout clean` lists the ones no current run uses, and removes none by itself."""

import json

import pytest
from typer.testing import CliRunner

from scout_amador.core.config import load_config
from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import table
from scout_amador.pipeline.runner import latest_runs, run_pipeline
from scout_amador.pipeline.stage import Stage


def section(name):
    return lambda c: getattr(c, name).model_dump(mode="json")


def write_one(ctx):
    ctx.write("frames", table("frames", [{"frame": 1, "time_s": 0.1}]))


def stages():
    return (
        Stage("a", 1, (), section("detect"), write_one, reads_video=True),
        Stage("b", 1, ("a",), section("teams"), write_one),
        Stage("c", 1, ("a",), section("ball"), write_one),
        Stage("d", 1, ("b", "c"), section("events"), write_one),
    )


def test_lists_the_old_run_folders_and_removes_nothing(workspace, config, monkeypatch, tmp_path):
    from scout_amador.cli.main import app

    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))
    first = run_pipeline(stages(), workspace, config)
    run_pipeline(stages(), workspace, load_config({"teams": {"min_votes": 9}}))
    files_before = {p.relative_to(workspace.runs_dir) for p in workspace.runs_dir.rglob("*")}

    result = CliRunner().invoke(app, ["clean", "game1"])

    assert result.exit_code == 0, result.output
    assert f"b/{first['b'].key}" in result.output
    assert f"d/{first['d'].key}" in result.output
    for folder in latest_runs(workspace).values():
        assert str(folder.relative_to(workspace.runs_dir)) not in result.output
    assert {p.relative_to(workspace.runs_dir) for p in workspace.runs_dir.rglob("*")} == files_before


TEAMS = {"teams": {"min_votes": 9}}
BALL = {"ball": {"min_score": 0.123}}


def files(folder):
    """Every path below, links included, with the content of each file."""
    return {p.relative_to(folder): p.read_bytes() if p.is_file() else None for p in folder.rglob("*")}


def clean(*options):
    from scout_amador.cli.main import app

    return CliRunner().invoke(app, ["clean", "game1", *options])


@pytest.fixture
def three_runs(workspace, config, monkeypatch, tmp_path):
    """The old folders are b and d of the first run. The third run has a record of its own."""
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))
    first = run_pipeline(stages(), workspace, config)
    run_pipeline(stages(), workspace, load_config(TEAMS))
    run_pipeline(stages(), workspace, load_config(TEAMS | BALL), record="latest-attacks")
    (workspace.runs_dir / ".DS_Store").write_bytes(b"x")
    (workspace.runs_dir / "b" / ".DS_Store").write_bytes(b"x")
    (workspace.runs_dir / "._latest.json").write_bytes(b"\xff\x00")  # macOS leaves these on some drives
    (workspace.dir / "clip-labels.csv").write_text("mine")
    return [first["b"].dir, first["d"].dir]


def test_remove_takes_exactly_the_listed_folders(workspace, three_runs):
    before = files(workspace.dir)
    listed = [line.split()[0] for line in clean().output.splitlines()[:-1]]
    assert listed == [str(d.relative_to(workspace.runs_dir)) for d in three_runs]
    assert files(workspace.dir) == before

    result = clean("--remove")

    assert result.exit_code == 0, result.output
    assert "removed 2 old run folders" in result.output
    gone = [d.relative_to(workspace.dir) for d in three_runs]
    assert files(workspace.dir) == {
        p: content for p, content in before.items() if not any(p.is_relative_to(g) for g in gone)
    }
    for options in ([], ["--remove"]):
        again = clean(*options)
        assert again.exit_code == 0
        assert again.output == "no old run folders to remove\n"


def test_the_runs_of_every_record_are_still_up_to_date_after_removing(workspace, three_runs):
    clean("--remove")
    for settings, record in ((TEAMS, "latest"), (TEAMS | BALL, "latest-attacks")):
        done = run_pipeline(stages(), workspace, load_config(settings), record=record)
        assert all(r.cached for r in done.values())


@pytest.mark.parametrize("record", ["latest", "latest-attacks", "prefetch"])
def test_one_record_alone_is_enough(workspace, config, monkeypatch, tmp_path, record):
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))
    first = run_pipeline(stages(), workspace, config, record=record)
    second = run_pipeline(stages(), workspace, load_config(TEAMS), record=record)
    assert clean("--remove").exit_code == 0
    assert not first["b"].dir.exists() and not first["d"].dir.exists()
    assert all(r.dir.exists() for r in second.values())


def test_a_record_of_a_missing_folder_does_not_stop_it(workspace, three_runs):
    (workspace.runs_dir / "other.json").write_text('{"b": "b/gone"}')
    assert "2 old run folders" in clean().output


def test_without_a_record_nothing_is_removed(workspace, three_runs):
    for record in ("latest", "latest-attacks"):
        (workspace.runs_dir / f"{record}.json").unlink()
    before = files(workspace.dir)
    result = clean("--remove")
    assert isinstance(result.exception, ScoutError)
    assert "no complete run" in str(result.exception)
    assert files(workspace.dir) == before


def test_a_game_never_run_is_refused(workspace, monkeypatch, tmp_path):
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))
    assert isinstance(clean("--remove").exception, ScoutError)


@pytest.mark.parametrize("content", [b'{"a": "a/1', b"\xff\xfe", b'["a/1"]', b'{"a": 1}', b"{}", b"null"])
def test_a_broken_record_stops_it_before_removing(workspace, three_runs, content):
    (workspace.runs_dir / "latest.json").write_bytes(content)
    before = files(workspace.dir)
    result = clean("--remove")
    assert isinstance(result.exception, ScoutError)
    assert "latest.json" in str(result.exception)
    assert files(workspace.dir) == before


@pytest.mark.parametrize("content", ["{", "[]", "{}", '{"started_at": "x", "seconds": 1, "outputs": {}}'])
def test_a_broken_manifest_stops_it_before_removing(workspace, three_runs, content):
    (three_runs[1] / "manifest.json").write_text(content)  # the last one, so the first would be gone
    before = files(workspace.dir)
    result = clean("--remove")
    assert isinstance(result.exception, ScoutError)
    assert str(three_runs[1]) in str(result.exception)
    assert files(workspace.dir) == before


def test_an_unfinished_folder_is_kept_and_named(workspace, three_runs):
    def fail(ctx):
        write_one(ctx)
        raise RuntimeError("boom")

    broken = (stages()[0], Stage("b", 2, ("a",), section("teams"), fail))
    with pytest.raises(RuntimeError):
        run_pipeline(broken, workspace, load_config())
    (folder,) = [d for d in (workspace.runs_dir / "b").glob("*/") if not (d / "manifest.json").exists()]
    before = files(folder)

    result = clean("--remove")

    assert result.exit_code == 0
    (line,) = [x for x in result.output.splitlines() if f"b/{folder.name}" in x]
    assert "kept: unfinished" in line
    assert files(folder) == before != {}
    assert not three_runs[0].exists()


def test_links_are_neither_followed_nor_removed(workspace, three_runs, tmp_path):
    outside = tmp_path / "outside"
    (outside / "key").mkdir(parents=True)
    manifest = {"started_at": "2026-12-01T10:00:00+00:00", "seconds": 1, "outputs": {}}
    (outside / "key" / "manifest.json").write_text(json.dumps(manifest))
    (workspace.runs_dir / "b" / "link").symlink_to(outside / "key")
    (workspace.runs_dir / "linked-stage").symlink_to(outside)
    before = files(outside)

    result = clean("--remove")

    assert "link" not in result.output
    assert (workspace.runs_dir / "b" / "link").is_symlink()
    assert (workspace.runs_dir / "linked-stage").is_symlink()
    assert files(outside) == before


def test_a_folder_that_cannot_be_removed_is_reported(workspace, three_runs):
    three_runs[0].chmod(0o500)
    try:
        result = clean("--remove")
    finally:
        three_runs[0].chmod(0o700)
    assert isinstance(result.exception, ScoutError)
    assert str(three_runs[0]) in str(result.exception)
