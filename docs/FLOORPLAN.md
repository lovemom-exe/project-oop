# Mặt bằng 2D trước, mô hình 3D sau

Dùng chung `Scene` và `layout.json` schema 0.1. SVG/PNG là hình chiếu từ trên xuống,
không phải lát cắt tại một độ cao. Phòng chưa có detector sẽ có `objects: []` và
`provenance.objects_status = "not_detected"`; không sinh đồ vật giả để trình diễn.

## Thử ngay bằng dữ liệu tổng hợp

```bash
.venv/bin/office3d synth data/scenes/synth
.venv/bin/office3d build data/scenes/synth --layout plane --formats 2d
.venv/bin/office3d check data/scenes/synth/layout.json
```

Mở `floorplan.svg` hoặc `floorplan.png` trong thư mục cảnh. Số trên cạnh là mét.
JSON vẫn chứa chiều cao phòng, tường, cửa và hộp đồ vật để dùng tiếp cho 3D.

## Nhập PLY

```bash
.venv/bin/office3d floorplan data/scenes/office3 \
  --input data/raw/bundlefusion/office3_points.ply --glb
```

Đầu ra: `points_metric.ply`, `to_room.json`, `layout.json`, `floorplan.svg`,
`floorplan.png`, và `scene.glb` khi có `--glb`.

- `--up 0 0 1`: chỉ dùng khi đã biết trục z đầu vào hướng lên. Không áp dụng máy móc
  cho mọi bộ dữ liệu. Khi có camera OpenCV, bộ căn trục có thể lấy hướng -y camera.
- `--scale-factor 0.001`: đầu vào là milimét. Mặc định là 1, tức giả thiết đầu vào đã là mét.
- `--aligner identity`: chỉ dùng với đám mây đã căn hệ phòng.
- `--pixels-per-meter 120`: thay độ phân giải ảnh; kích thước tối đa 4096 px mỗi cạnh.

Không có gợi ý up: bộ căn trục chọn pháp tuyến mặt phẳng lớn nhất, hướng thành phần
lớn nhất về dương. Quy tắc có seed nhưng không thể phân biệt tuyệt đối sàn/trần;
phải kiểm tra bằng mặt bằng và `to_room.json` trên dữ liệu thật.

## Từ ảnh hoặc video

Dùng notebook [Kaggle](../notebooks/02_reconstruct_kaggle.ipynb) hoặc
[Colab](../notebooks/01_reconstruct_colab.ipynb). Notebook gọi `NotebookJob`, không
cài lại thuật toán. Nhập video, thư mục RGB hoặc ZIP BundleFusion; chỉ chọn ảnh màu.
Kết quả được lưu từng bước, chạy lại cùng cấu hình sẽ không suy luận lại.

Cache thư mục RGB kiểm tra danh sách ảnh màu, kích thước và thời điểm sửa từng ảnh,
kể cả trong thư mục con. Thay ảnh hoặc cấu hình thì dùng `FORCE=True` hoặc tên cảnh mới.
Hai dấu `.reconstruction.pending` và `.alignment.pending` ghi nhận bước bị ngắt;
lần chạy tiếp theo tính lại bước đó và các bước phụ thuộc, giữ bước đã hoàn tất.
Không xoá các dấu này bằng tay để ép dùng cache. Lượt chạy lại giữ thời gian suy luận
và VRAM gốc; `reconstruction_load_seconds` ghi riêng thời gian đọc checkpoint.
Cache từ bản notebook cũ thiếu thông tin nhận diện đầu vào cần tạo lại bằng `FORCE=True`.

Đường chạy tương đương trên máy có GPU và extra `recon`:

```bash
.venv/bin/office3d reconstruct data/scenes/phong1 --max-images 30
.venv/bin/office3d align data/scenes/phong1 --scale model --aligner manhattan
.venv/bin/office3d build data/scenes/phong1 --layout plane --formats 2d
```

Đặt video trong thư mục cảnh hoặc RGB trong `frames/` trước lệnh đầu tiên.
Số đo từ MapAnything là dự đoán, chưa phải số đo đã kiểm chứng. ArUco chưa triển khai;
đối chiếu với vật chuẩn/số đo tay trước khi báo sai số mét trên phòng thật.

## Xuất lại từ layout có đồ vật

```bash
.venv/bin/office3d floorplan outputs/plan --layout-json path/to/layout.json --glb
```

Cả 2D và GLB dùng đúng tâm, kích thước, góc xoay của từng vật. Có thể mở JSON bằng
editor hiện tại để di chuyển/xoay/xoá và lưu. Nhận diện/thêm đồ tự động thuộc giai đoạn sau.

## Thuật toán và giới hạn

- RANSAC NumPy theo lô trên tối đa 10000 điểm để tìm pháp tuyến chính và căn Manhattan.
- Ảnh mật độ của sàn/trần và phần cao của tường tìm topology. Gom cạnh ngắn rồi
  giao các đường ngang/dọc, khớp lại toạ độ bằng mật độ điểm tường. Mặc định bỏ đặc
  trưng biên nhỏ hơn 0.3 m để giảm gờ/nhiễu; góc lõm lớn như phòng chữ L được giữ.
- Dùng tối đa 150000 điểm cho layout, raster tối đa khoảng 2048 ô mỗi cạnh.
- Phòng chữ nhật và chữ L có kiểm thử nhiễu 5 mm, đồ đạc và 5 seed.
- Một phòng mỗi cảnh, giả thiết tường Manhattan. Biên thiếu quan sát, kính, tường xiên,
  hoặc hành lang nối sang phòng khác có thể làm đường bao sai. Kết quả không tự bù
  những tường/cửa chưa được quan sát. Chiều cao ước lượng từ các dải điểm thấp/cao;
  thiếu trần thì không có bảo đảm về chiều cao.

Khi dùng dữ liệu thật, kiểm tra số cạnh, hướng lên, đường bao và kích thước trước;
không dùng kiểm thử tổng hợp để tuyên bố đã đạt độ chính xác trên dữ liệu thật.
