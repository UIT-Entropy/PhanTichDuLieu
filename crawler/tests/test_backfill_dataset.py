import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backfill_dataset import store_patch


def test_patch_only_missing_fields_without_overwriting_known_metadata():
    before = {"name": "Original", "genres": [], "price_usd": None}
    fresh = {
        "name": "Changed",
        "genres": ["Indie"],
        "price_usd": 9.99,
        "currency": "USD",
        "original_price_usd": 19.99,
        "discount_pct": 50,
        "is_free": False,
        "price_missing": False,
    }
    patch = store_patch(before, fresh)
    assert "name" not in patch
    assert patch["genres"] == ["Indie"]
    assert patch["price_usd"] == 9.99 and patch["currency"] == "USD"


def test_unavailable_paid_price_stays_missing_and_zero_is_not_free():
    before = {"is_free": False, "price_usd": None}
    assert "price_usd" not in store_patch(before, {"price_usd": None, "currency": None})
    patch = store_patch(before, {"price_usd": 0, "currency": "USD", "is_free": False})
    assert patch["price_usd"] == 0 and patch["is_free"] is False


def test_categories_patch_includes_matching_feature_flags():
    patch = store_patch(
        {"categories": []}, {"categories": ["Co-op"], "has_coop": True, "has_multiplayer": False}
    )
    assert patch["has_coop"] and patch["has_multiplayer"] is False
