#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib
import re
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

from hefesto_dualsense4unix.interface import regua_do_mockup as regua

PILOTO = RAIZ / "src/hefesto_dualsense4unix/interface/hefesto_vivo.py"

PAGINA = """<html><head><title>Hefesto — aba DE PROVA</title></head><body>
<div data-controle="p1">
  <svg id="desenho" data-campo="desenho" data-hef-alvo="atributo"
       data-hef-atributo="data-colorway" data-colorway="cosmic-red"
       width="20" height="20" xmlns="http://www.w3.org/2000/svg">
    <style>
      svg[data-colorway="cosmic-red"] .z-casca{fill:#ae335a}
      svg[data-colorway="white"] .z-casca{fill:#edeef0}
    </style>
    <rect id="casca" class="z-casca" width="20" height="20" fill="#3a3f4b"/>
    <rect id="crua" width="20" height="20" fill="#3a3f4b"/>
  </svg>
  <i id="mau-hef" data-campo="mau-hef" data-hef-alvo="atributo"
     data-hef-atributo="data-hef-classe"></i>
  <i id="mau-estilo" data-campo="mau-estilo" data-hef-alvo="atributo"
     data-hef-atributo="style" style="--plastico:#ae335a"></i>
  <i id="mau-endereco" data-campo="mau-endereco" data-hef-alvo="atributo"
     data-hef-atributo="data-campo"></i>
  <i id="bom-title" data-campo="bom-title" data-hef-alvo="atributo"
     data-hef-atributo="title" title="o que o desenho congelou"></i>
</div>
</body></html>"""

ROTEIRO = """
(function(){
  const fora = {};
  const svg = document.getElementById('desenho');
  const casca = document.getElementById('casca');
  const crua = document.getElementById('crua');
  const pinta = function(v){ return window.__hef.pintar({colunas: {p1: {
      desenho: v, 'mau-hef': 'x', 'mau-estilo': 'color:red',
      'mau-endereco': 'trocado'}}}); };
  fora.virgem = JSON.parse(LEITOR_AQUI);
  fora.fill_cosmic = getComputedStyle(casca).fill;
  fora.fill_crua = getComputedStyle(crua).fill;
  fora.n1 = pinta('white');
  fora.attr = svg.getAttribute('data-colorway');
  fora.fill_white = getComputedStyle(casca).fill;
  fora.tem_casca = (document.getElementById('casca') !== null);
  fora.mau_hef = document.getElementById('mau-hef').getAttribute('data-hef-classe');
  fora.mau_estilo = document.getElementById('mau-estilo').getAttribute('style');
  fora.mau_endereco = document.getElementById('mau-endereco').getAttribute('data-campo');
  fora.depois = JSON.parse(LEITOR_AQUI);
  fora.n2 = pinta('white');
  fora.n3 = pinta('');
  fora.tem_attr = svg.hasAttribute('data-colorway');
  fora.fill_apagado = getComputedStyle(casca).fill;
  fora.n4 = pinta('');
  fora.n5 = pinta('—');
  fora.n6 = pinta('galactic-purple');
  fora.fill_nao_embutido = getComputedStyle(casca).fill;
  // O `title` NUM TIQUE PRÓPRIO, para não mexer no `n1`: os números acima medem
  // que só o `desenho` pinta entre os quatro endereços daquele pacote.
  fora.n7 = window.__hef.pintar({colunas: {p1: {'bom-title': 'Ficticio01'}}});
  fora.bom_title = document.getElementById('bom-title').getAttribute('title');
  return JSON.stringify(fora);
})()
"""


def _constante(nome: str) -> str:
    achou = re.search(rf'^{nome} = r"""(.*?)"""$',
                      PILOTO.read_text(encoding="utf-8"), re.S | re.M)
    assert achou, f"o piloto perdeu o {nome} — não há o que testar"
    return achou.group(1)


RAMO_DO_PINTOR = re.compile(r"\n    if\(alvo === 'atributo'\)\{.*?\n    \}\n", re.S)


def _rodar_no_webkit(bootstrap: str, roteiro: str) -> dict:
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")

    saiu: list[str] = []
    janela = Gtk.OffscreenWindow()
    view = WebKit2.WebView()
    janela.add(view)
    janela.show_all()

    def guardou(v: object, res: object) -> None:
        try:
            saiu.append(v.evaluate_javascript_finish(res).to_string())
        except Exception as e:  # pragma: no cover
            saiu.append(f"ERRO {e}")
        Gtk.main_quit()

    def instalou(v: object, res: object) -> None:
        try:
            v.evaluate_javascript_finish(res)
        except Exception as e:  # pragma: no cover
            saiu.append(f"ERRO no bootstrap: {e}")
            Gtk.main_quit()
            return
        v.evaluate_javascript(roteiro, -1, None, None, None, guardou)

    def carregou(v: object, evento: object) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            v.evaluate_javascript(bootstrap, -1, None, None, None, instalou)

    view.connect("load-changed", carregou)
    view.load_html(PAGINA, "file:///")
    guarda = GLib.timeout_add(20000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert saiu, "o WebKit não respondeu em 20 s"
    assert not saiu[0].startswith("ERRO"), saiu[0]
    return dict(json.loads(saiu[0]))


@pytest.fixture(scope="module")
def medido() -> dict:
    roteiro = ROTEIRO.replace("LEITOR_AQUI", f"({_constante('LER_CAMPOS').strip()})")
    return _rodar_no_webkit(_constante("BOOTSTRAP"), roteiro)


def _tela(linhas: list) -> dict[str, str]:
    return {f"{x[1]}·{x[0]}": str(x[3]) for x in linhas}


def _arquivo() -> dict[str, str]:
    return {c.endereco: c.valor for c in regua._campos_cravados(PAGINA)}


def test_o_atributo_e_escrito_e_o_desenho_troca_de_cor(medido: dict) -> None:
    assert medido["attr"] == "white", (
        "o alvo não escreveu o `data-colorway` — os 181 SVGs continuam "
        "inalcançáveis")
    assert medido["fill_cosmic"] != medido["fill_white"], (
        f"o atributo mudou e a COR não: {medido['fill_cosmic']} → "
        f"{medido['fill_white']}. Um atributo que não repinta o desenho não "
        f"cumpre a lei — quem usa olha a tela, não o DOM")
    assert medido["fill_white"] == "rgb(237, 238, 240)", (
        f"o White do mapa é #edeef0; a casca ficou {medido['fill_white']}")
    assert medido["tem_casca"] is True, (
        "o desenho foi engolido — escrever num `<svg>` pelo ramo padrão apaga "
        "os filhos dele")


def test_a_contagem_de_pinturas_nao_mente(medido: dict) -> None:
    assert medido["n1"] == 1, (
        f"a primeira pintura contou {medido['n1']} em vez de 1 — só o "
        f"`desenho` podia ter sido escrito; os três `mau-*` são recusados")
    assert medido["n2"] == 0, "pintar o mesmo valor de novo tem de contar 0"
    assert medido["n3"] == 1, "apagar um atributo que existia é UMA pintura"
    assert medido["n4"] == 0, "apagar o que já está apagado tem de contar 0"
    assert medido["n5"] == 0, (
        "o travessão apaga como o vazio — sobre um atributo já ausente ele "
        "não pode contar pintura")


def test_o_title_e_canal_de_pintura_e_nao_so_uma_lista(medido: dict) -> None:
    assert medido["n7"] == 1, (
        f"o pacote escreveu no `title` e o piloto contou {medido['n7']} "
        "pintura(s) — a guarda voltou a recusar o nome em silêncio")
    assert medido["bom_title"] == "Ficticio01", (
        f"a dica ficou em {medido['bom_title']!r} — o produto não trocou o "
        "texto que o desenho congelou")


def test_o_vazio_apaga_o_atributo_e_o_desenho_cai_no_fill_cru(medido: dict) -> None:
    assert medido["tem_attr"] is False, (
        "o vazio tinha de REMOVER o atributo, e ele continua lá")
    assert medido["fill_apagado"] == medido["fill_crua"] == "rgb(58, 63, 75)", (
        f"sem colorway o desenho tinha de cair no `fill` cru "
        f"({medido['fill_crua']}), e ficou em {medido['fill_apagado']}")


def test_o_colorway_que_a_folha_nao_traz_da_o_mesmo_cinza(medido: dict) -> None:
    assert medido["n6"] == 1, "o atributo foi escrito — a pintura conta"
    assert medido["fill_nao_embutido"] == medido["fill_crua"], (
        "a folha desta página só traz `cosmic-red` e `white`; um "
        "`galactic-purple` escrito na casca tinha de cair no cinza cru")


def test_a_guarda_recusa_o_prefixo_do_piloto_o_estilo_e_o_endereco(
        medido: dict) -> None:
    assert medido["mau_hef"] is None, (
        "um `data-hef-*` foi escrito — o prefixo do piloto está aberto, e com "
        "ele o selo da visita")
    assert medido["mau_estilo"] == "--plastico:#ae335a", (
        f"o `style` foi reescrito ({medido['mau_estilo']!r}) — a cor do "
        f"plástico que outro alvo pinta neste elemento seria apagada")
    assert medido["mau_endereco"] == "mau-endereco", (
        "o `data-campo` foi reescrito — o alvo mudou o próprio endereço")


def test_a_regua_e_o_leitor_de_tela_leem_o_mesmo_atributo(medido: dict) -> None:
    assert _tela(medido["virgem"]) == _arquivo(), (
        "a régua e o leitor de tela discordam sobre a página virgem")


def test_depois_da_pintura_a_regua_da_produto(medido: dict) -> None:
    cravados = regua._campos_cravados(PAGINA)
    vivos = [str(x[3]) for x in medido["depois"]]
    selos = [bool(x[4]) for x in medido["depois"]]
    vereditos = regua._classificar(
        cravados, vivos, {("p1", "desenho"): "white"}, selos)
    (desenho,) = [v for v in vereditos if v.campo.chave == "desenho"]
    assert desenho.classe == regua.PRODUTO, (
        f"o produto pintou o desenho e a régua disse {desenho.classe}: "
        f"{desenho.nota}")


def test_o_vazio_declarado_nao_vira_travessao_na_comparacao() -> None:
    campo = regua._Campo(chave="desenho", dono="p1", alvo="atributo", valor="")
    assert regua._declarado_neste_elemento(campo, regua.TRAVESSAO) == ""


def test_a_mordida_do_pintor_sem_o_ramo_a_tela_fica_no_mockup() -> None:
    inteiro = _constante("BOOTSTRAP")
    mutilado, quantos = RAMO_DO_PINTOR.subn("\n", inteiro)
    assert quantos == 1, (
        "a mordida não achou o ramo do alvo `atributo` no BOOTSTRAP — o teste "
        "não morde mais nada")

    roteiro = ROTEIRO.replace("LEITOR_AQUI", f"({_constante('LER_CAMPOS').strip()})")
    sem_cura = _rodar_no_webkit(mutilado, roteiro)
    assert sem_cura["attr"] == "cosmic-red", (
        "com o ramo arrancado o atributo ainda andou — a cura não é este ramo")
    assert sem_cura["tem_casca"] is False, (
        "com o ramo arrancado o desenho tinha de ser engolido pelo texto, e "
        "ele sobreviveu — o teste está medindo outra coisa")


