"""Expanding-window evaluation. Tune only on years before each scoring year."""
import numpy as np
import pandas as pd
import torch
from sklearn.metrics import recall_score

from ..data import TIERS
from .models import boosting, ml_pipelines, select_knn
from .neural_network import fit_mlp, macro_f1, save_mlp_for_dashboard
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
    features = StoreFeatures().fit(earlier)
    x, val = features.transform(earlier), features.transform(validation)
    return x, y, val, target, weights


def tune(train):
    x, y, val, target, weights = tuning_data(train)
    cat = boosting(weights, 400)
    cat.fit(x, y, eval_set=(val, target), early_stopping_rounds=35)
    _, history = fit_mlp(x, y, val, target, weights)
    return cat.tree_count_, best_epoch(history), select_knn(x, y, val, target)


def best_epoch(history):
    return int(history.loc[history.validation_macro_f1.idxmax(), "epoch"])


def train_mlp(train, validation, epochs):
    features = StoreFeatures().fit(train)
    y = labels(train)
    network, _ = fit_mlp(features.transform(train), y, None, None, class_weights(y), epochs=epochs)
    with torch.no_grad():
        logits = network(torch.from_numpy(features.transform(validation))).numpy()
    return network, features, logits


def evaluate_fold(train, validation):
    trees, epochs, neighbors = tune(train)
    y, target = labels(train), labels(validation)
    weights = class_weights(y)
    predictions = {}
    for name, pipeline in ml_pipelines(weights, trees, neighbors).items():
        pipeline.fit(train, y)
        predictions[name] = pipeline.predict(validation).ravel().astype(int)
    _, _, logits = train_mlp(train, validation, epochs)
    predictions["MLP"] = logits.argmax(axis=1)
    rows = []
    for name, pred in predictions.items():
        rows.append(dict(model=name, year=int(validation.release_year.min()), train=len(train),
                         validation=len(target), macro_f1=macro_f1(target, pred),
                         recall_high=recall_score(target, pred, labels=[2], average=None, zero_division=0)[0],
                         trees=trees, epochs=epochs, neighbors=neighbors))
    return rows, logits


def run_cv(games, output):
    output.mkdir(exist_ok=True, parents=True)
    results = []
    validation_logits, validation_labels = [], []
    for year in range(2020, 2024):
        train = games[games.release_year < year]
        validation = games[games.release_year == year]
        rows, logits = evaluate_fold(train, validation)
        validation_logits.append(logits)
        validation_labels.append(labels(validation))
        results.extend(rows)
        print(year, {r["model"]: round(r["macro_f1"], 4) for r in rows}, flush=True)
    folds = pd.DataFrame(results)
    summary = folds.groupby("model").agg(mean_f1=("macro_f1", "mean"), sd=("macro_f1", "std"),
        worst_f1=("macro_f1", "min"), recall_high=("recall_high", "mean"))
    summary = summary.sort_values(["mean_f1", "sd"], ascending=[False, True])
    folds.to_csv(output / "cv_folds.csv", index=False)
    summary.to_csv(output / "cv_summary.csv")
    print(summary)
    if summary.index[0] != "MLP":
        raise ValueError("Studio supports MLP only. Review the new CV winner before exporting.")
    return refit_studio(games, output, np.vstack(validation_logits), np.concatenate(validation_labels))


def refit_studio(games, output, val_logits, val_labels):
    train = games[games.release_year <= 2023]
    test = games[games.release_year.between(2024, 2025)]
    _, history = fit_mlp(*tuning_data(train))
    epochs = best_epoch(history)
    network, features, logits = train_mlp(train, test, epochs)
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
