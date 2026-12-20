"""Xuất dữ liệu phân tích Steam sang các bảng CSV cho Power BI."""

import argparse
import json
from pathlib import Path

import pandas as pd

from .data import (
    CONTENT_GENRES,
    DEFAULT_DATA,
    DEFAULT_OUTPUT,
    ROOT,
    TIERS,
    WEEKDAYS,
    dataset_hash,
    load_games,
    split_by_year,
)
from .hypotheses import LANGUAGE_SUPPORT_EDGES, PERIOD_EDGES, PERIODS
from .ordinal import choose_model

DEFAULT_POWERBI = ROOT / "dashboard" / "powerbi" / "data"
EXPECTED_GAMES = 20_415
WEEKDAY_KEYS = {day: i for i, day in enumerate(WEEKDAYS, start=1)}
TIER_KEYS = {tier: i for i, tier in enumerate(TIERS, start=1)}
GENRE_KEYS = {genre: i for i, genre in enumerate(CONTENT_GENRES, start=1)}
REFERENCE_MODEL = "Ordinal logistic"
MODEL_LABELS = {
    "Baseline": "Luôn đoán Thấp",
    "Ordinal (model cutpoints)": "Logistic thứ bậc (ngưỡng mô hình)",
    REFERENCE_MODEL: "Logistic thứ bậc",
}
EFFECT_LABELS = {
    ("H1", "weekend"): "Cuối tuần so với ngày thường, 2016-2025",
    ("H2", "none"): "Tiếng Việt, chưa kiểm soát số ngôn ngữ",
    ("H2", "adaptive_bins"): "Tiếng Việt, so với game cùng số ngôn ngữ",
    ("H2", "log_linear"): "Tiếng Việt, kiểm soát dạng log",
    ("H5", "dom10"): "Mỗi 10 ngày muộn hơn trong tháng",
    ("H5", "first7"): "Phát hành trong 7 ngày đầu tháng",
}


def _dimensions():
    return {
        "dim_weekday": pd.DataFrame({
            "weekday_key": list(WEEKDAY_KEYS.values()),
            "weekday_en": WEEKDAYS,
            "weekday_vi": [
                "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm",
                "Thứ Sáu", "Thứ Bảy", "Chủ nhật",
            ],
            "weekday_short": ["T2", "T3", "T4", "T5", "T6", "T7", "CN"],
            "is_weekend": [0, 0, 0, 0, 0, 1, 1],
            "sort": list(WEEKDAY_KEYS.values()),
        }),
        "dim_period": pd.DataFrame({
            "period_key": range(1, len(PERIODS) + 1),
            "period_label": PERIODS,
            "first_year": [year + 1 for year in PERIOD_EDGES[:-1]],
            "last_year": PERIOD_EDGES[1:],
        }),
        "dim_tier": pd.DataFrame({
            "tier_key": list(TIER_KEYS.values()),
            "tier_en": TIERS,
            "tier_vi": ["Thấp", "Trung bình", "Cao"],
            "rule_vi": [
                "Cận trên owners <= 20.000",
                "Các khoảng owners còn lại",
                "Cận dưới owners >= 100.000",
            ],
        }),
        "dim_genre": pd.DataFrame({
            "genre_key": list(GENRE_KEYS.values()),
            "genre_en": CONTENT_GENRES,
            "genre_vi": [
                "Hành động", "Phiêu lưu", "Giải trí nhẹ", "Indie",
                "Nhiều người chơi trực tuyến", "Đua xe", "Nhập vai",
                "Mô phỏng", "Thể thao", "Chiến thuật", "Giáo dục",
            ],
        }),
        "dim_price_band": pd.DataFrame({
            "price_band_key": range(5),
            "price_band_vi": [
                "Miễn phí", "Dưới 5 USD", "5-10 USD", "10-20 USD",
                "Từ 20 USD",
            ],
            "sort": range(5),
        }),
    }


def _fact_games(games):
    dates = pd.to_datetime(games.release_date, format="%Y-%m-%d")
    period = pd.cut(
        games.release_year, PERIOD_EDGES, labels=range(1, len(PERIODS) + 1)
    )
    tier = games.tier.map(TIER_KEYS).astype(int)
    price = games.original_price_usd
    price_band = pd.cut(
        price, [0, 5, 10, 20, float("inf")], right=False, labels=range(1, 5)
    )
    return pd.DataFrame({
        "appid": games.appid.astype("Int64"),
        "name": games.name,
        "release_date": dates.dt.strftime("%Y-%m-%d"),
        "release_year": games.release_year,
        "period_key": period.astype(int),
        "weekday_key": games.release_weekday.map(WEEKDAY_KEYS).astype(int),
        "day_of_month": dates.dt.day,
        "tier_key": tier,
        "is_high": tier.eq(TIER_KEYS["High"]).astype(int),
        "is_free": games.is_free.astype(int),
        "price_usd": price,
        "price_band_key": price_band.astype(int).mask(games.is_free.eq(1), 0),
        "n_languages": games.n_languages,
        "all_languages_declared": games.all_languages_declared.astype(int),
        "has_vi": games.languages.map(
            lambda labels: int("Vietnamese" in labels)
        ),
        "has_coop": games.has_coop.astype("Int64"),
        "has_multiplayer": games.has_multiplayer.astype("Int64"),
    })


def _genre_bridge(fact, content_genres):
    bridge = fact[["appid"]].assign(genre=content_genres)
    bridge = bridge.explode("genre", ignore_index=True).dropna(subset="genre")
    bridge["genre_key"] = bridge.genre.map(GENRE_KEYS).astype(int)
    return bridge[["appid", "genre_key"]]


def _read_table(results, name):
    return pd.read_csv(results / f"{name}.csv", encoding="utf-8-sig")


def _effect_table(effects):
    labels = [
        f"Cuối tuần so với ngày thường, {row.sample}"
        if row.hypothesis == "H4"
        else EFFECT_LABELS[row.hypothesis, row.spec]
        for row in effects.itertuples(index=False)
    ]
    effects.insert(4, "label_vi", labels)
    return effects


def _vi_support_table(support):
    edges = LANGUAGE_SUPPORT_EDGES
    bands = [f"({lo},{hi}]" for lo, hi in zip(edges, edges[1:])]
    band_order = {band: i for i, band in enumerate(bands, start=1)}
    return support.assign(
        band_sort=support.languages_band.map(band_order).astype(int)
    )


def _model_table(metrics, bootstrap):
    validation = bootstrap.set_index(["split", "model"]).loc["validation"]
    candidates = validation.index.drop(REFERENCE_MODEL)
    selected = choose_model(validation, REFERENCE_MODEL, candidates)
    splits = {"validation_macro_f1": "validation", "test_macro_f1": "test"}
    scores = metrics.melt(
        id_vars="model", value_vars=list(splits),
        var_name="split", value_name="macro_f1",
    )
    scores["split"] = scores["split"].map(splits)
    intervals = bootstrap.drop(columns="macro_f1").rename(
        columns={f"gap_vs_{REFERENCE_MODEL}": "gap"}
    )
    scores = scores.merge(
        intervals, on=["split", "model"], how="left", validate="one_to_one"
    )
    scores["model_vi"] = scores.model.map(MODEL_LABELS).fillna(scores.model)
    scores["is_selected"] = scores.model.eq(selected).astype(int)
    return scores[[
        "split", "model", "model_vi", "macro_f1", "ci_low", "ci_high",
        "gap", "gap_ci_low", "gap_ci_high", "is_selected",
    ]]


def _confusion_table(predictions, models):
    rows = predictions.melt(
        id_vars="tier", value_vars=models, var_name="model",
        value_name="prediction",
    )
    rows["actual_tier_key"] = rows.tier.map(TIER_KEYS).astype(int)
    rows["predicted_tier_key"] = rows.prediction.map(TIER_KEYS).astype(int)
    columns = ["model", "actual_tier_key", "predicted_tier_key"]
    tiers = list(TIER_KEYS.values())
    cells = pd.MultiIndex.from_product([models, tiers, tiers], names=columns)
    counts = rows.groupby(columns).size().reindex(cells, fill_value=0)
    return counts.reset_index(name="n")


def _check_values(fact, bridge):
    indie_games = bridge.loc[bridge.genre_key.eq(GENRE_KEYS["Indie"]), "appid"]
    indie = fact.appid.isin(indie_games)
    recent = fact.period_key.eq(3)
    scenarios = {
        "a": fact,
        "b": fact.loc[recent],
        "c": fact.loc[indie],
        "d": fact.loc[fact.is_free.eq(0)],
        "e": fact.loc[indie & recent],
    }
    checks = []
    for name, subset in scenarios.items():
        stats = subset.groupby("weekday_key").is_high.agg(
            n="size", n_high="sum"
        )
        stats = stats.reindex(list(WEEKDAY_KEYS.values()), fill_value=0)
        stats = stats.reset_index()
        stats["high_rate"] = stats.n_high / stats.n
        stats["base_rate"] = subset.is_high.mean()
        stats["gap"] = stats.high_rate - stats.base_rate
        stats.insert(0, "scenario", name)
        checks.append(stats)
    return pd.concat(checks, ignore_index=True)


def _validate_tables(tables, games, test_size):
    fact = tables["fact_games"]
    bridge = tables["bridge_game_genre"]
    confusion = tables["stat_confusion"]
    checks = tables["check_values"]
    if (
        len(fact) != len(games)
        or fact.appid.isna().any()
        or not fact.appid.is_unique
    ):
        raise ValueError("fact_games phải có đúng một dòng cho mỗi game.")
    if not bridge.appid.isin(fact.appid).all():
        raise ValueError("AppID trong bridge không nằm trong fact_games.")

    for dim in ("weekday", "period", "tier", "price_band", "genre"):
        key = f"{dim}_key"
        rows = bridge if dim == "genre" else fact
        if not rows[key].isin(tables[f"dim_{dim}"][key]).all():
            raise ValueError(f"Có khóa {key} không nằm trong dim_{dim}.")
    if not checks.weekday_key.isin(tables["dim_weekday"].weekday_key).all():
        raise ValueError("check_values có khóa thứ sai với dim_weekday.")
    for column in ("actual_tier_key", "predicted_tier_key"):
        if not confusion[column].isin(tables["dim_tier"].tier_key).all():
            raise ValueError(f"stat_confusion có khóa {column} không hợp lệ.")

    overall = checks.loc[checks.scenario.eq("a")]
    if (
        overall.n.sum() != EXPECTED_GAMES
        or overall.n_high.sum() != games.high_popularity.sum()
    ):
        raise ValueError("Tổng số game hoặc game High của scenario a bị lệch.")
    if not confusion.groupby("model").n.sum().eq(test_size).all():
        raise ValueError("Tổng n của stat_confusion lệch cỡ mẫu tập test.")


def export_powerbi(
    data_path=DEFAULT_DATA, results=DEFAULT_OUTPUT, output=DEFAULT_POWERBI
):
    """Kiểm tra nguồn và xuất các bảng Power BI."""
    run_info = results / "run_info.json"
    if not run_info.exists():
        raise ValueError("Cần hoàn tất pipeline trước khi xuất Power BI.")
    info = json.loads(run_info.read_text(encoding="utf-8"))
    if info.get("data_sha256") != dataset_hash(data_path):
        raise ValueError("CSV và thư mục kết quả khác lần chạy.")

    games = load_games(data_path)
    fact = _fact_games(games)
    bridge = _genre_bridge(fact, games.content_genres)
    metrics = _read_table(results, "model_metrics")
    bootstrap = _read_table(results, "model_bootstrap")
    predictions = _read_table(results, "test_predictions")
    test = split_by_year(games)[2]
    if (
        not predictions.appid.is_unique
        or not predictions.appid.isin(test.appid).all()
    ):
        raise ValueError("AppID trong test_predictions không khớp tập test.")
    tables = {
        "fact_games": fact,
        **_dimensions(),
        "bridge_game_genre": bridge,
        "stat_effects": _effect_table(
            _read_table(results, "hypotheses/logit_effects")
        ),
        "stat_interactions": _read_table(
            results, "hypotheses/interaction_tests"
        ),
        "stat_vi_support": _vi_support_table(
            _read_table(results, "hypotheses/vi_support")
        ),
        "stat_models": _model_table(metrics, bootstrap),
        "stat_confusion": _confusion_table(
            predictions, metrics.model.tolist()
        ),
        "check_values": _check_values(fact, bridge),
    }
    _validate_tables(tables, games, len(test))
    output.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(output / f"{name}.csv", encoding="utf-8-sig", index=False)
    print(f"Đã xuất {len(tables)} bảng vào {output.resolve()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--results", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_POWERBI)
    args = parser.parse_args()
    export_powerbi(args.data, args.results, args.output)


if __name__ == "__main__":
    main()
