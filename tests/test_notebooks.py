"""A second training in one Colab session can't bring back the first one's weights (T301/6#R2).

Colab is simulated here, so nothing trains: the code cells run in one namespace, as IPython runs them.
Each `!` line goes to a fake shell, with its f-string filled from that namespace. The fake shell makes the
output folder the way `scout train` does, and the fake files.download reads the local disk. Only /content
moves into tmp_path.
"""

import json
import sys
import types
from pathlib import Path

import pytest

NOTEBOOKS = Path(__file__).parents[1] / "notebooks"
NAMES = ("weights.pth", "training.json", "metrics.csv")


def _cell(notebook: str, containing: str) -> str:
    cells = json.loads((NOTEBOOKS / notebook).read_text())["cells"]
    found = [c for c in cells if c["cell_type"] == "code" and containing in "".join(c["source"])]
    assert len(found) == 1, f"{notebook}: {len(found)} code cells with {containing!r}"
    return "".join(found[0]["source"])


class _Colab:
    """What a training leaves in the session, and what the download takes from it."""

    def __init__(self, endings: list[str]):
        self.endings = endings  # how each `scout train` ends: "trains", "crashes" or "refused"
        self.trainings = 0
        self.taken: dict[str, str] = {}

    def shell(self, command: str) -> None:
        if "scout train" not in command:
            return
        self.trainings += 1
        out = Path(command.split()[-1])
        ending = self.endings.pop(0)
        # scout train refuses a folder that exists, and "refused" stops before it makes one
        if out.exists() or ending == "refused":
            return
        out.mkdir(parents=True)
        if ending == "trains":
            for name in NAMES:
                (out / name).write_text(f"{name} from training {self.trainings}")

    def download(self, path: str) -> None:
        self.taken[Path(path).name] = Path(path).read_text()  # FileNotFoundError, as on Colab


def _exec(code: str, namespace: dict, content: Path) -> None:
    code = code.replace("/content", str(content))
    lines = code.splitlines()
    lines = [f"__shell__(f{line[1:].strip()!r})" if line.startswith("!") else line for line in lines]
    exec("\n".join(lines), namespace)


def _take(download: str, namespace: dict, content: Path, colab: _Colab) -> dict[str, str] | None:
    colab.taken = {}
    try:
        _exec(download, namespace, content)
    except FileNotFoundError:
        return None
    return colab.taken


@pytest.mark.parametrize("notebook", ["train_rfdetr.ipynb", "train_wasb.ipynb"])
@pytest.mark.parametrize("second", ["trains", "crashes", "refused"])
def test_a_second_training_in_one_session_takes_its_own_files_or_stops(
    tmp_path: Path, monkeypatch, notebook: str, second: str
):
    colab = _Colab(["trains", second])
    google = types.ModuleType("google")
    google_colab = types.ModuleType("google.colab")
    google_colab.files = types.SimpleNamespace(download=colab.download)
    google.colab = google_colab
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.colab", google_colab)
    content = tmp_path / "content"
    training, download = _cell(notebook, "scout train"), _cell(notebook, "files.download")
    namespace: dict = {"__shell__": colab.shell}

    _exec(training, namespace, content)
    first = _take(download, namespace, content, colab)
    assert first == {name: f"{name} from training 1" for name in NAMES}

    _exec(training, namespace, content)
    taken = _take(download, namespace, content, colab)
    if second == "trains":
        assert taken == {name: f"{name} from training 2" for name in NAMES}
    else:
        assert taken is None, f"the download took the first training's files: {taken}"
