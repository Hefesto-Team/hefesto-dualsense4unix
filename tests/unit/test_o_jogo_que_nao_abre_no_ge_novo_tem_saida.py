"""O jogo que não abre no GE novo tem saída (O-JOGO-QUE-NAO-ABRE-NO-GE-NOVO-TEM-SAIDA-01, passo 1).

O vigia que tira um jogo de um Proton escolhido na Steam deixa no diário a linha com o comando
do ``--fora-do-pino``; o jogo gravado por ele volta ao Proton de antes e o vigia não o toca mais.
A Steam, o lar e o diário são de mentira.
"""
from __future__ import annotations

import shlex
import sys
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import proton_pin as pp
from tests.unit.test_o_pino_chega_a_qualquer_computador import (  # noqa: F401
    PINO,
    _config_vdf,
    _mapa,
    download_local,
    lar,
    mesa,
    trava_da_rede,
)

ESCOLHIDO = "proton_11"
JOGO = "9949958"


class _Vigia:
    def __init__(self, raiz: Path, conf: Path, casa: Path,
                 capsys: pytest.CaptureFixture[str]) -> None:
        self.raiz, self.conf, self.casa, self.capsys = raiz, conf, casa, capsys

    def volta(self) -> list[str]:
        assert pp.main(["--manter", "--conf", str(self.conf),
                        "--state", str(self.casa / "estado.json")]) == 0
        return self.capsys.readouterr().out.splitlines()

    def mapa(self) -> dict[str, str]:
        return _mapa(self.raiz)


@pytest.fixture()
def vigia(mesa: Path, download_local: dict, lar: Path,  # noqa: F811
          capsys: pytest.CaptureFixture[str]) -> _Vigia:
    return _Vigia(mesa, download_local["conf"], lar, capsys)


@pytest.fixture()
def no_diario(monkeypatch: pytest.MonkeyPatch, vigia: _Vigia) -> _Vigia:
    """O vigia escreve no diário do systemd, e o jogo está num Proton escolhido na Steam."""
    monkeypatch.setattr(pp, "escreve_no_diario", lambda: True)
    (vigia.raiz / "config" / "config.vdf").write_text(
        _config_vdf({"0": PINO, JOGO: ESCOLHIDO}), encoding="utf-8")
    return vigia


def _ditas(linhas: list[str]) -> list[str]:
    return [x for x in linhas if "--fora-do-pino" in x]


def test_o_vigia_que_reaponta_um_jogo_de_outro_proton_deixa_a_linha_no_diario(
    no_diario: _Vigia,
) -> None:
    """Mordida: sem o ``_dizer_os_reapontados`` no ``_travar_e_contar``, o vigia troca calado."""
    linhas = no_diario.volta()

    assert no_diario.mapa()[JOGO] == PINO
    ditas = _ditas(linhas)
    assert len(ditas) == 1, linhas
    assert f"{JOGO} estava no {ESCOLHIDO}" in ditas[0] and f"passou para o {PINO}" in ditas[0]
    comando = shlex.split(ditas[0].rsplit(": ", 1)[1])
    assert comando[0] == sys.executable
    assert Path(comando[1]) == Path(pp.__file__).resolve()
    assert comando[2:] == ["--fora-do-pino", JOGO]


def test_o_appid_gravado_pelo_fora_do_pino_nao_e_reapontado_pelo_manter_seguinte(
    no_diario: _Vigia,
) -> None:
    """Mordida: sem a escrita do ``nomear_fora_do_pino``, o lock volta a alcançar o jogo."""
    linha = _ditas(no_diario.volta())[0]
    assert pp.main(shlex.split(linha.rsplit(": ", 1)[1])[2:]) == 0
    no_diario.capsys.readouterr()

    volta = no_diario.volta()
    assert no_diario.mapa()[JOGO] == ESCOLHIDO, volta
    seguinte = no_diario.volta()
    assert no_diario.mapa()[JOGO] == ESCOLHIDO, seguinte
    assert not [x for x in _ditas(volta + seguinte) if JOGO in x]


def test_o_jogo_que_ganha_a_entrada_nova_nao_ganha_linha(vigia: _Vigia) -> None:
    """O jogo sem entrada e o default global não foram escolhidos por ninguém na Steam."""
    linhas = vigia.volta()
    assert vigia.mapa()[JOGO] == PINO
    assert not _ditas(linhas), linhas


def test_o_documento_de_uso_ensina_a_saida() -> None:
    """Mordida: sem a linha do ``--fora-do-pino`` no documento, a saída só existe no código."""
    uso = (Path(__file__).resolve().parents[2] / "docs" / "usage"
           / "AS-NOVE-ABAS-o-que-cada-uma-faz.md").read_text(encoding="utf-8")
    assert "--fora-do-pino" in uso and "--de-volta-ao-pino" in uso
