# Chương 3. Phân tích và thiết kế hệ thống

## 3.1 Yêu cầu

Yêu cầu chức năng:

| Mã | Yêu cầu |
| --- | --- |
| F1 | Nhận video hoặc thư mục ảnh của một phòng |
| F2 | Ước lượng tư thế camera và đám mây điểm |
| F3 | Quy đám mây điểm về đơn vị mét và hệ trục phòng |
| F4 | Ước lượng sàn, tường, chiều cao trần, cửa |
| F5 | Phát hiện đồ vật và biểu diễn bằng hộp có nhãn |
| F6 | Xuất `layout.json` và `scene.glb` |
| F7 | Cho người dùng di chuyển, xoay, xoá, thay đồ vật và lưu lại |

Yêu cầu phi chức năng: chạy được trên Colab miễn phí và laptop không GPU; mỗi bước dừng giữa chừng được và
chạy tiếp; chỉ dùng thư viện có giấy phép cho phép; thay được thuật toán của từng bước mà không sửa phần còn lại.

## 3.2 Kiến trúc tổng thể

> TODO (B): chép sơ đồ pipeline và bảng "ba khối" từ `docs/ARCHITECTURE.md`, kèm giải thích vì sao các khối
> giao tiếp qua file (tách GPU khỏi laptop, chạy tiếp được khi mất kết nối, kiểm thử độc lập).

## 3.3 Thiết kế hướng đối tượng

Sơ đồ lớp: xem `docs/ARCHITECTURE.md`. Các quyết định thiết kế cần trình bày:

| Quyết định | Mẫu / nguyên lý | Lý do |
| --- | --- | --- |
| Mỗi bước là một lớp trừu tượng (`Reconstructor`, `ScaleEstimator`, `LayoutEstimator`, ...) với nhiều cài đặt | Strategy, Open/Closed | Thay MapAnything bằng COLMAP, hay hộp bao bằng khớp mặt phẳng, mà không sửa `Pipeline` |
| MapAnything, Grounding DINO, SAM 2 nằm sau lớp bọc | Adapter | Cô lập phụ thuộc nặng (PyTorch, GPU); phần còn lại kiểm thử được trên laptop |
| `Pipeline` nhận các chiến lược qua hàm khởi tạo | Dependency Injection | Kiểm thử với bộ ước lượng giả; cấu hình từ dòng lệnh |
| `Similarity`, `Pose`, `OrientedBox` là đối tượng bất biến (`frozen dataclass`) | Value Object | Phép biến đổi không bị sửa ngầm khi truyền giữa các bước |
| `Scene.validate`, `LayoutError` | Bất biến lớp, fail fast | File hỏng bị chặn trước khi tới trình chỉnh sửa |
| `SceneExporter` với `JsonExporter`, `GltfExporter` | Strategy | Thêm định dạng xuất (USD, OBJ) mà không sửa mô hình cảnh |

> TODO (B): sơ đồ tuần tự của `Pipeline.run`; giải thích quan hệ hợp thành (`Scene` ◆ `Room` ◆ `Wall`).

## 3.4 Mô hình dữ liệu

> TODO (B): tóm tắt lược đồ `layout.json` (đặc tả đầy đủ ở phụ lục, `docs/LAYOUT_SCHEMA.md`),
> quy ước toạ độ, và lý do chọn hộp chỉ xoay quanh trục đứng.

## 3.5 Thiết kế trình chỉnh sửa

> TODO (B): luồng tương tác (chọn bằng raycasting, `TransformControls` giới hạn trên mặt sàn,
> giữ đồ vật trong phòng), đồng bộ giữa mô hình JSON và đối tượng three.js.
