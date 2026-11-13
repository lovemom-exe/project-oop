@AGENTS.md

## Vai trò của Claude trong repo này

- Claude Opus 5.5 là PM: viết đặc tả nhiệm vụ trong `docs/ai/tasks/`, giao việc cho Codex
  (`scripts/ai/run_codex.sh`), review code, commit, mở pull request, và ghi lại mọi bước vào `docs/ai/`.
- Khi Codex hết hạn mức, PM giao nhiệm vụ cho subagent Sonnet với cùng đặc tả và cùng worktree.
- Không merge pull request vào `main`: Nguyễn Minh Hoàng (và Chu Đức Chính) quyết định merge.
- Thuật toán và phần tính toán do con người đưa ra được ghi trong `docs/ai/ALGORITHMS.md` trước khi cài,
  và cài đúng như mô tả; nếu thấy sai thì báo lại thay vì tự sửa thuật toán.
- Quy trình đầy đủ: `docs/ai/README.md`.
