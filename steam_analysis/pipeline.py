"""Chạy phân tích và lưu bảng, hình cùng kết quả dự đoán."""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from .config import DEFAULT_DATA, DEFAULT_OUTPUT, TIERS
from .data import run_signature, load_games
from .insights import GenreAnalysis, PriceAnalysis, ReleaseAnalysis
from .modeling.diagnostics import save_diagnostics
from .modeling.comparison import compare_test
from .audit.input_profile import profile_input, required_field_audit
from .audit.quality import eligibility_summary, quality_report, sample_flow
from .audit.sampling import compare_samples
from .reporting import save_analysis_tables, save_workbook_data, write_summary
from .modeling.temporal_cv import run_cv
from .modeling.studio_export import refit_studio
from .plots import plot_context, plot_eda, plot_insights, plot_models


def run(data_path=DEFAULT_DATA, output=DEFAULT_OUTPUT):
    output.mkdir(parents=True, exist_ok=True)
    run_info = output / "run_info.json"
    run_info.unlink(missing_ok=True)
    signature = run_signature(data_path)
    # Lưu EDA đầu vào ngay cả khi kiểm tra kiểu dữ liệu phía sau thất bại.
    initial = {}
    if data_path.resolve() == DEFAULT_DATA.resolve():
        initial["required_fields"] = required_field_audit()
    raw = pd.read_csv(data_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    initial["input_summary"], initial["input_fields"] = profile_input(raw)
    save_analysis_tables(initial, output)
    games = load_games(data_path)
    figures = output / "figures"
    figures.mkdir(exist_ok=True)

    print(f"EDA: {len(games):,} games", flush=True)
    plot_eda(games, figures)
    tables = analyze_games(games)
    if data_path.resolve() == DEFAULT_DATA.resolve():
        tables["sampling"] = compare_samples(games)
        tables["eligibility"] = eligibility_summary(games)
    tables["quality"] = quality_report(games, raw)
    tables["sample_flow"] = sample_flow(games)
    plot_context(tables, figures)
    plot_insights(games, tables, figures)
    save_analysis_tables(tables, output)

    print("Comparing classifiers", flush=True)
    val_logits, val_labels = run_cv(games, output)
    predictions, history = refit_studio(games, output, val_logits, val_labels)
    compare_test(games, predictions, output)
    save_diagnostics(games, predictions, output)
    plot_models(predictions, history, figures)
    write_summary(games, tables, output)
    if data_path.resolve() == DEFAULT_DATA.resolve():
        save_workbook_data(output)
    run_info.write_text(json.dumps(signature, indent=2), encoding="utf-8")
    print(f"Results: {output.resolve()}", flush=True)
    return games


def analyze_games(games):
    coverage = pd.crosstab(games.release_year, games.tier).reindex(columns=TIERS, fill_value=0)

    print("Release timing, localization and controls", flush=True)
    tables = {"year_by_tier": coverage}
    insights = [PriceAnalysis(games), GenreAnalysis(games), ReleaseAnalysis(games)]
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
