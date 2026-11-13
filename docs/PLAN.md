# Kế hoạch: Hệ thống mô phỏng văn phòng 3D từ ảnh/video

Cập nhật 13/11/2026 · Nguyễn Minh Hoàng, Chu Đức Chính

File này là bản kế hoạch chính thức của nhóm. Mọi thay đổi kế hoạch sửa trực tiếp ở đây qua pull request.

## Tóm tắt và khuyến nghị

Nhóm dựng một **bản sao tham số** của văn phòng, không phải một khối lưới 3D chụp nguyên. Phòng là sàn
và tường có số đo mét; mỗi đồ vật là một đối tượng riêng có loại, vị trí và kích thước. Chỉ dạng này
mới cho khách di chuyển và thay đồ đạc.

Ba điều quyết định thành bại:

- **Tỉ lệ mét không tự có.** Video quay bằng một camera chỉ cho hình dạng đúng, không cho kích thước thật.
  Phải có vật chuẩn trong cảnh (marker ArUco, tờ A4, hoặc một cạnh đo bằng thước) để quy ra mét.
- **Không huấn luyện mô hình từ đầu.** Hai người dùng GPU Colab, nên phần nặng (ước lượng camera, độ sâu,
  phân vùng ảnh) dùng mô hình có sẵn. Phần tự viết là hình học, tỉ lệ, bố cục, xuất file và trình chỉnh sửa;
  đây cũng là phần chấm điểm OOP.
- **Giấy phép thu hẹp lựa chọn.** Nhiều mô hình mạnh nhất chỉ cho phép dùng phi thương mại. Dự án ưu tiên
  các lựa chọn BSD, MIT, Apache; danh sách đã kiểm nằm trong [`LICENSES.md`](../LICENSES.md).

Kết quả bàn giao: `layout.json` và `scene.glb`, kèm trình xem và chỉnh sửa chạy trên trình duyệt.
Mục tiêu: sai số kích thước phòng không quá 3 % so với thước dây, tức khoảng 15 cm trên bức tường 5 m.

## Bài toán và phạm vi

| Hạng mục | Nội dung |
| --- | --- |
| Đầu vào | Video 1–3 phút quay bằng điện thoại, hoặc 80–200 ảnh; kèm marker ArUco đã biết kích thước |
| Đầu ra 1 | `layout.json`: kích thước phòng, đa giác sàn, tường, cửa, danh sách đồ vật (loại, tâm, kích thước, góc xoay). Đặc tả: [LAYOUT_SCHEMA.md](LAYOUT_SCHEMA.md) |
| Đầu ra 2 | `scene.glb` (glTF 2.0 nhị phân): sàn, từng tường và từng đồ vật là một node riêng, đơn vị mét |
| Đầu ra 3 | Trình chỉnh sửa trên trình duyệt: di chuyển, xoay, xoá, thay đồ vật, đo khoảng cách, lưu lại JSON |

Ba mức hoàn thành, làm xong mức dưới mới lên mức trên:

1. **Bắt buộc.** Phòng hình hộp hoặc đa giác đơn giản, đúng số đo. Đồ vật chính (bàn, ghế, tủ, kệ, sofa)
   hiện dưới dạng hộp có nhãn và kích thước. Trình chỉnh sửa di chuyển được hộp.
2. **Nên có.** Mỗi hộp được thay bằng mô hình nội thất lấy từ thư viện, co giãn theo kích thước hộp.
   Phát hiện cửa ra vào và cửa sổ.
3. **Mở rộng.** Vật liệu sàn và tường lấy từ ảnh thật. Lớp Gaussian splatting làm nền để so sánh với bản tham số.

Không làm: huấn luyện mô hình mới, tái tạo chính xác hình dạng từng món đồ, phòng nhiều tầng,
vật trong suốt hoặc phản chiếu mạnh, chạy thời gian thực.

Tiêu chí kiểm chứng:

- Chiều dài, rộng, cao của phòng sai không quá 3 % so với thước dây.
- Kích thước và vị trí đồ vật lớn sai không quá 10 cm.
- Tìm đúng ít nhất 80 % số đồ vật lớn trong phòng thử.

## Kiến thức nền cần nắm

| Mảng | Cần hiểu | Dùng ở bước | Đọc gì |
| --- | --- | --- | --- |
| Hình học camera | Mô hình pinhole, ma trận nội K và ngoại [R\|t], phép chiếu, méo ống kính, hệ toạ độ | Mọi bước | Hartley & Zisserman, *Multiple View Geometry*, ch. 6–9; Szeliski, *Computer Vision* |
| Structure from Motion | Đặc trưng và khớp ảnh, hình học epipolar, tam giác hoá, bundle adjustment, vì sao tỉ lệ bị mơ hồ | 2 | Bài báo COLMAP (Schönberger, CVPR 2016) và tài liệu COLMAP |
| Đại số tuyến tính số | SVD, bình phương tối thiểu, RANSAC, PCA, phép đồng dạng 7 bậc tự do (Umeyama) | 3, 4 | Đã cài trong `core/geometry.py`: `Similarity.estimate`, `Plane.from_points` |
| Xử lý đám mây điểm | Lọc nhiễu, voxel downsample, pháp tuyến, DBSCAN, hộp bao có hướng, giả thiết Manhattan | 3, 4, 5 | Tài liệu Open3D |
| Tái tạo dày và mô hình học sâu | Multi-view stereo, độ sâu, mô hình feed-forward (DUSt3R, VGGT, MapAnything), NeRF và 3DGS ở mức khái niệm | 2 | Bài báo 3DGS (Kerbl, 2023); README của VGGT và MapAnything |
| Hiểu cảnh và đồ hoạ | Phát hiện và phân vùng ảnh theo từ khoá, nâng mặt nạ 2D lên 3D; glTF 2.0, raycasting trong three.js | 5, 7, 8 | Đặc tả glTF 2.0; three.js manual |

Không cần học sâu cách huấn luyện mạng; cần hiểu đủ để biết mỗi mô hình nhận gì, trả gì, và sai ở đâu.

Một điểm phải hiểu thật kỹ là **mơ hồ tỉ lệ**. Từ ảnh đơn thuần, một căn phòng 5 m và một mô hình thu nhỏ
50 cm cho ra cùng một chuỗi ảnh. SfM chỉ trả về hình dạng đúng đến một hệ số nhân chưa biết.
Công thức quy đổi khi có vật chuẩn:

```math
s = \frac{d_{\text{thật}}}{d_{\text{tái tạo}}}, \qquad \mathbf{X}_{\text{mét}} = s\,\mathbf{R}\,\mathbf{X}_{\text{tái tạo}} + \mathbf{t}
```

Ở đây s là hệ số tỉ lệ, R và t xoay và tịnh tiến cảnh sao cho sàn nằm trên mặt z = 0 và tường song song với trục toạ độ.

## Quy trình kỹ thuật

```mermaid
flowchart TB
  s0["0 · Quay và đo<br/>video, marker, số đo tay"]
  subgraph colab["Google Colab (GPU)"]
    s1["1 · Tách khung hình"]
    s2["2 · Tái tạo camera<br/>tư thế, độ sâu, điểm 3D"]
    s5a["5a · Phân vùng ảnh<br/>mặt nạ đồ vật có nhãn"]
  end
  subgraph laptop["Laptop, không cần GPU"]
    s3["3 · Tỉ lệ mét, căn trục<br/>points_metric.ply"]
    s4["4 · Bố cục phòng"]
    s5b["5b · Hộp đồ vật 3D"]
    s6["6 · Ghép asset"]
    s7["7 · Xuất file<br/>layout.json, scene.glb"]
  end
  subgraph browser["Trình duyệt"]
    s8["8 · Trình chỉnh sửa"]
  end
  s0 --> s1 --> s2 --> s3
  s1 --> s5a --> s5b
  s3 --> s4 --> s7
  s3 --> s5b --> s6 --> s7 --> s8
```

Bước 3 là điểm hội tụ: cả nhánh bố cục lẫn nhánh đồ vật đều dùng đám mây điểm đã quy ra mét.

| # | Bước | Công cụ có sẵn | Phần tự viết | Kết quả trung gian | Trạng thái 13/11 |
| --- | --- | --- | --- | --- | --- |
| 0 | Quay và đo | Điện thoại, thước dây, marker ArUco in giấy | Quy trình quay, phiếu đo ([CAPTURE_PROTOCOL.md](CAPTURE_PROTOCOL.md)) | Video, bảng số đo thật | Có quy trình; sinh marker bằng `office3d markers` |
| 1 | Tách và lọc khung hình | OpenCV | Giữ khung nét nhất mỗi cửa sổ, bỏ khung mờ theo phương sai Laplacian | 100–200 ảnh | Xong |
| 2 | Camera và đám mây điểm | MapAnything (chính), COLMAP (đối chứng) | Lớp bọc thống nhất hai công cụ | Tư thế camera, độ sâu, đám mây điểm | MapAnything có lớp bọc, chưa chạy trên dữ liệu thật; COLMAP còn trống |
| 3 | Tỉ lệ mét và căn trục | OpenCV ArUco, Open3D | Hệ số s từ marker, RANSAC mặt sàn, khung Manhattan | `points_metric.ply` | Phát hiện marker 2D xong; nâng lên 3D và căn trục còn trống |
| 4 | Bố cục phòng | Open3D | Khớp mặt phẳng tường, chiếu xuống sàn, khớp đa giác, chiều cao trần | Đa giác sàn, danh sách tường | Mốc so sánh hộp bao xong; khớp mặt phẳng còn trống |
| 5 | Đồ vật | Grounding DINO và SAM 2 qua `transformers` | Chiếu mặt nạ lên 3D, gộp qua nhiều ảnh, khớp hộp bao có hướng | Danh sách hộp có nhãn | Còn trống |
| 6 | Ghép mô hình nội thất | Thư viện asset CC0 | Chọn asset theo loại, co giãn theo hộp | Mỗi hộp gắn một asset | Bảng tra theo loại xong; chưa có asset |
| 7 | Xuất file | trimesh, shapely | `JsonExporter`, `GltfExporter` | `layout.json`, `scene.glb` | Xong |
| 8 | Trình chỉnh sửa | three.js | Kéo thả, xoay, bám sàn, chặn xuyên tường, đổi asset, thước đo, lưu JSON | Ứng dụng web | Xem, chọn, di chuyển, xoay, xoá, lưu xong |

Bốn ghi chú quyết định chất lượng:

- **Quay cho đúng (bước 0).** Đi chậm một vòng kín quanh phòng, máy ngang, luôn thấy cả sàn lẫn chân tường,
  bật hết đèn. Dán 2–3 marker ArUco lên sàn và tường. Đo tay hai cạnh tường và chiều cao trần làm số liệu đối chứng.
- **Hai đường cho bước 2.** MapAnything chạy một lượt, trả luôn độ sâu dày và xuất được định dạng COLMAP.
  COLMAP chậm hơn nhưng là chuẩn đối chứng lâu năm. Cả hai cài cùng giao diện `Reconstructor` để đổi qua lại.
- **Tỉ lệ được kiểm hai lần (bước 3).** Hệ số từ marker là giá trị chính; tỉ lệ mét mà MapAnything tự dự đoán
  là giá trị phụ. Lệch nhau nhiều thì báo lỗi thay vì im lặng xuất file.
- **Đồ vật là bước khó nhất (bước 5).** Ghế bị bàn che, tủ dính tường, màn hình phản chiếu. Ràng buộc hộp
  chỉ xoay quanh trục đứng và đáy chạm sàn giúp kết quả ổn định hơn nhiều.

## So sánh các hướng tiếp cận

Chọn hướng B: pipeline hình học tự lắp từ các mô hình có sẵn. Đây là hướng duy nhất vừa cho đồ vật chỉnh sửa
được, vừa chạy trên Colab miễn phí, vừa có đủ phần tự viết để chấm OOP.

| Hướng | Cho ra gì | Sửa được đồ đạc | Số đo mét | Chạy trên GPU 16 GB | Vai trò trong đồ án |
| --- | --- | --- | --- | --- | --- |
| A. Lưới hoặc Gaussian splatting nguyên khối | Hình ảnh rất giống thật | Không: cả phòng là một bề mặt | Chỉ khi căn tỉ lệ thêm | Có | Lớp nền so sánh, mức mở rộng |
| **B. Pipeline hình học tham số** | Sàn, tường, hộp đồ vật, asset thay thế | Có | Có, qua vật chuẩn | Có | **Hướng chính** |
| C. SpatialLM đầu-cuối | Tường, cửa, cửa sổ, hộp đồ vật thuộc 59 loại | Có | Đòi đầu vào đã là mét và đã căn trục | Chưa rõ: README không nêu VRAM | Đối chứng cho bước 4–5; trọng số chỉ phi thương mại |
| D. Hệ thống trọn gói (LiteReality, AHa-3D) | Cảnh Blender có nội thất và vật liệu | Có | Có | Không: cả hai nhắm GPU 24 GB | Đọc để học kiến trúc, không cài |
| E. Ứng dụng LiDAR (Apple RoomPlan, Polycam) | Bố cục phòng chính xác cao | Có | Có, nhờ cảm biến | Không cần GPU | Số liệu đối chứng nếu mượn được iPhone Pro |

Vì sao không cài một repo trọn gói rồi dùng luôn:

- LiteReality nhận dữ liệu RGB-D từ iPhone có LiDAR, không nhận video thường; cần GPU 24 GB và kho vật liệu khoảng 200 GB.
- AHa-3D nhận video thường nhưng do một coding agent điều khiển và mới kiểm thử trên GPU 96 GB.
- SpatialLM gần bài toán nhất nhưng chỉ thay bước 4–5; các bước 1–3 và 7–8 vẫn phải tự làm.
- Nếu phần lớn kết quả đến từ một lệnh gọi repo ngoài, đồ án không còn gì để trình bày thiết kế lớp và thuật toán.

## Repo tham khảo

Không có repo nào giải trọn bài toán trên GPU 16 GB; dưới đây là các mảnh tốt nhất cho từng bước.
Giấy phép đã kiểm ngày 13/11/2026 qua GitHub API, PyPI và Hugging Face; chi tiết trong [`LICENSES.md`](../LICENSES.md).

### Cài và gọi trực tiếp trong code

| Repo | Làm gì | Bước | Giấy phép |
| --- | --- | --- | --- |
| [MapAnything](https://github.com/facebookresearch/map-anything) | Từ ảnh ra tư thế camera, độ sâu, đám mây điểm có tỉ lệ mét; xuất COLMAP và GLB | 2 | Code Apache-2.0; dùng checkpoint `facebook/map-anything-apache`, không dùng bản CC-BY-NC |
| [COLMAP](https://github.com/colmap/colmap) | SfM và MVS cổ điển, chuẩn đối chứng | 2 | BSD |
| [Open3D](https://github.com/isl-org/Open3D) | Đám mây điểm: lọc, RANSAC mặt phẳng, DBSCAN, hộp bao | 3–5 | MIT |
| [OpenCV](https://github.com/opencv/opencv) | Tách khung hình, phát hiện marker ArUco | 1, 3 | Apache-2.0 |
| [Transformers](https://github.com/huggingface/transformers) | Grounding DINO và SAM 2 không cần build CUDA | 5 | Apache-2.0 (trọng số cũng Apache-2.0) |
| [trimesh](https://github.com/mikedh/trimesh) | Dựng lưới và xuất glTF từ Python | 7 | MIT |
| [three.js](https://github.com/mrdoob/three.js) | Hiển thị, `TransformControls`, raycasting | 8 | MIT |
| [Kenney Furniture Kit](https://kenney.nl/assets/furniture-kit), [Poly Haven](https://polyhaven.com/models) | Mô hình nội thất làm asset thay thế | 6 | CC0 (kiểm lại khi tải về) |

### Đọc để học, hoặc chạy làm đối chứng

| Repo | Đáng học điều gì | Giới hạn | Giấy phép |
| --- | --- | --- | --- |
| [SpatialLM](https://github.com/manycore-research/SpatialLM) | Gần bài toán nhất: đám mây điểm vào, ra tường, cửa, cửa sổ và hộp đồ vật 59 loại. `EXAMPLE.md` mô tả đúng quy trình video → đám mây điểm → căn trục → căn tỉ lệ | Đầu vào phải là PLY đã căn trục z và đơn vị mét; VRAM không được nêu | Trọng số 1.1 CC-BY-NC-4.0 |
| [LiteReality](https://github.com/LiteReality/LiteReality) | Kiến trúc bốn tầng: hiểu cảnh, truy xuất nội thất, gán vật liệu, dựng cảnh | Cần iPhone LiDAR, GPU 24 GB | Apache-2.0 |
| [AHa-3D](https://github.com/KevinXu02/aha-3d) | Video phòng → cảnh Blender chỉnh sửa được, có ví dụ văn phòng | Do coding agent điều khiển; mới thử trên GPU 96 GB | Code Apache-2.0 |
| [VGGT](https://github.com/facebookresearch/vggt) | Mô hình feed-forward thay SfM; xuất COLMAP, nối sang gsplat | README không nêu tỉ lệ mét | Chỉ `VGGT-1B-Commercial` cho dùng thương mại |
| [gsplat](https://github.com/nerfstudio-project/gsplat) | Gaussian splatting từ dữ liệu COLMAP, cho mức mở rộng | Không tách đồ vật | Apache-2.0 |
| [Blueprint3D](https://github.com/furnishup/blueprint3d) | Trình thiết kế nội thất trên three.js: vẽ tường, kéo thả, bám tường | Code cũ, three.js rất cũ; đọc ý tưởng, viết lại | MIT |

## Cấu hình xử lý

Colab miễn phí đủ cho đồ án nếu chỉ hai bước dùng GPU và mọi kết quả trung gian được lưu ra Google Drive.
Các bước còn lại chạy trên laptop không cần GPU. Hướng dẫn chi tiết: [COLAB.md](COLAB.md).

| Bước | Chạy ở đâu | Cách giữ trong giới hạn bộ nhớ |
| --- | --- | --- |
| 1. Tách khung hình | Laptop hoặc Colab CPU | Thu ảnh về cạnh dài 1024 px |
| 2. MapAnything | Colab GPU | `memory_efficient_inference=True`, `minibatch_size=1`, `use_amp=True`; bắt đầu với 50 ảnh rồi tăng dần |
| 2. COLMAP (đối chứng) | Colab CPU hoặc laptop | Khớp ảnh tuần tự thay vì khớp mọi cặp |
| 5a. Grounding DINO và SAM 2 | Colab GPU | Chỉ chạy trên 20–40 khung hình khoá |
| 3, 4, 5b, 6, 7 | Laptop | Đám mây điểm giảm mẫu theo voxel 2–3 cm |
| 8. Trình chỉnh sửa | Trình duyệt | Không cần máy chủ |

Giới hạn của Colab theo [FAQ của Google](https://research.google.com/colaboratory/faq.html): tài nguyên không
được đảm bảo, loại GPU thay đổi, một phiên chạy tối đa 12 giờ và bị ngắt khi để không. GPU miễn phí thường là T4
khoảng 15 GB VRAM (con số từ nguồn bên thứ ba, Google không công bố). MapAnything không nêu VRAM tối thiểu:
số ảnh tối đa trên T4 phải đo ở tuần 1. Phương án dự phòng: Kaggle Notebooks (miễn phí), Colab Pro (trả tiền).

## Kiến trúc hệ thống

Ba khối nối với nhau bằng file: khối tái tạo chạy trên Colab, khối hiểu cảnh chạy trên laptop, trình chỉnh sửa
chạy trên trình duyệt. Hai file làm hợp đồng giữa các khối là `points_metric.ply` và `layout.json`.
Mỗi bước là một lớp trừu tượng với nhiều cài đặt thay thế được (mẫu Strategy); mô hình bên ngoài nằm sau
một lớp bọc (mẫu Adapter). Sơ đồ lớp, quy ước toạ độ và thư mục cảnh: [ARCHITECTURE.md](ARCHITECTURE.md).

## Phân chia công việc

Chia theo đường ranh `points_metric.ply`: người A làm mọi thứ tạo ra file này, người B làm mọi thứ dùng nó.
Nhờ bộ sinh phòng tổng hợp (`office3d synth`), B làm được ngay mà không chờ A.

| | Người A: tái tạo và tỉ lệ | Người B: hiểu cảnh và trình chỉnh sửa |
| --- | --- | --- |
| Thành viên | *(chưa chốt)* | *(chưa chốt)* |
| Bước pipeline | 0, 1, 2, 3 và 5a (phân vùng ảnh, chiếu lên 3D) | 4, 5b (khớp hộp), 6, 7, 8 |
| Gói mã nguồn | `capture/`, `reconstruct/`, `scale/`, `evaluate.py`, `notebooks/` | `core/`, `layout/`, `objects/`, `export/`, `editor/` |
| Môi trường chính | Colab GPU | Laptop và trình duyệt |
| Kiến thức cần đào sâu | Hình học camera, SfM, mô hình feed-forward, phân vùng ảnh | Xử lý đám mây điểm, RANSAC, glTF, three.js |
| Giao cho người kia | `points_metric.ply`, tư thế camera, đám mây điểm từng đồ vật kèm nhãn | Lớp dữ liệu dùng chung, lược đồ `layout.json`, bộ sinh phòng tổng hợp |
| Chương báo cáo | Phương pháp tái tạo, căn tỉ lệ, đánh giá sai số | Thiết kế lớp, thuật toán bố cục, trình chỉnh sửa |

Làm chung: chốt lược đồ `layout.json`; đi quay và đo phòng (một người quay, một người đo và ghi);
sơ đồ lớp, `LICENSES.md`, buổi chạy thử đầu-cuối ở mỗi cổng. Quy ước làm việc: [CONTRIBUTING.md](CONTRIBUTING.md).

## Lộ trình

Hạn nộp 15–20/12/2026. Lộ trình nhắm nộp ngày 15/12; 15–20/12 là vùng đệm, không xếp việc vào đó.
Chỉ sang giai đoạn sau khi qua cổng của giai đoạn trước. Nếu chậm, cắt phần ghép asset của giai đoạn 4 trước.

```mermaid
gantt
  title Lộ trình đến hạn nộp 15/12/2026
  dateFormat YYYY-MM-DD
  axisFormat %d/%m
  section Người A
  Quay phòng thử, MapAnything trên Colab, đo VRAM      :a1, 2026-11-13, 7d
  Tỉ lệ ArUco, RANSAC sàn, căn Manhattan, COLMAP       :a2, 2026-11-20, 9d
  Phân vùng ảnh, chiếu mặt nạ lên 3D                   :a3, 2026-11-29, 9d
  Đánh giá 2–3 phòng, SpatialLM đối chứng, báo cáo     :a4, 2026-12-08, 7d
  section Người B
  Lớp dữ liệu, lược đồ, phòng tổng hợp, CI             :b1, 2026-11-13, 7d
  Khớp tường, đa giác sàn, xuất file, trình xem        :b2, 2026-11-20, 9d
  Khớp hộp đồ vật, kéo thả và lưu trong trình sửa      :b3, 2026-11-29, 9d
  Ghép asset, thước đo, chặn xuyên tường, báo cáo      :b4, 2026-12-08, 7d
  section Cổng
  Cổng 1                                               :milestone, 2026-11-19, 0d
  Cổng 2                                               :milestone, 2026-11-28, 0d
  Cổng 3                                               :milestone, 2026-12-07, 0d
  Cổng 4 và nộp                                        :milestone, 2026-12-15, 0d
```

| Cổng | Ngày | Điều kiện qua cổng |
| --- | --- | --- |
| 1 | 19/11 | Có đám mây điểm của một phòng thật; lược đồ `layout.json` v0.1 đã chốt |
| 2 | 28/11 | Kích thước phòng thật sai không quá 3 % so với thước dây |
| 3 | 7/12 | Di chuyển được đồ vật của phòng thật trên trình duyệt |
| 4 | 15/12 | Demo đầu-cuối trên 2–3 phòng; báo cáo và sơ đồ lớp hoàn chỉnh |

Cổng 2 là cổng quan trọng nhất: nếu số đo phòng chưa đúng thì mọi thứ dựng lên sau đó đều sai theo.

Việc của tuần 1 (13–19/11):

- [x] Dựng khung mã nguồn, `LICENSES.md`, CI, bộ sinh phòng tổng hợp (13/11)
- [x] Lớp dữ liệu và lược đồ `layout.json` v0.1 (13/11, chờ người còn lại duyệt)
- [ ] Chốt ai là người A, ai là người B
- [ ] In marker ArUco (`office3d markers`), quay phòng thử đầu tiên, đo tay hai cạnh tường và chiều cao trần
- [ ] A: chạy `notebooks/01_reconstruct_colab.ipynb` với 50 ảnh, ghi VRAM và thời gian vào `docs/report/experiments.md`
- [ ] Hỏi giảng viên: buổi bảo vệ cần demo trực tiếp hay video; có được dùng SpatialLM làm đối chứng không

## Rủi ro và phương án dự phòng

Rủi ro lớn nhất là bước nhận diện đồ vật cho kết quả kém; trình chỉnh sửa là lưới an toàn, vì người dùng
luôn sửa tay được các hộp sai.

| Rủi ro | Dấu hiệu | Phương án dự phòng |
| --- | --- | --- |
| Tường trắng trơn, ít chi tiết để khớp ảnh | COLMAP chỉ đăng ký được một phần ảnh; tường bị cong | MapAnything làm đường chính; dán thêm marker lên tường; quay chậm hơn |
| Tỉ lệ mét sai | Hai nguồn tỉ lệ lệch nhau; chiều cao trần vô lý | Nhiều marker; cho người dùng bấm hai điểm và nhập khoảng cách thật (`ManualDistanceScaleEstimator`) |
| Hết bộ nhớ GPU hoặc Colab không cấp GPU | Lỗi out-of-memory; không kết nối được runtime GPU | Giảm số ảnh và độ phân giải; chuyển sang Kaggle; COLMAP chạy CPU |
| Nhận diện đồ vật kém | Thiếu ghế bị che; hai vật dính thành một hộp | Ràng buộc hộp chạm sàn; thêm, xoá, sửa hộp bằng tay trong trình chỉnh sửa |
| Phòng không vuông, có vách kính hoặc gương | Đa giác sàn méo; điểm 3D xuất hiện sau tường | Giới hạn mức bắt buộc ở phòng tường vuông góc; ghi rõ giới hạn trong báo cáo |
| Vi phạm giấy phép | Thêm thư viện chưa ghi vào `LICENSES.md` | Mô hình phi thương mại chỉ nằm sau lớp bọc đối chứng |
| Ghép nối muộn | Đến 29/11 mới chạy đầu-cuối lần đầu | Chạy đầu-cuối hằng tuần, bước chưa xong thì dùng bản giả |
| Hết thời gian trước 15/12 | Đến 7/12 chưa qua cổng 3 | Bỏ ghép asset; nộp bản hộp có nhãn, trình chỉnh sửa và bảng sai số |

## Câu hỏi mở

- [x] Ngôn ngữ: không bắt buộc. Python cho pipeline, JavaScript cho trình chỉnh sửa (chốt 13/11).
- [x] Hạn nộp: 15–20/12/2026 (chốt 13/11).
- [ ] Ai là người A, ai là người B?
- [ ] Buổi bảo vệ cần demo trực tiếp hay chỉ cần video?
- [ ] Trình chỉnh sửa viết bằng JavaScript có được tính vào đồ án không? Nếu không, dùng giao diện 3D của Open3D.
- [ ] Có được dùng SpatialLM (trọng số phi thương mại) làm đối chứng trong báo cáo không?
- [ ] Dừng ở mức hoàn thành nào: hộp có nhãn, hay mô hình nội thất thay thế?
- [ ] Thử trên những phòng nào, và ai có quyền vào để quay và đo?
- [ ] Có mượn được iPhone Pro có LiDAR để lấy số liệu đối chứng bằng RoomPlan không?

## Nguồn

Các trang đã mở đọc ngày 13/11/2026:

- [SpatialLM](https://github.com/manycore-research/SpatialLM): README, `EXAMPLE.md`, `LICENSE.txt`, lịch sử commit
- [MapAnything](https://github.com/facebookresearch/map-anything): README, `pyproject.toml`
- [VGGT](https://github.com/facebookresearch/vggt): README
- [LiteReality](https://github.com/LiteReality/LiteReality): README, [trang dự án](https://litereality.github.io/), [arXiv 2507.02861](https://arxiv.org/abs/2507.02861)
- [AHa-3D](https://github.com/KevinXu02/aha-3d): README, `THIRD_PARTY.md`, `MACHINE.md`
- [Google Colab FAQ](https://research.google.com/colaboratory/faq.html)
