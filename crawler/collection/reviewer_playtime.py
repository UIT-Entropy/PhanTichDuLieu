"""Recent-review cohort playtime, not a population-wide game playtime estimate."""

import argparse
import hashlib
import json
import random
import statistics
import math
import os
import time
import heapq
from collections import defaultdict
from pathlib import Path

import pandas as pd

from crawler.collection.steam_client import Collector
from crawler.runtime.storage import ROOT, export_table, read_json, update_status, utcnow, write_json
from crawler.collection.research_pipeline import keep_awake
from crawler.collection.game_record import number


def aggregate(appid, reviews, fetched_at, requested, exhausted):
    unique = {}
    for review in reviews:
        identity = review.get("author", {}).get("steamid") or review.get("recommendationid")
        if identity is not None:
            unique.setdefault(str(identity), review)
    reviews = list(unique.values())
    row = {
        "appid": int(appid),
        "reviewer_reviews_collected": len(reviews),
        "reviewer_sampling_method": "latest_reviews_all_languages_all_purchase_types",
        "reviewer_review_cap": requested,
        "reviewer_history_exhausted": exhausted,
        "reviewer_crawled_at": fetched_at,
        "reviewer_playtime_status": "ok" if reviews else "no_reviews",
    }
    for source, prefix in [
        ("playtime_forever", "reviewer_playtime"),
        ("playtime_at_review", "reviewer_playtime_at_review"),
        ("playtime_last_two_weeks", "reviewer_playtime_2weeks"),
    ]:
        values = [number(r.get("author", {}).get(source)) for r in reviews]
        values = [v for v in values if v is not None]
        row[prefix + "_sample_size"] = len(values)
        row[prefix + "_mean_min"] = statistics.mean(values) if values else None
        row[prefix + "_median_min"] = statistics.median(values) if values else None
    if reviews and row["reviewer_playtime_sample_size"] == 0:
        row["reviewer_playtime_status"] = "missing_author_playtime"
    row["reviewer_playtime_small_sample"] = row["reviewer_playtime_sample_size"] < 20
    dates = [
        r["timestamp_created"]
        for r in reviews
        if isinstance(r.get("timestamp_created"), (int, float))
    ]
    row["reviewer_cohort_oldest_unix"] = min(dates) if dates else None
    row["reviewer_cohort_newest_unix"] = max(dates) if dates else None
    return row


def collect_game(client, appid, max_reviews=200):
    cursor, pages, reviews, seen_cursors, seen_ids = "*", 0, [], set(), set()
    exhausted = False
    observed = []
    while len(reviews) < max_reviews:
        params = {
            "appid": int(appid),
            "filter": 1,
            "languages": ["all"],
            "review_type": 0,
            "purchase_type": 1,
            "num_per_page": min(100, max_reviews - len(reviews)),
            "cursor": cursor,
            "filter_offtopic_activity": False,
        }
        digest = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:16]
        result = client.fetch(
            "reviews", f"{appid}_{pages}_{digest}", {"input_json": json.dumps(params)}
        )
        data = result["data"].get("response", result["data"])
        batch = data["reviews"]
        observed.append(result["fetched_at"])
        if not batch:
            exhausted = True
            break
        added = 0
        for review in batch:
            identity = str(
                review.get("recommendationid") or review.get("author", {}).get("steamid")
            )
            if identity != "None" and identity not in seen_ids:
                seen_ids.add(identity)
                reviews.append(review)
                added += 1
        pages += 1
        matching = number(data.get("total_matching"))
        if matching is not None and len(reviews) >= matching:
            exhausted = True
            break
        next_cursor = data.get("cursor")
        if len(reviews) >= max_reviews:
            break
        if not next_cursor or next_cursor == cursor or next_cursor in seen_cursors or added == 0:
            raise RuntimeError(
                "Non-advancing review cursor; incomplete result retained in page cache"
            )
        seen_cursors.add(cursor)
        cursor = next_cursor
    row = aggregate(appid, reviews[:max_reviews], max(observed), max_reviews, exhausted)
    row["reviewer_pages_fetched"] = pages
    row["reviewer_collection_complete"] = exhausted or len(reviews) >= max_reviews
    row["reviewer_observed_from"] = min(observed)
    return row


def merge_summaries(frame, summaries):
    if not summaries:
        return frame
    extra = pd.DataFrame(list(summaries.values()))
    columns = [c for c in extra if c != "appid"]
    merged = frame.drop(columns=columns, errors="ignore").merge(
        extra, on="appid", how="left", validate="one_to_one"
    )
    merged["reviewer_playtime_status"] = merged["reviewer_playtime_status"].fillna("not_collected")
    return merged


def candidate_ids(run):
    for name in ("frame.partial.json", "frame.json"):
        path = run / name
        if path.exists():
            return sorted({int(r["appid"]) for r in read_json(path)})
    return []


def publish(run, summaries, dataset=None):
    if not summaries:
        return
    export_table(list(summaries.values()), run / "reviewer_playtime" / "reviewer_playtime_summary")
    base = Path(dataset) if dataset else run / "processed" / "SteamGames_observed_all.parquet"
    if base.exists():
        merged = merge_summaries(pd.read_parquet(base), summaries)
        if dataset and "genre_year_popularity_percentile_median" in merged:
            from crawler.processing.dataset_quality import publish_review_snapshot

            merged = publish_review_snapshot(merged, base.parent, summaries)
        target = (
            base.parent / "SteamGames_final_with_reviewer_playtime"
            if dataset
            else run / "processed" / "SteamGames_with_reviewer_playtime"
        )
        export_table(merged.to_dict("records"), target)


def coverage_order(ids, dataset, summaries):
    """Interleave pending year/tier cohorts by completed-game coverage, not ratings."""
    if dataset is None:
        return ids
    eligible = set(ids)
    groups, totals, completed = defaultdict(list), defaultdict(int), defaultdict(int)
    for row in dataset[["appid", "release_year", "popularity_tier"]].itertuples(index=False):
        group = (int(row.release_year), str(row.popularity_tier))
        totals[group] += 1
        if int(row.appid) in eligible:
            groups[group].append(int(row.appid))
        else:
            completed[group] += 1
    rng = random.Random(42)
    for group in groups:
        rng.shuffle(groups[group])
    heap = [(completed[g] / totals[g], g, 0) for g in groups]
    heapq.heapify(heap)
    order = []
    while heap:
        _, group, index = heapq.heappop(heap)
        order.append(groups[group][index])
        index += 1
        if index < len(groups[group]):
            heapq.heappush(heap, ((completed[group] + index) / totals[group], group, index))
    return order


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=ROOT / "data/raw/runs/steam_2016_2025")
    parser.add_argument("--max-reviews", type=int, default=200)
    parser.add_argument("--limit", type=int)
    parser.add_argument(
        "--follow", action="store_true", help="Pick up games added by the metadata worker"
    )
    parser.add_argument(
        "--dataset", type=Path, help="Only enrich appids in this frozen Parquet dataset"
    )
    parser.add_argument(
        "--request-interval",
        type=float,
        default=2.0,
        help="Base seconds between review requests; adaptive slowdown on HTTP 429",
    )
    args = parser.parse_args(argv)
    if args.max_reviews < 1 or (args.limit is not None and args.limit < 1):
        parser.error("Review cap and game limit must be positive")
    if not math.isfinite(args.request_interval) or args.request_interval < 1:
        parser.error("--request-interval must be finite and at least 1 second")
    return parser, args


def prepare_review_run(args, parser):
    run = args.run_dir.resolve()
    work = run / "reviewer_playtime"
    work.mkdir(parents=True, exist_ok=True)
    (work / "worker.pid").write_text(str(os.getpid()), encoding="ascii")
    path = work / "summaries.json"
    summaries = read_json(path) if path.exists() else {}
    if any(s.get("reviewer_review_cap") != args.max_reviews for s in summaries.values()):
        parser.error("Existing cohort cap differs; use a separate run directory")
    write_json(
        work / "methodology.json",
        {
            "endpoint": "IUserReviewsService/GetAppReviews/v1",
            "api_key_required": False,
            "review_cap_per_game": args.max_reviews,
            "selection": "latest reviews, all languages, all purchase types",
            "base_request_interval_seconds": args.request_interval,
            "adaptive_rate_policy": "On HTTP 429 slow down, honor Retry-After; recover gradually after 30 successful network requests. No parallel review workers.",
            "target_dataset": str(args.dataset) if args.dataset else "observed metadata frame",
            "game_queue_policy": "Interleave year/popularity cohorts by processed-game coverage; no filtering on positive reviews or playtime",
            "deduplication": "review IDs for pagination; unique authors for aggregates",
            "unit": "minutes",
            "small_sample_flag_below": 20,
            "caveat": "Describes recent reviewers, not all players. The 20-review flag is descriptive, not a statistical power guarantee. Zero reviewer playtime is retained; missing fields are not zero-filled.",
        },
    )
    return run, work, path, summaries


def pending_reviews(args, run, summaries, attempted):
    priority_data = (
        pd.read_parquet(
            args.dataset, columns=["appid", "release_year", "popularity_tier"]
        )
        if args.dataset
        else None
    )
    ids = (
        sorted(priority_data.appid.astype(int).tolist())
        if args.dataset
        else candidate_ids(run)
    )
    random.Random(42).shuffle(ids)

    def complete(appid):
        row = summaries.get(str(appid), {})
        return bool(
            row.get(
                "reviewer_collection_complete",
                row.get("reviewer_history_exhausted", False)
                or row.get("reviewer_reviews_collected", 0) >= args.max_reviews,
            )
        )

    pending = [a for a in ids if not complete(a) and a not in attempted]
    pending = coverage_order(pending, priority_data, summaries)
    return ids, pending


def main(argv=None):
    parser, args = parse_args(argv)
    run, work, path, summaries = prepare_review_run(args, parser)
    client, attempted, failures = Collector(work), set(), 0
    client.configure_review_rate(args.request_interval)
    try:
        with keep_awake():
            while True:
                ids, pending = pending_reviews(args, run, summaries, attempted)
                if not pending:
                    write_json(path, summaries)
                    publish(run, summaries, args.dataset)
                    metadata = (
                        read_json(run / "status.json") if (run / "status.json").exists() else {}
                    )
                    if not args.follow or metadata.get("state") in ("finished", "stopped"):
                        break
                    update_status(
                        work,
                        state="running",
                        activity="waiting_for_metadata",
                        completed=len(summaries),
                    )
                    time.sleep(30)
                    continue
                for appid in pending:
                    attempted.add(appid)
                    try:
                        summaries[str(appid)] = collect_game(client, appid, args.max_reviews)
                        failures = 0
                    except (RuntimeError, KeyError, TypeError) as exc:
                        failures += 1
                        print(f"Review deferred {appid}: {exc}", flush=True)
                    update_status(
                        work,
                        state="running",
                        activity="collecting_reviews",
                        completed=len(summaries),
                        attempted=len(attempted),
                        pending=len(ids) - len(summaries),
                        last_appid=appid,
                    )
                    if len(attempted) % 25 == 0 or len(attempted) == 1:
                        write_json(path, summaries)
                    if len(attempted) % 500 == 0 or len(attempted) == 1:
                        publish(run, summaries, args.dataset)
                    if args.limit is not None and len(attempted) >= args.limit:
                        write_json(path, summaries)
                        publish(run, summaries, args.dataset)
                        update_status(work, state="finished", completed=len(summaries))
                        return
                    if failures >= 3:
                        write_json(path, summaries)
                        update_status(
                            work, state="running", activity="cooldown", retry_in_seconds=120
                        )
                        time.sleep(120)
                        failures = 0
            update_status(work, state="finished", completed=len(summaries))
    except BaseException as exc:
        write_json(path, summaries)
        update_status(work, state="stopped", error=str(exc), completed=len(summaries))
        raise


if __name__ == "__main__":
    main()
