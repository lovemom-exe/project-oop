# T02 · Notebook Kaggle cho bước 1–2 và kiểm thử mọi notebook

- Giao cho: Codex (`gpt-6-luna`, xhigh). Dự phòng: Sonnet.
- Nhánh: `ai/T02-kaggle-notebook` · Người phụ trách (con người): người A
- Phụ thuộc: không

## Mục tiêu

Kaggle là nguồn GPU dự phòng khi Colab từ chối. Tạo notebook chạy bước 1–2 trên Kaggle, kết quả cùng định
dạng thư mục cảnh như Colab, và một bộ kiểm thử chặn lỗi thường gặp trong mọi notebook của repo.

## Yêu cầu notebook `notebooks/02_reconstruct_kaggle.ipynb`

- Ô đầu (markdown) hướng dẫn: Settings → Accelerator GPU T4 x2 hoặc P100; bật Internet (cần để tải trọng số
  Hugging Face và cài MapAnything); thêm video dưới dạng Kaggle Dataset.
- Cài code: cách chính là wheel `office3d-*.whl` (build bằng `uv build --wheel` trên laptop) tải lên như
  một Kaggle Dataset; cách phụ là `git clone` repo private bằng token lấy từ Kaggle Secrets
  (`from kaggle_secrets import UserSecretsClient`, tên secret `GITHUB_TOKEN`). Không có token trong notebook.
- Cài `pip install "<wheel>[recon]"`. Ghi chú: MapAnything ghim `opencv-python-headless==4.10.0.84`.
- Đầu vào: `/kaggle/input/<dataset>/video.mp4` (biến cấu hình ở ô đầu). Đầu ra: `/kaggle/working/scenes/<tên>/`.
- Bước 1: `office3d.capture.extract_frames`. Bước 2: `Pipeline.reconstruct` với `MapAnythingReconstructor`
  (checkpoint `facebook/map-anything-apache`), `max_images` cấu hình được.
- Đo và in tên GPU, số ảnh, thời gian, VRAM đỉnh, số điểm; in thêm một dòng Markdown đúng định dạng bảng
  "Tài nguyên bước 2" trong `docs/report/experiments.md` để chép thẳng.
- Nén `recon/` thành `recon.zip` trong `/kaggle/working` để tải về.
- Chỉ dùng API Python của `office3d`, không viết lại logic pipeline trong notebook.

## Yêu cầu kiểm thử `tests/test_notebooks.py`

Áp dụng cho mọi file `notebooks/*.ipynb`:
1. JSON hợp lệ, `nbformat` = 4, mỗi ô có `cell_type` và `source`.
2. Mọi ô code parse được bằng `ast.parse` sau khi bỏ các dòng bắt đầu bằng `!` hoặc `%` (giữ nguyên số dòng).
3. Không chứa chuỗi giống bí mật: `ghp_`, `github_pat_`, `hf_` theo sau ≥ 20 ký tự chữ số, `KGAT_`.
4. Không tham chiếu checkpoint phi thương mại: chuỗi `facebook/map-anything` chỉ được xuất hiện dưới dạng
   `facebook/map-anything-apache`.
5. Không có output đã lưu (mọi ô code có `outputs == []`) để repo không chứa kết quả chạy.

## Phạm vi file

Được tạo hoặc sửa: `notebooks/02_reconstruct_kaggle.ipynb`, `tests/test_notebooks.py`, `docs/KAGGLE.md`
(hướng dẫn: tạo dataset video, dataset wheel, secret, chạy, tải `recon.zip`, giới hạn GPU Kaggle với nguồn),
`docs/README.md` (thêm một dòng trỏ tới `KAGGLE.md`). Sửa `notebooks/01_reconstruct_colab.ipynb` chỉ khi kiểm thử
mới phát hiện lỗi trong đó, và ghi rõ trong báo cáo. Không thêm phụ thuộc.

## Tiêu chí nghiệm thu

1. `pytest tests/test_notebooks.py` qua với cả hai notebook.
2. Mỗi quy tắc 3, 4, 5 có một ca kiểm thử chứng minh nó bắt được vi phạm (dùng notebook giả tạo trong `tmp_path`).
3. `docs/KAGGLE.md` nêu hạn mức GPU Kaggle kèm link nguồn chính thức, không ghi số liệu không có nguồn.
4. `ruff`, toàn bộ `pytest` qua.

## Không làm

Không chạy notebook trên Kaggle thật; không dùng `kaggle` CLI để đẩy notebook.
