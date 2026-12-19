import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import numpy as np


ROOT = Path(__file__).resolve().parents[1]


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


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temp.write_text(
            json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
        )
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


def export_table(rows, stem):
    frame = pd.DataFrame(rows)
    # Parquet list columns become numpy arrays when read by pandas.
    # Convert back before CSV encoding, or lists silently become Python reprs.
    for col in [c for c in frame if pd.api.types.is_object_dtype(frame[c].dtype)]:
        frame[col] = frame[col].map(
            lambda value: value.tolist() if isinstance(value, np.ndarray) else value
        )
    for col in (
        "appid",
        "release_year",
        "game_age_days",
        "owners_min",
        "owners_max",
        "positive_reviews",
        "negative_reviews",
        "total_reviews",
        "peak_ccu_yesterday",
        "discount_pct",
        "metacritic_score",
        "stratum_population_size",
        "stratum_sample_size",
        "random_seed",
    ):
        if col in frame:
            frame[col] = pd.to_numeric(frame[col], errors="raise").astype("Int64")
    stem.parent.mkdir(parents=True, exist_ok=True)
    csv_frame = frame.copy()
    for col in frame:
        if frame[col].map(lambda v: isinstance(v, (list, dict))).any():
            csv_frame[col] = frame[col].map(
                lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
            )
    for suffix, action in [
        (".csv", lambda p: csv_frame.to_csv(p, index=False, encoding="utf-8-sig")),
        (".parquet", lambda p: frame.to_parquet(p, index=False)),
    ]:
        target = stem.with_suffix(suffix)
        temp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        action(temp)
        replace_with_retry(temp, target)
    return frame
