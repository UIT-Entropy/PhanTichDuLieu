"""Enrich only the frozen dataset: missing Store core first, then SteamSpy details."""

import argparse
import json
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

import pandas as pd

from crawler.processing.finalize_dataset import finalize
from crawler.collection.steam_client import Collector
from crawler.runtime.storage import ROOT, read_json, update_status, write_json, utcnow
from crawler.collection.research_pipeline import keep_awake
from crawler.collection.game_record import normalize


def store_patch(original, fresh):
    """Fill missing fields only; unavailable paid price must stay missing."""
    patch = {}

    def empty(value):
        return (
            value is None
            or isinstance(value, str)
            and not value.strip()
            or isinstance(value, list)
            and not value
        )

    for field in (
        "name",
        "genres",
        "developers",
        "publishers",
        "categories",
        "supported_languages",
        "windows",
        "mac",
        "linux",
        "metacritic_score",
        "header_image",
    ):
        old, new = original.get(field), fresh.get(field)
        if empty(old) and not empty(new):
            patch[field] = new
    if (
        original.get("price_usd") is None
        and fresh.get("price_usd") is not None
        and fresh.get("currency") == "USD"
    ):
        for field in (
            "price_usd",
            "original_price_usd",
            "discount_pct",
            "currency",
            "is_free",
            "price_missing",
        ):
            patch[field] = fresh.get(field)
    if "categories" in patch:
        patch["has_coop"], patch["has_multiplayer"] = fresh["has_coop"], fresh["has_multiplayer"]
    return patch


def backfill(run, output, limit=None):
    work = run / "backfill"
    work.mkdir(parents=True, exist_ok=True)
    plan_path = work / "plan.json"
    if plan_path.exists():
        plan = read_json(plan_path)
    else:
        frame = pd.read_parquet(output / "SteamGames_final_all.parquet")
        # Convert nulls to None through JSON, preserving list columns as lists.
        records = json.loads(frame.to_json(orient="records"))
        missing = [r for r in records if not r["research_core_complete"]]
        missing.sort(
            key=lambda r: (not bool(r.get("name")), not bool(r.get("genres"))), reverse=True
        )
        plan = {
            "created_at": utcnow(),
            "scope": "frozen_final_dataset_only",
            "appids": [r["appid"] for r in records],
            "store_appids": [r["appid"] for r in missing],
            "spy_appids": [
                r["appid"] for r in records if r.get("steamspy_detail_status") == "catalog_only"
            ],
            "network_policy": "No new candidates; do not force zero CCU/playtime to become nonzero.",
        }
        write_json(plan_path, plan)
    patches_path = work / "store_patches.json"
    patches = read_json(patches_path) if patches_path.exists() else {}
    done_path = work / "completed_requests.json"
    done = read_json(done_path) if done_path.exists() else {"store": [], "spy": []}
    done = {k: set(v) for k, v in done.items()}
    config, catalog = read_json(run / "run_config.json"), read_json(run / "catalog.json")
    client, attempts, successes = Collector(work), 0, 0
    frame = pd.read_parquet(output / "SteamGames_final_all.parquet")
    originals = {int(r["appid"]): r for r in json.loads(frame.to_json(orient="records"))}

    def save():
        write_json(patches_path, patches)
        write_json(done_path, {k: sorted(v) for k, v in done.items()})

    with keep_awake():
        for phase in ("store", "spy"):
            failures = 0
            for appid in plan[phase + "_appids"]:
                if appid in done[phase]:
                    continue
                attempts += 1
                try:
                    params = (
                        {"appids": appid, "cc": "us", "l": "english"}
                        if phase == "store"
                        else {"request": "appdetails", "appid": appid}
                    )
                    response = client.fetch(phase, appid, params)
                    if phase == "store":
                        entry = response["data"].get(str(appid), {})
                        if entry.get("success") is True:
                            fresh = normalize(
                                appid,
                                entry["data"],
                                catalog[str(appid)],
                                response["fetched_at"],
                                catalog[str(appid)]["_fetched_at"],
                                config["snapshot_date"],
                            )
                            fields = store_patch(originals[appid], fresh)
                            if fields:
                                fields = {**patches.get(str(appid), {}).get("fields", {}), **fields}
                                patches[str(appid)] = {
                                    "fields": fields,
                                    "fetched_at": response["fetched_at"],
                                }
                    done[phase].add(appid)
                    successes += 1
                    failures = 0
                except (RuntimeError, KeyError, TypeError, ValueError) as exc:
                    failures += 1
                    print(f"Backfill deferred {phase}/{appid}: {exc}", flush=True)
                update_status(
                    work,
                    state="running",
                    stage=phase,
                    activity="backfilling_frozen_dataset",
                    attempted=attempts,
                    store_checked=len(done["store"]),
                    spy_checked=len(done["spy"]),
                    patched_store_games=len(patches),
                    scope_games=len(plan["appids"]),
                )
                if attempts % 25 == 0 or attempts == 1:
                    save()
                if successes and successes % 500 == 0:
                    save()
                    report = finalize(run, output, mark_stopped=False)
                    update_status(
                        work,
                        state="running",
                        activity="final_dataset_refreshed",
                        core_games=report["final_core_games"],
                    )
                if limit is not None and attempts >= limit:
                    save()
                    report = finalize(run, output, mark_stopped=False)
                    update_status(
                        work,
                        state="finished",
                        activity="batch_completed",
                        core_games=report["final_core_games"],
                    )
                    return
                if failures >= 3:
                    save()
                    update_status(work, state="running", activity="cooldown", retry_in_seconds=120)
                    client.wait(120)
                    failures = 0
            save()
            report = finalize(run, output, mark_stopped=False)
            update_status(
                work,
                state="running",
                activity="phase_completed",
                stage=phase,
                core_games=report["final_core_games"],
            )
        update_status(
            work, state="finished", activity="backfill_completed", patched_store_games=len(patches)
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=ROOT / "data/raw/runs/steam_2016_2025")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/interim/final/steam_2016_2025")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    work = args.run_dir / "backfill"
    work.mkdir(parents=True, exist_ok=True)
    try:
        with (work / "worker.log").open("a", encoding="utf-8", buffering=1) as log:
            with redirect_stdout(log), redirect_stderr(log):
                backfill(args.run_dir.resolve(), args.output_dir.resolve(), args.limit)
    except BaseException as exc:
        update_status(work, state="stopped", error=str(exc))
        raise


if __name__ == "__main__":
    main()
