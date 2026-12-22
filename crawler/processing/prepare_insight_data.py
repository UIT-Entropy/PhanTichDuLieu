"""Build explicit inputs for the three project insights, without claiming results."""

import argparse
import hashlib
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd

from crawler.processing.dataset_quality import validate_dataset
from crawler.runtime.storage import ROOT, export_table, read_json, write_json, utcnow

# Explicit analytical taxonomy. Preserve every original Steam genre separately.
CONTENT_GENRES = {
    "Action",
    "Adventure",
    "Casual",
    "Indie",
    "Massively Multiplayer",
    "Racing",
    "RPG",
    "Simulation",
    "Sports",
    "Strategy",
    "Education",
}
FACETS = {
    "Early Access": "release_status",
    "Free To Play": "business_model",
    "Violent": "content_descriptor",
    "Gore": "content_descriptor",
    "Nudity": "content_descriptor",
    "Sexual Content": "content_descriptor",
    "Movie": "media_type",
}


def content_genres(value):
    return sorted(set(value) & CONTENT_GENRES)


def prepare_games(core):
    core = core.copy()
    core["analysis_genres"] = core.genres.map(content_genres)
    core["has_analysis_genre"] = core.analysis_genres.map(bool)
    core["log1p_price_usd"] = np.log1p(core.price_usd)
    core["log1p_total_reviews"] = np.log1p(core.total_reviews)
    core["log1p_owners_midpoint_proxy"] = np.log1p(core.owners_midpoint_proxy)
    core["log1p_owners_min"] = np.log1p(core.owners_min)
    core["log1p_owners_max"] = np.log1p(core.owners_max)
    core["game_age_years"] = core.game_age_days / 365.25
    core["review_percentile_within_year"] = core.groupby("release_year").total_reviews.rank(
        pct=True, method="average"
    )
    core["success_factors_features_complete"] = (
        core.has_analysis_genre & core.has_coop.notna() & core.has_multiplayer.notna()
    )
    selected = [
        "appid",
        "name",
        "release_date",
        "release_year",
        "game_age_days",
        "game_age_years",
        "genres",
        "analysis_genres",
        "categories",
        "tags",
        "is_free",
        "is_early_access",
        "price_usd",
        "original_price_usd",
        "discount_pct",
        "price_tier",
        "currency",
        "has_coop",
        "has_multiplayer",
        "owners_range_raw",
        "owners_min",
        "owners_max",
        "owners_midpoint_proxy",
        "popularity_tier",
        "popularity_percentile_within_year",
        "review_percentile_within_year",
        "positive_reviews",
        "negative_reviews",
        "total_reviews",
        "positive_rate",
        "wilson_score",
        "peak_ccu_yesterday",
        "peak_ccu_yesterday_status",
        "log1p_price_usd",
        "log1p_total_reviews",
        "log1p_owners_midpoint_proxy",
        "log1p_owners_min",
        "log1p_owners_max",
        "success_factors_features_complete",
        "has_analysis_genre",
        "crawled_at",
        "store_fetched_at",
        "steamspy_fetched_at",
    ]
    games = core[selected].copy()
    return core, games


def genre_context(core):
    long = (
        core.explode("analysis_genres")
        .dropna(subset=["analysis_genres"])
        .drop_duplicates(["appid", "analysis_genres"])
    )
    long["content_genre_year_popularity_percentile"] = long.groupby(
        ["analysis_genres", "release_year"]
    ).owners_midpoint_proxy.rank(pct=True, method="average")
    long["content_genre_year_size"] = long.groupby(
        ["analysis_genres", "release_year"]
    ).appid.transform("size")
    long["content_genre_year_review_percentile"] = long.groupby(
        ["analysis_genres", "release_year"]
    ).total_reviews.rank(pct=True, method="average")
    long["genre_year_median_wilson"] = long.groupby(
        ["analysis_genres", "release_year"]
    ).wilson_score.transform("median")
    long["wilson_gap_from_genre_year_median"] = long.wilson_score - long.genre_year_median_wilson
    context = long.groupby("appid").agg(
        content_genre_year_popularity_percentile_median=(
            "content_genre_year_popularity_percentile",
            "median",
        ),
        content_genre_year_benchmark_min_size=("content_genre_year_size", "min"),
        content_genre_year_review_percentile_median=(
            "content_genre_year_review_percentile",
            "median",
        ),
        wilson_gap_from_genre_year_median=("wilson_gap_from_genre_year_median", "median"),
    )
    return long, context


def hidden_gem_candidates(games, context):
    hidden = games[
        [
            "appid",
            "name",
            "release_year",
            "analysis_genres",
            "owners_range_raw",
            "owners_min",
            "owners_max",
            "popularity_tier",
            "total_reviews",
            "positive_rate",
            "wilson_score",
        ]
    ].merge(context, on="appid", how="left", validate="one_to_one")
    hidden["hidden_gem_comparison_ready"] = (
        hidden.total_reviews.ge(20)
        & hidden.wilson_score.notna()
        & hidden.content_genre_year_benchmark_min_size.ge(30)
    )
    return hidden


def market_tables(observed, long):
    all_long = (
        observed.assign(analysis_genres=observed.genres.map(content_genres))
        .explode("analysis_genres")
        .dropna(subset=["analysis_genres"])
        .drop_duplicates(["appid", "analysis_genres"])
    )

    def market_table(keys):
        table = (
            long.groupby(keys)
            .agg(
                core_games=("appid", "nunique"),
                median_price_usd=("price_usd", "median"),
                price_q25_usd=("price_usd", lambda s: s.quantile(0.25)),
                price_q75_usd=("price_usd", lambda s: s.quantile(0.75)),
                free_fraction=("is_free", "mean"),
                median_owners_midpoint_proxy=("owners_midpoint_proxy", "median"),
                median_reviews=("total_reviews", "median"),
                median_positive_rate=("positive_rate", "median"),
                median_wilson_score=("wilson_score", "median"),
                median_year_relative_popularity=("popularity_percentile_within_year", "median"),
                median_year_relative_review_popularity=("review_percentile_within_year", "median"),
                high_owners_fraction=("popularity_tier", lambda s: s.eq("high").mean()),
                owners_midpoint_proxy_q75=("owners_midpoint_proxy", lambda s: s.quantile(0.75)),
                coop_fraction_known=("has_coop", "mean"),
                multiplayer_fraction_known=("has_multiplayer", "mean"),
                coop_missing_games=("has_coop", lambda s: s.isna().sum()),
            )
            .reset_index()
        )
        counts = all_long.groupby(keys).appid.nunique().rename("observed_game_count").reset_index()
        table = counts.merge(table, on=keys, how="left", validate="one_to_one")
        table["core_coverage_fraction"] = table.core_games / table.observed_game_count
        table["small_segment"] = table.core_games.fillna(0).lt(30)
        return table

    market = market_table(["analysis_genres"])
    market_year = market_table(["release_year", "analysis_genres"])
    return market, market_year


def reviewer_table(core):
    optional_cols = [c for c in core if c.startswith("reviewer_")]
    optional = core.loc[
        pd.to_numeric(core.reviewer_playtime_sample_size, errors="coerce").fillna(0).gt(0),
        [
            "appid",
            "name",
            "release_year",
            "analysis_genres",
            "popularity_tier",
            "is_free",
            "price_usd",
            *optional_cols,
        ],
    ].copy()
    return optional


def genre_taxonomy(core):
    vocabulary = sorted({g for values in core.genres for g in values})
    taxonomy = [
        {
            "steam_label": g,
            "analysis_role": "game_content"
            if g in CONTENT_GENRES
            else FACETS.get(g, "software_or_other_category"),
            "included_in_content_genre_comparisons": g in CONTENT_GENRES,
        }
        for g in vocabulary
    ]
    return pd.DataFrame(taxonomy)


def build_tables(core, observed):
    core, games = prepare_games(core)
    long, context = genre_context(core)
    market, market_year = market_tables(observed, long)
    return {
        "games_analysis": games,
        "genre_opportunity_input": market,
        "genre_year_opportunity_input": market_year,
        "hidden_gems_input": hidden_gem_candidates(games, context),
        "reviewer_playtime_optional": reviewer_table(core),
        "genre_taxonomy": genre_taxonomy(core),
    }


def prepare(source, output):
    output.mkdir(parents=True, exist_ok=True)
    core_bytes = (source / "SteamGames_final_core.parquet").read_bytes()
    observed_bytes = (source / "SteamGames_final_all.parquet").read_bytes()
    core = pd.read_parquet(BytesIO(core_bytes))
    observed = pd.read_parquet(BytesIO(observed_bytes))
    validate_dataset(core, core=True, minimum_core_rows=5000)
    tables = build_tables(core, observed)
    for name, data in tables.items():
        export_table(data.to_dict("records"), output / name)
    ready = tables["games_analysis"].success_factors_features_complete
    hidden_ready = tables["hidden_gems_input"].hidden_gem_comparison_ready
    genre_counts = (
        tables["genre_opportunity_input"].set_index("analysis_genres").core_games.to_dict()
    )
    report = {
        "prepared_at": utcnow(),
        "source_finalized_at": read_json(source / "reports/quality_summary.json")["finalized_at"],
        "all_observed_games": len(observed),
        "core_games": len(core),
        "success_factors": {
            "feature_complete_games": int(ready.sum()),
            "missing_coop_or_multiplayer": int(
                (core.has_coop.isna() | core.has_multiplayer.isna()).sum()
            ),
            "free_games": int(core.is_free.sum()),
            "paid_games": int((~core.is_free).sum()),
            "coop_true": int(core.has_coop.eq(True).sum()),
            "coop_false": int(core.has_coop.eq(False).sum()),
            "supports": "Associations of price, content genres, Co-op/Multiplayer and release cohort with reviews/estimated ownership; not causality.",
        },
        "market_opportunity": {
            "content_genre_segments": len(tables["genre_opportunity_input"]),
            "core_games_by_genre": {k: int(v) for k, v in genre_counts.items()},
            "supports": "Opportunity Matrix within observed games. X=observed_game_count; Y=year-relative reviews/owners with sensitivity checks; price/rating as context. Not full-Steam competition or market share.",
        },
        "hidden_gems": {
            "comparison_ready_games": int(hidden_ready.sum()),
            "rules": "At least 20 reviews and content genre/year cohorts of at least 30 games. These are descriptive reliability flags, not guaranteed statistical power.",
            "supports": "Compare Wilson quality with popularity within content genre and release year; choose and disclose candidate thresholds during EDA.",
        },
        "optional_reviewer_playtime_games": len(tables["reviewer_playtime_optional"]),
        "ready_for_primary_exploration": int(ready.sum()) >= 5000
        and len(tables["genre_opportunity_input"]) >= 5
        and int(hidden_ready.sum()) >= 100,
        "not_established": [
            "representativeness of Steam market",
            "causal success factors",
            "predictive generalization",
            "specific statistically supported insights",
        ],
        "threshold_note": "Readiness counts describe available variables and cohorts only; they do not assert effect size, statistical significance or sufficient power for every hypothesis.",
    }
    write_json(output / "insight_readiness.json", report)
    write_json(
        output / "manifest.json",
        {
            "prepared_at": report["prepared_at"],
            "inputs": [
                {
                    "path": str(source / "SteamGames_final_core.parquet"),
                    "sha256": hashlib.sha256(core_bytes).hexdigest(),
                },
                {
                    "path": str(source / "SteamGames_final_all.parquet"),
                    "sha256": hashlib.sha256(observed_bytes).hexdigest(),
                },
            ],
            "output_tables": list(tables),
            "network_requests": 0,
            "refresh_command": "python -m crawler.processing.prepare_insight_data",
        },
    )
    lines = [
        "# Dữ liệu đầu vào cho ba hướng insight",
        "",
        f"Nguồn: {len(core):,} game core trong {len(observed):,} game quan sát. Chuẩn bị lúc {report['prepared_at']}.",
        "",
        "Đây là bộ đầu vào để tìm insight, không phải kết luận nghiên cứu. Dữ liệu chưa đại diện toàn Steam.",
        "",
        "## 1. Success Factors — games_analysis",
        "",
        f"{int(ready.sum()):,} game đủ các biến genre/Co-op/Multiplayer; giữ toàn bộ {len(core):,} game để có thể chọn mô hình không cần những biến bị thiếu.",
        "Outcome gợi ý: log1p_total_reviews; kiểm tra độ nhạy với log1p_owners_midpoint_proxy/min/max. Owners midpoint là proxy của khoảng ước lượng, không phải doanh số thực.",
        "Predictor: log1p_price_usd, is_free, has_coop, has_multiplayer, analysis_genres và tuổi hoặc cohort phát hành. Giữ missing categories là unknown. Không dùng cùng lúc các biến suy ra trực tiếp từ outcome như thể chúng là đặc điểm có trước thành công.",
        "Giá là giá hiện tại lúc thu thập, không phải giá ra mắt; liên hệ giá/popularity không chứng minh nhân quả. Genre multi-label nên dùng encoding phù hợp.",
        "",
        "## 2. Market Opportunity — genre_opportunity_input và genre_year_opportunity_input",
        "",
        "Có số game quan sát, số core, độ phủ core, mức giá, owners proxy, review và Wilson theo genre; bảng theo genre/năm hỗ trợ kiểm tra khác biệt tuổi/cohort.",
        "Opportunity Matrix có thể dùng số game quan sát làm trục cạnh tranh và median_year_relative_review_popularity làm trục phổ biến tương đối; đối chiếu median_year_relative_popularity (owners) và high_owners_fraction. Owners là khoảng thô nên nhiều game cùng midpoint; thứ hạng không chính xác tuyệt đối. Không dùng percentile riêng từng genre để so sánh giữa genre vì trung vị phân phối rank gần như mặc định bằng nhau.",
        "Free To Play, Early Access và nhãn nội dung/phần mềm được giữ ở genres gốc nhưng tách khỏi genre nội dung trong bảng này. Xem genre_taxonomy; đây là quy tắc phân tích được công khai, không sửa nhãn nguồn.",
        "Các genre là multi-label, không cộng tổng số game qua các hàng thành số game duy nhất. Chỉ kết luận cơ hội tiềm năng trong tập quan sát; chưa đo thị phần hay toàn bộ cạnh tranh trên Steam.",
        "",
        "## 3. Hidden Gems — hidden_gems_input",
        "",
        f"{int(hidden_ready.sum()):,} game có thể so sánh với quy tắc review>=20 và cohort content genre/năm>=30. Các ngưỡng này không bảo đảm lực kiểm định.",
        "Có Wilson, số review, positive rate, owners range, percentile popularity theo content genre/năm và mức chênh Wilson so với median của cohort.",
        "Chưa gán nhãn Hidden Gem tự động. Khi EDA cần chọn/công khai ngưỡng chất lượng cao và popularity thấp, kiểm tra độ nhạy và xem lại các game đứng đầu.",
        "",
        "## Playtime chỉ là phần bổ sung",
        "",
        "reviewer_playtime_optional giữ mean/median, số mẫu và cửa sổ thời gian của nhóm review gần đây. Nó không đại diện toàn bộ người chơi và không phải điều kiện để làm ba insight chính.",
        "Các bảng có CSV và Parquet. Nên dùng Parquet; CSV list là JSON array và cần json.loads. Không fill mean playtime hay positive rate thiếu thành 0.",
        "",
        "Các số liệu/bảng hiện chỉ chứng minh dữ liệu đủ biến để bắt đầu phân tích. Kết quả kiểm định, effect size và tính ổn định của insight phải được đánh giá trong bước phân tích.",
    ]
    (output / "README.md").write_text("\n\n".join(lines) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=ROOT / "data/interim/final/steam_2016_2025")
    parser.add_argument(
        "--output-dir", type=Path, default=ROOT / "data/interim/analysis_ready/steam_2016_2025"
    )
    args = parser.parse_args()
    print(
        json.dumps(
            prepare(args.source_dir.resolve(), args.output_dir.resolve()),
            ensure_ascii=False,
            indent=2,
        )
    )
