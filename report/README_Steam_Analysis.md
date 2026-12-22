# Đồ án phân tích độ phổ biến của game Steam

Dùng bộ dữ liệu 20.415 game phát hành từ 2016 đến 2025. Mỗi dòng trong `data/processed/Data.csv` là một game. Dữ liệu được ghép từ Steam Store, SteamSpy và Steam User Reviews.

## Chạy phân tích

Từ thư mục gốc, dùng `run.cmd` trên Windows hoặc `python -m steam_analysis` sau khi cài [thư viện](../requirements-analysis.txt). [README chính](../readme.md) hướng dẫn cài và chỉ vị trí kết quả.

Các bước sau chỉ phục vụ việc chỉnh sửa và kiểm tra riêng từng phần.

- Vẽ lại sơ đồ chọn mẫu bằng `python report/collection_flow.py`.
- Vẽ lại ba sơ đồ phân tích, đặc trưng và chia tập bằng `python -m steam_analysis.plots.workflow`.
- Dùng dữ liệu khác với `python -m steam_analysis.pipeline --data đường_dẫn.csv --output thư_mục`.
- Khi cần xem code theo từng bước, mở [notebook](../notebooks/steam_analysis.ipynb) đã có kết quả. Run All sẽ chạy lại một số lượt huấn luyện để minh họa, kể cả khi đã có bảng tổng hợp.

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
- Kết quả đánh giá theo năm nằm trong cv_folds.csv và cv_summary.csv. Sau khi học lại, MLP đạt F1-macro 0,455 trên test và nhận ra 79/213 game nhóm cao (studio_metrics.csv).
- `test_predictions.csv` gồm nhãn thật tier và nhãn predicted của MLP trên từng game test.

## Tài liệu phương pháp

- [Welch ANOVA trong SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.f_oneway.html)
- [Games–Howell trong SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.tukey_hsd.html)
- [Dùng tập validation khi huấn luyện CatBoost](https://catboost.ai/docs/en/concepts/python-reference_catboostclassifier_fit)


## Dashboard và bản thuyết minh

Trình bày theo thứ tự mẫu và biến đối chiếu → lịch ra mắt → tiếng Việt → hồi quy trên cùng mẫu → phân loại game ở các năm sau. Bảng release_period.csv, localization.csv và context_odds.csv tương ứng mục 4.2–4.4. Dùng dashboard để kiểm tra độ lớn của nhóm và phân bố theo ngày.

[Notebook](../notebooks/steam_analysis.ipynb) trình bày EDA bằng Python. Thư mục [dashboard/figures](../dashboard/figures) trên GitHub chỉ giữ hai ảnh nhúng trong báo cáo, gồm `insights.png` và `checks_price_band.png`. Khi chạy tại máy, Matplotlib vẽ thêm EDA, so sánh mô hình và sai số theo thể loại hoặc năm. Bốn ảnh này được Git bỏ qua.

Chỉ khi cần xuất lại dashboard từ bảng đã lưu mà không huấn luyện lại, dùng lệnh sau.

```powershell
python -m steam_analysis.dashboard
```

Bản nộp của Nhóm 27 dùng mẫu [Word](Nhom27_Bao_cao.docx) và [PDF](Nhom27_Bao_cao.pdf). Để cập nhật, sửa bản Word rồi xuất PDF cùng tên. Nếu dữ liệu thay đổi, chạy lại pipeline và đối chiếu các bảng, hình và kết quả dự đoán trước khi xuất.

## Đối chiếu trước khi nộp

Bản [slide](Nhom27_Slides.tex) dùng ảnh `insights.png` của dashboard. Nếu số liệu thay đổi, cập nhật `drop_groups.png`, `errors_price_band.png` và `errors_content_genres.png` từ `outputs/steam_analysis/panels/` vào `report/figures/` trước khi biên dịch. Biên dịch từ thư mục report bằng `tectonic -X compile Nhom27_Slides.tex` và giữ nguyên thư mục dashboard bên cạnh report.

| Báo cáo | Slide | Bảng của pipeline |
|---|---|---|
| Bảng 1, mục 2.3 | 5 | sampling.csv |
| Hình 1 và Bảng 2a | 6–8 | eligibility.csv và first_checkpoint.json trong data/raw |
| Mục 2.4 | 8–9 | required_fields.csv, input_summary.csv, input_fields.csv |
| Mục 3.2–3.3 | 10–11 | quality.csv, sample_flow.csv |
| Giá và thể loại | 12–13 | year_by_tier.csv, statistical_tests.csv, price_posthoc.csv, market_by_genre.csv |
| Hai đối chiếu | 14–15 | release_period.csv, localization.csv, localization_total.csv |
| Bảng 3 và Hình 9 | 16–17 | context_odds.csv |
| Sơ đồ 1 và chia tập theo năm | 18–19 | Data.csv, store_features.py, splits.py, temporal_cv.py |
| Mục 5.3 và 5.4 | 20–21 | feature_ablation.csv, tuning_comparison.csv |
| Bảng 4 và Hình 8 | 22–24 | ablation.csv, cv_summary.csv, cv_folds.csv, test_comparison.csv, test_predictions.csv |
| Hình 10 và kết luận | 25–27 | test_predictions.csv, error_groups.csv |

Sau khi chạy pipeline và xuất hai PDF, dùng `python report/check_results.py` với PyMuPDF đã cài. Lệnh dò các con số quan trọng theo trang trong mẫu hiện tại và đối chiếu 7 hình phân tích và 2 ảnh dashboard nhúng trong Word. Khi đổi bố cục cần cập nhật số trang. Vẫn cần đọc nhãn hàng, chiều so sánh và kết luận.

## Cập nhật workbook

Sau khi chạy `python -m steam_analysis`, các bảng tổng hợp cho workbook nằm trong `outputs/steam_analysis/workbook.json`. Khi Node.js có gói `@oai/artifact-tool`, chạy `node report/workbook.mjs` để cập nhật file Excel. Đóng workbook trước khi xuất.

Script giữ từ điển 31 cột của workbook hiện có. Bảng số game theo năm lấy từ `year_by_tier.csv` qua tệp JSON này. Hai bảng đối chiếu tính tỷ lệ và chênh lệch bằng công thức Excel. Hồi quy và bootstrap lấy từ Python. Khi thay đổi cấu trúc CSV, cần rà lại từ điển.
