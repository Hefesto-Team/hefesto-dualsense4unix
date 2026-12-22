from __future__ import annotations

import contextlib
import os
import sys
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

from hefesto_dualsense4unix.core.numeros_da_sony import VID_SONY_TEXTO

from . import fios, perfil

_FUNDO: dict[str, tuple[float, Any]] = {}
_FUNDO_EM_VOO: set[str] = set()
_VOO_DESDE: dict[str, float] = {}
_TRAVA_DO_FUNDO = threading.Lock()
_GERACAO: dict[str, int] = {}
LER_NA_HORA = False
VENCIDA = float("-inf")


def em_fundo(chave: str, ler: Callable[[], Any], validade_s: float) -> Any:
    agora = time.monotonic()
    with _TRAVA_DO_FUNDO:
        visto = _FUNDO.get(chave)
        if (visto is not None and agora - visto[0] < validade_s) or chave in _FUNDO_EM_VOO:
            return None if visto is None else visto[1]
        _FUNDO_EM_VOO.add(chave)
        _VOO_DESDE[chave] = agora
        geracao = _GERACAO.get(chave, 0)

    def trabalhar() -> None:
        try:
            valor = ler()
        except Exception:
            valor = None
        with _TRAVA_DO_FUNDO:
            fresca = _GERACAO.get(chave, 0) == geracao
            _FUNDO[chave] = (time.monotonic() if fresca else VENCIDA, valor)
            _FUNDO_EM_VOO.discard(chave)
            _VOO_DESDE.pop(chave, None)

    if LER_NA_HORA:
        trabalhar()
        return _FUNDO[chave][1]
    fios.soltar(f"radio-{chave}", trabalhar)
    return None if visto is None else visto[1]


def esquecer(*chaves: str) -> None:
    with _TRAVA_DO_FUNDO:
        for chave in chaves:
            _GERACAO[chave] = _GERACAO.get(chave, 0) + 1
            visto = _FUNDO.get(chave)
            if visto is not None:
                _FUNDO[chave] = (VENCIDA, visto[1])


def pendurada(chave: str, teto_s: float) -> float | None:
    with _TRAVA_DO_FUNDO:
        desde = _VOO_DESDE.get(chave) if chave in _FUNDO_EM_VOO else None
    if desde is None:
        return None
    em_voo = time.monotonic() - desde
    return em_voo if em_voo > teto_s else None


def lido(chave: str) -> Any:
    with _TRAVA_DO_FUNDO:
        visto = _FUNDO.get(chave)
    return None if visto is None else visto[1]


_ETAPAS = threading.local()


@contextlib.contextmanager
def cronometro() -> Iterator[dict[str, float]]:
    conta: dict[str, float] = {}
    _ETAPAS.conta = conta
    try:
        yield conta
    finally:
        _ETAPAS.conta = None


@contextlib.contextmanager
def etapa(nome: str) -> Iterator[None]:
    conta = getattr(_ETAPAS, "conta", None)
    t0 = time.perf_counter()
    try:
        yield
    finally:
        if conta is not None:
            conta[nome] = conta.get(nome, 0.0) + (time.perf_counter() - t0) * 1000


class Montagem:
    def __init__(self, avisar: Callable[[], Any] | None = None) -> None:
        self._trava = threading.Lock()
        self._no_ar: set[str] = set()
        self._pedida = ""
        self._selo = 0
        self._pronta: tuple[str, int, Any] | None = None
        self._avisar = avisar
        self.ultima_ms = 0.0

    def esquecer(self) -> None:
        with self._trava:
            self._selo += 1
            self._pronta = None

    def no_ar(self, pagina: str | None = None) -> bool:
        with self._trava:
            return bool(self._no_ar) if pagina is None else pagina in self._no_ar

    def pegar(self, pagina: str) -> Any:
        with self._trava:
            pronta, self._pronta = self._pronta, None
            selo = self._selo
        if pronta is None or pronta[0] != pagina or pronta[1] != selo:
            return None
        return pronta[2]

    def pedir(self, pagina: str, montar: Callable[[], Any]) -> bool:
        with self._trava:
            self._pedida = pagina
            if pagina in self._no_ar:
                return False
            self._no_ar.add(pagina)
            selo = self._selo

        def trabalhar() -> None:
            t0 = time.perf_counter()
            valor: Any = None
            try:
                valor = montar()
            finally:
                ms = (time.perf_counter() - t0) * 1000
                with self._trava:
                    self._no_ar.discard(pagina)
                    self.ultima_ms = ms
                    esperada = valor is not None and pagina == self._pedida
                    if esperada and selo == self._selo:
                        self._pronta = (pagina, selo, valor)
            if esperada and self._avisar is not None:
                self._avisar()

        fios.soltar("hefesto-pacote", trabalhar)
        return True


def ler_o_bluez() -> tuple[tuple[Any, ...], tuple[Any, ...]] | None:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import bluez_dbus

    if bluez_dbus.a_suite_esta_rodando():
        return None
    dono = bluez_dbus.dono()
    adaptadores = dono.adaptadores()
    aparelhos = dono.aparelhos()
    if adaptadores is None:
        return None
    return tuple(adaptadores), tuple(aparelhos or ())


REDE_DO_BLUEZ_S = 60.0
_MUDANCAS_VISTAS: list[int | None] = [None]


def o_bluez() -> Any:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import bluez_dbus

    mudancas = bluez_dbus.mudancas_do_dono()
    if mudancas is None:
        return em_fundo("bluez", ler_o_bluez, 3.0)
    if mudancas != _MUDANCAS_VISTAS[0]:
        _MUDANCAS_VISTAS[0] = mudancas
        esquecer("bluez")
    return em_fundo("bluez", ler_o_bluez, REDE_DO_BLUEZ_S)


def e_controle_do_bluez(a: Any) -> bool:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations.gesto_de_pareamento import e_controle

    classe = getattr(a, "classe", None)
    if classe is not None:
        return e_controle(classe)
    icone = str(getattr(a, "icone", "") or "")
    if icone:
        return icone == "input-gaming"
    return f"V{VID_SONY_TEXTO.upper()}" in str(getattr(a, "modalias", "") or "").upper()


ESPERA_DA_MUDANCA_MS = 300


class VigiaDasPastas:
    def __init__(self, ao_mudar: Callable[[], None]) -> None:
        self._ao_mudar = ao_mudar
        self._vigias: dict[str, Any] = {}
        self._agendado = False

    def vigiar(self, pasta: str, importa: Callable[[str], bool]) -> bool:
        if pasta in self._vigias:
            return True
        try:
            os.makedirs(pasta, exist_ok=True)
            from gi.repository import Gio

            vigia = Gio.File.new_for_path(pasta).monitor_directory(
                Gio.FileMonitorFlags.WATCH_MOVES, None)
        except (ImportError, RuntimeError, OSError) as erro:
            print(f"[caixas] a pasta {pasta} ficou sem vigia: {erro}", file=sys.stderr)
            return False
        vigia.connect("changed", self._mudou, importa)
        self._vigias[pasta] = vigia
        return True

    def _mudou(self, _vigia: Any, arquivo: Any, outro: Any, evento: Any,
               importa: Callable[[str], bool]) -> None:
        from gi.repository import Gio, GLib

        if evento == Gio.FileMonitorEvent.CHANGED or self._agendado:
            return
        nomes = [a.get_basename() for a in (arquivo, outro) if a is not None]
        if any(nome and importa(nome) for nome in nomes):
            self._agendado = True
            GLib.timeout_add(ESPERA_DA_MUDANCA_MS, self._disparar)

    def _disparar(self) -> bool:
        self._agendado = False
        self._ao_mudar()
        return False
