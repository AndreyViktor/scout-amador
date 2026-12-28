"""Scoring tracking and linking against the list of who is who (T214)."""

import json

import polars as pl
import pytest
from typer.testing import CliRunner

from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import table
from scout_amador.storage.workspace import GameInfo, SourceFile, Workspace

FPS = 10.0
SAME_BOX_IOU = 0.5
MIN_STRETCH_S = 0.5


def _boxes(tracklet: int, first: int, last: int, x1: int) -> list[dict]:
    """Boxes 20 wide and 40 high, one per frame from first to last, both included."""
    return [
        {
            "frame": frame,
            "time_s": frame / FPS,
            "tracklet_id": tracklet,
            "det_id": tracklet * 1000 + frame,
            "x1": float(x1),
            "y1": 100.0,
            "x2": float(x1 + 20),
            "y2": 140.0,
            "foot_x": float(x1 + 10),
            "foot_y": 140.0,
            "score": 0.9,
            "state": "inferred",
        }
        for frame in range(first, last + 1)
    ]


def _hand_example():
    """The first example of the plan: a run, its list (the same run), and the players of its tracklets."""
    boxes = (
        _boxes(1, 0, 19, 100)
        + _boxes(1, 20, 39, 200)
        + _boxes(2, 0, 19, 200)
        + _boxes(3, 22, 39, 100)
        + _boxes(4, 0, 9, 300)
        + _boxes(5, 12, 39, 300)
        + _boxes(6, 0, 39, 400)
    )
    run = table("tracklets", boxes)
    who = {
        1: [(0, "ana"), (20, "bia")],
        2: [(0, "bia")],
        3: [(22, "ana")],
        4: [(0, "caio")],
        5: [(12, "caio")],
    }
    players = {1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 6}
    return run, players, who


def test_players_are_scored_on_the_hand_example():
    from scout_amador.evaluation.players import score_players

    run, players, who = _hand_example()
    score = score_players(
        tracklets=run,
        players=players,
        listed=run,
        who=who,
        fps=FPS,
        same_box_iou=SAME_BOX_IOU,
        min_stretch_s=MIN_STRETCH_S,
    )

    assert score["people_listed"] == 3
    assert score["people"] == 3
    assert score["tracklets"] == 6
    assert score["players"] == 4
    assert score["tracklets_per_person"] == pytest.approx(6 / 3)
    assert score["players_per_person"] == pytest.approx(5 / 3)
    assert score["list_found"] == pytest.approx(1.0)
    assert score["named"] == pytest.approx(116 / 156)

    (change,) = score["changes"]
    assert change["tracklet"] == 1
    assert change["time_s"] == pytest.approx(2.0)

    assert score["joins"] == {"right": 1, "wrong": 1, "unjudged": 0}
    (wrong,) = score["wrong_joins"]
    assert (wrong["from_tracklet"], wrong["to_tracklet"]) == (2, 3)
    assert wrong["end_s"] == pytest.approx(1.9)
    assert wrong["start_s"] == pytest.approx(2.2)


def _score(run, players=None, who=None, listed=None):
    """The score of rows of boxes. By default, against themselves, with nobody joined."""
    from scout_amador.evaluation.players import score_players

    run = table("tracklets", run)
    listed = run if listed is None else table("tracklets", listed)
    players = players or {t: t for t in run["tracklet_id"].unique()}
    return score_players(run, players, listed, who or {}, FPS, SAME_BOX_IOU, MIN_STRETCH_S)


def _second_run() -> tuple[list[dict], dict[int, int]]:
    """The second example of the plan: the same scene with moved boxes, other numbers, and 1 cut in two."""
    boxes = (
        _boxes(11, 0, 19, 101)
        + _boxes(12, 20, 39, 201)
        + _boxes(13, 0, 19, 201)
        + _boxes(14, 22, 39, 101)
        + _boxes(15, 0, 9, 301)
        + _boxes(16, 12, 39, 301)
        + _boxes(17, 0, 39, 401)
    )
    return boxes, {11: 11, 14: 11, 12: 13, 13: 13, 15: 15, 16: 16, 17: 17}


def test_another_run_is_scored_by_its_boxes():
    first, _, who = _hand_example()
    boxes, players = _second_run()
    score = _score(boxes, players, who, first.to_dicts())
    assert (score["people"], score["people_listed"]) == (3, 3)
    assert (score["tracklets"], score["players"]) == (7, 5)
    assert score["tracklets_per_person"] == pytest.approx(6 / 3)
    assert score["players_per_person"] == pytest.approx(4 / 3)
    assert score["list_found"] == pytest.approx(1.0)
    assert score["named"] == pytest.approx(116 / 156)
    assert score["changes"] == []
    assert score["joins"] == {"right": 2, "wrong": 0, "unjudged": 0}
    assert score["wrong_joins"] == []


def test_other_tracklet_numbers_and_row_order_change_no_count():
    run, players, who = _hand_example()
    before = _score(run.to_dicts(), players, who)
    # Reversed, so that the numbers no longer follow the time.
    boxes = [row | {"tracklet_id": 50 - row["tracklet_id"]} for row in reversed(run.to_dicts())]
    after = _score(boxes, {50 - t: 50 - p for t, p in players.items()}, who, run.to_dicts())
    listing = ("changes", "wrong_joins")
    assert {k: v for k, v in after.items() if k not in listing} == {
        k: v for k, v in before.items() if k not in listing
    }
    assert [c["tracklet"] for c in after["changes"]] == [49]
    assert [(j["from_tracklet"], j["to_tracklet"]) for j in after["wrong_joins"]] == [(48, 47)]


def test_a_run_that_lost_a_person_shows_it():
    run, _, who = _hand_example()
    left = [row for row in run.to_dicts() if row["tracklet_id"] not in (4, 5)]
    score = _score(left, None, who, run.to_dicts())
    assert (score["people"], score["people_listed"]) == (2, 3)
    assert score["list_found"] == pytest.approx(78 / 116)


def test_a_box_too_far_from_the_listed_one_gets_no_name():
    who = {1: [(0, "ana")]}
    # Boxes 20 wide: 6 px aside shares 14/26, and 7 px aside shares 13/27.
    near = _score(_boxes(5, 0, 9, 106), None, who, _boxes(1, 0, 9, 100))
    far = _score(_boxes(5, 0, 9, 107), None, who, _boxes(1, 0, 9, 100))
    assert (near["people"], near["named"], near["list_found"]) == (1, 1.0, 1.0)
    assert (far["people"], far["named"], far["list_found"]) == (0, 0.0, 0.0)


def test_two_boxes_over_one_listed_box_share_no_name():
    who = {1: [(0, "ana")]}
    score = _score(_boxes(5, 0, 9, 100) + _boxes(6, 0, 9, 102), None, who, _boxes(1, 0, 9, 100))
    assert score["named"] == pytest.approx(0.5)
    assert score["tracklets_per_person"] == 1.0


def test_a_box_of_someone_not_on_the_list_takes_no_neighbours_name():
    who = {1: [(0, "ana")]}
    score = _score(_boxes(5, 0, 9, 106), None, who, _boxes(1, 0, 9, 100) + _boxes(2, 0, 9, 106))
    assert score["people"] == 0


def test_frames_that_only_one_run_has_get_no_name():
    who = {1: [(0, "ana")]}
    score = _score(_boxes(5, 5, 24, 100), None, who, _boxes(1, 0, 19, 100))
    assert score["named"] == pytest.approx(15 / 20)
    assert score["list_found"] == pytest.approx(15 / 20)


@pytest.mark.parametrize(
    ("entries", "changes"),
    [
        ([(0, "ana"), (20, "ana")], []),
        ([(0, "ana"), (10, None), (20, "bia")], [2.0]),
        ([(0, "ana"), (10, None), (20, "ana")], []),
        ([(0, "ana"), (10, "bia"), (14, "ana")], []),  # 0.4 s, just under the limit
        ([(0, "ana"), (10, "bia"), (15, "ana")], [1.0, 1.5]),  # 0.5 s, exactly the limit
        ([(0, "ana"), (10, None), (14, "bia")], [1.4]),
    ],
)
def test_what_counts_as_a_change_of_person(entries, changes):
    score = _score(_boxes(1, 0, 39, 100), None, {1: entries})
    assert [c["time_s"] for c in score["changes"]] == pytest.approx(changes)


def test_short_holes_do_not_split_a_person():
    # ana's pieces are 0.3 s each, too short alone, with holes of 0.1 s between them.
    entries = [(0, "ana"), (3, None), (4, "ana"), (7, None), (8, "ana"), (11, "bia")]
    score = _score(_boxes(1, 0, 39, 100), None, {1: entries})
    assert [c["time_s"] for c in score["changes"]] == pytest.approx([1.1])


def test_a_tracklet_with_only_short_stretches_counts_for_the_longest():
    score = _score(_boxes(1, 0, 4, 100), None, {1: [(0, "ana"), (2, "bia")]})
    assert (score["people"], score["people_listed"], score["changes"]) == (1, 2, [])
    # Also when nobody could name most of it.
    score = _score(_boxes(1, 0, 39, 100), None, {1: [(0, None), (36, "ana")]})
    assert score["people"] == 1


@pytest.mark.parametrize("third", [None, [(20, None)], [(20, None), (30, "ana")]])
def test_a_join_with_nobody_known_at_its_edge_is_not_judged(third):
    boxes = _boxes(1, 0, 9, 100) + _boxes(2, 10, 19, 100) + _boxes(3, 20, 39, 100)
    who = {1: [(0, "ana")], 2: [(10, "ana")]} | ({3: third} if third else {})
    # One player with three tracklets has two joins.
    score = _score(boxes, {1: 1, 2: 1, 3: 1}, who)
    assert score["joins"] == {"right": 1, "wrong": 0, "unjudged": 1}


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ([(0, "ana"), (10, "bia")], "bia", "right"),
        ([(0, "ana"), (10, "bia")], "ana", "wrong"),
        ([(0, "ana"), (10, "bia"), (20, None)], "bia", "unjudged"),
    ],
)
def test_a_join_is_judged_by_who_the_first_tracklet_ends_with(first, second, expected):
    boxes = _boxes(1, 0, 29, 100) + _boxes(2, 30, 39, 100)
    score = _score(boxes, {1: 1, 2: 1}, {1: first, 2: [(30, second)]})
    assert score["joins"] == {"right": 0, "wrong": 0, "unjudged": 0} | {expected: 1}


@pytest.mark.parametrize(
    ("short", "expected"),
    [
        ([(0, "ana"), (4, "bia")], "right"),  # ana for 0.4 s, bia for 0.2 s
        ([(0, "bia"), (4, "ana")], "wrong"),
        ([(0, "ana"), (1, None)], "unjudged"),  # nobody known for 0.5 s, long enough to stay
    ],
)
def test_what_stays_of_a_tracklet_with_only_short_stretches(short, expected):
    boxes = _boxes(1, 0, 5, 100) + _boxes(2, 6, 19, 100)
    score = _score(boxes, {1: 1, 2: 1}, {1: short, 2: [(6, "ana")]})
    assert score["joins"] == {"right": 0, "wrong": 0, "unjudged": 0} | {expected: 1}


def test_a_person_nobody_could_name_is_not_a_listed_one():
    boxes = _boxes(1, 0, 9, 100) + _boxes(2, 0, 9, 200)
    assert _score(boxes, None, {1: [(0, "ana")], 2: [(0, None)]})["people_listed"] == 1


def test_boxes_that_share_exactly_the_limit_are_the_same():
    half = [row | {"x2": 110.0} for row in _boxes(5, 0, 9, 100)]  # 10 of the listed one's 20 px
    assert _score(half, None, {1: [(0, "ana")]}, _boxes(1, 0, 9, 100))["named"] == 1.0


@pytest.mark.parametrize("run", [[], _boxes(5, 0, 9, 400)])
def test_a_run_with_nobody_named_has_no_figures_per_person(run):
    score = _score(run, None, {1: [(0, "ana")]}, _boxes(1, 0, 9, 100))
    assert (score["people"], score["list_found"]) == (0, 0.0)
    assert score["tracklets_per_person"] is None
    assert score["players_per_person"] is None
    assert score["named"] == (0.0 if run else None)


def _write_list(folder, content):
    path = folder / "players.json"
    path.write_text(content if isinstance(content, str) else json.dumps(content))
    return path


def test_the_list_ignores_capitals_spaces_and_other_keys(tmp_path):
    from scout_amador.evaluation.players import read_who

    names = {"1": [[0, " Ana "], [20, "?"]], "12": [[5, ""]]}
    path = _write_list(tmp_path, {"names": names, "added": [], "saved_at": "today"})
    assert read_who(path) == {1: [(0, "ana"), (20, None)], 12: [(5, None)]}


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("{", "Invalid JSON"),
        ({"added": []}, "names"),
        ({"names": {}}, "names"),
        ({"names": {"zulmira": [[0, "ana"]]}}, "whole number"),
        ({"names": {"zulmira": [1, 2]}}, "whole number"),
        ({"names": {"zulmira": "ana"}}, "whole number"),
        ({"names": {"1": []}}, "names.1"),
        ({"names": {"1": [[5, "zulmira"], [5, "ana"]]}}, "must go up"),
        ({"names": {"1": [[5, "zulmira"], [4, "ana"]]}}, "must go up"),
        ({"names": {"1": [[0, 7]]}}, "names.1.0.1"),
        ({"names": {"1": [["zulmira", "ana"]]}}, "names.1.0.0"),
        ({"names": {"1": [[-1, "ana"]]}}, "names.1.0.0"),
    ],
)
def test_a_bad_list_is_refused_without_showing_names(tmp_path, content, message):
    from scout_amador.evaluation.players import read_who

    path = _write_list(tmp_path, content)
    with pytest.raises(ScoutError, match=message) as e:
        read_who(path)
    assert str(path) in str(e.value)
    assert "zulmira" not in str(e.value)


@pytest.mark.parametrize(
    ("who", "expected"),
    [
        ({1: [(3, "ana"), (8, "bia")]}, True),
        ({1: [(4, "ana")]}, False),  # not its first frame
        ({1: [(3, "ana"), (13, "bia")]}, False),  # changes after its end
        ({1: [(3, "ana")], 2: [(3, "bia")]}, False),  # no such tracklet
    ],
)
def test_a_list_fits_a_run_by_its_frames(who, expected):
    from scout_amador.evaluation.players import fits

    assert fits(who, table("tracklets", _boxes(1, 3, 12, 100))) is expected


@pytest.fixture
def game(tmp_path, monkeypatch):
    """A clip with the hand example's run, its list, and a later run, which is the last one."""
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path / "data"))
    ws = Workspace(tmp_path / "data", "clip1")
    source = SourceFile(path="missing.mp4", frames=40, fingerprint="abc")
    ws.create(GameInfo(id="clip1", kind="clip", fps=FPS, width=640, height=240, files=[source]))
    first, first_players, who = _hand_example()
    second, second_players = _second_run()
    _save_run(ws, "own", first, first_players)
    _save_run(ws, "new", table("tracklets", second), second_players)
    (ws.runs_dir / "players/unfinished").mkdir()
    _set_last(ws, "new")
    ws.labels_dir.mkdir()
    _write_list(ws.labels_dir, {"names": {str(t): entries for t, entries in who.items()}})
    return ws


def _save_run(ws, key: str, tracklets: pl.DataFrame, players: dict[int, int]) -> None:
    rows = [{"tracklet_id": t, "player_id": p, "state": "inferred"} for t, p in players.items()]
    tables = {
        "players": ("tracklets", tracklets),
        "linking": ("tracklet_players", table("tracklet_players", rows)),
    }
    for stage, (name, df) in tables.items():
        folder = ws.runs_dir / stage / key
        folder.mkdir(parents=True)
        df.write_parquet(folder / f"{name}.parquet")
        (folder / "manifest.json").write_text("{}")


def _set_last(ws, key: str, stages=("players", "linking")) -> None:
    (ws.runs_dir / "latest.json").write_text(json.dumps({s: f"{s}/{key}" for s in stages}))


def _run_command(tmp_path, *options: str) -> list[str]:
    from scout_amador.cli.main import app

    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    result = CliRunner().invoke(app, ["score-players", "clip1", *options])
    assert result.exit_code == 0, result.output
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    assert not any(name in result.output.lower() for name in ("ana", "bia", "caio"))
    return result.output.splitlines()


def test_the_command_scores_the_last_run_against_the_lists_own(game, tmp_path):
    assert _run_command(tmp_path) == [
        "scored: the last run, not the one the list was made on",
        "boxes: 100.0% of the list's named ones found, 74.4% of the run's have a name",
        "people: 3 of 3 found",
        "tracklets: 7, 2.00 per person",
        "players: 5, 1.33 per person",
        "changes of person inside a tracklet: 0",
        "joins: 2 right, 0 wrong, 0 not judged",
    ]


def test_the_command_lists_changes_and_wrong_joins(game, tmp_path):
    _set_last(game, "own")
    assert _run_command(tmp_path) == [
        "scored: the last run, the one the list was made on",
        "boxes: 100.0% of the list's named ones found, 74.4% of the run's have a name",
        "people: 3 of 3 found",
        "tracklets: 6, 2.00 per person",
        "players: 4, 1.67 per person",
        "changes of person inside a tracklet: 1",
        "  #1 at 2.0 s",
        "joins: 1 right, 1 wrong, 0 not judged",
        "  #2 -> #3, from 1.9 to 2.2 s",
    ]


@pytest.mark.parametrize(
    ("run", "setting", "without", "line"),
    [
        (
            "own",
            "min_stretch_s: 2.5",  # both people of tracklet 1 are there for 2 s
            "changes of person inside a tracklet: 1",
            "changes of person inside a tracklet: 0",
        ),
        (
            "new",
            "same_box_iou: 0.95",  # its boxes share 19/21 with the listed ones
            "people: 3 of 3 found",
            "people: 0 of 3 found",
        ),
    ],
)
def test_the_command_uses_the_settings_of_config(game, tmp_path, run, setting, without, line):
    _set_last(game, run)
    settings = tmp_path / "settings.yaml"
    settings.write_text(f"scoring:\n  {setting}\n")
    assert without in _run_command(tmp_path)
    assert line in _run_command(tmp_path, "--config", str(settings))


def test_the_command_shows_a_dash_for_no_figure(game, tmp_path):
    _save_run(game, "empty", table("tracklets"), {})
    _set_last(game, "empty")
    lines = _run_command(tmp_path)
    assert lines[1] == "boxes: 0.0% of the list's named ones found, - of the run's have a name"
    assert lines[3:5] == ["tracklets: 0, - per person", "players: 0, - per person"]


def _score_run(ws):
    from scout_amador.core.config import load_config
    from scout_amador.pipeline.player_score import score_run

    return score_run(ws, load_config())


def test_two_saved_runs_that_fit_are_fine_only_if_they_agree(game):
    run, players, _ = _hand_example()
    # Tracklet 6 isn't on the list, so it may differ.
    _save_run(game, "same", run.filter(pl.col("tracklet_id") != 6), players)
    assert _score_run(game)["joins"]["right"] == 2
    moved = run.with_columns(pl.col("x1") + 1)
    _save_run(game, "other", moved, players)
    with pytest.raises(ScoutError, match=r"fits several saved runs of 'clip1'.*players/other"):
        _score_run(game)


def test_a_list_without_its_run_is_refused(game):
    (game.runs_dir / "players/own/manifest.json").unlink()
    with pytest.raises(ScoutError, match=r"fits no saved run of 'clip1'.*scout run clip1"):
        _score_run(game)


def test_a_game_without_a_list_is_refused(game):
    (game.labels_dir / "players.json").unlink()
    with pytest.raises(ScoutError, match=r"cannot read the list.*players.json"):
        _score_run(game)


def test_a_last_run_from_before_linking_is_refused(game):
    _set_last(game, "new", stages=("players",))
    with pytest.raises(ScoutError, match=r"before linking.*scout run clip1"):
        _score_run(game)


def test_the_scoring_settings_are_checked():
    from scout_amador.core.config import load_config

    for bad in ({"same_box_iou": 0}, {"same_box_iou": 1.1}, {"min_stretch_s": -1}):
        with pytest.raises(ScoutError, match=next(iter(bad))):
            load_config({"scoring": bad})


def _save_cuts(ws, key: str, tracklets: pl.DataFrame, cuts: list[tuple[float, int, int]]) -> None:
    folder = ws.runs_dir / "cuts" / key
    folder.mkdir(parents=True)
    tracklets.write_parquet(folder / "tracklets.parquet")
    rows = [dict(zip(("time_s", "from_tracklet", "to_tracklet"), row, strict=True)) for row in cuts]
    table("cuts", rows).write_parquet(folder / "cuts.parquet")


def _cut_run() -> tuple[list[dict], dict[int, int], list[tuple[float, int, int]]]:
    """The second run with 17 in two parts, and three cuts: one right, one wrong and one of nobody listed."""
    boxes, players = _second_run()
    boxes = [
        row | {"tracklet_id": 18} if row["tracklet_id"] == 17 and row["frame"] >= 20 else row for row in boxes
    ]
    return boxes, players | {18: 18}, [(2.0, 11, 12), (1.2, 15, 16), (2.0, 17, 18)]


def test_cuts_are_right_when_someone_else_comes_after_them():
    from scout_amador.evaluation.players import score_players

    first, _, who = _hand_example()
    boxes, players, cuts = _cut_run()
    run, pairs = table("tracklets", boxes), [c[1:] for c in cuts]
    score = score_players(run, players, first, who, FPS, SAME_BOX_IOU, MIN_STRETCH_S, pairs)
    assert score["cuts"] == {"right": 1, "wrong": 1, "unjudged": 1}
    [wrong] = score["wrong_cuts"]
    assert wrong == {"from_tracklet": 15, "to_tracklet": 16, "time_s": pytest.approx(1.2)}


def test_a_cut_is_judged_by_the_people_beside_it():
    from scout_amador.evaluation.players import score_players

    # The first part goes from ana to bia, so only its end counts.
    run = table("tracklets", _boxes(1, 0, 19, 100) + _boxes(2, 20, 29, 100))
    for after, expected in (("bia", "wrong"), ("ana", "right")):
        who = {1: [(0, "ana"), (10, "bia")], 2: [(20, after)]}
        score = score_players(run, {1: 1, 2: 2}, run, who, FPS, SAME_BOX_IOU, MIN_STRETCH_S, [(1, 2)])
        assert score["cuts"] == {"right": 0, "wrong": 0, "unjudged": 0} | {expected: 1}


def test_a_run_without_cuts_says_none_only_when_it_had_none_to_give():
    from scout_amador.evaluation.players import score_players

    run, players, who = _hand_example()
    assert _score(run.to_dicts(), players, who)["cuts"] is None
    score = score_players(run, players, run, who, FPS, SAME_BOX_IOU, MIN_STRETCH_S, [])
    assert score["cuts"] == {"right": 0, "wrong": 0, "unjudged": 0}


def test_the_command_scores_the_cut_tracklets_and_lists_wrong_cuts(game, tmp_path):
    boxes, players, cuts = _cut_run()
    second, _ = _second_run()
    _save_run(game, "cut", table("tracklets", second), players)
    _save_cuts(game, "cut", table("tracklets", boxes), cuts)
    _set_last(game, "cut", stages=("players", "cuts", "linking"))
    assert _run_command(tmp_path) == [
        "scored: the last run, not the one the list was made on",
        "boxes: 100.0% of the list's named ones found, 74.4% of the run's have a name",
        "people: 3 of 3 found",
        "tracklets: 8, 2.00 per person",
        "players: 6, 1.33 per person",
        "changes of person inside a tracklet: 0",
        "cuts where the shirt changes colour: 1 right, 1 wrong, 1 not judged",
        "  #15 -> #16 at 1.2 s",
        "joins: 2 right, 0 wrong, 0 not judged",
    ]


def test_the_command_says_that_a_run_had_nothing_to_cut(game, tmp_path):
    boxes, players = _second_run()
    _save_run(game, "whole", table("tracklets", boxes), players)
    _save_cuts(game, "whole", table("tracklets", boxes), [])
    _set_last(game, "whole", stages=("players", "cuts", "linking"))
    assert "cuts where the shirt changes colour: 0 right, 0 wrong, 0 not judged" in _run_command(tmp_path)


def test_the_list_still_names_its_own_run_after_the_cuts(game):
    run, players, _ = _hand_example()
    late = (pl.col("tracklet_id") == 1) & (pl.col("frame") >= 20)
    parts = run.with_columns(tracklet_id=pl.when(late).then(7).otherwise("tracklet_id"))
    _save_cuts(game, "own", parts, [(2.0, 1, 7)])
    linked = [{"tracklet_id": t, "player_id": p, "state": "inferred"} for t, p in (players | {7: 7}).items()]
    table("tracklet_players", linked).write_parquet(game.runs_dir / "linking/own/tracklet_players.parquet")
    _set_last(game, "own", stages=("players", "cuts", "linking"))
    score = _score_run(game)
    assert score["own_run"] is True
    assert score["changes"] == []
    assert score["list_found"] == pytest.approx(1.0)
    assert score["cuts"] == {"right": 1, "wrong": 0, "unjudged": 0}
