"""O dono do evento — O-REPOUSO-ESPERA-O-EVENTO-01 (29/09/2026)."""

from __future__ import annotations

import contextlib
import ctypes
import os
import struct
import threading
from collections.abc import Callable
from typing import Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

RAIZ_DAS_ENTRADAS = "/dev/input"
RAIZ_DOS_NOS = "/dev"
PREFIXO_DOS_NOS = "hidraw"

NOMES = "nomes"
CRIACOES = "criações"
PERMISSOES = "permissões"
_TIPOS: tuple[str, ...] = (NOMES, CRIACOES, PERMISSOES)

IN_ATTRIB = 0x00000004
IN_CLOSE_WRITE = 0x00000008
IN_MOVED_FROM = 0x00000040
IN_MOVED_TO = 0x00000080
IN_CREATE = 0x00000100
IN_DELETE = 0x00000200
IN_DELETE_SELF = 0x00000400
IN_MOVE_SELF = 0x00000800
IN_Q_OVERFLOW = 0x00004000
IN_IGNORED = 0x00008000
IN_ISDIR = 0x40000000
IN_ONLYDIR = 0x01000000

MASCARA_DO_OLHAR = (
    IN_CREATE
    | IN_DELETE
    | IN_MOVED_FROM
    | IN_MOVED_TO
    | IN_ATTRIB
    | IN_DELETE_SELF
    | IN_MOVE_SELF
    | IN_ONLYDIR
)

MASCARA_DA_PASTA = (
    IN_CLOSE_WRITE
    | IN_CREATE
    | IN_DELETE
    | IN_MOVED_FROM
    | IN_MOVED_TO
    | IN_DELETE_SELF
    | IN_MOVE_SELF
    | IN_ONLYDIR
)

FiltroDoNome = Callable[[str, int], bool]

_NOMES_QUE_NAO_MUDAM_A_PASTA = (".lock", ".tmp")

_CABECALHO = struct.Struct("iIII")
_TAMANHO_DA_LEITURA = 64 * 1024

_EPOCA = 0
_EPOCA_TRAVA = threading.Lock()


def _nova_epoca() -> int:
    global _EPOCA
    with _EPOCA_TRAVA:
        _EPOCA += 1
        return _EPOCA


def _normal(raiz: str) -> str:
    return os.path.normpath(str(raiz))


def _libc_do_processo() -> Any:
    """A ``libc`` já carregada no processo (``dlopen(NULL)``, sem procurar arquivo)."""
    return ctypes.CDLL(None, use_errno=True)


class DonoDoEvento:
    """O ``inotify`` das duas raízes, e as gerações de cada uma."""

    def __init__(
        self,
        *,
        entradas: str = RAIZ_DAS_ENTRADAS,
        nos: str = RAIZ_DOS_NOS,
        prefixo_dos_nos: str = PREFIXO_DOS_NOS,
        libc: Any = None,
        ler: Callable[[int, int], bytes] | None = None,
    ) -> None:
        self.raiz_das_entradas = _normal(entradas)
        self.raiz_dos_nos = _normal(nos)
        self._prefixos = {self.raiz_das_entradas: "", self.raiz_dos_nos: prefixo_dos_nos}
        self._libc = libc
        self._ler = ler if ler is not None else os.read
        self._trava = threading.Lock()
        self._fd = -1
        self._armes = 0
        self._epoca = 0
        self._raiz_do_wd: dict[int, str] = {}
        self._vivas: set[str] = set()
        self._geracoes: dict[str, dict[str, int]] = {
            raiz: dict.fromkeys(_TIPOS, 0) for raiz in self._prefixos
        }
        self._ouvintes: list[Callable[[], None]] = []
        self._pastas: set[str] = set()
        self._olhares: dict[str, list[tuple[str, FiltroDoNome | None]]] = {}
        self._ouvintes_da_pasta: dict[str, list[Callable[[], None]]] = {}

    @property
    def armado(self) -> bool:
        return self._armes > 0

    @property
    def epoca(self) -> int:
        return self._epoca

    def armar(self) -> bool:
        """Liga o ``inotify``. False = não ligou, e nada aqui responde."""
        with self._trava:
            if self._armes > 0:
                self._armes += 1
                return True
            libc = self._libc if self._libc is not None else _libc_do_processo()
            try:
                fd = int(libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC))
            except Exception:
                return False
            if fd < 0:
                return False
            raiz_do_wd: dict[int, str] = {}
            for raiz in self._prefixos:
                if raiz in self._pastas:
                    continue
                try:
                    wd = int(libc.inotify_add_watch(fd, os.fsencode(raiz), MASCARA_DO_OLHAR))
                except Exception:
                    wd = -1
                if wd >= 0:
                    raiz_do_wd[wd] = raiz
            if not raiz_do_wd:
                with contextlib.suppress(OSError):
                    os.close(fd)
                return False
            self._fd = fd
            self._raiz_do_wd = raiz_do_wd
            self._vivas = set(raiz_do_wd.values())
            self._armes = 1
            self._epoca = _nova_epoca()
            return True

    def desarmar(self) -> None:
        """Desfaz um ``armar``; no último, fecha o fd e zera os caches presos a ele."""
        with self._trava:
            if self._armes == 0:
                return
            self._armes -= 1
            if self._armes > 0:
                return
            fd, self._fd = self._fd, -1
            self._raiz_do_wd = {}
            self._vivas = set()
            for pasta in self._pastas:
                self._prefixos.pop(pasta, None)
                self._geracoes.pop(pasta, None)
            self._pastas = set()
            self._olhares = {}
            self._ouvintes_da_pasta = {}
            with contextlib.suppress(OSError):
                os.close(fd)
        _limpar_os_caches()


    @property
    def descritor(self) -> int:
        """O fd do ``inotify``, para quem quer acordar com ele; -1 desarmado."""
        return self._fd

    def ouvir(self, ouvinte: Callable[[], None]) -> Callable[[], None]:
        """Chama ``ouvinte`` a cada geração que sobe, de qualquer fio. Não pode demorar."""
        with self._trava:
            self._ouvintes.append(ouvinte)

        def soltar() -> None:
            with self._trava, contextlib.suppress(ValueError):
                self._ouvintes.remove(ouvinte)

        return soltar

    def ouvir_a_pasta(self, raiz: str, ouvinte: Callable[[], None]) -> Callable[[], None]:
        """Chama ``ouvinte`` a cada geração que sobe na pasta ``raiz`` (a de :meth:`olhar_a_pasta`),
        de qualquer fio e sob a trava deste dono: não pode demorar nem chamar o dono."""
        chave = _normal(raiz)
        with self._trava:
            self._ouvintes_da_pasta.setdefault(chave, []).append(ouvinte)

        def soltar() -> None:
            with self._trava, contextlib.suppress(ValueError):
                self._ouvintes_da_pasta.get(chave, []).remove(ouvinte)

        return soltar

    def drenar(self) -> None:
        """Lê o que o kernel enfileirou agora, e os ouvintes ficam sabendo."""
        with self._trava:
            self._drenar()

    def olhar_a_pasta(
        self, raiz: str, prefixo: str = "", filtro: FiltroDoNome | None = None
    ) -> bool:
        """Põe a pasta ``raiz`` sob o olhar dos arquivos que fecham, entram, saem ou trocam de
        nome, só os que começam por ``prefixo`` e que ``filtro(nome, máscara)`` aceita. Quem olha
        a mesma pasta com outro prefixo soma o seu: o evento conta se um deles aceita. False =
        desarmado ou pasta ausente."""
        chave = _normal(raiz)
        with self._trava:
            if self._armes == 0:
                return False
            if chave in self._vivas and chave in self._pastas:
                olhares = self._olhares.setdefault(chave, [])
                if (prefixo, filtro) not in olhares:
                    olhares.append((prefixo, filtro))
                return True
            if chave in self._vivas:
                return True
            libc = self._libc if self._libc is not None else _libc_do_processo()
            try:
                wd = int(libc.inotify_add_watch(self._fd, os.fsencode(chave), MASCARA_DA_PASTA))
            except Exception:
                return False
            if wd < 0:
                return False
            self._pastas.add(chave)
            self._prefixos[chave] = prefixo
            olhares = self._olhares.setdefault(chave, [])
            if (prefixo, filtro) not in olhares:
                olhares.append((prefixo, filtro))
            self._geracoes.setdefault(chave, dict.fromkeys(_TIPOS, 0))
            self._raiz_do_wd[wd] = chave
            self._vivas.add(chave)
            return True

    def olha(self, raiz: str) -> bool:
        """Esta raiz está sob o olhar agora? (armado, e o olhar da raiz vivo)."""
        with self._trava:
            if self._armes == 0:
                return False
            self._drenar()
            return _normal(raiz) in self._vivas

    def geracao(self, raiz: str, tipo: str = NOMES) -> int | None:
        """A geração ``tipo`` da ``raiz``; None = não se olha (e não se guarda nada)."""
        ficha = self.ficha((raiz, tipo))
        return None if ficha is None else ficha[1]

    def ficha(self, *pedidos: tuple[str, str]) -> tuple[int, ...] | None:
        """``(época, geração, …)`` dos pedidos, ou None se algum não se olha."""
        with self._trava:
            if self._armes == 0:
                return None
            self._drenar()
            valores: list[int] = [self._epoca]
            for raiz, tipo in pedidos:
                chave = _normal(raiz)
                if chave not in self._vivas:
                    return None
                valores.append(self._geracoes[chave][tipo])
            return tuple(valores)


    def _drenar(self) -> None:
        """Lê tudo o que o kernel enfileirou. Chamado sob a trava."""
        while self._fd >= 0:
            try:
                dados = self._ler(self._fd, _TAMANHO_DA_LEITURA)
            except BlockingIOError:
                return
            except OSError:
                self._subir_tudo()
                self._vivas = set()
                return
            if not dados:
                return
            self._consumir(dados)

    def _consumir(self, dados: bytes) -> None:
        pos = 0
        while pos + _CABECALHO.size <= len(dados):
            wd, mascara, _cookie, tamanho = _CABECALHO.unpack_from(dados, pos)
            bruto = dados[pos + _CABECALHO.size : pos + _CABECALHO.size + tamanho]
            pos += _CABECALHO.size + tamanho
            if mascara & IN_Q_OVERFLOW:
                self._subir_tudo()
                continue
            raiz = self._raiz_do_wd.get(wd)
            if raiz is None:
                continue
            if mascara & (IN_IGNORED | IN_DELETE_SELF | IN_MOVE_SELF):
                self._subir(raiz, *_TIPOS)
                self._vivas.discard(raiz)
                continue
            nome = bruto.split(b"\0", 1)[0].decode("utf-8", "replace")
            if not nome or not self._conta(raiz, nome, mascara):
                continue
            if mascara & IN_CLOSE_WRITE:
                self._subir(raiz, NOMES)
            if mascara & (IN_CREATE | IN_MOVED_TO):
                self._subir(raiz, NOMES, CRIACOES)
            if mascara & (IN_DELETE | IN_MOVED_FROM):
                self._subir(raiz, NOMES)
            if mascara & IN_ATTRIB:
                self._subir(raiz, PERMISSOES)

    def _conta(self, raiz: str, nome: str, mascara: int) -> bool:
        """O evento conta para algum olhar da raiz; todo filtro o vê, que filtro guarda estado.
        Na pasta, a trava e o temporário não contam: o conteúdo muda no `rename` do nome final."""
        if raiz not in self._pastas:
            return nome.startswith(self._prefixos[raiz])
        if nome.endswith(_NOMES_QUE_NAO_MUDAM_A_PASTA):
            return False
        aceitos = [nome.startswith(prefixo) and (filtro is None or filtro(nome, mascara))
                   for prefixo, filtro in self._olhares.get(raiz, ())]
        return any(aceitos)

    def _subir(self, raiz: str, *tipos: str) -> None:
        for tipo in tipos:
            self._geracoes[raiz][tipo] += 1
        ouvintes = self._ouvintes_da_pasta.get(raiz, ()) if raiz in self._pastas else self._ouvintes
        for ouvinte in ouvintes:
            try:
                ouvinte()
            except Exception as exc:
                logger.debug("dono_do_evento_ouvinte_falhou", err=str(exc))

    def _subir_tudo(self) -> None:
        for raiz in self._geracoes:
            self._subir(raiz, *_TIPOS)


_DONO: DonoDoEvento | None = None
_DONO_TRAVA = threading.Lock()
_LIMPEZAS: list[Callable[[], None]] = []


def ao_desarmar(limpeza: Callable[[], None]) -> None:
    """Registra quem zerar quando o dono desarma (uma vez por função)."""
    with _DONO_TRAVA:
        if limpeza not in _LIMPEZAS:
            _LIMPEZAS.append(limpeza)


def _limpar_os_caches() -> None:
    with _DONO_TRAVA:
        limpezas = list(_LIMPEZAS)
    for limpeza in limpezas:
        with contextlib.suppress(Exception):
            limpeza()


def armar(
    *,
    entradas: str | None = None,
    nos: str | None = None,
    libc: Any = None,
    ler: Callable[[int, int], bytes] | None = None,
) -> bool:
    """Arma o dono do PROCESSO. Devolve se ele ficou armado."""
    global _DONO
    with _DONO_TRAVA:
        dono = _DONO
        if dono is None or not dono.armado:
            dono = DonoDoEvento(
                entradas=entradas or RAIZ_DAS_ENTRADAS,
                nos=nos or RAIZ_DOS_NOS,
                libc=libc,
                ler=ler,
            )
            _DONO = dono
    return dono.armar()


def desarmar() -> None:
    """Desfaz um :func:`armar` do dono do processo."""
    dono = _DONO
    if dono is not None:
        dono.desarmar()


def dono_armado() -> DonoDoEvento | None:
    """O dono do processo, se armado; None, e quem pergunta faz como antes."""
    dono = _DONO
    if dono is None or not dono.armado:
        return None
    return dono


def armado() -> bool:
    return dono_armado() is not None


__all__ = [
    "CRIACOES",
    "IN_ATTRIB",
    "IN_CLOSE_WRITE",
    "IN_CREATE",
    "IN_DELETE",
    "IN_IGNORED",
    "IN_ISDIR",
    "IN_Q_OVERFLOW",
    "MASCARA_DA_PASTA",
    "MASCARA_DO_OLHAR",
    "NOMES",
    "PERMISSOES",
    "PREFIXO_DOS_NOS",
    "RAIZ_DAS_ENTRADAS",
    "RAIZ_DOS_NOS",
    "DonoDoEvento",
    "FiltroDoNome",
    "ao_desarmar",
    "armado",
    "armar",
    "desarmar",
    "dono_armado",
]
