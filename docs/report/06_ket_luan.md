# Chương 6. Kết luận và hướng phát triển

## 6.1 Kết quả đạt được

Nhóm đã xây dựng pipeline xử lý đám mây điểm, căn trục Manhattan, dựng mặt bằng phòng chữ nhật/chữ L,
xuất JSON/SVG/PNG/GLB và trình chỉnh sửa cảnh 3D theo `layout.json` schema 0.1. T07 đóng gói các khả năng
này thành web local, có tiếp nhận file, theo dõi job, chạy pipeline PLY mét và mở kết quả trong editor.

Đối chiếu tiêu chí chương 1:

| Tiêu chí | Đánh giá hiện tại |
| --- | --- |
| Sai số kích thước phòng không quá 3 % | Đạt trên ca `synth` baseline đã ghi; chưa có kết quả ground truth trên video/phòng nhóm. |
| Đồ vật lớn sai không quá 10 cm | Chưa đánh giá vì chưa có detector tạo đồ vật từ ảnh hoặc PLY. |
| Tìm đúng ít nhất 80 % đồ vật lớn | Chưa đánh giá vì chưa có số liệu recall/precision. |
| Web nhận dữ liệu và trình diễn kết quả | Đã chạy cảnh mẫu, PLY, chỉnh sửa và nhập lại JSON. Video/ảnh dừng ở bước cần GPU. |

Mục tiêu có thể trình bày được là luồng từ PLY mét hoặc cảnh mẫu đến mặt bằng/mô hình có thể chỉnh sửa.
Không kết luận rằng hệ thống đã giải quyết trọn vẹn bài toán video-to-3D trên phòng thực.

## 6.2 Hạn chế

- Tái tạo video/ảnh cần GPU và chưa có số đo thời gian, VRAM hoặc sai số trên phòng quay của nhóm.
- Bộ phát hiện đồ vật còn thiếu. Bộ ghép mẫu cần nhãn có sẵn. Đồ vật phải có trong `layout.json` hoặc được thêm/chỉnh
  thủ công. Vì vậy tiêu chí độ chính xác và recall đồ vật chưa đạt bằng chứng nghiệm thu.
- Tỉ lệ mét cần PLY đã ở mét hoặc một chuẩn kích thước đã biết; web không tự khẳng định kích thước thật.
- Phòng được giả định Manhattan, một phòng; thiếu quan sát sàn/tường/trần có thể làm mặt bằng không ổn định.
- Bản demo local chưa có tài khoản, cộng tác nhiều người, lưu cloud hoặc quản lý dữ liệu lâu dài.
- Ba phòng S3DIS lệch tối đa 1,379% theo kích thước so với nhãn cùng bản quét. Phép so sánh
  này chưa xác minh độ chính xác tuyệt đối bằng thước dây.
- Việc kiểm tra bàn phím, màn hình hẹp và in PDF đã qua trên Chromium. Cần thử thêm Safari,
  Firefox, trình đọc màn hình và bản in giấy.

## 6.3 Hướng phát triển

1. Chạy notebook Colab/Kaggle với video phòng của nhóm, marker đã đo và ghi số ảnh, thời gian, VRAM, SHA-256
   cùng số đo thước dây vào `experiments.md`.
2. Đối chiếu tỉ lệ ArUco với thước dây và hoàn thiện phát hiện đồ vật. Đánh giá trên cảnh có
   nhãn độc lập trước khi công bố sai số vị trí và tỉ lệ tìm đúng.
3. Bổ sung kiểm tra chất lượng đầu vào và cảnh báo khi phòng thiếu mặt phẳng quan sát hoặc không theo giả
   thiết Manhattan.
4. Nếu tiếp tục phát triển sản phẩm, bổ sung hàng đợi GPU, lưu trữ lâu dài và quản lý nhiều dự án sau khi
   đánh giá yêu cầu bảo mật, chi phí và giấy phép.

## 6.4 Phân công

Phân công cuối cùng cần được hai thành viên xác nhận theo lịch sử commit và review trước khi nộp báo cáo.

| Thành viên | Phần việc cần xác nhận |
| --- | --- |
| Nguyễn Minh Hoàng | Chủ dự án; xác nhận phần thuật toán, pipeline và tích hợp. |
| Chu Đức Chính | Thành viên; xác nhận phần editor, dữ liệu và kiểm thử. |

## Tài liệu tham khảo

- Trần Ngọc Thăng. *Hướng dẫn Xây dựng Hệ thống Thông tin Quản lý*. Viện Toán ứng dụng và Tin học,
  Đại học Bách khoa Hà Nội, tài liệu môn học, bản 1.1.
- Hartley, R. and Zisserman, A. *Multiple View Geometry in Computer Vision*, 2nd edition, 2004.
- Schönberger, J. L. and Frahm, J.-M. “Structure-from-Motion Revisited.” CVPR, 2016.
- Umeyama, S. “Least-squares estimation of transformation parameters between two point patterns.”
  IEEE TPAMI, 1991.
- Fischler, M. A. and Bolles, R. C. “Random Sample Consensus.” Communications of the ACM, 1981.
- Keetha, N. et al. “MapAnything: Universal Feed-Forward Metric 3D Reconstruction.” 3DV, 2026.
- Office3D. [Đặc tả `layout.json`](../LAYOUT_SCHEMA.md), phiên bản 0.1.
- U.S. Web Design System. [Nút bấm](https://designsystem.digital.gov/components/button/) và
  [đầu vào tệp](https://designsystem.digital.gov/components/file-input/), đối chiếu ngày 14/12/2026.
- W3C. [Web Content Accessibility Guidelines 2.2](https://www.w3.org/TR/WCAG22/),
  các tiêu chí được liệt kê tại mục 3.5.
- Nhóm 8. [Nhật ký chạy tại máy](../../outputs/nghiem-thu-20261214/experiments.md), 14/12/2026.
