# project-oop — Mô phỏng văn phòng 3D từ ảnh/video

Bài tập lớn môn Lập trình hướng đối tượng cho tính toán khoa học.

**Đề tài:** dựng lại một văn phòng vật lý thành mô hình 3D có số đo thật, từ tập ảnh hoặc video
quay thực tế, và cho phép thay đổi đồ đạc trong đó.

- **Đầu vào:** video hoặc nhóm ảnh nhiều góc của một phòng. Đo hai cạnh tường để đối chiếu.
Có thể đặt marker ArUco đã biết kích thước.
- **Đầu ra ưu tiên:** mặt bằng 2D có kích thước từng cạnh (`floorplan.svg`, `floorplan.png`),
`layout.json` (kích thước phòng, sàn, tường, cửa, đồ vật nếu đã có), `scene.glb`
  (glTF 2.0 nhị phân, mỗi phần là một node) và trình chỉnh sửa chạy trên trình duyệt.

**Thành viên:** Nguyễn Minh Hoàng, Chu Đức Chính. Hạn nộp 15–20/12/2026.

Mã nguồn dùng giấy phép MIT (`LICENSE`). Mọi thư viện, repo và trọng số mô hình bên thứ ba
được liệt kê cùng giấy phép đã kiểm trong `LICENSES.md`; thêm phụ thuộc mới phải ghi vào đó trước.

## Tài liệu

| | |
| --- | --- |
| [docs/PLAN.md](docs/PLAN.md) | Kế hoạch, phân công, lộ trình đến 15/12, rủi ro |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Kiến trúc và sơ đồ lớp |
| [docs/LAYOUT_SCHEMA.md](docs/LAYOUT_SCHEMA.md) | Đặc tả `layout.json` |
| [docs/CAPTURE_PROTOCOL.md](docs/CAPTURE_PROTOCOL.md) | Cách quay và đo phòng |
| [docs/COLAB.md](docs/COLAB.md) | Chạy bước cần GPU trên Colab |
| [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) | Quy ước làm việc nhóm |
| [docs/report/](docs/report/README.md) | Báo cáo, mỗi chương một file, và nhật ký thực nghiệm |

## Luồng ảnh hoặc video → Kaggle → bản vẽ 2D

1. [Quay một phòng](docs/CAPTURE_PROTOCOL.md) và đo hai tường theo hai hướng khác nhau.
2. Chạy `uv build --wheel --out-dir outputs/kaggle`. Thêm wheel và video hoặc ảnh vào Kaggle.
3. Chạy [notebook](notebooks/02_reconstruct_kaggle.ipynb) theo [hướng dẫn](docs/KAGGLE.md).
   Tải `<tên>_plan.zip`. ZIP nhỏ này không chứa ảnh, trọng số hay đám mây điểm.
4. Mở ZIP trên web local để xem. Để hiệu chỉnh, vào **Hướng dẫn → Mở trình chỉnh sửa riêng**,
   mở ZIP trong Studio, so khớp mã tường, nhập chiều dài chuẩn và một chiều dài kiểm tra.
   Kiểm tra cả góc lõm, tường có ít điểm và số đo độc lập. Tải SVG, PNG, JSON, GLB hoặc in PDF A4.

## Mặt bằng 2D (T06)

Ưu tiên xuất mặt bằng SVG/PNG và `layout.json` chung cho 3D. Căn Manhattan và khớp
phòng chữ nhật/chữ L đã có kiểm thử tổng hợp; dữ liệu thật cần kiểm chứng riêng.

```bash
.venv/bin/office3d synth data/scenes/synth
.venv/bin/office3d build data/scenes/synth --layout plane --formats 2d
.venv/bin/office3d download-data data/raw/bundlefusion --sample
.venv/bin/office3d floorplan data/scenes/office3 --input data/raw/bundlefusion/office3_points.ply --glb
```

Notebook [Kaggle](notebooks/02_reconstruct_kaggle.ipynb) và
[Colab](notebooks/01_reconstruct_colab.ipynb) nhận ảnh/video/ZIP/PLY, lưu từng bước và
đóng gói kết quả. Build wheel bằng `uv build --wheel --out-dir outputs/kaggle` để chạy đúng
code trên dịch vụ GPU.
Xem [FLOORPLAN.md](docs/FLOORPLAN.md), [KAGGLE.md](docs/KAGGLE.md),
[DATASETS.md](docs/DATASETS.md). Chưa có nhận diện đồ vật hoặc kiểm chứng số đo từ model.

## Web production (T06 và T07)

Địa chỉ phát hành của dự án là [Office3D](https://project-oop.vercel.app/).

**Đăng nhập nhóm** trên tên miền chính để mở các chức năng Python. Sau khi đăng nhập,
chọn **Máy chủ Python** (mặc định) hoặc **Kaggle riêng tư** rồi tải 1–3 PLY.
Chọn **Xem phòng mẫu** để dùng Office 9, 15 hoặc 7. Mở phòng rồi chọn **Thí nghiệm**
để so sánh các cặp A × B. Quay lại trang đầu để đăng xuất.

Mã nhóm cấp quyền chung cho các phiên và dữ liệu của nhóm. Phiên có hạn 8 giờ.
Máy chủ giới hạn 4 lượt Kaggle mỗi giờ cho cả nhóm trong một lần chạy dịch vụ.
Tệp gửi lên Kaggle và kết quả được giữ trong tài khoản riêng của nhóm.
Khi máy chủ ngoại tuyến, dùng trang công khai trong tab mới để xem phòng.

Vercel chuyển tiếp `/api/*` qua HTTPS tới dịch vụ `python -m office3d.web.production`
trên loopback cổng 18779. Đặt `OFFICE3D_ROOT` trỏ tới thư mục riêng chứa `access-key`
(khóa ngẫu nhiên 32 byte mã hóa URL-safe, quyền 600), `samples/office_{9,15,7}` và
`state`. Chỉ bật `OFFICE3D_KAGGLE=1` khi đã cấu hình CLI và wheel trên máy chủ.
Thay khóa và khởi động lại dịch vụ để thu hồi tất cả phiên.

Bản web tĩnh và bản cục bộ dùng chung trang chính. Chọn hoặc thả một PLY theo mét hay
`layout.json` để tự mở mặt bằng. Dùng **Xem phòng mẫu** để thử với văn phòng có sẵn đồ đạc.
Chọn **3D** để xoay mô hình mở trần, **2D** để trở về bản vẽ. Dùng **Tải xuống** để lấy
các tệp kết quả hoặc in A4/PDF. Nếu thiếu WebGL 2, vẫn xem và tải được mặt bằng.

Để dùng các công cụ dưới đây trên bản tĩnh, chọn **Hướng dẫn → Mở trình chỉnh sửa riêng**
ở trang đầu, rồi mở tệp trong Home Planner. Giữ **Z dương** cho ba tệp trong
`outputs/demo-3-phong/1-PLY/`. Thử `office_9.ply` trước.

- **Mặt bằng 2D** tự hiện khi mở PLY. Bật hoặc tắt **Hiện điểm quét** để so với bản nét.
  Trong **Thông số**, nhập một cạnh chuẩn và cạnh khác để kiểm tra tỉ lệ.
- **Mô hình 3D** cho phép xem điểm quét, thay đổi độ cao mặt cắt và chuyển sang khung phòng.
  Nhấn M để đo hai điểm trên sàn. Bản quét gốc và phương án bố trí được giữ riêng.
- **Dữ liệu** có bốn phòng mẫu và nút tạo phòng chữ nhật hoặc chữ L. Mở **Nội thất** để
  thêm đồ vào khung phòng, chọn tay cầm di chuyển (G), xoay (R) hoặc nhập số trực tiếp.
  Dùng Ctrl+D để nhân bản, Delete để xoá, Ctrl+Z để hoàn tác, Ctrl+Shift+Z để làm lại.
- **Xuất tệp** có bản nét SVG, PNG, in A4/PDF, JSON và GLB. Với PLY còn có mặt cắt màu
  và GLB điểm quét. Lưu JSON trước khi đổi phòng, giữ lại PLY để xem lại điểm quét.
- Trình duyệt xử lý tại chỗ. PLY chỉ chứa điểm XYZ hoặc XYZRGB, tối đa 64 MB và 1,5 triệu
  điểm. Cần tường song song các trục, đủ dữ liệu sàn, trần và bốn tường. Sai số đã đo
  trên ba phòng dựa trên nhãn cùng lần quét. Cần đo thực tế để xác nhận tỉ lệ ngoài đời.
  JSON 0.1 tối đa 2 MB. Với ảnh, video, dùng GPU trước rồi giải nén lấy JSON. Với phòng
  nhiều góc hoặc cần tự căn hướng, dùng pipeline Python.

Từ thư mục `editor`, chạy `npm run build:studio`. Chạy
`python -m http.server 8162 --bind 127.0.0.1 --directory ../outputs/production/studio`
để xem tại http://127.0.0.1:8162/. Lệnh `npm run build:production` tạo gói Vercel trong
`outputs/production/deploy/.vercel/output/`. Đường dẫn cũ `/studio/` chuyển về trang gốc.
Chỉ triển khai gói tĩnh này. Dữ liệu thử và đầu ra của người dùng được giữ ngoài gói.

## Web demo local (T07)

Build editor và chạy API local để nhận dữ liệu, mở cảnh mẫu, xử lý PLY đã ở đơn vị mét, hoặc chỉnh sửa
`layout.json`:

```bash
cd editor && npm run build
cd .. && .venv/bin/python -m office3d.web --host 127.0.0.1 --port 8000
```

Mở `http://127.0.0.1:8000`. Video và ảnh được lưu theo job rồi đánh dấu `requires_gpu`; chạy notebook
[Colab](notebooks/01_reconstruct_colab.ipynb) hoặc [Kaggle](notebooks/02_reconstruct_kaggle.ipynb)
để tái tạo. Với PLY, có thể bật Kaggle như bên dưới. Dữ liệu và SQLite mặc định nằm dưới
`outputs/web/` (đã bỏ qua trong git); dùng `--data-dir` để đổi vị trí.

Bản cục bộ còn mở trực tiếp ZIP kết quả có `layout.json` ở thư mục gốc. Để đổi trục
đứng trước khi chọn PLY, vào **Hướng dẫn**. Nút **Tệp mới** đưa bạn về trang đầu.

### Chọn nhiều phòng PLY và dựng trên Kaggle

Trên máy có Kaggle CLI đã đăng nhập (`kaggle auth login`), build editor như trên.
Từ thư mục gốc, tạo wheel và bật chế độ xử lý từ xa trên localhost.

```bash
uv build --wheel --out-dir outputs/kaggle
.venv/bin/python -m office3d.web --host 127.0.0.1 --port 8001 --data-dir outputs/defense --kaggle
```

1. Mở [Office3D](http://127.0.0.1:8001/), kiểm tra **Xử lý PLY → Kaggle riêng tư**.
   Bấm **Chọn tệp**, chọn cùng lúc 1–3 PLY theo mét, tổng dưới 512 MB.
   Khi bảo vệ, mở `outputs/demo-3-phong/1-PLY/office_9.ply` với trục Z dương.
   Đây là dữ liệu điểm XYZRGB. Nút **Xem phòng mẫu** mở bản dựng sẵn để dự phòng.
2. Mỗi lượt gửi PLY và wheel thành một dataset riêng tư. Script riêng tư chạy CPU,
   dùng Internet để cài các thư viện của wheel. Giữ máy chủ local chạy trong khi chờ.
   Trang tự nhận kết quả và mở phòng đầu tiên. Có thể lưu URL có tham số `rooms`
   để theo dõi tiếp sau khi tải lại trang hoặc xem lại mà không chạy thêm lượt Kaggle.
3. Dùng **Đổi phòng** trong kết quả để chuyển giữa các tệp vừa chọn, **2D / 3D** để xem
   mặt cắt hoặc mô hình. Nút **Xem phòng mẫu** mở bộ ví dụ độc lập với lần xử lý.
4. Dataset và script kèm đầu ra vẫn lưu trong tài khoản Kaggle. Quản lý chúng tại
   [Datasets](https://www.kaggle.com/datasets) và [Code](https://www.kaggle.com/code).
   Chỉ gửi dữ liệu được phép. Để xử lý PLY ngoại tuyến, chọn **Trên máy** trước khi mở tệp
   hoặc khởi động máy chủ không có `--kaggle`. Nếu Kaggle lỗi, web hiển thị lỗi của lượt đó.

#### Chuẩn bị trước khi bảo vệ

- Kiểm tra `curl -fsS http://127.0.0.1:8001/api/processors` trả `{"kaggle":true}`.
  Nếu đang chạy server trên cổng này, dùng lại server hiện có.
- Khi kết quả xuất hiện, kiểm tra nhãn **Kaggle** và tên tệp trên mặt bằng.
  Chuyển sang **3D**, lưu URL có `?rooms=…&view=3d`. Thử tải lại trang.
  Giữ nguyên `outputs/defense` và chạy lại server với cùng thư mục nếu khởi động lại máy.
- Khi trình bày, chỉ kích thước trên 2D rồi bật 3D, kéo xoay, đổi mặt cắt và tắt
  **Hiện điểm quét** để so với khung tường. Xuất **Điểm quét GLB** để giữ màu bàn ghế.
  Số đo từ S3DIS chưa đối chiếu độc lập bằng thước.
- Nếu Kaggle phải xếp hàng lâu, mở URL đã lưu ở tab khác, nói rõ đây là lượt chạy trước.
  Nếu server không hoạt động, mở `outputs/demo-3-phong/Mo-demo.html` bằng trình duyệt
  có WebGL 2. Các tệp S3DIS và kết quả nội bộ không đi kèm bản clone từ Git.

### Demo trực tiếp bằng bản quét theo mét

Các thao tác kiểm tra lớp điểm và chỉnh sửa dưới đây dùng Office3D Studio.
Từ trang đầu, chọn **Hướng dẫn → Mở trình chỉnh sửa riêng**.

1. Chọn trục đứng trước khi thả một tệp PLY. Giữ Z dương cho S3DIS.
   Web căn trục, dựng sàn và tường từ các điểm vừa nhận, sau đó tự mở mặt bằng.
2. Bỏ chọn **Hiện điểm quét trên mặt bằng** để xem bản nét. Lớp màu trong `section.svg`
   là hình chiếu từ trên xuống của các điểm thấp hơn mặt cắt, mặc định tối đa 1,45 m.
   In A4 dùng lớp đang mở. `floorplan.svg` và `floorplan.png` luôn là bản nét.
3. Trong **Mô hình 3D**, đổi độ cao mặt cắt hoặc chuyển giữa **Bản quét** và **Khung phòng**.
   `scan.glb` giữ tối đa 750.000 điểm với màu nếu có, gồm cả phần trên mặt cắt.
   `scene.glb` chứa sàn và các tường dạng khối. Đồ đạc trong điểm quét chưa được tách thành vật thể.
4. Thả PLY tiếp theo hoặc chọn **Dự án mới**. Chỉ PLY chạy tự động trên CPU.
   Mở lại `layout.json` riêng sẽ chỉ phục hồi hình học mô tả trong JSON.

Dữ liệu thử nội bộ và kết quả đã dựng trên máy chuẩn bị nằm trong
`outputs/demo-3-phong/`. Không đưa dữ liệu S3DIS vào Git hay phát hành kèm mã nguồn.

## Cài đặt trên laptop (bước 3–8, không cần GPU)

Cần [uv](https://docs.astral.sh/uv/) và Node.js 20 trở lên.

```bash
uv sync --extra dev          # tạo .venv Python 3.12, cài lõi + pytest + ruff
uv run pytest                # chạy bộ kiểm thử cục bộ
cd editor && npm ci          # three.js + Vite
```

Bước 2 và 5a cần GPU, chạy trên Google Colab bằng `notebooks/01_reconstruct_colab.ipynb`
(extra `recon` cài MapAnything, ghim theo commit trong `pyproject.toml`).

## Chạy thử với phòng tổng hợp

```bash
uv run office3d synth data/scenes/synth        # đám mây điểm + ground_truth.json
uv run office3d build data/scenes/synth        # layout.json + scene.glb
uv run office3d evaluate data/scenes/synth/layout.json data/scenes/synth/ground_truth.json --max-room-error 0.03
cd editor && npm run build
cd .. && uv run python -m office3d.web         # mở http://127.0.0.1:8000, thả layout.json vào
```

Các lệnh khác: `office3d frames` (tách khung hình), `office3d markers` (sinh marker để in),
`office3d reconstruct` (MapAnything, cần GPU), `office3d align` (quy về mét), `office3d check`.
Xem tham số bằng `uv run office3d <lệnh> --help`.

## Pipeline và phân công

| Bước | Gói | Người | Trạng thái |
| --- | --- | --- | --- |
| 1. Tách khung hình | `capture/` | A | Có |
| 2. Tái tạo camera và điểm 3D | `reconstruct/` | A | MapAnything có lớp bọc; COLMAP còn trống |
| 3. Tỉ lệ mét, căn trục phòng | `scale/` | A | ArUco từ độ sâu và căn trục Manhattan, đã kiểm thử tổng hợp |
| 4. Bố cục phòng | `layout/` | B | Hộp bao và biên phòng Manhattan có kiểm thử tổng hợp |
| 5a. Phân vùng ảnh | `objects/mask_lifting.py` | A | Còn trống |
| 5b. Khớp hộp đồ vật 3D | `objects/mask_lifting.py` | B | Còn trống |
| 6. Ghép asset nội thất | `objects/asset_matcher.py` | B | Bảng tra theo loại có; chưa có asset |
| 7. Xuất file | `export/` | B | Có |
| 8. Trình chỉnh sửa | `editor/` | B | Xem, chọn, di chuyển, xoay, xoá, lưu; chưa có va chạm, đổi asset, thước đo |
| Lớp dữ liệu, lược đồ | `core/` | B, báo cả hai | Có (lược đồ `0.1`) |
| Đánh giá sai số | `evaluate.py` | A | Có |

Các phần "còn trống" là lớp đã có giao diện và gợi ý thuật toán trong docstring,
hiện báo `NotImplementedError`. Mỗi phần nên có kiểm thử dùng `office3d.synth` trước khi
chạy trên dữ liệu thật.

## Quy ước

- Đơn vị mét; hệ phòng có trục z hướng lên, sàn ở z = 0. Camera theo quy ước OpenCV, `Pose` là cam2world.
- glTF dùng trục Y hướng lên; việc đổi trục chỉ nằm ở `export/exporters.py` và `editor/src/layout.js`.
- Đổi lược đồ `layout.json` phải tăng `SCHEMA_VERSION` ở cả `core/scene.py` và `editor/src/layout.js`.
- Mỗi tính năng một nhánh, merge qua pull request, người kia đọc trước khi merge.
- Không commit video, ảnh, đám mây điểm hay trọng số: đặt cảnh trong `data/scenes/` (đã bỏ qua trong git).

## Cấu trúc

```
src/office3d/
  core/          Pose, Intrinsics, Similarity (Umeyama), Plane, OrientedBox, PointCloud, Room, Scene
  capture/       bước 1
  reconstruct/   bước 2: Reconstructor, MapAnythingReconstructor, ColmapReconstructor
  scale/         bước 3: ScaleEstimator, FrameAligner, ArUco
  layout/        bước 4: LayoutEstimator
  objects/       bước 5–6: ObjectDetector3D, AssetMatcher
  export/        bước 7: JsonExporter, GltfExporter
  pipeline.py    ghép các bước, lưu kết quả từng bước vào thư mục cảnh
  synth.py       phòng tổng hợp có đáp án để kiểm thử
  evaluate.py    so với đáp án
  cli.py         lệnh office3d
editor/          trình chỉnh sửa three.js
notebooks/       notebook Colab cho bước cần GPU
tests/           pytest
```
