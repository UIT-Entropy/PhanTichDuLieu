import json
import sys
from pathlib import Path
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from steam_client import Collector, retry_after_seconds
from storage import read_json, write_json


class Response:
    def __init__(self, status):
        self.status_code = status
        self.headers = {"Retry-After": "90"} if status == 429 else {}
        self.text = '{"response":{"query_summary":{"num_reviews":0}}}'

    def raise_for_status(self):
        if self.status_code == 429:
            raise requests.HTTPError("429 Too Many Requests", response=self)

    def json(self):
        return json.loads(self.text)


def test_adaptive_throttle_honors_retry_after_and_preserves_results(tmp_path, monkeypatch):
    client = Collector(tmp_path)
    client.configure_review_rate(2)
    responses = iter([Response(429), Response(200)])

    class Session:
        headers = {}

        def get(self, *args, **kwargs):
            return next(responses)

        def close(self):
            pass

    session = Session()
    client.session = session
    monkeypatch.setattr(requests, "Session", lambda: session)
    waits = []
    client.wait = waits.append
    data = client.fetch("reviews", "probe", {})
    assert data["data"]["response"]["reviews"] == []
    assert max(waits) >= 90
    assert client.review_interval >= 5
    assert read_json(tmp_path / "review_rate.json")["http_429_count"] == 1
    assert client.review_network_requests == 2
    client.fetch("reviews", "probe", {})
    assert client.review_network_requests == 2


def test_rate_recovers_gradually_and_survives_restart(tmp_path):
    write_json(
        tmp_path / "review_rate.json",
        {
            "effective_interval_seconds": 8,
            "success_streak": 29,
            "network_requests": 30,
            "http_429_count": 1,
        },
    )
    client = Collector(tmp_path)
    client.configure_review_rate(2)
    client.review_response(success=True)
    assert 2 < client.review_interval < 8
    restarted = Collector(tmp_path)
    restarted.configure_review_rate(2)
    assert restarted.review_interval == client.review_interval


def test_retry_after_http_date_and_seconds():
    assert retry_after_seconds("90") == 90
    stamp = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=90), usegmt=True)
    assert 85 < retry_after_seconds(stamp) <= 90
