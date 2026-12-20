"""Hồi quy logistic thứ bậc và quy tắc chọn mô hình bằng bootstrap ghép cặp.

Nhãn Low < Medium < High có thứ tự, nên mô hình dùng một bộ hệ số chung:
    P(tier <= k | x) = 1 / (1 + exp(-(c_k - x.b))),  k = Low, Medium
exp(b_j) là odds ratio của việc lên nhóm owners cao hơn khi x_j tăng 1 đơn vị.
"""

import numpy as np
import pandas as pd
from statsmodels.miscmodels.ordinal_model import OrderedModel

from .data import CONTENT_GENRES, FIRST_YEAR, TIERS, WEEKDAYS

SEED = 42
BOOTSTRAP_SAMPLES = 2000
CUTPOINT_GRID = 120
WEEKDAY_REFERENCE = "Saturday"


def ordinal_design(games):
    x = pd.DataFrame(index=games.index)
    x["log_price"] = games.log_price
    x["is_free"] = games.is_free
    x["years_since_2016"] = games.release_year - FIRST_YEAR
    x["mac"] = games.mac
    x["linux"] = games.linux
    x["has_coop"] = games.has_coop.fillna(0)
    x["has_multiplayer"] = games.has_multiplayer.fillna(0)
    declared_all = games.all_languages_declared.eq(1)
    # The count carries no information when every language is ticked,
    # so the flag alone holds the effect of that group.
    x["log_languages"] = np.log1p(games.n_languages).mask(declared_all, 0)
    x["all_languages_declared"] = games.all_languages_declared
    for genre in CONTENT_GENRES:
        x[f"genre_{genre}"] = games.content_genres.map(
            lambda labels, name=genre: int(name in labels)
        )
    for day in WEEKDAYS:
        if day != WEEKDAY_REFERENCE:
            x[f"weekday_{day}"] = games.release_weekday.eq(day).astype(int)
    return x.astype(float)


def fit_ordinal(train):
    x = ordinal_design(train)
    columns = list(x.columns[x.nunique() > 1])
    y = pd.Series(
        pd.Categorical(train.tier, categories=TIERS, ordered=True), index=train.index
    )
    result = OrderedModel(y, x[columns], distr="logit").fit(
        method="bfgs", maxiter=2000, disp=False
    )
    if not result.mle_retvals["converged"]:
        raise RuntimeError("Hồi quy logistic thứ bậc không hội tụ.")
    return result, columns


def latent_score(result, columns, games):
    weights = result.params[columns].to_numpy()
    return ordinal_design(games)[columns].to_numpy() @ weights


def model_cutpoints(result):
    thresholds = result.model.transform_threshold_params(result.params)
    return thresholds[1:-1]


def predict_tiers(scores, cutpoints):
    return np.searchsorted(np.sort(cutpoints), scores, side="right")


def fast_macro_f1(labels, predictions, classes=len(TIERS)):
    pairs = np.bincount(labels * classes + predictions, minlength=classes**2)
    matrix = pairs.reshape(classes, classes)
    correct = np.diag(matrix)
    support = matrix.sum(axis=1) + matrix.sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        f1 = np.where(support > 0, 2 * correct / support, 0.0)
    return f1.mean()


def tune_cutpoints(scores, labels):
    """Chọn hai ngưỡng trên điểm tiềm ẩn để macro-F1 validation cao nhất."""
    grid = np.unique(np.quantile(scores, np.linspace(0.01, 0.99, CUTPOINT_GRID)))
    best_score, best_pair = -1.0, None
    for i, low in enumerate(grid):
        for high in grid[i + 1:]:
            score = fast_macro_f1(labels, predict_tiers(scores, [low, high]))
            if score > best_score:
                best_score, best_pair = score, np.array([low, high])
    return best_pair


def coefficient_table(result, columns):
    ci = result.conf_int().loc[columns]
    table = pd.DataFrame({
        "coefficient": result.params[columns],
        "std_error": result.bse[columns],
        "odds_ratio": np.exp(result.params[columns]),
        "ci_low": np.exp(ci[0]),
        "ci_high": np.exp(ci[1]),
        "p_value": result.pvalues[columns],
    })
    table.index.name = "term"
    return table


def paired_bootstrap(labels, predictions, reference, seed=SEED):
    """Khoảng tin cậy 95% của macro-F1 và chênh lệch so với mô hình gốc.

    Cùng một bộ chỉ số lấy mẫu lại được dùng cho mọi mô hình, nên chênh lệch
    tính trên đúng những game giống nhau ở mỗi lần lặp.
    """
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(labels), size=(BOOTSTRAP_SAMPLES, len(labels)))
    scores = {
        name: np.array([fast_macro_f1(labels[d], pred[d]) for d in draws])
        for name, pred in predictions.items()
    }
    rows = []
    for name, values in scores.items():
        gap = values - scores[reference]
        rows.append({
            "model": name,
            "macro_f1": fast_macro_f1(labels, predictions[name]),
            "ci_low": np.quantile(values, 0.025),
            "ci_high": np.quantile(values, 0.975),
            f"gap_vs_{reference}": gap.mean(),
            "gap_ci_low": np.quantile(gap, 0.025),
            "gap_ci_high": np.quantile(gap, 0.975),
        })
    return pd.DataFrame(rows).set_index("model")


def choose_model(validation_bootstrap, reference, black_boxes):
    """Giữ mô hình truyền thống trừ khi một mô hình hộp đen tốt hơn rõ ràng.

    Rõ ràng nghĩa là cận dưới KTC 95% của chênh lệch macro-F1 validation
    (hộp đen trừ mô hình gốc) lớn hơn 0. Quy tắc chốt trước khi chạy.
    """
    better = validation_bootstrap.loc[black_boxes]
    better = better.loc[better.gap_ci_low > 0]
    if better.empty:
        return reference
    return better.macro_f1.idxmax()
