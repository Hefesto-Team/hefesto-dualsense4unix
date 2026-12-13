from __future__ import annotations

import copy
import json
import pathlib
import re
from typing import Any

import pytest

from hefesto_dualsense4unix.core import acessivel
from hefesto_dualsense4unix.core import acoes_de_botao as ab
from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.mods import opcoes
from hefesto_dualsense4unix.mods.manifesto import Manifesto
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    ctx,
    lar,
)
from tests.unit.test_a_janela_da_extensao_age_e_gere_os_aparelhos import (  # noqa: F401
    _Ponte,
    janela,
)
from tests.unit.apoio_a_linha_sem_aparelho_fica_a_direita_do_parear import (  # noqa: F401
    no_webkit,
    pagina_fresca,
)

MOD = "toque"
JOGO = "steam_app_1"
TERCAS = ["touchpad_left_press", "touchpad_middle_press", "touchpad_right_press"]
DA_EXTENSAO = ["__PRENDER_CLIQUE__", "__AUTO_CLIQUE__", "__ALTERNAR_ROLAGEM__"]
CLICKER = {"triangle": "KEY_SPACE", "circle": "BTN_RIGHT", "cross": "BTN_LEFT",
           "square": "__PRENDER_CLIQUE__", "r1": "BTN_MIDDLE", "r2": "__AUTO_CLIQUE__",
           "r3": "__ALTERNAR_ROLAGEM__", "options": "KEY_ESC",
           **dict.fromkeys(TERCAS, "BTN_LEFT")}
VISUAL = {**CLICKER, "triangle": "KEY_H", "circle": "KEY_ESC", "square": "KEY_LEFTCTRL",
          "r1": "KEY_PAGEUP", "options": "KEY_TAB"}
LIVRE = {**CLICKER, "triangle": "__NADA__", "r1": "__NADA__"}
OPCOES = [
    {"id": "ligada", "rotulo": "Ligada", "tipo": "ligado", "padrao": False},  # (noqa-acento)
    {"id": "mao", "rotulo": "Mão", "tipo": "escolha",  # (noqa-acento)
     "escolhas": ["Direita", "Esquerda"], "padrao": "Direita", "grupo": "Mão"},  # (noqa-acento)
    {"id": "rolagem_com_o_acorde", "rotulo": "Rolagem com", "tipo": "ligado",
     "padrao": True, "grupo": "Mão", "entradas": ["r1", "r2"],  # (noqa-acento)
     "entradas_juntas": True},
    {"id": "conjunto", "rotulo": "Conjunto", "tipo": "escolha", "forma": "chips",
     "escolhas": ["Clicker", "Visual novel", "Livre"],
     "padrao": "Clicker", "grupo": "Botões"},  # (noqa-acento)
    {"id": "botoes", "rotulo": "Botões", "tipo": "botao_acao", "grupo": "Botões",
     "botoes": ["triangle", "circle", "cross", "square", "r1", "r2", "r3", "options", *TERCAS],
     "acoes_da_extensao": DA_EXTENSAO, "outra_tecla": True, "conjuntos": "conjunto",
     "padrao": {"Clicker": CLICKER, "Visual novel": VISUAL, "Livre": LIVRE}},  # (noqa-acento)
    {"id": "outro_lado", "rotulo": "Outro lado", "tipo": "ligado", "padrao": False,  # (noqa-acento)
     "grupo": "Botões"},
    {"id": "botoes_do_outro_lado", "rotulo": "Outro lado", "tipo": "botao_acao",
     "grupo": "Botões", "da_chave": "outro_lado",
     "botoes": ["dpad_up", "dpad_left", "dpad_down", "dpad_right", "l1", "l2", "l3", "create"],
     "acoes_da_extensao": DA_EXTENSAO, "outra_tecla": True, "conjuntos": "conjunto",
     "padrao": {}},  # (noqa-acento)
]
EXTRA = {"mao": "mao", "abas": ["Mão", "Botões"], "chave": "ligada",  # (noqa-acento)
         "agora": ["controle", "linhas"]}


def _bruto(**mais: Any) -> dict[str, Any]:
    return {"id": MOD, "nome": "Toque", "versao": "1.0.0", "api": ">=2,<3",  # (noqa-acento)
            "licenca": "MIT", "tipos": ["processo"],
            "processo": {"executar": ["python3", "x.py"]},
            "permissoes": ["publicar:acessorios.estado"],  # (noqa-acento)
            "opcoes": copy.deepcopy(OPCOES), **EXTRA, **mais}  # (noqa-acento)


def _manifesto() -> Manifesto:
    return Manifesto.model_validate(_bruto())


def _opcao(bruto: dict[str, Any], ident: str) -> dict[str, Any]:
    return next(o for o in bruto["opcoes"] if o["id"] == ident)  # (noqa-acento)


def test_o_rascunho_com_as_pecas_passa_e_o_valor_guardado_e_o_token() -> None:
    m = _manifesto()
    botoes = next(o for o in m.opcoes if o.id == "botoes")
    assert botoes.escolhas_dos_conjuntos == ("Clicker", "Visual novel", "Livre")
    fabrica = opcoes.padrao_de(botoes)
    assert fabrica["Clicker"]["r2"] == "__AUTO_CLIQUE__"  # type: ignore[index]
    assert fabrica["Livre"]["triangle"] == "__NADA__"  # type: ignore[index]
    outro = next(o for o in m.opcoes if o.id == "botoes_do_outro_lado")
    assert set(opcoes.padrao_de(outro)["Clicker"].values()) == {"__NADA__"}  # type: ignore[index]


def _torto(como: str) -> dict[str, Any]:
    bruto = _bruto()
    botoes = _opcao(bruto, "botoes")
    if como == "botao":
        botoes["botoes"] = [*botoes["botoes"][:-1], "ps"]
    elif como == "token":
        botoes["padrao"]["Clicker"]["cross"] = "KEY_NAO_EXISTE"  # (noqa-acento)
    elif como == "da_chave":
        _opcao(bruto, "botoes_do_outro_lado")["da_chave"] = "conjunto"
    elif como == "mao":  # (noqa-acento)
        _opcao(bruto, "mao")["escolhas"] = ["Destra", "Canhota"]  # (noqa-acento)
        _opcao(bruto, "mao")["padrao"] = "Destra"  # (noqa-acento)
    elif como == "chips":
        _opcao(bruto, "conjunto")["escolhas"] = ["A", "B", "C", "D", "E"]
        _opcao(bruto, "conjunto")["padrao"] = "A"  # (noqa-acento)
        botoes["padrao"] = {"A": {}}  # (noqa-acento)
        _opcao(bruto, "botoes_do_outro_lado")["padrao"] = {}  # (noqa-acento)
    elif como == "conjunto":
        botoes["padrao"]["Outro"] = {}  # (noqa-acento)
    elif como == "tecla_sem_outra":
        botoes["outra_tecla"] = False
        botoes["padrao"]["Clicker"]["cross"] = "KEY_F5"  # (noqa-acento)
    return bruto


@pytest.mark.parametrize(("como", "ident"), [
    ("botao", "botoes"), ("token", "botoes"), ("da_chave", "botoes_do_outro_lado"),
    ("mao", "mao"), ("chips", "conjunto"), ("conjunto", "botoes"),  # (noqa-acento)
    ("tecla_sem_outra", "botoes")])
def test_cada_forma_torta_recusa_com_o_id(como: str, ident: str) -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError) as recusa:
        Manifesto.model_validate(_torto(como))
    assert ident in str(recusa.value), str(recusa.value)


def test_a_lista_de_cada_linha_e_a_lista_fechada_do_motor_nos_grupos_da_casa() -> None:
    grupos = acessivel.acoes_da_grade(DA_EXTENSAO)
    tokens = {t for _g, lista in grupos for t in lista}
    assert tokens == (set(acessivel.ACOES) - acessivel.DO_MOTOR) | set(DA_EXTENSAO)
    assert [g for g, _l in grupos] == [ab.GRUPO_MOUSE, ab.GRUPO_TECLADO, ab.GRUPO_COMANDO,
                                       ab.GRUPO_NENHUM]
    assert grupos[0][1][:3] == ["BTN_LEFT", "BTN_RIGHT", "BTN_MIDDLE"]
    assert grupos[0][1][3:] == DA_EXTENSAO
    assert not {ab.TOKEN_CURSOR, ab.TOKEN_ROLAGEM, ab.TOKEN_WASD, ab.TOKEN_SETAS} & tokens
    assert acessivel.rotulo_da_acao("KEY_SPACE") == ab.ACOES["KEY_SPACE"][1]


def _abrir(janela: Any, ponte: _Ponte | None = None, **mais: Any) -> tuple[Any, _Ponte, str]:
    a07, instalar, abrir = janela
    instalar(MOD, opcoes=copy.deepcopy(OPCOES), **EXTRA, **mais)
    ponte = ponte or _Ponte({})
    a07._MEXIDA.aba = "Botões"
    return a07, ponte, exp.janela_pintada(abrir(ponte)["blocos"])


def _pintura(a07: Any, ctx: Any) -> str:
    return exp.janela_pintada(a07._a_pintura_agora(ctx)["blocos"])


def _no_disco(lar: Any, jogo: str | None = None) -> dict[str, Any]:
    from hefesto_dualsense4unix.mods.manifesto import ler_manifesto

    return opcoes.ler(ler_manifesto(lar.codigo / MOD, exigir_api=False), lar, jogo)


def _linha(html: str, opcao: str, botao: str) -> str:
    achado = re.search(rf'<div class="tql" id="mod-op-{opcao}-{botao}".*?</div>', html, re.S)
    assert achado, f"sem a linha {opcao}-{botao}"
    return achado.group(0)


def test_a_grade_tem_uma_linha_por_botao_com_o_glifo_e_a_lista_da_casa(
        janela: Any, ctx: Any) -> None:
    _a07, _ponte, html = _abrir(janela)
    linhas = re.findall(r'<div class="tql" id="mod-op-botoes-([a-z_0-9]+)"', html)
    assert linhas == ["triangle", "circle", "cross", "square", "r1", "r2", "r3", "options",
                      "touchpad"], "as três terças do touchpad viram uma linha"
    cruz = _linha(html, "botoes", "cross")
    assert '<use href="#bt-cross"/>' in cruz
    for grupo in (ab.GRUPO_MOUSE, ab.GRUPO_TECLADO, ab.GRUPO_COMANDO):
        assert f'<optgroup label="{grupo}">' in cruz
    assert "<option>— Nada —</option>" in cruz and cruz.count(exp.OUTRA_TECLA) == 1
    assert cruz.index(exp.OUTRA_TECLA) > cruz.index("— Nada —")
    assert f"<option selected>{ab.ACOES['BTN_LEFT'][1]}</option>" in cruz
    assert "<option>Prender o clique</option>" in cruz
    assert '<use href="#en-touchpad"/>' in _linha(html, "botoes", "touchpad")


def test_as_duas_grades_lado_a_lado_com_os_titulos_e_a_chave_do_outro_lado(
        janela: Any, ctx: Any) -> None:
    a07, ponte, html = _abrir(janela)
    lados = re.search(r'<div class="mj-lados">(.*?)</div></div></div></div>', html, re.S)
    assert lados and html.count('<div class="mj-lados">') == 1
    assert re.search(r'id="mod-op-botoes".*?<span class="pc-sub">Mão direita</span>', html, re.S)
    assert re.search(r'id="mod-op-botoes_do_outro_lado".*?<span class="pc-sub">Outro lado</span>'
                     r'.*?data-v="toque:outro_lado"', html, re.S)
    assert 'id="mod-op-outro_lado"' not in html, "a chave sai da lista e vira a do título"
    assert re.search(r'class="tq-lista mj-grade mj-da-chave apagada" aria-label="Outro lado"',
                     html)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:outro_lado", "ligado": "1"}, ponte)
    assert 'mj-grade mj-da-chave" aria-label="Outro lado"' in _pintura(a07, ctx)


def test_na_mao_esquerda_o_titulo_e_os_glifos_sao_o_espelho(
        janela: Any, ctx: Any, lar: Any) -> None:
    a07, ponte, html = _abrir(janela)
    assert '<use href="#bt-triangle"/>' in _linha(html, "botoes", "triangle")
    assert re.search(r'Rolagem com</span><svg class="mj-gl"[^>]*><use href="#bt-r1"/></svg>'
                     r'<i class="mj-mais">\+</i><svg class="mj-gl"[^>]*><use href="#bt-r2"/>', html)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:mao", "valor": "Esquerda",  # (noqa-acento)
                                           "evento": "change"}, ponte)
    html = _pintura(a07, ctx)
    assert '<span class="pc-sub">Mão esquerda</span>' in html
    assert '<use href="#bt-dpad_up"/>' in _linha(html, "botoes", "triangle")
    assert '<use href="#bt-triangle"/>' in _linha(html, "botoes_do_outro_lado", "dpad_up")
    assert re.search(r'Rolagem com</span><svg class="mj-gl"[^>]*><use href="#bt-l1"/></svg>'
                     r'<i class="mj-mais">\+</i><svg class="mj-gl"[^>]*><use href="#bt-l2"/>', html)
    assert _no_disco(lar)["botoes"]["Clicker"]["triangle"] == "KEY_SPACE", "o valor não muda"


def test_escolher_uma_acao_grava_o_token_e_o_touchpad_grava_nas_tres(
        janela: Any, ctx: Any, lar: Any) -> None:
    a07, ponte, _html = _abrir(janela)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:cross", "evento": "change",
                                           "valor": ab.ACOES["KEY_ENTER"][1]}, ponte)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:touchpad", "evento": "change",
                                           "valor": "Botão direito"}, ponte)
    clicker = _no_disco(lar)["botoes"]["Clicker"]
    assert clicker["cross"] == "KEY_ENTER"
    assert [clicker[t] for t in TERCAS] == ["BTN_RIGHT"] * 3
    with pytest.raises(RuntimeError, match="não está na lista"):
        a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:cross", "evento": "change",
                                               "valor": "Abrir a Steam"}, ponte)


def test_outra_tecla_espera_grava_f2_e_recusa_a_tecla_que_nao_se_emite(
        janela: Any, ctx: Any, lar: Any) -> None:
    a07, ponte, _html = _abrir(janela)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:triangle", "evento": "change",
                                           "valor": exp.OUTRA_TECLA}, ponte)
    linha = _linha(_pintura(a07, ctx), "botoes", "triangle")
    assert 'data-espera="tecla"' in linha and exp.APERTE_UMA_TECLA in linha
    assert 'data-gesto="gravar-tecla-da-modificacao" data-v="toque:botoes:triangle"' in linha
    a07.gravar_tecla_da_modificacao(ctx, {"v": "toque:botoes:triangle", "evento": "change",
                                          "tecla": "F2"}, ponte)
    assert _no_disco(lar)["botoes"]["Clicker"]["triangle"] == "KEY_F2"
    html = _pintura(a07, ctx)
    assert "<option selected>F2</option>" in _linha(html, "botoes", "triangle")
    assert "<option>F2</option>" in _linha(html, "botoes", "cross"), "a gravada entra na lista"

    a07.gravar_tecla_da_modificacao(ctx, {"v": "toque:botoes:cross", "evento": "click"}, ponte)
    with pytest.raises(RuntimeError, match="não emite"):
        a07.gravar_tecla_da_modificacao(ctx, {"v": "toque:botoes:cross", "evento": "change",
                                              "tecla": "Power"}, ponte)
    assert _no_disco(lar)["botoes"]["Clicker"]["cross"] == "BTN_LEFT"
    a07.gravar_tecla_da_modificacao(ctx, {"v": "toque:botoes:cross", "evento": "click"}, ponte)
    a07.gravar_tecla_da_modificacao(ctx, {"v": "toque:botoes:cross", "evento": "click"}, ponte)
    assert 'data-espera="tecla"' not in _pintura(a07, ctx), "o clique de novo desiste"


def test_o_conjunto_mudado_leva_o_ponto_e_o_volta_ao_de_fabrica(
        janela: Any, ctx: Any, lar: Any) -> None:
    a07, ponte, html = _abrir(janela)
    assert "mudado" not in html and "conjunto-de-fabrica" not in html
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:r1", "evento": "change",
                                           "valor": "Esc"}, ponte)
    html = _pintura(a07, ctx)
    assert re.search(r'<button type="button" class="on mudado" aria-pressed="true" '
                     r'data-gesto="guardar-opcao-da-modificacao" data-v="toque:conjunto:Clicker">',
                     html)
    assert 'data-gesto="conjunto-de-fabrica" data-v="toque:conjunto:Clicker"' in html
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:conjunto:Livre", "evento": "click",
                                           "tipo": "button"}, ponte)
    assert _no_disco(lar)["conjunto"] == "Livre"
    assert "conjunto-de-fabrica" not in _pintura(a07, ctx), "o ↺ é do conjunto aceso"
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:conjunto:Clicker", "evento": "click",
                                           "tipo": "button"}, ponte)
    a07.conjunto_de_fabrica(ctx, {"v": "toque:conjunto:Clicker"}, ponte)
    assert _no_disco(lar)["botoes"]["Clicker"] == CLICKER
    assert "mudado" not in _pintura(a07, ctx)


def test_com_um_jogo_no_para_o_botao_grava_so_no_jogo(
        janela: Any, ctx: Any, lar: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    a07 = janela[0]
    monkeypatch.setattr(a07, "_jogos_com_perfil", lambda: ((JOGO, "Jogo um"),))
    a07, ponte, _html = _abrir(janela)
    a07.opcao_por_jogo(ctx, {"valor": JOGO}, ponte)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:cross", "evento": "change",
                                           "valor": "Esc"}, ponte)
    assert _no_disco(lar)["botoes"]["Clicker"]["cross"] == "BTN_LEFT", "o padrão fica"
    assert _no_disco(lar, JOGO)["botoes"]["Clicker"]["cross"] == "KEY_ESC"
    html = _pintura(a07, ctx)
    assert re.search(r'id="mod-op-conjunto".*?class="lanc-selo comunidade".*?'
                     r'data-gesto="opcao-ao-padrao" data-v="toque:conjunto"', html, re.S)
    a07.opcao_ao_padrao(ctx, {"v": "toque:conjunto"}, ponte)
    assert _no_disco(lar, JOGO)["botoes"]["Clicker"]["cross"] == "BTN_LEFT"


_ABRIR = """(function(endereco, h, aba){
  location.hash = endereco;
  window.__hef.pintar({blocos: {'#mod-janela': h}});
  const j = document.getElementById('mod-janela');
  const rot = [...j.querySelectorAll('.mj-abas > label')].find(l => l.textContent === aba);
  if (!rot) return 'sem a aba ' + aba;
  rot.click();
  return 'ok';
})(%s, %s, %s)"""
_MEDIR = """(function(){
  const j = document.getElementById('mod-janela');
  const t = s => { const e = j.querySelector(s); return e ? e.getBoundingClientRect().top : null; };
  const caixa = j.closest('.tn-cx') || j;
  const tela = j.querySelector('.mj-abas > input:checked + label + .mj-tela');
  return JSON.stringify({mao: t('#mod-op-botoes .pc-sub'),
    outro: t('#mod-op-botoes_do_outro_lado .pc-sub'),
    altura: caixa.getBoundingClientRect().height, rola: caixa.scrollHeight > caixa.clientHeight + 1,
    rola_a_tela: tela ? tela.scrollHeight > tela.clientHeight + 1 : null});
})()"""
_TECLAS = """(function(){
  window.__mudou = [];
  addEventListener('change', e => { const d = e.target.dataset || {};
    if (d.espera) window.__mudou.push([d.gesto, d.v, d.tecla]); }, true);
  const campo = document.querySelector('#mod-janela [data-espera="tecla"]');
  if (!campo) return 'sem o campo que espera';
  campo.focus();
  for (const [key, code] of [['F2', 'F2'], ['Escape', 'Escape'], ['Tab', 'Tab']])
    campo.dispatchEvent(new KeyboardEvent('keydown', {key: key, code: code, bubbles: true,
                                                      cancelable: true}));
  return JSON.stringify({hash: location.hash, mudou: window.__mudou});
})()"""
VISTAS = ((1212, 809), (940, 809))


def test_no_webkit_as_grades_lado_a_lado_a_altura_e_a_tecla_que_nao_fecha_a_janela(
        janela: Any, ctx: Any, pagina_fresca: pathlib.Path) -> None:
    from hefesto_dualsense4unix.interface import hefesto_vivo

    a07, ponte, html = _abrir(janela)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:triangle", "evento": "change",
                                           "valor": exp.OUTRA_TECLA}, ponte)
    esperando = _pintura(a07, ctx)
    casos = {}
    for w, h in VISTAS:
        for nome, pedaco in (("grade", html), ("espera", esperando)):
            passos: list[list[Any]] = [
                ["js", hefesto_vivo.BOOTSTRAP],
                ["js", _ABRIR % (json.dumps("#modificacao"), json.dumps(pedaco),  # (noqa-acento)
                                 json.dumps("Botões"))],
                ["espera", 0.3], ["js", _MEDIR]]
            if nome == "espera":
                passos.append(["js", _TECLAS])
            casos[f"{nome}@{w}"] = (w, h, passos)
    lidos = no_webkit(pagina_fresca, casos)
    for caso, r in lidos.items():
        assert r[1] == "ok", (caso, r[1])
        medida = json.loads(r[2])
        assert medida["mao"] is not None, (caso, medida)  # (noqa-acento)
        assert abs(medida["mao"] - medida["outro"]) < 1, (caso, medida)  # (noqa-acento)
        assert medida["altura"] <= 717 and not medida["rola"], (caso, medida)
        assert medida["rola_a_tela"] is False, (caso, medida)
        if caso.startswith("espera"):
            teclas = json.loads(r[3])
            fechou = ("o Esc fechou a janela", caso, teclas)
            assert teclas["hash"] == "#modificacao", fechou  # (noqa-acento)
            assert teclas["mudou"][0] == [exp.GESTO_DA_TECLA, "toque:botoes:triangle", "F2"], teclas
