"""Biểu đồ kiểm chứng trên validation và phân tích lỗi trên test."""

import pandas as pd
from ..config import MIN_HIGH_FOR_CHART, PRICE_CUTOFF
from .panels import BLUE, GRAY, chart, save_panel, value


def plot_features(features, folder):
    data = features[features.scenario != "Đầy đủ"]
    delta = data.groupby("scenario").delta_macro_f1.mean().sort_values()
    fig, ax = chart("Bỏ từng nhóm biến · Logistic Regression")
    bars = ax.barh(delta.index, delta, color=BLUE, height=.55)
    ax.bar_label(bars, labels=[value(x, 4) for x in delta], padding=5, fontsize=11)
    ax.axvline(0, color=GRAY, linewidth=1)
    ax.set(xlim=(-.061, .016), xticks=[])
    ax.set_xlabel("Thay đổi F1-macro so với đủ biến", color=GRAY, fontsize=11)
    ax.invert_yaxis()
    save_panel(fig, folder, "drop_groups")


def plot_tuning(scores, folder):
    means = scores.groupby("model")[["before", "after"]].mean().sort_values("after", ascending=False)
    fig, ax = chart("F1-macro trung bình · 2020–2023")
    means.columns = ["Cố định", "Chọn theo năm"]
    means.plot.bar(ax=ax, rot=0, width=.68, color=["#86a9cb", BLUE])
    for bars in ax.containers:
        ax.bar_label(bars, labels=[value(b.get_height(), 4) for b in bars], padding=4, fontsize=11)
    ax.set(ylim=(0, .69), xlabel="", yticks=[])
    ax.legend(loc="upper left", ncol=2, frameon=False, fontsize=11)
    save_panel(fig, folder, "tuning")


def plot_errors(data, field, title, folder):
    rows = data[data.segment == field].copy()
    if field == "content_genres":
        rows = rows[rows.high >= MIN_HIGH_FOR_CHART].sort_values("recall_high", ascending=False)
    if field == "price_band":
        rows = rows.set_index("group").loc[["Miễn phí", f"Dưới {PRICE_CUTOFF} USD", f"Từ {PRICE_CUTOFF} USD"]].reset_index()
    fig, ax = chart("MLP trên tập test 2024–2025 · Recall nhóm cao theo " + title, wide=True)
    bars = ax.bar(rows.group, 100 * rows.recall_high, width=.49, color=BLUE)
    labels = [f"{value(100*r.recall_high)}%  ({r.hit}/{r.high})" for r in rows.itertuples()]
    ax.bar_label(bars, labels=labels, padding=4, fontsize=11)
    ax.set_ylim(0, 70)
    ax.set_yticks([0, 20, 40, 60], ["0%", "20%", "40%", "60%"])
    ax.grid(axis="y", alpha=.18)
    save_panel(fig, folder, "errors_" + field)


def diagnostic_boards(results, folder, compose):
    charts = folder / "panels"
    features = pd.read_csv(results / "feature_ablation.csv")
    scores = pd.read_csv(results / "tuning_comparison.csv")
    errors = pd.read_csv(results / "error_groups.csv")
    plot_features(features, charts)
    plot_tuning(scores, charts)
    total = errors[errors.segment == "release_year"].sum(numeric_only=True)
    metrics = [
        ("Game thực tế thuộc nhóm cao", str(int(total.high)), "trên tập test"),
        ("MLP nhận diện đúng", str(int(total.hit)), value(100*total.hit/total.high)+"% nhóm cao"),
        ("MLP xếp nhầm vào nhóm thấp", str(int(total.high_to_low)), value(100*total.high_to_low/total.high)+"% nhóm cao")]
    notes = {
        "price_band": ("giá niêm yết", "Game miễn phí tách riêng. Dưới 10 USD chỉ gồm game trả phí. Mức giá ghi nhận khi thu thập có thể khác giá lúc ra mắt."),
        "content_genres": ("thể loại", "Chỉ hiện thể loại có ít nhất 30 game nhóm cao. Một game có thể thuộc nhiều thể loại nên không cộng các cột."),
        "release_year": ("năm phát hành", "Game ra mắt muộn có ít thời gian tích lũy owners hơn. Các tỷ lệ được tính tại thời điểm thu thập.")}
    for field, (title, note) in notes.items():
        plot_errors(errors, field, title, charts)
        compose(folder, "checks_" + field, "Kiểm chứng mô hình và phân tích sai số",
                "Validation 2020–2023   /   Test 2024–2025", metrics,
                ["drop_groups", "tuning", "errors_" + field], note)
