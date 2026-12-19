import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reviewer_playtime import aggregate, collect_game, merge_summaries


def review(identity, forever=None, at_review=None):
    author = {"steamid": str(identity)}
    if forever is not None:
        author["playtime_forever"] = forever
    if at_review is not None:
        author["playtime_at_review"] = at_review
    return {
        "recommendationid": str(identity),
        "author": author,
        "timestamp_created": 100 + identity,
    }


def test_zero_missing_unique_authors_and_minutes():
    row = aggregate(
        1, [review(1, 0, 0), review(2, 100, 20), review(3), review(2, 900)], "now", 200, False
    )
    assert row["reviewer_reviews_collected"] == 3
    assert row["reviewer_playtime_sample_size"] == 2
    assert row["reviewer_playtime_mean_min"] == 50
    assert row["reviewer_playtime_median_min"] == 50
    assert row["reviewer_playtime_at_review_mean_min"] == 10
    assert row["reviewer_playtime_2weeks_median_min"] is None
    assert row["reviewer_playtime_small_sample"]


def test_no_reviews_has_no_fake_zero():
    row = aggregate(1, [], "now", 200, True)
    assert row["reviewer_playtime_status"] == "no_reviews"
    assert row["reviewer_playtime_sample_size"] == 0
    assert row["reviewer_playtime_mean_min"] is None


def test_pagination_correct_filters_and_exhaustion():
    class Client:
        def __init__(self):
            self.calls = []

        def fetch(self, kind, key, params):
            args = json.loads(params["input_json"])
            self.calls.append(args)
            assert args["purchase_type"] == 1 and args["review_type"] == 0
            assert args["languages"] == ["all"] and args["filter"] == 1
            batch = [review(1, 60)] if len(self.calls) == 1 else []
            return {"fetched_at": "now", "data": {"response": {"reviews": batch, "cursor": "next"}}}

    client = Client()
    row = collect_game(client, 1)
    assert len(client.calls) == 2 and client.calls[1]["cursor"] == "next"
    assert row["reviewer_history_exhausted"]
    assert row["reviewer_playtime_median_min"] == 60


def test_stuck_cursor_is_not_reported_as_complete():
    class Client:
        def fetch(self, *args):
            return {"fetched_at": "now", "data": {"reviews": [review(1, 60)], "cursor": "*"}}

    with pytest.raises(RuntimeError, match="Non-advancing"):
        collect_game(Client(), 1)


def test_merge_keeps_unreviewed_games_and_separate_steamspy_metric():
    frame = pd.DataFrame(
        [
            {"appid": 1, "avg_playtime_forever_min": None},
            {"appid": 2, "avg_playtime_forever_min": None},
        ]
    )
    extra = {"1": aggregate(1, [review(1, 100)], "now", 200, False)}
    result = merge_summaries(frame, extra)
    assert len(result) == 2
    assert result.avg_playtime_forever_min.isna().all()
    assert result.loc[result.appid == 1, "reviewer_playtime_mean_min"].iloc[0] == 100
    assert result.loc[result.appid == 2, "reviewer_playtime_status"].iloc[0] == "not_collected"


def test_empty_protobuf_review_field_is_valid_only_with_zero_count(tmp_path):
    from steam_client import Collector

    class Response:
        text = '{"response":{"query_summary":{"num_reviews":0},"cursor":"*"}}'

        def raise_for_status(self):
            pass

        def json(self):
            return json.loads(self.text)

    client = Collector(tmp_path)
    client.session.get = lambda *args, **kwargs: Response()
    result = client.fetch("reviews", "empty", {})
    assert result["data"]["response"]["reviews"] == []
