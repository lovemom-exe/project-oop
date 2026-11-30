# Đặc tả `layout.json`, lược đồ 0.1

`layout.json` là hợp đồng giữa pipeline Python và trình chỉnh sửa JavaScript.
Nguồn sự thật là `src/office3d/core/scene.py`; file này mô tả lại cho người đọc.

Đổi lược đồ phải: tăng `SCHEMA_VERSION` ở cả `core/scene.py` và `editor/src/layout.js`,
cập nhật file này, và được cả hai thành viên duyệt trong pull request.

## Ví dụ

```json
{
  "version": "0.1",
  "units": "meter",
  "up_axis": "z",
  "room": {
    "height": 2.7,
    "floor_polygon": [[0, 0], [5.2, 0], [5.2, 3.8], [0, 3.8]],
    "walls": [
      {"id": "w0", "start": [0, 0], "end": [5.2, 0], "thickness": 0.1}
    ],
    "openings": [
      {"id": "d0", "type": "door", "wall": "w0", "offset": 1.1, "width": 0.9, "height": 2.05, "sill": 0.0}
    ]
  },
  "objects": [
    {"id": "o0", "category": "desk", "center": [1.4, 0.6, 0.375], "size": [1.4, 0.7, 0.75],
     "yaw_deg": 90, "asset": "desk_01.glb", "confidence": 0.82}
  ],
  "provenance": {"layout": "axis_aligned_box", "scale_factor": 1.037}
}
```

## Trường

| Đường dẫn | Kiểu | Đơn vị | Ý nghĩa |
| --- | --- | --- | --- |
| `version` | chuỗi | | Phải bằng `"0.1"` |
| `units` | chuỗi | | Luôn `"meter"` |
| `up_axis` | chuỗi | | Luôn `"z"` |
| `room.height` | số > 0 | m | Chiều cao trần |
| `room.floor_polygon` | mảng `[x, y]`, ít nhất 3 đỉnh | m | Đa giác sàn, ngược chiều kim đồng hồ |
| `room.walls[].id` | chuỗi, duy nhất | | `w0`, `w1`, ... theo thứ tự cạnh đa giác |
| `room.walls[].start`, `end` | `[x, y]` | m | Hai đầu tường; phía trong phòng nằm bên trái |
| `room.walls[].thickness` | số | m | Độ dày, mặc định 0.1; tường dày ra phía ngoài |
| `room.openings[].type` | `"door"` hoặc `"window"` | | |
| `room.openings[].wall` | chuỗi | | Id của tường chứa cửa |
| `room.openings[].offset` | số ≥ 0 | m | Khoảng cách từ `start` của tường đến mép cửa |
| `room.openings[].width`, `height` | số | m | |
| `room.openings[].sill` | số | m | Độ cao mép dưới; cửa ra vào là 0 |
| `objects[].id` | chuỗi, duy nhất | | |
| `objects[].category` | chuỗi | | Tiếng Anh, chữ thường: `desk`, `chair`, `cabinet`, ... |
| `objects[].center` | `[x, y, z]` | m | Tâm hộp; đồ đặt trên sàn có z = cao / 2 |
| `objects[].size` | `[dài, rộng, cao]` | m | Dài theo trục x cục bộ, rộng theo y cục bộ |
| `objects[].yaw_deg` | số | độ | Góc xoay quanh trục z, ngược chiều kim đồng hồ |
| `objects[].asset` | chuỗi hoặc `null` | | Đường dẫn file `.glb` tương đối với thư mục asset; `null` thì vẽ hộp |
| `objects[].confidence` | số trong [0, 1] | | Độ tin cậy của bộ phát hiện; vật thêm tay là 1 |
| `provenance` | object | | Thông tin tự do: thuật toán, tỉ lệ, thời điểm tạo |

## Ràng buộc được kiểm tra

`Scene.from_dict` và `JsonExporter` báo `LayoutError` khi:

- phiên bản, đơn vị hoặc trục lên không đúng;
- chiều cao phòng không dương, hoặc đa giác sàn ít hơn 3 đỉnh;
- id tường, id cửa hoặc id đồ vật bị trùng;
- cửa gắn vào tường không tồn tại, hoặc vượt ra ngoài chiều dài tường;
- độ tin cậy nằm ngoài [0, 1];
- kích thước hộp không dương (`OrientedBox` báo `ValueError`).

Kiểm tra một file bằng `uv run office3d check <layout.json>`.
