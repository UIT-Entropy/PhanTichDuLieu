"""Ghép các biểu đồ Matplotlib thành sáu ảnh PNG từ bảng kết quả đã lưu."""

import argparse
import json
from pathlib import Path

from .config import DEFAULT_DATA, DEFAULT_OUTPUT, ROOT
from .data import run_signature
from .plots.boards import export_boards

DEFAULT_DASHBOARD = ROOT / "dashboard" / "figures"


def export_dashboard(data_path=DEFAULT_DATA, results=DEFAULT_OUTPUT, output=DEFAULT_DASHBOARD):
    run_info = results / "run_info.json"
    if not run_info.exists():
        raise ValueError("Chạy pipeline đến khi hoàn tất trước khi xuất dashboard.")
    if json.loads(run_info.read_text(encoding="utf-8")) != run_signature(data_path):
        raise ValueError("CSV, dữ liệu đối chiếu hoặc code đã thay đổi. Chạy lại pipeline trước khi xuất dashboard.")

    export_boards(results, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--results", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_DASHBOARD)
    args = parser.parse_args()
    export_dashboard(args.data, args.results, args.output)


if __name__ == "__main__":
    main()
