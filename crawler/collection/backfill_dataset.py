"""Enrich only the frozen dataset: missing Store core first, then SteamSpy details."""

import argparse
import json
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

import pandas as pd

from crawler.processing.finalize_dataset import finalize
from crawler.collection.steam_client import Collector
from crawler.runtime.storage import DEFAULT_RUN, DEFAULT_FINAL, read_json, update_status, write_json, utcnow
from crawler.collection.research_pipeline import keep_awake
from crawler.collection.game_record import normalize, number


def empty(value):
    return value is None or (isinstance(value, str) and not value.strip()) or (isinstance(value, list) and not value)


def store_patch(original, fresh):
    """Bổ sung trường thiếu. Các giá phải thuộc cùng một phản hồi Store."""
    fields = [
        "name", "genres", "developers", "publishers", "categories", "supported_languages",
        "windows", "mac", "linux", "metacritic_score", "header_image",
    ]
    patch = {}
    for field in fields:
        if empty(original.get(field)) and not empty(fresh.get(field)):
            patch[field] = fresh[field]

    price_fields = ["price_usd", "original_price_usd", "currency", "is_free"]
    if any(pd.isna(original.get(key)) for key in price_fields):
        price = number(fresh.get("price_usd"))
        listed = number(fresh.get("original_price_usd"))
        free = fresh.get("is_free")
        if (fresh.get("currency") == "USD" and price is not None and listed is not None
                and price <= listed and isinstance(free, bool) and free == (listed == 0)):
            for key in price_fields + ["discount_pct", "price_missing"]:
                patch[key] = fresh.get(key)
    if "categories" in patch:
        patch["has_coop"], patch["has_multiplayer"] = fresh["has_coop"], fresh["has_multiplayer"]
    return patch


def load_plan(work, records):
    plan_path = work / "plan.json"
    if plan_path.exists():
        return read_json(plan_path)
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
    return plan


def update_store(client, appid, original, spy, snapshot_date, patches):
    params = {"appids": appid, "cc": "us", "l": "english"}
    response = client.fetch("store", appid, params)
    entry = response["data"].get(str(appid), {})
    if entry.get("success") is not True:
        return
    fresh = normalize(
        appid, entry["data"], spy, response["fetched_at"], spy["_fetched_at"], snapshot_date
    )
    fields = store_patch(original, fresh)
    if fields:
        previous = patches.get(str(appid), {}).get("fields", {})
        patches[str(appid)] = {
            "fields": {**previous, **fields},
            "fetched_at": response["fetched_at"],
        }


def refresh_dataset(run, output, work, activity, state="running", **extra):
    report = finalize(run, output, mark_stopped=False)
    update_status(
        work, state=state, activity=activity, core_games=report["final_core_games"], **extra
    )


def backfill(run, output, limit=None):
    work = run / "backfill"
    work.mkdir(parents=True, exist_ok=True)
    frame = pd.read_parquet(output / "SteamGames_final_all.parquet")
    records = json.loads(frame.to_json(orient="records"))
    originals = {r["appid"]: r for r in records}
    plan = load_plan(work, records)
    patches_path = work / "store_patches.json"
    patches = read_json(patches_path) if patches_path.exists() else {}
    done_path = work / "completed_requests.json"
    done = read_json(done_path) if done_path.exists() else {"store": [], "spy": []}
    done = {k: set(v) for k, v in done.items()}
    config, catalog = read_json(run / "run_config.json"), read_json(run / "catalog.json")
    client, attempts, successes = Collector(work), 0, 0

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
                    if phase == "store":
                        update_store(
                            client, appid, originals[appid], catalog[str(appid)],
                            config["snapshot_date"], patches,
                        )
                    else:
                        client.fetch("spy", appid, {"request": "appdetails", "appid": appid})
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
                if not failures and successes and successes % 500 == 0:
                    save()
                    refresh_dataset(run, output, work, "final_dataset_refreshed")
                if limit is not None and attempts >= limit:
                    save()
                    refresh_dataset(run, output, work, "batch_completed", state="finished")
                    return
                if failures >= 3:
                    save()
                    update_status(work, state="running", activity="cooldown", retry_in_seconds=120)
                    client.wait(120)
                    failures = 0
            save()
            refresh_dataset(run, output, work, "phase_completed", stage=phase)
        update_status(
            work, state="finished", activity="backfill_completed", patched_store_games=len(patches)
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_FINAL)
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
