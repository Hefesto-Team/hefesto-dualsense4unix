"""O ouvido da placa de um controle no cabo só existe com o jogo no endpoint e alguém que o leia.

Sprint O-OUVIDO-E-O-LACO-DA-HAPTICA-SO-COM-O-JOGO-NO-ENDPOINT-01. Leitores: um assinante de
``jogo.haptica`` (uma extensão) ou a tela que pergunta o ``haptica_no_ar`` há menos de
``OLHAR_S``. O primeiro assinante, o último que sai e a primeira pergunta depois do silêncio
acordam a volta.

MORDIDAS: tirar o ``_so_com_o_jogo_no_endpoint`` do ``_casar_o_cabo``; esquecer o barramento no
leitor; tirar o aviso de assinantes do ``EventBus``; acordar a volta a cada pergunta.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import ClassVar

import pytest

from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.daemon.subsystems import alto_falante as mod
from hefesto_dualsense4unix.integrations import alto_falante_bt as afb

P1, P2 = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02"
PLACAS = {P1: "alsa_output.usb-Sony-placa-1", P2: "alsa_output.usb-Sony-placa-2"}


class _Relogio:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


class _Ouvido:
    subidos: ClassVar[list[str]] = []

    def __init__(self, *, placa: str, uniq: str) -> None:
        self.placa, self.uniq, self.vivo, self.motivo = placa, uniq, False, ""

    def subir(self) -> bool:
        _Ouvido.subidos.append(self.uniq)
        self.vivo = True
        return True

    def descer(self) -> None:
        self.vivo = False


class _Cena:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.relogio = _Relogio()
        self.tocando: set[str] = set()
        self.bus = EventBus()
        _Ouvido.subidos = []
        monkeypatch.setattr(mod, "time", SimpleNamespace(monotonic=self.relogio))
        monkeypatch.setattr(afb, "OuvidoDaPlaca", _Ouvido)
        monkeypatch.setattr(afb, "sink_do_controle", lambda u, _m, **_k: PLACAS[u])
        monkeypatch.setattr(
            afb, "sinks_que_tocam", lambda nomes, *_a, **_k: self.tocando & set(nomes)
        )
        self.sub = mod.AltoFalanteSubsystem(daemon=SimpleNamespace(bus=self.bus))
        monkeypatch.setattr(self.sub, "_endpoint_de", lambda u: SimpleNamespace(nome=f"ep-{u}"))
        self.acordadas: list[str] = []
        acordar = self.sub._acordar_a_volta

        def _contando(por_quem: str = "") -> None:
            self.acordadas.append(por_quem)
            acordar(por_quem)

        monkeypatch.setattr(self.sub, "_acordar_a_volta", _contando)
        self.sub._ouvir_os_assinantes_da_haptica()

    def volta(self) -> list[str]:
        controles = [
            SimpleNamespace(uniq=u, transporte="usb", caminho="/dev/hidraw-x") for u in PLACAS
        ]
        self.sub._casar_o_cabo(controles, list(PLACAS.values()))
        return sorted(u for u, o in self.sub._ouvidos_das_placas.items() if o.vivo)


@pytest.fixture
def cena(monkeypatch: pytest.MonkeyPatch) -> _Cena:
    return _Cena(monkeypatch)


def test_sem_fluxo_no_endpoint_o_ouvido_nao_sobe_com_ou_sem_leitor(cena: _Cena) -> None:
    assert cena.volta() == []
    cena.bus.subscribe(EventTopic.JOGO_HAPTICA)
    cena.sub.haptica_no_ar(P1)
    assert cena.volta() == []
    assert _Ouvido.subidos == []


def test_o_assinante_do_barramento_sobe_e_desce_o_ouvido(cena: _Cena) -> None:
    cena.tocando = {f"ep-{P1}"}
    assert cena.volta() == [], "com fluxo e ninguém lendo, não sobe"
    fila = cena.bus.subscribe(EventTopic.JOGO_HAPTICA)
    assert cena.acordadas == ["assinante"], "o primeiro assinante acorda a volta"
    assert cena.volta() == [P1], "só o controle com fluxo no endpoint"
    cena.bus.unsubscribe(EventTopic.JOGO_HAPTICA, fila)
    assert cena.acordadas == ["assinante", "assinante"]
    assert cena.volta() == []


def test_a_tela_que_pergunta_sobe_o_ouvido_e_o_silencio_da_tela_o_desce(cena: _Cena) -> None:
    cena.tocando = {f"ep-{P1}", f"ep-{P2}"}
    for _ in range(10):
        assert cena.sub.haptica_no_ar(P1) is False
    assert cena.acordadas == ["olhar"], "dez perguntas, uma volta"
    assert cena.volta() == [P1, P2]
    assert cena.sub._proximo_prazo(SimpleNamespace()) == cena.relogio.t + mod.OLHAR_S
    cena.relogio.t += mod.OLHAR_S
    assert cena.volta() == []
    cena.sub.haptica_no_ar(P2)
    assert cena.acordadas == ["olhar", "olhar"]


def test_o_aviso_dos_assinantes_toca_no_primeiro_e_no_ultimo() -> None:
    bus = EventBus()
    avisos: list[int] = []
    desfazer = bus.ao_mudar_os_assinantes(EventTopic.JOGO_HAPTICA, lambda: avisos.append(1))
    a = bus.subscribe(EventTopic.JOGO_HAPTICA)
    b = bus.subscribe(EventTopic.JOGO_HAPTICA)
    bus.subscribe(EventTopic.JOGO_GATILHO)
    assert len(avisos) == 1
    bus.unsubscribe(EventTopic.JOGO_HAPTICA, a)
    assert len(avisos) == 1
    bus.unsubscribe(EventTopic.JOGO_HAPTICA, b)
    assert len(avisos) == 2
    desfazer()
    bus.subscribe(EventTopic.JOGO_HAPTICA)
    assert len(avisos) == 2
