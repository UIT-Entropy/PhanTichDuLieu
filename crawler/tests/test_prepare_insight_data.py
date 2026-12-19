import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dataset_quality import engineer_features
from prepare_insight_data import build_tables, content_genres
from game_record import normalize


def fixture():
    rows = []
    for appid in [1, 2, 3]:
        store = {
            "type": "game",
            "name": str(appid),
            "is_free": True,
            "release_date": {"coming_soon": False, "date": "Jan 1, 2020"},
            "genres": [{"description": "Action"}, {"description": "Free To Play"}],
            "categories": [{"description": "Single-player"}],
        }
        row = normalize(
            appid,
            store,
            {"owners": "0 .. 20,000", "positive": appid * 10, "negative": 0},
            "2026-11-07T00:00:00+00:00",
            "2026-11-07T00:00:00+00:00",
            "2026-11-04",
        )
        row["reviewer_playtime_sample_size"] = 0
        rows.append(row)
    return engineer_features(pd.DataFrame(rows))


def test_taxonomy_preserves_business_facets_outside_content_genres():
    assert content_genres(["Action", "Free To Play", "Early Access", "Utilities"]) == ["Action"]


def test_three_insight_tables_preserve_games_and_missing_playtime():
    core = fixture()
    tables = build_tables(core, core)
    assert len(tables["games_analysis"]) == 3
    assert tables["games_analysis"].appid.is_unique
    assert tables["genre_opportunity_input"].analysis_genres.tolist() == ["Action"]
    assert tables["genre_opportunity_input"].observed_game_count.iloc[0] == 3
    assert len(tables["reviewer_playtime_optional"]) == 0
    assert not tables["hidden_gems_input"].hidden_gem_comparison_ready.any()
    assert tables["hidden_gems_input"].wilson_score.notna().all()
