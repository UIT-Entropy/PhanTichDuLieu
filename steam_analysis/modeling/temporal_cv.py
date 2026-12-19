"""Expanding-window evaluation. Tune only on years before each scoring year."""
import numpy as np
import pandas as pd
import torch
from catboost import CatBoostClassifier
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier
from sklearn.metrics import recall_score

from ..data import DEFAULT_DATA, DEFAULT_OUTPUT, TIERS, load_games
from .models import make_ml_pipeline, select_knn
from .neural_network import SEED, fit_mlp, macro_f1, save_mlp_for_dashboard
from .store_features import StoreFeatures


def labels(frame):
    return frame.tier.map(dict(zip(TIERS, range(3)))).to_numpy(dtype=np.int64, copy=True)


def class_weights(y):
    counts = np.bincount(y)
    return np.sqrt(counts.max() / counts)


def boosting(weights, iterations):
    return CatBoostClassifier(
        iterations=iterations, depth=5, learning_rate=0.08, class_weights=weights.tolist(),
        eval_metric="TotalF1:average=Macro;use_weights=false", random_seed=SEED,
        thread_count=4, verbose=False, allow_writing_files=False,
    )


def tune(train):
    year = train.release_year.max()
    earlier = train[train.release_year < year]
    validation = train[train.release_year == year]
    y, target = labels(earlier), labels(validation)
    weights = class_weights(y)
    features = StoreFeatures().fit(earlier)
    x, val = features.transform(earlier), features.transform(validation)
    cat = boosting(weights, 400)
    cat.fit(x, y, eval_set=(val, target), early_stopping_rounds=35)
    _, history = fit_mlp(x, y, val, target, weights)
    epoch = int(history.loc[history.validation_macro_f1.idxmax(), "epoch"])
    knn, _ = select_knn(earlier, y, validation, target)
    return cat.tree_count_, epoch, knn.named_steps["classifier"].n_neighbors


def evaluate_fold(train, validation):
    trees, epochs, neighbors = tune(train)
    y, target = labels(train), labels(validation)
    weights = class_weights(y)
    estimators = {
        "Baseline": DummyClassifier(strategy="most_frequent"),
        "Logistic Regression": LogisticRegression(max_iter=1000, class_weight=dict(enumerate(weights))),
        "Random Forest": RandomForestClassifier(n_estimators=150, min_samples_leaf=5,
            class_weight=dict(enumerate(weights)), random_state=SEED, n_jobs=4),
        "CatBoost": boosting(weights, trees),
        "KNN": KNeighborsClassifier(n_neighbors=neighbors, weights="distance"),
    }
    predictions = {}
    for name, estimator in estimators.items():
        pipeline = make_ml_pipeline(estimator)
        pipeline.fit(train, y)
        predictions[name] = pipeline.predict(validation).ravel().astype(int)
    features = StoreFeatures().fit(train)
    network, _ = fit_mlp(features.transform(train), y, None, None, weights, epochs=epochs)
    with torch.no_grad():
        logits = network(torch.from_numpy(features.transform(validation))).numpy()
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
    refit_studio(games, output, np.vstack(validation_logits), np.concatenate(validation_labels))


def refit_studio(games, output, val_logits, val_labels):
    train = games[games.release_year <= 2023]
    test = games[games.release_year.between(2024, 2025)]
    _, epochs, _ = tune(train)
    features = StoreFeatures().fit(train)
    y = labels(train)
    network, _ = fit_mlp(features.transform(train), y, None, None, class_weights(y), epochs=epochs)
    with torch.no_grad():
        logits = network(torch.from_numpy(features.transform(test))).numpy()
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
    pd.DataFrame(logits, columns=TIERS, index=test.appid).to_csv(output / "studio_logits.csv")


if __name__ == "__main__":
    run_cv(load_games(DEFAULT_DATA), DEFAULT_OUTPUT)
