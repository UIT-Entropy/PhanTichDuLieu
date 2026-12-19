# Thu thập lại dữ liệu cho đồ án phân tích Steam

`main.py` hiện chạy pipeline nghiên cứu mới trong `research_pipeline.py`.
Không cần API key. Bước đầu dùng SteamSpy và Steam Store appdetails. Bước bổ sung playtime dùng Steam User Reviews.
Requests lấy JSON, BeautifulSoup làm sạch HTML của danh sách ngôn ngữ.

## Đọc code crawler

`main.py` gọi `research_pipeline.py` để điều phối các bước thu thập và chọn mẫu.
`steam_client.py` quản lý kết nối, thời gian chờ và số lần thử lại.
`game_record.py` ghép dữ liệu Store và SteamSpy thành một bản ghi game, xử lý giá, ngày phát hành và giá trị thiếu.
`storage.py` đọc và ghi cache, cập nhật tiến độ và xuất bảng.
`reviewer_playtime.py` thu thập thời gian chơi từ người viết review.
`export_single_dataset.py` xuất các cột dùng cho bản nộp.

## Chạy đầy đủ và chạy tiếp

Từ thư mục gốc repo:

```powershell
python -m pip install -r requirements-crawl.txt
python -m crawler.main --run-dir data/raw/runs/steam_2016_2025
```

Chạy lại **đúng lệnh trên** để tiếp tục từ JSON cache sau khi dừng.
Không chạy đồng thời hai tiến trình trên cùng thư mục run.
Muốn lấy snapshot mới, dùng tên thư mục run mới; cache của một run không tự hết hạn.
Ngày snapshot được cố định khi tạo run; thời điểm quan sát thực tế được lưu riêng cho từng nguồn.
Một lượt crawl có thể kéo dài nhiều giờ hoặc nhiều ngày, không phải snapshot đồng thời tuyệt đối.

Có thể chạy riêng từng giai đoạn:

```powershell
python -m crawler.main --stage discover
python -m crawler.main --stage metadata
python -m crawler.main --stage sample
```

`discover` duyệt tất cả trang SteamSpy đến trang rỗng, không dừng sau vài trang đầu.
Trang lặp/không tiến triển gây lỗi thay vì được coi là đã lấy đủ.
SteamSpy `all` tối thiểu 60,5 giây/request; request chi tiết tối thiểu 1,1 giây;
Store tối thiểu 1,6 giây. Có retry với backoff và Retry-After, cache thành công,
log lỗi và lưu mốc rate limit qua lần chạy tiếp. Không cache vĩnh viễn request thất bại.
HTTP 200 có nội dung không phải JSON (ví dụ lỗi database `Too many connections`)
được coi là lỗi nguồn, không phải trang rỗng kết thúc catalog. Catalog thử tối đa
10 lần với cooldown tăng đến 5 phút; xem `status.json` khi trạng thái là `retrying`.
Hết số lần thử thì dừng rõ lỗi để có thể tiếp tục từ cache sau đó.
Store reset/timeout làm phiên HTTP được tạo lại; lỗi một game sau tối đa 3 lần
được ghi vào audit và crawler chuyển sang ứng viên tiếp theo. HTTP 429/503 chờ lâu
hơn. `status.json` giữ tổng attempted/eligible cùng activity retrying_request
để phân biệt retry một request với toàn bộ lượt thu thập bị dừng.
Metadata lưu `frame.partial.json`, `eligibility_audit.partial.json` và danh sách
`pending_metadata_appids.json` mỗi 25 ứng viên; chạy lại metadata sẽ thử các game
chưa có cache thành công, bao gồm những request lỗi trước đó.
Ghi JSON/CSV/Parquet dùng file tạm riêng và retry khi Windows tạm khóa file đích.
Lỗi ghi status không làm dừng crawler; nếu file bị khóa lâu, trạng thái mới nhất
được ghi thêm vào `status.latest.json`.

`metadata` gọi Store cho toàn bộ ứng viên, giữ type=game, coming_soon=false,
ngày phát hành parse được và năm 2016–2025. Không giới hạn ngôn ngữ phát hành.
Thứ tự lấy metadata được xáo trộn có seed để thử nghiệm không chỉ chạm top owners.
Các trường thiếu, giá không lấy được, review zero đều được giữ nguyên; không dùng
ngưỡng review để loại game. Audit ghi rõ app bị loại hoặc lấy metadata thất bại.

`sample` phân tầng theo năm và mức owners; chọn ngẫu nhiên không hoàn lại với seed.
Hạn ngạch mỗi năm: high=150, medium=200, low=250. Mục tiêu 6.000 game.
Không nhân bản game và không tự chuyển hạn ngạch giữa tầng khi thiếu.
SteamSpy owners là khoảng ước lượng. Midpoint chỉ là proxy để sắp nhóm.
Ngưỡng ưu tiên phân vị 1/3 và 2/3 theo từng năm. Do owners là khoảng thô, pipeline
chọn cặp ranh giới gần phân vị nhất có thể thỏa hạn ngạch và giữ nguyên nhóm bằng điểm.
Nếu không có cặp khả thi, dùng phân vị và báo shortfall; output gắn tên pilot.
Game thiếu owners giữ trong sampling frame với nhóm unknown, không giả là low.
Ngưỡng thực tế được xuất trong reports/popularity_thresholds.json.

Sau khi cố định danh sách mẫu, lấy SteamSpy appdetails để bổ sung tags và thống kê.
Tier/trọng số vẫn tham chiếu owners tại thời điểm chọn mẫu; owners ở lần lấy chi tiết
có thể khác nên lưu cả selection_owners_range_raw và các timestamp.
Lỗi chi tiết dùng catalog fallback có cờ và log, không thay bằng game thuận tiện khác.

## Chạy tự động qua đêm (8 giờ)

```powershell
python -u -m crawler.main --stage overnight --hours 8 --run-dir data/raw/runs/steam_2016_2025
```

Chế độ này dùng catalog đã lưu, không quay lại trang SteamSpy đang lỗi.
Thu thập metadata gần hết 8 giờ, dành tối đa 15 phút cuối cho chi tiết tùy chọn.
Không dừng khi đủ 6.000 và không lấy mẫu con theo quota: giữ toàn bộ game hợp lệ
theo type/ngày phát hành. Game thiếu core, thiếu owners hoặc 0 review vẫn được giữ,
kèm cờ chất lượng. Bảng quota chỉ dùng tham khảo độ bao phủ.
Sau đó tự xuất CSV/Parquet nền trước, rồi dùng thời gian còn lại đến mốc 8 giờ
để bổ sung SteamSpy chi tiết. Nếu nguồn chi tiết lỗi liên tiếp 3 game thì giữ catalog
fallback và ghi deferred, không để nguồn lỗi chặn xuất dataset. Request đang chạy và
thời gian xuất file có thể khiến hoàn tất muộn hơn mốc dự kiến một chút.

Trên Windows, tiến trình yêu cầu hệ thống không tự Sleep trong lúc chạy; màn hình
vẫn có thể tắt. Khi kết thúc, yêu cầu này được giải phóng. Cần cắm sạc và không chủ
động Sleep/shutdown/gập nắp nếu máy cấu hình gập nắp là Sleep.

Sáng xem `overnight_result.json` (đủ 6.000/5.000 không), `reports/sampling_quotas.csv`
(thiếu tầng nào), `reports/quality_summary.json` và `processed/SteamGames_observed_all.*`.
Catalog 82.521 ứng viên vẫn chưa được xác nhận bao phủ đầy đủ. Trọng số bằng 1 chỉ
phản ánh việc giữ toàn bộ frame đã quan sát, không đại diện toàn Steam.
Không có đảm bảo đủ 6.000 game trong 8 giờ nếu nguồn chậm
hoặc một tầng thiếu ứng viên. Kế hoạch và mốc thời gian lưu trong `overnight_plan.json`.

## Pilot nhỏ

```powershell
python -m crawler.main --run-dir data/raw/runs/pilot --max-pages 1 --limit 12 --allow-incomplete
```

Pilot chỉ kiểm tra khả năng thu thập/xuất file. Trang đầu vẫn thiên về game phổ biến;
không dùng kết quả pilot để suy rộng hoặc kết luận insight.
Không dùng --max-pages/--limit cho lượt đầy đủ. Pipeline mặc định từ chối sample từ
frame chưa duyệt hết, trừ khi chủ động bật --allow-incomplete.

## Output

Trong mỗi thư mục run:

- `run_config.json`: snapshot, seed, năm, quota và ngưỡng giá.
- `cache/catalog/`, `cache/store/`, `cache/spy/`: JSON gốc kèm params và fetched_at.
- `catalog.json`, `catalog_manifest.json`: danh sách rộng và trạng thái phân trang.
- `frame.json`, `frame_manifest.json`: metadata đủ phạm vi và độ bao phủ request.
- `selected_appids.json`: danh sách mẫu cố định trước enrichment.
- `processed/sampling_frame.csv` và `.parquet`: tập đủ điều kiện trước lấy mẫu.
- `processed/SteamGames_research.csv` và `.parquet`: mẫu khi frame/quota đầy đủ.
- `processed/SteamGames_pilot.*`: frame hoặc quota chưa đầy đủ.
- `reports/eligibility_audit.*`: lý do loại/không truy cập được từng app.
- `reports/sampling_quotas.*`: số có sẵn, mục tiêu, số chọn và shortfall từng tầng.
- `reports/genre_competition_frame.*`: số game mỗi genre/năm từ frame rộng.
- `reports/missing_values.*`, `quality_summary.json`: missing, core-complete, thời gian,
  tỷ lệ miễn phí/trả phí, lỗi enrichment và kiểm tra tối thiểu 5.000 game đủ core.
- `status.json`, `errors.jsonl`: tiến độ và lỗi.

CSV biểu diễn list bằng JSON array, ví dụ `["Action", "Indie"]`; dùng json.loads
khi đọc CSV. Parquet giữ list native. Khóa chính là appid, tên cột snake_case.
37 cột yêu cầu được khai báo trong CORE_COLUMNS; các cột bổ sung phục vụ audit,
multiplayer/co-op và sampling. Giá paid thiếu là null, free lấy từ is_free.
Giá chỉ nhận currency USD. positive_rate/Wilson là null khi không có review.
Giá gốc là giá niêm yết tại lúc lấy dữ liệu, không phải giá ra mắt.
Price tier mô tả ban đầu: Free, Budget <=10 USD, Mid <=30 USD, Premium >30 USD;
Unknown nếu thiếu giá. Kiểm tra phân phối trước khi chốt ngưỡng trong báo cáo.
Early Access chỉ phản ánh metadata/tag tại lúc thu thập.

## Dùng cho ba insight

1. **Success Factors:** giá, is_free, genres, categories, has_coop/has_multiplayer,
   release_year, game_age_days, owners/reviews/CCU/playtime. Phân tích liên hệ;
   cần kiểm soát tuổi game, thể loại và miễn phí/trả phí khi so sánh.
2. **Market Opportunity:** dùng frame genre counts để mô tả cạnh tranh trong tập
   quan sát. Mẫu cân bằng 600 game/năm không phản ánh trực tiếp thị phần. Trọng số
   N_h/n_h chỉ áp dụng cho frame quan sát có owners; không sửa được coverage bias
   của SteamSpy, game gỡ bán, metadata lỗi hoặc thiếu owners. Genre là multi-label,
   không cộng tổng số của từng genre thành số game duy nhất.
3. **Hidden Gems:** Wilson, total_reviews, positive_rate và owners; tính percentile
   trong cohort năm/genre, dùng frame hoặc trọng số khi phù hợp. Không coi owners
   là doanh số và không coi midpoint là số người chơi chính xác.

`metadata_complete` nghĩa là đã thử toàn bộ ứng viên; `metadata_all_resolved`
cho biết còn request thất bại không. Xem audit và chất lượng trước khi chốt dataset.
Đủ quota 6.000 không đồng nghĩa đủ 6.000 game không thiếu core: xem
research_core_complete và minimum_5000_met. Không lấp missing bằng số 0 để đạt chỉ tiêu.
Chưa có ràng buộc quota miễn phí/trả phí hoặc genre, vì vậy cần xem phân phối thực tế;
pipeline báo cáo độ đa dạng thay vì tuyên bố trước khi có dữ liệu.

## Chạy tiếp toàn bộ ứng viên còn lại

```powershell
python -u -m crawler.main --stage continue --run-dir data/raw/runs/steam_2016_2025
```

Đọc lại audit/checkpoint, bỏ qua game đã xử lý thành công, thử lại request lỗi và
tiếp tục ứng viên chưa lấy metadata. Giữ toàn bộ game hợp lệ, không giới hạn 6.000,
không tự dừng theo mốc 8 giờ. Tự xuất lại CSV/Parquet rồi bổ sung SteamSpy chi tiết.
Xem `continue.log`, `status.json` và các checkpoint. Thông tin chi tiết đã có cache
được giữ cả khi xuất baseline, không bị thay ngược bằng catalog thiếu tags.

## Chất lượng CCU và playtime

Kiểm tra nguồn ngày 07/11/2026: tất cả 82.521 bản ghi catalog trả average_forever,
median_forever, average_2weeks bằng 0. Request chi tiết Dota 2/Elden Ring cũng trả
playtime 0 dù CCU dương. Vì vậy chưa có cơ sở dùng những số 0 này làm phép đo playtime.
Pipeline giữ `*_raw=0`, gắn `*_status=source_zero_unverified` và để cột playtime dùng
phân tích là null. Số dương được giữ nguyên; không tự tạo ước lượng thay thế.
CCU có số dương trong nguồn; CCU 0 được giữ và gắn source_zero_reported, không kết
luận API lỗi hoặc game không có người chơi chỉ dựa vào một giá trị 0.
Xem `reports/engagement_metrics_quality.json` để biết số giá trị dùng được.
Đừng dùng playtime trong kiểm định/regression cho đến khi có dữ liệu đáng tin hơn.

## Playtime từ người viết review

```powershell
python -u -m crawler.collection.reviewer_playtime --run-dir data/raw/runs/steam_2016_2025 --follow
```

Worker riêng dùng API `IUserReviewsService/GetAppReviews/v1/`, không cần API key,
Mặc định 2 giây giữa các request review, retry/backoff khi lỗi hoặc HTTP 429. Chạy cùng metadata
với cache/rate/status riêng trong `reviewer_playtime/`. --follow nhận thêm các game
đủ điều kiện từ checkpoint đang tăng. Có thể dừng/chạy lại, tái sử dụng summary và
JSON trang review đã lưu. Request thất bại được thử lại ở lần chạy sau.

Mỗi game lấy tối đa 200 review mới nhất, mọi ngôn ngữ, mọi loại mua, cả positive
và negative, không lọc theo playtime. Tham số mua all là enum 1. Dùng cursor,
chống trang lặp và khử trùng người viết khi tính thống kê. Không phải mẫu ngẫu nhiên
của toàn bộ lịch sử review hay toàn bộ người chơi: cohort review gần đây có selection bias.

Các cột thêm:

- `reviewer_playtime_mean_min`, `reviewer_playtime_median_min`,
  `reviewer_playtime_sample_size`: playtime tổng của nhóm người viết review.
- `reviewer_playtime_at_review_*`: playtime lúc viết review (mean/median/sample size).
- `reviewer_playtime_2weeks_*`: playtime 2 tuần được nguồn trả về.
- Số review đã lấy, cap, phương pháp, khoảng ngày viết review, timestamp thu thập,
  trạng thái, lịch sử đã duyệt hết chưa và cờ small_sample khi n <20.

Đơn vị là phút. Chỉ số này không thay thế playtime SteamSpy hoặc đại diện toàn bộ
người chơi. Reviewer playtime=0 được giữ; field thiếu là null, không fill 0. Game
không có review có n=0, mean/median=null. Cờ n<20 chỉ để mô tả, không đảm bảo lực kiểm định.

Output riêng `reviewer_playtime/reviewer_playtime_summary.csv/.parquet` và
`summaries.json`. Bảng ghép theo appid giữ tất cả game ở
`processed/SteamGames_with_reviewer_playtime.csv/.parquet`; game chưa lấy review
có status=not_collected. Worker lưu summary mỗi 25 game, xuất bảng ghép sau game
đầu tiên, mỗi 500 game và khi kết thúc. Pipeline xuất dataset cũng ghép các summary
đã có khi dùng code mới. Xem tiến độ tại `reviewer_playtime/status.json`.

Nguồn: https://partner.steamgames.com/doc/webapi/IUserReviewsService

## Chốt dataset từ cache, không gọi API

```powershell
python -m crawler.processing.finalize_dataset
```

Dừng các worker trước khi chốt để giữ snapshot nhất quán. Script không gọi mạng:
đọc checkpoint mới nhất, khôi phục phản hồi Store còn ngoài checkpoint, ghép chi
tiết SteamSpy đã cache, khôi phục cohort review từ những trang đã có và xuất vào
`data/interim/final/steam_2016_2025/`.

- `SteamGames_final_all.csv/.parquet`: toàn bộ game đúng type/ngày/năm trong frame quan sát.
- `SteamGames_final_core.csv/.parquet`: game đủ tên, ngày, genre, is_free, giá USD,
  owners range và positive/negative reviews. Không bắt buộc review >0, tags,
  metacritic hay playtime; thiếu optional không làm game bị loại khỏi core.
- `core_exclusion_reasons` ghi lý do game chưa đủ core; các game đó vẫn có trong all.
- `reviewer_playtime_analysis_ready` là cờ n>=20 reviewer samples, không phải đảm
  bảo lực kiểm định. Những cohort chưa đủ cap/hết lịch sử được gắn
  `reviewer_collection_complete=false`.
- `reports/quality_summary.json`, coverage theo năm/popularity, missing values và
  genre benchmarks để kiểm tra độ bao phủ. Đếm genre là multi-label.
- `manifest.json` ghi hash đầu vào và xác nhận network_requests=0;
  `data_dictionary.json` ghi schema/đơn vị; `README.md` ghi cách dùng và giới hạn.

Dataset final này là tập quan sát có hạn chế độ bao phủ, không phải mẫu đại diện
toàn Steam. Tất cả cache trong `data/raw/runs/` được giữ để tiếp tục bổ sung sau.

## Backfill chỉ trên tập final đã chốt

```powershell
python -u -m crawler.collection.backfill_dataset
python -u -m crawler.collection.reviewer_playtime --dataset data/interim/final/steam_2016_2025/SteamGames_final_all.parquet
```

Chạy hai lệnh bằng hai terminal. Không mở rộng tập ứng viên. Lệnh đầu cố định danh
sách appid từ final, ưu tiên những game thiếu core ở Store, sau đó bổ sung SteamSpy
chi tiết cho game mới có catalog. `backfill/plan.json` lưu phạm vi, cache riêng giữ
phản hồi mới, store_patches.json ghi field được bổ sung và thời gian. Chỉ fill field
Store còn thiếu, không tạo giá=0 cho game trả phí không có giá. Không ép CCU/playtime
0 thành số dương. Lỗi từng app được ghi lại để thử lại ở lượt sau.

Lượt backfill tự dựng lại final sau mỗi 500 request thành công và khi hết từng phase;
không có HTTP trong bước dựng final. Source backfill không ghi đè trạng thái của
review worker. Theo dõi `data/raw/runs/steam_2016_2025/backfill/status.json` và worker.log.

Review worker chỉ xử lý các game thuộc file --dataset, tái sử dụng summary/cache,
tiếp tục cohort còn chưa đủ cap nếu lịch sử chưa hết. Bảng ghép review cập nhật dần
tại `data/interim/final/steam_2016_2025/SteamGames_final_with_reviewer_playtime.*`; bản all/core
được source backfill cập nhật theo chu kỳ kể trên. Khi cả hai kết thúc có thể chạy
finalize_dataset.py thêm lần nữa để chốt snapshot đồng bộ cuối cùng.

## Chuẩn hóa final và kiểm tra trước khi xuất (schema v2)

Final dùng `dataset_quality.py` để tính lại và kiểm tra:

- `game_age_days`: UTC date của crawled_at trừ release_date. Cột
  `game_age_days_at_snapshot` giữ tuổi theo snapshot_date cũ; không trộn hai mốc.
- Popularity cố định theo owners interval: low khi owners_max<=20.000, high khi
  owners_min>=100.000, medium là các khoảng hợp lệ còn lại. Đã xem xét phân phối
  owners trước khi chốt ngưỡng; không chia ties hoặc ép đủ quota. Khoảng cắt qua
  ngưỡng được gắn cờ boundary_uncertain. Nhóm không phải bằng nhau hoặc đại diện Steam.
- Percentile theo genre và genre/năm là median các thứ hạng của game trên những
  genre game thuộc về; xuất genre_year_benchmarks và cờ cohort nhỏ (<30).
- Trước khi ghi file, kiểm tra schema, AppID, type/năm, tuổi, owners range, USD,
  tổng review, positive rate, Wilson, missing categories và SteamSpy zero playtime.
  Core tối thiểu 5.000 game. Check thất bại thì không ghi đè dataset.

`reports/requirements_acceptance.json/.md` là kết quả kiểm tra hiện hành;
requirements_audit.md là audit lịch sử trước sửa. Bản core vẫn có thể thiếu trường
khuyến khích theo yêu cầu; passing data checks không có nghĩa là mẫu đại diện hoặc
đã đủ kiểm định cho mọi phân nhóm.

Worker review xen kẽ cohort năm/popularity theo tỷ lệ game đã được xử lý, không
ưu tiên review tích cực hoặc game nổi tiếng. Khi publish định kỳ trên dataset v2,
worker tự cập nhật cả final_all/core, bảng ghép, missingness và coverage, đồng thời
chạy lại validation. CSV list luôn là JSON array kể cả khi xuất lại từ Parquet.

## Output để tìm ba insight

```powershell
python -m crawler.processing.prepare_insight_data
```

Tạo snapshot `data/interim/analysis_ready/steam_2016_2025/` từ bản final, không gọi API.
`games_analysis` phục vụ Success Factors; `genre_opportunity_input` và bảng genre/năm
phục vụ Opportunity Matrix trong tập quan sát; `hidden_gems_input` giữ Wilson,
owners/reviews và benchmark content genre/năm. Có cờ readiness, không tự kết luận
effect size, p-value hoặc gán nhãn Hidden Gem.

Giữ genres gốc, công khai bảng genre_taxonomy để tách trạng thái Early Access,
business model Free To Play và nhãn nội dung/phần mềm khỏi genre nội dung.
Reviewer playtime có bảng optional, không chặn ba phân tích chính. Có README,
insight_readiness.json và manifest hash nguồn. Chạy lại lệnh trên để làm mới snapshot
sau các đợt crawl; bản analysis_ready không tự thay đổi giữa lúc phân tích.

## Tốc độ review tự điều chỉnh

Review worker mặc định --request-interval 2.0 (giây giữa thời điểm bắt đầu request).
Đây là mức crawler lựa chọn, không phải cam kết hạn mức API từ Valve. Không chạy
nhiều worker review cùng lúc. HTTP 429 tăng khoảng chờ, tôn trọng Retry-After cả
dạng số giây lẫn HTTP-date; sau 30 request thành công giảm dần về mức cơ sở.
`reviewer_playtime/review_rate.json` lưu mức thực tế, số request mạng và số 429 qua
các lần chạy tiếp. Cache không bị đếm là request mạng. Giữ 200 review/game và
nguyên bộ lọc/methodology; thay tốc độ không đổi nội dung mẫu.

## Xem tiến độ trực tiếp

```powershell
python -m crawler.runtime.progress --watch
```

Mặc định cập nhật mỗi 5 giây; bỏ --watch để xem một lần, thêm --json để lấy JSON.
Monitor chỉ đọc, không gọi API và không điều khiển crawler. Kiểm tra PID thật để
tránh tin status running cũ; hiển thị checkpoint/live count, độ phủ playtime, tốc độ,
ETA, rate limit và thời gian CSV được cập nhật. Ctrl+C chỉ đóng monitor. ETA là
ước lượng từ các game lưu gần đây và sẽ thay đổi khi API/máy tạm dừng.

## Một CSV để nộp, chưa làm feature engineering

```powershell
python -m crawler.processing.export_single_dataset --mode submission
```

Ghi đúng `data/processed/Data.csv`, 1 game/dòng. Giữ thuộc tính nguồn,
giá, owners range (và hai đầu khoảng đã parse), positive/negative reviews, CCU,
thống kê playtime của mẫu người viết review với tên cột như trong `data/processed/Data.csv`. Bản nộp bỏ timestamp từng nguồn. Bỏ log,
score Wilson, tier, percentile, benchmark, cờ mô hình và nhãn success/fail.
Những biến đó có thể được tính ở bước tiền xử lý/EDA của bài làm.
Các cột playtime SteamSpy không đáng tin (nguồn trả toàn 0) không dùng trong bản nộp.
Reviewer mean/median là thống kê mẫu người viết review, không phải toàn người chơi.

Mode được lưu trong single_csv_export.json để các lần publish tiếp giữ đúng schema
bản nộp. Dùng --mode analysis nếu cần xuất lại bảng feature đầy đủ. Các cache và
bảng phân tích nội bộ không bị xóa. Game 0/ít review vẫn được giữ; dataset không
gán trước nhãn thành công/thất bại hoặc doanh thu/lỗ.
