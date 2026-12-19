"""Insight 1. Giá và Co-op liên hệ thế nào với nhóm owners?"""

from itertools import combinations

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.formula.api as smf
from statsmodels.genmod.families import Binomial

from ..data import CONTENT_GENRES, TIERS


class PriceCoopInsight:
    def __init__(self, games):
        self.games = games

    def run(self):
        prices, price_test, pairs = self.analyze_paid_prices()
        coop, coop_test = self.analyze_coop()
        return {
            "price_by_tier": prices,
            "coop_by_tier": coop,
            "statistical_tests": pd.DataFrame([price_test, coop_test]),
            "price_posthoc": pairs,
            "adjusted_odds": self.adjusted_odds(),
        }

    def analyze_paid_prices(self):
        """Mô tả giá USD, kiểm định và hậu kiểm trên log giá game trả phí."""
        paid = self.games.loc[self.games.is_free.eq(0)]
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


    def analyze_coop(self):
        """Lập bảng chéo Co-op và tính kết quả kiểm định độc lập."""
        coop = pd.crosstab(self.games.has_coop, self.games.tier).reindex(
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


    def adjusted_odds(self):
        """Ước lượng odds ratio nhóm cao sau khi xét các biến khác."""
        model_data = self.games.dropna(subset=["has_coop", "has_multiplayer"]).copy()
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
