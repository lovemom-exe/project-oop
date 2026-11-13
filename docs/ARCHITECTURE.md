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

## Trạng thái cài đặt (cập nhật 13/11/2026, T04)

| Lớp | Trạng thái | Kiểm thử |
| --- | --- | --- |
| `Similarity.estimate` (Umeyama), `Plane.from_points`, `OrientedBox` | Xong | `tests/test_geometry.py` |
| `Scene`, `Room`, lược đồ JSON | Xong | `tests/test_scene.py` |
| `extract_frames`, `generate_marker`, `detect_markers` | Xong | `tests/test_capture.py` |
| `MapAnythingReconstructor` | Xong, chưa chạy trên dữ liệu thật | Cần GPU, chạy bằng notebook |
| `ManualDistanceScaleEstimator`, `IdentityAligner`, `AxisAlignedBoxLayoutEstimator` | Xong | `tests/test_pipeline.py` |
| `JsonExporter`, `GltfExporter` | Xong | `tests/test_pipeline.py` |
| `PlaneRansac`, `histogram_peaks` (`core/ransac.py`) | Xong (T04) | `tests/test_manhattan.py` |
| `ManhattanAligner` | Xong (T04): sai lệch trục ≤ 0,03°, sàn ≤ 1 mm, góc phòng ≤ 2 mm trên phòng tổng hợp | `tests/test_manhattan.py` |
| `PlaneFitLayoutEstimator` (phòng tường vuông góc, cả chữ L) | Xong (T04): đỉnh đa giác ≤ 1 mm, kích thước ≤ 0,02 % trên phòng tổng hợp | `tests/test_plane_fit.py` |
| `ColmapReconstructor`, `ArucoScaleEstimator` | Còn trống (A) | — |
| `MaskLiftingDetector` | Còn trống (A: 5a, B: 5b) | — |

Lớp "còn trống" báo `NotImplementedError` và có gợi ý thuật toán trong docstring.
