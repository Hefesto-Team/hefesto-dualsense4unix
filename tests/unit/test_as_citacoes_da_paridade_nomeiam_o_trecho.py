"""As citações da paridade que o reapontar não achava prometem o trecho.

Sprints AS-CITACOES-QUE-O-REAPONTAR-NAO-ACHA-SE-ACERTAM-01 e
A-REGUA-DAS-CITACOES-NOMEADAS-NAO-FIXA-O-NUMERO-DA-LINHA-01. Os endereços nomeados de `NOMEADAS`
abrem, na linha citada hoje, no nome que prometem (o número é do `reapontar-citacoes.py`, nunca
daqui); a crua que sobrou na planilha só desce; e as mordidas moram no próprio teste: o nome tirado
reprova as duas conferências, e o nome numa linha que não o tem reprova a primeira.
"""
from __future__ import annotations

import csv
import importlib.util
import io
import re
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
    ("html_onde", "Salvar este perfil", f"{INTERFACE}pacotes/rodape.py", "salvar"),
    ("html_onde", "Salvar este perfil", f"{INTERFACE}paginas/10-perfis.html", "r-salvar"),
    ("html_onde", "Exportar o perfil", f"{INTERFACE}pacotes/rodape.py", "exportar"),
    ("html_onde", "Exportar o perfil", f"{INTERFACE}paginas/10-perfis.html", "r-exportar"),
    ("html_onde", "Importar um perfil", f"{INTERFACE}pacotes/rodape.py", "importar"),
    ("html_onde", "Importar um perfil", f"{INTERFACE}paginas/10-perfis.html", "r-importar"),
    ("porque", "Os três modos do produto", "app/actions/jogar/painel.py", "MODOS_DA_TELA"),
    ("porque", "A frase da PAUSA", "app/actions/jogar/painel.py", "texto_da_pausa"),
    ("porque", "A palavra do transporte", "app/actions/home_actions.py", "palavra_do_transporte"),
    ("porque", "Microfone — o medidor",
     "src/hefesto_dualsense4unix/app/mic_monitor.py", "MicMonitor"),
    ("porque", "A linha do teto", "app/telas/vibracao.py", "_escada"),
    ("porque", "\"Ver detalhes\"", "interface/sistema.py", "SEM_FONTE"),
)
"""Cada uma: a coluna, o começo da feature, o arquivo como a célula o escreve e o nome que a
citação promete. O número da linha fica de fora de propósito: quem o leva quando o arquivo anda é o
`reapontar-citacoes.py`, e o teste confere que a linha citada HOJE tem o nome
(A-REGUA-DAS-CITACOES-NOMEADAS-NAO-FIXA-O-NUMERO-DA-LINHA-01, 05/12/2026)."""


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


def _citacoes_que_prometem(celula: str, arquivo: str, nome: str) -> list[tuple[int, int]]:
    """As faixas ``(a, b)`` em que a célula cita ``arquivo`` prometendo ``nome``, com qualquer
    número."""
    return [
        (int(achado["a"]), int(achado["b"] or achado["a"]))
        for achado in validador.ENDERECO_CSV.finditer(celula)
        if achado["arq"] == arquivo
        and nome in validador.nomes_prometidos(celula, achado.start(), achado.end())
    ]


def _nomeadas_que_falham(linhas: list[dict[str, str]]) -> list[str]:
    falhas = []
    for coluna, inicio_da_feature, arquivo, nome in NOMEADAS:
        faixas = [
            faixa for linha in linhas if inicio_da_feature in linha["feature"]
            for faixa in _citacoes_que_prometem(linha[coluna], arquivo, nome)]
        if not faixas:
            falhas.append(
                f"{inicio_da_feature}: falta a citação de `{arquivo}` que promete `{nome}`")
            continue
        alvo = validador.resolve(arquivo, RAIZ)
        if alvo is None:
            falhas.append(f"{arquivo}: o arquivo não abre")
            continue
        corpo = alvo.read_text(encoding="utf-8").split("\n")
        for a, b in faixas:
            if b > len(corpo) or not validador.casa_o_nome(nome, corpo, a, b, alvo.suffix):
                falhas.append(f"{arquivo}:{a}: o trecho não tem `{nome}`, que a citação promete")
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
    achado = re.search(rf"{re.escape(INTERFACE)}pacotes/rodape\.py:(\d+) \(`exportar`\)", texto)
    assert achado is not None
    hoje = _crua_por_coluna(_linhas(texto))
    linhas = _linhas(texto.replace(achado[0], f"{INTERFACE}pacotes/rodape.py:{achado[1]}"))
    assert _nomeadas_que_falham(linhas)
    assert _acima_do_teto(linhas, hoje) == {"html_onde": hoje["html_onde"] + 1}


def test_a_mordida_o_nome_na_linha_errada_reprova() -> None:
    texto = PLANILHA.read_text(encoding="utf-8")
    pagina = f"{INTERFACE}paginas/10-perfis.html"
    achado = re.search(rf"{re.escape(pagina)}:(\d+) \(`r-salvar`\)", texto)
    assert achado is not None
    corpo = (RAIZ / pagina).read_text(encoding="utf-8").split("\n")
    errada = next(n for n in range(int(achado[1]) - 10, 0, -1) if "r-salvar" not in corpo[n - 1])
    linhas = _linhas(texto.replace(achado[0], f"{pagina}:{errada} (`r-salvar`)"))
    assert _nomeadas_que_falham(linhas) == [
        f"{pagina}:{errada}: o trecho não tem `r-salvar`, que a citação promete"]
