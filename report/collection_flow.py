"""Vẽ quy trình từ danh mục đến mẫu nộp. Chạy từ thư mục gốc của repo."""
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import pandas as pd

root = Path(__file__).resolve().parents[1]
raw = root / "data/raw"
first = json.loads((raw / "first_checkpoint.json").read_text(encoding="utf-8"))
audit = pd.read_csv(raw / "eligibility_audit.zip")
n = first["attempted"]
ok = first["eligible"]
scope = audit.decision.isin(["cached_description_review", "software_or_media_genres_without_gameplay_genre"]).sum()
kept = audit.decision.eq("kept").sum()
resumed = audit.cohort.eq("resumed").sum()
cache = audit.cohort.eq("cache").sum()
remaining = len(audit) - scope
assert ok + resumed + cache == len(audit)
assert sum(first["reasons"].values()) == n - ok


def fmt(x):
    return f"{x:,}".replace(",", ".")


fig, ax = plt.subplots(figsize=(12, 5.25))
fig.subplots_adjust(0, 0, 1, 1)
ax.set(xlim=(0, 12), ylim=(0, 5.25))
ax.axis("off")
ink = "#16395B"
stages = [
    (first["catalog"], "AppID trong danh mục"),
    (n, "mã đã xét khi ghi log"),
    (ok, "game đủ điều kiện"),
    (len(audit), "game trước khi chốt"),
    (remaining, "game đúng phạm vi"),
    (kept, "game trong Data.csv"),
]
for i, (count, label) in enumerate(stages):
    y = 4.86 - i * .89
    ax.add_patch(Rectangle((.08, y - .29), 4.97, .58, ec=ink, fc=ink if i == 5 else "#F2F6FA"))
    color = "white" if i == 5 else ink
    ax.text(.25, y, fmt(count), fontsize=16, weight="bold", color=color, va="center")
    ax.text(1.72, y, label, fontsize=15, color=color, va="center")
    if i < 5:
        ax.annotate("", (2.56, y - .60), (2.56, y - .29),
                    arrowprops=dict(arrowstyle="-|>", color=ink, lw=1.3, mutation_scale=13, shrinkA=0, shrinkB=0))

r = first["reasons"]
def line(y, value, label, bold=False):
    ax.text(6.76, y, value, ha="right", va="center", fontsize=15, weight="bold", color=ink)
    ax.text(6.96, y, label, va="center", fontsize=14.5, weight="bold" if bold else "normal")

line(4.87, fmt(first["catalog"] - n), "mã chưa xét tại mốc này")
line(4.25, fmt(n-ok), "mã chưa vào nhóm hợp lệ", True)
for j, (key, label) in enumerate([
    ("outside_years", "Ngoài giai đoạn 2016–2025"),
    ("unreleased_or_invalid_date", "Chưa ra mắt hoặc ngày không hợp lệ"),
    ("not_game", "Không thuộc loại game"),
    ("store_unavailable", "Store không trả thông tin sản phẩm"),
    ("fetch_failed", "Lỗi tải dữ liệu"),
]):
    line(3.78 - j * .414, fmt(r[key]), label)
line(1.47, "+" + fmt(resumed + cache), f"Chạy tiếp {resumed} game, khôi phục {cache} từ cache")
line(.94, "−" + fmt(scope), "Phần mềm, media và tiện ích")
line(.41, "−" + fmt(remaining-kept), "Game thiếu dữ liệu bắt buộc")
for y in [4.55,1.79]:
    ax.plot([5.55,11.9],[y,y],color="#9BAFBE",lw=.9)
fig.savefig(root / "report/figures/collection_flow.png", dpi=240)
plt.close(fig)
