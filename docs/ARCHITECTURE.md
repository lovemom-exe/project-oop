# Kiến trúc

## Ba khối, nối bằng file

| Khối | Chạy ở | Đọc | Ghi |
| --- | --- | --- | --- |
| Tái tạo (bước 1–2, 5a) | Google Colab GPU | `video.mp4` | `frames/`, `recon/` |
| Hiểu cảnh (bước 3–7) | Laptop | `recon/` hoặc `points_metric.ply` | `points_metric.ply`, `to_room.json`, `layout.json`, `scene.glb` |
| Trình chỉnh sửa (bước 8) | Trình duyệt | `layout.json` | `layout.json` |

Vì các khối chỉ giao tiếp qua file, mỗi người làm và kiểm thử phần của mình độc lập.
Người làm bước 3–8 dùng `office3d synth` để có dữ liệu mà không cần GPU.

## Thư mục cảnh

Mỗi phòng là một thư mục (trên Drive khi chạy Colab, trong `data/scenes/` khi chạy laptop).
`Pipeline` bỏ qua bước nào đã có kết quả, nên mất kết nối giữa chừng thì chạy lại sẽ tiếp tục.

```
<cảnh>/
  video.mp4            đầu vào (hoặc frames/ có sẵn ảnh)
  frames/              bước 1: frame_00000.jpg, ...
  recon/               bước 2: cameras.json, points.ply, depths.npz
  points_metric.ply    bước 3: đám mây điểm đơn vị mét trong hệ phòng
  to_room.json         bước 3: phép đồng dạng từ recon/ sang hệ phòng
  layout.json          bước 7
  scene.glb            bước 7
  ground_truth.json    đáp án: phòng tổng hợp, hoặc số đo tay của phòng thật
```

## Quy ước toạ độ

- Đơn vị mét. Hệ phòng có trục z hướng lên, sàn ở z = 0, góc phòng nhỏ nhất ở x = y = 0.
- Đa giác sàn sắp ngược chiều kim đồng hồ; phía trong phòng nằm bên trái mỗi bức tường.
- Camera theo quy ước OpenCV (x phải, y xuống, z nhìn tới). `Pose` luôn là cam2world.
- `Intrinsics` ứng với kích thước ảnh mà mô hình đã dùng, có thể nhỏ hơn ảnh gốc.
- glTF và three.js dùng trục Y hướng lên. Phép đổi (x, y, z) → (x, z, −y) chỉ nằm ở hai chỗ:
  `Z_UP_TO_Y_UP` trong `export/exporters.py` và `roomToThree` trong `editor/src/layout.js`.

## Sơ đồ lớp

Mỗi bước là một lớp trừu tượng (mẫu Strategy); mô hình bên ngoài như MapAnything nằm sau một lớp bọc
(mẫu Adapter). `Pipeline` nhận các chiến lược qua hàm khởi tạo, nên đổi thuật toán không phải sửa pipeline.

```mermaid
classDiagram
  direction LR
  class Pipeline {
    +reconstruct(SceneDir) Reconstruction
    +to_room_frame(SceneDir, Reconstruction) PointCloud, Similarity
    +build_scene(PointCloud) Scene
    +export(Scene, SceneDir)
  }
  class Reconstructor {
    <<abstract>>
    +reconstruct(image_paths) Reconstruction
  }
  class ScaleEstimator {
    <<abstract>>
    +estimate(Reconstruction) float
  }
  class FrameAligner {
    <<abstract>>
    +align(PointCloud) Similarity
  }
  class LayoutEstimator {
    <<abstract>>
    +estimate(PointCloud) Room
  }
  class ObjectDetector3D {
    <<abstract>>
    +detect(Reconstruction, Similarity) list~FurnitureItem~
  }
  class AssetMatcher {
    <<abstract>>
    +match(FurnitureItem) FurnitureItem
  }
  class SceneExporter {
    <<abstract>>
    +export(Scene, path)
    +render(Scene)* bytes
  }
  class FloorplanExporter {
    <<abstract>>
    +pixels_per_meter
  }
  Pipeline o-- Reconstructor
  Pipeline o-- ScaleEstimator
  Pipeline o-- FrameAligner
  Pipeline o-- LayoutEstimator
  Pipeline o-- ObjectDetector3D
  Pipeline o-- AssetMatcher
  Pipeline o-- SceneExporter
  Reconstructor <|-- MapAnythingReconstructor
  Reconstructor <|-- ColmapReconstructor
  ScaleEstimator <|-- ArucoScaleEstimator
  ScaleEstimator <|-- ManualDistanceScaleEstimator
  ScaleEstimator <|-- ModelMetricScaleEstimator
  FrameAligner <|-- ManhattanAligner
  FrameAligner <|-- IdentityAligner
  LayoutEstimator <|-- AxisAlignedBoxLayoutEstimator
  LayoutEstimator <|-- PlaneFitLayoutEstimator
  ObjectDetector3D <|-- MaskLiftingDetector
  AssetMatcher <|-- CategoryAssetMatcher
  SceneExporter <|-- JsonExporter
  SceneExporter <|-- GltfExporter
  SceneExporter <|-- FloorplanExporter
  FloorplanExporter <|-- FloorplanSvgExporter
  FloorplanExporter <|-- FloorplanPngExporter
```

Lớp dữ liệu (gói `core/`, dùng chung, sửa phải báo người còn lại):

```mermaid
classDiagram
  direction LR
  class Scene {
    +validate()
    +to_dict() / from_dict()
  }
  class Room {
    +height
    +floor_polygon
    +area
    +dimensions()
  }
  class FurnitureItem {
    +id
    +category
    +asset
    +confidence
  }
  class OrientedBox {
    +center
    +size
    +yaw
    +corners()
  }
  class Reconstruction {
    +image_paths
    +depths
    +is_metric
    +transformed(Similarity)
  }
  class Similarity {
    +scale
    +rotation
    +translation
    +estimate(src, dst)$
  }
  Scene *-- Room
  Scene *-- FurnitureItem
  Room *-- Wall
  Room *-- Opening
  FurnitureItem *-- OrientedBox
  Reconstruction *-- Pose
  Reconstruction *-- Intrinsics
  Reconstruction *-- PointCloud
  PointCloud ..> Similarity : transformed()
  Pose ..> Similarity : apply_to_pose()
```

## Trạng thái cài đặt (17/11/2026)

| Lớp | Trạng thái | Kiểm thử |
| --- | --- | --- |
| `Similarity.estimate` (Umeyama), `Plane.from_points`, `OrientedBox` | Xong | `tests/test_geometry.py` |
| `Scene`, `Room`, lược đồ JSON | Xong | `tests/test_scene.py` |
| `extract_frames`, `generate_marker`, `detect_markers` | Xong | `tests/test_capture.py` |
| `MapAnythingReconstructor` | Xong, chưa chạy trên dữ liệu thật | Cần GPU, chạy bằng notebook |
| `ManualDistanceScaleEstimator`, `IdentityAligner`, `AxisAlignedBoxLayoutEstimator` | Xong | `tests/test_pipeline.py` |
| `JsonExporter`, `GltfExporter` | Xong | `tests/test_pipeline.py` |
| `ColmapReconstructor` | Còn trống (A) | — |
| `ArucoScaleEstimator` | Đã nâng góc từ độ sâu | `tests/test_aruco_scale.py` |
| `ManhattanAligner`, `PlaneRansac` | Có | `tests/test_manhattan.py`, `tests/test_ransac.py` |
| `PlaneFitLayoutEstimator` | Có, phòng chữ nhật/chữ L | `tests/test_plane_fit.py` |
| `MaskLiftingDetector` | Còn trống (A: 5a, B: 5b) | — |

Lớp "còn trống" báo `NotImplementedError` và có gợi ý thuật toán trong docstring.

## Cập nhật T06 (17/11/2026)

- `PlaneRansac`, `ManhattanAligner`, `PlaneFitLayoutEstimator`: đã cài, kiểm thử phòng
  chữ nhật/chữ L có nhiễu và đồ đạc. Hướng lên lấy từ vector hoặc camera nếu có.
- `FloorplanSvgExporter`, `FloorplanPngExporter` cùng giao diện `SceneExporter`.
  Mọi exporter dùng chung `Scene`, không thay lược đồ 0.1; GLB vẫn đổi Y-up tại exporter.
- `Pipeline.import_cloud`: đọc PLY, đổi đơn vị rồi căn hệ phòng; `floorplan` CLI xuất
  SVG/PNG/JSON, tuỳ chọn GLB. `build --formats 2d` bỏ bước GLB.
- `SceneInputPreparer`, `DatasetDownloader`: chọn ảnh màu và tải nguồn có metadata/hash.
- `NotebookJob`: API chung Kaggle/Colab, dùng lại recon khi cấu hình không đổi, gói cả
  ảnh đã chọn và kết quả. `metric_scale_verified=false` chỉ rõ số đo chưa kiểm chứng.
- `ArucoScaleEstimator`, `MaskLiftingDetector`, COLMAP vẫn chưa cài. 3D đồ vật chỉnh
  sửa được dùng schema hiện có, nhưng chưa có detector để tạo đồ vật từ dữ liệu thật.

## Cập nhật T08 (25/11/2026): chia module, không đổi hành vi

- `SceneExporter` theo mẫu Template Method: `export()` kiểm tra cảnh, tạo thư mục, ghi file; lớp con chỉ
  cài `render()` trả về byte. `default_exporters()` là chỗ duy nhất liệt kê bộ xuất chuẩn.
- `scene_dir.py` giữ đường dẫn thư mục cảnh; `inputs.py` chọn ảnh màu; `datasets.py` chỉ tải dữ liệu;
  `files.py` là tiện ích file.

| Gói web | Việc |
| --- | --- |
| `web/uploads.py` | Định dạng được nhận, tên file an toàn, đọc multipart |
| `web/store.py` | `JobStore`: job và file trong SQLite |
| `web/app.py` | `WebApplication`: tạo job, chạy pipeline, trả JSON và artefact |
| `web/server.py` | HTTP và dòng lệnh `python -m office3d.web` |

| Trình chỉnh sửa | Việc |
| --- | --- |
| `layout.js` | Đọc/ghi lược đồ 0.1, đổi trục, giữ đồ trong phòng |
| `scene-view.js` | Dựng phòng và đồ vật bằng three.js |
| `viewport.js` | Renderer, camera, tay cầm chỉnh sửa, chọn bằng chuột |
| `api.js` | Gọi API, theo dõi job tới khi dừng |
| `files.js`, `panels.js`, `pipeline-status.js` | Hàng đợi file, bảng thông tin, tiến trình 5 bước |
| `main.js` | Nối sự kiện giao diện với các module trên |


## Cập nhật luồng 2D và Kaggle

- `NotebookJob` dùng `ArucoScaleEstimator` khi có số đo marker, mặc định là dự đoán của mô hình.
  Bản ZIP nhỏ để xem được xuất cùng ZIP đầy đủ. Cấu hình marker không làm mất cache tái tạo.
- `WallCoverage` đo phần tường quan sát được từ đám mây sau căn trục.
- `web/plans.py` đọc hình học từ ZIP, JSON hoặc PLY. API tạo lại từng tệp xuất từ cùng một
  cảnh, giữ nguyên đầu vào, không sử dụng trực tiếp SVG từ tệp tải lên.
- `editor/src/sheet.js` điều khiển khung xem SVG. `measurements.js` tính tỉ lệ, diện tích và
  sai số cạnh kiểm tra. `review.js` hiển thị số liệu và điều khiển biểu mẫu.
  Chỉ tải `viewport.js` khi mở 3D. Sau khi sửa đồ vật, phải xuất lại trước khi tải mặt bằng.
