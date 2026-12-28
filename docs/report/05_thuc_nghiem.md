# Chương 5. Thực nghiệm và đánh giá

Mốc phòng tổng hợp lấy từ [nhật ký của nhóm](experiments.md). Lần chạy ngày 14/12/2026 có
[nhật ký bổ sung](../../outputs/nghiem-thu-20261214/experiments.md) trong gói bàn giao,
gồm phiên bản mã, từng cảnh, tệp số liệu, ảnh kiểm tra và lệnh tái lập.

## 5.1 Dữ liệu và phạm vi kiểm thử

| Cảnh | Loại | Dữ liệu biết trước | Mục đích |
| --- | --- | --- | --- |
| `synth`, seed 0 | Tổng hợp | Phòng 5,20 × 3,80 × 2,70 m, 6 đồ vật, nhiễu 5 mm | So sánh bố cục với ground truth. |
| S3DIS | Bản quét thật | Nhãn tường, sàn, trần của ba phòng | Đối chiếu Home Planner. |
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
test runner và kiểm tra parse/serialize cùng dựng scene. Kết quả chạy toàn bộ được ghi tại mục 5.8.

## 5.3 Kết quả trên phòng tổng hợp

Mốc baseline `AxisAlignedBoxLayoutEstimator`, ghi ngày 13/11/2026 trong `experiments.md`:

| Chiều | Ước lượng (m) | Đáp án (m) | Sai số |
| --- | --- | --- | --- |
| x | 5,216 | 5,200 | 0,31 % |
| y | 3,817 | 3,800 | 0,46 % |
| cao | 2,719 | 2,700 | 0,71 % |

Trên ca baseline này, sai số chiều lớn nhất nhỏ hơn ngưỡng 3 % đặt ở chương 1. Kết quả chỉ là một seed
và một phòng chữ nhật; nó chưa chứng minh mức sai số đó trên video hoặc mọi hình dạng phòng. Bộ kiểm thử còn có các ca phòng chữ L và phòng đã xoay.

## 5.4 Kết quả trên dữ liệu thật

Lần smoke test với PLY BundleFusion cho thấy pipeline đọc được đám mây điểm và tạo layout hợp lệ, mặt
bằng cùng GLB. Không có ground truth tương ứng và không chạy suy luận video; do đó đây chỉ là kiểm tra
khả năng hoạt động, không phải kiểm tra độ chính xác. Chưa có kết quả phòng quay của nhóm hoặc bảng so
sánh với thước dây.

### Ba bản quét S3DIS trong Home Planner

Mỗi PLY được nhập một lần trên Chromium. Nhóm lấy hai cạnh theo thứ tự ngắn, dài rồi đến
chiều cao từ JSON tải về. Mốc ngang dùng chênh lệch phân vị 99,5 và 0,5 của tọa độ điểm tường
trên từng trục. Mốc cao bằng trung vị z của trần trừ trung vị z của sàn. Các nhãn và đầu vào
thuộc cùng bản quét. Cờ `metric_scale_verified` của cả ba mốc đều bằng `false`.

| Phòng | Mốc tham chiếu (m) | Kết quả (m) | Lệch lớn nhất | Đến 2D / 3D (giây) |
| --- | --- | --- | --- | --- |
| `office_9` | 3,306 × 3,877 × 2,712 | 3,288 × 3,866 × 2,711 | 0,544% | 1,362 / 1,874 |
| `office_15` | 2,729 × 3,425 × 2,566 | 2,701 × 3,403 × 2,565 | 1,026% | 2,716 / 2,949 |
| `office_7` | 2,539 × 2,901 × 2,578 | 2,520 × 2,861 × 2,579 | 1,379% | 2,708 / 2,930 |

Mỗi thời gian được tính từ lúc chọn PLY tới khi ảnh mặt bằng giải mã xong hoặc công cụ bản
quét 3D xuất hiện. Hai cột có cùng mốc bắt đầu. Một lần chạy mỗi phòng chỉ mô tả máy thử.
Cạnh dài của `office_7` lệch 4,0 cm so với nhãn. Chênh lệch lớn nhất về diện tích và thể tích
lần lượt là 2,117% và 2,079%. Cần đo độc lập để kết luận về độ chính xác theo mét.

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

## 5.8 Kết quả kiểm thử T07 ngày 14/12/2026

| Lệnh hoặc tình huống | Kết quả |
| --- | --- |
| `.venv/bin/ruff format src tests` | 56 tệp giữ nguyên. |
| `.venv/bin/ruff check src tests` | Đạt. |
| `.venv/bin/pytest -q` | 103 ca đạt, gồm 11 ca trong `tests/test_web.py`. |
| `cd editor && npm run build && npm test` | Build thành công, 49 ca đạt. |
| `cd editor && npm run build:studio` | Build Home Planner thành công. Vite cảnh báo gói JavaScript lớn hơn 500 kB. |
| Dịch vụ local và cảnh mẫu | Health trả `ok=true`, `gpu_local=false`. Cảnh mẫu mở được từ API. |
| Ảnh, video và ZIP ảnh | Phiên chờ GPU, không hiển thị cảnh mẫu thay cho kết quả. |
| Sửa, tải, nhập lại JSON | Hai bản giữ nguyên số đồ vật, thay đổi 1 cm và 1° ở vật `o0`. |
| In thử | Hai bản PDF, mỗi bản một trang A4 tỉ lệ 1:50. Chưa đo bản in giấy. |

## 5.9 Rà soát giao diện theo USWDS và WCAG 2.2

Trước và sau khi sửa, mỗi lượt gồm 88 ảnh trạng thái và 4 phép thử bàn phím trên Chromium.
Sáu khung nhìn gồm 1440 × 900, 1024 × 768, 768 × 1024, 390 × 844, 320 × 640 và 844 × 390.
Hai màn hình hướng dẫn được chụp ở 1440 và 390 px. Các trạng thái khác gồm trang đầu, chỉnh
sửa, mặt bằng, xuất tệp, bản quét, lát cắt, tạo phòng ở Planner và chờ GPU ở Studio.

| Tình huống | Trước khi sửa | Kết quả kiểm tra lại |
| --- | --- | --- |
| Góc nhìn trên bản quét Planner | Thanh chọn lớp và thanh công cụ che 4/4 tâm nút ở 320 và 390 px. | 0/4 bị che. Cả hai ứng dụng nhận đủ 8/8 thao tác chạm mô phỏng. |
| Điều khiển nhỏ | 18 lượt có chiều nhỏ hơn 24 CSS px. | 0 lượt trong mẫu rà soát. |
| Tên hộp thoại | 10 ảnh thuộc ba hộp thoại thiếu liên kết đến tiêu đề. | Cả 10 có tên hoặc liên kết tiêu đề. |
| Esc từ mục in | Cả hai bản mất tiêu điểm hoặc giữ ở mục bị ẩn. | Cả hai trả tiêu điểm về nút xuất. |
| Phím cộng và mũi tên phải | Bản vẽ đứng ở 100%. | Cả hai phóng 125% và dịch 40 px. |
| Nhập tọa độ vượt sàn | Thiếu đường chọn đồ vật bằng bàn phím. | Cả hai từ chối X = −500 m và cho nhập lại. |

Bộ quét giao diện tự động ở bốn kích thước báo 0 lỗi trên cả 8 lượt sau sửa. Trước đó bộ quét
đã bỏ sót hai nút đổi góc nhìn bị che. Do đó nhóm đối chiếu phần tử tại tâm nút và thao tác
chạm mô phỏng. Ngưỡng 24 px dùng để sàng lọc vì WCAG 2.5.8 có ngoại lệ. Đây là đánh giá có
giới hạn trên Chromium, chưa kiểm tra trình đọc màn hình, điện thoại thật hay toàn bộ WCAG.


## 5.10 Kiểm thử trang xem chung của hai bản

Trên Chromium, nhóm mở cùng phòng mẫu bằng một lần nhấn trên từng bản build.
Vùng xem tính từ mép dưới thanh công cụ đến cuối màn hình, đo theo CSS px.

| Khung nhìn | Chiều cao vùng xem | Tỉ lệ |
| --- | --- | --- |
| 1440 × 900 | 828 px | 92,0% |
| 1024 × 768 | 696 px | 90,6% |
| 768 × 1024 | 952 px | 93,0% |
| 390 × 844 | 780 px | 92,4% |

Cả 8 lượt mở ở 2D, chuyển qua lại với 3D bằng một lần chạm mỗi chiều.
Các nút trên trang chính có vùng chạm tối thiểu 44 × 44 px. Không ghi nhận lỗi JavaScript.
Khi mô phỏng trình duyệt thiếu WebGL, cả hai bản vẫn phóng được mặt bằng và mở danh sách tải.

Nhóm thả PLY từ `office3d.synth` rồi tải đủ JSON, SVG, PNG, GLB phòng, SVG mặt cắt và
GLB điểm quét ở mỗi bản. Bản cục bộ mở ZIP kết quả, bản tĩnh hướng dẫn giải nén.
Với JSON lỗi, thao tác thử lại cho phép chọn phòng chữ L. Với video, cả hai bản hướng dẫn
chạy GPU ngoài. Hai trình chỉnh sửa riêng đã lưu thay đổi 1 cm và trang chính mở lại được JSON.
Các phép thử dùng cảm ứng mô phỏng và WebGL phần mềm, chưa đo trên thiết bị di động thật.
