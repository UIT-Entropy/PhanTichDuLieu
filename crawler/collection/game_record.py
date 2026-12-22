import math
import re
from datetime import datetime
from bs4 import BeautifulSoup


CORE_COLUMNS = """appid name release_date developers publishers genres categories tags is_free
is_early_access supported_languages windows mac linux metacritic_score header_image
price_usd original_price_usd discount_pct currency owners_range_raw owners_min owners_max
positive_reviews negative_reviews peak_ccu_yesterday avg_playtime_forever_min
median_playtime_forever_min avg_playtime_2weeks_min release_year game_age_days total_reviews
positive_rate wilson_score price_tier popularity_tier crawled_at""".split()


def number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) and value >= 0 else None
    except (ValueError, TypeError):
        return None


def owners_range(value):
    match = re.fullmatch(r"\s*([\d,]+)\s*\.\.\s*([\d,]+)\s*", str(value))
    if not match:
        return None, None
    low, high = (int(v.replace(",", "")) for v in match.groups())
    return (low, high) if low <= high else (None, None)


def wilson(positive, negative):
    if positive is None or negative is None or positive + negative == 0:
        return None
    n = positive + negative
    p, z = positive / n, 1.959963984540054
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (
        1 + z * z / n
    )


def release_date(data):
    raw = data.get("release_date") or {}
    if raw.get("coming_soon") is not False:
        return None
    for fmt in ("%b %d, %Y", "%d %b, %Y", "%d %b %Y", "%B %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw.get("date", ""), fmt).date()
        except (ValueError, TypeError):
            pass
    return None


def engagement_status(value, zero_status):
    if value is None:
        return "missing"
    if value == 0:
        return zero_status
    return "reported_nonzero"


def sanitize_engagement(row):
    playtime_fields = (
        "avg_playtime_forever_min",
        "median_playtime_forever_min",
        "avg_playtime_2weeks_min",
    )
    for field in playtime_fields:
        raw = row.get(field + "_raw", row.get(field))
        row[field + "_raw"] = raw
        row[field + "_status"] = engagement_status(raw, "source_zero_unverified")
        row[field] = None if raw == 0 else raw

    ccu = row.get("peak_ccu_yesterday")
    row["peak_ccu_yesterday_status"] = engagement_status(ccu, "source_zero_reported")
    return row


def normalize(appid, store, spy, store_at, spy_at, snapshot_date):
    date = release_date(store)
    platforms = store.get("platforms") or {}
    genres = [g["description"] for g in store.get("genres", []) if g.get("description")]
    categories = [g["description"] for g in store.get("categories", []) if g.get("description")]
    tags = list(spy.get("tags") or {})
    free = store.get("is_free") if isinstance(store.get("is_free"), bool) else None
    price = store.get("price_overview") or {}
    currency = price.get("currency")
    final = number(price.get("final")) if currency == "USD" else None
    initial = number(price.get("initial")) if currency == "USD" else None
    positive, negative = number(spy.get("positive")), number(spy.get("negative"))
    total = positive + negative if positive is not None and negative is not None else None
    low, high = owners_range(spy.get("owners"))
    languages = BeautifulSoup(store.get("supported_languages") or "", "html.parser").get_text(" ")
    languages = languages.split("* languages with full audio support")[0]
    row = dict.fromkeys(CORE_COLUMNS)
    row.update(
        appid=int(appid),
        name=store.get("name"),
        release_date=date.isoformat() if date else None,
        developers=store.get("developers") or [],
        publishers=store.get("publishers") or [],
        genres=genres,
        categories=categories,
        tags=tags,
        is_free=free,
        is_early_access="Early Access" in genres or "Early Access" in tags,
        supported_languages=[
            v.strip().replace("*", "").strip() for v in languages.split(",") if v.strip()
        ],
        windows=platforms.get("windows"),
        mac=platforms.get("mac"),
        linux=platforms.get("linux"),
        metacritic_score=(store.get("metacritic") or {}).get("score"),
        header_image=store.get("header_image"),
        price_usd=0.0 if free is True else final / 100 if final is not None else None,
        original_price_usd=0.0 if free is True else initial / 100 if initial is not None else None,
        discount_pct=number(price.get("discount_percent")),
        currency=currency or ("USD" if free is True else None),
        owners_range_raw=spy.get("owners"),
        owners_min=low,
        owners_max=high,
        positive_reviews=positive,
        negative_reviews=negative,
        peak_ccu_yesterday=number(spy.get("ccu")),
        avg_playtime_forever_min=number(spy.get("average_forever")),
        median_playtime_forever_min=number(spy.get("median_forever")),
        avg_playtime_2weeks_min=number(spy.get("average_2weeks")),
        release_year=date.year if date else None,
        game_age_days=(datetime.fromisoformat(snapshot_date).date() - date).days if date else None,
        total_reviews=total,
        positive_rate=positive / total if total else None,
        wilson_score=wilson(positive, negative),
        crawled_at=max(store_at, spy_at),
        snapshot_date=snapshot_date,
        store_fetched_at=store_at,
        steamspy_fetched_at=spy_at,
        product_type=store.get("type"),
        price_missing=free is not True and final is None,
        reviews_missing=total is None,
        owners_missing=low is None,
        has_multiplayer="Multi-player" in categories,
        has_coop=any("co-op" in c.lower() for c in categories),
    )
    # Source-wide zero playtime is not evidence of actual zero engagement.
    # Preserve original measurements; expose uncertainty instead of inventing data.
    return sanitize_engagement(row)


def reviews_complete(row, default_cap=200):
    if "reviewer_collection_complete" in row:
        return row["reviewer_collection_complete"]
    cap = row.get("reviewer_review_cap", default_cap)
    return row.get("reviewer_history_exhausted", False) or row.get("reviewer_reviews_collected", 0) >= cap


def parse_candidate(appid, result, spy, config):
    """Dùng cùng điều kiện cho phản hồi Store trực tiếp và khi đọc lại cache."""
    entry = result["data"].get(str(appid), {})
    if entry.get("success") is not True:
        return None, "store_unavailable"
    data = entry["data"]
    date = release_date(data)
    if data.get("type") != "game":
        return None, "not_game"
    if not date:
        return None, "unreleased_or_invalid_date"
    if not config["start_year"] <= date.year <= config["end_year"]:
        return None, "outside_years"
    row = normalize(
        appid, data, spy, result["fetched_at"], spy["_fetched_at"], config["snapshot_date"]
    )
    return row, "eligible"
