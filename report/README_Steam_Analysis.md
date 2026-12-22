# Đồ án phân tích độ phổ biến của game Steam

Dùng bộ dữ liệu 20.415 game phát hành từ 2016 đến 2025. Mỗi dòng trong `data/processed/Data.csv` là một game. Dữ liệu được ghép từ Steam Store, SteamSpy và Steam User Reviews.

## Cách chạy

Mở terminal ở thư mục gốc của repo rồi chạy:

```powershell
python -m pip install -r requirements-analysis.txt
python -m steam_analysis.pipeline
python -m steam_analysis.plots.workflow
```

Lệnh cuối vẽ lại ba sơ đồ trong `report/figures`. Sơ đồ tổng thể minh họa hai hướng phân tích. Sơ đồ `model_flow.png` lấy số cột từ bộ mã hóa học trên các game phát hành giai đoạn 2016–2023. Sơ đồ theo năm dùng `time_folds` để đếm số game trong từng lượt. Khi đọc một hàng, chọn tham số trên năm màu vàng, học lại cả bộ biến đổi và mô hình trên phần xanh nhạt cùng năm màu vàng, rồi đánh giá trên phần xanh đậm. Hai cột cuối tính theo số game.

Nếu môi trường chưa có Jupyter, cài thêm bằng `python -m pip install jupyter` để mở notebook.

Kết quả nằm trong `outputs/steam_analysis`. Bạn có thể mở `notebooks/steam_analysis.ipynb` và chọn **Run All** để tái lập các bước từ đọc dữ liệu đến đánh giá. Notebook gọi chung các module với lệnh terminal. Nếu cần chọn dữ liệu hoặc đích khác, dùng `--data đường_dẫn.csv` hoặc `--output thư_mục`.

## Đọc code theo luồng

Xem [tài liệu giải thích từng module, hàm và tham số](HUONG_DAN_CODE.md).

| File | Vai trò |
| --- | --- |
| `steam_analysis/data.py` | Kiểm tra CSV, tạo nhãn, log giá và các cờ tính năng. |
| [insights/](../steam_analysis/insights/) | Giá, thể loại và hồi quy cho lịch ra mắt, tiếng Việt. |
| [reporting.py](../steam_analysis/reporting.py) | Lưu bảng phân tích và tóm tắt kết quả. |
| `steam_analysis/modeling/` | Pipeline phân loại, temporal CV và bootstrap ghép cặp. |
| `steam_analysis/plots/` | Tạo các biểu đồ EDA, insight và đánh giá mô hình. |
| `steam_analysis/pipeline.py` | Nối các bước và lưu kết quả. |

## Kết quả dùng trong báo cáo

- `summary.md` ghi số liệu chính. `figures/` có các hình để đưa vào slide.
- `statistical_tests.csv` và `price_posthoc.csv` dùng cho Welch ANOVA và Games–Howell.
- `market_by_genre.csv` và `market_by_genre_year.csv` cho thấy độ phủ thể loại trong mẫu 2022–2025. Biểu đồ chính giới hạn ở thể loại có ít nhất 100 game.
- `context_odds.csv` chứa OR điều chỉnh, khoảng tin cậy và số game dùng cho hồi quy.
- Studio dùng kết quả kiểm định theo thời gian trong cv_folds.csv và cv_summary.csv. Sau khi học lại, MLP đạt F1-macro 0,455 trên test và nhận ra 79/213 game nhóm cao (studio_metrics.csv).
- `test_predictions.csv` gồm nhãn thật tier và nhãn predicted của Studio trên từng game test.

## Tài liệu phương pháp

- [Welch ANOVA trong SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.f_oneway.html)
- [Games–Howell trong SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.tukey_hsd.html)
- [Dùng tập validation khi huấn luyện CatBoost](https://catboost.ai/docs/en/concepts/python-reference_catboostclassifier_fit)


## Dashboard và bản thuyết minh

Trình bày theo thứ tự mẫu và biến đối chiếu → lịch ra mắt → tiếng Việt → hồi quy trên cùng mẫu → phân loại game ở các năm sau. Bảng release_period.csv, localization.csv và context_odds.csv tương ứng mục 4.2–4.4. Dùng dashboard để kiểm tra độ lớn của nhóm và phân bố theo ngày. Studio là phần minh họa riêng.

Chạy [notebook](../notebooks/steam_analysis.ipynb) để xem EDA bằng Python. [Trang trình chiếu](../dashboard/index.html) hiển thị các ảnh ghép bằng Matplotlib. Trang [Kiểm chứng](../dashboard/checks.html) đổi biểu đồ lỗi theo giá, thể loại hoặc năm. Bộ lọc EDA nằm ở [trang riêng](../dashboard/explore.html).

Sau khi chạy lại pipeline, dùng lệnh sau để cập nhật dữ liệu đọc bởi dashboard.

```powershell
python -m steam_analysis.dashboard
```

Bản nộp của Nhóm 27 dùng mẫu [Word](Nhom27_Bao_cao.docx) và [PDF](Nhom27_Bao_cao.pdf). Để cập nhật, sửa bản Word rồi xuất PDF cùng tên. Nếu dữ liệu thay đổi, chạy lại pipeline và đối chiếu các bảng, hình và ví dụ Studio trước khi xuất.

## Đối chiếu trước khi nộp

Bản Word, PDF và slide Nhom27 là bộ trình bày hiện tại. ThuyetMinh_Steam là tài liệu cũ, không dùng để đối chiếu.

| Báo cáo | Slide | Bảng của pipeline |
|---|---|---|
| Bảng 1, mục 2.3 | 5 | sampling.csv |
| Hình 1 và Bảng 2a | 6–8 | eligibility.csv và first_checkpoint.json trong data/raw |
| Mục 2.4 | 8–9 | required_fields.csv, input_summary.csv, input_fields.csv |
| Mục 3.2–3.3 | 10–11 | quality.csv, sample_flow.csv |
| Giá và thể loại | 12–13 | year_by_tier.csv, statistical_tests.csv, price_posthoc.csv, market_by_genre.csv |
| Hai đối chiếu | 14–15 | release_period.csv, localization.csv, localization_total.csv |
| Bảng 3 và Hình 9 | 16–17 | context_odds.csv |
| Mục 5.3 và 5.4 | 20–21 | feature_ablation.csv, tuning_comparison.csv |
| Hình 10 và kết luận | 25–27 | test_predictions.csv, error_groups.csv |
| Sơ đồ 1 và chia tập theo năm | 18–19 | Data.csv, store_features.py, temporal_cv.py |
| Bảng 4 và Hình 8 | 22–24 | ablation.csv, cv_summary.csv, cv_folds.csv, test_comparison.csv, test_predictions.csv |

Sau khi chạy pipeline và xuất hai PDF, dùng `python report/check_results.py` với PyMuPDF đã cài. Lệnh dò các con số quan trọng theo trang trong mẫu hiện tại và đối chiếu 8 hình phân tích và 9 ảnh dashboard. Khi đổi bố cục cần cập nhật số trang. Vẫn cần đọc nhãn hàng, chiều so sánh và kết luận.

## Cập nhật workbook

Từ thư mục gốc, chạy `python -m steam_analysis.pipeline`, sau đó `python -m steam_analysis.dashboard`. Khi Node.js có gói `@oai/artifact-tool`, chạy `node report/workbook.mjs` để cập nhật file Excel. Đóng workbook trước khi xuất.

Script giữ từ điển 31 cột của workbook hiện có. Các bảng số liệu lấy từ dashboard/data.js. Hai bảng đối chiếu tính tỷ lệ và chênh lệch bằng công thức Excel. Hồi quy và bootstrap lấy từ Python. Khi thay đổi cấu trúc CSV, cần rà lại từ điển.
