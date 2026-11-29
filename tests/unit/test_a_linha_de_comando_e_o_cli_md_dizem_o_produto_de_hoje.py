"""A linha de comando e o `cli.md` dizem o produto de hoje.

Três fatos que andaram para longe da página e do texto:

1. o `gamepad mask` só aceita o sabor (o modo é um só para todos os controles), e a página
   ensinava `--uniq` e `--limpar`, que dão «No such option» com saída 2;
2. o `mod sem-caixa` existe e a tabela não o listava;
3. o `coop off` e o `coop status` falavam de quem mantém o produto e de «controles na mesa», e a
   régua da palavra de tela não lia `cli/`.

A régua que vale nos dois sentidos: toda opção citada na página existe no `--help` do subcomando
citado, e todo verbo que o Typer registra num grupo aparece na página.
"""
from __future__ import annotations

import importlib.util
import re
import shlex
import sys
from pathlib import Path
from typing import Any

import pytest
from typer.main import get_command

from hefesto_dualsense4unix.cli.app import app as app_da_linha
from hefesto_dualsense4unix.cli.cmd_coop import COOP_OFF_RECUSA, linhas_de_contagem

RAIZ = Path(__file__).resolve().parents[2]
CLI_MD = RAIZ / "docs" / "usage" / "cli.md"
PROGRAMA = "hefesto-dualsense4unix"
OPCAO = re.compile(r"(?<![\w-])(--[a-z][\w-]*)")
GRUPOS_QUE_A_PAGINA_ENUMERA = (
    "mod", "daemon", "profile", "gamepad", "coop", "controller", "plugin", "metrics",
    "freestyle", "native", "mouse", "rumble",
)

QUEM_MANTEM = "mante" + "nedora"

COOP_COM_O_DEFEITO = '''
import typer
from rich.console import Console

console = Console()

COOP_OFF_RECUSA = (
    "o co-op local não desliga mais.\\n"
    "cada controle conectado é um jogador — decisão da @QUEM@ (06/08/2026)."
)


def linhas(jogadores, externos):
    saida = []
    saida.append(f"controles na mesa: {jogadores + externos}")
    return saida


def cmd_off():
    console.print(COOP_OFF_RECUSA)
    typer.echo("controles na mesa: 3")
'''.replace("@QUEM@", QUEM_MANTEM)


def _validador() -> Any:
    caminho = RAIZ / "scripts" / "validar-palavra-de-tela.py"
    spec = importlib.util.spec_from_file_location("_validador_da_linha", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["_validador_da_linha"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="module")
def validador() -> Any:
    return _validador()


@pytest.fixture(scope="module")
def raiz_click() -> Any:
    return get_command(app_da_linha)


def _comando_e_resto(raiz: Any, palavras: list[str]) -> tuple[Any, list[str]]:
    """O subcomando mais fundo que as palavras nomeiam, e as palavras que restaram."""
    atual = raiz
    indice = 0
    while getattr(atual, "commands", None) and indice < len(palavras):
        filho = atual.commands.get(palavras[indice])
        if filho is None:
            break
        atual = filho
        indice += 1
    return atual, palavras[indice:]


def _opcoes_do(comando: Any) -> set[str]:
    achadas = {"--help"}
    for parametro in comando.params:
        achadas.update(getattr(parametro, "opts", []))
        achadas.update(getattr(parametro, "secondary_opts", []))
    return achadas


def _citacoes_da_pagina(texto: str) -> list[tuple[int, list[str], str]]:
    """Cada trecho da página que nomeia comando e opção: (linha, palavras do comando, opção)."""
    citacoes: list[tuple[int, list[str], str]] = []
    dentro_do_bloco = False
    for numero, linha in enumerate(texto.splitlines(), start=1):
        if linha.startswith("```"):
            dentro_do_bloco = not dentro_do_bloco
            continue
        if dentro_do_bloco:
            if not linha.startswith(PROGRAMA + " "):
                continue
            codigo = linha.split("#", 1)[0]
            try:
                palavras = shlex.split(codigo)[1:]
            except ValueError:
                palavras = codigo.split()[1:]
            for opcao in OPCAO.findall(codigo):
                citacoes.append((numero, [p for p in palavras if not p.startswith("-")], opcao))
        elif linha.startswith("| `"):
            celulas = [c.strip() for c in linha.strip().strip("|").split("|")]
            comando = re.match(r"`([a-z][\w-]*(?: [a-z][\w-]*)*)", celulas[0])
            if comando is None:
                continue
            for opcao in OPCAO.findall(" ".join(celulas)):
                citacoes.append((numero, comando.group(1).split(), opcao))
    return citacoes


def _opcoes_da_arvore(comando: Any) -> set[str]:
    """Toda opção que algum comando da árvore aceita."""
    achadas = _opcoes_do(comando)
    for filho in getattr(comando, "commands", {}).values():
        achadas |= _opcoes_da_arvore(filho)
    return achadas


def _opcoes_da_prosa(texto: str) -> list[tuple[int, str]]:
    """As opções citadas fora dos blocos e das tabelas, menos as do `systemctl`."""
    achadas: list[tuple[int, str]] = []
    dentro_do_bloco = False
    for numero, linha in enumerate(texto.splitlines(), start=1):
        if linha.startswith("```"):
            dentro_do_bloco = not dentro_do_bloco
            continue
        if dentro_do_bloco or linha.startswith("|"):
            continue
        sem_systemctl = re.sub(r"systemctl[^`]*", "", linha)
        achadas.extend((numero, opcao) for opcao in OPCAO.findall(sem_systemctl))
    return achadas


def test_toda_opcao_citada_no_cli_md_existe_no_help_do_subcomando(
    raiz_click: Any,
) -> None:
    texto = CLI_MD.read_text(encoding="utf-8")
    citacoes = _citacoes_da_pagina(texto)
    assert len(citacoes) >= 25, "a leitura da página não achou as opções: o formato mudou"
    sem_opcao = []
    for numero, palavras, opcao in citacoes:
        comando, _ = _comando_e_resto(raiz_click, palavras)
        if opcao not in _opcoes_do(comando):
            sem_opcao.append(f"cli.md:{numero}: `{' '.join(palavras)}` não tem {opcao}")
    assert not sem_opcao, "\n".join(sem_opcao)


def test_toda_opcao_da_prosa_existe_em_algum_comando(raiz_click: Any) -> None:
    """A prosa não diz o subcomando com certeza; a opção, ao menos, tem de existir na linha."""
    citadas = _opcoes_da_prosa(CLI_MD.read_text(encoding="utf-8"))
    assert len(citadas) >= 10, "a leitura da prosa não achou as opções: o formato mudou"
    existentes = _opcoes_da_arvore(raiz_click)
    sem_dono = [f"cli.md:{n}: {o}" for n, o in citadas if o not in existentes]
    assert not sem_dono, "\n".join(sem_dono)


def test_a_opcao_na_primeira_celula_da_tabela_tambem_e_conferida(raiz_click: Any) -> None:
    """O defeito de 19/11 morava na primeira célula: `gamepad mask <sabor> --uniq …`."""
    linha = "| `gamepad mask <sabor> --uniq …` | a máscara de um controle |"
    citacoes = _citacoes_da_pagina(linha)
    assert citacoes == [(1, ["gamepad", "mask"], "--uniq")]
    comando, _ = _comando_e_resto(raiz_click, ["gamepad", "mask"])
    assert "--uniq" not in _opcoes_do(comando)


def test_todo_verbo_que_o_typer_registra_aparece_no_cli_md(raiz_click: Any) -> None:
    texto = CLI_MD.read_text(encoding="utf-8")
    sem_verbo = []
    for grupo in GRUPOS_QUE_A_PAGINA_ENUMERA:
        comando = raiz_click.commands.get(grupo)
        assert getattr(comando, "commands", None), grupo
        for verbo in comando.commands:
            if not re.search(rf"(?<![\w-]){re.escape(verbo)}(?![\w-])", texto):
                sem_verbo.append(f"{grupo} {verbo}")
    assert not sem_verbo, f"o Typer registra, a página não cita: {sem_verbo}"


def test_o_mod_sem_caixa_esta_na_linha_da_tabela() -> None:
    texto = CLI_MD.read_text(encoding="utf-8")
    linha = next(x for x in texto.splitlines() if x.startswith("| `mod "))
    assert "sem-caixa" in linha
    codigo = (RAIZ / "src" / "hefesto_dualsense4unix" / "cli" / "cmd_mod.py").read_text(
        encoding="utf-8"
    )
    assert "roda sem caixa quando o bwrap faltar" in codigo, (
        "o `sem-caixa` mudou de alcance: a meia frase da tabela muda junto"
    )
    assert "quando falta o bwrap" in linha, "o `sem-caixa` só vale quando o bwrap falta"


def test_a_pagina_nao_ensina_a_mascara_por_controle() -> None:
    texto = CLI_MD.read_text(encoding="utf-8")
    secao = texto.split("### `gamepad mask`", 1)[1].split("### ", 1)[0]
    assert "--uniq" not in secao and "--limpar" not in secao
    assert "gamepad mask <sabor>" in texto
    assert "gamepad mask <sabor> --uniq" not in texto


def test_a_pagina_diz_a_regra_de_hoje_do_historico() -> None:
    from hefesto_dualsense4unix.profiles import loader

    texto = " ".join(CLI_MD.read_text(encoding="utf-8").split())
    assert "dez mais recentes" not in texto
    assert "dez mais novas" in texto
    assert (loader.HISTORICO_MAX_VERSOES, loader.HISTORICO_DIAS, loader.HISTORICO_SEMANA_DIAS,
            loader.HISTORICO_TETO_POR_PERFIL) == (10, 14, 7, 500), (
        "a regra do histórico mudou no código: a frase de `cli.md` "
        "(dez, catorze, sete, quinhentas) tem de mudar junto"
    )
    assert "catorze dias" in texto
    assert "últimos sete dias" in texto
    assert "quinhentas versões" in texto


def test_a_regua_da_palavra_le_a_linha_de_comando_e_reprova_o_coop_de_antes(
    tmp_path: Path, validador: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A metade que ACUSA: a mentira reprova pela constante, pelo `print` e pelo `append`."""
    pasta = tmp_path / "cli"
    pasta.mkdir()
    (pasta / "cmd_coop.py").write_text(COOP_COM_O_DEFEITO, encoding="utf-8")
    monkeypatch.setattr(validador, "CLI", pasta.resolve())

    achados = validador.conferir_a_linha(pasta.resolve())
    juntos = "\n".join(achados)
    assert f"'{QUEM_MANTEM}'" in juntos, juntos
    assert juntos.count("'mesa'") == 2, juntos


def test_a_regua_le_o_help_do_grupo_do_comando_e_da_opcao(
    tmp_path: Path, validador: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O `--help` mostra o `help=` do Typer, do comando e de cada opção: a régua lê os três."""
    pasta = tmp_path / "cli"
    pasta.mkdir()
    (pasta / "cmd_x.py").write_text(
        "import typer\n"
        'app = typer.Typer(name="x", help="os controles na mesa")\n'
        '@app.command("a", help="a mesa inteira")\n'
        'def a(x: bool = typer.Option(False, "--x", help="cada controle na mesa")) -> None:\n'
        "    pass\n"
        'def b(y: str = typer.Argument(..., help="o lugar na mesa")) -> None:\n'
        "    pass\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(validador, "CLI", pasta.resolve())
    linhas = sorted(int(a.split(":")[1]) for a in validador.conferir_a_linha(pasta.resolve()))
    assert linhas == [2, 3, 4, 6], linhas


def test_a_regua_so_alcanca_a_linha_nos_termos_da_linha(
    tmp_path: Path, validador: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`daemon` é o nome do verbo na linha de comando: só «mesa» e o termo de quem mantém valem."""
    pasta = tmp_path / "cli"
    pasta.mkdir()
    (pasta / "cmd_x.py").write_text(
        'def f(console):\n    console.print("daemon offline: suba com daemon start")\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(validador, "CLI", pasta.resolve())
    assert validador.conferir_a_linha(pasta.resolve()) == []


def test_a_regua_aprova_a_linha_de_comando_de_hoje(validador: Any) -> None:
    achados = validador.conferir_a_linha()
    assert achados == [], "\n".join(achados)


def test_o_coop_de_hoje_fala_de_controles_conectados() -> None:
    texto = COOP_OFF_RECUSA + "\n" + "\n".join(
        linhas_de_contagem(1, 2) + linhas_de_contagem(2, 0) + linhas_de_contagem(None, None)
    )
    assert "o co-op local fica sempre ligado: cada controle conectado é um jogador" in texto
    assert "controles conectados: 3, sendo 2 externos" in texto
    assert "controles conectados: 2 (nenhum externo)" in texto
    assert "mesa" not in texto.lower()
    assert QUEM_MANTEM not in texto.lower()
