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

## Thu thập dữ liệu Steam

[Mã nguồn crawler](crawler/research_pipeline.py) · [Hướng dẫn chạy và tiếp tục từ cache](crawler/README.md) · [Bộ kiểm thử](crawler/tests)

Chạy `python crawler/main.py --help` để xem các bước thu thập từ SteamSpy và Steam Store. [reviewer_playtime.py](crawler/reviewer_playtime.py) bổ sung thời gian chơi của người viết đánh giá từ Steam User Reviews. [export_single_dataset.py](crawler/export_single_dataset.py) với `--mode submission` xuất 31 cột theo định dạng [Data.csv](data/Data.csv). Có thể dùng ngay bản 20.415 game đã chốt để chạy phân tích. Lần thu thập mới có thể cho số liệu khác.
