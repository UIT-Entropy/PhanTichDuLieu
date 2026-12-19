"""Read-only terminal progress for the review crawler. No API calls or worker control."""

import argparse
import ctypes
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = timezone(timedelta(hours=7))


class JsonCache:
    def __init__(self):
        self.values = {}

    def read(self, path):
        try:
            stamp = path.stat().st_mtime_ns
            if path in self.values and self.values[path][0] == stamp:
                return self.values[path][1]
            value = json.loads(path.read_text(encoding="utf-8"))
            self.values[path] = stamp, value
            return value
        except (OSError, ValueError):
            return self.values.get(path, (None, {}))[1]


def process_alive(pid, pid_file_time=None):
    if not pid or pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return None
    # os.kill(pid, 0) is unsafe for this purpose on Windows; only query the handle.
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return None if ctypes.get_last_error() == 5 else False
    try:
        code = wintypes.DWORD()
        if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
            return None
        if code.value != 259:
            return False
        # Guard against a recycled PID referring to a newly started process.
        if pid_file_time is not None:
            kernel.GetProcessTimes.argtypes = [
                wintypes.HANDLE,
                *([ctypes.POINTER(wintypes.FILETIME)] * 4),
            ]
            created, ended, cpu_kernel, cpu_user = [wintypes.FILETIME() for _ in range(4)]
            if kernel.GetProcessTimes(
                handle,
                ctypes.byref(created),
                ctypes.byref(ended),
                ctypes.byref(cpu_kernel),
                ctypes.byref(cpu_user),
            ):
                started = (
                    (created.dwHighDateTime << 32) + created.dwLowDateTime
                ) / 10_000_000 - 11_644_473_600
                if started > pid_file_time + 2:
                    return False
        return True
    finally:
        kernel.CloseHandle(handle)


def parse_time(value):
    try:
        value = datetime.fromisoformat(value)
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
    except (TypeError, ValueError):
        return None


def snapshot(run, csv_path, cache=None, now=None, probe=process_alive):
    cache = cache or JsonCache()
    now = now or datetime.now(timezone.utc)
    work = run / "reviewer_playtime"
    status, rate = cache.read(work / "status.json"), cache.read(work / "review_rate.json")
    summaries = cache.read(work / "summaries.json")
    plan = cache.read(run / "backfill" / "plan.json")
    total = len(plan.get("appids", [])) or status.get("completed", 0) + status.get("pending", 0)
    try:
        pid_path = work / "worker.pid"
        pid = int(pid_path.read_text().strip())
        alive = probe(pid, pid_path.stat().st_mtime)
    except (OSError, ValueError):
        pid, alive = None, None
    completed = 0
    with_playtime = 0
    n20 = 0
    recent = []
    for row in summaries.values():
        done = bool(
            row.get(
                "reviewer_collection_complete",
                row.get("reviewer_history_exhausted", False)
                or row.get("reviewer_reviews_collected", 0) >= row.get("reviewer_review_cap", 200),
            )
        )
        completed += done
        with_playtime += row.get("reviewer_playtime_sample_size", 0) > 0
        n20 += row.get("reviewer_playtime_sample_size", 0) >= 20
        stamp = parse_time(row.get("reviewer_crawled_at"))
        if done and stamp and now - timedelta(hours=1) <= stamp <= now:
            recent.append(stamp)
    elapsed = (now - min(recent)).total_seconds() if recent else 0
    speed = len(recent) * 3600 / elapsed if len(recent) >= 30 and elapsed >= 120 else None
    remaining = max(0, total - completed) if total else None
    heartbeat = parse_time(status.get("at"))
    heartbeat_age = max(0, (now - heartbeat).total_seconds()) if heartbeat else None
    if status.get("state") == "finished" and alive is not True:
        state = "FINISHED"
    elif alive is False:
        state = "STOPPED (status file may be stale)"
    elif alive is True:
        state = "RUNNING" + (
            " - heartbeat stale" if heartbeat_age is not None and heartbeat_age > 300 else ""
        )
    else:
        state = "UNKNOWN (worker PID could not be verified)"
    csv_stamp = (
        datetime.fromtimestamp(csv_path.stat().st_mtime, timezone.utc).astimezone(LOCAL).isoformat()
        if csv_path.exists()
        else None
    )
    return {
        "checked_at": now.astimezone(LOCAL).isoformat(),
        "worker": state,
        "pid": pid,
        "activity": status.get("activity", "unknown"),
        "heartbeat_age_seconds": round(heartbeat_age) if heartbeat_age is not None else None,
        "total_games": total,
        "completed_saved": completed,
        "saved_summaries": len(summaries),
        "live_processed": status.get("completed"),
        "remaining_saved": remaining,
        "percent_complete": round(100 * completed / total, 1) if total else None,
        "games_with_playtime_saved": with_playtime,
        "games_with_20_samples_saved": n20,
        "recent_games_per_hour": round(speed) if speed else None,
        "estimated_hours_remaining": round(remaining / speed, 1)
        if remaining is not None and speed and alive is True
        else None,
        "request_interval_seconds": rate.get("effective_interval_seconds"),
        "http_429_count": rate.get("http_429_count", 0),
        "retry_in_seconds": status.get("retry_in_seconds", 0),
        "last_error": status.get("error"),
        "csv": str(csv_path),
        "csv_updated_local": csv_stamp,
    }


def render(data):
    number = lambda value: f"{value:,}" if value is not None else "--"
    percent = data["percent_complete"]
    filled = min(30, round(30 * percent / 100)) if percent is not None else 0
    speed = data["recent_games_per_hour"]
    eta = data["estimated_hours_remaining"]
    lines = [
        f"Steam crawler progress | {data['checked_at'][:19].replace('T', ' ')} (UTC+7)",
        f"Worker: {data['worker']} | PID: {data['pid'] or '--'} | Activity: {data['activity']}",
        f"[{'#' * filled}{'-' * (30 - filled)}] {percent if percent is not None else '--'}%",
        f"Completed (saved): {number(data['completed_saved'])} / {number(data['total_games'])}",
        f"Remaining (saved): {number(data['remaining_saved'])} | Live processed: {number(data['live_processed'])}",
        f"With playtime: {number(data['games_with_playtime_saved'])} | >=20 samples: {number(data['games_with_20_samples_saved'])}",
        f"Recent speed: {number(speed)} games/hour | ETA: {eta if eta is not None else '--'} hours (estimate)",
        f"Request interval: {data['request_interval_seconds']}s | HTTP 429: {data['http_429_count']} | Heartbeat age: {data['heartbeat_age_seconds']}s",
        f"CSV updated: {data['csv_updated_local'] or '--'}",
        f"CSV: {data['csv']}",
    ]
    if data["last_error"]:
        lines.append(f"Last request error: {data['last_error']}")
    lines.append(
        "Saved counts can lag live progress by up to one checkpoint; ETA varies with API/pauses. Ctrl+C stops this monitor only."
    )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=ROOT / "data/research/steam_2016_2025")
    parser.add_argument("--csv", type=Path, default=ROOT / "data/SteamGames_insight_ready.csv")
    parser.add_argument(
        "--watch", action="store_true", help="Refresh continuously; Ctrl+C exits monitor only"
    )
    parser.add_argument("--interval", type=float, default=5, help="Refresh interval in seconds")
    parser.add_argument("--json", action="store_true", help="Machine-readable snapshot")
    args = parser.parse_args()
    if not 1 <= args.interval <= 3600:
        parser.error("--interval must be between 1 and 3600 seconds")
    cache = JsonCache()
    try:
        while True:
            data = snapshot(args.run_dir.resolve(), args.csv.resolve(), cache)
            if args.watch and not args.json and sys.stdout.isatty():
                print("\033[2J\033[H", end="")
            print(json.dumps(data, ensure_ascii=False) if args.json else render(data), flush=True)
            if not args.watch:
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nMonitor closed. Crawler unchanged.")


if __name__ == "__main__":
    main()
