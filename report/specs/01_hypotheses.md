# Đặc tả 01 - Module kiểm định giả thuyết `steam_analysis/hypotheses.py`

Người viết đặc tả: Claude (18/12/2026). Người cài đặt: Codex. Người chạy: Hào.
Mục tiêu: tái tạo được bằng code mọi con số H1-H5 mà báo cáo và dashboard dùng.
Hiện các số H1-H4 chỉ có trong workbook, code gốc (`work/check_insights.py`) đã mất.

## 0. Quy tắc chung (bắt buộc)

- Chỉ dùng thư viện đã có trong `requirements-analysis.txt`: pandas, numpy, scipy, statsmodels.
- Theo style repo: nháy kép, hằng số viết HOA, docstring tiếng Việt ngắn, comment tiếng Anh,
  không ký tự unicode trang trí trong code, không seaborn, không in emoji.
- Không sửa `data.py`, `ordinal.py`, `models.py`. Chỉ thêm `hypotheses.py`, sửa `pipeline.py`
  để gọi module mới.
- Dùng `statsmodels.api.Logit` (dạng ma trận), không dùng formula: tên cột thể loại có dấu cách
  (`genre_Massively Multiplayer`) làm patsy lỗi.
- Mỗi mô hình: thêm hằng số, bỏ cột hằng trong tập con (`nunique() > 1`), `fit(disp=0, maxiter=200)`.
  Nếu `mle_retvals["converged"]` là False thì raise, không im lặng.
- OR = exp(hệ số), KTC 95% Wald = exp(conf_int()), p của Wald.

## 1. Biến dùng chung

| Tên | Định nghĩa | Lý do |
|---|---|---|
| `period` | 2016-2019, 2020-2022, 2023-2025 theo `release_year` | 2023 là mốc chia tập của mô hình; 2016-2022 tách đôi thành hai giai đoạn có cỡ gần nhau (6.293 / 6.712 / 7.410 game) |
| `weekend` | `release_weekday` là Saturday hoặc Sunday | Phép so sánh chính của H1, đặt trước khi xem số |
| `has_vi` | `"Vietnamese"` có trong `languages` | Góc nhìn Việt Nam |
| `day_of_month` | ngày trong tháng của `release_date` | H5 |
| `CONTROLS` | `ordinal_design(games)` bỏ mọi cột `weekday_*` và bỏ `genre_Education` | Cùng bộ biến của mô hình thứ bậc để kết quả hai phần nói cùng một ngôn ngữ |

Lý do bỏ `genre_Education`: 24 game Education, không game nào ở nhóm High, gây tách biệt hoàn toàn
(hệ số chạy ra vô cực, mô hình không hội tụ). Bỏ cột chứ không bỏ game: 24 game vẫn ở lại mẫu,
chỉ không được ước lượng hiệu ứng riêng. Ghi lý do này vào docstring.

## 2. Các giả thuyết

Biến kết quả của mọi mô hình: `high_popularity` (1 nếu `tier == "High"`, tức `owners_min >= 100.000`).

### H1 - Cuối tuần và độ phổ biến (gộp 2016-2025)
- Bảng thô `weekday_rates`: với `period` = "All" và từng giai đoạn, với từng thứ Monday..Sunday:
  `n`, `n_high`, `high_rate`. Thêm cột `weekday_key` 1..7 (Monday = 1) để sắp xếp.
- Mô hình: `high ~ weekend + CONTROLS` (CONTROLS có `years_since_2016` tuyến tính).

### H4 - Cuối tuần theo từng giai đoạn
- Cùng mô hình H1, fit riêng trong từng `period`.
- Kiểm định tương tác (LR):
  - M0 = `weekend + dummy(period) + CONTROLS`, M1 = M0 + `weekend x dummy(period)`; df = 2.
  - Bản 7 thứ: M0 = 6 dummy thứ (mốc Saturday) + dummy(period) + CONTROLS, M1 thêm 12 tích; df = 12.
  - LR = 2 * (llf1 - llf0), p = `scipy.stats.chi2.sf(LR, df)`.

### H2 - Tiếng Việt (kiểm tra biến gây nhiễu)
- Bảng thô: tỷ lệ High theo `has_vi` trên toàn mẫu.
- Ba cách kiểm soát số ngôn ngữ, lưu cả ba:
  1. `none`: `has_vi + CONTROLS` bỏ `log_languages`, `all_languages_declared`. Toàn mẫu.
  2. `adaptive_bins` (cách chính): chỉ game có `n_languages < 100` (183 game khai báo đủ 102-103
     ngôn ngữ bị loại vì con số này không phản ánh bản địa hóa thật). Biến kiểm soát = CONTROLS
     bỏ hai cột ngôn ngữ, cộng dummy của nhóm số ngôn ngữ. Quy tắc chia nhóm, đi từ số ngôn ngữ
     nhỏ đến lớn, gộp các giá trị liên tiếp cho đến khi nhóm có ít nhất 20 game High và 20 game
     không High; phần dư cuối gộp vào nhóm cuối. Lưu biên nhóm vào `language_bins.csv`.
     Lý do: số ngôn ngữ quan hệ với High không đơn điệu (xem bảng hỗ trợ), nên không ép dạng
     tuyến tính hay log; ngưỡng 20 sự kiện mỗi nhóm để tránh tách biệt hoàn toàn.
  3. `log_linear`: như (2) nhưng thay dummy nhóm bằng `log1p(n_languages)`. Chỉ để chứng minh
     kết quả nhạy với dạng hàm; không dùng làm kết luận.
- Bảng hỗ trợ chung (common support) `vi_support`: nhóm số ngôn ngữ (0,5], (5,10], (10,15], (15,20],
  (20,25], (25,30], (30,40], (40,99], (99,200] x `has_vi`: `n`, `high_rate`.
  Bảng này cho thấy từ khoảng 28 ngôn ngữ trở lên gần như game nào cũng có tiếng Việt.

### H3 - Review và owners
- `kendall_tau_b` và `spearman` giữa `total_reviews` và điểm giữa owners `(owners_min + owners_max) / 2`.
- Trung vị `total_reviews` theo từng khoảng `owners` (13 khoảng).
- Lý do chọn tau-b: owners chỉ có 13 giá trị nên rất nhiều cặp trùng hạng; tau-b hiệu chỉnh trùng hạng.

### H5 - Đầu tháng (đối chiếu De Luisa và cộng sự, 2021)
- Bảng thô: tỷ lệ High theo nhóm ngày 1-10, 11-20, 21-31.
- Mô hình chính: `high ~ dom10 + weekend + CONTROLS`, với `dom10 = (day_of_month - 1) / 10`,
  OR đọc là "mỗi 10 ngày muộn hơn trong tháng". Có `weekend` để tách hiệu ứng thứ.
- Độ nhạy: thay `dom10` bằng `first7 = day_of_month <= 7`.
- Ghi trong docstring: bài gốc dùng số người chơi tháng thứ hai sau phát hành (SteamDB), không phải
  owners, nên khác biệt kết quả có thể do khác biến kết quả.

## 3. Đầu ra

Hàm `run_hypotheses(games, output)` ghi vào `output / "hypotheses"`, encoding `utf-8-sig`, `index=False`:

| File | Cột |
|---|---|
| `weekday_rates.csv` | period, weekday, weekday_key, n, n_high, high_rate |
| `logit_effects.csv` | hypothesis, spec, sample, term, odds_ratio, ci_low, ci_high, p_value, n, n_high |
| `interaction_tests.csv` | test, lr, df, p_value |
| `vi_support.csv` | languages_band, has_vi, n, high_rate |
| `language_bins.csv` | bin_label, lower_exclusive, upper_inclusive, n, n_high |
| `day_of_month_rates.csv` | day_band, n, n_high, high_rate |
| `correlations.csv` | x, y, method, statistic, p_value, n |
| `reviews_by_owners.csv` | owners, owners_min, n, median_reviews |

Gọi trong `pipeline.run` ngay sau phần insight cũ, trước phần mô hình.

## 4. Nghiệm thu (sai số cho phép 0,005 với OR, 0,002 với p)

Các mốc dưới đây dùng `data/Data.csv` (20.415 game). Ba p-value của H4 2016-2019, H5 `dom10`, H5 `first7` và cận dưới KTC của H4 2020-2022 đã được kiểm chứng độc lập và ghi đến sáu chữ số thập phân. Workbook cũ ghi cận dưới H4 2020-2022 là 0,36. Kết quả tái lập theo đặc tả là 0,353127, hiển thị 0,35 khi làm tròn đến hai chữ số.

| Kiểm tra | Kết quả phải ra |
|---|---|
| H1 gộp, `weekend` | OR 0,644 [0,50; 0,84], p 0,0009 |
| H4 2016-2019 | OR 0,82 [0,53; 1,28], p 0,392394 |
| H4 2020-2022 | OR 0,54 [0,353127; 0,83], p 0,005 |
| H4 2023-2025 | OR 0,59 [0,35; 1,00], p 0,048 |
| LR weekend x period | 2,79, df 2, p 0,248 |
| LR 7 thứ x period | 32,46, df 12, p 0,0012 |
| Tỷ lệ High ngày thường / cuối tuần theo giai đoạn | 12,6% / 7,0%; 9,1% / 4,1%; 5,4% / 2,3% |
| H2 thô | không tiếng Việt 8,3% (19.724 game), có 12,6% (691 game) |
| H2 `none` | OR 2,169 [1,67; 2,82] |
| H2 `adaptive_bins` | 21 nhóm, OR 0,856 [0,57; 1,29], p 0,46 |
| H2 `log_linear` | OR khoảng 0,44 |
| H3 | Kendall tau-b 0,420; Spearman 0,512 |
| H5 thô | 1-10: 8,6%; 11-20: 8,9%; 21-31: 8,0% |
| H5 `dom10` | OR 0,959 [0,90; 1,02], p 0,184119 |
| H5 `first7` | OR 0,988, p 0,863684 |

Nếu số lệch quá sai số: dừng, báo lại phần lệch, không tự chỉnh đặc tả cho khớp.
