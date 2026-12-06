"""A leitura em fundo da Conexões e o leitor do BlueZ, com UM dono.

O que o ``state_full`` (o BlueZ, o diário, o ``kernel.log``, o ``maquina.json``) lê é caro e
lento; a tela não espera por ele. Cada leitura roda num fio, a volta da tela devolve a última
que chegou, e um gesto que grava manda ``esquecer`` a chave para a próxima volta ler de novo.

O cache é genérico e serve a seis leitores da 08 (o censo, a máquina, o wifi, o sino, os zumbis
e o BlueZ) e ao nome do jogador, que lê o ``Alias`` do BlueZ por aqui. Este módulo não importa
a 08 nem o ``nome_do_jogador``: os dois o importam, e o ciclo (o import tardio) não existe.
"""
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
_TRAVA_DO_FUNDO = threading.Lock()
_GERACAO: dict[str, int] = {}
LER_NA_HORA = False
VENCIDA = float("-inf")


def em_fundo(chave: str, ler: Callable[[], Any], validade_s: float) -> Any:
    """A última leitura de `chave`; pede outra num fio quando venceu."""
    agora = time.monotonic()
    with _TRAVA_DO_FUNDO:
        visto = _FUNDO.get(chave)
        if (visto is not None and agora - visto[0] < validade_s) or chave in _FUNDO_EM_VOO:
            return None if visto is None else visto[1]
        _FUNDO_EM_VOO.add(chave)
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

    if LER_NA_HORA:
        trabalhar()
        return _FUNDO[chave][1]
    fios.soltar(f"radio-{chave}", trabalhar)
    return None if visto is None else visto[1]


def esquecer(*chaves: str) -> None:
    """Depois de um gesto que grava, a próxima volta lê de novo."""
    with _TRAVA_DO_FUNDO:
        for chave in chaves:
            _GERACAO[chave] = _GERACAO.get(chave, 0) + 1
            visto = _FUNDO.get(chave)
            if visto is not None:
                _FUNDO[chave] = (VENCIDA, visto[1])


def lido(chave: str) -> Any:
    """O que a última leitura de `chave` trouxe, sem pedir outra; `None` se nunca chegou."""
    with _TRAVA_DO_FUNDO:
        visto = _FUNDO.get(chave)
    return None if visto is None else visto[1]


_ETAPAS = threading.local()


@contextlib.contextmanager
def cronometro() -> Iterator[dict[str, float]]:
    """A conta das etapas (ms por nome) da montagem que corre neste fio."""
    conta: dict[str, float] = {}
    _ETAPAS.conta = conta
    try:
        yield conta
    finally:
        _ETAPAS.conta = None


@contextlib.contextmanager
def etapa(nome: str) -> Iterator[None]:
    """Soma o tempo do bloco a `nome` na conta do cronômetro deste fio; sem cronômetro, nada."""
    conta = getattr(_ETAPAS, "conta", None)
    t0 = time.perf_counter()
    try:
        yield
    finally:
        if conta is not None:
            conta[nome] = conta.get(nome, 0.0) + (time.perf_counter() - t0) * 1000


class Montagem:
    """A carga da aba se monta num fio próprio, e o tique pega a última pronta.

    Uma montagem por aba: a aba nova nunca espera a da que saiu, que corre até o fim sem
    pintar. O selo anda a cada gesto (`esquecer`): a carga de antes dele não pinta por cima
    do gesto, e só a da última aba pedida fica pronta. `avisar` roda no fio da montagem.
    """

    def __init__(self, avisar: Callable[[], Any] | None = None) -> None:
        self._trava = threading.Lock()
        self._no_ar: set[str] = set()
        self._pedida = ""
        self._selo = 0
        self._pronta: tuple[str, int, Any] | None = None
        self._avisar = avisar
        self.ultima_ms = 0.0

    def esquecer(self) -> None:
        """Um gesto mudou o que se vê: a carga pronta ou no ar não pinta mais."""
        with self._trava:
            self._selo += 1
            self._pronta = None

    def no_ar(self, pagina: str | None = None) -> bool:
        """Uma montagem corre agora (a da aba dada, quando dita)?"""
        with self._trava:
            return bool(self._no_ar) if pagina is None else pagina in self._no_ar

    def pegar(self, pagina: str) -> Any:
        """A carga pronta da aba pedida, uma vez só; `None` se não há."""
        with self._trava:
            pronta, self._pronta = self._pronta, None
            selo = self._selo
        if pronta is None or pronta[0] != pagina or pronta[1] != selo:
            return None
        return pronta[2]

    def pedir(self, pagina: str, montar: Callable[[], Any]) -> bool:
        """Solta `montar` num fio se a montagem da aba não corre; `True` se soltou."""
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
                    fresca = (valor is not None and selo == self._selo
                              and pagina == self._pedida)
                    if fresca:
                        self._pronta = (pagina, selo, valor)
            if fresca and self._avisar is not None:
                self._avisar()

        fios.soltar("hefesto-pacote", trabalhar)
        return True


def ler_o_bluez() -> tuple[tuple[Any, ...], tuple[Any, ...]] | None:
    """`(adaptadores, aparelhos)` do dono do BlueZ. Sob a suíte, nada: a régua injeta."""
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
    """O BlueZ da tela pelo sinal: com o dono vivo, relê quando a foto dele muda (a rede de 60 s
    cobre o sinal perdido); sem ele, a cada 3 s, como antes."""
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
    """Pergunta à CLASSE (o dono é `gesto_de_pareamento.e_controle`); sem a classe, ao ícone."""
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
    """Um ``Gio.FileMonitor`` por pasta; o arquivo que importa e muda chama `ao_mudar` uma vez,
    300 ms depois (a espera da bandeja), no laço do GTK. É o evento das caixas por cima da aba."""

    def __init__(self, ao_mudar: Callable[[], None]) -> None:
        self._ao_mudar = ao_mudar
        self._vigias: dict[str, Any] = {}
        self._agendado = False

    def vigiar(self, pasta: str, importa: Callable[[str], bool]) -> bool:
        """Liga a pasta (criada: a que falta não dá evento); False = segue sem esse evento."""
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
