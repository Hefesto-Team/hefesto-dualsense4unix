[Português](CONTRIBUTING.md) · [English](CONTRIBUTING.en.md) · [Español](CONTRIBUTING.es.md) <!-- original: .github/CONTRIBUTING.md 03d4b6779d -->

# Contributing

How to help Hefesto, where everything lives and how the pieces talk to each other. There are three ways to help, from the
simplest to the deepest:

1. **Tell us how it went.** A problem or an idea becomes an [issue](https://github.com/Hefesto-Team/hefesto-dualsense4unix/issues/new/choose); questions about using it go to [Discussions](https://github.com/Hefesto-Team/hefesto-dualsense4unix/discussions/categories/q-a).
2. **Measure.** Paste the output of `hefesto-dualsense4unix doctor --para-colar` into the issue. It contains neither your controller's address nor your account name.
3. **Work on the code.** Agree on it in an issue first; what is already under way is in the [open issues](https://github.com/Hefesto-Team/hefesto-dualsense4unix/issues). You need no paid account, no key and no artificial intelligence: one command checks everything, and the pull request bot fixes what it can and tells you the rest.

By sending a contribution, you state that the work is yours, or that you are allowed to send it, and you publish it under GPL-3.0-or-later, the
project's license. The name and email in the commit and in `.mailmap` stay public forever; to hide yours, use the
[GitHub noreply email](https://docs.github.com/en/account-and-profile/setting-up-and-managing-your-personal-account-on-github/managing-email-preferences/setting-your-commit-email-address).

## Getting started

```bash
bash scripts/dev_bootstrap.sh --with-tray   # the .venv, GTK and the git hooks; asks for no password, tells you what the system lacks
python3 scripts/conferir.py                 # checks what you changed, fixes what it can and shows the rest all at once
HEFESTO_NA_TELA=1 ./run.sh --dev            # opens the window with a simulated controller, in a temporary home
```

Day-to-day work goes into `dev`. `main` only receives finished versions.

If you program with a tool that writes code, hand it [this guide](ROTEIRO.en.md): the same rules, in a single file.

## Where everything lives

All of it in `src/hefesto_dualsense4unix/`:

| I want to work on | I open |
| --- | --- |
| the service, its loop and what it starts | `daemon/lifecycle.py`, `daemon/subsystems/` |
| the service that opens the controller's node for the session | `broker/hidraw_broker.py` |
| the socket used by the window and the command line | `daemon/ipc_handlers.py` |
| talking to the controller: light, triggers, vibration | `core/` |
| radio, sound, Steam, Proton and the virtual controller | `integrations/` |
| per-game profiles | `profiles/` |
| what each tab does when you click | `interface/pacotes/aNN_*.py` |
| the layout of each tab | `interface/abaNN.py` generates `interface/paginas/NN-*.html`, kept out of git: `python -m hefesto_dualsense4unix.interface.gerar` rebuilds them all, and the installer and the tests rebuild them on their own |
| the window itself | `interface/hefesto_vivo.py` |
| what the window and the tray do on opening and on each action | `app/`, `app/actions/` |
| the command line and the terminal interface | `cli/`, `tui/` |
| the extensions | `mods/`; the contract is in `docs/protocol/porta-das-modificacoes.md` |
| paths, the log, the single instance and whatever else everyone shares | `utils/` |
| the simulated controller used by the tests and by `--dev` | `testing/fake_controller.py` |

Outside `src/`: `install.sh` and `packaging/` do the installing, `assets/` holds what goes into the system (udev, systemd, kernel
modules), `docs/usage/` is for the people who use Hefesto and `docs/protocol/` is the controllers' protocol.

A fifth of the repository does not help you understand the project; leave it out of your reading (`.ignore` already tells search tools so): `interface/paginas/` (it comes from the `abaNN.py` files),
`assets/dkms/`, `assets/*-backport/`, `tests/fixtures/`, `locale/`, `po/` and the `.svg` files.

## How the pieces talk to each other

The service is a single process running as the user (`hefesto-dualsense4unix.service`): the `Daemon` in `daemon/lifecycle.py` starts the
subsystems in `daemon/subsystems/` and reads the controllers. It does not open the controller's node by itself: it asks the broker, a system
service (`hefesto-hidraw-broker`, in `broker/hidraw_broker.py`), which checks that the node belongs to a controller
(`validate_physical_node`) and that whoever is asking is in the session, opens the node and hands back the descriptor through the socket
`/run/hefesto-hidraw-broker/broker.sock`; the service's side of it is `integrations/hidraw_broker_client.py`.

The window (`app/ipc_bridge.py`) and the command line (`IpcClient`, in `cli/ipc_client.py`) talk to the service through a
user socket, the `ipc_socket_path` in `utils/xdg_paths.py`, under `$XDG_RUNTIME_DIR/hefesto-dualsense4unix/`. The one that
answers is the `IpcServer` in `daemon/ipc_server.py`; the requests are in `daemon/ipc_handlers.py` and described in
[the socket protocol](../docs/protocol/ipc-unix-socket.md).

The controller the game sees is born in `make_virtual_pad`, in `integrations/virtual_pad.py`, one per physical controller: in
DualSense mode it is a DualSense through `uhid` (`integrations/uhid_gamepad.py`), and in Xbox mode an Xbox controller through `uinput`
(`integrations/uinput_gamepad.py`); `quer_uhid` decides which.

To go deeper: [the patched BlueZ](../docs/usage/receita-backport-bluez.md),
[the patched PipeWire](../docs/usage/receita-backport-pipewire.md),
[the patched COSMIC portal](../docs/usage/receita-backport-portal-cosmic.md),
[changing the signing key](../docs/usage/troca-da-chave.md), [the bot's app](../docs/usage/aplicativo-do-github.md), [the metrics](../docs/usage/metrics.md) and
[your first extension](../docs/usage/criar-extensao.md).

## Adding or changing a library

There are three files, and each one answers one question:

| file | what it says |
| --- | --- |
| `pyproject.toml` | what the project asks for, with the lowest version and, when a newer one breaks things, the highest |
| `constraints.txt` | the lowest version security requires |
| `travas-python.txt` | the exact version that gets installed; it is the project's “requirements” |

1. Write the request in `pyproject.toml` and the exact version in `travas-python.txt`.
2. A library that is compiled on the machine, such as PyGObject, gets an upper limit: the new version may need a package the
   system does not have. Raise the limit together with the package that `scripts/dev_bootstrap.sh` checks for.
3. Prove it in a clean folder, because your `.venv` already has everything and hides what is missing:
   `git clone . /tmp/limpo && bash /tmp/limpo/scripts/dev_bootstrap.sh --with-tray`.

`install.sh` and `scripts/dev_bootstrap.sh` install the versions in `travas-python.txt`.

## Testing a change in five minutes

1. Find the test for the area: `grep -rl "<module name>" tests/unit | head`.
2. Run just that one: `bash scripts/rodar-a-suite.sh tests/unit/<file>` (`python3 scripts/conferir.py` picks the tests for what changed on its own).
3. If you touched the interface: `.venv/bin/python -m hefesto_dualsense4unix.interface.gerar` and `HEFESTO_NA_TELA=1 ./run.sh --dev`.

## The pull request

`python3 scripts/conferir.py` runs on your machine the same list the team runs before the merge, taken from
`docs/data/conferencia.csv`: formatting, types, the tests for what you changed and personal data. It fixes matters
of form on its own (accents, comments, generated files) and shows everything still missing at once, with the command that solves it.
With `--conteiner`, it runs in a clean Ubuntu; with `--tudo`, over the whole tree and the whole test suite. The commit hook and the push hook
call the same command.

A version tag runs more on GitHub than a pull request does. What you can run beforehand, on your machine:

| what GitHub runs on the tag | the command |
| --- | --- |
| the checkers and the test suite with the system GTK | `python3 scripts/conferir.py --tudo` |
| the test suite on each Python version in `ci.yml` | `python3 scripts/conferir.py --matriz` |
| the setup on a clean Ubuntu | `python3 scripts/conferir.py --conteiner` |
| the packages and the install on the other distributions | only on GitHub |

`--matriz` runs the whole test suite once per version and prints one line for each: `verde` (green), `vermelho` (red) or `não rodou` (did not run). It does not
download a missing Python: it shows the `uv python install` that installs it, and the check does not turn green without it.

On GitHub:

1. The bot thanks you right away and proposes your `.mailmap` line with GitHub's `noreply` address, never your personal email.
2. The pull request only runs `enxuto`, which points out what weighs it down: comments, docstrings and junk files. The full check
   runs on a maintainer's machine, and the command above gives you the same answer on yours. A minor rule becomes a warning and turns
   nobody away: the only things that block are a failing test, a package that does not install, a security flaw, a secret and personal data.
3. Once the check is green and someone on the team other than the author has approved it, the pull request is merged.
4. Your public name goes into the [list of contributors](../docs/CONTRIBUIDORES.md) and into the release notes.

A new rule comes in with a [short record](../docs/ADR.md) and with the script that enforces it; without a script, it is only a warning.
In the team's other repositories, the `enxuto` hook is switched on once: `python3 scripts/enxuto.py ligar ../Forja ../hefesto-mod-itch`.

## The ten rules

These apply to every change, in order of importance; what each one is, why it exists and how it is checked are in [REGRAS.md](../docs/REGRAS.md).

1. Fix it at the source
2. Decide for every controller, every connection and every mode
3. Make the device obey the screen
4. Add to and remove from the system only through the installer
5. Teach the system instead of fighting it
6. Serve anyone on any PC
7. Keep a single source
8. Make the test bite
9. Do not weigh down the user's PC
10. Shrink without losing features

## When writing

- Brazilian Portuguese, with its accents, in code, text and commits; `tipo(escopo): o que muda` (type, scope, what changes).
- Code without comments or docstrings: the name says what it does.
- Tests are for behavior that breaks things for someone, and they fail when the fix is torn out. A test that checks wording,
  a file name or where a line lives does not get in.
- One page, one table, one document: nothing duplicated.
- Never the address of a real controller, a serial number, a person's name or a path from your machine. In tests, only the
  made-up ranges `aa:bb:cc`, `02:fe:` and `e8:47:3a`.
- Never `sudo ./install.sh`: it asks for the password when it needs it.
