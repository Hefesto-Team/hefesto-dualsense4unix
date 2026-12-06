"""Toda célula do acervo que fala da «Cor» bate com a guia de hoje (`a04_iluminacao.tons_da_guia`).

Oito casas desde 14/10/2026, sem o ciano. As duas células da luz da porta: a tabela na ordem da
guia, cada clique na casa do ordinal e o `rgb` do décimo passo. Os dois O-COMO e a paridade: toda
casa citada pelo ordinal cai na cor da guia, a conta é a da guia, nenhuma célula da «Cor» cita o
ciano, o código de cor é a dica da linha (nem escrito embaixo, nem a borda da escolhida) e o `rgb`
abaixo de 100% é o da conta do produto. MORDIDAS (06/12/2026, md5 conferido): o amarelo «o
quinto», «onze quadradinhos», a barra «ciano», o «código embaixo», a «borda», o azul a 50% em
`[0, 0, 127]`, o verde-limão na 21 e «ONZE tons» no CSV reprovam cada um.
"""
from __future__ import annotations

import pathlib
import re

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
ACERVO = RAIZ / "docs/method/2026-09-07-O-COMO-DO-MAPA-o-gesto-das-178-celulas.md"
CELULAS = ("mapa-plataforma.porta.luz-cabo", "mapa-plataforma.porta.luz-radio")
ORDINAL = {"primeiro": 1, "segundo": 2, "terceiro": 3, "quarto": 4, "quinto": 5, "sexto": 6,
           "sétimo": 7, "oitavo": 8}
RGB = r"`\[(\d+), (\d+), (\d+)\]`"


def _celula(ancora: str) -> str:
    texto = ACERVO.read_text(encoding="utf-8")
    inicio = texto.index(f"## {ancora} ")
    return texto[inicio:texto.index("\n---\n", inicio)]


def _tabela(celula: str) -> list[tuple[str, tuple[int, int, int]]]:
    ordem = re.search(r"na ordem: (.*?)\.\n", celula)
    assert ordem, "a célula perdeu a tabela «na ordem:» dos quadradinhos"
    return [(m.group(1), (int(m.group(2)), int(m.group(3)), int(m.group(4))))
            for m in re.finditer(r"(\w+)(?: do \d)? " + RGB, ordem.group(1))]


@pytest.mark.parametrize("ancora", CELULAS)
def test_a_tabela_da_celula_e_a_guia_da_cor_na_mesma_ordem(ancora: str) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a04_iluminacao

    tons = [rgb for _nome, rgb in _tabela(_celula(ancora))]
    assert tons == list(a04_iluminacao.tons_da_guia()), ancora


@pytest.mark.parametrize("ancora", CELULAS)
def test_cada_clique_e_cada_rgb_dos_passos_caem_na_casa_certa(ancora: str) -> None:
    celula = _celula(ancora)
    tabela = _tabela(celula)
    posicao = {nome: i for i, (nome, _rgb) in enumerate(tabela, start=1)}
    cliques = re.findall(r"quadradinho (\w+) \(o (\w+)\)", celula)
    assert len(cliques) == 2, cliques
    for nome, ordinal in cliques:
        assert posicao.get(nome) == ORDINAL[ordinal], (ancora, nome, ordinal, posicao)
    conferido = re.search(r"\n10\. .*", celula)
    assert conferido, "a célula perdeu o décimo passo, o que confere o rgb dos dois cliques"
    rgbs = [tuple(map(int, m)) for m in re.findall(RGB, conferido.group(0))]
    assert rgbs == [dict(tabela)[nome] for nome, _ordinal in cliques], (ancora, rgbs)


TODO_O_ACERVO = (
    ACERVO,
    RAIZ / "docs/method/2026-09-07-O-COMO-DAS-21-o-gesto-exato-de-cada-linha.md",
    RAIZ / "docs/data/paridade-gtk-html.csv",
)
ORDINAIS = {**ORDINAL, "nono": 9, "décimo": 10}
POR_EXTENSO = {"oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13,
               "catorze": 14, "quatorze": 14}
EXTENSOS = "|".join(POR_EXTENSO)
CORES = r"verde-limão|verde-água|branco|azul|vermelho|verde|rosa|amarelo|ciano|laranja|roxo"
SEM_CASA = {"verde-limão", "verde-água", "ciano"}
DO_BOTAO_AUTOMATICO = re.compile(r"\bele (fica|ficou) ciano|«Modo automático»[^.]*?\bfica ciano")
DA_GUIA = re.compile(r"«Cor»|quadradinho|\btons? da guia")
CODIGO_ESCRITO = re.compile(
    r"código (de |da )?cor[^.;]*\b(embaixo|abaixo)\b|\b(embaixo|abaixo)\b[^.;]*código (de |da )?cor"
    r"|[Cc]lique no código|código embaixo|código (da cor )?escrito")


def _o_tom(nome: str) -> tuple[int, int, int] | None:
    from hefesto_dualsense4unix.core.led_control import player_slot_color
    from hefesto_dualsense4unix.interface.pacotes import a04_iluminacao

    numero = {"azul": 1, "vermelho": 2, "verde": 3, "rosa": 4, "amarelo": 5, "laranja": 7,
              "roxo": 8}
    if nome == "branco":
        return a04_iluminacao.PRIMEIRA_CASA
    return player_slot_color(numero[nome]) if nome in numero else None


def _as_celulas() -> list[tuple[str, str]]:
    """Cada célula de cada documento do acervo (a seção `## ` do O-COMO, a linha do CSV)."""
    celulas = []
    for arquivo in TODO_O_ACERVO:
        texto = arquivo.read_text(encoding="utf-8")
        partes = texto.splitlines() if arquivo.suffix == ".csv" else texto.split("\n## ")
        celulas += [(f"{arquivo.name}: {parte[:60]}", parte) for parte in partes]
    return celulas


def test_cada_casa_citada_no_acervo_cai_na_cor_que_o_ordinal_diz() -> None:
    """«amarelo (o sexto)», «o amarelo, o sexto tom», «6 é amarelo»: a casa de `tons_da_guia`."""
    from hefesto_dualsense4unix.interface.pacotes import a04_iluminacao

    guia = list(a04_iluminacao.tons_da_guia())
    erros = []
    for onde, celula in _as_celulas():
        citadas = [(m[1], ORDINAIS[m[2]], m[0]) for m in re.finditer(
            rf"\b({CORES}),? \(?o ({'|'.join(ORDINAIS)})\b(?! passo)", celula)]
        citadas += [(m[2], int(m[1]), m[0])
                    for m in re.finditer(rf"(?<!número )\b([1-9]) é ({CORES})\b", celula)]
        for nome, posicao, trecho in citadas:
            tom = _o_tom(nome)
            if tom is None or not 0 < posicao <= len(guia) or guia[posicao - 1] != tom:
                erros.append(f"{onde} → «{trecho}»")
    assert not erros, "\n".join(erros)


def test_o_acervo_conta_as_casas_que_a_guia_tem() -> None:
    """«onze quadradinhos», «os onze tons», «o quinto dos onze»: a conta é a de `tons_da_guia`."""
    from hefesto_dualsense4unix.interface.pacotes import a04_iluminacao

    casas = len(a04_iluminacao.tons_da_guia())
    erros = [f"{onde} → «{m[0]}»" for onde, celula in _as_celulas()
             for m in re.finditer(rf"\b({EXTENSOS}) (quadradinhos|tons)\b"
                                  rf"|\bo (?:{'|'.join(ORDINAIS)}) dos ({EXTENSOS})\b",
                                  celula, re.IGNORECASE)
             if POR_EXTENSO[(m[1] or m[3]).lower()] != casas]
    assert not erros, "\n".join(erros)


def test_nenhuma_celula_da_guia_cita_cor_que_a_guia_nao_tem() -> None:
    """O ciano saiu da guia (`SAI_DA_GUIA`): na célula da «Cor», só o «Modo automático» é ciano."""
    erros = []
    for onde, celula in _as_celulas():
        if not DA_GUIA.search(celula):
            continue
        sem_o_botao = DO_BOTAO_AUTOMATICO.sub("", celula)
        erros += [f"{onde} → «{m[0]}»" for m in re.finditer(
            r"[^.;\n]{0,50}\b([Cc]iano|verde-limão|verde-água)\b[^.;\n]{0,30}", sem_o_botao)]
    assert not erros, "\n".join(erros)


def test_o_codigo_de_cor_e_a_dica_da_linha_cor_e_nao_um_texto_embaixo() -> None:
    """O hexadecimal saiu da tela em 16/10/2026: é a dica da casa «Cor» (`data-campo="hex"`).

    E a cor de cada controle se marca pela linha embaixo do quadradinho, na cor do plástico
    (D-2909-A-LINHA-DA-COR-DO-DONO): a borda da escolhida saiu.
    """
    erros = []
    for onde, celula in _as_celulas():
        erros += [f"{onde} → «{m[0]}»" for m in CODIGO_ESCRITO.finditer(celula)]
        for frase in re.split(r"[.;\n]", celula):
            if re.search(r"\bborda\b", frase) and (
                    re.search(r"quadradinho|«Cor»|\btom escolhido", frase)
                    or re.search(rf"\bborda\b[^.;]*\b(no|na) ({CORES})\b", frase)):
                erros.append(f"{onde} → «{frase.strip()[:120]}»")
    assert not erros, "\n".join(erros)


def test_o_rgb_com_o_brilho_e_o_da_conta_do_produto() -> None:
    """«a 50%, o azul `[0, 0, 255]` vem `[0, 0, 153]`»: o `rgb` é pós-brilho, pela conta do dono."""
    from hefesto_dualsense4unix.core.led_control import LedSettings

    achados = [m for _onde, celula in _as_celulas()
               for m in re.finditer(rf"a (\d+)%, o ({CORES}) {RGB} vem {RGB}", celula)]
    assert achados, "o acervo perdeu o exemplo do rgb abaixo de 100%"
    erros = []
    for m in achados:
        tom = _o_tom(m[2])
        aceso = (int(m[6]), int(m[7]), int(m[8]))
        if (tom != (int(m[3]), int(m[4]), int(m[5])) or tom is None
                or LedSettings(lightbar=tom).apply_brightness(int(m[1]) / 100).lightbar != aceso):
            erros.append(m[0])
    assert not erros, "\n".join(erros)
