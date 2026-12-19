import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from finalize_dataset import core_reasons, finalize, recover_review_summaries
from game_record import normalize
from storage import write_json


def test_core_keeps_zero_review_free_games_and_rejects_missing_price():
    row = {
        "name": "Game",
        "release_date": "2020-01-01",
        "is_free": True,
        "price_usd": 0,
        "currency": "USD",
        "owners_min": 0,
        "owners_max": 20000,
        "positive_reviews": 0,
        "negative_reviews": 0,
        "genres": ["Indie"],
    }
    assert core_reasons(row) == []
    assert core_reasons({**row, "is_free": False, "price_usd": None}) == ["missing_price_usd"]


def test_finalization_is_offline_and_preserves_all_and_core(tmp_path, monkeypatch):
    import requests

    monkeypatch.setattr(
        requests.Session,
        "get",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("Network not permitted")),
    )
    run, output = tmp_path / "run", tmp_path / "final"
    store = {
        "name": "Game",
        "type": "game",
        "is_free": True,
        "release_date": {"coming_soon": False, "date": "Jan 1, 2020"},
        "genres": [{"description": "Indie"}],
    }
    spy = {
        "appid": 1,
        "owners": "0 .. 20,000",
        "positive": 0,
        "negative": 0,
        "average_forever": 0,
        "ccu": 0,
        "_fetched_at": "2026-01-01T00:00:00+00:00",
    }
    config = {
        "start_year": 2016,
        "end_year": 2025,
        "snapshot_date": "2026-01-01",
        "seed": 42,
        "quotas": {"high": 150, "medium": 200, "low": 250},
        "budget_usd": 10,
        "mid_usd": 30,
    }
    row = normalize(1, store, spy, spy["_fetched_at"], spy["_fetched_at"], config["snapshot_date"])
    write_json(run / "run_config.json", config)
    write_json(run / "catalog.json", {"1": spy})
    write_json(run / "frame.partial.json", [row])
    write_json(run / "eligibility_audit.partial.json", [{"appid": 1, "status": "eligible"}])
    write_json(
        run / "cache/store/1.json",
        {"fetched_at": spy["_fetched_at"], "data": {"1": {"success": True, "data": store}}},
    )
    write_json(
        run / "backfill/store_patches.json",
        {"1": {"fields": {"name": "Backfilled name"}, "fetched_at": "2026-01-02T00:00:00+00:00"}},
    )
    report = finalize(run, output, minimum_core_games=0)
    assert report["final_all_games"] == report["final_core_games"] == 1
    frame = pd.read_parquet(output / "SteamGames_final_all.parquet")
    assert frame.name.iloc[0] == "Backfilled name"
    assert frame.store_backfill_at.iloc[0] == "2026-01-02T00:00:00+00:00"
    assert pd.isna(frame.positive_rate.iloc[0])
    assert pd.isna(frame.avg_playtime_forever_min.iloc[0])
    assert frame.avg_playtime_forever_min_raw.iloc[0] == 0
    assert pd.isna(frame.has_coop.iloc[0])
    assert (output / "README.md").exists()
