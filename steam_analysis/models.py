"""Huấn luyện CatBoost, MLP và baseline trên cùng cách chia theo năm."""

import json
from copy import deepcopy

from catboost import CatBoostClassifier
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.special import softmax
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.dummy import DummyClassifier
from sklearn.metrics import accuracy_score, f1_score, log_loss, recall_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import MultiLabelBinarizer, StandardScaler
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from .data import LIST_COLUMNS, TIERS, split_by_year

SEED = 42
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


class PopularityMLP(nn.Module):
    """Mạng hai lớp ẩn cho ba mức owners."""

    def __init__(self, input_size):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Linear(input_size, 64), nn.ReLU(), nn.Dropout(0.15),
            nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, len(TIERS)),
        )

    def forward(self, features):
        return self.layers(features)


def macro_f1(labels, predictions):
    return f1_score(labels, predictions, labels=range(len(TIERS)), average="macro", zero_division=0)


def fit_mlp(x_train, y_train, x_val, y_val, weights):
    torch.manual_seed(SEED)
    torch.set_num_threads(2)
    network = PopularityMLP(x_train.shape[1])
    batch_data = TensorDataset(torch.from_numpy(x_train), torch.from_numpy(y_train))
    batches = DataLoader(batch_data, batch_size=256, shuffle=True)
    optimizer = torch.optim.Adam(network.parameters(), lr=0.001)
    loss_fn = nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32))
    val = torch.from_numpy(x_val)
    best_f1, best_epoch, history = -1, 0, []
    best_weights = None
    for epoch in range(1, 61):
        network.train()
        train_loss = 0
        for features, labels in batches:
            optimizer.zero_grad()
            loss = loss_fn(network(features), labels)
            loss.backward()
            optimizer.step()
            train_loss += loss.item() * len(labels)
        network.eval()
        with torch.no_grad():
            predictions = network(val).argmax(dim=1).numpy()
        score = macro_f1(y_val, predictions)
        history.append({"epoch": epoch, "training_loss": train_loss / len(y_train),
                        "validation_macro_f1": score})
        if score > best_f1:
            best_f1, best_epoch = score, epoch
            best_weights = deepcopy(network.state_dict())
        if epoch - best_epoch >= 8:
            break
    network.load_state_dict(best_weights)
    return network, pd.DataFrame(history)


def save_mlp_for_dashboard(model, features, val_logits, val_labels, test_logits, test_labels, path):
    def validation_loss(temperature):
        return log_loss(val_labels, softmax(val_logits / temperature, axis=1))

    fitted = minimize_scalar(validation_loss, bounds=(0.1, 10), method="bounded")
    temperature = float(fitted.x)

    layers = []
    for layer in model.layers:
        if isinstance(layer, nn.Linear):
            layers.append({
                "weights": layer.weight.detach().tolist(),
                "bias": layer.bias.detach().tolist(),
            })
    data = {
        "tiers": TIERS,
        "temperature": temperature,
        "test_log_loss_raw": log_loss(test_labels, softmax(test_logits, axis=1)),
        "test_log_loss_scaled": log_loss(test_labels, softmax(test_logits / temperature, axis=1)),
        "numeric_columns": NUMBER_COLUMNS,
        "mean": features.scaler_.mean_.tolist(),
        "scale": features.scaler_.scale_.tolist(),
        "labels": {column: encoder.classes_.tolist() for column, encoder in features.encoders_.items()},
        "layers": layers,
    }
    path.write_text(json.dumps(data, ensure_ascii=True, separators=(",", ":")), encoding="utf-8")


def make_ml_pipeline(classifier):
    return Pipeline([
        ("features", StoreFeatures()),
        ("classifier", classifier),
    ])


def evaluate_models(games, dashboard_model_path=None):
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
        iterations=400, depth=5, learning_rate=0.08, class_weights=weights.tolist(),
        eval_metric="TotalF1:average=Macro;use_weights=false",
        random_seed=SEED, thread_count=4, verbose=False, allow_writing_files=False,
    )
    catboost = make_ml_pipeline(classifier)
    # Pipeline transforms X. CatBoost receives eval_set as a separate fit argument.
    catboost.fit(
        train, y_train,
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
        "CatBoost": (catboost.predict(val).ravel().astype(int), catboost.predict(test).ravel().astype(int)),
        "MLP": (mlp_val, mlp_test),
    }
    results = []
    output = test[["appid", "name", "release_year", "tier"]].copy()
    for name, (val_pred, test_pred) in predictions.items():
        recalls = recall_score(y_test, test_pred, labels=range(len(TIERS)), average=None, zero_division=0)
        results.append({
            "model": name, "validation_macro_f1": macro_f1(y_val, val_pred),
            "test_macro_f1": macro_f1(y_test, test_pred), "test_accuracy": accuracy_score(y_test, test_pred),
            "recall_low": recalls[0], "recall_medium": recalls[1], "recall_high": recalls[2],
        })
        output[name] = np.array(TIERS)[test_pred]
    metrics = pd.DataFrame(results).set_index("model")
    best = metrics.validation_macro_f1.idxmax()
    if dashboard_model_path is not None:
        save_mlp_for_dashboard(mlp, features, val_logits, y_val, test_logits, y_test, dashboard_model_path)
    return metrics, output, history, best