# Chương 1. Giới thiệu

## 1.1 Đặt vấn đề

Khi bố trí lại một văn phòng, người dùng cần thử nhiều cách sắp xếp đồ đạc trước khi khuân vác thật.
Các công cụ thiết kế nội thất đòi hỏi vẽ lại phòng bằng tay, tốn thời gian và dễ sai số đo.
Đề tài xây dựng hệ thống dựng mô hình 3D của một văn phòng thật từ video quay bằng điện thoại,
giữ đúng kích thước, và cho phép di chuyển, xoay, thay đồ vật trong mô hình đó.

> TODO: thêm một ví dụ cụ thể (phòng thực tế nhóm dùng để thử) và hình minh hoạ đầu vào, đầu ra.

## 1.2 Mục tiêu

- Đầu vào: video 1–3 phút hoặc 80–200 ảnh quay văn phòng, kèm marker ArUco đã biết kích thước.
- Đầu ra: `layout.json` mô tả phòng và đồ vật, `scene.glb` (glTF 2.0), và trình chỉnh sửa chạy trên trình duyệt.
- Tiêu chí: kích thước phòng sai không quá 3 % so với thước dây; đồ vật lớn sai không quá 10 cm;
  tìm đúng ít nhất 80 % đồ vật lớn.

## 1.3 Phạm vi

Trong phạm vi: phòng một tầng, tường đứng, đồ vật đặt trên sàn; đồ vật biểu diễn bằng hộp có nhãn
hoặc mô hình nội thất thay thế.

Ngoài phạm vi: huấn luyện mô hình học sâu mới, tái tạo chính xác hình dạng từng món đồ,
vật trong suốt hoặc phản chiếu mạnh, xử lý thời gian thực.

## 1.4 Đóng góp của nhóm

> TODO: liệt kê phần nhóm tự thiết kế và cài đặt (pipeline hình học, căn tỉ lệ, bố cục, khớp hộp,
> lược đồ dữ liệu, trình chỉnh sửa), phân biệt với thư viện và mô hình có sẵn (MapAnything, Grounding DINO, SAM 2).

## 1.5 Cấu trúc báo cáo

Chương 2 trình bày cơ sở lý thuyết. Chương 3 phân tích yêu cầu và thiết kế hướng đối tượng của hệ thống.
Chương 4 mô tả cài đặt từng bước. Chương 5 đánh giá trên phòng tổng hợp và phòng thật.
Chương 6 kết luận và nêu hướng phát triển.
