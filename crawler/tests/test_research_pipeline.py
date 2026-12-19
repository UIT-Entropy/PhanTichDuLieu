import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from game_record import CORE_COLUMNS, normalize, owners_range, release_date, wilson
from steam_client import Collector
from storage import export_table, write_json
from research_pipeline import stratify, sample_and_export


def store(**extra):
    return {
        "type": "game",
        "name": "Test",
        "is_free": False,
        "release_date": {"coming_soon": False, "date": "15 Jan, 2020"},
        "genres": [{"description": "Indie"}],
        **extra,
    }


def test_missing_is_not_zero_and_price_is_not_free():
    row = normalize(
        1,
        store(),
        {"owners": "0 .. 20,000", "positive": 0, "negative": 0},
        "2026-01-01T00:00:00+00:00",
        "2026-01-01T00:00:00+00:00",
        "2026-01-01",
    )
    assert len(CORE_COLUMNS) == 37
    assert set(CORE_COLUMNS) <= row.keys()
    assert row["price_usd"] is None and row["is_free"] is False
    assert row["total_reviews"] == 0
    assert row["positive_rate"] is None and row["wilson_score"] is None
    assert row["owners_min"] == 0 and not row["owners_missing"]
    missing = normalize(1, store(is_free=True), {}, "a", "a", "2026-01-01")
    assert missing["price_usd"] == 0 and missing["reviews_missing"]
    assert missing["total_reviews"] is None


def test_dates_owners_and_wilson():
    assert release_date(store()).isoformat() == "2020-01-15"
    assert release_date(store(release_date={"coming_soon": True, "date": "Jan 15, 2020"})) is None
    assert owners_range("100,000 .. 200,000") == (100000, 200000)
    assert owners_range("200 .. 100") == (None, None)
    assert owners_range(None) == (None, None)
    assert wilson(90, 10) == pytest.approx(0.8256343)
    assert wilson(900, 100) > wilson(90, 10)


def test_sampling_ties_weights_and_reproducibility():
    rows = [
        {
            "appid": i,
            "release_year": 2020,
            "owners_min": i // 100 * 100,
            "owners_max": i // 100 * 100 + 100,
        }
        for i in range(1000)
    ]
    rows.append({"appid": 9999, "release_year": 2020, "owners_min": None, "owners_max": None})
    config = {
        "start_year": 2020,
        "end_year": 2020,
        "seed": 42,
        "quotas": {"high": 15, "medium": 20, "low": 25},
    }
    frame, sample, _, quotas = stratify(rows, config)
    assert len(sample) == 60 and sample.appid.is_unique
    assert not any(q["shortfall"] for q in quotas)
    assert frame.loc[frame.appid == 9999, "popularity_tier"].iloc[0] == "unknown"
    assert (frame.groupby("owners_midpoint_proxy").popularity_tier.nunique() == 1).all()
    assert (sample.selection_probability * sample.sampling_weight == 1).all()
    assert sample.appid.tolist() == stratify(list(reversed(rows)), config)[1].appid.tolist()


def test_shortfall_never_duplicates_or_splits_ties():
    rows = [
        {"appid": i, "release_year": 2020, "owners_min": 0, "owners_max": 20000} for i in range(10)
    ]
    config = {
        "start_year": 2020,
        "end_year": 2020,
        "seed": 1,
        "quotas": {"high": 2, "medium": 2, "low": 3},
    }
    _, sample, _, quotas = stratify(rows, config)
    assert len(sample) == 3 and sample.appid.is_unique
    assert sum(q["shortfall"] for q in quotas) == 4


def test_csv_parquet_roundtrip(tmp_path):
    export_table([{"appid": 1, "genres": ["Action", "Indie"], "price_usd": None}], tmp_path / "out")
    assert json.loads(pd.read_csv(tmp_path / "out.csv").genres.iloc[0]) == ["Action", "Indie"]
    assert list(pd.read_parquet(tmp_path / "out.parquet").genres.iloc[0]) == ["Action", "Indie"]
    assert pd.isna(pd.read_parquet(tmp_path / "out.parquet").price_usd.iloc[0])


def test_incomplete_frame_is_rejected(tmp_path):
    write_json(
        tmp_path / "frame_manifest.json", {"catalog_complete": False, "metadata_complete": True}
    )
    with pytest.raises(RuntimeError, match="Frame incomplete"):
        sample_and_export(Collector(tmp_path), {})


def test_cache_skips_network(tmp_path):
    payload = {"data": {"appid": 1}, "fetched_at": "now"}
    write_json(tmp_path / "cache" / "spy" / "1.json", payload)
    client = Collector(tmp_path)
    client.session.get = lambda *a, **k: pytest.fail("Unexpected network call")
    assert client.fetch("spy", 1, {}) == payload


def test_http_200_database_error_retries_without_caching(tmp_path, monkeypatch):
    import steam_client as pipeline

    class Response:
        status_code = 200
        headers = {}
        text = "Connection failed: Too many connections"

        def raise_for_status(self):
            pass

    client = Collector(tmp_path)
    calls = []

    def get(*args, **kwargs):
        calls.append(1)
        return Response()

    client.session.get = get
    monkeypatch.setattr(pipeline.time, "sleep", lambda seconds: None)
    with pytest.raises(RuntimeError, match="Too many connections"):
        client.fetch("catalog", 87, {"request": "all", "page": 87})
    assert len(calls) == 10
    assert not (tmp_path / "cache" / "catalog" / "87.json").exists()
    assert "Too many connections" in (tmp_path / "errors.jsonl").read_text()


def test_connection_reset_recreates_session_and_clears_retry_status(tmp_path, monkeypatch):
    import steam_client as pipeline

    client = Collector(tmp_path)

    def fail(*args, **kwargs):
        raise pipeline.requests.ConnectionError("Connection reset")

    client.session.get = fail
    fresh_session = pipeline.requests.Session()

    class Response:
        text = '{"1":{"success":true,"data":{}}}'

        def raise_for_status(self):
            pass

        def json(self):
            return {"1": {"success": True, "data": {}}}

    fresh_session.get = lambda *args, **kwargs: Response()
    monkeypatch.setattr(pipeline.requests, "Session", lambda: fresh_session)
    monkeypatch.setattr(pipeline.time, "sleep", lambda seconds: None)
    assert client.fetch("store", 1, {})["data"]["1"]["success"]
    assert client.session is fresh_session
    assert json.loads((tmp_path / "status.json").read_text())["state"] == "running"


def test_metadata_failure_does_not_discard_good_rows_and_is_queued(tmp_path):
    from research_pipeline import build_frame
    from storage import read_json

    write_json(
        tmp_path / "catalog.json",
        {
            "1": {"appid": 1, "_fetched_at": "2026-01-01T00:00:00+00:00"},
            "2": {"appid": 2, "_fetched_at": "2026-01-01T00:00:00+00:00"},
        },
    )
    write_json(tmp_path / "catalog_manifest.json", {"complete": False})

    class FakeCollector:
        run_dir = tmp_path

        def fetch(self, kind, appid, params):
            if appid == "2":
                raise RuntimeError("Connection reset")
            return {
                "fetched_at": "2026-01-01T00:00:00+00:00",
                "data": {appid: {"success": True, "data": store()}},
            }

    rows = build_frame(
        FakeCollector(),
        {"seed": 42, "start_year": 2016, "end_year": 2025, "snapshot_date": "2026-01-01"},
    )
    assert len(rows) == 1
    assert read_json(tmp_path / "pending_metadata_appids.json") == [2]
    assert len(read_json(tmp_path / "frame.partial.json")) == 1
    status = read_json(tmp_path / "status.json")
    assert status["attempted"] == 2 and status["failed"] == 1


def test_deadline_prevents_network_and_keeps_cache_usable(tmp_path):
    import time
    from steam_client import BudgetExpired

    client = Collector(tmp_path)
    client.deadline = time.time() - 1
    client.session.get = lambda *a, **k: pytest.fail("Network after deadline")
    with pytest.raises(BudgetExpired):
        client.fetch("spy", 1, {})
    write_json(tmp_path / "cache" / "spy" / "1.json", {"data": {}, "fetched_at": "now"})
    assert client.fetch("spy", 1, {})["fetched_at"] == "now"


def test_core_only_sampling_keeps_missing_games_in_broad_frame():
    rows = []
    for appid in range(100):
        row = normalize(
            appid,
            store(price_overview={"currency": "USD", "final": 999}),
            {"owners": f"{appid * 100} .. {appid * 100 + 100}", "positive": 0, "negative": 0},
            "now",
            "now",
            "2026-01-01",
        )
        if appid == 1:
            row["price_usd"] = None
        rows.append(row)
    config = {
        "require_core": True,
        "seed": 42,
        "start_year": 2020,
        "end_year": 2020,
        "quotas": {"high": 3, "medium": 4, "low": 5},
    }
    frame, sample, _, quotas = stratify(rows, config)
    assert len(frame) == 100 and len(sample) == 12
    assert 1 not in sample.appid.tolist()
    assert sample.total_reviews.eq(0).all()


def test_windows_file_lock_is_retried(tmp_path, monkeypatch):
    import storage as pipeline

    original = Path.replace
    calls = []

    def locked_twice(source, target):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError("WinError 5: Access denied")
        return original(source, target)

    monkeypatch.setattr(Path, "replace", locked_twice)
    monkeypatch.setattr(pipeline.time, "sleep", lambda seconds: None)
    write_json(tmp_path / "status.json", {"state": "running"})
    assert len(calls) == 3
    assert json.loads((tmp_path / "status.json").read_text())["state"] == "running"
    assert not list(tmp_path.glob("*.tmp"))


def test_permanently_locked_status_does_not_stop_worker(tmp_path, monkeypatch):
    import storage as pipeline

    original = Path.replace

    def locked_status(source, target):
        if target.name == "status.json":
            raise PermissionError("File held by another application")
        return original(source, target)

    monkeypatch.setattr(Path, "replace", locked_status)
    monkeypatch.setattr(pipeline.time, "sleep", lambda seconds: None)
    pipeline.update_status(tmp_path, state="running", attempted=100)
    fallback = json.loads((tmp_path / "status.latest.json").read_text())
    assert fallback["attempted"] == 100
    write_json(tmp_path / "data.json", {"rows": 100})
    assert (tmp_path / "data.json").exists()


def test_export_all_has_no_quota_cap_and_preserves_missing_core(tmp_path):
    from storage import read_json

    rows = [
        normalize(
            i, store(), {"owners": f"{i * 100} .. {i * 100 + 100}"}, "now", "now", "2026-01-01"
        )
        for i in range(13)
    ]
    rows[-1]["owners_min"] = rows[-1]["owners_max"] = None
    write_json(tmp_path / "frame.json", rows)
    write_json(
        tmp_path / "frame_manifest.json", {"catalog_complete": False, "metadata_complete": False}
    )
    config = {
        "export_all": True,
        "seed": 42,
        "start_year": 2020,
        "end_year": 2020,
        "quotas": {"high": 1, "medium": 1, "low": 1},
        "budget_usd": 10,
        "mid_usd": 30,
    }
    sample_and_export(Collector(tmp_path), config, allow_incomplete=True, enrich=False)
    result = pd.read_parquet(tmp_path / "processed" / "SteamGames_observed_all.parquet")
    assert len(result) == 13 and result.appid.is_unique
    assert result.selection_probability.eq(1).all()
    assert result.sampling_weight.eq(1).all()
    assert result.loc[result.appid == 12, "popularity_tier"].iloc[0] == "unknown"
    assert not result.research_core_complete.any()
    assert (
        read_json(tmp_path / "reports" / "quality_summary.json")["collection_mode"]
        == "all_eligible"
    )


def test_source_zero_playtime_is_not_treated_as_measured_zero():
    row = normalize(
        1,
        store(),
        {"ccu": 0, "average_forever": 0, "median_forever": 120, "average_2weeks": 0},
        "now",
        "now",
        "2026-01-01",
    )
    assert row["avg_playtime_forever_min"] is None
    assert row["avg_playtime_forever_min_raw"] == 0
    assert row["avg_playtime_forever_min_status"] == "source_zero_unverified"
    assert row["median_playtime_forever_min"] == 120
    assert row["peak_ccu_yesterday"] == 0
    assert row["peak_ccu_yesterday_status"] == "source_zero_reported"


def test_resume_does_not_request_already_processed_app(tmp_path):
    from research_pipeline import build_frame

    write_json(tmp_path / "catalog.json", {"1": {"appid": 1, "_fetched_at": "now"}})
    write_json(tmp_path / "catalog_manifest.json", {"complete": False})
    write_json(tmp_path / "eligibility_audit.partial.json", [{"appid": 1, "status": "eligible"}])
    write_json(
        tmp_path / "cache" / "store" / "1.json",
        {"fetched_at": "now", "data": {"1": {"success": True, "data": store()}}},
    )
    client = Collector(tmp_path)
    client.fetch = lambda *a, **k: pytest.fail("Previously processed app requested")
    rows = build_frame(
        client,
        {"seed": 42, "start_year": 2016, "end_year": 2025, "snapshot_date": "2026-01-01"},
        resume=True,
    )
    assert len(rows) == 1 and rows[0]["appid"] == 1
