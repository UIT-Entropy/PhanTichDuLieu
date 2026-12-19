"""Compare classifiers using the same chronological train, validation and test sets."""

import numpy as np
import pandas as pd
import torch
from catboost import CatBoostClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.dummy import DummyClassifier
from sklearn.metrics import accuracy_score, recall_score
from sklearn.pipeline import Pipeline
from sklearn.neighbors import KNeighborsClassifier

from ..data import TIERS, split_by_year
from .store_features import StoreFeatures
from .neural_network import SEED, fit_mlp, macro_f1, save_mlp_for_dashboard


def make_ml_pipeline(classifier):
    return Pipeline(
        [
            ("features", StoreFeatures()),
            ("classifier", classifier),
        ]
    )


def select_knn(train, y_train, val, y_val):
    scores = []
    best_score = -1
    for k in (5, 15, 31, 61):
        pipeline = make_ml_pipeline(KNeighborsClassifier(n_neighbors=k, weights="distance"))
        pipeline.fit(train, y_train)
        predicted = pipeline.predict(val)
        score = macro_f1(y_val, predicted)
        scores.append({"k": k, "validation_macro_f1": score})
        if score > best_score:
            best_score = score
            best_pipeline = pipeline
    return best_pipeline, pd.DataFrame(scores)


def evaluate_models(games, dashboard_model_path=None, knn_scores_path=None):
    train, val, test = split_by_year(games)
    for part in (train, val, test):
        if set(part.tier) != set(TIERS):
            raise ValueError("Mỗi tập train, validation và test cần có đủ ba nhóm owners.")
    features = StoreFeatures().fit(train)
    x_train, x_val, x_test = [features.transform(part) for part in (train, val, test)]
    class_ids = {tier: i for i, tier in enumerate(TIERS)}
    y_train, y_val, y_test = [
        part.tier.map(class_ids).to_numpy(dtype=np.int64, copy=True) for part in (train, val, test)
    ]
    counts = np.bincount(y_train, minlength=len(TIERS))
    weights = np.sqrt(counts.max() / counts)
    baseline = make_ml_pipeline(DummyClassifier(strategy="most_frequent"))
    baseline.fit(train, y_train)
    classifier = CatBoostClassifier(
        iterations=400,
        depth=5,
        learning_rate=0.08,
        class_weights=weights.tolist(),
        eval_metric="TotalF1:average=Macro;use_weights=false",
        random_seed=SEED,
        thread_count=4,
        verbose=False,
        allow_writing_files=False,
    )
    catboost = make_ml_pipeline(classifier)
    # Pipeline transforms X. CatBoost receives eval_set as a separate fit argument.
    catboost.fit(
        train,
        y_train,
        classifier__eval_set=(x_val, y_val),
        classifier__early_stopping_rounds=35,
    )
    mlp, history = fit_mlp(x_train, y_train, x_val, y_val, weights)
    with torch.no_grad():
        val_logits = mlp(torch.from_numpy(x_val)).numpy()
        test_logits = mlp(torch.from_numpy(x_test)).numpy()
    mlp_val = val_logits.argmax(axis=1)
    mlp_test = test_logits.argmax(axis=1)
    predictions = {
        "Baseline": (baseline.predict(val), baseline.predict(test)),
        "CatBoost": (
            catboost.predict(val).ravel().astype(int),
            catboost.predict(test).ravel().astype(int),
        ),
        "MLP": (mlp_val, mlp_test),
    }
    class_weights = dict(enumerate(weights))
    alternatives = {
        "Logistic Regression": LogisticRegression(max_iter=1000, class_weight=class_weights),
        "Random Forest": RandomForestClassifier(
            n_estimators=150, min_samples_leaf=5, class_weight=class_weights,
            random_state=SEED, n_jobs=4,
        ),
    }
    for name, estimator in alternatives.items():
        pipeline = make_ml_pipeline(estimator)
        pipeline.fit(train, y_train)
        predictions[name] = (pipeline.predict(val), pipeline.predict(test))

    knn, scores = select_knn(train, y_train, val, y_val)
    predictions["KNN"] = (knn.predict(val), knn.predict(test))
    if knn_scores_path is not None:
        scores.to_csv(knn_scores_path, index=False)

    results = []
    output = test[["appid", "name", "release_year", "tier"]].copy()
    for name, (val_pred, test_pred) in predictions.items():
        recalls = recall_score(
            y_test, test_pred, labels=range(len(TIERS)), average=None, zero_division=0
        )
        results.append(
            {
                "model": name,
                "validation_macro_f1": macro_f1(y_val, val_pred),
                "test_macro_f1": macro_f1(y_test, test_pred),
                "test_accuracy": accuracy_score(y_test, test_pred),
                "recall_low": recalls[0],
                "recall_medium": recalls[1],
                "recall_high": recalls[2],
            }
        )
        output[name] = np.array(TIERS)[test_pred]
    metrics = pd.DataFrame(results).set_index("model")
    best = metrics.validation_macro_f1.idxmax()
    if dashboard_model_path is not None:
        save_mlp_for_dashboard(
            mlp, features, val_logits, y_val, test_logits, y_test, dashboard_model_path
        )
    return metrics, output, history, best
