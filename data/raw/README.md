# Dữ liệu trước tiền xử lý

`steamspy_catalog.zip` chứa 87 file JSON gốc từ cache của bước lấy danh mục SteamSpy. Mỗi trang lưu tham số truy vấn, thời điểm lấy và phản hồi. Mở một file để xem dữ liệu đầu vào trước khi lọc theo năm và nối bằng AppID.

CSV cuối cùng còn sử dụng chi tiết từ Steam Store, SteamSpy theo từng game và thời gian chơi của người viết đánh giá từ Steam User Reviews. Gói ZIP chỉ chứa phần danh mục SteamSpy. Khi thu thập lại, crawler ghi cache vào `data/raw/runs/`, các bảng trung gian vào `data/interim/` và bản nộp vào `data/processed/Data.csv`.

## Đối chiếu lịch sử thu thập

`steamspy_catalog.zip` chứa danh mục, không phải từng phản hồi Store. 87 trang có 86.544 lượt AppID, tương ứng 82.521 mã riêng biệt. Không suy rộng mẫu ra toàn Steam.

`eligibility_audit.zip` là bảng trích xuất phục vụ kiểm tra, không phải một bộ dữ liệu phân tích thứ hai. Mỗi AppID qua lọc loại và năm có đúng một bản ghi. Cột cohort phân biệt mốc theo dõi (at_21913), chạy tiếp (resumed) và khôi phục (cache). Cột decision ghi một lý do theo phạm vi sản phẩm, tổ hợp lỗi bắt buộc hoặc kept. Đọc bằng pandas.read_csv với đường dẫn ZIP. [quality.py](../../steam_analysis/audit/quality.py) xác nhận tập kept khớp Data.csv trước khi lập bảng.

### Bằng chứng gốc đã kiểm tra

- `continue.log` ghi “Metadata: 24057/82521; eligible=21913”. Đối chiếu 24.057 mã đầu theo thứ tự của build_frame (AppID tăng dần, seed 42) với `eligibility_audit.partial.json` cho 21.913 eligible, 1.984 ngoài năm, 105 Store không có dữ liệu, 48 chưa phát hành hoặc ngày không hợp lệ, 5 lỗi tải và 2 không phải game. Các số trên là tại mốc theo dõi.
- `frame.partial.json` khớp tập 21.933 AppID eligible ở checkpoint sau đó. `quality_summary.json` ghi khôi phục thêm một game. Mã 405240 có trong cache và bảng cuối nhưng chưa nằm trong checkpoint. Trạng thái finalized ghi attempted = 24.081, không dùng chỉ số này làm số game tải thành công.
- Kiểm tra SHA-256 của frame.partial.json, catalog.json và run_config.json khớp manifest ngày 11/11/2026. Bảng ZIP trích nhóm lý do từ `product_scope_exclusions.json` và cột core_exclusion_reasons trong `SteamGames_final_all.csv`. Không lưu nội dung mô tả hay dữ liệu người đánh giá.
- 327 sản phẩm có nhãn phần mềm/media mà không có nhãn gameplay, 60 tiện ích được xác định qua mô tả. Loại theo phạm vi trước. Có 304 trong 387 sản phẩm ngoài phạm vi đủ trường bắt buộc, nên nếu gộp lý do mà không xét thứ tự sẽ bị đếm trùng.
- Trên 21.547 game còn lại, 1.118 thiếu giá và tiền tệ, 21 thiếu thể loại, 7 thiếu tên. Hai nhóm thiếu thêm thể loại hoặc tên cùng với giá và tiền tệ mỗi nhóm có 7 game. Hợp các lý do là 1.132 game. Đây là các nhóm lý do trong cùng lần chốt, không phải các lượt truy vấn liên tiếp.
- 20.415 mã khớp hoàn toàn với SteamGames_final_core.csv. Tệp Data.csv của nhóm cũ giống từng byte với bản hiện tại, SHA-256 `cfd604a1e4b6a405720eb8f913ce538435ebba283a50abf6498ce49ee0bf775a`. Các tệp nhật ký và bảng trung gian gốc không đi kèm repo, chỉ có bản đối chiếu đã rút gọn.

### Từ dữ liệu đến mẫu hồi quy

Không thay giá thiếu bằng 0, không suy đoán thể loại từ tên. Giữ game miễn phí có giá hợp lệ, game chưa có review và các trường tùy chọn bị trống. 20.137 là mẫu riêng cho hồi quy nhị phân sau khi xét ngôn ngữ và tính năng, không phải số dòng của Data.csv.

## Kiểm tra thiên lệch do thứ tự duyệt

Chạy `python -m steam_analysis` từ thư mục gốc, rồi mở `outputs/steam_analysis/sampling.csv` để đối chiếu Bảng 1 và slide 5. Bước này dùng dữ liệu đã lưu. Cùng một AppID giữ vị trí xuất hiện đầu tiên khi duyệt trang 0–86 và lấy trường dữ liệu ở lần xuất hiện cuối. Điều này khớp cách gán lại giá trị theo khóa trong `Collector.discover`.

- `catalog_manifest.json` ghi 87 trang và complete=false. Mốc kiểm tra chỉ đại diện cho danh mục đã lưu.
- Cấu hình ghi seed 42. Sắp mã tăng dần rồi xáo trộn với `random.Random(42).shuffle`. Đối chiếu tập 24.057 mã đầu với 24.057 dòng đầu của `eligibility_audit.partial.json` cho cùng tập AppID. Đây là so sánh trước khi áp điều kiện về năm.
- `overnight_plan.json` đặt ngân sách 8 giờ và không đặt trần số game. `overnight_result.json` ghi 15.954 game hợp lệ ở lần chạy đó. `continue.log` ghi quá trình chạy tiếp và lỗi kết nối. Khi đã có hơn 21 nghìn game hợp lệ, nhóm chuyển sang bổ sung trường còn thiếu và chốt CSV. Mốc dừng phụ thuộc tiến độ, không phải thiết kế cỡ mẫu xác suất.
- `page_order` là đối chứng giả định với 24.057 mã duy nhất đầu theo trang. `first_checkpoint` là nhóm đã xét theo thứ tự xáo trộn, `pending` là phần còn lại ở thời điểm đó. So sánh tỷ lệ nhóm cao, số review và CCU trên cùng nguồn danh mục. Số liệu gần nhau ở vài biến không chứng minh toàn bộ mẫu không thiên lệch.
