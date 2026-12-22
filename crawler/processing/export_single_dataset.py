"""Xuất 31 cột theo cấu trúc bản nộp, mỗi dòng là một game."""

import argparse
import json
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

from crawler.processing.dataset_quality import validate_dataset
from crawler.runtime.storage import ROOT, replace_with_retry, write_json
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


def single_frame(core):
    # Các cột reviewer có thể chưa có khi mới chốt dữ liệu Store và SteamSpy.
    required = [c for c in SUBMISSION_COLUMNS if not c.startswith("reviewer_")]
    missing = [c for c in required if c not in core]
    if missing:
        raise ValueError(f"Thiếu cột nguồn: {', '.join(missing)}")
    result = core.reindex(columns=SUBMISSION_COLUMNS).rename(columns=SUBMISSION_COLUMN_NAMES)
    return result.sort_values("appid").reset_index(drop=True)


def write_single_csv(core, output):
    if output.resolve() == (ROOT / "data/processed/Data.csv").resolve():
        raise ValueError("Data.csv là bản nộp. Chọn --output khác cho lần thu thập mới.")
    core, _ = filter_game_scope(core)
    validate_dataset(core, core=True)
    result = single_frame(core)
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
    parser.add_argument("--mode", choices=["submission"], default="submission")
    args = parser.parse_args()
    if args.output is None:
        args.output = args.source_dir / "Data.csv"
    core = pd.read_parquet(args.source_dir / "SteamGames_final_core.parquet")
    result = write_single_csv(core, args.output)
    write_json(
        args.source_dir / "single_csv_export.json",
        {
            "path": str(args.output.resolve()),
            "scope": "observed_core",
            "mode": args.mode,
        },
    )
    print(f"{args.output.resolve()}: {len(result)} games, {len(result.columns)} columns")


if __name__ == "__main__":
    main()
