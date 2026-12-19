# Dữ liệu trước tiền xử lý

`steamspy_catalog.zip` chứa 87 file JSON gốc từ cache của bước lấy danh mục SteamSpy. Mỗi trang lưu tham số truy vấn, thời điểm lấy và phản hồi. Mở một file để xem dữ liệu đầu vào trước khi lọc theo năm và nối bằng AppID.

CSV cuối cùng còn sử dụng chi tiết từ Steam Store, SteamSpy theo từng game và thời gian chơi của người viết đánh giá từ Steam User Reviews. Gói ZIP chỉ chứa phần danh mục SteamSpy. Khi thu thập lại, crawler ghi cache vào `data/raw/runs/`, các bảng trung gian vào `data/interim/` và bản nộp vào `data/processed/Data.csv`.
