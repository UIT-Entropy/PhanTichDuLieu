import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from product_scope import exclusion_reason, filter_game_scope


def test_legacy_game_type_does_not_admit_software_only_products():
    data = pd.DataFrame(
        [
            {
                "appid": 502570,
                "genres": ["Animation & Modeling", "Game Development"],
                "product_type": "game",
            },
            {
                "appid": 431730,
                "genres": ["Animation & Modeling", "Design & Illustration"],
                "product_type": "game",
            },
            {"appid": 1, "genres": ["Action"], "product_type": "game"},
        ]
    )
    kept, removed = filter_game_scope(data)
    assert kept.appid.tolist() == [1]
    assert set(removed.appid) == {502570, 431730}


def test_mixed_labels_do_not_remove_a_genuine_game():
    assert exclusion_reason(436180, ["Action", "Adventure", "Movie"]) is None
    assert exclusion_reason(1260310, ["Education", "Software Training"]) is None
    assert exclusion_reason(1876660, ["Education", "Software Training"]) is None
    assert exclusion_reason(3195790, ["Early Access"]) is None


def test_reviewed_utilities_are_excluded_despite_game_labels():
    assert exclusion_reason(1325860, ["Indie", "Simulation", "Utilities"])
    assert exclusion_reason(1118310, ["Free To Play"])
