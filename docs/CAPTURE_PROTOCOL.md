# Quy trình quay và đo phòng

Chất lượng của mọi bước sau phụ thuộc vào video. Làm đủ các bước dưới cho mỗi phòng; hai người đi cùng,
một người quay, một người đo và ghi phiếu.

## Chuẩn bị

1. Sinh marker: `uv run office3d markers data/markers --ids 0 1 2 3 --side-mm 150`.
2. In ở tỉ lệ 100 % (tắt "fit to page"), giấy A4, 300 dpi.
3. Đo lại cạnh ô đen của từng tờ bằng thước. Ghi số đo thật vào phiếu: máy in thường lệch 1–2 mm.
4. Dán marker phẳng, không cong mép: 1 tờ trên sàn giữa phòng, 2–3 tờ trên các tường khác nhau ở độ cao
   1–1,5 m. Không dán lên kính hoặc bề mặt bóng.
5. Bật hết đèn, kéo rèm nếu nắng chiếu thẳng. Cất vật di động (người, túi) ra khỏi phòng nếu được.

## Quay

- Điện thoại cầm ngang, quay 1080p hoặc 4K ở 30 fps, khoá lấy nét và phơi sáng nếu ứng dụng cho phép.
- Bắt đầu từ cửa, đi chậm một vòng kín sát tường, camera hướng vào giữa phòng. Kết thúc ở đúng chỗ bắt đầu.
- Đi thêm một vòng nhỏ ở giữa phòng, camera hướng ra tường.
- Luôn thấy cả sàn lẫn chân tường trong khung hình. Không quay sát một bức tường trắng trơn.
- Mỗi marker phải xuất hiện rõ trong ít nhất vài giây, từ nhiều góc.
- Đi chậm: khoảng một bước mỗi giây, xoay người chậm. Video 1–3 phút là đủ.
- Không zoom, không đổi giữa các ống kính.

## Đo tay (số liệu đáp án)

Đo bằng thước dây hoặc máy đo laser, ghi đến cm. Đo mỗi số hai lần; lệch nhau quá 1 cm thì đo lần ba.

| Mục | Lần 1 (cm) | Lần 2 (cm) | Ghi chú |
| --- | --- | --- | --- |
| Chiều dài phòng, theo tường có cửa | | | |
| Chiều rộng phòng | | | |
| Chiều cao trần (sàn đến trần, giữa phòng) | | | |
| Cạnh ô đen marker 0 / 1 / 2 / 3 | | | |
| Cửa ra vào: rộng × cao, khoảng cách từ góc tường | | | |
| Bàn lớn nhất: dài × rộng × cao | | | |
| Tủ hoặc kệ lớn nhất: dài × rộng × cao | | | |

Thêm: ngày giờ quay, tên điện thoại, người quay, ảnh chụp sơ đồ phòng vẽ tay có đánh dấu vị trí marker.

## Sau khi quay

1. Tạo thư mục cảnh trên Drive: `MyDrive/office3d/scenes/<tên-phòng>/`, đặt video vào đó với tên `video.mp4`.
2. Chuyển phiếu đo thành `ground_truth.json` (lược đồ ở [LAYOUT_SCHEMA.md](LAYOUT_SCHEMA.md)): phòng chữ nhật
   theo số đo, đồ vật đã đo đặt ở vị trí ước lượng. Lệnh `office3d evaluate` dùng file này làm đáp án.
3. Không commit video hay ảnh vào git; thư mục `data/scenes/` đã được bỏ qua.
