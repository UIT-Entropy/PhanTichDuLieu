"""Hiệu chỉnh xác suất và xuất mạng MLP cho trang Studio."""

import json

import numpy as np
import pandas as pd
from sklearn.metrics import recall_score
from scipy.optimize import minimize_scalar
from scipy.special import softmax
from sklearn.metrics import log_loss
from torch import nn

from ..config import TIERS
from .models import classification_pipeline
from .neural_network import TorchClassifier, macro_f1
from .splits import class_weights, labels, test_split
from .temporal_cv import best_epoch, tune_network, tuning_data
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


def refit_studio(games, output, val_logits, val_labels):
    """Học lại MLP cho Studio, độc lập với thứ hạng các mô hình."""
    train, test = test_split(games)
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
    predictions = test[["appid", "name", "release_year", "tier", "owners", "original_price_usd"]].copy()
    predictions["predicted"] = np.array(TIERS)[pred]
    predictions.to_csv(output / "test_predictions.csv", index=False, encoding="utf-8-sig")
    return predictions, history
