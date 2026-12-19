"""Insight 3. Game ít owners có điểm Wilson cao hơn các game cùng nhóm."""

import numpy as np
import pandas as pd


class HiddenGemsInsight:
    def __init__(self, games, min_peers=30):
        self.games = games.loc[games.wilson.notna()]
        self.min_peers = min_peers

    def run(self):
        return {
            "hidden_gems": self.find(20),
            "hidden_gems_50_reviews": self.find(50),
        }

    def find(self, min_reviews):
        eligible = self.games.loc[self.games.total_reviews.ge(min_reviews)]
        cohorts = eligible.explode("content_genres").dropna(subset=["content_genres"])
        benchmarks = []
        for (genre, _), group in cohorts.groupby(["content_genres", "release_year"]):
            if len(group) <= self.min_peers:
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
