"""Encode the Steam Store fields available before release."""

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.preprocessing import MultiLabelBinarizer, StandardScaler

from ..data import LIST_COLUMNS

NUMBER_COLUMNS = ["log_price", "release_year", "is_free", "windows", "mac", "linux"]


class StoreFeatures(TransformerMixin, BaseEstimator):
    """Lưu bộ mã hóa và chuẩn hóa đã học từ tập train."""

    def fit(self, train, y=None):
        self.scaler_ = StandardScaler().fit(train[NUMBER_COLUMNS].fillna(-1))
        self.encoders_ = {}
        for column in LIST_COLUMNS:
            self.encoders_[column] = MultiLabelBinarizer().fit(train[column])
        return self

    def transform(self, games):
        parts = [self.scaler_.transform(games[NUMBER_COLUMNS].fillna(-1))]
        for column, encoder in self.encoders_.items():
            known = set(encoder.classes_)
            labels = [[label for label in row if label in known] for row in games[column]]
            parts.append(encoder.transform(labels))
        return np.column_stack(parts).astype(np.float32)
