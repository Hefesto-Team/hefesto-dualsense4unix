"""Quem segura os nós de cada pad virtual deste produto; o veredito é o de `quem_o_jogo_le`."""

from __future__ import annotations

import ctypes
import errno
import os
import struct
import threading
from collections.abc import Callable
from typing import Any

from hefesto_dualsense4unix.integrations.no_do_vpad import resolver_no_do_vpad
from hefesto_dualsense4unix.integrations.quem_o_jogo_le import (
    Segurador,
    _inode,
    _texto,
    _varrer,
    conta_como_jogo,
    por_que_conta,
    seguradores,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

RAIZ_PROC = "/proc"
RAIZ_DEV = "/dev"

IN_CLOSE_WRITE = 0x00000008
IN_CLOSE_NOWRITE = 0x00000010
IN_OPEN = 0x00000020
IN_Q_OVERFLOW = 0x00004000
IN_IGNORED = 0x00008000
MASCARA_DO_NO = IN_OPEN | IN_CLOSE_WRITE | IN_CLOSE_NOWRITE
_CABECALHO = struct.Struct("iIII")
_SEM_PERMISSAO = frozenset({errno.EACCES, errno.EPERM})
_AINDA_NAO_LIGOU = -2

_APROVADOS_NO_DIARIO: dict[str, tuple[int, str, str]] = {}


def _caminho(valor: Any) -> str | None:
    return valor if isinstance(valor, str) and valor else None


def nos_do_pad(
    vpad: Any,
    *,
    resolver: Callable[..., dict[str, Any]] = resolver_no_do_vpad,
    raiz_dev: str | None = None,
) -> dict[str, int | None]:
    """``{caminho do nó: inode}`` de um pad virtual, em todo caminho do produto.

    - uhid (DualSense e Edge): o ``evdev`` e o ``hidraw`` do `no_do_vpad`, pelo ``uniq`` forjado;
    - gadget USB: o mesmo, e o ``hidraw`` do lado do jogo que o gadget anotou;
    - uinput (Xbox): os ``event`` e ``js`` do ``inputN`` que o kernel deu ao pad
      (``UI_GET_SYSNAME``, pelo `_nos_do_uinput`), que vale com os pads homônimos do co-op e
      nunca casa um Xbox de verdade pelo nome.
    """
    raiz_dev = RAIZ_DEV if raiz_dev is None else raiz_dev
    nos: dict[str, int | None] = {}
    uniq = _caminho(getattr(vpad, "mac", None))
    nome = _caminho(getattr(vpad, "name", None))
    if uniq:
        resolvido = resolver(uniq=uniq, nome=nome)
        for chave_no, chave_ino in (("evdev", "ino"), ("hidraw", "hidraw_ino")):
            caminho = _caminho(resolvido.get(chave_no))
            if caminho:
                ino = resolvido.get(chave_ino)
                nos[caminho] = ino if isinstance(ino, int) else None
    gadget = getattr(vpad, "_gadget", None)
    hidraw_do_gadget = _caminho(getattr(gadget, "hidraw", None))
    if hidraw_do_gadget:
        nos.setdefault(os.path.join(raiz_dev, os.path.basename(hidraw_do_gadget)), None)
    from hefesto_dualsense4unix.integrations.uinput_gamepad import UinputGamepad, _nos_do_uinput

    if isinstance(vpad, UinputGamepad):
        for caminho_uinput in _nos_do_uinput(vpad):
            nos.setdefault(caminho_uinput, None)
    return nos


def inodes(nos: dict[str, int | None]) -> dict[int, str]:
    """``{inode: caminho}``: o publicado pelo `no_do_vpad`, ou o ``os.stat``, que não abre o nó."""
    achados: dict[int, str] = {}
    for caminho, ino in nos.items():
        if ino is None:
            ino = _inode(caminho)
        if ino:
            achados[ino] = caminho
    return achados


def _alvos_dos_pads(
    pads: dict[str, Any], resolver: Callable[..., dict[str, Any]], raiz_dev: str | None
) -> tuple[dict[int, str], dict[str, str]]:
    """``({inode: caminho}, {caminho: chave do pad})`` de todos os nós de ``pads``."""
    raiz_dev = RAIZ_DEV if raiz_dev is None else raiz_dev
    alvos: dict[int, str] = {}
    dono_do_no: dict[str, str] = {}
    for chave, vpad in pads.items():
        for ino, caminho in inodes(nos_do_pad(vpad, resolver=resolver, raiz_dev=raiz_dev)).items():
            alvos[ino] = caminho
            dono_do_no[caminho] = chave
    return alvos, dono_do_no


def jogos_por_pad(
    pads: dict[str, Any],
    *,
    raiz_proc: str | None = None,
    resolver: Callable[..., dict[str, Any]] = resolver_no_do_vpad,
    raiz_dev: str | None = None,
    meu_pid: int | None = None,
) -> dict[str, Segurador]:
    """``{chave: jogo}`` de cada pad de ``pads`` (``{chave: vpad}``) que um jogo segura.

    Uma varredura só para todos os pads; o primeiro valor é o primeiro jogo achado no ``/proc``.
    """
    return varredura_dos_pads(
        pads, raiz_proc=raiz_proc, resolver=resolver, raiz_dev=raiz_dev, meu_pid=meu_pid
    )[0]


def varredura_dos_pads(
    pads: dict[str, Any],
    *,
    raiz_proc: str | None = None,
    resolver: Callable[..., dict[str, Any]] = resolver_no_do_vpad,
    raiz_dev: str | None = None,
    meu_pid: int | None = None,
) -> tuple[dict[str, Segurador], bool]:
    """O `jogos_por_pad` e se a varredura do ``/proc`` chegou ao fim dentro do orçamento."""
    raiz_proc = RAIZ_PROC if raiz_proc is None else raiz_proc
    alvos, dono_do_no = _alvos_dos_pads(pads, resolver, raiz_dev)
    eu = os.getpid() if meu_pid is None else meu_pid
    e_jogo: dict[int, tuple[bool, str]] = {}
    achados: dict[str, Segurador] = {}
    lista, inteira = _varrer(alvos, raiz_proc, True) if alvos else ([], True)
    for segurador in lista:
        dono = dono_do_no.get(segurador.no)
        if dono is None or dono in achados:
            continue
        if segurador.pid not in e_jogo:
            cmdline = _texto(os.path.join(raiz_proc, str(segurador.pid), "cmdline"))
            e_jogo[segurador.pid] = por_que_conta(
                segurador.nome, cmdline, pid=segurador.pid, meu_pid=eu, raiz_proc=raiz_proc
            )
        if e_jogo[segurador.pid][0]:
            achados[dono] = segurador
    _diz_quem_aprovou(achados, e_jogo, dono_do_no)
    return achados, inteira


class VigiaDosNos:
    """O ``inotify`` dos nós dos pads: alguém abriu ou fechou um deles desde a última pergunta?

    O nó que não se lê (``EACCES``) fica sem olhar e se tenta de novo a cada pergunta: o jogo do
    mesmo usuário também não o abre, e a permissão que chega depois (o ACL do ``udev``) conta como
    mudança. Sem ``inotify``, toda pergunta responde que mudou.
    """

    def __init__(self, *, libc: Any = None, ler: Callable[[int, int], bytes] = os.read) -> None:
        self._libc = libc
        self._ler = ler
        self._fd = _AINDA_NAO_LIGOU
        self._olhados: dict[str, tuple[int, int]] = {}

    def mexeram(self, alvos: dict[int, str]) -> bool:
        """True quando a resposta guardada para ``alvos`` (``{inode: caminho}``) caducou."""
        if not self._ligar():
            return True
        mexeu = self._drenar()
        desejados = {caminho: ino for ino, caminho in alvos.items()}
        for caminho, (ino, wd) in list(self._olhados.items()):
            if desejados.get(caminho) != ino:
                self._libc.inotify_rm_watch(self._fd, wd)
                del self._olhados[caminho]
        for caminho, ino in desejados.items():
            if caminho in self._olhados:
                continue
            wd = int(self._libc.inotify_add_watch(self._fd, os.fsencode(caminho), MASCARA_DO_NO))
            if wd >= 0:
                self._olhados[caminho] = (ino, wd)
                mexeu = True
            elif ctypes.get_errno() not in _SEM_PERMISSAO:
                mexeu = True
        return mexeu

    def _ligar(self) -> bool:
        if self._fd == _AINDA_NAO_LIGOU:
            if self._libc is None:
                self._libc = ctypes.CDLL(None, use_errno=True)
            try:
                self._fd = int(self._libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC))
            except (AttributeError, OSError):
                self._fd = -1
        return self._fd >= 0

    def _drenar(self) -> bool:
        """Lê a fila do kernel; True se alguém abriu ou fechou um nó, ou se a fila estourou."""
        mexeu = False
        while True:
            try:
                dados = self._ler(self._fd, 64 * 1024)
            except BlockingIOError:
                return mexeu
            except OSError:
                return True
            if not dados:
                return mexeu
            pos = 0
            while pos + _CABECALHO.size <= len(dados):
                _wd, mascara, _cookie, tamanho = _CABECALHO.unpack_from(dados, pos)
                pos += _CABECALHO.size + tamanho
                if mascara & (MASCARA_DO_NO | IN_Q_OVERFLOW):
                    mexeu = True


class QuemSeguraOsPads:
    """O `jogos_por_pad` que só varre o ``/proc`` quando algo muda nos nós dos pads.

    Muda: o conjunto de nós (o controle que entra ou sai, o pad que renasce), um processo que
    abre ou fecha um nó (o jogo que pega o controle e o que sai, pelo `VigiaDosNos`) e a
    varredura que não chegou ao fim. Fora disso devolve a resposta guardada, sem tocar no
    ``/proc``: varrer os descritores de todo processo a cada tique prendia o GIL do laço que
    entrega a entrada ao jogo (06/12/2026: 23 mil descritores, ~50 ms a cada 2 s).
    """

    def __init__(self, vigia: VigiaDosNos | None = None) -> None:
        self._vigia = vigia if vigia is not None else VigiaDosNos()
        self._trava = threading.Lock()
        self._chave: frozenset[tuple[int, str, str]] | None = None
        self._resposta: dict[str, Segurador] = {}

    def __call__(self, pads: dict[str, Any], **opcoes: Any) -> dict[str, Segurador]:
        with self._trava:
            alvos, dono = _alvos_dos_pads(
                pads, opcoes.get("resolver", resolver_no_do_vpad), opcoes.get("raiz_dev")
            )
            chave = frozenset((ino, caminho, dono[caminho]) for ino, caminho in alvos.items())
            mexeram = self._vigia.mexeram(alvos)
            if chave != self._chave or mexeram:
                self._resposta, inteira = varredura_dos_pads(pads, **opcoes)
                self._chave = chave if inteira else None
            return dict(self._resposta)


def _diz_quem_aprovou(
    achados: dict[str, Segurador],
    e_jogo: dict[int, tuple[bool, str]],
    dono_do_no: dict[str, str],
) -> None:
    """Registra, só quando muda, o processo que segura cada pad como jogo e o motivo."""
    for dono in set(dono_do_no.values()) - set(achados):
        _APROVADOS_NO_DIARIO.pop(dono, None)
    for dono, segurador in achados.items():
        motivo = e_jogo[segurador.pid][1]
        marca = (segurador.pid, segurador.nome, motivo)
        if _APROVADOS_NO_DIARIO.get(dono) == marca:
            continue
        _APROVADOS_NO_DIARIO[dono] = marca
        logger.info(
            "pad_segurado_por_jogo",
            pad=dono,
            processo=segurador.nome,
            pid=segurador.pid,
            motivo=motivo,
        )


_TRAVA_DOS_LEITORES = threading.Lock()


def leitor_do_dono(dono: Any) -> QuemSeguraOsPads:
    """O `QuemSeguraOsPads` de ``dono`` (o daemon), um por dono, criado na primeira pergunta."""
    with _TRAVA_DOS_LEITORES:
        leitor = getattr(dono, "_quem_segura_os_pads", None)
        if not isinstance(leitor, QuemSeguraOsPads):
            leitor = QuemSeguraOsPads()
            dono._quem_segura_os_pads = leitor
        return leitor


def quem_segura(
    nos: dict[str, int | None],
    *,
    raiz_proc: str | None = None,
    meu_pid: int | None = None,
) -> list[tuple[Segurador, bool, str]]:
    """Cada processo que segura um dos ``nos``, se conta como jogo e por quê."""
    raiz = RAIZ_PROC if raiz_proc is None else raiz_proc
    eu = os.getpid() if meu_pid is None else meu_pid
    vereditos = []
    for segurador in seguradores(inodes(nos), raiz_proc=raiz):
        cmdline = _texto(os.path.join(raiz, str(segurador.pid), "cmdline"))
        jogo, motivo = por_que_conta(
            segurador.nome, cmdline, pid=segurador.pid, meu_pid=eu, raiz_proc=raiz
        )
        vereditos.append((segurador, jogo, motivo))
    return vereditos


__all__ = [
    "QuemSeguraOsPads",
    "Segurador",
    "VigiaDosNos",
    "conta_como_jogo",
    "inodes",
    "jogos_por_pad",
    "leitor_do_dono",
    "nos_do_pad",
    "quem_segura",
    "varredura_dos_pads",
]
