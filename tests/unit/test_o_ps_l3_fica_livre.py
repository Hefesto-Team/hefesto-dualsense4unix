"""O PS + L3 fica livre: sem ação de fábrica, e só o PS + R3 gira a barra da aba Jogar.

Até 01/12/2026 o PS + L3 andava pelos modos de gamepad (DualSense, Xbox, Nintendo Pro), uma
segunda lista da barra sem dono. Agora o giro é um só, o do PS + R3, e o L3 faz «Nada» até alguém
escolher um ato na aba Navegação. O combo continua reconhecido e não vaza o L3 ao jogo.

MORDE: devolva ``"ps_l3": MASCARA_SEGUINTE`` ao ``PADRAO`` de ``core.acoes_do_gesto``.
"""
from __future__ import annotations

from types import SimpleNamespace

from hefesto_dualsense4unix.core import acoes_do_gesto as ag
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems import hotkey
from hefesto_dualsense4unix.integrations.hotkey_daemon import (
    DEFAULT_COMBO_MASCARA,
    HotkeyManager,
)


def test_o_ps_l3_de_fabrica_nao_faz_nada() -> None:
    assert ag.PADRAO["ps_l3"] == ag.NADA
    assert ag.tabela(None)["ps_l3"] == ag.EscolhaDoGesto(ag.NADA)


def test_a_lista_da_tela_nao_oferece_mais_o_giro_das_mascaras() -> None:
    assert "mascara_seguinte" not in ag.ACOES
    assert all("máscara" not in rotulo.lower() and "máscara" not in grupo.lower()
               for grupo, rotulo in ag.ACOES.values())


def test_a_escolha_antiga_no_maquina_json_vira_o_de_fabrica() -> None:
    escolha = ag.tabela({"gestos": {"ps_l3": {"faz": "mascara_seguinte"}}})["ps_l3"]
    assert escolha.faz == ag.NADA and escolha.declarada is False


def test_so_o_ps_r3_gira_a_barra() -> None:
    giram = [g for g, faz in ag.PADRAO.items() if faz == ag.MODO_SEGUINTE]
    assert giram == ["ps_r3"], giram


def test_o_combo_segue_reconhecido_e_nao_vaza_o_l3() -> None:
    eventos: list[str] = []
    mgr = HotkeyManager(on_next_mask=lambda: eventos.append("mascara"))
    assert DEFAULT_COMBO_MASCARA == ("ps", "l3")
    mgr.observe(["ps", "l3"], now=0.0)
    assert mgr.observe(["ps", "l3"], now=0.2) == "mascara"
    assert eventos == ["mascara"]
    pad = gp.sem_o_gesto_do_ps(
        SimpleNamespace(_hotkey_manager=mgr), None, frozenset({"ps", "l3"})
    )
    assert pad == {"ps"}, "o l3 do gesto chegou ao jogo"


def test_o_daemon_liga_o_l3_ao_ato_da_tabela() -> None:
    d = SimpleNamespace(
        config=SimpleNamespace(ps_button_action="steam"),
        _hotkey_manager=None,
        _maquina=None,
    )
    hotkey.start_hotkey_manager(d)  # type: ignore[arg-type]
    mgr = d._hotkey_manager
    assert mgr.config.next_mask == ("ps", "l3")
    assert mgr.on_next_mask() is None, "o PS + L3 de fábrica fez alguma coisa"
