"""Ghép ảnh dashboard bằng Matplotlib và xuất dữ liệu cho Studio và workbook."""

import argparse
import json
from pathlib import Path

import pandas as pd

from .plots.boards import export_boards
from .data import dataset_hash, load_games
from .config import (
    CONTENT_GENRES,
    DEFAULT_DATA,
    DEFAULT_OUTPUT,
    FIRST_YEAR,
    LAST_YEAR,
    MARKET_START_YEAR,
    MIN_GENRE_GAMES,
    ROOT,
    TIERS,
)

DEFAULT_DASHBOARD = ROOT / "dashboard" / "data.js"


def load_table(results, name):
    return json.loads(pd.read_csv(results / f"{name}.csv").to_json(orient="records"))


def dashboard_games(games):
    rows = []
    weekdays = pd.to_datetime(games.release_date).dt.dayofweek
    for game, weekday in zip(games.itertuples(), weekdays):
        rows.append(
            {
                "id": game.appid,
                "name": game.name,
                "year": game.release_year,
                "weekday": weekday,
                "tier": TIERS.index(game.tier),
                "free": bool(game.is_free),
                "usd": game.original_price_usd,
                "reviews": game.total_reviews,
                "ownersMin": game.owners_min,
                "ownersMax": game.owners_max,
                "coop": None if pd.isna(game.has_coop) else int(game.has_coop),
                "multiplayer": None if pd.isna(game.has_multiplayer) else int(game.has_multiplayer),
                "positiveRate": None
                if pd.isna(game.positive_rate)
                else round(game.positive_rate, 4),
                "genres": [CONTENT_GENRES.index(genre) for genre in game.content_genres],
            }
        )
    return rows


def export_dashboard(data_path=DEFAULT_DATA, results=DEFAULT_OUTPUT, output=DEFAULT_DASHBOARD, *, games=None):
    run_info = results / "run_info.json"
    if not run_info.exists():
        raise ValueError("Chạy pipeline đến khi hoàn tất trước khi xuất dashboard.")
    if json.loads(run_info.read_text(encoding="utf-8"))["data_sha256"] != dataset_hash(data_path):
        raise ValueError("CSV và thư mục kết quả khác lần chạy. Kiểm tra --data và --results.")

    if games is None:
        games = load_games(data_path)
    export_boards(results, output.parent / "figures")
    payload = {
        "settings": {
            "firstYear": FIRST_YEAR,
            "lastYear": LAST_YEAR,
            "marketStartYear": MARKET_START_YEAR,
            "minGenreGames": MIN_GENRE_GAMES,
        },
        "genres": CONTENT_GENRES,
        "games": dashboard_games(games),
        "model": json.loads((results / "studio_model.json").read_text(encoding="utf-8")),
        "eligibility": load_table(results, "eligibility") if data_path.resolve() == DEFAULT_DATA.resolve() else [],
        "inputSummary": load_table(results, "input_summary")[0],
        "inputFields": load_table(results, "input_fields"),
        "requiredFields": load_table(results, "required_fields") if data_path.resolve() == DEFAULT_DATA.resolve() else [],
        "quality": load_table(results, "quality"),
        "sampleFlow": load_table(results, "sample_flow"),
        "periods": load_table(results, "release_period"),
        "languages": load_table(results, "localization"),
        "languageTotal": load_table(results, "localization_total"),
        "odds": load_table(results, "context_odds"),
        "comparison": load_table(results, "test_comparison")[0],
        "ablation": load_table(results, "ablation"),
        "cv": load_table(results, "cv_summary"),
        "folds": load_table(results, "cv_folds"),
        "studio": load_table(results, "studio_metrics")[0],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    script = "const steamData = " + json.dumps(
        payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )
    output.write_text(script + ";\n", encoding="utf-8")
    print(f"Created {output.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--results", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_DASHBOARD)
    args = parser.parse_args()
    export_dashboard(args.data, args.results, args.output)


if __name__ == "__main__":
    main()
