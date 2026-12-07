# T07 · Web demo Office3D và báo cáo theo hướng dẫn HTTTQL

- Chủ nhiệm: Nguyễn Minh Hoàng
- Phụ thuộc: T03 editor, T06 pipeline mặt bằng
- Tài liệu: `HuongdanXDHTTTQLv1_1.pdf` (HUST, 5 bước khảo sát, phân tích, thiết kế, cài đặt, kiểm thử)

## Mục tiêu

Đóng gói các bước hiện có thành web local để demo: nhận video/ảnh/PLY, theo dõi trạng thái job,
xem và chỉnh sửa cảnh 3D, tải đầu ra. Đồng thời hoàn thiện chương phân tích-thiết kế, cài đặt,
thực nghiệm và kết luận theo hướng dẫn báo cáo. Không tuyên bố xử lý video trên máy không GPU.

## Chức năng và giới hạn

- Giao diện tiếp nhận MP4/MOV, ảnh, ZIP ảnh, PLY, hoặc `layout.json`; có thể mở cảnh demo mẫu.
- API local không phụ thuộc thư viện web mới; lưu job và metadata bằng SQLite, lưu file theo job.
- PLY mét được đưa qua pipeline mặt bằng hiện có. Video/ảnh được tiếp nhận và lưu để chạy trên GPU
  từ xa; trạng thái phải ghi rõ đang chờ GPU và hướng dẫn notebook Colab/Kaggle hiện có.
- Cảnh mẫu và kết quả PLY mở được trong editor; giữ nguyên `layout.json` schema 0.1; tải JSON.
- Giao diện thể hiện tiến trình 5 bước, đầu ra phiên và tóm tắt phần phân tích/thiết kế/kiểm thử.
- API phục vụ `editor/dist` và có health check.

## Thiết kế và kiểm thử

- Dùng `ThreadingHTTPServer`, `sqlite3`, `email`/`json` và thư viện chuẩn Python; không thêm phụ thuộc.
- Tách xử lý HTTP, kho job và chạy pipeline; không đặt dữ liệu upload hoặc DB vào source.
- Kiểm thử với `tmp_path`, không chạy mạng/GPU. Bao gồm upload có tên file nguy hiểm, loại file sai,
  trạng thái job, tạo demo, PLY tổng hợp, JSON schema hợp lệ, và health check.
- Editor kiểm thử luồng API với fetch giả hoặc hàm giao tiếp tách riêng; không thêm phụ thuộc npm.

## Phạm vi file

- `docs/ai/tasks/T07-web-demo.md`.
- `src/office3d/web/**`.
- `tests/test_web.py`.
- `editor/index.html`, `editor/src/**`, `editor/test/**`, `editor/package.json` (chỉ `scripts`).
- `docs/report/03_thiet_ke.md`, `docs/report/04_cai_dat.md`,
  `docs/report/05_thuc_nghiem.md`, `docs/report/06_ket_luan.md`.
- `README.md` (thêm cách chạy web demo).

Không sửa schema, notebook, mô hình/thuật toán lõi hoặc `LICENSES.md`; không thêm phụ thuộc;
không commit, push, đổi nhánh hay chạy GPU thật.

## Tiêu chí nghiệm thu

1. `python -m office3d.web --help` và chạy local; `/api/health` trả JSON, root phục vụ editor build.
2. API nhận video/ảnh/ZIP/PLY/layout JSON với giới hạn kích thước và extension; tên file được làm sạch,
   upload path không thoát khỏi thư mục job, metadata lưu qua SQLite.
3. Demo mẫu hoàn tất và trả `layout.json` hợp lệ schema 0.1; upload PLY tổng hợp dùng pipeline thật,
   xuất được `layout.json`, SVG, PNG và GLB.
4. Video/ảnh không chạy GPU cục bộ thì ở trạng thái `requires_gpu`, có hướng dẫn Colab/Kaggle; tuyệt đối
   không hiển thị trạng thái hoàn tất hoặc kết quả mẫu như thể đến từ video đã tải lên.
5. Editor mở được JSON từ API, hiển thị mô hình, chỉnh sửa và tải lại JSON; giao diện responsive.
6. Báo cáo đáp ứng 5 phần trong PDF: khảo sát 4W1H; cây chức năng, ERD (cardinality, PK/FK), DFD;
   thiết kế UI và kiến trúc; cài đặt/quy ước; ca kiểm thử và giới hạn được nêu rõ.
7. `.venv/bin/ruff format src tests`, `.venv/bin/ruff check src tests`, `.venv/bin/pytest -q`,
   `cd editor && npm run build && npm test` đều qua.

## Không làm

- Không tích hợp tài khoản, đa người dùng, lưu cloud, thanh toán hoặc triển khai public.
- Không nhận diện đồ vật tự động, không tự suy ra kích thước thật khi thiếu marker/chuẩn mét.
- Không giả lập tiến trình GPU hoặc gắn cảnh mẫu vào job video người dùng.
