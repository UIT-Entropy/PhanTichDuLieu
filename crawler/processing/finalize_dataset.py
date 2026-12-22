"""Build frozen analysis datasets exclusively from local cache; no HTTP calls."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from crawler.runtime.storage import ROOT, export_table, read_json, update_status, utcnow, write_json
from crawler.collection.game_record import normalize, release_date, sanitize_engagement
from crawler.collection.reviewer_playtime import aggregate, merge_summaries
from crawler.processing.dataset_quality import engineer_features, validate_dataset, tier_methodology
from crawler.processing.product_scope import filter_game_scope


def recover_review_summaries(run):
    work = run / "reviewer_playtime"
    summaries = read_json(work / "summaries.json") if (work / "summaries.json").exists() else {}
    groups = defaultdict(list)
    for path in (work / "cache" / "reviews").glob("*.json"):
        groups[path.stem.split("_")[0]].append(path)
    recovered = 0
    for appid, paths in groups.items():
        old = summaries.get(appid)
        if old and (
            old.get("reviewer_history_exhausted")
            or old.get("reviewer_reviews_collected", 0) >= old.get("reviewer_review_cap", 200)
        ):
            continue
        pages = []
        for path in paths:
            result = read_json(path)
            params = json.loads(result["params"]["input_json"])
            if (
                params.get("filter") == 1
                and params.get("purchase_type") == 1
                and params.get("languages") == ["all"]
            ):
                pages.append((params, result))
        cursor, seen, reviews, timestamps, exhausted = "*", set(), [], [], False
        cap = old.get("reviewer_review_cap", 200) if old else 200
        while len(reviews) < cap:
            matches = [p for p in pages if p[0].get("cursor", "*") == cursor and cursor not in seen]
            if not matches:
                break
            params, result = max(matches, key=lambda p: p[1]["fetched_at"])
            seen.add(cursor)
            data = result["data"].get("response", result["data"])
            batch = data.get("reviews", [])
            reviews.extend(batch)
            timestamps.append(result["fetched_at"])
            if not batch or (
                isinstance(data.get("total_matching"), (int, float))
                and len(reviews) >= data["total_matching"]
            ):
                exhausted = True
                break
            cursor = data.get("cursor")
            if not cursor:
                break
        if not timestamps:
            continue
        row = aggregate(appid, reviews[:cap], max(timestamps), cap, exhausted)
        row["reviewer_pages_fetched"] = len(timestamps)
        row["reviewer_observed_from"] = min(timestamps)
        row["reviewer_collection_complete"] = exhausted or len(reviews) >= cap
        if not old or row["reviewer_reviews_collected"] > old["reviewer_reviews_collected"]:
            summaries[appid] = row
            recovered += 1
    for row in summaries.values():
        row.setdefault(
            "reviewer_collection_complete",
            row.get("reviewer_history_exhausted", False)
            or row.get("reviewer_reviews_collected", 0) >= row.get("reviewer_review_cap", 200),
        )
    return summaries, recovered


def core_reasons(row):
    reasons = []
    for col in (
        "name",
        "release_date",
        "is_free",
        "price_usd",
        "currency",
        "owners_min",
        "owners_max",
        "positive_reviews",
        "negative_reviews",
    ):
        value = row.get(col)
        if (
            value is None
            or (isinstance(value, str) and not value.strip())
            or (isinstance(value, float) and not np.isfinite(value))
        ):
            reasons.append("missing_" + col)
    if not row.get("genres"):
        reasons.append("missing_genres")
    if row.get("currency") not in (None, "USD"):
        reasons.append("non_usd_price")
    if (
        row.get("owners_min") is not None
        and row.get("owners_max") is not None
        and row["owners_min"] > row["owners_max"]
    ):
        reasons.append("invalid_owners_interval")
    return reasons


def restore_store_rows(run, config, catalog):
    # The partial checkpoint is the latest cumulative frame after interrupted crawl.
    source = run / "frame.partial.json"
    if not source.exists():
        source = run / "frame.json"
    records = read_json(source)
    rows = {int(r["appid"]): sanitize_engagement(r) for r in records}
    audit_path = run / "eligibility_audit.partial.json"
    audit = read_json(audit_path) if audit_path.exists() else []
    processed = {int(r["appid"]) for r in audit if r["status"] != "fetch_failed"}
    recovered_store = 0
    store_paths = list((run / "cache" / "store").glob("*.json"))
    for path in store_paths:
        appid = int(path.stem)
        if appid in processed or str(appid) not in catalog:
            continue
        cached = read_json(path)
        entry = cached["data"].get(str(appid), {})
        data = entry.get("data", {})
        date = release_date(data)
        if (
            entry.get("success") is not True
            or data.get("type") != "game"
            or not date
            or not config["start_year"] <= date.year <= config["end_year"]
        ):
            continue
        spy = catalog[str(appid)]
        rows[appid] = normalize(
            appid, data, spy, cached["fetched_at"], spy["_fetched_at"], config["snapshot_date"]
        )
        recovered_store += 1
    counts = {
        "catalog_candidates": len(catalog),
        "cached_store_responses": len(store_paths),
        "checkpoint_rows": len(records),
        "recovered_store_rows": recovered_store,
    }
    return rows, source, counts


def price_tier(row, config):
    if row.get("is_free") is True:
        return "Free"
    price = row.get("price_usd")
    if price is None:
        return "Unknown"
    if price <= config["budget_usd"]:
        return "Budget"
    if price <= config["mid_usd"]:
        return "Mid"
    return "Premium"


def merge_cached_details(run, rows, config, patches_path):
    rejected = []
    detail_count = 0
    patches = read_json(patches_path) if patches_path.exists() else {}
    for appid, row in list(rows.items()):
        candidates = [
            p
            for p in [
                run / "cache" / "spy" / f"{appid}.json",
                run / "backfill" / "cache" / "spy" / f"{appid}.json",
            ]
            if p.exists()
        ]
        if candidates:
            path = max(candidates, key=lambda p: p.stat().st_mtime)
            detail = read_json(path)
            cached = read_json(run / "cache" / "store" / f"{appid}.json")
            if int(detail["data"].get("appid", -1)) == appid:
                row = normalize(
                    appid,
                    cached["data"][str(appid)]["data"],
                    detail["data"],
                    cached["fetched_at"],
                    detail["fetched_at"],
                    config["snapshot_date"],
                )
                rows[appid] = row
                detail_count += 1
                row["steamspy_detail_status"] = "cached_appdetails"
        patch = patches.get(str(appid))
        if patch:
            row.update(patch["fields"])
            row["store_backfill_at"] = patch["fetched_at"]
            row["store_backfill_fields"] = list(patch["fields"])
        row.setdefault("steamspy_detail_status", "catalog_only")
        date = pd.to_datetime(row.get("release_date"), errors="coerce")
        if (
            row.get("product_type") != "game"
            or pd.isna(date)
            or not config["start_year"] <= date.year <= config["end_year"]
        ):
            rejected.append({"appid": appid, "reason": "invalid_type_or_release_date"})
            del rows[appid]
            continue
        row["release_year"] = int(date.year)
        row["price_tier"] = price_tier(row, config)
        if not row.get("categories"):
            row["has_coop"] = row["has_multiplayer"] = None
        row["core_exclusion_reasons"] = core_reasons(row)
        row["research_core_complete"] = not row["core_exclusion_reasons"]
    return {
        "cached_steamspy_details_used": detail_count,
        "store_backfilled_games": len(patches),
        "rejected_invalid_rows": rejected,
    }


def filter_products(rows, run, output):
    frame, non_games = filter_game_scope(pd.DataFrame(list(rows.values())))
    scope_evidence = []
    for item in non_games.to_dict("records"):
        appid = item["appid"]
        cached = read_json(run / "cache" / "store" / f"{appid}.json")
        data = cached["data"][str(appid)]["data"]
        scope_evidence.append(
            {
                "appid": int(appid),
                "name": item["name"],
                "genres": item["genres"],
                "reason": item["scope_exclusion_reason"],
                "cached_store_type": data.get("type"),
                "cached_short_description": data.get("short_description"),
            }
        )
    write_json(
        output / "reports" / "product_scope_exclusions.json",
        {
            "reviewed_at": utcnow(),
            "excluded_observed_products": len(non_games),
            "excluded_previously_core_products": int(non_games.research_core_complete.sum()),
            "rule": "Exclude software/media-only genre products without a gameplay genre, plus explicitly reviewed utilities. Education-only and mixed-purpose experiences remain unless reviewed as software.",
            "items": scope_evidence,
        },
    )
    return frame, len(non_games)


def prepare_frame(frame, run, output):
    frame = engineer_features(frame)
    frame["selection_probability"] = 1.0
    frame["sampling_weight"] = 1.0
    frame["sampling_frame_complete"] = False
    frame["collection_mode"] = "all_observed_eligible_games"
    frame["popularity_percentile_within_year"] = frame.groupby(
        "release_year"
    ).owners_midpoint_proxy.rank(pct=True, method="average")
    summaries, recovered_reviews = recover_review_summaries(run)
    write_json(output / "reports" / "reviewer_summaries_frozen.json", summaries)
    if summaries:
        frame = merge_summaries(frame, summaries)
    else:
        frame["reviewer_playtime_status"] = "not_collected"
        frame["reviewer_playtime_sample_size"] = None
    frame["reviewer_playtime_analysis_ready"] = (
        pd.to_numeric(frame.reviewer_playtime_sample_size, errors="coerce").fillna(0).ge(20)
    )
    frame["finalized_at"] = utcnow()
    frame = frame.sort_values("appid").reset_index(drop=True)
    return frame, len(summaries), recovered_reviews


def validate_and_export(frame, config, minimum_core_games, output):
    all_checks = validate_dataset(frame)
    core = frame[frame.research_core_complete].copy()
    core_checks = validate_dataset(core, core=True, minimum_core_rows=minimum_core_games)
    assert frame.appid.is_unique
    assert frame.release_year.between(config["start_year"], config["end_year"]).all()
    assert frame.product_type.eq("game").all()
    assert frame.loc[frame.total_reviews.eq(0), "positive_rate"].isna().all()
    all_data = export_table(frame.to_dict("records"), output / "SteamGames_final_all")
    export_table(core.to_dict("records"), output / "SteamGames_final_core")
    return core, all_checks, core_checks, all_data


def export_coverage(frame, output):
    missing = [
        {
            "column": col,
            "missing": int(frame[col].isna().sum()),
            "empty_lists": int(frame[col].map(lambda v: isinstance(v, list) and not v).sum()),
        }
        for col in frame
    ]
    export_table(missing, output / "reports" / "missing_values")
    yearly = (
        frame.groupby("release_year")
        .agg(
            games=("appid", "size"),
            core_complete=("research_core_complete", "sum"),
            free_games=("is_free", lambda s: s.eq(True).sum()),
            paid_games=("is_free", lambda s: s.eq(False).sum()),
            reviewer_playtime_ready=("reviewer_playtime_analysis_ready", "sum"),
        )
        .reset_index()
    )
    export_table(yearly.to_dict("records"), output / "reports" / "coverage_by_year")
    tiers = frame.groupby(["release_year", "popularity_tier"]).size().reset_index(name="game_count")
    export_table(tiers.to_dict("records"), output / "reports" / "coverage_by_popularity")


def export_genres(frame, output):
    genre = (
        frame.explode("genres")
        .dropna(subset=["genres"])
        .groupby("genres")
        .agg(
            observed_games=("appid", "nunique"),
            median_price_usd=("price_usd", "median"),
            median_owners_proxy=("owners_midpoint_proxy", "median"),
            median_total_reviews=("total_reviews", "median"),
            median_wilson_score=("wilson_score", "median"),
        )
        .reset_index()
    )
    export_table(genre.to_dict("records"), output / "reports" / "genre_benchmarks")
    genre_year = (
        frame.explode("genres")
        .dropna(subset=["genres"])
        .drop_duplicates(["appid", "genres"])
        .groupby(["release_year", "genres"])
        .agg(
            observed_games=("appid", "nunique"),
            median_owners_proxy=("owners_midpoint_proxy", "median"),
            median_total_reviews=("total_reviews", "median"),
            median_wilson_score=("wilson_score", "median"),
        )
        .reset_index()
    )
    export_table(genre_year.to_dict("records"), output / "reports" / "genre_year_benchmarks")


def export_review_coverage(frame, output):
    for group in ["release_year", "popularity_tier", "is_free"]:
        temp = frame.assign(
            _has_playtime=pd.to_numeric(frame.reviewer_playtime_sample_size, errors="coerce")
            .fillna(0)
            .gt(0)
        )
        coverage = (
            temp.groupby(group, dropna=False)
            .agg(
                all_games=("appid", "size"),
                with_playtime=("_has_playtime", "sum"),
                with_20_samples=("reviewer_playtime_analysis_ready", "sum"),
            )
            .reset_index()
        )
        coverage["coverage_20_pct"] = 100 * coverage.with_20_samples / coverage.all_games
        export_table(
            coverage.to_dict("records"), output / "reports" / ("playtime_coverage_" + group)
        )


def write_acceptance(core, output, all_checks, core_checks, thresholds, config):
    cohort_counts = pd.crosstab(core.release_year, core.popularity_tier).reindex(
        columns=["low", "medium", "high"], fill_value=0
    )
    write_json(
        output / "reports" / "requirements_acceptance.json",
        {
            "validated_at": utcnow(),
            "core_requirements_passed": True,
            "all_checks": all_checks,
            "core_checks": core_checks,
            "core_year_popularity_counts": {
                str(int(y)): {k: int(v) for k, v in row.items()}
                for y, row in cohort_counts.to_dict(orient="index").items()
            },
            "all_years_have_three_tiers": bool(cohort_counts.gt(0).all().all()),
            "representative_steam_sample": False,
            "scope": "All observed eligible games retained, as requested; not a probability sample of all Steam.",
            "optional_missingness_allowed": [
                "SteamSpy playtime",
                "metacritic",
                "tags",
                "categories",
                "reviewer playtime",
            ],
            "popularity_method": thresholds,
            "price_bands": {
                "budget_max_usd": config["budget_usd"],
                "mid_max_usd": config["mid_usd"],
                "observed_quantiles": {
                    str(q): float(v)
                    for q, v in core.price_usd.quantile([0.25, 0.5, 0.75, 0.9, 0.95]).items()
                },
                "rationale": "Descriptive 10/30 USD bands reviewed against observed price quantiles; not tuned against success outcomes.",
            },
            "benchmark_note": "Genre and genre/year percentile medians aggregate a game's multi-label genre ranks; ties share ranks. Small cohorts are flagged; n>=30 is descriptive, not a power guarantee.",
        },
    )
    return cohort_counts


def write_acceptance_notes(core, frame, cohort_counts, output):
    lines = [
        "# Kiểm tra yêu cầu dữ liệu sau cập nhật",
        "",
        f"Kiểm tra lúc {utcnow()}. Core: {len(core):,} game; tổng: {len(frame):,} game.",
        "",
        "Tất cả kiểm tra dữ liệu cốt lõi đã qua: schema, AppID, type, năm, owners range, giá USD, tổng review, positive rate, Wilson và tuổi game.",
        "Tuổi game tính đến UTC date của crawled_at; game_age_days_at_snapshot giữ mốc snapshot cũ.",
        "Popularity dùng ngưỡng owners cố định đã xem xét trên phân phối quan sát; không ép quota hoặc chia game cùng khoảng owners thành các nhóm khác nhau.",
        "Đã có percentile theo năm, genre và genre/năm; kết quả nhiều genre được tổng hợp bằng median và có cờ cohort nhỏ.",
        "",
        "| Năm | Low | Medium | High |",
        "|---|---:|---:|---:|",
    ]
    lines += [
        f"| {int(year)} | {int(row['low'])} | {int(row['medium'])} | {int(row['high'])} |"
        for year, row in cohort_counts.iterrows()
    ]
    lines += [
        "",
        "Giới hạn vẫn còn: đây là toàn bộ tập game quan sát đã thu được, không phải mẫu đại diện hoặc lấy mẫu xác suất của toàn Steam.",
        "Một số game thiếu core được giữ trong all và loại khỏi core có lý do. Playtime SteamSpy thiếu vẫn được giữ null/raw; reviewer playtime mô tả người viết review gần đây.",
        "Không bắt buộc cân bằng 600 game/năm vì người dùng đã yêu cầu giữ toàn bộ game. Các nhóm thực tế không nhất thiết bằng nhau.",
        "Số lượng game theo genre chỉ mô tả cạnh tranh trong tập quan sát. Không suy luận nhân quả hoặc doanh thu từ những thống kê này.",
        "Xem requirements_acceptance.json và playtime_coverage_*.csv để kiểm tra; n>=20 reviewer và n>=30 cohort là cờ mô tả, không phải đảm bảo lực kiểm định.",
    ]
    (output / "reports" / "requirements_acceptance.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    old_audit = output / "reports" / "requirements_audit.md"
    if old_audit.exists() and not old_audit.read_text(encoding="utf-8").startswith("> Historical"):
        old_audit.write_text(
            "> Historical audit before the quality fixes. See requirements_acceptance.md/json for the current validation results.\n\n"
            + old_audit.read_text(encoding="utf-8"),
            encoding="utf-8",
        )


def write_quality_summary(frame, core, counts, output):
    exclusions = Counter(reason for reasons in frame.core_exclusion_reasons for reason in reasons)
    summary = {
        "finalized_at": utcnow(),
        "mode": "offline_cache_only",
        **counts,
        "final_all_games": len(frame),
        "final_core_games": len(core),
        "core_incomplete_games": len(frame) - len(core),
        "core_exclusion_counts": dict(exclusions),
        "duplicate_appids": int(frame.appid.duplicated().sum()),
        "catalog_only_games": int(frame.steamspy_detail_status.eq("catalog_only").sum()),
        "games_with_reviewer_playtime": int(
            pd.to_numeric(frame.reviewer_playtime_sample_size, errors="coerce")
            .fillna(0)
            .gt(0)
            .sum()
        ),
        "games_with_20_reviewer_samples": int(frame.reviewer_playtime_analysis_ready.sum()),
        "free_games": int(frame.is_free.eq(True).sum()),
        "paid_games": int(frame.is_free.eq(False).sum()),
        "zero_review_games": int(frame.total_reviews.eq(0).sum()),
        "positive_ccu_games": int(frame.peak_ccu_yesterday.gt(0).sum()),
        "columns": len(frame.columns),
        "unresolved_review_appids": frame.loc[
            frame.reviewer_playtime_status.eq("not_collected"), "appid"
        ]
        .astype(int)
        .tolist(),
        "caveats": [
            "Observed accessible games from an incomplete SteamSpy candidate catalog; not representative of all Steam releases.",
            "Weights equal one within the observed frame only; genre counts describe observed competition, not the full market.",
            "Owners are estimated intervals, not sales; midpoint is a proxy.",
            "SteamSpy zero playtime is unverified and left null in analysis columns; raw zeros are retained.",
            "Reviewer playtime describes up to 200 recent reviewers, not all players; n<20 is a descriptive small-sample flag.",
            "Price and engagement are collected at source-specific timestamps over several days; finalized_at is not snapshot_date.",
        ],
    }
    write_json(output / "reports" / "quality_summary.json", summary)
    return summary


def write_metadata(all_data, output, source, run, patches_path):
    dictionary = [
        {"column": c, "dtype": str(all_data[c].dtype), "non_null": int(all_data[c].notna().sum())}
        for c in all_data
    ]
    write_json(
        output / "data_dictionary.json",
        {
            "columns": dictionary,
            "lists_in_csv": "JSON arrays; use json.loads",
            "units": "Prices USD; playtime minutes; age days",
        },
    )
    inputs = [source, run / "catalog.json", run / "run_config.json"]
    inputs += [
        p for p in [patches_path, run / "reviewer_playtime" / "summaries.json"] if p.exists()
    ]
    write_json(
        output / "manifest.json",
        {
            "created_at": utcnow(),
            "schema_version": 2,
            "source_run": str(run),
            "inputs": [
                {"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                for p in inputs
            ],
            "files": [
                "SteamGames_final_all.csv",
                "SteamGames_final_all.parquet",
                "SteamGames_final_core.csv",
                "SteamGames_final_core.parquet",
            ],
            "network_requests": 0,
        },
    )


def write_readme(output, summary, frame, core):
    (output / "README.md").write_text(
        f"# Steam analysis dataset\n\nFinalized from local cache at {summary['finalized_at']}.\n\n"
        f"- All eligible observed games: **{len(frame):,}** (`SteamGames_final_all`).\n"
        f"- Complete research core: **{len(core):,}** (`SteamGames_final_core`).\n"
        f"- Reviewer playtime available: **{summary['games_with_reviewer_playtime']:,}** games; n>=20: **{summary['games_with_20_reviewer_samples']:,}**.\n\n"
        "Use core for analyses requiring price, owners, review counts and genre together. Use all for coverage audits and analyses that can handle missing fields. "
        "No game is removed for low or zero review counts. Optional playtime/tags/metacritic are not core requirements. "
        "Filter reviewer_playtime_analysis_ready for the n>=20 reviewer cohort; this threshold does not guarantee statistical power.\n\n"
        "Source-specific timestamp columns preserve when values were observed. CSV lists are JSON arrays; Parquet keeps native lists. "
        "Missing is not zero. has_coop/has_multiplayer are unknown when categories are absent.\n\n"
        "game_age_days uses the UTC date in crawled_at; game_age_days_at_snapshot preserves the fixed snapshot-date age. "
        "Popularity bands use owner intervals: low max<=20k, high min>=100k, medium the other valid intervals; ties are never split. "
        "Genre and genre/year percentile features are medians across a game's genre memberships; inspect small-cohort flags. "
        "See reports/requirements_acceptance.json for the validation gate and explicit sampling limitations.\n\n"
        "See reports/quality_summary.json for limitations, reports/missing_values.csv for missingness, "
        "reports/coverage_by_year.csv and coverage_by_popularity.csv for balance, and genre_benchmarks.csv for observed genre summaries. "
        "This dataset does not estimate the entire Steam market or establish causal success factors.\n",
        encoding="utf-8",
    )


def finalize(run, output, mark_stopped=True, minimum_core_games=5000):
    output.mkdir(parents=True, exist_ok=True)
    config = read_json(run / "run_config.json")
    catalog = read_json(run / "catalog.json")
    patches_path = run / "backfill" / "store_patches.json"

    rows, source, counts = restore_store_rows(run, config, catalog)
    counts.update(merge_cached_details(run, rows, config, patches_path))
    frame, counts["excluded_non_game_products"] = filter_products(rows, run, output)
    frame, review_count, recovered = prepare_frame(frame, run, output)
    counts["reviewer_summaries_available"] = review_count
    counts["recovered_review_summaries"] = recovered

    core, all_checks, core_checks, all_data = validate_and_export(
        frame, config, minimum_core_games, output
    )
    export_coverage(frame, output)
    export_genres(frame, output)
    export_review_coverage(frame, output)
    thresholds = tier_methodology()
    cohort_counts = write_acceptance(core, output, all_checks, core_checks, thresholds, config)
    write_acceptance_notes(core, frame, cohort_counts, output)
    summary = write_quality_summary(frame, core, counts, output)
    write_json(output / "reports" / "popularity_thresholds.json", thresholds)
    write_metadata(all_data, output, source, run, patches_path)
    write_readme(output, summary, frame, core)

    if mark_stopped:
        update_status(
            run,
            state="stopped",
            stage="finalized",
            activity="finalized_from_cache",
            error=None,
            retry_in_seconds=0,
            final_dataset=str(output),
            eligible=len(frame),
        )
        update_status(
            run / "reviewer_playtime",
            state="stopped",
            activity="cache_preserved_for_finalization",
            error=None,
            retry_in_seconds=0,
            frozen_summaries=review_count,
        )
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=ROOT / "data/raw/runs/steam_2016_2025")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/interim/final/steam_2016_2025")
    args = parser.parse_args()
    print(
        json.dumps(
            finalize(args.run_dir.resolve(), args.output_dir.resolve()),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
