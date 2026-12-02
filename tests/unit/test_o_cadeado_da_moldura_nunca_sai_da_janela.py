"""O cadeado da moldura nunca sai da janela (26/10/2026).

O-BOTAO-QUE-TRAVA-A-NAVEGACAO-DOS-CONTROLES-01. No piso de 1212 px, o cadeado fica na moldura e
dentro da janela com qualquer nome de perfil: quem cede é o perfil ativo (``flex-shrink`` mil
vezes maior), nunca a marca nem o cadeado. A barra dos controles saiu do topo em 02/12/2026.

A letra ``larga`` (O-CABECALHO-TEM-FOLGA-PARA-A-LETRA-DE-QUALQUER-COMPUTADOR-01) põe meio pixel a
mais por letra. MORDIDA: tirar o ``flex-shrink:1000`` do perfil ativo reprova o nome longo.
A história: docs/research/o-porque-dos-modulos.md, seção
`test_o_cadeado_da_moldura_nunca_sai_da_janela`.
"""
from __future__ import annotations

from tests.conftest import exigir_gi_real

exigir_gi_real("abre a página num WebKit")

import json
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import onde
from tests.unit.test_as_telas_de_16_10_no_webkit import _no_webkit

MEDIR = r"""
(function(PERFIL, LARGA){
  if (LARGA) {
    const t = document.createElement('style'); t.textContent = LARGA; document.head.appendChild(t);
  }
  const nome = document.querySelector('.pa-nome');
  nome.textContent = PERFIL;
  const b = document.querySelector('[data-gesto="travar-navegacao"]').getBoundingClientRect();
  const de = document.documentElement;
  const marca = document.querySelector('.marca-nome');
  const m = marca.getBoundingClientRect();
  const l = document.querySelector('.logo').getBoundingClientRect();
  return JSON.stringify({direita: Math.round(b.right), largura: b.width, vista: de.clientWidth,
    rola: de.scrollWidth - de.clientWidth,
    marca_inteira: marca.scrollWidth <= marca.clientWidth && m.left >= l.right,
    perfil_corta: nome.scrollWidth > nome.clientWidth,
    entreletra: getComputedStyle(document.body).letterSpacing});
})(PERFIL_AQUI, LARGA_AQUI)
"""


LETRA = {"comum": "", "larga": "*{letter-spacing:.5px !important}"}


NOME_LONGO = "The Legend of Heroes: Trails through Daybreak " * 4


def _medir(perfil: str, letra: str) -> dict[str, Any]:
    uri = onde.pagina("03-gatilhos.html", publicado=False).as_uri()
    passo = (MEDIR.replace("PERFIL_AQUI", json.dumps(perfil))
             .replace("LARGA_AQUI", json.dumps(LETRA[letra])))
    lido: dict[str, Any] = _no_webkit(uri, (1212, 809), [passo])[0]
    if letra == "larga":
        assert lido["entreletra"] == "0.5px", f"a letra larga não pegou: {lido}"
    return lido


@pytest.mark.parametrize("letra", LETRA)
def test_com_o_perfil_sem_nome_o_cadeado_fica_na_janela(letra: str) -> None:
    lido = _medir("—", letra)
    assert lido["largura"] > 0, f"o cadeado não está na moldura: {lido}"
    assert lido["direita"] <= lido["vista"] and lido["rola"] <= 0, (
        f"o cadeado saiu da janela: {lido}")
    assert lido["marca_inteira"], f"a marca foi cortada ou coberta: {lido}"


@pytest.mark.parametrize("letra", LETRA)
def test_o_nome_longo_do_perfil_corta_o_dele_e_nao_empurra_o_cadeado(letra: str) -> None:
    """Quem cede é o nome do perfil, nunca a marca nem o cadeado, também com a letra larga."""
    lido = _medir(NOME_LONGO, letra)
    assert lido["largura"] > 0 and lido["direita"] <= lido["vista"] and lido["rola"] <= 0, (
        f"o cadeado saiu da janela: {lido}")
    assert lido["perfil_corta"] and lido["marca_inteira"], (
        f"o nome longo do perfil não cedeu, ou cortou a marca: {lido}")
