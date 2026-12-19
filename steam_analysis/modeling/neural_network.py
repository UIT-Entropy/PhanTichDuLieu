"""Train the PyTorch classifier and export its weights for the studio page."""

import json
from copy import deepcopy

import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset
from scipy.optimize import minimize_scalar
from scipy.special import softmax
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.metrics import f1_score, log_loss

from ..data import TIERS
from .store_features import NUMBER_COLUMNS

SEED = 42


class PopularityMLP(nn.Module):
    """Mạng hai lớp ẩn cho ba mức owners."""

    def __init__(self, input_size):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Linear(input_size, 64),
            nn.ReLU(),
            nn.Dropout(0.15),
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.Linear(32, len(TIERS)),
        )

    def forward(self, features):
        return self.layers(features)


def macro_f1(labels, predictions):
    return f1_score(labels, predictions, labels=range(len(TIERS)), average="macro", zero_division=0)


def fit_mlp(x_train, y_train, x_val, y_val, weights, epochs=None):
    torch.manual_seed(SEED)
    torch.set_num_threads(2)
    network = PopularityMLP(x_train.shape[1])
    batch_data = TensorDataset(torch.from_numpy(x_train), torch.from_numpy(y_train))
    batches = DataLoader(batch_data, batch_size=256, shuffle=True)
    optimizer = torch.optim.Adam(network.parameters(), lr=0.001)
    loss_fn = nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32))
    val = torch.from_numpy(x_val) if epochs is None else None
    best_f1, best_epoch, history = -1, 0, []
    best_weights = None
    for epoch in range(1, (epochs or 60) + 1):
        network.train()
        train_loss = 0
        for features, labels in batches:
            optimizer.zero_grad()
            loss = loss_fn(network(features), labels)
            loss.backward()
            optimizer.step()
            train_loss += loss.item() * len(labels)
        network.eval()
        if epochs is not None:
            continue
        with torch.no_grad():
            predictions = network(val).argmax(dim=1).numpy()
        score = macro_f1(y_val, predictions)
        history.append(
            {
                "epoch": epoch,
                "training_loss": train_loss / len(y_train),
                "validation_macro_f1": score,
            }
        )
        if score > best_f1:
            best_f1, best_epoch = score, epoch
            best_weights = deepcopy(network.state_dict())
        if epoch - best_epoch >= 8:
            break
    if epochs is None:
        network.load_state_dict(best_weights)
    return network, pd.DataFrame(history)


class TorchClassifier(ClassifierMixin, BaseEstimator):
    """Đưa mạng PyTorch vào Pipeline với giao diện của sklearn."""

    def __init__(self, weights, epochs=None):
        self.weights = weights
        self.epochs = epochs

    def fit(self, X, y, eval_set=None):
        x_val, y_val = eval_set if eval_set is not None else (None, None)
        self.classes_ = np.unique(y)
        self.network_, self.history_ = fit_mlp(
            X, y, x_val, y_val, self.weights, epochs=self.epochs
        )
        return self

    def decision_function(self, X):
        with torch.no_grad():
            return self.network_(torch.from_numpy(X)).numpy()

    def predict(self, X):
        return self.classes_[self.decision_function(X).argmax(axis=1)]


def save_mlp_for_dashboard(model, features, val_logits, val_labels, test_logits, test_labels, path):
    def validation_loss(temperature):
        return log_loss(val_labels, softmax(val_logits / temperature, axis=1))

    fitted = minimize_scalar(validation_loss, bounds=(0.1, 10), method="bounded")
    temperature = float(fitted.x)

    layers = []
    for layer in model.layers:
        if isinstance(layer, nn.Linear):
            layers.append(
                {
                    "weights": layer.weight.detach().tolist(),
                    "bias": layer.bias.detach().tolist(),
                }
            )
    data = {
        "tiers": TIERS,
        "temperature": temperature,
        "test_log_loss_raw": log_loss(test_labels, softmax(test_logits, axis=1)),
        "test_log_loss_scaled": log_loss(test_labels, softmax(test_logits / temperature, axis=1)),
        "numeric_columns": NUMBER_COLUMNS,
        "mean": features.scaler_.mean_.tolist(),
        "scale": features.scaler_.scale_.tolist(),
        "labels": {
            column: encoder.classes_.tolist() for column, encoder in features.encoders_.items()
        },
        "layers": layers,
    }
    path.write_text(json.dumps(data, ensure_ascii=True, separators=(",", ":")), encoding="utf-8")
