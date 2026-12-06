"""O ouvido da placa no cabo só existe com quem o leia, e a captura é passiva.

Sprint O-OUVIDO-E-O-LACO-DA-HAPTICA-SO-COM-O-JOGO-NO-ENDPOINT-01 (aviso de 06/12 04:40): o fluxo
do jogo não sobe nem desce o ouvido. Leitor: assinante de ``jogo.haptica`` ou a tela que perguntou
o ``haptica_no_ar`` há menos de ``OLHAR_S``. MORDIDAS: tirar o ``_so_com_quem_le``; devolver a
condição do fluxo; esquecer o barramento; tirar o aviso de assinantes do ``EventBus``; acordar a
volta a cada pergunta; tirar a ``CAPTURA_PASSIVA`` do ouvido da placa.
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


def test_sem_leitor_o_ouvido_nao_sobe_com_ou_sem_fluxo(cena: _Cena) -> None:
    assert cena.volta() == []
    cena.tocando = {f"ep-{P1}", f"ep-{P2}"}
    assert cena.volta() == []
    assert _Ouvido.subidos == []


def test_com_leitor_o_ouvido_sobe_sem_fluxo_e_nao_desce_quando_o_fluxo_vai_e_vem(
    cena: _Cena,
) -> None:
    cena.bus.subscribe(EventTopic.JOGO_HAPTICA)
    assert cena.volta() == [P1, P2], "o endpoint calado não segura o ouvido"
    vivos = dict(cena.sub._ouvidos_das_placas)
    for tocando in ({f"ep-{P1}"}, set(), {f"ep-{P1}", f"ep-{P2}"}, set()):
        cena.tocando = tocando
        assert cena.volta() == [P1, P2]
    assert dict(cena.sub._ouvidos_das_placas) == vivos
    assert _Ouvido.subidos == [P1, P2], "o fluxo que vai e vem não sobe gravador novo"


def test_o_assinante_do_barramento_sobe_e_desce_o_ouvido(cena: _Cena) -> None:
    assert cena.volta() == [], "ninguém lendo, não sobe"
    fila = cena.bus.subscribe(EventTopic.JOGO_HAPTICA)
    assert cena.acordadas == ["assinante"], "o primeiro assinante acorda a volta"
    assert cena.volta() == [P1, P2]
    cena.bus.unsubscribe(EventTopic.JOGO_HAPTICA, fila)
    assert cena.acordadas == ["assinante", "assinante"]
    assert cena.volta() == []


def test_a_tela_que_pergunta_sobe_o_ouvido_e_o_silencio_da_tela_o_desce(cena: _Cena) -> None:
    for _ in range(10):
        assert cena.sub.haptica_no_ar(P1) is False
    assert cena.acordadas == ["olhar"], "dez perguntas, uma volta"
    assert cena.volta() == [P1, P2]
    assert cena.sub._proximo_prazo(SimpleNamespace()) == cena.relogio.t + mod.OLHAR_S
    cena.relogio.t += mod.OLHAR_S
    assert cena.volta() == []
    cena.sub.haptica_no_ar(P2)
    assert cena.acordadas == ["olhar", "olhar"]


def test_a_captura_do_ouvido_da_placa_e_passiva(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations.envelope_da_haptica import ouvido_da_placa

    pedidos: list[tuple[str, ...]] = []

    def _fonte(*_a: object, propriedades: tuple[str, ...] = (), **_k: object) -> tuple:
        pedidos.append(tuple(propriedades))
        return None, None, "de mentira"

    monkeypatch.setattr(afb, "fonte_do_monitor_do_no", _fonte)
    do_produto = ouvido_da_placa(afb.OuvidoDaPlaca, PLACAS[P1], P1, None)
    assert do_produto.subir() is False
    assert afb.OuvidoDaPlaca(placa=PLACAS[P2], uniq=P2).subir() is False
    assert afb.OuvidoDoNo(no="hefesto_som_x", uniq=P2).subir() is False
    assert ["node.passive=true" in p for p in pedidos] == [True, True, False]
    assert all(set(afb.RECUO_PROIBIDO_DO_OUVIDO) <= set(p) for p in pedidos)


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
