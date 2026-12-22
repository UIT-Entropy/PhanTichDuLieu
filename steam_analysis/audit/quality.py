"""Đối chiếu danh mục, chất lượng CSV và mẫu dùng cho từng phép phân tích."""

import json
from zipfile import ZipFile

import pandas as pd

from ..data import ROOT, LIST_COLUMNS, parse_list

CATALOG = ROOT / "data/raw/steamspy_catalog.zip"


def catalog_counts(games):
    ids = []
    with ZipFile(CATALOG) as archive:
        for file in archive.namelist():
            page = json.loads(archive.read(file))
            ids.extend(int(key) for key in page["data"])
    unique = set(ids)
    return [
        ("Danh mục", "Lượt AppID trên các trang", len(ids), "Có thể trùng giữa các trang"),
        ("Danh mục", "AppID riêng biệt", len(unique), "Dùng làm mốc đối chiếu"),
        ("Danh mục", "Lượt AppID trùng giữa các trang", len(ids) - len(unique),
         "Không tính thành game mới"),
        ("Ghép nguồn", "AppID của CSV ngoài danh mục", (~games.appid.isin(unique)).sum(),
         "Kiểm tra nguồn nếu khác 0"),
    ]


def eligibility_summary(games):
    """Đếm mỗi AppID đúng một lần, tách mốc theo dõi và phần bổ sung."""
    audit = pd.read_csv(ROOT / "data/raw/eligibility_audit.zip")
    kept = audit.loc[audit.decision.eq("kept"), "appid"]
    if not audit.appid.is_unique or set(kept) != set(games.appid):
        raise ValueError("Bảng đối chiếu AppID không khớp với bản nộp.")
    labels = {
        "software_or_media_genres_without_gameplay_genre": "Phần mềm hoặc nội dung không có nhãn gameplay",
        "cached_description_review": "Tiện ích xác định qua mô tả",
        "missing_price_usd+missing_currency": "Chỉ thiếu giá và tiền tệ",
        "missing_genres": "Chỉ thiếu thể loại",
        "missing_price_usd+missing_currency+missing_genres": "Thiếu giá, tiền tệ và thể loại",
        "missing_name+missing_price_usd+missing_currency": "Thiếu tên, giá và tiền tệ",
        "kept": "Giữ trong Data.csv",
    }
    counts = pd.crosstab(audit.decision, audit.cohort)
    counts = counts.loc[list(labels), ["at_21913", "resumed", "cache"]]
    counts["total"] = counts.sum(axis=1)
    return counts.rename(index=labels).reset_index()


def quality_report(games, path):
    rows = catalog_counts(games)
    rows.extend([
        ("CSV", "AppID trùng", games.appid.duplicated().sum(), "Mỗi game một dòng"),
        ("CSV", "Game chưa có review", games.total_reviews.eq(0).sum(), "Giữ trong mẫu mô tả và ML"),
        ("CSV", "Thiếu Metacritic", games.metacritic_score.isna().sum(), "Không dùng làm đầu vào"),
    ])
    source = pd.read_csv(path, usecols=LIST_COLUMNS)
    for column in LIST_COLUMNS:
        labels = source[column].map(parse_list)
        repeated = labels.map(lambda items: len(items) != len(set(items)))
        rows.append((column, "Game có nhãn lặp", repeated.sum(), "Giữ lần đầu của mỗi nhãn"))
        rows.append((column, "Danh sách rỗng", labels.map(len).eq(0).sum(), "Không suy diễn là không hỗ trợ"))

    price = games.loc[games.is_free.eq(0), "original_price_usd"]
    q1, q3 = price.quantile([0.25, 0.75])
    fence = q3 + 1.5 * (q3 - q1)
    rows.append(("Giá trả phí", f"Giá trên {fence:.2f} USD", price.gt(fence).sum(),
                 "Giữ giá hợp lệ, dùng ln(1 + giá)"))
    return pd.DataFrame(rows, columns=["source", "check", "count", "action"])


def regression_steps(games):
    count = games.languages.map(len)
    reported = games.loc[count.gt(0)]
    comparable = games.loc[count.between(1, 29)]
    complete = comparable.dropna(subset=["has_coop", "has_multiplayer"])
    return [("Toàn mẫu", games), ("Có ngôn ngữ", reported),
                        ("Từ 1 đến 29 ngôn ngữ", comparable), ("Đủ tính năng", complete)]


def sample_flow(games):
    rows = []
    previous = len(games)
    for step, frame in regression_steps(games):
        rows.append([step, previous - len(frame), len(frame), frame.high_popularity.sum(),
                     frame.high_popularity.mean()])
        previous = len(frame)
    return pd.DataFrame(rows, columns=["step", "excluded", "games", "high", "share"])
