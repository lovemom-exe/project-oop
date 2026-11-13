# T04 · Căn trục Manhattan và bố cục phòng bằng khớp mặt phẳng

- Giao cho: Claude Opus 5.5 (subagent fork của PM)
- Nhánh: `ai/T04-manhattan-planefit` · Người phụ trách (con người): A (căn trục), B (bố cục)
- Phụ thuộc: không. Nếu con người đưa thuật toán riêng (xem `docs/ai/ALGORITHMS.md`), bản này giữ làm mốc so sánh.

## Mục tiêu

Hai lớp đang báo `NotImplementedError`, đủ để qua cổng 2 (sai số kích thước phòng ≤ 3 %):

- `ManhattanAligner.align(cloud) -> Similarity`: đưa đám mây điểm (đã là mét, hướng tuỳ ý) về hệ phòng:
  sàn ở z = 0, z hướng lên, tường song song trục x hoặc y, góc phòng nhỏ nhất ở x = y = 0.
- `PlaneFitLayoutEstimator.estimate(cloud) -> Room`: từ đám mây đã căn trục, ra đa giác sàn (kể cả phòng
  không chữ nhật, ví dụ chữ L), danh sách tường, chiều cao trần.

## Thiết kế

- RANSAC mặt phẳng dùng chung đặt ở `src/office3d/core/ransac.py` (hàm hoặc lớp, có `seed` để tái lập).
- Hướng "lên": đám mây không đủ để phân biệt sàn và trần nếu không có gợi ý. Cho phép `ManhattanAligner`
  nhận gợi ý hướng lên tuỳ chọn (ví dụ trung bình trục −y của camera OpenCV trong `Reconstruction`). Được sửa
  `FrameAligner.align` thành `align(cloud, reconstruction=None)` và chỗ gọi trong `pipeline.py` (giữ tương thích
  `IdentityAligner`). Không có gợi ý thì dùng quy tắc có lý do rõ ràng và ghi trong docstring.
- Bộ sinh phòng tổng hợp cần thêm: phòng chữ L, và phép xoay ngẫu nhiên giữ tỉ lệ (để kiểm căn trục).

## Phạm vi file

`src/office3d/core/ransac.py` (mới), `src/office3d/core/__init__.py`, `src/office3d/scale/manhattan.py`,
`src/office3d/scale/base.py`, `src/office3d/pipeline.py` (chỉ chỗ gọi aligner), `src/office3d/layout/plane_fit.py`,
`src/office3d/synth.py`, `tests/test_manhattan.py`, `tests/test_plane_fit.py`, `docs/ARCHITECTURE.md` (bảng trạng thái).

## Tiêu chí nghiệm thu (trên phòng tổng hợp, nhiễu 5 mm, có đồ đạc, ≥ 5 seed)

1. Căn trục: pháp tuyến sàn lệch ≤ 1°, hướng tường lệch ≤ 1°, sàn ở z = 0 ± 1 cm, góc phòng ở gốc ± 2 cm.
2. Bố cục phòng chữ nhật: sai số kích thước ≤ 1 %. Phòng chữ L: mỗi đỉnh đa giác lệch ≤ 5 cm, đúng số đỉnh.
3. Chiều cao trần sai ≤ 2 cm.
4. Thời gian mỗi lớp < 5 giây với 150 nghìn điểm trên laptop.
5. Đường chạy CLI `office3d build --layout plane` chạy được trên `office3d synth`.
