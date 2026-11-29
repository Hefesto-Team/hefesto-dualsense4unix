"""A troca de id diz quem saiu e deixa voltar a versão.

A sprint é a A-TROCA-DE-ID-DIZ-QUEM-SAIU-E-DEIXA-VOLTAR-A-VERSAO-01. Duas versões FALSAS da mesma
extensão, de ids diferentes e o mesmo nome visível, num lar de mentira no ``tmp_path``: a nova
declara ``substitui`` e ``leva_dados``, a de antes não conhece nenhuma das duas. O instalador é o de
verdade.

D-2911-A-VOLTA-DE-VERSAO-PELO-MESMO-ENDERECO-LEVA-OS-DADOS-DE-VOLTA: a versão de antes, instalada
do mesmo endereço da que a substitui, toma o lugar da substituta, e os arquivos que a que sai
declara no ``leva_dados`` voltam pelo mesmo caminho ao contrário.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas, md5 conferido):

- o nome repetido que não cai para o id reprova
  ``test_a_frase_nomeia_pelo_id_quando_o_nome_e_igual``;
- o endereço de outro lugar aceito como volta reprova
  ``test_a_versao_de_outro_endereco_segue_recusada_e_a_substituta_fica``;
- a volta que não manda a substituta embora reprova
  ``test_voltar_para_a_versao_de_antes_passa_e_leva_os_dados_de_volta``;
- a passagem dos nomes da que sai arrancada reprova o mesmo teste e
  ``test_ir_e_voltar_deixa_os_dados_como_estavam``;
- a volta sem a herança das escolhas reprova ``test_a_volta_leva_as_escolhas_que_a_antiga_aceita``.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.mods import instalador, opcoes
from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, Lugares

DE_ANTES = "ponte-velha"
DE_AGORA = "ponte-unica"
NOME = "Ponte"
DADOS = ("tetos.json", "cert")


@pytest.fixture
def lg(tmp_path: Path) -> Lugares:
    return Lugares(codigo=tmp_path / "codigo",  # (noqa-acento)
                   dados=tmp_path / "dados",
                   registro=tmp_path / "mods.json",
                   estado=tmp_path / "estado.json")


def _escrever(pasta: Path, mod_id: str, versao: str, **mais: Any) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "mod.py").write_text("import time\nwhile True:\n    time.sleep(1)\n", encoding="utf-8")
    manifesto: dict[str, Any] = {
        "id": mod_id, "nome": NOME, "versao": versao,  # (noqa-acento)
        "api": ">=2,<3", "licenca": "MIT", "tipos": ["processo"],
        "processo": {"executar": ["python3", "mod.py"]},
        "permissoes": [], "opcoes": [  # (noqa-acento)
            {"id": "porta", "rotulo": "porta", "tipo": "numero", "padrao": 20010}],  # (noqa-acento)
        **mais,
    }
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    return pasta


def _a_de_antes(pasta: Path) -> Path:
    return _escrever(pasta, DE_ANTES, "1.0.0")


def _a_de_agora(pasta: Path) -> Path:
    return _escrever(pasta, DE_AGORA, "2.0.0", substitui=[DE_ANTES], leva_dados=list(DADOS))


def _dados_de(lg: Lugares, mod_id: str) -> None:
    pasta = lg.dados / mod_id
    (pasta / "cert").mkdir(parents=True, exist_ok=True)
    (pasta / "tetos.json").write_text('{"a": 0.5}', encoding="utf-8")
    (pasta / "cert" / "chave.pem").write_text("chave", encoding="utf-8")
    (pasta / "so-da-ida.json").write_text("{}", encoding="utf-8")


def _trocar_de_id(lg: Lugares, fonte: Path) -> None:
    instalador.instalar(str(_a_de_antes(fonte)), lugares=lg)
    _dados_de(lg, DE_ANTES)
    opcoes.guardar(instalador.manifesto_instalado(DE_ANTES, lugares=lg), "porta", 21000, lg)
    instalador.instalar(str(_a_de_agora(fonte)), lugares=lg)


def test_a_frase_nomeia_pelo_id_quando_o_nome_e_igual(lg: Lugares, tmp_path: Path) -> None:
    """D-2911-A-VOLTA-DE-VERSAO-PELO-MESMO-ENDERECO-LEVA-OS-DADOS-DE-VOLTA: de outro endereço, a
    recusa não diz «Ponte» está substituída por «Ponte»."""
    instalador.instalar(str(_a_de_agora(tmp_path / "um")), lugares=lg)
    with pytest.raises(InstalacaoRecusadaError) as recusa:
        instalador.instalar(str(_a_de_antes(tmp_path / "outro" / "lugar")), lugares=lg)
    assert recusa.value.frase == (
        f"«{DE_ANTES}» está substituída por «{DE_AGORA}», que já está instalada.")


def test_a_versao_de_outro_endereco_segue_recusada_e_a_substituta_fica(
        lg: Lugares, tmp_path: Path) -> None:
    """D-2911-A-VOLTA-DE-VERSAO-PELO-MESMO-ENDERECO-LEVA-OS-DADOS-DE-VOLTA: só o mesmo endereço
    volta; a recusa deixa registro e código como estavam."""
    instalador.instalar(str(_a_de_agora(tmp_path / "um")), lugares=lg)
    antes = instalador.ler_registro(lg.registro)[DE_AGORA].model_dump()
    with pytest.raises(InstalacaoRecusadaError):
        instalador.instalar(str(_a_de_antes(tmp_path / "um-irmao")), lugares=lg)
    registro = instalador.ler_registro(lg.registro)
    assert set(registro) == {DE_AGORA}
    assert registro[DE_AGORA].model_dump() == antes
    assert not (lg.codigo / DE_ANTES).exists()


def test_voltar_para_a_versao_de_antes_passa_e_leva_os_dados_de_volta(
        lg: Lugares, tmp_path: Path) -> None:
    """D-2911-A-VOLTA-DE-VERSAO-PELO-MESMO-ENDERECO-LEVA-OS-DADOS-DE-VOLTA: a pasta que trouxe a
    versão nova volta à de antes; a de agora sai e leva os dados declarados ao id de antes."""
    fonte = tmp_path / "fonte"
    _trocar_de_id(lg, fonte)
    assert set(instalador.ler_registro(lg.registro)) == {DE_AGORA}
    (lg.dados / DE_AGORA / "novo-so-da-volta.json").write_text("{}", encoding="utf-8")
    feito = instalador.instalar(str(_a_de_antes(fonte)), lugares=lg)
    assert feito.entrada.id == DE_ANTES and feito.entrada.versao == "1.0.0"
    registro = instalador.ler_registro(lg.registro)
    assert set(registro) == {DE_ANTES}
    assert not (lg.codigo / DE_AGORA).exists() and not (lg.dados / DE_AGORA).exists()
    assert (lg.dados / DE_ANTES / "tetos.json").read_text(encoding="utf-8") == '{"a": 0.5}'
    assert (lg.dados / DE_ANTES / "cert" / "chave.pem").read_text(encoding="utf-8") == "chave"
    assert not (lg.dados / DE_ANTES / "novo-so-da-volta.json").exists(), "só o que foi declarado"


def test_ir_e_voltar_deixa_os_dados_como_estavam(lg: Lugares, tmp_path: Path) -> None:
    """D-2911-A-VOLTA-DE-VERSAO-PELO-MESMO-ENDERECO-LEVA-OS-DADOS-DE-VOLTA: a ida, a volta e a
    ida de novo não perdem o que o `leva_dados` cobre, e a de antes volta a ser a que se instala."""
    fonte = tmp_path / "fonte"
    _trocar_de_id(lg, fonte)
    instalador.instalar(str(_a_de_antes(fonte)), lugares=lg)
    instalador.instalar(str(_a_de_agora(fonte)), lugares=lg)
    assert set(instalador.ler_registro(lg.registro)) == {DE_AGORA}
    assert (lg.dados / DE_AGORA / "tetos.json").read_text(encoding="utf-8") == '{"a": 0.5}'
    assert (lg.dados / DE_AGORA / "cert" / "chave.pem").is_file()


def test_a_volta_leva_as_escolhas_que_a_antiga_aceita(lg: Lugares, tmp_path: Path) -> None:
    """D-2911-A-VOLTA-DE-VERSAO-PELO-MESMO-ENDERECO-LEVA-OS-DADOS-DE-VOLTA: a escolha da de agora
    que a de antes também tem não se perde na volta."""
    fonte = tmp_path / "fonte"
    _trocar_de_id(lg, fonte)
    opcoes.guardar(instalador.manifesto_instalado(DE_AGORA, lugares=lg), "porta", 22000, lg)
    instalador.instalar(str(_a_de_antes(fonte)), lugares=lg)
    manifesto = instalador.manifesto_instalado(DE_ANTES, lugares=lg)
    assert opcoes.ler(manifesto, lg)["porta"] == 22000
