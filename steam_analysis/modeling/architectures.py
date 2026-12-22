"""Ba kiến trúc nhận cùng ma trận đặc trưng của từng game."""

from torch import nn

from ..config import TIERS


class PopularityMLP(nn.Module):
    """Mạng hai lớp ẩn cho ba mức owners."""

    def __init__(self, input_size, use_relu=True):
        super().__init__()
        activation = nn.ReLU if use_relu else nn.Identity
        self.layers = nn.Sequential(
            nn.Linear(input_size, 64),
            activation(),
            nn.Dropout(0.15),
            nn.Linear(64, 32),
            activation(),
            nn.Linear(32, len(TIERS)),
        )

    def forward(self, features):
        return self.layers(features)


class ResidualNet(nn.Module):
    """Nhánh tắt giữ tín hiệu gốc khi học phần hiệu chỉnh."""

    def __init__(self, input_size):
        super().__init__()
        self.input = nn.Linear(input_size, 64)
        self.block = nn.Sequential(
            nn.LayerNorm(64), nn.Linear(64, 64), nn.ReLU(),
            nn.Dropout(0.15), nn.Linear(64, 64),
        )
        self.output = nn.Linear(64, len(TIERS))

    def forward(self, features):
        hidden = self.input(features)
        return self.output(hidden + self.block(hidden))


class DeepCrossNet(nn.Module):
    """Hai lớp cross học tương tác giữa các cột trước nhánh MLP."""

    def __init__(self, input_size):
        super().__init__()
        self.cross = nn.ModuleList([nn.Linear(input_size, input_size) for _ in range(2)])
        self.deep = PopularityMLP(input_size)

    def forward(self, features):
        crossed = features
        for layer in self.cross:
            crossed = crossed + features * layer(crossed)
        return self.deep(crossed)


def without_relu(size):
    return PopularityMLP(size, use_relu=False)


def linear(size):
    return nn.Linear(size, len(TIERS))


CONTROLS = {"No ReLU": without_relu, "Linear": linear}
NETWORKS = {"MLP": PopularityMLP, "ResNet": ResidualNet, "DCN-V2": DeepCrossNet}
