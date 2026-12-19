"""Chạy phân tích và lưu bảng, hình cùng kết quả dự đoán."""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from .data import DEFAULT_DATA, DEFAULT_OUTPUT, TIERS, dataset_hash, load_games
from .insights import GenreMarketInsight, HiddenGemsInsight, PriceCoopInsight
from .reporting import save_analysis_tables, write_summary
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
    tables = {"year_by_tier": coverage}
    insights = [PriceCoopInsight(games), GenreMarketInsight(games), HiddenGemsInsight(games)]
    for insight in insights:
        tables.update(insight.run())
    return tables


def main():
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    run(args.data, args.output)


if __name__ == "__main__":
    main()
