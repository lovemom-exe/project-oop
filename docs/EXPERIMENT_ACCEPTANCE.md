# Nghiệm thu Office3D A×B

Trên Linux, cả 24 tổ hợp hoàn tất và đạt ngưỡng. Sai số lớn nhất là **0,11364°**
ở P02, **0,00368%** cho cạnh và **0,00574%** cho diện tích ở P04. Các giá trị
khớp mốc review khi làm tròn đến năm chữ số thập phân.

Đây là kết quả trên phòng chữ nhật **tổng hợp** có đáp án. Phòng mở trong viewer
chỉ là lối vào tab thí nghiệm. Để đánh giá bản quét thật cần kiểm chứng tỉ lệ,
độ phủ tường và đối chiếu số đo trực tiếp của chính phòng đó.

## Cài và chạy từ thư mục gốc

Môi trường đã kiểm tra dùng Python 3.12.16, Node 26.13.1, npm và Chromium.
Với bản sao mới, dùng uv để tạo môi trường. Nếu đã có môi trường như workspace
nghiệm thu, có thể bắt đầu từ bước build.

```bash
uv sync --extra dev
(cd editor && npm ci)
# Cài thư viện cho mã giao diện dùng chung nếu chưa có thư mục hoặc liên kết.
test -d office3d-ui-ux/editor/node_modules || (cd office3d-ui-ux/editor && npm ci)
(cd editor && npm run build)
.venv/bin/python -m office3d.web --host 127.0.0.1 --port 8000 --data-dir outputs/web
```

Ở terminal khác, kiểm tra API và chạy kiểm thử.

```bash
curl -fsS http://127.0.0.1:8000/api/experiments/capabilities
.venv/bin/ruff format --check src tests
.venv/bin/ruff check src tests
.venv/bin/pytest -q
.venv/bin/pytest -v tests/test_web.py -k chinh_hoang
(cd editor && npm test)
```

API trả `available=true`, `missing=[]`, sáu mã P01–P06 trong `presets`,
`methods_a=["A1","A2"]` và `methods_b=["B1","B2"]`. Hai lệnh Ruff qua trên 62 file,
pytest qua 144 test, trong đó có 2 test tích hợp được chọn chạy riêng.
Build API qua, 69 test JavaScript qua, không bỏ qua test nào.

## Thao tác và tham số

1. Mở [Office3D](http://127.0.0.1:8000/), bấm **Xem phòng mẫu**, chọn phòng rồi
   **Thí nghiệm**. Khi thiếu bộ quét, ứng dụng mở trực tiếp văn phòng mẫu từ
   `office3d-ui-ux/editor/public/sample-cowork-layout.json`.
2. Chọn preset và tham số. **So sánh 4 cặp** chạy đủ A1B1, A1B2, A2B1 và A2B2.
   Mỗi cặp căn trục bằng A rồi đo tường bằng B. Đối chiếu bảng với các đường
   bao chồng lên điểm mẫu. Đường trùng nhau có thể che màu của nhau.
3. Muốn xem một cặp, chọn A và B, bấm **Tạo phiên bước** rồi **Bước tiếp**.
   Theo dõi số bước, góc, độ dịch tường Δ, nhật ký và trạng thái. **Đặt lại**
   xóa kết quả, hủy phiên đang chạy và giữ các lựa chọn.
4. **Lưu JSON** ghi tham số. **Nạp JSON** hợp lệ thay cấu hình và xóa kết quả cũ.
   Có thể sửa `step_deg` trong JSON thành `0.25` để thêm lựa chọn 0.25°.
   **Xuất CSV** lưu bảng của phiên, **Xuất PNG** lưu hình chồng lớp.
   Trên laptop, cuộn trong tab để thấy nhóm nút xuất và nhật ký.

| Trường JSON | Giá trị nghiệm thu | Ý nghĩa |
|---|---|---|
| version | 1 | Phiên bản cấu hình thí nghiệm |
| preset | P01–P06 | Tình huống tổng hợp |
| n | 20000 | Số điểm, nguyên từ 100 đến 100000 |
| seed | 42 | Hạt giống tái lập, nguyên từ 0 đến 2147483647 |
| a | A1, A2 | Quét hộp bao thô–tinh hoặc bỏ phiếu cặp điểm tường |
| b | B1, B2 | Histogram một bước hoặc lặp trung vị |
| step_deg | 1 | Bước góc A, 0.05–45°. Danh sách chuẩn có 4°, 2°, 1°, 0.5° |
| epsilon_m | 0.001 | B2 hội tụ khi dịch chuyển lớn nhất của biên ≤ ngưỡng này, (0, 1] m |
| max_iter | 50 | Giới hạn số vòng B2, nguyên từ 1 đến 500 |

P01 là phòng 5 × 4 × 2,8 m. Các preset còn lại thay đổi riêng từng yếu tố.
P02 xoay 27° quanh z. P03 tịnh tiến (2, −3, 0) m. P04 thêm nhiễu Gaussian
σ = 1 cm. P05 thay 10% điểm bằng ngoại lai. P06 bỏ đoạn giữa dài 1,2 m
trên tường 4 m tại x = 0. Đáp án diện tích luôn là 20 m².

## Bảng nghiệm thu

Chạy trực tiếp `ExperimentRunner.compare_matrix` với `make_case`, `make_aligner`
và bộ ước lượng tường mặc định. Đã đối chiếu mảng điểm lúc khởi tạo bốn phiên
bằng `numpy.array_equal` cho từng preset. Mọi trường kết quả trùng khi chạy lần
hai cùng seed, trừ `elapsed_ms`. Kiểm tra JSON nghiêm ngặt không phát hiện NaN
hay Infinity. Bảng ghi thời gian lần hai, có thể thay đổi theo máy và tải CPU.

Ngưỡng cho từng dòng là góc ≤ 1°, sai số cạnh lớn nhất ≤ 1%, sai số diện tích ≤ 2%.
Số đo trong bảng làm tròn, CSV đầy đủ nằm ở `outputs/acceptance/results.csv`.

| preset | a | b | angle_error_deg | edge_long_m | edge_short_m | max_edge_error_pct | area_m2 | area_error_pct | elapsed_ms | status |
|---|---|---|---|---|---|---|---|---|---|---|
| P01 | A1 | B1 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 53.1293 | completed |
| P01 | A1 | B2 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 26.5792 | completed |
| P01 | A2 | B1 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 39.9828 | completed |
| P01 | A2 | B2 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 43.1169 | completed |
| P02 | A1 | B1 | 0.113636 | 4.999881 | 3.999992 | 0.002370 | 19.999487 | 0.002567 | 23.8882 | completed |
| P02 | A1 | B2 | 0.113636 | 4.999881 | 3.999992 | 0.002370 | 19.999487 | 0.002567 | 23.0097 | completed |
| P02 | A2 | B1 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 30.2226 | completed |
| P02 | A2 | B2 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 33.1969 | completed |
| P03 | A1 | B1 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 19.2521 | completed |
| P03 | A1 | B2 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 18.554 | completed |
| P03 | A2 | B1 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 29.1522 | completed |
| P03 | A2 | B2 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 29.0449 | completed |
| P04 | A1 | B1 | 0.000000 | 4.999816 | 3.999917 | 0.003678 | 19.998852 | 0.005742 | 20.4407 | completed |
| P04 | A1 | B2 | 0.000000 | 4.999969 | 4.000011 | 0.000612 | 19.999932 | 0.000341 | 20.0198 | completed |
| P04 | A2 | B1 | 0.000000 | 4.999816 | 3.999917 | 0.003678 | 19.998852 | 0.005742 | 28.7052 | completed |
| P04 | A2 | B2 | 0.000000 | 4.999969 | 4.000011 | 0.000612 | 19.999932 | 0.000341 | 29.3486 | completed |
| P05 | A1 | B1 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 19.7527 | completed |
| P05 | A1 | B2 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 18.6156 | completed |
| P05 | A2 | B1 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 30.05 | completed |
| P05 | A2 | B2 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 30.8168 | completed |
| P06 | A1 | B1 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 21.1231 | completed |
| P06 | A1 | B2 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 18.6342 | completed |
| P06 | A2 | B1 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 28.4059 | completed |
| P06 | A2 | B2 | 0.000000 | 5.000000 | 4.000000 | 0.000000 | 20.000000 | 0.000000 | 28.0823 | completed |

Để tái lập ma trận từ thư mục gốc, chạy đoạn sau. CSV từ nút xuất giao diện
chỉ chứa phiên hiện tại và có thêm các cột cấu hình, vòng lặp và Δ.

```bash
.venv/bin/python - <<'PY'
import json
from office3d.web.alignment import make_aligner
from office3d.web.experiment import ExperimentRunner
from office3d.web.presets import make_case

runner = ExperimentRunner(aligner_factory=make_aligner, case_provider=make_case)
for i in range(1, 7):
    cfg = dict(preset=f"P{i:02}", n=20000, seed=42, step_deg=1, epsilon_m=0.001, max_iter=50)
    first, second = [runner.compare_matrix(**cfg) for _ in range(2)]
    assert len(first) == len(second) == 4
    print(json.dumps([first, second], allow_nan=False))
    for x, y in zip(first, second):
        assert x["status"] == "completed" and x["angle_error_deg"] <= 1
        assert x["max_edge_error_pct"] <= 1 and x["area_error_pct"] <= 2
        assert all(x[k] == y[k] for k in x if k != "elapsed_ms")
PY
```

## Checklist kiểm tra thủ công

Đã chạy các thao tác dưới đây bằng Playwright trên Chromium thật với bản build API.
Ảnh và tệp tải nằm trong `outputs/acceptance/`, được Git bỏ qua.

- [x] TC01. Kiểm tra đúng nhãn A1 · Quét hộp bao thô–tinh và A2 · Bỏ phiếu cặp
  điểm tường, bốn bước góc chuẩn và các nút ở hai kích thước màn hình.
- [x] TC02. P02 có bốn dòng, cạnh 5,000 × 4,000 m khi hiển thị, diện tích
  19,999–20,000 m². Bốn đa giác bám biên điểm đã căn. Xem `laptop.png`, `desktop.png`.
- [x] TC03. P02 A2B2 tăng đúng một bước mỗi lần bấm. Sau 24 bước A và 1 bước B,
  góc 27°, Δ hiển thị 0,0000 m, trạng thái Hoàn tất. Xem `step.png`.
- [x] TC04. Đặt lại sau hoàn tất và sau bước A đầu tiên của phiên mới.
  Bảng và đa giác rỗng, nút bước bị khóa. Chạy tiếp P04 thành công, xem `p04-precision.png`.
- [x] TC05. Đổi A, bước góc và n rồi nạp lại. `config.json` và `restored.json`
  giữ đủ tham số. JSON lỗi cú pháp báo tiếng Việt. P04 chạy đủ bốn cặp
  với 0.25° sau khi nạp, xem `custom.json` và `custom.png`.
- [x] TC06. `P02.csv` có một tiêu đề và bốn dòng dữ liệu. Mở `P02.png` 720 × 460
  thấy đám mây, bốn đường bao chồng nhau và chú giải khớp hình hiển thị.
- [x] TC07. Chuyển 2D → 3D → Thí nghiệm giữ bước 0.25° và bốn kết quả.
  P04–P06 đều hoàn tất. Không có lỗi console, trang hoặc request trong lượt kiểm tra.
  Đã xem ở 1366 × 768 và 1920 × 1080. Xem thêm `laptop-controls.png`.

## Thiết kế hướng đối tượng

- **Strategy và đa hình.** Trong [alignment.py](../src/office3d/web/alignment.py),
  hai lớp căn trục cùng triển khai `RoomAligner`. Trong [walls.py](../src/office3d/web/walls.py),
  `HistogramWallEstimator` và `IterativeWallEstimator` cùng triển khai `WallEstimator`.
  Phiên gọi giao diện chung để thay từng thuật toán độc lập.
- **Dependency injection.** [ExperimentRunner](../src/office3d/web/experiment.py)
  nhận hàm tạo A, hàm tạo B, nguồn dữ liệu, danh sách metric và observer qua constructor.
  `compare_matrix` sinh dữ liệu một lần rồi sao chép cho từng phiên.
- **Đóng gói và iterator.** `ExperimentSession` quản lý trạng thái, lịch sử và
  iterator của A và B. `step()` tiến một bước, `run_all()` chạy đến trạng thái kết thúc,
  `snapshot()` cung cấp dữ liệu cho bên ngoài.
- **Observer.** Runner thông báo qua `ExperimentObserver.on_event`. Trên trình duyệt,
  [createObserverHub](../editor/src/experiment.js) phát sự kiện cho nhật ký từ dữ liệu API.
  Controller gỡ đăng ký khi tháo giao diện và loại phản hồi của phiên cũ.

## Xử lý sự cố

- Thiếu tab hoặc còn nhãn cũ. Build lại bằng `npm run build` trong `editor`, tải lại
  trang từ server Python rồi kiểm tra capabilities. Nếu `missing` có phần tử,
  kiểm tra nhánh tích hợp và môi trường Python đang dùng.
- Cổng 8000 bận. Dùng `--port 8001` và sửa URL tương ứng. Không dừng server khác.
- JSON lỗi. Kiểm tra dấu ngoặc, phiên bản, đủ trường và khoảng giá trị. Dùng dấu
  chấm thập phân. B2 không hội tụ thì kiểm tra Δ, epsilon và số vòng trước khi chạy lại.
- Trên Windows đã có phản ánh Open3D gặp lỗi đọc PLY ở đường dẫn chứa chữ Đ.
  Thử `--data-dir C:\temp\office3d` và đường dẫn PLY chỉ có ASCII. Linux dùng
  `--data-dir outputs/web`. Preset được sinh trong RAM, không đi qua bước đọc PLY.
  Lượt nghiệm thu này chỉ chạy Linux, chưa xác nhận lỗi hay biện pháp trên Windows.
- Nếu sandbox báo `spawnSync ... EPERM`, kiểm tra quyền chạy Python từ Node.
  Lượt chạy đầy đủ đã qua khi được cấp quyền. Vite cảnh báo chunk 3D lớn hơn 500 kB.

## Demo bảo vệ trong 5 phút

| Thời gian | Thao tác và ý chính |
|---|---|
| 0:00–0:40 | Mở phòng mẫu và tab. Giải thích phòng tổng hợp, đáp án và seed. |
| 0:40–1:40 | So sánh P02, chỉ vào biên đã căn, sai số góc A1 và diện tích. |
| 1:40–2:50 | Chọn A2B2, tạo phiên, bấm 25 bước. Giải thích iterator, Δ và nhật ký. |
| 2:50–3:40 | Đặt lại, chạy P04. So sánh sai số cạnh B1 (0,0037%) và B2 (0,0006%) trên bảng. |
| 3:40–4:30 | Lưu cấu hình, nạp bản 0.25°, chạy lại và xuất CSV, PNG. |
| 4:30–5:00 | Tóm tắt 24/24, cách đổi Strategy và giới hạn khi áp dụng cho quét thật. |
