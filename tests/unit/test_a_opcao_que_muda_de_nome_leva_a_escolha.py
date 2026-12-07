"""A opção que muda de nome numa subida de versão da MESMA extensão leva a escolha de antes
(A-OPCAO-QUE-MUDA-DE-NOME-LEVA-A-ESCOLHA-NA-MESMA-EXTENSAO-01, 05/12/2026).

Uma extensão de mentira na 0.6.0 tem o ``tipo_do_l2``; a 0.6.1 o troca por um par por estilo que
declara ``herda`` da chave velha. A janela (``ler``), o valor por jogo (``do_jogo``), o ``guardar``
e a cópia que o processo da extensão lê passam a valer o valor antigo traduzido, e a chave velha
sai depois de herdada. A caixa monta o arquivo da pessoa só para leitura: quem herda é o núcleo.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.mods import instalador, opcoes
from hefesto_dualsense4unix.mods.instalador import Lugares
from hefesto_dualsense4unix.mods.manifesto import Manifesto

TIPOS = ["Vibração", "Resistência", "Arco", "Vibração por posição"]
ESTILOS = ("terror", "geral")
JOGO = "steam_app_9912410"


def _herda(lado: str, cru: bool = True) -> dict[str, dict[str, str | bool]]:
    return {lado: {json.dumps(t, ensure_ascii=not cru): t for t in TIPOS}}


def _manifesto(versao: str, com_herda: bool = True, cru: bool = True,
               mod_id: str = "gatilhos", **mais: Any) -> dict[str, Any]:
    if versao == "0.6.0":
        tipos = [{"id": "tipo_do_l2", "rotulo": "L2", "tipo": "escolha", "escolhas": TIPOS,
                  "padrao": TIPOS[0]}]  # (noqa-acento)
    else:
        tipos = [{"id": "estilo_do_gatilho", "rotulo": "Estilo", "tipo": "escolha",
                  "escolhas": ["Terror", "Geral"], "padrao": "Geral"}]  # (noqa-acento)
        tipos += [{"id": f"tipo_do_l2_{e}", "rotulo": "L2", "tipo": "escolha", "escolhas": TIPOS,
                   "padrao": TIPOS[0],  # (noqa-acento)
                   **({"herda": _herda("tipo_do_l2", cru)} if com_herda else {})}
                  for e in ESTILOS]
    return {"id": mod_id, "nome": f"Gatilhos {mod_id}", "versao": versao,  # (noqa-acento)
            "api": ">=1,<3", "licenca": "MIT", "tipos": ["processo"],
            "processo": {"executar": ["python3", "m.py"]}, "opcoes": tipos, **mais}  # (noqa-acento)


def _instalada(lg: Lugares, raiz: Path, manifesto: dict[str, Any]) -> Manifesto:
    pasta = raiz / "fontes" / manifesto["id"]
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "m.py").write_text("", encoding="utf-8")
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    return instalador.instalar(str(pasta), lugares=lg).manifesto


@pytest.fixture
def lg(tmp_path: Path) -> Lugares:
    return Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                   registro=tmp_path / "mods.json", estado=tmp_path / "estado.json")


def _da_pessoa(lg: Lugares) -> dict[str, Any]:
    return json.loads(opcoes.caminho("gatilhos", lg).read_text(encoding="utf-8"))


def _copia(lg: Lugares) -> dict[str, Any]:
    return json.loads(opcoes.copia_da_extensao("gatilhos", lg).read_text(encoding="utf-8"))


def _subida(lg: Lugares, tmp_path: Path, com_herda: bool = True) -> Manifesto:
    antiga = _instalada(lg, tmp_path, _manifesto("0.6.0"))
    opcoes.guardar(antiga, "tipo_do_l2", "Resistência", lg)
    opcoes.guardar(antiga, "tipo_do_l2", "Arco", lg, jogo=JOGO)
    return _instalada(lg, tmp_path, _manifesto("0.6.1", com_herda))


def test_a_janela_e_o_processo_leem_o_valor_de_antes_depois_da_subida(
        lg: Lugares, tmp_path: Path) -> None:
    nova = _subida(lg, tmp_path)
    assert nova.versao == "0.6.1"
    lidas = opcoes.ler(nova, lg)
    assert {lidas[f"tipo_do_l2_{e}"] for e in ESTILOS} == {"Resistência"}
    opcoes.deixar_a_copia("gatilhos", lg, jogo="", manifesto=nova)
    copia = _copia(lg)
    assert {copia[f"tipo_do_l2_{e}"] for e in ESTILOS} == {"Resistência"}
    assert "tipo_do_l2" not in copia
    assert {opcoes.do_jogo(nova, JOGO, lg)[f"tipo_do_l2_{e}"] for e in ESTILOS} == {"Arco"}


def test_o_primeiro_guardar_grava_o_herdado_no_nome_novo(lg: Lugares, tmp_path: Path) -> None:
    nova = _subida(lg, tmp_path)
    opcoes.guardar(nova, "estilo_do_gatilho", "Terror", lg)
    pessoa = _da_pessoa(lg)
    assert "tipo_do_l2" not in pessoa
    assert {pessoa[f"tipo_do_l2_{e}"] for e in ESTILOS} == {"Resistência"}
    assert _copia(lg)["tipo_do_l2_terror"] == "Resistência"
    opcoes.guardar(nova, "tipo_do_l2_geral", "Vibração por posição", lg, jogo=JOGO)
    assert opcoes.do_jogo(nova, JOGO, lg)["tipo_do_l2_terror"] == "Arco"


def test_o_valor_por_jogo_que_volta_ao_padrao_nao_herda_de_novo(
        lg: Lugares, tmp_path: Path) -> None:
    nova = _subida(lg, tmp_path)
    opcoes.ao_padrao(nova, "tipo_do_l2_terror", JOGO, lg)
    assert "tipo_do_l2_terror" not in opcoes.do_jogo(nova, JOGO, lg)
    assert opcoes.do_jogo(nova, JOGO, lg)["tipo_do_l2_geral"] == "Arco"


def test_sem_o_herda_a_opcao_nova_nasce_no_padrao(lg: Lugares, tmp_path: Path) -> None:
    nova = _subida(lg, tmp_path, com_herda=False)
    assert {opcoes.ler(nova, lg)[f"tipo_do_l2_{e}"] for e in ESTILOS} == {"Vibração"}


def test_o_valor_fora_do_mapa_e_a_opcao_ainda_declarada_nao_se_herdam(
        lg: Lugares, tmp_path: Path) -> None:
    antiga = _instalada(lg, tmp_path, _manifesto("0.6.0"))
    opcoes.guardar(antiga, "tipo_do_l2", "Resistência", lg)
    fora = _manifesto("0.6.1")
    for opcao in fora["opcoes"][1:]:  # (noqa-acento)
        opcao["herda"] = {"tipo_do_l2": {json.dumps("Galope"): "Arco"}}
    assert opcoes.ler(_instalada(lg, tmp_path, fora), lg)["tipo_do_l2_terror"] == "Vibração"
    declarada = _manifesto("0.6.1")
    declarada["opcoes"].append(_manifesto("0.6.0")["opcoes"][0])  # (noqa-acento)
    lidas = opcoes.ler(_instalada(lg, tmp_path, declarada), lg)
    assert (lidas["tipo_do_l2"], lidas["tipo_do_l2_terror"]) == ("Resistência", "Vibração")


@pytest.mark.parametrize("cru", [True, False], ids=["acento-cru", "acento-escapado"])
def test_o_mapa_com_o_acento_cru_ou_escapado_herda_na_subida_e_na_troca(
        lg: Lugares, tmp_path: Path, cru: bool) -> None:
    antiga = _instalada(lg, tmp_path, _manifesto("0.6.0"))
    opcoes.guardar(antiga, "tipo_do_l2", "Resistência", lg)
    subida = _instalada(lg, tmp_path, _manifesto("0.6.1", cru=cru))
    assert opcoes.ler(subida, lg)["tipo_do_l2_terror"] == "Resistência"
    velha = _instalada(lg, tmp_path, _manifesto("0.6.0", mod_id="gatilhos-velho"))
    instalador.ligar(velha.id, permissoes_vistas=velha.permissoes, lugares=lg)
    opcoes.guardar(velha, "tipo_do_l2", "Resistência", lg)
    nova = _instalada(lg, tmp_path, _manifesto("0.6.1", cru=cru, mod_id="gatilhos-novo",
                                               substitui=["gatilhos-velho"]))
    assert opcoes.ler(nova, lg)["tipo_do_l2_terror"] == "Resistência"
