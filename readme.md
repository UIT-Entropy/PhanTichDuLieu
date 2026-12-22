# Phân tích và dự đoán độ phổ biến của game trên Steam

DS111 – Nhóm 27

Nhóm phân tích [20.415 game trên Steam](data/processed/Data.csv) phát hành từ 2016 đến 2025. Dựa trên ước tính của SteamSpy, nhóm so sánh tỷ lệ game đạt 100.000 tài khoản sở hữu theo ngày ra mắt (ngày thường hoặc cuối tuần) và theo thông tin hỗ trợ tiếng Việt trên cửa hàng.

Phần ML/DL so sánh các mô hình phân loại game theo ba mức độ phổ biến và phân tích các trường hợp dự đoán sai.

[Báo cáo](report/Nhom27_Bao_cao.pdf) · [Slide](report/Nhom27_Slides.pdf) · [Workbook](report/Nhom27_Workbook.xlsx) · [Notebook có kết quả](notebooks/steam_analysis.ipynb) · [Dashboard](dashboard/figures)

## Chạy lại phân tích

Tải và giải nén repo. Dữ liệu đã có sẵn.

Trên **Windows**, cài Python 3.12–3.14 bản 64-bit rồi nhấp đúp [run.cmd](run.cmd). Lần đầu cần Internet để cài thư viện.

Hoặc mở terminal tại thư mục gốc và chạy hai lệnh sau.

```bash
python -m pip install -r requirements-analysis.txt
python -m steam_analysis
```

Sau khi chạy, mở `outputs/steam_analysis/summary.md` để xem kết quả chính. Các bảng CSV nằm cùng thư mục, ảnh dashboard nằm trong `dashboard/figures/`.
