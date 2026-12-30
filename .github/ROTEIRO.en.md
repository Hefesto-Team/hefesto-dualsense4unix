[Português](ROTEIRO.md) · [English](ROTEIRO.en.md) · [Español](ROTEIRO.es.md) <!-- original: .github/ROTEIRO.md 97bf790302 -->

# For those who program with an assistant

This file applies to any coding assistant and to whoever uses it. You need no assistant, no paid account and no
key to contribute: everything the project checks runs for free on your machine.

## The command

    bash scripts/dev_bootstrap.sh --with-tray   # once: the .venv and the git hooks
    python3 scripts/conferir.py                 # always: checks what changed, fixes what it can and shows the rest

The command reads `docs/data/conferencia.csv`, the same list used by the hooks and by GitHub. Run it before asking for a
review and resolve whatever comes out as `FALTA`; a warning does not block the merge. With `--conteiner`, it runs in a clean Ubuntu.

## What applies here

- The ten rules are in [REGRAS.md](../docs/REGRAS.md); the decisions the code follows, in [ADR.md](../docs/ADR.md).
- Where everything lives: [CONTRIBUTING.en.md](CONTRIBUTING.en.md#where-everything-lives).
- Brazilian Portuguese, with its accents, in code, text and commits; `tipo(escopo): o que muda` (type, scope, what changes).
- Code without comments or docstrings: the commit hook removes them on its own.
- A test proves behavior and fails when the fix is torn out.
- Never the address of a real controller, a serial number, a person's name, an email or a path from your machine.
- The interface only changes with a design approved by the maintainers.
- The commit and the pull request carry no signature or mark from the assistant.

## What the assistant does not do

- It does not run `install.sh`, `uninstall.sh` or any command with `sudo`.
- It does not skip hooks (`--no-verify`) or change the workflows in `.github/workflows/` in order to pass.
- It does not loosen a test or a check to get to green: if the check is wrong, say so in the pull request.
