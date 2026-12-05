"""A ação ``copia`` da janela da extensão põe o texto do estado na área de transferência.

A extensão, presa na caixa, não alcança a área de transferência: a ação ``pedida`` com
``copia: true`` desenha o mesmo botão de ação, e o clique leva à área de transferência da moldura o
texto que o ``acessorios.estado`` dá àquela ação, sem mandar ``extensao.acao``
(D-0512-A-ACAO-PEDIDA-PODE-COPIAR-O-TEXTO-DO-ESTADO).

MORDIDA (05/12/2026, md5 conferido): a janela que perde o ``copia`` da ação manda o clique à
extensão e nada é copiado.
"""
from __future__ import annotations

import re
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.mods.manifesto import Manifesto
from hefesto_dualsense4unix.utils import area_de_transferencia
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import ctx, lar  # noqa: F401
from tests.unit.test_a_janela_da_extensao_age_e_gere_os_aparelhos import (  # noqa: F401
    VIVO,
    _manifesto,
    _Ponte,
    janela,
)

COPIAR = {"id": "copiar_p1", "rotulo": "Copiar", "grupo": "Aparelhos", "pedida": True,
          "copia": True}
TEXTO = "ctl-1a2b3c4d5e"


def _o_botao(blocos: dict[str, Any]) -> tuple[str, str]:
    html = "".join(str(v) for v in blocos.values())
    achado = re.search(r'data-gesto="([^"]+)" data-v="(toque:copiar_p1)"', html)
    assert achado, "a janela não desenhou a ação pedida"
    return achado.group(1), achado.group(2)


def test_o_clique_no_copiar_poe_o_texto_do_estado_e_nao_vai_a_extensao(
        janela: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    """D-0512-A-ACAO-PEDIDA-PODE-COPIAR-O-TEXTO-DO-ESTADO: o texto ao lado, na área."""
    a07, instalar, abrir = janela
    copiados: list[str] = []
    monkeypatch.setattr(area_de_transferencia, "_A_DA_MOLDURA", [])
    area_de_transferencia.receber(lambda texto: copiados.append(texto) is None)
    instalar(acoes=[dict(COPIAR)])  # (noqa-acento)
    ponte = _Ponte({**VIVO, "acoes": {"copiar_p1": TEXTO}})  # (noqa-acento)
    gesto_, valor = _o_botao(abrir(ponte)["blocos"])
    assert gesto_ == exp.GESTO_DE_COPIAR
    feitos = {exp.GESTO_DE_COPIAR: a07.copiar_da_modificacao,
              exp.GESTO_DA_ACAO: a07.acao_da_modificacao}
    feitos[gesto_](ctx, {"v": valor}, ponte)
    assert copiados == [TEXTO]
    assert [m for m, _p in ponte.chamadas if m == "mods.acao"] == [], "o clique foi à extensão"


def test_sem_texto_no_estado_o_copiar_diz_e_nao_copia(
        janela: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    a07, instalar, abrir = janela
    copiados: list[str] = []
    monkeypatch.setattr(area_de_transferencia, "_A_DA_MOLDURA", [])
    area_de_transferencia.receber(lambda texto: copiados.append(texto) is None)
    instalar(acoes=[dict(COPIAR)])  # (noqa-acento)
    ponte = _Ponte({**VIVO, "acoes": {"copiar_p1": "  "}})  # (noqa-acento)
    abrir(ponte)
    with pytest.raises(RuntimeError, match="Não há o que copiar"):
        a07.copiar_da_modificacao(ctx, {"v": "toque:copiar_p1"}, ponte)
    assert copiados == []


@pytest.mark.parametrize("torta", [{"pedida": False}, {"responde": True}])
def test_o_copia_so_vale_na_acao_pedida_que_nao_responde(torta: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="copia o texto do estado"):
        Manifesto.model_validate(_manifesto(acoes=[{**COPIAR, **torta}]))  # (noqa-acento)
