# Quy ước làm việc

## Nhánh và pull request

- Không đẩy thẳng lên `main` sau khi khung dự án đã có. Mỗi tính năng một nhánh: `a/aruco-scale`, `b/plane-fit-layout`.
- Mở pull request vào `main`; người còn lại đọc và duyệt trước khi merge.
- CI (GitHub Actions) phải xanh: ruff, pytest, build trình chỉnh sửa.
- Giao diện trước, cài đặt sau: lớp trừu tượng và thay đổi lược đồ được merge trước khi ai viết thuật toán dùng chúng.

## Phạm vi sửa

- Mỗi người chủ yếu sửa gói của mình (xem bảng phân công trong [PLAN.md](PLAN.md)).
- Sửa `src/office3d/core/` hoặc lược đồ `layout.json` phải ghi rõ trong mô tả pull request và báo người còn lại.
- Đổi lược đồ: theo hướng dẫn ở [LAYOUT_SCHEMA.md](LAYOUT_SCHEMA.md).

## Trước khi mở pull request

```bash
uv run ruff format src tests
uv run ruff check src tests
uv run pytest
cd editor && npm run build      # nếu sửa trình chỉnh sửa
```

- Thuật toán mới phải có kiểm thử trên `office3d.synth` (phòng tổng hợp có đáp án), kể cả khi mục tiêu là dữ liệu thật.
- Kết quả đo trên dữ liệu thật (sai số, thời gian, VRAM) ghi vào `docs/report/experiments.md`.

## Phụ thuộc và giấy phép

- Thêm thư viện Python: `uv add <gói>` (hoặc `uv add --optional <extra> <gói>` cho gói chỉ dùng trên Colab).
- Thêm thư viện JavaScript: `npm install --save-exact <gói>` trong `editor/`.
- Trước khi merge, ghi gói mới vào `LICENSES.md` cùng giấy phép đã kiểm từ file LICENSE gốc.
- Không đưa mô hình có giấy phép phi thương mại vào đường chạy chính; chỉ dùng sau lớp bọc đối chứng.

## Dữ liệu

- Không commit video, ảnh, `.ply`, `.glb`, `.npz` hay trọng số mô hình. Đặt cảnh trong `data/scenes/` (đã bỏ qua).
- Dữ liệu dùng chung giữa hai người để trên Google Drive, thư mục `MyDrive/office3d/`.

## Commit

Viết thông điệp commit ngắn, nói thay đổi gì và vì sao. Có thể viết tiếng Việt.
