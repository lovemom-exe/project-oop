# Quy trình làm việc với AI

Giảng viên cho phép dùng AI viết code. Quyết định thiết kế và sản phẩm cuối cùng thuộc về con người:
mọi thay đổi do agent viết chỉ vào `main` khi Nguyễn Minh Hoàng (hoặc Chu Đức Chính) duyệt và merge
pull request.

## Vai trò

| Vai trò | Ai | Công cụ | Việc |
| --- | --- | --- | --- |
| Chủ dự án, quyết định cuối | Nguyễn Minh Hoàng | GitHub | Chọn hướng, đưa thuật toán và phần tính toán, duyệt và merge PR |
| Thành viên, người duyệt | Chu Đức Chính | GitHub | Duyệt PR, đưa thuật toán, quay và đo phòng |
| PM, người review, lập trình | Claude Opus 5.5 (mức high) | Claude Code | Viết đặc tả, giao việc, review, commit, mở PR, cài thuật toán con người đưa, ghi nhật ký |
| Lập trình chính | Codex, model `gpt-6-luna`, mức xhigh | Codex CLI (`codex exec`) | Code theo đặc tả: kết nối Colab CLI, notebook, trình chỉnh sửa, các module được giao |
| Lập trình dự phòng | Claude Sonnet (subagent) | Claude Code | Nhận nhiệm vụ của Codex khi Codex hết hạn mức |
| Subagent của PM | Claude Opus 5.5 (fork) | Claude Code | Làm song song các nhiệm vụ PM tự nhận |

## Vòng đời một nhiệm vụ

```mermaid
flowchart LR
  spec["1 · PM viết đặc tả<br/>docs/ai/tasks/Txx"] --> wt["2 · Tạo nhánh ai/Txx<br/>và worktree riêng"]
  wt --> exec["3 · Agent code<br/>Codex, Sonnet hoặc fork"]
  exec --> pm{"4 · PM review<br/>docs/ai/reviews/Txx"}
  pm -- "yêu cầu sửa" --> exec
  pm -- "đạt" --> pr["5 · PM commit, mở PR"]
  pr --> human{"6 · Hoàng / Chính duyệt"}
  human -- "yêu cầu sửa" --> exec
  human -- "merge" --> done["7 · Ghi REVIEWS.md,<br/>AGENT_LOG.md"]
```

1. **Đặc tả.** PM viết `docs/ai/tasks/Txx-<tên>.md`: mục tiêu, phạm vi file, giao diện, tiêu chí nghiệm thu
   đo được, cách kiểm thử, việc không làm.
2. **Worktree.** `scripts/ai/new_worktree.sh Txx <tên-nhánh>` tạo nhánh `ai/Txx-...` và thư mục
   `.worktrees/Txx` có sẵn `.venv`. Mỗi nhiệm vụ một worktree nên các agent chạy song song không đè nhau.
3. **Thực hiện.** Codex: `scripts/ai/run_codex.sh Txx` (log ở `.ai-logs/`, không commit vào git).
   Codex hết hạn mức thì PM giao cùng đặc tả cho subagent Sonnet.
4. **PM review.** PM chạy kiểm thử, đọc diff, viết `docs/ai/reviews/Txx.md`: kết luận, lỗi, yêu cầu sửa.
   Yêu cầu sửa được gửi lại cho agent cũ với file review làm đầu vào.
5. **Pull request.** PM commit trên nhánh nhiệm vụ, đẩy nhánh, mở PR vào `main`. Mô tả PR ghi agent đã làm,
   kết quả kiểm thử, tóm tắt review của PM và những điểm con người cần quyết định.
6. **Con người duyệt.** Hoàng hoặc Chính review trên GitHub (Approve / Request changes + nhận xét).
7. **Ghi nhận.** Sau khi merge hoặc đóng PR, PM chép nhận xét của con người vào `REVIEWS.md`
   và cập nhật dòng tương ứng trong `AGENT_LOG.md`.

## Nơi ghi chép

| File | Nội dung |
| --- | --- |
| [AGENT_LOG.md](AGENT_LOG.md) | Mỗi lượt làm việc của agent: nhiệm vụ, agent, model, kết quả, PR |
| [reviews/](reviews/) | Review của PM cho từng nhiệm vụ |
| [REVIEWS.md](REVIEWS.md) | Review và quyết định của Nguyễn Minh Hoàng và Chu Đức Chính |
| [ALGORITHMS.md](ALGORITHMS.md) | Thuật toán và phần tính toán do con người đưa, và nơi chúng được cài |
| [REFERENCES.md](REFERENCES.md) | Repo và tài liệu agent đã tham khảo, dùng cho việc gì |
| [tasks/](tasks/) | Đặc tả nhiệm vụ |
| `.ai-logs/` (không commit) | Log thô của Codex |

## Quy tắc chọn agent

- Codex nhận: tích hợp công cụ (Colab CLI, Kaggle), notebook, trình chỉnh sửa, module có đặc tả rõ.
- PM tự làm (có thể qua subagent fork): thuật toán lõi, phần cài theo thuật toán con người đưa, review.
- Codex báo lỗi hạn mức (rate limit, quota) thì PM chuyển nhiệm vụ cho Sonnet và ghi lý do vào `AGENT_LOG.md`.
