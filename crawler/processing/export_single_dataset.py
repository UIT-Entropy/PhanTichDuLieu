"""One CSV, one game per row, containing inputs for all three project insights."""

import argparse
import json
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

from crawler.processing.dataset_quality import validate_dataset
from crawler.processing.prepare_insight_data import build_tables
from crawler.runtime.storage import ROOT, replace_with_retry, write_json
from crawler.collection.game_record import CORE_COLUMNS
from crawler.processing.product_scope import filter_game_scope


SUBMISSION_COLUMNS = [
    "appid",
    "name",
    "release_date",
    "developers",
    "publishers",
    "genres",
    "categories",
    "tags",
    "is_free",
    "supported_languages",
    "windows",
    "mac",
    "linux",
    "metacritic_score",
    "header_image",
    "price_usd",
    "original_price_usd",
    "discount_pct",
    "currency",
    "owners_range_raw",
    "owners_min",
    "owners_max",
    "positive_reviews",
    "negative_reviews",
    "peak_ccu_yesterday",
    "reviewer_playtime_mean_min",
    "reviewer_playtime_median_min",
    "reviewer_playtime_sample_size",
    "reviewer_playtime_at_review_mean_min",
    "reviewer_playtime_at_review_median_min",
    "reviewer_playtime_at_review_sample_size",
]

SUBMISSION_COLUMN_NAMES = {
    "supported_languages": "languages",
    "discount_pct": "discount_percent",
    "owners_range_raw": "owners",
    "positive_reviews": "positive",
    "negative_reviews": "negative",
    "peak_ccu_yesterday": "peak_players_yesterday",
    "reviewer_playtime_mean_min": "avg_reviewer_playtime_min",
    "reviewer_playtime_median_min": "median_reviewer_playtime_min",
    "reviewer_playtime_sample_size": "reviewer_count",
    "reviewer_playtime_at_review_mean_min": "avg_playtime_at_review_min",
    "reviewer_playtime_at_review_median_min": "median_playtime_at_review_min",
    "reviewer_playtime_at_review_sample_size": "playtime_at_review_count",
}


def single_frame(core, observed, mode="analysis"):
    if mode == "submission":
        return (
            core[[c for c in SUBMISSION_COLUMNS if c in core]]
            .rename(columns=SUBMISSION_COLUMN_NAMES)
            .sort_values("appid")
            .reset_index(drop=True)
        )
    if mode != "analysis":
        raise ValueError("Unknown CSV export mode")
    tables = build_tables(core, observed)
    result = core.copy()
    for name in ("games_analysis", "hidden_gems_input"):
        extra = tables[name]
        columns = [c for c in extra if c != "appid" and c not in result]
        result = result.merge(
            extra[["appid", *columns]], on="appid", how="left", validate="one_to_one"
        )
    market = tables["genre_opportunity_input"].set_index("analysis_genres")
    all_counts = market.observed_game_count.to_dict()
    core_counts = market.core_games.to_dict()
    result["genre_observed_game_counts"] = result.analysis_genres.map(
        lambda genres: {g: int(all_counts[g]) for g in genres}
    )
    result["genre_core_game_counts"] = result.analysis_genres.map(
        lambda genres: {g: int(core_counts[g]) for g in genres}
    )
    result["dataset_scope"] = "observed_games_not_full_steam_market"
    additional = [
        "analysis_genres",
        "has_coop",
        "has_multiplayer",
        "owners_midpoint_proxy",
        "game_age_years",
        "game_age_days_at_snapshot",
        "age_reference_date",
        "popularity_percentile_within_year",
        "review_percentile_within_year",
        "content_genre_year_popularity_percentile_median",
        "content_genre_year_review_percentile_median",
        "content_genre_year_benchmark_min_size",
        "wilson_gap_from_genre_year_median",
        "hidden_gem_comparison_ready",
        "log1p_price_usd",
        "log1p_total_reviews",
        "log1p_owners_midpoint_proxy",
        "log1p_owners_min",
        "log1p_owners_max",
        "success_factors_features_complete",
        "genre_observed_game_counts",
        "genre_core_game_counts",
        "store_fetched_at",
        "steamspy_fetched_at",
        "peak_ccu_yesterday_status",
        "snapshot_date",
        "finalized_at",
        "dataset_scope",
    ]
    additional += [
        c
        for c in result
        if c.startswith("reviewer_") or c.endswith("_raw") or c.endswith("_status")
    ]
    columns = list(dict.fromkeys([*CORE_COLUMNS, *additional]))
    return result[[c for c in columns if c in result]].sort_values("appid").reset_index(drop=True)


def write_single_csv(core, observed, output, mode="analysis"):
    core, _ = filter_game_scope(core)
    observed, _ = filter_game_scope(observed)
    result = single_frame(core, observed, mode)
    assert result.appid.is_unique and len(result) == len(core)
    csv = result.copy()
    for col in csv:
        csv[col] = csv[col].map(
            lambda v: (
                json.dumps(
                    v.tolist() if isinstance(v, np.ndarray) else v,
                    ensure_ascii=False,
                    separators=(",", ":"),
                    allow_nan=False,
                )
                if isinstance(v, (list, dict, np.ndarray))
                else v
            )
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_name(f".{output.name}.{uuid.uuid4().hex}.tmp")
    try:
        csv.to_csv(temp, index=False, encoding="utf-8-sig")
        replace_with_retry(temp, output)
    finally:
        try:
            temp.unlink(missing_ok=True)
        except PermissionError:
            pass
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=ROOT / "data/interim/final/steam_2016_2025")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument(
        "--mode",
        choices=["submission", "analysis"],
        default="submission",
        help="Submission keeps source data and reviewer aggregates; analysis also exports engineered features",
    )
    args = parser.parse_args()
    if args.output is None:
        filename = "Data.csv" if args.mode == "submission" else "analysis_features.csv"
        args.output = ROOT / "data" / "processed" / filename
    core = pd.read_parquet(args.source_dir / "SteamGames_final_core.parquet")
    observed = pd.read_parquet(args.source_dir / "SteamGames_final_all.parquet")
    core, _ = filter_game_scope(core)
    observed, _ = filter_game_scope(observed)
    validate_dataset(core, core=True, minimum_core_rows=5000)
    result = write_single_csv(core, observed, args.output.resolve(), args.mode)
    write_json(
        args.source_dir / "single_csv_export.json",
        {
            "path": str(args.output.resolve()),
            "scope": "one_csv_for_three_insights",
            "mode": args.mode,
        },
    )
    print(f"{args.output.resolve()}: {len(result)} games, {len(result.columns)} columns")


if __name__ == "__main__":
    main()
