# Báo cáo đồ án

Báo cáo viết bằng Markdown, mỗi chương một file, để hai người sửa song song và xem thay đổi qua pull request.
Bản nộp cuối được ghép và xuất ra PDF (ví dụ bằng Pandoc) trong tuần 8–14/12.

## Dàn ý và phân công

| File | Chương | Người viết chính | Cần có trước |
| --- | --- | --- | --- |
| [01_gioi_thieu.md](01_gioi_thieu.md) | Giới thiệu | Cả hai | Cổng 1 (19/11) |
| [02_co_so_ly_thuyet.md](02_co_so_ly_thuyet.md) | Cơ sở lý thuyết | A: 2.1–2.4; B: 2.5–2.6 | Cổng 2 (28/11) |
| [03_thiet_ke.md](03_thiet_ke.md) | Phân tích và thiết kế hệ thống | B | Cổng 2 (28/11) |
| [04_cai_dat.md](04_cai_dat.md) | Cài đặt | Mỗi người phần của mình | Cổng 3 (7/12) |
| [05_thuc_nghiem.md](05_thuc_nghiem.md) | Thực nghiệm và đánh giá | A | Cổng 4 (15/12) |
| [06_ket_luan.md](06_ket_luan.md) | Kết luận và hướng phát triển | Cả hai | Cổng 4 (15/12) |
| [experiments.md](experiments.md) | Nhật ký thực nghiệm (không nộp, là nguồn số liệu cho chương 5) | Cả hai | Ghi liên tục |

Phụ lục khi nộp: hướng dẫn cài đặt (lấy từ `README.md`), giấy phép (`LICENSES.md`), bảng phân công,
đặc tả `layout.json` (`docs/LAYOUT_SCHEMA.md`).

## Quy ước viết

- Mỗi số liệu trong báo cáo phải truy được về một dòng trong `experiments.md` (ngày, cảnh, commit).
- Hình đặt trong `figures/`, tên file mô tả nội dung: `fig_pipeline.png`, `fig_room1_topview.png`.
- Sơ đồ lớp lấy từ `docs/ARCHITECTURE.md`; khi code đổi thì sửa sơ đồ trong cùng pull request.
- Trích dẫn bài báo theo dạng [Tác giả, năm], danh mục tài liệu tham khảo ở cuối chương 6.
- Các đoạn `> TODO` là việc còn phải viết; xoá khi xong.
