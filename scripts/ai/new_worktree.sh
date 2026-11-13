#!/usr/bin/env bash
# Tạo nhánh và worktree riêng cho một nhiệm vụ, cài sẵn .venv (và node_modules nếu cần).
# Dùng: scripts/ai/new_worktree.sh T01 colab-cli [--editor]
set -euo pipefail
task="$1"; slug="$2"; root="$(git rev-parse --show-toplevel)"
branch="ai/${task}-${slug}"; wt="${root}/.worktrees/${task}"
git -C "$root" worktree add -q "$wt" -b "$branch" main
(cd "$wt" && uv sync -q --extra dev)
if [[ "${3:-}" == "--editor" ]]; then (cd "$wt/editor" && npm ci --silent); fi
echo "$wt ($branch)"
