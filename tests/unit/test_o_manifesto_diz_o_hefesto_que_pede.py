"""O manifesto diz o Hefesto que pede.

Sprint O-MANIFESTO-DIZ-O-HEFESTO-QUE-PEDE-01. Decisão D-2911-O-MANIFESTO-DIZ-O-HEFESTO-QUE-PEDE.

Medido em 06/11/2026: ``API_DAS_MODIFICACOES = 2`` não subiu em 39 commits do manifesto, que recusa
campo novo (``extra="forbid"``). A extensão feita para um Hefesto mais novo passava na faixa
``>=2,<3`` e reprovava com a frase de programador, «tem o campo X, que este Hefesto não conhece».
A cura: o campo ``hefesto`` (versão mínima), lido ANTES de validar os outros campos; o Hefesto mais
velho recusa com a frase do produto (o nome e ``pede o Hefesto X ou mais novo``), a mesma na linha
de comando e na tela, e só essa extensão: as outras seguem como estão. Sem o ``hefesto``, vale o
de antes.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- o ``_recusar_o_hefesto_velho`` chamado depois do ``model_validate`` reprova
  ``test_a_versao_se_le_antes_dos_campos_e_a_frase_e_a_do_produto``;
- o ``>=`` virado em ``>`` na ``hefesto_aceita`` reprova
  ``test_a_versao_igual_ou_mais_velha_passa``;
- o ``if exigir_api:`` tirado do ``ler_manifesto`` reprova
  ``test_quem_so_le_a_extensao_instalada_nao_e_barrado_pela_versao``;
- o ``@field_validator("hefesto")`` tirado reprova ``test_versao_ilegivel_diz_o_campo``.
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

import pytest

from hefesto_dualsense4unix.mods import manifesto as mf
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    _a07,
    _fonte,
    _Ponte,
    ctx,
    lar,
)

_RAIZ = pathlib.Path(__file__).resolve().parents[2]


def _pasta(tmp_path: pathlib.Path, extra: dict[str, Any], nome: str = "pasta") -> pathlib.Path:
    pasta = tmp_path / nome
    pasta.mkdir(exist_ok=True)
    base = {"id": "toque", "nome": "Toque", "versao": "0.1", "api": ">=1,<3",  # (noqa-acento)
            "licenca": "MIT", "tipos": ["tema"], "tema": {}}
    (pasta / mf.NOME_DO_MANIFESTO).write_text(json.dumps({**base, **extra}), encoding="utf-8")
    return pasta


def test_a_versao_se_le_antes_dos_campos_e_a_frase_e_a_do_produto(tmp_path) -> None:
    """D-2911-O-MANIFESTO-DIZ-O-HEFESTO-QUE-PEDE."""
    pasta = _pasta(tmp_path, {"hefesto": "99.0.1", "campo_do_futuro": {"x": 1}})
    with pytest.raises(mf.ManifestoRecusadoError) as recusa:
        mf.ler_manifesto(pasta)
    assert recusa.value.frase == "«Toque» pede o Hefesto 99.0.1 ou mais novo."
    assert "campo" not in recusa.value.frase


def test_sem_o_hefesto_vale_a_frase_de_hoje(tmp_path) -> None:
    pasta = _pasta(tmp_path, {"campo_do_futuro": {"x": 1}})
    with pytest.raises(mf.ManifestoRecusadoError) as recusa:
        mf.ler_manifesto(pasta)
    assert "campo_do_futuro" in recusa.value.frase and "pede o Hefesto" not in recusa.value.frase


def test_a_versao_igual_ou_mais_velha_passa(tmp_path) -> None:
    atual = mf.versao_do_hefesto()
    assert mf.hefesto_aceita(atual) and mf.hefesto_aceita("0.1")
    assert mf.hefesto_aceita("0.9.5.4", "0.9.5.4")
    assert not mf.hefesto_aceita("0.9.5.5", "0.9.5.4") and not mf.hefesto_aceita("1", "0.9.5.4")
    assert mf.hefesto_aceita("0.9.5", "0.9.5.0") and mf.hefesto_aceita("0.10", "0.10.0.0")
    assert not mf.hefesto_aceita("0.10", "0.9.99"), "0.10 é maior que 0.9.99, não menor"
    assert mf.ler_manifesto(_pasta(tmp_path, {"hefesto": atual})).hefesto == atual


def test_versao_ilegivel_diz_o_campo(tmp_path) -> None:
    for ruim in ("abc", "1.x", "", "1..2", "1.2.3.4.5"):
        with pytest.raises(mf.ManifestoRecusadoError) as recusa:
            mf.ler_manifesto(_pasta(tmp_path, {"hefesto": ruim}))
        assert "«hefesto»" in recusa.value.frase, (ruim, recusa.value.frase)


def test_o_nome_da_frase_e_de_uma_linha_e_tem_teto(tmp_path) -> None:
    pasta = _pasta(tmp_path, {"hefesto": "99.0", "nome": "Um\nnome  " + "x" * 200})
    with pytest.raises(mf.ManifestoRecusadoError) as recusa:
        mf.ler_manifesto(pasta)
    assert "\n" not in recusa.value.frase and len(recusa.value.frase) < 120
    sem_nome = _pasta(tmp_path, {"hefesto": "99.0", "nome": 7}, "sem")
    with pytest.raises(mf.ManifestoRecusadoError) as recusa2:
        mf.ler_manifesto(sem_nome)
    assert recusa2.value.frase == "«A extensão» pede o Hefesto 99.0 ou mais novo."


def test_quem_so_le_a_extensao_instalada_nao_e_barrado_pela_versao(tmp_path) -> None:
    """A lista de instaladas e o desinstalar leem com ``exigir_api=False``: a extensão que passou a
    pedir mais do que este Hefesto tem continua aparecendo, e a pessoa pode removê-la."""
    pasta = _pasta(tmp_path, {"hefesto": "99.0.1"})
    assert mf.ler_manifesto(pasta, exigir_api=False).hefesto == "99.0.1"


def test_instalar_a_que_pede_mais_recusa_com_a_frase_e_nao_grava(lar, ctx, tmp_path) -> None:  # noqa: F811
    from hefesto_dualsense4unix.mods.instalador import ler_registro

    a07 = _a07()
    pasta = _fonte(tmp_path, "nova", nome="Nova")
    manifesto = json.loads((pasta / mf.NOME_DO_MANIFESTO).read_text(encoding="utf-8"))
    (pasta / mf.NOME_DO_MANIFESTO).write_text(
        json.dumps({**manifesto, "hefesto": "99.0.1"}), encoding="utf-8")
    with pytest.raises(RuntimeError, match=r"«Nova» pede o Hefesto 99\.0\.1 ou mais novo"):
        a07.instalar_modificacao(ctx, {"forma": {"mod-endereco": str(pasta)}}, _Ponte())
    assert ler_registro(lar.registro) == {}, "a recusa gravou no registro"


def test_a_instalada_que_passou_a_pedir_mais_nao_liga_e_nao_derruba_as_outras(
        lar, ctx, tmp_path) -> None:  # noqa: F811
    """Mesa mista: a extensão recusada não para a que corre; a lista segue mostrando as duas."""
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        ler_registro,
        ligar,
    )

    a07 = _a07()
    for mod_id, nome in (("toque", "Toque"), ("luz", "Luz")):
        a07.instalar_modificacao(
            ctx, {"forma": {"mod-endereco": str(_fonte(tmp_path, mod_id, nome=nome))}}, _Ponte())
    ligar("luz", permissoes_vistas=(), lugares=lar)
    arquivo = lar.codigo / "toque" / mf.NOME_DO_MANIFESTO
    manifesto = json.loads(arquivo.read_text(encoding="utf-8"))
    arquivo.write_text(json.dumps({**manifesto, "hefesto": "99.0.1"}), encoding="utf-8")
    with pytest.raises(InstalacaoRecusadaError, match=r"«Toque» pede o Hefesto 99\.0\.1"):
        ligar("toque", permissoes_vistas=(), lugares=lar)
    registro = ler_registro(lar.registro)
    assert registro["luz"].ligada and not registro["toque"].ligada
    a07.REGISTRO.esquecer()
    assert {i.entrada.id for i in a07._ler_as_instaladas()} == {"toque", "luz"}


def test_a_porta_documenta_o_campo() -> None:
    texto = (_RAIZ / "docs/protocol/porta-das-modificacoes.md").read_text(encoding="utf-8")
    assert "## O Hefesto que a extensão pede" in texto
    secao = texto.split("## O Hefesto que a extensão pede", 1)[1].split("\n## ", 1)[0]
    assert "`hefesto`" in secao and "ANTES de validar" in secao and "ou mais novo" in secao
