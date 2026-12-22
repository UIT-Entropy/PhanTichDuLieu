"""Expanding-window evaluation. Tune only on years before each scoring year."""
import numpy as np
import pandas as pd
from sklearn.metrics import recall_score
from threadpoolctl import threadpool_limits

from ..data import TIERS
from .architectures import NETWORKS, CONTROLS
from .dl_comparison import save_comparisons, summarize
from .models import boosting, classification_pipeline, ml_pipelines, select_knn
from .neural_network import TorchClassifier, macro_f1
from .studio_export import save_mlp_for_dashboard
from .store_features import StoreFeatures


def labels(frame):
    return frame.tier.map(dict(zip(TIERS, range(3)))).to_numpy(dtype=np.int64, copy=True)


def class_weights(y):
    counts = np.bincount(y)
    return np.sqrt(counts.max() / counts)


def tuning_data(train):
    year = train.release_year.max()
    earlier = train[train.release_year < year]
    validation = train[train.release_year == year]
    y, target = labels(earlier), labels(validation)
    weights = class_weights(y)
    # sklearn không tự biến đổi eval_set. Chỉ học bộ mã hóa từ các năm trước.
    val_features = StoreFeatures().fit(earlier).transform(validation)
    return earlier, y, validation, (val_features, target), weights


def tune_network(train, y, eval_set, weights, architecture="MLP"):
    model = classification_pipeline(TorchClassifier(weights, architecture=architecture))
    model.fit(train, y, classifier__eval_set=eval_set)
    return model.named_steps["classifier"].history_


def tune(train):
    earlier, y, validation, eval_set, weights = tuning_data(train)
    cat = classification_pipeline(boosting(weights, 400))
    cat.fit(earlier, y, classifier__eval_set=eval_set, classifier__early_stopping_rounds=35)
    epochs = {}
    for name in [*NETWORKS, *CONTROLS]:
        history = tune_network(earlier, y, eval_set, weights, name)
        epochs[name] = best_epoch(history)
    with threadpool_limits(limits=1):
        neighbors = select_knn(earlier, y, validation, labels(validation))
    return cat.named_steps["classifier"].tree_count_, epochs, neighbors


def best_epoch(history):
    return int(history.loc[history.validation_macro_f1.idxmax(), "epoch"])


def evaluate_fold(train, validation):
    trees, epochs, neighbors = tune(train)
    y, target = labels(train), labels(validation)
    weights = class_weights(y)
    predictions = {}
    models = ml_pipelines(weights, trees, neighbors, epochs)
    for name, pipeline in models.items():
        # Giữ cùng số luồng BLAS và OpenMP giữa terminal và notebook.
        with threadpool_limits(limits=1):
            pipeline.fit(train, y)
            predictions[name] = pipeline.predict(validation).ravel().astype(int)
    logits = models["MLP"].decision_function(validation)
    rows = []
    for name, pred in predictions.items():
        rows.append(dict(model=name, year=int(validation.release_year.min()), train=len(train),
                         validation=len(target), macro_f1=macro_f1(target, pred),
                         recall_high=recall_score(target, pred, labels=[2], average=None, zero_division=0)[0],
                         trees=trees if name == "CatBoost" else None, epochs=epochs.get(name),
                         neighbors=neighbors if name == "KNN" else None))
    return rows, logits


def time_folds(games):
    for year in range(2020, 2024):
        yield year, games[games.release_year < year], games[games.release_year == year]


def run_cv(games, output):
    output.mkdir(exist_ok=True, parents=True)
    results = []
    validation_logits, validation_labels = [], []
    for year, train, validation in time_folds(games):
        rows, logits = evaluate_fold(train, validation)
        validation_logits.append(logits)
        validation_labels.append(labels(validation))
        results.extend(rows)
        print(year, {r["model"]: round(r["macro_f1"], 4) for r in rows}, flush=True)
    folds = pd.DataFrame(results)
    # Các đối chứng chỉ dùng để giải thích MLP, không tham gia xếp hạng.
    save_comparisons(folds, output)
    folds = folds[~folds.model.isin(CONTROLS)]
    summary = summarize(folds)
    folds.to_csv(output / "cv_folds.csv", index=False)
    summary.to_csv(output / "cv_summary.csv")
    print(summary)
    if summary.index[0] != "MLP":
        raise ValueError("Studio supports MLP only. Review the new CV winner before exporting.")
    return refit_studio(games, output, np.vstack(validation_logits), np.concatenate(validation_labels))


def refit_studio(games, output, val_logits, val_labels):
    train = games[games.release_year <= 2023]
    test = games[games.release_year.between(2024, 2025)]
    earlier, inner_y, _, eval_set, weights = tuning_data(train)
    history = tune_network(earlier, inner_y, eval_set, weights)
    epochs = best_epoch(history)
    y = labels(train)
    model = classification_pipeline(TorchClassifier(class_weights(y), epochs))
    model.fit(train, y)
    logits = model.decision_function(test)
    network = model.named_steps["classifier"].network_
    features = model.named_steps["features"]
    target = labels(test)
    pred = logits.argmax(axis=1)
    recall = recall_score(target, pred, labels=[0, 1, 2], average=None, zero_division=0)
    metrics = dict(model="MLP", train=len(train), test=len(test), epochs=epochs,
                   test_macro_f1=macro_f1(target, pred), recall_low=recall[0],
                   recall_medium=recall[1], recall_high=recall[2])
    print(metrics)
    pd.DataFrame([metrics]).to_csv(output / "studio_metrics.csv", index=False)
    save_mlp_for_dashboard(network, features, val_logits, val_labels, logits, target,
                           output / "studio_model.json")
    predictions = test[["appid", "name", "release_year", "tier"]].copy()
    predictions["predicted"] = np.array(TIERS)[pred]
    predictions.to_csv(output / "test_predictions.csv", index=False, encoding="utf-8-sig")
    return predictions, history
