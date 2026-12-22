"""Các bộ phân loại sklearn và tham số dùng trong từng lượt kiểm định."""

from sklearn.pipeline import Pipeline
from catboost import CatBoostClassifier
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier

from ..config import K_VALUES, SEED
from .neural_network import TorchClassifier, macro_f1
from .store_features import StoreFeatures


def classification_pipeline(estimator):
    return Pipeline(steps=[
        ("features", StoreFeatures()),
        ("classifier", estimator),
    ])


def knn_scores(x, y, val, target):
    """Mỗi k dùng cùng tập học và năm chọn tham số."""
    scores = {}
    for k in K_VALUES:
        model = classification_pipeline(KNeighborsClassifier(n_neighbors=k, weights="distance"))
        model.fit(x, y)
        scores[k] = macro_f1(target, model.predict(val))
    return scores


def select_knn(x, y, val, target):
    scores = knn_scores(x, y, val, target)
    return max(scores, key=scores.get)


def boosting(weights, iterations):
    """Dùng tuple cho trọng số để sklearn.clone sao chép được CatBoost."""
    return CatBoostClassifier(
        iterations=iterations, depth=5, learning_rate=0.08, class_weights=tuple(weights.tolist()),
        eval_metric="TotalF1:average=Macro;use_weights=false", random_seed=SEED,
        thread_count=4, verbose=False, allow_writing_files=False,
    )


def logistic(weights):
    return LogisticRegression(max_iter=1000, class_weight=dict(enumerate(weights)))


def ml_pipelines(weights, trees, neighbors, epochs):
    estimators = {
        "Baseline": DummyClassifier(strategy="most_frequent"),
        "Logistic Regression": logistic(weights),
        "Random Forest": RandomForestClassifier(n_estimators=150, min_samples_leaf=5,
            class_weight=dict(enumerate(weights)), random_state=SEED, n_jobs=4),
        "CatBoost": boosting(weights, trees),
        "KNN": KNeighborsClassifier(n_neighbors=neighbors, weights="distance"),
    }
    for name, count in epochs.items():
        estimators[name] = TorchClassifier(weights, count, name)
    pipelines = {}
    for name, estimator in estimators.items():
        pipelines[name] = classification_pipeline(estimator)
    return pipelines
