"""A linha do «sim» diz a fonte do XDG pela pasta resolvida de quem usa.

Sprint OS-MANIFESTOS-DOS-EMULADORES-DECLARAM-AS-FONTES-PELO-XDG-01, decisão
D-0512-A-FONTE-DO-XDG-SE-DIZ-PELA-PASTA-RESOLVIDA: sem o XDG mudado a linha sai igual à da fonte
literal e o «sim» aceito vale; com ``XDG_CONFIG_HOME=$HOME/.cfg`` a linha diz ``~/.cfg``; o texto
cru ``$XDG_CONFIG_HOME`` nunca aparece, e a fonte que não entra na caixa não pede «sim».
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from hefesto_dualsense4unix.mods.manifesto import (
    Manifesto,
    alcances_do_sim,
    o_que_a_permissao_deixa,
    pedidos_do_sim,
    permissoes_novas,
)

_ANTES = [".var/app/org.DolphinEmu.dolphin-emu/config/dolphin-emu/Dolphin.ini",
          ".config/dolphin-emu/Dolphin.ini", ".local/share/lutris/pga.db"]
_AGORA = [".var/app/org.DolphinEmu.dolphin-emu/config/dolphin-emu/Dolphin.ini",
          "$XDG_CONFIG_HOME/dolphin-emu/Dolphin.ini", "$XDG_DATA_HOME/lutris/pga.db"]


def _manifesto(fontes: list[str]) -> Manifesto:
    return Manifesto.model_validate(json.loads(json.dumps({
        "id": "dolphin", "nome": "Dolphin", "versao": "1.0.2",  # (noqa-acento)
        "api": ">=2,<3", "licenca": "GPL-3.0-or-later", "tipos": ["lancador"],
        "permissoes": ["lancador"],  # (noqa-acento)
        "lancador": {"rotulo": "Dolphin", "comandos": ["dolphin-emu"],
                     "leitor": {"executar": ["python3", "-I", "leitor.py"], "prazo_s": 5,
                                "fontes": fontes}}})))


@pytest.fixture
def casa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    lar = tmp_path / "casa"
    lar.mkdir()
    monkeypatch.setenv("HOME", str(lar))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    return lar


def _frases(manifesto: Manifesto) -> list[str]:
    return [o_que_a_permissao_deixa(x) for x in alcances_do_sim(manifesto)
            if x.startswith("fonte:")]


def test_sem_o_xdg_mudado_a_linha_e_o_sim_aceito_seguem_iguais(casa: Path) -> None:
    """D-0512-A-FONTE-DO-XDG-SE-DIZ-PELA-PASTA-RESOLVIDA. Mordida: a fonte crua no
    ``alcances_do_sim`` pede o «sim» de novo e mostra ``$XDG``."""
    antes, agora = _manifesto(_ANTES), _manifesto(_AGORA)
    assert alcances_do_sim(agora) == alcances_do_sim(antes)
    assert not permissoes_novas(pedidos_do_sim(antes), pedidos_do_sim(agora))
    assert "Alcançar ~/.config/dolphin-emu/Dolphin.ini." in _frases(agora)
    assert not any("$" in f for f in _frases(agora))


def test_com_o_xdg_mudado_a_linha_diz_a_pasta_de_verdade(
    casa: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(casa / ".cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(casa / ".dados"))
    frases = _frases(_manifesto(_AGORA))
    assert "Alcançar ~/.cfg/dolphin-emu/Dolphin.ini." in frases
    assert "Alcançar ~/.dados/lutris/pga.db." in frases
    assert not any("$" in f or "~/.config/dolphin-emu" in f for f in frases)


def test_o_xdg_fora_da_home_nao_pede_sim(
    casa: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A caixa não alcança a pasta fora da ``HOME``: o «sim» não a promete."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "fora"))
    frases = _frases(_manifesto(_AGORA))
    assert not any("dolphin-emu/Dolphin.ini" in f and ".var" not in f for f in frases)
    assert not any("$" in f for f in frases)
