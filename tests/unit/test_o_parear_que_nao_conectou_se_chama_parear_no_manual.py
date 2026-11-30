"""O passo a passo do parear nomeia só os botões e as frases que a aba Conexões desenha.

A sprint O-PAREAR-QUE-NAO-CONECTOU-SE-CHAMA-PAREAR-NO-MANUAL-01, 30/11/2026. A fonte viva são os
rótulos da aba: os textos dos `<button>` da página publicada `08-conexoes.html` e as constantes de
`a08_conexoes.py` que o código põe dentro de um `<button>`. Todo nome em negrito do passo a passo
«Parear pela aba Conexões» do `docs/usage/bluetooth.md` tem de ser um deles, fora o nome da aba
(lido da lista de abas) e os botões do controle; toda frase entre «» tem de ser uma constante da
aba.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[2]
_INTERFACE = _RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
_CODIGO = _INTERFACE / "pacotes" / "a08_conexoes.py"
_PAGINA = _INTERFACE / "paginas" / "08-conexoes.html"  # (noqa-acento)
_ABAS = _INTERFACE / "monta.py"
_MANUAL = _RAIZ / "docs" / "usage" / "bluetooth.md"

_TITULO = "## Parear pela aba Conexões"
_BOTOES_DO_CONTROLE = {"PS", "Create", "PS + Create"}

_BOTAO = re.compile(r"<button\b[^>]*>(.*?)</button>", re.DOTALL)
_TAG = re.compile(r"<[^>]+>")
_CONSTANTE_NO_BOTAO = re.compile(r"<button\b[^>]*>\{([A-Z_][A-Z0-9_]*)\}</button>")
_NEGRITO = re.compile(r"\*\*([^*]+)\*\*")
_ENTRE_ASPAS = re.compile(r"«([^»]+)»")
_BOTAO_DA_LINHA_QUE_NAO_CONECTOU = re.compile(
    r'<button\b[^>]*\bdata-linha="nao-conectou-[^"]*"[^>]*>(.*?)</button>', re.DOTALL
)


def _junta(texto: str) -> str:
    return " ".join(texto.split())


def as_constantes_de_texto(codigo: str) -> dict[str, str]:
    """As atribuições de módulo `NOME = "texto"` do código."""
    achadas: dict[str, str] = {}
    for no in ast.parse(codigo).body:
        if (
            isinstance(no, ast.Assign)
            and isinstance(no.value, ast.Constant)
            and isinstance(no.value.value, str)
        ):
            for alvo in no.targets:
                if isinstance(alvo, ast.Name):
                    achadas[alvo.id] = no.value.value
    return achadas


def os_rotulos_de_botao(codigo: str, pagina: str) -> set[str]:
    """Os textos dos botões da página publicada e as constantes que o código põe em botão."""
    da_pagina = {_junta(_TAG.sub("", t)) for t in _BOTAO.findall(pagina)}
    constantes = as_constantes_de_texto(codigo)
    do_codigo = {
        constantes[nome] for nome in _CONSTANTE_NO_BOTAO.findall(codigo) if nome in constantes
    }
    return {r for r in da_pagina | do_codigo if r and "${" not in r}


def os_nomes_das_abas(codigo_das_abas: str) -> set[str]:
    for no in ast.parse(codigo_das_abas).body:
        if isinstance(no, ast.Assign) and any(
            isinstance(a, ast.Name) and a.id == "ABAS" for a in no.targets
        ):
            lista = ast.literal_eval(no.value)
            return {nome for nome, _ in lista}
    raise AssertionError("interface/monta.py perdeu a lista ABAS")


def o_passo_a_passo(manual: str) -> str:
    assert _TITULO in manual, f"o manual perdeu a seção {_TITULO!r}"
    return manual.split(_TITULO, 1)[1].split("\n## ", 1)[0]


def as_falhas(manual: str, codigo: str, pagina: str, codigo_das_abas: str) -> list[str]:
    secao = o_passo_a_passo(manual)
    rotulos = os_rotulos_de_botao(codigo, pagina)
    abas = os_nomes_das_abas(codigo_das_abas)
    frases = set(as_constantes_de_texto(codigo).values())
    falhas = []
    for nome in _NEGRITO.findall(_junta(secao)):
        if nome not in rotulos | abas | _BOTOES_DO_CONTROLE:
            falhas.append(f"**{nome}** não é botão, aba nem botão do controle da aba Conexões")
    for frase in _ENTRE_ASPAS.findall(_junta(secao)):
        if frase not in frases:
            falhas.append(f"«{frase}» não é frase que a aba Conexões desenha")
    return falhas


def _vivos() -> tuple[str, str, str, str]:
    return (
        _MANUAL.read_text(encoding="utf-8"),
        _CODIGO.read_text(encoding="utf-8"),
        _PAGINA.read_text(encoding="utf-8"),
        _ABAS.read_text(encoding="utf-8"),
    )


def test_o_passo_a_passo_nomeia_so_o_que_a_aba_desenha() -> None:
    falhas = as_falhas(*_vivos())
    assert not falhas, "docs/usage/bluetooth.md: " + "; ".join(falhas)


def test_a_regua_enxerga_o_procurar_e_o_parear_na_aba() -> None:
    _, codigo, pagina, _ = _vivos()
    rotulos = os_rotulos_de_botao(codigo, pagina)
    assert {"Procurar", "Parear"} <= rotulos, sorted(rotulos)[:40]
    assert "Tentar de Novo" not in rotulos


def test_a_regua_nao_passa_vazia() -> None:
    manual, *_ = _vivos()
    assert len(_NEGRITO.findall(_junta(o_passo_a_passo(manual)))) >= 3
    assert _ENTRE_ASPAS.findall(_junta(o_passo_a_passo(manual)))


def test_o_passo_antigo_reprova() -> None:
    manual, codigo, pagina, abas = _vivos()
    antigo = (
        "3. O controle aparece na lista. Clique em **Parear** na linha dele. Se não\n"
        "   conectar, a linha diz «Não Conectou», e **Tentar de Novo** reabre a espera.\n"
    )
    nova = o_passo_a_passo(manual)
    de_mentira = manual.replace(nova, "\n\n" + antigo + "\n")
    falhas = as_falhas(de_mentira, codigo, pagina, abas)
    assert any("Tentar de Novo" in f for f in falhas), falhas
    assert any("Não Conectou" in f for f in falhas), falhas


def test_a_regua_le_o_codigo_e_a_pagina_e_nao_o_manual() -> None:
    manual, codigo, pagina, abas = _vivos()
    sem_parear_na_pagina = pagina.replace(">Parear<", ">Conectar<")
    assert sem_parear_na_pagina != pagina
    assert not as_falhas(manual, codigo, sem_parear_na_pagina, abas)
    sem_parear_no_codigo = codigo.replace('PAREAR = "Parear"', 'PAREAR = "Conectar"')
    assert sem_parear_no_codigo != codigo
    assert not as_falhas(manual, sem_parear_no_codigo, pagina, abas)
    falhas = as_falhas(manual, sem_parear_no_codigo, sem_parear_na_pagina, abas)
    assert any("**Parear**" in f for f in falhas), falhas


def os_rotulos_da_linha_que_nao_conectou(pagina: str) -> set[str]:
    """Os textos dos botões das linhas «nao-conectou-…» da página publicada."""
    return {_junta(_TAG.sub("", t)) for t in _BOTAO_DA_LINHA_QUE_NAO_CONECTOU.findall(pagina)}


def o_botao_que_o_manual_da_a_linha_que_nao_conectou(manual: str, codigo: str) -> str | None:
    """O primeiro negrito do passo a passo depois do selo «Não conectou» (lido do código)."""
    selo = as_constantes_de_texto(codigo)["NAO_CONECTOU"]
    secao = _junta(o_passo_a_passo(manual))
    if f"«{selo}»" not in secao:
        return None
    achado = _NEGRITO.search(secao.split(f"«{selo}»", 1)[1])
    return achado.group(1) if achado else None


def test_o_botao_da_linha_que_nao_conectou_e_o_que_o_manual_nomeia() -> None:
    manual, codigo, pagina, _ = _vivos()
    rotulos = os_rotulos_da_linha_que_nao_conectou(pagina)
    assert rotulos, "08-conexoes.html perdeu a linha que não conectou: a régua passaria vazia"
    assert rotulos == {o_botao_que_o_manual_da_a_linha_que_nao_conectou(manual, codigo)}, rotulos


def test_o_rotulo_trocado_so_na_linha_que_nao_conectou_reprova() -> None:
    manual, codigo, pagina, _ = _vivos()
    de_mentira = re.sub(
        r'(data-linha="nao-conectou-[^"]*"[^>]*>)Parear(</button>)', r"\1Tentar\2", pagina
    )
    assert de_mentira != pagina
    assert os_rotulos_da_linha_que_nao_conectou(de_mentira) == {"Tentar"}
    assert o_botao_que_o_manual_da_a_linha_que_nao_conectou(manual, codigo) == "Parear"
    assert "Parear" in os_rotulos_de_botao(codigo, de_mentira)
