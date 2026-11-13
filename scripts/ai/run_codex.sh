#!/usr/bin/env bash
# Giao một nhiệm vụ cho Codex trong worktree của nó. Log thô ghi ở .ai-logs/ (không commit).
# Dùng: scripts/ai/run_codex.sh T01 [file review cần xử lý]
# Biến môi trường: CODEX_MODEL (mặc định gpt-6-luna), CODEX_EFFORT (mặc định xhigh).
set -euo pipefail
task="$1"; review="${2:-}"; root="$(git rev-parse --show-toplevel)"
wt="${root}/.worktrees/${task}"; logs="${root}/.ai-logs"; mkdir -p "$logs"
spec="$(cd "$wt" && ls docs/ai/tasks/${task}-*.md)"
model="${CODEX_MODEL:-gpt-6-luna}"; effort="${CODEX_EFFORT:-xhigh}"
stamp="$(date +%Y%m%d-%H%M%S)"
prompt="Bạn là lập trình viên được PM (Claude) giao nhiệm vụ ${task}. Đọc AGENTS.md rồi đặc tả ${spec}, \
làm đúng phạm vi file, chạy đủ lệnh kiểm tra trong AGENTS.md, và kết thúc bằng báo cáo theo mẫu trong AGENTS.md."
if [[ -n "$review" ]]; then
  prompt="${prompt} Đây là vòng sửa: đọc review của PM dưới đây và sửa mọi mục 'Lỗi phải sửa'.

$(cat "$review")"
fi
codex exec -C "$wt" -m "$model" -c "model_reasoning_effort=\"${effort}\"" -s workspace-write \
  --color never -o "${logs}/${task}-${stamp}.report.md" "$prompt" > "${logs}/${task}-${stamp}.log" 2>&1
echo "${logs}/${task}-${stamp}.report.md"
