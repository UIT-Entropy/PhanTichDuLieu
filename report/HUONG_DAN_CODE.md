# Hiểu code đồ án phân tích game Steam

Đồ án phân tích **20.415 game phát hành giai đoạn 2016–2025**, mỗi dòng là một AppID. Biến kết quả là nhóm độ phổ biến suy ra từ khoảng owners ước lượng của SteamSpy. Đọc theo thứ tự dưới đây và chạy notebook để đối chiếu code với bảng, biểu đồ.

## 1. Luồng chạy và luồng thuyết trình

```text
data/processed/Data.csv
  → audit/input_profile.py đọc bảng gốc để đếm ô trống và dòng trùng
  → data.py kiểm tra kiểu dữ liệu và tạo các cột phân tích
  → insights/ → giá, thể loại, lịch ra mắt và hỗ trợ tiếng Việt
  → modeling/ → đánh giá phân loại theo năm, đối chiếu đặc trưng và bootstrap
  → reporting.py + plots/ → lưu bảng, tóm tắt và hình
  → dashboard.py: đóng gói dữ liệu cho trình duyệt
  → dashboard/index.html: xem ảnh ghép từ Python
```

[Notebook phân tích](../notebooks/steam_analysis.ipynb) gọi lại module Python. [Báo cáo Nhóm 27](Nhom27_Bao_cao.pdf) dùng các bảng và hình của lần chạy. [Trang studio](../dashboard/studio.html) là demo bổ sung của MLP, được mở từ cuối mục đánh giá khi cần.

| Bước CRISP-DM | Câu hỏi và kết quả nên trình bày |
|---|---|
| 1. Hiểu bài toán | Lịch ra mắt và hỗ trợ tiếng Việt liên hệ thế nào với độ phổ biến? Khi nào mô hình bỏ sót game nhóm cao? Dùng owners ước lượng làm thước đo trong phạm vi mẫu. |
| 2. Hiểu dữ liệu | Giới thiệu nguồn và đơn vị AppID. Xem phân bố năm, giá, review và tỷ lệ 72,3% game nhóm thấp. |
| 3. Chuẩn bị | Tạo nhãn owners, ngày cuối tuần và nhóm số ngôn ngữ. |
| 4. Phân tích | Đối chiếu tỷ lệ theo nhóm rồi dùng hồi quy logistic nhị phân. |
| 5. Đánh giá | So sánh mô hình ba lớp theo năm và đọc lỗi trên test. |
| 6. Trình bày | Dashboard dùng để đọc các phân bố và kết quả phân tích. Báo cáo đi từ câu hỏi đến số liệu và giới hạn diễn giải. |

Trên Windows, mở `run.cmd`. Khi dùng terminal, chạy từ thư mục gốc với các lệnh sau.

```powershell
python -m pip install -r requirements-analysis.txt
python -m steam_analysis
```

Sau đó mở `dashboard/index.html`. Nếu chỉ cần xem lại kết quả đã xuất, mở HTML trực tiếp. Khi chạy với bộ dữ liệu khác, dùng các đường dẫn tương ứng:

```powershell
python -m steam_analysis.pipeline --data data/processed/Data.csv --output outputs/my_run
python -m steam_analysis.dashboard --data data/processed/Data.csv --results outputs/my_run
```

Tham số `--output` ở lệnh dashboard là đường dẫn tới file JavaScript sẽ ghi, mặc định `dashboard/data.js`. Trang HTML đọc file mặc định nằm cùng thư mục.

## 2. Python đọc và chuẩn bị dữ liệu

### [config.py](../steam_analysis/config.py) và [data.py](../steam_analysis/data.py)

Trong `config.py`, các đường dẫn dùng chung là `ROOT`, `DEFAULT_DATA`, `DEFAULT_OUTPUT`. `FIRST_YEAR` và `LAST_YEAR` đặt phạm vi 2016–2025. `MARKET_START_YEAR = 2022` và `MIN_GENRE_GAMES = 100` dùng cho cách chia và biểu đồ thể loại. `TIERS` giữ thứ tự Low, Medium, High. `CONTENT_GENRES` là các nhóm dùng để so sánh. Hai ngưỡng `LOW_MAX = 20_000` và `HIGH_MIN = 100_000` dùng để gán nhãn từ cận trên và cận dưới của khoảng owners. Trong `data.py`, các danh sách tên cột chỉ định trường nào phải có và cần được chuyển sang số, trạng thái hoặc danh sách.

| Hàm | Tham số và cách chạy |
|---|---|
| `parse_list(value)` | Nhận một ô CSV của thể loại, tính năng hoặc ngôn ngữ. `json.loads(value)` đổi chuỗi JSON thành danh sách Python. Ô thiếu thành danh sách rỗng. |
| `dataset_hash(path)` | Nhận đường dẫn CSV kiểu `Path`, đọc nội dung dạng byte và trả mã SHA-256. Dùng để kiểm tra dashboard ghép đúng CSV với bộ kết quả huấn luyện. |
| `run_signature(data_path)` | Notebook so mã SHA-256 trong `run_info.json` với CSV, mã Python của `steam_analysis` và danh mục `steamspy_catalog.zip`. Với bản nộp, hàm kiểm tra thêm `eligibility_audit.zip` và `first_checkpoint.json`. |
| `load_games(path)` | Đọc bằng `pd.read_csv(path, encoding="utf-8-sig", low_memory=False)`. Encoding xử lý CSV có BOM. Gọi hai hàm xử lý bên dưới rồi trả DataFrame. |
| `validate_and_convert(games)` | Kiểm tra cột bắt buộc, AppID duy nhất, ngày và cận owners. `pd.to_datetime(..., format="%Y-%m-%d", errors="coerce")` chuyển ngày sai thành giá trị thiếu để báo lỗi rõ. `pd.to_numeric(..., errors="raise")` chuyển các cột số. `map` chuyển True/False sang 1/0 và đọc các danh sách bằng `parse_list`. Hàm sửa bảng nhận vào. |
| `add_analysis_columns(games)` | Tạo biến phục vụ EDA và huấn luyện trên từng dòng. |

Các cột cần nhớ:

- `tier` dùng `np.select` để gán Low nếu `owners_max <= 20_000` và High nếu `owners_min >= 100_000`. Các khoảng còn lại là Medium. Hai ngưỡng dùng hai cận khác nhau vì nguồn báo một khoảng.
- `high_popularity` là biến 0/1 dùng khi hồi quy logistic và tính tỷ lệ nhóm cao. `has_coop` nhận diện các nhãn có chữ Co-op. `has_multiplayer` tìm nhãn `Multi-player`. Danh sách categories rỗng cho trạng thái chưa biết.
- `log_price = log1p(original_price_usd)`. Biểu thức là log tự nhiên của `1 + giá`, áp dụng được với giá 0 và giúp giảm độ lệch phải.
- `total_reviews` là tổng lượt tích cực và tiêu cực. Không dùng review sau phát hành làm đầu vào phân loại.

### Đối chiếu cách chọn mẫu

`steam_analysis/audit/sampling.py` đọc lại cùng 87 trang theo số trang. `compare_samples(games)` tái lập thứ tự với seed 42 và tính tỷ lệ nhóm cao cho từng phạm vi. Dòng page_order là tình huống giả định. Dùng first_checkpoint cho mốc đã xét, dùng submitted cho tập đã chọn. Nhánh này chỉ chạy với Data.csv của đồ án.

### Kiểm tra chất lượng trước khi phân tích

### EDA trước khi tạo đặc trưng

[input_profile.py](../steam_analysis/audit/input_profile.py) kiểm tra hai giai đoạn. `required_field_audit()` dùng lý do loại của 21.547 AppID sau kiểm tra loại sản phẩm. Giá và tiền tệ cùng thiếu ở 1.118 game. 21 game thiếu thể loại và 7 thiếu tên. Chỉ có 1.132 AppID bị loại vì một game có thể thiếu nhiều trường. Nhật ký không có đủ 31 cột cho toàn bộ 82.521 mã.

`pipeline.run` đọc bảng `raw` bằng `dtype=str, keep_default_na=False` để giữ chuỗi gốc. `profile_input(raw)` kiểm tra bảng này trước khi chuyển kiểu dữ liệu. Ô rỗng hoặc chỉ chứa khoảng trắng được tính là thiếu. Số 0 và chuỗi JSON `[]` được đếm riêng. `duplicated()` đếm các lần xuất hiện sau dòng đầu. So sánh cả dòng, AppID và tên để thấy vì sao chỉ dùng AppID làm khóa. 40 tên xuất hiện nhiều lần, gộp theo tên sẽ loại sai 44 game.

Pipeline lưu các bảng trước khi gọi `load_games`. Mở phần 2 của [notebook](../notebooks/steam_analysis.ipynb) hoặc ba trang Excel “Trước khi lọc”, “EDA đầu vào”, “31 cột đầu vào”. 21.887 ô trống nằm trên 19.766 dòng. Không xóa hàng loạt vì chỉ còn 649 game. Tỷ lệ giảm giá thiếu ở 1.805 game miễn phí, còn giá niêm yết có đủ. Phân tích giá dùng giá niêm yết. Hồi quy loại riêng các dòng thiếu thông tin cần thiết.

[quality.py](../steam_analysis/audit/quality.py) tạo ba bảng cho notebook, dashboard và workbook.

- `eligibility_summary(games)` dùng bảng AppID trích từ đợt crawl, kiểm tra tập giữ lại và đếm chéo theo mốc thu thập cùng lý do. Khi thầy hỏi vì sao 21.913 trừ 20.415 không bằng số bị loại, mở sheet Chốt CSV. Có thêm 21 game sau mốc theo dõi, trong đó 18 được giữ.
- `catalog_counts(games)` đọc khóa AppID từ 87 trang JSON trong ZIP. Cùng mã trên hai trang chỉ tính một lần khi đối chiếu. Đây là kiểm tra độ phủ, không phải nhật ký loại mẫu của Steam Store.
- `quality_report(games, raw)` dùng lại bảng gốc để đếm danh sách rỗng và nhãn lặp trước khi chuẩn hóa. `dict.fromkeys` giữ lần đầu của mỗi nhãn, không gộp game cùng tên. Cột giá dùng ngưỡng Q3 + 1,5 × IQR trên game trả phí để đánh dấu, không tự động cắt bỏ.
- `regression_steps(games)` tạo các tập con lồng nhau. Hồi quy và bảng `sample_flow.csv` dùng chung hàm này. `sample_flow` tính số dòng giảm so với bước liền trước và tỷ lệ High ở mỗi bước.
- Khi thuyết trình, mở bảng lọc mẫu ở mục 3.8 của notebook. So sánh tỷ lệ High trước và sau lọc. Tỷ lệ chung gần nhau chưa chứng minh mẫu không thiên lệch.

### Tra nhanh khi vấn đáp phần phân tích và mô hình

| Câu hỏi | Mục notebook | Bằng chứng cần chỉ |
|---|---|---|
| Vì sao kiểm soát năm và thể loại? | 4.1 | Tỷ lệ theo năm, số game và số cặp game – thể loại sau explode. Không cộng các nhóm có cùng AppID. |
| ANOVA dùng X và Y nào? | 4.2 | X là nhóm owners, Y là ln(1 + giá niêm yết USD) của 18.608 game trả phí. Giá trung vị dùng để mô tả. |
| Levene và Welch khác gì? | 4.2 | Levene xét phương sai, Welch xét trung bình. Levene có W ≈ 55,62. Welch có F ≈ 492. Cả hai p < 0,001 nhưng giả thuyết khác nhau. |
| Cặp nào khác nhau? | 4.2 | Games–Howell cho ba khoảng tin cậy của hiệu trung bình log giá đều dưới 0 khi lấy nhóm thấp hơn trừ nhóm cao hơn. |
| Tại sao tỷ lệ có thể đảo chiều? | 4.3–4.4 | So sánh cả tử số và mẫu số. Phân bố số ngôn ngữ rất khác giữa hai nhóm. |
| Tại sao OR thô và OR điều chỉnh thay đổi? | 4.5 | Cùng 20.137 game, OR thô tính từ bảng 2 × 2, còn exp(β) xét đồng thời các biến kiểm soát. OR = 0,66 nghĩa là odds thấp hơn khoảng 34%. |
| Vì sao 189 cột lúc tune và 191 cột lúc chấm? | 5.1–5.4 | Hai bộ mã hóa fit trên hai tập train khác nhau. Lượt đầu dùng 2016–2018, khi học lại có thêm năm 2019. |
| MLP cập nhật trọng số thế nào? | 5.5 | Chỉ vào logits, loss, backward, optimizer.step và mức thay đổi trọng số. Ví dụ một batch tách riêng với huấn luyện thật. |
| Chọn mô hình theo tiêu chí nào? | 5.6–5.8 | Mỗi năm có cùng trọng số. Chọn F1-macro cao nhất. Phân biệt recall High với F1-macro và đối chứng ReLU với xếp hạng. |
| Vì sao nhận ra ít game High nhưng vẫn chọn MLP? | 6.1–6.4 | Chọn trước theo validation. Test đánh giá trên các năm sau. Đọc ma trận theo hàng, so hai dự đoán cùng AppID, rồi xét KTC của hiệu F1-macro. |

Lượt 2020 được chạy lại trong notebook. Các lượt 2021–2023 lấy từ `cv_folds.csv` và `ablation.csv` của pipeline. Để tái lập cả bốn lượt sau khi sửa code, đặt `rebuild = True` ở mục 3.9. Phần 6 luôn tự chọn epoch trên 2023, huấn luyện lại hai mô hình và chạy bootstrap ghép cặp với 2.000 lần lấy mẫu.

## 3. Hai quyết định phát hành

Trong [pipeline.py](../steam_analysis/pipeline.py), `analyze_games(games)` lần lượt gọi `.run()` của ba lớp. Mỗi lớp nhận một DataFrame và trả về một từ điển có tên bảng làm khóa. Ví dụ, `PriceAnalysis(games).run()["price_by_tier"]` trả bảng mô tả giá. Giá và thể loại giúp đọc bối cảnh trước khi so sánh lịch ra mắt và hỗ trợ tiếng Việt.

| Hàm | Đầu vào và cách làm |
|---|---|
| [PriceAnalysis.analyze_paid_prices](../steam_analysis/insights/price.py) | Trên game trả phí, so log giá theo ba nhóm owners bằng Welch ANOVA. Games–Howell kiểm tra từng cặp khi bác bỏ giả thuyết cùng trung bình. |
| `PriceAnalysis.describe_prices(paid)` | Tính số game, trung vị, Q1 và Q3 của giá niêm yết theo nhóm. |
| `PriceAnalysis.games_howell(samples, p_value)` | Nhận ba mảng log giá và p của Welch. Khi p < 0,05, trả hiệu trung bình, hai cận và p đã hiệu chỉnh của từng cặp. |
| [GenreAnalysis.run](../steam_analysis/insights/genre_market.py) | Tách nhãn thể loại bằng explode. Một AppID có thể xuất hiện ở nhiều thể loại. |
| [ReleaseAnalysis.run](../steam_analysis/insights/context.py) | Tạo biến chỉ báo cuối tuần từ dayofweek ≥ 5 và kiểm tra nhãn Vietnamese trong languages. |
| high_rates(games, group, flag) | group là giai đoạn hoặc khoảng số ngôn ngữ. flag chia hai phía trong từng nhóm. Mean của biến High 0/1 là tỷ lệ đạt ngưỡng. |
| `genre_indicators(data)` | Trả ma trận nhãn thể loại và bảng đếm số game High khi có hoặc không có nhãn. Dùng cột include để chọn biến đưa vào công thức, giữ nguyên các dòng. |
| `adjusted_rates(games, weekend, vi, band)` | Giữ 1–29 ngôn ngữ và đủ tính năng. Dùng GLM nhị phân với sai số chuẩn HC3, lấy exp của hệ số và hai cận để có OR và KTC. |

Trong context_odds.csv, reference_share và exposed_share là tỷ lệ hai phía trên 20.137 game. Đổi mỗi tỷ lệ p sang odds p/(1 − p) rồi chia odds nhóm xét cho nhóm tham chiếu để ra crude_or. odds_ratio là exp của hệ số đã điều chỉnh. Vì cả hai dùng cùng tập game, việc đổi OR không xuất phát từ thay đổi mẫu giữa hai cột.

Mốc so sánh là ngày thường và không ghi tiếng Việt. Khoảng chứa 1 cho biết chưa tách được mối liên hệ riêng. Dữ liệu quan sát không xác định tác động của việc đổi lịch hay dịch game.

## 4. Huấn luyện và đánh giá mô hình

### [models.py](../steam_analysis/modeling/models.py)

Đọc theo thứ tự sau để theo dõi một dòng dữ liệu.

1. [store_features.py](../steam_analysis/modeling/store_features.py) chuẩn hóa số và mã hóa danh sách nhãn.
2. [models.py](../steam_analysis/modeling/models.py) tạo tám Pipeline xếp hạng và hai Pipeline đối chứng sklearn. [splits.py](../steam_analysis/modeling/splits.py) chia tập theo năm. [temporal_cv.py](../steam_analysis/modeling/temporal_cv.py) chọn tham số và so sánh tám mô hình, gồm cả baseline.
3. [neural_network.py](../steam_analysis/modeling/neural_network.py) huấn luyện cả ba mạng bằng cùng một vòng lặp. [architectures.py](../steam_analysis/modeling/architectures.py) định nghĩa các lớp mạng. [studio_export.py](../steam_analysis/modeling/studio_export.py) hiệu chỉnh xác suất và xuất riêng trọng số MLP. Trong trình duyệt, `encodeGame` tạo lại vector đầu vào theo đúng thứ tự cột đã lưu.

Phần phân loại có ba class chính. `StoreFeatures` giữ thông tin đã học để biến đổi các tập sau nhất quán. `PopularityMLP` giữ các lớp và trọng số học được. `TorchClassifier` đưa mạng PyTorch vào Pipeline của sklearn.

| Class hoặc hàm | Tham số và vì sao dùng |
|---|---|
| `StoreFeatures.fit(train, y=None)` | Tạo `scaler_` và `encoders_` rồi học trung bình và độ lệch chuẩn từ các cột số của train. `y` là tham số theo giao diện scikit-learn và phép biến đổi chỉ cần X. Với mỗi cột danh sách, `MultiLabelBinarizer.fit` học những nhãn từng gặp. Trả `self` để có thể gọi `StoreFeatures().fit(train)`. |
| `StoreFeatures.transform(games)` | Dùng bộ đã học để chuẩn hóa số và mã hóa từng nhãn thành 0/1. Với danh sách, một game có thể có nhiều cột bằng 1. Nhãn chưa thấy ở train được bỏ khỏi vector. Nền tảng chưa rõ có mã −1. `np.column_stack` ghép các khối cột và `astype(np.float32)` đưa sang kiểu dùng chung với PyTorch. |
| `PopularityMLP(input_size)` và `forward(features)` | `input_size` là số cột sau mã hóa. Mạng dùng `Linear(input_size, 64)`, ReLU, dropout 0,15, `Linear(64, 32)`, ReLU và lớp ra có ba điểm số. `forward` nhận tensor, trả ba logits mỗi game. |
| `macro_f1(labels, predictions)` | Nhận nhãn thật và nhãn mô hình. `f1_score(..., labels=range(3), average="macro", zero_division=0)` tính F1 của từng lớp với trọng số bằng nhau. Tham số cuối quy ước điểm 0 khi cách tính bị chia cho 0. |
| `fit_network(x_train, y_train, x_val, y_val, weights, epochs=None, architecture="MLP")` | `x` là ma trận đầu vào, `y` là mã lớp, `weights` là ba trọng số lớp. Dùng `TensorDataset` ghép X và y, `DataLoader(..., batch_size=256, shuffle=True)` chia và trộn batch train. Khi chọn epoch, trả mạng tại epoch có F1-macro validation cao nhất và lịch sử điểm. Khi học lại, chạy đủ số epoch đã chọn và để trống lịch sử validation. |
| `TorchClassifier.fit(X, y, eval_set=None)` | `X` là ma trận sau mã hóa, `y` gồm ba nhãn 0, 1, 2. Nếu chưa ấn định số epoch, dùng `eval_set` để chọn. Nếu thiếu cả hai, dùng `FIXED_EPOCHS = 10`. Hàm trả `self` với mạng đã học trong `network_`. |
| `logistic(weights)` | Tạo Logistic Regression với cùng trọng số lớp và giới hạn 1.000 vòng lặp ở các bước CV, kiểm tra đặc trưng và so sánh trên test. Notebook đặt tên hàm là `make_logistic` để phân biệt với Pipeline đã tạo. |
| `ml_pipelines(weights, trees, neighbors, epochs)` | Trả về tám Pipeline xếp hạng và hai Pipeline đối chứng, mỗi Pipeline gồm StoreFeatures và một bộ phân loại. Tham số lần lượt là trọng số lớp, số cây CatBoost, k của KNN và số epoch riêng của từng mạng. |
| `knn_scores(x, y, val, target)` | Trả điểm F1-macro theo k, cùng cách chia tập và mã hóa với các mô hình khác. |
| `select_knn(x, y, val, target)` | Chọn k có F1-macro cao nhất. |
| `save_mlp_for_dashboard(model, features, val_logits, val_labels, test_logits, test_labels, path)` | Nhận mạng, bộ mã hóa, logits và nhãn thật của hai tập. `validation_loss(temperature)` tính log loss validation sau khi chia logits cho nhiệt độ rồi dùng `softmax`. `minimize_scalar(..., bounds=(0.1, 10), method="bounded")` chọn nhiệt độ từ validation. Test chỉ đo log loss trước và sau. Xuất thứ tự đặc trưng, mean/scale, nhãn mã hóa và trọng số các lớp Linear thành JSON. |

### Pipeline theo Bài 05, slide 35–37

Ví dụ trong slide dự đoán giá thuê bằng hồi quy. Bài Steam dự đoán ba nhóm owners nên dùng bộ phân loại ở bước cuối. Trong [models.py](../steam_analysis/modeling/models.py), hàm sau dùng chung cho các bộ phân loại.

```python
def classification_pipeline(estimator):
    return Pipeline(steps=[
        ("features", StoreFeatures()),
        ("classifier", estimator),
    ])
```

1. `model.fit(train, y)` học cách chuẩn hóa và từ điển nhãn trên train. Pipeline chuyển bảng train thành ma trận rồi đưa vào `classifier.fit()`.
2. `model.predict(validation)` dùng lại bộ biến đổi đã học. Mỗi lượt CV khởi tạo Pipeline mới nên dữ liệu các năm sau chưa tham gia học.
3. `model.named_steps["classifier"]` lấy bộ phân loại đã học. Với CatBoost có thể đọc `tree_count_`. Với MLP, `history_` lưu lịch sử khi chọn epoch và `network_` giữ mạng để xuất sang Studio.
4. `TorchClassifier.decision_function(X)` trả ba điểm trước softmax cho mỗi game. Studio dùng chúng để hiệu chỉnh xác suất. `predict(X)` chọn lớp có điểm lớn nhất.

**Vì sao còn mã hóa riêng tập validation?** Khi chọn số cây và số epoch, `classifier__eval_set` chuyển đối số `eval_set` thẳng đến bộ phân loại. Pipeline hiện tại chỉ tự biến đổi X. Vì vậy `tuning_data` tạo ma trận validation bằng một `StoreFeatures` học trên cùng các năm train nội bộ. Tập test không tham gia bước này.

**Đầu vào của mô hình** là log giá, năm, miễn phí/trả phí, Windows/macOS/Linux, thể loại, tính năng và ngôn ngữ. Owners dùng để tạo nhãn. Tổng review, CCU và playtime dùng cho các mục phân tích mô tả. Tám mô hình dùng chung các lượt validation. Chỉ MLP và Logistic Regression được so trên test. Trong 20.415 game, Windows luôn bằng 1. Chuẩn hóa cột này cho kết quả 0 trên mọi dòng. Studio giữ cố định Windows theo mẫu.

| Thiết lập | Giá trị và ý nghĩa |
|---|---|
| Seed và trọng số | `SEED = 42` để lặp lại lần chạy trong cùng môi trường. Trọng số mỗi lớp là căn bậc hai của số game lớp đông nhất chia số game lớp đó, tính từ train. Lớp hiếm có trọng số lớn hơn. |
| Baseline | `DummyClassifier(strategy="most_frequent")` luôn chọn lớp đông nhất train. Mốc này giúp thấy vì sao accuracy cao vẫn có thể bỏ sót lớp hiếm. |
| Logistic Regression | Học một điểm tuyến tính cho từng nhóm owners. Dùng trọng số lớp tính từ train và tối đa 1.000 vòng để hội tụ. |
| KNN | `select_knn` thử 5, 15, 31 và 61 láng giềng. `weights="distance"` tăng ảnh hưởng của game ở gần. Mỗi lượt chọn k trên năm cuối của tập học. |
| Random Forest | Kết hợp 150 cây, mỗi lá có ít nhất 5 game. Mỗi cây học các quy tắc chia dữ liệu. Rừng tổng hợp xác suất của các cây để chọn nhóm. |
| CatBoost | `iterations=400` là số vòng tối đa, `depth=5` giới hạn độ sâu cây, `learning_rate=0.08` là bước cập nhật. `class_weights` đưa trọng số lớp vào học. `eval_set` là năm cuối của tập học và `early_stopping_rounds=35` dừng khi điểm validation chưa cải thiện đủ lâu. Macro-F1 dùng để theo dõi với `use_weights=false` để mỗi lớp được đọc ngang nhau. `thread_count=4` giới hạn số luồng, `verbose=False` giảm log, `allow_writing_files=False` chỉ tắt các file log riêng của CatBoost. |
| MLP | Adam dùng `lr=0.001`. `CrossEntropyLoss(weight=...)` nhận logits và nhãn 0/1/2. Mỗi batch gọi `zero_grad` để xóa gradient cũ, `loss.backward` để tính gradient và `optimizer.step` để cập nhật. Tối đa 60 epoch, đợi 8 epoch khi điểm validation chưa tăng. `eval()` tắt dropout, `no_grad()` bỏ tính gradient khi chấm. `deepcopy(state_dict())` giữ lại checkpoint tốt nhất. |
| Báo cáo so sánh | `accuracy_score` đo tỷ lệ đoán đúng toàn test. `recall_score(..., average=None)` trả recall riêng từng lớp. `argmax` chọn lớp có logit lớn nhất. Nhiệt độ dương đổi độ tập trung của tỷ lệ softmax và giữ thứ tự logits. |

### Chia tập, xếp hạng và xuất mô hình cho Studio

| Hàm trong `modeling/splits.py` | Vai trò |
|---|---|
| `time_folds(games)` | Trả lần lượt năm đánh giá, các năm huấn luyện trước đó và dữ liệu của năm đánh giá. Bắt đầu từ `CV_START`, dừng trước `TEST_START`. |
| `tuning_split(train)` | Tách năm mới nhất trong train để chọn tham số. Các năm sớm hơn dùng để học. |
| `test_split(games)` | Tách 15.561 game năm 2016–2023 và 4.854 game năm 2024–2025. MLP và Logistic Regression dùng cùng cách chia. |
| `labels(frame)`, `class_weights(y)` | Mã hóa Low, Medium, High thành 0, 1, 2. Tính trọng số trên train và báo lỗi khi thiếu một lớp để tránh chia cho 0. |

Trong `modeling/temporal_cv.py`, `run_cv(games, output)` lần lượt giữ riêng từng năm 2020–2023. Ví dụ khi chấm 2022, `tune(train)` dùng 2016–2020 để học và 2021 để chọn số cây CatBoost, số epoch riêng của từng mạng và k của KNN. Sau đó `evaluate_fold(train, validation)` học lại cả bộ mã hóa và mô hình trên 2016–2021 rồi chấm 2022. Mỗi năm đóng góp một điểm bằng nhau.

`run_cv` lưu bảng xếp hạng và trả về logits của MLP cùng nhãn thật trên các năm validation. Trong [studio_export.py](../steam_analysis/modeling/studio_export.py), `refit_studio(games, output, val_logits, val_labels)` dùng năm 2023 chọn số epoch, rồi truyền `epochs=26` cho `fit_network` để học đủ 26 lượt trên 2016–2023. Khi đó không dừng sớm theo test. Hàm xuất mô hình dùng các logits (điểm trước softmax) ngoài mẫu từ bốn lượt để tìm nhiệt độ. Hệ số này thay đổi độ tự tin nhưng giữ nguyên lớp có điểm cao nhất. Studio đọc `studio_model.json` qua `dashboard/data.js`. Studio hiện chỉ đọc trọng số MLP. Nếu một mô hình khác dẫn đầu, bảng xếp hạng vẫn ghi đúng kết quả và Studio tiếp tục dùng MLP.

**Khi vấn đáp** giải thích MLP có F1 trung bình cao nhất (0,513) và điểm năm kém nhất cao nhất (0,492). CatBoost bám sát và nhận ra nhiều game nhóm cao hơn tính trung bình. Chỉ có bốn lượt nên chưa thể khẳng định khác biệt có ý nghĩa thống kê.

**Sau khi học lại** F1-macro test đạt 0,455. Recall thấp, trung bình và cao lần lượt là 91,7%, 11,9% và 37,1%. Mô hình bỏ sót nhiều game trung bình và cao.

## 5. Lưu kết quả, biểu đồ và dữ liệu cho browser

### [pipeline.py](../steam_analysis/pipeline.py)

| Hàm | Việc làm và tham số |
|---|---|
| `run(data_path=DEFAULT_DATA, output=DEFAULT_OUTPUT)` | `data_path` là CSV, `output` là thư mục kết quả. Đọc và xử lý, vẽ EDA, gọi từng phân tích, lưu bảng CSV, huấn luyện mô hình rồi vẽ kết quả. Sau khi hoàn tất, ghi `run_info.json` với SHA-256 của CSV, mã Python và các tệp đối chiếu để nhận diện lần chạy. Trả bảng `games` cho bước xuất dashboard. |
| `analyze_games(games)` | Lập bảng theo năm, giá, thể loại và hai phép đối chiếu từ `ReleaseAnalysis.run()`. |
| [reporting.py](../steam_analysis/reporting.py) và `save_analysis_tables(tables, output)` | Lưu mỗi bảng thành CSV, giữ chỉ mục khi chỉ mục chứa nhãn hàng. |
| `reporting.write_summary(games, tables, output)` | Ghi OR và kết quả test hai mô hình. |
| `main()` | `argparse` nhận `--data` và `--output`, rồi gọi `run`. Chế độ `python -m` chạy hàm này. |

### [Biểu đồ](../steam_analysis/plots/)

| Tệp | Cách đọc và giải thích |
|---|---|
| `overview.py` | Lấy trung bình biến 0/1 để có tỷ lệ nhóm cao. Dùng đường cho diễn biến theo năm và cột cho ngày thường so với cuối tuần. |
| `insights.py` | Boxplot log giá và scatter theo thể loại. |
| `models.py` | Ma trận chuẩn hóa theo hàng để đọc recall từng lớp. Đường F1 trên 2023 dùng để chọn epoch trước khi refit. |
| `style.py` | Chỉ căn lề, lưu ảnh và đóng hình. |

### Đối chiếu kết quả

- `release_period.csv`, `localization.csv` và `context_odds.csv` lần lượt phục vụ mục 4.2–4.4.

- `modeling/comparison.py` ghép dự đoán theo AppID. `paired_difference` lấy mẫu có hoàn lại 2.000 lần, mỗi lần giữ nguyên hai dự đoán của cùng một game. Hai phân vị 2,5% và 97,5% cho khoảng tin cậy của chênh lệch F1-macro. Cột difference trong `test_comparison.csv` là hiệu trực tiếp trên test. Khoảng này chỉ phản ánh biến động khi lấy lại game với hai mô hình đã học.

Các bảng được lưu trong `outputs/steam_analysis` khi chạy pipeline.

### [dashboard.py](../steam_analysis/dashboard.py)

| Hàm | Việc làm và tham số |
|---|---|
| `load_table(results, name)` | Đọc `name.csv` từ thư mục `results`. `to_json(orient="records")` chuyển từng dòng thành object và giữ giá trị thiếu dưới dạng null. |
| `dashboard_games(games)` | Lấy các trường browser cần, xuất object với tên như `id`, `year`, `tier`, `usd`, `reviews`, `ownersMin`, `ownersMax`. `tier` và `genres` dùng chỉ số từ danh mục dùng chung. Ô Co-op, Multiplayer hay tỷ lệ review chưa biết được xuất null. |
| `export_dashboard(data_path, results, output, *, games=None)` | Dùng bảng `games` từ `run()`. Chỉ gọi `load_games` khi chạy riêng và chưa truyền bảng. Kiểm tra khớp mã SHA-256 với kết quả, ghép bảng, dữ liệu game, cấu hình và model vào `const steamData`. `output` là file JS cần ghi, mặc định `dashboard/data.js`. Trình duyệt tải được bằng script ở máy. |
| `main()` | Đọc `--data`, `--results`, `--output` rồi gọi `export_dashboard`. |

## 6. Dashboard và Studio

### [shared.js](../dashboard/assets/shared.js) dùng cho Bộ lọc và Studio

| Hàm hoặc biến | Giải thích |
|---|---|
| `el(id)`, `text(tag, value)` | Lấy phần tử HTML theo id hoặc tạo phần tử mới. `textContent` hiển thị tên game và ghi chú dưới dạng văn bản. |
| `number(value)`, `price(value)`, `percent(value)` | Định dạng số tiếng Việt, giá USD, tỷ lệ. `percent` nhận tỷ lệ thập phân, ví dụ 0,08 thành 8%. |
| `median(values)`, `highShare(games)` | Trung vị của một mảng hoặc tỷ lệ game có `tier === 2`. Trả null khi thiếu quan sát. |
| `table(id, headers, rows)` | `id` chỉ vùng đặt bảng, `headers` là tên cột, `rows` là mảng các dòng. Tạo bảng bằng DOM và hiển thị thông báo khi bộ lọc rỗng. |
| `years`, `games`, `tierNames` | Danh sách năm từ cấu hình xuất bởi Python, các object game từ `steamData.games` và tên tiếng Việt của ba lớp theo thứ tự đã huấn luyện. |

### EDA bằng Python và ghép ảnh

Trong phần 2 của notebook, `raw.info()` in kiểu và số giá trị có mặt. `raw.isna().sum()` đếm ô trống mỗi cột. `raw.isna().any(axis=1)` đánh dấu dòng thiếu ít nhất một trường. `raw.duplicated()` xét cả dòng, còn `raw.appid.duplicated()` xét khóa. `describe()` cho phân vị, giá trị nhỏ nhất và lớn nhất. Phân biệt [] với NaN và 0. Xem bảng chéo theo is_free trước khi quyết định xử lý mức giảm giá bị thiếu.

Trong phần 3, notebook giữ `raw` và làm việc trên `games = raw.copy()`. Các ô 3.1–3.6 viết trực tiếp các bước tương ứng với `validate_and_convert` và `add_analysis_columns`. Mục 3.7 dùng `pd.testing.assert_frame_equal` để đối chiếu kết quả với `load_games`. Mục 3.8 tách mẫu hồi quy bằng các điều kiện nối tiếp.

| Khi thầy hỏi | Ô cần mở | Số liệu giải thích |
|---|---|---|
| Gộp nhãn có mất game không? | 3.3 | AppID 2610250 lặp Steam Workshop. Toàn mẫu bớt 2.333 lượt nhãn, vẫn giữ 20.415 game. |
| Vì sao lưu NaN thay vì 0? | 3.4 và 3.6 | 4 game thiếu danh sách tính năng. 103 game chưa có review nên chưa xác định được tỷ lệ tích cực. |
| Dùng log giá có tác dụng gì? | 3.6 | Độ lệch giảm từ 10,197 xuống 0,281. Giá 0 vẫn thành 0. |
| Vì sao bảng có 40 cột nhưng ma trận lại có 191? | 3.7 và 5.2 | 40 cột phục vụ nhiều phân tích. Trong lượt 2020, 6 cột số cộng 185 cột nhãn tạo ma trận đầu vào. |
| Có dùng dữ liệu năm 2020 để học cách mã hóa không? | 5.1–5.3 | Fit trên 6.293 game trước 2020. Transform 2.156 game năm 2020, đối chiếu cả hai ma trận với Pipeline. |

Bốn trang chính dùng ảnh PNG. [panels.py](../steam_analysis/plots/panels.py) dùng `plot`, `barh`, `bar`, `imshow` và `hlines` để vẽ các biểu đồ thành phần. `grouped` dùng pivot đưa hai nhóm so sánh thành hai cột. Tỷ lệ toàn mẫu lấy tổng số game đạt ngưỡng chia tổng số game.

[boards.py](../steam_analysis/plots/boards.py) dùng `compose(folder, filename, title, scope, metrics, images, note)` để ghép ảnh. GridSpec chia trang thành hai hàng và hai cột. Hai biểu đồ đầu nằm ở hàng trên, biểu đồ cuối dùng cả hàng dưới. `plt.imread` đọc lại ảnh, `imshow` đặt ảnh vào từng ô, `savefig` lưu kết quả. Dùng `export_boards(results, folder)` để xuất lại mà không huấn luyện ML. Trang checks.html dùng assets/checks.js để đổi cách nhóm sai số. Trang explore.html lọc dữ liệu EDA, còn studio.html dùng mô hình đã huấn luyện.

### [mlp.js](../dashboard/studio/mlp.js) chỉ tính toán mô hình

| Hàm | Tham số và việc làm |
|---|---|
| `predictOwnerProbabilities(draft, model)` | `draft` là cấu hình đã chuyển về đúng tên cột. `model` là trọng số và bộ tiền xử lý xuất từ Python. Chuẩn hóa số theo mean/scale và mã hóa nhãn đúng thứ tự. `Math.fround` đưa đặc trưng về float32 như Python. Với mỗi nút, nhân đầu vào với trọng số rồi cộng bias. Hai lớp ẩn dùng ReLU. Lớp cuối cho logits, chia cho nhiệt độ và softmax để trả ba tỷ lệ. |
| `roundedShares(probabilities)` | Đổi ba tỷ lệ thành số nguyên tính theo một phần mười điểm phần trăm. Làm tròn xuống trước rồi phân phần còn lại theo phần lẻ lớn nhất, để các tỷ lệ hiển thị cộng đúng 100%. |

### [prediction.js](../dashboard/studio/prediction.js) điều phối form studio

| Hàm | Tham số và việc làm |
|---|---|
| `updateVariantFields(form)` | Cập nhật ô nào được nhập khi chọn miễn phí/trả phí và chế độ thử. Đồng bộ các nhãn Co-op đi kèm. Các giới hạn số bắt buộc dùng thuộc tính HTML như `min`, `max`, `required`. |
| `readDraft(input, genre, year, free, usd)` | `input` là `FormData`, `genre` là tên thể loại chính. Đổi giá thành log, checkbox thành 0/1, ghép danh sách thể loại, tính năng và ngôn ngữ. Trả object đầu vào MLP. |
| `renderExperiment(input, draft, usd, model)` | Đọc chế độ. Gọi phần nhiều mức giá hoặc so hai cấu hình A/B. Kiểm tra danh sách giá và trường hợp A, B trùng giá. Trả true khi đã hiển thị. |
| `renderReferenceContext(input, draft, comparables, firstYear, lastYear)` | Hiện ghi chú, game đối chiếu, gợi ý khảo sát và liên kết dashboard mang theo bộ lọc. `comparables` là các game đã lọc theo thể loại chính, loại giá và khoảng năm. |
| `setupPrediction()` | Điền lựa chọn từ nhãn đã học và gắn sự kiện form. Đổi đầu vào ẩn kết quả cũ. Khi gửi form, đọc biến, chạy chế độ đã chọn, tìm nhóm tham khảo trong tối đa bốn năm có dữ liệu và hiện kết quả. |

### [studio-results.js](../dashboard/studio/studio-results.js) trình bày so sánh và game đối chiếu

| Hàm | Tham số và việc làm |
|---|---|
| `setCoopLabels(categories, enabled)` | Nhận danh sách tính năng và trạng thái cần thử. Khi tắt, bỏ các nhãn Co-op. Khi bật, bổ sung nhãn chung nếu thiếu. Cùng dùng cho A/B và giá × Co-op. |
| `compareConfigurations(first, second, labelA, labelB, mode)` | Hiện hai phân phối, lấy B trừ A theo điểm phần trăm. Chỉ ra phương án có tỷ lệ High lớn hơn ở độ chính xác hiển thị và gợi ý cách kiểm tra với người chơi. |
| `showReferences(comparables, draft)` | Lấy tối đa ba game mỗi nhóm owners. Ưu tiên ít khác biệt về Co-op và Multiplayer, sau đó đến giá gần nhất, năm mới nhất rồi AppID. Đây là thứ tự hiển thị game tham khảo. |
| `showStudioAdvice(filtered, paid)` | Hiện số game High và mẫu số của từng nhóm Co-op. Khi có game trả phí nhóm High, hiển thị trung vị cùng hai tứ phân vị của giá. |
| `quartile(sorted, fraction)` | Nhận mảng đã sắp tăng và phân vị 0,25 hoặc 0,75. Nội suy giữa hai phần tử kề nhau để tóm tắt khoảng giá giữa. |

### [price-study.js](../dashboard/studio/price-study.js) chạy các kịch bản giá

| Hàm | Tham số và việc làm |
|---|---|
| `readStudyPrices(value)` | Nhận chuỗi điền trong form, đọc số USD có dấu chấm thập phân, loại trùng và sắp tăng. Chấp nhận 2–12 mức trong khoảng 0,01–10.000 USD. |
| `drawPriceChart(canvas, prices, lines)` | Nhận canvas, dãy giá và các đường gồm điểm giá/tỷ lệ. Tọa độ X theo khoảng cách giá thực, Y từ 0 đến 100%. Bảng bên dưới ghi con số ở từng điểm. |
| `showPriceStudy(prices, draft, model)` | Chỉ thay giá, sắp theo tỷ lệ nhóm High hiển thị giảm dần và lấy hai mức đầu để thử. Khi bằng điểm, ưu tiên giá thấp hơn. |
| `showPriceCoopStudy(prices, draft, model)` | Với mỗi giá, tính cho cả bản có và không Co-op. Vẽ hai đường trong mỗi nhóm owners, hiển thị bảng và chọn combo đứng đầu ở từng trạng thái Co-op. Nếu hai combo khác cả giá lẫn tính năng, muốn kiểm tra riêng Co-op thì đối chiếu hai bản ở cùng giá. |

Các ước lượng khi đổi đầu vào mô tả phản hồi của mô hình. Kết luận về tác động của giá, Co-op và tỷ lệ mua cần phép thử với người chơi. Ghi chú ý tưởng vào form chỉ dành cho người xem. MLP dùng các trường Store được liệt kê ở mục 4.

## 7. Notebook và mã thu thập dữ liệu

[Notebook phân tích](../notebooks/steam_analysis.ipynb) chạy các bước tiền xử lý trực tiếp. Mục 3.9 tự chạy lại nếu CSV, mã phân tích hoặc một trong ba tệp đối chiếu đổi. Sau khi sửa module, khởi động lại kernel để nạp code mới. Nếu thay đổi môi trường thư viện, đặt `rebuild = True`. Phần 5 minh họa Pipeline và phần 7 ghép dashboard.

[Hướng dẫn thu thập dữ liệu](../crawler/README.md) mô tả cách chạy `main.py`. File này gọi `research_pipeline.main()`. Tham số `--stage` chọn từng bước thu thập, `--run-dir` chọn thư mục lưu cache để có thể chạy tiếp. `reviewer_playtime.py` lấy thời gian chơi của người đánh giá. `finalize_dataset.py` tổng hợp dữ liệu và `export_single_dataset.py` gọi `single_frame(core)` để chọn và đổi tên cột cho bản nộp. Phần phân tích đọc trực tiếp `data/processed/Data.csv`.

| Mở file nào khi thầy hỏi | Theo dõi bước nào |
|---|---|
| [research_pipeline.py](../crawler/collection/research_pipeline.py) và [game_record.py](../crawler/collection/game_record.py) | `load_candidates` xáo trộn AppID theo seed và đọc tiến độ. `read_candidate` lấy phản hồi Store, `parse_candidate` xét điều kiện giữ game. `save_checkpoint` lưu tiến độ. `export_frame` phân biệt đã thử hết AppID với đã xử lý hết lỗi tải. |
| [steam_client.py](../crawler/collection/steam_client.py) | `Collector.fetch` ưu tiên cache. Khi cần gửi yêu cầu, `_read_payload` kiểm tra phản hồi, `_save_response` ghi kết quả và `_retry` xử lý lỗi tạm thời. |
| [backfill_dataset.py](../crawler/collection/backfill_dataset.py) và [reviewer_playtime.py](../crawler/collection/reviewer_playtime.py) | `load_plan` lập danh sách AppID cần bổ sung. Nếu thiếu giá gốc hoặc giá hiện tại, `store_patch` lấy cả hai từ cùng một phản hồi USD hợp lệ. `pending_reviews` bỏ qua game đã hoàn thành hoặc đã thử trong lượt hiện tại. |
| [finalize_dataset.py](../crawler/processing/finalize_dataset.py) | `finalize` khôi phục bản ghi, ghép dữ liệu bổ sung, lọc loại sản phẩm rồi gọi `save_snapshot`. Bảng `all` giữ game hợp lệ đã quan sát. Bảng `core` chỉ giữ game đủ trường bắt buộc. |
| [dataset_quality.py](../crawler/processing/dataset_quality.py) | `core_reasons` liệt kê lý do loại khỏi bảng core. `engineer_features` tạo nhóm owners và các chỉ số mô tả. `validate_dataset` kiểm tra bảng trước khi xuất. |
| [snapshot.py](../crawler/processing/snapshot.py) | `save_snapshot` kiểm tra và lưu các bảng cùng báo cáo độ phủ. `publish_review_snapshot` dùng lại bước này khi có thêm review. |
| [product_scope.py](../crawler/processing/product_scope.py) | `exclusion_reason` kết hợp thể loại và kết quả kiểm tra thủ công theo AppID trong [reviewed_products.json](../crawler/processing/reviewed_products.json). |

## 8. Cách trả lời nhanh khi thầy chỉ vào code

1. **Hàm này nhận gì và trả gì?** Trả lời bằng tên dữ liệu cụ thể. Ví dụ `error_groups` ghép bảng game với dự đoán theo AppID rồi đếm lỗi theo giá, năm và thể loại.
2. **Tại sao chọn phương pháp đó?** Nối kiểu biến với câu hỏi. Ví dụ, ANOVA xét trung bình log giá giữa ba nhóm, còn hồi quy logistic xét odds đạt ngưỡng sau khi kiểm soát các biến khác.
3. **Dùng kết quả nào để chốt?** Báo số liệu đúng tập, cỡ mẫu và giới hạn. Tỷ lệ nhóm cao trên trang Bộ lọc có thể đổi theo bộ lọc. Macro-F1 test dùng tập 2024–2025.
4. **Nếu cho một game mới thì đi qua đâu?** Form → `readDraft` → `predictOwnerProbabilities` → bảng kết quả. Huấn luyện và suy luận dùng cùng thứ tự đặc trưng qua JSON.
5. **Vì sao dùng class ở đây?** Ba lớp phân tích cùng nhận dữ liệu và có phương thức `run()`, nên có thể gọi lần lượt trong một vòng lặp. `StoreFeatures` giữ bộ mã hóa đã học và `TorchClassifier` giữ mạng sau khi huấn luyện. Các phép chia tập và tính trọng số chỉ phụ thuộc đầu vào nên viết thành hàm.

Khi ôn, ưu tiên tự chạy notebook và lần theo một dòng ở mỗi mục. Mở phần studio sau khi trình bày xong hai phép đối chiếu và kết quả test.

`export_observed` đọc toàn bộ bản ghi đã qua bước lọc loại và năm. Trong [observed_games.py](../crawler/processing/observed_games.py), `enrich_games` bổ sung chi tiết SteamSpy, `export_games` lưu bảng quan sát và `write_quality_report` thống kê độ phủ. Chỉ sau khi chốt dữ liệu mới chọn các game đủ trường để xuất CSV. Hạn ngạch 6.000 là phương án ban đầu đã bỏ.

## So sánh các mạng cho dữ liệu bảng

**Câu hỏi.** Khi giữ nguyên thông tin về game, cách chia tập và tiêu chí chấm, việc học thêm tương tác giữa các thuộc tính có giúp phân loại tốt hơn không?

Mỗi AppID chỉ xuất hiện một lần. Năm phát hành cho biết game thuộc đợt nào. Nếu xếp các game thành chuỗi rồi đưa vào LSTM, trạng thái của game trước sẽ truyền sang một game khác chỉ vì vị trí dòng. Để dự báo bằng LSTM, nhóm có thể thu thập số review và CCU theo tuần của từng game, dùng bốn tuần đầu để dự báo nhóm owners sau 90 ngày. Khi đó phải thu thêm nhãn đúng tại ngày 90 và thay đổi thời điểm dự báo.

### Đọc code theo thứ tự chạy

1. `run_cv(games, output)` gọi `evaluate_fold` cho từng năm. [dl_comparison.py](../steam_analysis/modeling/dl_comparison.py) dùng `save_comparisons(folds, output)` để xuất điểm từng mạng và bảng đối chứng. `summarize` tính thống kê theo mô hình.
2. [temporal_cv.py](../steam_analysis/modeling/temporal_cv.py) dùng `time_folds` chia theo năm. Ví dụ khi chấm 2022, `tuning_data` tách năm 2021 để chọn epoch trên mô hình học từ 2016–2020. `best_epoch` lấy epoch đầu tiên đạt Macro-F1 cao nhất. Sau đó khởi tạo lại mạng, học trên 2016–2021 đúng số epoch vừa chọn rồi chấm 2022.
3. [architectures.py](../steam_analysis/modeling/architectures.py) ánh xạ tên trong `NETWORKS` sang class. Mỗi constructor nhận số cột sau mã hóa. `forward` trả ba điểm logits cho mỗi game.
4. [neural_network.py](../steam_analysis/modeling/neural_network.py) dùng `TorchClassifier(weights, epochs, architecture)` trong cùng Pipeline với `StoreFeatures`. Khi `epochs=None`, cần truyền tập validation. Cả ba mạng dùng seed 42, Adam với learning rate 0,001, batch 256 và CrossEntropyLoss có trọng số lớp. Vòng chọn epoch dừng sau 8 lượt không cải thiện hoặc 60 lượt tổng cộng.
5. `summarize` tính trung bình theo năm, độ lệch chuẩn mẫu, Macro-F1 thấp nhất và Recall nhóm High. Thí nghiệm này dừng ở CV. Chỉ luồng chính gọi [studio_export.py](../steam_analysis/modeling/studio_export.py) để xuất MLP.

### Khác nhau ở đâu?

| Class | Cách xử lý một game | Lý do thử |
|---|---|---|
| PopularityMLP | Hai lớp ẩn 64 và 32, ReLU và dropout 0,15 sau lớp ẩn đầu | Mốc so sánh đang dùng cho Studio |
| ResidualNet | Chiếu đầu vào thành 64 giá trị h, cộng h với đầu ra của một khối biến đổi rồi phân lớp | Nhánh tắt cho phép giữ thông tin cũ trong khi học phần điều chỉnh |
| DeepCrossNet | Hai lần cập nhật x bằng x + x₀ ⊙ (Wx + b), sau đó đưa vào MLP. x₀ là đầu vào ban đầu, ⊙ là nhân từng phần tử | Thử tương tác như giá với thể loại. Đây là bản DCN-V2 dạng xếp chồng dùng ma trận đầy đủ |

MLP có Macro-F1 trung bình 0,5127. DCN-V2 đạt 0,5073 nhưng dao động ít hơn giữa bốn năm và nhận diện nhóm High tốt hơn 0,55 điểm phần trăm. ResNet đạt 0,4959. Tiêu chí chính là Macro-F1, nên nhóm giữ MLP. Kết quả chỉ ứng với một seed và cấu hình đã thử. Hai mạng bổ sung chưa được đánh giá trên test 2024–2025.

### Giải thích kết quả ở slide 17–27

- Slide 17 cho thấy KTC 95% của OR sau điều chỉnh chứa 1 với tiếng Việt và nằm dưới 1 với lịch ra mắt. Điều này định hướng thử nghiệm, chưa xác lập nhân quả.
- Slide 18 minh họa `classification_pipeline`. Biến đổi theo từng dòng trong `data.py` không cần học tham số. Trong `StoreFeatures.fit`, bộ chuẩn hóa học trung bình và độ lệch chuẩn, còn ba bộ mã hóa học danh sách nhãn từ tập train. `transform` ghép các cột theo đúng thứ tự đã học. Trên dữ liệu 2016–2023, 6 biến số và 27 + 63 + 103 cột nhãn tạo 199 đặc trưng. Cận owners chỉ tạo y. Mô hình không nhận thông tin review, CCU hoặc thời gian chơi.
- Slide 19 dùng năm 2019 để chọn tham số cho lượt đánh giá năm 2020. Khi học lại trên 2016–2019, bộ mã hóa thấy 22 thể loại, 60 tính năng và 103 ngôn ngữ. Cộng 6 biến số là 191 cột. Cả train và validation phải có cùng số cột trong một lượt. Số cột có thể khác giữa hai lượt.
- Slide 20 giữ nguyên thuật toán và năm chấm, chỉ bỏ một nhóm biến. Bỏ tính năng làm F1-macro của Logistic Regression giảm trung bình 0,04553. Không suy ra Co-op có tác động bằng mức giảm này.
- Slide 21 so hai cách chọn tham số. Mốc cố định là 10 epoch, 100 cây và 5 láng giềng. Trong lượt 2023, dữ liệu 2022 chọn k = 15 nhưng kết quả ở 2023 lại kém k = 5. Không chọn lại k sau khi biết điểm năm chấm.
- Slide 22 chọn theo F1-macro trung bình vì mỗi nhóm owners có trọng số như nhau. MLP hơn CatBoost 0,0047, dù CatBoost dẫn MLP hai năm đầu. Recall nhóm cao tốt nhất thuộc về Random Forest.
- Slide 23 đối chiếu MLP với `without_relu`. Hàm này thay hai ReLU bằng `nn.Identity`, giữ các lớp 64 và 32 nút, dropout và số tham số. Khi dự đoán, dropout tắt nên chuỗi các lớp affine tương đương một phép affine. Riêng `linear` đi thẳng từ đầu vào tới ba logits. Hai đối chứng vẫn chọn epoch riêng và có cách tối ưu khác nhau.
- F1-macro trung bình lần lượt là 0,5127, 0,4962 và 0,4832. Chênh lệch MLP trừ MLP bỏ ReLU tính trước khi làm tròn là 0,0166. Cả bốn năm đều dương. Chưa thể quy khoảng cách với CatBoost cho ReLU hay suy ra tương tác nghiệp vụ cụ thể.
- Slide 24 so trên cùng 4.854 game đã từng được xem. Bootstrap ghép cặp cho KTC 95% từ −0,016 đến +0,018. Chưa đủ bằng chứng MLP vượt Logistic Regression trên test. Logistic Regression nhận diện thêm 12 game nhóm cao.


### Từ kết quả mô hình đến quyết định của studio

- Slide 25–26 và notebook 6.5 dùng `error_groups` để tìm game nhóm cao bị bỏ sót. Trong 63 game phổ biến trả phí dưới 10 USD, MLP xếp 51 game vào nhóm thấp, 7 vào nhóm trung bình và 5 vào nhóm cao. Recall là 5/63. Nếu chỉ loại nhóm thấp, số loại nhầm là 51.
- Slide 27 đề xuất hai thử nghiệm. Dữ liệu hiện có chưa đo được hiệu quả thực tế của việc thay đổi lịch phát hành hoặc dịch game.

### Các hàm trong modeling/diagnostics.py

| Hàm | Đầu vào và công việc |
|---|---|
| `drop_groups(train, valid)` | Fit StoreFeatures trên train rồi bỏ đúng các cột tương ứng trong hai ma trận. Mỗi nhóm biến có số cột khác nhau tùy năm. Học lại Logistic Regression và trả về điểm từng cấu hình. |
| `fixed_scores(train, valid, tuned)` | Fit ba Pipeline có tham số cố định. Bảng tuned chứa kết quả đã chọn theo năm trong cv_folds.csv, lập chỉ mục bằng tên mô hình. |
| `compare_inputs(games, folds)` | Lặp qua time_folds. Kiểm tra cấu hình đầy đủ trùng F1-macro và recall đã lưu. Một chênh lệch âm biểu thị điểm giảm. Với bỏ biến, lấy điểm sau khi bỏ trừ điểm đầy đủ. Với tuning, lấy điểm tinh chỉnh trừ điểm cố định. |
| `error_groups(games, predictions)` | Ghép theo AppID, tính số dự đoán sai, số game nhóm cao, số nhận diện đúng và số bị xếp thấp. Với thể loại, explode tách từng nhãn. Không có game nhóm cao thì recall không xác định. |
| `save_diagnostics(games, predictions, output)` | Xuất ba bảng để notebook và dashboard dùng chung. |

Trong `plots/diagnostics.py`, `plot_features` lấy chênh lệch trung bình từng nhóm biến. `plot_tuning` đặt hai cột cạnh nhau. `plot_errors` ghi cả tỷ lệ lẫn tử số và mẫu số. `diagnostic_boards` ghép ảnh bằng hàm compose dùng chung. Biểu đồ thể loại chỉ hiện nhóm có từ 30 game thực tế thuộc nhóm cao để tránh nhấn mạnh tỷ lệ dựa trên quá ít quan sát. Ngưỡng này chỉ dành cho hiển thị, bảng CSV giữ toàn bộ nhóm.
