# Chương 5. Thực nghiệm và đánh giá

Mọi số liệu trong chương lấy từ [experiments.md](experiments.md).

## 5.1 Dữ liệu

| Cảnh | Loại | Kích thước thật (m) | Số ảnh | Ghi chú |
| --- | --- | --- | --- | --- |
| `synth` | Tổng hợp, seed 0 | 5,20 × 3,80 × 2,70 | — | 6 đồ vật, nhiễu Gauss σ = 5 mm |
| Phòng 1 | Thật | > TODO | > TODO | |
| Phòng 2 | Thật | > TODO | > TODO | |

## 5.2 Độ đo

- Sai số tương đối kích thước phòng theo từng chiều: |ước lượng − đáp án| / đáp án.
- Đồ vật: ghép tham lam theo cặp cùng loại gần nhất (tâm cách nhau ≤ 0,5 m trên mặt sàn);
  recall, precision, sai số tâm và sai số kích thước trung bình (`office3d.evaluate`).
- Tài nguyên: thời gian chạy và VRAM đỉnh của bước 2 theo số ảnh.

## 5.3 Kết quả trên phòng tổng hợp

Mốc so sánh hộp bao (`AxisAlignedBoxLayoutEstimator`), ngày 13/11/2026:

| Chiều | Ước lượng (m) | Đáp án (m) | Sai số |
| --- | --- | --- | --- |
| x | 5,216 | 5,200 | 0,31 % |
| y | 3,817 | 3,800 | 0,46 % |
| cao | 2,719 | 2,700 | 0,71 % |

> TODO: thêm `PlaneFitLayoutEstimator` và bộ phát hiện đồ vật khi có; thử phòng chữ L.

## 5.4 Kết quả trên phòng thật

> TODO (A): bảng sai số kích thước phòng so với thước dây; so sánh tỉ lệ từ marker và tỉ lệ MapAnything
> tự dự đoán; ảnh chụp trình chỉnh sửa.

## 5.5 Tài nguyên tính toán

> TODO (A): bảng số ảnh × thời gian × VRAM trên Colab T4.

## 5.6 So sánh với SpatialLM (nếu giảng viên đồng ý)

> TODO: chạy SpatialLM trên cùng `points_metric.ply`, so bố cục và đồ vật với kết quả của nhóm.

## 5.7 Phân tích lỗi

> TODO: các trường hợp sai điển hình (tường trắng, ghế bị che, phản chiếu) kèm hình.
