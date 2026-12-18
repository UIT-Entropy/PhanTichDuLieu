"""Keyless, cached SteamSpy + Steam Store research collection."""
import argparse
import hashlib
import json
import math
import random
import re
import time
import uuid
from contextlib import contextmanager, redirect_stdout, redirect_stderr
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import pandas as pd
import numpy as np
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[2]
SPY = "https://steamspy.com/api.php"
STORE = "https://store.steampowered.com/api/appdetails"
CORE_COLUMNS = """appid name release_date developers publishers genres categories tags is_free
is_early_access supported_languages windows mac linux metacritic_score header_image
price_usd original_price_usd discount_pct currency owners_range_raw owners_min owners_max
positive_reviews negative_reviews peak_ccu_yesterday avg_playtime_forever_min
median_playtime_forever_min avg_playtime_2weeks_min release_year game_age_days total_reviews
positive_rate wilson_score price_tier popularity_tier crawled_at""".split()


class BudgetExpired(RuntimeError):
    """The overnight worker must export its current data instead of waiting."""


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


def utcnow():
    return datetime.now(timezone.utc).isoformat()


def replace_with_retry(source, target):
    """Windows readers/indexers can briefly hold the destination open."""
    for attempt in range(20):
        try:
            source.replace(target)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(min(0.05 * 2 ** attempt, 0.5))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        replace_with_retry(temp, path)
    finally:
        try:
            temp.unlink(missing_ok=True)
        except PermissionError:
            pass


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def update_status(run_dir, **fields):
    path = run_dir / "status.json"
    try:
        previous = read_json(path) if path.exists() else {}
    except (OSError, ValueError):
        previous = {}
    previous.update(fields, at=utcnow())
    try:
        write_json(path, previous)
    except OSError as exc:
        # Monitoring is optional. Never abort data collection for a locked status.
        print(f"Status write deferred: {exc}", flush=True)
        try:
            write_json(run_dir / "status.latest.json", previous)
        except OSError:
            pass


def number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) and value >= 0 else None
    except (ValueError, TypeError):
        return None


def retry_after_seconds(value):
    numeric = number(value)
    if numeric is not None:
        return numeric
    try:
        stamp = parsedate_to_datetime(value)
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return max(0, stamp.timestamp()-time.time())
    except (ValueError, TypeError, OverflowError):
        return 0


def owners_range(value):
    match = re.fullmatch(r"\s*([\d,]+)\s*\.\.\s*([\d,]+)\s*", str(value))
    if not match:
        return None, None
    low, high = (int(v.replace(",", "")) for v in match.groups())
    return (low, high) if low <= high else (None, None)


def wilson(positive, negative):
    if positive is None or negative is None or positive + negative == 0:
        return None
    n = positive + negative
    p, z = positive / n, 1.959963984540054
    return (p + z*z/(2*n) - z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))) / (1 + z*z/n)


def release_date(data):
    raw = data.get("release_date") or {}
    if raw.get("coming_soon") is not False:
        return None
    for fmt in ("%b %d, %Y", "%d %b, %Y", "%d %b %Y", "%B %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw.get("date", ""), fmt).date()
        except (ValueError, TypeError):
            pass
    return None


def sanitize_engagement(row):
    for field in ("avg_playtime_forever_min", "median_playtime_forever_min", "avg_playtime_2weeks_min"):
        raw = row.get(field + "_raw", row.get(field))
        row[field + "_raw"] = raw
        row[field + "_status"] = "missing" if raw is None else "source_zero_unverified" if raw == 0 else "reported_nonzero"
        row[field] = None if raw == 0 else raw
    ccu = row.get("peak_ccu_yesterday")
    row["peak_ccu_yesterday_status"] = "missing" if ccu is None else "source_zero_reported" if ccu == 0 else "reported_nonzero"
    return row


def normalize(appid, store, spy, store_at, spy_at, snapshot_date):
    date = release_date(store)
    platforms = store.get("platforms") or {}
    genres = [g["description"] for g in store.get("genres", []) if g.get("description")]
    categories = [g["description"] for g in store.get("categories", []) if g.get("description")]
    tags = list(spy.get("tags") or {})
    free = store.get("is_free") if isinstance(store.get("is_free"), bool) else None
    price = store.get("price_overview") or {}
    currency = price.get("currency")
    final = number(price.get("final")) if currency == "USD" else None
    initial = number(price.get("initial")) if currency == "USD" else None
    positive, negative = number(spy.get("positive")), number(spy.get("negative"))
    total = positive + negative if positive is not None and negative is not None else None
    low, high = owners_range(spy.get("owners"))
    languages = BeautifulSoup(store.get("supported_languages") or "", "html.parser").get_text(" ")
    languages = languages.split("* languages with full audio support")[0]
    row = dict.fromkeys(CORE_COLUMNS)
    row.update(
        appid=int(appid), name=store.get("name"), release_date=date.isoformat() if date else None,
        developers=store.get("developers") or [], publishers=store.get("publishers") or [],
        genres=genres, categories=categories, tags=tags, is_free=free,
        is_early_access="Early Access" in genres or "Early Access" in tags,
        supported_languages=[v.strip().replace("*", "").strip() for v in languages.split(",") if v.strip()],
        windows=platforms.get("windows"), mac=platforms.get("mac"), linux=platforms.get("linux"),
        metacritic_score=(store.get("metacritic") or {}).get("score"), header_image=store.get("header_image"),
        price_usd=0.0 if free is True else final / 100 if final is not None else None,
        original_price_usd=0.0 if free is True else initial / 100 if initial is not None else None,
        discount_pct=number(price.get("discount_percent")), currency=currency or ("USD" if free is True else None),
        owners_range_raw=spy.get("owners"), owners_min=low, owners_max=high,
        positive_reviews=positive, negative_reviews=negative,
        peak_ccu_yesterday=number(spy.get("ccu")), avg_playtime_forever_min=number(spy.get("average_forever")),
        median_playtime_forever_min=number(spy.get("median_forever")), avg_playtime_2weeks_min=number(spy.get("average_2weeks")),
        release_year=date.year if date else None,
        game_age_days=(datetime.fromisoformat(snapshot_date).date() - date).days if date else None,
        total_reviews=total, positive_rate=positive / total if total else None,
        wilson_score=wilson(positive, negative), crawled_at=max(store_at, spy_at),
        snapshot_date=snapshot_date, store_fetched_at=store_at, steamspy_fetched_at=spy_at,
        product_type=store.get("type"), price_missing=free is not True and final is None,
        reviews_missing=total is None, owners_missing=low is None,
        has_multiplayer="Multi-player" in categories,
        has_coop=any("co-op" in c.lower() for c in categories),
    )
    # Source-wide zero playtime is not evidence of actual zero engagement.
    # Preserve original measurements; expose uncertainty instead of inventing data.
    return sanitize_engagement(row)


class Collector:
    def __init__(self, run_dir):
        self.run_dir = run_dir
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "SteamAcademicDataset/1.0 (cached research snapshot)"
        self.last = {}
        self.rate_path = run_dir / "rate_limits.json"
        self.wall_last = read_json(self.rate_path) if self.rate_path.exists() else {}
        self.deadline = None
        self.review_base_interval = 5.0
        self.review_interval = 5.0
        self.review_success_streak = 0
        self.review_network_requests = 0
        self.review_rate_limited = 0
        self.review_rate_path = run_dir / "review_rate.json"

    def configure_review_rate(self, interval):
        self.review_base_interval = float(interval)
        state = read_json(self.review_rate_path) if self.review_rate_path.exists() else {}
        self.review_interval = max(self.review_base_interval, state.get("effective_interval_seconds", self.review_base_interval))
        self.review_success_streak = state.get("success_streak", 0)
        self.review_network_requests = state.get("network_requests", 0)
        self.review_rate_limited = state.get("http_429_count", 0)
        self.save_review_rate()

    def save_review_rate(self):
        write_json(self.review_rate_path, {"base_interval_seconds":self.review_base_interval,
            "effective_interval_seconds":self.review_interval, "success_streak":self.review_success_streak,
            "network_requests":self.review_network_requests, "http_429_count":self.review_rate_limited, "at":utcnow()})

    def review_response(self, rate_limited=False, success=False):
        if rate_limited:
            self.review_rate_limited += 1
            self.review_interval = min(30.0, max(5.0, self.review_interval * 2))
            self.review_success_streak = 0
        elif success:
            self.review_success_streak += 1
            if self.review_success_streak >= 30:
                self.review_interval = max(self.review_base_interval, self.review_interval * 0.8)
                self.review_success_streak = 0
        self.save_review_rate()

    def wait(self, seconds):
        if self.deadline is not None:
            remaining = self.deadline - time.time()
            if remaining <= 0 or seconds >= remaining:
                raise BudgetExpired("Time budget reached; exporting collected data")
        time.sleep(seconds)

    def fetch(self, kind, identity, params):
        path = self.run_dir / "cache" / kind / f"{identity}.json"
        if path.exists():
            return read_json(path)
        url = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/" if kind == "reviews" else STORE if kind == "store" else SPY
        bucket = "reviews" if kind == "reviews" else "store" if kind == "store" else "spy"
        interval = 5.0 if kind == "reviews" else 60.5 if kind == "catalog" else 1.1 if kind == "spy" else 1.6
        attempts = 10 if kind == "catalog" else 3 if kind in ("store", "reviews") else 5
        for attempt in range(attempts):
            if kind == "reviews":
                interval = self.review_interval
            self.wait(max(0, interval - (time.time() - self.wall_last.get(bucket, 0))))
            self.last[bucket] = time.monotonic()
            self.wall_last[bucket] = time.time()
            write_json(self.rate_path, self.wall_last)
            response = None
            try:
                timeout = (8, 25)
                if self.deadline is not None:
                    remaining = self.deadline - time.time()
                    if remaining < 1:
                        raise BudgetExpired("Phase deadline reached")
                    timeout = (min(8, remaining / 2), min(25, remaining / 2))
                if kind == "reviews":
                    self.review_network_requests += 1
                response = self.session.get(url, params=params, timeout=timeout)
                response.raise_for_status()
                if not response.text.lstrip().startswith(("{", "[")):
                    preview = " ".join(response.text[:200].split())
                    raise ValueError(f"Non-JSON API response (HTTP {response.status_code}): {preview!r}")
                payload = response.json()
                if kind == "catalog" and payload == []:
                    payload = {}
                if not isinstance(payload, dict):
                    raise ValueError("Expected JSON object")
                if kind == "reviews":
                    data = payload.get("response", payload)
                    # Steam's protobuf JSON omits empty repeated fields.
                    if isinstance(data, dict) and "reviews" not in data and (data.get("query_summary") or {}).get("num_reviews") == 0:
                        data["reviews"] = []
                    if not isinstance(data, dict) or not isinstance(data.get("reviews"), list):
                        raise ValueError("Missing reviews response; not a valid empty review page")
                if kind == "store" and (str(identity) not in payload or not isinstance(payload[str(identity)], dict)):
                    raise ValueError("Missing appdetails envelope")
                if kind == "spy" and int(payload.get("appid", -1)) != int(identity):
                    raise ValueError("SteamSpy appid mismatch/hidden data")
                if kind == "catalog" and any(not isinstance(v, dict) or "appid" not in v for v in payload.values()):
                    raise ValueError("Invalid catalog page")
                if kind == "store" and payload[str(identity)].get("success") is not True:
                    # Unavailable/delisted/region-restricted apps are not a
                    # transient HTTP error. Audit once, retry on a later run.
                    return {"fetched_at": utcnow(), "params": params, "data": payload}
                result = {"fetched_at": utcnow(), "params": params, "data": payload}
                write_json(path, result)
                if kind == "reviews":
                    self.review_response(success=True)
                update_status(self.run_dir, state="running", source=kind,
                              activity="fetching", last_success_id=identity,
                              error=None, retry_in_seconds=0)
                return result
            except (requests.RequestException, ValueError) as exc:
                if kind == "reviews" and response is not None and response.status_code == 429:
                    self.review_response(rate_limited=True)
                if isinstance(exc, requests.RequestException):
                    # Discard pooled connections after a reset or timeout.
                    headers = dict(self.session.headers)
                    self.session.close()
                    self.session = requests.Session()
                    self.session.headers.update(headers)
                if attempt == attempts - 1:
                    with (self.run_dir / "errors.jsonl").open("a", encoding="utf-8") as f:
                        f.write(json.dumps({"at": utcnow(), "source": kind, "id": identity, "error": str(exc)}) + "\n")
                    raise RuntimeError(f"{kind}/{identity}: {exc}") from exc
                retry_after = retry_after_seconds(response.headers.get("Retry-After")) if response is not None else 0
                base_delay = 3 if kind == "store" else 5 if kind == "reviews" else 30
                if response is not None and response.status_code in (429, 503):
                    base_delay = 60
                delay = max(interval, min(base_delay * 2 ** attempt, 300), retry_after or 0)
                print(f"Retry {kind}/{identity} {attempt+1}/{attempts}: {exc}; waiting {delay:.0f}s", flush=True)
                update_status(self.run_dir, state="running", activity="retrying_request",
                              source=kind, id=identity, attempt=attempt+1,
                              retry_in_seconds=delay, error=str(exc))
                self.wait(delay)

    def discover(self, max_pages=None):
        games, fingerprints, page = {}, set(), 0
        while max_pages is None or page < max_pages:
            result = self.fetch("catalog", page, {"request": "all", "page": page})
            payload = result["data"]
            if not payload:
                write_json(self.run_dir / "catalog.json", games)
                write_json(self.run_dir / "catalog_manifest.json", {"complete": True, "pages": page, "apps": len(games)})
                return
            fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
            if fingerprint in fingerprints or not set(payload).difference(games):
                raise RuntimeError("Repeated/non-advancing page; refusing to declare frame complete")
            fingerprints.add(fingerprint)
            for value in payload.values():
                if int(value["appid"]) != 999999:
                    games[str(value["appid"])] = {**value, "_fetched_at": result["fetched_at"]}
            page += 1
            write_json(self.run_dir / "catalog.json", games)
            write_json(self.run_dir / "catalog_manifest.json", {"complete": False, "pages": page, "apps": len(games)})
            print(f"Catalog: {page} pages, {len(games)} apps", flush=True)
            write_json(self.run_dir / "status.json", {"state": "running", "stage": "discover", "pages": page, "apps": len(games), "at": utcnow()})


def export_table(rows, stem):
    frame = pd.DataFrame(rows)
    # Parquet list columns become numpy arrays when read by pandas.
    # Convert back before CSV encoding, or lists silently become Python reprs.
    for col in [c for c in frame if pd.api.types.is_object_dtype(frame[c].dtype)]:
        frame[col] = frame[col].map(lambda value: value.tolist() if isinstance(value, np.ndarray) else value)
    for col in ("appid", "release_year", "game_age_days", "owners_min", "owners_max",
                "positive_reviews", "negative_reviews", "total_reviews", "peak_ccu_yesterday",
                "discount_pct", "metacritic_score", "stratum_population_size", "stratum_sample_size", "random_seed"):
        if col in frame:
            frame[col] = pd.to_numeric(frame[col], errors="raise").astype("Int64")
    stem.parent.mkdir(parents=True, exist_ok=True)
    csv_frame = frame.copy()
    for col in frame:
        if frame[col].map(lambda v: isinstance(v, (list, dict))).any():
            csv_frame[col] = frame[col].map(lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v)
    for suffix, action in [(".csv", lambda p: csv_frame.to_csv(p, index=False, encoding="utf-8-sig")),
                           (".parquet", lambda p: frame.to_parquet(p, index=False))]:
        target = stem.with_suffix(suffix)
        temp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        action(temp)
        replace_with_retry(temp, target)
    return frame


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
