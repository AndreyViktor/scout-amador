"""WASB's tennis reader (tests/wasb/), loaded without installing WASB's dependencies.

The files in tests/wasb/ are WASB's own, unchanged (MIT, see tests/wasb/LICENSE.md). Two of their
imports are replaced here, because they aren't installed: omegaconf (only a type name) and pandas
(only read_csv, then column.tolist(), with whole numbers as int and an empty cell as NaN).
The package `utils` is a stand-in too, since importing WASB's real one pulls in torch.
"""

import csv
import importlib.util
import math
import sys
import types
from contextlib import contextmanager
from functools import cache
from pathlib import Path

HERE = Path(__file__).parent / "wasb"


class _Column:
    def __init__(self, values: list):
        self._values = values

    def tolist(self) -> list:
        return list(self._values)


class _Table:
    def __init__(self, columns: dict[str, list]):
        self._columns = columns

    def __getitem__(self, name: str) -> _Column:
        return _Column(self._columns[name])


def _cell(text: str):
    if text == "":
        return math.nan
    for kind in (int, float):
        try:
            return kind(text)
        except ValueError:
            pass
    return text


def _read_csv(path: str) -> _Table:
    with open(path, newline="") as file:
        rows = list(csv.DictReader(file))
    names = rows[0].keys() if rows else []
    return _Table({name: [_cell(row[name]) for row in rows] for name in names})


def _unsupported(*_args, **_kwargs):
    raise NotImplementedError("refining the ball positions is not part of the export")


def _load(name: str, file: str) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@contextmanager
def _stand_ins(modules: dict[str, types.ModuleType]):
    saved = {name: sys.modules.get(name) for name in modules}
    sys.modules.update(modules)
    try:
        yield
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


@cache
def _tennis_module() -> types.ModuleType:
    omegaconf = types.ModuleType("omegaconf")
    omegaconf.DictConfig = dict
    pandas = types.ModuleType("pandas")
    pandas.read_csv = _read_csv
    utils = types.ModuleType("utils")
    dataclasses = _load("_wasb_dataclasses", "dataclasses.py")
    utils.Center = dataclasses.Center
    utils.refine_gt_clip_tennis = _unsupported
    with _stand_ins({"omegaconf": omegaconf, "pandas": pandas, "utils": utils}):
        file = _load("_wasb_file", "file.py")
        utils.load_csv_tennis = file.load_csv_tennis
        return _load("_wasb_tennis", "tennis.py")


def open_export(root: Path, match: str):
    """WASB's Tennis object for one match folder of `root`, with its training windows.

    `train` holds the windows of 3 frames: 'frames' are the image paths, and 'annos' one dict per
    frame with the ball under 'center' (is_visible, x, y). `train_clip_gts` maps every frame path of
    each stretch to its centre, short stretches included.
    """
    dataset = {
        "root_dir": str(root),
        "ext": ".jpg",
        "csv_filename": "Label.csv",
        "visible_flags": [1, 2],
        "train": {"matches": [match], "num_clip_ratio": 1.0, "refine_npz_path": None},
        "test": {"matches": [], "num_clip_ratio": 1.0, "refine_npz_path": None},
    }
    cfg = {
        "dataset": dataset,
        "model": {"frames_in": 3, "frames_out": 3},
        "detector": {"step": 1},
        "dataloader": {"train": True, "train_clip": True, "test": False, "test_clip": False},
    }
    return _tennis_module().Tennis(cfg)
