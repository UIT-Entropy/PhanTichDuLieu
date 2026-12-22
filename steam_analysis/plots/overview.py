import matplotlib.pyplot as plt
import pandas as pd

from .style import save


def plot_eda(games, folder):
    rate = games.groupby("release_year").high_popularity.mean() * 100
    fig, ax = plt.subplots(figsize=(7, 3.6))
    rate.plot(ax=ax, marker="o", xticks=rate.index, ylim=(0, 25))
    ax.set(xlabel="Năm phát hành", ylabel="Tỷ lệ đạt 100.000 owners (%)")
    save(fig, folder, "eda")

    missing = pd.Series({
        "Metacritic": games.metacritic_score.isna().mean(),
        "Thời gian chơi": games.avg_reviewer_playtime_min.isna().mean(),
        "Tính năng": games.categories.map(len).eq(0).mean(),
        "Ngôn ngữ": games.languages.map(len).eq(0).mean(),
    }) * 100
    fig, ax = plt.subplots(figsize=(7, 2.6))
    missing.sort_values().plot.barh(ax=ax, xlim=(0, 115))
    ax.bar_label(ax.containers[0], fmt="%.2f", padding=3)
    ax.set_xlabel("Tỷ lệ thiếu (%)")
    save(fig, folder, "missing_data")


def plot_context(tables, folder):
    rates = tables["release_period"].pivot(index="period", columns="weekend", values="share")
    rates = rates.rename(columns={False: "Thứ hai – thứ sáu", True: "Thứ bảy – chủ nhật"})
    fig, ax = plt.subplots(figsize=(7, 3.6))
    (rates * 100).plot.bar(ax=ax, rot=0)
    ax.set(xlabel="Năm phát hành", ylabel="Tỷ lệ nhóm cao (%)")
    ax.legend()
    save(fig, folder, "release_period")

    local = tables["localization"].pivot(index="languages", columns="vietnamese", values="share")
    local = local.reindex(["0–9", "10–19", "20–29", "30+"])
    local.loc["Toàn mẫu"] = tables["localization_total"].set_index("vietnamese").share
    local = local.rename(columns={False: "Không ghi tiếng Việt", True: "Có ghi tiếng Việt"})
    fig, ax = plt.subplots(figsize=(7, 3.6))
    (local * 100).plot.bar(ax=ax, rot=0)
    ax.set(xlabel="Số ngôn ngữ trên Steam Store", ylabel="Tỷ lệ đạt 100.000 owners (%)", ylim=(0, 35))
    ax.legend(ncol=2)
    save(fig, folder, "localization")
