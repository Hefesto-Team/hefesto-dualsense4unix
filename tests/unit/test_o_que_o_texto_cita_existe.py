from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def _carregar(nome: str):
    spec = importlib.util.spec_from_file_location(nome, RAIZ / "scripts" / f"{nome}.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nome] = modulo
    spec.loader.exec_module(modulo)
    return modulo


tela_citada = _carregar("check_a_tela_citada_existe")

BARRA = ('<a class="aba ativa" href="01-jogar.html">Jogar</a>'
         '<a class="aba" href="09-sistema.html">Sistema</a>')


def _arvore(tmp_path: Path, arquivos: dict[str, str]) -> Path:
    paginas = tmp_path / tela_citada.INTERFACE / "paginas"
    paginas.mkdir(parents=True)
    (paginas / "01-jogar.html").write_text(
        BARRA + '<button aria-label="Guardar tudo">Salvar perfil</button>', encoding="utf-8")
    for nome, texto in arquivos.items():
        destino = tmp_path / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    return tmp_path


def test_o_texto_que_cita_o_que_a_tela_tem_passa(tmp_path: Path) -> None:
    arquivos = {
        "docs/usage/abas.md": "Abra a aba Sistema e clique em **Salvar perfil** ou em **Guardar tudo**.\n",
        "src/pacote/servico.py": 'AVISO = "na aba Jogar, use «Salvar perfil»"\n',
    }
    assert tela_citada.achados(_arvore(tmp_path, arquivos), sorted(arquivos)) == []


def test_a_aba_e_o_botao_que_sairam_da_tela_sao_acusados(tmp_path: Path) -> None:
    arquivos = {
        "docs/usage/abas.md": "Clique em **Apagar tudo**.\n",
        "src/pacote/servico.py": 'AVISO = "veja a aba Configurações e o botão «Corrigir tudo»"\n',
    }
    assert tela_citada.achados(_arvore(tmp_path, arquivos), sorted(arquivos)) == [
        "docs/usage/abas.md:1: «Apagar tudo» não está na tela",
        "src/pacote/servico.py:1: aba «Configurações» não está na barra",
        "src/pacote/servico.py:1: «Corrigir tudo» não está na tela",
    ]


arquivo_citado = _carregar("check_o_arquivo_citado_existe")

EXISTENTES = frozenset({
    "docs/guia.md", "src/pacote/servico.py", "tests/unit/test_o_servico_sobe.py", "docs/usage/figura.png",
})


def test_a_citacao_de_arquivo_e_de_teste_que_existem_passa() -> None:
    textos = {"docs/guia.md": (
        "O serviço mora em `src/pacote/servico.py:12` e em `src/pacote/`; a figura é [esta](usage/figura.png) "
        "e o [site](https://exemplo.org/x.md).\n"
        "A prova é `tests/unit/test_o_servico_sobe.py` (test_o_servico_sobe_sozinho) e `scripts/*.sh` não conta.\n"
        "A prova antiga é [`test_que_saiu_do_repositorio.py`](https://github.com/Hefesto-Team/hefesto-dualsense4unix/"
        "blob/c0d5ee7b0f/tests/unit/test_que_saiu_do_repositorio.py).\n"
    )}
    assert arquivo_citado.achados(textos, EXISTENTES, "def test_o_servico_sobe_sozinho():\n    pass\n") == []


def test_o_arquivo_o_elo_e_o_teste_que_sairam_sao_acusados() -> None:
    textos = {"docs/guia.md": "Veja `scripts/sumiu.py`, [isto](usage/sumiu.png) e test_o_que_ninguem_escreveu.\n"}
    assert arquivo_citado.achados(textos, EXISTENTES, "") == [
        "docs/guia.md:1: scripts/sumiu.py não existe no repositório",
        "docs/guia.md:1: docs/usage/sumiu.png não existe no repositório",
        "docs/guia.md:1: o teste test_o_que_ninguem_escreveu não existe em tests/",
    ]


CITACAO = re.compile(r"\btests/(?:unit|core)/test_\w+\.py\b")
DESENHO = re.compile(r"^src/hefesto_dualsense4unix/interface/aba\d\d\.py$")


def _versionados():
    saida = subprocess.run(["git", "-C", str(RAIZ), "ls-files", "-z"], check=True, capture_output=True).stdout
    return [nome for nome in saida.decode().split("\0") if nome]


def _citacoes_mortas(raiz, arquivos):
    mortas = []
    for nome in arquivos:
        if nome.startswith("tests/") or nome.endswith(".md") or DESENHO.match(nome) or not (raiz / nome).is_file():
            continue
        try:
            texto = (raiz / nome).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        mortas += [f"{nome}: {citado}" for citado in sorted(set(CITACAO.findall(texto)))
                   if not (raiz / citado).is_file()]
    return mortas


def test_ninguem_cita_arquivo_de_teste_que_nao_existe():
    assert _citacoes_mortas(RAIZ, _versionados()) == []


def test_a_citacao_de_teste_que_saiu_e_acusada(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "tests" / "unit").mkdir(parents=True)
    (tmp_path / "tests" / "unit" / "test_vivo.py").write_text("", encoding="utf-8")
    (tmp_path / "docs" / "nota.txt").write_text(
        "ver tests/unit/test_vivo.py e tests/unit/test_que_saiu.py\n", encoding="utf-8")
    assert _citacoes_mortas(tmp_path, ["docs/nota.txt"]) == ["docs/nota.txt: tests/unit/test_que_saiu.py"]


COMANDO_CITADO = re.compile(r"`hefesto ([a-z-]+)(?: ([a-z-]+))?(?: [^`]*)?`")


def _comandos_ausentes(descricoes, app):
    raiz = {c.name or c.callback.__name__ for c in app.registered_commands}
    grupos = {g.name: {c.name or c.callback.__name__ for c in g.typer_instance.registered_commands}
              for g in app.registered_groups}
    return [f"{chave}: hefesto {' '.join(filter(None, citado))}"
            for chave, descricao in descricoes
            for citado in COMANDO_CITADO.findall(descricao)
            if not (citado[0] in raiz and not citado[1]) and citado[1] not in grupos.get(citado[0], ())]


def test_o_comando_citado_na_memoria_dos_controles_existe():
    from hefesto_dualsense4unix.cli.app import app
    from hefesto_dualsense4unix.utils.memoria_dos_controles import CLASSIFICACAO

    descricoes = [(chave, descricao) for chave, (_, descricao) in CLASSIFICACAO.items()]
    assert _comandos_ausentes(descricoes, app) == []
    assert _comandos_ausentes([("x.flag", "ligado por `hefesto plugin ligar`"),
                               ("y.flag", "e por `hefesto plugin ligar --tudo`")], app) == [
        "x.flag: hefesto plugin ligar", "y.flag: hefesto plugin ligar"]
