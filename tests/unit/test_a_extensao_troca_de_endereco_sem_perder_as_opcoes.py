"""A extensão troca de endereço sem perder as opções (29/11/2026).

A sprint A-EXTENSAO-TROCA-DE-ENDERECO-SEM-PERDER-AS-OPCOES-01. Instalar a mesma extensão de outro
endereço recusava («Já existe … instalada de …; remova antes»), e remover apaga os dados: migrar
de uma pasta para o git custava as opções, as permissões aceitas e o ``ligada_em``. Agora
``mod instalar --trocar-endereco`` é uma atualização: o que a pessoa escolheu fica; sem o gesto, a
recusa segue, com a frase do caminho. O instalador, o registro, as opções e a linha de comando são
os de verdade, num lar de mentira; só o ``git clone`` é dublê (a pasta de origem faz de clone).

MORDIDA: sem o ``and not trocar_o_endereco`` da recusa o teste «sem o gesto» reprova; sem a herança
de ``anterior`` no bloco de ``instalar`` reprovam as opções, as permissões e o ``ligada_em``; sem o
``endereco`` no ``Aceite`` a volta da versão que caiu deixa o endereço novo.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from hefesto_dualsense4unix.cli.cmd_mod import app
from hefesto_dualsense4unix.mods import instalador, opcoes
from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, Lugares

ID = "tema-que-muda"
FAIXA = {"tipo": "deslizante", "minimo": 0, "passo": 1, "maximo": 100}  # (noqa-acento)
OPCOES = [{**FAIXA, "id": "forca", "rotulo": "Força", "padrao": 60},  # (noqa-acento)
          {**FAIXA, "id": "tempo", "rotulo": "Tempo", "padrao": 0}]  # (noqa-acento)
MESAS = {
    "mista": ["hidraw:054c:0ce6", "hidraw:054c:0df2", "hidraw:054c:0ce6", "hidraw:054c:0df2"],
    "todos-no-cabo": ["hidraw:054c:0ce6"] * 4,
    "todos-no-radio": ["hidraw:054c:0df2"] * 4,
}


@pytest.fixture
def lg(tmp_path: Path) -> Lugares:
    return Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                   registro=tmp_path / "config" / "mods.json", estado=tmp_path / "estado.json")


def _fonte(raiz: Path, versao: str, **mais: Any) -> Path:
    corpo = {"id": ID, "nome": "Tema que muda", "versao": versao, "api": ">=2,<3",  # (noqa-acento)
             "licenca": "MIT", "tipos": ["tema"], "permissoes": ["tema"],  # (noqa-acento)
             "tema": {"botoes": "esquerda"}, "descricao": "Muda um detalhe.",  # (noqa-acento)
             "opcoes": OPCOES, **mais}  # (noqa-acento)
    pasta = raiz / "fontes" / f"{ID}-{versao}"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "hefesto-mod.json").write_text(json.dumps(corpo), encoding="utf-8")
    return pasta


def _ligada_de_uma_pasta(lg: Lugares, raiz: Path, aparelhos: list[str]) -> Path:
    antiga = _fonte(raiz, "1.0.0")
    instalador.instalar(str(antiga), lugares=lg)
    instalador.ligar(ID, permissoes_vistas=["tema"], lugares=lg)
    manifesto = instalador.manifesto_instalado(ID, lugares=lg)
    opcoes.guardar(manifesto, "forca", 77, lg)
    opcoes.guardar(manifesto, "tempo", 42, lg)

    def _aceitar(registro: dict[str, Any]) -> None:
        registro[ID].aparelhos_aceitos = list(aparelhos)

    instalador.mudar_o_registro(lg, _aceitar)
    return antiga


def _valores(lg: Lugares) -> dict[str, Any]:
    return dict(opcoes.ler(instalador.manifesto_instalado(ID, lugares=lg), lg))


@pytest.mark.parametrize("mesa", list(MESAS))
def test_sem_o_gesto_a_recusa_segue_e_diz_o_caminho(lg: Lugares, tmp_path: Path, mesa: str) -> None:
    antiga = _ligada_de_uma_pasta(lg, tmp_path, MESAS[mesa])
    nova = _fonte(tmp_path, "2.0.0")
    antes = instalador.ler_registro(lg.registro)[ID]
    with pytest.raises(InstalacaoRecusadaError) as recusa:
        instalador.instalar(str(nova), lugares=lg)
    assert str(antiga.resolve()) in recusa.value.frase
    assert "--trocar-endereco" in recusa.value.frase
    depois = instalador.ler_registro(lg.registro)[ID]
    assert depois == antes, "a recusa mexeu no registro"
    assert _valores(lg) == {"forca": 77, "tempo": 42}


@pytest.mark.parametrize("mesa", list(MESAS))
def test_com_o_gesto_as_opcoes_as_permissoes_e_o_ligada_em_ficam(
        lg: Lugares, tmp_path: Path, mesa: str) -> None:
    _ligada_de_uma_pasta(lg, tmp_path, MESAS[mesa])
    antes = instalador.ler_registro(lg.registro)[ID]
    nova = _fonte(tmp_path, "2.0.0")
    resultado = instalador.instalar(str(nova), lugares=lg, trocar_o_endereco=True)
    depois = instalador.ler_registro(lg.registro)[ID]
    assert resultado.entrada.endereco == str(nova.resolve()) == depois.endereco
    assert depois.versao == "2.0.0" and depois.ligada, "a troca desligou a extensão"
    assert depois.ligada_em and depois.ligada_em == antes.ligada_em
    assert depois.permissoes_aceitas == antes.permissoes_aceitas
    assert depois.aparelhos_aceitos == MESAS[mesa], "a mesa cheia perdeu aparelho aceito"
    assert _valores(lg) == {"forca": 77, "tempo": 42}


def test_o_aviso_novo_da_versao_do_outro_endereco_espera_o_sim(
        lg: Lugares, tmp_path: Path) -> None:
    _ligada_de_uma_pasta(lg, tmp_path, MESAS["mista"])
    nova = _fonte(tmp_path, "2.0.0", aviso="Esta versão pede atenção.")
    instalador.instalar(str(nova), lugares=lg, trocar_o_endereco=True)
    depois = instalador.ler_registro(lg.registro)[ID]
    assert depois.aviso_aceito == "", "o aviso novo entrou sem o sim"
    assert not depois.ligada and depois.espera_o_sim


def test_de_uma_pasta_para_o_git_com_o_gesto(
        lg: Lugares, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ligada_de_uma_pasta(lg, tmp_path, MESAS["mista"])
    antes = instalador.ler_registro(lg.registro)[ID]
    nova = _fonte(tmp_path, "2.0.0")
    endereco = "https://exemplo.invalido/dono/tema-que-muda"

    def clonar(origem: str, ref: str | None, destino: Path) -> str:
        shutil.copytree(nova, destino)
        return "c0ffee" * 6 + "c0ff"

    monkeypatch.setattr(instalador, "_clonar", clonar)
    with pytest.raises(InstalacaoRecusadaError):
        instalador.instalar(endereco, lugares=lg)
    resultado = instalador.instalar(endereco, lugares=lg, trocar_o_endereco=True)
    depois = instalador.ler_registro(lg.registro)[ID]
    assert resultado.entrada.endereco == endereco == depois.endereco
    assert depois.origem == "comunidade" and depois.commit.startswith("c0ffee")
    assert depois.ligada and depois.ligada_em == antes.ligada_em
    assert _valores(lg) == {"forca": 77, "tempo": 42}


def test_a_versao_que_cai_volta_com_o_endereco_de_antes(lg: Lugares, tmp_path: Path) -> None:
    antiga = _ligada_de_uma_pasta(lg, tmp_path, MESAS["mista"])
    nova = _fonte(tmp_path, "2.0.0")
    instalador.instalar(str(nova), lugares=lg, trocar_o_endereco=True)
    entrada = instalador.ler_registro(lg.registro)[ID]
    assert entrada.em_prova and entrada.endereco == str(nova.resolve())
    voltou = instalador.voltar_para_a_anterior(lg, ID, entrada.commit)
    assert voltou is not None and voltou.versao == "1.0.0"
    assert voltou.endereco == str(antiga.resolve()), "a volta deixou o endereço que caiu"
    assert instalador.ler_registro(lg.registro)[ID].endereco == str(antiga.resolve())


def test_o_registro_de_antes_sem_endereco_no_aceite_volta_como_sempre(
        lg: Lugares, tmp_path: Path) -> None:
    antiga = _ligada_de_uma_pasta(lg, tmp_path, MESAS["mista"])
    instalador.instalar(str(_fonte(tmp_path, "1.1.0")), lugares=lg, trocar_o_endereco=True)

    def _velho(registro: dict[str, Any]) -> None:
        registro[ID].aceite_anterior = instalador.Aceite(ref=None)

    instalador.mudar_o_registro(lg, _velho)
    entrada = instalador.ler_registro(lg.registro)[ID]
    instalador.voltar_para_a_anterior(lg, ID, entrada.commit)
    depois = instalador.ler_registro(lg.registro)[ID]
    assert depois.endereco and depois.origem == "local", "o aceite velho apagou o endereço"
    assert depois.endereco != str(antiga.resolve())


def test_a_linha_de_comando_troca_so_com_o_gesto(
        lg: Lugares, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    casa = tmp_path / "casa"
    for nome, valor in (("HOME", casa), ("XDG_CONFIG_HOME", casa / "c"),
                        ("XDG_DATA_HOME", casa / "d"), ("XDG_STATE_HOME", casa / "s"),
                        ("XDG_CACHE_HOME", casa / "k"), ("XDG_RUNTIME_DIR", casa / "r")):
        valor.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(nome, str(valor))
    lar = Lugares.do_xdg()
    instalador.instalar(str(_fonte(tmp_path, "1.0.0")), lugares=lar)
    nova = _fonte(tmp_path, "2.0.0")
    corredor = CliRunner()
    sem = corredor.invoke(app, ["instalar", str(nova)])
    assert sem.exit_code == 1 and "--trocar-endereco" in sem.output, sem.output
    com = corredor.invoke(app, ["instalar", str(nova), "--trocar-endereco"])
    assert com.exit_code == 0, com.output
    assert instalador.ler_registro(lar.registro)[ID].versao == "2.0.0"
