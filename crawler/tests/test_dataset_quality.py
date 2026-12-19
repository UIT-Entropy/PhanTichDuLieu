import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from game_record import normalize
from storage import export_table
from dataset_quality import engineer_features, validate_dataset
from reviewer_playtime import coverage_order


def row(appid, owners="0 .. 20,000", genres=None):
    data = {
        "name": "Game",
        "type": "game",
        "is_free": True,
        "release_date": {"date": "Jan 1, 2020", "coming_soon": False},
        "genres": [{"description": g} for g in (genres or ["Indie"])],
    }
    r = normalize(
        appid,
        data,
        {"owners": owners, "positive": 0, "negative": 0, "average_forever": 0},
        "2026-11-07T03:00:00+00:00",
        "2026-11-08T01:00:00+00:00",
        "2026-11-04",
    )
    r["has_coop"] = r["has_multiplayer"] = None
    return r


def test_age_and_fixed_owner_tiers_and_genre_percentiles():
    data = engineer_features(
        pd.DataFrame([row(1), row(2, "20,000 .. 50,000"), row(3, "100,000 .. 200,000")])
    )
    assert data.popularity_tier.tolist() == ["low", "medium", "high"]
    assert (data.game_age_days - data.game_age_days_at_snapshot).eq(4).all()
    assert data.genre_year_popularity_percentile_median.tolist() == pytest.approx([1 / 3, 2 / 3, 1])
    assert all(validate_dataset(data).values())
    assert all(validate_dataset(data, expected_ids=[1, 2, 3]).values())


def test_bad_age_and_outcome_values_are_rejected():
    data = engineer_features(pd.DataFrame([row(1)]))
    data.loc[0, "game_age_days"] -= 1
    with pytest.raises(ValueError, match="age_matches"):
        validate_dataset(data)


def test_owner_ties_are_never_split_to_fill_groups():
    data = engineer_features(pd.DataFrame([row(i) for i in range(5)]))
    assert data.popularity_tier.eq("low").all()
    assert data.genre_popularity_percentile_median.nunique() == 1


def test_reexporting_parquet_lists_keeps_csv_json_arrays(tmp_path):
    import json

    export_table([{"appid": 1, "genres": ["Indie", "Action"]}], tmp_path / "first")
    data = pd.read_parquet(tmp_path / "first.parquet")
    export_table(data.to_dict("records"), tmp_path / "second")
    assert json.loads(pd.read_csv(tmp_path / "second.csv").genres.iloc[0]) == ["Indie", "Action"]


def test_review_queue_interleaves_undercovered_cohorts():
    data = pd.DataFrame(
        [
            {"appid": i, "release_year": 2020, "popularity_tier": "low" if i < 10 else "high"}
            for i in range(20)
        ]
    )
    pending = [0, 1, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19]
    order = coverage_order(pending, data, {})
    assert order[0] >= 10
    assert set(order) == set(pending) and len(order) == len(set(order))


def test_review_publish_refreshes_main_and_core_without_network(tmp_path):
    from dataset_quality import publish_review_snapshot
    from storage import write_json, read_json

    data = engineer_features(pd.DataFrame([row(1)]))
    data["research_core_complete"] = True
    data["reviewer_playtime_sample_size"] = 30
    data["reviewer_playtime_mean_min"] = 120.0
    data["reviewer_playtime_status"] = "ok"
    write_json(
        tmp_path / "reports/quality_summary.json", {"final_all_games": 1, "final_core_games": 1}
    )
    write_json(tmp_path / "reports/requirements_acceptance.json", {})
    write_json(tmp_path / "manifest.json", {"inputs": []})
    write_json(tmp_path / "single_csv_export.json", {"path": str(tmp_path / "single.csv")})
    publish_review_snapshot(data, tmp_path, {"1": {"appid": 1}}, minimum_core_rows=0)
    saved = pd.read_parquet(tmp_path / "SteamGames_final_core.parquet")
    assert len(saved) == 1 and saved.reviewer_playtime_analysis_ready.iloc[0]
    assert read_json(tmp_path / "reports/quality_summary.json")["games_with_reviewer_playtime"] == 1
    assert read_json(tmp_path / "manifest.json")["schema_version"] == 2
    assert len(pd.read_csv(tmp_path / "single.csv")) == 1
