"""Các biểu đồ thành phần của ba trang trình chiếu."""

import matplotlib.pyplot as plt
import pandas as pd

from ..config import MIN_GENRE_GAMES, MARKET_START_YEAR, LAST_YEAR

BLUE = "#165daa"
ORANGE = "#c45827"
INK = "#132c43"


GRAY = "#465e72"


def value(x, digits=1):
    return f"{x:.{digits}f}".replace(".", ",")


def chart(title, wide=False):
    fig, ax = plt.subplots(figsize=(15 if wide else 7.2, 2.6 if wide else 3.1), layout="constrained")
    ax.set_title(title, loc="left", fontsize=14, pad=10, weight="bold", color=INK)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#b1c3d0")
    ax.tick_params(length=0, pad=6, labelsize=11, colors=INK)
    ax.set_axisbelow(True)
    return fig, ax


def save_panel(fig, folder, name):
    fig.savefig(folder / (name + ".png"), dpi=140)
    plt.close(fig)


def overview(results, folder):
    years = pd.read_csv(results / "year_by_tier.csv", index_col="release_year")
    totals = years.sum()
    fig, ax = chart("Số game theo nhóm owners")
    bars = ax.barh(["Thấp", "Trung bình", "Cao"], totals, height=.56, color=["#91b4d8", "#91b4d8", BLUE])
    ax.invert_yaxis()
    ax.set_xlim(0, totals.max()*1.43)
    ax.bar_label(bars, labels=[f"{n:,}".replace(",", ".") + "   " + value(100*n/totals.sum(),2) + "%" for n in totals], padding=6, fontsize=12)
    ax.set_xticks([])
    save_panel(fig, folder, "tiers")

    fig, ax = chart("Tỷ lệ nhóm cao theo năm phát hành (%)")
    rate = years.High / years.sum(axis=1) * 100
    ax.plot(rate.index, rate, marker="o", color=BLUE, linewidth=2)
    ax.set_xticks(rate.index)
    ax.set_ylim(0, rate.max()*1.25)
    ax.grid(axis="y", alpha=0.25)
    for year, v in rate.items():
        ax.annotate(value(v), (year, v), xytext=(0, 9), textcoords="offset points", ha="center", fontsize=11)
    save_panel(fig, folder, "years")

    fig, ax = chart(f"Tỷ lệ nhóm cao theo thể loại (%)    /    {MARKET_START_YEAR}–{LAST_YEAR}, từ {MIN_GENRE_GAMES} game mỗi thể loại", wide=True)
    genres = pd.read_csv(results / "market_by_genre.csv")
    genres = genres[genres.games >= MIN_GENRE_GAMES]
    names = genres.content_genres.replace("Massively Multiplayer", "MMO")
    names = [name + "\nn = " + f"{n:,}".replace(",", ".") for name, n in zip(names, genres.games)]
    bars = ax.bar(names, 100*genres.high_share, color=BLUE, width=0.52)
    ax.bar_label(bars, labels=[value(v*100) for v in genres.high_share], padding=4, fontsize=11)
    ax.set_ylim(0, genres.high_share.max()*125)
    ax.grid(axis="y", alpha=0.25)
    save_panel(fig, folder, "genres")
    return totals


def grouped(table, flag, group, title, legend, folder, filename):
    fig, ax = chart(title)
    rates = table.pivot(index=group, columns=flag, values="share")
    if flag == "vietnamese":
        rates = rates.reindex(["0–9", "10–19", "20–29", "30+"])
    rates.columns = legend
    (100*rates).plot.bar(ax=ax, color=["#749ec9", ORANGE], rot=0, width=0.7)
    for bars in ax.containers:
        ax.bar_label(bars, labels=[value(b.get_height()) for b in bars], padding=3, fontsize=11)
    ax.set_ylim(0, 36)
    ax.set_yticks([0,10,20,30])
    ax.set_xlabel("")
    ax.grid(axis="y", alpha=0.2)
    ax.legend(loc="upper left", ncol=2, frameon=False, fontsize=11)
    save_panel(fig, folder, filename)


def insights(results, folder):
    days = pd.read_csv(results / "release_period.csv")
    languages = pd.read_csv(results / "localization.csv")
    grouped(days, "weekend", "period", "Tỷ lệ theo giai đoạn phát hành (%)",
            ["Ngày thường", "Cuối tuần"], folder, "release")
    grouped(languages, "vietnamese", "languages", "Tỷ lệ theo số ngôn ngữ hỗ trợ (%)",
            ["Không ghi tiếng Việt", "Có ghi tiếng Việt"], folder, "languages")

    odds = pd.read_csv(results / "context_odds.csv").set_index("variable")
    odds = odds.loc[["weekend", "vietnamese"]]
    fig, ax = chart("Odds ratio trên cùng mẫu hồi quy", wide=True)
    ax.axvline(1, color=GRAY, linestyle="--", linewidth=1.2)
    for x, header in [(-.87, "Nhóm so sánh"), (.08, "OR thô"), (1.51, "OR điều chỉnh"), (1.96, "KTC 95%")]:
        ax.text(x, -.63, header, color=GRAY, fontsize=12, ha="left" if x < 0 else "center")
    labels = ["Cuối tuần so với ngày thường", "Có ghi so với không ghi tiếng Việt"]
    for i, row in enumerate(odds.itertuples()):
        ax.text(-.87, i, labels[i], va="center", color=INK, fontsize=13)
        ax.text(.08, i, value(row.crude_or,2), ha="center", va="center", fontsize=13)
        ax.hlines(i, row.ci_low, row.ci_high, color=BLUE, linewidth=3)
        ax.scatter(row.odds_ratio, i, s=115, color=BLUE)
        ax.text(1.51, i, value(row.odds_ratio,2), ha="center", va="center", weight="bold", fontsize=14, color=BLUE)
        ax.text(1.96, i, f"[{value(row.ci_low,2)} – {value(row.ci_high,2)}]", ha="center", va="center", fontsize=13)
    ax.set(yticks=[], ylim=(1.45,-.91), xlim=(-.88,2.18))
    ax.spines["bottom"].set_bounds(.4,1.2)
    ax.set_xticks([.4,.6,.8,1,1.2], ["0,4","0,6","0,8","1","1,2"])
    save_panel(fig, folder, "odds")
    return days, languages, odds


def models(results, folder):
    cv = pd.read_csv(results / "cv_summary.csv")
    folds = pd.read_csv(results / "cv_folds.csv")
    fig, ax = chart("F1-macro trung bình · 2020–2023")
    bars = ax.barh(cv.model, cv.mean_f1, height=.62, color="#89b0d5")
    bars[0].set_color(BLUE)
    ax.bar_label(bars, labels=[value(v,3) for v in cv.mean_f1], padding=4, fontsize=11)
    ax.invert_yaxis()
    ax.set_xlim(0, max(0.62,cv.mean_f1.max()*1.22))
    ax.set_xticks([])
    save_panel(fig, folder, "ranking")

    matrix = folds.pivot(index="model", columns="year", values="macro_f1").loc[cv.model]
    fig, ax = chart("F1-macro từng năm (in đậm điểm cao nhất)")
    ax.imshow(matrix, cmap="Blues", aspect="auto", vmin=0.27, vmax=0.79)
    ax.set_xticks(range(len(matrix.columns)), matrix.columns)
    ax.set_yticks(range(len(matrix)), matrix.index)
    ax.xaxis.tick_top()
    for i, row in enumerate(matrix.values):
        for j, score in enumerate(row):
            weight = "bold" if score == matrix.iloc[:, j].max() else "normal"
            ax.text(j, i, value(score,5), ha="center", va="center", weight=weight, color=INK, fontsize=11)
    save_panel(fig, folder, "scores")

    test = pd.read_csv(results / "test_comparison.csv").iloc[0]
    fig, ax = chart(f"Tập kiểm tra 2024–2025 · Kết quả trên {int(test.high_games)} game đạt 100.000 owners", wide=True)
    hits = [test.mlp_hits, test.logistic_hits]
    missed = [test.high_games - n for n in hits]
    ax.barh(["MLP", "Logistic Regression"], hits, color=BLUE, height=.6)
    ax.barh([0, 1], missed, left=hits, color="#e5edf4", height=.6)
    for i, n in enumerate(hits):
        ax.text(n/2, i, f"{int(n)} đúng   ({value(100*n/test.high_games)}%)",
                ha="center", va="center", color="white", weight="bold", fontsize=13)
        ax.text(n + missed[i]/2, i, f"{int(missed[i])} bỏ sót", ha="center", va="center", color=INK, fontsize=13)
    ax.set(xlim=(0, test.high_games), xticks=[])
    ax.spines["bottom"].set_visible(False)
    ax.invert_yaxis()
    save_panel(fig, folder, "test")
    return cv, test
