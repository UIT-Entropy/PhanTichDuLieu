"""Đọc Data.csv trước khi đổi kiểu, gộp nhãn và tạo biến phân tích."""

import pandas as pd

from ..data import ROOT


def profile_csv(path):
    # Đọc nguyên văn để tên như "NA" không bị pandas đổi thành NaN.
    raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    blank = raw.apply(lambda column: column.str.strip().eq(""))
    fields = pd.DataFrame({
        "field": raw.columns,
        "blank": blank.sum().values,
        "blank_rate": blank.mean().values,
        "empty_list": raw.eq("[]").sum().values,
        "distinct": raw.mask(blank).nunique().values,
    })
    summary = {
        "rows": len(raw), "columns": len(raw.columns),
        "blank_cells": int(blank.sum().sum()),
        "affected_rows": int(blank.any(axis=1).sum()),
        "affected_columns": int(blank.any().sum()),
        "duplicate_rows": int(raw.duplicated().sum()),
    }
    if "appid" in raw:
        ids = raw.appid[~blank.appid].str.strip()
        summary["duplicate_ids"] = int(ids.duplicated().sum())
    if "name" in raw:
        names = raw.name[~blank.name]
        summary["repeated_names"] = int(names[names.duplicated()].nunique())
        summary["extra_names"] = int(names.duplicated().sum())
    if {"is_free", "discount_percent"} <= set(raw):
        free = raw.is_free.str.lower().eq("true")
        summary["free_missing_discount"] = int((free & blank.discount_percent).sum())
    return pd.DataFrame([summary]), fields


def required_field_audit():
    """Nhật ký chỉ lưu lý do loại. Một AppID có thể thiếu nhiều trường."""
    audit = pd.read_csv(ROOT / "data/raw/eligibility_audit.zip")
    in_scope = audit.decision.eq("kept") | audit.decision.str.startswith("missing_")
    reasons = audit.loc[in_scope, "decision"]
    missing = reasons[reasons.str.startswith("missing_")]
    fields = missing.str.split("+", regex=False).explode().str.removeprefix("missing_")
    counts = fields.value_counts().rename_axis("field").reset_index(name="missing")
    counts["checked"] = len(reasons)
    counts["excluded_games"] = len(missing)
    return counts
