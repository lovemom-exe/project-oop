# project-oop — Mô phỏng văn phòng 3D từ ảnh/video

Bài tập lớn môn Lập trình hướng đối tượng cho tính toán khoa học.

**Đề tài:** dựng lại một văn phòng vật lý thành mô hình 3D có số đo thật, từ tập ảnh hoặc video
quay thực tế, và cho phép thay đổi đồ đạc trong đó.

- **Đầu vào:** video hoặc thư mục ảnh quay văn phòng, kèm marker ArUco đã biết kích thước.
- **Đầu ra:** `layout.json` (kích thước phòng, sàn, tường, cửa, đồ vật), `scene.glb`
  (glTF 2.0 nhị phân, mỗi phần là một node) và trình chỉnh sửa chạy trên trình duyệt.

**Thành viên:** Nguyễn Minh Hoàng, Chu Đức Chính. Hạn nộp 15–20/12/2026.

Mã nguồn dùng giấy phép MIT (`LICENSE`). Mọi thư viện, repo và trọng số mô hình bên thứ ba
được liệt kê cùng giấy phép đã kiểm trong `LICENSES.md`; thêm phụ thuộc mới phải ghi vào đó trước.

## Tài liệu

| | |
| --- | --- |
| [docs/PLAN.md](docs/PLAN.md) | Kế hoạch, phân công, lộ trình đến 15/12, rủi ro |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Kiến trúc và sơ đồ lớp |
| [docs/LAYOUT_SCHEMA.md](docs/LAYOUT_SCHEMA.md) | Đặc tả `layout.json` |
| [docs/CAPTURE_PROTOCOL.md](docs/CAPTURE_PROTOCOL.md) | Cách quay và đo phòng |
| [docs/COLAB.md](docs/COLAB.md) | Chạy bước cần GPU trên Colab |
| [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) | Quy ước làm việc nhóm |
| [docs/report/](docs/report/README.md) | Báo cáo, mỗi chương một file, và nhật ký thực nghiệm |

## Mặt bằng 2D (T06)

Ưu tiên xuất mặt bằng SVG/PNG và `layout.json` chung cho 3D. Căn Manhattan và khớp
phòng chữ nhật/chữ L đã có kiểm thử tổng hợp; dữ liệu thật cần kiểm chứng riêng.

```bash
.venv/bin/office3d synth data/scenes/synth
.venv/bin/office3d build data/scenes/synth --layout plane --formats 2d
.venv/bin/office3d download-data data/raw/bundlefusion --sample
.venv/bin/office3d floorplan data/scenes/office3 --input data/raw/bundlefusion/office3_points.ply --glb
```

Notebook [Kaggle](notebooks/02_reconstruct_kaggle.ipynb) và
[Colab](notebooks/01_reconstruct_colab.ipynb) nhận ảnh/video/ZIP/PLY, lưu từng bước và
đóng gói kết quả. Build wheel bằng `uv build --wheel` để chạy đúng code trên dịch vụ GPU.
Xem [FLOORPLAN.md](docs/FLOORPLAN.md), [KAGGLE.md](docs/KAGGLE.md),
[DATASETS.md](docs/DATASETS.md). Chưa có nhận diện đồ vật hoặc kiểm chứng số đo từ model.

## Web demo local (T07)

Build editor và chạy API local để nhận dữ liệu, mở cảnh mẫu, xử lý PLY đã ở đơn vị mét, hoặc chỉnh sửa
`layout.json`:

```bash
cd editor && npm run build
cd .. && .venv/bin/python -m office3d.web --host 127.0.0.1 --port 8000
```

Mở `http://127.0.0.1:8000`. Video và ảnh được lưu theo job rồi đánh dấu `requires_gpu`; chạy notebook
[Colab](notebooks/01_reconstruct_colab.ipynb) hoặc [Kaggle](notebooks/02_reconstruct_kaggle.ipynb)
để tái tạo. Web local hiện chưa tự kết nối dịch vụ GPU. Dữ liệu và SQLite mặc định nằm dưới
`outputs/web/` (đã bỏ qua trong git); dùng `--data-dir` để đổi vị trí.

## Cài đặt trên laptop (bước 3–8, không cần GPU)

Cần [uv](https://docs.astral.sh/uv/) và Node.js 20 trở lên.

```bash
uv sync --extra dev          # tạo .venv Python 3.12, cài lõi + pytest + ruff
uv run pytest                # 25 kiểm thử, khoảng 1 giây
cd editor && npm ci          # three.js + Vite
```

Bước 2 và 5a cần GPU, chạy trên Google Colab bằng `notebooks/01_reconstruct_colab.ipynb`
(extra `recon` cài MapAnything, ghim theo commit trong `pyproject.toml`).

## Chạy thử với phòng tổng hợp

```bash
uv run office3d synth data/scenes/synth        # đám mây điểm + ground_truth.json
uv run office3d build data/scenes/synth        # layout.json + scene.glb
uv run office3d evaluate data/scenes/synth/layout.json data/scenes/synth/ground_truth.json --max-room-error 0.03
cd editor && npm run dev                       # mở http://localhost:5173, kéo thả layout.json vào
```

Các lệnh khác: `office3d frames` (tách khung hình), `office3d markers` (sinh marker để in),
`office3d reconstruct` (MapAnything, cần GPU), `office3d align` (quy về mét), `office3d check`.
Xem tham số bằng `uv run office3d <lệnh> --help`.

## Pipeline và phân công

| Bước | Gói | Người | Trạng thái |
| --- | --- | --- | --- |
| 1. Tách khung hình | `capture/` | A | Có |
| 2. Tái tạo camera và điểm 3D | `reconstruct/` | A | MapAnything có lớp bọc; COLMAP còn trống |
| 3. Tỉ lệ mét, căn trục phòng | `scale/` | A | Sinh và phát hiện marker có; nâng marker lên 3D còn trống; căn Manhattan có |
| 4. Bố cục phòng | `layout/` | B | Hộp bao và biên phòng Manhattan có kiểm thử tổng hợp |
| 5a. Phân vùng ảnh | `objects/mask_lifting.py` | A | Còn trống |
| 5b. Khớp hộp đồ vật 3D | `objects/mask_lifting.py` | B | Còn trống |
| 6. Ghép asset nội thất | `objects/asset_matcher.py` | B | Bảng tra theo loại có; chưa có asset |
| 7. Xuất file | `export/` | B | Có |
| 8. Trình chỉnh sửa | `editor/` | B | Xem, chọn, di chuyển, xoay, xoá, lưu; chưa có va chạm, đổi asset, thước đo |
| Lớp dữ liệu, lược đồ | `core/` | B, báo cả hai | Có (lược đồ `0.1`) |
| Đánh giá sai số | `evaluate.py` | A | Có |

Các phần "còn trống" là lớp đã có giao diện và gợi ý thuật toán trong docstring,
hiện báo `NotImplementedError`. Mỗi phần nên có kiểm thử dùng `office3d.synth` trước khi
chạy trên dữ liệu thật.

## Quy ước

- Đơn vị mét; hệ phòng có trục z hướng lên, sàn ở z = 0. Camera theo quy ước OpenCV, `Pose` là cam2world.
- glTF dùng trục Y hướng lên; việc đổi trục chỉ nằm ở `export/exporters.py` và `editor/src/layout.js`.
- Đổi lược đồ `layout.json` phải tăng `SCHEMA_VERSION` ở cả `core/scene.py` và `editor/src/layout.js`.
- Mỗi tính năng một nhánh, merge qua pull request, người kia đọc trước khi merge.
- Không commit video, ảnh, đám mây điểm hay trọng số: đặt cảnh trong `data/scenes/` (đã bỏ qua trong git).

## Cấu trúc

```
src/office3d/
  core/          Pose, Intrinsics, Similarity (Umeyama), Plane, OrientedBox, PointCloud, Room, Scene
  capture/       bước 1
  reconstruct/   bước 2: Reconstructor, MapAnythingReconstructor, ColmapReconstructor
  scale/         bước 3: ScaleEstimator, FrameAligner, ArUco
  layout/        bước 4: LayoutEstimator
  objects/       bước 5–6: ObjectDetector3D, AssetMatcher
  export/        bước 7: JsonExporter, GltfExporter
  pipeline.py    ghép các bước, lưu kết quả từng bước vào thư mục cảnh
  synth.py       phòng tổng hợp có đáp án để kiểm thử
  evaluate.py    so với đáp án
  cli.py         lệnh office3d
editor/          trình chỉnh sửa three.js
notebooks/       notebook Colab cho bước cần GPU
tests/           pytest
```
