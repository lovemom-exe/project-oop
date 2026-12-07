# Chạy trên Kaggle

1. Upload `notebooks/02_reconstruct_kaggle.ipynb` thành notebook.
2. Build wheel từ working tree chứa T06: `uv build --wheel`.
3. Tạo Dataset riêng tư chứa wheel trong `dist/` và `data/raw/bundlefusion/office3_rgb30.zip`.
   Có thể dùng video hoặc thư mục RGB riêng thay ZIP.
4. Add Input cho dataset; Settings bật Internet và GPU nếu chạy MapAnything.
5. Sửa INPUT_PATH theo đường dẫn Kaggle thực tế; WHEEL_PATH có thể để trống nếu chỉ có
   một wheel trong inputs. N_IMAGES=30 là cấu hình thử ban đầu, chưa đo VRAM thật.
6. Chạy lần lượt các ô. SVG/PNG xuất trong `/kaggle/working/scenes/<SCENE_NAME>/`.
7. Tải `<SCENE_NAME>_recon.zip` trong `/kaggle/working/scenes/` về laptop.
   ZIP có ảnh đã chọn, camera/độ sâu/điểm, hệ phòng, JSON, SVG/PNG và GLB tuỳ chọn.

PLY không cần model/GPU; notebook chỉ cài dependency lõi trong chế độ này.
MapAnything dùng checkpoint `facebook/map-anything-apache`; đây là suy luận, không huấn luyện.
Hiện chỉ dùng một GPU, dù runtime có thể có hai GPU. Nếu hết VRAM, giảm số ảnh và chạy
với FORCE=True hoặc SCENE_NAME mới. Không giả định đổi N_IMAGES là tiếp tục được cache cũ.
Nếu bước tái tạo hoặc căn trục của lượt FORCE=True bị ngắt, đặt lại FORCE=False để
tiếp tục các bước còn thiếu sau khi ảnh đã chuẩn bị xong.
Cache nhận diện cả thay đổi ảnh trong thư mục con; thời gian suy luận gốc được giữ
khi đọc checkpoint. Chi tiết: [FLOORPLAN.md](FLOORPLAN.md).

Cài từ GitHub là cách phụ: secret GITHUB_TOKEN, quyền Contents: Read-only cho repo,
INSTALL_METHOD="github", GIT_REF đúng nhánh đã duyệt. Token truyền trong môi trường
lệnh git; không ghép token vào URL, không in stderr có thể chứa thông tin xác thực.
Wheel là cách chính để dùng code chưa merge, không cần secret GitHub.

## Tài nguyên và hạn mức

GPU và quota phụ thuộc tài khoản, kiểm tra mục Accelerator và quota trong giao diện
Kaggle trước khi chạy. Không coi một con số giờ/tuần cố định là cam kết.
Nguồn chính thức: [Notebooks](https://www.kaggle.com/docs/notebooks),
[Efficient GPU usage](https://www.kaggle.com/docs/efficient-gpu-usage).
Hai trang dùng nội dung động; lúc chuẩn bị T06 không lấy được số quota xác minh từ trang,
vì vậy tài liệu không ghi số giờ cụ thể. Chưa chạy thử trên dịch vụ Kaggle.
