# Đồ án phân tích độ phổ biến của game Steam

Dùng bộ dữ liệu 20.415 game phát hành từ 2016 đến 2025. Mỗi dòng trong `data/processed/Data.csv` là một game. Dữ liệu được ghép từ Steam Store, SteamSpy và Steam User Reviews.

## Cách chạy

Mở terminal ở thư mục gốc của repo rồi chạy:

```powershell
python -m pip install -r requirements-analysis.txt
python -m steam_analysis.pipeline
```

Nếu môi trường chưa có Jupyter, cài thêm bằng `python -m pip install jupyter` để mở notebook.

Kết quả nằm trong `outputs/steam_analysis`. Bạn có thể mở `notebooks/steam_analysis.ipynb` và chọn **Run All** để trình bày sáu bước CRISP-DM. Notebook gọi chung các module với lệnh terminal. Nếu cần chọn dữ liệu hoặc đích khác, dùng `--data đường_dẫn.csv` hoặc `--output thư_mục`.

## Đọc code theo luồng

Xem [tài liệu giải thích từng module, hàm và tham số](HUONG_DAN_CODE.md).

| File | Vai trò |
| --- | --- |
| `steam_analysis/data.py` | Đọc và kiểm tra CSV, tạo nhãn owners, log giá, review, Wilson và cách chia theo năm. |
| [insights/](../steam_analysis/insights/) | Ba class phân tích giá và Co-op, thị trường theo thể loại, hidden gems. Mỗi class có phương thức `run()` trả về các bảng. |
| [reporting.py](../steam_analysis/reporting.py) | Lưu bảng phân tích và tóm tắt kết quả. |
| `steam_analysis/modeling/` | Class `StoreFeatures` lưu bộ chuẩn hóa và mã hóa từ train. Class `PopularityMLP` khai báo mạng hai lớp ẩn. Cả sáu bộ phân loại dùng `sklearn.pipeline.Pipeline`. `TorchClassifier` kết nối mạng PyTorch với sklearn. K-Means dùng Pipeline riêng gồm chuẩn hóa và phân cụm. |
| `steam_analysis/plots.py` | Tạo các biểu đồ EDA, insight và đánh giá mô hình. |
| `steam_analysis/pipeline.py` | Nối các bước và lưu kết quả. |

## Kết quả dùng trong báo cáo

- `summary.md` ghi số liệu chính. `figures/` có các hình để đưa vào slide.
- `statistical_tests.csv`, `price_posthoc.csv` và `adjusted_odds.csv` phục vụ Insight 1. Hồi quy logistic điều chỉnh theo năm, giá, miễn phí, Multiplayer và các cờ thể loại. Các dòng `genre_i` theo thứ tự `CONTENT_GENRES` trong `data.py`.
- `market_by_genre.csv` và `market_by_genre_year.csv` cho thấy độ phủ thể loại trong mẫu 2022–2025. Biểu đồ chính giới hạn ở thể loại có ít nhất 100 game.
- `hidden_gems.csv` so Wilson với trung vị của ít nhất 30 game khác cùng thể loại và năm. Với game có nhiều thể loại đủ dữ liệu, dùng trung vị các mốc.
- Studio dùng kết quả kiểm định theo thời gian trong cv_folds.csv và cv_summary.csv. Sau khi học lại, MLP đạt F1-macro 0,455 trên test và nhận ra 79/213 game nhóm cao (studio_metrics.csv).
- `test_predictions.csv` gồm nhãn thật tier và nhãn predicted của Studio trên từng game test.

## Tài liệu phương pháp

- [Welch ANOVA trong SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.f_oneway.html)
- [Games–Howell trong SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.tukey_hsd.html)
- [Dùng tập validation khi huấn luyện CatBoost](https://catboost.ai/docs/en/concepts/python-reference_catboostclassifier_fit)


## Dashboard và bản thuyết minh

Khi trình bày, mở dashboard theo thứ tự phân bố mẫu → giá và Co-op → so sánh thể loại → hidden gems → đánh giá ML/DL. Đối chiếu bảng ANOVA và ma trận nhầm lẫn trong báo cáo. Trang studio minh họa cách MLP phản hồi khi đổi đầu vào và nằm ở cuối mục đánh giá.

Mở [dashboard/index.html](../dashboard/index.html) trong trình duyệt. Bộ lọc năm, thể loại và loại giá tác động đến số liệu mô tả. Bảng ANOVA và kết quả phân loại lấy từ lần chạy trên mẫu nghiên cứu, với cỡ mẫu ghi trên giao diện. Danh sách hidden gems có hai ngưỡng review để đối chiếu.

Sau khi chạy lại pipeline, dùng lệnh sau để cập nhật dữ liệu đọc bởi dashboard.

```powershell
python -m steam_analysis.dashboard
```

Bản nộp của Nhóm 27 dùng mẫu [Word](Nhom27_Bao_cao.docx) và [PDF](Nhom27_Bao_cao.pdf). Để cập nhật, sửa bản Word rồi xuất PDF cùng tên. Nếu dữ liệu thay đổi, chạy lại pipeline và đối chiếu các bảng, hình và ví dụ Studio trước khi xuất.

[Bản thuyết minh LaTeX riêng](ThuyetMinh_Steam.pdf) có các hình và bảng kết quả từ lần chạy trên 20.415 game. Khi biên dịch lại [nguồn LaTeX](ThuyetMinh_Steam.tex), giữ thư mục `figures/` cùng chỗ với file nguồn. Các số liệu trong LaTeX mô tả lần chạy này và cần đối chiếu nếu thay dataset hoặc cấu hình.

### Demo bổ sung: đánh giá ý tưởng game

Mở [studio.html](../dashboard/studio.html). Điền cấu hình A, chọn bật/tắt Co-op hoặc đổi giá cho B, rồi bấm **So sánh phương án A và B**. MLP ước lượng cả ba nhóm owners cho từng cấu hình. Bảng ghi chênh lệch B − A theo điểm phần trăm. Chênh lệch nhóm cao từ 3 điểm trở lên được dùng để ưu tiên thứ tự thử nghiệm. Nhiệt độ softmax được chọn theo log loss trên dự đoán ngoài mẫu 2020–2023. Log loss trên test trước và sau hiệu chỉnh lần lượt là 0,582 và 0,573. Năm dự kiến sau 2025 nằm ngoài dữ liệu lịch sử.

Các game tham khảo có cùng thể loại chính, loại giá và giai đoạn. Trong từng nhóm owners, danh sách ưu tiên game gần về log giá, Co-op, Multiplayer và năm. Mỗi game đi kèm khoảng owners gốc và link Steam để đọc review. Nút mở dashboard đưa theo bộ lọc của nhóm tham khảo.

Khi chạy pipeline, bộ chuẩn hóa, nhãn mã hóa, trọng số và tham số hiệu chỉnh được ghi vào `outputs/steam_analysis/studio_model.json`. Lệnh `python -m steam_analysis.dashboard` xuất dữ liệu cho bốn trang.


### Thử nhiều mức giá

Với game trả phí, chọn **Thử nhiều mức giá**, rồi nhập 2–12 giá USD bằng dấu chấm cho phần lẻ. Biểu đồ so sánh ba nhóm owners khi các đặc điểm game được giữ cố định. Bảng đánh dấu mức có tỷ lệ nhóm cao lớn nhất và một mức đối chiếu. Công cụ ưu tiên mức rẻ nhất còn cách mức dẫn đầu tối đa 3 điểm phần trăm. Nếu thiếu mức rẻ hơn trong khoảng đó, công cụ chọn mức có tỷ lệ nhóm cao đứng kế tiếp. Dùng cùng demo để khảo sát cả hai mức.


### Thử giá × Co-op

Với game trả phí, chọn **Thử giá × Co-op** và nhập 2–12 mức USD. Mỗi mức được tính hai lần, cho bản có và không Co-op. Dashboard hiển thị một biểu đồ cho mỗi nhóm owners và chọn combo có tỷ lệ nhóm cao lớn nhất ở mỗi phiên bản. Khi bằng điểm, chọn mức giá thấp hơn. Nếu hai combo khác cả giá lẫn Co-op, có thể đối chiếu ở cùng giá để lên playtest riêng cho Co-op. Mô tả tự do dùng làm ghi chú, còn MLP dùng các trường thông tin Store.
