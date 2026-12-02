"""A barra da aba Jogar, os chips do painel e as cores da lightbar saem da tabela dos modos.

`core.modos.MODOS` é o dono da ordem, da fileira, do rótulo e da cor de cada modo. O desenho
(`mockup/01-jogar.html`), o painel e o serviço leem dali; uma lista escrita à mão em qualquer um
deles reprova aqui.
"""
from __future__ import annotations

import re
from pathlib import Path

from hefesto_dualsense4unix.app.actions.jogar import painel
from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.daemon.subsystems import hotkey

RAIZ = Path(__file__).resolve().parents[2]
DESENHO = RAIZ / "mockup" / "01-jogar.html"


def _chips_da_metade(doc: str, metade: str) -> list[tuple[str, str]]:
    bloco = doc.split(f'<div class="hef-modo {metade}">', 1)[1]
    bloco = bloco.split("</div>\n        </div>", 1)[0]
    return re.findall(
        r'data-hef-quando="([a-z_]+)"[^>]*>.*?<span class="rot-do-modo">([^<]+)</span>',
        bloco, re.S)


def test_a_barra_do_desenho_e_a_tabela_na_ordem() -> None:
    doc = DESENHO.read_text(encoding="utf-8")
    vistos = _chips_da_metade(doc, "so-ligado") + _chips_da_metade(doc, "so-desligado")
    assert vistos == [(m.chave, m.rotulo) for m in modos.MODOS], vistos


def test_cada_metade_da_barra_e_a_fileira_da_tabela() -> None:
    doc = DESENHO.read_text(encoding="utf-8")
    assert [c for c, _ in _chips_da_metade(doc, "so-ligado")] == [
        m.chave for m in modos.da_fileira(modos.LIGADO)]
    assert [c for c, _ in _chips_da_metade(doc, "so-desligado")] == [
        m.chave for m in modos.da_fileira(modos.DESLIGADO)]


def test_o_painel_nomeia_cada_chip_pela_tabela() -> None:
    for chip in painel.CHIPS_DA_ESCADA:
        assert chip.rotulo == modos.POR_CHAVE[chip.chave].rotulo, chip
    assert {"nintendo"} == painel.NO_DESLIGADO


def test_a_cor_da_lightbar_de_cada_modo_e_a_da_tabela() -> None:
    assert {m.no_servico: m.cor for m in modos.MODOS} == hotkey.CORES_DO_MODO
    assert set(hotkey.CORES_DO_MODO) == set(modos.POR_SERVICO)


def test_o_chip_aceso_do_desenho_tem_a_cor_da_tabela() -> None:
    doc = DESENHO.read_text(encoding="utf-8")
    for chave in ("nativo", "steam", "navegacao"):
        r, g, b = modos.POR_CHAVE[chave].cor
        regra = re.search(
            rf'\.degrau\.on\[data-hef-quando="{chave}"\]\{{\s*border-color:(#[0-9a-f]{{6}});'
            rf"background:rgba\((\d+),(\d+),(\d+),", doc)
        assert regra, chave
        assert regra.group(1) == f"#{r:02x}{g:02x}{b:02x}", chave
        assert tuple(int(x) for x in regra.groups()[1:]) == (r, g, b), chave
