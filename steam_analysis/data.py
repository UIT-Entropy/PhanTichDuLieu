"""Đọc CSV và tạo bảng phân tích, mỗi dòng là một game."""

import json
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "data" / "Data.csv"
DEFAULT_OUTPUT = ROOT / "outputs" / "steam_analysis"
FIRST_YEAR, LAST_YEAR = 2016, 2025
VALIDATION_YEAR = 2023
MARKET_START_YEAR = 2022
MIN_GENRE_GAMES = 100
ALL_LANGUAGES_MIN = 100
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

TIERS = ["Low", "Medium", "High"]
CONTENT_GENRES = [
    "Action", "Adventure", "Casual", "Indie", "Massively Multiplayer",
    "Racing", "RPG", "Simulation", "Sports", "Strategy", "Education",
]
LIST_COLUMNS = ["genres", "categories", "languages"]
NUMERIC_COLUMNS = [
    "original_price_usd", "price_usd", "owners_min", "owners_max", "positive", "negative",
]
BOOLEAN_COLUMNS = ["is_free", "windows", "mac", "linux"]
REQUIRED_COLUMNS = [
    "appid", "name", "release_date", *LIST_COLUMNS, *NUMERIC_COLUMNS, *BOOLEAN_COLUMNS,
]


def parse_list(value):
    labels = [] if pd.isna(value) else json.loads(value)
    if not isinstance(labels, list) or not all(isinstance(label, str) for label in labels):
        raise ValueError("Genres, categories và languages phải là mảng JSON chứa chuỗi.")
    return labels


def dataset_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def load_games(path):
    games = pd.read_csv(path, encoding="utf-8-sig", low_memory=False)
    validate_and_convert(games)
    add_analysis_columns(games)
    return games


def validate_and_convert(games):
    missing = sorted(set(REQUIRED_COLUMNS) - set(games.columns))
    if missing:
        raise ValueError(f"CSV thiếu cột: {', '.join(missing)}")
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

    for column in LIST_COLUMNS:
        games[column] = games[column].map(parse_list)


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
    games["release_weekday"] = pd.to_datetime(games.release_date).dt.day_name()
    games["n_languages"] = games.languages.map(len)
    # Steam lets developers tick every language; 102-103 declared languages
    # is the full list, not real localisation.
    games["all_languages_declared"] = games.n_languages.ge(ALL_LANGUAGES_MIN).astype(int)
    games["tier"] = np.select(
        [games.owners_max <= 20_000, games.owners_min >= 100_000],
        ["Low", "High"], default="Medium",
    )
    games["high_popularity"] = (games.tier == "High").astype(int)
    games["log_price"] = np.log1p(games.original_price_usd)
    games["total_reviews"] = games.positive + games.negative
    review_count = games.total_reviews.where(games.total_reviews > 0)
    rate = games.positive / review_count
    z = 1.96
    adjustment = z**2 / review_count
    games["positive_rate"] = rate
    games["wilson"] = (
        rate + adjustment / 2 - z * np.sqrt(rate * (1 - rate) / review_count + z**2 / (4 * review_count**2))
    ) / (1 + adjustment)


def split_by_year(games):
    return (
        games.loc[games.release_year < VALIDATION_YEAR],
        games.loc[games.release_year == VALIDATION_YEAR],
        games.loc[games.release_year > VALIDATION_YEAR],
    )