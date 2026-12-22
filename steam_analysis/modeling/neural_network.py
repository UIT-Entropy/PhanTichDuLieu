"""Huấn luyện mạng PyTorch trong sklearn Pipeline."""

from copy import deepcopy

import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.metrics import f1_score

from ..config import FIXED_EPOCHS, SEED, TIERS
from .architectures import NETWORKS, CONTROLS


def macro_f1(labels, predictions):
    return f1_score(labels, predictions, labels=range(len(TIERS)), average="macro", zero_division=0)


def fit_network(x_train, y_train, x_val, y_val, weights, epochs=None, architecture="MLP"):
    torch.manual_seed(SEED)
    torch.set_num_threads(2)
    builders = {**NETWORKS, **CONTROLS}
    network = builders[architecture](x_train.shape[1])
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

    def __init__(self, weights, epochs=None, architecture="MLP"):
        self.architecture = architecture
        self.weights = weights
        self.epochs = epochs

    def fit(self, X, y, eval_set=None):
        x_val, y_val = eval_set if eval_set is not None else (None, None)
        if self.epochs is not None and self.epochs < 1:
            raise ValueError("Số epoch phải lớn hơn 0.")
        epochs = self.epochs
        # Không có tập chọn epoch thì huấn luyện theo mốc cố định.
        if epochs is None and eval_set is None:
            epochs = FIXED_EPOCHS
        classes = np.unique(y)
        if not np.array_equal(classes, np.arange(len(TIERS))):
            raise ValueError("TorchClassifier cần đủ ba nhãn 0, 1, 2 trong tập train.")
        self.network_, self.history_ = fit_network(
            X, y, x_val, y_val, self.weights, epochs=epochs, architecture=self.architecture
        )
        self.classes_ = classes
        self.n_features_in_ = X.shape[1]
        return self

    def decision_function(self, X):
        with torch.no_grad():
            return self.network_(torch.from_numpy(X)).numpy()

    def predict(self, X):
        return self.classes_[self.decision_function(X).argmax(axis=1)]
