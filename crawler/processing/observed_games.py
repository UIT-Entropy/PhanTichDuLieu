import time

import pandas as pd

from crawler.collection.game_record import normalize
from crawler.collection.steam_client import BudgetExpired
from crawler.runtime.storage import export_table, read_json, update_status, write_json
from crawler.processing.dataset_quality import core_reasons, price_tier, engineer_features


def enrich_games(collector, config, sample, enrich):
    run = collector.run_dir
    records, failed, deferred, consecutive_failures = [], [], [], 0
    for i, record in enumerate(sample):
        appid = record["appid"]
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


def export_games(run, config, records, complete):
    for row in records:
        row["price_tier"] = price_tier(row, config)
        row["research_core_complete"] = not core_reasons(row)
    result = engineer_features(pd.DataFrame(records))
    result["sampling_frame_complete"] = complete
    final = export_table(result.to_dict("records"), run / "processed" / "SteamGames_observed_all")
    summaries = run / "reviewer_playtime" / "summaries.json"
    if summaries.exists():
        from crawler.collection.reviewer_playtime import merge_summaries

        merged = merge_summaries(final, read_json(summaries))
        export_table(
            merged.to_dict("records"), run / "processed" / "SteamGames_with_reviewer_playtime"
        )
    return final


def write_quality_report(run, final, complete, failed, deferred):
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
            "collection_mode": "all_eligible",
            "dataset": "processed/SteamGames_observed_all.parquet",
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
                "Owners midpoint is an interval proxy, not measured sales or players; tiers use the reported lower and upper bounds.",
                "Snapshot date is run start; source timestamps record actual observation times.",
                "Genre counts are multi-label; zero CCU/playtime may reflect unavailable source estimates.",
            ],
        },
    )
    print(
        f"Exported {len(final)} games to {run / 'processed' / 'SteamGames_observed_all'}; core complete={int(final.research_core_complete.sum())}",
        flush=True,
    )
