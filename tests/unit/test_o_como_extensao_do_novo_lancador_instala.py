"""O «Como extensão» do novo lançador instala a extensão.

Sprint O-COMO-EXTENSAO-DO-NOVO-LANCADOR-INSTALA-A-EXTENSAO-01.

Medido em 19/11/2026: o seletor «Do sistema | Como extensão» da janela Adicionar um lançador
não levava valor nenhum (sem ``data-linha``, sem gesto), e o «Adicionar» gravava um lançador do
sistema nos dois ramos; o botão dizia «Escolher a pasta…» nos dois e abria o seletor de
``.desktop``.
A cura: o seletor leva ``lanc-novo-como`` na forma, o botão e o campo trocam o rótulo e a dica a
cada ramo, e no ramo da extensão o botão e o «Adicionar» chamam o instalador do quadro Extensões
(``_instalar_a_modificacao``), sem segundo caminho de instalação.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- o ``data-linha`` tirado do seletor reprova
  ``test_o_seletor_leva_o_ramo_na_forma_e_o_botao_diz_o_que_abre`` (e, na página regerada,
  ``test_todo_seg_do_desenho_da_07_tem_destino``; a régua se prova em
  ``test_a_regua_do_seg_morde_o_seletor_sem_destino``);
- o ``_entra_como_extensao`` que devolve sempre ``False`` reprova
  ``test_o_adicionar_como_extensao_instala_e_nao_grava_lancador`` e
  ``test_o_botao_como_extensao_instala_a_pasta_escolhida``;
- o ``procurar_o_arquivo`` sem o desvio reprova
  ``test_o_botao_como_extensao_instala_a_pasta_escolhida``.
"""
from __future__ import annotations

import pathlib
import re
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    _a07,
    _entrada,
    _fonte,
    _Ponte,
    ctx,
    lar,
)

RAIZ = pathlib.Path(__file__).resolve().parents[2]
MOCKUP = RAIZ / "mockup" / "07-lancadores.html"
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface" / "experimental"
JANELA = (INTERFACE / "novo-lancador.html").read_text(encoding="utf-8")
SCRIPT = (INTERFACE / "comportamento.js").read_text(encoding="utf-8")
EXTENSAO = "extensao"  # (noqa-acento)


def _segs_sem_destino(doc: str) -> list[str]:
    """Todo ``.seg`` publicado leva valor na forma (um campo ``data-linha`` ou ``data-escolha``
    no mesmo campo) ou gesto em cada botão; o que não leva é um seletor que ninguém escuta."""
    sem = re.sub(r"<(style|script)\b[^>]*>.*?</\1>", "", doc, flags=re.S)
    soltos = []
    for achado in re.finditer(r'<div class="seg[^"]*"[^>]*>(.*?)</div>(.{0,400})', sem, re.S):
        botoes, depois = achado.group(1), achado.group(2)
        if 'data-gesto="' in botoes:
            continue
        if re.search(r'<input type="hidden" data-linha="[^"]+" data-escolha', depois):
            continue
        soltos.append(botoes[:60])
    return soltos


def test_o_seletor_leva_o_ramo_na_forma_e_o_botao_diz_o_que_abre() -> None:
    """D-2911-O-COMO-EXTENSAO-INSTALA-PELO-QUADRO-DAS-EXTENSOES."""
    escondido = (f'<input type="hidden" data-linha="{desenho.NOVO_COMO}" '
                 'data-escolha value="sistema">')
    assert escondido in JANELA
    assert 'data-valor="sistema"' in JANELA and 'data-valor="extensao"' in JANELA
    botao = re.search(r'<a class="btn" href="#novo-lancador"(.*?)</a>', JANELA, re.S).group(1)
    assert 'data-sistema="Escolher o arquivo…"' in botao
    assert 'data-extensao="Escolher a pasta…"' in botao
    assert botao.rstrip().endswith(">Escolher o arquivo…"), "o ramo de entrada diz o que abre"
    assert desenho.PROCURAR_O_ARQUIVO_ROTULO == "Escolher o arquivo…"


def test_o_campo_do_lugar_troca_a_dica_a_cada_ramo() -> None:
    campo = re.search(r'<input type="text" data-linha="lanc-novo-alvo"(.*?)>', JANELA,
                      re.S).group(1)
    assert "data-por-escolha" in campo
    assert "org.exemplo.emulador" in campo
    assert 'data-extensao="https://github.com/…' in campo and "a pasta da extensão" in campo


def test_o_script_do_seletor_preenche_o_campo_e_troca_o_texto() -> None:
    assert "input[type=hidden][data-escolha]" in SCRIPT and "[data-por-escolha]" in SCRIPT
    assert "el.dataset[v]" in SCRIPT and "el.placeholder = s" in SCRIPT


def test_todo_seg_do_desenho_da_07_tem_destino() -> None:
    assert _segs_sem_destino(MOCKUP.read_text(encoding="utf-8")) == []


def test_a_regua_do_seg_morde_o_seletor_sem_destino() -> None:
    doc = MOCKUP.read_text(encoding="utf-8")
    sem = doc.replace(f'data-linha="{desenho.NOVO_COMO}"', 'data-x="1"')
    assert _segs_sem_destino(sem), "a régua não viu o seletor sem destino"


@pytest.fixture
def declarou(monkeypatch) -> list[tuple[str, str]]:
    a07 = _a07()
    feitos: list[tuple[str, str]] = []

    def guardar(p: Any, rotulo: str, alvo: str, achar: Any) -> str:
        feitos.append((rotulo, alvo))
        return "guardado"

    monkeypatch.setattr(a07, "_guardar_onde_ele_esta", guardar)
    return feitos


def _forma(como: str, alvo: str, rotulo: str = "Meu") -> dict[str, Any]:
    return {"forma": {desenho.NOVO_COMO: como, desenho.NOVO_ROTULO: rotulo,
                      desenho.NOVO_ALVO: alvo}}


def test_o_adicionar_como_extensao_instala_e_nao_grava_lancador(
        lar, ctx, tmp_path, declarou) -> None:  # noqa: F811
    a07 = _a07()
    saida = a07.adicionar_lancador(ctx, _forma(EXTENSAO, str(_fonte(tmp_path))), _Ponte())
    assert "Toque instalada" in saida["recado"]
    assert _entrada(lar, "toque") is not None
    assert declarou == [], "o ramo da extensão gravou um lançador do sistema"


def test_o_adicionar_do_sistema_segue_gravando_o_lancador(
        lar, ctx, tmp_path, declarou) -> None:  # noqa: F811
    a07 = _a07()
    saida = a07.adicionar_lancador(ctx, _forma("sistema", "emulador"), _Ponte())
    assert saida["recado"] == "guardado" and declarou == [("Meu", "emulador")]
    assert _entrada(lar, "toque") is None


def test_sem_o_campo_do_ramo_o_adicionar_segue_como_antes(
        lar, ctx, tmp_path, declarou) -> None:  # noqa: F811
    a07 = _a07()
    a07.adicionar_lancador(
        ctx, {"forma": {desenho.NOVO_ROTULO: "Meu", desenho.NOVO_ALVO: "emulador"}}, _Ponte())
    assert declarou == [("Meu", "emulador")]


def test_o_adicionar_como_extensao_sem_lugar_pede_o_endereco(lar, ctx, declarou) -> None:  # noqa: F811
    a07 = _a07()
    with pytest.raises(RuntimeError, match="Digite o endereço da extensão"):
        a07.adicionar_lancador(ctx, _forma(EXTENSAO, ""), _Ponte())
    assert declarou == []


def test_a_recusa_do_instalador_chega_pelo_ramo_da_extensao(lar, ctx, tmp_path, declarou) -> None:  # noqa: F811
    a07 = _a07()
    with pytest.raises(RuntimeError):
        a07.adicionar_lancador(ctx, _forma(EXTENSAO, str(tmp_path / "nao-existe")), _Ponte())
    assert declarou == [] and a07._MEXIDA.recusa_do_instalar[0] == str(tmp_path / "nao-existe")


def test_o_botao_como_extensao_instala_a_pasta_escolhida(
        lar, ctx, tmp_path, declarou) -> None:  # noqa: F811
    a07 = _a07()
    pasta = _fonte(tmp_path)
    saida = a07.procurar_o_arquivo(
        ctx, _forma(EXTENSAO, ""), _Ponte(str(pasta / "hefesto-mod.json")))
    assert "Toque instalada" in saida["recado"] and _entrada(lar, "toque") is not None
    assert declarou == []


def test_o_botao_como_extensao_cancelado_nao_fala_nem_instala(
        lar, ctx, tmp_path, declarou) -> None:  # noqa: F811
    a07 = _a07()
    assert a07.procurar_o_arquivo(ctx, _forma(EXTENSAO, ""), _Ponte(None)) is None
    assert _entrada(lar, "toque") is None


def test_o_botao_do_sistema_segue_pedindo_o_desktop(lar, ctx, tmp_path, declarou) -> None:  # noqa: F811
    a07 = _a07()
    pedidos: list[tuple[str, str]] = []

    class _Seletor(_Ponte):
        def escolher_arquivo(self, titulo: str, padrao: str = "", sugestao: str = "") -> str | None:
            pedidos.append((titulo, padrao))
            return None

    assert a07.procurar_o_arquivo(ctx, _forma("sistema", ""), _Seletor()) is None
    assert pedidos == [(a07.TITULO_DO_SELETOR, "*.desktop")]
