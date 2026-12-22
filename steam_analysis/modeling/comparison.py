"""So sánh hai dự đoán trên cùng game sau khi kết thúc chọn mô hình."""

import numpy as np
import pandas as pd
from .neural_network import macro_f1
from threadpoolctl import threadpool_limits

from ..config import SEED, TIERS
from .models import classification_pipeline, logistic
from .splits import class_weights, labels, test_split


def paired_difference(y, mlp, logistic, repeats=2000, seed=SEED):
    rng = np.random.default_rng(seed)
    differences = []
    for _ in range(repeats):
        # Một chỉ mục chung giữ nguyên cặp dự đoán của mỗi game.
        sample = rng.integers(0, len(y), size=len(y))
        a = macro_f1(y[sample], mlp[sample])
        b = macro_f1(y[sample], logistic[sample])
        differences.append(a - b)
    return np.quantile(differences, [0.025, 0.975])


def screening_results(actual, predictions):
    """Đếm game phổ biến giữ được và bỏ sót theo từng cách chọn."""
    high = actual == TIERS.index("High")
    rows = []
    for model, pred in predictions.items():
        choices = {"High": pred == TIERS.index("High"), "Medium + High": pred != TIERS.index("Low")}
        for rule, keep in choices.items():
            found = (keep & high).sum()
            rows.append(dict(model=model, rule=rule, kept=keep.sum(), found=found,
                             missed=high.sum() - found, false_positives=keep.sum() - found))
    table = pd.DataFrame(rows)
    table["precision"] = table.found / table.kept
    table["recall"] = table.found / high.sum()
    table["miss_rate"] = table.missed / high.sum()
    return table


def compare_test(games, predictions, output):
    train, test = test_split(games)
    y = labels(train)
    model = classification_pipeline(logistic(class_weights(y)))
    with threadpool_limits(limits=1):
        model.fit(train, y)
        lr_pred = model.predict(test)

    actual = labels(test)
    ordered = predictions.set_index("appid").loc[test.appid]
    mlp = ordered.predicted.map(TIERS.index).to_numpy()
    low, high = paired_difference(actual, mlp, lr_pred)
    screening = screening_results(actual, {"MLP": mlp, "Logistic Regression": lr_pred})
    screening.to_csv(output / "screening.csv", index=False)
    a = macro_f1(actual, mlp)
    b = macro_f1(actual, lr_pred)
    high_label = TIERS.index("High")
    result = dict(train=len(train), train_high=train.high_popularity.sum(), test=len(test),
                  mlp_f1=a, logistic_f1=b, difference=a - b, ci_low=low, ci_high=high,
                  high_games=sum(actual == high_label),
                  mlp_hits=sum((actual == high_label) & (mlp == high_label)),
                  logistic_hits=sum((actual == high_label) & (lr_pred == high_label)))
    pd.DataFrame([result]).to_csv(output / "test_comparison.csv", index=False)
