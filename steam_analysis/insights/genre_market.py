"""Insight 2. Tỷ lệ game nhóm owners cao theo thể loại và năm."""

from ..data import LAST_YEAR, MARKET_START_YEAR


class GenreMarketInsight:
    def __init__(self, games, start_year=MARKET_START_YEAR, end_year=LAST_YEAR):
        self.games = games.loc[games.release_year.between(start_year, end_year)]

    def run(self):
        recent = self.games.copy()
        recent["paid_price"] = recent.original_price_usd.where(recent.is_free.eq(0))
        labels = recent.explode("content_genres").dropna(subset=["content_genres"])
        overall = self.summarize(labels, ["content_genres"])
        by_year = self.summarize(labels, ["content_genres", "release_year"])
        return {
            "market_by_genre": overall.sort_values("high_share", ascending=False),
            "market_by_genre_year": by_year,
        }

    @staticmethod
    def summarize(labels, columns):
        table = labels.groupby(columns).agg(
            games=("appid", "nunique"),
            high_games=("high_popularity", "sum"),
            median_price_usd=("paid_price", "median"),
            median_reviews=("total_reviews", "median"),
        ).reset_index()
        table["high_share"] = table.high_games / table.games
        return table
