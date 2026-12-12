from __future__ import annotations

import pathlib
import re
import sys
from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions.trigger_specs import PRESETS
from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import TETO_POR_CONTROLE
from hefesto_dualsense4unix.profiles import efeitos_de_imersao as imersao
from hefesto_dualsense4unix.profiles.estilos_de_jogo import POR_CHAVE

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

PAGINA = "03-gatilhos.html"
UNIQ = "aa:bb:cc:00:00:01"
CHROME = pathlib.Path("/usr/bin/google-chrome")

FAIXAS = {s.name: {p.name: (p.min_value, p.max_value) for p in s.params} for s in PRESETS}
PADROES = {s.name: {p.name: p.default for p in s.params} for s in PRESETS}

QUANTAS = {"Weapon": 12, "Machine": 3, "Vibration": 3, "Bow": 3, "Resistance": 7,
           "MultiPositionFeedback": 3, "Galloping": 3, "SlopeFeedback": 2,
           "MultiPositionVibration": 2}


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


def test_cada_familia_tem_imersoes_e_cada_modo_do_usuario_as_que_lhe_cabem() -> None:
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


_PROMESSA_DE_TEMPO = re.compile(
    r"depois de|de vez em quando|conforme|alterna|acelera|minuto|segundo|instante|\bHz\b"
    r"|\d+(?:,\d+)? ?s\b", re.I)


def _o_tempo_vale_em_todo_modo(i: imersao.Imersao) -> bool:
    return bool(i.momentos) and all(imersao.momentos_no_modo(i, m) for m in i.ajustes)


def test_a_dica_diz_o_tempo_so_onde_o_motor_o_toca_em_todo_modo() -> None:
    erradas = {i.chave: i.dica for i in imersao.IMERSOES
               if bool(_PROMESSA_DE_TEMPO.search(i.dica)) != _o_tempo_vale_em_todo_modo(i)}
    assert not erradas, erradas


def test_os_numeros_de_cada_imersao_so_se_repetem_no_usuario_mesma() -> None:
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


@pytest.fixture
def a03():
    import pacotes  # noqa: F401
    from pacotes import a03_gatilhos

    a03_gatilhos.esquecer_o_rascunho()
    yield a03_gatilhos
    a03_gatilhos.esquecer_o_rascunho()


def test_a_lista_do_efeito_oferece_todas_em_grupos_por_familia_e_o_sem_efeito(a03) -> None:
    html = a03.html_das_opcoes_de_imersao()
    chaves = re.findall(r'<option value="([^"]+)"', html)
    da_familia = {c for c in chaves if c in imersao.POR_CHAVE}
    assert da_familia == {i.chave for i in imersao.IMERSOES} - set(imersao.IGUAL_A)
    assert a03.SEM_IMERSAO in chaves and "nenhum" not in chaves and "—" not in chaves
    assert re.findall(r'<optgroup label="([^"]+)"', html)[:7] == list(imersao.FAMILIAS_DA_PAGINA)


def test_a_imersao_se_reconhece_pelos_numeros_e_o_que_ninguem_conhece_fica_em_branco(a03) -> None:
    uma = imersao.IMERSOES[0]
    modo = imersao.FAMILIAS[uma.familia][0]
    achada = next((m, a) for i, m, e, a in imersao.todos_os_ajustes() if i is uma and e == "")
    params = a03._params_da_imersao(uma, achada[0], "")
    assert params, "a imersão não deu números"
    assert a03._imersao_que_casa(achada[0], params) == uma.chave
    assert a03._imersao_que_casa(modo, a03._padroes(modo)) == a03.SEM_IMERSAO
    proprios = [(v + 1) % 9 for v in a03._padroes("Machine")]
    proprios[0] = 7
    assert a03._imersao_que_casa("Machine", proprios) == "", (
        "números próprios do perfil: dizer «Nenhum» seria mentir")


def test_o_efeito_criado_e_da_imersao_e_entra_na_lista_unica_em_seus_efeitos(a03) -> None:
    forma = {"partir": "Rigid", "nome": "Recuo da régua",
             "inicio": "3", "fim": "9", "forca": "5", "freq": "40"}
    a03.criar_efeito_dos_gatilhos(None, {"forma": forma}, None)
    assert a03.meus_efeitos() == {}, "nada novo vai para a biblioteca dos gatilhos"
    for lado in ("left", "right"):
        html = a03.html_das_opcoes_de_imersao("", lado)
        assert re.search(r'<optgroup label="Seus efeitos">.*meu:Recuo da régua', html), html
    assert "Recuo da régua" in a03.html_dos_seus_efeitos()


def test_o_acionamento_que_o_usuario_guardou_antes_continua_na_lista_em_seus_efeitos(a03) -> None:
    from pacotes import meus_efeitos as _me

    _me.guardar_meus_efeitos({"Freio da régua": {"left": {"mode": "Rigid", "params": [3, 200]}}},
                             "gatilhos")
    valor = f"{a03.PREFIXO_DO_SEU_ACIONAMENTO}Freio da régua"
    assert valor in a03.html_das_opcoes_de_imersao("", "left")
    assert valor not in a03.html_das_opcoes_de_imersao("", "right"), "ele só tem a metade esquerda"
    assert "Freio da régua" in a03.html_dos_seus_efeitos()


@pytest.mark.parametrize("forma,frase", [
    ({"partir": "Rigid", "nome": ""}, "Dê um nome"),
    ({"partir": "", "nome": "x"}, "partir"),
    ({"partir": "Rigid", "nome": "n" * 200}, "no máximo"),
])
def test_criar_sem_o_que_falta_recusa_dizendo_e_nao_guarda(a03, forma, frase) -> None:
    with pytest.raises(RuntimeError, match=frase):
        a03.criar_efeito_dos_gatilhos(None, {"forma": forma}, None)
    assert a03.meus_efeitos() == {} and a03._meus_efeitos_da("imersao") == {}


class _Ponte:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple[Any, ...]]] = []

    def trigger_set_detalhado(self, *a: Any, **k: Any) -> tuple[bool, str, dict[str, Any]]:
        self.chamadas.append(("set", a))
        return True, "", {"status": "ok", "aplicado_em": [UNIQ], "guardado_em": []}

    def trigger_reset_detalhado(self, *a: Any, **k: Any) -> tuple[bool, str, dict[str, Any]]:
        self.chamadas.append(("reset", a))
        return True, "", {"status": "ok", "aplicado_em": [UNIQ], "guardado_em": []}


def _ctx() -> Any:
    from pacotes import Contexto

    mesa = [{"pref": "p1", "jogador": 1, "uniq": UNIQ, "nome": "Régua", "via": "USB",
             "cor": "starlight-blue", "mascara": "DualSense"}]
    falso = {"uniq": UNIQ, "player": 1, "transport": "usb", "is_primary": True,
             "inputs": {"l2_raw": 0, "r2_raw": 0}}
    return Contexto(state={"active_profile": ""}, mesa=mesa, conectados=[falso], estados={})


def test_escolher_a_imersao_manda_ao_controle_os_numeros_do_usuario(a03, monkeypatch) -> None:
    uma = imersao.POR_CHAVE["rajada-que-sobe-sozinha"]
    ponte = _Ponte()
    o = {"uniq": UNIQ, "lado": "d", "valor": uma.chave}
    a03.imersao_escolhida(_ctx(), o, ponte)
    (nome, args), = ponte.chamadas
    assert nome == "set" and "Machine" in args
    assert list(args[2]) == a03._params_da_imersao(uma, "Machine", "")
    ponte2 = _Ponte()
    a03.imersao_escolhida(_ctx(), {**o, "valor": "nenhum"}, ponte2)
    assert ponte2.chamadas[0][0] == "reset", "o «—» solta o gatilho"
    with pytest.raises(ValueError, match="não é uma imersão"):
        a03.imersao_escolhida(_ctx(), {**o, "valor": "inventada"}, _Ponte())
    ponte3 = _Ponte()
    a03.imersao_escolhida(_ctx(), o, ponte3)
    assert ponte3.chamadas[0][0] == "set" and "Machine" in ponte3.chamadas[0][1]


def test_sentir_toca_nos_dois_gatilhos_e_devolve_o_que_o_controle_recebia(a03, monkeypatch) -> None:
    monkeypatch.setattr(a03, "SENTIR_S", 0.0)
    ponte = _Ponte()
    forma = {"partir": "Rigid", "inicio": "2", "fim": "9", "forca": "4", "freq": "40"}
    a03.sentir(_ctx(), {"uniq": UNIQ, "forma": forma}, ponte)
    tocou, voltou = ponte.chamadas[:2], ponte.chamadas[2:]
    assert [c[0] for c in tocou] == ["set", "set"] and {c[1][0] for c in tocou} == {"left", "right"}
    assert [c[0] for c in voltou] == ["reset", "reset"], (
        "sem perfil o controle recebia Desligado: o que ele recebia volta como `trigger.reset`")
    assert a03.meus_efeitos() == {} and a03._meus_efeitos_da("imersao") == {}


def test_sentir_devolve_o_que_vale_depois_do_toque_e_nao_o_de_antes(a03, monkeypatch) -> None:
    escolhido: dict[str, Any] = {}
    monkeypatch.setattr(a03.perfil, "ativo", lambda *_a, **_k: dict(escolhido))
    monkeypatch.setattr(a03, "_segurar_o_toque", lambda: escolhido.update(
        {"triggers": {"left": {"mode": "Rigid", "params": [5, 200]}}}))
    ponte = _Ponte()
    forma = {"partir": "Machine", "inicio": "2", "fim": "9", "forca": "4", "freq": "40"}
    a03.sentir(_ctx(), {"uniq": UNIQ, "forma": forma}, ponte)
    voltou = dict((c[1][0], c) for c in ponte.chamadas[2:])
    assert voltou["left"][0] == "set" and voltou["left"][1][1:3] == ("Rigid", [5, 200]), voltou


def test_as_barras_cobrem_so_o_que_o_modo_tem(a03) -> None:
    fora = a03._ajustes_da_criacao("Resistance", {"inicio": "9", "forca": "8", "freq": "255"})
    assert fora and all(n in FAIXAS["Resistance"] for n in fora), fora
    assert "frequency" not in fora, "a Resistência não tem frequência: a barra não faz nada"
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
            f"o nome do controle {i} não tem a largura e o lugar da coluna: "
            f"{(esq, larg)} contra {m['imer'][i]}")
    assert not m["rola"] and not m["lateral"], m
    assert m["vazios"] and all(
        v[0].endswith("Desconectado") and v[1] == "visible" and v[2] > 0 for v in m["vazios"]), (
        m["vazios"])
