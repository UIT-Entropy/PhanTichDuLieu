"""Phân biệt game với các công cụ và phần mềm cùng có mặt trên Steam."""

from pathlib import Path
from crawler.runtime.storage import read_json


GAMEPLAY_GENRES = {
    "Action", "Adventure", "Casual", "Indie", "Massively Multiplayer",
    "Racing", "RPG", "Simulation", "Sports", "Strategy",
}
SOFTWARE_GENRES = {
    "Utilities", "Design & Illustration", "Animation & Modeling", "Game Development",
    "Audio Production", "Software Training", "Web Publishing", "Photo Editing",
    "Video Production", "Accounting", "Movie",
}
# Các ngoại lệ đã đối chiếu với mô tả Store lưu trong cache.
REVIEWED = read_json(Path(__file__).with_name("reviewed_products.json"))


def exclusion_reason(appid, genres):
    if int(appid) in REVIEWED["educational_games"]:
        return None
    if str(appid) in REVIEWED["utilities"]:
        return "cached_description_review: " + REVIEWED["utilities"][str(appid)]
    labels = set(genres)
    if labels & SOFTWARE_GENRES and not labels & GAMEPLAY_GENRES:
        return "software_or_media_genres_without_gameplay_genre"
    return None


def filter_game_scope(frame):
    reasons = [exclusion_reason(appid, genres) for appid, genres in zip(frame.appid, frame.genres)]
    mask = [reason is None for reason in reasons]
    kept = frame.loc[mask].copy()
    removed = frame.loc[[not value for value in mask]].copy()
    removed["scope_exclusion_reason"] = [reason for reason in reasons if reason is not None]
    return kept, removed
