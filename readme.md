# Đồ án phân tích độ phổ biến của game Steam

Xem [tài liệu giải thích code và luồng thuyết trình](report/HUONG_DAN_CODE.md), [hướng dẫn chạy đồ án](report/README_Steam_Analysis.md) và [notebook CRISP-DM](notebooks/04-steam-analysis.ipynb). Chạy từ thư mục gốc bằng `python -m steam_analysis.pipeline` sau khi cài `requirements-analysis.txt`.

## Thu thập dữ liệu Steam

[Mã nguồn crawler](notebooks/01_Data_collection/research_pipeline.py) · [Hướng dẫn chạy và tiếp tục từ cache](notebooks/01_Data_collection/RESEARCH_PIPELINE.md) · [Bộ kiểm thử](notebooks/01_Data_collection/tests)

Chạy `python notebooks/01_Data_collection/main.py --help` để xem các bước thu thập từ SteamSpy và Steam Store. [reviewer_playtime.py](notebooks/01_Data_collection/reviewer_playtime.py) bổ sung thời gian chơi của người viết đánh giá từ Steam User Reviews. [export_single_dataset.py](notebooks/01_Data_collection/export_single_dataset.py) với `--mode submission` xuất 31 cột theo định dạng [Data.csv](data/Data.csv). Có thể dùng ngay bản 20.415 game đã chốt để chạy phân tích. Lần thu thập mới có thể cho số liệu khác.
