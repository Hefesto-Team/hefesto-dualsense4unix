#!/usr/bin/env python3
"""O motivo da partida que falhou e a janela que o diz: um dono só, sem a venv.

O `run.sh`, a condição do serviço, o `doctor.sh` e o instalador gravam, leem e apagam o motivo
em `$XDG_STATE_HOME/hefesto-dualsense4unix/partida-que-falhou`. A janela
(D-0512-A-PARTIDA-QUE-FALHOU-TEM-UMA-FRASE-E-O-REINSTALAR) roda no GTK do `/usr/bin/python3 -I`,
uma por vez. Uso: `gravar <motivo>` | `ler` (sai 1 sem motivo) | `limpar` | `caminho` |
`janela <raiz> <motivo>`.
"""
from __future__ import annotations

import contextlib
import fcntl
import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any

NOME_DO_PRODUTO = "hefesto-dualsense4unix"
NOME_DO_ARQUIVO = "partida-que-falhou"
NOME_DA_VEZ = "partida-que-falhou.vez"

TITULO = "Hefesto"
FRASE = "O Hefesto precisa ser reinstalado."
REINSTALAR = "Reinstalar"
FECHAR = "Fechar"
COMANDO_COPIADO = "Comando copiado"

TERMINAIS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("xdg-terminal-exec", ()),
    ("x-terminal-emulator", ("-e",)),
    ("gnome-terminal", ("--",)),
    ("konsole", ("-e",)),
    ("cosmic-term", ("-e",)),
    ("xterm", ("-e",)),
)

_SEGURA_O_TERMINAL = (
    '"$1"; codigo=$?; echo; read -r -p "Aperte Enter para fechar. " _; exit "$codigo"'
)


def caminho_do_estado() -> Path:
    """O arquivo do motivo, na pasta de estado de quem roda."""
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / NOME_DO_PRODUTO / NOME_DO_ARQUIVO


def gravar(motivo: str) -> Path:
    """Grava o motivo (uma linha, sem quebra no meio) e devolve o caminho."""
    alvo = caminho_do_estado()
    alvo.parent.mkdir(parents=True, exist_ok=True)
    linha = " ".join(motivo.split())
    provisorio = alvo.with_name(alvo.name + ".novo")
    provisorio.write_text(linha + "\n", encoding="utf-8")
    os.replace(provisorio, alvo)
    return alvo


def ler() -> str | None:
    """O motivo gravado, ou None se a partida não falhou (ou o arquivo está vazio)."""
    try:
        texto = caminho_do_estado().read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return texto or None


def limpar() -> None:
    """Apaga o motivo: a venv voltou sã."""
    with contextlib.suppress(FileNotFoundError):
        caminho_do_estado().unlink()


def instalador(raiz: str | Path) -> Path:
    """O `install.sh` da árvore que falhou."""
    return Path(raiz) / "install.sh"


def comando_a_copiar(raiz: str | Path) -> str:
    """O comando que o «Reinstalar» copia quando não há terminal."""
    return shlex.quote(str(instalador(raiz)))


def linha_do_terminal(raiz: str | Path,
                      procurar: Callable[[str], str | None] = shutil.which) -> list[str] | None:
    """O primeiro terminal de `TERMINAIS` que existe, rodando o instalador; None sem nenhum."""
    for nome, antes in TERMINAIS:
        caminho = procurar(nome)
        if caminho:
            return [caminho, *antes, "bash", "-c", _SEGURA_O_TERMINAL, "install.sh",
                    str(instalador(raiz))]
    return None


def tomar_a_vez() -> IO[str] | None:
    """A trava da janela única; None quando outra janela da partida já está de pé."""
    pasta = Path(os.environ.get("XDG_RUNTIME_DIR") or caminho_do_estado().parent)
    pasta.mkdir(parents=True, exist_ok=True)
    trava = (pasta / NOME_DA_VEZ).open("a", encoding="utf-8")
    try:
        fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        trava.close()
        return None
    return trava


def montar_a_janela(raiz: str | Path, motivo: str, *,
                    procurar: Callable[[str], str | None] = shutil.which,
                    abrir: Callable[..., Any] = subprocess.Popen) -> tuple[Any, dict[str, Any]]:
    """A janela e as peças (`frase`, `reinstalar`, `fechar`), sem rodar o laço do GTK."""
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, Gtk

    if not Gtk.init_check(None)[0]:
        raise RuntimeError("o GTK não achou a tela")
    janela = Gtk.Window(title=TITULO)
    janela.set_icon_name(NOME_DO_PRODUTO)
    janela.set_resizable(False)
    janela.set_position(Gtk.WindowPosition.CENTER)
    caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
    caixa.set_border_width(24)
    frase = Gtk.Label(label=FRASE)
    frase.set_xalign(0)
    frase.set_tooltip_text(motivo)
    botoes = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    botoes.set_halign(Gtk.Align.END)
    fechar = Gtk.Button.new_with_label(FECHAR)
    reinstalar = Gtk.Button.new_with_label(REINSTALAR)
    reinstalar.get_style_context().add_class("suggested-action")
    reinstalar.set_can_default(True)

    def ao_reinstalar(botao: Any) -> None:
        linha = linha_do_terminal(raiz, procurar)
        if linha is not None:
            try:
                abrir(linha, start_new_session=True, stdin=subprocess.DEVNULL,
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass
            else:
                janela.destroy()
                return
        area = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        area.set_text(comando_a_copiar(raiz), -1)
        area.store()
        botao.set_label(COMANDO_COPIADO)

    reinstalar.connect("clicked", ao_reinstalar)
    fechar.connect("clicked", lambda _botao: janela.destroy())
    botoes.pack_start(fechar, False, False, 0)
    botoes.pack_start(reinstalar, False, False, 0)
    caixa.pack_start(frase, False, False, 0)
    caixa.pack_start(botoes, False, False, 0)
    janela.add(caixa)
    janela.set_default(reinstalar)
    reinstalar.grab_focus()
    return janela, {"frase": frase, "reinstalar": reinstalar, "fechar": fechar}


def mostrar_a_janela(raiz: str | Path, motivo: str) -> int:
    """Mostra a janela até o fim; sai 0 sem abrir se outra já está de pé, 1 sem GTK."""
    vez = tomar_a_vez()
    if vez is None:
        return 0
    try:
        try:
            janela, _pecas = montar_a_janela(raiz, motivo)
        except (ImportError, ValueError, RuntimeError):
            return 1
        from gi.repository import Gtk

        janela.connect("destroy", lambda _janela: Gtk.main_quit())
        janela.show_all()
        Gtk.main()
        return 0
    finally:
        vez.close()


def main(argv: list[str]) -> int:
    if not argv:
        sys.stderr.write(__doc__ or "")
        return 2
    verbo, resto = argv[0], argv[1:]
    if verbo == "gravar" and resto:
        gravar(" ".join(resto))
        return 0
    if verbo == "ler" and not resto:
        motivo = ler()
        if motivo is None:
            return 1
        sys.stdout.write(motivo + "\n")
        return 0
    if verbo == "limpar" and not resto:
        limpar()
        return 0
    if verbo == "janela" and len(resto) >= 2:
        return mostrar_a_janela(resto[0], " ".join(resto[1:]))
    if verbo == "caminho" and not resto:
        sys.stdout.write(str(caminho_do_estado()) + "\n")
        return 0
    sys.stderr.write("uso: partida_que_falhou.py gravar <motivo> | ler | limpar | caminho"
                     " | janela <raiz> <motivo>\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
