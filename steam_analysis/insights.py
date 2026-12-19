"""Ba câu hỏi phân tích và các kiểm định phục vụ báo cáo."""

from itertools import combinations

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.formula.api as smf
from statsmodels.genmod.families import Binomial

from .data import CONTENT_GENRES, LAST_YEAR, MARKET_START_YEAR, TIERS


def analyze_paid_prices(games):
    """Mô tả giá USD, kiểm định và hậu kiểm trên log giá game trả phí."""
    paid = games.loc[games.is_free.eq(0)]
    prices = (
        paid.groupby("tier")
        .original_price_usd.agg(
            count="size",
            median="median",
            q1=lambda x: x.quantile(0.25),
            q3=lambda x: x.quantile(0.75),
        )
        .reindex(TIERS)
    )
    samples = [paid.loc[paid.tier.eq(tier), "log_price"].to_numpy() for tier in TIERS]
    welch = stats.f_oneway(*samples, equal_var=False)
    rows = []
    if welch.pvalue < 0.05:
        posthoc = stats.tukey_hsd(*samples, equal_var=False)
        ci = posthoc.confidence_interval()
        for first, second in combinations(range(len(TIERS)), 2):
            rows.append(
                {
                    "first": TIERS[first],
                    "second": TIERS[second],
                    "difference_log_price": posthoc.statistic[first, second],
                    "ci_low": ci.low[first, second],
                    "ci_high": ci.high[first, second],
                    "p_value": posthoc.pvalue[first, second],
                }
            )

    test = {
        "test": "Welch ANOVA (log1p USD)",
        "statistic": welch.statistic,
        "p_value": welch.pvalue,
        "n": len(paid),
    }
    pairs = pd.DataFrame(
        rows,
        columns=[
            "first",
            "second",
            "difference_log_price",
            "ci_low",
            "ci_high",
            "p_value",
        ],
    )
    return prices, test, pairs


def analyze_coop(games):
    """Lập bảng chéo Co-op và tính kết quả kiểm định độc lập."""
    coop = pd.crosstab(games.has_coop, games.tier).reindex(
        index=[0, 1], columns=TIERS, fill_value=0
    )
    chi = stats.chi2_contingency(coop)
    count = coop.to_numpy().sum()
    test = {
        "test": "Chi-square (Co-op × tier)",
        "statistic": chi.statistic,
        "p_value": chi.pvalue,
        "n": count,
        "min_expected": chi.expected_freq.min(),
        "cramers_v": np.sqrt(chi.statistic / count),
    }
    return coop, test


def adjusted_odds(games):
    """Ước lượng odds ratio nhóm cao sau khi xét các biến khác."""
    model_data = games.dropna(subset=["has_coop", "has_multiplayer"]).copy()
    genre_columns = []
    for index, genre in enumerate(CONTENT_GENRES):
        column = f"genre_{index}"
        values = model_data.content_genres.map(lambda labels: int(genre in labels))
        if values.nunique() > 1:
            model_data[column] = values
            genre_columns.append(column)
    terms = [
        "has_coop",
        "has_multiplayer",
        "log_price",
        "is_free",
        "C(release_year)",
        *genre_columns,
    ]
    model = smf.glm(
        "high_popularity ~ " + " + ".join(terms), data=model_data, family=Binomial()
    ).fit(cov_type="HC3")
    ci = model.conf_int()
    return pd.DataFrame(
        {
            "odds_ratio": np.exp(model.params),
            "ci_low": np.exp(ci[0]),
            "ci_high": np.exp(ci[1]),
            "p_value": model.pvalues,
        }
    )


def market_opportunities(games):
    recent = games.loc[games.release_year.between(MARKET_START_YEAR, LAST_YEAR)].copy()
    recent["paid_price"] = recent.original_price_usd.where(recent.is_free.eq(0))
    labels = recent.explode("content_genres").dropna(subset=["content_genres"])
    metrics = dict(
        games=("appid", "nunique"),
        high_games=("high_popularity", "sum"),
        median_price_usd=("paid_price", "median"),
        median_reviews=("total_reviews", "median"),
    )
    by_year = labels.groupby(["content_genres", "release_year"]).agg(**metrics).reset_index()
    overall = labels.groupby("content_genres").agg(**metrics).reset_index()
    for table in (overall, by_year):
        table["high_share"] = table.high_games / table.games
    return overall.sort_values("high_share", ascending=False), by_year


def hidden_gems(games, min_reviews=20, min_peers=30):
    eligible = games.loc[games.total_reviews.ge(min_reviews) & games.wilson.notna()]
    cohorts = eligible.explode("content_genres").dropna(subset=["content_genres"])
    benchmarks = []
    for (genre, _), group in cohorts.groupby(["content_genres", "release_year"]):
        if len(group) <= min_peers:
            continue
        scores = group.wilson.to_numpy()
        for index, row in enumerate(group.itertuples()):
            if row.tier == "Low":
                benchmarks.append(
                    {
                        "appid": row.appid,
                        "genre": genre,
                        "peer_wilson": np.median(np.delete(scores, index)),
                    }
                )
    columns = [
        "appid",
        "name",
        "release_year",
        "owners_min",
        "owners_max",
        "total_reviews",
        "positive_rate",
        "wilson",
    ]
    peers = pd.DataFrame(benchmarks, columns=["appid", "genre", "peer_wilson"])
    reference = (
        peers.groupby("appid")
        .agg(
            peer_wilson=("peer_wilson", "median"),
            compared_genres=("genre", ", ".join),
        )
        .reset_index()
    )
    candidates = eligible[columns].merge(reference, on="appid", validate="one_to_one")
    candidates["wilson_gap"] = candidates.wilson - candidates.peer_wilson
    return candidates.loc[candidates.wilson_gap.gt(0)].sort_values(
        ["wilson_gap", "total_reviews", "appid"], ascending=[False, False, True]
    )
