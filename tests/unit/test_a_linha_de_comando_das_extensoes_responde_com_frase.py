"""A linha de comando das extensões responde com frase (29/11/2026).

A sprint A-LINHA-DE-COMANDO-DAS-EXTENSOES-RESPONDE-COM-FRASE-01. Dois caminhos do ``mod`` acabavam
em traceback: o nome «Tema [/b]» instalava e saía com ``MarkupError`` (a marcação do rich ligada
sobre texto de terceiro), e a pasta sem ``hefesto-mod.json``, ou com um arquivo sem leitura,
copiava tudo antes da recusa ou saía com ``shutil.Error`` cru. Aqui, com o ``CliRunner``, o
instalador, o registro e o manifesto de verdade num lar de mentira:

1. ``mod instalar``, ``permissões``, ``ligar``, ``desligar``, ``listar`` e ``remover`` com
   «Tema [/b]» saem com código 0 e o nome literal;
2. o manifesto com ``ESC c``, quebra de linha ou separador de linha em nome, descrição, aviso,
   rótulo ou termo do preparo recusa com frase;
3. a pasta sem manifesto recusa com o ``copytree`` contado em zero;
4. a pasta com arquivo de modo 000 recusa com frase, sem sobra da cópia;
5. a recusa e a linha do diário de terceiro saem sem marcação nem controle.

MORDIDA: sem o ``escape`` do ``_t`` volta o ``MarkupError``; sem a leitura do manifesto antes do
``_copiar_a_pasta`` o contador de ``copytree`` vai a 1; sem o ``except shutil.Error`` sai o
traceback; sem o ``Texto`` do manifesto o ``ESC c`` entra.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from hefesto_dualsense4unix.cli.cmd_mod import app
from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, Lugares
from hefesto_dualsense4unix.mods.manifesto import ManifestoRecusadoError, ler_manifesto

NOME = "Tema [/b]"
ID = "tema-de-colchete"


@pytest.fixture
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Lugares:
    casa = tmp_path / "casa"
    for nome, valor in (("HOME", casa), ("XDG_CONFIG_HOME", casa / "c"),
                        ("XDG_DATA_HOME", casa / "d"), ("XDG_STATE_HOME", casa / "s"),
                        ("XDG_CACHE_HOME", casa / "k"), ("XDG_RUNTIME_DIR", casa / "r")):
        valor.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(nome, str(valor))
    return Lugares.do_xdg()


def _fonte(raiz: Path, nome: str = NOME, **mais: Any) -> Path:
    corpo = {"id": ID, "nome": nome, "versao": "1.0.0", "api": ">=2,<3",  # (noqa-acento)
             "licenca": "MIT", "tipos": ["tema"], "permissoes": ["tema"],  # (noqa-acento)
             "tema": {"botoes": "esquerda"}, "descricao": "Muda um detalhe.",  # (noqa-acento)
             "opcoes": [], **mais}  # (noqa-acento)
    pasta = raiz / "fonte"
    shutil.rmtree(pasta, ignore_errors=True)
    pasta.mkdir(parents=True)
    (pasta / "hefesto-mod.json").write_text(json.dumps(corpo), encoding="utf-8")
    return pasta


def _rodar(*args: str) -> Any:
    return CliRunner().invoke(app, list(args))


def _sem_traceback(resultado: Any) -> None:
    assert resultado.exception is None or isinstance(resultado.exception, SystemExit), (
        resultado.output, repr(resultado.exception))


def test_o_nome_com_colchete_instala_e_sai_com_o_nome_literal(
        lar: Lugares, tmp_path: Path) -> None:
    resultado = _rodar("instalar", str(_fonte(tmp_path)))
    _sem_traceback(resultado)
    assert resultado.exit_code == 0, resultado.output
    assert f"«{NOME}» 1.0.0 instalada" in resultado.output


def test_cada_comando_do_ciclo_diz_o_nome_literal(lar: Lugares, tmp_path: Path) -> None:
    assert _rodar("instalar", str(_fonte(tmp_path))).exit_code == 0
    for args, esperado in (
        (("permissoes", ID), f"«{NOME}» pede:"),  # (noqa-acento)
        (("ligar", ID, "--sim"), f"«{NOME}» ligada."),
        (("desligar", ID), f"«{NOME}» desligada."),
        (("sem-caixa", ID), f"«{NOME}» roda sem caixa"),
        (("remover", ID), f"«{ID}» removida"),
    ):
        resultado = _rodar(*args)
        _sem_traceback(resultado)
        assert resultado.exit_code == 0, (args, resultado.output)
        assert esperado in resultado.output.replace("\n", " "), (args, resultado.output)


def test_o_aviso_de_terceiro_com_marcacao_sai_literal(lar: Lugares, tmp_path: Path) -> None:
    fonte = _fonte(tmp_path, aviso="Cuidado [bold red]com isto[/bold red] e [/b].")
    resultado = _rodar("instalar", str(fonte), "--sim")
    _sem_traceback(resultado)
    assert resultado.exit_code == 0, resultado.output
    assert "Cuidado [bold red]com isto[/bold red] e [/b]." in resultado.output.replace("\n", " ")


def test_o_nome_com_emoji_de_dois_pontos_sai_literal(lar: Lugares, tmp_path: Path) -> None:
    resultado = _rodar("instalar", str(_fonte(tmp_path, nome="Tema :smile: pronto")))
    assert resultado.exit_code == 0 and "Tema :smile: pronto" in resultado.output


@pytest.mark.parametrize(
    "onde", ["nome", "descricao", "aviso", "rotulo", "preparar"])  # (noqa-acento)
@pytest.mark.parametrize(
    "controle", ["\x1bc", "\x1bM", "a\nb", "a" + chr(0x2028) + "b", "a\x07b"])
def test_o_manifesto_recusa_caractere_de_controle(
        tmp_path: Path, onde: str, controle: str) -> None:
    texto = f"Tema {controle}"
    mais: dict[str, Any] = {}
    nome = NOME
    if onde == "nome":
        nome = texto
    elif onde == "rotulo":
        mais["opcoes"] = [  # (noqa-acento)
            {"id": "x", "rotulo": texto, "tipo": "ligado", "padrao": False}]  # (noqa-acento)
    elif onde == "preparar":
        mais.update(tipos=["tema", "processo"], processo={"executar": ["sh", "x.sh"]},
                    preparar=["sh", f"p{controle}.sh"])
    else:
        mais[onde] = texto
    pasta = _fonte(tmp_path, nome, **mais)
    with pytest.raises(ManifestoRecusadoError) as recusa:
        ler_manifesto(pasta)
    assert "controle" in recusa.value.frase, recusa.value.frase


def test_a_frase_da_recusa_do_controle_aparece_na_linha_de_comando(
        lar: Lugares, tmp_path: Path) -> None:
    resultado = _rodar("instalar", str(_fonte(tmp_path, nome="Tema \x1bc")))
    assert resultado.exit_code == 1, resultado.output
    assert "controle" in resultado.output and "\x1b" not in resultado.output


def test_a_pasta_sem_manifesto_recusa_antes_de_copiar(
        lar: Lugares, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pasta = tmp_path / "vazia"
    pasta.mkdir()
    (pasta / "grande.bin").write_bytes(b"0" * 5_000_000)
    copias: list[Any] = []
    real = shutil.copytree

    def contar(*a: Any, **k: Any) -> Any:
        copias.append(a)
        return real(*a, **k)

    monkeypatch.setattr(shutil, "copytree", contar)
    with pytest.raises(InstalacaoRecusadaError) as recusa:
        instalador.instalar(str(pasta), lugares=lar)
    assert "hefesto-mod.json" in recusa.value.frase
    assert copias == [], "a pasta foi copiada antes de a recusa"
    resultado = _rodar("instalar", str(pasta))
    assert resultado.exit_code == 1 and "hefesto-mod.json" in resultado.output
    _sem_traceback(resultado)
    assert copias == []


@pytest.mark.skipif(os.geteuid() == 0, reason="o root lê arquivo de modo 000")
def test_a_pasta_com_arquivo_sem_leitura_recusa_com_frase_e_sem_sobra(
        lar: Lugares, tmp_path: Path) -> None:
    fonte = _fonte(tmp_path)
    fechado = fonte / "segredo [b].txt"
    fechado.write_text("x", encoding="utf-8")
    fechado.chmod(0)
    try:
        with pytest.raises(InstalacaoRecusadaError) as recusa:
            instalador.instalar(str(fonte), lugares=lar)
        assert "segredo" in recusa.value.frase and "Traceback" not in recusa.value.frase
        resultado = _rodar("instalar", str(fonte))
    finally:
        fechado.chmod(0o600)
    _sem_traceback(resultado)
    assert resultado.exit_code == 1 and "segredo [b].txt" in resultado.output, resultado.output
    assert not list(lar.codigo.glob(".baixando-*")), "a cópia pela metade ficou"
    assert instalador.ler_registro(lar.registro) == {}


def test_a_linha_do_diario_de_terceiro_no_listar_sai_literal(
        lar: Lugares, tmp_path: Path) -> None:
    assert _rodar("instalar", str(_fonte(tmp_path))).exit_code == 0
    lar.estado.parent.mkdir(parents=True, exist_ok=True)
    lar.estado.write_text(json.dumps({"mods": {ID: {
        "estado": "parou", "motivo": "caiu [/b]", "ultima_linha": "\x1bc [red]fim"}}}),
        encoding="utf-8")
    resultado = _rodar("listar")
    _sem_traceback(resultado)
    assert resultado.exit_code == 0, resultado.output
    assert "[/b]" in resultado.output and "[red]fim" in resultado.output
    assert "\x1b" not in resultado.output


def test_o_nome_de_um_registro_antigo_com_controle_sai_sem_o_controle(
        lar: Lugares, tmp_path: Path) -> None:
    assert _rodar("instalar", str(_fonte(tmp_path))).exit_code == 0

    def _sujar(registro: dict[str, Any]) -> None:
        registro[ID].nome = "Velho \x1bc [/b]"

    instalador.mudar_o_registro(lar, _sujar)
    resultado = _rodar("desligar", ID)
    _sem_traceback(resultado)
    assert resultado.exit_code == 0 and "\x1b" not in resultado.output, resultado.output
    assert "Velho" in resultado.output and "[/b]" in resultado.output
