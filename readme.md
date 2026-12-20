# Đồ án phân tích độ phổ biến của game Steam

Xem [tài liệu giải thích code và luồng thuyết trình](report/HUONG_DAN_CODE.md), [hướng dẫn chạy đồ án](report/README_Steam_Analysis.md) và [notebook CRISP-DM](notebooks/steam_analysis.ipynb). Chạy từ thư mục gốc bằng `python -m steam_analysis.pipeline` sau khi cài `requirements-analysis.txt`.

## Các thư mục trong đồ án

| Thư mục | Nội dung |
| --- | --- |
| `crawler/` | Thu thập dữ liệu từ Steam, kiểm tra chất lượng và xuất CSV. |
| `data/raw/` | 87 trang phản hồi JSON của danh mục SteamSpy trong [steamspy_catalog.zip](data/raw/steamspy_catalog.zip). |
| `data/processed/` | [Data.csv](data/processed/Data.csv) gồm 20.415 game sau khi ghép nguồn, lọc và chọn 31 cột. |
| `steam_analysis/` | Tiền xử lý, phân tích ba câu hỏi nghiên cứu, kiểm định và huấn luyện mô hình. |
| `notebooks/` | Notebook trình bày sáu bước CRISP-DM. |
| `dashboard/` | Mở `index.html` để xem kết quả hoặc `studio.html` để thử cấu hình game. |
| `report/` | [Báo cáo Nhóm 27 (PDF)](report/Nhom27_Bao_cao.pdf), [bản Word theo mẫu](report/Nhom27_Bao_cao.docx), [workbook phân tích](report/Nhom27_Workbook.xlsx) và hướng dẫn đọc code. |

## Thư mục theo chức năng

- `crawler/collection/` gọi API, lập danh sách game và bổ sung playtime.
- `crawler/processing/` chọn mẫu, kiểm tra phạm vi game, xử lý giá trị thiếu và xuất bảng.
- `crawler/runtime/` đọc ghi cache và theo dõi tiến độ.
- [price_coop.py](steam_analysis/insights/price_coop.py) kiểm định giá và Co-op theo nhóm owners.
- [genre_market.py](steam_analysis/insights/genre_market.py) so sánh thể loại theo năm.
- [hidden_gems.py](steam_analysis/insights/hidden_gems.py) tìm game ít owners được đánh giá cao.
- `steam_analysis/modeling/` chứa bộ mã hóa dữ liệu, mô hình phân loại và mạng MLP.
- `dashboard/assets/` chứa CSS và JavaScript của dashboard. Mã riêng của demo dự đoán nằm trong `dashboard/studio/`.

## Đọc code để trình bày

1. Mở `crawler/collection/research_pipeline.py` để xem cách lập danh sách game. Hàm `sample_and_export` gọi các bước chọn mẫu và xuất dữ liệu trong `crawler/processing/sampling.py`.
2. Trong `steam_analysis/pipeline.py`, đọc `run` từ trên xuống. Hàm `analyze_games` gọi `run()` của từng class trong `insights/`. Module [reporting.py](steam_analysis/reporting.py) ghi CSV và tóm tắt kết quả.
3. Mở [temporal_cv.py](steam_analysis/modeling/temporal_cv.py) để xem cách chia tập và so sánh sáu mô hình. [models.py](steam_analysis/modeling/models.py) ghép `StoreFeatures` và từng bộ phân loại bằng `Pipeline(steps=...)` theo Bài 05, slide 37. Theo `StoreFeatures` sang `store_features.py` để giải thích đầu vào. Theo `fit_mlp` sang `neural_network.py` để giải thích vòng huấn luyện.
4. Mở `dashboard/index.html` để trình bày kết quả. Trang `dashboard/studio.html` dùng các script trong `dashboard/studio/` để thử cấu hình game.

## Thu thập dữ liệu Steam

[Mã nguồn crawler](crawler/collection/research_pipeline.py) · [Hướng dẫn chạy và tiếp tục từ cache](crawler/README.md)

Chạy `python -m crawler.main --help` để xem các bước thu thập từ SteamSpy và Steam Store. [reviewer_playtime.py](crawler/collection/reviewer_playtime.py) bổ sung thời gian chơi của người viết đánh giá từ Steam User Reviews. [export_single_dataset.py](crawler/processing/export_single_dataset.py) với `--mode submission` xuất 31 cột theo định dạng [Data.csv](data/processed/Data.csv). Có thể dùng ngay bản 20.415 game đã chốt để chạy phân tích. Lần thu thập mới có thể cho số liệu khác.

## Dashboard dùng khi thuyết trình

[Tổng quan EDA](dashboard/index.html) → [Ba insight](dashboard/insights.html) → [Đánh giá ML/DL](dashboard/models.html). Trang EDA mở ở chế độ Thị trường, chuyển sang Phân bố owners để xem biểu đồ cột. Mỗi trang mở độc lập bằng trình duyệt. Các bộ lọc năm, giá và thể loại đi theo liên kết điều hướng. Điểm CV và test giữ nguyên khi lọc.

Mỗi trang tập trung vào một câu hỏi theo [hướng dẫn thiết kế của Tableau](https://help.tableau.com/current/pro/desktop/en-us/dashboards_best_practices.htm). Biểu đồ phân bố owners dùng ba thanh ngang có cùng gốc và cùng thang 0–100% để so sánh trực tiếp, kèm cỡ mẫu. Cách mã hóa này dựa trên [nghiên cứu nhận thức biểu đồ của Heer và Bostock](https://idl.uw.edu/papers/crowdsourcing-graphical-perception) và [hướng dẫn biểu đồ của Microsoft](https://learn.microsoft.com/en-us/power-bi/create-reports/service-dashboards-design-tips).

### Đối chiếu kết quả trong báo cáo

Trên 4.854 game phát hành năm 2024–2025, hồi quy logistic đa lớp đạt F1-macro 0,454 và MLP đạt 0,455. Trong 213 game thuộc nhóm có nhiều người sở hữu nhất, logistic nhận diện đúng 91 game, MLP nhận diện đúng 79 game. Báo cáo dùng logistic để giải thích kết quả. Nhóm giữ nguyên lựa chọn cho Studio dựa trên các năm trước khi kiểm tra.

### Chọn mô hình cho Studio

[So sánh theo năm](dashboard/models.html) dùng F1-macro trung bình bốn lượt 2020–2023. MLP đạt 0,513 và CatBoost đạt 0,508. Pipeline học lại MLP trên 15.561 game đến hết 2023, rồi xuất trọng số cho [Studio](dashboard/studio.html). Chi tiết cách chọn tham số nằm trong [hướng dẫn code](report/HUONG_DAN_CODE.md).
