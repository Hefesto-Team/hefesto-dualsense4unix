from __future__ import annotations

import os
import re
import shutil
import signal
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.app.actions import atos_da_bandeja as bandeja
from hefesto_dualsense4unix.integrations import fora_do_servico
from hefesto_dualsense4unix.interface import onde
from hefesto_dualsense4unix.utils import single_instance as si
from hefesto_dualsense4unix.utils.xdg_paths import runtime_dir

PRAZO_DA_BANDEJA_S = 10.0

VARIAVEIS_DA_TELA = (
    "WAYLAND_DISPLAY", "DISPLAY", "XAUTHORITY", "GDK_BACKEND",
    "DBUS_SESSION_BUS_ADDRESS", "XDG_SESSION_TYPE", "XDG_CURRENT_DESKTOP",
)

FORMA_DA_ABA = re.compile(r"[0-9a-z-]+\.html")


def arquivo_da_aba(pid: int) -> Path:
    return runtime_dir() / f"aba-{pid}"


def a_aba_de(pid: int) -> str:
    try:
        nome = arquivo_da_aba(pid).read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    if not FORMA_DA_ABA.fullmatch(nome) or not onde.pagina(nome, publicado=True).is_file():
        return ""
    return nome


def janelas_abertas() -> list[int]:
    pids: list[int] = []
    for arquivo in sorted(runtime_dir().glob("gui-*.pid")):
        pid = si._read_existing_pid(arquivo)
        if pid and si.is_alive(pid) and si._is_hefesto_dualsense4unix_process(pid):
            pids.append(pid)
    return pids


def a_tela_de(pid: int) -> dict[str, str]:
    try:
        bruto = Path(f"/proc/{pid}/environ").read_bytes()
    except OSError:
        return {}
    tela: dict[str, str] = {}
    for item in bruto.split(b"\0"):
        nome, _, valor = item.partition(b"=")
        chave = nome.decode(errors="replace")
        if chave in VARIAVEIS_DA_TELA:
            tela[chave] = valor.decode(errors="replace")
    return tela


def terminar(pid: int, prazo: float) -> bool:
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if not si.is_alive(pid):
            return True
        time.sleep(si.SIGTERM_POLL_INTERVAL_SEC)
    return not si.is_alive(pid)


def abrir_a_janela(tela: dict[str, str], aba: str = "", *,
                   abrir: Callable[..., Any] = fora_do_servico.abrir) -> str:
    lancador = shutil.which(bandeja.LANCADOR_DO_PAINEL) or str(
        Path.home() / ".local" / "bin" / bandeja.LANCADOR_DO_PAINEL)
    if not Path(lancador).is_file():
        return "janela: fechada, mas não achei o lançador para reabrir"
    ambiente = {**os.environ, **tela, "HEFESTO_NA_TELA": "1"}
    try:
        abrir([lancador, *(["--abre", aba] if aba else [])], env=ambiente,
              aplicativo=bandeja.LANCADOR_DO_PAINEL)
    except OSError as erro:
        return f"janela: fechada, e o lançador não abriu ({erro.strerror or erro})"
    return "janela: fechada e reaberta"


def recarregar(
    abrir: Callable[[dict[str, str], str], str] = abrir_a_janela,
    subir_a_bandeja: Callable[[], bool] = bandeja.garantir_a_bandeja,
) -> list[str]:
    janelas = janelas_abertas()
    frases: list[str] = [] if janelas else ["janela: nenhuma aberta"]
    for pid in janelas:
        tela = a_tela_de(pid)
        aba = a_aba_de(pid)
        if not terminar(pid, si.PRAZO_DO_DESLIGAMENTO_S):
            frases.append(f"janela: não fechou em {si.PRAZO_DO_DESLIGAMENTO_S:.0f} s")
            continue
        frases.append(abrir(tela, aba))
    vivas = bandeja.bandejas_da_sessao()
    if vivas and bandeja.fechar_as_bandejas(vivas, PRAZO_DA_BANDEJA_S):
        frases.append(f"ícone na bandeja: não fechou em {PRAZO_DA_BANDEJA_S:.0f} s")
        return frases
    subiu = subir_a_bandeja()
    if vivas:
        frases.append("ícone na bandeja: fechado e reaberto" if subiu
                      else "ícone na bandeja: fechado, e não subiu de novo")
    else:
        frases.append("ícone na bandeja: subiu" if subiu
                      else "ícone na bandeja: desligado pela escolha")
    return frases


def main() -> int:
    for frase in recarregar():
        print(frase)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
