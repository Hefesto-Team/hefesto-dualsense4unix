"""O controle no USB se diz «ligado no USB agora» na linha do rádio, pela classe e pela dica
(desde 02/12/2026, com as cinco colunas fixas) — A-GESTAO-DOS-CONTROLES-NO-PRODUTO-01."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from tests.unit import radio_de_mentira as rm
from tests.unit.radio_de_mentira import AZUL, QUARTO, ROXO, SALA, VARANDA
from tests.unit.test_o_conectar_pareia_no_adaptador_escolhido import (
    Ensaio,
    id_da_tela,
    preparar_a_tela,
    preparar_o_diario,
)
from tests.unit.test_o_pareamento_que_nao_chega_devolve_os_botoes import (
    _linhas,
    _mesa_das_chaves,
)

NO_CABO = 'class="linha desligado no-cabo"'
FORA_DO_AR = 'title="Pareado neste adaptador, fora do ar"'
PALAVRA_DE_ESTADO = re.compile(r">\s*(USB|Desligado)\s*<")


@pytest.fixture()
def diario(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return preparar_o_diario(tmp_path, monkeypatch)


@pytest.fixture()
def a08(monkeypatch: pytest.MonkeyPatch) -> Any:
    return preparar_a_tela(monkeypatch)


def _com_no_cabo(ensaio: Ensaio, monkeypatch: pytest.MonkeyPatch, uniq: str) -> None:
    """O ``state_full`` com mais um controle no USB — como o daemon o publica."""
    real = ensaio.estado

    def estado() -> dict[str, Any]:
        st = real()
        st["controllers"] = [*st["controllers"],
                             {"uniq": uniq, "transport": "usb", "connected": True}]
        return st

    monkeypatch.setattr(ensaio, "estado", estado)


def _o_menu(lugar: str) -> str:
    return (f'data-gesto="aparelho-menu" data-alvo="{id_da_tela(ROXO)}" '
            f'data-lugar="{id_da_tela(lugar)}"')


@pytest.mark.parametrize("grafia", [ROXO, ROXO.upper(), rm.uniq(ROXO)],
                         ids=["com-dois-pontos", "maiusculas", "so-hex"])
def test_o_controle_no_cabo_diz_usb_nas_linhas_de_cada_adaptador(
    diario: Path, a08: Any, monkeypatch: pytest.MonkeyPatch, grafia: str,
) -> None:
    """Prova da D-0212-A-LINHA-NO-CABO-OU-FORA-DO-AR-DIZ-PELA-TRANSPARENCIA-E-PELA-DICA: a linha
    no cabo fala pela classe e pela dica, sem palavra escrita.

    MORDIDA: escrever «USB» na linha do aparelho que está no cabo."""
    mundo, relogio = _mesa_das_chaves(), rm.Relogio()
    ensaio = Ensaio(a08, monkeypatch, mundo, relogio)
    _com_no_cabo(ensaio, monkeypatch, grafia)
    try:
        sala = ensaio.tique()["radio-sala"]
        cena = dict(a08._CENA_NA_TELA)
        for lugar in (VARANDA, SALA):
            (linha,) = _linhas(cena, lugar, desligado=True)
            assert linha["usb"] is True, (lugar, linha)
            assert _o_menu(lugar) in sala, (
                f"o «⋮» da linha no {lugar} sumiu com o controle no cabo")
        assert not _linhas(cena, QUARTO, desligado=True)
        assert sala.count(NO_CABO) == 2, sala
        assert FORA_DO_AR not in sala, "o controle no cabo foi dito fora do ar"
        assert not PALAVRA_DE_ESTADO.search(sala), "a linha voltou a escrever o estado"
    finally:
        ensaio.fechar()


def test_fora_do_cabo_a_linha_volta_a_dizer_desligado(
    diario: Path, a08: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Outro controle no cabo (o azul, sem chave nestes adaptadores) não muda o roxo.

    Prova da D-0212-A-LINHA-NO-CABO-OU-FORA-DO-AR-DIZ-PELA-TRANSPARENCIA-E-PELA-DICA."""
    mundo, relogio = _mesa_das_chaves(), rm.Relogio()
    ensaio = Ensaio(a08, monkeypatch, mundo, relogio)
    _com_no_cabo(ensaio, monkeypatch, AZUL)
    try:
        sala = ensaio.tique()["radio-sala"]
        cena = dict(a08._CENA_NA_TELA)
        for lugar in (VARANDA, SALA):
            (linha,) = _linhas(cena, lugar, desligado=True)
            assert linha["usb"] is False, (lugar, linha)
            assert _o_menu(lugar) in sala
        assert sala.count(FORA_DO_AR) == 2, sala
        assert NO_CABO not in sala
        assert not PALAVRA_DE_ESTADO.search(sala), "a linha voltou a escrever o estado"
    finally:
        ensaio.fechar()
