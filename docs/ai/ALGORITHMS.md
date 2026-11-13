# Thuật toán và phần tính toán

File này tách rõ phần do con người nghĩ ra với phần do agent đề xuất, phục vụ báo cáo và buổi bảo vệ.

## Thuật toán do con người đưa

Khi Nguyễn Minh Hoàng hoặc Chu Đức Chính đưa một thuật toán hay một phần tính toán (công thức, bảng tính tay,
ảnh chụp giấy nháp), PM ghi vào đây **trước khi** cài, cài đúng như mô tả, rồi điền cột "Cài ở".
Thấy chỗ sai hoặc thiếu thì PM hỏi lại, không tự sửa.

Mẫu:

```
## A-<số> · <tên>
- Người đưa: <tên>, ngày <dd/mm/yyyy>
- Bài toán: <bước nào trong pipeline, đầu vào, đầu ra>
- Mô tả / công thức: <nguyên văn hoặc tóm tắt đã được người đưa xác nhận>
- Phần tính tay / ví dụ số: <dữ liệu và kết quả người đưa đã tính, dùng làm ca kiểm thử>
- Cài ở: <file, lớp, commit, PR>
- Kiểm thử: <tên test; so với ví dụ số ở trên>
- Ghi chú của PM: <điểm đã hỏi lại, giả định>
```

Chưa có mục nào.

## Thuật toán do agent đề xuất

Các thuật toán dưới đây do agent đề xuất theo tài liệu chuẩn. Con người có thể thay thế bằng thuật toán
của mình; nhờ mẫu Strategy, bản của con người được cài thành một lớp mới và so sánh với bản dưới đây.

| Mã | Thuật toán | Bước | Nguồn | Cài ở | Đề xuất bởi |
| --- | --- | --- | --- | --- | --- |
| P-01 | Phép đồng dạng bình phương tối thiểu (Umeyama 1991) | 3 | Umeyama, IEEE TPAMI 1991 | `core/geometry.py` `Similarity.estimate` | Claude Opus 5.5 |
| P-02 | Khớp mặt phẳng bằng SVD | 3, 4 | Đại số tuyến tính chuẩn | `core/geometry.py` `Plane.from_points` | Claude Opus 5.5 |
| P-03 | Độ nét ảnh bằng phương sai Laplacian | 1 | Pech-Pacheco et al., ICPR 2000 | `capture/frames.py` `sharpness` | Claude Opus 5.5 |
| P-04 | Bố cục mốc: hộp bao bỏ 0,5 % điểm mỗi đầu | 4 | Mốc so sánh đơn giản | `layout/base.py` `AxisAlignedBoxLayoutEstimator` | Claude Opus 5.5 |
| P-05 | Ghép đồ vật tham lam theo khoảng cách để đánh giá | đánh giá | Chuẩn trong đánh giá phát hiện | `evaluate.py` `compare_objects` | Claude Opus 5.5 |
| P-06 | Tỉ lệ từ marker ArUco: nâng góc lên 3D bằng độ sâu, lọc MAD, trung vị | 3 | Docstring PM; cách cắt ảnh đọc từ mã MapAnything | `scale/aruco.py` `ArucoScaleEstimator` (PR #1) | Claude Opus 5.5 (fork) |
| P-07 | RANSAC mặt phẳng lấy mẫu cục bộ, khớp lại bằng SVD | 3, 4 | Fischler & Bolles 1981 | `core/ransac.py` `PlaneRansac` (PR #4) | Claude Opus 5.5 (fork) |
| P-08 | Căn trục Manhattan: hướng chính của pháp tuyến, trung bình vòng 4φ | 3 | Giả thiết Manhattan | `scale/manhattan.py` `ManhattanAligner` (PR #4) | Claude Opus 5.5 (fork) |
| P-09 | Bố cục: RANSAC tường trên dải sát trần, lưới ô phủ sàn/trần ra đa giác | 4 | Đề xuất của agent | `layout/plane_fit.py` `PlaneFitLayoutEstimator` (PR #4) | Claude Opus 5.5 (fork) |
| P-10 | Điểm trong đa giác (tia), va chạm hình chữ nhật xoay (định lý trục tách) | 8 | Hình học tính toán chuẩn | `editor/src/geometry2d.js` (T03) | Codex gpt-6-luna |
