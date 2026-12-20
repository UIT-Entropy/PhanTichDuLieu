# Đồ án phân tích độ phổ biến của game Steam

Nhóm 27, lớp DS111.R11. Bộ dữ liệu gồm 20.415 game phát hành từ 2016 đến 2025, với 31 cột thu thập từ Steam Store, SteamSpy và Steam User Reviews. Mỗi dòng trong [Data.csv](../data/Data.csv) tương ứng một game.

## Tệp nộp và demo

| Tệp | Nội dung |
| --- | --- |
| [Báo cáo Word](Nhom27_Bao_cao.docx) · [Báo cáo PDF](Nhom27_Bao_cao.pdf) | Luồng thu thập, phương pháp, kết quả và giới hạn. Ngày thu thập và phân công đang chờ nhóm xác nhận. |
| [Workbook](Nhom27_Workbook.xlsx) | Từ điển dữ liệu, nhật ký xử lý, kiểm định, mô hình và đối chiếu Power BI. |
| [Slide PowerPoint](Nhom27_Slide.pptx) · [Slide PDF](Nhom27_Slide.pdf) | Phần trình bày 10 phút, kịch bản demo 5 phút và ghi chú thuyết trình trong PPTX. |
| [Steam.pbix](../dashboard/powerbi/Steam.pbix) | Bản Power BI Desktop chứa dữ liệu Import của lần nghiệm thu. Mở và lọc bằng dữ liệu đã lưu trong PBIX. |
| [Data.csv](../data/Data.csv) · [Mã phân tích](../steam_analysis) · [Mã thu thập](../notebooks/01_Data_collection) | Dữ liệu chốt và mã để kiểm tra quy trình. Tài liệu thu thập mô tả cách tạo lại dữ liệu từ cache hoặc API. |

Để demo, mở **Tổng quan** trong Steam.pbix, đọc cỡ mẫu và tỷ lệ nhóm Cao, rồi chọn năm **2023–2025** và thể loại **Indie**. Giữ mọi mức giá. Mức nền là **238/5.401 game, tương ứng 4,41%**. Trên **Đối chiếu bộ lọc**, chọn kịch bản **e** và đọc dòng Thứ Hai. Tỷ lệ **18/811 = 2,22%** thấp hơn nền **2,19 điểm phần trăm**. [check_values.csv](../dashboard/powerbi/data/check_values.csv) lưu số kỳ vọng của cả 5 kịch bản × 7 thứ.

## Đọc quy trình và kiểm tra kết quả

| Thành phần | Vai trò |
| --- | --- |
| [data.py](../steam_analysis/data.py) | Kiểm tra CSV, tạo nhãn từ khoảng owners, tạo đặc trưng và chia theo năm phát hành. |
| [hypotheses.py](../steam_analysis/hypotheses.py) | Tính tỷ lệ mô tả, tương quan và hồi quy logistic cho H1–H5. |
| [ordinal.py](../steam_analysis/ordinal.py) · [models.py](../steam_analysis/models.py) | Ước lượng logistic thứ bậc, đối chiếu với baseline, CatBoost và MLP, chọn mô hình theo bootstrap ghép cặp trên validation. |
| [pipeline.py](../steam_analysis/pipeline.py) | Ghép các bước và lưu bảng, dự đoán và hình. |
| [powerbi_export.py](../steam_analysis/powerbi_export.py) | Đọc kết quả phân tích đã lưu, kiểm tra hash dữ liệu và xuất 13 CSV cho Power BI. |

Train gồm game phát hành 2016–2022, validation là 2023 và test là 2024–2025. Mô hình dùng metadata Store tại thời điểm thu thập, loại owners và review khỏi đầu vào. Một số đặc trưng có thể thay đổi sau ngày phát hành. Việc chia theo năm đánh giá hồi cứu trên game ra mắt mới hơn. Kết quả so sánh các cấu hình đã thử, mỗi cấu hình giữ bộ đặc trưng riêng.

Trong [outputs/steam_analysis](../outputs/steam_analysis), xem thư mục hypotheses cho kết quả H1–H5, model_metrics.csv cho chỉ số, model_bootstrap.csv cho khoảng tin cậy và test_predictions.csv cho dự đoán từng game. run_info.json lưu SHA-256 của Data.csv. File này chưa ghi đủ phiên bản môi trường của lần nghiệm thu. [requirements-analysis.txt](../requirements-analysis.txt) liệt kê phiên bản tối thiểu.

## Tái lập khi cần

Các lệnh dưới đây chạy từ thư mục gốc và ghi vào thư mục riêng để giữ nguyên kết quả dùng nộp.

```powershell
python -m pip install -r requirements-analysis.txt
python -m steam_analysis.pipeline --data data/Data.csv --output outputs/steam_analysis_recheck
python -m steam_analysis.powerbi_export --data data/Data.csv --results outputs/steam_analysis_recheck --output outputs/powerbi_recheck
```

Để thử riêng bước export với **kết quả đã lưu**, dùng tùy chọn --results outputs/steam_analysis. Export chỉ tạo CSV. Nếu muốn làm mới một bản sao PBIX hoặc PBIP, cấu hình đường dẫn cho bản sao rồi đối chiếu lại 5 kịch bản với check_values.csv. Lần thu thập API mới có thể cho dữ liệu khác vì owners, giá, lượt đánh giá và metadata thay đổi theo thời gian. [Hướng dẫn thu thập](../notebooks/01_Data_collection/RESEARCH_PIPELINE.md)

Dashboard HTML và thuyết minh LaTeX thuộc các lượt triển khai trước. Phần trình bày hiện dùng Steam.pbix và báo cáo Word/PDF ở trên.
