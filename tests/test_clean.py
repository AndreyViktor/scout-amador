"""Cleaning old run folders: `scout clean` lists the ones no current run uses, and removes none by itself."""

from typer.testing import CliRunner

from scout_amador.core.config import load_config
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
