"""Tạo nhãn và chọn đúng các năm dùng để huấn luyện, chọn tham số và chấm điểm."""
import numpy as np

from ..config import CV_START, LAST_YEAR, TEST_START, TIERS


def labels(frame):
    return frame.tier.map(dict(zip(TIERS, range(len(TIERS))))).to_numpy(dtype=np.int64, copy=True)


def class_weights(y):
    counts = np.bincount(y, minlength=len(TIERS))
    if (counts == 0).any():
        raise ValueError("Tập train cần có đủ ba nhóm owners.")
    return np.sqrt(counts.max() / counts)


def tuning_split(train):
    year = train.release_year.max()
    return train[train.release_year < year], train[train.release_year == year]


def time_folds(games):
    for year in range(CV_START, TEST_START):
        yield year, games[games.release_year < year], games[games.release_year == year]


def test_split(games):
    train = games[games.release_year < TEST_START]
    test = games[games.release_year.between(TEST_START, LAST_YEAR)]
    return train, test
