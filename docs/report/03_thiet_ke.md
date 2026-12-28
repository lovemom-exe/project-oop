# Chương 3. Phân tích và thiết kế hệ thống

## 3.1 Khảo sát và yêu cầu

### Đặt vấn đề và phạm vi

Khi sắp xếp lại văn phòng, người dùng thường phải đo và vẽ lại phòng thủ công trước khi thử bố trí đồ
đạc. Office3D tiếp nhận video hoặc ảnh để tạo dữ liệu tái tạo 3D, dựng mặt bằng có đơn vị mét và cho phép
kiểm tra, chỉnh sửa cảnh trong trình duyệt. Bản web T07 đóng gói các bước hiện có thành một ứng dụng
local để trình diễn, không phải dịch vụ nhiều người dùng.

| Câu hỏi | Nội dung khảo sát |
| --- | --- |
| Who – Ai? | Thành viên nhóm, người cần kiểm tra phương án bố trí văn phòng. |
| What – Cái gì? | Nhận video, ảnh, ZIP ảnh, PLY hoặc `layout.json`; tạo và chỉnh sửa mô hình phòng. |
| Where – Ở đâu? | Trình duyệt và máy cục bộ; suy luận video/ảnh cần chuyển sang Colab/Kaggle có GPU. |
| When – Khi nào? | Trước khi bố trí lại văn phòng hoặc khi cần lưu một phương án sắp xếp. |
| Why – Vì sao? | Giảm thao tác dựng phòng thủ công, giữ quy ước mét và cho phép thử đồ đạc trên cảnh 3D. |
| How – Như thế nào? | Tải dữ liệu, theo dõi job, xử lý PLY mét trên máy, mở cảnh và tải đầu ra. |

Output khảo sát gồm biểu mẫu đầu vào (video/ảnh/PLY/layout), báo cáo trạng thái job, dữ liệu đầu vào và
các file kết quả. Luồng nghiệp vụ gồm chọn dữ liệu, kiểm tra định dạng, chạy bước xử lý phù hợp, kiểm tra
cảnh, chỉnh sửa và xuất file. Phạm vi không gồm tài khoản, lưu cloud, nhiều người dùng, tự nhận diện đồ
vật hay xác định kích thước thật khi thiếu chuẩn mét.

### Yêu cầu chức năng

| Mã | Yêu cầu |
| --- | --- |
| F1 | Tiếp nhận MP4/MOV, ảnh, ZIP ảnh, PLY hoặc `layout.json`; giới hạn loại và kích thước file. |
| F2 | Lưu metadata và trạng thái xử lý; cho phép truy vấn job sau khi tải lại trang. |
| F3 | Xử lý PLY đã ở đơn vị mét bằng pipeline mặt bằng, xuất JSON, SVG, PNG và GLB. |
| F4 | Đưa video/ảnh vào trạng thái `requires_gpu`, chỉ rõ đường chạy notebook Colab/Kaggle. |
| F5 | Mở cảnh mẫu hoặc `layout.json` hợp lệ trong trình xem 3D; cho phép sửa và tải JSON. |
| F6 | Hiển thị các bước, trạng thái, đầu ra và tóm tắt thiết kế/kiểm thử. |
| F7 | Có health check và phục vụ bản build editor từ API local. |

Yêu cầu phi chức năng: không thêm phụ thuộc web; cô lập file theo job; làm sạch tên file và chặn đường
dẫn thoát khỏi thư mục job; không gắn kết quả mẫu vào job video; lưu thời điểm và trạng thái để có thể
truy vết.

## 3.2 Phân tích chức năng

Cây chức năng chia thành ba nhóm quản trị/danh mục/báo cáo và hai nhóm nghiệp vụ, theo hướng dẫn môn học.
Các chức năng bên dưới là chức năng của chương trình; mỗi nhóm con tương ứng một màn hình hoặc luồng API.

```mermaid
flowchart TD
  F1[Office3D local]
  F1 --> F11[Quản trị phiên dựng]
  F1 --> F12[Quản lý dữ liệu]
  F1 --> F13[Tiếp nhận và xử lý]
  F1 --> F14[Xem và hiệu chỉnh cảnh]
  F1 --> F15[Báo cáo và xuất]
  F11 --> F111[Tạo job demo]
  F11 --> F112[Tra cứu trạng thái]
  F12 --> F121[Chọn video / ảnh / PLY]
  F12 --> F122[Kiểm tra metadata file]
  F13 --> F131[Xử lý PLY mét]
  F13 --> F132[Hướng dẫn chạy notebook trên GPU]
  F14 --> F141[Mở layout.json]
  F14 --> F142[Di chuyển / xoay / xóa đồ vật]
  F14 --> F143[Tải layout đã sửa]
  F15 --> F151[Xem artefact]
  F15 --> F152[Tải JSON / GLB / mặt bằng]
```

### Sơ đồ thực thể liên kết

Mô hình web local gồm `Job` và `JobFile`. Job là một lần xử lý; các bản ghi file đầu vào liên kết tới
job, còn artifact đầu ra được liệt kê trong job và lưu thành file trong thư mục riêng. Cảnh trong
`layout.json` gồm các thực thể miền `Scene`, `Room`, `Wall`, `Opening` và `FurnitureItem`; chúng được
tuần tự hóa thành JSON thay vì nhân bản thành các bảng quan hệ.

```mermaid
erDiagram
  JOB ||--o{ JOB_FILE : receives
  JOB {
    string id PK
    string input_kind
    string original_name
    string job_dir
    string artifacts
    string status
    datetime created_at
    datetime updated_at
    string message
  }
  JOB_FILE {
    string file_id PK
    string job_id FK
    string original_name
    string stored_name
    string kind
    datetime created_at
    integer size_bytes
  }
```

Quan hệ `Job`–`JobFile` là 1–0..n: một job có thể chưa có file hoặc nhận nhiều file; mỗi file thuộc một
job. `jobs.id` và `job_files.file_id` là khóa chính; `job_files.job_id` là khóa ngoại tới `jobs.id` với
`ON DELETE CASCADE`. Không có quan hệ n–n trong phạm vi local: mỗi file đầu vào thuộc một job. Artifact
không có bảng riêng ở MVP; tên artifact nằm trong trường JSON của job và file được lưu trong thư mục job.
Vì vậy quan hệ artifact không được thể hiện như khóa ngoại SQLite.

### Sơ đồ luồng dữ liệu

Ở mức ngữ cảnh, người dùng gửi file và yêu cầu tới ứng dụng web; ứng dụng trả trạng thái và kết quả. Ở mức
chi tiết, API kiểm tra file, ghi file cùng metadata, sau đó gọi pipeline khi dữ liệu là PLY mét. Video/ảnh
được giữ trong job với trạng thái yêu cầu GPU; web không giả lập suy luận.

```mermaid
flowchart LR
  U[Người dùng] -->|file / lệnh| W[Trình duyệt Office3D]
  W -->|HTTP| A[API local]
  A -->|trạng thái / JSON| W
  A -->|metadata job| D[(SQLite)]
  A -->|upload / artifact| S[(Thư mục job)]
  A -->|PLY mét| P[Pipeline hình học]
  P -->|layout, SVG, PNG, GLB| S
  A -->|trạng thái requires_gpu| W
  U -->|tải đầu vào / tải kết quả| G[Notebook Colab / Kaggle]
  G -->|người dùng tải rồi nhập lại| U
```

## 3.3 Kiến trúc và thiết kế hướng đối tượng

Ứng dụng web có ba lớp. Lớp giao diện là editor chạy trong trình duyệt, chịu trách nhiệm chọn file,
hiển thị trạng thái và chỉnh sửa cảnh. Lớp xử lý gồm HTTP handler, dịch vụ job và pipeline Office3D.
Lớp dữ liệu gồm SQLite lưu metadata và hệ thống file lưu upload/kết quả. SQLite không chứa nội dung file.
Ranh giới giữa API và pipeline giúp giao diện không phụ thuộc vào thư viện hình học hoặc GPU.

```mermaid
flowchart TB
  UI[Giao diện trình duyệt<br/>editor + three.js]
  API[Lớp xử lý<br/>HTTP API + WebApplication + Pipeline]
  DB[(SQLite<br/>job và metadata)]
  FS[(Thư mục dữ liệu<br/>upload và artifact)]
  GPU[Colab / Kaggle GPU<br/>chạy notebook thủ công]
  UI <--> API
  API <--> DB
  API <--> FS
  UI -. người dùng chuyển tệp .-> GPU
  GPU -. người dùng nhập lại kết quả .-> UI
```

Thiết kế hướng đối tượng của pipeline giữ các bước sau giao diện chiến lược. `Pipeline` nhận
`Reconstructor`, `ScaleEstimator`, `FrameAligner`, `LayoutEstimator`, detector và exporter qua hàm khởi
tạo (Strategy, Dependency Injection). Adapter cô lập MapAnything và các thư viện nặng. `Similarity`,
`Pose`, `OrientedBox` là value object bất biến. `Scene` chứa `Room` và danh sách đồ vật; `Room` chứa
`Wall` và `Opening`. `Scene.validate` kiểm tra bất biến trước khi xuất JSON.

```mermaid
sequenceDiagram
  actor U as Người dùng
  participant UI as Editor
  participant API as API / WebApplication
  participant DB as SQLite
  participant FS as Thư mục job
  participant P as Pipeline
  U->>UI: Chọn PLY mét
  UI->>API: Tạo job và upload
  API->>FS: Lưu file theo job
  API->>DB: Lưu trạng thái processing
  API->>P: Căn trục và ước lượng mặt bằng
  P->>FS: Ghi layout, SVG, PNG, GLB
  API->>DB: Cập nhật trạng thái completed
  UI->>API: Lấy trạng thái và layout
  API-->>UI: Job + layout.json
  UI-->>U: Hiển thị mô hình để kiểm tra
```

## 3.4 Mô hình dữ liệu

`layout.json` phiên bản 0.1 là hợp đồng giữa Python và editor, không đổi schema trong T07. File ghi
`version`, `units = meter`, `up_axis = z`, thông tin phòng, đồ vật và provenance. Tường có id theo cạnh
đa giác; cửa liên kết tới tường bằng `wall`; đồ vật có id duy nhất, tâm, kích thước, góc quay và độ tin
cậy. Cấu trúc đầy đủ nằm trong [đặc tả schema](../LAYOUT_SCHEMA.md).

Trong hệ phòng, sàn ở z = 0 và z hướng lên; camera theo OpenCV, `Pose` là cam2world. Editor đổi
(x, y, z) thành (x, z, -y) tại biên three.js. Hộp đồ vật chỉ xoay quanh trục đứng vì phạm vi giả định
đồ đặt trên sàn; biểu diễn này đủ cho bố trí mặt bằng, nhẹ hơn mesh tùy ý và giúp kiểm tra va chạm.

## 3.5 Thiết kế giao diện

Trang chính dùng chung cho hai bản. Khi người dùng chọn hoặc thả tệp, Office3D hiển thị tên
tệp và công đoạn đang chạy. Mặt bằng 2D mở trước để đọc số đo cả khi thiếu WebGL. Người dùng
chuyển sang 3D bằng một lần nhấn, xoay mô hình và tải kết quả từ cùng một thanh công cụ.
Ảnh và video dẫn tới hướng dẫn chạy GPU trên Kaggle hoặc Colab.

Mục **Hướng dẫn** dẫn tới trình chỉnh sửa riêng. Người bố trí phòng có thể mở Home Planner,
chọn mẫu hoặc tạo phòng theo số đo, nhập PLY hay JSON, rồi sửa nội thất ngay trong trình duyệt.
Office3D Studio kết nối API Python để lưu từng phiên, chạy quy trình hình học và nhận dữ liệu
cần GPU. Người dùng tự chuyển tệp sang notebook và nhập lại kết quả khi chạy xong.

| Việc cần làm | Home Planner | Office3D Studio |
| --- | --- | --- |
| Bắt đầu | Chọn phòng mẫu, tạo phòng hoặc mở PLY/JSON. | Chọn tệp hoặc mở mẫu tổng hợp. |
| Kiểm tra phòng | Xem mặt bằng, bản quét và số đo. | Kiểm tra trạng thái phiên, bản vẽ và mô hình. |
| Sửa đồ vật | Chọn theo tên hoặc trên hình, đổi vị trí, góc và kích thước. | Chọn theo tên hoặc trên hình, nhập X, Y và góc. |
| Giữ kết quả | Xuất JSON để mở lại, tải bản vẽ hoặc in A4. | Tải JSON đã sửa, cập nhật mặt bằng và tải kết quả. |

Khi chỉnh sửa, danh sách hiển thị loại đồ vật và mã định danh để phân biệt hai bàn cùng loại.
Người dùng có thể chọn bằng bàn phím, nhập tọa độ theo mét và góc theo độ. Nếu chân đồ vật
vượt khỏi sàn, giao diện giữ cảnh hợp lệ gần nhất và đề nghị đổi vị trí hoặc kích thước.
Cách nhập số cũng giúp đặt chính xác một đồ vật nhỏ khi khó chọn bằng chuột.

Trên màn hình hẹp, nút đổi góc nhìn và công cụ lát cắt có vùng chạm riêng. Phím Esc đóng
danh sách xuất tệp và đưa tiêu điểm về nút mở. Khi bản vẽ nhận tiêu điểm, phím cộng, trừ và
phím mũi tên điều khiển tỉ lệ và vị trí. Phím Home đưa bản vẽ về khung ban đầu.

Nhóm dùng hướng dẫn nút và đầu vào tệp của USWDS, đối chiếu một số tiêu chí WCAG 2.2 mức A và AA.
Các tiêu chí gồm bố cục ở 320 CSS px (1.4.10), bàn phím (2.1.1), tiêu điểm (2.4.7, 2.4.11),
thao tác thay thế kéo thả (2.5.7), kích thước mục tiêu (2.5.8) và tên điều khiển (4.1.2).
Việc rà soát giữ tiếng Việt, đơn vị mét và quy ước tọa độ của dự án.
