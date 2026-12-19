import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from export_single_dataset import write_single_csv
from test_prepare_insight_data import fixture


def test_single_csv_preserves_games_and_all_three_insight_inputs(tmp_path):
    data = fixture()
    output = tmp_path / "dataset.csv"
    result = write_single_csv(data, data, output)
    read = pd.read_csv(output)
    assert len(read) == 3 and read.appid.is_unique
    assert "content_genre_year_popularity_percentile_median" in read
    assert "log1p_total_reviews" in read
    assert json.loads(read.genre_observed_game_counts.iloc[0]) == {"Action": 3}
    assert json.loads(read.analysis_genres.iloc[0]) == ["Action"]
    assert list(tmp_path.iterdir()) == [output]


def test_submission_has_no_model_features_and_keeps_all_games(tmp_path):
    data = fixture()
    data.loc[0, "positive_reviews"] = 0
    data.loc[0, "negative_reviews"] = 0
    output = tmp_path / "submission.csv"
    result = write_single_csv(data, data, output, mode="submission")
    assert result.appid.tolist() == [1, 2, 3]
    assert result.positive.iloc[0] == 0 and result.negative.iloc[0] == 0
    assert not any(
        c.startswith("log1p") or "percentile" in c or "benchmark" in c or "ready" in c
        for c in result
    )
    assert (
        "wilson_score" not in result
        and "popularity_tier" not in result
        and "total_reviews" not in result
    )
    assert "owners" in result and "positive" in result and "genres" in result
