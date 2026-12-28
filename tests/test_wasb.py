"""WASB in the benchmark: its network, the windows, candidates from heat, and its name."""

from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest

from scout_amador.core.errors import ScoutError
from scout_amador.detection.registry import make_detector, parse_spec, parse_wasb

PUBLISHED = Path(__file__).parents[1] / "data/experiments/2026-12-25-wasb-clip01/wasb_soccer_best.pth.tar"
WIDTH, HEIGHT = 1920, 1080


def _save_weights(path: Path, prefix: str = "") -> Path:
    import torch

    from scout_amador.detection.wasb_net import WasbNet

    named = {prefix + name: w for name, w in WasbNet().state_dict().items()}
    torch.save({"model_state_dict": named}, path)
    return path


@pytest.fixture
def wasb(tmp_path, monkeypatch):
    """Builds a Wasb whose heat is high where each frame is bright: about 1 at white, 0.5 at mid grey."""

    from scout_amador.detection.wasb import Wasb
    from scout_amador.detection.wasb_net import WasbNet

    def bright(self, x):
        red = x[:, ::3] * 0.229 + 0.485  # back to 0-1
        return 10 * (red - 0.5)

    monkeypatch.setattr(WasbNet, "forward", bright)
    weights = _save_weights(tmp_path / "wasb.pth.tar")
    return lambda window, crop_top=0.0: Wasb(window, weights, "cpu", crop_top)


def _image(*dots, width: int = WIDTH, height: int = HEIGHT) -> np.ndarray:
    """A black frame with a square of 13 px around each (x, y, brightness)."""
    rgb = np.zeros((height, width, 3), np.uint8)
    for x, y, brightness in dots:
        rgb[max(0, y - 6) : y + 7, max(0, x - 6) : x + 7] = brightness
    return rgb


def _found(detector, *dots, **size) -> np.ndarray:
    image = _image(*dots, **size)
    first, second, third = detector([image] * 3)
    assert np.array_equal(first, second) and np.array_equal(first, third)
    return first


# The network


def test_the_network_gives_one_map_per_frame_at_the_size_it_got():
    import torch

    from scout_amador.detection.wasb_net import WasbNet

    with torch.inference_mode():
        assert WasbNet().eval()(torch.zeros(1, 9, 64, 96)).shape == (1, 3, 64, 96)


@pytest.mark.footage
def test_the_published_weights_load_with_every_name_matched():
    from scout_amador.detection.wasb import Wasb

    if not PUBLISHED.exists():
        pytest.skip("the published weights aren't in data/")
    found = Wasb(512, PUBLISHED, "cpu")([np.zeros((288, 512, 3), np.uint8)] * 3)
    assert [c.shape[1] for c in found] == [3, 3, 3]


@pytest.mark.footage
def test_the_published_weights_give_the_heat_they_gave_before():
    """The figures are those of this code on 2026-12-28, on the CPU. They hold what the network computes."""
    from scout_amador.detection.wasb import Wasb

    if not PUBLISHED.exists():
        pytest.skip("the published weights aren't in data/")
    balls = [(200, 140), (212, 135), (224, 130)]
    images = []
    for x, y in balls:
        rgb = np.full((288, 512, 3), (60, 120, 40), np.uint8)
        rgb[60:110, 90:110] = (30, 60, 200)
        rgb[180:230, 300:320] = (200, 30, 40)
        rgb[y - 3 : y + 4, x - 3 : x + 4] = (250, 240, 200)
        images.append(rgb)
    (maps,) = Wasb(512, PUBLISHED, "cpu")._heat(images, [(0, 0)])
    heat = [[m[y, x] for x, y in balls] for m in maps]
    # A wrong mean for green moves no value by more than 0.014, so the tolerance is small.
    expected = [[0.1145, 0.0797, 0.0373], [0.0174, 0.6568, 0.0769], [0.0061, 0.0225, 0.2760]]
    assert np.array(heat) == pytest.approx(np.array(expected), abs=0.002)


def test_weights_saved_from_several_gpus_load_too(tmp_path):
    from scout_amador.detection.wasb import Wasb

    assert Wasb(512, _save_weights(tmp_path / "several.pth", "module."), "cpu").describe()["model"] == "wasb"


# The windows


@pytest.mark.parametrize("window", [512, 900, 1920])
@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (2334, 1160)])
@pytest.mark.parametrize("top", [0, 300])
def test_windows_cover_the_frame_and_overlap_by_a_fifth(window, width, height, top):
    from scout_amador.detection.wasb import windows

    tall = round(window * 288 / 512)
    corners = windows(width, height, window, top)
    xs, ys = (sorted({c[i] for c in corners}) for i in (0, 1))
    assert len(corners) == len(xs) * len(ys)  # a full grid
    for starts, begin, end, size in ((xs, 0, width, window), (ys, top, height, tall)):
        assert starts[0] == begin
        assert starts[-1] + size >= end
        for a, b in pairwise(starts):
            assert a + size - b >= size / 5


def test_a_window_as_wide_as_a_1080p_frame_is_the_only_one():
    from scout_amador.detection.wasb import windows

    assert windows(1920, 1080, 1920) == [(0, 0)]
    assert windows(1920, 1080, 1920, top=300) == [(0, 300)]


# From heat to candidates


@pytest.mark.parametrize(
    ("x", "y"),
    [
        (8, 8),  # a corner of the frame
        (1911, 1071),  # the other corner
        (960, 540),  # in the middle
        (600, 340),  # in four windows of 900 px
    ],
)
def test_a_ball_comes_back_once_where_it_is(wasb, x, y):
    found = _found(wasb(900), (x, y, 255))
    assert len(found) == 1
    assert found[0, :2] == pytest.approx((x, y), abs=2)
    assert 0.9 < found[0, 2] <= 1


def test_the_chosen_spot_is_in_four_windows():
    """What the test above relies on."""
    from scout_amador.detection.wasb import windows

    def holds(x, y):
        return x <= 590 and x + 900 >= 610 and y <= 330 and y + 506 >= 350

    assert sum(holds(*corner) for corner in windows(1920, 1080, 900)) == 4


def test_of_two_copies_the_stronger_heat_stays():
    from scout_amador.detection.wasb import _without_copies

    found = _without_copies([(100, 100, 0.4, 0), (106, 100, 0.8, 1), (112, 100, 0.3, 1)], WIDTH, HEIGHT)
    # The third is 6 px from the second, but one window saw both, so they are two things.
    assert found.tolist() == [[106, 100, 0.8], [112, 100, 0.3]]


def test_the_distance_between_copies_follows_the_height_of_the_frame():
    from scout_amador.detection.wasb import _without_copies

    pair = [(100, 100, 0.8, 0), (108, 100, 0.4, 1)]
    assert len(_without_copies(pair, 1920, 1080)) == 1
    assert len(_without_copies(pair, 960, 540)) == 2


def test_two_balls_in_one_window_both_stay_strongest_first(wasb):
    found = _found(wasb(900), (400, 300, 150), (440, 300, 255))
    assert found[:, 0] == pytest.approx([440, 400], abs=2)
    assert found[0, 2] > found[1, 2]


def test_a_heat_of_a_fifth_is_a_candidate_and_a_twentieth_is_not(wasb):
    found = _found(wasb(900), (400, 300, 92), (800, 300, 52))
    assert len(found) == 1
    assert found[0, :2] == pytest.approx((400, 300), abs=2)
    assert found[0, 2] == pytest.approx(0.2, abs=0.02)


def test_a_black_frame_gives_an_empty_array(wasb):
    assert _found(wasb(900)).shape == (0, 3)


def test_each_frame_gets_its_own_heat(wasb):
    images = [_image((x, 500, 255)) for x in (300, 900, 1500)]
    assert [c[:, 0].round(-1).tolist() for c in wasb(900)(images)] == [[300], [900], [1500]]


def test_nothing_is_found_above_the_crop(wasb):
    found = _found(wasb(900, crop_top=0.3), (500, 200, 255), (500, 700, 255))
    assert len(found) == 1
    assert found[0, :2] == pytest.approx((500, 700), abs=2)


def test_nothing_is_found_outside_the_frame(tmp_path, monkeypatch):
    """The window is taller than the frame. Heat in its black part isn't a candidate."""
    import torch

    from scout_amador.detection.wasb import Wasb
    from scout_amador.detection.wasb_net import WasbNet

    def heat_at_the_bottom(self, x):
        out = torch.full((len(x), 3, 288, 512), -20.0)
        out[..., 280:, 100:110] = 20
        return out

    monkeypatch.setattr(WasbNet, "forward", heat_at_the_bottom)
    detector = Wasb(2334, _save_weights(tmp_path / "w.pth"), "cpu")
    assert _found(detector, width=2334, height=1160).shape == (0, 3)


# The name


def test_the_name_gives_the_window_and_the_weights(tmp_path):
    odd = tmp_path / "a:b.pth.tar"
    odd.touch()
    assert parse_wasb(f"wasb@900:{odd}") == (900, odd)
    assert parse_wasb(f"wasb:{odd}") == (512, odd)
    assert parse_wasb("rfdetr-small@1280") is None


def test_a_bad_name_is_refused(tmp_path):
    weights = tmp_path / "w.pth"
    weights.touch()
    for bad in ("wasb", "wasb@900", "wasb@:x", "wasb:", f"wasb@wide:{weights}", f"wasb+3tiles:{weights}"):
        with pytest.raises(ScoutError, match=r"expected wasb\[@<window width>\]:<weights>"):
            parse_wasb(bad)
    with pytest.raises(ScoutError, match="at least 128 pixels wide, got 10"):
        parse_wasb(f"wasb@10:{weights}")
    for missing in (tmp_path / "none.pth", tmp_path):  # a folder isn't a weights file either
        with pytest.raises(ScoutError, match=r"no such weights file: .*; expected wasb"):
            parse_wasb(f"wasb@900:{missing}")
    with pytest.raises(ScoutError, match=r"unknown model 'yolo'.*wasb"):
        parse_spec("yolo")


def test_only_the_benchmark_runs_wasb(tmp_path):
    empty = tmp_path / "w.pth"  # not weights at all, so opening it would give another error
    empty.touch()
    with pytest.raises(ScoutError, match="WASB runs only in `scout bench`"):
        make_detector(f"wasb@900:{empty}")


def test_a_file_that_is_not_wasbs_weights_is_refused(tmp_path):
    import torch

    from scout_amador.detection.wasb import Wasb

    text = tmp_path / "notes.pth"
    text.write_text("not weights")
    with pytest.raises(ScoutError, match=r"can't open the weights .*notes\.pth"):
        Wasb(900, text, "cpu")
    for i, other in enumerate(({"model_state_dict": {"a": torch.zeros(1)}}, {"model": {}}, [1, 2])):
        path = tmp_path / f"other{i}.pth"
        torch.save(other, path)
        with pytest.raises(ScoutError, match=rf"other{i}\.pth are not WASB's"):
            Wasb(900, path, "cpu")


def test_code_in_a_weights_file_never_runs(tmp_path):
    import torch

    from scout_amador.detection.wasb import Wasb

    marker, path = tmp_path / "it ran", tmp_path / "armed.pth"

    class Armed:
        def __reduce__(self):
            return Path.touch, (marker,)

    torch.save({"model_state_dict": Armed()}, path)
    with pytest.raises(ScoutError, match="can't open the weights"):
        Wasb(512, path, "cpu")
    assert not marker.exists()
    torch.load(path, weights_only=False)  # the file does run code when it is let
    assert marker.exists()
