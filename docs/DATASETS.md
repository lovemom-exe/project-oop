# Dữ liệu kiểm thử mặt bằng

## BundleFusion office3

Nguồn chính thức: https://graphics.stanford.edu/projects/bundlefusion/
Giấy phép dữ liệu: CC BY-NC-SA 4.0, dùng làm benchmark đồ án, ghi nguồn tác giả.
Không gộp dữ liệu này vào wheel hoặc commit git. Giấy phép model là vấn đề riêng;
đường chạy chính dùng `facebook/map-anything-apache`.

```bash
.venv/bin/office3d download-data data/raw/bundlefusion --sample --max-images 30
```

Gói mẫu dùng HTTP Range để lấy 30 ảnh màu trải đều và toàn bộ 6362095 đỉnh 3D,
không tải depth hoặc mặt tam giác chưa cần cho mặt bằng. Đầu ra là
`office3_rgb30.zip`, `office3_points.ply` và `sources-sample.json`. Mọi ảnh được kiểm
CRC nguồn; point cloud giữ nguyên các bản ghi đỉnh, chỉ bỏ phần face và sửa header.
Manifest ghi tên ảnh gốc, số đỉnh, dải byte nguồn [đầu, cuối-không-bao-gồm], size/hash.
Đây là dữ liệu dẫn xuất, không phải bản sao đầy đủ của ZIP/mesh gốc.

Nếu cần nguyên bộ RGB-D/mesh, bỏ `--sample`. Hai file nguồn đầy đủ:

- `office3.zip`: 480464454 byte, RGB/depth/pose/calibration.
- `office3.ply`: 265565377 byte, mesh tái tạo tham chiếu.

`sources.json` (bản đầy đủ) hoặc `sources-sample.json` lưu URL, kích thước và SHA-256 tính sau tải, ZIP được kiểm CRC.
Nguồn không công bố SHA-256 nên hash này phục vụ tái lập, không phải checksum từ tác giả.

Mỗi ảnh màu là `frame-XXXXXX.color.jpg`; depth là `*.depth.png`, đơn vị mm;
pose là cam2world. `SceneInputPreparer` chỉ lấy ảnh màu trải đều chuỗi, lưu ánh xạ
trong `input_manifest.json`. Giữ depth/pose/mesh riêng để đối chiếu RGB-only.
Không coi mesh tái tạo là ground truth mặt bằng đo đạc.

Sau khi hoàn thiện khung, chạy nhánh PLY theo [FLOORPLAN.md](FLOORPLAN.md) trước.
Nhánh RGB chạy notebook GPU, mang ZIP kết quả về và giữ nguyên cấu trúc thư mục.

## Dữ liệu đánh giá tiếp theo

- [Structured3D](https://github.com/bertjiazheng/Structured3D): ảnh phối cảnh,
  depth và nhãn cấu trúc để suy ra mặt bằng đáp án; phải xin quyền truy cập.
  `layout.json` của Structured3D không phải schema office3d, cần chuyển đổi.
- [TUM RGB-D freiburg1_room](https://cvg.cit.tum.de/data/datasets/rgbd-dataset/download):
  RGB/depth và quỹ đạo camera tham chiếu; phù hợp kiểm tra tái tạo, không có đa giác
  mặt bằng chuẩn. Giấy phép [CC BY 4.0](https://cvg.cit.tum.de/data/datasets/rgbd-dataset).

Chưa tải hai bộ này trong T06. Không cần tải cả kho dữ liệu để chạy lần đầu.
