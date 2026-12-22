"""Deterministic research features and acceptance checks for frozen datasets."""

import numpy as np
import pandas as pd

from crawler.collection.game_record import CORE_COLUMNS, owners_range, wilson
from crawler.processing.product_scope import exclusion_reason

LOW_OWNERS_MAX = 20_000
HIGH_OWNERS_MIN = 100_000


CORE_REQUIRED = [
    "name", "release_date", "is_free", "price_usd", "original_price_usd",
    "currency", "owners_min", "owners_max", "positive_reviews", "negative_reviews",
]


def core_reasons(row):
    reasons = []
    for col in CORE_REQUIRED:
        value = row.get(col)
        if (
            value is None
            or (isinstance(value, str) and not value.strip())
            or (isinstance(value, float) and not np.isfinite(value))
        ):
            reasons.append("missing_" + col)
    if not row.get("genres"):
        reasons.append("missing_genres")
    if row.get("currency") not in (None, "USD"):
        reasons.append("non_usd_price")
    if (
        row.get("owners_min") is not None
        and row.get("owners_max") is not None
        and row["owners_min"] > row["owners_max"]
    ):
        reasons.append("invalid_owners_interval")
    return reasons


def price_tier(row, config):
    if row.get("is_free") is True:
        return "Free"
    price = row.get("price_usd")
    if price is None:
        return "Unknown"
    if price <= config["budget_usd"]:
        return "Budget"
    if price <= config["mid_usd"]:
        return "Mid"
    return "Premium"


def engineer_features(frame):
    frame = frame.copy()
    released = pd.to_datetime(frame.release_date, utc=True, errors="raise").dt.normalize()
    observed = pd.to_datetime(frame.crawled_at, utc=True, errors="raise").dt.normalize()
    snapshot = pd.to_datetime(frame.snapshot_date, utc=True, errors="raise").dt.normalize()
    frame["game_age_days_at_snapshot"] = (snapshot - released).dt.days.astype("Int64")
    frame["game_age_days"] = (observed - released).dt.days.astype("Int64")
    frame["age_reference_date"] = observed.dt.strftime("%Y-%m-%d")
    frame["age_reference_timezone"] = "UTC"
    low = pd.to_numeric(frame.owners_min, errors="coerce")
    high = pd.to_numeric(frame.owners_max, errors="coerce")
    valid = low.notna() & high.notna() & low.ge(0) & high.ge(low)
    frame["owners_midpoint_proxy"] = (low + high) / 2
    frame["popularity_tier"] = "unknown"
    frame.loc[valid, "popularity_tier"] = "medium"
    frame.loc[valid & high.le(LOW_OWNERS_MAX), "popularity_tier"] = "low"
    frame.loc[valid & low.ge(HIGH_OWNERS_MIN), "popularity_tier"] = "high"
    frame["popularity_tier_boundary_uncertain"] = valid & (
        ((low < LOW_OWNERS_MAX) & (high > LOW_OWNERS_MAX))
        | ((low < HIGH_OWNERS_MIN) & (high > HIGH_OWNERS_MIN))
    )
    frame["popularity_percentile_within_year"] = frame.groupby(
        "release_year"
    ).owners_midpoint_proxy.rank(pct=True, method="average")
    long = (
        frame[["appid", "release_year", "genres", "owners_midpoint_proxy"]]
        .explode("genres")
        .dropna(subset=["genres"])
    )
    long = long.drop_duplicates(["appid", "genres"])
    long["genre_percentile"] = long.groupby("genres").owners_midpoint_proxy.rank(
        pct=True, method="average"
    )
    long["genre_year_percentile"] = long.groupby(
        ["genres", "release_year"]
    ).owners_midpoint_proxy.rank(pct=True, method="average")
    long["genre_year_size"] = long.groupby(["genres", "release_year"]).appid.transform("size")
    aggregation = long.groupby("appid").agg(
        genre_popularity_percentile_median=("genre_percentile", "median"),
        genre_year_popularity_percentile_median=("genre_year_percentile", "median"),
        genre_year_benchmark_min_size=("genre_year_size", "min"),
    )
    frame = frame.drop(columns=list(aggregation.columns), errors="ignore").merge(
        aggregation, on="appid", how="left", validate="one_to_one"
    )
    frame["genre_year_benchmark_small_cohort"] = (
        frame.genre_year_benchmark_min_size.lt(30) | frame.genre_year_benchmark_min_size.isna()
    )
    return frame


def validate_dataset(frame, core=False, expected_ids=None, minimum_core_rows=0):
    """Hard checks reject invalid data; optional missingness is not imputed."""
    checks = {
        "37_columns_present": set(CORE_COLUMNS).issubset(frame.columns),
        "unique_appid": bool(frame.appid.is_unique),
        "games_only": bool(frame.product_type.eq("game").all()),
        "years_in_scope": bool(frame.release_year.between(2016, 2025).all()),
    }
    checks["reviewed_product_scope"] = all(
        exclusion_reason(appid, genres) is None for appid, genres in zip(frame.appid, frame.genres)
    )
    date = pd.to_datetime(frame.release_date, utc=True)
    age = (pd.to_datetime(frame.crawled_at, utc=True).dt.normalize() - date.dt.normalize()).dt.days
    checks["age_matches_observation_date"] = bool(frame.game_age_days.eq(age).all())
    checks["release_year_matches_date"] = bool(frame.release_year.eq(date.dt.year).all())
    checks["nonnegative_age"] = bool(frame.game_age_days.ge(0).all())
    checks["owners_range_matches_bounds"] = all(
        (pd.isna(r.owners_min) and pd.isna(r.owners_max))
        if owners_range(r.owners_range_raw) == (None, None)
        else owners_range(r.owners_range_raw) == (r.owners_min, r.owners_max)
        for r in frame[["owners_range_raw", "owners_min", "owners_max"]].itertuples(index=False)
    )
    p = pd.to_numeric(frame.positive_reviews, errors="coerce")
    n = pd.to_numeric(frame.negative_reviews, errors="coerce")
    total = p + n
    known = p.notna() & n.notna()
    checks["valid_review_counts"] = bool(
        p.dropna().ge(0).all()
        and n.dropna().ge(0).all()
        and frame.loc[known, "total_reviews"].eq(total[known]).all()
        and frame.loc[~known, "total_reviews"].isna().all()
    )
    has = total.gt(0)
    checks["positive_rate_correct"] = bool(
        np.allclose(
            pd.to_numeric(frame.loc[has, "positive_rate"]).to_numpy(dtype=float),
            (p / total)[has].to_numpy(dtype=float),
            rtol=1e-10,
            atol=1e-10,
        )
    )
    checks["zero_review_scores_missing"] = bool(
        frame.loc[~has, ["positive_rate", "wilson_score"]].isna().all().all()
    )
    expected = [wilson(a, b) for a, b in zip(p[has], n[has])]
    actual = frame.loc[has, "wilson_score"].to_numpy(dtype=float)
    checks["wilson_score_correct"] = bool(np.allclose(actual, expected, rtol=1e-10, atol=1e-10))
    known_price = frame.price_usd.notna()
    checks["known_prices_nonnegative_usd"] = bool(
        frame.loc[known_price, "price_usd"].ge(0).all()
        and frame.loc[known_price, "currency"].eq("USD").all()
    )
    checks["free_games_zero_price"] = bool(
        frame.loc[frame.is_free.eq(True), "price_usd"].eq(0).all()
    )
    no_categories = frame.categories.map(len).eq(0)
    checks["missing_categories_not_false"] = bool(
        frame.loc[no_categories, ["has_coop", "has_multiplayer"]].isna().all().all()
    )
    for field in (
        "avg_playtime_forever_min",
        "median_playtime_forever_min",
        "avg_playtime_2weeks_min",
    ):
        checks[field + "_unverified_zero_not_used"] = bool(
            frame.loc[frame[field + "_raw"].eq(0), field].isna().all()
        )
    for field in (
        "popularity_percentile_within_year",
        "genre_popularity_percentile_median",
        "genre_year_popularity_percentile_median",
    ):
        checks[field + "_bounded"] = bool(frame[field].dropna().between(0, 1).all())
    if core:
        checks["core_fields_present"] = bool(
            frame[CORE_REQUIRED].notna().all().all()
            and frame.genres.map(len).gt(0).all()
            and frame.name.str.strip().ne("").all()
        )
        if minimum_core_rows:
            checks["minimum_core_rows"] = len(frame) >= minimum_core_rows
    if expected_ids is not None:
        checks["frozen_appids_preserved"] = set(frame.appid.astype(int)) == set(expected_ids)
    failures = [k for k, v in checks.items() if not v]
    if failures:
        raise ValueError("Dataset acceptance failed: " + ", ".join(failures))
    return checks


def tier_methodology():
    return {
        "method": "fixed_owner_interval_bounds",
        "low": "owners_max <= 20000",
        "high": "owners_min >= 100000",
        "medium": "other valid owner intervals",
        "unknown": "missing/invalid interval",
        "rationale": "Reviewed observed owner-band distribution. Fixed boundaries align with SteamSpy bands and remain comparable across years; no tie splitting or quota forcing.",
        "caveat": "Descriptive popularity bands, not measured sales, guaranteed success or equal-size strata.",
    }
