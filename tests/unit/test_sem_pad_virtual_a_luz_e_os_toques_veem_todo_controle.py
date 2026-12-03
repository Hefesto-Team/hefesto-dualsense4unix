"""Sem pad virtual, a luz e o tato vivo veem todo controle da mesa.

SEM-PAD-VIRTUAL-A-LUZ-E-OS-TOQUES-VEEM-TODO-CONTROLE-01: `controles_do_daemon`,
`entradas_do_daemon` e `quem_esta_na_mesa` partem da mesa conectada (`alvos_conectados`), e não só
do co-op: na Navegação e com o co-op desligado, P2 a P4 seguem na lista, no cabo e no rádio, com as
entradas do leitor passivo. Dublê de backend e de hub, sem uinput nem hidraw.
"""
from __future__ import annotations

from itertools import product
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.daemon.lifecycle import MODO_DUALSENSE, MODO_NAVEGACAO
from hefesto_dualsense4unix.daemon.subsystems import luz_animada as luz
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.daemon.subsystems.entradas_do_controle import entradas_do_daemon
from hefesto_dualsense4unix.profiles.schema import (
    ControllerOverrides,
    LedsConfig,
    MatchAny,
    Profile,
)

P1, P2, P3, P4 = JOGADORES = tuple(f"aa:bb:cc:00:00:0{n}" for n in range(1, 5))
ONDULACAO = "ondulacao;FF0000;4"
L2_DO_PASSIVO = {P1: 201, P2: 77, P3: 78, P4: 79}
TRANSPORTES = list(product(("usb", "bt"), repeat=4))


class _Mesa:
    """O backend de mentira: os controles conectados agora, cada um no seu transporte."""

    repinturas_da_luz = 0

    def __init__(self, transportes: tuple[str, ...], primario: str | None = P1) -> None:
        self.primary_uniq = primario
        self.na_mesa = dict(zip(JOGADORES, transportes, strict=True))

    def alvos_conectados(self) -> dict[str, str | None]:
        return {f"{t}:{u[-1]}": u for u, t in self.na_mesa.items()}

    def describe_controllers(self) -> list[dict[str, Any]]:
        return [{"uniq": u, "transport": t, "connected": True} for u, t in self.na_mesa.items()]


class _Hub:
    """O leitor passivo do `SensorHub`: o L2 de cada controle e o botão que ele segura."""

    def __init__(self) -> None:
        self.perguntas: list[str] = []

    def entradas(self, uniq: str) -> dict[str, Any]:
        self.perguntas.append(uniq)
        return {"buttons": ["cross"], "lx": 10, "ly": 20, "rx": 30, "ry": 40,
                "l2_raw": L2_DO_PASSIVO[uniq], "r2_raw": 5}


def _jogador(l2: int) -> Any:
    foto = SimpleNamespace(buttons_pressed=frozenset({"l1"}), lx=1, ly=2, rx=3, ry=4,
                           l2_raw=l2, r2_raw=9)
    return SimpleNamespace(
        vpad=SimpleNamespace(backend="uhid"), reader=SimpleNamespace(snapshot=lambda: foto),
        motion_reader=None, externo=False)


def _servico(transportes: tuple[str, ...] = ("usb", "bt", "bt", "usb"), *, cena: str = "navegacao",
             jogadores: dict[str, Any] | None = None) -> Any:
    """O serviço de mentira: na `navegacao` ninguém tem pad; em `sem-coop` só o P1 tem; com
    `jogadores`, o co-op está de pé e cada um traz o pad e o leitor."""
    hub = _Hub()
    sentados = jogadores or {}
    return SimpleNamespace(
        controller=_Mesa(transportes), hub=hub, _garantir_sensor_hub=lambda: hub,
        _last_state=SimpleNamespace(buttons_pressed=frozenset({"circle"}), raw_lx=128, raw_ly=128,
                                    raw_rx=128, raw_ry=128, l2_raw=11, r2_raw=12),
        _gamepad_device=None if cena == "navegacao" else SimpleNamespace(backend="uhid"),
        _coop_manager=SimpleNamespace(
            _players=sentados, live_snapshots=lambda: {}, numeros_de_jogador=lambda: {}),
        is_native_mode=lambda: False, display_authority="unknown", _motion_reader=None,
        store=SimpleNamespace(active_profile="regua"))


@pytest.mark.parametrize("cena", ["navegacao", "sem-coop"])
@pytest.mark.parametrize("transportes", TRANSPORTES, ids="-".join)
def test_sem_pad_virtual_as_duas_listas_trazem_os_quatro_uma_vez_cada(
    transportes: tuple[str, ...], cena: str
) -> None:
    """MORDIDA: devolva às duas listas a leitura só por `_players` e sobra o P1."""
    servico = _servico(transportes, cena=cena)
    controles = tv.controles_do_daemon(servico)
    assert [c.uniq for c in controles] == list(JOGADORES)
    um, dois, tres, quatro = controles
    assert (um.l2, um.r2) == (11, 12), "o P1 segue pelo último estado lido"
    assert um.modo == (MODO_NAVEGACAO if cena == "navegacao" else MODO_DUALSENSE)
    for controle in (dois, tres, quatro):
        assert controle.vpad is None and controle.modo == MODO_NAVEGACAO
        assert controle.l2 == L2_DO_PASSIVO[controle.uniq] and controle.r2 == 5

    entradas = entradas_do_daemon(servico)
    assert [e.uniq for e in entradas] == list(JOGADORES)
    assert entradas[0].botoes == frozenset({"circle"}) and entradas[0].l2 == 11
    assert (entradas[1].botoes, entradas[1].lx, entradas[1].l2) == (frozenset({"cross"}), 10, 77)
    assert P1 not in servico.hub.perguntas, "o dono do posto não se lê pelo passivo"


def test_com_o_coop_de_pe_a_lista_e_a_de_hoje_pelo_pad_e_pelo_leitor_do_jogador() -> None:
    jogadores = {P2: _jogador(40), P3: _jogador(41), P4: _jogador(42)}
    servico = _servico(cena="sem-coop", jogadores=jogadores)
    controles = tv.controles_do_daemon(servico)
    assert [c.uniq for c in controles] == list(JOGADORES)
    assert [c.l2 for c in controles[1:]] == [40, 41, 42]
    assert all(c.vpad is jogadores[c.uniq].vpad for c in controles[1:])
    assert [e.l2 for e in entradas_do_daemon(servico)] == [11, 40, 41, 42]
    assert servico.hub.perguntas == [], "com todos sentados ninguém se lê pelo passivo"


def test_o_controle_que_sai_some_no_tique_seguinte_e_volta_noutro_transporte() -> None:
    servico = _servico()
    del servico.controller.na_mesa[P3]
    assert [c.uniq for c in tv.controles_do_daemon(servico)] == [P1, P2, P4]
    assert [e.uniq for e in entradas_do_daemon(servico)] == [P1, P2, P4]
    servico.controller.na_mesa[P3] = "usb"
    assert sorted(c.uniq for c in tv.controles_do_daemon(servico)) == list(JOGADORES)
    assert sorted(e.uniq for e in entradas_do_daemon(servico)) == list(JOGADORES)


def _perfil(de_todos: str | None, por_controle: dict[str, str] | None = None) -> Profile:
    return Profile(
        name="regua", match=MatchAny(), leds=LedsConfig(efeito=de_todos),
        controllers={u.replace(":", ""): ControllerOverrides(leds=LedsConfig(efeito=e))
                     for u, e in (por_controle or {}).items()})


def _passo_da_luz(
    monkeypatch: pytest.MonkeyPatch, servico: Any, perfil: Profile
) -> tuple[luz.Passo, list[str]]:
    pintados: list[str] = []
    monkeypatch.setattr(luz, "perfil_ativo", lambda _d: perfil)
    motor = luz.LuzAnimada(lambda uniq, _cor: pintados.append(uniq), lambda _u: None)
    return luz.Passo(servico, motor), pintados


@pytest.mark.parametrize("cena", ["navegacao", "sem-coop"])
def test_a_luz_animada_de_todos_pinta_os_quatro(
    monkeypatch: pytest.MonkeyPatch, cena: str
) -> None:
    passo, pintados = _passo_da_luz(monkeypatch, _servico(cena=cena), _perfil(ONDULACAO))
    assert passo(10.0) == 4
    assert sorted(set(pintados)) == list(JOGADORES)


def test_o_modo_da_aba_sai_uma_vez_por_controle(monkeypatch: pytest.MonkeyPatch) -> None:
    ditos: list[tuple[Any, dict[str, Any]]] = []
    servico = _servico()
    servico.bus = SimpleNamespace(publish=lambda topico, carga: ditos.append((topico, carga)))
    monkeypatch.setattr(tv, "_VISTA_LIDA", ("regua", {}))
    monkeypatch.setattr(tv, "_MODO_DA_ABA_DITO", {})
    tv.publicar_o_modo_da_aba(servico, frozenset())
    tv.publicar_o_modo_da_aba(servico, frozenset())
    assert [t for t, _c in ditos] == [EventTopic.MODO_ABA] * 4
    assert [c["uniq"] for _t, c in ditos] == list(JOGADORES)


def test_o_p2_que_entra_e_sai_muda_a_assinatura_do_repouso_da_luz_e_do_tato(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Com o P1 sem efeito, o laço repousa; o P2 que entra na Navegação muda a assinatura (o laço
    acorda e o P2 anda) e o que sai a muda de novo. MORDIDA: devolva o `quem_esta_na_mesa` que
    só conta o P1 e os `_players`."""
    servico = _servico()
    for uniq in (P2, P3, P4):
        del servico.controller.na_mesa[uniq]
    passo, pintados = _passo_da_luz(monkeypatch, servico, _perfil(None, {P2: ONDULACAO}))
    tato = tv.Passo(servico, tv.TatoVivo([]))
    assert passo(10.0) == 0 and passo.em_repouso
    so_o_p1 = (passo.assinatura_do_repouso(), tato.assinatura_do_repouso())

    servico.controller.na_mesa[P2] = "bt"
    com_o_p2 = (passo.assinatura_do_repouso(), tato.assinatura_do_repouso())
    assert com_o_p2[0] != so_o_p1[0] and com_o_p2[1] != so_o_p1[1]
    passo.reler_no_proximo_tique()
    assert passo(10.1) == 1 and pintados == [P2] and not passo.em_repouso

    del servico.controller.na_mesa[P2]
    assert (passo.assinatura_do_repouso(), tato.assinatura_do_repouso()) == so_o_p1


def test_a_mesa_da_assinatura_soma_os_conectados_aos_jogadores_do_coop() -> None:
    servico = _servico(jogadores={P4: _jogador(1), "aa:bb:cc:00:00:09": _jogador(2)})
    assert tv.quem_esta_na_mesa(servico) == (P1, (P2, P3, P4, "aa:bb:cc:00:00:09"))
    servico.controller.primary_uniq = None
    assert tv.quem_esta_na_mesa(servico)[1][0] == P1
