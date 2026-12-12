from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from hefesto_dualsense4unix.cli import cmd_mod
from hefesto_dualsense4unix.mods import instalador, opcoes
from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, Lugares
from hefesto_dualsense4unix.mods.manifesto import ler_manifesto

DE_ANTES = "ponte-velha"
DE_AGORA = "ponte-unica"
NOME = "Ponte"
DADOS = ("tetos.json", "cert")
INTERFACE = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix" / "interface"


@pytest.fixture
def lg(tmp_path: Path) -> Lugares:
    return Lugares(codigo=tmp_path / "codigo",
                   dados=tmp_path / "dados",
                   registro=tmp_path / "mods.json",
                   estado=tmp_path / "estado.json")


def _escrever(pasta: Path, mod_id: str, versao: str, **mais: Any) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "mod.py").write_text("import time\nwhile True:\n    time.sleep(1)\n", encoding="utf-8")
    manifesto: dict[str, Any] = {
        "id": mod_id, "nome": NOME, "versao": versao,
        "api": ">=2,<3", "licenca": "MIT", "tipos": ["processo"],
        "processo": {"executar": ["python3", "mod.py"]},
        "permissoes": [], "opcoes": [
            {"id": "porta", "rotulo": "porta", "tipo": "numero", "padrao": 20010}],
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
    instalador.instalar(str(_a_de_agora(tmp_path / "um")), lugares=lg)
    with pytest.raises(InstalacaoRecusadaError) as recusa:
        instalador.instalar(str(_a_de_antes(tmp_path / "outro" / "lugar")), lugares=lg)
    assert recusa.value.frase == (
        f"«{DE_ANTES}» está substituída por «{DE_AGORA}», que já está instalada.")


def test_a_versao_de_outro_endereco_segue_recusada_e_a_substituta_fica(
        lg: Lugares, tmp_path: Path) -> None:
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
    fonte = tmp_path / "fonte"
    _trocar_de_id(lg, fonte)
    instalador.instalar(str(_a_de_antes(fonte)), lugares=lg)
    instalador.instalar(str(_a_de_agora(fonte)), lugares=lg)
    assert set(instalador.ler_registro(lg.registro)) == {DE_AGORA}
    assert (lg.dados / DE_AGORA / "tetos.json").read_text(encoding="utf-8") == '{"a": 0.5}'
    assert (lg.dados / DE_AGORA / "cert" / "chave.pem").is_file()


def test_a_volta_leva_as_escolhas_que_a_antiga_aceita(lg: Lugares, tmp_path: Path) -> None:
    fonte = tmp_path / "fonte"
    _trocar_de_id(lg, fonte)
    opcoes.guardar(instalador.manifesto_instalado(DE_AGORA, lugares=lg), "porta", 22000, lg)
    instalador.instalar(str(_a_de_antes(fonte)), lugares=lg)
    manifesto = instalador.manifesto_instalado(DE_ANTES, lugares=lg)
    assert opcoes.ler(manifesto, lg)["porta"] == 22000


@pytest.fixture
def no_xdg(lg: Lugares, monkeypatch: pytest.MonkeyPatch) -> Lugares:
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lg))
    return lg


@pytest.fixture
def a07(no_xdg: Lugares, monkeypatch: pytest.MonkeyPatch) -> Any:
    sys.path.insert(0, str(INTERFACE))
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores

    monkeypatch.setattr(a07_lancadores.VIGIA, "_disparar", lambda: None)
    a07_lancadores.REGISTRO.esquecer()
    a07_lancadores._MEXIDA.limpar()
    yield a07_lancadores
    a07_lancadores.REGISTRO.esquecer()
    a07_lancadores._MEXIDA.limpar()


def test_a_frase_de_quem_saiu_cita_pelo_id_quando_o_nome_e_igual() -> None:
    assert cmd_mod.frase_das_substituidas([DE_ANTES], {DE_ANTES: NOME}, NOME) == (
        f"Saiu a «{DE_ANTES}».")
    assert cmd_mod.frase_das_substituidas([DE_ANTES], {DE_ANTES: "Ponte velha"}, NOME) == (
        "Saiu a «Ponte velha».")


def test_a_aba_diz_o_id_de_quem_saiu_ao_atualizar_com_troca_de_id(
        a07: Any, lg: Lugares, tmp_path: Path) -> None:
    fonte = tmp_path / "fonte"
    instalador.instalar(str(_a_de_antes(fonte)), lugares=lg)
    _a_de_agora(fonte)
    recado = a07._mexer_na_modificacao(DE_ANTES, "atualizar")
    assert recado == f"{NOME} atualizada para a versão 2.0.0. Saiu a {DE_ANTES}."
    assert set(instalador.ler_registro(lg.registro)) == {DE_AGORA}


def test_a_aba_diz_o_id_de_quem_saiu_ao_instalar_com_troca_de_id(
        a07: Any, lg: Lugares, tmp_path: Path) -> None:
    fonte = tmp_path / "fonte"
    _trocar_de_id(lg, fonte)
    recado = a07._instalar_a_modificacao(str(_a_de_antes(fonte)))
    assert recado == f"{NOME} instalada. Saiu a {DE_AGORA}. Ligue-a na chave quando quiser."


def test_a_linha_de_comando_diz_o_id_de_quem_saiu_ao_atualizar(
        no_xdg: Lugares, tmp_path: Path) -> None:
    fonte = tmp_path / "fonte"
    instalador.instalar(str(_a_de_antes(fonte)), lugares=no_xdg)
    _a_de_agora(fonte)
    saiu = CliRunner().invoke(cmd_mod.app, ["atualizar", DE_ANTES])
    assert saiu.exit_code == 0, saiu.output
    assert f"Saiu a «{DE_ANTES}»." in saiu.output


def _publicar(repo: Path, escrever: Any, tag: str) -> None:
    from tests.unit.apoio_as_modificacoes_rodam_fora_do_daemon import _git

    escrever(repo)
    if not (repo / ".git").exists():
        _git(repo, "init", "-q", "-b", "principal")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", tag)
    _git(repo, "tag", tag)


def test_pelo_git_a_tag_de_antes_do_mesmo_endereco_volta_e_a_de_outro_segue_recusada(
        lg: Lugares, tmp_path: Path) -> None:
    repo, irmao = tmp_path / "remoto" / "ponte", tmp_path / "outro" / "ponte"
    _publicar(repo, _a_de_antes, "v1")
    _publicar(irmao, _a_de_antes, "v1")
    instalador.instalar(f"file://{repo}", lugares=lg)
    _dados_de(lg, DE_ANTES)
    _publicar(repo, _a_de_agora, "v2")
    instalador.atualizar(DE_ANTES, lugares=lg)
    assert set(instalador.ler_registro(lg.registro)) == {DE_AGORA}
    with pytest.raises(InstalacaoRecusadaError) as recusa:
        instalador.instalar(f"file://{irmao}", ref="v1", lugares=lg)
    assert recusa.value.frase == (
        f"«{DE_ANTES}» está substituída por «{DE_AGORA}», que já está instalada.")
    feito = instalador.instalar(f"file://{repo}/", ref="v1", lugares=lg)
    assert feito.entrada.id == DE_ANTES and feito.substituidas == [DE_AGORA]
    assert set(instalador.ler_registro(lg.registro)) == {DE_ANTES}
    assert (lg.dados / DE_ANTES / "tetos.json").read_text(encoding="utf-8") == '{"a": 0.5}'


def test_a_pasta_que_so_difere_na_caixa_nao_e_a_mesma(lg: Lugares, tmp_path: Path) -> None:
    instalador.instalar(str(_a_de_agora(tmp_path / "Fonte")), lugares=lg)
    with pytest.raises(InstalacaoRecusadaError):
        instalador.instalar(str(_a_de_antes(tmp_path / "fonte")), lugares=lg)
    assert set(instalador.ler_registro(lg.registro)) == {DE_AGORA}


def test_a_espera_da_troca_de_id_cita_pelo_id_a_que_vai_sair(lg: Lugares, tmp_path: Path) -> None:
    instalador.instalar(str(_a_de_antes(tmp_path / "fonte")), lugares=lg)
    nova = ler_manifesto(_a_de_agora(tmp_path / "nova"))
    registro = instalador.ler_registro(lg.registro)
    assert instalador._quem_toma_o_lugar(registro, nova, [DE_ANTES]) == (
        f"A versão 2.0.0 toma o lugar de «{DE_ANTES}».")
