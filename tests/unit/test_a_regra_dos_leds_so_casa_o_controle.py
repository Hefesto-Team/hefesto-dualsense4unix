"""D-2911-A-REGRA-DOS-LEDS-SO-CASA-O-CONTROLE: regra que libera LED casa o aparelho, não o nome.

O nome `*:rgb:indicator` é a função padrão do kernel: sem `DRIVERS==` (ou o fabricante no `KERNEL`),
outro aparelho que a traga ficaria gravável por toda conta.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
ASSETS = RAIZ / "assets"
LED_LIBERADO = re.compile(r"chmod\s+\S+\s+/sys/class/leds/")
DRIVER = re.compile(r'DRIVERS==\s*"[^"]+"')
FABRICANTE = re.compile(r'KERNEL=="\*[0-9A-Fa-f]{4}:')


def _regras(texto: str) -> list[str]:
    juntas = re.sub(r"\\\n\s*", " ", texto)
    return [
        ln.strip() for ln in juntas.splitlines() if ln.strip() and not ln.lstrip().startswith("#")
    ]


def led_solto(pasta: Path) -> list[str]:
    """As linhas que dão `chmod` em LED sem ancorar no driver nem no fabricante."""
    soltas: list[str] = []
    for arquivo in sorted(pasta.glob("*.rules")):
        for linha in _regras(arquivo.read_text(encoding="utf-8")):
            if not LED_LIBERADO.search(linha):
                continue
            if DRIVER.search(linha) or FABRICANTE.search(linha):
                continue
            soltas.append(f"{arquivo.name}: {linha[:110]}")
    return soltas


def test_toda_regra_que_libera_led_casa_o_driver_ou_o_fabricante() -> None:
    """Prova da D-2911-A-REGRA-DOS-LEDS-SO-CASA-O-CONTROLE."""
    assert led_solto(ASSETS) == []


def test_a_77_ancora_as_duas_linhas_no_driver_playstation() -> None:
    regras = [
        ln
        for ln in _regras((ASSETS / "77-dualsense-leds.rules").read_text(encoding="utf-8"))
        if LED_LIBERADO.search(ln)
    ]
    assert len(regras) == 2
    for linha in regras:
        assert 'DRIVERS=="playstation"' in linha, linha


def test_o_cabecalho_da_77_diz_por_que_o_0666_fica() -> None:
    cabecalho = "".join(
        ln
        for ln in (ASSETS / "77-dualsense-leds.rules").read_text(encoding="utf-8").splitlines(True)
        if ln.startswith("#")
    )
    assert "0666 fica" in cabecalho
    assert "sessão seguinte ao" in cabecalho


@pytest.mark.parametrize("nome", ["77-dualsense-leds.rules", "79-external-controller-leds.rules"])
def test_a_regra_de_led_da_casa_existe_e_libera_algum_led(nome: str) -> None:
    assert any(LED_LIBERADO.search(ln) for ln in _regras((ASSETS / nome).read_text("utf-8")))


def test_mordida_tirar_o_driver_da_77_reprova(tmp_path: Path) -> None:
    original = (ASSETS / "77-dualsense-leds.rules").read_text(encoding="utf-8")
    (tmp_path / "77-dualsense-leds.rules").write_text(original, encoding="utf-8")
    assert led_solto(tmp_path) == []
    (tmp_path / "77-dualsense-leds.rules").write_text(
        original.replace('DRIVERS=="playstation", ', ""), encoding="utf-8"
    )
    soltas = led_solto(tmp_path)
    assert len(soltas) == 2, soltas


def test_mordida_regra_nova_so_pelo_nome_reprova(tmp_path: Path) -> None:
    (tmp_path / "99-outra.rules").write_text(
        'ACTION=="add", SUBSYSTEM=="leds", KERNEL=="*:kbd_backlight", '
        'RUN+="/bin/chmod 0666 /sys/class/leds/%k/brightness"\n',
        encoding="utf-8",
    )
    assert led_solto(tmp_path) != []
