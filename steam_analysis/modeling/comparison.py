"""So sánh hai dự đoán trên cùng game sau khi kết thúc chọn mô hình."""

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from .neural_network import macro_f1
from threadpoolctl import threadpool_limits

from ..data import TIERS
from .models import classification_pipeline
from .temporal_cv import labels, class_weights


def paired_difference(y, mlp, logistic, repeats=2000, seed=42):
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
    train = games.loc[games.release_year <= 2023]
    test = games.loc[games.release_year.between(2024, 2025)]
    y = labels(train)
    weights = dict(enumerate(class_weights(y)))
    model = classification_pipeline(LogisticRegression(max_iter=1000, class_weight=weights))
    with threadpool_limits(limits=1):
        model.fit(train, y)
        logistic = model.predict(test)

    actual = labels(test)
    ordered = predictions.set_index("appid").loc[test.appid]
    mlp = ordered.predicted.map(TIERS.index).to_numpy()
    low, high = paired_difference(actual, mlp, logistic)
    a = macro_f1(actual, mlp)
    b = macro_f1(actual, logistic)
    high_label = TIERS.index("High")
    result = dict(mlp_f1=a, logistic_f1=b, difference=a - b, ci_low=low, ci_high=high,
                  high_games=sum(actual == high_label),
                  mlp_hits=sum((actual == high_label) & (mlp == high_label)),
                  logistic_hits=sum((actual == high_label) & (logistic == high_label)))
    pd.DataFrame([result]).to_csv(output / "test_comparison.csv", index=False)
