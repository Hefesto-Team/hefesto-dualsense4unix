"""A fita da aba 09 diz o controle que está NA MESA, nunca o do mockup."""
from __future__ import annotations

import importlib.util
import pathlib
import re

import pytest


from hefesto_dualsense4unix.interface import onde
from hefesto_dualsense4unix.interface import pacotes
from hefesto_dualsense4unix.interface.pacotes import a09_sistema

RAIZ = pathlib.Path(onde.RAIZ)
ENSAIO = onde.ENSAIO / "09-sistema.html"
GERADOR = RAIZ / "src/hefesto_dualsense4unix/interface/aba09.py"

MESA_DO_USUARIO = [
    {"pref": "p1", "uniq": "aa11", "jogador": 1, "cor": "white", "nome": "White",
     "via": "USB", "transporte": "usb", "alvo": True, "mascara": "DualSense"},
    {"pref": "p2", "uniq": "bb22", "jogador": 2, "cor": "", "nome": "Não sei",
     "via": "BT", "transporte": "bt", "alvo": False, "mascara": "DualSense"},
]

DO_MOCKUP = ("Cosmic Red", "Starlight Blue", "#ae335a", "#7eb8d4")


def _regua():
    """A régua da identidade, carregada do script que a define."""
    caminho = RAIZ / "scripts/check_identidade_vem_de_cima.py"
    if not caminho.exists():
        pytest.skip("`scripts/check_identidade_vem_de_cima.py` não está nesta árvore")
    spec = importlib.util.spec_from_file_location("_regua_identidade", caminho)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_o_endereco_nao_pousou_no_involucro() -> None:
    """Sem a barra (02/12/2026), o ensaio não endereça chips e guarda o do Perfil ativo."""
    x = ENSAIO.read_text(encoding="utf-8")
    assert 'data-campo="fita-chips"' not in x and 'data-campo="fita-chip"' not in x, (
        "o ensaio da 09 voltou a endereçar a barra «Selecionar», que saiu de todas as abas")
    assert 'data-campo="perfil"' in x, "o Perfil ativo perdeu o endereço"


def test_a_regua_da_identidade_nao_acha_nada_na_09() -> None:
    """Zero congelados de identidade no ensaio da 09. É o `PRONTO É` da spec."""
    regua = _regua()
    achados = regua.congelados_de(ENSAIO, regua.nomes_de_colorway())
    assert achados == [], "\n".join(f"{ln}: {oq} -> {tr}" for ln, oq, tr in achados)


def test_o_gerador_e_o_pacote_escrevem_o_mesmo_nome() -> None:
    """O endereço está escrito em DOIS arquivos, e eles têm de casar."""
    fonte = GERADOR.read_text(encoding="utf-8")
    for nome, valor in (("CAMPO_DA_FITA", a09_sistema.CAMPO_DA_FITA),
                        ("CAMPO_DO_CHIP", a09_sistema.CAMPO_DO_CHIP)):
        m = re.search(rf'^{nome} = "([^"]+)"', fonte, re.M)
        assert m, f"`{nome}` sumiu de `aba09.py`"
        assert m.group(1) == valor, (
            f"`{nome}` é {m.group(1)!r} no gerador e {valor!r} no pacote")


def test_a_fita_viva_nomeia_o_controle_da_mesa() -> None:
    """Com o ensaio, o chip do cabo diz `White` e traz a cor do plástico."""
    saida = a09_sistema._html_da_fita(MESA_DO_USUARIO)
    assert "White" in saida
    assert "--plastico:" in saida


def test_a_fita_viva_nao_traz_um_nome_do_mockup() -> None:
    """Nenhum dos dois controles do desenho aparece — nem por nome, nem por hex."""
    saida = a09_sistema._html_da_fita(MESA_DO_USUARIO)
    for agulha in DO_MOCKUP:
        assert agulha not in saida, f"o mockup falou pela máquina: {agulha}"


def test_o_controle_sem_cor_nao_ganha_cor_inventada() -> None:
    """Campo sem informação não mostra nada — regra de produto."""
    saida = a09_sistema._html_da_fita(MESA_DO_USUARIO)
    chips = re.findall(r'<label class="chip[^"]*" data-campo="fita-chip"[^>]*>', saida)
    assert len(chips) == 2, f"esperava dois chips de controle, achei {len(chips)}"
    assert "--plastico:" in chips[0], "o controle do cabo perdeu a cor que foi lida"
    assert "--plastico:" not in chips[1], (
        "o controle do rádio ganhou uma cor que ninguém leu")
    assert "plastico" not in chips[1].split("data-campo")[0], (
        "o chip sem cor manteve a classe `plastico` e continua com a borda colorida")
    assert "title=" not in chips[1], (
        f"o chip sem cor voltou a ter dica — a confissão saiu da tela: {chips[1]}")


def test_o_chip_sem_leitura_nao_diz_nao_sei_nem_travessao() -> None:
    """`Não sei` é a AUSÊNCIA de leitura, não um nome — e `—` também não."""
    from hefesto_dualsense4unix.app.actions.home_actions import palavra_do_transporte

    saida = a09_sistema._html_da_fita(MESA_DO_USUARIO)
    segundo = saida[saida.rindex("<label class=\"chip"):]
    assert "Não sei" not in segundo
    assert "—" not in segundo
    palavra = palavra_do_transporte("bt")
    assert segundo.count(palavra) == 1, f"o transporte saiu duas vezes: {segundo}"


def test_mesa_vazia_nao_apaga_a_fita() -> None:
    """Sem controle na mesa a fita não se mexe."""
    assert a09_sistema._html_da_fita([]) == ""


def test_o_pacote_emite_o_endereco_da_fita(monkeypatch: pytest.MonkeyPatch) -> None:
    """O `pacote()` da aba 09 devolve a chave, e a chave não vem vazia."""
    monkeypatch.setattr(a09_sistema, "_leitura", lambda ctx: None)
    monkeypatch.setattr(a09_sistema._tela, "pacote", lambda leitura: {"valores": {}})
    ctx = pacotes.Contexto(state={}, mesa=MESA_DO_USUARIO, conectados=[], estados={})
    fora = a09_sistema.pacote(ctx)
    assert a09_sistema.CAMPO_DA_FITA in fora, (
        "o pacote parou de emitir a fita — a tela volta a mostrar o desenho")
    assert "White" in str(fora[a09_sistema.CAMPO_DA_FITA])


def test_o_endereco_atravessa_o_normalizar() -> None:
    """A chave chega ao JS como campo solto, e não é comida no caminho."""
    fora = pacotes.normalizar({a09_sistema.CAMPO_DA_FITA: "<b>x</b>"})
    assert fora["mesa"][a09_sistema.CAMPO_DA_FITA] == "<b>x</b>"
