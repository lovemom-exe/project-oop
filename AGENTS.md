# Hướng dẫn cho agent lập trình

File này áp dụng cho mọi agent làm việc trong repo (Codex, Claude, Sonnet). Đọc hết trước khi sửa code.

## Dự án

`office3d`: dựng mô hình 3D có số đo thật của văn phòng từ video, cho phép chỉnh sửa đồ đạc.
Bài tập lớn môn Lập trình hướng đối tượng. Chủ dự án và người quyết định cuối cùng: Nguyễn Minh Hoàng,
cùng thành viên Chu Đức Chính. Agent chỉ đề xuất; con người duyệt và merge.

Đọc trước khi code:
- `docs/ARCHITECTURE.md`: kiến trúc, sơ đồ lớp, quy ước toạ độ, thư mục cảnh.
- `docs/LAYOUT_SCHEMA.md`: lược đồ `layout.json` (không được tự ý đổi).
- Đặc tả nhiệm vụ của bạn trong `docs/ai/tasks/`.

## Lệnh

Môi trường Python đã cài sẵn trong `.venv` của worktree. Không cần mạng để chạy kiểm thử.

```bash
.venv/bin/ruff format src tests
.venv/bin/ruff check src tests
.venv/bin/pytest -q
cd editor && npm run build && npm test   # nếu sửa trình chỉnh sửa
```

Mọi lệnh trên phải qua trước khi báo xong.

## Luật bắt buộc

1. **Chỉ sửa file trong mục "Phạm vi file" của đặc tả.** Cần sửa file khác thì dừng lại và ghi vào báo cáo.
2. **Không thêm phụ thuộc** (Python hay npm) trừ khi đặc tả cho phép. Gói mới phải ghi vào `LICENSES.md`
   cùng giấy phép đã kiểm từ file LICENSE gốc.
3. **Không chép code từ repo khác.** Được đọc repo tham khảo để học ý tưởng và API; mọi repo đã đọc phải
   ghi trong báo cáo cuối.
4. **Không dùng mô hình có giấy phép phi thương mại** trên đường chạy chính (ví dụ checkpoint
   `facebook/map-anything`, trọng số SpatialLM). Dùng `facebook/map-anything-apache`.
5. **Không ghi bí mật** (token GitHub, Hugging Face, Kaggle) vào code, notebook hay log.
6. **Quy ước toạ độ:** mét; hệ phòng z hướng lên, sàn z = 0; camera theo OpenCV, `Pose` là cam2world.
   Đổi sang Y hướng lên chỉ ở `export/exporters.py` và `editor/src/layout.js`.
7. **Kiểm thử:** thuật toán mới phải có kiểm thử trên dữ liệu tổng hợp có đáp án (`office3d.synth`),
   kèm ngưỡng sai số cụ thể. Không sửa kiểm thử cũ để cho qua.
8. **Phong cách:** tên biến, hàm, lớp bằng tiếng Anh; docstring và chú thích bằng tiếng Việt, ngắn gọn.
   Dòng tối đa 100 ký tự. Lớp mới theo đúng giao diện trừu tượng sẵn có (Strategy), không viết hàm rời
   thay cho lớp khi bước đó đã có lớp trừu tượng.
9. **Git:** không tự commit, push hay đổi nhánh trừ khi đặc tả cho phép. PM (Claude) commit sau khi review.

## Báo cáo cuối (bắt buộc)

Tin nhắn cuối cùng của bạn là báo cáo theo đúng mẫu sau, bằng tiếng Việt:

```
## Kết quả <mã nhiệm vụ>
Trạng thái: xong | xong một phần | bị chặn
File đã sửa: <danh sách>
Kiểm thử: <lệnh đã chạy và kết quả, ví dụ "pytest: 31 passed">
Tiêu chí nghiệm thu: <từng tiêu chí trong đặc tả: đạt / chưa đạt + số đo>
Repo / tài liệu đã tham khảo: <link + dùng để làm gì>
Quyết định thiết kế: <các lựa chọn quan trọng và lý do>
Việc còn lại / rủi ro: <...>
Cần con người quyết định: <...>
```
