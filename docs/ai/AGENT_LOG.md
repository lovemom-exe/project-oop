# Nhật ký agent

Mỗi dòng là một lượt làm việc của một agent. Dòng mới nhất ở trên. "Quyết định" là của con người trên PR.

| Ngày | Nhiệm vụ | Agent / model / mức | Việc đã làm | Kiểm thử | Review PM | PR | Quyết định |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 13/11/2026 | T03 Trình chỉnh sửa, vòng 2 | Codex gpt-6-luna xhigh | Chặn hộp đi qua góc lõm (đỉnh đa giác trong hộp, cạnh cắt nhau), khoá ô sửa số khi chưa chọn | npm test 13 passed; PM chạy 5 ca phòng chữ L | [Đạt](reviews/T03.md) | [#5](https://github.com/lovemom-exe/project-oop/pull/5) | chờ duyệt |
| 13/11/2026 | T03 Trình chỉnh sửa | Codex gpt-6-luna xhigh | Giữ đồ trong đa giác sàn, va chạm (SAT), thước đo, thêm/nhân bản, sửa số, hoàn tác 50 bước, `npm test` | npm test 10 passed; build qua | [Yêu cầu sửa](reviews/T03.md) vòng 1: hộp đặt chéo qua góc lõm phòng chữ L vẫn được coi là trong phòng | — | — |
| 13/11/2026 | T04 Manhattan + khớp tường | Claude Opus 5.5 (subagent fork) | PlaneRansac, ManhattanAligner, PlaneFitLayoutEstimator, phòng chữ L trong synth | pytest 79 passed; lệch trục ≤ 0,03° | [Đạt](reviews/T04.md), vòng 1 | [#4](https://github.com/lovemom-exe/project-oop/pull/4) | chờ duyệt |
| 13/11/2026 | T01 Colab CLI, vòng 2 | Codex gpt-6-luna xhigh | Dry-run không build, kiểm thử build wheel, output theo dòng, kiểm `pyproject.toml`, tài liệu đăng nhập | pytest 38 passed; PM chạy dry-run thật | [Đạt](reviews/T01.md) | [#3](https://github.com/lovemom-exe/project-oop/pull/3) | chờ duyệt |
| 13/11/2026 | T02 Kaggle, vòng 2 | Codex gpt-6-luna xhigh | Sửa kiểm thử thay vì notebook Colab, định dạng ngày, bỏ câu không nguồn | pytest 30 passed | [Đạt](reviews/T02.md) | [#2](https://github.com/lovemom-exe/project-oop/pull/2) | chờ duyệt |
| 13/11/2026 | T01 Colab CLI | Codex gpt-6-luna xhigh | Gói `office3d.remote`, lệnh `remote-reconstruct`, 9 kiểm thử | pytest 34 passed | [Yêu cầu sửa](reviews/T01.md) vòng 1: dry-run vẫn chạy `uv build` (kiểm thử che mất), build wheel không có kiểm thử, output không hiện khi đang chạy | — | — |
| 13/11/2026 | T05 ArUco | Claude Opus 5.5 (subagent fork) | ArucoScaleEstimator, model_pixel_coords (thu nhỏ + cắt giữa như MapAnything), 11 kiểm thử | pytest 36 passed; sai số ≤ 0,14 % | [Đạt](reviews/T05.md), vòng 1 | [#1](https://github.com/lovemom-exe/project-oop/pull/1) | chờ duyệt |
| 13/11/2026 | T02 Kaggle | Codex gpt-6-luna xhigh | Notebook Kaggle, kiểm thử mọi notebook, KAGGLE.md | pytest 29 passed | [Yêu cầu sửa](reviews/T02.md) vòng 1: sửa sai chỗ notebook Colab, định dạng ngày, câu không nguồn | — | — |
| 13/11/2026 | Khung dự án | Claude Opus 5.5 (Claude Code) | Nghiên cứu hướng tiếp cận, kiểm giấy phép, dựng gói `office3d`, trình chỉnh sửa, notebook Colab, CI, `docs/` | pytest 25 passed; CI xanh | — (PM tự làm) | push thẳng `main` theo yêu cầu (commit `bca9181`, `0848258`, `cf2f641`) | Nguyễn Minh Hoàng yêu cầu đẩy lên `main` |
| 13/11/2026 | Nghiên cứu repo | 7 subagent `web-fetch` (Claude) | Đọc README, giấy phép, yêu cầu phần cứng của SpatialLM, MapAnything, VGGT, LiteReality, AHa-3D, Colab FAQ | — | PM đối chiếu với GitHub API và Hugging Face API | — | — |
