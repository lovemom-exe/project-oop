# Chạy trên Google Colab

Notebook: [01_reconstruct_colab.ipynb](../notebooks/01_reconstruct_colab.ipynb).
Notebook gọi cùng `NotebookJob` như Kaggle; không có thuật toán riêng trong notebook.

1. Build `uv build --wheel` từ working tree chứa T06.
2. Chép wheel và `office3_rgb30.zip` (hoặc video/thư mục RGB/PLY) lên `MyDrive/office3d/`.
3. Upload notebook lên Colab. Runtime → Change runtime type → GPU cho đầu vào RGB/video.
4. Mount Drive trong notebook, sửa INPUT_PATH và WHEEL_PATH, SCENE_NAME.
5. Chạy lần lượt các ô. Mặc định 30 ảnh, checkpoint `facebook/map-anything-apache`.
6. Xem SVG và tải `<SCENE_NAME>_recon.zip`, hoặc lấy trực tiếp trong Drive.

Đầu ra lưu trong `MyDrive/office3d/scenes/<SCENE_NAME>/`. Chạy lại cùng cấu hình dùng lại
kết quả tái tạo; đổi cấu hình thì FORCE=True hoặc dùng tên cảnh khác.
Nếu bước tái tạo hoặc căn trục của lượt FORCE=True bị ngắt, đặt FORCE=False để tiếp
tục bước chưa hoàn tất sau khi ảnh đã chuẩn bị xong.
Thay ảnh trong thư mục con cũng làm cache không còn hợp lệ; số liệu suy luận gốc
được giữ khi đọc checkpoint. Chi tiết: [FLOORPLAN.md](FLOORPLAN.md).
PLY chỉ cần CPU, cài dependency lõi. EXPORT_GLB=True xuất thêm mô hình 3D cùng Scene.
Tỉ lệ từ model chưa được kiểm chứng; chưa triển khai detector đồ vật.

Wheel là cách chính, không cần token. Cách phụ từ repo private: secret GITHUB_TOKEN,
Contents: Read-only, INSTALL_METHOD="github", GIT_REF đúng nhánh đã duyệt.
Không dán token vào ô code. MapAnything ghim opencv-python-headless==4.10.0.84;
không cài thêm OpenCV khác. Mất VRAM: giảm N_IMAGES, khởi động lại runtime rồi chạy lại.

Theo [FAQ chính thức](https://research.google.com/colaboratory/faq.html), GPU và quota
thay đổi, không được đảm bảo; runtime miễn phí có thể chạy tối đa 12 giờ tuỳ tình trạng
và cách sử dụng. Không dùng thời gian này như cam kết cho một lượt suy luận.

Nguồn dữ liệu và giấy phép: [DATASETS.md](DATASETS.md).
Cách chạy phần CPU và xuất mặt bằng: [FLOORPLAN.md](FLOORPLAN.md).
Chưa chạy notebook trên dịch vụ Colab trong T06.
