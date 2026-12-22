"""Chạy từ thư mục gốc sau khi xuất báo cáo và slide. Cần PyMuPDF."""
from pathlib import Path

import fitz
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "report"
OUTPUT = ROOT / "outputs/steam_analysis"


def table(name):
    return pd.read_csv(OUTPUT / (name + ".csv"))


def decimal(value, digits=2):
    return f"{value:.{digits}f}".replace(".", ",")


def count(value):
    return f"{value:,}".replace(",", ".")


def check_pages(pdf, pages, expected):
    text = " ".join(pdf[i - 1].get_text() for i in pages)
    missing = [value for value in expected if value not in text]
    if missing:
        raise ValueError(f"{pdf.name}, trang {pages} thiếu giá trị {missing}")


def check_results():
    word = fitz.open(REPORT / "Nhom27_Bao_cao.pdf")
    slides = fitz.open(REPORT / "Nhom27_Slides.pdf")
    sample = table("sampling").iloc[:4]
    odds = table("context_odds")
    cv = table("cv_summary")
    test = table("test_comparison").iloc[0]

    for pdf, pages in [(word, [2]), (slides, [5])]:
        for row in sample.itertuples():
            check_pages(pdf, pages, [count(row.games), count(row.high), decimal(100 * row.high_share)])
    info = table("input_summary").iloc[0]
    expected = [count(info.blank_cells), count(info.affected_rows), count(info.rows - info.affected_rows)]
    check_pages(word, [3], expected)
    check_pages(slides, [9], expected)
    language = table("localization")
    totals = language.groupby("vietnamese").games.sum()
    few = language[language.languages == "0–9"].set_index("vietnamese").games
    for pdf, page in [(word, 7), (slides, 15)]:
        check_pages(pdf, [page], [decimal(100 * rate, 1) for rate in few / totals])
    for pdf, pages in [(word, [8]), (slides, [16])]:
        for row in odds.itertuples():
            check_pages(pdf, pages, [count(row.n), decimal(row.crude_or), decimal(row.odds_ratio),
                                     decimal(row.ci_low), decimal(row.ci_high)])
    for pdf, pages in [(word, [8]), (slides, [22])]:
        for row in cv.itertuples():
            check_pages(pdf, pages, [row.model, decimal(row.mean_f1, 3), decimal(row.sd, 3),
                                     decimal(100 * row.recall_high, 1)])
    study = table("ablation")
    assert len(cv) == 8 and len(study) == 5
    for row in study.itertuples(index=False, name=None):
        year, mlp, no_relu, linear, gain = row
        values = [decimal(x, 4) for x in (mlp, no_relu, gain)]
        check_pages(slides, [23], values)
        if year == "Mean":
            check_pages(word, [9], values + [decimal(linear, 4)])
            check_pages(slides, [23], [decimal(linear, 4)])
    for pdf, pages in [(word, [9]), (slides, [24])]:
        check_pages(pdf, pages, [decimal(test.mlp_f1, 3), decimal(test.logistic_f1, 3),
                                 decimal(test.difference, 5), decimal(abs(test.ci_low), 3),
                                 decimal(test.ci_high, 3), f"{int(test.mlp_hits)}/{int(test.high_games)}",
                                 f"{int(test.logistic_hits)}/{int(test.high_games)}"])
    for name in ["eda", "missing_data", "insight_1_price", "insight_2_market",
                 "release_period", "localization", "confusion_matrix", "mlp_validation"]:
        image = Path("figures") / (name + ".png")
        if (OUTPUT / image).read_bytes() != (REPORT / image).read_bytes():
            raise ValueError(f"Hình cần kiểm tra lại: {image}")
    if (ROOT / "dashboard/figures/insights.png").read_bytes() != (REPORT / "figures/steam_dashboard.png").read_bytes():
        raise ValueError("Hình 9 cần cập nhật từ dashboard/figures/insights.png")
    ablation = table("feature_ablation").groupby("scenario").delta_macro_f1.mean()
    tuning = table("tuning_comparison").groupby("model")[["before", "after", "delta"]].mean()
    for pdf, ab_page, tune_page in [(word, 10, 10), (slides, 20, 21)]:
        for name in ["Bỏ tính năng", "Bỏ ngôn ngữ", "Bỏ năm phát hành"]:
            check_pages(pdf, [ab_page], [decimal(abs(ablation[name]), 5)])
        for row in tuning.itertuples():
            check_pages(pdf, [tune_page], [row.Index, decimal(row.before, 4), decimal(row.after, 4),
                                          decimal(abs(row.delta), 5)])
    errors = table("error_groups").set_index("group")
    for group in ["Dưới 10 USD", "Từ 10 USD", "Casual", "Simulation", "2024", "2025"]:
        row = errors.loc[group]
        check_pages(word, [11], [f"{row.hit}/{row.high}"])
    low = errors.loc["Dưới 10 USD"]
    check_pages(slides, [25], [f"{low.high_to_low} game", "72/137", "96/213"])
    check_pages(slides, [26], ["13/55", "33/66", decimal(100*errors.loc["2025", "recall_high"], 1)])
    charts = ROOT / "dashboard/figures"
    for name in ["checks_price_band", "checks_content_genres", "checks_release_year", "drop_groups",
                 "tuning", "errors_price_band", "errors_content_genres", "errors_release_year"]:
        src = charts if name.startswith("checks_") else charts / "panels"
        if (src / f"{name}.png").read_bytes() != (REPORT / f"figures/{name}.png").read_bytes():
            raise ValueError(f"Hình kiểm chứng chưa đồng bộ: {name}")
    print("Đã đối chiếu hai PDF, tám hình phân tích và chín ảnh dashboard.")


if __name__ == "__main__":
    check_results()
