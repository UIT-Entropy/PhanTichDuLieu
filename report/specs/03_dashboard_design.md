# Đặc tả 03 - Thiết kế dashboard (bản của Claude, 19/12/2026)

Bản thiết kế gốc của trang nằm ở `steam_analysis/dashboard_pages.py` và `notebooks/05_dashboard.ipynb`.
Power BI dựng lại đúng hai trang đó, cùng màu, cùng thứ tự ô. Tài liệu này chỉ ghi phần riêng của
Power BI: quan hệ bảng, measure DAX, visual cho từng ô, và theme.

## 1. Quan hệ bảng (Model view)

| Từ | Đến | Kiểu | Lọc chéo | Lý do |
|---|---|---|---|---|
| dim_weekday[weekday_key] | fact_games[weekday_key] | 1-nhiều | Một chiều | |
| dim_period[period_key] | fact_games[period_key] | 1-nhiều | Một chiều | |
| dim_tier[tier_key] | fact_games[tier_key] | 1-nhiều | Một chiều | |
| dim_price_band[price_band_key] | fact_games[price_band_key] | 1-nhiều | Một chiều | |
| dim_genre[genre_key] | bridge_game_genre[genre_key] | 1-nhiều | Một chiều | |
| fact_games[appid] | bridge_game_genre[appid] | 1-nhiều | **Cả hai chiều** | Slicer thể loại phải lọc ngược từ bridge lên fact. Chỉ có đúng một đường đi nên không bị mơ hồ |

Sắp xếp: `weekday_vi` sắp theo `sort`, `price_band_vi` sắp theo `sort` (Column tools, Sort by column).
Bảng `stat_*` và `check_values` không nối với bảng nào: đây là số cố định, không được đổi theo slicer.

## 2. Measure (bảng `_Measures`)

```DAX
So game = COUNTROWS ( fact_games )
So game Cao = CALCULATE ( [So game], fact_games[is_high] = 1 )
Ty le Cao = DIVIDE ( [So game Cao], [So game] )
Muc nen = CALCULATE ( [Ty le Cao], REMOVEFILTERS ( dim_weekday ) )
Chenh diem pt = ( [Ty le Cao] - [Muc nen] ) * 100
Ty le ngay thuong = CALCULATE ( [Ty le Cao], dim_weekday[is_weekend] = 0 )
Ty le cuoi tuan = CALCULATE ( [Ty le Cao], dim_weekday[is_weekend] = 1 )
Thu cao nhat =
    MAXX ( TOPN ( 1, VALUES ( dim_weekday[weekday_vi] ), [Ty le Cao], DESC ), dim_weekday[weekday_vi] )
Muc nen the loai = CALCULATE ( [Ty le Cao], REMOVEFILTERS ( dim_genre ) )
Chenh the loai = ( [Ty le Cao] - [Muc nen the loai] ) * 100
```

Ý nghĩa của `Muc nen`: giữ mọi bộ lọc khác (năm, thể loại, giá, và giai đoạn trong small multiples),
chỉ bỏ bộ lọc thứ. Nhờ vậy nguyên lý "so trong cùng giai đoạn" đúng mà không cần code riêng.
Định dạng: `Ty le *` là phần trăm 1 chữ số; `Chenh *` là số thập phân 1 chữ số.

## 3. Trang 1 - "Thị trường và ngày phát hành" (16:9)

| Vị trí | Ô | Visual | Trường |
|---|---|---|---|
| Hàng 1 | Slicer | Slicer "Between" | fact_games[release_year] |
| Hàng 1 | Slicer | Slicer dropdown | dim_genre[genre_vi] |
| Hàng 1 | Slicer | Slicer dropdown, chọn nhiều | dim_price_band[price_band_vi] |
| Hàng 2 | KPI x 4 | Card | So game; Ty le Cao; Ty le ngay thuong và Ty le cuoi tuan; Thu cao nhat |
| Hàng 3 trái | A. Xu hướng năm | Line chart | X: release_year; Y: Ty le Cao; nhãn dữ liệu chỉ ở hai đầu |
| Hàng 3 phải | C. Thể loại | Scatter chart | Values: dim_genre[genre_vi]; X: So game (thang log); Y: Ty le Cao; màu: Chenh the loai |
| Hàng 4 | B. Thứ phát hành | Clustered bar chart, bật Small multiples | Y: weekday_vi; X: Chenh diem pt; Small multiples: dim_period[period_label], 3 cột |

Màu của ô B và ô C: Format, Bars hoặc Markers, Colors, fx, Gradient, bật "Add a middle color":
min `#3B4CC0`, giữa 0 là `#DDDDDD`, max `#B40426`. Đặt min/max đối xứng (-6 và 6 ở ô B, -5 và 5 ở ô C)
để độ đậm của hai phía so được với nhau.

## 4. Trang 2 - "Kiểm chứng và mô hình" (số cố định)

Ghi dòng phụ đề: "Số cố định do Python tính, không đổi theo bộ lọc."

| Ô | Visual | Nguồn |
|---|---|---|
| D. Cuối tuần so với ngày thường | Python visual (script bên dưới), filter visual: hypothesis là H1 hoặc H4 | stat_effects |
| E. Có tiếng Việt so với không | Python visual, cùng script, filter: hypothesis là H2 | stat_effects |
| F. Tiếng Việt đi kèm gói dịch lớn | Clustered column | stat_vi_support: tỷ lệ has_vi = 1 theo languages_band |
| G. Mô hình | Table với cột macro_f1, ci_low, ci_high; lọc split là test | stat_models |

Script cho Python visual (Values: label_vi, odds_ratio, ci_low, ci_high, p_value):

```python
import matplotlib.pyplot as plt

table = dataset.drop_duplicates().iloc[::-1].reset_index(drop=True)
colors = ["#3B4CC0" if hi < 1 else "#B40426" if lo > 1 else "#9A9A9A"
          for lo, hi in zip(table.ci_low, table.ci_high)]
fig, ax = plt.subplots(figsize=(6, 2.6))
for i, row in table.iterrows():
    ax.errorbar(row.odds_ratio, i, xerr=[[row.odds_ratio - row.ci_low], [row.ci_high - row.odds_ratio]],
                fmt="o", color=colors[i], elinewidth=2)
ax.axvline(1, color="#666666", linewidth=0.9)
ax.set_xscale("log")
ax.set_yticks(range(len(table)))
ax.set_yticklabels(table.label_vi)
ax.set_xlabel("Odds ratio, KTC 95% (1 = không khác)")
plt.tight_layout()
plt.show()
```

## 5. Trang ẩn - "Đối chiếu"

Đặt 5 bảng nhỏ, mỗi bảng một kịch bản của `check_values` (không lọc; 2023-2025; Indie; trả phí;
Indie và 2023-2025). Cột của mỗi bảng: weekday_vi, So game, Ty le Cao, Muc nen. Bên cạnh là bảng
`check_values` của kịch bản đó. Hai bên phải khớp đến 3 chữ số thập phân.

## 6. Theme

File `steam_theme.json` (View, Themes, Browse for themes). Theme quy định màu nền, chữ, lưới, và
màu min/giữa/max cho gradient, để không visual nào tự chọn màu mặc định của Power BI.
