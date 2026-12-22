"""Các mốc của bộ dữ liệu, quy tắc gán nhãn và cấu hình dùng chung."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "data" / "processed" / "Data.csv"
DEFAULT_OUTPUT = ROOT / "outputs" / "steam_analysis"
FIRST_YEAR, LAST_YEAR = 2016, 2025
MARKET_START_YEAR = 2022
MIN_GENRE_GAMES = 100

TIERS = ["Low", "Medium", "High"]
CONTENT_GENRES = [
    "Action",
    "Adventure",
    "Casual",
    "Indie",
    "Massively Multiplayer",
    "Racing",
    "RPG",
    "Simulation",
    "Sports",
    "Strategy",
    "Education",
]

LOW_MAX = 20_000
HIGH_MIN = 100_000
CV_START = 2020
TEST_START = 2024
SEED = 42
K_VALUES = (5, 15, 31, 61)
FIXED_K = 5
FIXED_TREES = 100
FIXED_EPOCHS = 10
PRICE_CUTOFF = 10
MIN_HIGH_FOR_CHART = 30
