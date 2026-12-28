# Chạy trên Kaggle

## Từ dữ liệu quay đến bản vẽ

1. Quay một phòng, giữ chồng lấn giữa các khung hình. Chọn hai đoạn tường dài theo hai hướng,
   đo chiều dài thông thuỷ bằng thước. Ghi vị trí các góc để đối chiếu mã tường trên SVG.
2. Dùng `uv build --wheel --out-dir outputs/kaggle` hoặc lấy wheel đã build trong **Hướng dẫn**
   trên web. Dùng đúng wheel và [notebook](../notebooks/02_reconstruct_kaggle.ipynb) cùng bản.
3. Đưa wheel và một video, ZIP ảnh hoặc thư mục RGB vào Dataset riêng tư. Web hỗ trợ gom nhiều
   ảnh thành `images.zip`. Video lớn hơn 512 MB có thể đưa thẳng lên Kaggle.
4. Import notebook, thêm dataset vào Input, bật Internet và GPU cho MapAnything.
   Đặt `INPUT_PATH` theo đường dẫn thực tế. Nếu ZIP đã tự giải nén, trỏ tới thư mục chứa ảnh.
   Để `WHEEL_PATH` trống khi chỉ có một wheel, nếu có nhiều bản thì chọn trực tiếp.
5. Đặt `SCENE_NAME` riêng cho từng phòng. `N_IMAGES=30` là cấu hình ban đầu.
   Để `UP_HINT=None` cho ảnh/video trừ khi biết chính xác trục trọng lực trong hệ tái tạo.
   `SCALE_FACTOR` chỉ đổi đơn vị PLY, luôn giữ 1 cho ảnh/video.
6. Nếu có ArUco 4x4_50, đặt `MARKER_SIDE_M` theo cạnh ô đen thực đo bằng mét, chẳng hạn
   `0.150` hoặc `{0: 0.150, 1: 0.148}`. Không có marker thì giữ `None`.
   Khi số lần đo hợp lệ dưới 3 hoặc độ lệch chuẩn tương đối vượt 5%, bước căn tỉ lệ báo lỗi.
   Có thể sửa cấu hình marker và chạy lại ô pipeline với `FORCE=False` để dùng lại camera
   và độ sâu. Chỉ chuyển về `None` nếu chấp nhận dùng dự đoán rồi hiệu chỉnh bằng thước.
7. Chạy các ô, kiểm tra SVG và các số đo. Lấy file từ `/kaggle/working/scenes/`.
   - `<tên>_plan.zip` chứa SVG, PNG, `layout.json` và `metrics.json` để mở ngay trên web.
   - `<tên>_recon.zip` lưu thêm ảnh đã chọn, camera, độ sâu, PLY, phép căn trục và GLB nếu bật.
     Gói này chứa ảnh riêng tư. Giữ trên máy khi cần xử lý tiếp.
8. Mở ZIP trong web local, kiểm tra các góc và mã tường. Chọn một tường làm chuẩn để
   nhân cùng một hệ số cho chiều dài, cao, cửa và đồ vật. Chọn tường khác để kiểm tra,
   ưu tiên tường vuông góc. Ngưỡng 3% dùng riêng cho cạnh đối chiếu. Nếu vượt ngưỡng,
   kiểm tra lại mã tường, độ phủ và dữ liệu quay. Xem [giới hạn](FLOORPLAN.md).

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
