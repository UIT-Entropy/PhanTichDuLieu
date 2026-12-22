"""Expanding-window evaluation. Tune only on years before each scoring year."""
import numpy as np
import pandas as pd
from sklearn.metrics import recall_score
from threadpoolctl import threadpool_limits

from .architectures import NETWORKS, CONTROLS
from .dl_comparison import save_comparisons, summarize
from .models import boosting, classification_pipeline, ml_pipelines, select_knn
from .neural_network import TorchClassifier, macro_f1
from .splits import class_weights, labels, time_folds, tuning_split
from .store_features import StoreFeatures


def tuning_data(train):
    earlier, validation = tuning_split(train)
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


def run_cv(games, output):
    output.mkdir(exist_ok=True, parents=True)
    results = []
    validation_logits, validation_labels = [], []
    for year, train, validation in time_folds(games):
        print(f"Đánh giá năm {year}", flush=True)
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
    print("Dẫn đầu validation:", summary.index[0])
    # Studio dùng MLP riêng. Chỉ chuyển điểm MLP của từng năm để hiệu chỉnh xác suất.
    return np.vstack(validation_logits), np.concatenate(validation_labels)
