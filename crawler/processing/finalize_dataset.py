"""Build frozen analysis datasets exclusively from local cache; no HTTP calls."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

from crawler.runtime.storage import DEFAULT_FINAL, DEFAULT_RUN, export_table, read_json, update_status, utcnow, write_json
from crawler.collection.game_record import normalize, parse_candidate, sanitize_engagement, reviews_complete
from crawler.collection.reviewer_playtime import aggregate, merge_summaries
from crawler.processing.dataset_quality import (
    core_reasons, engineer_features, price_tier, tier_methodology,
)
from crawler.processing.product_scope import filter_game_scope
from crawler.processing.snapshot import save_snapshot, refresh_single_csv


def recover_review_summaries(run):
    work = run / "reviewer_playtime"
    summaries = read_json(work / "summaries.json") if (work / "summaries.json").exists() else {}
    groups = defaultdict(list)
    for path in (work / "cache" / "reviews").glob("*.json"):
        groups[path.stem.split("_")[0]].append(path)
    recovered = 0
    for appid, paths in groups.items():
        old = summaries.get(appid)
        if old and reviews_complete(old):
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
        row["reviewer_collection_complete"] = reviews_complete(row)
    return summaries, recovered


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
        if appid in rows or appid in processed or str(appid) not in catalog:
            continue
        cached = read_json(path)
        row, reason = parse_candidate(appid, cached, catalog[str(appid)], config)
        if reason == "eligible":
            rows[appid] = row
            recovered_store += 1
    counts = {
        "catalog_candidates": len(catalog),
        "cached_store_responses": len(store_paths),
        "checkpoint_rows": len(records),
        "recovered_store_rows": recovered_store,
    }
    return rows, source, counts


def merge_cached_details(run, rows, config, patches_path):
    rejected = []
    detail_count = 0
    patches = read_json(patches_path) if patches_path.exists() else {}
    for appid, row in list(rows.items()):
        paths = [run / "cache/spy" / f"{appid}.json", run / "backfill/cache/spy" / f"{appid}.json"]
        candidates = [path for path in paths if path.exists()]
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


def prepare_frame(frame, summaries):
    frame = engineer_features(frame)
    frame["selection_probability"] = 1.0
    frame["sampling_weight"] = 1.0
    frame["sampling_frame_complete"] = False
    frame["collection_mode"] = "all_observed_eligible_games"
    if summaries:
        frame = merge_summaries(frame, summaries)
    else:
        frame["reviewer_playtime_status"] = "not_collected"
        frame["reviewer_playtime_sample_size"] = None
    return frame.sort_values("appid").reset_index(drop=True)


def export_genres(frame, output):
    games = frame.explode("genres").dropna(subset=["genres"]).drop_duplicates(["appid", "genres"])
    metrics = {
        "observed_games": ("appid", "nunique"),
        "median_owners_proxy": ("owners_midpoint_proxy", "median"),
        "median_total_reviews": ("total_reviews", "median"),
        "median_wilson_score": ("wilson_score", "median"),
    }
    yearly = games.groupby(["release_year", "genres"]).agg(**metrics).reset_index()
    overall = games.groupby("genres").agg(median_price_usd=("price_usd", "median"), **metrics).reset_index()
    export_table(overall, output / "reports/genre_benchmarks")
    export_table(yearly, output / "reports/genre_year_benchmarks")


def write_acceptance(core, output, checks, config):
    counts = pd.crosstab(core.release_year, core.popularity_tier).reindex(
        columns=["low", "medium", "high"], fill_value=0
    )
    reports = output / "reports"
    thresholds = tier_methodology()
    write_json(reports / "popularity_thresholds.json", thresholds)
    write_json(reports / "requirements_acceptance.json", {
        **checks, "core_requirements_passed": True,
        "core_year_popularity_counts": counts.to_dict(orient="index"),
        "all_years_have_three_tiers": bool(counts.gt(0).all().all()),
        "representative_steam_sample": False,
        "optional_missingness_allowed": ["SteamSpy playtime", "metacritic", "tags", "categories", "reviewer playtime"],
        "popularity_method": thresholds,
        "price_bands": {
            "budget_max_usd": config["budget_usd"], "mid_max_usd": config["mid_usd"],
            "observed_quantiles": core.price_usd.quantile([0.25, 0.5, 0.75, 0.9, 0.95]).to_dict(),
        },
    })
    lines = ["# Game đủ dữ liệu theo năm", "", "| Năm | Low | Medium | High |", "|---|---:|---:|---:|"]
    for year, low, medium, high in counts.itertuples():
        lines.append(f"| {year} | {low} | {medium} | {high} |")
    lines.append("\nCác game quan sát được không đại diện cho toàn bộ Steam.")
    (reports / "requirements_acceptance.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def quality_summary(frame, counts):
    exclusions = Counter(reason for reasons in frame.core_exclusion_reasons for reason in reasons)
    return {
        "mode": "offline_cache_only",
        **counts,
        "core_exclusion_counts": dict(exclusions),
        "duplicate_appids": int(frame.appid.duplicated().sum()),
        "catalog_only_games": int(frame.steamspy_detail_status.eq("catalog_only").sum()),
        "free_games": int(frame.is_free.eq(True).sum()),
        "paid_games": int(frame.is_free.eq(False).sum()),
        "zero_review_games": int(frame.total_reviews.eq(0).sum()),
        "positive_ccu_games": int(frame.peak_ccu_yesterday.gt(0).sum()),
        "caveats": [
            "Mẫu quan sát không đại diện cho toàn bộ Steam. Owners là khoảng ước lượng.",
            "Thời gian chơi của người viết review không đại diện cho mọi người chơi.",
            "Giá và thông tin Store phản ánh thời điểm thu thập.",
        ],
    }


def write_metadata(output, source, run, patches_path):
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


def finalize(run, output, mark_stopped=True, minimum_core_games=5000):
    output.mkdir(parents=True, exist_ok=True)
    config = read_json(run / "run_config.json")
    catalog = read_json(run / "catalog.json")
    patches_path = run / "backfill" / "store_patches.json"

    rows, source, counts = restore_store_rows(run, config, catalog)
    counts.update(merge_cached_details(run, rows, config, patches_path))
    frame, counts["excluded_non_game_products"] = filter_products(rows, run, output)
    summaries, recovered = recover_review_summaries(run)
    counts["recovered_review_summaries"] = recovered
    frame = prepare_frame(frame, summaries)
    summary = quality_summary(frame, counts)
    core, checks = save_snapshot(frame, output, summaries, minimum_core_games, summary)
    export_genres(frame, output)
    write_acceptance(core, output, checks, config)
    write_metadata(output, source, run, patches_path)
    refresh_single_csv(output, core)

    if mark_stopped:
        update_status(run, state="stopped", stage="finalized", activity="finalized_from_cache",
                      error=None, retry_in_seconds=0, final_dataset=str(output), eligible=len(frame))
        update_status(run / "reviewer_playtime", state="stopped", activity="cache_preserved_for_finalization",
                      error=None, retry_in_seconds=0, frozen_summaries=len(summaries))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_FINAL)
    args = parser.parse_args()
    report = finalize(args.run_dir.resolve(), args.output_dir.resolve())
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
