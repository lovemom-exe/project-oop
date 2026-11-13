# Nhật ký agent

Mỗi dòng là một lượt làm việc của một agent. Dòng mới nhất ở trên. "Quyết định" là của con người trên PR.

| Ngày | Nhiệm vụ | Agent / model / mức | Việc đã làm | Kiểm thử | Review PM | PR | Quyết định |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 13/11/2026 | Khung dự án | Claude Opus 5.5 (Claude Code) | Nghiên cứu hướng tiếp cận, kiểm giấy phép, dựng gói `office3d`, trình chỉnh sửa, notebook Colab, CI, `docs/` | pytest 25 passed; CI xanh | — (PM tự làm) | push thẳng `main` theo yêu cầu (commit `bca9181`, `0848258`, `cf2f641`) | Nguyễn Minh Hoàng yêu cầu đẩy lên `main` |
| 13/11/2026 | Nghiên cứu repo | 7 subagent `web-fetch` (Claude) | Đọc README, giấy phép, yêu cầu phần cứng của SpatialLM, MapAnything, VGGT, LiteReality, AHa-3D, Colab FAQ | — | PM đối chiếu với GitHub API và Hugging Face API | — | — |
