"""D-2911-UM-SEGUNDO-CONTROLE-APOIA-O-MESMO-JOGADOR: o apoio soma ao principal e não vira jogador.

Um controle declarado como apoio de outro não ganha número nem controle virtual: o evdev dele
é lido (e tirado do jogo), e a entrada dele soma à do principal antes do pad virtual. Botões em
OU, analógico pelo maior desvio do centro, gatilho pelo maior valor. Desligar o apoio devolve o
jogador. O par mora no `maquina.json`, pela identidade, e vale no cabo e no rádio.
"""
from __future__ import annotations

import itertools
from types import SimpleNamespace

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.evdev_reader import EvdevSnapshot
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.utils.maquina import (
    ControleDeclarado,
    MaquinaConfig,
    apoios_declarados,
)
from tests.unit.test_subsystem_coop import (
    MAC_P1,
    MAC_P2,
    MAC_P3,
    MAC_P4,
    _FakeReader,
    _FakeVpad,
    _make_daemon,
    _set_evdevs,
    patched,  # noqa: F401
)

CAMINHOS = {
    MAC_P1: "/dev/input/event5",
    MAC_P2: "/dev/input/event7",
    MAC_P3: "/dev/input/event9",
    MAC_P4: "/dev/input/event11",
}


def _maquina(**pares: str) -> MaquinaConfig:
    """`_maquina(aabbcc000022="aabbcc000000")`: o 22 apoia o 00."""
    return MaquinaConfig(
        controles={k: ControleDeclarado(apoia=v) for k, v in pares.items()}
    )


def _mesa(monkeypatch: pytest.MonkeyPatch, *macs: str) -> None:
    _set_evdevs(monkeypatch, {m: CAMINHOS[m] for m in macs})


def _manager(maquina: MaquinaConfig | None, primario: str = MAC_P1) -> CoopManager:
    daemon = _make_daemon(primary_uniq=primario, primary_path=CAMINHOS[primario])
    daemon._maquina = maquina
    return CoopManager(daemon)


def _leitura(
    botoes: set[str] | None = None, *, lx: int = 128, ly: int = 128, rx: int = 128,
    ry: int = 128, l2: int = 0, r2: int = 0,
) -> EvdevSnapshot:
    return EvdevSnapshot(
        l2_raw=l2, r2_raw=r2, lx=lx, ly=ly, rx=rx, ry=ry,
        buttons_pressed=frozenset(botoes or ()),
    )


def test_sem_apoio_o_segundo_controle_e_o_jogador_2(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    _mesa(monkeypatch, MAC_P1, MAC_P2)
    mgr = _manager(None)
    mgr.sync()
    assert list(mgr._players) == [MAC_P2]
    assert mgr._apoios == {}
    assert mgr.player_count() == 2


def test_o_apoio_nao_ganha_numero_nem_controle_virtual(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    _mesa(monkeypatch, MAC_P1, MAC_P2)
    mgr = _manager(_maquina(**{MAC_P2: MAC_P1}))
    mgr.sync()
    assert mgr._players == {}
    assert _FakeVpad.created == []
    assert mgr.player_count() == 1
    apoio = mgr._apoios[MAC_P2]
    assert apoio.principal == MAC_P1
    assert apoio.reader.started is True
    assert apoio.reader.grabbed is True
    assert mgr.player_indexes().get(MAC_P2) is None


def test_desligar_o_apoio_devolve_o_jogador_2(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    _mesa(monkeypatch, MAC_P1, MAC_P2)
    daemon = _make_daemon(primary_uniq=MAC_P1, primary_path=CAMINHOS[MAC_P1])
    daemon._maquina = _maquina(**{MAC_P2: MAC_P1})
    mgr = CoopManager(daemon)
    mgr.sync()
    leitor = mgr._apoios[MAC_P2].reader
    daemon._maquina = MaquinaConfig()
    mgr.sync()
    assert mgr._apoios == {}
    assert leitor.stopped is True
    assert list(mgr._players) == [MAC_P2]
    assert mgr._players[MAC_P2].vpad is not None
    assert mgr.player_count() == 2


def test_declarar_o_apoio_derruba_o_jogador_que_ja_existia(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    _mesa(monkeypatch, MAC_P1, MAC_P2)
    daemon = _make_daemon(primary_uniq=MAC_P1, primary_path=CAMINHOS[MAC_P1])
    daemon._maquina = MaquinaConfig()
    mgr = CoopManager(daemon)
    mgr.sync()
    antigo = mgr._players[MAC_P2]
    daemon._maquina = _maquina(**{MAC_P2: MAC_P1})
    mgr.sync()
    assert antigo.vpad.stopped is True
    assert mgr._players == {}
    assert MAC_P2 in mgr._apoios
    assert mgr._apoios[MAC_P2].reader is not antigo.reader


def test_a_entrada_do_apoio_soma_no_pad_do_principal_secundario(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    _mesa(monkeypatch, MAC_P1, MAC_P2, MAC_P3)
    mgr = _manager(_maquina(**{MAC_P3: MAC_P2}))
    mgr.sync()
    assert list(mgr._players) == [MAC_P2]
    mgr._players[MAC_P2].reader.snap = _leitura({"cross"}, lx=140, ly=20, l2=30)
    mgr._apoios[MAC_P3].reader.snap = _leitura({"circle"}, lx=250, ly=60, rx=0, r2=200)
    mgr.forward_all()
    pad = mgr._players[MAC_P2].vpad
    assert pad.analog[-1] == {"lx": 250, "ly": 20, "rx": 0, "ry": 128, "l2": 30, "r2": 200}
    assert pad.buttons[-1] == frozenset({"cross", "circle"})
    assert len(_FakeVpad.created) == 1


def test_mordida_sem_o_apoio_so_o_principal_aparece_no_pad(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    _mesa(monkeypatch, MAC_P1, MAC_P2, MAC_P3)
    mgr = _manager(_maquina(**{MAC_P3: MAC_P2}))
    mgr.sync()
    mgr._players[MAC_P2].reader.snap = _leitura({"cross"}, lx=140)
    mgr._apoios[MAC_P3].reader.snap = _leitura({"circle"}, lx=250)
    mgr._apoios[MAC_P3].principal = "ninguem"
    mgr.forward_all()
    pad = mgr._players[MAC_P2].vpad
    assert pad.analog[-1]["lx"] == 140
    assert pad.buttons[-1] == frozenset({"cross"})


def test_a_entrada_do_apoio_soma_no_pad_do_primario() -> None:
    mgr = _manager(_maquina(**{MAC_P2: MAC_P1}))
    leitor = _FakeReader()
    leitor.snap = _leitura({"triangle"}, rx=10, r2=90)
    mgr._apoios[MAC_P2] = SimpleNamespace(
        identity=MAC_P2, principal=MAC_P1, reader=leitor, evdev_path="x"
    )
    daemon = SimpleNamespace(_coop_manager=mgr)
    estado = ControllerState(
        battery_pct=50, l2_raw=40, r2_raw=10, connected=True, transport="usb",
        raw_lx=100, raw_rx=120,
    )
    botoes, novo = gp.com_os_apoios(daemon, MAC_P1, frozenset({"cross"}), estado)
    assert botoes == frozenset({"cross", "triangle"})
    assert (novo.raw_lx, novo.raw_rx, novo.l2_raw, novo.r2_raw) == (100, 10, 40, 90)
    assert estado.raw_rx == 120


def test_o_apoio_so_soma_no_principal_dele() -> None:
    mgr = _manager(_maquina(**{MAC_P2: MAC_P1}))
    leitor = _FakeReader()
    leitor.snap = _leitura({"triangle"})
    mgr._apoios[MAC_P2] = SimpleNamespace(
        identity=MAC_P2, principal=MAC_P1, reader=leitor, evdev_path="x"
    )
    daemon = SimpleNamespace(_coop_manager=mgr)
    estado = ControllerState(
        battery_pct=50, l2_raw=0, r2_raw=0, connected=True, transport="usb"
    )
    botoes, novo = gp.com_os_apoios(daemon, MAC_P3, frozenset({"cross"}), estado)
    assert botoes == frozenset({"cross"})
    assert novo is estado


def test_apoio_sem_o_principal_na_mesa_continua_jogador(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    _mesa(monkeypatch, MAC_P1, MAC_P2)
    mgr = _manager(_maquina(**{MAC_P2: MAC_P4}))
    mgr.sync()
    assert list(mgr._players) == [MAC_P2]
    assert mgr._apoios == {}


def test_o_controle_que_e_o_primario_nao_vira_apoio(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    _mesa(monkeypatch, MAC_P1, MAC_P2)
    mgr = _manager(_maquina(**{MAC_P1: MAC_P2}))
    mgr.sync()
    assert list(mgr._players) == [MAC_P2]
    assert mgr._apoios == {}


def test_o_apoio_que_vira_primario_solta_o_evdev(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    _mesa(monkeypatch, MAC_P1, MAC_P2)
    mgr = _manager(_maquina(**{MAC_P2: MAC_P1}))
    mgr.sync()
    leitor = mgr._apoios[MAC_P2].reader
    mgr.ceder_ao_primario(MAC_P1, MAC_P2)
    assert MAC_P2 not in mgr._apoios
    assert leitor.grabbed is False
    assert leitor.stopped is True


def test_a_mesa_diz_quem_apoia_cada_jogador(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    _mesa(monkeypatch, MAC_P1, MAC_P2, MAC_P3)
    mgr = _manager(_maquina(**{MAC_P3: MAC_P1}))
    mgr.sync()
    itens = {i["uniq"]: i for i in mgr.mesa()}
    assert itens[MAC_P1]["apoiado_por"] == [MAC_P3]
    assert "apoiado_por" not in itens[MAC_P2]
    assert MAC_P3 not in itens


@pytest.mark.parametrize("ordem", list(itertools.permutations([MAC_P1, MAC_P2, MAC_P3, MAC_P4])))
def test_em_qualquer_ordem_de_ligar_a_mesa_de_quatro_com_dois_apoios(
    ordem: tuple[str, ...], patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    """Dois pares (P3 apoia P1, P4 apoia P2), sejam quais forem o primário e a ordem."""
    _mesa(monkeypatch, *ordem)
    maquina = _maquina(**{MAC_P3: MAC_P1, MAC_P4: MAC_P2})
    mgr = _manager(maquina, primario=ordem[0])
    mgr.sync()
    efetivos = {m: a.principal for m, a in mgr._apoios.items()}
    jogadores = set(mgr._players)
    for apoio, principal in ((MAC_P3, MAC_P1), (MAC_P4, MAC_P2)):
        if apoio == ordem[0]:
            assert apoio not in efetivos
            continue
        assert efetivos[apoio] == principal
        assert apoio not in jogadores
    assert not set(efetivos) & jogadores
    assert set(efetivos) | jogadores | {ordem[0]} == set(ordem)


def test_o_par_se_sustenta_so_sem_ciclo_e_sem_cadeia() -> None:
    assert apoios_declarados(_maquina(**{MAC_P2: MAC_P1})) == {MAC_P2: MAC_P1}
    assert apoios_declarados(_maquina(**{MAC_P2: MAC_P2})) == {}
    assert apoios_declarados(_maquina(**{MAC_P1: MAC_P2, MAC_P2: MAC_P1})) == {MAC_P1: MAC_P2}
    assert apoios_declarados(_maquina(**{MAC_P2: MAC_P1, MAC_P3: MAC_P2})) == {MAC_P2: MAC_P1}
    assert apoios_declarados(None) == {}


def test_o_campo_apoia_so_aceita_o_endereco_de_um_controle() -> None:
    assert ControleDeclarado(apoia="AA:BB:CC:00:00:22").apoia == "aabbcc000022"
    assert ControleDeclarado(apoia="  ").apoia is None
    with pytest.raises(ValueError):
        ControleDeclarado(apoia="não é endereço")


def _eixo(a: int, b: int) -> int:
    snap = gp.somar_os_apoios_no_snapshot(_leitura(lx=a), [_leitura(lx=b)])
    return int(snap.lx)


def test_o_analogico_vence_pelo_maior_desvio_nos_dois_sentidos() -> None:
    assert _eixo(128, 200) == 200
    assert _eixo(200, 128) == 200
    assert _eixo(60, 200) == 200
    assert _eixo(10, 200) == 10
    assert _eixo(128, 128) == 128


def test_o_gatilho_soma_pelo_maior_e_o_botao_em_ou() -> None:
    soma = gp.somar_os_apoios_no_snapshot(
        _leitura({"a"}, l2=10, r2=250), [_leitura({"b"}, l2=90, r2=5)]
    )
    assert (soma.l2_raw, soma.r2_raw) == (90, 250)
    assert soma.buttons_pressed == frozenset({"a", "b"})


def test_leitor_do_apoio_que_nao_abre_tenta_de_novo(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    _mesa(monkeypatch, MAC_P1, MAC_P2)
    _FakeReader.grab_ok = False
    mgr = _manager(_maquina(**{MAC_P2: MAC_P1}))
    mgr.sync()
    assert mgr._apoios == {}
    assert mgr._retry_spawn is True
    _FakeReader.grab_ok = True
    mgr.sync()
    assert MAC_P2 in mgr._apoios
