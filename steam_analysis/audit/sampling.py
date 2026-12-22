"""Đối chiếu các nhóm AppID trên cùng bản danh mục SteamSpy đã lưu."""
import json
import random
from pathlib import Path
from zipfile import ZipFile

import pandas as pd

from ..config import HIGH_MIN, LOW_MAX, ROOT, SEED
RAW = ROOT / "data/raw"


def load_catalog():
    records = {}
    with ZipFile(RAW / "steamspy_catalog.zip") as archive:
        # Trùng AppID thì dùng trang có số thứ tự lớn hơn, giống Collector.discover.
        for file in sorted(archive.namelist(), key=lambda f: int(Path(f).stem)):
            for row in json.loads(archive.read(file))["data"].values():
                appid = int(row["appid"])
                if appid != 999999:
                    records[appid] = row
    return pd.DataFrame.from_dict(records, orient="index")


def compare_samples(games):
    checkpoint = json.loads((RAW / "first_checkpoint.json").read_text(encoding="utf-8"))
    catalog = load_catalog()
    ids = sorted(catalog.index)
    random.Random(SEED).shuffle(ids)
    first = ids[:checkpoint["attempted"]]
    # Đối chứng giả định: duyệt theo trang, giữ vị trí AppID xuất hiện đầu tiên.
    by_page = catalog.index[:len(first)]
    audit = pd.read_csv(RAW / "eligibility_audit.zip")
    eligible = audit.loc[audit.cohort.eq("at_21913"), "appid"]
    submitted = games.appid
    assert len(ids) == checkpoint["catalog"] and set(eligible) <= set(first)

    intervals = catalog.owners.str.replace(",", "", regex=False)
    bounds = intervals.str.split(" .. ", regex=False, expand=True).astype(int)
    reviews = catalog.positive + catalog.negative
    flags = pd.DataFrame({
        "low": bounds[1].le(LOW_MAX),
        "medium": bounds[1].gt(LOW_MAX) & bounds[0].lt(HIGH_MIN),
        "high": bounds[0].ge(HIGH_MIN),
        "no_reviews": reviews.eq(0),
        "reviews_100": reviews.ge(100),
        "positive_ccu": catalog.ccu.gt(0),
    })
    rows = []
    for stage, keys in [("catalog", ids), ("page_order", by_page), ("first_checkpoint", first),
                        ("pending", ids[len(first):]), ("eligible", eligible),
                        ("submitted", submitted)]:
        frame = flags.loc[keys]
        rows.append({"stage": stage, "games": len(frame), **frame.sum().to_dict()})
    counts = pd.DataFrame(rows)
    counts["high_share"] = counts.high / counts.games
    counts["reviews_100_share"] = counts.reviews_100 / counts.games
    return counts
