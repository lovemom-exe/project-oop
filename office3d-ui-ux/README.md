# office3d Home Planner — Gói Giao diện UI/UX & Web Studio 3D

Thư mục này đóng gói gọn toàn bộ mã nguồn **Giao diện Web UI/UX 3D (`editor/`)** cùng **tầng kết nối Web API (`src/office3d/web/` & các mô-đun phục vụ Web Studio)** của dự án `office3d`, đã loại bỏ hoàn toàn `node_modules/`, `dist/`, `__pycache__/` và dữ liệu video nặng để sẵn sàng đẩy thẳng lên GitHub.

---

## 1. Cấu trúc thư mục

```text
office3d-ui-ux/
├── .gitignore                 # Loại trừ node_modules, dist, cache và dữ liệu video/3D nặng
├── README.md                  # Hướng dẫn chạy thử và đẩy lên GitHub
├── editor/                    # Giao diện Web UI/UX Home Planner 3D (Vite + Three.js)
│   ├── index.html             # Bố cục 3 phân khu: Thiết kế 3D, Video & Ảnh, Dựng cảnh 3D + Guide Bar
│   ├── package.json           # Cấu hình gói npm (three 0.187.0, vite 8.3.8)
│   ├── package-lock.json
│   ├── vite.config.js         # Proxy /api sang máy chủ Python cổng 8000 khi phát triển
│   ├── public/                # Ảnh minh hoạ UI & 4 mẫu mặt bằng layout.json v0.1
│   ├── src/                   # Mã nguồn UI/UX & tương tác 3D
│   │   ├── main.js            # Điều phối giao diện, kéo thả nội thất, tạo phòng tuỳ chọn, dựng 3D
│   │   ├── styles.css         # Thiết kế giao diện phong cách Home Planner sáng sủa
│   │   ├── models3d.js        # Dựng hình học nội thất 3D chi tiết & chất liệu sàn/tường/cửa kính
│   │   ├── catalog.js         # Thư viện 11 danh mục đồ đạc văn phòng chuẩn kích thước mét
│   │   ├── layout.js          # Đọc/ghi lược đồ layout.json v0.1 & chuyển hệ toạ độ Z-up <-> Y-up
│   │   ├── geometry2d.js      # Kiểm tra va chạm OBB theo định lý trục tách (SAT) & đa giác chữ L
│   │   ├── history.js         # Hoàn tác / Làm lại (Undo / Redo 50 bước)
│   │   └── api.js             # Giao tiếp REST API với chế độ tự chuyển sang chạy độc lập trên trình duyệt
│   └── test/                  # Bộ kiểm thử đơn vị JavaScript (node --test)
├── src/office3d/              # Các mô-đun Python kết nối Web Studio & dựng phòng 3D từ ảnh/video
│   ├── cli.py                 # Bổ sung lệnh `office3d serve`
│   ├── web/                   # Máy chủ REST API & phục vụ giao diện tĩnh (`server.py`)
│   ├── capture/               # Tách khung hình video & đọc/ghi ảnh an toàn đường dẫn tiếng Việt
│   ├── core/pointcloud.py     # Đọc/ghi đám mây điểm .ply an toàn đường dẫn Unicode
│   ├── scale/aruco.py         # Sinh & nhận diện Marker ArUco
│   ├── reconstruct/           # `OpenCvReconstructor` dựng phòng 3D đa góc nhìn trên CPU
│   └── objects/               # `ImageCueObjectDetector` gợi ý nội thất 3D chống chồng lấn SAT
└── tests/                     # Kiểm thử tự động cho tầng Web API & xử lý đường dẫn tiếng Việt
```

---

## 2. Chạy kiểm thử & chạy giao diện

### Chạy độc lập phần Frontend UI/UX (chỉ cần Node.js >= 20)
```bash
cd editor
npm install
npm test
npm run dev
```
Mở `http://localhost:5173` (hoạt động ngay ở **Chế độ trình duyệt** kể cả khi chưa bật Python).

### Chạy trọn bộ Web Studio kết nối Backend Python (từ thư mục gốc dự án `office3d`)
```bash
cd editor && npm install && npm run build && cd ..
office3d serve --host 127.0.0.1 --port 8000
```
Mở `http://127.0.0.1:8000`.

---

## 3. Hai cách đẩy lên GitHub

### Cách A — Đẩy thư mục `office3d-ui-ux` lên một Repository GitHub riêng cho phần UI/UX
Mở Terminal / PowerShell ngay trong thư mục `office3d-ui-ux`:

```bash
cd office3d-ui-ux
git init
git branch -M main
git add .
git commit -m "feat(ui): đóng gói giao diện Web Studio Home Planner 3D"
git remote add origin https://github.com/<tai-khoan-cua-ban>/<ten-repo>.git
git push -u origin main
```

### Cách B — Ghép vào nhánh (branch) của Repository chung cả nhóm (`project-oop`)
Vì cấu trúc bên trong `office3d-ui-ux/` giữ nguyên đường dẫn chuẩn của dự án (`editor/`, `src/office3d/...`, `tests/...`), bạn chỉ cần sao chép đè vào thư mục đã `git clone` của nhóm:

```bash
git clone https://github.com/<nhom-cua-ban>/<repo-du-an>.git
cd <repo-du-an>
git checkout -b feat/web-ui-home-planner
# Sao chép các thư mục editor/, src/, tests/ từ office3d-ui-ux đè vào đây, sau đó:
git status
git add editor src tests
git commit -m "feat(web-ui): thêm giao diện Home Planner 3D và dựng phòng từ ảnh/video"
git push -u origin feat/web-ui-home-planner
```
