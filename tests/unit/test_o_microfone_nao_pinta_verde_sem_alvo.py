from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("gi")

from hefesto_dualsense4unix.app.actions.emulation_actions import (
    EmulationActionsMixin as Mixin,
)

PROMOTOR = "51-hefesto-dualsense-no-default-source.conf"
DISABLE_SRC = "52-hefesto-dualsense-disable-source.conf"

CARDS_COM_DUALSENSE = """\
 0 [HDMI           ]: HDA-Intel - HDA ATI HDMI
                      HDA ATI HDMI at 0xfe960000 irq 66
 2 [Controller     ]: USB-Audio - DualSense Wireless Controller
                      Sony Interactive Entertainment DualSense Wireless Controller at usb-0000:0d
"""

CARDS_SEM_DUALSENSE = """\
 0 [HDMI           ]: HDA-Intel - HDA ATI HDMI
                      HDA ATI HDMI at 0xfe960000 irq 66
"""


class _RotuloFalso:
    def __init__(self) -> None:
        self.markup = ""
        self.tooltip = ""

    def set_markup(self, m: str) -> None:
        self.markup = m

    def set_tooltip_text(self, t: str) -> None:
        self.tooltip = t


def _tela(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cards: str
) -> tuple[Mixin, _RotuloFalso]:
    dropins = tmp_path / "wireplumber.conf.d"
    dropins.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(Mixin, "_wp_dropin_dir", staticmethod(lambda: dropins))
    arquivo = tmp_path / "cards"
    arquivo.write_text(cards, encoding="utf-8")
    monkeypatch.setattr(Mixin, "_PLACAS_ALSA", str(arquivo))
    obj = Mixin()
    rotulo = _RotuloFalso()
    monkeypatch.setattr(obj, "_get", lambda _id: rotulo, raising=False)
    return obj, rotulo


@pytest.mark.parametrize(
    ("cards", "esperado"),
    [
        (CARDS_SEM_DUALSENSE, Mixin.MIC_SUPRIMIDO),
        (CARDS_COM_DUALSENSE, Mixin.MIC_SUPRIMIDO),
    ],
)
def test_o_alvo_nao_apaga_o_que_a_nossa_configuracao_ja_sabia(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cards: str, esperado: str
) -> None:
    obj, _rotulo = _tela(tmp_path, monkeypatch, cards)
    obj._wp_dropin_dir().joinpath(PROMOTOR).write_text("x", encoding="utf-8")
    obj._wp_dropin_dir().joinpath(DISABLE_SRC).write_text("x", encoding="utf-8")
    assert obj._mic_state() == esperado


def test_o_escopo_nomeia_as_outras_duas_superficies_do_mesmo_nome() -> None:
    escopo = Mixin.ESCOPO_DO_MICROFONE_DESTA_ABA
    assert "perfil" in escopo, escopo
    assert "Bluetooth" in escopo, escopo


def test_a_regua_do_alvo_le_o_arquivo_e_nao_um_veredito_cravado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Mixin, "_PLACAS_ALSA", str(tmp_path / "nao-existe"))
    assert Mixin._placas_de_microfone() == 0

    arquivo = tmp_path / "cards"
    arquivo.write_text(CARDS_COM_DUALSENSE, encoding="utf-8")
    monkeypatch.setattr(Mixin, "_PLACAS_ALSA", str(arquivo))
    assert Mixin._placas_de_microfone() == 1

    arquivo.write_text(CARDS_SEM_DUALSENSE, encoding="utf-8")
    assert Mixin._placas_de_microfone() == 0
