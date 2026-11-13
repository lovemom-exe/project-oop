# Chương 4. Cài đặt

## 4.1 Công nghệ sử dụng

| Thành phần | Công nghệ | Phiên bản |
| --- | --- | --- |
| Ngôn ngữ pipeline | Python | 3.12 |
| Quản lý môi trường | uv, `pyproject.toml`, `uv.lock` | uv 0.13 |
| Hình học, đám mây điểm | NumPy, SciPy, Open3D | Open3D 0.20 |
| Ảnh, marker ArUco | OpenCV (`opencv-python-headless`) | 4.10.0.84 (ghim theo MapAnything) |
| Tái tạo 3D | MapAnything, checkpoint `facebook/map-anything-apache` | commit `3d10cf7` |
| Phân vùng ảnh | Grounding DINO, SAM 2 qua Transformers | Transformers ≥ 5.0 |
| Xuất glTF | trimesh, shapely, mapbox-earcut | trimesh 5.2 |
| Trình chỉnh sửa | three.js, Vite | three 0.187, Vite 8.3 |
| Kiểm thử, CI | pytest, ruff, GitHub Actions | |
| GPU | Google Colab (T4) | |

Giấy phép từng thành phần: phụ lục, `LICENSES.md`.

## 4.2 Bước 1: tách khung hình

`capture/frames.py`: trong mỗi cửa sổ 1/fps giây, giữ khung có phương sai Laplacian lớn nhất (nét nhất),
thu nhỏ cạnh dài về 1024 px, rồi bỏ 20 % số khung nhoè nhất.

## 4.3 Bước 2: tái tạo

> TODO (A): lớp `MapAnythingReconstructor`, các tham số tiết kiệm bộ nhớ, cách lưu `Reconstruction`
> (`cameras.json`, `points.ply`, `depths.npz`); `ColmapReconstructor` nếu kịp.

## 4.4 Bước 3: tỉ lệ mét và căn trục

> TODO (A): `ArucoScaleEstimator` (nâng góc marker lên 3D, lấy trung vị), `ManhattanAligner`
> (RANSAC mặt sàn, histogram hướng tường); cách phát hiện khi hai nguồn tỉ lệ mâu thuẫn.

## 4.5 Bước 4: bố cục phòng

Mốc so sánh `AxisAlignedBoxLayoutEstimator`: hộp bao của đám mây điểm sau khi bỏ 0,5 % điểm ở mỗi đầu.

> TODO (B): `PlaneFitLayoutEstimator`.

## 4.6 Bước 5–6: đồ vật và asset

> TODO (A: 5a, B: 5b, 6).

## 4.7 Bước 7: xuất file

`GltfExporter` dựng mỗi phần thành một node có tên (`floor`, `wall_w0`, `o0_desk`), đổi trục Z lên sang Y lên
ở đúng một chỗ, tường kéo dài mỗi đầu một độ dày để góc phòng kín.

## 4.8 Bước 8: trình chỉnh sửa

> TODO (B): cấu trúc `editor/src/` (`layout.js` thuần, `main.js` giao diện), các thao tác, giới hạn hiện tại.

## 4.9 Giao diện dòng lệnh

| Lệnh | Việc |
| --- | --- |
| `office3d frames` | Bước 1 |
| `office3d markers` | Sinh marker ArUco để in |
| `office3d reconstruct` | Bước 2 (GPU) |
| `office3d align` | Bước 3 |
| `office3d build` | Bước 4–7 từ `points_metric.ply` |
| `office3d synth` | Sinh phòng tổng hợp có đáp án |
| `office3d evaluate` | So với đáp án |
| `office3d check` | Kiểm tra một `layout.json` |
