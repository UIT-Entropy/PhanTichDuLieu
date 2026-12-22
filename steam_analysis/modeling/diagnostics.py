"""Đối chiếu trên các năm validation và phân tích lỗi trên dự đoán đã lưu."""

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, recall_score
from threadpoolctl import threadpool_limits

from ..config import FIXED_EPOCHS, FIXED_K, FIXED_TREES, PRICE_CUTOFF
from .models import logistic, ml_pipelines
from .store_features import NUMBER_COLUMNS, StoreFeatures
from .splits import class_weights, labels, time_folds


def drop_groups(train, valid):
    encoder = StoreFeatures().fit(train)
    x, x_valid = encoder.transform(train), encoder.transform(valid)
    y, actual = labels(train), labels(valid)
    # Thứ tự cột theo StoreFeatures.transform, số nhãn phụ thuộc mỗi tập train.
    columns = list(NUMBER_COLUMNS)
    for field, binary in encoder.encoders_.items():
        columns.extend([field] * len(binary.classes_))
    assert len(columns) == x.shape[1]
    groups = {
        "Đầy đủ": [],
        "Bỏ giá và cờ miễn phí": ["log_price", "is_free"],
        "Bỏ thể loại": ["genres"],
        "Bỏ tính năng": ["categories"],
        "Bỏ ngôn ngữ": ["languages"],
        "Bỏ nền tảng": ["windows", "mac", "linux"],
        "Bỏ năm phát hành": ["release_year"],
    }
    for name, removed in groups.items():
        keep = [i for i, field in enumerate(columns) if field not in removed]
        model = logistic(class_weights(y))
        with threadpool_limits(limits=1):
            model.fit(x[:, keep], y)
            pred = model.predict(x_valid[:, keep])
        recall = recall_score(actual, pred, labels=[2], average=None, zero_division=0)[0]
        yield name, len(keep), f1_score(actual, pred, average="macro"), recall


def fixed_scores(train, valid, tuned):
    """Giữ cùng kiến trúc, trọng số lớp và năm chấm cho hai cấu hình."""
    y, actual = labels(train), labels(valid)
    models = ml_pipelines(class_weights(y), trees=FIXED_TREES, neighbors=FIXED_K, epochs={"MLP": FIXED_EPOCHS})
    for name, param, fixed in [("MLP", "epochs", FIXED_EPOCHS), ("CatBoost", "trees", FIXED_TREES), ("KNN", "neighbors", FIXED_K)]:
        model = models[name]
        with threadpool_limits(limits=1):
            model.fit(train, y)
            pred = model.predict(valid).ravel().astype(int)
        before = f1_score(actual, pred, average="macro")
        yield name, param, fixed, int(tuned.loc[name, param]), before, tuned.loc[name, "macro_f1"]


def compare_inputs(games, folds):
    variants, scores = [], []
    for year, train, valid in time_folds(games):
        tuned = folds[folds.year == year].set_index("model")
        for row in drop_groups(train, valid):
            variants.append([year, *row])
        for row in fixed_scores(train, valid, tuned):
            scores.append([year, *row])
        print("Đã đối chiếu", year, flush=True)
    features = pd.DataFrame(variants, columns=["year", "scenario", "columns", "macro_f1", "recall_high"])
    base = features[features.scenario == "Đầy đủ"].set_index("year")
    lr = folds[folds.model == "Logistic Regression"].set_index("year")
    for metric in ["macro_f1", "recall_high"]:
        np.testing.assert_allclose(base[metric], lr.loc[base.index, metric], atol=1e-7)
        features["delta_" + metric] = features[metric] - features.year.map(base[metric])
    tuning = pd.DataFrame(scores, columns=["year", "model", "parameter", "fixed", "selected", "before", "after"])
    tuning["delta"] = tuning.after - tuning.before
    return features, tuning


def error_groups(games, predictions):
    """Đếm lỗi của MLP trên tập test. Một game có thể thuộc nhiều thể loại."""
    info = games[["appid", "original_price_usd", "content_genres"]]
    test = predictions.merge(info, on="appid", validate="one_to_one")
    assert len(test) == len(predictions)
    price = test.original_price_usd
    test["price_band"] = np.select([price == 0, price < PRICE_CUTOFF], ["Miễn phí", f"Dưới {PRICE_CUTOFF} USD"], f"Từ {PRICE_CUTOFF} USD")
    test["high"] = test.tier == "High"
    test["hit"] = test.high & (test.predicted == "High")
    test["high_to_low"] = test.high & (test.predicted == "Low")
    test["wrong"] = test.tier != test.predicted
    parts = []
    for field in ["release_year", "price_band", "content_genres"]:
        frame = test.explode(field) if field == "content_genres" else test
        grouped = frame.groupby(field).agg(games=("appid", "size"), high=("high", "sum"),
            hit=("hit", "sum"), high_to_low=("high_to_low", "sum"), wrong=("wrong", "sum"))
        grouped["recall_high"] = grouped.hit / grouped.high
        grouped["error_rate"] = grouped.wrong / grouped.games
        grouped["segment"] = field
        parts.append(grouped.rename_axis("group").reset_index())
    return pd.concat(parts, ignore_index=True)


def save_diagnostics(games, predictions, output):
    folds = pd.read_csv(output / "cv_folds.csv")
    features, tuning = compare_inputs(games, folds)
    features.to_csv(output / "feature_ablation.csv", index=False)
    tuning.to_csv(output / "tuning_comparison.csv", index=False)
    error_groups(games, predictions).to_csv(output / "error_groups.csv", index=False)


if __name__ == "__main__":
    from ..config import DEFAULT_DATA, DEFAULT_OUTPUT
    from ..data import load_games

    saved = pd.read_csv(DEFAULT_OUTPUT / "test_predictions.csv")
    save_diagnostics(load_games(DEFAULT_DATA), saved, DEFAULT_OUTPUT)
