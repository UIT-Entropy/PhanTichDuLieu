"""Chạy phân tích và lưu bảng, hình cùng kết quả dự đoán."""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from .data import (
    DEFAULT_DATA,
    DEFAULT_OUTPUT,
    LAST_YEAR,
    MARKET_START_YEAR,
    MIN_GENRE_GAMES,
    TIERS,
    dataset_hash,
    load_games,
)
from .insights import (
    adjusted_odds,
    analyze_coop,
    analyze_paid_prices,
    hidden_gems,
    market_opportunities,
)
from .modeling.clustering import cluster_games
from .modeling.temporal_cv import run_cv
from .plots import plot_eda, plot_insights, plot_models


def run(data_path=DEFAULT_DATA, output=DEFAULT_OUTPUT):
    games = load_games(data_path)
    output.mkdir(parents=True, exist_ok=True)
    run_info = output / "run_info.json"
    run_info.unlink(missing_ok=True)
    input_hash = dataset_hash(data_path)
    figures = output / "figures"
    figures.mkdir(exist_ok=True)

    print(f"EDA: {len(games):,} games", flush=True)
    plot_eda(games, figures)
    tables = analyze_games(games)
    plot_insights(
        games, tables["coop_by_tier"], tables["market_by_genre"], tables["hidden_gems"], figures
    )
    save_analysis_tables(tables, output)

    print("Exploring Steam game clusters", flush=True)
    cluster_games(games, output)
    cluster_games(games, output / "kmeans_log", log_languages=True)
    print("Comparing classifiers", flush=True)
    predictions, history = run_cv(games, output)
    plot_models(predictions, history, figures)
    write_summary(games, tables, output)
    run_info.write_text(json.dumps({"data_sha256": input_hash}, indent=2), encoding="utf-8")
    print(f"Results: {output.resolve()}", flush=True)


def analyze_games(games):
    coverage = pd.crosstab(games.release_year, games.tier).reindex(columns=TIERS, fill_value=0)

    print("Three insights and statistical tests", flush=True)
    prices, price_test, pairs = analyze_paid_prices(games)
    coop, coop_test = analyze_coop(games)
    odds = adjusted_odds(games)
    tests = pd.DataFrame([price_test, coop_test])
    market, market_by_year = market_opportunities(games)
    gems = hidden_gems(games)
    gems_50 = hidden_gems(games, min_reviews=50)

    tables = {
        "year_by_tier": coverage,
        "price_by_tier": prices,
        "coop_by_tier": coop,
        "statistical_tests": tests,
        "price_posthoc": pairs,
        "adjusted_odds": odds,
        "market_by_genre": market,
        "market_by_genre_year": market_by_year,
        "hidden_gems": gems,
        "hidden_gems_50_reviews": gems_50,
    }
    return tables


def save_analysis_tables(tables, output):
    indexed = {"year_by_tier", "price_by_tier", "coop_by_tier", "adjusted_odds"}
    for name, table in tables.items():
        table.to_csv(output / f"{name}.csv", index=name in indexed, encoding="utf-8-sig")


def write_summary(games, tables, output):
    coop = tables["coop_by_tier"]
    tests = tables["statistical_tests"]
    odds = tables["adjusted_odds"]
    market = tables["market_by_genre"]
    gems = tables["hidden_gems"]
    gems_50 = tables["hidden_gems_50_reviews"]
    coop_percent = coop.High.div(coop.sum(axis=1)).mul(100)
    wilson_overlap = len(set(gems.head(10).appid) & set(gems_50.head(10).appid))
    coop_or = odds.loc["has_coop"]
    market_plot = market.loc[market.games.ge(MIN_GENRE_GAMES)]
    market_leader = market_plot.iloc[0] if not market_plot.empty else None
    market_note = ""
    if market_leader is not None:
        market_note = (
            f"- {market_leader.content_genres} có tỷ lệ owners cao lớn nhất trong các thể loại "
            f"có ít nhất {MIN_GENRE_GAMES} game từ {MARKET_START_YEAR} đến {LAST_YEAR} "
            f"({market_leader.high_games}/{market_leader.games}, {market_leader.high_share:.1%}).\n"
        )
    studio = pd.read_csv(output / "studio_metrics.csv").iloc[0]
    summary = (
        f"# Kết quả phân tích Steam\n\n"
        f"- {len(games):,} game. Train {studio.train:,}, test {studio.test:,}.\n"
        f"- Welch ANOVA trên log giá niêm yết của game trả phí: F = {tests.iloc[0].statistic:.3f}, "
        f"p = {tests.iloc[0].p_value:.3g}. Bảng hậu kiểm nằm trong `price_posthoc.csv`.\n"
        f"- Tỷ lệ nhóm owners cao là {coop_percent.loc[1]:.2f}% ở game có Co-op và "
        f"{coop_percent.loc[0]:.2f}% ở game không có Co-op. Odds ratio đã điều chỉnh = "
        f"{coop_or.odds_ratio:.2f}, KTC 95% [{coop_or.ci_low:.2f}, {coop_or.ci_high:.2f}].\n"
        f"{market_note}"
        f"- Có {len(gems):,} ứng viên hidden gems ở ngưỡng 20 review, "
        f"{len(gems_50):,} ở ngưỡng 50. Hai danh sách đầu có {wilson_overlap}/10 AppID trùng nhau.\n"
        f"- Studio chọn {studio.model} theo CV 2020–2023. Sau khi học lại đến 2023, "
        f"F1-macro test = {studio.test_macro_f1:.3f}, recall cao = {studio.recall_high:.3f}.\n"
        "Các tỷ lệ và liên hệ mô tả mẫu đã thu thập. Nhãn mô hình dựa trên khoảng owners tại lần thu thập.\n"
    )
    (output / "summary.md").write_text(summary, encoding="utf-8")


def main():
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    run(args.data, args.output)


if __name__ == "__main__":
    main()
