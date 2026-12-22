"""Đọc CSV và tạo bảng phân tích, mỗi dòng là một game."""

import json
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd

from .config import DEFAULT_DATA, ROOT, CONTENT_GENRES, FIRST_YEAR, HIGH_MIN, LAST_YEAR, LOW_MAX, TIERS

LIST_COLUMNS = ["genres", "categories", "languages"]
NUMERIC_COLUMNS = [
    "original_price_usd",
    "price_usd",
    "owners_min",
    "owners_max",
    "positive",
    "negative",
]
BOOLEAN_COLUMNS = ["is_free", "windows", "mac", "linux"]
REQUIRED_COLUMNS = [
    "appid",
    "name",
    "release_date",
    *LIST_COLUMNS,
    *NUMERIC_COLUMNS,
    *BOOLEAN_COLUMNS,
]


def parse_list(value):
    labels = [] if pd.isna(value) else json.loads(value)
    if not isinstance(labels, list) or not all(isinstance(label, str) for label in labels):
        raise ValueError("Genres, categories và languages phải là mảng JSON chứa chuỗi.")
    return labels


def dataset_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def run_signature(data_path):
    """Nhận diện cả dữ liệu và mã phân tích đã tạo ra kết quả."""
    folder = Path(__file__).parent
    code = sha256()
    for path in sorted(folder.rglob("*.py")):
        code.update(path.relative_to(folder).as_posix().encode())
        code.update(path.read_bytes())
    # Mọi lượt đều đối chiếu danh mục. Hai nhật ký chỉ dùng cho bản nộp.
    sources = ["steamspy_catalog.zip"]
    if data_path.resolve() == DEFAULT_DATA.resolve():
        sources.extend(["eligibility_audit.zip", "first_checkpoint.json"])
    raw = {name: dataset_hash(ROOT / "data/raw" / name) for name in sources}
    return {"data_sha256": dataset_hash(data_path), "code_sha256": code.hexdigest(), "raw_sha256": raw}


def load_games(path):
    games = pd.read_csv(path, encoding="utf-8-sig", low_memory=False)
    validate_and_convert(games)
    add_analysis_columns(games)
    return games


def validate_and_convert(games):
    missing = sorted(set(REQUIRED_COLUMNS) - set(games.columns))
    if missing:
        raise ValueError(f"CSV thiếu cột: {', '.join(missing)}")
    games["appid"] = pd.to_numeric(games.appid, errors="raise")
    if not (games.appid.gt(0) & games.appid.mod(1).eq(0)).all():
        raise ValueError("AppID phải là số nguyên dương.")
    if games.empty or games.appid.isna().any() or not games.appid.is_unique:
        raise ValueError("CSV phải có dữ liệu và mỗi AppID phải có đúng một dòng.")

    dates = pd.to_datetime(games.release_date, format="%Y-%m-%d", errors="coerce")
    if dates.isna().any() or not dates.dt.year.between(FIRST_YEAR, LAST_YEAR).all():
        raise ValueError(f"Ngày phát hành phải hợp lệ và thuộc giai đoạn {FIRST_YEAR}–{LAST_YEAR}.")
    games["release_year"] = dates.dt.year
    for column in NUMERIC_COLUMNS:
        games[column] = pd.to_numeric(games[column], errors="raise")
    values = games[NUMERIC_COLUMNS].to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Giá, owners và review phải là số hữu hạn không âm.")
    if (games.owners_min > games.owners_max).any():
        raise ValueError("Cận dưới owners vượt cận trên.")
    for column in BOOLEAN_COLUMNS:
        games[column] = games[column].astype("string").str.lower().map({"true": 1, "false": 0})
    if games.is_free.isna().any():
        raise ValueError("is_free phải xác định được cho mọi game.")

    if "currency" in games and not games.currency.eq("USD").all():
        raise ValueError("Cần quy đổi giá về USD trước khi phân tích.")
    if games.price_usd.gt(games.original_price_usd).any():
        raise ValueError("Giá sau giảm vượt giá niêm yết.")
    if games.is_free.ne(games.original_price_usd.eq(0)).any():
        raise ValueError("Cờ miễn phí không khớp giá niêm yết.")
    for column in LIST_COLUMNS:
        labels = games[column].map(parse_list)
        games[column] = labels.map(lambda items: list(dict.fromkeys(items)))


def add_analysis_columns(games):
    games["content_genres"] = games.genres.map(
        lambda labels: [genre for genre in CONTENT_GENRES if genre in labels]
    )
    games["has_coop"] = games.categories.map(
        lambda labels: int(any("co-op" in label.lower() for label in labels)) if labels else np.nan
    )
    games["has_multiplayer"] = games.categories.map(
        lambda labels: int("Multi-player" in labels) if labels else np.nan
    )
    games["tier"] = np.select(
        [games.owners_max <= LOW_MAX, games.owners_min >= HIGH_MIN],
        [TIERS[0], TIERS[2]],
        default=TIERS[1],
    )
    games["high_popularity"] = (games.tier == TIERS[2]).astype(int)
    games["log_price"] = np.log1p(games.original_price_usd)
    games["total_reviews"] = games.positive + games.negative
    review_count = games.total_reviews.where(games.total_reviews > 0)
    rate = games.positive / review_count
    games["positive_rate"] = rate
