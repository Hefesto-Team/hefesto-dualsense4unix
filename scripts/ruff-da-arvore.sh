#!/usr/bin/env bash
topo="$(git rev-parse --show-toplevel 2>/dev/null)" || topo="."
if [ -x "$topo/.venv/bin/ruff" ]; then
  exec "$topo/.venv/bin/ruff" "$@"
fi
while IFS= read -r linha; do
  arvore="${linha#worktree }"
  if [ -x "$arvore/.venv/bin/ruff" ]; then
    exec "$arvore/.venv/bin/ruff" "$@"
  fi
done < <(git worktree list --porcelain 2>/dev/null | grep '^worktree ')
exec ruff "$@"
