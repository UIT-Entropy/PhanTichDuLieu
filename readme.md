# Đồ án phân tích độ phổ biến của game Steam

Xem [tài liệu giải thích code và luồng thuyết trình](report/HUONG_DAN_CODE.md), [hướng dẫn chạy đồ án](report/README_Steam_Analysis.md) và [notebook CRISP-DM](notebooks/steam_analysis.ipynb). Chạy từ thư mục gốc bằng `python -m steam_analysis.pipeline` sau khi cài `requirements-analysis.txt`.

## Các thư mục trong đồ án

| Thư mục | Nội dung |
| --- | --- |
| `crawler/` | Thu thập dữ liệu từ Steam, kiểm tra chất lượng và xuất CSV. |
| `data/` | Bộ dữ liệu 20.415 game dùng trong báo cáo. |
| `steam_analysis/` | Tiền xử lý, phân tích ba câu hỏi nghiên cứu, kiểm định và huấn luyện mô hình. |
| `notebooks/` | Notebook trình bày sáu bước CRISP-DM. |
| `dashboard/` | Mở `index.html` để xem kết quả hoặc `studio.html` để thử cấu hình game. |
| `report/` | Báo cáo PDF, nguồn LaTeX, hình và hướng dẫn đọc code. |

## Đọc code để trình bày

1. Mở `crawler/research_pipeline.py` để xem cách lập danh sách game. Hàm `sample_and_export` gọi các bước chọn mẫu và xuất dữ liệu trong `crawler/sampling.py`.
2. Trong `steam_analysis/pipeline.py`, đọc `run` từ trên xuống. Hàm `analyze_games` gọi ba phân tích trong `insights.py`. Hàm `save_analysis_tables` ghi các bảng dùng trong báo cáo.
3. Mở `steam_analysis/models.py` để xem cách chia tập và so sánh ba mô hình. Theo `StoreFeatures` sang `store_features.py` để giải thích đầu vào. Theo `fit_mlp` sang `neural_network.py` để giải thích vòng huấn luyện.
4. Mở `dashboard/index.html` để trình bày kết quả. Trang `dashboard/studio.html` dùng các script trong `dashboard/studio/` để thử cấu hình game.

## Thu thập dữ liệu Steam

[Mã nguồn crawler](crawler/research_pipeline.py) · [Hướng dẫn chạy và tiếp tục từ cache](crawler/README.md) · [Bộ kiểm thử](crawler/tests)

Chạy `python crawler/main.py --help` để xem các bước thu thập từ SteamSpy và Steam Store. [reviewer_playtime.py](crawler/reviewer_playtime.py) bổ sung thời gian chơi của người viết đánh giá từ Steam User Reviews. [export_single_dataset.py](crawler/export_single_dataset.py) với `--mode submission` xuất 31 cột theo định dạng [Data.csv](data/Data.csv). Có thể dùng ngay bản 20.415 game đã chốt để chạy phân tích. Lần thu thập mới có thể cho số liệu khác.
