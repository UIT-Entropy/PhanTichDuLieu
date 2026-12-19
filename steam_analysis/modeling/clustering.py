"""Khám phá các nhóm game theo giá, tính năng và số ngôn ngữ hỗ trợ."""

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


def cluster_games(games, output, log_languages=False):
    output.mkdir(parents=True, exist_ok=True)
    sample = games.dropna(subset=["has_coop", "has_multiplayer"]).copy()
    sample["language_count"] = sample.languages.map(len)
    fields = ["log_price", "has_coop", "has_multiplayer", "language_count"]
    features = sample[fields].copy()
    if log_languages:
        features["language_count"] = np.log1p(features.language_count)
    scores = []
    best_score = -2
    for k in range(2, 7):
        pipeline = Pipeline(steps=[
            ("scale", StandardScaler()),
            ("cluster", KMeans(n_clusters=k, random_state=42, n_init=10)),
        ])
        labels = pipeline.fit_predict(features)
        scaled = pipeline.named_steps["scale"].transform(features)
        score = silhouette_score(scaled, labels, sample_size=3000, random_state=42)
        scores.append({"k": k, "silhouette": score})
        if score > best_score:
            best_score = score
            sample["cluster"] = labels + 1

    profiles = sample.groupby("cluster").agg(
        games=("appid", "size"),
        median_price=("original_price_usd", "median"),
        coop_share=("has_coop", "mean"),
        multiplayer_share=("has_multiplayer", "mean"),
        median_languages=("language_count", "median"),
        high_share=("high_popularity", "mean"),
    )
    profiles.to_csv(output / "cluster_profiles.csv")
    sample[["appid", "cluster"]].to_csv(output / "game_clusters.csv", index=False)
    pd.DataFrame(scores).to_csv(output / "cluster_scores.csv", index=False)
