"""Xuất biểu đồ từ những bảng đã tính trong pipeline."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import ConfusionMatrixDisplay, confusion_matrix

from .data import LAST_YEAR, MARKET_START_YEAR, MIN_GENRE_GAMES, TIERS


def save(fig, folder, name):
    fig.savefig(folder / f"{name}.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_eda(games, folder):
    fig, axes = plt.subplots(2, 2, figsize=(10, 7), layout="constrained")
    games.release_year.value_counts().sort_index().plot.bar(ax=axes[0, 0], title="Số game theo năm")
    games.tier.value_counts().reindex(TIERS).plot.bar(ax=axes[0, 1], title="Phân bố nhóm owners")
    paid = games.loc[games.is_free.eq(0), "log_price"]
    axes[1, 0].hist(paid, bins=35)
    axes[1, 0].set(xlabel="log(1 + giá niêm yết USD)", ylabel="Số game", title="Giá game trả phí")
    axes[1, 1].hist(np.log1p(games.total_reviews), bins=35)
    axes[1, 1].set(xlabel="log(1 + tổng review)", ylabel="Số game", title="Phân bố tổng review")
    save(fig, folder, "eda")

    missing = games.reindex(
        columns=["categories", "languages", "metacritic_score", "avg_reviewer_playtime_min"]
    )
    for column in ["categories", "languages"]:
        missing[column] = missing[column].map(lambda labels: 1 if labels else np.nan)
    fig, ax = plt.subplots(figsize=(8, 3), layout="constrained")
    (missing.isna().mean() * 100).sort_values().plot.barh(ax=ax)
    ax.set(xlabel="Tỷ lệ thiếu (%)", title="Độ phủ của các trường bổ sung")
    save(fig, folder, "missing_data")


def plot_insights(games, coop, market, gems, folder):
    fig, ax = plt.subplots(figsize=(7, 4), layout="constrained")
    paid = games.loc[games.is_free.eq(0)]
    ax.boxplot([paid.loc[paid.tier.eq(t), "log_price"] for t in TIERS])
    ax.set(
        xticks=[1, 2, 3],
        xticklabels=TIERS,
        ylabel="log(1 + giá niêm yết USD)",
        title="Giá game trả phí theo nhóm owners",
    )
    save(fig, folder, "insight_1_price")

    fig, ax = plt.subplots(figsize=(7, 4), layout="constrained")
    (coop.div(coop.sum(axis=1), axis=0).set_axis(["Không Co-op", "Có Co-op"]) * 100).plot.bar(
        ax=ax, stacked=True, rot=0
    )
    ax.set(ylabel="Tỷ lệ game (%)", xlabel="", ylim=(0, 100))
    save(fig, folder, "insight_1_coop")

    fig, ax = plt.subplots(figsize=(8, 5), layout="constrained")
    shown = market.loc[market.games.ge(MIN_GENRE_GAMES)]
    ax.scatter(shown.games, shown.high_share * 100)
    offsets = {"Action": (4, -11), "Adventure": (4, 6), "Racing": (4, -10), "Sports": (4, 5)}
    for row in shown.itertuples():
        ax.annotate(
            row.content_genres,
            (row.games, row.high_share * 100),
            xytext=offsets.get(row.content_genres, (4, 3)),
            textcoords="offset points",
            fontsize=8,
        )
    ax.margins(x=0.15, y=0.13)
    ax.set(
        xlabel="Số game quan sát được",
        ylabel="Tỷ lệ owners cao (%)",
        title=f"Các thể loại có ít nhất {MIN_GENRE_GAMES} game ({MARKET_START_YEAR}–{LAST_YEAR})",
    )
    save(fig, folder, "insight_2_market")

    fig, ax = plt.subplots(figsize=(7, 4), layout="constrained")
    scored = games.loc[games.total_reviews.ge(20)]
    level = {tier: i for i, tier in enumerate(TIERS)}
    ax.scatter(scored.wilson, scored.tier.map(level), s=10, alpha=0.12, label="Game có ≥ 20 review")
    ax.scatter(gems.wilson, np.zeros(len(gems)), s=9, alpha=0.35, label="Hidden gems")
    ax.set(yticks=range(3), yticklabels=TIERS, xlabel="Cận dưới Wilson 95%", ylabel="Nhóm owners")
    ax.legend()
    save(fig, folder, "insight_3_gems")


def plot_models(predictions, history, folder):
    matrix = confusion_matrix(predictions.tier, predictions.predicted, labels=TIERS, normalize="true")
    fig, ax = plt.subplots(figsize=(5, 4), layout="constrained")
    ConfusionMatrixDisplay(matrix, display_labels=TIERS).plot(
        ax=ax, values_format=".0%", colorbar=False, cmap="Blues"
    )
    ax.set(title="MLP Studio trên tập test", xlabel="Nhãn dự đoán", ylabel="Nhãn thật")
    save(fig, folder, "confusion_matrix")

    fig, ax = plt.subplots(figsize=(7, 4), layout="constrained")
    history.plot(x="epoch", y="validation_macro_f1", ax=ax, legend=False)
    ax.set(xlabel="Epoch", ylabel="Macro-F1", title="MLP trên tập validation")
    save(fig, folder, "mlp_validation")
