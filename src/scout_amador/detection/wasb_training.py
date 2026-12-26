"""Train WASB's network from random weights, with its authors' published loss (ADR-029)."""

import csv
import math
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np
import torch
from torch import Tensor
from torch.nn.functional import binary_cross_entropy_with_logits
from torch.utils.data import DataLoader, Dataset

from scout_amador.core.config import WasbTrainingConfig
from scout_amador.core.errors import ScoutError

from . import wasb
from .rfdetr import pick_device
from .wasb_net import WasbNet

#: The heat around a ball: its value one RADIUS away, the RADIUS in pixels of the network's input, and the
#: value below which it is 0. With these, the few pixels next to the ball have a heat of 1.
HEAT, RADIUS, LEAST_HEAT = 0.6, 2.5, 0.5


class Sample(NamedTuple):
    #: 3 consecutive images of one size, and the ball in each, in pixels of the image. None: no ball.
    images: list[Path]
    balls: list[tuple[float, float] | None]


def wanted_heat(ball: tuple[float, float] | None) -> np.ndarray:
    """The map the network should give for a frame. `ball` is in pixels of the network's input."""
    if ball is None:
        return np.zeros((wasb.INPUT_HEIGHT, wasb.INPUT_WIDTH), np.float32)
    ys, xs = np.ogrid[: wasb.INPUT_HEIGHT, : wasb.INPUT_WIDTH]
    heat = HEAT * np.exp(1 - ((xs - ball[0]) ** 2 + (ys - ball[1]) ** 2) / RADIUS**2)
    return np.where(heat < LEAST_HEAT, 0, np.minimum(heat, 1)).astype(np.float32)


def heat_loss(logits: Tensor, wanted: Tensor) -> Tensor:
    """The quality focal loss with beta 2: pixels that are already right count for little."""
    entropy = binary_cross_entropy_with_logits(logits, wanted, reduction="none")
    return ((logits.sigmoid() - wanted) ** 2 * entropy).mean()


class _Samples(Dataset):
    """What the network takes and the maps it should give, for each sample."""

    def __init__(self, samples: list[Sample], mirror: bool):
        self._samples, self._mirror = samples, mirror

    def __len__(self) -> int:
        return len(self._samples)

    def __getitem__(self, i: int) -> tuple[Tensor, Tensor]:
        sample = self._samples[i]
        images = [_read(path) for path in sample.images]
        width = images[0].shape[1]
        k = wasb.INPUT_WIDTH / width
        x = wasb.network_input(images, 0, 0, width)
        wanted = np.stack([wanted_heat(b and (b[0] * k, b[1] * k)) for b in sample.balls])
        if self._mirror and torch.rand(()) < 0.5:
            x, wanted = x[..., ::-1].copy(), wanted[..., ::-1].copy()
        return torch.from_numpy(x), torch.from_numpy(wanted)


def _read(path: Path) -> np.ndarray:
    picture = cv2.imread(str(path))
    if picture is None:
        raise ScoutError(f"can't read the image {path}")
    return cv2.cvtColor(picture, cv2.COLOR_BGR2RGB)


def train_wasb(
    learn: list[Sample],
    check: list[Sample],
    out: Path,
    c: WasbTrainingConfig,
    workers: int,
    seed: int,
    device: str,
    say: Callable[[str], None],
) -> None:
    """Write weights.pth, of the epoch with the lowest loss on `check`, and metrics.csv, to `out`."""
    torch.manual_seed(seed)
    picked = pick_device(device)
    net = WasbNet().to(picked)
    learning = DataLoader(_Samples(learn, mirror=True), c.batch_size, shuffle=True, num_workers=workers)
    checking = DataLoader(_Samples(check, mirror=False), c.batch_size, num_workers=workers)
    optimiser = torch.optim.Adam(net.parameters(), c.learning_rate)
    thirds = [math.ceil(c.epochs / 3), math.ceil(2 * c.epochs / 3)]
    schedule = torch.optim.lr_scheduler.MultiStepLR(optimiser, thirds, gamma=0.1)

    best = math.inf
    with open(out / "metrics.csv", "w", newline="", encoding="utf-8") as f:
        table = csv.writer(f, lineterminator="\n")
        table.writerow(("epoch", "learning_rate", "train_loss", "valid_loss"))
        for epoch in range(1, c.epochs + 1):
            rate = optimiser.param_groups[0]["lr"]
            train_loss = _learn(net, learning, optimiser, picked)
            valid_loss = _check(net, checking, picked)
            schedule.step()
            table.writerow((epoch, rate, train_loss, valid_loss))
            f.flush()
            better = valid_loss < best  # never true of a loss that isn't a number
            if better:
                best = valid_loss
                torch.save({"model_state_dict": net.state_dict()}, out / "weights.pth")
            kept = ", the best so far" if better else ""
            say(f"epoch {epoch} of {c.epochs}: loss {train_loss:.3g}, on valid/ {valid_loss:.3g}{kept}")
    if best == math.inf:
        raise ScoutError(f"the training gave no weights: its loss was never a number, see {out}/metrics.csv")


def _learn(net: WasbNet, batches: DataLoader, optimiser: torch.optim.Optimizer, device: str) -> float:
    """One pass over the samples to learn from. Gives the mean loss."""
    net.train()
    total = 0.0
    for x, wanted in batches:
        loss = heat_loss(net(x.to(device)), wanted.to(device))
        optimiser.zero_grad()
        loss.backward()
        optimiser.step()
        total += loss.item() * len(x)
    return total / len(batches.dataset)


def _check(net: WasbNet, batches: DataLoader, device: str) -> float:
    """The mean loss on the samples that check the training, which change nothing in the network."""
    net.eval()
    total = 0.0
    with torch.inference_mode():
        for x, wanted in batches:
            total += heat_loss(net(x.to(device)), wanted.to(device)).item() * len(x)
    return total / len(batches.dataset)
