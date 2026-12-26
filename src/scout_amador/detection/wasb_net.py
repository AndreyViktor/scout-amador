"""WASB's network: 3 frames in, one heat map of the ball for each.

The design is HRNet (Microsoft, MIT) as set up in WASB-SBDT (NTT Communications, MIT):
https://github.com/nttcom/WASB-SBDT. Written anew for that one set-up. The names of the parts are theirs, so
weights trained with their code load.
"""

from torch import Tensor, nn

#: Channels of each branch. Each branch works at half the size of the one before.
CHANNELS = (16, 32, 64, 128)


def _conv(inputs: int, outputs: int, size: int = 3, stride: int = 1, relu: bool = True) -> nn.Sequential:
    layers = [nn.Conv2d(inputs, outputs, size, stride, size // 2, bias=False), nn.BatchNorm2d(outputs)]
    return nn.Sequential(*layers, *([nn.ReLU()] if relu else []))


class _BasicBlock(nn.Module):
    def __init__(self, channels: int):
        super().__init__()
        self.conv1, self.bn1 = _conv(channels, channels, relu=False)
        self.conv2, self.bn2 = _conv(channels, channels, relu=False)

    def forward(self, x: Tensor) -> Tensor:
        y = self.bn1(self.conv1(x)).relu()
        return (self.bn2(self.conv2(y)) + x).relu()


class _Bottleneck(nn.Module):
    def __init__(self, inputs: int, middle: int, outputs: int):
        super().__init__()
        self.conv1, self.bn1 = _conv(inputs, middle, size=1, relu=False)
        self.conv2, self.bn2 = _conv(middle, middle, relu=False)
        self.conv3, self.bn3 = _conv(middle, outputs, size=1, relu=False)
        self.downsample = _conv(inputs, outputs, size=1, relu=False)

    def forward(self, x: Tensor) -> Tensor:
        y = self.bn1(self.conv1(x)).relu()
        y = self.bn2(self.conv2(y)).relu()
        return (self.bn3(self.conv3(y)) + self.downsample(x)).relu()


def _fuse(source: int, target: int) -> nn.Module:
    """Bring branch `source` to the size and channels of branch `target`."""
    inputs, outputs = CHANNELS[source], CHANNELS[target]
    if source == target:
        return nn.Identity()
    if source > target:
        up = nn.Upsample(scale_factor=2 ** (source - target), mode="nearest")
        return nn.Sequential(*_conv(inputs, outputs, size=1, relu=False), up)
    halvings = [_conv(inputs, inputs, stride=2) for _ in range(target - source - 1)]
    return nn.Sequential(*halvings, _conv(inputs, outputs, stride=2, relu=False))


class _Stage(nn.Module):
    """Each branch on its own, then every branch gets the sum of all of them."""

    def __init__(self, count: int):
        super().__init__()
        self.branches = nn.ModuleList(nn.Sequential(_BasicBlock(c), _BasicBlock(c)) for c in CHANNELS[:count])
        self.fuse_layers = nn.ModuleList(
            nn.ModuleList(_fuse(source, target) for source in range(count)) for target in range(count)
        )

    def forward(self, xs: list[Tensor]) -> list[Tensor]:
        ys = [branch(x) for branch, x in zip(self.branches, xs, strict=True)]
        return [sum(fuse(y) for fuse, y in zip(row, ys, strict=True)).relu() for row in self.fuse_layers]


class WasbNet(nn.Module):
    """(n, 9, height, width) to (n, 3, height, width): logits, one map per frame. Sides are multiples of 8."""

    def __init__(self):
        super().__init__()
        self.conv1, self.bn1 = _conv(9, 64, relu=False)
        self.conv2, self.bn2 = _conv(64, 64, relu=False)
        self.layer1 = nn.Sequential(_Bottleneck(64, 32, 128))
        # In each transition, only the branches that change or start have weights.
        self.transition1 = nn.ModuleList([_conv(128, 16), nn.Sequential(_conv(128, 32, stride=2))])
        self.stage2 = nn.Sequential(_Stage(2))
        self.transition2 = nn.ModuleDict({"2": nn.Sequential(_conv(32, 64, stride=2))})
        self.stage3 = nn.Sequential(_Stage(3))
        self.transition3 = nn.ModuleDict({"3": nn.Sequential(_conv(64, 128, stride=2))})
        self.stage4 = nn.Sequential(_Stage(4))
        self.final_layers = nn.ModuleList([nn.Conv2d(16, 3, 1)])

    def forward(self, x: Tensor) -> Tensor:
        x = self.bn1(self.conv1(x)).relu()
        x = self.bn2(self.conv2(x)).relu()
        x = self.layer1(x)
        ys = self.stage2([start(x) for start in self.transition1])
        ys = self.stage3([*ys, self.transition2["2"](ys[-1])])
        ys = self.stage4([*ys, self.transition3["3"](ys[-1])])
        return self.final_layers[0](ys[0])
