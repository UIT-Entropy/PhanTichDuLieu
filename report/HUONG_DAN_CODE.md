# Hiểu code đồ án phân tích game Steam

Đồ án phân tích **20.415 game phát hành giai đoạn 2016–2025**, mỗi dòng là một AppID. Biến kết quả là nhóm độ phổ biến suy ra từ khoảng owners ước lượng của SteamSpy. Đọc theo thứ tự dưới đây và chạy notebook để đối chiếu code với bảng, biểu đồ.

## 1. Luồng chạy và luồng thuyết trình

```text
data/processed/Data.csv
  → data.py: đọc, kiểm tra và tạo các cột phân tích
  → insights/ → mỗi class xử lý một câu hỏi nghiên cứu
  → modeling/ → phân cụm, so sánh mô hình theo năm và học lại MLP
  → reporting.py + plots.py → lưu bảng, tóm tắt và hình
  → dashboard.py: đóng gói dữ liệu cho trình duyệt
  → dashboard/index.html: xem kết quả bằng bộ lọc
```

[Notebook phân tích](../notebooks/steam_analysis.ipynb) gọi lại module Python. [Báo cáo Nhóm 27](Nhom27_Bao_cao.pdf) dùng các bảng và hình của lần chạy. [Trang studio](../dashboard/studio.html) là demo bổ sung của MLP, được mở từ cuối mục đánh giá khi cần.

| Bước CRISP-DM | Câu hỏi và kết quả nên trình bày |
|---|---|
| 1. Hiểu bài toán | Các đặc điểm nào liên hệ với độ phổ biến, thể loại nào đáng khảo sát và game nào có điểm review cao hơn nhóm tương đồng? Dùng owners ước lượng làm thước đo trong phạm vi mẫu. |
| 2. Hiểu dữ liệu | Giới thiệu nguồn và đơn vị AppID. Xem phân bố năm, giá, review và tỷ lệ 72,3% game nhóm thấp. |
| 3. Chuẩn bị | Chuẩn hóa CSV, tạo nhãn owners, log giá và Wilson. Chia theo năm trước khi học bộ biến đổi cho mô hình. |
| 4. Phân tích và huấn luyện | Insight 1 dùng các kiểm định cho giá và Co-op. Insight 2 so thể loại. Insight 3 đối chiếu Wilson. Baseline, CatBoost và MLP cùng học trên cách chia đã chốt. |
| 5. Đánh giá | Kiểm tra thể loại theo từng năm và chạy lại hidden gems ở hai ngưỡng review. Chọn theo CV rồi báo cáo macro-F1, recall và ma trận nhầm lẫn trên test. |
| 6. Trình bày | Dashboard dùng để đọc các phân bố và kết quả phân tích. Báo cáo đi từ câu hỏi đến số liệu và giới hạn diễn giải. |

Chạy từ thư mục gốc:

```powershell
python -m pip install -r requirements-analysis.txt
python -m steam_analysis.pipeline
python -m steam_analysis.dashboard
```

Sau đó mở `dashboard/index.html`. Nếu chỉ cần xem lại kết quả đã xuất, mở HTML trực tiếp. Khi chạy với bộ dữ liệu khác, dùng các đường dẫn tương ứng:

```powershell
python -m steam_analysis.pipeline --data data/processed/Data.csv --output outputs/my_run
python -m steam_analysis.dashboard --data data/processed/Data.csv --results outputs/my_run
```

Tham số `--output` ở lệnh dashboard là đường dẫn tới file JavaScript sẽ ghi, mặc định `dashboard/data.js`. Trang HTML đọc file mặc định nằm cùng thư mục.

## 2. Python đọc và chuẩn bị dữ liệu

### [data.py](../steam_analysis/data.py)

Các đường dẫn dùng chung là `ROOT`, `DEFAULT_DATA`, `DEFAULT_OUTPUT`. `FIRST_YEAR` và `LAST_YEAR` đặt phạm vi 2016–2025. `MARKET_START_YEAR = 2022` và `MIN_GENRE_GAMES = 100` dùng cho cách chia và biểu đồ thể loại. `TIERS` giữ thứ tự Low, Medium, High. `CONTENT_GENRES` là các nhóm dùng để so sánh. Các danh sách tên cột chỉ định trường nào phải có và cần được chuyển sang số, trạng thái hoặc danh sách.

| Hàm | Tham số và cách chạy |
|---|---|
| `parse_list(value)` | Nhận một ô CSV của thể loại, tính năng hoặc ngôn ngữ. `json.loads(value)` đổi chuỗi JSON thành danh sách Python. Ô thiếu thành danh sách rỗng. |
| `dataset_hash(path)` | Nhận đường dẫn CSV kiểu `Path`, đọc nội dung dạng byte và trả mã SHA-256. Dùng để kiểm tra dashboard ghép đúng CSV với bộ kết quả huấn luyện. |
| `load_games(path)` | Đọc bằng `pd.read_csv(path, encoding="utf-8-sig", low_memory=False)`. Encoding xử lý CSV có BOM. Gọi hai hàm xử lý bên dưới rồi trả DataFrame. |
| `validate_and_convert(games)` | Kiểm tra cột bắt buộc, AppID duy nhất, ngày và cận owners. `pd.to_datetime(..., format="%Y-%m-%d", errors="coerce")` chuyển ngày sai thành giá trị thiếu để báo lỗi rõ. `pd.to_numeric(..., errors="raise")` chuyển các cột số. `map` chuyển True/False sang 1/0 và đọc các danh sách bằng `parse_list`. Hàm sửa bảng nhận vào. |
| `add_analysis_columns(games)` | Thêm cột phục vụ EDA, insight và mô hình vào DataFrame đã chuẩn hóa. Hàm sửa bảng nhận vào. |

Các cột cần nhớ:

- `tier` dùng `np.select` để gán Low nếu `owners_max <= 20_000` và High nếu `owners_min >= 100_000`. Các khoảng còn lại là Medium. Hai ngưỡng dùng hai cận khác nhau vì nguồn báo một khoảng.
- `high_popularity` là biến 0/1 dùng khi hồi quy logistic và tính tỷ lệ nhóm cao. `has_coop` nhận diện các nhãn có chữ Co-op. `has_multiplayer` tìm nhãn `Multi-player`. Danh sách categories rỗng cho trạng thái chưa biết.
- `log_price = log1p(original_price_usd)`. Biểu thức là log tự nhiên của `1 + giá`, áp dụng được với giá 0 và giúp giảm độ lệch phải.
- `total_reviews` là tổng review tích cực và tiêu cực. `positive_rate` là tỷ lệ tích cực trên tổng review. `wilson` là cận dưới Wilson hai phía 95%, dùng `z = 1.96`. Với 0 review, hai chỉ số tỷ lệ để thiếu. Wilson giúp so game có số review rất khác nhau.

**Ví dụ theo một dòng:** Cận owners 0–20.000 → Low. Game giá 9,99 USD → log giá khoảng 2,40. Game có 90 tích cực và 10 tiêu cực → tổng 100, tỷ lệ 90%, Wilson khoảng 82,6%. Nếu game phát hành 2024, dòng này nằm trong test của mô hình.

## 3. Ba nhóm phân tích

### Ba class trong [insights/](../steam_analysis/insights/)

| File | Class và dữ liệu giữ lại |
|---|---|
| [price_coop.py](../steam_analysis/insights/price_coop.py) | `PriceCoopInsight(games)` giữ bảng gốc để từng phép kiểm định lấy đúng mẫu. Chỉ phép so sánh giá giới hạn ở game trả phí. |
| [genre_market.py](../steam_analysis/insights/genre_market.py) | `GenreMarketInsight(games, start_year, end_year)` giữ game trong khoảng năm đã chọn, mặc định 2022–2025. `summarize(labels, columns)` là phương thức tĩnh vì chỉ cần bảng nhãn và cột nhóm. |
| [hidden_gems.py](../steam_analysis/insights/hidden_gems.py) | `HiddenGemsInsight(games, min_peers=30)` giữ các game có Wilson hợp lệ và số game đối chiếu tối thiểu. `run()` gọi `find()` ở ngưỡng 20 và 50 review. |

**Ví dụ chạy riêng insight 3** từ thư mục gốc dự án

```python
from steam_analysis.data import DEFAULT_DATA, load_games
from steam_analysis.insights import HiddenGemsInsight

games = load_games(DEFAULT_DATA)
analysis = HiddenGemsInsight(games, min_peers=30)
print(analysis.find(min_reviews=50).head())
```

**Giải thích khi vấn đáp.** Class mô tả cách phân tích. Biến `analysis` là một đối tượng cụ thể. Khi tạo đối tượng, `__init__` lưu dữ liệu và tham số. `self` chỉ đối tượng đang gọi phương thức. Ví dụ `analysis.find(50)` dùng lại `self.min_peers` đã đặt là 30.

Mỗi class đóng gói dữ liệu và cách xử lý của một insight. Trong `analyze_games`, vòng lặp gọi cùng phương thức `insight.run()` nhưng mỗi đối tượng thực hiện phép phân tích riêng. Đây là đa hình trong Python. Ba class cùng trả từ điển có khóa là tên bảng và giá trị là DataFrame. Khi thêm insight, cần đặt tên bảng riêng để `tables.update()` không ghi đè kết quả trước.


| Hàm | Tham số, thao tác và đầu ra |
|---|---|
| `PriceCoopInsight.analyze_paid_prices()` | Nhận DataFrame đã xử lý. Lọc game trả phí, `groupby("tier")` rồi `agg` để lấy số game, trung vị, Q1 và Q3 bằng USD. `stats.f_oneway(*samples, equal_var=False)` chạy Welch ANOVA trên log giá. `samples` là ba mảng Low, Medium, High. Nếu p < 0,05, `stats.tukey_hsd(*samples, equal_var=False)` chạy Games–Howell. Trả bảng giá, từ điển kết quả Welch và bảng hậu kiểm từng cặp. |
| `PriceCoopInsight.analyze_coop()` | `pd.crosstab(has_coop, tier)` đếm bảng 2 × 3. `reindex` cố định thứ tự hiển thị. `stats.chi2_contingency(coop)` trả thống kê, p-value và tần số kỳ vọng. Cramér’s V với bảng này là căn bậc hai của chi-square chia cho N. Trả bảng đếm và từ điển kiểm định. |
| `PriceCoopInsight.adjusted_odds()` | Bỏ các dòng chưa xác định Co-op/Multiplayer. Tạo cờ 0/1 cho các thể loại có biến thiên. `smf.glm(formula, data=model_data, family=Binomial())` hồi quy logistic với biến đích thuộc nhóm cao. `C(release_year)` coi năm là danh mục. `fit(cov_type="HC3")` tính sai số chuẩn điều chỉnh theo cách HC3. Lấy `np.exp` của hệ số và hai cận từ `conf_int()` để trả odds ratio và khoảng tin cậy. |
| `GenreMarketInsight.run()` | Lọc năm 2022–2025. `explode("content_genres")` đưa mỗi nhãn thể loại lên một dòng để tổng hợp. `groupby` tính số AppID riêng, số thuộc nhóm cao, giá trung vị game trả phí và review trung vị. Trả bảng theo thể loại và bảng thể loại × năm. |
| `HiddenGemsInsight.find(min_reviews)` | Chỉ xét game có Wilson hợp lệ và đủ review. Tạo nhóm cùng thể loại và năm, cần ít nhất 30 game **khác**. `np.delete(scores, index)` bỏ chính game đang xét khỏi mốc. Lấy trung vị mốc nếu game thuộc nhiều nhóm, rồi `merge` vào thông tin game bằng `appid`. Giữ ứng viên owners thấp có Wilson cao hơn mốc. Sắp theo chênh lệch giảm dần, sau đó theo tổng review giảm dần và AppID tăng dần. |

### Khi thầy hỏi vì sao dùng phép đó

- **Welch ANOVA** trả lời câu hỏi về trung bình **log giá** của ba nhóm. Giá trung vị 4,99 USD và 14,99 USD là số mô tả để người đọc hiểu mức chênh theo đơn vị gốc. Hậu kiểm giúp biết cặp nào khác nhau. Kết quả p-value quá nhỏ có thể bị làm tròn trong tính toán, nên báo dưới ngưỡng hiển thị.
- **Chi-square** dùng hai biến phân loại là Co-op và nhóm owners. So 17,99% với 7,37% để đọc chênh lệch quan sát. **Odds ratio Co-op khoảng 1,51** là tỷ số odds có điều chỉnh theo các biến trong mô hình. Xác suất và odds có thang diễn giải khác nhau.
- **Insight thể loại** dùng cả tử số và mẫu số. Massively Multiplayer có 21 game nhóm cao trên 155 game. Một game nhiều thể loại xuất hiện trong nhiều nhóm mô tả, còn hồi quy giữ mỗi game một dòng.
- **Hidden gems** xếp theo phần vượt mốc đối chiếu, nên một game có Wilson rất cao vẫn có thể đứng dưới game khác nếu nhóm tham chiếu của nó cũng mạnh. Chạy ngưỡng 20 và 50 review cho hai top 10 trùng 5 game. Đây là ví dụ quay lại chuẩn bị dữ liệu rồi đánh giá độ nhạy.

## 4. Huấn luyện và đánh giá mô hình

### [models.py](../steam_analysis/modeling/models.py)

Đọc theo thứ tự sau để theo dõi một dòng dữ liệu.

1. [store_features.py](../steam_analysis/modeling/store_features.py) chuẩn hóa số và mã hóa danh sách nhãn.
2. [models.py](../steam_analysis/modeling/models.py) tạo sáu Pipeline sklearn. [temporal_cv.py](../steam_analysis/modeling/temporal_cv.py) chia tập theo năm và so sánh cả sáu mô hình.
3. [neural_network.py](../steam_analysis/modeling/neural_network.py) chứa mạng PyTorch, vòng lặp huấn luyện và phần xuất trọng số. Trong trình duyệt, `encodeGame` tạo lại vector đầu vào theo đúng thứ tự cột đã lưu.

Phần phân loại có ba class chính. `StoreFeatures` giữ thông tin đã học để biến đổi các tập sau nhất quán. `PopularityMLP` giữ các lớp và trọng số học được. `TorchClassifier` đưa mạng PyTorch vào Pipeline của sklearn.

| Class hoặc hàm | Tham số và vì sao dùng |
|---|---|
| `StoreFeatures.fit(train, y=None)` | Tạo `scaler_` và `encoders_` rồi học trung bình và độ lệch chuẩn từ các cột số của train. `y` là tham số theo giao diện scikit-learn và phép biến đổi chỉ cần X. Với mỗi cột danh sách, `MultiLabelBinarizer.fit` học những nhãn từng gặp. Trả `self` để có thể gọi `StoreFeatures().fit(train)`. |
| `StoreFeatures.transform(games)` | Dùng bộ đã học để chuẩn hóa số và mã hóa từng nhãn thành 0/1. Với danh sách, một game có thể có nhiều cột bằng 1. Nhãn chưa thấy ở train được bỏ khỏi vector. Nền tảng chưa rõ có mã −1. `np.column_stack` ghép các khối cột và `astype(np.float32)` đưa sang kiểu dùng chung với PyTorch. |
| `PopularityMLP(input_size)` và `forward(features)` | `input_size` là số cột sau mã hóa. Mạng dùng `Linear(input_size, 64)`, ReLU, dropout 0,15, `Linear(64, 32)`, ReLU và lớp ra có ba điểm số. `forward` nhận tensor, trả ba logits mỗi game. |
| `macro_f1(labels, predictions)` | Nhận nhãn thật và nhãn mô hình. `f1_score(..., labels=range(3), average="macro", zero_division=0)` tính F1 của từng lớp với trọng số bằng nhau. Tham số cuối quy ước điểm 0 khi cách tính bị chia cho 0. |
| `fit_mlp(x_train, y_train, x_val, y_val, weights, epochs=None)` | `x` là ma trận đầu vào, `y` là mã lớp, `weights` là ba trọng số lớp. Dùng `TensorDataset` ghép X và y, `DataLoader(..., batch_size=256, shuffle=True)` chia và trộn batch train. Trả mạng có checkpoint tốt nhất và bảng lịch sử epoch. |
| `ml_pipelines(weights, trees, neighbors, epochs)` | Trả về sáu Pipeline, mỗi Pipeline gồm StoreFeatures và một bộ phân loại. Tham số lần lượt là trọng số lớp, số cây CatBoost, k của KNN và số epoch MLP. |
| `select_knn(x, y, val, target)` | Tạo Pipeline cho từng giá trị k, học trên x và dự đoán trên val, trả về k có macro-F1 cao nhất. |
| `save_mlp_for_dashboard(model, features, val_logits, val_labels, test_logits, test_labels, path)` | Nhận mạng, bộ mã hóa, logits và nhãn thật của hai tập. `validation_loss(temperature)` tính log loss validation sau khi chia logits cho nhiệt độ rồi dùng `softmax`. `minimize_scalar(..., bounds=(0.1, 10), method="bounded")` chọn nhiệt độ từ validation. Test chỉ đo log loss trước và sau. Xuất thứ tự đặc trưng, mean/scale, nhãn mã hóa và trọng số các lớp Linear thành JSON. |

### Pipeline theo Bài 05, slide 35–37

Ví dụ trong slide dự đoán giá thuê bằng hồi quy. Bài Steam dự đoán ba nhóm owners nên dùng bộ phân loại ở bước cuối. Trong [models.py](../steam_analysis/modeling/models.py), hàm sau dùng chung cho cả sáu bộ phân loại.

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

**K-Means** dùng Pipeline riêng trong [clustering.py](../steam_analysis/modeling/clustering.py). `StandardScaler` chuẩn hóa bốn biến số, sau đó `fit_predict` gán cụm. Nhãn owners chỉ dùng để mô tả kết quả phân cụm.


**Đầu vào của mô hình** là log giá, năm, miễn phí/trả phí, Windows/macOS/Linux, thể loại, tính năng và ngôn ngữ. Owners dùng để tạo nhãn. Tổng review, CCU và playtime dùng cho các mục phân tích mô tả. Việc dùng cùng train, validation và test giúp sáu mô hình được so trên cùng điều kiện.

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

### Chọn mô hình cho Studio qua thời gian

Trong `modeling/temporal_cv.py`, `run_cv(games, output)` lần lượt giữ riêng từng năm 2020–2023. Ví dụ khi chấm 2022, `tune(train)` dùng 2016–2020 để học và 2021 để chọn số cây CatBoost, số epoch MLP và k của KNN. Sau đó `evaluate_fold(train, validation)` học lại cả bộ mã hóa và mô hình trên 2016–2021 rồi chấm 2022. Mỗi năm đóng góp một điểm bằng nhau.

`refit_studio` dùng năm 2023 chọn số epoch, rồi truyền `epochs=26` cho `fit_mlp` để học đủ 26 lượt trên 2016–2023. Khi đó không dừng sớm theo test. Hàm xuất mô hình dùng các logits (điểm trước softmax) ngoài mẫu từ bốn lượt để tìm nhiệt độ. Hệ số này thay đổi độ tự tin nhưng giữ nguyên lớp có điểm cao nhất. Studio đọc `studio_model.json` qua `dashboard/data.js`. Trình duyệt hiện chỉ hỗ trợ MLP nên nếu mô hình khác đứng đầu, pipeline dừng trước khi xuất.

**Khi vấn đáp** giải thích MLP có F1 trung bình cao nhất (0,513) và điểm năm kém nhất cao nhất (0,492). CatBoost bám sát và nhận ra nhiều game nhóm cao hơn tính trung bình. Chỉ có bốn lượt nên chưa thể khẳng định khác biệt có ý nghĩa thống kê.

**Sau khi học lại** F1-macro test đạt 0,455. Recall thấp, trung bình và cao lần lượt là 91,7%, 11,9% và 37,1%. Mô hình bỏ sót nhiều game trung bình và cao.

## 5. Lưu kết quả, biểu đồ và dữ liệu cho browser

### [pipeline.py](../steam_analysis/pipeline.py)

| Hàm | Việc làm và tham số |
|---|---|
| `run(data_path=DEFAULT_DATA, output=DEFAULT_OUTPUT)` | `data_path` là CSV, `output` là thư mục kết quả. Đọc và xử lý, vẽ EDA, gọi từng phân tích, lưu bảng CSV, huấn luyện mô hình rồi vẽ kết quả. Sau khi hoàn tất, ghi `run_info.json` với SHA-256 của CSV để nhận diện lần chạy. |
| `analyze_games(games)` | Ghép bảng phân bố theo năm với chín bảng từ ba insight. |
| [reporting.py](../steam_analysis/reporting.py) và `save_analysis_tables(tables, output)` | Lưu mỗi bảng thành CSV, giữ chỉ mục khi chỉ mục chứa nhãn hàng. |
| `reporting.write_summary(games, tables, output)` | Ghi kết quả ba insight và điểm Studio vào summary.md. |
| `main()` | `argparse` nhận `--data` và `--output`, rồi gọi `run`. Chế độ `python -m` chạy hàm này. |

### [plots.py](../steam_analysis/plots.py)

| Hàm | Việc làm và tham số |
|---|---|
| `save(fig, folder, name)` | Nhận figure Matplotlib và lưu `folder/name.png` với 150 DPI. `plt.close(fig)` giải phóng hình sau khi xuất. |
| `plot_eda(games, folder)` | Vẽ 4 hình nhỏ cho năm, nhóm owners, log giá và log review. Vẽ thêm tỷ lệ thiếu của các trường bổ sung trong hình khác. |
| `plot_insights(games, coop, market, gems, folder)` | `coop` là bảng chéo, `market` là tổng hợp thể loại, `gems` là danh sách ứng viên. Vẽ boxplot giá, cột chồng Co-op, scatter của thể loại và scatter Wilson. |
| `plot_models(predictions, history, folder)` | Vẽ ma trận nhầm lẫn của Studio và đường F1 khi chọn số epoch trên 2023. |

Các bảng chính nằm trong `outputs/steam_analysis`. `statistical_tests.csv` có thống kê kiểm định và p-value. `price_posthoc.csv` ghi từng cặp giá. `adjusted_odds.csv` ghi hồi quy. `market_by_genre_year.csv` hỗ trợ so thể loại theo năm. Các phiên bản `hidden_gems*.csv` dùng hai ngưỡng review. Xem cv_summary.csv để so sánh, studio_metrics.csv để đọc kết quả test và test_predictions.csv để tìm ví dụ.

### [dashboard.py](../steam_analysis/dashboard.py)

| Hàm | Việc làm và tham số |
|---|---|
| `load_table(results, name)` | Đọc `name.csv` từ thư mục `results`. `to_json(orient="records")` chuyển từng dòng thành object và giữ giá trị thiếu dưới dạng null. |
| `dashboard_games(games)` | Lấy các trường browser cần, xuất object với tên như `id`, `year`, `tier`, `usd`, `reviews`, `ownersMin`, `ownersMax`. `tier` và `genres` dùng chỉ số từ danh mục dùng chung. Ô Co-op, Multiplayer hay tỷ lệ review chưa biết được xuất null. |
| `export_dashboard(data_path, results, output)` | Đọc CSV, kiểm tra khớp mã SHA-256 với kết quả, ghép bảng, dữ liệu game, cấu hình và model vào `const steamData`. `output` là file JS cần ghi, mặc định `dashboard/data.js`. Trình duyệt tải được bằng script ở máy. |
| `main()` | Đọc `--data`, `--results`, `--output` rồi gọi `export_dashboard`. |

## 6. JavaScript và hai trang HTML

`index.html` là dashboard chính. `studio.html` chứa form demo. Cả hai dùng `style.css` cho bố cục, bảng, màu và cách hiển thị trên điện thoại. Các thẻ script có `defer`, nên tải theo thứ tự khai báo và chạy khi HTML đã được đọc. `data.js` là file xuất tự động. Đọc `dashboard.py` để hiểu file này được tạo ra thế nào.

### [shared.js](../dashboard/assets/shared.js) dùng chung cho hai trang

| Hàm hoặc biến | Giải thích |
|---|---|
| `el(id)`, `text(tag, value)` | Lấy phần tử HTML theo id hoặc tạo phần tử mới. `textContent` hiển thị tên game và ghi chú dưới dạng văn bản. |
| `number(value)`, `price(value)`, `percent(value)`, `score(value)` | Định dạng số tiếng Việt, giá USD, tỷ lệ và điểm. `percent` nhận tỷ lệ thập phân, ví dụ 0,08 thành 8%. |
| `median(values)`, `highShare(games)` | Trung vị của một mảng hoặc tỷ lệ game có `tier === 2`. Trả null khi thiếu quan sát. |
| `table(id, headers, rows)` | `id` chỉ vùng đặt bảng, `headers` là tên cột, `rows` là mảng các dòng. Tạo bảng bằng DOM và hiển thị thông báo khi bộ lọc rỗng. |
| `years`, `games`, `tierNames` | Danh sách năm từ cấu hình xuất bởi Python, các object game từ `steamData.games` và tên tiếng Việt của ba lớp theo thứ tự đã huấn luyện. |

### Dashboard phân tích

Trang EDA dùng bố cục tổng quan Power BI của Huỳnh Gia Hào. Các biểu đồ được tính lại từ Data.csv trên web. `dashboard.py` chuyển ngày phát hành thành `weekday` từ 0 (thứ Hai) đến 6 (Chủ nhật). Biến này chỉ phục vụ EDA.

Hàm `renderMarket` nhận mẫu sau khi lọc. Biểu đồ phân tán dùng thang log cho số game. Mỗi game có thể mang nhiều nhãn. Hàm `drawPeriods` tính chênh lệch theo điểm phần trăm giữa từng thứ và toàn bộ ngày trong cùng giai đoạn đã lọc. Các biểu đồ dùng chung thang so sánh. Nếu một thứ không có game, ô tương ứng hiển thị dấu gạch ngang.


`filters.js` lọc mẫu và gọi hàm vẽ của từng trang. `overview.js` hiển thị phân bố owners, `market.js` hiển thị thị trường, `insights.js` hiển thị ba insight, `models.js` đọc kết quả CV và K-Means.

| Hàm | Tham số và việc làm |
|---|---|
| `drawYearChart(yearCounts, visibleYears)` | `yearCounts` là mảng đếm ba nhóm cho mỗi năm. Tạo cột chồng từ số game. Hàm nhỏ `shape(tag, attributes, label)` tạo từng thành phần SVG của hình. |
| `drawOwnerMix(counts, total)` | `counts` là số game theo ba lớp. Tính tỷ lệ trên `total` và vẽ ba thanh ngang kèm cỡ mẫu. |
| `drawRanking(rows)` | `rows` có tên thể loại, tử số và mẫu số. Vẽ thanh xếp hạng theo tỷ lệ nhóm cao và ghi trị số phần trăm. |
| `render()` | Đọc bộ lọc HTML, lọc mảng game, cập nhật KPI, biểu đồ và bảng insight. Mốc Wilson và danh sách đủ chuẩn đến từ Python. Khi đổi ngưỡng 20/50, chọn danh sách tương ứng rồi lọc hiển thị. |
| Khởi tạo và sự kiện | Điền menu năm/thể loại, hiện ANOVA và điểm test từ file xuất. Bộ lọc gọi lại `render()` ngay khi đổi. Nút đặt lại gán cụ thể năm, thể loại, loại giá và ngưỡng review mặc định. `URLSearchParams` đọc bộ lọc nếu mở trang từ demo studio. |

**Điểm dễ bị hỏi:** Số lượng và tỷ lệ mô tả thay đổi theo bộ lọc. Kết quả kiểm định, hồi quy và điểm mô hình là số liệu của lần chạy Python. Chú thích trên trang ghi rõ phạm vi.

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
| `compareConfigurations(first, second, labelA, labelB, mode, aHasCoop)` | `first` và `second` là hai mảng tỷ lệ của A và B. `labelA`, `labelB` mô tả hai phương án. `mode` cho biết thử giá hay Co-op và `aHasCoop` là trạng thái A. Hiện chênh lệch B − A theo điểm phần trăm. Mốc 3 điểm là quy ước để ưu tiên thứ tự thử. |
| `showReferences(comparables, draft, lastYear)` | Tìm tối đa ba game mỗi nhóm owners. Hàm nội bộ `distance(game)` cộng chênh log giá tuyệt đối, 0,5 điểm nếu khác Co-op, 0,5 nếu khác Multiplayer và 0,12 điểm mỗi năm cũ hơn. Khoảng cách nhỏ hơn được ưu tiên. Bảng hiển thị khoảng owners gốc và link Steam. |
| `showStudioAdvice(filtered, paid, gems)` | `filtered` là nhóm đối chiếu, `paid` là các game trả phí thuộc nhóm đó, `gems` là danh sách hidden gems khớp. Tóm tắt chênh lệch Co-op, khoảng giá và review nên đọc. Các mốc về cỡ mẫu chỉ dùng cho cách hiển thị gợi ý. |
| `quartile(sorted, fraction)` | Nhận mảng đã sắp tăng và phân vị 0,25 hoặc 0,75. Nội suy giữa hai phần tử kề nhau để tóm tắt khoảng giá giữa. |

### [price-study.js](../dashboard/studio/price-study.js) chạy các kịch bản giá

| Hàm | Tham số và việc làm |
|---|---|
| `readStudyPrices(value)` | Nhận chuỗi điền trong form, đọc số USD có dấu chấm thập phân, loại trùng và sắp tăng. Chấp nhận 2–12 mức trong khoảng 0,01–10.000 USD. |
| `drawPriceChart(canvas, prices, lines)` | Nhận canvas, dãy giá và các đường gồm điểm giá/tỷ lệ. Tọa độ X theo khoảng cách giá thực, Y từ 0 đến 100%. Bảng bên dưới ghi con số ở từng điểm. |
| `showPriceStudy(prices, draft, model)` | Giữ cấu hình và thay log giá. Tính ba tỷ lệ từng mức và chọn mức dẫn đầu nhóm cao. Mức đối chiếu ưu tiên mức rẻ nhất còn trong 3 điểm phần trăm, hoặc mức xếp kế tiếp. |
| `showPriceCoopStudy(prices, draft, model)` | Với mỗi giá, tính cho cả bản có và không Co-op. Vẽ hai đường trong mỗi nhóm owners, hiển thị bảng và chọn combo đứng đầu ở từng trạng thái Co-op. Nếu hai combo khác cả giá lẫn tính năng, muốn kiểm tra riêng Co-op thì đối chiếu hai bản ở cùng giá. |

Các ước lượng khi đổi đầu vào mô tả phản hồi của mô hình. Kết luận về tác động của giá, Co-op và tỷ lệ mua cần phép thử với người chơi. Ghi chú ý tưởng vào form chỉ dành cho người xem. MLP dùng các trường Store được liệt kê ở mục 4.

## 7. Notebook và mã thu thập cũ

[Notebook phân tích](../notebooks/steam_analysis.ipynb) đọc `Data.csv`, hiển thị thống kê mô tả, gọi `run` và mở kết quả. `show_table(name, n=12)` đọc CSV kết quả và hiển thị tối đa `n` dòng. `show_figure(name)` mở PNG cùng tên. Cell cuối đọc metrics, lấy tên mô hình có macro-F1 validation cao nhất rồi minh họa dự đoán đúng và sai.

[Hướng dẫn thu thập dữ liệu](../crawler/README.md) mô tả cách chạy `main.py`. File này gọi `research_pipeline.main()`. Tham số `--stage` chọn từng bước thu thập, `--run-dir` chọn thư mục lưu cache để có thể chạy tiếp. `reviewer_playtime.py` lấy thời gian chơi của người đánh giá. `finalize_dataset.py` tổng hợp dữ liệu và `export_single_dataset.py` gọi `single_frame(core, observed, mode="submission")` để chọn và đổi tên cột cho bản nộp. Phần phân tích đọc trực tiếp `data/processed/Data.csv`.

## 8. Cách trả lời nhanh khi thầy chỉ vào code

1. **Hàm này nhận gì và trả gì?** Trả lời bằng tên dữ liệu cụ thể. Ví dụ `analyze_coop` nhận bảng game và trả bảng đếm cùng kết quả Chi-square.
2. **Tại sao chọn phương pháp đó?** Nối kiểu biến với câu hỏi. Ví dụ, ANOVA xét trung bình log giá giữa ba nhóm, còn Chi-square xét liên hệ của hai biến phân loại.
3. **Dùng kết quả nào để chốt?** Báo số liệu đúng tập, cỡ mẫu và giới hạn. Tỷ lệ nhóm cao hiện trên dashboard có thể đổi theo bộ lọc. Macro-F1 test dùng tập 2024–2025.
4. **Nếu cho một game mới thì đi qua đâu?** Form → `readDraft` → `predictOwnerProbabilities` → bảng kết quả. Huấn luyện và suy luận dùng cùng thứ tự đặc trưng qua JSON.
5. **Vì sao dùng class ở đây?** Mỗi insight có dữ liệu và phương thức riêng nhưng dùng chung cách gọi `run()`. Bộ mã hóa và MLP giữ tham số đã học. Các thao tác xuất bảng và vẽ hình chỉ cần hàm.

Khi ôn, ưu tiên tự chạy notebook và lần theo một dòng ở mỗi mục. Mở phần studio sau khi trình bày xong ba insight và kết quả test.

Trong crawler, `sample_and_export` đọc trạng thái lần thu thập, sau đó gọi bốn hàm trong [sampling.py](../crawler/processing/sampling.py). `select_games` trả danh sách mẫu và hạn ngạch. `enrich_games` bổ sung dữ liệu SteamSpy. `export_games` ghi bảng game. `write_quality_report` ghi số dòng, tỷ lệ thiếu và tình trạng thu thập.

## Phân cụm game bằng K-Means

[clustering.py](../steam_analysis/modeling/clustering.py) nhận bảng game và thư mục kết quả. Hàm `cluster_games` giữ các game có thông tin Co-op và Multiplayer, chuẩn hóa log giá, hai cờ tính năng và số ngôn ngữ. Mỗi lần chạy thử 2–6 cụm với `n_init=10`, tức mười lần khởi tạo tâm cho mỗi k. Điểm silhouette so sánh khoảng cách trong cụm và giữa các cụm. Chọn k có điểm cao nhất trên cùng mẫu 3.000 game. Đây là phân tích mô tả toàn bộ dữ liệu. Owners dùng để mô tả các cụm sau khi chia. Mã cụm chỉ dùng để nhận diện cụm.

`cluster_profiles.csv` tóm tắt từng cụm, `game_clusters.csv` nối AppID với cụm, `cluster_scores.csv` ghi điểm từng k. K trong KNN là số hàng xóm tham gia bỏ phiếu. K trong K-Means là số cụm cần tìm.

Để thử độ nhạy, gọi `cluster_games(games, output / "kmeans_log", log_languages=True)`. Cách này giảm ảnh hưởng của các giá trị lớn trong cột số ngôn ngữ và lưu riêng kết quả.
