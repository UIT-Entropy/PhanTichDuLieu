"""Hai trang dashboard vẽ bằng pandas (DataFrame.plot / Series.plot) trên lưới matplotlib.

Trang 1 "Thị trường và ngày phát hành": đổi theo bộ lọc (năm, thể loại, trả phí).
Trang 2 "Kiểm chứng và mô hình": số cố định do pipeline tính, không đổi theo bộ lọc.
Mọi hình trong báo cáo lấy từ chính các hàm vẽ ô ở đây, nên báo cáo và dashboard cùng số.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import TwoSlopeNorm
from matplotlib.ticker import FuncFormatter

from .data import FIRST_YEAR, LAST_YEAR

# Color rule for the whole dashboard: warm = more popular, cool = less popular.
CMAP = "coolwarm"
WARM = "#b40426"
COOL = "#3b4cc0"
NEUTRAL = "#9a9a9a"
INK = "#191919"
INK_SOFT = "#666666"
GRID = "#e6e6e6"
SURFACE = "#ffffff"

PERIODS = {"2016-2019": (2016, 2019), "2020-2022": (2020, 2022), "2023-2025": (2023, 2025)}
WEEKDAY_VI = {
    "Monday": "Thứ Hai", "Tuesday": "Thứ Ba", "Wednesday": "Thứ Tư", "Thursday": "Thứ Năm",
    "Friday": "Thứ Sáu", "Saturday": "Thứ Bảy", "Sunday": "Chủ nhật",
}
GENRE_VI = {
    "Action": "Hành động", "Adventure": "Phiêu lưu", "Casual": "Giải trí nhẹ", "Indie": "Indie",
    "Massively Multiplayer": "MMO", "Racing": "Đua xe", "RPG": "Nhập vai",
    "Simulation": "Mô phỏng", "Sports": "Thể thao", "Strategy": "Chiến thuật",
    "Education": "Giáo dục",
}
MODEL_VI = {
    "Baseline": "Luôn đoán Thấp", "Ordinal logistic": "Logistic thứ bậc",
    "CatBoost": "CatBoost", "MLP": "MLP",
}
EFFECT_LABELS = {
    ("H1", "All"): "Gộp 2016-2025",
    ("H4", "2016-2019"): "2016-2019",
    ("H4", "2020-2022"): "2020-2022",
    ("H4", "2023-2025"): "2023-2025",
    ("H2", "none"): "Chưa kiểm soát số ngôn ngữ",
    ("H2", "adaptive_bins"): "So với game cùng số ngôn ngữ",
    ("H2", "log_linear"): "Dạng log (sai dạng hàm)",
}
MIN_GENRE_GAMES = 100
GENRE_COLOR_LIMIT = 5  # percentage points; MMO sits far out and would wash out the rest

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.titlesize": 10.5,
    "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.titlecolor": INK,
    "axes.labelcolor": INK_SOFT, "axes.edgecolor": GRID, "axes.linewidth": 0.8,
    "xtick.color": INK_SOFT, "ytick.color": INK_SOFT, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
    "axes.spines.right": False, "axes.spines.left": False, "figure.facecolor": SURFACE,
    "savefig.facecolor": SURFACE, "legend.frameon": False,
})


# ---------- Filters and tables (pandas only) ----------

def filter_games(games, years=(FIRST_YEAR, LAST_YEAR), genre=None, pricing="all"):
    """Lọc như slicer của Power BI. pricing: "all", "paid" hoặc "free"."""
    mask = games.release_year.between(*years)
    if genre is not None:
        mask &= games.content_genres.map(lambda labels: genre in labels)
    if pricing == "paid":
        mask &= games.is_free.eq(0)
    elif pricing == "free":
        mask &= games.is_free.eq(1)
    return games.loc[mask]


def period_of(years):
    return pd.cut(years, [2015, 2019, 2022, 2025], labels=list(PERIODS))


def year_rates(games):
    return games.groupby("release_year").high_popularity.agg(n="size", rate="mean")


def weekday_gaps(games):
    """Tỷ lệ nhóm Cao theo thứ, trừ mức nền của cùng giai đoạn (điểm %)."""
    data = games.assign(period=period_of(games.release_year))
    rates = data.pivot_table(
        index="release_weekday", columns="period", values="high_popularity",
        aggfunc="mean", observed=False,
    ).reindex(list(WEEKDAY_VI))
    counts = data.pivot_table(
        index="release_weekday", columns="period", values="high_popularity",
        aggfunc="size", observed=False,
    ).reindex(list(WEEKDAY_VI))
    base = data.groupby("period", observed=False).high_popularity.mean()
    gaps = rates.sub(base, axis=1).mul(100)
    return gaps, rates.mul(100), counts, base.mul(100)


def genre_table(games):
    base = games.high_popularity.mean()
    labels = games.explode("content_genres").dropna(subset=["content_genres"])
    table = labels.groupby("content_genres").high_popularity.agg(n="size", rate="mean")
    table = table.loc[table.n.ge(MIN_GENRE_GAMES)]
    table["gap"] = (table.rate - base) * 100
    table["rate"] *= 100
    return table.rename(index=GENRE_VI), base * 100


def kpis(games):
    weekend = games.release_weekday.isin(["Saturday", "Sunday"])
    rates = games.groupby(games.release_weekday).high_popularity.mean().reindex(list(WEEKDAY_VI))
    return {
        "Số game": f"{len(games):,}".replace(",", "."),
        "Tỷ lệ nhóm Cao (mức nền)": pct(games.high_popularity.mean() * 100),
        "Ngày thường / cuối tuần": (
            f"{pct(games.loc[~weekend].high_popularity.mean() * 100)}"
            f" / {pct(games.loc[weekend].high_popularity.mean() * 100)}"
        ),
        "Thứ cao nhất": WEEKDAY_VI[rates.idxmax()] if rates.notna().any() else "-",
    }


def pct(value, digits=1):
    return "-" if pd.isna(value) else f"{value:.{digits}f}%".replace(".", ",")


def p_text(value):
    return "p < 0,001" if value < 0.001 else f"p = {value:.3f}".replace(".", ",")


def decimal_comma(ax, axis="y"):
    formatter = FuncFormatter(lambda value, _: f"{value:g}".replace(".", ","))
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(formatter)


# ---------- Panels ----------

def draw_kpis(axes, values):
    for ax, (label, value) in zip(axes, values.items()):
        ax.set_axis_off()
        ax.text(0, 0.62, value, fontsize=19, fontweight="bold", color=INK, transform=ax.transAxes)
        ax.text(0, 0.18, label, fontsize=9, color=INK_SOFT, transform=ax.transAxes)


def plot_year_trend(ax, games):
    table = year_rates(games)
    (table.rate * 100).plot(ax=ax, color=INK, linewidth=2, marker="o", markersize=5)
    first, last = table.index.min(), table.index.max()
    for year in (first, last):
        ax.annotate(
            pct(table.rate[year] * 100), (year, table.rate[year] * 100),
            textcoords="offset points", xytext=(0, 8), ha="center", color=INK, fontsize=9,
        )
    ax.set_title("A. Game càng mới, càng ít thời gian tích lũy owners")
    ax.set_xlabel("Năm phát hành")
    ax.set_ylabel("% game nhóm Cao")
    decimal_comma(ax)
    ax.set_ylim(0, max(table.rate * 100) * 1.25)
    ax.set_xticks(table.index)
    ax.tick_params(axis="x", labelrotation=0)


def plot_weekday_gaps(axes, games, limit=None, n_in_title=False):
    gaps, rates, counts, base = weekday_gaps(games)
    limit = limit or max(np.nanmax(np.abs(gaps.to_numpy())), 1)
    norm = TwoSlopeNorm(vmin=-limit, vcenter=0, vmax=limit)
    colormap = plt.get_cmap(CMAP)
    for ax, period in zip(axes, PERIODS):
        series = gaps[period].rename(index=WEEKDAY_VI).iloc[::-1]
        if series.isna().all():
            ax.set_axis_off()
            ax.set_title(f"{period}", fontsize=9.5, fontweight="normal")
            ax.text(0.5, 0.5, "Không có game trong bộ lọc", ha="center", va="center",
                    color=INK_SOFT, transform=ax.transAxes)
            continue
        colors = [colormap(norm(v)) if pd.notna(v) else NEUTRAL for v in series]
        series.plot.barh(ax=ax, color=colors, width=0.72)
        ax.axvline(0, color=INK_SOFT, linewidth=0.9)
        ax.set_xlim(-limit * 1.15, limit * 1.15)
        weekend_n = int(counts.loc[["Saturday", "Sunday"], period].sum())
        title = f"{period}  (nền {pct(base[period])})"
        if n_in_title:
            title = f"{period}, nền {pct(base[period])}\ncuối tuần: {weekend_n} game"
        ax.set_title(title, fontsize=8.5 if n_in_title else 9.5, fontweight="normal")
        ax.set_xlabel("Chênh so với nền (điểm %)")
        ax.set_ylabel("")
        ax.grid(axis="y", visible=False)
        if not n_in_title:
            ax.text(
                0.99, 0.02, f"cuối tuần n = {weekend_n}", transform=ax.transAxes,
                ha="right", va="bottom", fontsize=8, color=INK_SOFT,
            )
    for ax in axes[1:]:
        ax.tick_params(axis="y", labelleft=False, length=0)


def plot_genre_scatter(ax, games):
    table, base = genre_table(games)
    limit = GENRE_COLOR_LIMIT
    table.plot.scatter(
        x="n", y="rate", c=table.gap.clip(-limit, limit), cmap=CMAP,
        norm=TwoSlopeNorm(vcenter=0, vmin=-limit, vmax=limit),
        s=80, edgecolors=INK_SOFT, linewidths=0.6, logx=True, ax=ax, colorbar=False,
    )
    ax.axhline(base, color=INK_SOFT, linewidth=0.9, linestyle="--")
    ax.text(ax.get_xlim()[0] * 1.05, base, f" nền {pct(base)}", va="bottom", fontsize=8, color=INK_SOFT)
    placed = []
    for name, row in table.sort_values("rate", ascending=False).iterrows():
        x, y = ax.transData.transform((row.n, row.rate))
        offset = -3
        while any(abs(x - px) < 70 and abs(y + offset - py) < 12 for px, py in placed):
            offset -= 11
        placed.append((x, y + offset))
        ax.annotate(name, (row.n, row.rate), textcoords="offset points", xytext=(7, offset), fontsize=8, color=INK)
    ax.set_title("C. Thể loại: số game (cung) và tỷ lệ nhóm Cao")
    ax.set_xlabel("Số game trong bộ lọc (thang log)")
    ax.set_ylabel("% game nhóm Cao")
    decimal_comma(ax)


def plot_forest(ax, effects, keys, title, xlim=(0.2, 4)):
    rows = []
    for hypothesis, key in keys:
        column = "sample" if hypothesis in ("H1", "H4") else "spec"
        match = effects.loc[effects.hypothesis.eq(hypothesis) & effects[column].eq(key)].iloc[0]
        rows.append({"label": EFFECT_LABELS[(hypothesis, key)], **match[["odds_ratio", "ci_low", "ci_high", "p_value"]]})
    table = pd.DataFrame(rows).iloc[::-1].reset_index(drop=True)
    for position, row in table.iterrows():
        if row.ci_high < 1:
            color = COOL
        elif row.ci_low > 1:
            color = WARM
        else:
            color = NEUTRAL
        ax.errorbar(
            row.odds_ratio, position,
            xerr=[[row.odds_ratio - row.ci_low], [row.ci_high - row.odds_ratio]],
            fmt="o", color=color, ecolor=color, elinewidth=2, capsize=0, markersize=7,
        )
        ax.text(
            1.02, position, f"{row.odds_ratio:.2f}".replace(".", ",") + f"   {p_text(row.p_value)}",
            va="center", ha="left", fontsize=8.5, color=INK, transform=ax.get_yaxis_transform(),
        )
    ax.axvline(1, color=INK_SOFT, linewidth=0.9)
    ax.set_xscale("log")
    ax.set_xlim(*xlim)
    ax.set_xticks([0.25, 0.5, 1, 2, 4])
    ax.set_xticklabels(["0,25", "0,5", "1", "2", "4"])
    ax.minorticks_off()
    ax.set_yticks(range(len(table)))
    ax.set_yticklabels(table.label)
    ax.set_ylim(-0.6, len(table) - 0.4)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Odds ratio, KTC 95% (thang log, 1 = không khác)")
    ax.set_title(title)


def plot_vi_support(ax, games):
    sample = games.loc[games.n_languages.lt(100)]
    bands = pd.cut(sample.n_languages, [0, 5, 10, 15, 20, 25, 30, 99])
    has_vi = sample.languages.map(lambda labels: "Vietnamese" in labels)
    share = has_vi.groupby(bands, observed=True).mean().mul(100)
    share.index = ["1-5", "6-10", "11-15", "16-20", "21-25", "26-30", "31-99"]
    share.plot.bar(ax=ax, color=NEUTRAL, width=0.72)
    ax.patches[-2].set_color(INK)
    ax.patches[-1].set_color(INK)
    ax.set_title("F. Tiếng Việt đi kèm gói dịch lớn")
    ax.set_xlabel("Số ngôn ngữ khai báo")
    ax.set_ylabel("% game có tiếng Việt")
    ax.set_ylim(0, 105)
    ax.tick_params(axis="x", labelrotation=0)
    ax.grid(axis="x", visible=False)
    for patch, value in zip(ax.patches, share):
        ax.text(patch.get_x() + patch.get_width() / 2, value + 2, pct(value, 0), ha="center", fontsize=8, color=INK)


def plot_models(ax, bootstrap, metrics, selected):
    test = bootstrap.loc["test"].copy()
    test.loc["Baseline", "macro_f1"] = metrics.loc["Baseline", "test_macro_f1"]
    order = ["Baseline", "Ordinal logistic", "CatBoost", "MLP"]
    test = test.reindex(order)
    for position, (name, row) in enumerate(test.iterrows()):
        color = INK if name == selected else NEUTRAL
        if pd.notna(row.ci_low):
            ax.errorbar(
                row.macro_f1, position, xerr=[[row.macro_f1 - row.ci_low], [row.ci_high - row.macro_f1]],
                fmt="o", color=color, ecolor=color, elinewidth=2, markersize=7,
            )
        else:
            ax.plot(row.macro_f1, position, "o", color=color, markersize=7)
        ax.text(row.macro_f1, position + 0.22, f"{row.macro_f1:.3f}".replace(".", ","), ha="center", fontsize=8, color=INK)
    ax.set_yticks(range(len(order)))
    notes = {selected: " (chọn)", "Ordinal logistic": " (giải thích)"}
    ax.set_yticklabels([MODEL_VI[name] + notes.get(name, "") for name in order])
    decimal_comma(ax, "x")
    ax.set_xlim(0.25, 0.55)
    ax.set_ylim(-0.6, len(order) - 0.4)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Macro-F1 trên tập test 2024-2025, KTC 95% bootstrap")
    ax.set_title("G. Mô hình: hơn baseline rõ, ba mô hình ngang nhau")


def plot_confusion(ax, predictions, model):
    """Ma trận nhầm lẫn trên tập test, hàng là nhóm thật, cột là nhóm dự đoán."""
    order = ["Low", "Medium", "High"]
    labels = {"Low": "Thấp", "Medium": "TB", "High": "Cao"}
    table = pd.crosstab(predictions.tier, predictions[model]).reindex(index=order, columns=order, fill_value=0)
    share = table.div(table.sum(axis=1), axis=0)
    ax.imshow(share.to_numpy(), cmap="Greys", vmin=0, vmax=1.6)
    for i, actual in enumerate(order):
        for j, predicted in enumerate(order):
            ax.text(j, i, f"{table.loc[actual, predicted]:,}".replace(",", "."), ha="center", va="center",
                    fontsize=8.5, color=INK, fontweight="bold" if i == j else "normal")
    ax.set_xticks(range(3))
    ax.set_xticklabels([labels[name] for name in order])
    ax.set_yticks(range(3))
    ax.set_yticklabels([labels[name] for name in order])
    ax.set_xlabel("Dự đoán")
    ax.set_ylabel("Thực tế")
    ax.grid(False)
    ax.set_title(f"Ma trận nhầm lẫn {MODEL_VI.get(model, model)} (test)")


# ---------- Pages ----------

def describe_filters(years, genre, pricing):
    pricing_vi = {"all": "mọi mức giá", "paid": "chỉ game trả phí", "free": "chỉ game miễn phí"}[pricing]
    genre_vi = GENRE_VI.get(genre, "mọi thể loại") if genre else "mọi thể loại"
    return f"Bộ lọc: {years[0]}-{years[1]}, {genre_vi}, {pricing_vi}"


def draw_market_page(games, years=(FIRST_YEAR, LAST_YEAR), genre=None, pricing="all", figsize=(16, 10)):
    """Trang 1: tổng quan trước (KPI, xu hướng năm), rồi insight chính (thứ trong tuần)."""
    data = filter_games(games, years, genre, pricing)
    fig = plt.figure(figsize=figsize)
    grid = fig.add_gridspec(3, 6, height_ratios=[0.35, 2.1, 2.4], hspace=0.6, wspace=0.45)
    fig.suptitle("Steam 2016-2025: ngày phát hành và độ phổ biến", x=0.07, ha="left", fontsize=15, fontweight="bold", color=INK)
    fig.text(0.07, 0.935, describe_filters(years, genre, pricing) + ".  Nhóm Cao: cận dưới owners từ 100.000.", fontsize=9.5, color=INK_SOFT)
    tiles = grid[0, :].subgridspec(1, 4)
    draw_kpis([fig.add_subplot(tiles[0, i]) for i in range(4)], kpis(data))
    plot_year_trend(fig.add_subplot(grid[1, 0:3]), data)
    plot_genre_scatter(fig.add_subplot(grid[1, 3:6]), data)
    weekday_axes = [fig.add_subplot(grid[2, 2 * i:2 * i + 2]) for i in range(3)]
    plot_weekday_gaps(weekday_axes, data)
    top = weekday_axes[0].get_position().y1
    fig.text(
        weekday_axes[0].get_position().x0, top + 0.045,
        "B. Tỷ lệ nhóm Cao theo thứ phát hành, so với nền của cùng giai đoạn",
        fontsize=10.5, fontweight="bold", color=INK,
    )
    return fig


def draw_evidence_page(games, results_dir):
    """Trang 2: số cố định từ pipeline (OR, KTC, macro-F1), không đổi theo bộ lọc."""
    results_dir = Path(results_dir)
    effects = pd.read_csv(results_dir / "hypotheses" / "logit_effects.csv")
    bootstrap = pd.read_csv(results_dir / "model_bootstrap.csv", index_col=[0, 1])
    metrics = pd.read_csv(results_dir / "model_metrics.csv", index_col=0)
    fig = plt.figure(figsize=(16, 9))
    grid = fig.add_gridspec(2, 2, hspace=0.5, wspace=0.75)
    fig.suptitle("Kiểm chứng sau khi kiểm soát biến gây nhiễu", x=0.07, ha="left", fontsize=15, fontweight="bold", color=INK)
    fig.text(
        0.07, 0.925,
        "Số cố định do Python tính (hồi quy logistic có kiểm soát năm, giá, thể loại, tính năng, ngôn ngữ), không đổi theo bộ lọc.",
        fontsize=9.5, color=INK_SOFT,
    )
    plot_forest(
        fig.add_subplot(grid[0, 0]), effects,
        [("H1", "All"), ("H4", "2016-2019"), ("H4", "2020-2022"), ("H4", "2023-2025")],
        "D. Cuối tuần so với ngày thường", xlim=(0.25, 2),
    )
    plot_forest(
        fig.add_subplot(grid[0, 1]), effects,
        [("H2", "none"), ("H2", "adaptive_bins"), ("H2", "log_linear")],
        "E. Có tiếng Việt so với không", xlim=(0.25, 4),
    )
    plot_vi_support(fig.add_subplot(grid[1, 0]), games)
    plot_models(fig.add_subplot(grid[1, 1]), bootstrap, metrics, selected="MLP")
    return fig


def key_results(games, results_dir):
    """Ba Key result viết thành điều kiện kiểm chứng được."""
    results_dir = Path(results_dir)
    effects = pd.read_csv(results_dir / "hypotheses" / "logit_effects.csv")
    bootstrap = pd.read_csv(results_dir / "model_bootstrap.csv", index_col=[0, 1])
    metrics = pd.read_csv(results_dir / "model_metrics.csv", index_col=0)
    recent = effects.loc[effects.hypothesis.eq("H4") & effects["sample"].ne("2016-2019")]
    base = games.high_popularity.mean()
    best_day = games.groupby("release_weekday").high_popularity.mean().max()
    ordinal_test = bootstrap.loc[("test", "Ordinal logistic")]
    baseline = metrics.loc["Baseline", "test_macro_f1"]
    rows = [
        ("KR1", "KTC 95% của OR cuối tuần nằm hẳn dưới 1 ở 2020-2022 và 2023-2025",
         ", ".join(f"{row.ci_high:.3f}" for row in recent.itertuples()), bool(recent.ci_high.lt(1).all())),
        ("KR2", "Thứ tốt nhất có tỷ lệ nhóm Cao >= 1,2 lần mức nền",
         f"{best_day / base:.2f} lần", bool(best_day / base >= 1.2)),
        ("KR3", "Cận dưới KTC macro-F1 test của mô hình giải thích > baseline",
         f"{ordinal_test.ci_low:.3f} so với {baseline:.3f}", bool(ordinal_test.ci_low > baseline)),
    ]
    table = pd.DataFrame(rows, columns=["kr", "dieu_kien", "gia_tri", "dat"]).set_index("kr")
    table["dat"] = table.dat.map({True: "Đạt", False: "Chưa đạt"})
    return table


def save_report_figures(games, results_dir, out_dir, dpi=200):
    """Xuất từng ô thành hình riêng cho báo cáo Word (bề ngang khoảng 16 cm)."""
    results_dir, out_dir = Path(results_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    effects = pd.read_csv(results_dir / "hypotheses" / "logit_effects.csv")
    bootstrap = pd.read_csv(results_dir / "model_bootstrap.csv", index_col=[0, 1])
    metrics = pd.read_csv(results_dir / "model_metrics.csv", index_col=0)
    figures = {}

    fig, ax = plt.subplots(figsize=(6.3, 2.6))
    plot_year_trend(ax, games)
    figures["hinh_nam.png"] = fig

    fig, axes = plt.subplots(1, 3, figsize=(6.3, 3.0), sharey=True)
    plot_weekday_gaps(list(axes), games, n_in_title=True)
    for ax in axes:
        ax.set_xlabel("Chênh (điểm %)")
    figures["hinh_thu.png"] = fig

    fig, ax = plt.subplots(figsize=(6.3, 2.2))
    plot_forest(
        ax, effects, [("H1", "All"), ("H4", "2016-2019"), ("H4", "2020-2022"), ("H4", "2023-2025")],
        "Cuối tuần so với ngày thường", xlim=(0.25, 2),
    )
    figures["hinh_or_cuoi_tuan.png"] = fig

    fig, axes = plt.subplots(1, 2, figsize=(6.3, 2.6), gridspec_kw={"width_ratios": [1.25, 1], "wspace": 0.95})
    plot_forest(axes[0], effects, [("H2", "none"), ("H2", "adaptive_bins"), ("H2", "log_linear")],
                "Có tiếng Việt so với không", xlim=(0.25, 4))
    axes[0].set_xlabel("Odds ratio, KTC 95%")
    plot_vi_support(axes[1], games)
    axes[1].tick_params(axis="x", labelrotation=45, labelsize=7.5)
    figures["hinh_tieng_viet.png"] = fig

    predictions = pd.read_csv(results_dir / "test_predictions.csv")
    fig, axes = plt.subplots(1, 2, figsize=(6.3, 2.4), gridspec_kw={"width_ratios": [1.7, 1], "wspace": 0.35})
    plot_models(axes[0], bootstrap, metrics, selected="MLP")
    axes[0].set_title("Macro-F1 trên tập test")
    axes[0].set_xlabel("Macro-F1, KTC 95% bootstrap")
    plot_confusion(axes[1], predictions, "MLP")
    figures["hinh_mo_hinh.png"] = fig

    for fig in figures.values():
        for ax in fig.axes:
            title = ax.get_title(loc="left")
            if title[:2] in ("A.", "B.", "C.", "D.", "E.", "F.", "G."):
                ax.set_title(title[3:], loc="left")
    figures["dashboard_trang_1.png"] = draw_market_page(games)
    figures["dashboard_bao_cao.png"] = draw_market_page(games, figsize=(12, 9.5))
    figures["dashboard_trang_2.png"] = draw_evidence_page(games, results_dir)
    for name, fig in figures.items():
        fig.savefig(out_dir / name, dpi=dpi, bbox_inches="tight")
        plt.close(fig)
    return sorted(figures)
