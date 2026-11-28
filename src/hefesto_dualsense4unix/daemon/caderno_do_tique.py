"""O caderno do tique: as portas do laço leem memória, e o disco fica com um fio próprio."""
from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from typing import Any

from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

TETO_DA_ESPERA_S = 1.0

_TRAVA_DA_VISTA = threading.Lock()


@dataclass
class _Aviso:
    """Quem dorme sem prazo e o que o caderno olha por ele: a `assinatura` de agora acorda."""

    acordar: Callable[[], Any]
    assinatura: Callable[[], Hashable] | None
    vista: Hashable = None


def _assinar(assinatura: Callable[[], Hashable] | None) -> Hashable:
    if assinatura is None:
        return None
    try:
        return assinatura()
    except Exception:
        logger.debug("caderno_do_tique_assinatura_falhou", exc_info=True)
        return None


@dataclass
class _Porta:
    pergunta: Hashable
    ler: Callable[[], Any]
    periodo_s: float
    resposta: Any
    lida_em: float = float("-inf")
    em_aberto: bool = True
    chegou: bool = False


class CadernoDoTique:
    """O fio que relê cada porta no período próprio; a pergunta nova acorda o fio na hora.

    Até a leitura voltar, a porta responde o que tinha. A leitura que falha mantém a resposta de
    antes, e um disco preso atrasa só o caderno: o laço segue na memória.

    Quem dorme sem prazo se registra em `avisos` (`avisar_quem_espera`): a resposta nova ou
    mudada de uma porta acorda o dono da porta, e a assinatura que ele deixou, olhada a cada
    volta do fio, acorda quando muda. O laço em repouso não tem relógio; o fio do caderno olha.
    """

    def __init__(
        self, laco: asyncio.AbstractEventLoop, avisos: dict[str, _Aviso] | None = None,
    ) -> None:
        self._laco = laco
        self._avisos: dict[str, _Aviso] = {} if avisos is None else avisos
        self._portas: dict[str, _Porta] = {}
        self._acordar = threading.Event()
        self._fio = threading.Thread(
            target=self._ler_sempre, name="hefesto-caderno-do-tique", daemon=True
        )
        self._fio.start()

    def atende_aqui(self) -> bool:
        """Quem pergunta está no laço deste caderno, e o fio segue lendo?"""
        try:
            return asyncio.get_running_loop() is self._laco and self._fio.is_alive()
        except RuntimeError:
            return False

    def resposta(
        self, porta: str, pergunta: Hashable, ler: Callable[[], Any], periodo_s: float, vazio: Any,
    ) -> Any:
        """A última resposta da `porta`, ou `vazio` antes da primeira."""
        atual = self._portas.get(porta)
        if atual is None:
            self._portas[porta] = _Porta(pergunta, ler, periodo_s, vazio)
            self._acordar.set()
            return vazio
        atual.ler = ler
        if atual.pergunta != pergunta:
            atual.pergunta, atual.lida_em, atual.em_aberto = pergunta, float("-inf"), True
            self._acordar.set()
        return atual.resposta

    def respondeu(self, porta: str) -> bool:
        """A pergunta nova da `porta` acabou de ter resposta? Diz uma vez só."""
        atual = self._portas.get(porta)
        if atual is None or not atual.chegou:
            return False
        atual.chegou = False
        return True

    def _ler_sempre(self) -> None:
        while not self._laco.is_closed():
            self._acordar.clear()
            self._vigiar()
            for nome, porta in list(self._portas.items()):
                if time.monotonic() - porta.lida_em >= porta.periodo_s:
                    self._ler(nome, porta)
            self._acordar.wait(self._a_espera())

    def _vigiar(self) -> None:
        for aviso in list(self._avisos.values()):
            _acordar_se_mudou(aviso)

    def _avisar(self, aviso: _Aviso | None) -> None:
        _chamar(aviso)

    def _a_espera(self) -> float:
        agora = time.monotonic()
        faltam = [p.lida_em + p.periodo_s - agora for p in list(self._portas.values())]
        return max(0.0, min([TETO_DA_ESPERA_S, *faltam]))

    def _ler(self, nome: str, porta: _Porta) -> None:
        pergunta, ler = porta.pergunta, porta.ler
        try:
            resposta = ler()
        except Exception:
            logger.debug("caderno_do_tique_leitura_falhou", exc_info=True)
            porta.lida_em = time.monotonic()
            return
        if porta.pergunta == pergunta:
            nova = porta.em_aberto or _mudou(porta.resposta, resposta)
            porta.resposta = resposta
            porta.lida_em = time.monotonic()
            porta.chegou, porta.em_aberto = porta.chegou or nova, False
            if nova:
                self._avisar(self._avisos.get(nome))


def _chamar(aviso: _Aviso | None) -> None:
    if aviso is None:
        return
    try:
        aviso.acordar()
    except Exception:
        logger.debug("caderno_do_tique_aviso_falhou", exc_info=True)


def _acordar_se_mudou(aviso: _Aviso) -> bool:
    """Olha a assinatura de `aviso` agora; mudada, guarda a vista e acorda o dono uma vez só (o
    fio e quem avisa na hora dividem a vista, e a mudança acorda por quem chegar primeiro)."""
    if aviso.assinatura is None:
        return False
    agora = _assinar(aviso.assinatura)
    with _TRAVA_DA_VISTA:
        if not _mudou(aviso.vista, agora):
            return False
        aviso.vista = agora
    _chamar(aviso)
    return True


def _mudou(antes: Any, agora: Any) -> bool:
    try:
        return bool(antes != agora)
    except Exception:
        return True


def no_caderno(
    daemon: Any,
    porta: str,
    pergunta: Hashable,
    ler: Callable[[], Any],
    *,
    periodo_s: float,
    vazio: Any = None,
) -> Any:
    """A resposta da `porta` para o tique. Sem laço rodando não há entrada a segurar: lê na hora."""
    try:
        laco = asyncio.get_running_loop()
    except RuntimeError:
        return ler()
    caderno = getattr(daemon, "_caderno_do_tique", None)
    if not (isinstance(caderno, CadernoDoTique) and caderno.atende_aqui()):
        caderno = CadernoDoTique(laco, _avisos_do(daemon))
        daemon._caderno_do_tique = caderno
    return caderno.resposta(porta, pergunta, ler, periodo_s, vazio)


def _avisos_do(daemon: Any) -> dict[str, _Aviso]:
    avisos = getattr(daemon, "_avisos_do_tique", None)
    if not isinstance(avisos, dict):
        avisos = {}
        daemon._avisos_do_tique = avisos
    return avisos


def avisar_quem_espera(
    daemon: Any,
    porta: str,
    acordar: Callable[[], Any],
    assinatura: Callable[[], Hashable] | None = None,
) -> Callable[[], None]:
    """Registra o dono da `porta`: o caderno chama `acordar` (de qualquer thread) quando a resposta
    de produto chega ou muda e quando `assinatura()` muda. Devolve o que tira o registro."""
    avisos = _avisos_do(daemon)
    aviso = _Aviso(acordar, assinatura, _assinar(assinatura))
    avisos[porta] = aviso
    _ligar_o_perfil_ao_caderno(daemon)

    def tirar() -> None:
        if avisos.get(porta) is aviso:
            del avisos[porta]

    return tirar


def acordar_quem_espera(daemon: Any) -> int:
    """O dono que sabe na hora (a sessão da extensão que abre ou fecha, o perfil que troca) avisa
    no mesmo gesto: quem repousa e deixou a assinatura mudada acorda já, sem esperar a volta do
    fio do caderno, que segue como rede para o que não tem dono que avise. A releitura que não
    mudou a assinatura não acorda ninguém. Devolve quantos acordaram; de qualquer thread."""
    avisos = getattr(daemon, "_avisos_do_tique", None)
    if not isinstance(avisos, dict):
        return 0
    return sum(1 for aviso in list(avisos.values()) if _acordar_se_mudou(aviso))


def _ligar_o_perfil_ao_caderno(daemon: Any) -> None:
    """O `set_active_profile` do store do serviço avisa o caderno deste daemon, de todo controle."""
    store = getattr(daemon, "store", None)
    if isinstance(store, StateStore) and store.ao_mudar_o_perfil is None:
        store.ao_mudar_o_perfil = lambda: acordar_quem_espera(daemon)


def a_resposta_chegou(daemon: Any, porta: str) -> bool:
    """A pergunta nova da `porta` foi respondida, ou a resposta mudou? A porta relê agora, sem
    esperar o período."""
    caderno = getattr(daemon, "_caderno_do_tique", None)
    return isinstance(caderno, CadernoDoTique) and caderno.respondeu(porta)


__all__ = [
    "CadernoDoTique", "a_resposta_chegou", "acordar_quem_espera", "avisar_quem_espera",
    "no_caderno",
]
