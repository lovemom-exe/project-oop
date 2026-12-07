# T08 · Dọn lại cấu trúc code, không đổi hành vi

- Người yêu cầu: Nguyễn Minh Hoàng, 25/11/2026
- Phụ thuộc: T06, T07 (đang nằm trong cây làm việc, chưa commit)
- Thực hiện: Claude Opus 5.5

## Mục tiêu

Tách các file và hàm đang gánh nhiều việc, bỏ phần lặp. Giữ nguyên hành vi, thuật toán, tham số,
lược đồ 0.1, lệnh CLI, API web và nội dung file xuất ra.

## Việc làm

| Chỗ | Vấn đề | Cách sửa |
| --- | --- | --- |
| `web/app.py` (580 dòng) | Một file chứa quy tắc upload, kho SQLite, điều phối job và HTTP | Tách `uploads.py`, `store.py`, `app.py`, `server.py` |
| `SceneExporter` | Bốn lớp lặp kiểm tra, tạo thư mục, ghi file | Template Method: `export()` chung, lớp con cài `render()` |
| `export/floorplan.py` | Hàm khởi tạo làm mọi việc, SVG/PNG lặp hàm khởi tạo | Tách từng lớp vẽ, thêm `FloorplanExporter` |
| `pipeline.py` | `to_room_frame` và `import_cloud` lặp; `SceneDir` nằm chung với `Pipeline` | Gộp phần căn trục, tách `scene_dir.py` |
| `datasets.py` | Tải dữ liệu, chuẩn bị ảnh và tiện ích file nằm chung | Tách `inputs.py`, `files.py`; chia `sample()` |
| `notebook.py` | `run()` dài 130 dòng | Chia theo bước |
| `cli.py` | Lặp cách chọn exporter, aligner, layout | Hàm dựng dùng chung |
| `plane_fit.py`, `manhattan.py` | Hàm chính dài | Tách bước, kết quả trùng từng bit |
| `mapanything_adapter.py`, `synth.py` | Hàm dài, lặp cách dựng đồ vật | Tách giải mã từng ảnh, dựng đồ vật |
| `editor/src/main.js` (476 dòng) | Dựng cảnh, hàng đợi file, tiến trình, job nằm chung | Tách module; phần tính toán thuần có kiểm thử |

## Phạm vi file

- `src/office3d/` trừ `core/`, `scale/aruco.py`, `objects/`, `evaluate.py`.
- `editor/src/**`, `editor/test/**` (chỉ thêm kiểm thử mới).
- `docs/ARCHITECTURE.md`, `docs/report/04_cai_dat.md` (câu mô tả module),
  `docs/ai/AGENT_LOG.md`, file này.

## Không làm

- Không sửa `core/` (gói dùng chung), kiểm thử cũ, lược đồ, phụ thuộc, notebook.
- Không sửa thuật toán. Lỗi phát hiện khi đọc code chỉ ghi lại để con người quyết định.
- Không commit, push.

## Tiêu chí nghiệm thu

1. Ruff format/check, pytest, build và test editor đều qua; không sửa kiểm thử cũ.
2. Đầu ra trước và sau trùng nhau (đã bỏ qua mốc thời gian, mã job, đo thời gian): file xuất của mọi
   lệnh CLI, kết quả khớp phòng/căn trục trên nhiều seed, notebook job, phản hồi API web.
3. Giao diện web chạy thật trong trình duyệt cho cùng kết quả trước và sau.
4. Đường import cũ đang được dùng (`office3d.pipeline.SceneDir`, `office3d.datasets.SceneInputPreparer`,
   `office3d.web.app._parse_multipart`...) vẫn dùng được.

## Kết quả

- Tiêu chí 1: đạt. pytest 82 passed, editor 25 passed, ruff và build qua; không sửa kiểm thử cũ.
- Tiêu chí 2: đạt, hơn 300 hash trùng nhau. Adapter MapAnything chỉ kiểm bằng mô hình giả, chưa chạy GPU.
- Tiêu chí 3: 32 bước giao diện trùng nhau trước/sau (điều hướng, chọn, xoá, lưu, tải lên, lỗi). Kéo và
  xoay bằng tay cầm chỉ kiểm trên bản mới: đúng bước 0,05 m, kẹp sát tường, không lỗi console.
- Tiêu chí 4: đạt. `create_server` và `main` chuyển từ `web/app.py` sang `web/server.py`;
  `VIDEO_SUFFIXES` chuyển từ `pipeline.py` sang `capture`. Không có chỗ nào trong repo dùng đường cũ.
- Thay đổi nhỏ có chủ ý: `to_room.json` luôn có dòng trống cuối; JSON luôn đọc/ghi UTF-8; kết nối SQLite
  được đóng sau mỗi giao dịch.

## Lỗi có từ trước, chưa sửa, cần con người quyết định

1. `web/app.py` `_store_files`: tải lên `a_2.png`, `a.png`, `a.png` thì file thứ ba ghi đè file đầu.
2. `web/app.py`: tải nhiều PLY/JSON cùng lúc chỉ xử lý file đầu, các file sau bị bỏ qua không báo.
3. `web/app.py`: PLY tải lên bị đổi tên thành `points_metric.ply`, nên link tải file gốc trả 404.
4. `editor/src/main.js`: `layout.json` hỏng mở từ màn hình nhập chỉ báo lỗi ở bảng của màn hình 3D đang ẩn.
5. `editor/src/main.js`: "Dự án mới" không xoá cảnh và link artefact của job trước.
6. Tiến trình 5 bước: `editor/src/pipeline-status.js` và `WebApplication._stages` hiển thị khác nhau khi
   job `processing` hoặc `failed`; giao diện chưa dùng `stages` của API.
