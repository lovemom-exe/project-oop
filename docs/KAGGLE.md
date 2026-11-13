# Chạy bước 1–2 trên Kaggle

Notebook [02_reconstruct_kaggle.ipynb](../notebooks/02_reconstruct_kaggle.ipynb) tách khung hình
và chạy `Pipeline.reconstruct` bằng MapAnything. Nó ghi kết quả vào
`/kaggle/working/scenes/<tên>/` và tạo `/kaggle/working/recon.zip` để tải về.

## Chuẩn bị dữ liệu và code

1. Tạo Kaggle Dataset cho video; đặt tên file `video.mp4` ở thư mục gốc của dataset.
2. Trên laptop, chạy `uv build --wheel`. Tạo Kaggle Dataset chứa wheel tạo ra trong `dist/` rồi
   gắn cả dataset video và dataset wheel vào notebook.
3. Mở notebook, sửa `VIDEO_PATH` theo đường dẫn Kaggle hiển thị, `SCENE_NAME` và `MAX_IMAGES`.
   Để cài bằng wheel, giữ `INSTALL_METHOD = "wheel"` và đặt `WHEEL_DATASET` thành slug của
   dataset wheel. Dataset phải chứa đúng một `office3d-*.whl`.
4. Trong **Settings → Accelerator**, chọn GPU T4 x2 hoặc P100 nếu tùy chọn đó được cung cấp;
   bật **Internet** để pip tải MapAnything và Hugging Face tải checkpoint
   `facebook/map-anything-apache`.
5. Chạy các ô từ trên xuống. Notebook tách ảnh bằng `office3d.capture.extract_frames`, sau đó
   tạo `Pipeline` với `MapAnythingReconstructor`. Nó in tên GPU, số ảnh đã dùng, thời gian,
   VRAM đỉnh, số điểm và dòng bảng có thể chép vào `docs/report/experiments.md`.
6. Tải `recon.zip` từ mục Output của phiên notebook. Giải nén vào thư mục cảnh trên laptop;
   các tệp bên trong nằm dưới `recon/`.

## Cài từ repo private (dự phòng)

Nếu không dùng wheel, đặt `INSTALL_METHOD = "git"`. Tạo Kaggle Secret tên `GITHUB_TOKEN` chứa
fine-grained GitHub token chỉ có quyền đọc repo, rồi bật quyền truy cập secret cho notebook.
Ô cài đặt lấy token bằng `UserSecretsClient`; token chỉ được dùng trong cấu hình môi trường tạm
của lệnh `git clone`, không ghi vào notebook hay URL repo. Cần bật Internet.

Wheel là cách cài chính vì tách notebook khỏi quyền truy cập GitHub. Extra `recon` tải MapAnything
đã ghim trong cấu hình dự án; gói MapAnything ghim `opencv-python-headless==4.10.0.84`.

## Hạn mức và tính sẵn có của GPU

Kaggle áp hạn mức GPU theo tuần. Trang [Efficient GPU Usage Tips của Kaggle](https://www.kaggle.com/docs/efficient-gpu-usage)
cho biết hạn mức được đặt lại hàng tuần và thường là 30 giờ, đôi khi cao hơn tùy nhu cầu và tài
nguyên. Hãy xem quota hiện tại trong phần Settings/quota của tài khoản; thời lượng khả dụng có
thể thay đổi. Xem hướng dẫn [Notebook chính thức của Kaggle](https://www.kaggle.com/docs/notebooks)
để biết cách bật accelerator, Internet và gắn Dataset; loại GPU hiện ra tùy trạng thái cấp phát
của Kaggle.
