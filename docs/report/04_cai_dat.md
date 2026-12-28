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
`PlaneRansac` có seed để kiểm thử tái lập. `ArucoScaleEstimator` lấy trung vị các ước lượng tỉ lệ từ
những lần quan sát marker hợp lệ. Kiểm thử tổng hợp bao gồm góc nhìn xấu, độ sâu thiếu và
trường hợp không tìm thấy marker. Cần thêm số đo thước dây để kiểm chứng trên phòng thật.

## 4.5 Bước 4: bố cục phòng

`PlaneFitLayoutEstimator` lọc các mặt phẳng Manhattan, giao các biên tường và dựng đa giác sàn. Nó xử lý
phòng chữ nhật và chữ L; chiều cao lấy từ mặt phẳng trần hoặc biên z sau khi loại ngoại lai. Hộp bao
`AxisAlignedBoxLayoutEstimator` được giữ làm mốc đơn giản. Kết quả là `Room` với `Wall` và `Opening`, sau
đó được kiểm tra bởi `Scene.validate`.

## 4.6 Bước 5–6: đồ vật và asset

Lược đồ cảnh đã hỗ trợ `FurnitureItem` với hộp định hướng, category, asset và confidence. Trình chỉnh sửa
có thể di chuyển, xoay, xóa và lưu các đồ vật đã có trong JSON. Home Planner còn cho phép thêm, nhân bản và đổi kích thước đồ vật.
`CategoryAssetMatcher` tra tệp mô hình theo loại đã gán và giữ giá trị cũ khi thiếu ánh xạ.
`MaskLiftingDetector` chưa triển khai phần phát hiện. Các vật thể có màu trong bản quét PLY
vẫn là điểm quan sát. Chỉ những đồ vật đã có bản ghi trong cảnh mới chỉnh sửa riêng được.

## 4.7 Bước 7: xuất file

Các exporter dùng cùng một đối tượng `Scene` và kế thừa `SceneExporter` theo mẫu Template Method (lớp cha
kiểm tra cảnh và ghi file, lớp con cài `render`): `JsonExporter` ghi `layout.json`, exporter mặt bằng ghi SVG
và PNG, `GltfExporter` ghi GLB. GLB tạo node riêng cho sàn, tường và đồ vật. Quy đổi Z-up của hệ phòng
sang Y-up của glTF chỉ thực hiện trong exporter; editor thực hiện phép đổi tương ứng trong `layout.js`.

## 4.8 Web local và trình chỉnh sửa

### Hai cách khởi chạy

Từ thư mục gốc, với môi trường và phụ thuộc của dự án đã cài, mỗi cặp lệnh dưới đây chạy
trong một cửa sổ dòng lệnh riêng. Cả hai máy chủ chỉ lắng nghe trên máy đang dùng.

```bash
(cd editor && npm run build)
.venv/bin/python -m office3d.web --host 127.0.0.1 --port 18735 --data-dir outputs/web-demo
```

```bash
(cd editor && npm run build:studio)
.venv/bin/python -m http.server 18736 --bind 127.0.0.1 --directory outputs/production/studio
```

Hai bản dùng chung `editor/index.html` và `explore.js`. Bản cục bộ ở cổng 18735 phục vụ
`editor/dist` và có Studio tại `/src/studio.html`. Bản tĩnh ở cổng 18736 có Home Planner
tại `/src/planner/index.html`. Bản tĩnh xử lý PLY và tạo tệp
trong trình duyệt qua `web-scan.js`, `web-job.js` và `web-plan.js`. Hai đường xử lý hình học
được đánh giá riêng để tránh gán số liệu của JavaScript cho Python.

### Tiếp nhận và lưu dữ liệu

`server.py` dùng `ThreadingHTTPServer`. `WebApplication` điều phối yêu cầu và `JobStore` lưu
thông tin phiên bằng SQLite. `uploads.py` chuẩn hóa tên tệp. Ứng dụng kiểm tra phần mở rộng,
giới hạn mặc định 512 MiB cho tổng tệp và chỉ nhận nhiều tệp cùng lúc khi chúng đều là ảnh.
`plans.py` giới hạn dữ liệu layout ở 8 MiB. Tệp của mỗi phiên nằm trong một thư mục riêng.

`GET /api/health` trả tình trạng dịch vụ. `POST /api/jobs` tạo cảnh mẫu hoặc nhận tệp tải lên.
PLY theo mét đi qua bước căn trục và dựng mặt bằng. JSON hoặc ZIP kết quả có `layout.json`
được kiểm tra trước khi tạo lại bản vẽ. Video, ảnh hoặc ZIP ảnh chuyển sang `requires_gpu`.
API hướng dẫn dùng Colab hoặc Kaggle. Studio có nút lấy notebook Kaggle và nhập lại kết quả.

### Đồng bộ giao diện với cảnh

`explore-job.js` chọn API hoặc bộ xử lý trong trình duyệt theo bản build. `plan-preview.js`
dựng bản xem SVG từ hình học của cảnh. Khi người dùng chọn 3D, `room-view.js` tải khung nhìn
chỉ đọc, ẩn tường chắn trước camera và giữ nguyên dữ liệu xuất.

`layout.js` đọc và ghi lược đồ 0.1. `viewport.js` đồng bộ lựa chọn bằng mã hoặc thao tác trên
mô hình. `interaction.js` dùng chung cho danh sách và trình đơn xuất tệp. `planner/objects.js`
kiểm tra kích thước, độ cao và chân đồ vật trước khi nhận thay đổi. `sheet.js` xử lý bàn phím
trên bản vẽ. `print.js` chọn tỉ lệ vừa vùng in A4 dựa vào số điểm ảnh trên mỗi mét của SVG.
Khi in giấy, người dùng chọn 100% rồi kiểm tra lại thước tỉ lệ trên hình.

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
