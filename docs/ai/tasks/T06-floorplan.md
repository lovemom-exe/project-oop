# T06 · Khung mặt bằng 2D và notebook GPU

Phạm vi mở rộng được Nguyễn Minh Hoàng xác nhận trong hội thoại ngày 17/11/2026.
Ưu tiên mặt bằng 2D trước; giữ `Scene` và lược đồ 0.1 cho đồ vật 3D chỉnh sửa được sau này.

## Mục tiêu

- Nhập PLY đơn vị mét hoặc tái tạo từ ảnh/video; căn sàn và hướng tường Manhattan.
- Ước lượng phòng chữ nhật/chữ L, xuất SVG, PNG và `layout.json`; GLB là lựa chọn thêm.
- Có notebook Kaggle và Colab gọi API chung, lưu checkpoint từng bước và đóng gói kết quả.
- Tải mẫu BundleFusion office3 (RGB chọn đều + toàn bộ đỉnh 3D) vào `data/raw/`; không chạy mô hình GPU tại máy cục bộ.

## Phạm vi file

- `src/office3d/core/ransac.py`, `src/office3d/core/__init__.py`.
- `src/office3d/scale/base.py`, `src/office3d/scale/manhattan.py`.
- `src/office3d/layout/plane_fit.py`, `src/office3d/synth.py`.
- `src/office3d/export/floorplan.py`, `src/office3d/export/__init__.py`.
- `src/office3d/pipeline.py`, `src/office3d/cli.py`, `src/office3d/datasets.py`,
  `src/office3d/notebook.py`, `src/office3d/reconstruct/mapanything_adapter.py`.
- `tests/test_ransac.py`, `tests/test_manhattan.py`, `tests/test_plane_fit.py`,
  `tests/test_floorplan.py`, `tests/test_datasets.py`, `tests/test_notebook_job.py`,
  `tests/test_notebooks.py`, `tests/test_pipeline.py`.
- `notebooks/01_reconstruct_colab.ipynb`, `notebooks/02_reconstruct_kaggle.ipynb`.
- `README.md`, `docs/README.md`, `docs/ARCHITECTURE.md`, `docs/FLOORPLAN.md`,
  `docs/DATASETS.md`, `docs/KAGGLE.md`, `docs/COLAB.md`, file đặc tả này.
- Dữ liệu và kết quả thử trong `data/raw/**`, `data/scenes/**`, `outputs/**` (gitignore).

Không thêm phụ thuộc; không đổi schema; giữ thay đổi editor của lượt trước.
Không commit, push, đổi nhánh hay tự chạy notebook trên dịch vụ GPU.

## Tiêu chí nghiệm thu

1. Nhiễu 5 mm, có đồ đạc, ít nhất 5 seed: căn trục lệch <= 1 độ, sàn lệch <= 1 cm;
   kích thước chữ nhật sai <= 1%, đỉnh chữ L sai <= 5 cm, chiều cao sai <= 2 cm.
   Đo thời gian mỗi lớp < 5 giây trên 150 nghìn điểm, báo số thực đo.
2. CLI từ PLY và từ `points_metric.ply` xuất SVG/PNG/JSON hợp lệ; tuỳ chọn GLB đọc được.
   Tường, cửa và chân đồ vật cùng hệ mét; không suy diễn đồ vật chưa phát hiện.
3. Notebook parse được, không output/token, checkpoint Apache; hỗ trợ video, thư mục RGB
   và ZIP BundleFusion; chỉ lấy ảnh màu. Kiểm thử bằng bộ tái tạo giả, không gọi mạng/GPU.
4. Lưu nguồn, kích thước và SHA-256 của dữ liệu tải; kiểm tra ZIP và nhập PLY được.
5. Ruff format/check, toàn bộ pytest và build/test editor đều qua.

Kiểm thử cũ chỉ kỳ vọng `PlaneFitLayoutEstimator` chưa cài sẽ được thay bằng kiểm thử
CLI thực sự và ngưỡng sai số, vì chức năng này nay được triển khai. Không hạ ngưỡng cũ
hoặc xoá kiểm thử để che lỗi.

## Giới hạn

Giả thiết phòng Manhattan, một phòng mỗi cảnh. Thiếu quan sát tường/sàn có thể không đủ
để suy ra phòng kín. Hướng lên nên cung cấp bằng vector hoặc camera; không có gợi ý thì
phải công bố quy tắc lựa chọn, không hứa phân biệt tuyệt đối sàn và trần.
Lần này chưa triển khai nhận diện đồ vật, ArUco hay huấn luyện mô hình.
