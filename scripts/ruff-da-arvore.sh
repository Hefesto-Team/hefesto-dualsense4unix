#!/usr/bin/env bash
# O ruff do gancho do commit: o da .venv da árvore em que o commit acontece; na árvore sem .venv
# (worktree de agente), o da primeira árvore do mesmo repositório que a tem; senão o do PATH.
# Uso: bash scripts/ruff-da-arvore.sh check [arquivos...]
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
