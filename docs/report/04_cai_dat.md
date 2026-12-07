# Chương 4. Cài đặt

## 4.1 Công nghệ sử dụng

| Thành phần | Công nghệ | Vai trò |
| --- | --- | --- |
| Pipeline | Python 3.12, uv | Tách khung, căn trục, dựng mặt bằng và xuất file. |
| Hình học | NumPy, SciPy, Open3D, Shapely | Điểm 3D, RANSAC, mặt phẳng và đa giác. |
| Tái tạo | MapAnything, checkpoint `facebook/map-anything-apache` | Bước GPU từ nhiều ảnh; chạy trong notebook. |
| API local | `http.server`, `sqlite3`, `json`, `email` | Nhận file, quản lý job và phục vụ editor; không thêm phụ thuộc. |
| Trình chỉnh sửa | three.js 0.187, Vite | Xem, chọn và chỉnh sửa cảnh theo `layout.json`. |
| Kiểm thử | pytest, ruff, Node test runner | Kiểm tra Python, API, editor và schema. |

Giấy phép của các thành phần được ghi trong `LICENSES.md`. T07 không thêm gói Python hoặc npm mới.

## 4.2 Bước 1: tách khung hình

`capture/frames.py` đọc video theo cửa sổ thời gian, giữ khung có độ nét tốt hơn, thu nhỏ cạnh dài tối đa
1024 px và loại các khung nhoè nhất theo tỉ lệ cấu hình. `Pipeline.frames` tái sử dụng thư mục `frames/`
nếu đã có để job có thể tiếp tục sau khi gián đoạn.

## 4.3 Bước 2: tái tạo

`MapAnythingReconstructor` là Adapter trước mô hình MapAnything. Nó nhận danh sách ảnh, chạy checkpoint
Apache trên môi trường GPU và lưu `cameras.json`, `points.ply` và `depths.npz` trong thư mục `recon/`.
Thông số `max_images` và minibatch giúp giảm chi phí bộ nhớ. `ColmapReconstructor` vẫn là điểm mở rộng,
chưa dùng trong bản demo. T07 không cài mô hình hoặc chạy suy luận GPU trên máy local.

## 4.4 Bước 3: tỉ lệ mét và căn trục

`Pipeline.to_room_frame` áp dụng `ScaleEstimator` rồi `FrameAligner`. `ModelMetricScaleEstimator` dùng
đầu ra metric của mô hình; `ManualDistanceScaleEstimator` dùng khoảng cách người dùng cung cấp. T07 không
tự suy ra kích thước thật nếu đầu vào chưa ở mét và chưa có chuẩn đo.

`ManhattanAligner` phát hiện mặt phẳng sàn/tường với RANSAC, đưa sàn về z = 0 và căn tường theo trục x/y.
`PlaneRansac` có seed để kiểm thử tái lập. `ArucoScaleEstimator` và `MaskLiftingDetector` vẫn chưa cài;
không được ghi kết quả marker hoặc đồ vật tự động như kết quả đã đo.

## 4.5 Bước 4: bố cục phòng

`PlaneFitLayoutEstimator` lọc các mặt phẳng Manhattan, giao các biên tường và dựng đa giác sàn. Nó xử lý
phòng chữ nhật và chữ L; chiều cao lấy từ mặt phẳng trần hoặc biên z sau khi loại ngoại lai. Hộp bao
`AxisAlignedBoxLayoutEstimator` được giữ làm mốc đơn giản. Kết quả là `Room` với `Wall` và `Opening`, sau
đó được kiểm tra bởi `Scene.validate`.

## 4.6 Bước 5–6: đồ vật và asset

Lược đồ cảnh đã hỗ trợ `FurnitureItem` với hộp định hướng, category, asset và confidence. Trình chỉnh sửa
có thể di chuyển, xoay, xóa và lưu các đồ vật đã có trong JSON. Bộ phát hiện 3D và ghép asset tự động chưa
được triển khai; cảnh PLY trong T07 có thể hợp lệ nhưng không được quảng cáo là đã nhận diện đồ vật.

## 4.7 Bước 7: xuất file

Các exporter dùng cùng một đối tượng `Scene` và kế thừa `SceneExporter` theo mẫu Template Method (lớp cha
kiểm tra cảnh và ghi file, lớp con cài `render`): `JsonExporter` ghi `layout.json`, exporter mặt bằng ghi SVG
và PNG, `GltfExporter` ghi GLB. GLB tạo node riêng cho sàn, tường và đồ vật. Quy đổi Z-up của hệ phòng
sang Y-up của glTF chỉ thực hiện trong exporter; editor thực hiện phép đổi tương ứng trong `layout.js`.

## 4.8 Web local và trình chỉnh sửa

`office3d.web` dùng `ThreadingHTTPServer`, `sqlite3` và thư viện chuẩn để tạo job, lưu metadata, nhận
multipart upload và phục vụ `editor/dist`. Mã chia bốn module: `uploads.py` (quy tắc file tải lên),
`store.py` (`JobStore`), `app.py` (`WebApplication` điều phối job) và `server.py` (HTTP). SQLite có bảng `jobs` và `job_files`; bảng file tham chiếu
`jobs.id` bằng khóa ngoại `ON DELETE CASCADE`. Mỗi job có thư mục riêng; tên file được làm sạch, extension
và kích thước được kiểm tra trước khi ghi. API có health check, endpoint tạo job, upload, trạng thái và tải
artifact. PLY đã ở mét gọi pipeline mặt bằng thật; video/ảnh được lưu với trạng thái `requires_gpu` kèm
hướng dẫn Colab/Kaggle, không gắn cảnh mẫu vào job đó.

Editor dùng `layout.js` để parse/serialize schema 0.1 và đổi tọa độ; `scene-view.js` dựng sàn, tường, cửa
và hộp đồ vật bằng three.js; `viewport.js` giữ camera, raycasting và TransformControls; `api.js`,
`files.js`, `panels.js`, `pipeline-status.js` lo gọi API, hàng đợi file, bảng thông tin và tiến trình;
`main.js` nối các module với sự kiện giao diện. Màn hình web có intake, tiến trình năm bước, khu kết quả và trình mô phỏng responsive.

## 4.9 Giao diện dòng lệnh

| Lệnh | Việc |
| --- | --- |
| `office3d frames` | Bước 1: tách khung hình từ video. |
| `office3d markers` | Sinh marker ArUco để in. |
| `office3d reconstruct` | Bước 2: MapAnything, cần GPU và extra `recon`. |
| `office3d align` | Bước 3: quy về mét và căn trục. |
| `office3d build` | Bước 4–7 từ `points_metric.ply`. |
| `office3d synth` | Sinh phòng tổng hợp có đáp án. |
| `office3d evaluate` | So sánh layout với ground truth. |
| `office3d check` | Kiểm tra schema `layout.json`. |
| `python -m office3d.web` | Chạy API local và phục vụ editor build. |

## 4.10 Quy ước mã nguồn

Tên module, lớp, hàm và biến dùng tiếng Anh; docstring/chú thích ngắn bằng tiếng Việt. Dòng tối đa 100 ký
tự. API không nối chuỗi shell từ input; mọi đường dẫn được chuẩn hóa trong thư mục job. Dữ liệu upload,
SQLite và artifact nằm ngoài source. Các lớp xử lý thay thế được qua giao diện chiến lược thay vì hàm rời.
