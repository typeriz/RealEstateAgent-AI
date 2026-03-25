#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 2 ]]; then
  echo "Usage: $0 <branch-name> <worktree-name> [base-ref]" >&2
  echo "Example: $0 feature/result-ux result-ux master" >&2
  exit 1
fi

BRANCH_NAME="$1"
WORKTREE_NAME="$2"
BASE_REF="${3:-master}"

REPO_ROOT="$(git rev-parse --show-toplevel)"
PARENT_DIR="$(dirname "$REPO_ROOT")"
WORKTREE_PATH="$PARENT_DIR/$WORKTREE_NAME"

if [[ -e "$WORKTREE_PATH" ]]; then
  echo "Error: worktree path already exists: $WORKTREE_PATH" >&2
  exit 1
fi

if git show-ref --verify --quiet "refs/heads/$BRANCH_NAME"; then
  git worktree add "$WORKTREE_PATH" "$BRANCH_NAME"
else
  git worktree add -b "$BRANCH_NAME" "$WORKTREE_PATH" "$BASE_REF"
fi

echo "Created worktree: $WORKTREE_PATH"
echo "Branch: $BRANCH_NAME"
echo "Base ref: $BASE_REF"
echo
echo "Next steps:"
echo "  cd $WORKTREE_PATH"
echo "  git status --short --branch"
echo "  run your agent in this worktree"
