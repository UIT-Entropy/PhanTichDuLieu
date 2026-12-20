# Đặc tả 02 - Xuất dữ liệu hình sao cho Power BI `steam_analysis/powerbi_export.py`

Người viết đặc tả: Claude (18/12/2026). Người cài đặt: Codex. Người chạy: Hào.
Làm sau đặc tả 01, vì cần các bảng trong `outputs/steam_analysis/hypotheses/`.

## 0. Nguyên tắc thiết kế (lý do của mọi quy định bên dưới)

1. **Pandas tính, Power BI trình bày.** Power BI chỉ được đếm và chia (`COUNTROWS`, `DIVIDE`).
   Mọi con số có tính thống kê (OR, KTC, p, macro-F1, ma trận nhầm lẫn) do Python tính rồi xuất
   thành bảng cố định. Không xuất cột nào khiến Power BI phải tính lại thống kê.
2. **Mô hình hình sao** (slide Bai03 trang 15): một bảng sự kiện `fact_games`, mỗi game một dòng;
   các bảng chiều nhỏ chứa nhãn tiếng Việt và thứ tự sắp xếp. Nhãn nằm ở bảng chiều, không lặp
   trong bảng sự kiện, để đổi nhãn chỉ sửa một chỗ.
3. **Khóa số nguyên, nhãn tách riêng.** Power BI sắp xếp chữ theo bảng chữ cái ("Chủ nhật" lên
   trước "Thứ Hai"), nên mỗi chiều có khóa số và cột `sort`.
4. **Có bảng đối chiếu.** Python xuất sẵn kết quả đúng cho vài tổ hợp bộ lọc để Hào so với
   Power BI. Đây là bằng chứng hai công cụ không lệch số.

## 1. Quy ước file

- Thư mục: `dashboard/powerbi/data/`. Tạo mới mỗi lần chạy (ghi đè từng file, không xóa thư mục).
- CSV, `encoding="utf-8-sig"`, dấu phân cách `,`, dấu thập phân `.`, `index=False`.
- Boolean ghi `0/1`, không ghi `True/False`.
- Không xuất `header_image`, review, playtime: dashboard không dùng.
- Chạy: `python -m steam_analysis.powerbi_export`; đọc `data/Data.csv` qua `load_games`, đọc kết quả
  trong `outputs/steam_analysis/` và kiểm `run_info.json` có `data_sha256` khớp (như `dashboard.py`).

## 2. Bảng

### `fact_games.csv` (20.415 dòng)
| Cột | Nguồn / công thức |
|---|---|
| appid | khóa chính |
| name | tên game |
| release_date | ISO `YYYY-MM-DD` |
| release_year | |
| period_key | 1: 2016-2019, 2: 2020-2022, 3: 2023-2025 |
| weekday_key | 1 = Thứ Hai ... 7 = Chủ nhật |
| day_of_month | 1..31 |
| tier_key | 1 Low, 2 Medium, 3 High |
| is_high | 1 nếu tier_key = 3 |
| is_free | 0/1 |
| price_usd | `original_price_usd` (giá niêm yết, không phải giá đang giảm) |
| price_band_key | 0 miễn phí; 1 dưới 5; 2 từ 5 đến dưới 10; 3 từ 10 đến dưới 20; 4 từ 20 trở lên (USD) |
| n_languages | |
| all_languages_declared | 0/1 |
| has_vi | 0/1 |
| has_coop | 0/1, để trống nếu `categories` rỗng |
| has_multiplayer | 0/1, để trống nếu `categories` rỗng |

Lý do mốc giá: các mức 4,99 / 9,99 / 19,99 USD là mức giá phổ biến trên Steam, nên đặt biên ở 5 / 10 / 20
để mỗi mức giá rơi trọn vào một nhóm.

### Bảng chiều
| File | Cột | Nội dung |
|---|---|---|
| `dim_weekday.csv` | weekday_key, weekday_en, weekday_vi, weekday_short, is_weekend, sort | Thứ Hai..Chủ nhật; T2..CN |
| `dim_period.csv` | period_key, period_label, first_year, last_year | "2016-2019"... |
| `dim_tier.csv` | tier_key, tier_en, tier_vi, rule_vi | Thấp: cận trên owners <= 20.000; Cao: cận dưới >= 100.000; Trung bình: còn lại |
| `dim_genre.csv` | genre_key, genre_en, genre_vi | 11 thể loại trong `CONTENT_GENRES`, theo đúng thứ tự đó |
| `dim_price_band.csv` | price_band_key, price_band_vi, sort | Miễn phí, Dưới 5 USD, 5-10 USD, 10-20 USD, Từ 20 USD |

Nhãn thể loại tiếng Việt: Action Hành động; Adventure Phiêu lưu; Casual Giải trí nhẹ; Indie Indie;
Massively Multiplayer Nhiều người chơi trực tuyến; Racing Đua xe; RPG Nhập vai; Simulation Mô phỏng;
Sports Thể thao; Strategy Chiến thuật; Education Giáo dục.

### `bridge_game_genre.csv`
`appid, genre_key`: một dòng cho mỗi cặp game và thể loại nội dung (`content_genres`).
Game không có thể loại nội dung nào thì không có dòng.
Lý do: một game thuộc nhiều thể loại (quan hệ nhiều-nhiều), không nén vào một cột chuỗi.

### Bảng thống kê cố định (không đổi theo bộ lọc)
| File | Nguồn | Cột |
|---|---|---|
| `stat_effects.csv` | `hypotheses/logit_effects.csv` | hypothesis, spec, sample, term, label_vi, odds_ratio, ci_low, ci_high, p_value, n, n_high |
| `stat_interactions.csv` | `hypotheses/interaction_tests.csv` | giữ nguyên |
| `stat_vi_support.csv` | `hypotheses/vi_support.csv` | giữ nguyên, thêm `band_sort` |
| `stat_models.csv` | `model_bootstrap.csv` + `model_metrics.csv` | split, model, model_vi, macro_f1, ci_low, ci_high, gap, gap_ci_low, gap_ci_high, is_selected |
| `stat_confusion.csv` | `test_predictions.csv` | model, actual_tier_key, predicted_tier_key, n (chỉ tập test) |

`label_vi` cho các dòng cần hiển thị:
- H4 theo giai đoạn: "Cuối tuần so với ngày thường, 2016-2019"...
- H1 gộp: "Cuối tuần so với ngày thường, 2016-2025".
- H2: "Tiếng Việt, chưa kiểm soát số ngôn ngữ" / "Tiếng Việt, so với game cùng số ngôn ngữ" / "Tiếng Việt, kiểm soát dạng log".
- H5: "Mỗi 10 ngày muộn hơn trong tháng" / "Phát hành trong 7 ngày đầu tháng".

`model_vi`: Baseline "Luôn đoán Thấp"; logistic thứ bậc ngưỡng chỉnh "Logistic thứ bậc";
CatBoost, MLP giữ nguyên. `is_selected` = 1 cho mô hình mà `choose_model` chọn.

### `check_values.csv` (bảng đối chiếu)
Tính bằng pandas cho 5 tổ hợp: (a) không lọc; (b) period_key = 3; (c) thể loại Indie;
(d) chỉ game trả phí; (e) Indie và period_key = 3.
Mỗi tổ hợp x mỗi thứ: `scenario, weekday_key, n, n_high, high_rate, base_rate, gap`.
- `base_rate` = tỷ lệ High của tổ hợp đó trên mọi thứ (bỏ lọc thứ, giữ lọc khác).
- `gap = high_rate - base_rate`.
Lọc thể loại phải đi qua bridge: game được tính nếu có ít nhất một dòng bridge thuộc thể loại đó.

## 3. Kiểm tra trong code (raise nếu sai)

- `fact_games` có đúng `len(games)` dòng, `appid` duy nhất.
- Mọi `appid` trong bridge có trong fact; mọi khóa ngoại có trong bảng chiều tương ứng.
- Tổng `n` của `check_values` scenario (a) bằng 20.415; `n_high` bằng số game High.
- `stat_confusion`: tổng `n` mỗi mô hình bằng số game tập test.

## 4. Nghiệm thu

| Kiểm tra | Phải ra |
|---|---|
| Số game High | 1.727 (8,46%) |
| scenario (a), Thứ Ba | high_rate 0,108; scenario (a), Thứ Bảy 0,038 |
| scenario (a), base_rate | 0,085 |
| `stat_effects` H4 2020-2022 | khớp đặc tả 01 |
