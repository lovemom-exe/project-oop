# T03 · Trình chỉnh sửa: giữ đồ trong phòng, va chạm, thước đo, thêm đồ, sửa số

- Giao cho: Codex (`gpt-6-luna`, xhigh). Dự phòng: Sonnet.
- Nhánh: `ai/T03-editor-tools` · Người phụ trách (con người): người B
- Phụ thuộc: không

## Mục tiêu

Nâng trình chỉnh sửa `editor/` từ "xem và kéo thả" lên mức khách hàng dùng được để bố trí lại văn phòng.

## Tính năng

1. **Giữ đồ trong phòng theo đa giác sàn** (thay cho `clampToRoom` theo hộp bao): cả 4 góc chân hộp phải
   nằm trong `floor_polygon` (kiểm tra điểm trong đa giác). Vị trí mới không hợp lệ thì giữ vị trí hợp lệ gần nhất.
2. **Cảnh báo va chạm** giữa các đồ vật: chân hộp là hình chữ nhật xoay; giao nhau xét bằng định lý trục tách
   (SAT). Đồ vật đang va chạm tô viền đỏ và liệt kê trong bảng thông tin. Không chặn thao tác, chỉ cảnh báo.
3. **Thước đo** (phím M): bấm hai điểm trên sàn (raycast mặt sàn), vẽ đoạn thẳng và hiện khoảng cách
   (mét, 2 chữ số thập phân). Esc thoát chế độ đo.
4. **Thêm đồ vật**: chọn loại từ danh mục `editor/src/catalog.js` (desk, chair, cabinet, bookshelf, sofa, table,
   plant, kèm kích thước mặc định hợp lý tính bằng mét), đặt ở chỗ trống gần tâm phòng. **Nhân bản** (Ctrl+D).
   Id mới không trùng (`o<n>`), `confidence` = 1.
5. **Sửa số trực tiếp**: ô nhập cho tâm x, y (m), kích thước dài, rộng, cao (m) và góc (độ) của đồ đang chọn;
   giá trị không hợp lệ (âm, không phải số) bị từ chối với thông báo.
6. **Hoàn tác** (Ctrl+Z, Ctrl+Shift+Z) cho các thao tác di chuyển, xoay, xoá, thêm, sửa số; tối thiểu 50 bước.

## Thiết kế

- Hình học 2D thuần (không phụ thuộc three.js) trong `editor/src/geometry2d.js`: điểm trong đa giác,
  góc chân hộp, SAT, khoảng cách. Lịch sử hoàn tác trong `editor/src/history.js` (lớp `History`).
- Kiểm thử bằng trình chạy có sẵn của Node (`node --test`), file `editor/test/*.test.js`; thêm script
  `"test": "node --test test/"` vào `editor/package.json`. Không thêm phụ thuộc npm.
- Không đổi lược đồ `layout.json` (xem `docs/LAYOUT_SCHEMA.md`); file lưu ra phải đọc lại được bằng
  `office3d check`.

## Phạm vi file

Được tạo hoặc sửa: `editor/src/**`, `editor/index.html`, `editor/test/**`, `editor/package.json` (chỉ mục
`scripts`), `.github/workflows/ci.yml` (chỉ thêm bước `npm test` vào job `editor`).

## Tiêu chí nghiệm thu

1. `npm test` qua, có kiểm thử cho: điểm trong đa giác (lồi, lõm hình chữ L, điểm trên cạnh), SAT (rời nhau,
   chạm, chồng, xoay 45°), giữ trong phòng chữ L, `History` (hoàn tác, làm lại, giới hạn bước).
2. `npm run build` qua, không có cảnh báo mới ngoài cảnh báo kích thước chunk đã có.
3. File `layout.json` sau khi thêm, xoá, sửa số rồi lưu vẫn hợp lệ (kiểm thử: hàm tuần tự hoá cho ra JSON
   đúng lược đồ 0.1, id duy nhất).
4. Báo cáo cuối mô tả cách thử từng tính năng bằng tay (PM sẽ chụp màn hình để kiểm).
