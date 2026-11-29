"""O reapontar conta o CSV de cada versão pela diferença para a anterior, e o resultado é o mesmo.

A leitura de `docs/data/*.csv` em cada uma das ~1000 versões do histórico (`csv.reader` de 2 MB
por versão) era o maior custo do `reapontar-citacoes.py --desde`: 29 s dos 70 do perfil. A cura lê o
CSV por inteiro uma vez e, nas versões seguintes, conta só os registros que as duas versões não
dividem. A régua é a igualdade com a leitura inteira, em textos sorteados e num histórico de git de
verdade; o que não dá para garantir (``\\r`` solto, região que não fecha o registro) volta à
leitura inteira.
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import pytest

from tests.unit.test_as_citacoes_andam_com_o_codigo import (
    ALVO,
    _escrever_e_commitar,
    _git,
    _script,
)

RAIZ = Path(__file__).resolve().parents[2]
ARQUIVO = "src/hefesto_dualsense4unix/alvo.py"
CABECALHO = "id,prosa\n"


@pytest.fixture()
def modulo() -> Any:
    return _script()  # type: ignore[no-untyped-call]


@pytest.fixture()
def leitura(modulo: Any) -> tuple[Any, Any]:
    val = modulo._validador(RAIZ)
    return val, modulo._resolvedor(RAIZ, val)


def _registro(sorteio: random.Random, n: int) -> str:
    a = sorteio.randint(1, 400)
    forma = sorteio.randrange(6)
    if forma == 0:
        return f"id{n},texto simples\n"
    if forma == 1:
        return f'id{n},"cita {ARQUIVO}:{a}-{a + 3}, :{a + 5} e :{a + 9}"\n'
    if forma == 2:
        return f'id{n},"primeira linha {ARQUIVO}:{a}\nsegunda {ARQUIVO}:{a + 1}\nterceira"\n'
    if forma == 3:
        return f'id{n},"aspas ""dobradas"" e {ARQUIVO}:{a}, vírgula"\n'
    if forma == 4:
        return "\n"
    return f"id{n},{ARQUIVO}:{a},{ARQUIVO}:{a + 2}-{a + 4}\n"


def _texto(sorteio: random.Random, registros: int) -> str:
    return CABECALHO + "".join(_registro(sorteio, n) for n in range(registros))


def _mexer(sorteio: random.Random, texto: str) -> str:
    linhas = texto.split("\n")
    for _ in range(sorteio.randint(1, 5)):
        quem = sorteio.randrange(len(linhas))
        acao = sorteio.randrange(8)
        if acao == 0:
            del linhas[quem]
        elif acao == 1:
            linhas[quem : quem + 1] = _registro(sorteio, 900 + quem).rstrip("\n").split("\n")
        elif acao == 2:
            linhas.insert(quem, _registro(sorteio, 800 + quem).rstrip("\n"))
        elif acao == 3:
            linhas[quem] = linhas[quem].replace(":1", ":2", 1)
        elif acao == 4:
            linhas.insert(quem, 'abre "uma aspa')
        elif acao == 5:
            linhas[quem] = linhas[quem] + '"'
        elif acao == 6:
            linhas.insert(quem, "")
        else:
            linhas[quem] = linhas[quem] + f" {ARQUIVO}:{sorteio.randint(1, 50)}"
    texto_novo = "\n".join(linhas)
    return texto_novo.rstrip("\n") if sorteio.randrange(5) == 0 else texto_novo


def _igual_a_leitura_inteira(modulo: Any, leitura: tuple[Any, Any], base: Any, novo: str) -> bool:
    """``True`` se a diferença respondeu, e então o resultado é o da leitura inteira."""
    val, resolve = leitura
    por_diferenca = modulo._csv_por_diferenca(base, novo, val, resolve)
    if por_diferenca is None:
        return False
    inteira = modulo._csv_por_inteiro(novo, val, resolve)
    assert inteira is not None, "a diferença leu um texto que não fecha os registros"
    assert por_diferenca.linhas == inteira.linhas
    assert por_diferenca.inicios == inteira.inicios
    assert por_diferenca.todas == inteira.todas
    assert por_diferenca.inteiras == inteira.inteiras
    assert all(n > 0 for n in por_diferenca.todas.values())
    return True


def test_a_diferenca_conta_o_que_a_leitura_inteira_conta_em_textos_sorteados(
    modulo: Any, leitura: tuple[Any, Any]
) -> None:
    """MORDIDA: região que não toma o registro inteiro ou deslocamento errado quebra a igualdade."""
    val, resolve = leitura
    sorteio = random.Random(20261129)
    respondeu = 0
    casos = 400
    for _ in range(casos):
        antigo = _texto(sorteio, sorteio.randint(8, 40))
        base = modulo._csv_por_inteiro(antigo, val, resolve)
        assert base is not None
        novo = _mexer(sorteio, antigo)
        respondeu += _igual_a_leitura_inteira(modulo, leitura, base, novo)
    assert respondeu > casos // 2, f"só {respondeu} de {casos} foram lidas pela diferença"


def test_a_cadeia_de_versoes_lida_pela_diferenca_chega_ao_mesmo_lugar(
    modulo: Any, leitura: tuple[Any, Any]
) -> None:
    """Cada versão parte da anterior LIDA pela diferença: o erro de uma passaria para a seguinte."""
    val, resolve = leitura
    sorteio = random.Random(7)
    texto = _texto(sorteio, 30)
    atual = modulo._csv_por_inteiro(texto, val, resolve)
    assert atual is not None
    for _ in range(120):
        texto = _mexer(sorteio, texto)
        seguinte = modulo._csv_por_diferenca(atual, texto, val, resolve)
        inteira = modulo._csv_por_inteiro(texto, val, resolve)
        if seguinte is None:
            atual = inteira if inteira is not None else atual
            if inteira is None:
                texto = "".join(atual.linhas)
            continue
        assert inteira is not None
        assert seguinte.inicios == inteira.inicios
        assert seguinte.todas == inteira.todas and seguinte.inteiras == inteira.inteiras
        atual = seguinte


@pytest.mark.parametrize(
    "novo",
    [
        CABECALHO + 'x,"a\r\nb"\r\n',
        CABECALHO + "x,a\rb\n",
        CABECALHO + 'x,"nunca fecha\n',
        "",
    ],
    ids=["crlf-dentro", "cr-solto", "aspa-aberta", "vazio"],
)
def test_o_que_a_diferenca_nao_garante_volta_a_leitura_inteira(
    modulo: Any, leitura: tuple[Any, Any], novo: str
) -> None:
    val, resolve = leitura
    base = modulo._csv_por_inteiro(_texto(random.Random(1), 20), val, resolve)
    assert base is not None
    por_diferenca = modulo._csv_por_diferenca(base, novo, val, resolve)
    inteira = modulo._csv_por_inteiro(novo, val, resolve)
    if por_diferenca is None:
        return
    assert inteira is not None and por_diferenca.todas == inteira.todas
    assert por_diferenca.inicios == inteira.inicios


@pytest.fixture()
def historia(tmp_path: Path) -> tuple[Path, list[str], str]:
    """Um repositório com o alvo e uma planilha de 120 registros, mexida em 8 commits.

    O quinto commit escreve ``ARQUIVO:77`` pela primeira vez, no meio da faixa."""
    raiz = tmp_path / "repo"
    pacote = raiz / "src" / "hefesto_dualsense4unix"
    pacote.mkdir(parents=True)
    (pacote / "alvo.py").write_text(ALVO, encoding="utf-8")
    _git(raiz, "init", "-q")
    _git(raiz, "add", ".")
    _git(raiz, "commit", "-q", "-m", "o alvo nasce")
    corpo = [f'r{n},"corpo {n} cita {ARQUIVO}:{n % 9 + 1}, :{n % 5 + 2}"' for n in range(120)]
    shas: list[str] = []

    def commitar(mensagem: str) -> None:
        texto = CABECALHO + "\n".join(corpo) + "\n"
        _escrever_e_commitar(raiz, "docs/data/mapa.csv", texto, mensagem)
        shas.append(_git(raiz, "rev-parse", "HEAD").strip())

    commitar("a planilha nasce")
    corpo[10] = 'r10,"corpo dez\nem duas linhas"'
    commitar("um registro de duas linhas")
    corpo[50] = corpo[50].replace(":", ":", 1) + "x"
    commitar("mexe no meio")
    del corpo[3]
    commitar("tira um registro")
    corpo.insert(60, f'novo,"a citação nova {ARQUIVO}:77"')
    commitar("a citação nova entra")
    corpo[100] = f'r100,"outra {ARQUIVO}:{4}"'
    commitar("mexe no fim")
    corpo[0] = 'r0,"o começo"'
    commitar("mexe no começo")
    corpo.append("r999,último")
    commitar("acrescenta no fim")
    return raiz, shas, f"{ARQUIVO}:77"


def _entradas(modulo: Any, raiz: Path, memo_por_inteiro: bool) -> tuple[dict[str, Any], list[int]]:
    val = modulo._validador(raiz)
    resolve = modulo._resolvedor(raiz, val)
    documento = raiz / "docs" / "data" / "mapa.csv"
    atuais = modulo._contagem(documento.read_text(encoding="utf-8"), val, "csv", resolve)
    inteiras: list[int] = []
    original = modulo._contagens

    def espiao(texto: str, *args: Any, **kwargs: Any) -> Any:
        if len(texto) > 3000:
            inteiras.append(len(texto))
        return original(texto, *args, **kwargs)

    memo = modulo._Memoria()
    if memo_por_inteiro:
        memo._contar = lambda texto, v, modo, r: modulo._contagens(texto, v, modo, r)
    modulo._contagens = espiao
    try:
        with modulo._Cat(raiz) as cat:
            resultado = modulo._introducoes(raiz, cat, val, documento, atuais, resolve, memo=memo)
    finally:
        modulo._contagens = original
    return resultado, inteiras


def test_o_historico_da_planilha_acha_o_mesmo_commit_da_entrada_e_le_o_arquivo_uma_vez(
    modulo: Any, historia: tuple[Path, list[str], str]
) -> None:
    """MORDIDA: sem a diferença, as oito versões leem a planilha inteira (8 leituras, não 1)."""
    raiz, shas, nova = historia
    por_diferenca, leituras_inteiras = _entradas(modulo, raiz, memo_por_inteiro=False)
    por_inteiro, leituras_de_antes = _entradas(modulo, raiz, memo_por_inteiro=True)
    assert por_diferenca == por_inteiro
    assert por_diferenca[nova][0] == shas[4], "a citação nova entrou no quinto commit"
    assert len(leituras_de_antes) >= len(shas), leituras_de_antes
    assert len(leituras_inteiras) <= 2, leituras_inteiras


def test_a_saida_do_script_e_a_mesma_com_o_codigo_andando_depois_da_citacao_do_meio(
    modulo: Any, historia: tuple[Path, list[str], str]
) -> None:
    """O reapontar de verdade, sobre a mesma faixa: a saída é a da leitura inteira."""
    raiz, _shas, _nova = historia
    alvo = raiz / ARQUIVO
    linhas = alvo.read_text(encoding="utf-8").split("\n")
    novo = [*linhas[:2], "EXTRA = 1", "OUTRO = 2", *linhas[2:]]
    alvo.write_text("\n".join(novo), encoding="utf-8")
    _git(raiz, "add", ARQUIVO)
    _git(raiz, "commit", "-q", "-m", "o alvo anda duas linhas")

    pela_diferenca = modulo.reapontar(raiz, escrever=False)
    modulo._Memoria._contar = lambda self, texto, val, modo, resolve: modulo._contagens(
        texto, val, modo, resolve
    )
    pela_leitura_inteira = modulo.reapontar(raiz, escrever=False)

    assert pela_diferenca == pela_leitura_inteira
    assert pela_diferenca[0], "o alvo andou e a planilha cita as linhas dele: há o que reapontar"
