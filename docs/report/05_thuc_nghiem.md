# Chương 5. Thực nghiệm và đánh giá

Mọi số đo định lượng trong chương phải truy xuất được theo ngày, cảnh, commit trong
[nhật ký thực nghiệm](experiments.md). Các kiểm tra T06 bổ sung được lưu trong `outputs/t06/` để bàn
giao; chúng chưa có dòng đo tương ứng trong nhật ký nên không dùng làm số liệu báo cáo ở đây.

## 5.1 Dữ liệu và phạm vi kiểm thử

| Cảnh | Loại | Dữ liệu biết trước | Mục đích |
| --- | --- | --- | --- |
| `synth`, seed 0 | Tổng hợp | Phòng 5,20 × 3,80 × 2,70 m, 6 đồ vật, nhiễu 5 mm | So sánh bố cục với ground truth. |
| BundleFusion office3 | Dữ liệu thật có sẵn | PLY nhiều triệu điểm; không có ground truth kích thước sàn trong lần smoke | Kiểm tra nhập PLY và xuất hình học, không đánh giá độ chính xác. |
| Upload video/ảnh T07 | Kiểm thử API | File tổng hợp trong `tmp_path`; không chạy mô hình | Kiểm tra giới hạn upload và trạng thái `requires_gpu`. |

Không có số đo thước dây cho phòng quay của nhóm trong lần đánh giá này. Vì vậy chưa thể báo sai số
trên phòng thực hoặc độ chính xác quy đổi mét từ video.

## 5.2 Phương pháp và ca kiểm thử

Đo sai số tương đối kích thước phòng bằng `|ước lượng − ground truth| / ground truth`. Với phòng chữ L,
so số đỉnh và khoảng cách tương ứng giữa các đỉnh. Bài kiểm thử tích hợp web kiểm tra các thuộc tính sau:

| Nhóm | Ca kiểm tra | Kết quả cần đạt |
| --- | --- | --- |
| Upload | Video, ảnh, ZIP, PLY, JSON hợp lệ | Được lưu dưới job tương ứng, metadata truy vấn được. |
| Upload | Extension không hỗ trợ, file quá lớn, tên nguy hiểm | Bị từ chối hoặc làm sạch; đường dẫn vẫn nằm trong thư mục job. |
| Job | Khởi tạo demo và tra cứu lại | Trạng thái tồn tại trong SQLite sau khi tạo. |
| PLY | Phòng tổng hợp có đơn vị mét | Pipeline thật tạo layout, SVG, PNG và GLB; JSON qua schema 0.1. |
| Video/ảnh | File hợp lệ chưa chạy GPU | Job ở `requires_gpu`; không báo hoàn tất và không gắn cảnh mẫu. |
| Editor | Nhận layout từ API, chỉnh sửa và tải xuống | Cảnh hiển thị; file tải về đọc lại được theo schema 0.1. |
| Health check | Gọi API local | Trả JSON xác nhận tiến trình phục vụ. |

Các kiểm thử web dùng thư viện chuẩn và thư mục tạm, không gọi mạng hoặc GPU. Kiểm thử editor dùng Node
test runner và kiểm tra parse/serialize cùng dựng scene. Tình trạng thực thi cuối cùng của các lệnh T07
được ghi ở báo cáo bàn giao sau khi chạy bộ kiểm thử.

## 5.3 Kết quả trên phòng tổng hợp

Mốc baseline `AxisAlignedBoxLayoutEstimator`, ghi ngày 13/11/2026 trong `experiments.md`:

| Chiều | Ước lượng (m) | Đáp án (m) | Sai số |
| --- | --- | --- | --- |
| x | 5,216 | 5,200 | 0,31 % |
| y | 3,817 | 3,800 | 0,46 % |
| cao | 2,719 | 2,700 | 0,71 % |

Trên ca baseline này, sai số chiều lớn nhất nhỏ hơn ngưỡng 3 % đặt ở chương 1. Kết quả chỉ là một seed
và một phòng chữ nhật; nó chưa chứng minh mức sai số đó trên video hoặc mọi hình dạng phòng. Bộ kiểm thử
T06 có thêm phòng chữ nhật và chữ L tổng hợp, nhưng số đo cần được chép vào `experiments.md` trước khi
dùng như kết quả định lượng của báo cáo.

## 5.4 Kết quả trên dữ liệu thật

Lần smoke test với PLY BundleFusion cho thấy pipeline đọc được đám mây điểm và tạo layout hợp lệ, mặt
bằng cùng GLB. Không có ground truth tương ứng và không chạy suy luận video; do đó đây chỉ là kiểm tra
khả năng hoạt động, không phải kiểm tra độ chính xác. Chưa có kết quả phòng quay của nhóm hoặc bảng so
sánh với thước dây.

## 5.5 Tài nguyên tính toán

Không có lần chạy MapAnything trên GPU trong bộ kiểm tra hiện tại, nên chưa có số liệu thời gian và VRAM
cho bước tái tạo. Notebook Colab/Kaggle cung cấp nơi ghi các thông số đó khi thành viên chạy thử thật.
T07 không khởi chạy GPU; với video hoặc ảnh, API giữ file và trả trạng thái `requires_gpu`.

## 5.6 So sánh mô hình

Chưa thực hiện so sánh với SpatialLM. Việc so sánh chỉ có ý nghĩa khi cùng đầu vào PLY, cùng hệ mét và có
ground truth hoặc tiêu chí đánh giá thống nhất.

## 5.7 Phân tích sai số và giới hạn

Các giả thiết Manhattan phù hợp với phòng có tường vuông góc, nhưng có thể sai khi thiếu quan sát tường,
sàn hoặc trần. Tỉ lệ tuyệt đối còn phụ thuộc đầu vào có đơn vị mét hoặc có chuẩn kích thước đã biết.
Tường trắng, che khuất và bề mặt phản chiếu là rủi ro của bước tái tạo ảnh; chưa có thí nghiệm có ground
truth để định lượng tác động. Bộ phát hiện đồ vật chưa cài, vì vậy chưa thể đánh giá recall, precision,
sai số tâm/kích thước hay tuyên bố đạt ngưỡng nhận diện đồ vật ở chương 1.

## 5.8 Kết quả kiểm thử T07

Các lệnh nghiệm thu được chạy sau khi ghép API và giao diện web:

| Lệnh | Kết quả |
| --- | --- |
| `.venv/bin/ruff format --check src tests` | 48 file đã được format, không thay đổi. |
| `.venv/bin/ruff check src tests` | Đạt, không có lỗi. |
| `.venv/bin/pytest -q` | 82 passed. |
| `cd editor && npm run build` | Đạt; chỉ còn cảnh báo chunk Three.js lớn hơn 500 KB. |
| `cd editor && npm test` | 3 nhóm test, tất cả passed. |
| `GET /api/health` | Trả `ok: true`, `gpu_local: false`. |
| `POST /api/jobs {"demo": true}` | Job `completed`, tạo `layout.json`, SVG, PNG và GLB. |

Smoke test HTTP chạy trên loopback, không gửi dữ liệu ra ngoài. Trình duyệt tự động không khả dụng trong
môi trường kiểm thử nên phần render WebGL cần được kiểm tra thủ công khi trình bày.
