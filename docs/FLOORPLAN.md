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
Số đo từ MapAnything là dự đoán. Nếu ảnh có marker ArUco đã đo, thay lệnh `align` bằng

```bash
.venv/bin/office3d align data/scenes/phong1 --scale aruco --marker-side-m 0.15 --aligner manhattan
```

Kích thước cạnh phải là số đo thực của ô đen, tính bằng mét. Bộ ước lượng bù thu phóng
và cắt giữa ảnh của MapAnything, nội suy độ sâu ở bốn góc, nâng sang 3D và so bốn cạnh.
Loại quan sát thiếu độ sâu hoặc có tỉ số cạnh dài nhất trên cạnh ngắn nhất vượt 1,10.
Tỉ lệ cuối là trung vị, với ít nhất ba quan sát và độ lệch chuẩn tương đối tối đa 5%.
Sai số tỉ lệ tuyệt đối vẫn cần kiểm tra bằng một kích thước độc lập.

## Đọc và kiểm tra bản vẽ

- Mã w0, w1… trên SVG và PNG cùng thứ tự với `room.walls`. Đường dóng tính từ mặt trong.
  Độ dày mặc định 10 cm chỉ để biểu diễn, không phải phép đo vật liệu.
  Diện tích tính trên đa giác, không lấy tích hai cạnh hộp bao khi phòng lõm.
  Thước dưới hình vẫn dùng được khi phóng hoặc in theo tỉ lệ đồng đều.
- Chọn **Tải xuống → In A4 / Lưu PDF**. Web lấy tỉ lệ từ SVG và tự chọn mẫu số để vừa
  khổ giấy. Chọn A4 dọc, in 100%, tắt tuỳ chọn vừa trang và đầu/chân trang của trình duyệt.
  Ví dụ ở tỉ lệ 1:50, đoạn thước 1 m trên bản vẽ phải dài 20 mm trên giấy.
- Với PLY, web nhận mặc định Z dương. Đổi trục ở bảng nhập nếu biết dữ liệu dùng Y dương.
  Căn trục giữ hướng trọng lực đã cho. Khi chỉ có hướng camera, chỉ gộp các pháp tuyến ngang
  cách pháp tuyến chính tối đa 3 độ. Điểm gốc sàn lấy theo đỉnh mật độ trong dải thấp.
- `provenance.wall_coverage` ước lượng phần tường có điểm trong lần khớp gốc. Chia cạnh thành
  đoạn tối đa 25 cm, xét các điểm cách tường tối đa 5 cm từ 10% đến 90% chiều cao phòng.
  Đoạn được tính khi có ít nhất hai điểm ở mỗi dải trong ít nhất hai trên ba dải cao.
  Dưới 60%, tường được tô cam trên SVG và PNG, web liệt kê mã tường. Đây là dấu hiệu cần xem lại, không phải xác suất tường đúng.
- Hiệu chỉnh trên web tạo bản xuất mới, không thay PLY hay checkpoint gốc. Một cạnh làm
  chuẩn để nhân đồng đều toàn cảnh, một cạnh khác dùng để tính sai số tuyệt đối chia số đo tay.
  Kết quả lưu trong `provenance.wall_reference` và `provenance.wall_check`. Không tự đánh dấu
  toàn phòng đã kiểm chứng sau khi so một cạnh. SVG giữ chữ tiếng Việt, PNG dùng nhãn ASCII.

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
