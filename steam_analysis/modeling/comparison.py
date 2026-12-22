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
    a = macro_f1(actual, mlp)
    b = macro_f1(actual, lr_pred)
    high_label = TIERS.index("High")
    result = dict(mlp_f1=a, logistic_f1=b, difference=a - b, ci_low=low, ci_high=high,
                  high_games=sum(actual == high_label),
                  mlp_hits=sum((actual == high_label) & (mlp == high_label)),
                  logistic_hits=sum((actual == high_label) & (lr_pred == high_label)))
    pd.DataFrame([result]).to_csv(output / "test_comparison.csv", index=False)
