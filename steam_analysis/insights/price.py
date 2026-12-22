from itertools import combinations

import pandas as pd
from scipy import stats

from ..config import TIERS


class PriceAnalysis:
    def __init__(self, games):
        self.games = games

    def run(self):
        prices, price_test, pairs = self.analyze_paid_prices()
        return {
            "price_by_tier": prices,
            "statistical_tests": pd.DataFrame([price_test]),
            "price_posthoc": pairs,
        }

    @staticmethod
    def describe_prices(paid):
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
        return prices

    def analyze_paid_prices(self):
        """So sánh trung bình log giá của ba nhóm bằng Welch ANOVA."""
        paid = self.games.loc[self.games.is_free.eq(0)]
        prices = self.describe_prices(paid)
        samples = [paid.loc[paid.tier.eq(tier), "log_price"].to_numpy() for tier in TIERS]
        welch = stats.f_oneway(*samples, equal_var=False)
        test = {
            "test": "Welch ANOVA (log1p USD)",
            "statistic": welch.statistic,
            "p_value": welch.pvalue,
            "n": len(paid),
            "skew_price": paid.original_price_usd.skew(),
            "skew_log_price": paid.log_price.skew(),
        }
        pairs = self.games_howell(samples, welch.pvalue)
        return prices, test, pairs

    @staticmethod
    def games_howell(samples, p_value):
        """Hậu kiểm theo cặp khi kiểm định tổng thể có ý nghĩa."""
        rows = []
        if p_value < 0.05:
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

        return pd.DataFrame(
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
