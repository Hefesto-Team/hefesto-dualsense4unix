from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass

from hefesto_dualsense4unix.integrations import censo_dos_lancadores as _censo
from hefesto_dualsense4unix.integrations import fora_do_servico
from hefesto_dualsense4unix.integrations.ambiente_do_jogo import ambiente_limpo
from hefesto_dualsense4unix.integrations.quem_o_jogo_le import (
    _texto,
    conta_como_jogo,
    descendentes,
    ha_jogo_aberto,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

ESPERA_PARA_FECHAR_S: float = 12.0

PASSO_DA_ESPERA_S: float = 0.5

RAIZ_PROC = "/proc"


AJUDANTES: tuple[str, ...] = (
    "bwrap",
    "srt-",
    "pv-",
    "zypak-",
    "chrome_crashpad",
    "xdg-dbus-proxy",
    "fossilize_repla",
    "x86_64-linux-gn",
    "i386-linux-gnu",
)


@dataclass(frozen=True)
class Lancador:
    chave: str
    nome: str
    processos: tuple[str, ...]
    flatpak: str | None = None
    nativo: str | None = None
    ajudantes: tuple[str, ...] = AJUDANTES


LANCADORES: tuple[Lancador, ...] = tuple(
    Lancador(f.bloco.chave, f.reposicao.nome, f.reposicao.processos,
             flatpak=f.reposicao.flatpak, nativo=f.reposicao.nativo)
    for f in _censo.DE_FABRICA if f.reposicao is not None)


def _rodar(args: list[str], *, timeout: float = 5.0) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            args, capture_output=True, text=True, timeout=timeout, check=False,
            env={**os.environ, "LC_ALL": "C", "LANG": "C"})
    except (OSError, subprocess.SubprocessError):
        return None


def _pids_de_flatpak(app_id: str) -> list[int]:
    if shutil.which("flatpak") is None:
        return []
    proc = _rodar(["flatpak", "ps", "--columns=application,pid"])
    if proc is None or proc.returncode != 0:
        return []
    achados: list[int] = []
    for linha in proc.stdout.splitlines():
        campos = linha.split()
        if len(campos) >= 2 and campos[0] == app_id and campos[1].isdigit():
            achados.append(int(campos[1]))
    return achados


def pids_de(lancador: Lancador) -> list[int]:
    achados: set[int] = set()
    for nome in lancador.processos:
        proc = _rodar(["pgrep", "-x", nome])
        if proc is not None and proc.returncode == 0:
            achados.update(int(x) for x in proc.stdout.split() if x.isdigit())
    if lancador.flatpak:
        achados.update(_pids_de_flatpak(lancador.flatpak))
    achados.discard(os.getpid())
    from hefesto_dualsense4unix.integrations.steam_launch_options import e_deste_lar

    return sorted(pid for pid in achados if e_deste_lar(pid))


def esta_aberto(lancador: Lancador) -> bool:
    return bool(pids_de(lancador))


def abertos() -> list[Lancador]:
    return [x for x in LANCADORES if esta_aberto(x)]


def jogo_aberto() -> bool:
    from hefesto_dualsense4unix.integrations.steam_launch_options import (
        invalidar_varredura_de_proc,
        steam_game_running,
    )

    invalidar_varredura_de_proc()
    return steam_game_running() or ha_jogo_aberto()


def jogo_debaixo_de(lancador: Lancador) -> bool:
    for pid in descendentes(pids_de(lancador), RAIZ_PROC):
        pasta = os.path.join(RAIZ_PROC, str(pid))
        nome, cmdline = _texto(os.path.join(pasta, "comm")), _texto(os.path.join(pasta, "cmdline"))
        if nome in lancador.processos or nome.startswith(lancador.ajudantes):
            continue
        if "--type=" not in cmdline and conta_como_jogo(
            nome, cmdline, pid=pid, meu_pid=os.getpid(), raiz_proc=RAIZ_PROC
        ):
            return True
    return False


def fechar(lancador: Lancador) -> bool:
    if lancador.chave == "steam":
        from hefesto_dualsense4unix.integrations.steam_launch_options import stop_steam

        return stop_steam()

    for pid in pids_de(lancador):
        try:
            os.kill(pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError) as erro:
            logger.info("repor_lancador_sinal_recusado",
                        lancador=lancador.chave, pid=pid, erro=str(erro))

    limite = time.monotonic() + ESPERA_PARA_FECHAR_S
    while time.monotonic() < limite:
        if not esta_aberto(lancador):
            return True
        time.sleep(PASSO_DA_ESPERA_S)
    return not esta_aberto(lancador)


def abrir(lancador: Lancador) -> bool:
    if lancador.chave == "steam":
        from hefesto_dualsense4unix.integrations.steam_launcher import (
            open_or_focus_steam,
        )

        return bool(open_or_focus_steam())

    comando: list[str] | None = None
    if lancador.flatpak and shutil.which("flatpak") is not None:
        comando = ["flatpak", "run", lancador.flatpak]
    elif lancador.nativo and shutil.which(lancador.nativo) is not None:
        comando = [lancador.nativo]
    if comando is None:
        logger.info("repor_lancador_sem_caminho", lancador=lancador.chave)
        return False

    try:
        fora_do_servico.abrir(
            comando,
            env=ambiente_limpo(os.environ),
            aplicativo=lancador.flatpak or lancador.nativo or lancador.chave,
            popen=subprocess.Popen,
        )
    except (OSError, subprocess.SubprocessError) as erro:
        logger.warning("repor_lancador_nao_abriu",
                       lancador=lancador.chave, erro=str(erro))
        return False
    return True


@dataclass(frozen=True)
class Recibo:
    estavam_abertos: tuple[str, ...] = ()
    repostos: tuple[str, ...] = ()
    nao_fecharam: tuple[str, ...] = ()
    nao_reabriram: tuple[str, ...] = ()
    barrado_por_jogo: bool = False

    @property
    def falhou(self) -> bool:
        return bool(self.nao_fecharam or self.nao_reabriram)


def repor() -> Recibo:
    if jogo_aberto():
        return Recibo(barrado_por_jogo=True)

    de_pe = abertos()
    if not de_pe:
        return Recibo()
    if any(jogo_debaixo_de(x) for x in de_pe):
        return Recibo(barrado_por_jogo=True)

    fechados = [x for x in de_pe if fechar(x)]
    nao_fecharam = tuple(x.nome for x in de_pe if x not in fechados)

    repostos: list[str] = []
    nao_reabriram: list[str] = []
    for lancador in fechados:
        (repostos if abrir(lancador) else nao_reabriram).append(lancador.nome)

    return Recibo(
        estavam_abertos=tuple(x.nome for x in de_pe),
        repostos=tuple(repostos),
        nao_fecharam=nao_fecharam,
        nao_reabriram=tuple(nao_reabriram),
    )


def frase_do_recibo(recibo: Recibo) -> str:
    if recibo.barrado_por_jogo:
        return ("Tem jogo aberto, então não mexi no lançador — fechá-lo "
                "fecharia o jogo junto. O reinício vale a partir do próximo "
                "que você abrir.")
    if not recibo.estavam_abertos:
        return "Nenhum lançador estava aberto — não havia o que repor."

    partes: list[str] = []
    if recibo.repostos:
        partes.append(f"Fechei e reabri: {', '.join(recibo.repostos)}.")
    if recibo.nao_fecharam:
        partes.append(
            f"Não consegui fechar: {', '.join(recibo.nao_fecharam)} — "
            "ficou aberto do jeito que estava.")
    if recibo.nao_reabriram:
        partes.append(
            f"Fechei mas não consegui reabrir: {', '.join(recibo.nao_reabriram)}.")
    return " ".join(partes)


__all__ = [
    "LANCADORES",
    "Lancador",
    "Recibo",
    "abertos",
    "abrir",
    "esta_aberto",
    "fechar",
    "frase_do_recibo",
    "jogo_aberto",
    "jogo_debaixo_de",
    "pids_de",
    "repor",
]
