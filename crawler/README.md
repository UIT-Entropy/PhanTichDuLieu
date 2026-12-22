# Thu thập lại dữ liệu cho đồ án phân tích Steam

Bản nộp gồm **20.415 game**. Nhóm giữ tất cả game quan sát đạt điều kiện sau khi kiểm tra dữ liệu. Hạn ngạch 6.000 game là ý tưởng ban đầu đã bỏ. Mẫu quan sát không đại diện cho toàn bộ Steam.

Muốn chạy lại phân tích, dùng [run.cmd](../run.cmd). Chỉ chạy crawler khi cần thu thập đợt mới. Repo lưu [danh mục và nhật ký lọc](../data/raw/README.md), không lưu toàn bộ phản hồi chi tiết Store, SteamSpy và User Reviews. Lần thu thập mới có thể cho kết quả khác.

Không cần API key. Bước đầu dùng SteamSpy và Steam Store appdetails. Bước bổ sung playtime dùng Steam User Reviews.
Requests lấy JSON, BeautifulSoup làm sạch HTML của danh sách ngôn ngữ.

## Đọc code crawler

`main.py` gọi `research_pipeline.py` để điều phối các bước thu thập và lưu game quan sát.
`steam_client.py` quản lý kết nối, thời gian chờ và số lần thử lại.
`game_record.py` ghép dữ liệu Store và SteamSpy thành một bản ghi game, xử lý giá, ngày phát hành và giá trị thiếu.
`storage.py` đọc và ghi cache, cập nhật tiến độ và xuất bảng.
`reviewer_playtime.py` thu thập thời gian chơi từ người viết review.
`export_single_dataset.py` xuất các cột dùng cho bản nộp.

`observed_games.py` bổ sung SteamSpy cho từng game. `dataset_quality.py` kiểm tra điều kiện giữ game. `finalize_dataset.py` đọc cache để chốt bảng trước khi xuất. `snapshot.py` dùng chung bước kiểm tra và xuất bảng cho lần chốt đầu và những lần bổ sung review. `reviewed_products.json` lưu quyết định kiểm tra thủ công theo AppID cho 60 sản phẩm bị loại và 2 game được giữ lại.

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

`--stage sample` giữ tên lệnh cũ để có thể dùng các script đang có. Bước này đọc toàn bộ game trong `frame.json`, bổ sung chi tiết SteamSpy nếu có và ghi bảng quan sát. Khi thiếu thông tin chi tiết, crawler giữ thông tin danh mục kèm trạng thái. Bước chốt dữ liệu sẽ kiểm tra lại từng AppID.

## Chạy tự động qua đêm (8 giờ)

```powershell
python -u -m crawler.main --stage overnight --hours 8 --run-dir data/raw/runs/steam_2016_2025
```

Chế độ này dùng catalog đã lưu, không quay lại trang SteamSpy đang lỗi.
Thu thập metadata gần hết 8 giờ, dành tối đa 15 phút cuối cho chi tiết tùy chọn.
Crawler giữ toàn bộ game đúng loại và năm phát hành, kể cả game chưa có đủ trường hoặc chưa có review.
Sau đó tự xuất CSV/Parquet nền trước, rồi dùng thời gian còn lại đến mốc 8 giờ
để bổ sung SteamSpy chi tiết. Nếu nguồn chi tiết lỗi liên tiếp 3 game thì giữ catalog
fallback và ghi deferred, không để nguồn lỗi chặn xuất dataset. Request đang chạy và
thời gian xuất file có thể khiến hoàn tất muộn hơn mốc dự kiến một chút.

Trên Windows, tiến trình yêu cầu hệ thống không tự Sleep trong lúc chạy; màn hình
vẫn có thể tắt. Khi kết thúc, yêu cầu này được giải phóng. Cần cắm sạc và không chủ
động Sleep/shutdown/gập nắp nếu máy cấu hình gập nắp là Sleep.

Xem `overnight_result.json`, `reports/quality_summary.json` và `processed/SteamGames_observed_all.*` để biết số game đã thu thập. Thời gian dự kiến nằm trong `overnight_plan.json`.

## Pilot nhỏ

```powershell
python -m crawler.main --run-dir data/raw/runs/pilot --max-pages 1 --limit 12 --allow-incomplete
```

Pilot chỉ kiểm tra khả năng thu thập/xuất file. Trang đầu vẫn thiên về game phổ biến;
không dùng kết quả pilot để suy rộng hoặc kết luận insight.
Chỉ xuất bản đầy đủ khi đã lấy hết danh mục và xử lý xong metadata. Trong `frame_manifest.json`, `metadata_attempted_all` cho biết crawler đã duyệt hết AppID trong lượt không giới hạn. Nếu còn `fetch_failed`, `metadata_complete` vẫn là `false`. Chạy `--stage continue` để thử lại các AppID lỗi. Khi cần xuất tạm, dùng `--stage sample --allow-incomplete`.

## Output

Trong mỗi thư mục run:

- `run_config.json`: snapshot, seed, năm và ngưỡng giá.
- `cache/catalog/`, `cache/store/`, `cache/spy/`: JSON gốc kèm params và fetched_at.
- `catalog.json`, `catalog_manifest.json`: danh sách rộng và trạng thái phân trang.
- `frame.json`, `frame_manifest.json`: metadata đủ phạm vi và độ bao phủ request.
- `processed/SteamGames_observed_all.csv` và `.parquet` chứa game đã quan sát, có cờ đánh dấu trường bắt buộc.
- `reports/eligibility_audit.*`: lý do loại/không truy cập được từng app.
- `reports/missing_values.*`, `quality_summary.json`: missing, core-complete, thời gian,
  tỷ lệ miễn phí/trả phí, lỗi enrichment và kiểm tra tối thiểu 5.000 game đủ core.
- `status.json`, `errors.jsonl`: tiến độ và lỗi.

CSV biểu diễn list bằng JSON array, ví dụ `["Action", "Indie"]`; dùng json.loads
khi đọc CSV. Parquet giữ list native. Khóa chính là appid, tên cột snake_case.
Các cột trong `CORE_COLUMNS` dùng ở bước trung gian. Giá trả phí chưa biết để trống, game miễn phí có giá 0.
Giá chỉ nhận currency USD. positive_rate/Wilson là null khi không có review.
Giá gốc là giá niêm yết tại lúc lấy dữ liệu, không phải giá ra mắt.
Price tier mô tả ban đầu: Free, Budget <=10 USD, Mid <=30 USD, Premium >30 USD;
Unknown nếu thiếu giá. Kiểm tra phân phối trước khi chốt ngưỡng trong báo cáo.
Early Access chỉ phản ánh metadata/tag tại lúc thu thập.

## Dữ liệu dùng cho quyết định phát hành

Ngày ra mắt lấy từ release_date, còn nhãn tiếng Việt và số ngôn ngữ lấy từ languages. Dùng owners_min để xác định mốc 100.000 owners. Giữ game không có review trong mẫu. Phần so sánh nhóm và hồi quy nằm ở [context.py](../steam_analysis/insights/context.py).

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
- `SteamGames_final_core.csv/.parquet`: game đủ tên, ngày, genre, is_free, giá gốc và giá sau giảm bằng USD,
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
phản hồi mới, `store_patches.json` ghi trường được bổ sung và thời gian.
Nếu thiếu giá gốc, giá hiện tại, đơn vị tiền hoặc cờ miễn phí, crawler cập nhật cả nhóm giá từ một phản hồi Store hợp lệ bằng USD để tránh ghép giá ở hai thời điểm. Các trường mô tả chỉ được điền khi thiếu.
Crawler giữ nguyên CCU và playtime bằng 0. Lỗi từng game được ghi lại để thử ở lượt sau.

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

## Phân tích sau khi chốt CSV

Xem [hướng dẫn chạy](../report/README_Steam_Analysis.md) để tái lập bảng so sánh, dashboard và workbook.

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
Mặc định cập nhật mỗi 5 giây. Bỏ `--watch` để xem một lần, thêm `--json` để lấy JSON.
Công cụ đọc đường dẫn CSV từ đợt thu thập đang theo dõi. Nếu chưa có đường dẫn, công cụ dùng `data/interim/final/steam_2016_2025/Data.csv`. Có thể chỉ định tệp khác bằng `--csv`.
`psutil` trong `requirements-crawl.txt` kiểm tra PID và thời điểm khởi động để nhận biết worker đã dừng.
Màn hình hiển thị tiến độ, độ phủ playtime, tốc độ, hạn mức API và thời điểm cập nhật CSV. Thời gian còn lại được ước lượng từ các game vừa lưu. Ctrl+C chỉ đóng màn hình theo dõi.

```powershell
python -m crawler.processing.export_single_dataset
```

Lệnh đọc `SteamGames_final_core.parquet` và ghi `Data.csv` ngay trong thư mục `--source-dir`, mặc định là `data/interim/final/steam_2016_2025/`. Có thể chỉ định `--output` khác. Đường dẫn `data/processed/Data.csv` dành cho bản nộp đã đối chiếu AppID với nhật ký gốc.

CSV có 31 cột, một dòng cho mỗi AppID. Các chỉ số từ người viết review chưa thu thập được để trống. Bảng phân tích và các biến dẫn xuất do `steam_analysis` tạo sau khi đọc CSV.
