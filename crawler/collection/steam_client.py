import hashlib
import json
import time
from datetime import timezone
from email.utils import parsedate_to_datetime
import requests
from crawler.collection.game_record import number
from crawler.runtime.storage import read_json, update_status, utcnow, write_json


SPY = "https://steamspy.com/api.php"


STORE = "https://store.steampowered.com/api/appdetails"


class BudgetExpired(RuntimeError):
    """The overnight worker must export its current data instead of waiting."""


def retry_after_seconds(value):
    numeric = number(value)
    if numeric is not None:
        return numeric
    try:
        stamp = parsedate_to_datetime(value)
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return max(0, stamp.timestamp() - time.time())
    except (ValueError, TypeError, OverflowError):
        return 0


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
        self.review_interval = max(
            self.review_base_interval,
            state.get("effective_interval_seconds", self.review_base_interval),
        )
        self.review_success_streak = state.get("success_streak", 0)
        self.review_network_requests = state.get("network_requests", 0)
        self.review_rate_limited = state.get("http_429_count", 0)
        self.save_review_rate()

    def save_review_rate(self):
        write_json(
            self.review_rate_path,
            {
                "base_interval_seconds": self.review_base_interval,
                "effective_interval_seconds": self.review_interval,
                "success_streak": self.review_success_streak,
                "network_requests": self.review_network_requests,
                "http_429_count": self.review_rate_limited,
                "at": utcnow(),
            },
        )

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
        url = (
            "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/"
            if kind == "reviews"
            else STORE
            if kind == "store"
            else SPY
        )
        bucket = "reviews" if kind == "reviews" else "store" if kind == "store" else "spy"
        interval = (
            5.0
            if kind == "reviews"
            else 60.5
            if kind == "catalog"
            else 1.1
            if kind == "spy"
            else 1.6
        )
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
                    raise ValueError(
                        f"Non-JSON API response (HTTP {response.status_code}): {preview!r}"
                    )
                payload = response.json()
                if kind == "catalog" and payload == []:
                    payload = {}
                if not isinstance(payload, dict):
                    raise ValueError("Expected JSON object")
                if kind == "reviews":
                    data = payload.get("response", payload)
                    # Steam's protobuf JSON omits empty repeated fields.
                    if (
                        isinstance(data, dict)
                        and "reviews" not in data
                        and (data.get("query_summary") or {}).get("num_reviews") == 0
                    ):
                        data["reviews"] = []
                    if not isinstance(data, dict) or not isinstance(data.get("reviews"), list):
                        raise ValueError("Missing reviews response; not a valid empty review page")
                if kind == "store" and (
                    str(identity) not in payload or not isinstance(payload[str(identity)], dict)
                ):
                    raise ValueError("Missing appdetails envelope")
                if kind == "spy" and int(payload.get("appid", -1)) != int(identity):
                    raise ValueError("SteamSpy appid mismatch/hidden data")
                if kind == "catalog" and any(
                    not isinstance(v, dict) or "appid" not in v for v in payload.values()
                ):
                    raise ValueError("Invalid catalog page")
                if kind == "store" and payload[str(identity)].get("success") is not True:
                    # Unavailable/delisted/region-restricted apps are not a
                    # transient HTTP error. Audit once, retry on a later run.
                    return {"fetched_at": utcnow(), "params": params, "data": payload}
                result = {"fetched_at": utcnow(), "params": params, "data": payload}
                write_json(path, result)
                if kind == "reviews":
                    self.review_response(success=True)
                update_status(
                    self.run_dir,
                    state="running",
                    source=kind,
                    activity="fetching",
                    last_success_id=identity,
                    error=None,
                    retry_in_seconds=0,
                )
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
                        f.write(
                            json.dumps(
                                {"at": utcnow(), "source": kind, "id": identity, "error": str(exc)}
                            )
                            + "\n"
                        )
                    raise RuntimeError(f"{kind}/{identity}: {exc}") from exc
                retry_after = (
                    retry_after_seconds(response.headers.get("Retry-After"))
                    if response is not None
                    else 0
                )
                base_delay = 3 if kind == "store" else 5 if kind == "reviews" else 30
                if response is not None and response.status_code in (429, 503):
                    base_delay = 60
                delay = max(interval, min(base_delay * 2**attempt, 300), retry_after or 0)
                print(
                    f"Retry {kind}/{identity} {attempt + 1}/{attempts}: {exc}; waiting {delay:.0f}s",
                    flush=True,
                )
                update_status(
                    self.run_dir,
                    state="running",
                    activity="retrying_request",
                    source=kind,
                    id=identity,
                    attempt=attempt + 1,
                    retry_in_seconds=delay,
                    error=str(exc),
                )
                self.wait(delay)

    def discover(self, max_pages=None):
        games, fingerprints, page = {}, set(), 0
        while max_pages is None or page < max_pages:
            result = self.fetch("catalog", page, {"request": "all", "page": page})
            payload = result["data"]
            if not payload:
                write_json(self.run_dir / "catalog.json", games)
                write_json(
                    self.run_dir / "catalog_manifest.json",
                    {"complete": True, "pages": page, "apps": len(games)},
                )
                return
            fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
            if fingerprint in fingerprints or not set(payload).difference(games):
                raise RuntimeError(
                    "Repeated/non-advancing page; refusing to declare frame complete"
                )
            fingerprints.add(fingerprint)
            for value in payload.values():
                if int(value["appid"]) != 999999:
                    games[str(value["appid"])] = {**value, "_fetched_at": result["fetched_at"]}
            page += 1
            write_json(self.run_dir / "catalog.json", games)
            write_json(
                self.run_dir / "catalog_manifest.json",
                {"complete": False, "pages": page, "apps": len(games)},
            )
            print(f"Catalog: {page} pages, {len(games)} apps", flush=True)
            write_json(
                self.run_dir / "status.json",
                {
                    "state": "running",
                    "stage": "discover",
                    "pages": page,
                    "apps": len(games),
                    "at": utcnow(),
                },
            )
