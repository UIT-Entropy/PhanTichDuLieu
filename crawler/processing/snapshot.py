"""Kiểm tra và xuất cùng một bộ bảng khi chốt dữ liệu hoặc cập nhật review."""

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from crawler.processing.dataset_quality import validate_dataset
from crawler.processing.export_single_dataset import write_single_csv
from crawler.processing.product_scope import filter_game_scope
from crawler.runtime.storage import export_table, read_json, utcnow, write_json


def export_missing(frame, reports):
    missing = []
    for name, column in frame.items():
        empty = column.map(lambda value: isinstance(value, (list, np.ndarray)) and len(value) == 0)
        missing.append({"column": name, "missing": int(column.isna().sum()), "empty_lists": int(empty.sum())})
    export_table(missing, reports / "missing_values")


def export_coverage(frame, reports):
    yearly = (
        frame.groupby("release_year")
        .agg(
            games=("appid", "size"),
            core_complete=("research_core_complete", "sum"),
            free_games=("is_free", lambda s: s.eq(True).sum()),
            paid_games=("is_free", lambda s: s.eq(False).sum()),
            reviewer_playtime_ready=("reviewer_playtime_analysis_ready", "sum"),
        )
        .reset_index()
    )
    export_table(yearly, reports / "coverage_by_year")
    tiers = frame.groupby(["release_year", "popularity_tier"]).size().reset_index(name="game_count")
    export_table(tiers, reports / "coverage_by_popularity")

    for group in ["release_year", "popularity_tier", "is_free", "genres"]:
        data = frame.explode("genres").dropna(subset=["genres"]) if group == "genres" else frame
        coverage = data.groupby(group, dropna=False).agg(
            all_games=("appid", "size"),
            with_playtime=("reviewer_playtime_sample_size", lambda counts: counts.fillna(0).gt(0).sum()),
            with_20_samples=("reviewer_playtime_analysis_ready", "sum"),
        ).reset_index()
        coverage["coverage_20_pct"] = 100 * coverage.with_20_samples / coverage.all_games
        export_table(coverage, reports / ("playtime_coverage_" + group))


def save_snapshot(frame, output, summaries, minimum_core_rows, report):
    reports = output / "reports"
    samples = pd.to_numeric(frame.reviewer_playtime_sample_size, errors="coerce").fillna(0)
    frame["reviewer_playtime_analysis_ready"] = samples.ge(20)
    frame["finalized_at"] = utcnow()
    core = frame[frame.research_core_complete].copy()
    checks = {
        "validated_at": utcnow(),
        "all_checks": validate_dataset(frame),
        "core_checks": validate_dataset(core, core=True, minimum_core_rows=minimum_core_rows),
    }
    all_data = export_table(frame, output / "SteamGames_final_all")
    export_table(core, output / "SteamGames_final_core")
    export_coverage(frame, reports)
    export_missing(frame, reports)
    report.update(
        finalized_at=utcnow(), reviewer_summaries_available=len(summaries),
        final_all_games=len(frame), final_core_games=len(core),
        core_incomplete_games=len(frame) - len(core), columns=len(frame.columns),
        games_with_reviewer_playtime=int(samples.gt(0).sum()),
        games_with_20_reviewer_samples=int(samples.ge(20).sum()),
        unresolved_review_appids=frame.loc[frame.reviewer_playtime_status.eq("not_collected"), "appid"].astype(int).tolist(),
    )
    write_json(reports / "quality_summary.json", report)
    write_json(reports / "reviewer_summaries_frozen.json", summaries)
    write_json(reports / "playtime_coverage_summary.json", {
        "audited_at": utcnow(), "total_games": len(frame), "core_games": len(core),
        "with_playtime": report["games_with_reviewer_playtime"],
        "with_20_samples": report["games_with_20_reviewer_samples"],
        "core_with_20_samples": int(core.reviewer_playtime_analysis_ready.sum()),
    })
    write_dataset_notes(output, all_data, report)
    return core, checks


def write_dataset_notes(output, frame, report):
    columns = [
        {"column": name, "dtype": str(col.dtype), "non_null": int(col.notna().sum())}
        for name, col in frame.items()
    ]
    write_json(output / "data_dictionary.json", {
        "columns": columns, "lists_in_csv": "JSON arrays; use json.loads",
        "units": "Prices USD; playtime minutes; age days",
    })
    text = f"""# Steam 2016–2025

Chốt dữ liệu lúc {report['finalized_at']}.
SteamGames_final_all có {len(frame):,} game quan sát, SteamGames_final_core có {report['final_core_games']:,} game đủ trường.
Có {report['games_with_reviewer_playtime']:,} game ghi nhận thời gian chơi của người viết review.
Trong đó {report['games_with_20_reviewer_samples']:,} game có ít nhất 20 người cung cấp số liệu.
Xem reports/quality_summary.json và reports/requirements_acceptance.json để đối chiếu.
"""
    (output / "README.md").write_text(text, encoding="utf-8")


def update_manifest(output):
    path = output / "manifest.json"
    if not path.exists():
        return
    manifest = read_json(path)
    frozen = output / "reports/reviewer_summaries_frozen.json"
    inputs = [item for item in manifest.get("inputs", [])
              if Path(item["path"]).name not in ("summaries.json", frozen.name)]
    inputs.append({"path": str(frozen), "sha256": hashlib.sha256(frozen.read_bytes()).hexdigest()})
    manifest.update(inputs=inputs, created_at=utcnow(), schema_version=2,
                    source_mode="frozen_metadata_with_cached_review_update")
    write_json(path, manifest)


def refresh_single_csv(output, core):
    path = output / "single_csv_export.json"
    if not path.exists():
        return
    config = read_json(path)
    if config.get("mode") != "submission":
        return
    status = {"at": utcnow(), "path": config["path"]}
    try:
        write_single_csv(core, Path(config["path"]))
        status["state"] = "updated"
    except (OSError, ValueError) as exc:
        status.update(state="deferred", error=str(exc))
    write_json(output / "reports/single_csv_status.json", status)


def publish_review_snapshot(frame, output, summaries, minimum_core_rows=5000):
    frame, _ = filter_game_scope(frame)
    report = read_json(output / "reports/quality_summary.json")
    path = output / "reports/requirements_acceptance.json"
    acceptance = read_json(path)
    core, checks = save_snapshot(frame, output, summaries, minimum_core_rows, report)
    acceptance.update(checks)
    write_json(path, acceptance)
    update_manifest(output)
    refresh_single_csv(output, core)
    return frame
