import json
import time
import uuid
from contextlib import contextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUN = ROOT / "data/raw/runs/steam_2016_2025"
DEFAULT_FINAL = ROOT / "data/interim/final/steam_2016_2025"
SUBMITTED_CSV = ROOT / "data/processed/Data.csv"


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
            time.sleep(min(0.05 * 2**attempt, 0.5))


@contextmanager
def temporary_output(path):
    """Chỉ thay tệp đích sau khi ghi thành công."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        yield temp
        replace_with_retry(temp, path)
    finally:
        with suppress(PermissionError):
            temp.unlink(missing_ok=True)


def write_json(path, value):
    with temporary_output(path) as temp:
        temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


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


def csv_value(value):
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return value


def write_csv(frame, path):
    csv = frame.copy()
    for col in csv.select_dtypes(include="object"):
        csv[col] = csv[col].map(csv_value)
    with temporary_output(path) as temp:
        csv.to_csv(temp, index=False, encoding="utf-8-sig")


def export_table(rows, stem):
    frame = pd.DataFrame(rows).copy()
    integers = [
        "appid", "release_year", "game_age_days", "owners_min", "owners_max",
        "positive_reviews", "negative_reviews", "total_reviews", "peak_ccu_yesterday",
        "discount_pct", "metacritic_score",
    ]
    for col in frame.columns.intersection(integers):
        frame[col] = pd.to_numeric(frame[col], errors="raise").astype("Int64")
    write_csv(frame, stem.with_suffix(".csv"))
    with temporary_output(stem.with_suffix(".parquet")) as temp:
        frame.to_parquet(temp, index=False)
    return frame
