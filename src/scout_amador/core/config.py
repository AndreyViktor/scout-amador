"""Typed settings. Values live in configs/default.yaml; these models only check them."""

from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .errors import ScoutError
from .types import Source

Point = tuple[float, float]
Polygon = list[Point]
Hsv = tuple[int, int, int]
Share = Field(ge=0.0, le=1.0)


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PitchConfig(Section):
    polygon: Polygon | None = Field(min_length=3)
    ball_margin: float = Field(ge=0)


class MotionConfig(Section):
    enabled: bool
    lag: int = Field(ge=1)
    threshold: int = Field(ge=1, le=255)
    min_area: float = Field(gt=0)
    max_area: float = Field(gt=0)
    max_side: float = Field(gt=0)
    min_side: float = Field(gt=0)
    max_per_frame: int = Field(ge=1)


class DetectConfig(Section):
    model: str
    crop_top: float = Field(ge=0, lt=1)
    min_person_score: float = Share
    min_ball_score: float = Share
    chunk_seconds: float = Field(gt=0)
    every: int = Field(ge=1)
    device: Literal["auto", "mps", "cuda", "cpu"]
    motion: MotionConfig


class PlayersConfig(Section):
    min_score: float = Share
    lost_seconds: float = Field(ge=0)
    track_activation_threshold: float = Share
    high_conf_det_threshold: float = Share
    minimum_consecutive_frames: int = Field(ge=1)


class CutsConfig(Section):
    min_change: float = Field(gt=0, le=1)
    min_colour_s: float = Field(gt=0, allow_inf_nan=False)


class KeeperZone(Section):
    team: str
    polygon: Polygon = Field(min_length=3)


class TeamsConfig(Section):
    names: list[str] = Field(min_length=1)
    colors: dict[str, list[tuple[Hsv, Hsv]]]
    min_share: float = Share
    min_ratio: float = Field(ge=1)
    min_votes: int = Field(ge=1)
    min_vote_share: float = Share
    keeper_zones: list[KeeperZone]
    keeper_zone_share: float = Share

    @model_validator(mode="after")
    def _known_teams(self) -> "TeamsConfig":
        unknown = [t for t in self.names if t not in self.colors]
        if unknown:
            raise ValueError(f"no colour range for team(s) {unknown}; known: {sorted(self.colors)}")
        stray = [z.team for z in self.keeper_zones if z.team not in self.names]
        if stray:
            raise ValueError(f"keeper zone for unknown team(s) {stray}")
        return self


class BallConfig(Section):
    sources: list[Source] = Field(min_length=1)
    min_score: float = Share
    static_max_share: float = Share
    static_cell_px: int = Field(ge=1)
    max_candidates: int = Field(ge=1)


class BallPathConfig(Section):
    max_gap_s: float = Field(ge=0, allow_inf_nan=False)
    max_speed: float = Field(gt=0, allow_inf_nan=False)
    start_cost: float = Field(ge=0, allow_inf_nan=False)
    gap_cost_per_s: float = Field(ge=0, allow_inf_nan=False)
    move_cost: float = Field(ge=0, allow_inf_nan=False)
    sighting_bonus: float = Field(ge=0, allow_inf_nan=False)
    motion_worth: float = Field(ge=0, allow_inf_nan=False)


class LinkingConfig(Section):
    max_gap_s: float = Field(ge=0, allow_inf_nan=False)
    reach: float = Field(gt=0, allow_inf_nan=False)
    reach_per_s: float = Field(ge=0, allow_inf_nan=False)
    max_colour_distance: float = Share
    gap_cost_per_s: float = Field(ge=0, allow_inf_nan=False)
    tie_margin: float = Field(ge=0, allow_inf_nan=False)


class PossessionConfig(Section):
    max_distance: float = Field(gt=0)
    in_box_distance: float = Field(ge=0)
    gap_tolerance_s: float = Field(ge=0)
    min_segment_s: float = Field(ge=0)
    merge_gap_s: float = Field(ge=0)


class EventsConfig(Section):
    long_gap_s: float
    medium_max_gap_s: float
    medium_min_visible: float = Share
    low_visible: float = Share


class ReviewConfig(Section):
    short_track_s: float
    ball_gap_s: float


class ReviewPageConfig(Section):
    before_s: float = Field(ge=0, allow_inf_nan=False)
    after_s: float = Field(ge=0, allow_inf_nan=False)
    part_s: float = Field(gt=0, allow_inf_nan=False)


class LabelPageConfig(Section):
    before_s: float = Field(ge=0, allow_inf_nan=False)
    after_s: float = Field(ge=0, allow_inf_nan=False)


class AttacksConfig(Section):
    goals: dict[Literal["left", "right"], Annotated[Polygon, Field(min_length=3)]]
    margin: float = Field(ge=0)
    looks_per_second: float = Field(gt=0)
    min_score: float = Share
    max_ball_size: float = Field(gt=0)
    visit_gap_s: float = Field(gt=0)
    min_sightings: int = Field(ge=1)
    before_s: float = Field(ge=0)
    after_s: float = Field(ge=0)


class ScoringConfig(Section):
    near_s: float = Field(ge=0)
    same_box_iou: float = Field(gt=0, le=1)
    min_stretch_s: float = Field(ge=0, allow_inf_nan=False)


class DraftConfig(Section):
    name: str
    model: str = Field(min_length=1)
    effort: Literal["low", "medium", "high", "xhigh", "max"]
    max_budget_usd: float = Field(gt=0)


class ExportConfig(Section):
    ball_box_px: float = Field(gt=0, allow_inf_nan=False)


class TrainingConfig(Section):
    every: int = Field(ge=1)
    crop_px: int = Field(gt=0, le=1080)
    crops: int = Field(ge=1)
    check_games: int = Field(ge=1)
    resolution: int = Field(gt=0, multiple_of=32)
    epochs: int = Field(ge=1)
    batch_size: int = Field(ge=1)
    grad_accum_steps: int = Field(ge=1)
    workers: int = Field(ge=0)
    seed: int = Field(ge=0)


class WasbTrainingConfig(Section):
    window_px: int = Field(ge=128, le=1080)
    epochs: int = Field(ge=1)
    batch_size: int = Field(ge=1)
    learning_rate: float = Field(gt=0, allow_inf_nan=False)


class SpeedConfig(Section):
    seconds: float = Field(gt=0, allow_inf_nan=False)
    batches: list[Annotated[int, Field(ge=1)]] = Field(min_length=1)


class SplitConfig(Section):
    tune: int = Field(ge=1)
    holdout: int = Field(ge=1)
    never_holdout: list[str]


class MomentsConfig(Section):
    bursts: int = Field(ge=1)
    burst_s: float = Field(gt=0, allow_inf_nan=False)
    clips: int = Field(ge=1)
    clip_s: float = Field(gt=0, allow_inf_nan=False)


class EngineConfig(Section):
    pitch: PitchConfig
    detect: DetectConfig
    players: PlayersConfig
    cuts: CutsConfig
    teams: TeamsConfig
    ball: BallConfig
    ball_path: BallPathConfig
    linking: LinkingConfig
    possession: PossessionConfig
    events: EventsConfig
    review: ReviewConfig
    review_page: ReviewPageConfig
    label_page: LabelPageConfig
    attacks: AttacksConfig
    scoring: ScoringConfig
    draft: DraftConfig
    export: ExportConfig
    training: TrainingConfig
    wasb_training: WasbTrainingConfig
    speed: SpeedConfig
    split: SplitConfig
    moments: MomentsConfig


def default_config_path() -> Path:
    """The packaged copy in a wheel, or configs/default.yaml in the repo."""
    packaged = Path(__file__).parents[1] / "default.yaml"
    return packaged if packaged.exists() else Path(__file__).parents[3] / "configs" / "default.yaml"


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _read(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except (OSError, yaml.YAMLError) as e:
        raise ScoutError(f"cannot read config {path}: {e}") from e
    if not isinstance(data, dict):
        raise ScoutError(f"config {path} must be a mapping of sections")
    return data


def load_config(*overrides: Path | dict[str, Any] | None) -> EngineConfig:
    """The defaults with each override applied in order; later ones win."""
    data = _read(default_config_path())
    for o in overrides:
        if o is not None:
            data = _merge(data, o if isinstance(o, dict) else _read(o))
    try:
        return EngineConfig.model_validate(data)
    except ValidationError as e:
        raise ScoutError(f"invalid config: {e}") from e
