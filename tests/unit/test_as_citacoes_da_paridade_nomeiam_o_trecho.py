"""As citações da paridade que o reapontar não achava prometem o trecho.

Sprint AS-CITACOES-QUE-O-REAPONTAR-NAO-ACHA-SE-ACERTAM-01.

O `reapontar-citacoes.py` só leva pelo nome o endereço que o promete (`` `nome` em `` antes ou
`` (`nome`) `` depois). A crua que uma varredura reescreveu ficava «à mão» em toda costura: o número
que nunca provou o trecho era a dívida do `docs/data/paridade-gtk-html.csv`. Aqui:

* os endereços que a sprint nomeou (o rodapé Exportar, Importar e Salvar, o `MicMonitor`, a escada
  do `auto`, os avisos da coluna Atenção) abrem no trecho que prometem, nos arquivos de hoje;
* a crua que sobrou na planilha só desce: o teto por coluna é o de hoje, e uma citação nova sem
  nome o reprova;
* a mordida mora no próprio teste: a mesma planilha com um nome tirado reprova as duas conferências.
"""
from __future__ import annotations

import csv
import importlib.util
import io
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PLANILHA = RAIZ / "docs" / "data" / "paridade-gtk-html.csv"
INTERFACE = "src/hefesto_dualsense4unix/interface/"

_spec = importlib.util.spec_from_file_location(
    "validar_citacoes_de_linha_da_paridade", RAIZ / "scripts" / "validar-citacoes-de-linha.py")
assert _spec is not None and _spec.loader is not None
validador = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = validador
_spec.loader.exec_module(validador)

TETO_DA_CRUA_POR_COLUNA = {"html_onde": 106, "html_faz": 7, "porque": 73}

NOMEADAS = (
    ("html_onde", "Salvar este perfil", f"{INTERFACE}pacotes/rodape.py:171 (`salvar`)"),
    ("html_onde", "Salvar este perfil", f"{INTERFACE}paginas/10-perfis.html:1451 (`r-salvar`)"),
    ("html_onde", "Exportar o perfil", f"{INTERFACE}pacotes/rodape.py:327 (`exportar`)"),
    ("html_onde", "Exportar o perfil", f"{INTERFACE}paginas/10-perfis.html:1455 (`r-exportar`)"),
    ("html_onde", "Importar um perfil", f"{INTERFACE}pacotes/rodape.py:393 (`importar`)"),
    ("html_onde", "Importar um perfil", f"{INTERFACE}paginas/10-perfis.html:1454 (`r-importar`)"),
    ("porque", "Os três modos do produto", "`MODOS_DA_TELA` em app/actions/jogar/painel.py:135"),
    ("porque", "A frase da PAUSA", "`texto_da_pausa` em app/actions/jogar/painel.py:568"),
    ("porque", "A palavra do transporte",
     "`palavra_do_transporte` em app/actions/home_actions.py:653"),
    ("porque", "Microfone — o medidor",
     "src/hefesto_dualsense4unix/app/mic_monitor.py:135 (`MicMonitor`)"),
    ("porque", "A linha do teto", "app/telas/vibracao.py:52-60 (`_escada`)"),
    ("porque", "\"Ver detalhes\"", "`SEM_FONTE` em interface/sistema.py:92"),
)


def _linhas(texto: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(texto)))


def _crua_por_coluna(linhas: list[dict[str, str]]) -> dict[str, int]:
    contagem = dict.fromkeys(TETO_DA_CRUA_POR_COLUNA, 0)
    for linha in linhas:
        for coluna in contagem:
            celula = linha[coluna]
            for achado in validador.ENDERECO_CSV.finditer(celula):
                if not validador.nomes_prometidos(celula, achado.start(), achado.end()):
                    contagem[coluna] += 1
    return contagem


def _nomeadas_que_falham(linhas: list[dict[str, str]]) -> list[str]:
    falhas = []
    for coluna, inicio_da_feature, texto in NOMEADAS:
        celulas = [
            linha[coluna] for linha in linhas
            if inicio_da_feature in linha["feature"]]
        if not any(texto in celula for celula in celulas):
            falhas.append(f"{inicio_da_feature}: falta `{texto}`")
            continue
        celula = next(c for c in celulas if texto in c)
        inicio = celula.index(texto)
        achado = validador.ENDERECO_CSV.search(celula, inicio, inicio + len(texto))
        assert achado is not None
        alvo = validador.resolve(achado["arq"], RAIZ)
        if alvo is None:
            falhas.append(f"{texto}: o arquivo não abre")
            continue
        corpo = alvo.read_text(encoding="utf-8").split("\n")
        a, b = int(achado["a"]), int(achado["b"] or achado["a"])
        nomes = validador.nomes_prometidos(celula, achado.start(), achado.end())
        if not nomes or not all(
                validador.casa_o_nome(n, corpo, a, b, alvo.suffix) for n in nomes):
            falhas.append(f"{texto}: o trecho não tem o nome prometido")
    return falhas


def test_os_enderecos_que_a_sprint_nomeou_abrem_no_trecho_que_prometem() -> None:
    assert _nomeadas_que_falham(_linhas(PLANILHA.read_text(encoding="utf-8"))) == []


def _acima_do_teto(
    linhas: list[dict[str, str]], teto: dict[str, int] = TETO_DA_CRUA_POR_COLUNA,
) -> dict[str, int]:
    atual = _crua_por_coluna(linhas)
    return {c: n for c, n in atual.items() if n > teto[c]}


def test_a_crua_da_paridade_so_desce() -> None:
    assert _acima_do_teto(_linhas(PLANILHA.read_text(encoding="utf-8"))) == {}


def test_a_mordida_o_endereco_sem_nome_reprova_as_duas_conferencias() -> None:
    texto = PLANILHA.read_text(encoding="utf-8")
    velho = f"{INTERFACE}pacotes/rodape.py:327 (`exportar`)"
    assert velho in texto
    hoje = _crua_por_coluna(_linhas(texto))
    linhas = _linhas(texto.replace(velho, f"{INTERFACE}pacotes/rodape.py:197"))
    assert _nomeadas_que_falham(linhas)
    assert _acima_do_teto(linhas, hoje) == {"html_onde": hoje["html_onde"] + 1}
