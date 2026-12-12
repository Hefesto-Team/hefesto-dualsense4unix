from __future__ import annotations

import contextlib
import errno
import os
import socket
import struct
import time
from collections.abc import Callable, Iterator

from hefesto_dualsense4unix.integrations.window_backends.base import WindowInfo
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


_WL_DISPLAY = 1
_WL_DISPLAY_SYNC = 0
_WL_DISPLAY_GET_REGISTRY = 1
_WL_DISPLAY_EV_ERROR = 0

_WL_REGISTRY = 2
_WL_REGISTRY_BIND = 0
_WL_REGISTRY_EV_GLOBAL = 0

_INTERFACE = "zcosmic_toplevel_info_v1"
_VERSAO_LIGADA = 1

_INFO_EV_TOPLEVEL = 0
_INFO_EV_FINISHED = 1

_TOP_EV_CLOSED = 0
_TOP_EV_TITLE = 2
_TOP_EV_APP_ID = 3
_TOP_EV_STATE = 8
_TOP_REQ_DESTROY = 0

_ESTADO_ATIVADO = 2

_APERTO_DE_MAO_S = 2.0
_ESPERA_PARA_RELIGAR_S = 5.0
_TETO_POR_TIQUE = 64 * 1024

MOTIVO_SEM_PROTOCOLO = "cosmic_sem_protocolo"
MOTIVO_SEM_SOQUETE = "cosmic_sem_soquete"
MOTIVO_SEM_CONEXAO = "cosmic_sem_conexao"
MOTIVO_NENHUMA_ATIVA = "cosmic_nenhuma_ativa"
MOTIVO_ERRO_DO_PROTOCOLO = "cosmic_erro_do_protocolo"


def _enche(b: bytes) -> bytes:
    return b + b"\x00" * ((-len(b)) % 4)


def _mensagem(objeto: int, opcode: int, corpo: bytes) -> bytes:
    tamanho = 8 + len(corpo)
    return struct.pack("<II", objeto, (tamanho << 16) | opcode) + corpo


def _texto_no_fio(s: str) -> bytes:
    bruto = s.encode("utf-8") + b"\x00"
    return struct.pack("<I", len(bruto)) + _enche(bruto)


def _le_texto(corpo: bytes, pos: int) -> tuple[str, int]:
    (n,) = struct.unpack_from("<I", corpo, pos)
    pos += 4
    texto = corpo[pos : pos + max(n - 1, 0)].decode("utf-8", "replace")
    return texto, pos + ((n + 3) & ~3)


def _le_vetor(corpo: bytes, pos: int) -> tuple[bytes, int]:
    (n,) = struct.unpack_from("<I", corpo, pos)
    pos += 4
    return corpo[pos : pos + n], pos + ((n + 3) & ~3)


def caminho_do_soquete() -> str | None:
    tela = os.environ.get("WAYLAND_DISPLAY")
    if not tela:
        return None
    if tela.startswith("/"):
        return tela
    lar = os.environ.get("XDG_RUNTIME_DIR")
    if not lar:
        return None
    return os.path.join(lar, tela)


class _Janela:
    __slots__ = ("app_id", "ativada", "titulo")

    def __init__(self) -> None:
        self.app_id: str = ""
        self.titulo: str = ""
        self.ativada: bool = False


class CosmicToplevelBackend:
    backend_name: str = "cosmic"

    def __init__(self) -> None:
        self._soquete: socket.socket | None = None
        self._sobra: bytes = b""
        self._proximo_id: int = _WL_REGISTRY
        self._info: int = 0
        self._janelas: dict[int, _Janela] = {}
        self._desligado_de_vez: bool = False
        self._proxima_tentativa: float = 0.0
        self._anunciado: bool = False
        self.last_failure_reason: str | None = None


    @property
    def available(self) -> bool:
        return not self._desligado_de_vez

    @property
    def protocol_unsupported(self) -> bool:
        return self._desligado_de_vez

    def get_active_window_info(self) -> WindowInfo | None:
        if self._desligado_de_vez:
            self.last_failure_reason = MOTIVO_SEM_PROTOCOLO
            return None

        if self._soquete is None and not self._ligar():
            return None

        if not self._esvaziar():
            return None

        for janela in self._janelas.values():
            if janela.ativada:
                self.last_failure_reason = None
                return WindowInfo(
                    wm_class=janela.app_id or "unknown",
                    pid=0,
                    app_id=janela.app_id,
                    title=janela.titulo,
                    exe_basename="",
                )

        self.last_failure_reason = MOTIVO_NENHUMA_ATIVA
        return None

    def fechar(self) -> None:
        self._largar_conexao()

    def fds(self) -> list[int] | None:
        if self._soquete is None and (self._desligado_de_vez or not self._ligar()):
            return None
        if self._soquete is None:
            return None
        fd = self._soquete.fileno()
        return [fd] if fd >= 0 else None

    def drenar(self) -> bool:
        if self._soquete is None:
            return False
        antes = self._a_ativa()
        if not self._esvaziar():
            return True
        return self._a_ativa() != antes

    def _a_ativa(self) -> tuple[str, str] | None:
        for janela in self._janelas.values():
            if janela.ativada:
                return janela.app_id, janela.titulo
        return None


    def _ligar(self) -> bool:
        agora = time.monotonic()
        if agora < self._proxima_tentativa:
            self.last_failure_reason = MOTIVO_SEM_CONEXAO
            return False

        caminho = caminho_do_soquete()
        if not caminho:
            self.last_failure_reason = MOTIVO_SEM_SOQUETE
            self._proxima_tentativa = agora + _ESPERA_PARA_RELIGAR_S
            return False

        try:
            soquete = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            soquete.settimeout(_APERTO_DE_MAO_S)
            soquete.connect(caminho)
        except OSError as exc:
            logger.debug("cosmic_toplevel_conexao_recusada", err=str(exc))
            self.last_failure_reason = MOTIVO_SEM_CONEXAO
            self._proxima_tentativa = agora + _ESPERA_PARA_RELIGAR_S
            return False

        self._soquete = soquete
        self._sobra = b""
        self._proximo_id = _WL_REGISTRY
        self._info = 0
        self._janelas = {}

        try:
            globais = self._pedir_o_registro()
        except OSError as exc:
            logger.debug("cosmic_toplevel_registro_falhou", err=str(exc))
            self._largar_conexao()
            self.last_failure_reason = MOTIVO_SEM_CONEXAO
            return False

        if _INTERFACE not in globais:
            self._largar_conexao()
            self._desligado_de_vez = True
            self.last_failure_reason = MOTIVO_SEM_PROTOCOLO
            logger.info(
                "cosmic_toplevel_protocolo_ausente",
                hint=(
                    "o compositor não publica zcosmic_toplevel_info_v1 — "
                    "não é COSMIC, ou é uma versão sem o protocolo. Este "
                    "backend fica de fora; os outros da cascata seguem."
                ),
            )
            return False

        nome, versao_anunciada = globais[_INTERFACE]
        try:
            self._ligar_na_interface(nome)
        except OSError as exc:
            logger.debug("cosmic_toplevel_bind_falhou", err=str(exc))
            self._largar_conexao()
            self.last_failure_reason = MOTIVO_SEM_CONEXAO
            return False

        soquete.setblocking(False)
        if not self._anunciado:
            logger.info(
                "cosmic_toplevel_ligado",
                versao_anunciada=versao_anunciada,
                versao_ligada=_VERSAO_LIGADA,
                janelas=len(self._janelas),
                hint=(
                    "apps Wayland nativos passam a ser vistos pelo nome; o "
                    "PID continua invisível por este caminho (o xlib é quem "
                    "o resolve)."
                ),
            )
            self._anunciado = True
        return True

    def _pedir_o_registro(self) -> dict[str, tuple[int, int]]:
        soquete = self._exigir_soquete()
        registro = self._novo_id()
        soquete.sendall(
            _mensagem(_WL_DISPLAY, _WL_DISPLAY_GET_REGISTRY, struct.pack("<I", registro))
        )
        eco = self._novo_id()
        soquete.sendall(_mensagem(_WL_DISPLAY, _WL_DISPLAY_SYNC, struct.pack("<I", eco)))

        globais: dict[str, tuple[int, int]] = {}

        def anota(objeto: int, opcode: int, corpo: bytes) -> None:
            if objeto == registro and opcode == _WL_REGISTRY_EV_GLOBAL:
                (nome,) = struct.unpack_from("<I", corpo, 0)
                interface, pos = _le_texto(corpo, 4)
                (versao,) = struct.unpack_from("<I", corpo, pos)
                globais[interface] = (nome, versao)

        self._ler_ate(eco, anota)
        return globais

    def _ligar_na_interface(self, nome: int) -> None:
        soquete = self._exigir_soquete()
        self._info = self._novo_id()
        corpo = (
            struct.pack("<I", nome)
            + _texto_no_fio(_INTERFACE)
            + struct.pack("<II", _VERSAO_LIGADA, self._info)
        )
        soquete.sendall(_mensagem(_WL_REGISTRY, _WL_REGISTRY_BIND, corpo))
        eco = self._novo_id()
        soquete.sendall(_mensagem(_WL_DISPLAY, _WL_DISPLAY_SYNC, struct.pack("<I", eco)))
        self._ler_ate(eco, self._digerir)

    def _novo_id(self) -> int:
        identidade = self._proximo_id
        self._proximo_id += 1
        return identidade

    def _exigir_soquete(self) -> socket.socket:
        if self._soquete is None:
            raise OSError(errno.ENOTCONN, "sem conexão com o compositor")
        return self._soquete


    def _ler_ate(self, eco: int, trata: Callable[[int, int, bytes], None]) -> None:
        soquete = self._exigir_soquete()
        fim = time.monotonic() + _APERTO_DE_MAO_S
        while time.monotonic() < fim:
            dado = soquete.recv(_TETO_POR_TIQUE)
            if not dado:
                raise OSError(errno.EPIPE, "o compositor fechou o soquete")
            self._sobra += dado
            for objeto, opcode, corpo in self._destrinchar():
                if objeto == _WL_DISPLAY and opcode == _WL_DISPLAY_EV_ERROR:
                    self._reclamar(corpo)
                    return
                if objeto == eco:
                    return
                trata(objeto, opcode, corpo)
        raise OSError(errno.ETIMEDOUT, "o compositor não respondeu ao sync")

    def _esvaziar(self) -> bool:
        soquete = self._soquete
        if soquete is None:
            self.last_failure_reason = MOTIVO_SEM_CONEXAO
            return False
        lido = 0
        while lido < _TETO_POR_TIQUE:
            try:
                dado = soquete.recv(_TETO_POR_TIQUE - lido)
            except BlockingIOError:
                break
            except OSError as exc:
                logger.debug("cosmic_toplevel_leitura_falhou", err=str(exc))
                self._largar_conexao()
                self.last_failure_reason = MOTIVO_SEM_CONEXAO
                return False
            if not dado:
                logger.info(
                    "cosmic_toplevel_soquete_fechado",
                    hint="o compositor encerrou a conexão; religamos na próxima leitura.",
                )
                self._largar_conexao()
                self.last_failure_reason = MOTIVO_SEM_CONEXAO
                return False
            self._sobra += dado
            lido += len(dado)

        for objeto, opcode, corpo in self._destrinchar():
            if objeto == _WL_DISPLAY and opcode == _WL_DISPLAY_EV_ERROR:
                self._reclamar(corpo)
                self._largar_conexao()
                self.last_failure_reason = MOTIVO_ERRO_DO_PROTOCOLO
                return False
            self._digerir(objeto, opcode, corpo)
        return True

    def _destrinchar(self) -> Iterator[tuple[int, int, bytes]]:
        while len(self._sobra) >= 8:
            objeto, palavra = struct.unpack_from("<II", self._sobra, 0)
            tamanho = palavra >> 16
            if tamanho < 8 or len(self._sobra) < tamanho:
                return
            corpo = self._sobra[8:tamanho]
            self._sobra = self._sobra[tamanho:]
            yield objeto, palavra & 0xFFFF, corpo

    def _digerir(self, objeto: int, opcode: int, corpo: bytes) -> None:
        if objeto == self._info and self._info:
            if opcode == _INFO_EV_TOPLEVEL:
                (identidade,) = struct.unpack_from("<I", corpo, 0)
                self._janelas[identidade] = _Janela()
            elif opcode == _INFO_EV_FINISHED:
                self._janelas.clear()
                self._info = 0
            return

        janela = self._janelas.get(objeto)
        if janela is None:
            return
        if opcode == _TOP_EV_TITLE:
            janela.titulo, _ = _le_texto(corpo, 0)
        elif opcode == _TOP_EV_APP_ID:
            janela.app_id, _ = _le_texto(corpo, 0)
        elif opcode == _TOP_EV_STATE:
            vetor, _ = _le_vetor(corpo, 0)
            quantos = len(vetor) // 4
            estados = struct.unpack_from(f"<{quantos}I", vetor, 0) if quantos else ()
            janela.ativada = _ESTADO_ATIVADO in estados
        elif opcode == _TOP_EV_CLOSED:
            self._janelas.pop(objeto, None)
            self._destruir_janela(objeto)

    def _destruir_janela(self, objeto: int) -> None:
        soquete = self._soquete
        if soquete is None:
            return
        try:
            soquete.sendall(_mensagem(objeto, _TOP_REQ_DESTROY, b""))
        except OSError as exc:
            logger.debug("cosmic_toplevel_destroy_falhou", err=str(exc))

    def _reclamar(self, corpo: bytes) -> None:
        try:
            alvo, codigo = struct.unpack_from("<II", corpo, 0)
            texto, _ = _le_texto(corpo, 8)
        except struct.error:
            alvo, codigo, texto = 0, 0, "(ilegível)"
        logger.warning(
            "cosmic_toplevel_erro_do_protocolo",
            objeto=alvo,
            codigo=codigo,
            texto=texto,
        )

    def _largar_conexao(self) -> None:
        if self._soquete is not None:
            with contextlib.suppress(OSError):
                self._soquete.close()
        self._soquete = None
        self._sobra = b""
        self._info = 0
        self._janelas = {}
        self._proxima_tentativa = time.monotonic() + _ESPERA_PARA_RELIGAR_S


def sondar_o_compositor() -> dict[str, object]:
    backend = CosmicToplevelBackend()
    try:
        info = backend.get_active_window_info()
        return {
            "protocolo": backend.available,
            "motivo": backend.last_failure_reason,
            "janelas": len(backend._janelas),
            "wm_class": None if info is None else info.wm_class,
            "titulo": None if info is None else info.title,
        }
    finally:
        backend.fechar()


def _linha_para_o_doctor() -> str:
    r = sondar_o_compositor()
    return "|".join(
        [
            "protocolo=sim" if r["protocolo"] else "protocolo=nao",
            f"janelas={r['janelas']}",
            f"wm_class={r['wm_class'] or ''}",
            f"motivo={r['motivo'] or ''}",
        ]
    )


if __name__ == "__main__":  # pragma: no cover
    print(_linha_para_o_doctor())


__all__ = [
    "MOTIVO_ERRO_DO_PROTOCOLO",
    "MOTIVO_NENHUMA_ATIVA",
    "MOTIVO_SEM_CONEXAO",
    "MOTIVO_SEM_PROTOCOLO",
    "MOTIVO_SEM_SOQUETE",
    "CosmicToplevelBackend",
    "caminho_do_soquete",
    "sondar_o_compositor",
]
