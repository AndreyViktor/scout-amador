"""`scout games split`: every game in incoming/ gets a place, and the same games always get the same places.

The games here are made up, so their places say nothing about the real split. The places are worked out
by hand from the SHA-256 of each id, with the defaults of configs/default.yaml (5 tune, 5 holdout, the rest
train). The real dates are left out on purpose: the repo never says which real games are holdout or tune.
"""

import json
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from scout_amador.core.config import load_config
from scout_amador.core.errors import ScoutError
from scout_amador.storage.workspace import CutFrom, GameInfo, SourceFile, Workspace, fingerprint

# Thirteen made-up games. Ordered by the SHA-256 of their id, the first five are holdout,
# the next five tune, and the last three train.
GAMES = [f"2027-01-{day:02d}" for day in range(1, 14)]
PLACES = {
    "2027-01-11": "holdout",
    "2027-01-07": "holdout",
    "2027-01-02": "holdout",
    "2027-01-09": "holdout",
    "2027-01-13": "holdout",
    "2027-01-01": "tune",
    "2027-01-06": "tune",
    "2027-01-05": "tune",
    "2027-01-08": "tune",
    "2027-01-12": "tune",
    "2027-01-04": "train",
    "2027-01-03": "train",
    "2027-01-10": "train",
}


def test_one_command_gives_every_game_its_place(tmp_path: Path, monkeypatch):
    from scout_amador.cli.main import app

    for game in GAMES:
        folder = tmp_path / "incoming" / game
        folder.mkdir(parents=True)
        (folder / "GOPR0001.MP4").write_bytes(f"video of {game}".encode())
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))

    result = CliRunner().invoke(app, ["games", "split"])

    assert result.exit_code == 0, f"scout games split exited {result.exit_code}: {result.output!r}"
    registry = json.loads((tmp_path / "registry.json").read_text())
    places = {game["id"]: game["place"] for game in registry["games"]}
    assert places == PLACES


HOLDOUT, TRAIN = "2027-01-11", "2027-01-04"


def _add(root: Path, game: str, *names: str) -> None:
    folder = root / "incoming" / game
    folder.mkdir(parents=True, exist_ok=True)
    for name in names or ("GOPR0001.MP4",):
        (folder / name).write_bytes(f"{name} of {game}".encode())


def _split(root: Path, **changes) -> tuple[dict[str, str], str]:
    """The places after a split, and what it said."""
    from scout_amador.pipeline.split import split_games

    said: list[str] = []
    config = load_config().split.model_copy(update=changes)
    registry = split_games(root, config, said.append)
    return {g.id: g.place for g in registry.games}, "\n".join(said)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    for game in GAMES:
        _add(tmp_path, game)
    return tmp_path


def _saved(root: Path) -> dict:
    return json.loads((root / "registry.json").read_text())


# The games and their files


def test_files_are_in_playing_order_with_relative_paths_and_fingerprints(root: Path):
    names = ["GO020915.MP4", "GO010915.mp4", "GOPR0920.MP4", "GOPR0915.MP4", "GO030915.MP4"]
    _add(root, "2027-01-20", *names)
    _split(root)
    files = next(g["files"] for g in _saved(root)["games"] if g["id"] == "2027-01-20")
    order = ["GOPR0915.MP4", "GO010915.mp4", "GO020915.MP4", "GO030915.MP4", "GOPR0920.MP4"]
    assert [f["path"] for f in files] == [f"incoming/2027-01-20/{n}" for n in order]
    assert [f["fingerprint"] for f in files] == [fingerprint(root / f["path"]) for f in files]


def test_what_is_not_a_game_is_ignored_and_empty_folders_are_named(root: Path):
    _add(root, "2027-01-01", ".DS_Store", "._GOPR0001.MP4", "goals.csv")
    (root / "incoming/2027-01-01/sheets").mkdir()
    (root / "incoming/GO010934.MP4").write_bytes(b"loose")
    _add(root, "2027-02-30")
    _add(root, "friday")
    _add(root, "2027-03-01", "notes.txt")
    places, said = _split(root)
    assert places == PLACES
    assert "skipped, not a date or no video in it: 2027-02-30, 2027-03-01, friday" in said
    assert all(len(g["files"]) == 1 for g in _saved(root)["games"])


def test_one_file_may_have_any_name_but_several_need_the_camera_names(root: Path):
    _add(root, "2027-01-20", "friday.mp4")
    assert "2027-01-20" in _split(root)[0]
    _add(root, "2027-01-21", "GOPR0001.MP4", "extra.mp4")
    with pytest.raises(ScoutError, match=r"playing order of 2027-01-21: extra\.mp4"):
        _split(root)


def test_a_split_never_changes_incoming(root: Path):
    def state():
        return {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in (root / "incoming").rglob("*")}

    before = state()
    _split(root)
    assert state() == before


# The same games, the same places


def test_the_order_of_the_ids_does_not_matter():
    from scout_amador.storage.games import choose_places

    config = load_config().split
    assert choose_places(GAMES, {}, config) == PLACES
    assert choose_places(reversed(GAMES), {}, config) == PLACES


def test_a_second_run_changes_nothing(root: Path):
    _split(root)
    before = (root / "registry.json").read_bytes()
    _split(root)
    assert (root / "registry.json").read_bytes() == before


def test_a_later_game_moves_no_other(root: Path):
    from scout_amador.storage.games import choose_places

    new = "2027-01-23"
    # If all were split at once, its hash would put it in holdout, in the place of another.
    assert choose_places([*GAMES, new], {}, load_config().split)[new] == "holdout"
    _split(root)
    _add(root, new)
    assert _split(root)[0] == {**PLACES, new: "train"}


def test_a_game_whose_files_are_gone_keeps_its_place_and_files(root: Path):
    _split(root)
    before = _saved(root)
    (root / "incoming" / HOLDOUT / "GOPR0001.MP4").unlink()
    (root / "incoming" / HOLDOUT).rmdir()
    places, said = _split(root)
    assert places == PLACES
    assert f"files missing, place kept: {HOLDOUT}" in said
    assert _saved(root) == before


def test_a_game_can_get_another_file_and_a_lost_one_is_remembered(root: Path):
    _split(root)
    _add(root, HOLDOUT, "GO010001.MP4", "GO020001.MP4")
    assert _split(root)[0] == PLACES
    (root / "incoming" / HOLDOUT / "GO010001.MP4").unlink()
    places, said = _split(root)
    assert places == PLACES
    assert f"files missing, place kept: {HOLDOUT}" in said
    files = next(g["files"] for g in _saved(root)["games"] if g["id"] == HOLDOUT)
    assert [Path(f["path"]).name for f in files] == ["GOPR0001.MP4", "GO010001.MP4", "GO020001.MP4"]


def test_a_replaced_video_keeps_the_old_fingerprint_and_says_so(root: Path):
    from scout_amador.pipeline.split import refuse_holdout

    video = root / "incoming" / HOLDOUT / "GOPR0001.MP4"
    _split(root)
    friday = _workspace(root, "friday", video)  # made from the holdout game's video
    video.write_bytes(b"another video, same name")
    _, said = _split(root)
    with pytest.raises(ScoutError, match=f"'friday' is from {HOLDOUT}, a holdout game"):
        refuse_holdout(friday)
    new = _workspace(root, "friday-new", video)  # made from the video that replaced it
    with pytest.raises(ScoutError, match=f"'friday-new' is from {HOLDOUT}, a holdout game"):
        refuse_holdout(new)
    assert any(line.startswith("files replaced") and HOLDOUT in line for line in said.splitlines()), said
    before = (root / "registry.json").read_bytes()
    _split(root)
    assert (root / "registry.json").read_bytes() == before


def test_every_file_a_video_replaced_stays_in_the_list(root: Path):
    video = root / "incoming" / HOLDOUT / "GOPR0001.MP4"
    contents = [video.read_bytes(), b"a second video", b"a third video"]
    _split(root)
    for content in [*contents[1:], contents[0]]:  # replaced twice, and then the first one comes back
        video.write_bytes(content)
        _, said = _split(root)
        assert "files replaced" in said
        assert "files missing" not in said
    game = next(g for g in _saved(root)["games"] if g["id"] == HOLDOUT)
    prints = [f["fingerprint"] for f in game["files"] if f["path"].endswith("GOPR0001.MP4")]
    assert len(prints) == len(set(prints)) == 3
    assert prints[0] == fingerprint(video)  # the one that is there comes first


def test_a_renamed_file_is_the_same_video_under_its_new_name(root: Path):
    _split(root)
    video = root / "incoming" / HOLDOUT / "GOPR0001.MP4"
    video.rename(video.with_name("GOPR0002.MP4"))
    places, said = _split(root)
    assert places == PLACES
    [file] = next(g["files"] for g in _saved(root)["games"] if g["id"] == HOLDOUT)
    assert file["path"] == f"incoming/{HOLDOUT}/GOPR0002.MP4"
    assert "missing" not in said and "replaced" not in said


# Games that are never holdout


def test_a_game_in_never_holdout_leaves_its_turn_to_the_next(root: Path):
    places, _ = _split(root, never_holdout=[HOLDOUT])
    assert places[HOLDOUT] == "tune"
    assert places["2027-01-01"] == "holdout"
    assert list(places.values()).count("holdout") == 5


def test_holdout_is_the_only_five_games_left_for_it(root: Path):
    allowed = {"2027-01-03", "2027-01-04", "2027-01-05", "2027-01-10", "2027-01-12"}
    places, _ = _split(root, never_holdout=[g for g in GAMES if g not in allowed])
    assert {g for g, place in places.items() if place == "holdout"} == allowed


def test_the_games_we_have_used_are_never_holdout_by_default():
    from scout_amador.storage.games import choose_places

    config = load_config().split
    used = ["2026-11-11", "2026-12-09", "2026-12-13", "2026-12-16"]
    assert (config.tune, config.holdout, config.never_holdout) == (5, 5, used)
    others = GAMES[:7]
    without_the_rule = choose_places([*used, *others], {}, config.model_copy(update={"never_holdout": []}))
    assert "holdout" in {without_the_rule[g] for g in used}
    places = choose_places([*used, *others], {}, config)
    assert "holdout" not in {places[g] for g in used}


def test_a_saved_holdout_game_added_to_the_list_later_is_refused(root: Path):
    _split(root)
    before = (root / "registry.json").read_bytes()
    with pytest.raises(ScoutError, match=f"{HOLDOUT} is saved as holdout"):
        _split(root, never_holdout=[HOLDOUT])
    assert (root / "registry.json").read_bytes() == before


# Refusals, with nothing written


def test_no_incoming_or_no_game_or_too_few_is_refused(tmp_path: Path):
    with pytest.raises(ScoutError, match="no folder"):
        _split(tmp_path)
    (tmp_path / "incoming").mkdir()
    with pytest.raises(ScoutError, match="no game in"):
        _split(tmp_path)
    for game in GAMES[:10]:  # 5 and 5, and none left for train
        _add(tmp_path, game)
    with pytest.raises(ScoutError, match="too few games"):
        _split(tmp_path)
    assert not (tmp_path / "registry.json").exists()


def test_too_few_games_for_holdout_is_refused(root: Path):
    # Four may be holdout, and the other nine are enough for tune and train.
    with pytest.raises(ScoutError, match="too few games"):
        _split(root, never_holdout=GAMES[:9])
    assert not (root / "registry.json").exists()


def test_a_tune_that_grew_past_the_saved_games_is_refused(root: Path):
    # Saved games keep their places, so tune stays at five while train still has three.
    _split(root)
    before = (root / "registry.json").read_bytes()
    with pytest.raises(ScoutError, match="too few games"):
        _split(root, tune=6)
    assert (root / "registry.json").read_bytes() == before


def test_the_same_video_in_two_games_is_refused(root: Path):
    _add(root, "2027-01-20")
    (root / "incoming/2027-01-20/GOPR0001.MP4").write_bytes(f"GOPR0001.MP4 of {TRAIN}".encode())
    with pytest.raises(ScoutError, match=f"2027-01-20/GOPR0001.MP4 is the same video as .*{TRAIN}"):
        _split(root)
    assert not (root / "registry.json").exists()


def _line_with(text: str, needle: str) -> str:
    return next(line for line in text.splitlines() if needle in line)


def test_videos_swapped_between_games_are_refused_and_say_what_to_do(root: Path):
    holdout_video = root / "incoming" / HOLDOUT / "GOPR0001.MP4"
    train_video = root / "incoming" / TRAIN / "GOPR0001.MP4"
    _split(root)
    holdout_print, train_print = fingerprint(holdout_video), fingerprint(train_video)
    holdout_bytes, train_bytes = holdout_video.read_bytes(), train_video.read_bytes()
    holdout_video.write_bytes(train_bytes)  # each video is now in the other game's folder
    train_video.write_bytes(holdout_bytes)
    before = (root / "registry.json").read_bytes()

    with pytest.raises(ScoutError) as refused:
        _split(root)

    message = str(refused.value)
    assert "registry.json" in message
    assert holdout_print in message and train_print in message
    assert HOLDOUT in _line_with(message, holdout_print)  # the entry to remove is in that game
    assert TRAIN in _line_with(message, train_print)
    assert "back" in message  # the other choice: put the videos back
    assert (root / "registry.json").read_bytes() == before

    # Doing what the message says: remove the entries whose fingerprints it gives, then split again.
    given = set(re.findall(r"\b[0-9a-f]{32}\b", message))
    saved = _saved(root)
    for game in saved["games"]:
        game["files"] = [f for f in game["files"] if f["fingerprint"] not in given]
    (root / "registry.json").write_text(json.dumps(saved))
    places, _ = _split(root)
    assert places == PLACES
    files = {g["id"]: [f["fingerprint"] for f in g["files"]] for g in _saved(root)["games"]}
    assert files[HOLDOUT] == [fingerprint(holdout_video)]
    assert files[TRAIN] == [fingerprint(train_video)]


def test_a_video_moved_under_another_name_is_refused_until_it_is_put_back(root: Path):
    _split(root)
    before = (root / "registry.json").read_bytes()
    video = root / "incoming" / HOLDOUT / "GOPR0001.MP4"
    moved = root / "incoming" / TRAIN / "GO990001.MP4"
    video.rename(moved)

    with pytest.raises(ScoutError) as refused:
        _split(root)
    line = _line_with(str(refused.value), fingerprint(moved))
    assert f"incoming/{TRAIN}/GO990001.MP4 was in {HOLDOUT}" in line
    assert (root / "registry.json").read_bytes() == before

    moved.rename(video)
    places, _ = _split(root)
    assert places == PLACES
    assert (root / "registry.json").read_bytes() == before


def test_one_video_saved_under_two_games_and_in_neither_folder_is_still_refused(root: Path):
    _split(root)
    holdout_video = root / "incoming" / HOLDOUT / "GOPR0001.MP4"
    train_video = root / "incoming" / TRAIN / "GOPR0001.MP4"
    shared = fingerprint(holdout_video)
    holdout_video.write_bytes(b"replaced in the holdout game")  # the saved video is in neither folder now
    train_video.write_bytes(b"replaced in the train game")
    saved = _saved(root)
    next(g for g in saved["games"] if g["id"] == TRAIN)["files"].append(
        {"path": f"incoming/{TRAIN}/GOPR0001.MP4", "fingerprint": shared}
    )
    (root / "registry.json").write_text(json.dumps(saved))
    before = (root / "registry.json").read_bytes()

    with pytest.raises(ScoutError, match="is the same video as"):
        _split(root)
    assert (root / "registry.json").read_bytes() == before


@pytest.mark.parametrize(
    "text",
    [
        "{",
        '{"games": [{"id": "2027-01-01", "place": "test", "files": []}]}',
        '{"games": [{"id": "a", "place": "tune", "files": []}, {"id": "a", "place": "tune", "files": []}]}',
    ],
)
def test_a_registry_that_cannot_be_read_stops_everything_and_stays(root: Path, text: str):
    from scout_amador.pipeline.split import refuse_holdout

    (root / "registry.json").write_text(text)
    with pytest.raises(ScoutError, match="cannot read the game registry"):
        _split(root)
    with pytest.raises(ScoutError, match="cannot read the game registry"):
        refuse_holdout(_workspace(root, "clip1"))
    assert (root / "registry.json").read_text() == text


# Holdout games stay out of tuning and training


def _workspace(root: Path, name: str, video: Path | None = None, cut_from: str | None = None) -> Workspace:
    ws = Workspace(root, name)
    mark = fingerprint(video) if video else f"own-{name}"
    ws.create(
        GameInfo(
            id=name,
            kind="game",
            fps=30.0,
            width=1920,
            height=1080,
            files=[SourceFile(path="missing.mp4", frames=30, fingerprint=mark)],
            cut_from=CutFrom(game=cut_from, start_s=0.0) if cut_from else None,
        )
    )
    return ws


COMMANDS = [
    ["export", "a-clip"],
    ["export", "a-clip", "--format", "wasb"],
    ["bench", "a-clip", "--model", "rfdetr-small@1280"],
    ["score-attacks", "a-clip", "missing.csv"],
    ["score-possession", "a-clip", "missing.csv"],
    ["score-players", "a-clip"],
]


@pytest.mark.parametrize("command", COMMANDS, ids=lambda c: " ".join(c))
@pytest.mark.parametrize("place", ["holdout", "train", "no registry"])
def test_commands_that_tune_or_train_refuse_a_holdout_clip(root, monkeypatch, command, place):
    from scout_amador.cli.main import app

    if place != "no registry":
        _split(root)
    _workspace(root, "a-clip", cut_from=TRAIN if place == "train" else HOLDOUT)
    monkeypatch.setenv("SCOUT_DATA", str(root))
    before = sorted(root.rglob("*"))

    error = CliRunner().invoke(app, command).exception

    # The workspace is bare, so a clip that isn't refused stops at the labels, run or clips it lacks.
    assert isinstance(error, ScoutError)
    assert (f"from {HOLDOUT}, a holdout game" in str(error)) == (place == "holdout")
    assert ("holdout" in str(error)) == (place == "holdout")
    assert sorted(root.rglob("*")) == before


@pytest.mark.parametrize("command", [c for c in COMMANDS if c[0] != "export"], ids=lambda c: " ".join(c))
def test_commands_that_tune_still_accept_a_tune_clip(root, monkeypatch, command):
    from scout_amador.cli.main import app

    _split(root)
    _workspace(root, "a-clip", cut_from="2027-01-05")  # a tune game in PLACES
    monkeypatch.setenv("SCOUT_DATA", str(root))

    error = CliRunner().invoke(app, command).exception

    # The clip is bare, so it stops at what it lacks: the split doesn't refuse it.
    assert isinstance(error, ScoutError)
    assert "tune game" not in str(error)


def test_every_way_to_recognise_a_holdout_game(root: Path):
    from scout_amador.pipeline.split import refuse_holdout

    _split(root)
    video = root / "incoming" / HOLDOUT / "GOPR0001.MP4"
    refused = [
        _workspace(root, "friday", video),  # by its file
        _workspace(root, "friday-000100", cut_from="friday"),
        _workspace(root, "cut-again", cut_from="friday-000100"),
        _workspace(root, f"{HOLDOUT}-part1"),  # encoded again
        _workspace(root, "from-part1", cut_from=f"{HOLDOUT}-part1"),
        _workspace(root, "orphan", cut_from=HOLDOUT),  # its game isn't in games/
    ]
    for ws in refused:
        with pytest.raises(ScoutError, match=f"{ws.id}' is from {HOLDOUT}, a holdout game"):
            refuse_holdout(ws)


def test_what_is_not_from_a_holdout_game_is_allowed(root: Path):
    from scout_amador.pipeline.split import refuse_holdout

    _split(root)
    refuse_holdout(_workspace(root, "clip01"))
    refuse_holdout(_workspace(root, f"{HOLDOUT}1"))
    refuse_holdout(_workspace(root, "train", root / "incoming" / TRAIN / "GOPR0001.MP4"))
    refuse_holdout(_workspace(root, "tune", root / "incoming/2027-01-05/GOPR0001.MP4"))
    refuse_holdout(_workspace(root, "loop-a", cut_from="loop-b"))
    refuse_holdout(_workspace(root, "loop-b", cut_from="loop-a"))


def test_training_refuses_every_way_to_recognise_a_tune_or_holdout_game(root: Path):
    from scout_amador.pipeline.split import refuse_unless_train

    _split(root)
    tune = "2027-01-05"
    for game, place in [(tune, "tune"), (HOLDOUT, "holdout")]:
        refused = [
            _workspace(root, f"{place}-file", root / "incoming" / game / "GOPR0001.MP4"),
            _workspace(root, f"{place}-cut-again", cut_from=f"{place}-file"),
            _workspace(root, f"{game}-part1"),  # encoded again
            _workspace(root, f"{place}-orphan", cut_from=game),  # its game isn't in games/
        ]
        for ws in refused:
            with pytest.raises(ScoutError, match=f"{ws.id}' is from {game}, a {place} game"):
                refuse_unless_train(ws)


def test_training_allows_train_games_and_what_is_outside_the_split(root: Path):
    from scout_amador.pipeline.split import refuse_unless_train

    before_the_split = _workspace(root, "early", cut_from="2027-01-05")
    refuse_unless_train(before_the_split)  # no registry yet
    _split(root)
    refuse_unless_train(_workspace(root, "clip01"))
    refuse_unless_train(_workspace(root, "2027-01-051"))
    refuse_unless_train(_workspace(root, "train", root / "incoming" / TRAIN / "GOPR0001.MP4"))
    refuse_unless_train(_workspace(root, "loop-a", cut_from="loop-b"))
    refuse_unless_train(_workspace(root, "loop-b", cut_from="loop-a"))


def test_a_holdout_clip_can_still_be_listed_and_labelled(root: Path, monkeypatch):
    from scout_amador.cli.main import app
    from scout_amador.pipeline.label import open_session

    _split(root)
    ws = _workspace(root, "a-clip", cut_from=HOLDOUT)
    ws.frames_dir.mkdir()
    for n in range(30):
        (ws.frames_dir / f"{n}.jpg").write_bytes(b"")
    open_session(ws, None, lambda _: None)
    monkeypatch.setenv("SCOUT_DATA", str(root))
    result = CliRunner().invoke(app, ["games", "list"])
    assert result.exit_code == 0
    assert "a-clip" in result.output
