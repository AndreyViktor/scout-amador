"""Overlapping tiles as a detector: where they are, how their boxes are joined, and their model names."""

import numpy as np
import pytest

from scout_amador.core.errors import ScoutError
from scout_amador.detection.base import CropTop, Detections
from scout_amador.detection.registry import make_detector, parse_spec

W, H = 1000, 200  # with 2 tiles: 0-550 and 450-1000
PERSON, BALL, OTHER = "person", "ball", "other"


def detections(*found) -> Detections:
    """Each is (kind, score, x1, y1, x2, y2)."""
    boxes = np.array([f[2:] for f in found], float).reshape(-1, 4)
    kinds = [f[0] for f in found]
    return Detections(
        boxes,
        np.array([f[1] for f in found], float),
        np.array([k == PERSON for k in kinds], bool),
        np.array([k == BALL for k in kinds], bool),
    )


class Dots:
    """Finds the single bright dot of an image, as a ball, and records the images it gets."""

    def __init__(self):
        self.shapes, self.columns, self.asked = [], [], None

    def __call__(self, rgb):
        assert rgb.flags["C_CONTIGUOUS"]
        self.shapes.append(rgb.shape)
        # The second channel, and the third times 256, hold each column's number.
        first, last = rgb[0, 0].astype(int), rgb[0, -1].astype(int)
        self.columns.append((first[1] + 256 * first[2], last[1] + 256 * last[2]))
        ys, xs = np.nonzero(rgb[..., 0])
        if not len(xs):
            return detections()
        return detections((BALL, 0.9, xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))

    def batch(self, images, half=False):
        assert half
        return [self(i) for i in images]

    def tensorrt(self, batch, height, width):
        self.asked = (batch, height, width)
        return lambda images: [self(i) for i in images]

    def describe(self):
        return {"model": "dots"}


class Fixed:
    """Gives the boxes set for each tile, in that tile's pixels."""

    def __init__(self, *per_tile):
        self.per_tile = iter(per_tile)

    def __call__(self, rgb):
        return detections(*next(self.per_tile))


def image(width: int, height: int, dot: tuple[int, int] | None = None) -> np.ndarray:
    rgb = np.zeros((height, width, 3), np.uint8)
    rgb[..., 1], rgb[..., 2] = np.arange(width) % 256, np.arange(width) // 256
    if dot:
        x, y = dot
        rgb[y : y + 6, x : x + 6, 0] = 255
    return rgb


def joined(*per_tile) -> list[tuple]:
    """(kind, score, x1, x2) of what comes back from tiles that saw these boxes."""
    from scout_amador.detection.tiles import Tiles

    d = Tiles(Fixed(*per_tile), len(per_tile))(image(W, H))
    kinds = [PERSON if p else BALL if b else OTHER for p, b in zip(d.is_person, d.is_ball, strict=True)]
    return sorted((k, float(s), *b[[0, 2]].tolist()) for k, s, b in zip(kinds, d.score, d.xyxy, strict=True))


@pytest.mark.parametrize("width", [1920, 2334])
@pytest.mark.parametrize("count", [2, 5, 9])
def test_tiles_cover_the_width_and_overlap_by_a_tenth(width, count):
    from scout_amador.detection.tiles import Tiles

    inner = Dots()
    Tiles(inner, count)(image(width, 40))
    assert len(inner.shapes) == count
    assert len(set(inner.shapes)) == 1
    assert inner.shapes[0][0] == 40
    assert (inner.columns[0][0], inner.columns[-1][1]) == (0, width - 1)
    for (_, end), (start, _) in zip(inner.columns, inner.columns[1:], strict=False):
        assert end + 1 - start == pytest.approx(0.1 * width, abs=1)


@pytest.mark.parametrize("width", [1920, 2334])
@pytest.mark.parametrize("count", [2, 5, 9])
@pytest.mark.parametrize("crop", [0, 0.3])
def test_boxes_come_back_in_full_frame_pixels(width, count, crop):
    from scout_amador.detection.tiles import Tiles

    detector = Tiles(Dots(), count)
    if crop:
        detector = CropTop(detector, crop)
    # The first tile, the middle, the last tile, and each place where the next tile begins or the last ended.
    for x in (3, width // 2, width - 9, round(width / count), round(width / count + 0.1 * width)):
        d = detector(image(width, 200, (x, 150)))
        assert d.xyxy.tolist() == [[x, 150, x + 6, 156]]
        assert d.is_ball.tolist() == [True]


def test_a_tiled_model_with_a_crop_gets_both(monkeypatch):
    from scout_amador.detection import rfdetr

    inner = Dots()
    monkeypatch.setattr(rfdetr, "RfdetrDetector", lambda *_: inner)
    detector = make_detector("rfdetr-small@1280+3tiles", "cpu", 0.25)
    assert detector(image(W, H, (500, 150))).xyxy.tolist() == [[500, 150, 506, 156]]
    assert inner.shapes == [(150, 400, 3)] * 3
    about = detector.describe()
    assert (about["crop_top"], about["tiles"]) == ("0.25", "3")


def test_a_ball_that_two_tiles_see_comes_back_once_with_the_better_score():
    assert joined([(BALL, 0.4, 500, 50, 510, 60)], [(BALL, 0.6, 52, 50, 62, 60)]) == [(BALL, 0.6, 502, 512)]


def test_two_balls_apart_both_stay():
    assert len(joined([(BALL, 0.4, 500, 50, 510, 60)], [(BALL, 0.6, 70, 50, 80, 60)])) == 2


def test_a_cut_person_gives_way_to_the_whole_one():
    # 530-550 of a person who is at 530-600: too little for the intersection over union alone.
    cut, whole = (PERSON, 0.9, 530, 50, 550, 150), (PERSON, 0.5, 80, 50, 150, 150)
    assert joined([cut], [whole]) == [(PERSON, 0.5, 530, 600)]


def test_the_same_on_the_left_edge():
    whole, cut = (PERSON, 0.5, 400, 50, 470, 150), (PERSON, 0.9, 0, 50, 20, 150)
    assert joined([whole], [cut]) == [(PERSON, 0.5, 400, 470)]


def test_a_cut_box_that_no_other_tile_saw_stays():
    assert joined([(PERSON, 0.9, 530, 50, 550, 150)], []) == [(PERSON, 0.9, 530, 550)]


def test_a_box_at_the_images_own_edge_is_not_cut():
    # With 9 tiles, the first is 0-200 and the second 100-300. Whole boxes are compared by score.
    at_edge, next_tile = (PERSON, 0.9, 0, 50, 180, 150), (PERSON, 0.5, 5, 50, 80, 150)
    assert joined([at_edge], [next_tile], *[[]] * 7) == [(PERSON, 0.9, 0, 180)]


def test_people_who_overlap_in_one_tile_both_stay():
    people = [(PERSON, 0.9, 460, 50, 500, 150), (PERSON, 0.8, 465, 50, 505, 150)]
    assert len(joined(people, [])) == 2


def test_two_people_who_overlap_a_little_in_two_tiles_both_stay():
    # 460-500 and 487-527: an intersection over union of 0.19.
    assert len(joined([(PERSON, 0.9, 460, 50, 500, 150)], [(PERSON, 0.8, 37, 50, 77, 150)])) == 2


def test_a_small_whole_person_in_front_of_a_big_one_stays():
    # Three quarters of 460-480 are inside 465-535, but no tile cut it.
    small, big = (PERSON, 0.5, 460, 100, 480, 150), (PERSON, 0.9, 15, 50, 85, 150)
    assert len(joined([small], [big])) == 2


def test_a_cut_person_goes_only_when_the_whole_one_covers_most_of_it():
    cut = (PERSON, 0.9, 500, 50, 550, 150)
    assert len(joined([cut], [(PERSON, 0.5, 90, 50, 190, 150)])) == 2  # 540-640 covers a fifth
    # 520-640 covers 60%, with an intersection over union of 0.21.
    assert joined([cut], [(PERSON, 0.5, 70, 50, 190, 150)]) == [(PERSON, 0.5, 520, 640)]


@pytest.mark.parametrize(("end", "left"), [(549, 1), (540, 2)])
def test_a_box_is_cut_when_it_ends_at_the_tiles_edge_or_just_before(end, left):
    # The tile ends at 550. The other person, at 520-640, covers at least half of both boxes.
    assert len(joined([(PERSON, 0.9, 500, 50, end, 150)], [(PERSON, 0.5, 70, 50, 190, 150)])) == left


def test_a_box_at_the_images_right_edge_is_not_cut():
    # With 9 tiles, the eighth is 700-900 and the last 800-1000.
    before, at_edge = (PERSON, 0.5, 120, 50, 195, 150), (PERSON, 0.9, 20, 50, 200, 150)
    assert joined(*[[]] * 7, [before], [at_edge]) == [(PERSON, 0.9, 820, 1000)]


def test_a_removed_box_removes_nothing():
    # 475-515 is a copy of 460-500. It overlaps 490-530 just as much, and would remove it if it still counted.
    first, last = (PERSON, 0.9, 460, 50, 500, 150), (PERSON, 0.7, 490, 50, 530, 150)
    copy = (PERSON, 0.8, 25, 50, 65, 150)
    assert joined([first, last], [copy]) == [(PERSON, 0.7, 490, 530), (PERSON, 0.9, 460, 500)]


def test_different_classes_never_remove_each_other():
    box = (50, 50, 60, 60)
    assert len(joined([(PERSON, 0.9, 500, 50, 510, 60)], [(BALL, 0.5, *box), (OTHER, 0.4, *box)])) == 3


def test_no_box_at_all():
    from scout_amador.detection.tiles import Tiles

    d = Tiles(Fixed([], []), 2)(image(W, H))
    assert d.xyxy.shape == (0, 4)
    assert d.score.shape == d.is_person.shape == d.is_ball.shape == (0,)
    assert d.is_person.dtype == d.is_ball.dtype == bool


def test_batches_and_tensorrt_run_on_tiles_too():
    from scout_amador.detection.tiles import Tiles

    images = [image(W, H, (500, 50)), image(W, H, (20, 90))]
    alone = [Tiles(Dots(), 3)(i).xyxy.tolist() for i in images]
    assert alone == [[[500, 50, 506, 56]], [[20, 90, 26, 96]]]
    inner = Dots()
    tiles = Tiles(inner, 3)
    assert [d.xyxy.tolist() for d in tiles.batch(images, half=True)] == alone
    assert len(inner.shapes) == 6
    assert len(set(inner.shapes)) == 1
    run = tiles.tensorrt(2, H, W)
    assert inner.asked == (6, *inner.shapes[0][:2])
    assert [d.xyxy.tolist() for d in run(images)] == alone
    assert tiles.describe() == {"model": "dots", "tiles": "3", "tile_overlap": "0.1"}


@pytest.mark.parametrize("tiles", ["+0tiles", "+1tiles", "+10tiles"])
def test_a_wrong_number_of_tiles_is_refused(tiles):
    with pytest.raises(ScoutError, match="from 2 to 9"):
        parse_spec(f"rfdetr-small@1280{tiles}")


@pytest.mark.parametrize("tiles", ["+tiles", "+3"])
def test_a_malformed_tiles_part_is_refused(tiles):
    with pytest.raises(ScoutError, match="2 to 9>tiles"):
        parse_spec(f"rfdetr-small@1280{tiles}")


def test_tiles_go_with_the_long_side_and_the_weights(tmp_path):
    weights = tmp_path / "best.pth"
    weights.touch()
    s = parse_spec(f"rfdetr-small@1280+5tiles:{weights}")
    assert (s.long_side, s.tiles, s.weights) == (1280, 5, weights)
    s = parse_spec("rfdetr-small+5tiles")
    assert (s.long_side, s.tiles, s.weights) == (None, 5, None)
    assert parse_spec("rfdetr-small@1280").tiles is None
    with pytest.raises(ScoutError, match="no such weights file"):
        parse_spec(f"rfdetr-small:{weights}+5tiles")
