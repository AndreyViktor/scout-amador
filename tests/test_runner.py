import pytest

from scout_amador.core.config import load_config
from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import table
from scout_amador.pipeline.runner import latest_runs, run_pipeline
from scout_amador.pipeline.stage import Stage


def section(name):
    return lambda c: getattr(c, name).model_dump(mode="json")


def write_one(ctx):
    ctx.write("frames", table("frames", [{"frame": 1, "time_s": 0.1}]))


def stages(run=write_one):
    return (
        Stage("a", 1, (), section("detect"), write_one, reads_video=True),
        Stage("b", 1, ("a",), section("teams"), run),
        Stage("c", 1, ("a",), section("ball"), write_one),
        Stage("d", 1, ("b", "c"), section("events"), write_one),
    )


def ran(done):
    return [n for n, r in done.items() if not r.cached]


def test_a_second_run_skips_everything(workspace, config):
    assert ran(run_pipeline(stages(), workspace, config)) == ["a", "b", "c", "d"]
    assert ran(run_pipeline(stages(), workspace, config)) == []


def test_a_setting_re_runs_its_stage_and_those_after_it(workspace, config):
    run_pipeline(stages(), workspace, config)
    changed = load_config({"teams": {"min_votes": 9}})
    assert ran(run_pipeline(stages(), workspace, changed)) == ["b", "d"]
    # The first results are still there, so going back is free.
    assert ran(run_pipeline(stages(), workspace, config)) == []


def test_a_new_stage_version_re_runs_it(workspace, config):
    run_pipeline(stages(), workspace, config)
    a, b, c, d = stages()
    b = Stage("b", 2, b.after, b.settings, b.run)
    assert ran(run_pipeline((a, b, c, d), workspace, config)) == ["b", "d"]


def test_a_missing_output_re_runs_its_stage_and_those_after_it(workspace, config):
    run_pipeline(stages(), workspace, config)
    (latest_runs(workspace)["c"] / "frames.parquet").unlink()
    assert ran(run_pipeline(stages(), workspace, config)) == ["c", "d"]


def test_a_failed_stage_is_not_taken_as_done(workspace, config):
    def fail(ctx):
        write_one(ctx)
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        run_pipeline(stages(fail), workspace, config)
    with pytest.raises(ScoutError, match="no complete run"):
        latest_runs(workspace)
    assert ran(run_pipeline(stages(), workspace, config)) == ["b", "c", "d"]


def test_stages_out_of_order_are_refused(workspace, config):
    with pytest.raises(ScoutError, match="must come before"):
        run_pipeline(stages()[::-1], workspace, config)
