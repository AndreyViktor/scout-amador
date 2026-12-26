"""Train RF-DETR Small on a folder in its COCO layout. The only place that calls rfdetr's training."""

from importlib.metadata import version
from importlib.util import find_spec
from pathlib import Path

from scout_amador.core.config import TrainingConfig
from scout_amador.core.errors import ScoutError

from .rfdetr import device_name, pick_device


def check_training_packages() -> None:
    if find_spec("pytorch_lightning") is None:
        raise ScoutError("the training packages aren't installed; use `uv sync --group train`")


def train_rfdetr(dataset: Path, out: Path, c: TrainingConfig, device: str) -> tuple[Path, Path]:
    """Train from the stock weights, with rfdetr's files in `out`. Gives the best weights and the metrics.

    What isn't in the settings is rfdetr's default. It logs to files only, never to a service.
    """
    import rfdetr

    picked = pick_device(device)
    rfdetr.RFDETRSmall(device=picked).train(
        dataset_dir=str(dataset),
        output_dir=str(out),
        device=picked,
        resolution=c.resolution,
        epochs=c.epochs,
        batch_size=c.batch_size,
        grad_accum_steps=c.grad_accum_steps,
        num_workers=c.workers,
        seed=c.seed,
        tensorboard=False,
        progress_bar="tqdm",
    )
    weights, metrics = out / "checkpoint_best_total.pth", out / "metrics.csv"
    if not weights.is_file():
        raise ScoutError(f"the training ended without weights; what it left is in {out}")
    return weights, metrics


def training_setup(device: str, packages: tuple[str, ...]) -> dict[str, str]:
    """What the training ran on, for its record: the device, and the versions of these packages."""
    return {"device": device_name(device), **{name: version(name) for name in packages}}
