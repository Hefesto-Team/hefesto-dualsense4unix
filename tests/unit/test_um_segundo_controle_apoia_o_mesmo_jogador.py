"""D-2911-UM-SEGUNDO-CONTROLE-APOIA-O-MESMO-JOGADOR: o apoio soma ao principal e não vira jogador.

Um controle declarado como apoio de outro não ganha número nem controle virtual: o evdev dele
é lido (e tirado do jogo), e a entrada dele soma à do principal antes do pad virtual. Botões em
OU, analógico pelo maior desvio do centro, gatilho pelo maior valor. Desligar o apoio devolve o
jogador. O par mora no `maquina.json`, pela identidade, e vale no cabo e no rádio.
"""
from __future__ import annotations

import itertools
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.evdev_reader import EvdevSnapshot
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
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

RAIZ = Path(__file__).resolve().parents[2]
CHAVE_P1, CHAVE_P2 = MAC_P1, MAC_P2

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
    """Prova da D-2911-UM-SEGUNDO-CONTROLE-APOIA-O-MESMO-JOGADOR."""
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


def test_os_atalhos_e_o_teste_leem_o_apoio_que_o_coop_segura(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    """O nó do apoio está com `EVIOCGRAB`: o leitor passivo não o vê, então o PS dele, o teste
    do controle e as extensões o leem pelo co-op (`live_snapshots`)."""
    from hefesto_dualsense4unix.daemon.subsystems import poll

    _mesa(monkeypatch, MAC_P1, MAC_P2)
    mgr = _manager(_maquina(**{MAC_P2: MAC_P1}))
    mgr._daemon._coop_manager = mgr
    mgr.sync()
    mgr._apoios[MAC_P2].reader.snap = _leitura({"ps"})
    assert mgr.live_snapshots()[MAC_P2].buttons_pressed == frozenset({"ps"})
    assert poll._botoes_do_coop(mgr._daemon)[MAC_P2] == frozenset({"ps"})


def test_o_gesto_do_ps_que_o_apoio_segura_nao_vaza_ao_principal() -> None:
    """O PS + R3 do apoio é atalho DELE: o R3 se cala pela trava do apoio antes da soma."""
    mgr = _manager(_maquina(**{MAC_P2: MAC_P1}))
    leitor = _FakeReader()
    leitor.snap = _leitura({"ps", "r3", "cross"})
    mgr._apoios[MAC_P2] = SimpleNamespace(
        identity=MAC_P2, principal=MAC_P1, reader=leitor, evdev_path="x"
    )

    def combo(botoes: frozenset[str], de: str | None = None) -> frozenset[str]:
        return frozenset({"ps", "r3"}) & botoes if de == MAC_P2 else frozenset()

    mgr._daemon._hotkey_manager = SimpleNamespace(
        combo_buttons_active=combo, config=SimpleNamespace(passthrough_in_emulation=False)
    )
    (soma,) = mgr.snapshots_dos_apoios(MAC_P1)
    assert soma.buttons_pressed == frozenset({"ps", "cross"})


class _PadDoP1:
    """O pad do P1 de mentira: guarda o que o `dispatch_gamepad` lhe entrega."""

    def __init__(self) -> None:
        self.analog: list[dict[str, int]] = []
        self.buttons: list[frozenset[str]] = []

    def forward_analog(self, **eixos: int) -> None:
        self.analog.append(dict(eixos))

    def forward_buttons(self, botoes: Any) -> None:
        self.buttons.append(frozenset(botoes))


def test_o_pad_do_p1_recebe_a_soma_pelo_caminho_da_entrada() -> None:
    """O `dispatch_gamepad` (o fio da entrada do P1) entrega ao pad a soma do apoio."""
    mgr = _manager(_maquina(**{MAC_P2: MAC_P1}))
    leitor = _FakeReader()
    leitor.snap = _leitura({"triangle"}, rx=10, r2=90)
    mgr._apoios[MAC_P2] = SimpleNamespace(
        identity=MAC_P2, principal=MAC_P1, reader=leitor, evdev_path="x"
    )
    pad = _PadDoP1()
    daemon = SimpleNamespace(
        controller=SimpleNamespace(primary_uniq=MAC_P1),
        store=SimpleNamespace(udp_trigger_thresholds=(0, 0)),
        _gamepad_device=pad, _mouse_device=None, _input_ready_at=0.0, _coop_manager=mgr,
    )
    estado = ControllerState(
        battery_pct=50, l2_raw=40, r2_raw=10, connected=True, transport="bt",
        raw_lx=100, raw_rx=120,
    )
    gp.dispatch_gamepad(daemon, estado, frozenset({"cross"}), manter=False)
    assert pad.analog[-1] == {"lx": 100, "ly": 128, "rx": 10, "ry": 128, "l2": 40, "r2": 90}
    assert pad.buttons[-1] == frozenset({"cross", "triangle"})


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


def _o_posto_segue_a_troca(
    monkeypatch: pytest.MonkeyPatch, daemon: Any, mgr: CoopManager,
) -> list[tuple[str, int]]:
    """A troca de número do registro e o posto do backend, no papel do real: quem toma o
    número do primário vira o primário, e o co-op é avisado antes (`ceder_ao_primario`)."""
    trocas: list[tuple[str, int]] = []
    numeros = {m: n for n, m in enumerate(
        [daemon.controller.primary_uniq, *sorted(set(CAMINHOS) - {daemon.controller.primary_uniq})],
        start=1)}
    daemon.identity_registry = SimpleNamespace(
        slot_for=lambda uniq, assign=True: numeros.get(uniq))

    def trocar(_reg: Any, _ext: Any, alvo: str, numero: int, authority_check: Any = None,
               ) -> dict[str, int]:
        alvo = alvo.replace(":", "")
        trocas.append((alvo, numero))
        dono = next(m for m, n in numeros.items() if n == numero)
        numeros[dono], numeros[alvo] = numeros[alvo], numero
        return {alvo: numero, dono: numeros[dono]}

    def seguir(chaves: Any) -> bool:
        novo = min(numeros, key=numeros.__getitem__)
        anterior = daemon.controller.primary_uniq
        if novo != anterior:
            mgr.ceder_ao_primario(anterior, novo)
            daemon.controller.primary_uniq = novo
            daemon.controller._evdev._device_path = Path(CAMINHOS[novo])
        return True

    monkeypatch.setattr(IpcHandlersMixin, "_set_number_locked", staticmethod(trocar))
    daemon.controller.seguir_o_numero_pedido = seguir
    daemon._coop_manager = mgr
    return trocas


def test_o_apoio_que_chega_antes_cede_o_posto_ao_principal(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    """O apoio ligado primeiro senta no P1; o principal toma o número dele e o par vale."""
    _mesa(monkeypatch, MAC_P1, MAC_P2)
    daemon = _make_daemon(primary_uniq=MAC_P2, primary_path=CAMINHOS[MAC_P2])
    daemon._maquina = _maquina(**{MAC_P2: MAC_P1})
    mgr = CoopManager(daemon)
    trocas = _o_posto_segue_a_troca(monkeypatch, daemon, mgr)
    mgr.sync()
    mgr.sync()
    assert trocas == [(MAC_P1, 1)]
    assert daemon.controller.primary_uniq == MAC_P1
    assert mgr._apoios[MAC_P2].principal == MAC_P1
    assert mgr._players == {}
    assert _FakeVpad.created == []
    mgr.sync(force=True)
    assert trocas == [(MAC_P1, 1)]


def test_a_troca_que_falha_se_tenta_uma_vez_e_o_par_segue_dormente(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    _mesa(monkeypatch, MAC_P1, MAC_P2)
    daemon = _make_daemon(primary_uniq=MAC_P2, primary_path=CAMINHOS[MAC_P2],
                          slots={MAC_P2: 1, MAC_P1: 2})
    daemon._maquina = _maquina(**{MAC_P2: MAC_P1})
    mgr = CoopManager(daemon)
    tentativas: list[str] = []

    def recusar(*args: Any, **kwargs: Any) -> dict[str, int]:
        tentativas.append(args[2])
        raise TimeoutError

    monkeypatch.setattr(IpcHandlersMixin, "_set_number_locked", staticmethod(recusar))
    mgr.sync()
    mgr.sync(force=True)
    assert len(tentativas) == 1
    assert mgr._apoios == {}
    assert list(mgr._players) == [MAC_P1]


@pytest.mark.parametrize("ordem", list(itertools.permutations([MAC_P1, MAC_P2, MAC_P3, MAC_P4])))
def test_em_qualquer_ordem_de_ligar_a_mesa_de_quatro_com_dois_apoios(
    ordem: tuple[str, ...], patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    """Dois pares (P3 apoia P1, P4 apoia P2), sejam quais forem o primário e a ordem: todo par
    vale, e o apoio que chegou primeiro cede o posto ao principal dele."""
    _mesa(monkeypatch, *ordem)
    daemon = _make_daemon(primary_uniq=ordem[0], primary_path=CAMINHOS[ordem[0]])
    daemon._maquina = _maquina(**{MAC_P3: MAC_P1, MAC_P4: MAC_P2})
    mgr = CoopManager(daemon)
    _o_posto_segue_a_troca(monkeypatch, daemon, mgr)
    mgr.sync()
    mgr.sync()
    efetivos = {m: a.principal for m, a in mgr._apoios.items()}
    assert efetivos == {MAC_P3: MAC_P1, MAC_P4: MAC_P2}
    assert daemon.controller.primary_uniq in {MAC_P1, MAC_P2}
    assert set(mgr._players) == {MAC_P1, MAC_P2} - {daemon.controller.primary_uniq}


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


def test_a_tela_nao_tem_gesto_nem_caixa_do_apoio() -> None:
    """O apoio saiu da tela em 02/12/2026: a 08 não tem gesto, campo nem palavra dele.

    Prova da D-0212-O-APOIO-SAI-DO-PRODUTO, que revoga a
    D-2911-UM-SEGUNDO-CONTROLE-APOIA-O-MESMO-JOGADOR.
    MORDIDA: devolva o registro do gesto `apoio-de` ao pacote da 08 → reprova.
    """
    from hefesto_dualsense4unix.interface import pacotes

    assert ("08-conexoes.html", "apoio-de") not in pacotes.GESTOS
    for nome in ("opcoes_do_apoio", "campos_do_apoio", "apoios_da_mesa", "apoio_de"):
        assert not hasattr(a08, nome), f"`{nome}` voltou ao pacote da 08"
    desenho = (Path(__file__).resolve().parents[2] / "mockup" / "08-conexoes.html").read_text(
        encoding="utf-8")
    assert "apoi" not in desenho.lower(), "o apoio voltou ao desenho da 08"
