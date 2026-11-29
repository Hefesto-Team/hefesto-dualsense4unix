"""A janela aberta por horas fica leve.

A sprint: A-JANELA-ABERTA-POR-HORAS-FICA-LEVE-E-DIZ-QUANDO-PAROU-01 (a parte da memória).
Decisão: D-2911-O-RELATO-DO-PILOTO-TEM-TETO.

MEDIDO EM 29/11/2026, antes da cura: as coleções do relato do piloto (`gestos`, `aplicados`,
`recusados`, `vivos_atendidos`, `vivos_recusados`, `pinturas`) e `ponte.recusas` só cresciam;
100 mil gestos deixavam 100 mil objetos vivos, e uma pintura por tique (até 10 por segundo)
deixava uma lista de inteiros por aba. A cura é `ListaComTeto` (`interface/janela.py`): guarda as
últimas `TETO_DO_RELATO` entradas e conta todas em `total`. Os modos de prova (`--prova-clique`,
`--prova-no-aparelho`, `--prova-de-mockup`) abrem o relato sem teto, porque leem cada entrada no
fim.

MORDIDA: `TETO_DO_RELATO = 10**9` em `janela.py` reprova cada teste de teto abaixo; o
`_contar_a_pintura` de volta à lista simples reprova o das pinturas (antes, o teste montava a
própria lista e não passava pelo tique).
"""
from __future__ import annotations

import pathlib
import sys
from types import SimpleNamespace
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK e o WebKit")

from hefesto_dualsense4unix.interface import hefesto_vivo as hv
from hefesto_dualsense4unix.interface import janela as jn
from hefesto_dualsense4unix.interface import pacotes

MUITOS = 100_000
ABAIXO = 1000


def _piloto(em_prova: bool = False) -> Any:
    piloto = object.__new__(hv.Piloto)
    piloto._abrir_o_relato(em_prova=em_prova)
    piloto.pinturas = {}
    piloto.desfechos = {}
    piloto._pintada = "algo"
    piloto._ctx_de_agora = None
    piloto._com_uniq = lambda o: o
    piloto._pousou = lambda *a, **k: False
    piloto.pagina = "05-vibracao.html"
    return piloto


def test_cem_mil_gestos_sem_dono_deixam_as_coleções_abaixo_do_teto(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Prova da D-2911-O-RELATO-DO-PILOTO-TEM-TETO."""
    monkeypatch.setattr(pacotes, "gesto_da_pagina", lambda pagina, nome: None)
    piloto = _piloto()
    for i in range(MUITOS):
        piloto._gesto({"gesto": f"g{i}", "pagina": "05-vibracao.html", "voo": ""})  # (noqa-acento)
    capsys.readouterr()
    assert len(piloto.gestos) <= ABAIXO, len(piloto.gestos)
    assert len(piloto.recusados) <= ABAIXO, len(piloto.recusados)
    assert piloto.gestos.total == MUITOS
    assert piloto.recusados.total == MUITOS
    assert piloto.gestos[-1]["gesto"] == f"g{MUITOS - 1}"


def test_cem_mil_pinturas_deixam_a_conta_abaixo_do_teto_e_guardam_o_pico() -> None:
    piloto = _piloto()
    for i in range(MUITOS):
        piloto._contar_a_pintura(i % 977)
    conta = piloto.pinturas[piloto.pagina]
    assert len(conta) <= ABAIXO, len(conta)
    assert conta.total == MUITOS
    assert conta.maior == 976


def test_as_listas_do_vivo_e_dos_aplicados_tem_teto() -> None:
    piloto = _piloto()
    for i in range(MUITOS):
        piloto.vivos_atendidos.append(f"p:{i}")
        piloto.vivos_recusados.append(f"p:{i}")
        piloto.aplicados.append(f"p:{i}")
    for nome in ("vivos_atendidos", "vivos_recusados", "aplicados"):
        lista = getattr(piloto, nome)
        assert len(lista) <= ABAIXO, nome
        assert lista.total == MUITOS, nome


def test_cem_mil_recusas_da_ponte_ficam_abaixo_do_teto(tmp_path: pathlib.Path) -> None:
    visto: list[str] = []
    ponte = jn.PonteDaTela(ao_receber=lambda o: None, ao_recusar=lambda m, b: visto.append(m),
                           folha=None, tema_de_cores=None, meu_css="", pasta=tmp_path)
    for _ in range(MUITOS):
        ponte.receber_texto("isto não é JSON")
    assert len(ponte.recusas) <= ABAIXO, len(ponte.recusas)
    assert ponte.recusas.total == MUITOS
    assert len(visto) == MUITOS


def test_o_teto_do_relato_e_um_numero_pequeno() -> None:
    assert 0 < jn.TETO_DO_RELATO <= ABAIXO


def test_o_modo_de_prova_guarda_tudo() -> None:
    for flag in ({"prova_clique": "modo"}, {"prova_no_aparelho": True},
                 {"prova_de_mockup": True}):
        assert hv._em_modo_de_prova(SimpleNamespace(**flag)), flag
    assert not hv._em_modo_de_prova(SimpleNamespace(prova_clique="", oculta=True))
    piloto = _piloto(em_prova=True)
    n = ABAIXO * 3
    for i in range(n):
        piloto.gestos.append({"gesto": i})
        piloto._contar_a_pintura(i)
    assert len(piloto.gestos) == n
    assert len(piloto.pinturas[piloto.pagina]) == n


def test_a_lista_com_teto_se_comporta_como_lista_para_quem_le() -> None:
    lista = jn.ListaComTeto(3)
    for i in range(5):
        lista.append(i)
    assert lista == [2, 3, 4] and lista.total == 5 and lista.maior == 4
    lista.clear()
    assert lista == [] and lista.total == 0 and lista.maior is None
