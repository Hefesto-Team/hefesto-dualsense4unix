"""O valor gravado de uma extensão se lê na janela depois da mudança de pasta
(O-VALOR-GRAVADO-DA-EXTENSAO-SE-LE-DEPOIS-DA-MUDANCA-DE-PASTA-01).

Medido em 28/11/2026: a suíte da extensão Pareado gravava ``opcoes.json`` em ``<dados>/<id>``, a
pasta de antes da mudança de 26/11, e ``opcoes.ler`` devolvia o padrão. O produto está certo: a
leitura olha ``<config>/mods/<id>`` e a mudança única leva o arquivo da pasta velha de cada
extensão REGISTRADA; a suíte da extensão não tinha registro, logo nada a levava. O que esta régua
guarda é o lado do produto: a extensão com processo e deslizante de passo 1 que já usava, com as
escolhas na pasta velha, lê o valor gravado (não o padrão) depois da mudança.

MORDIDA (28/11/2026, executada sobre a cura e devolvida): a mudança sem gravar o
``opcoes.json`` no destino (``arquivos[opcoes.NOME_DO_ARQUIVO]`` fora de
``_mudar_o_que_e_da_pessoa``) reprova ``test_o_valor_gravado_na_pasta_velha_segue_valendo``.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.mods import instalador, opcoes
from hefesto_dualsense4unix.mods.instalador import Lugares
from hefesto_dualsense4unix.mods.manifesto import Manifesto
from tests.unit.test_o_tema_por_escolha_importa_e_personaliza import _manifesto, _pasta

FAIXA = {"tipo": "deslizante", "minimo": 0, "passo": 1}  # (noqa-acento)
DESLIZANTES = [
    {**FAIXA, "id": "forca", "rotulo": "Força", "maximo": 100, "padrao": 60},  # (noqa-acento)
    {**FAIXA, "id": "tempo", "rotulo": "Tempo", "maximo": 300, "padrao": 0},  # (noqa-acento)
]
GRAVADO = {"forca": 65, "tempo": 120}


@pytest.fixture
def lg(tmp_path: Path) -> Lugares:
    return Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                   registro=tmp_path / "config" / "mods.json", estado=tmp_path / "estado.json")


def _instalada(lg: Lugares, tmp_path: Path) -> Manifesto:
    mais: dict[str, Any] = {"tipos": ["processo"], "permissoes": [],  # (noqa-acento)
                            "opcoes": DESLIZANTES,  # (noqa-acento)
                            "processo": {"executar": ["sh", "x.sh"]}}
    manifesto = _manifesto("com-faixa", **mais)
    manifesto.pop("tema")
    pasta = _pasta(tmp_path, manifesto)
    (pasta / "x.sh").write_text("exit 0\n", encoding="utf-8")
    resultado = instalador.instalar(str(pasta), lugares=lg)
    instalador.ligar(resultado.entrada.id, permissoes_vistas=resultado.manifesto.permissoes,
                     lugares=lg)
    return instalador.manifesto_instalado(resultado.entrada.id, lugares=lg)


def _na_pasta_velha(lg: Lugares, mod_id: str, valores: dict[str, Any]) -> None:
    """Uma instalação de antes da mudança: o arquivo em ``<dados>/<id>`` e a mudança por fazer."""
    shutil.rmtree(lg.da_pessoa, ignore_errors=True)
    pasta = lg.dados / mod_id
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "opcoes.json").write_text(json.dumps(valores), encoding="utf-8")


def test_o_passo_1_aceita_o_valor_gravado(lg: Lugares, tmp_path: Path) -> None:
    manifesto = _instalada(lg, tmp_path)
    assert {o.id: o.passo for o in manifesto.opcoes} == {"forca": 1, "tempo": 1}
    for opcao in manifesto.opcoes:
        assert opcoes.validar(opcao, GRAVADO[opcao.id]) == GRAVADO[opcao.id]


def test_o_valor_gravado_na_pasta_velha_segue_valendo(lg: Lugares, tmp_path: Path) -> None:
    manifesto = _instalada(lg, tmp_path)
    _na_pasta_velha(lg, manifesto.id, GRAVADO)
    assert opcoes.ler(manifesto, lg) == GRAVADO
    assert json.loads(opcoes.caminho(manifesto.id, lg).read_text(encoding="utf-8")) == GRAVADO


def test_a_leitura_olha_a_pasta_da_pessoa_e_o_que_so_esta_na_velha_sem_registro_fica(
        lg: Lugares) -> None:
    """Sem registro nada se leva: a pasta velha de uma extensão que ninguém instalou não vale."""
    pasta = lg.dados / "sem-registro"
    pasta.mkdir(parents=True)
    (pasta / "opcoes.json").write_text(json.dumps(GRAVADO), encoding="utf-8")
    assert not opcoes.caminho("sem-registro", lg).exists()
    assert opcoes._guardados("sem-registro", lg) == {}
