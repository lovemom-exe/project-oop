# T05 · Tỉ lệ mét từ marker ArUco

- Giao cho: Claude Opus 5.5 (subagent fork của PM)
- Nhánh: `ai/T05-aruco-scale` · Người phụ trách (con người): người A
- Phụ thuộc: không

## Mục tiêu

Cài `ArucoScaleEstimator.estimate(reconstruction) -> float` theo docstring của `scale/aruco.py`: phát hiện góc
marker trong từng ảnh, nâng lên 3D bằng độ sâu và tham số camera, đo cạnh trong hệ tái tạo, so với cạnh thật.

## Yêu cầu

- Ảnh mà bộ tái tạo dùng có thể nhỏ hơn ảnh gốc: quy đổi toạ độ pixel theo `Intrinsics.width/height` so với
  kích thước ảnh đọc từ đĩa. Kiểm tra (đọc mã nguồn `mapanything.utils.image.load_images` trên GitHub) xem
  MapAnything chỉ thu nhỏ hay còn cắt ảnh; nếu có cắt thì xử lý, và ghi kết luận vào báo cáo.
- Lấy độ sâu tại góc bằng nội suy song tuyến, bỏ góc có độ sâu không hợp lệ.
- Mỗi lần nhìn thấy marker cho một ước lượng (trung bình 4 cạnh); bỏ lần thấy có 4 cạnh lệch nhau > 10 %
  (marker bị nghiêng mạnh hoặc độ sâu sai). Kết quả = trung vị; báo `ScaleError` (lớp lỗi mới) nếu ít hơn
  `min_observations` hoặc độ lệch chuẩn tương đối > 5 %.
- Cho phép kích thước cạnh khác nhau theo id (ví dụ `{0: 0.150, 1: 0.148}`) vì máy in lệch.
- Phương thức `observations()` trả về các lần thấy (ảnh, id, tỉ lệ) để in và ghi báo cáo.
- `office3d align --scale aruco --marker-side-m 0.15` phải in số lần thấy và độ lệch.

## Kiểm thử

Tạo dữ liệu tổng hợp trong kiểm thử: dựng camera, chiếu ảnh marker lên một mặt phẳng 3D đã biết, sinh ảnh và
bản đồ độ sâu đúng, rồi nhân tỉ lệ cả cảnh với hệ số đã biết. Phải có ca ảnh lưu ở kích thước gấp đôi
`Intrinsics` (giả lập MapAnything thu nhỏ ảnh).

## Phạm vi file

`src/office3d/scale/aruco.py`, `src/office3d/scale/__init__.py`, `src/office3d/cli.py` (chỉ in thêm thông tin
trong lệnh `align`), `tests/test_aruco_scale.py`.

## Tiêu chí nghiệm thu

1. Tỉ lệ ước lượng sai ≤ 1 % trên dữ liệu tổng hợp, kể cả ca ảnh khác kích thước `Intrinsics`.
2. Có ca kiểm thử cho: không thấy marker nào, độ sâu nhiễu có ngoại lai, marker nghiêng mạnh bị loại.
3. `ruff`, toàn bộ `pytest` qua.
