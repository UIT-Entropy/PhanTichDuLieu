import json
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from progress import snapshot, process_alive, JsonCache
from storage import write_json


def test_stale_running_status_does_not_claim_worker_is_alive(tmp_path):
    work = tmp_path / "reviewer_playtime"
    write_json(
        work / "status.json",
        {"state": "running", "completed": 2, "pending": 8, "at": "2026-11-10T00:00:00+00:00"},
    )
    (work / "worker.pid").write_text("123")
    write_json(
        work / "summaries.json",
        {
            "1": {"reviewer_collection_complete": True, "reviewer_playtime_sample_size": 30},
            "2": {"reviewer_collection_complete": False, "reviewer_playtime_sample_size": 10},
        },
    )
    before = {str(p): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    data = snapshot(
        tmp_path,
        tmp_path / "missing.csv",
        now=datetime(2026, 11, 10, 1, tzinfo=timezone.utc),
        probe=lambda *a: False,
    )
    assert data["worker"].startswith("STOPPED")
    assert data["completed_saved"] == 1 and data["remaining_saved"] == 9
    assert data["games_with_playtime_saved"] == 2
    assert data["estimated_hours_remaining"] is None
    assert before == {str(p): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


def test_current_python_process_can_be_queried_without_termination():
    assert process_alive(os.getpid(), time.time()) is True


def test_eta_and_checkpoint_counts(tmp_path):
    now = datetime(2026, 11, 10, 1, tzinfo=timezone.utc)
    work = tmp_path / "reviewer_playtime"
    write_json(
        work / "status.json",
        {"state": "running", "completed": 30, "pending": 70, "at": now.isoformat()},
    )
    (work / "worker.pid").write_text("123")
    write_json(
        work / "summaries.json",
        {
            str(i): {
                "reviewer_collection_complete": True,
                "reviewer_playtime_sample_size": 200,
                "reviewer_crawled_at": (now - timedelta(minutes=30, seconds=-i)).isoformat(),
            }
            for i in range(30)
        },
    )
    data = snapshot(tmp_path, tmp_path / "missing.csv", now=now, probe=lambda *a: True)
    assert data["completed_saved"] == 30 and data["percent_complete"] == 30
    assert data["recent_games_per_hour"] == 60
    assert data["estimated_hours_remaining"] == 1.2
