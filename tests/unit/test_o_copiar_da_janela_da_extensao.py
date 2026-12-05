"""A ação ``copia`` põe o texto do estado na área de transferência, sem ir à extensão
(D-0512-A-ACAO-PEDIDA-PODE-COPIAR-O-TEXTO-DO-ESTADO). O texto com caractere Cc, Cf, Cs, Co, Cn,
Zl ou Zp, acima de ``TETO_DO_COPIAR`` ou numa ação sem ``copia`` no manifesto se recusa inteiro,
na tela e no gesto; o espaço duro e o acento combinado se copiam.

MORDIDAS (05/12/2026, md5 conferido): a janela sem o ``copia`` manda o clique à extensão; sem a
recusa do Cc/Cf, sem o teto e sem a conferência do manifesto, cada um reprova o caso dele. A
recusa só do Cc/Cf deixava passar o U+2028 e o surrogate solto (05/12/2026, md5 conferido).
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


def _clique(aberta: Any, contexto: Any, monkeypatch: pytest.MonkeyPatch, texto: str,
            acao: dict[str, Any] | None = None) -> tuple[list[str], Any, str, Any]:
    a07, instalar, abrir = aberta
    copiados: list[str] = []
    monkeypatch.setattr(area_de_transferencia, "_A_DA_MOLDURA", [])
    area_de_transferencia.receber(lambda t: copiados.append(t) is None)
    declarada = acao or COPIAR
    instalar(acoes=[dict(declarada)])  # (noqa-acento)
    ponte = _Ponte({**VIVO, "acoes": {declarada["id"]: texto}})  # (noqa-acento)
    html = "".join(str(v) for v in abrir(ponte)["blocos"].values())
    recusa: Any = None
    try:
        a07.copiar_da_modificacao(contexto, {"v": f"toque:{declarada['id']}"}, ponte)
    except RuntimeError as exc:
        recusa = str(exc)
    return copiados, ponte, html, recusa


@pytest.mark.parametrize("texto", [
    "echo oi\nrm -rf ~", "ctl-1\r", "a\tb", "\x1b[31mctl", "ctl-\u202eexe", "ctl\u200b1",
    "ctl-1\n", "ctl-1\u2028rm -rf ~", "ctl\u20291", "ctl\ud800", "\ue000ctl", "ctl\u0378"])
def test_o_texto_com_controle_ou_formato_se_recusa_na_tela_e_no_gesto(
        janela: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch, texto: str) -> None:  # noqa: F811
    copiados, ponte, html, recusa = _clique(janela, ctx, monkeypatch, texto)
    assert copiados == [] and recusa and "caractere" in recusa, (texto, recusa)
    assert f'data-gesto="{exp.GESTO_DE_COPIAR}"' not in html, "a tela ofereceu o clique"
    assert [m for m, _p in ponte.chamadas if m == "mods.acao"] == []


@pytest.mark.parametrize("texto", ["ctl\u00a01", "Joa\u0303o", "P1 · cabo"])
def test_o_espaco_duro_e_o_acento_combinado_se_copiam(texto: str) -> None:
    """O que se vê e se cola igual passa: o espaço duro e a letra com o acento combinado."""
    declaradas = (exp.AcaoDaJanela("copiar_p1", "Copiar", pedida=True, copia=True),)
    estado = {"acoes": {"copiar_p1": texto}}  # (noqa-acento)
    assert exp.copia_da_acao(declaradas, estado, "copiar_p1") == (texto, "")


def test_o_texto_maior_que_o_teto_se_recusa_e_o_do_teto_se_copia(
        janela: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    copiados, _ponte, html, recusa = _clique(janela, ctx, monkeypatch,
                                             "a" * (exp.TETO_DO_COPIAR + 1))
    assert copiados == [] and recusa and "longo" in recusa
    assert f'data-gesto="{exp.GESTO_DE_COPIAR}"' not in html
    no_teto = "a" * exp.TETO_DO_COPIAR
    texto, recusa = exp.copia_da_acao(
        (exp.AcaoDaJanela("copiar_p1", "Copiar", pedida=True, copia=True),),
        {"acoes": {"copiar_p1": no_teto}}, "copiar_p1")  # (noqa-acento)
    assert (texto, recusa) == (no_teto, "")


def test_a_acao_sem_copia_no_manifesto_nao_copia_pelo_gesto(
        janela: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    sem_copia = {k: v for k, v in COPIAR.items() if k != "copia"}
    copiados, ponte, html, recusa = _clique(janela, ctx, monkeypatch, TEXTO, sem_copia)
    assert f'data-gesto="{exp.GESTO_DE_COPIAR}"' not in html
    assert copiados == [] and recusa == "Esta ação não copia."
    assert [m for m, _p in ponte.chamadas if m == "mods.acao"] == []
