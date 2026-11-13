# Chạy các bước cần GPU trên Google Colab

Chỉ bước 2 (MapAnything) và 5a (phân vùng ảnh) cần GPU. Notebook chỉ là lớp vỏ gọi code trong `src/office3d`;
không viết logic trong notebook.

## Chuẩn bị một lần

1. **GitHub token.** Repo đang để private. Tạo fine-grained token tại GitHub → Settings → Developer settings,
   chỉ cho repo `project-oop`, quyền *Contents: Read-only*. Trong Colab, mở biểu tượng chìa khoá
   (Secrets) bên trái, thêm secret tên `GITHUB_TOKEN`, bật quyền truy cập cho notebook.
   Không dán token vào ô code.
2. **Thư mục Drive.** Tạo `MyDrive/office3d/scenes/`. Trọng số mô hình được lưu ở `MyDrive/office3d/hf_cache`
   để không tải lại mỗi phiên.

## Chạy

1. Mở `notebooks/01_reconstruct_colab.ipynb` trong Colab (File → Open notebook → GitHub, hoặc tải lên).
2. Runtime → Change runtime type → **T4 GPU**.
3. Sửa `SCENE_NAME` cho đúng thư mục cảnh, rồi chạy lần lượt từng ô.
4. Ô MapAnything in ra số ảnh, thời gian, VRAM đỉnh. Chép kết quả vào `docs/report/experiments.md`.

Bắt đầu với `N_IMAGES = 50`, rồi tăng 100, 150, 200 cho đến khi hết bộ nhớ. Số ảnh lớn nhất chạy được
trên T4 quyết định cách quay các phòng tiếp theo.

## Khi gặp lỗi

| Lỗi | Cách xử lý |
| --- | --- |
| `CUDA out of memory` | Giảm `N_IMAGES`; giữ `minibatch_size=1`; Runtime → Restart rồi chạy lại |
| Không cấp được GPU | Chờ vài giờ, hoặc chạy cùng notebook trên Kaggle Notebooks (cũng có GPU miễn phí, có hạn mức theo tuần) |
| `git clone` báo 403 hoặc hỏi mật khẩu | Kiểm tra secret `GITHUB_TOKEN` đã bật cho notebook và token còn hạn |
| Phiên bị ngắt giữa chừng | Chạy lại từ đầu: các bước đã có kết quả trên Drive sẽ được bỏ qua |
| Xung đột phiên bản OpenCV | MapAnything ghim `opencv-python-headless==4.10.0.84`; đừng cài thêm bản OpenCV khác |

## Mang kết quả về laptop

Tải `recon/`, `points_metric.ply`, `to_room.json` từ Drive về `data/scenes/<tên-phòng>/`, rồi:

```bash
uv run office3d build data/scenes/<tên-phòng>
uv run office3d evaluate data/scenes/<tên-phòng>/layout.json data/scenes/<tên-phòng>/ground_truth.json
```
