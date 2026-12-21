from __future__ import annotations

import ctypes
import errno
import os
import struct
import threading
import weakref
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from hefesto_dualsense4unix.integrations import no_do_vpad
from hefesto_dualsense4unix.integrations.no_do_vpad import resolver_no_do_vpad
from hefesto_dualsense4unix.integrations.quem_o_jogo_le import (
    ARVORE_DA_STEAM,
    Segurador,
    _entradas,
    _inode,
    _texto,
    _varrer,
    conta_como_jogo,
    por_que_conta,
    seguradores,
)
from hefesto_dualsense4unix.utils.espera import prontos_para_ler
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
SUFIXO_DO_MOVIMENTO = "Motion Sensors"

_APROVADOS_NO_DIARIO: dict[str, tuple[int, str, str]] = {}


def _caminho(valor: Any) -> str | None:
    return valor if isinstance(valor, str) and valor else None


def no_de_movimento(hidraw: str | None) -> str | None:
    if not hidraw:
        return None
    raiz = os.path.join(os.path.dirname(no_do_vpad.RAIZ_CLASS_INPUT), "hidraw",
                        os.path.basename(hidraw), "device", "input")
    for entrada in sorted(_entradas(raiz)):
        if not _texto(os.path.join(raiz, entrada, "name")).endswith(SUFIXO_DO_MOVIMENTO):
            continue
        for filho in sorted(_entradas(os.path.join(raiz, entrada))):
            if filho.startswith("event"):
                return os.path.join(no_do_vpad.RAIZ_DEV_INPUT, filho)
    return None


def resolver_com_o_movimento(**pedido: Any) -> dict[str, Any]:
    resolvido = dict(resolver_no_do_vpad(**pedido))
    resolvido["movimento"] = no_de_movimento(_caminho(resolvido.get("hidraw")))
    return resolvido


def _nos_e_movimento(
    vpad: Any, resolver: Callable[..., dict[str, Any]], raiz_dev: str | None
) -> tuple[dict[str, int | None], set[str]]:
    raiz_dev = RAIZ_DEV if raiz_dev is None else raiz_dev
    nos: dict[str, int | None] = {}
    do_movimento: set[str] = set()
    uniq = _caminho(getattr(vpad, "mac", None))
    nome = _caminho(getattr(vpad, "name", None))
    if uniq:
        resolvido = resolver(uniq=uniq, nome=nome)
        for chave_no, chave_ino in (("evdev", "ino"), ("hidraw", "hidraw_ino"), ("movimento", "")):
            caminho = _caminho(resolvido.get(chave_no))
            if caminho:
                ino = resolvido.get(chave_ino)
                nos[caminho] = ino if isinstance(ino, int) else None
                if chave_no != "evdev":
                    do_movimento.add(caminho)
    gadget = getattr(vpad, "_gadget", None)
    hidraw_do_gadget = _caminho(getattr(gadget, "hidraw", None))
    if hidraw_do_gadget:
        caminho = os.path.join(raiz_dev, os.path.basename(hidraw_do_gadget))
        nos.setdefault(caminho, None)
        do_movimento.add(caminho)
        movimento = no_de_movimento(hidraw_do_gadget)
        if movimento:
            nos.setdefault(movimento, None)
            do_movimento.add(movimento)
    from hefesto_dualsense4unix.integrations.uinput_gamepad import UinputGamepad, _nos_do_uinput

    if isinstance(vpad, UinputGamepad):
        for caminho_uinput in _nos_do_uinput(vpad):
            nos.setdefault(caminho_uinput, None)
    return nos, do_movimento


def nos_do_pad(
    vpad: Any,
    *,
    resolver: Callable[..., dict[str, Any]] = resolver_com_o_movimento,
    raiz_dev: str | None = None,
) -> dict[str, int | None]:
    return _nos_e_movimento(vpad, resolver, raiz_dev)[0]


def inodes(nos: dict[str, int | None]) -> dict[int, str]:
    achados: dict[int, str] = {}
    for caminho, ino in nos.items():
        if ino is None:
            ino = _inode(caminho)
        if ino:
            achados[ino] = caminho
    return achados


def _alvos_dos_pads(
    pads: dict[str, Any], resolver: Callable[..., dict[str, Any]], raiz_dev: str | None
) -> tuple[dict[int, str], dict[str, str], set[str]]:
    alvos: dict[int, str] = {}
    dono_do_no: dict[str, str] = {}
    do_movimento: set[str] = set()
    for chave, vpad in pads.items():
        nos, movimento = _nos_e_movimento(vpad, resolver, raiz_dev)
        for ino, caminho in inodes(nos).items():
            alvos[ino] = caminho
            dono_do_no[caminho] = chave
            if caminho in movimento:
                do_movimento.add(caminho)
    return alvos, dono_do_no, do_movimento


@dataclass
class PassoDaVarredura:
    a_partir_de: int = 0
    achados: dict[str, Segurador] = field(default_factory=dict)
    e_jogo: dict[int, tuple[bool, str]] = field(default_factory=dict)
    movimento: set[str] = field(default_factory=set)


def varredura_dos_pads(
    pads: dict[str, Any],
    *,
    raiz_proc: str | None = None,
    resolver: Callable[..., dict[str, Any]] = resolver_com_o_movimento,
    raiz_dev: str | None = None,
    meu_pid: int | None = None,
    passo: PassoDaVarredura | None = None,
    steam_le: bool = False,
) -> tuple[dict[str, Segurador], bool]:
    raiz_proc = RAIZ_PROC if raiz_proc is None else raiz_proc
    passo = PassoDaVarredura() if passo is None else passo
    alvos, dono_do_no, do_movimento = _alvos_dos_pads(pads, resolver, raiz_dev)
    eu = os.getpid() if meu_pid is None else meu_pid
    e_jogo = passo.e_jogo
    achados = passo.achados
    parou: list[int] = []
    lista, inteira = (
        _varrer(alvos, raiz_proc, True, passo.a_partir_de, parou) if alvos else ([], True)
    )
    for segurador in lista:
        dono = dono_do_no.get(segurador.no)
        le = segurador.no in do_movimento and dono not in passo.movimento
        if dono is None or (dono in achados and not le):
            continue
        if segurador.pid not in e_jogo:
            cmdline = _texto(os.path.join(raiz_proc, str(segurador.pid), "cmdline"))
            e_jogo[segurador.pid] = por_que_conta(
                segurador.nome, cmdline, pid=segurador.pid, meu_pid=eu, raiz_proc=raiz_proc
            )
        if e_jogo[segurador.pid][0]:
            achados.setdefault(dono, segurador)
            if le:
                passo.movimento.add(dono)
        elif le and steam_le and segurador.nome in ARVORE_DA_STEAM:
            passo.movimento.add(dono)
    resposta = dict(achados)
    if inteira:
        passo.a_partir_de = 0
        _diz_quem_aprovou(achados, e_jogo, dono_do_no)
    elif parou and parou[0] > passo.a_partir_de:
        passo.a_partir_de = parou[0]
    else:
        passo.a_partir_de = 0
        achados.clear()
        e_jogo.clear()
        passo.movimento.clear()
    return resposta, inteira


class VigiaDosNos:
    def __init__(self, *, libc: Any = None, ler: Callable[[int, int], bytes] = os.read) -> None:
        self._libc = libc
        self._ler = ler
        self._fd = _AINDA_NAO_LIGOU
        self._olhados: dict[str, tuple[int, int]] = {}

    def mexeram(self, alvos: dict[int, str]) -> bool:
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
            do_sistema = self._libc is None
            if do_sistema:
                self._libc = ctypes.CDLL(None, use_errno=True)
            try:
                self._fd = int(self._libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC))
            except (AttributeError, OSError):
                self._fd = -1
            if do_sistema and self._fd >= 0:
                weakref.finalize(self, os.close, self._fd)
        return self._fd >= 0

    def _drenar(self) -> bool:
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
                wd, mascara, _cookie, tamanho = _CABECALHO.unpack_from(dados, pos)
                pos += _CABECALHO.size + tamanho
                if mascara & (MASCARA_DO_NO | IN_Q_OVERFLOW):
                    mexeu = True
                    self._evento(wd, mascara)

    def _evento(self, wd: int, mascara: int) -> None:
        return


class AvisoDeAbertura(VigiaDosNos):
    def __init__(
        self, *, libc: Any = None, ler: Callable[[int, int], bytes] = os.read, fio: bool = True
    ) -> None:
        super().__init__(libc=libc, ler=ler)
        self._trava = threading.Lock()
        self._pad_do_no: dict[str, int] = {}
        self._pad_do_wd: dict[int, int] = {}
        self._abertos: dict[int, int] = {}
        self._vez = 0
        self._fio_ligado = not fio

    @property
    def vez(self) -> int:
        return self._vez

    def abriu(self, pad: int) -> bool:
        return pad in self._abertos

    def olhar(self, pad_do_no: dict[str, tuple[int, int]]) -> None:
        with self._trava:
            self._pad_do_no = {caminho: pad for caminho, (_ino, pad) in pad_do_no.items()}
            self.mexeram({ino: caminho for caminho, (ino, _pad) in pad_do_no.items()})
            self._pad_do_wd = {
                wd: self._pad_do_no[caminho]
                for caminho, (_ino, wd) in self._olhados.items()
                if caminho in self._pad_do_no
            }
        if self._pad_do_wd and not self._fio_ligado:
            self._fio_ligado = True
            threading.Thread(
                target=self._ouvir_sempre, name="hefesto-aviso-do-movimento", daemon=True
            ).start()

    def ouvir(self) -> None:
        with self._trava:
            if self._fd >= 0:
                self._drenar()

    def esquecer_ate(self, vez: int) -> None:
        with self._trava:
            self._abertos = {pad: v for pad, v in self._abertos.items() if v > vez}

    def _ouvir_sempre(self) -> None:
        while True:
            try:
                prontos_para_ler([self._fd], None)
            except (OSError, ValueError):
                return
            self.ouvir()

    def _evento(self, wd: int, mascara: int) -> None:
        if mascara & IN_Q_OVERFLOW:
            pads = set(self._pad_do_wd.values())
        elif mascara & IN_OPEN and wd in self._pad_do_wd:
            pads = {self._pad_do_wd[wd]}
        else:
            return
        self._vez += 1
        for pad in pads:
            self._abertos[pad] = self._vez


class QuemSeguraOsPads:
    def __init__(
        self,
        vigia: VigiaDosNos | None = None,
        aviso: AvisoDeAbertura | None = None,
        steam_le: Callable[[], bool] | None = None,
    ) -> None:
        self._steam_le = steam_le
        self._steam_lia: bool | None = None
        self._vigia = vigia if vigia is not None else VigiaDosNos()
        self._aviso = aviso if aviso is not None or vigia is not None else AvisoDeAbertura()
        self._trava = threading.Lock()
        self._chave: frozenset[tuple[int, str, str]] | None = None
        self._resposta: dict[str, Segurador] = {}
        self._passo = PassoDaVarredura()
        self._inteira = False
        self._vez_do_passo = 0
        self._lidos: dict[int, Any] = {}
        self._vistos: dict[int, Any] = {}

    def le_o_movimento(self, vpad: Any) -> bool:
        aviso = self._aviso
        pad = id(vpad)
        return (
            pad not in self._vistos
            or pad in self._lidos
            or (aviso is not None and aviso.abriu(pad))
        )

    def __call__(self, pads: dict[str, Any], **opcoes: Any) -> dict[str, Segurador]:
        with self._trava:
            alvos, dono, do_movimento = _alvos_dos_pads(
                pads, opcoes.get("resolver", resolver_com_o_movimento), opcoes.get("raiz_dev")
            )
            chave = frozenset((ino, caminho, dono[caminho]) for ino, caminho in alvos.items())
            mexeram = self._vigia.mexeram(alvos)
            raiz_proc = opcoes.get("raiz_proc") or RAIZ_PROC
            saiu = any(
                not os.path.isdir(os.path.join(raiz_proc, str(jogo.pid)))
                for jogo in self._resposta.values()
            )
            aviso = self._aviso
            steam = bool(self._steam_le()) if self._steam_le is not None else False
            if chave != self._chave or mexeram or saiu or steam != self._steam_lia:
                self._passo = PassoDaVarredura()
                self._chave = chave
                self._steam_lia = steam
                self._inteira = False
                if aviso is not None:
                    aviso.ouvir()
                self._vez_do_passo = aviso.vez if aviso is not None else 0
            if not self._inteira:
                self._resposta, self._inteira = varredura_dos_pads(
                    pads, passo=self._passo, steam_le=steam, **opcoes
                )
                lidos = {id(pads[d]): pads[d] for d in self._passo.movimento if d in pads}
                self._lidos = lidos if self._inteira else {**self._lidos, **lidos}
                if self._inteira:
                    self._vistos = {id(vpad): vpad for vpad in pads.values()}
                if self._inteira and aviso is not None:
                    aviso.esquecer_ate(self._vez_do_passo)
            if aviso is not None:
                aviso.olhar({
                    caminho: (ino, id(pads[dono[caminho]]))
                    for ino, caminho in alvos.items()
                    if caminho in do_movimento
                })
            return dict(self._resposta)


def _diz_quem_aprovou(
    achados: dict[str, Segurador],
    e_jogo: dict[int, tuple[bool, str]],
    dono_do_no: dict[str, str],
) -> None:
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
    with _TRAVA_DOS_LEITORES:
        leitor = getattr(dono, "_quem_segura_os_pads", None)
        if not isinstance(leitor, QuemSeguraOsPads):
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                steam_input_excecao_ativa,
            )

            leitor = QuemSeguraOsPads(steam_le=lambda: steam_input_excecao_ativa(dono))
            dono._quem_segura_os_pads = leitor
        return leitor


def quem_le_o_movimento(dono: Any, vpad: Any) -> Callable[[], bool]:
    quem = leitor_do_dono(dono)
    return lambda: quem.le_o_movimento(vpad)


def quem_segura(
    nos: dict[str, int | None],
    *,
    raiz_proc: str | None = None,
    meu_pid: int | None = None,
) -> list[tuple[Segurador, bool, str]]:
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
    "AvisoDeAbertura",
    "PassoDaVarredura",
    "QuemSeguraOsPads",
    "Segurador",
    "VigiaDosNos",
    "conta_como_jogo",
    "inodes",
    "leitor_do_dono",
    "no_de_movimento",
    "nos_do_pad",
    "quem_le_o_movimento",
    "quem_segura",
    "resolver_com_o_movimento",
    "varredura_dos_pads",
]
