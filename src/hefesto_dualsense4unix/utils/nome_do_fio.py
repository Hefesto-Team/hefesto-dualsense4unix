from __future__ import annotations

import ctypes
import os
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

BYTES_DO_NOME = 15

_PR_SET_NAME = 15

_DO_ALVO = re.compile(r"^Thread-\d+ \((?P<alvo>.+)\)$")

_PREFIXOS_LONGOS = (("ThreadPoolExecutor-", "pool-"),)


def _carregar_o_prctl() -> Any:
    try:
        return ctypes.CDLL("libc.so.6", use_errno=True).prctl
    except (OSError, AttributeError) as exc:
        logger.debug("nome_do_fio_sem_prctl", err=str(exc))
        return None


_PRCTL = _carregar_o_prctl()

_original: Callable[[threading.Thread], None] | None = None


def nome_curto(nome: str) -> bytes:
    achado = _DO_ALVO.match(nome)
    if achado is not None:
        nome = achado.group("alvo")
    for longo, curto in _PREFIXOS_LONGOS:
        if nome.startswith(longo):
            nome = curto + nome[len(longo):]
    cru = nome.encode("utf-8")[:BYTES_DO_NOME]
    return cru.decode("utf-8", errors="ignore").encode("utf-8")


def dar_o_nome(nome: str) -> bool:
    prctl = _PRCTL
    if prctl is None:
        return False
    return int(prctl(_PR_SET_NAME, ctypes.c_char_p(nome_curto(nome)), 0, 0, 0)) == 0


def instalar() -> bool:
    global _original
    if _original is not None:
        return True
    if _PRCTL is None:
        return False
    original = threading.Thread._bootstrap_inner  # type: ignore[attr-defined]

    def _nascer_com_nome(fio: threading.Thread) -> None:
        try:
            dar_o_nome(fio.name)
        except Exception as exc:
            logger.debug("nome_do_fio_nao_pegou", fio=fio.name, err=str(exc))
        original(fio)

    _original = original
    threading.Thread._bootstrap_inner = _nascer_com_nome  # type: ignore[attr-defined]
    return True


def desinstalar() -> None:
    global _original
    if _original is None:
        return
    threading.Thread._bootstrap_inner = _original  # type: ignore[attr-defined]
    _original = None


def nome_no_kernel(tid: int, pid: int | str = "self") -> str | None:
    try:
        return Path(f"/proc/{pid}/task/{tid}/comm").read_text(encoding="utf-8").strip()
    except OSError as exc:
        logger.debug("nome_do_fio_ilegivel", tid=tid, err=str(exc))
        return None


@dataclass(frozen=True)
class CustoDoFio:
    tid: int
    nome: str
    nucleo: float
    acordadas_s: float


def _leitura_do_fio(pasta: Path) -> tuple[str, int, int] | None:
    try:
        nome = (pasta / "comm").read_text(encoding="utf-8").strip()
        stat = (pasta / "stat").read_text(encoding="utf-8")
        campos = stat[stat.rindex(")") + 2:].split()
        tiques = int(campos[11]) + int(campos[12])
        voluntarias = 0
        for linha in (pasta / "status").read_text(encoding="utf-8").splitlines():
            if linha.startswith("voluntary_ctxt_switches:"):
                voluntarias = int(linha.split()[1])
        return nome, tiques, voluntarias
    except (OSError, ValueError, IndexError) as exc:
        logger.debug("fio_saiu_no_meio_da_leitura", fio=pasta.name, err=str(exc))
        return None


def _leitura_dos_fios(pid: int | str) -> dict[int, tuple[str, int, int]]:
    leituras: dict[int, tuple[str, int, int]] = {}
    for pasta in Path(f"/proc/{pid}/task").iterdir():
        if not pasta.name.isdigit():
            continue
        lida = _leitura_do_fio(pasta)
        if lida is not None:
            leituras[int(pasta.name)] = lida
    return leituras


def custo_dos_fios(
    pid: int | str,
    janela_s: float,
    dormir: Callable[[float], None] = time.sleep,
) -> list[CustoDoFio]:
    tiques_s = os.sysconf("SC_CLK_TCK")
    antes = _leitura_dos_fios(pid)
    comeco = time.monotonic()
    dormir(janela_s)
    depois = _leitura_dos_fios(pid)
    passou = max(time.monotonic() - comeco, janela_s, 1e-3)
    custos = [
        CustoDoFio(
            tid=tid,
            nome=nome,
            nucleo=max(tiques - antes[tid][1], 0) / tiques_s / passou,
            acordadas_s=max(voluntarias - antes[tid][2], 0) / passou,
        )
        for tid, (nome, tiques, voluntarias) in depois.items()
        if tid in antes
    ]
    return sorted(custos, key=lambda c: (c.nucleo, c.acordadas_s), reverse=True)


__all__ = [
    "BYTES_DO_NOME",
    "CustoDoFio",
    "custo_dos_fios",
    "dar_o_nome",
    "desinstalar",
    "instalar",
    "nome_curto",
    "nome_no_kernel",
]
