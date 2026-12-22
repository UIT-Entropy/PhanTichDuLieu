from crawler.processing.sampling import enrich_games, export_games, select_games, stratify, write_quality_report

import argparse
import math
import random
import time
from contextlib import contextmanager, redirect_stdout, redirect_stderr
from datetime import datetime, timezone
from pathlib import Path
from crawler.collection.game_record import normalize, release_date, sanitize_engagement
from crawler.runtime.storage import ROOT, export_table, read_json, update_status, utcnow, write_json
from crawler.collection.steam_client import BudgetExpired, Collector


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


def load_candidates(collector, config, limit, resume):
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
            rows.append(
                normalize(
                    appid,
                    cached["data"][appid]["data"],
                    spy,
                    cached["fetched_at"],
                    spy["_fetched_at"],
                    config["snapshot_date"],
                )
            )
        appids = [appid for appid in appids if appid not in finished]
        print(
            f"Resuming: {len(audit)} processed, {len(rows)} eligible, {len(appids)} pending",
            flush=True,
        )
    return catalog, rows, audit, appids


def read_candidate(collector, appid, catalog, config):
    result = collector.fetch("store", appid, {"appids": appid, "cc": "us", "l": "english"})
    entry = result["data"][appid]
    if entry.get("success") is not True:
        return None, "store_unavailable"
    data = entry["data"]
    date = release_date(data)
    if data.get("type") != "game":
        return None, "not_game"
    if not date:
        return None, "unreleased_or_invalid_date"
    if not config["start_year"] <= date.year <= config["end_year"]:
        return None, "outside_years"
    spy = catalog[appid]
    row = normalize(
        appid, data, spy, result["fetched_at"], spy["_fetched_at"], config["snapshot_date"]
    )
    return row, "eligible"


def save_checkpoint(collector, rows, audit, total_candidates):
    # The current usable frame and audit survive shutdown, not just raw cache.
    write_json(collector.run_dir / "frame.partial.json", rows)
    write_json(collector.run_dir / "eligibility_audit.partial.json", audit)
    failed = [r["appid"] for r in audit if r["status"] == "fetch_failed"]
    write_json(collector.run_dir / "pending_metadata_appids.json", failed)
    update_status(
        collector.run_dir,
        state="running",
        stage="metadata",
        attempted=len(audit),
        total=total_candidates,
        eligible=len(rows),
        failed=len(failed),
    )


def export_frame(collector, rows, audit, catalog, limit):
    write_json(collector.run_dir / "frame.json", rows)
    export_table(audit, collector.run_dir / "reports" / "eligibility_audit")
    write_json(
        collector.run_dir / "frame_manifest.json",
        {
            "catalog_complete": read_json(collector.run_dir / "catalog_manifest.json")["complete"],
            "metadata_complete": limit is None and len(audit) == len(catalog),
            "metadata_all_resolved": not any(r["status"] == "fetch_failed" for r in audit),
            "attempted": len(audit),
            "eligible": len(rows),
            "failed": sum(r["status"] == "fetch_failed" for r in audit),
        },
    )


def build_frame(collector, config, limit=None, stop_when_ready=False, resume=False):
    catalog, rows, audit, appids = load_candidates(collector, config, limit, resume)
    total_candidates = len(audit) + len(appids)
    update_status(
        collector.run_dir,
        state="running",
        stage="metadata",
        activity="fetching",
        total=total_candidates,
        attempted=len(audit),
        eligible=len(rows),
        failed=0,
    )

    for i, appid in enumerate(appids):
        if getattr(collector, "deadline", None) is not None and time.time() >= collector.deadline:
            break
        try:
            row, reason = read_candidate(collector, appid, catalog, config)
            if row is not None:
                rows.append(row)
        except BudgetExpired:
            break
        except (RuntimeError, KeyError, TypeError) as exc:
            reason = "fetch_failed"
            print(f"Skip {appid}: {exc}", flush=True)
        audit.append({"appid": int(appid), "status": reason})
        if reason == "store_unavailable":
            if len(audit) % 25 == 0:
                save_checkpoint(collector, rows, audit, total_candidates)
            continue
        # Show total progress even when an individual request needs retrying.
        update_status(
            collector.run_dir,
            state="running",
            stage="metadata",
            attempted=len(audit),
            total=total_candidates,
            eligible=len(rows),
        )
        if (i + 1) % 25 == 0:
            save_checkpoint(collector, rows, audit, total_candidates)
            print(f"Metadata: {len(audit)}/{total_candidates}; eligible={len(rows)}", flush=True)
        if (
            stop_when_ready
            and len(audit) % 250 == 0
            and len(rows)
            >= sum(config["quotas"].values()) * (config["end_year"] - config["start_year"] + 1)
        ):
            _, _, _, quotas = stratify(rows, config)
            export_table(quotas, collector.run_dir / "reports" / "live_sampling_quotas")
            if not any(q["shortfall"] for q in quotas):
                print("All year/popularity quotas available; moving to sample export", flush=True)
                break
    save_checkpoint(collector, rows, audit, total_candidates)
    export_frame(collector, rows, audit, catalog, limit)
    return rows


def sample_and_export(collector, config, allow_incomplete=False, enrich=True):
    run = collector.run_dir
    manifest = read_json(run / "frame_manifest.json")
    complete = manifest["catalog_complete"] and manifest["metadata_complete"]
    if not complete and not allow_incomplete:
        raise RuntimeError(
            "Frame incomplete. Resume discovery/metadata; --allow-incomplete is only for a pilot."
        )
    sample, quotas = select_games(run, config)
    records, failed, deferred = enrich_games(collector, config, sample, enrich)
    final, prefix, quota_complete = export_games(run, config, records, quotas, complete)
    write_quality_report(
        run,
        final,
        prefix,
        complete,
        quota_complete,
        config.get("export_all", False),
        failed,
        deferred,
    )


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
    plan = {
        "started_at": utcnow(),
        "hours": hours,
        "metadata_until": datetime.fromtimestamp(metadata_end, timezone.utc).isoformat(),
        "finish_target": datetime.fromtimestamp(end, timezone.utc).isoformat(),
        "minimum_reference_games": 6000,
        "maximum_games": None,
        "require_core": False,
        "collection_mode": "all_eligible",
        "candidate_catalog_complete": False,
        "policy": "Collect until metadata deadline or candidate exhaustion; export every eligible game, without quota-based stopping or subsampling.",
    }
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
        write_json(
            collector.run_dir / "overnight_result.json",
            {
                "finished_at": utcnow(),
                "rows": quality["rows"],
                "core_complete_rows": quality["core_complete_rows"],
                "target_6000_met": quality["core_complete_rows"] >= 6000,
                "collection_mode": "all_eligible",
                "maximum_games": None,
                "minimum_5000_met": quality["minimum_5000_met"],
                "quota_complete": quality["quota_complete"],
                "detail_failures": len(quality["detail_failures"]),
                "detail_deferred": len(quality["detail_deferred"]),
                "data": quality["dataset"],
                "quotas": "reports/sampling_quotas.csv",
            },
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stage",
        choices=["discover", "metadata", "sample", "all", "overnight", "continue"],
        default="all",
    )
    parser.add_argument(
        "--hours", type=float, default=8, help="Overnight wall-clock budget (default 8h)"
    )
    parser.add_argument(
        "--run-dir", type=Path, default=ROOT / "data" / "raw" / "runs" / "steam_2016_2025"
    )
    parser.add_argument(
        "--max-pages", type=int, help="Pilot only: cap discovery; frame stays incomplete"
    )
    parser.add_argument("--limit", type=int, help="Pilot only: cap metadata requests")
    parser.add_argument(
        "--allow-incomplete", action="store_true", help="Export an explicitly marked pilot"
    )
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
        config = {
            "snapshot_date": datetime.now(timezone.utc).date().isoformat(),
            "started_at": utcnow(),
            "start_year": 2016,
            "end_year": 2025,
            "seed": args.seed,
            "quotas": {"high": 150, "medium": 200, "low": 250},
            "budget_usd": 10,
            "mid_usd": 30,
            "price_market": "us",
            "price_bins_note": "Initial descriptive bins; inspect distribution before inference",
            "schema_version": 1,
        }
        write_json(path, config)
    collector = Collector(args.run_dir)
    try:
        update_status(
            args.run_dir, state="running", stage=args.stage, activity="starting", error=None
        )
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
        update_status(
            args.run_dir, state="finished", stage=args.stage, activity="finished", error=None
        )
    except BaseException as exc:
        update_status(args.run_dir, state="stopped", stage=args.stage, error=str(exc))
        raise


if __name__ == "__main__":
    main()
