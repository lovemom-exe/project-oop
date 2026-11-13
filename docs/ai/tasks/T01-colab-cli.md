# T01 · Chạy bước 2 trên Colab GPU từ terminal bằng Colab CLI

- Giao cho: Codex (`gpt-6-luna`, xhigh). Dự phòng: Sonnet.
- Nhánh: `ai/T01-colab-cli` · Người phụ trách (con người): người A
- Phụ thuộc: không

## Mục tiêu

Một lệnh trên laptop chạy bước 2 (MapAnything) trên GPU Colab và mang kết quả về thư mục cảnh cục bộ:

```bash
uv run office3d remote-reconstruct data/scenes/phong1 --gpu T4 --max-images 50
```

Sau lệnh, `data/scenes/phong1/recon/` có `cameras.json`, `points.ply`, `depths.npz` giống hệt khi chạy
notebook, và `data/scenes/phong1/recon/remote_metrics.json` ghi GPU, số ảnh, thời gian, VRAM đỉnh.

## Công cụ

[google-colab-cli](https://github.com/googlecolab/google-colab-cli) (Apache-2.0), cài ngoài dự án bằng
`uv tool install google-colab-cli`, gọi qua lệnh `colab`. Lệnh dùng (theo README của họ):
`colab new -s NAME --gpu T4`, `colab upload -s NAME LOCAL REMOTE`, `colab exec -s NAME -f FILE [--timeout S]`,
`colab download -s NAME REMOTE LOCAL`, `colab stop -s NAME`, `colab sessions`.

Đặc điểm phải xử lý:
- `colab exec` coi là lỗi sau `--timeout` giây không có output (mặc định 30, `0` = không giới hạn).
  Tải trọng số MapAnything và suy luận có thể im lâu: dùng `--timeout 0` hoặc in tiến độ định kỳ.
- `colab upload` gửi qua Jupyter Contents API dạng base64; file lớn có thể lỗi. Nén `frames/` thành zip và
  chia thành các phần ≤ 50 MB (tham số), ghép lại trên máy ảo.
- Tài khoản miễn phí bị từ chối GPU trả lỗi 412 mà CLI báo nhầm thành `TooManyAssignmentsError`
  ([issue #73](https://github.com/googlecolab/google-colab-cli/issues/73)): nhận ra và in thông báo
  "GPU không khả dụng (hết hạn mức miễn phí hoặc hết máy). Thử lại sau hoặc dùng Kaggle (docs/KAGGLE.md)".
- Luôn `colab stop` trong `finally`, trừ khi người dùng truyền `--keep`.

## Thiết kế yêu cầu

Gói mới `src/office3d/remote/`:

- `CommandRunner` (giao diện) với `SubprocessRunner` (mặc định) và khả năng tiêm bản giả khi kiểm thử.
- `ColabSession`: bọc một phiên `colab` (new, upload, exec, download, stop); là context manager, `__exit__`
  gọi stop trừ khi `keep=True`.
- `RemoteReconstructJob`: điều phối toàn bộ: kiểm tra `colab` có trên PATH; bước 1 chạy cục bộ nếu
  `frames/` chưa có (`office3d.pipeline.Pipeline.frames`); build wheel (`uv build --wheel`, lấy file
  `dist/office3d-*.whl` mới nhất); nén và chia `frames/`; tạo phiên; upload; sinh script chạy trên máy ảo từ
  mẫu `remote_reconstruct.py` (tham số nhúng vào đầu script, không nối chuỗi lệnh shell từ đầu vào người dùng);
  `colab exec`; tải `recon.zip` về; giải nén vào `recon/`; dừng phiên.
- Script trên máy ảo: `pip install "<wheel>[recon]"`, ghép zip, chạy
  `Pipeline(...).reconstruct(SceneDir(...), max_images=N, force=True)` với `MapAnythingReconstructor`,
  đo `torch.cuda.max_memory_allocated()`, ghi `remote_metrics.json`, nén `recon/`.
- Lệnh `office3d remote-reconstruct SCENE_DIR [--gpu T4] [--max-images N] [--keep] [--dry-run]
  [--chunk-mb 50] [--timeout 0]`. `--dry-run` in ra mọi lệnh `colab` sẽ chạy mà không chạy.

## Phạm vi file

Được tạo hoặc sửa: `src/office3d/remote/**`, `src/office3d/cli.py` (chỉ thêm lệnh con mới),
`tests/test_remote_colab.py`, `docs/COLAB.md` (thêm mục "Chạy từ terminal bằng Colab CLI").
Không thêm phụ thuộc Python.

## Tiêu chí nghiệm thu

1. Kiểm thử với `CommandRunner` giả: đúng thứ tự lệnh (new → upload… → exec → download → stop);
   `stop` vẫn được gọi khi `exec` lỗi; không gọi `stop` khi `--keep`.
2. Kiểm thử nhận diện lỗi 412 / `TooManyAssignmentsError` và in thông báo tiếng Việt ở trên, mã thoát ≠ 0.
3. Kiểm thử chia và ghép zip: ghép lại ra đúng byte gốc (so SHA-256), kể cả khi kích thước phần rất nhỏ.
4. Kiểm thử script sinh ra hợp lệ cú pháp Python (`ast.parse`) và nhúng đúng tham số.
5. `--dry-run` chạy được mà không cần `colab` trên PATH.
6. `ruff`, `pytest` qua; không có kiểm thử nào gọi mạng hay `colab` thật.

## Không làm

Không chạy thử với Colab thật (cần đăng nhập Google; người A sẽ chạy thử và ghi vào `experiments.md`).
Không mount Google Drive (cần thao tác trình duyệt).
