import time

import pandas as pd

from crawler.collection.game_record import normalize
from crawler.collection.steam_client import BudgetExpired
from crawler.runtime.storage import export_table, read_json, update_status, write_json


def owner_tier(midpoint, low_limit, medium_limit):
    if pd.isna(midpoint):
        return "unknown"
    if midpoint <= low_limit:
        return "low"
    if midpoint <= medium_limit:
        return "medium"
    return "high"


def stratify(rows, config):
    """Approximate within-year terciles; keep owner-interval ties together."""
    frame = pd.DataFrame(rows)
    if frame.empty:
        raise ValueError("No eligible games; collect metadata first")
    frame["owners_midpoint_proxy"] = (
        pd.to_numeric(frame["owners_min"]) + pd.to_numeric(frame["owners_max"])
    ) / 2
    frame["popularity_tier"] = "unknown"
    if config.get("require_core"):
        frame["sampling_eligible"] = frame[
            [
                "name",
                "release_date",
                "is_free",
                "price_usd",
                "owners_min",
                "positive_reviews",
                "negative_reviews",
            ]
        ].notna().all(axis=1) & frame.genres.map(bool)
    else:
        frame["sampling_eligible"] = True
    thresholds = []
    for year, group in frame.groupby("release_year"):
        valid = group.loc[group.sampling_eligible, "owners_midpoint_proxy"].dropna()
        if valid.empty:
            continue
        q1, q2 = valid.quantile([1 / 3, 2 / 3]).tolist()
        # Coarse owner ranges often make both terciles equal. Choose the closest
        # feasible cutpoints meeting quotas, without arbitrarily splitting ties.
        counts = valid.value_counts().sort_index()
        cumulative = counts.cumsum()
        best = None
        for first, low_count in cumulative.items():
            if low_count < config["quotas"]["low"]:
                continue
            for second, through_medium in cumulative.items():
                if (
                    second <= first
                    or through_medium - low_count < config["quotas"]["medium"]
                    or len(valid) - through_medium < config["quotas"]["high"]
                ):
                    continue
                score = abs(low_count / len(valid) - 1 / 3) + abs(
                    through_medium / len(valid) - 2 / 3
                )
                if best is None or score < best[0]:
                    best = (score, first, second)
        if best is not None:
            _, q1, q2 = best
        frame.loc[group.index, "popularity_tier"] = [
            owner_tier(value, q1, q2) for value in group["owners_midpoint_proxy"]
        ]
        thresholds.append(
            {
                "release_year": int(year),
                "lower_cutoff": q1,
                "upper_cutoff": q2,
                "metric": "owners_interval_midpoint_proxy",
                "ties": "keep_together",
                "method": "closest_feasible_terciles" if best else "terciles_with_shortfall",
            }
        )
    selected, quotas = [], []
    for year in range(config["start_year"], config["end_year"] + 1):
        for tier, target in config["quotas"].items():
            group = frame[
                (frame.release_year == year)
                & (frame.popularity_tier == tier)
                & frame.sampling_eligible
            ].sort_values("appid")
            count = min(target, len(group))
            sample = group.sample(n=count, random_state=config["seed"]).copy()
            sample["stratum_population_size"] = len(group)
            sample["stratum_sample_size"] = count
            sample["selection_probability"] = count / len(group) if len(group) else None
            sample["sampling_weight"] = len(group) / count if count else None
            sample["random_seed"] = config["seed"]
            selected.append(sample)
            quotas.append(
                {
                    "release_year": year,
                    "popularity_tier": tier,
                    "available": len(group),
                    "target": target,
                    "selected": count,
                    "shortfall": target - count,
                }
            )
    return frame, pd.concat(selected, ignore_index=True), thresholds, quotas


def select_games(run, config):
    frame, sample, thresholds, quotas = stratify(read_json(run / "frame.json"), config)
    export_all = config.get("export_all", False)
    if export_all:
        # Keep every eligible game, including unknown owners or missing core.
        sample = frame.copy()
        sizes = sample.groupby(["release_year", "popularity_tier"])["appid"].transform("size")
        sample["stratum_population_size"] = sizes
        sample["stratum_sample_size"] = sizes
        sample["selection_probability"] = 1.0
        sample["sampling_weight"] = 1.0
        sample["random_seed"] = config["seed"]
        for q in quotas:
            q["selected"] = q["available"]
            q["shortfall"] = max(0, q["target"] - q["available"])
    export_table(frame.to_dict("records"), run / "processed" / "sampling_frame")
    write_json(run / "reports" / "popularity_thresholds.json", thresholds)
    export_table(quotas, run / "reports" / "sampling_quotas")
    counts = (
        frame.explode("genres")
        .groupby(["release_year", "genres"])
        .size()
        .reset_index(name="frame_game_count")
    )
    export_table(counts.to_dict("records"), run / "reports" / "genre_competition_frame")
    write_json(run / "selected_appids.json", sample.appid.astype(int).tolist())
    return sample, quotas


def enrich_games(collector, config, sample, enrich):
    run = collector.run_dir
    records, failed, deferred, consecutive_failures = [], [], [], 0
    for i, record in enumerate(sample.to_dict("records")):
        appid = record["appid"]
        record["selection_owners_range_raw"] = record["owners_range_raw"]
        record["selection_owners_midpoint_proxy"] = record["owners_midpoint_proxy"]
        try:
            cached_detail = (run / "cache" / "spy" / f"{appid}.json").exists()
            if not cached_detail and (
                not enrich
                or consecutive_failures >= 3
                or (collector.deadline is not None and time.time() >= collector.deadline)
            ):
                raise BudgetExpired("Enrichment deferred; catalog statistics preserved")
            detail = collector.fetch("spy", appid, {"request": "appdetails", "appid": appid})
            store = read_json(run / "cache" / "store" / f"{appid}.json")
            fresh = normalize(
                appid,
                store["data"][str(appid)]["data"],
                detail["data"],
                store["fetched_at"],
                detail["fetched_at"],
                config["snapshot_date"],
            )
            for key in [
                "popularity_tier",
                "stratum_population_size",
                "stratum_sample_size",
                "selection_probability",
                "sampling_weight",
                "random_seed",
                "selection_owners_range_raw",
                "selection_owners_midpoint_proxy",
            ]:
                fresh[key] = record[key]
            fresh["steamspy_detail_status"] = "ok"
            record = fresh
            consecutive_failures = 0
        except BudgetExpired:
            deferred.append(int(appid))
            record["steamspy_detail_status"] = "deferred_catalog_fallback"
        except (RuntimeError, KeyError, TypeError) as exc:
            consecutive_failures += 1
            failed.append(int(appid))
            record["steamspy_detail_status"] = "failed_catalog_fallback"
            print(f"Detail unavailable {appid}: {exc}", flush=True)
        records.append(record)
        if (i + 1) % 100 == 0:
            if enrich and (i + 1) % 500 == 0:
                export_table(records, run / "processed" / "enrichment_checkpoint")
            print(f"Enrichment: {i + 1}/{len(sample)}", flush=True)
            update_status(run, state="running", stage="sample", enriched=i + 1, total=len(sample))
    return records, failed, deferred


def price_tier(free, price, budget_limit, mid_limit):
    if free == True:
        return "Free"
    if pd.isna(price):
        return "Unknown"
    if price <= budget_limit:
        return "Budget"
    if price <= mid_limit:
        return "Mid"
    return "Premium"


def export_games(run, config, records, quotas, complete):
    if not records:
        raise ValueError("No games in requested strata")
    result = pd.DataFrame(records)
    result["price_tier"] = [
        price_tier(free, price, config["budget_usd"], config["mid_usd"])
        for free, price in zip(result.is_free, result.price_usd)
    ]
    result["sampling_frame_complete"] = complete
    quota_complete = not any(q["shortfall"] for q in quotas)
    result["sample_quota_complete"] = quota_complete
    result["research_core_complete"] = result[
        [
            "name",
            "release_date",
            "is_free",
            "price_usd",
            "owners_min",
            "positive_reviews",
            "negative_reviews",
        ]
    ].notna().all(axis=1) & result.genres.map(bool)
    prefix = "SteamGames_pilot"
    if config.get("export_all"):
        prefix = "SteamGames_observed_all"
    elif complete and quota_complete:
        prefix = "SteamGames_research"
    final = export_table(result.to_dict("records"), run / "processed" / prefix)
    summaries = run / "reviewer_playtime" / "summaries.json"
    if summaries.exists():
        from crawler.collection.reviewer_playtime import merge_summaries

        merged = merge_summaries(final, read_json(summaries))
        export_table(
            merged.to_dict("records"), run / "processed" / "SteamGames_with_reviewer_playtime"
        )
    return final, prefix, quota_complete


def write_quality_report(
    run, final, prefix, complete, quota_complete, export_all, failed, deferred
):
    missing = [
        {
            "column": c,
            "missing": int(final[c].isna().sum()),
            "empty_lists": int(final[c].map(lambda v: isinstance(v, list) and not v).sum()),
        }
        for c in final
    ]
    export_table(missing, run / "reports" / "missing_values")
    metric_report = {}
    for field in (
        "peak_ccu_yesterday",
        "avg_playtime_forever_min",
        "median_playtime_forever_min",
        "avg_playtime_2weeks_min",
    ):
        metric_report[field] = {
            "missing_analysis_values": int(final[field].isna().sum()),
            "positive_analysis_values": int(
                (pd.to_numeric(final[field], errors="coerce") > 0).sum()
            ),
            "source_status_counts": final[field + "_status"].value_counts().to_dict(),
        }
    write_json(run / "reports" / "engagement_metrics_quality.json", metric_report)
    timestamps = final.store_fetched_at.tolist() + final.steamspy_fetched_at.tolist()
    write_json(
        run / "reports" / "quality_summary.json",
        {
            "rows": len(final),
            "unique_appids": int(final.appid.nunique()),
            "frame_complete": complete,
            "collection_mode": "all_eligible" if export_all else "stratified_sample",
            "dataset": f"processed/{prefix}.parquet",
            "quota_complete": quota_complete,
            "detail_failures": failed,
            "detail_deferred": deferred,
            "core_complete_rows": int(final.research_core_complete.sum()),
            "minimum_5000_met": int(final.research_core_complete.sum()) >= 5000,
            "observed_from": min(timestamps),
            "observed_until": max(timestamps),
            "free_paid_counts": final.is_free.value_counts(dropna=False)
            .rename(index=str)
            .to_dict(),
            "caveats": [
                "Frame covers SteamSpy-visible games with accessible Steam Store metadata, not all historical releases.",
                "Owners midpoint is an interval proxy, not measured sales or players; tiers are within-year terciles.",
                "Weights cover the observed eligible frame with known owners only; metadata failures are not corrected.",
                "Observed-frame weights do not correct incomplete candidate coverage or time-limited metadata collection.",
                "Snapshot date is run start; source timestamps record actual observation times.",
                "Genre counts are multi-label; zero CCU/playtime may reflect unavailable source estimates.",
            ],
        },
    )
    print(
        f"Exported {len(final)} games to {run / 'processed' / prefix}; core complete={int(final.research_core_complete.sum())}",
        flush=True,
    )
