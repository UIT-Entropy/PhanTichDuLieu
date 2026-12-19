import argparse
import math
import random
import time
from contextlib import contextmanager, redirect_stdout, redirect_stderr
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
from game_record import normalize, release_date, sanitize_engagement
from storage import ROOT, export_table, read_json, update_status, utcnow, write_json
from steam_client import BudgetExpired, Collector


@contextmanager
def keep_awake():
    import sys
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    try:
        yield
    finally:
        if sys.platform == "win32":
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)


def build_frame(collector, config, limit=None, stop_when_ready=False, resume=False):
    catalog = read_json(collector.run_dir / "catalog.json")
    rows, audit = [], []
    appids = sorted(catalog, key=int)
    random.Random(config["seed"]).shuffle(appids)
    if limit is not None:
        appids = appids[:limit]
    if resume and (collector.run_dir / "eligibility_audit.partial.json").exists():
        saved_audit = read_json(collector.run_dir / "eligibility_audit.partial.json")
        # Retry network failures; retain successful filtering decisions.
        audit = [r for r in saved_audit if r["status"] != "fetch_failed"]
        finished = {str(r["appid"]) for r in audit}
        partial = collector.run_dir / "frame.partial.json"
        saved_rows = {str(r["appid"]): r for r in read_json(partial)} if partial.exists() else {}
        for entry in audit:
            if entry["status"] != "eligible":
                continue
            appid = str(entry["appid"])
            if appid in saved_rows:
                rows.append(sanitize_engagement(saved_rows[appid]))
                continue
            cached = read_json(collector.run_dir / "cache" / "store" / f"{appid}.json")
            spy = catalog[appid]
            rows.append(normalize(appid, cached["data"][appid]["data"], spy, cached["fetched_at"], spy["_fetched_at"], config["snapshot_date"]))
        appids = [appid for appid in appids if appid not in finished]
        print(f"Resuming: {len(audit)} processed, {len(rows)} eligible, {len(appids)} pending", flush=True)
    total_candidates = len(audit) + len(appids)
    update_status(collector.run_dir, state="running", stage="metadata", activity="fetching",
                  total=total_candidates, attempted=len(audit), eligible=len(rows), failed=0)

    def checkpoint():
        # The current usable frame and audit survive shutdown, not just raw cache.
        write_json(collector.run_dir / "frame.partial.json", rows)
        write_json(collector.run_dir / "eligibility_audit.partial.json", audit)
        failed = [r["appid"] for r in audit if r["status"] == "fetch_failed"]
        write_json(collector.run_dir / "pending_metadata_appids.json", failed)
        update_status(collector.run_dir, state="running", stage="metadata",
                      attempted=len(audit), total=total_candidates, eligible=len(rows), failed=len(failed))
    for i, appid in enumerate(appids):
        if getattr(collector, "deadline", None) is not None and time.time() >= collector.deadline:
            break
        reason = None
        try:
            result = collector.fetch("store", appid, {"appids": appid, "cc": "us", "l": "english"})
            if result["data"][appid].get("success") is not True:
                audit.append({"appid": int(appid), "status": "store_unavailable"})
                if len(audit) % 25 == 0:
                    checkpoint()
                continue
            data = result["data"][appid]["data"]
            date = release_date(data)
            if data.get("type") != "game":
                reason = "not_game"
            elif not date:
                reason = "unreleased_or_invalid_date"
            elif not config["start_year"] <= date.year <= config["end_year"]:
                reason = "outside_years"
            else:
                spy = catalog[appid]
                rows.append(normalize(appid, data, spy, result["fetched_at"], spy["_fetched_at"], config["snapshot_date"]))
        except BudgetExpired:
            break
        except (RuntimeError, KeyError, TypeError) as exc:
            reason = "fetch_failed"
            print(f"Skip {appid}: {exc}", flush=True)
        audit.append({"appid": int(appid), "status": reason or "eligible"})
        # Show total progress even when an individual request needs retrying.
        update_status(collector.run_dir, state="running", stage="metadata",
                      attempted=len(audit), total=total_candidates, eligible=len(rows))
        if (i + 1) % 25 == 0:
            checkpoint()
            print(f"Metadata: {len(audit)}/{total_candidates}; eligible={len(rows)}", flush=True)
        if stop_when_ready and len(audit) % 250 == 0 and len(rows) >= sum(config["quotas"].values()) * (config["end_year"] - config["start_year"] + 1):
            _, _, _, quotas = stratify(rows, config)
            export_table(quotas, collector.run_dir / "reports" / "live_sampling_quotas")
            if not any(q["shortfall"] for q in quotas):
                print("All year/popularity quotas available; moving to sample export", flush=True)
                break
    checkpoint()
    write_json(collector.run_dir / "frame.json", rows)
    export_table(audit, collector.run_dir / "reports" / "eligibility_audit")
    write_json(collector.run_dir / "frame_manifest.json", {
        "catalog_complete": read_json(collector.run_dir / "catalog_manifest.json")["complete"],
        "metadata_complete": limit is None and len(audit) == len(catalog),
        "metadata_all_resolved": not any(r["status"] == "fetch_failed" for r in audit),
        "attempted": len(audit), "eligible": len(rows), "failed": sum(r["status"] == "fetch_failed" for r in audit),
    })
    return rows


def stratify(rows, config):
    """Approximate within-year terciles; keep owner-interval ties together."""
    frame = pd.DataFrame(rows)
    if frame.empty:
        raise ValueError("No eligible games; collect metadata first")
    frame["owners_midpoint_proxy"] = (pd.to_numeric(frame["owners_min"]) + pd.to_numeric(frame["owners_max"])) / 2
    frame["popularity_tier"] = "unknown"
    if config.get("require_core"):
        frame["sampling_eligible"] = frame[["name", "release_date", "is_free", "price_usd", "owners_min", "positive_reviews", "negative_reviews"]].notna().all(axis=1) & frame.genres.map(bool)
    else:
        frame["sampling_eligible"] = True
    thresholds = []
    for year, group in frame.groupby("release_year"):
        valid = group.loc[group.sampling_eligible, "owners_midpoint_proxy"].dropna()
        if valid.empty:
            continue
        q1, q2 = valid.quantile([1/3, 2/3]).tolist()
        # Coarse owner ranges often make both terciles equal. Choose the closest
        # feasible cutpoints meeting quotas, without arbitrarily splitting ties.
        counts = valid.value_counts().sort_index()
        cumulative = counts.cumsum()
        best = None
        for first, low_count in cumulative.items():
            if low_count < config["quotas"]["low"]:
                continue
            for second, through_medium in cumulative.items():
                if second <= first or through_medium - low_count < config["quotas"]["medium"] or len(valid) - through_medium < config["quotas"]["high"]:
                    continue
                score = abs(low_count / len(valid) - 1/3) + abs(through_medium / len(valid) - 2/3)
                if best is None or score < best[0]:
                    best = (score, first, second)
        if best is not None:
            _, q1, q2 = best
        frame.loc[group.index, "popularity_tier"] = group["owners_midpoint_proxy"].map(
            lambda v: "unknown" if pd.isna(v) else "low" if v <= q1 else "medium" if v <= q2 else "high")
        thresholds.append({"release_year": int(year), "lower_cutoff": q1, "upper_cutoff": q2,
                           "metric": "owners_interval_midpoint_proxy", "ties": "keep_together",
                           "method": "closest_feasible_terciles" if best else "terciles_with_shortfall"})
    selected, quotas = [], []
    for year in range(config["start_year"], config["end_year"] + 1):
        for tier, target in config["quotas"].items():
            group = frame[(frame.release_year == year) & (frame.popularity_tier == tier) & frame.sampling_eligible].sort_values("appid")
            count = min(target, len(group))
            sample = group.sample(n=count, random_state=config["seed"]).copy()
            sample["stratum_population_size"] = len(group)
            sample["stratum_sample_size"] = count
            sample["selection_probability"] = count / len(group) if len(group) else None
            sample["sampling_weight"] = len(group) / count if count else None
            sample["random_seed"] = config["seed"]
            selected.append(sample)
            quotas.append({"release_year": year, "popularity_tier": tier, "available": len(group),
                           "target": target, "selected": count, "shortfall": target-count})
    return frame, pd.concat(selected, ignore_index=True), thresholds, quotas


def sample_and_export(collector, config, allow_incomplete=False, enrich=True):
    run = collector.run_dir
    manifest = read_json(run / "frame_manifest.json")
    complete = manifest["catalog_complete"] and manifest["metadata_complete"]
    if not complete and not allow_incomplete:
        raise RuntimeError("Frame incomplete. Resume discovery/metadata; --allow-incomplete is only for a pilot.")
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
    counts = frame.explode("genres").groupby(["release_year", "genres"]).size().reset_index(name="frame_game_count")
    export_table(counts.to_dict("records"), run / "reports" / "genre_competition_frame")
    write_json(run / "selected_appids.json", sample.appid.astype(int).tolist())
    records, failed, deferred, consecutive_failures = [], [], [], 0
    for i, record in enumerate(sample.to_dict("records")):
        appid = record["appid"]
        record["selection_owners_range_raw"] = record["owners_range_raw"]
        record["selection_owners_midpoint_proxy"] = record["owners_midpoint_proxy"]
        try:
            cached_detail = (run / "cache" / "spy" / f"{appid}.json").exists()
            if not cached_detail and (not enrich or consecutive_failures >= 3 or (collector.deadline is not None and time.time() >= collector.deadline)):
                raise BudgetExpired("Enrichment deferred; catalog statistics preserved")
            detail = collector.fetch("spy", appid, {"request": "appdetails", "appid": appid})
            store = read_json(run / "cache" / "store" / f"{appid}.json")
            fresh = normalize(appid, store["data"][str(appid)]["data"], detail["data"], store["fetched_at"], detail["fetched_at"], config["snapshot_date"])
            for key in ["popularity_tier", "stratum_population_size", "stratum_sample_size", "selection_probability", "sampling_weight", "random_seed", "selection_owners_range_raw", "selection_owners_midpoint_proxy"]:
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
            print(f"Enrichment: {i+1}/{len(sample)}", flush=True)
            update_status(run, state="running", stage="sample", enriched=i+1, total=len(sample))
    if not records:
        raise ValueError("No games in requested strata")
    result = pd.DataFrame(records)
    result["price_tier"] = result.apply(lambda r: "Free" if r.is_free == True else "Unknown" if pd.isna(r.price_usd) else
        "Budget" if r.price_usd <= config["budget_usd"] else "Mid" if r.price_usd <= config["mid_usd"] else "Premium", axis=1)
    result["sampling_frame_complete"] = complete
    quota_complete = not any(q["shortfall"] for q in quotas)
    result["sample_quota_complete"] = quota_complete
    result["research_core_complete"] = result[["name", "release_date", "is_free", "price_usd", "owners_min", "positive_reviews", "negative_reviews"]].notna().all(axis=1) & result.genres.map(bool)
    prefix = "SteamGames_observed_all" if export_all else "SteamGames_research" if complete and quota_complete else "SteamGames_pilot"
    final = export_table(result.to_dict("records"), run / "processed" / prefix)
    summaries = run / "reviewer_playtime" / "summaries.json"
    if summaries.exists():
        from reviewer_playtime import merge_summaries
        merged = merge_summaries(final, read_json(summaries))
        export_table(merged.to_dict("records"), run / "processed" / "SteamGames_with_reviewer_playtime")
    missing = [{"column": c, "missing": int(final[c].isna().sum()),
                "empty_lists": int(final[c].map(lambda v: isinstance(v, list) and not v).sum())} for c in final]
    export_table(missing, run / "reports" / "missing_values")
    metric_report = {}
    for field in ("peak_ccu_yesterday", "avg_playtime_forever_min", "median_playtime_forever_min", "avg_playtime_2weeks_min"):
        metric_report[field] = {"missing_analysis_values": int(final[field].isna().sum()),
                               "positive_analysis_values": int((pd.to_numeric(final[field], errors="coerce") > 0).sum()),
                               "source_status_counts": final[field + "_status"].value_counts().to_dict()}
    write_json(run / "reports" / "engagement_metrics_quality.json", metric_report)
    timestamps = final.store_fetched_at.tolist() + final.steamspy_fetched_at.tolist()
    write_json(run / "reports" / "quality_summary.json", {
        "rows": len(final), "unique_appids": int(final.appid.nunique()), "frame_complete": complete,
        "collection_mode": "all_eligible" if export_all else "stratified_sample", "dataset": f"processed/{prefix}.parquet",
        "quota_complete": quota_complete, "detail_failures": failed, "detail_deferred": deferred,
        "core_complete_rows": int(final.research_core_complete.sum()), "minimum_5000_met": int(final.research_core_complete.sum()) >= 5000,
        "observed_from": min(timestamps), "observed_until": max(timestamps),
        "free_paid_counts": final.is_free.value_counts(dropna=False).rename(index=str).to_dict(),
        "caveats": ["Frame covers SteamSpy-visible games with accessible Steam Store metadata, not all historical releases.",
                    "Owners midpoint is an interval proxy, not measured sales or players; tiers are within-year terciles.",
                    "Weights cover the observed eligible frame with known owners only; metadata failures are not corrected.",
                    "Observed-frame weights do not correct incomplete candidate coverage or time-limited metadata collection.",
                    "Snapshot date is run start; source timestamps record actual observation times.",
                    "Genre counts are multi-label; zero CCU/playtime may reflect unavailable source estimates."]})
    print(f"Exported {len(final)} games to {run / 'processed' / prefix}; core complete={int(final.research_core_complete.sum())}", flush=True)


def overnight(collector, config, hours):
    started = time.time()
    end = started + hours * 3600
    # Maximize metadata coverage; reserve up to 15 minutes for optional details.
    metadata_end = end - min(15 * 60, hours * 3600 * 0.1)
    plan_path = collector.run_dir / "overnight_plan.json"
    existing = read_json(plan_path) if plan_path.exists() else None
    if existing and not (collector.run_dir / "overnight_result.json").exists():
        saved_end = datetime.fromisoformat(existing["finish_target"]).timestamp()
        saved_metadata_end = datetime.fromisoformat(existing["metadata_until"]).timestamp()
        if saved_metadata_end > started:
            end = saved_end
            metadata_end = end - min(15 * 60, hours * 3600 * 0.1)
    plan = {"started_at": utcnow(), "hours": hours, "metadata_until": datetime.fromtimestamp(metadata_end, timezone.utc).isoformat(),
            "finish_target": datetime.fromtimestamp(end, timezone.utc).isoformat(),
            "minimum_reference_games": 6000, "maximum_games": None, "require_core": False,
            "collection_mode": "all_eligible", "candidate_catalog_complete": False,
            "policy": "Collect until metadata deadline or candidate exhaustion; export every eligible game, without quota-based stopping or subsampling."}
    write_json(plan_path, plan)
    config = {**config, "require_core": False, "export_all": True}
    with keep_awake():
        collector.deadline = metadata_end
        rows = build_frame(collector, config, stop_when_ready=False)
        if not rows:
            raise RuntimeError("No eligible metadata collected; see errors.jsonl")
        # Export usable baseline BEFORE any optional SteamSpy detail calls.
        sample_and_export(collector, config, allow_incomplete=True, enrich=False)
        collector.deadline = end
        sample_and_export(collector, config, allow_incomplete=True)
        quality = read_json(collector.run_dir / "reports" / "quality_summary.json")
        write_json(collector.run_dir / "overnight_result.json", {
            "finished_at": utcnow(), "rows": quality["rows"], "core_complete_rows": quality["core_complete_rows"],
            "target_6000_met": quality["core_complete_rows"] >= 6000,
            "collection_mode": "all_eligible", "maximum_games": None,
            "minimum_5000_met": quality["minimum_5000_met"], "quota_complete": quality["quota_complete"],
            "detail_failures": len(quality["detail_failures"]), "detail_deferred": len(quality["detail_deferred"]),
            "data": quality["dataset"], "quotas": "reports/sampling_quotas.csv"})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=["discover", "metadata", "sample", "all", "overnight", "continue"], default="all")
    parser.add_argument("--hours", type=float, default=8, help="Overnight wall-clock budget (default 8h)")
    parser.add_argument("--run-dir", type=Path, default=ROOT / "data" / "research" / "steam_2016_2025")
    parser.add_argument("--max-pages", type=int, help="Pilot only: cap discovery; frame stays incomplete")
    parser.add_argument("--limit", type=int, help="Pilot only: cap metadata requests")
    parser.add_argument("--allow-incomplete", action="store_true", help="Export an explicitly marked pilot")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)
    if not math.isfinite(args.hours) or args.hours <= 0:
        parser.error("--hours must be positive and finite")
    for value in [args.max_pages, args.limit]:
        if value is not None and value < 1:
            parser.error("Pilot limits must be positive")
    args.run_dir = args.run_dir.resolve()
    args.run_dir.mkdir(parents=True, exist_ok=True)
    path = args.run_dir / "run_config.json"
    if path.exists():
        config = read_json(path)
        if args.seed != config["seed"]:
            parser.error("Existing run seed differs; use saved seed or new run directory")
    else:
        config = {"snapshot_date": datetime.now(timezone.utc).date().isoformat(), "started_at": utcnow(),
                  "start_year": 2016, "end_year": 2025, "seed": args.seed,
                  "quotas": {"high": 150, "medium": 200, "low": 250}, "budget_usd": 10, "mid_usd": 30,
                  "price_market": "us", "price_bins_note": "Initial descriptive bins; inspect distribution before inference",
                  "schema_version": 1}
        write_json(path, config)
    collector = Collector(args.run_dir)
    try:
        update_status(args.run_dir, state="running", stage=args.stage, activity="starting", error=None)
        if args.stage == "overnight":
            with (args.run_dir / "overnight.log").open("a", encoding="utf-8", buffering=1) as log:
                with redirect_stdout(log), redirect_stderr(log):
                    overnight(collector, config, args.hours)
        if args.stage == "continue":
            config = {**config, "require_core": False, "export_all": True}
            with (args.run_dir / "continue.log").open("a", encoding="utf-8", buffering=1) as log:
                with redirect_stdout(log), redirect_stderr(log), keep_awake():
                    build_frame(collector, config, resume=True)
                    sample_and_export(collector, config, allow_incomplete=True, enrich=False)
                    sample_and_export(collector, config, allow_incomplete=True)
        if args.stage in ("discover", "all"):
            collector.discover(args.max_pages)
        if args.stage in ("metadata", "all"):
            build_frame(collector, config, args.limit)
        if args.stage in ("sample", "all"):
            sample_and_export(collector, config, args.allow_incomplete)
        update_status(args.run_dir, state="finished", stage=args.stage, activity="finished", error=None)
    except BaseException as exc:
        update_status(args.run_dir, state="stopped", stage=args.stage, error=str(exc))
        raise


if __name__ == "__main__":
    main()
