from __future__ import annotations

import json
import pathlib
import re
from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions.trigger_specs import PRESETS
from hefesto_dualsense4unix.app.textos_de_aplicacao import NADA_ACONTECEU
from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import TETO_POR_CONTROLE
from hefesto_dualsense4unix.interface import gerar, onde, pacotes
from hefesto_dualsense4unix.interface.pacotes import a03_gatilhos, perfil
from hefesto_dualsense4unix.interface.pacotes import meus_efeitos as guardados
from hefesto_dualsense4unix.profiles import efeitos_de_imersao as imersao
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.estilos_de_jogo import POR_CHAVE
from hefesto_dualsense4unix.profiles.schema import Profile
from tests.unit import apoio_a_conexoes_cabe_na_tela as tela
from tests.unit.test_aba02_controles import CHROME

RAIZ = pathlib.Path(__file__).resolve().parents[2]
TRANSPORTES = ("usb", "bt")
JOGADORES = (1, 2, 3, 4)
SIGLAS = ("e", "d")
PAGINA = a03_gatilhos.PAGINA
RAJADA = "rajada-que-sobe-sozinha"

FAIXAS = {s.name: {p.name: (p.min_value, p.max_value) for p in s.params} for s in PRESETS}
PADROES = {s.name: {p.name: p.default for p in s.params} for s in PRESETS}
QUANTAS = {"Weapon": 12, "Machine": 3, "Vibration": 3, "Bow": 3, "Resistance": 7,
           "MultiPositionFeedback": 3, "Galloping": 3, "SlopeFeedback": 2,
           "MultiPositionVibration": 2}
_PROMESSA_DE_TEMPO = re.compile(
    r"depois de|de vez em quando|conforme|alterna|acelera|minuto|segundo|instante|\bHz\b"
    r"|\d+(?:,\d+)? ?s\b", re.I)

em_todo_controle = pytest.mark.parametrize(
    ("transporte", "jogador"), [(t, j) for t in TRANSPORTES for j in JOGADORES])
nos_dois_gatilhos = pytest.mark.parametrize("sigla", SIGLAS)


def _uniq(jogador: int) -> str:
    return f"aa:bb:cc:00:00:0{jogador}"


def _ctx(transporte: str = "usb", jogador: int = 1, ativo: str = "") -> Any:
    uniq = _uniq(jogador)
    mesa = [{"pref": f"p{jogador}", "jogador": jogador, "uniq": uniq, "nome": "Régua",
             "via": "USB" if transporte == "usb" else "Bluetooth", "cor": "starlight-blue",
             "mascara": "DualSense"}]
    controle = {"uniq": uniq, "player": jogador, "transport": transporte,
                "is_primary": jogador == 1, "inputs": {"l2_raw": 0, "r2_raw": 0}}
    return pacotes.Contexto(state={"active_profile": ativo}, mesa=mesa, conectados=[controle],
                            estados={})


class _Ponte:
    def __init__(self, uniq: str = _uniq(1)) -> None:
        self.chamadas: list[tuple[str, tuple[Any, ...]]] = []
        self.corpo = {"status": "ok", "aplicado_em": [uniq], "guardado_em": []}

    def trigger_set_detalhado(self, *a: Any, **k: Any) -> tuple[bool, str, dict[str, Any]]:
        self.chamadas.append(("set", a))
        return True, "", self.corpo

    def trigger_reset_detalhado(self, *a: Any, **k: Any) -> tuple[bool, str, dict[str, Any]]:
        self.chamadas.append(("reset", a))
        return True, "", self.corpo

    def chamar(self, metodo: str, **_: Any) -> bool:
        return True


@pytest.fixture
def a03() -> Any:
    a03_gatilhos.esquecer_o_rascunho()
    yield a03_gatilhos
    a03_gatilhos.esquecer_o_rascunho()


@pytest.fixture
def com_perfil(monkeypatch: pytest.MonkeyPatch) -> Any:
    def _fabricar(transporte: str = "usb", jogador: int = 1, esquerdo: str = "Rigid",
                  direito: str = "Bow") -> Any:
        monkeypatch.setattr(perfil, "ativo", lambda _n: {
            "triggers": {"left": {"mode": esquerdo, "params": []},
                         "right": {"mode": direito, "params": []}},
            "controllers": {},
        })
        return _ctx(transporte, jogador, "régua")

    return _fabricar


@pytest.fixture
def disco_que_guarda(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    gravados: list[object] = []
    monkeypatch.setattr(loader, "load_profile",
                        lambda nome: Profile(name=nome, match={"type": "any"}), raising=False)
    monkeypatch.setattr(loader, "save_profile",
                        lambda prof, **_: gravados.append(prof), raising=False)
    return gravados


@pytest.fixture
def disco_que_nao_abre(monkeypatch: pytest.MonkeyPatch) -> None:
    def _sem_perfil(nome: str) -> Any:
        raise FileNotFoundError(f"perfil não encontrado: {nome}")

    monkeypatch.setattr(loader, "load_profile", _sem_perfil, raising=False)


def _clicar(gesto: str, ctx: Any, jogador: int, o: dict[str, Any], p: Any) -> Any:
    acao = pacotes.gesto_da_pagina(PAGINA, gesto)
    assert acao is not None, f"o gesto {gesto!r} não tem dono nesta página"
    return acao(ctx, {"controle": f"p{jogador}", "uniq": _uniq(jogador), **o}, p)


def _dentro_da_faixa(modo: str, ajustes: dict[str, int]) -> list[str]:
    erros = []
    for nome, valor in ajustes.items():
        if nome not in FAIXAS.get(modo, {}):
            erros.append(f"{modo}.{nome} não existe no PRESETS")
            continue
        lo, hi = FAIXAS[modo][nome]
        if not lo <= valor <= hi:
            erros.append(f"{modo}.{nome}={valor} fora de {lo}..{hi}")
    return erros


def test_cada_familia_tem_imersoes_e_cada_modo_as_que_lhe_cabem() -> None:
    for familia, modos in imersao.FAMILIAS.items():
        da_familia = [i for i in imersao.IMERSOES if i.familia == familia]
        assert da_familia, familia
        for modo in modos:
            assert modo in {s.name for s in PRESETS}, f"{modo} não é da lista de onze"
            assert len(imersao.imersoes_do_acionamento(modo)) == QUANTAS[modo], (familia, modo)
    assert len(imersao.IMERSOES) == 35


def test_todo_numero_esta_dentro_da_faixa_do_presets() -> None:
    erros: list[str] = []
    for i, modo, estilo, ajustes in imersao.todos_os_ajustes():
        erros += [f"{i.chave}/{estilo or 'base'}: {e}" for e in _dentro_da_faixa(modo, ajustes)]
        assert estilo == "" or estilo in POR_CHAVE, f"{i.chave}: estilo {estilo!r} não existe"
    for i in imersao.IMERSOES:
        for m in i.momentos:
            erros += [f"{i.chave} momento: {e}" for e in _dentro_da_faixa(m.modo, dict(m.ajustes))]
            assert not m.valem_em or set(m.valem_em) <= set(imersao.FAMILIAS[i.familia])
        for estilo in (*i.na_frente, *i.variantes):
            assert estilo in POR_CHAVE, f"{i.chave}: estilo {estilo!r} não existe"
    assert not erros, erros


def test_nenhum_momento_passa_do_teto_de_escritas_do_motor() -> None:
    for i in imersao.IMERSOES:
        for m in i.momentos:
            if m.a_cada_ms:
                assert 1000 / m.a_cada_ms <= TETO_POR_CONTROLE, (i.chave, m.a_cada_ms)
            assert m.apos_ms >= 0 and (m.dura_ms is None or m.dura_ms > 0), i.chave


def test_a_dica_diz_o_tempo_so_onde_o_motor_o_toca_em_todo_modo() -> None:
    def vale_em_todo_modo(i: imersao.Imersao) -> bool:
        return bool(i.momentos) and all(imersao.momentos_no_modo(i, m) for m in i.ajustes)

    erradas = {i.chave: i.dica for i in imersao.IMERSOES
               if bool(_PROMESSA_DE_TEMPO.search(i.dica)) != vale_em_todo_modo(i)}
    assert not erradas, erradas


def test_os_numeros_de_cada_imersao_so_se_repetem_nela_mesma() -> None:
    vistos: dict[tuple[str, tuple[tuple[str, int], ...]], str] = {}
    for i, modo, estilo, ajustes in imersao.todos_os_ajustes():
        cheio = {**PADROES[modo], **ajustes}
        assert cheio != PADROES[modo], f"{i.chave}/{modo} é igual ao padrão do modo"
        chave = (modo, tuple(sorted(cheio.items())))
        dono = vistos.setdefault(chave, i.chave)
        assert dono == i.chave, f"{i.chave}/{modo}/{estilo or 'base'} repete {dono}"


def test_a_ordem_com_estilo_poe_as_dele_na_frente() -> None:
    sem = [i.chave for i in imersao.imersoes_do_acionamento("Weapon")]
    com = [i.chave for i in imersao.imersoes_do_acionamento("Weapon", "terror")]
    assert sem[:3] == ["ferrolho-que-volta", "trava-seca", "pino-que-falha"]
    assert com[:3] == ["trava-seca", "batida-do-coracao", "golpe-pesado"]
    assert sorted(com) == sorted(sem)
    assert imersao.imersoes_do_acionamento("Off") == ()


@em_todo_controle
def test_a_dica_do_efeito_e_a_do_efeito_escolhido_e_segue_o_perfil(
        a03: Any, com_perfil: Any, transporte: str, jogador: int) -> None:
    uniq = _uniq(jogador)
    col = a03.pacote(com_perfil(transporte, jogador, "Rigid", "Vibration"))["colunas"][uniq]
    for sigla in SIGLAS:
        assert col[f"dica-imersao-{sigla}"] == a03.dica_da_imersao(col[f"imersao-{sigla}"])
        assert col[f"dica-imersao-{sigla}"].strip()
    assert col["dica-imersao-e"] != col["dica-imersao-d"]
    depois = a03.pacote(com_perfil(transporte, jogador, "Machine", "Vibration"))["colunas"][uniq]
    assert col["dica-imersao-e"] != depois["dica-imersao-e"]
    assert depois["dica-imersao-e"] == a03.dica_da_imersao(depois["imersao-e"])


@em_todo_controle
def test_o_lugar_vazio_nao_explica_modo_nenhum(
        a03: Any, com_perfil: Any, transporte: str, jogador: int) -> None:
    fora = a03.pacote(com_perfil(transporte, jogador))["colunas"]
    vazias = [pref for pref in fora if pref != _uniq(jogador)]
    assert vazias, "o pacote deixou de escrever os lugares vazios"
    for pref in vazias:
        for sigla in SIGLAS:
            assert fora[pref][f"dica-imersao-{sigla}"] == a03.SEM_APARELHO_AQUI


def test_o_reenvio_sai_do_pacote_quando_sair_do_produto() -> None:
    publicado = onde.pagina(PAGINA, publicado=True).read_text(encoding="utf-8")
    no_produto = 'data-gesto="reenviar"' in publicado
    assert no_produto == (pacotes.gesto_da_pagina(PAGINA, "reenviar") is not None)


@em_todo_controle
@nos_dois_gatilhos
def test_o_sucesso_pleno_nao_manda_recado(a03: Any, com_perfil: Any, disco_que_guarda: Any,
                                          transporte: str, jogador: int, sigla: str) -> None:
    p = _Ponte(_uniq(jogador))
    fora = _clicar("imersao", com_perfil(transporte, jogador), jogador,
                   {"lado": sigla, "valor": RAJADA}, p)
    assert p.chamadas, "o gesto não chegou ao aparelho"
    assert not (fora or {}).get("recado")


@em_todo_controle
@nos_dois_gatilhos
def test_a_falha_de_disco_fala_e_a_frase_abre_pelo_gatilho(
        a03: Any, com_perfil: Any, disco_que_nao_abre: Any, transporte: str, jogador: int,
        sigla: str) -> None:
    fora = _clicar("imersao", com_perfil(transporte, jogador), jogador,
                   {"lado": sigla, "valor": RAJADA}, _Ponte(_uniq(jogador)))
    recado = (fora or {}).get("recado") or ""
    assert a03._E_TAMBEM in recado, f"a frase não tem as duas metades: {recado!r}"
    assert recado.startswith(a03.NOME_DO_LADO[a03.LADOS[sigla]]), recado


@pytest.mark.parametrize("disco", ["left", "right"])
def test_o_recibo_nao_afirma_o_que_o_servico_nao_disse_e_conta_dois_destinos(
        a03: Any, com_perfil: Any, disco: str) -> None:
    for corpo in ({}, None):
        recibo = a03._recibo(disco, "Rigid", corpo, com_perfil(), _uniq(1))
        assert recibo and NADA_ACONTECEU not in recibo
    corpo = {"status": "ok", "aplicado_em": [_uniq(1), _uniq(2)], "guardado_em": []}
    assert "2" in a03._recibo(disco, "Rigid", corpo, com_perfil(), _uniq(1))


def test_a_lista_do_efeito_oferece_todas_em_grupos_por_familia_e_o_sem_efeito(a03: Any) -> None:
    html = a03.html_das_opcoes_de_imersao()
    chaves = re.findall(r'<option value="([^"]+)"', html)
    da_familia = {c for c in chaves if c in imersao.POR_CHAVE}
    assert da_familia == {i.chave for i in imersao.IMERSOES} - set(imersao.IGUAL_A)
    assert a03.SEM_IMERSAO in chaves and "nenhum" not in chaves and "—" not in chaves
    assert re.findall(r'<optgroup label="([^"]+)"', html)[:7] == list(imersao.FAMILIAS_DA_PAGINA)


def test_a_imersao_se_reconhece_pelos_numeros_e_a_desconhecida_fica_em_branco(a03: Any) -> None:
    uma = imersao.IMERSOES[0]
    modo = imersao.FAMILIAS[uma.familia][0]
    achada = next((m, a) for i, m, e, a in imersao.todos_os_ajustes() if i is uma and e == "")
    params = a03._params_da_imersao(uma, achada[0], "")
    assert params, "a imersão não deu números"
    assert a03._imersao_que_casa(achada[0], params) == uma.chave
    assert a03._imersao_que_casa(modo, a03._padroes(modo)) == a03.SEM_IMERSAO
    proprios = [(v + 1) % 9 for v in a03._padroes("Machine")]
    proprios[0] = 7
    assert a03._imersao_que_casa("Machine", proprios) == ""


def test_o_efeito_criado_e_da_imersao_e_entra_na_lista_em_seus_efeitos(a03: Any) -> None:
    forma = {"partir": "Rigid", "nome": "Recuo da régua",
             "inicio": "3", "fim": "9", "forca": "5", "freq": "40"}
    a03.criar_efeito_dos_gatilhos(None, {"forma": forma}, None)
    assert a03.meus_efeitos() == {}, "nada novo vai para a biblioteca dos gatilhos"
    for disco in ("left", "right"):
        html = a03.html_das_opcoes_de_imersao("", disco)
        assert re.search(r'<optgroup label="Seus efeitos">.*meu:Recuo da régua', html), html
    assert "Recuo da régua" in a03.html_dos_seus_efeitos()


@pytest.mark.parametrize(("tem", "falta"), [("left", "right"), ("right", "left")])
def test_o_acionamento_guardado_antes_continua_na_lista_do_lado_que_ele_tem(
        a03: Any, tem: str, falta: str) -> None:
    guardados.guardar_meus_efeitos(
        {"Freio da régua": {tem: {"mode": "Rigid", "params": [3, 200]}}}, "gatilhos")
    valor = f"{a03.PREFIXO_DO_SEU_ACIONAMENTO}Freio da régua"
    assert valor in a03.html_das_opcoes_de_imersao("", tem)
    assert valor not in a03.html_das_opcoes_de_imersao("", falta)
    assert "Freio da régua" in a03.html_dos_seus_efeitos()


@pytest.mark.parametrize(("forma", "frase"), [
    ({"partir": "Rigid", "nome": ""}, "Dê um nome"),
    ({"partir": "", "nome": "x"}, "partir"),
    ({"partir": "Rigid", "nome": "n" * 200}, "no máximo"),
])
def test_criar_sem_o_que_falta_recusa_dizendo_e_nao_guarda(
        a03: Any, forma: dict[str, str], frase: str) -> None:
    with pytest.raises(RuntimeError, match=frase):
        a03.criar_efeito_dos_gatilhos(None, {"forma": forma}, None)
    assert a03.meus_efeitos() == {} and a03._meus_efeitos_da("imersao") == {}


@em_todo_controle
@nos_dois_gatilhos
def test_escolher_a_imersao_manda_ao_controle_os_numeros_dela(
        a03: Any, transporte: str, jogador: int, sigla: str) -> None:
    uma = imersao.POR_CHAVE[RAJADA]
    uniq, ctx = _uniq(jogador), _ctx(transporte, jogador)
    o = {"uniq": uniq, "lado": sigla, "valor": uma.chave}
    ponte = _Ponte(uniq)
    a03.imersao_escolhida(ctx, o, ponte)
    (nome, args), = ponte.chamadas
    assert nome == "set" and args[0] == a03.LADOS[sigla] and "Machine" in args
    assert list(args[2]) == a03._params_da_imersao(uma, "Machine", "")
    solta = _Ponte(uniq)
    a03.imersao_escolhida(ctx, {**o, "valor": "nenhum"}, solta)
    assert solta.chamadas[0][0] == "reset"
    with pytest.raises(ValueError, match="não é uma imersão"):
        a03.imersao_escolhida(ctx, {**o, "valor": "inventada"}, _Ponte(uniq))
    de_novo = _Ponte(uniq)
    a03.imersao_escolhida(ctx, o, de_novo)
    assert de_novo.chamadas[0][0] == "set" and "Machine" in de_novo.chamadas[0][1]


@em_todo_controle
def test_sentir_toca_nos_dois_gatilhos_e_devolve_o_que_o_controle_recebia(
        a03: Any, monkeypatch: pytest.MonkeyPatch, transporte: str, jogador: int) -> None:
    monkeypatch.setattr(a03, "SENTIR_S", 0.0)
    ponte = _Ponte(_uniq(jogador))
    forma = {"partir": "Rigid", "inicio": "2", "fim": "9", "forca": "4", "freq": "40"}
    a03.sentir(_ctx(transporte, jogador), {"uniq": _uniq(jogador), "forma": forma}, ponte)
    tocou, voltou = ponte.chamadas[:2], ponte.chamadas[2:]
    assert [c[0] for c in tocou] == ["set", "set"] and {c[1][0] for c in tocou} == {"left", "right"}
    assert [c[0] for c in voltou] == ["reset", "reset"]
    assert a03.meus_efeitos() == {} and a03._meus_efeitos_da("imersao") == {}


@pytest.mark.parametrize("disco", ["left", "right"])
def test_sentir_devolve_o_que_vale_depois_do_toque_e_nao_o_de_antes(
        a03: Any, monkeypatch: pytest.MonkeyPatch, disco: str) -> None:
    escolhido: dict[str, Any] = {}
    monkeypatch.setattr(a03.perfil, "ativo", lambda *_a, **_k: dict(escolhido))
    monkeypatch.setattr(a03, "_segurar_o_toque", lambda: escolhido.update(
        {"triggers": {disco: {"mode": "Rigid", "params": [5, 200]}}}))
    ponte = _Ponte()
    forma = {"partir": "Machine", "inicio": "2", "fim": "9", "forca": "4", "freq": "40"}
    a03.sentir(_ctx(), {"uniq": _uniq(1), "forma": forma}, ponte)
    voltou = {c[1][0]: c for c in ponte.chamadas[2:]}
    assert voltou[disco][0] == "set" and voltou[disco][1][1:3] == ("Rigid", [5, 200]), voltou


def test_as_barras_cobrem_so_o_que_o_modo_tem(a03: Any) -> None:
    fora = a03._ajustes_da_criacao("Resistance", {"inicio": "9", "forca": "8", "freq": "255"})
    assert fora and all(n in FAIXAS["Resistance"] for n in fora), fora
    assert "frequency" not in fora
    cheio = a03._ajustes_da_criacao("Machine", {"forca": "8", "freq": "255"})
    for nome, valor in cheio.items():
        assert valor <= FAIXAS["Machine"][nome][1], (nome, valor)


@pytest.mark.skipif(not CHROME.exists(), reason="sem o Chrome do sistema: a régua não tem motor")
def test_o_nome_do_controle_tem_a_largura_da_coluna_e_a_tela_nao_rola() -> None:
    from playwright.sync_api import sync_playwright

    medir = """() => {
      const chip = [...document.querySelectorAll('.g2-cab')].map(e => e.getBoundingClientRect());
      const imer = [...document.querySelectorAll('.g2-imersao')]
        .map(e => e.getBoundingClientRect());
      const vazios = [...document.querySelectorAll('.g2-cab[data-conectado="nao"] .chip')]
        .map(e => [e.innerText.trim(), getComputedStyle(e).visibility,
                   e.getBoundingClientRect().width]);
      const d = document.documentElement;
      return {chip: chip.map(r => [r.left, r.width]), vazios,
              imer: imer.map(r => [r.left, r.width]),
              rola: d.scrollHeight > d.clientHeight + 1,
              lateral: d.scrollWidth > d.clientWidth + 1};
    }"""
    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(CHROME), args=["--no-sandbox"])
        pg = nav.new_page(viewport={"width": 1600, "height": 809})
        pg.goto((RAIZ / "src/hefesto_dualsense4unix/interface/paginas" / PAGINA).as_uri())
        m = pg.evaluate(medir)
        nav.close()
    assert len(m["chip"]) >= 2 and len(m["imer"]) >= 4
    for i, (esq, larg) in enumerate(m["chip"]):
        if m["imer"][i][1] == 0:
            continue
        assert abs(larg - m["imer"][i][1]) < 1.5 and abs(esq - m["imer"][i][0]) < 1.5, (
            f"o nome do controle {i} não tem a largura e o lugar da coluna")
    assert not m["rola"] and not m["lateral"], m
    assert m["vazios"] and all(
        v[0].endswith("Desconectado") and v[1] == "visible" and v[2] > 0 for v in m["vazios"])


O_QUE_NAO_CABE = r"""(function(){
  function caixa(e){ return e.getBoundingClientRect(); }
  function fura(a, b){ return Math.max(b.left - a.left, a.right - b.right, b.top - a.top, a.bottom - b.bottom); }
  function acima(e){ for(e = e.parentElement; e !== document.body && !caixa(e).width;) e = e.parentElement; return e; }
  document.head.appendChild(document.createElement('style')).textContent = 'select{-webkit-appearance:none}';
  var fora = [], textos = 0, tinta = document.createElement('canvas').getContext('2d');
  var estilo = document.querySelector('.g2-estilo-nome'), rotulos = [].slice.call(document.querySelectorAll('.g2-rot'));
  if(estilo) estilo.setAttribute('data-estilo', 'Retrô/Emulador');
  if(rotulos.some(function(r){ return caixa(r).width > Math.max.apply(0, rotulos.map(function(o){ return caixa(o.firstElementChild).width; })) + 1; }))
    fora.push('coluna dos rótulos');
  document.querySelectorAll('select').forEach(function(s){
    var f = s.previousElementSibling, fam = f && f.matches('.g2-fam') ? f : null, era = [s.selectedIndex, fam && fam.dataset.fam];
    if(!caixa(s).width) return;
    [].forEach.call(s.options, function(o, i){
      var g = o.parentElement.label;
      s.selectedIndex = i;
      if(fam && FAMILIAS.indexOf(g) < 0) fam.removeAttribute('data-fam'); else if(fam) fam.dataset.fam = g;
      if(fam && fam.dataset.fam && caixa(fam).right > caixa(s).left + parseFloat(getComputedStyle(s).paddingLeft) + 1) fora.push(g);
      if(s.scrollWidth > s.clientWidth + 1 || s.scrollHeight > s.clientHeight + 1) fora.push(o.text); });
    s.selectedIndex = era[0];
    if(fam && era[1]) fam.dataset.fam = era[1]; else if(fam) fam.removeAttribute('data-fam'); });
  document.querySelectorAll('body *:not(script):not(style):not(option):not(optgroup)').forEach(function(e){
    var cs = getComputedStyle(e), r = caixa(e), dentro = e.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    if(e.closest('svg') || cs.display === 'none' || cs.visibility === 'hidden' || r.width < 1) return;
    if(/auto|scroll/.test(cs.overflowY) && e.scrollHeight > e.clientHeight + 1) fora.push('rola ' + e.className);
    tinta.font = cs.font;
    if(e.placeholder && tinta.measureText(e.placeholder).width > dentro + 1) fora.push(e.placeholder);
    var t = {left: 1e9, top: 1e9, right: -1e9, bottom: -1e9}, nome = '', g = document.createRange();
    e.childNodes.forEach(function(n){
      if(n.nodeType !== 3 || n.nodeValue.trim().length < 2) return;
      nome += n.nodeValue.trim();
      g.selectNodeContents(n);
      [].forEach.call(g.getClientRects(), function(q){
        if(q.width >= .5) t = {left: Math.min(t.left, q.left), top: Math.min(t.top, q.top),
                               right: Math.max(t.right, q.right), bottom: Math.max(t.bottom, q.bottom)}; }); });
    if(t.right < t.left) return;
    textos++;
    var pai = acima(e);
    var sai = Math.max(r.left - t.left, t.right - r.right, caixa(pai).left - t.left, t.right - caixa(pai).right,
                       fura(t, caixa(e.closest('button, .btn, select, a, label') || e)),
                       pai === document.body ? 0 : fura(caixa(pai), caixa(acima(pai))));
    for(var p = pai; p !== document.body && !/auto|scroll/.test(getComputedStyle(p).overflow); p = p.parentElement)
      if(getComputedStyle(p).overflowX !== 'visible') sai = Math.max(sai, fura(t, caixa(p)));
    var borda = parseFloat(cs.borderLeftWidth), encosta = borda && Math.min(t.left - r.left, r.right - t.right) - borda < 2;
    if(sai > 1 || encosta || (cs.overflowX !== 'visible' && e.scrollWidth > e.clientWidth + 1)) fora.push(nome); });
  return JSON.stringify({largura: innerWidth, textos: textos, fora: fora.filter(function(x, i){ return fora.indexOf(x) === i; })});
})()""".replace("FAMILIAS", json.dumps(list(imersao.FAMILIAS_DA_PAGINA)))


OS_DESLIZANTES = """(function(){
  var lidos = [];
  document.querySelectorAll('input[type=range]').forEach(function(e){
    var r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    if(r.width < 1) return;
    lidos.push({da_casa: cs.webkitAppearance === 'none', alto: Math.round(r.height), corre: Math.round(r.width)});
  });
  return JSON.stringify({deslizantes: lidos});
})()"""


def _na_menor_janela(monkeypatch: pytest.MonkeyPatch, pagina: str, leitura: str) -> Any:
    gerar.garantir()
    abrir = tela._a_view_de

    def a_metade(tamanho: tuple[int, int]) -> tuple[Any, Any, bool]:
        view, janela, destruir = abrir(tamanho)
        view.set_zoom_level(0.5)
        return view, janela, destruir

    monkeypatch.setattr(tela, "_a_view_de", a_metade)
    return tela._no_webkit(onde.PUBLICADO / pagina, (606, 404), [leitura])[0]


@pytest.mark.parametrize(("pagina", "quantos", "corre"), [(PAGINA, 6, 70), ("calibrar-sensores.html", 6, 256)])
def test_na_menor_janela_todo_deslizante_e_o_da_casa_e_tem_por_onde_correr(
        monkeypatch: pytest.MonkeyPatch, pagina: str, quantos: int, corre: int) -> None:
    lidos = _na_menor_janela(monkeypatch, pagina, OS_DESLIZANTES)["deslizantes"]
    assert len(lidos) == quantos, lidos
    assert [d for d in lidos if not d["da_casa"] or d["alto"] > 24 or d["corre"] < corre] == [], lidos


@pytest.mark.parametrize(("pagina", "textos", "cortados"), [
    (PAGINA, 40, ["Do estilo · Metralhadora"]),
    ("04-iluminacao.html", 30, []), ("calibrar-sensores.html", 30, []),
    ("07-lancadores.html", 10,
     ["1 fora do Proton fixado", "12 jogos", "48 jogos", "Lutris", "Steam"]),
    ("09-sistema.html", 10,
     ["A atualização desfez a correção do controle", "LIGADO", "O Steam Input de Jogo um mudou", "OK"]),
    ("10-perfis.html", 10,
     ["Editar", "Perfis salvos", "rola rolo"]),
    ("mapa-do-controle.html", 10,
     ["007 First Light Limited Edition", "Astro Bot Joyful Limited Edition", "Genshin Impact Limited Edition",
      "Ghost of Yōtei Black Limited Edition", "Ghost of Yōtei Gold Limited Edition", "God of War 20th Anniversary",
      "Marathon Limited Edition", "Monster Hunter Wilds Limited Edition"]),
    ("primeiros-passos.html", 10,
     ["Reinicie quando puder. Esperam o reinício: o grupo do Hefesto e a economia de energia do Wi-Fi."]),
    ("mapa-das-portas.html", 10,
     ["3-1.1.4", "Bluetooth", "Com o extensor", "Ocupada", "Vazia", "rola corpo"])])
def test_na_menor_janela_nenhum_texto_passa_da_caixa_do_botao_nem_do_quadro(
        monkeypatch: pytest.MonkeyPatch, pagina: str, textos: int, cortados: list[str]) -> None:
    lido = _na_menor_janela(monkeypatch, pagina, O_QUE_NAO_CABE)
    assert lido["largura"] == 1212 and lido["textos"] >= textos, lido
    assert sorted(lido["fora"]) == sorted(cortados), " | ".join(sorted(lido["fora"]))
