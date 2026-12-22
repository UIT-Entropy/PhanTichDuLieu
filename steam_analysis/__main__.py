"""Chạy toàn bộ phân tích trên bộ dữ liệu đã nộp."""

import os

os.environ.setdefault("MPLBACKEND", "Agg")

from .dashboard import DEFAULT_DASHBOARD, export_dashboard
from .pipeline import run


def main():
    print("1/2  Phân tích dữ liệu, huấn luyện và đánh giá mô hình", flush=True)
    games = run()
    print("2/2  Xuất biểu đồ, dashboard và mô hình cho Studio", flush=True)
    export_dashboard(games=games)
    print("Hoàn tất. Mở", DEFAULT_DASHBOARD.with_name("index.html").resolve())


if __name__ == "__main__":
    main()
