# Đồ án phân tích độ phổ biến của game Steam

Mở [notebook phân tích](notebooks/steam_analysis.ipynb) để xem các lệnh pandas, biểu đồ Matplotlib và kết quả trước khi xử lý. Bốn trang [EDA](dashboard/index.html), [Lịch và tiếng Việt](dashboard/insights.html), [ML/DL](dashboard/models.html) và [Kiểm chứng](dashboard/checks.html) hiển thị ảnh do Python ghép.


Xem [tài liệu giải thích code và luồng thuyết trình](report/HUONG_DAN_CODE.md), [hướng dẫn chạy đồ án](report/README_Steam_Analysis.md) và [notebook CRISP-DM](notebooks/steam_analysis.ipynb). Chạy từ thư mục gốc bằng `python -m steam_analysis.pipeline` sau khi cài `requirements-analysis.txt`.

Studio cần chọn lịch ra mắt và cân nhắc bản tiếng Việt. Nhóm so tỷ lệ đạt 100.000 owners, xét các yếu tố khác bằng hồi quy logistic rồi kiểm tra khả năng phân loại từng game theo năm.

## Các thư mục trong đồ án

| Thư mục | Nội dung |
| --- | --- |
| `crawler/` | Thu thập dữ liệu từ Steam, kiểm tra chất lượng và xuất CSV. |
| `data/raw/` | 87 trang phản hồi JSON của danh mục SteamSpy trong [steamspy_catalog.zip](data/raw/steamspy_catalog.zip). |
| `data/processed/` | [Data.csv](data/processed/Data.csv) gồm 20.415 game sau khi ghép nguồn, lọc và chọn 31 cột. |
| `steam_analysis/` | Tiền xử lý, đối chiếu lịch phát hành và hỗ trợ tiếng Việt, kiểm định và huấn luyện mô hình. |
| `notebooks/` | Notebook trình bày sáu bước CRISP-DM. |
| `dashboard/` | Mở `index.html` để xem kết quả hoặc `studio.html` để thử cấu hình game. |
| `report/` | [Báo cáo Nhóm 27 (PDF)](report/Nhom27_Bao_cao.pdf), [bản Word theo mẫu](report/Nhom27_Bao_cao.docx), [workbook phân tích](report/Nhom27_Workbook.xlsx) và hướng dẫn đọc code. |

## Thư mục theo chức năng

- `crawler/collection/` gọi API, lập danh sách game và bổ sung playtime.
- `crawler/processing/` chọn mẫu, kiểm tra phạm vi game, xử lý giá trị thiếu và xuất bảng.
- `crawler/runtime/` đọc ghi cache và theo dõi tiến độ.
- [price.py](steam_analysis/insights/price.py) kiểm tra phân bố log giá bằng Welch ANOVA và Games–Howell.
- [genre_market.py](steam_analysis/insights/genre_market.py) so sánh thể loại theo năm.
- [context.py](steam_analysis/insights/context.py) so sánh ngày phát hành và tiếng Việt, sau đó ước lượng OR điều chỉnh.
- `steam_analysis/modeling/` chứa bộ mã hóa dữ liệu, mô hình phân loại và mạng MLP.
- `dashboard/assets/` chứa CSS trình chiếu và mã hỗ trợ cho bộ lọc riêng. Mã riêng của demo dự đoán nằm trong `dashboard/studio/`.

## Đọc code để trình bày

1. Mở `crawler/collection/research_pipeline.py` để xem cách lập danh sách game. Hàm `sample_and_export` gọi các bước chọn mẫu và xuất dữ liệu trong `crawler/processing/sampling.py`.
2. Trong `steam_analysis/pipeline.py`, đọc `run` từ trên xuống. Hàm `analyze_games` gọi `run()` của từng class trong `insights/`. Module [reporting.py](steam_analysis/reporting.py) ghi CSV và tóm tắt kết quả.
3. Mở [temporal_cv.py](steam_analysis/modeling/temporal_cv.py) để xem cách chia tập và so sánh tám mô hình kể cả baseline. [models.py](steam_analysis/modeling/models.py) ghép `StoreFeatures` và từng bộ phân loại bằng `Pipeline(steps=...)` theo Bài 05, slide 37. Theo `StoreFeatures` sang `store_features.py` để giải thích đầu vào. Theo `fit_network` sang `neural_network.py` để giải thích vòng huấn luyện.
4. Mở `dashboard/index.html` để trình bày kết quả. Trang `dashboard/studio.html` dùng các script trong `dashboard/studio/` để thử cấu hình game.

## Thu thập dữ liệu Steam

[Mã nguồn crawler](crawler/collection/research_pipeline.py) · [Hướng dẫn chạy và tiếp tục từ cache](crawler/README.md)

Chạy `python -m crawler.main --help` để xem các bước thu thập từ SteamSpy và Steam Store. [reviewer_playtime.py](crawler/collection/reviewer_playtime.py) bổ sung thời gian chơi của người viết đánh giá từ Steam User Reviews. [export_single_dataset.py](crawler/processing/export_single_dataset.py) với `--mode submission` xuất 31 cột theo định dạng [Data.csv](data/processed/Data.csv). Có thể dùng ngay bản 20.415 game đã chốt để chạy phân tích. Lần thu thập mới có thể cho số liệu khác.

## Dashboard dùng khi thuyết trình

Chạy từng ô của notebook từ trên xuống. Phần 2 kiểm tra nhật ký và CSV bằng pandas. Phần 3 đổi kiểu, gộp nhãn, tạo biến và đối chiếu từng cột với pipeline. Mục 3.9 dùng kết quả đã xuất nếu CSV khớp. Khi sửa code phân tích hoặc mô hình, đặt `rebuild = True` để chạy lại. Phần 4 tính trực tiếp tỷ lệ, Levene, Welch ANOVA, Games–Howell và hồi quy logistic. Phần 5 chạy lại lượt 2020 và tổng hợp bốn năm. Phần 6 huấn luyện lại MLP cùng Logistic Regression rồi tính F1-macro và khoảng tin cậy bootstrap. Phần 7 ghép ảnh bằng Matplotlib.

Sau khi chạy pipeline có thể xuất lại bằng `python -m steam_analysis.dashboard`. [panels.py](steam_analysis/plots/panels.py) vẽ chín biểu đồ đầu. [diagnostics.py](steam_analysis/plots/diagnostics.py) vẽ hai biểu đồ kiểm chứng và ba cách nhóm sai số. [boards.py](steam_analysis/plots/boards.py) ghép mỗi bộ ba hình thành một trang 16:9 bằng GridSpec. Mở [EDA](dashboard/figures/eda.png), [Lịch và tiếng Việt](dashboard/figures/insights.png) và [ML/DL](dashboard/figures/models.png) trực tiếp. Ở [trang kiểm chứng](dashboard/checks.html), đổi nhóm sai số để xem recall của MLP theo giá, thể loại và năm trên cùng tập test. [Bộ lọc](dashboard/explore.html) và [Studio](dashboard/studio.html) là công cụ tương tác riêng.

### Đối chiếu kết quả trong báo cáo

Trên 4.854 game phát hành năm 2024–2025, hồi quy logistic đa lớp đạt F1-macro 0,454 và MLP đạt 0,455. Trong 213 game thuộc nhóm có nhiều người sở hữu nhất, logistic nhận diện đúng 91 game, MLP nhận diện đúng 79 game. Báo cáo dùng logistic để giải thích kết quả. Nhóm giữ nguyên lựa chọn cho Studio dựa trên các năm trước khi kiểm tra.

### Chọn mô hình cho Studio

[So sánh theo năm](dashboard/models.html) dùng F1-macro trung bình bốn lượt 2020–2023. MLP đạt 0,513 và CatBoost đạt 0,508. Pipeline học lại MLP trên 15.561 game đến hết 2023, rồi xuất trọng số cho [Studio](dashboard/studio.html). Chi tiết cách chọn tham số nằm trong [hướng dẫn code](report/HUONG_DAN_CODE.md).

## So sánh thêm các mạng cho dữ liệu bảng

Chạy `python -m steam_analysis.pipeline` hoặc chạy notebook. Tám mô hình gồm cả baseline dùng chung bốn lượt đánh giá. Hai đối chứng Linear và MLP bỏ ReLU chỉ dùng để phân tích kiến trúc. Xem `cv_summary.csv`, `dl_summary.csv` và `ablation.csv` trong `outputs/steam_analysis/`.

Khi thay hai ReLU bằng hàm đồng nhất, F1-macro trung bình giảm từ 0,5127 xuống 0,4962. Điểm giảm trong cả bốn năm. Chênh lệch 0,0166 được tính trước khi làm tròn. Một lớp tuyến tính đạt 0,4832. Trên test hồi cứu, chênh lệch giữa MLP và Logistic Regression chỉ là 0,00075, KTC 95% chứa 0.

| Mạng | Macro-F1 trung bình | Độ lệch chuẩn giữa các năm | Recall High trung bình |
|---|---:|---:|---:|
| MLP | 0,5127 | 0,0175 | 46,43% |
| DCN-V2 | 0,5073 | 0,0136 | 46,99% |
| ResNet | 0,4959 | 0,0203 | 45,13% |

Mỗi năm từ 2020 đến 2023 có trọng số như nhau. MLP dẫn đầu ba năm đầu. Năm 2023, ResNet đạt 0,51814 và DCN-V2 đạt 0,51805, cùng cao hơn MLP (0,50566). Xem [cách huấn luyện và đọc kết quả](report/HUONG_DAN_CODE.md#so-sánh-các-mạng-cho-dữ-liệu-bảng).

## Kiểm chứng lựa chọn đặc trưng và mô hình

Sau khi có kết quả Pipeline, có thể chạy riêng `python -m steam_analysis.modeling.diagnostics` rồi `python -m steam_analysis.dashboard`. Lệnh đầu cần các bảng `cv_folds.csv` và `test_predictions.csv` của chính bộ dữ liệu này. Lệnh sau cập nhật hình và dữ liệu dashboard.

- `feature_ablation.csv` so sánh Logistic Regression đủ biến với sáu phương án bỏ biến ở bốn năm.
- `tuning_comparison.csv` so cùng một mô hình ở hai cấu hình trên cùng năm. Mốc cố định do nhóm chọn để đối chiếu hồi cứu.
- `error_groups.csv` phân tích dự đoán MLP đã lưu. Tỷ lệ sai chung dùng toàn bộ game trong nhóm. Recall chỉ dùng game thực tế thuộc nhóm cao.

Các bảng nằm trong `outputs/steam_analysis`. Mở mục 5.9, 5.10 và 6.5 của notebook để xem cách tính và kết quả đã chạy.
