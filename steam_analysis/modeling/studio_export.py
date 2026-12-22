"""Hiệu chỉnh xác suất và xuất mạng MLP cho trang Studio."""

import json

from scipy.optimize import minimize_scalar
from scipy.special import softmax
from sklearn.metrics import log_loss
from torch import nn

from ..data import TIERS
from .store_features import NUMBER_COLUMNS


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
