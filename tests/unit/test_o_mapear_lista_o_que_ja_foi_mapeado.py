from __future__ import annotations

import json
import pathlib
from typing import Any

import pytest


from hefesto_dualsense4unix.integrations import entrada_a_entrada as ee
from hefesto_dualsense4unix.integrations.censo_do_barramento import Censo
from hefesto_dualsense4unix.integrations.mesa_de_radio import Adaptador
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as pac
from hefesto_dualsense4unix.utils.maquina import caminho_da_maquina, carregar_maquina, lugar_de
from tests.unit.test_entrada_a_entrada_02_as_telas_aprovadas import (
    BOOT_1,
    DUALSENSE,
    PCI_A,
    Gabinete,
)


PCI = "0000:0a:00.0"


@pytest.fixture()
def disco(tmp_path: pathlib.Path) -> pathlib.Path:
    alvo = caminho_da_maquina()
    assert alvo.is_relative_to(tmp_path), f"o maquina.json da régua não está desviado: {alvo}"
    return alvo


def _escrever(disco: pathlib.Path, faces: list[dict[str, Any]],
              portas: dict[str, dict[str, Any]]) -> None:
    disco.write_text(json.dumps({"version": 1, "mapa": {"faces": faces, "portas": portas}}),
                     encoding="utf-8")


def _tres_numeradas(disco: pathlib.Path) -> list[dict[str, Any]]:
    _escrever(
        disco,
        [{"nome": ee.FACE_FRENTE, "portas": ["1", "2"]},
         {"nome": ee.FACE_ATRAS, "portas": ["3"]}],
        {"1": {"lugar": lugar_de(PCI, "1"), "nos": ["usb1-port1"], "nome": "Frente de cima"},
         "2": {"lugar": lugar_de(PCI, "2"), "nos": ["usb1-port2"]},
         "3": {"lugar": lugar_de(PCI, "3"), "nos": ["usb1-port3"]}},
    )
    mapa = ee.ler_o_mapa(maquina=carregar_maquina(), censo=Censo(), entradas=(),
                         adaptadores=(), storm={})
    return [p.como_dicionario() for p in mapa.portas]


def test_cada_entrada_mapeada_e_uma_casa_com_o_numero_e_a_dica(disco: pathlib.Path) -> None:
    portas = _tres_numeradas(disco)
    assert sum(1 for p in portas if p.get("numero")) == 3, "o disco sintético não foi lido"
    lista = pac.html_das_entradas_mapeadas(portas)
    casas = [casa for casa in lista.split("</li>") if casa]
    assert casas == [
        f'<li data-dica="Frente de cima · Entrada 1 · {ee.FACE_FRENTE}">1',
        f'<li data-dica="Entrada 2 · {ee.FACE_FRENTE}">2',
        f'<li data-dica="Entrada 3 · {ee.FACE_ATRAS}">3',
    ], lista
    aspas = pac.html_das_entradas_mapeadas(
        [{"nome": 'A "de cima" <b>', "numero": "4", "lugar_no_gabinete": ee.FACE_HUB}])
    assert aspas == (f'<li data-dica="A &quot;de cima&quot; &lt;b&gt; · Entrada 4 · {ee.FACE_HUB}">'
                     "4</li>"), "o nome escrito pelo usuário não vira marcação"
    assert "Nenhuma ainda." not in lista
    assert pac.html_das_entradas_mapeadas([]) == '<li class="vazio">Nenhuma ainda.</li>'
    assert pac.html_das_entradas_mapeadas(
        [{"nome": None, "numero": None, "rotulo": "Entrada 1-4"}]
    ) == '<li class="vazio">Nenhuma ainda.</li>', "a porta sem número ainda não é mapeada"


def test_a_conta_e_a_da_lista_e_nao_a_da_sessao(disco: pathlib.Path) -> None:
    portas = _tres_numeradas(disco)
    campos = pac.campos_do_mapear({"estado": "esperando", "portas": portas, "feitas": 0})
    assert campos["mapear-conta"] == "3 entradas mapeadas."
    assert pac.campos_do_mapear(
        {"estado": "esperando", "portas": portas[:1], "feitas": 5}
    )["mapear-conta"] == "1 entrada mapeada."
    vazio = pac.campos_do_mapear({"estado": "esperando", "portas": [], "feitas": 0})
    assert vazio["mapear-conta"] == "", "sem nenhuma, a lista já diz «Nenhuma ainda.»"
    assert "nenhuma" not in vazio["mapear-conta"].lower()


@pytest.mark.parametrize("porta", [
    {"rotulo": "Entrada 9", "usb": "2.0", "hub": "3-1", "hub_produto": "USB2.1 Hub", "storm": 0},
    {"rotulo": "Entrada 1", "usb": "3.0", "hub": "", "storm": 3},
    {"rotulo": "Entrada 2", "hub": "", "storm": 1, "lugar_no_gabinete": ee.FACE_FRENTE},
], ids=["hub-zero-quedas", "direto-tres-quedas", "uma-queda"])
def test_cada_valor_medido_comeca_com_maiuscula(porta: dict[str, Any]) -> None:
    fatos = pac.html_da_porta_medida(porta)
    valores = [v.split("</dd>")[0] for v in fatos.split("<dd>")[1:]]
    assert valores, fatos
    for valor in valores:
        assert valor[0].isupper() or valor[0].isdigit(), f"{valor!r} começa minúsculo"
    if porta.get("hub"):
        assert "<dd>Num hub (USB2.1 Hub)</dd>" in fatos
        assert "<dd>Nenhuma em 7 dias</dd>" in fatos
    else:
        assert "<dd>Direto no computador</dd>" in fatos


def _fluxo(gabinete: Gabinete) -> ee.MapearAsPortas:
    return ee.MapearAsPortas(ler=gabinete.ler, entradas=gabinete.entradas, storm={},
                             adaptadores=lambda: (Adaptador(interface="hci9"),))


def _salvar_vazio(fluxo: ee.MapearAsPortas, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pac, "_o_mapa", lambda: fluxo)
    pac.mapear_gravar(None, {"forma": {"nome": "", "lugar": ""}}, None)


def test_o_salvar_vazio_numera_a_porta_sem_numero(
    tmp_path: pathlib.Path, disco: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _escrever(disco, [{"nome": ee.FACE_FRENTE, "portas": ["1"]}],
              {"1": {"lugar": lugar_de(PCI_A, "1"), "nos": ["usb1-port1"], "nome": "Frente"}})
    gabinete = Gabinete(tmp_path / "sys", BOOT_1)
    fluxo = _fluxo(gabinete)
    fluxo.comecar()
    gabinete.plugar(1, "5", DUALSENSE)
    assert fluxo.olhar()["porta"]["numero"] is None, "a porta da vez tinha de nascer sem número"

    _salvar_vazio(fluxo, monkeypatch)

    documento = carregar_maquina()
    assert set(documento.mapa.portas) == {"1", "2"}, "o menor número livre é o 2"
    nova = documento.mapa.portas["2"]
    assert nova.lugar == lugar_de(PCI_A, "5") and nova.nome is None
    assert all("2" not in face.portas for face in documento.mapa.faces), "nasce fora de toda face"
    assert documento.mapa.portas["1"].nome == "Frente", "a outra entrada não muda"
    conta = pac.campos_do_mapear(fluxo.estado())["mapear-conta"]
    assert conta == "2 entradas mapeadas.", conta

    antes = disco.read_bytes()
    _salvar_vazio(fluxo, monkeypatch)
    assert disco.read_bytes() == antes, "o Salvar vazio na entrada sem face escreveu no disco"
    gravacao = fluxo.estado()[ee._CHAVE_DA_ULTIMA]
    assert gravacao is not None, "o dono não guardou a resposta do gesto"
    assert (gravacao["gravou"], gravacao["motivo"]) == (False, ""), gravacao


@pytest.mark.parametrize("nome", [None, "Frente de cima"], ids=["sem-nome", "com-nome"])
def test_o_salvar_vazio_na_numerada_nao_muda_o_que_o_usuario_disse(
    tmp_path: pathlib.Path, disco: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
    nome: str | None,
) -> None:
    entrada: dict[str, Any] = {"lugar": lugar_de(PCI_A, "5"), "nos": ["usb1-port5"]}
    if nome:
        entrada["nome"] = nome
    _escrever(disco, [{"nome": ee.FACE_FRENTE, "portas": ["1"]}], {"1": entrada})
    antes = json.loads(disco.read_text(encoding="utf-8"))["mapa"]
    gabinete = Gabinete(tmp_path / "sys", BOOT_1)
    fluxo = _fluxo(gabinete)
    fluxo.comecar()
    gabinete.plugar(1, "5", DUALSENSE)
    assert fluxo.olhar()["porta"]["numero"] == "1"

    _salvar_vazio(fluxo, monkeypatch)

    depois = json.loads(disco.read_text(encoding="utf-8"))["mapa"]
    assert depois["portas"]["1"].get("nome") == nome, "o Salvar vazio mexeu no nome da porta"
    assert [(f["nome"], f["portas"]) for f in depois["faces"]] == [
        (f["nome"], f["portas"]) for f in antes["faces"]], "o Salvar vazio mexeu na face"
    assert set(depois["portas"]) == {"1"}, "o Salvar vazio criou outra entrada"
    assert depois["portas"]["1"]["lugar"] == antes["portas"]["1"]["lugar"]


ROTEIRO = r"""
(function(){
  const out = {};
  function pintar(campos){
    for (const [k, v] of Object.entries(campos)) {
      const el = document.querySelector('#mapear-portas [data-campo="' + k + '"]');
      if (!el) { out.falta = (out.falta || []).concat([k]); continue; }
      if (el.dataset.hefAlvo === 'html') el.innerHTML = v;
      else if (el.dataset.hefAlvo === 'atributo') el.setAttribute(el.dataset.hefAtributo, v);
      else el.textContent = v;
    }
  }
  function medir(){
    const q = s => document.querySelector('#mapear-portas ' + s).getBoundingClientRect();
    const casas = document.querySelector('#mapear-portas .mp-casas');
    const itens = [...casas.children].map(li => [li.getBoundingClientRect(), li]);
    const distintos = f => new Set(itens.map(([r]) => Math.round(f(r)))).size;
    return {cx: q('.mp-cx').height, esq: q('.mp-esq').bottom, dir: q('.mp-dir').bottom,
            casas_alt: casas.clientHeight, casas_cheia: casas.scrollHeight,
            rolagem: getComputedStyle(casas).overflowY,
            casas_fim: q('.mp-casas').bottom, conta_fim: q('.mp-conta').bottom,
            rodape: q('.tn-rod').top, linhas: distintos(r => r.top), colunas: distintos(r => r.left),
            cortadas: itens.filter(([, li]) => li.scrollWidth > li.clientWidth + 1).length,
            quantas: itens.length,
            visivel: getComputedStyle(document.getElementById('mapear-portas')).display};
  }
  const cenas = __CENAS__;
  for (const [nome, campos] of Object.entries(cenas)) { pintar(campos); out[nome] = medir(); }
  return JSON.stringify(out);
})()
"""


QUANTAS = (1, 15, 25, 40, 65)
COLUNAS = {1: 1, 15: 5, 25: 5, 40: 8, 65: 13}


def _campos(quantas: int) -> dict[str, str]:
    portas = [{"nome": "", "numero": str(n), "lugar_no_gabinete": ee.FACE_HUB}
              for n in range(1, quantas + 1)]
    porta = {"rotulo": "Entrada 9", "usb": "2.0", "hub": "3-1", "hub_produto": "USB2.1 Hub",
             "storm": 0, "lugar_no_gabinete": ee.FACE_HUB}
    return pac.campos_do_mapear({"estado": "porta", "porta": porta, "portas": portas})


def _cenas() -> dict[str, dict[str, str]]:
    cenas = {f"porta-{n}": _campos(n) for n in QUANTAS}
    for n in QUANTAS:
        portas = [{"nome": "", "numero": str(i), "lugar_no_gabinete": ee.FACE_HUB}
                  for i in range(1, n + 1)]
        cenas[f"esperando-{n}"] = pac.campos_do_mapear({"estado": "esperando", "portas": portas})
    return cenas


@pytest.fixture(scope="module")
def no_webkit() -> dict[str, Any]:
    from hefesto_dualsense4unix.interface import onde

    pagina = onde.pagina("08-conexoes.html")
    if not pagina.is_file():
        pytest.skip("o desenho da 08 não está no disco — rode o gerador")
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    roteiro = ROTEIRO.replace("__CENAS__", json.dumps(_cenas()))
    saiu: list[str] = []
    janela = Gtk.OffscreenWindow()
    view = WebKit2.WebView()
    view.set_size_request(1600, 855)
    janela.add(view)
    janela.show_all()

    def guardou(v: Any, res: Any) -> None:
        try:
            saiu.append(v.evaluate_javascript_finish(res).to_string())
        except Exception as e:  # pragma: no cover
            saiu.append(f"ERRO {e}")
        Gtk.main_quit()

    def carregou(v: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            v.evaluate_javascript(roteiro, -1, None, None, None, guardou)

    view.connect("load-changed", carregou)
    view.load_uri(pagina.as_uri() + "#mapear-portas")
    guarda = GLib.timeout_add(30000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert saiu, "o WebKit não respondeu em 30 s"
    assert not saiu[0].startswith("ERRO"), saiu[0]
    return dict(json.loads(saiu[0]))


def test_as_casas_cabem_sem_rolar_e_nao_empurram_o_dialogo(no_webkit: dict[str, Any]) -> None:
    assert "falta" not in no_webkit, f"o desenho não tem onde pintar {no_webkit.get('falta')}"
    uma = no_webkit["porta-1"]
    assert uma["visivel"] != "none", "o «Mapear Entradas» não abriu pela âncora"
    for nome, medida in no_webkit.items():
        quantas = int(nome.rsplit("-", 1)[1])
        assert medida["quantas"] == quantas, f"{nome}: {medida['quantas']} casas pintadas"
        assert medida["rolagem"] not in ("auto", "scroll"), f"{nome}: a grade voltou a rolar"
        assert medida["casas_cheia"] <= medida["casas_alt"] + 1, (
            f"{nome}: {medida['casas_cheia']} px de casas em {medida['casas_alt']} px")
        assert medida["colunas"] == COLUNAS[quantas], f"{nome}: {medida['colunas']} colunas"
        assert medida["linhas"] <= 5, f"{nome}: {medida['linhas']} linhas de casas"
        assert medida["cortadas"] == 0, f"{nome}: {medida['cortadas']} números cortados"
        assert medida["casas_fim"] <= medida["conta_fim"] <= medida["rodape"], (
            f"{nome}: as casas acabam em {medida['casas_fim']:.0f}, a conta em "
            f"{medida['conta_fim']:.0f} e o rodapé começa em {medida['rodape']:.0f}")
        assert medida["cx"] <= 400, f"{nome}: o diálogo tem {medida['cx']:.0f} px"
        if nome.startswith("porta-"):
            assert abs(medida["cx"] - uma["cx"]) < 2, (
                f"{nome} empurrou o diálogo: {uma['cx']:.0f} px com uma, {medida['cx']:.0f} agora")
            assert abs(medida["dir"] - medida["esq"]) < 2, (
                f"{nome}: a direita acaba em {medida['dir']:.0f} e a esquerda em {medida['esq']:.0f}")
