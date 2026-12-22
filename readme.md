# Phân tích và dự đoán độ phổ biến của game trên Steam

Nhóm 27 · DS111 · 20.415 game phát hành từ 2016 đến 2025

Nhóm phân tích mối liên hệ giữa ngày ra mắt, hỗ trợ tiếng Việt và khả năng đạt 100.000 owners. Phần dự đoán kiểm tra xem mô hình có bỏ sót game phổ biến khi studio sàng lọc ý tưởng hay không.

[Báo cáo PDF](report/Nhom27_Bao_cao.pdf) · [Báo cáo Word](report/Nhom27_Bao_cao.docx) · [Slide](report/Nhom27_Slides.pdf) · [Workbook](report/Nhom27_Workbook.xlsx) · [Notebook có kết quả](notebooks/steam_analysis.ipynb)

## Dashboard

Mở từng ảnh PNG trực tiếp trên GitHub. Ở mục 6.2 của báo cáo, mỗi lựa chọn trên bản demo tương ứng với một ảnh ở dòng 4 bên dưới. Cả ba ảnh dùng cùng tập test.

| Nội dung | Ảnh | Điểm cần đối chiếu |
|---|---|---|
| 1. Phân bố mẫu | [EDA](dashboard/figures/eda.png) | Tỷ trọng ba nhóm owners theo năm và thể loại |
| 2. Lịch ra mắt và hỗ trợ tiếng Việt | [Hai phép so sánh](dashboard/figures/insights.png) | Tỷ lệ quan sát và odds ratio sau điều chỉnh |
| 3. So sánh mô hình | [ML/DL](dashboard/figures/models.png) | F1-macro trên validation và test |
| 4. Game phổ biến bị bỏ sót | [Giá](dashboard/figures/checks_price_band.png) · [Thể loại](dashboard/figures/checks_content_genres.png) · [Năm](dashboard/figures/checks_release_year.png) | Số game nhóm cao mà MLP nhận diện đúng trong từng phân khúc |

## Chạy toàn bộ đồ án một lần

Tải và giải nén toàn bộ repo hoặc dùng Git để clone. Giữ nguyên cấu trúc thư mục.

**Windows** — Cài Python 3.12–3.14 bản 64-bit có lệnh `python`, sau đó nhấp đúp [run.cmd](run.cmd). Lần đầu cần Internet để cài thư viện vào `.venv`. Khi thấy dòng “Hoàn tất”, xem sáu ảnh trong [dashboard/figures](dashboard/figures).

**Terminal** — Nếu dùng môi trường Python riêng, chạy từ thư mục gốc. Chỉ cần cài thư viện một lần.

```bash
python -m pip install -r requirements-analysis.txt
python -m steam_analysis
```

Chọn một trong hai cách. Lệnh đọc [Data.csv](data/processed/Data.csv) và các tệp kiểm tra mẫu trong [data/raw](data/raw), chạy EDA, kiểm định, hồi quy, huấn luyện và đánh giá theo năm, sau đó ghép biểu đồ thành ảnh PNG bằng Matplotlib. Không cần khóa API, thu thập lại dữ liệu hoặc chạy thêm notebook.

Các bảng CSV, ảnh thành phần và mô hình nằm trong `outputs/steam_analysis/`. Mở `summary.md` để xem tóm tắt. Báo cáo, slide, workbook và notebook trong repo là bản đã xuất sẵn.

## Đọc mã theo quy trình

1. [Điểm bắt đầu](steam_analysis/__main__.py) gọi [Pipeline](steam_analysis/pipeline.py) một lần rồi [xuất dashboard](steam_analysis/dashboard.py).
2. [config.py](steam_analysis/config.py) lưu các mốc năm, ngưỡng owners và seed. [audit](steam_analysis/audit/) kiểm tra cách chọn mẫu và dữ liệu thiếu, trùng. [data.py](steam_analysis/data.py) chuẩn hóa kiểu dữ liệu và tạo biến.
3. [insights](steam_analysis/insights/) phân tích giá, thể loại, ngày phát hành và ngôn ngữ. Hồi quy nhị phân dùng 20.137 game đủ thông tin. Phân loại ba nhóm owners dùng 20.415 game.
4. [splits.py](steam_analysis/modeling/splits.py) chia tập theo năm. [temporal_cv.py](steam_analysis/modeling/temporal_cv.py) chọn tham số ở năm cuối của tập huấn luyện rồi chấm năm tiếp theo. [diagnostics.py](steam_analysis/modeling/diagnostics.py) kiểm tra đặc trưng, so cấu hình và đếm lỗi theo phân khúc.
5. [studio_export.py](steam_analysis/modeling/studio_export.py) huấn luyện lại MLP và đánh giá trên hai năm cuối. [plots](steam_analysis/plots/) vẽ các biểu đồ và ghép dashboard bằng Matplotlib. [reporting.py](steam_analysis/reporting.py) ghi kết quả ra tệp.

[Hướng dẫn code và vấn đáp](report/HUONG_DAN_CODE.md) · [Đối chiếu số liệu, bảng và slide](report/README_Steam_Analysis.md) · [Nguồn dữ liệu](data/raw/README.md) · [Cách thu thập lại nếu cần](crawler/README.md)

## Các mốc để đối chiếu

- Bốn lượt đánh giá 2020–2023. MLP đạt F1-macro trung bình 0,5127, CatBoost đạt 0,5080.
- Tập kiểm tra 2024–2025 gồm 4.854 game. MLP đạt F1-macro 0,455, Logistic Regression đạt 0,454. Khoảng tin cậy 95% của chênh lệch chứa 0.
- Trong 213 game nhóm cao, MLP nhận diện đúng 79 game và Logistic Regression nhận diện đúng 91 game. Kết quả là đánh giá hồi cứu vì nhóm đã xem tập test trong các lần thử trước.
