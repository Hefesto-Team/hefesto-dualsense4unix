from __future__ import annotations


import pytest

from hefesto_dualsense4unix.app import audio_saida
from hefesto_dualsense4unix.app.audio_saida import (
    BYTE_SONS_DO_JOGO,
    BYTE_TODO_O_SOM_DO_PC,
    MOTIVO_ROTA_SO_NO_BYTE,
    RotaDasDuasCamadas,
    botao_da_rota_aceso,
    recado_da_rota,
)

PLACA_DO_CONTROLE = "alsa_output.usb-Sony_DualSense-00.analog-surround-40"
A_TV = "alsa_output.pci-0000_0a_00.1.hdmi-stereo"


def test_as_duas_camadas_concordando_acendem_todo_o_som_do_pc() -> None:
    assert botao_da_rota_aceso(
        BYTE_TODO_O_SOM_DO_PC, PLACA_DO_CONTROLE, PLACA_DO_CONTROLE
    ) == "pc"


def test_o_byte_sozinho_nao_acende_todo_o_som_do_pc() -> None:
    assert botao_da_rota_aceso(BYTE_TODO_O_SOM_DO_PC, PLACA_DO_CONTROLE, A_TV) == ""


def test_o_desacordo_vira_recado_e_nao_silencio() -> None:
    frase = recado_da_rota(BYTE_TODO_O_SOM_DO_PC, PLACA_DO_CONTROLE, A_TV)
    assert frase == MOTIVO_ROTA_SO_NO_BYTE
    assert "não é ele" in frase


def test_sons_do_jogo_acende_pelo_byte_e_so_por_ele() -> None:
    assert botao_da_rota_aceso(BYTE_SONS_DO_JOGO, PLACA_DO_CONTROLE, A_TV) == "jogo"
    assert botao_da_rota_aceso(BYTE_SONS_DO_JOGO, "", A_TV) == "jogo"
    assert recado_da_rota(BYTE_SONS_DO_JOGO, PLACA_DO_CONTROLE, A_TV) == ""


def test_a_rota_do_fone_apaga_os_tres() -> None:
    assert botao_da_rota_aceso(1, PLACA_DO_CONTROLE, PLACA_DO_CONTROLE) == ""


@pytest.mark.parametrize("byte", [None, "3", True, 7])
def test_o_que_nao_e_rota_conhecida_apaga_os_dois(byte: object) -> None:
    assert botao_da_rota_aceso(byte, PLACA_DO_CONTROLE, PLACA_DO_CONTROLE) == ""


def test_o_radio_nunca_acende_todo_o_som_do_pc() -> None:
    assert botao_da_rota_aceso(BYTE_TODO_O_SOM_DO_PC, "", "") == ""
    assert botao_da_rota_aceso(BYTE_TODO_O_SOM_DO_PC, "", A_TV) == ""


def test_o_sink_no_controle_com_o_byte_do_jogo_nao_e_desacordo() -> None:
    assert recado_da_rota(BYTE_SONS_DO_JOGO, PLACA_DO_CONTROLE, PLACA_DO_CONTROLE) == ""


def test_a_leitura_junta_as_duas_camadas_num_objeto_so() -> None:
    lida = RotaDasDuasCamadas(
        byte=BYTE_TODO_O_SOM_DO_PC,
        sink_do_controle=PLACA_DO_CONTROLE,
        sink_padrao=PLACA_DO_CONTROLE,
    )
    assert lida.botao_aceso == "pc"
    assert lida.no_controle is True
    assert lida.concordam is True
    assert lida.recado == ""


def test_o_objeto_denuncia_o_desacordo() -> None:
    lida = RotaDasDuasCamadas(
        byte=BYTE_TODO_O_SOM_DO_PC,
        sink_do_controle=PLACA_DO_CONTROLE,
        sink_padrao=A_TV,
    )
    assert lida.botao_aceso == ""
    assert lida.no_controle is False
    assert lida.concordam is False
    assert lida.recado == MOTIVO_ROTA_SO_NO_BYTE


def test_a_leitura_de_verdade_nao_rele_o_byte(monkeypatch: pytest.MonkeyPatch) -> None:
    chamados: list[list[str]] = []

    def runner(argv: list[str]) -> str:
        chamados.append(argv)
        if argv[:2] == ["pactl", "get-default-sink"]:
            return A_TV
        return ""

    monkeypatch.setattr(
        audio_saida, "sink_do_controle", lambda *a, **k: PLACA_DO_CONTROLE
    )
    lida = audio_saida.ler_as_duas_camadas(
        "aa:bb:cc:00:00:01", BYTE_TODO_O_SOM_DO_PC, runner=runner
    )
    assert lida.byte == BYTE_TODO_O_SOM_DO_PC
    assert lida.sink_padrao == A_TV
    assert lida.botao_aceso == ""
    assert not any("speaker" in " ".join(a) for a in chamados)


