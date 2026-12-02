"""O «Ver no mapa» leva direto à entrada com problema, acesa e centrada na chegada (02/12/2026).

A dica da ordem, a do Wi-Fi que cai e a do receptor que sofre levam no endereço a entrada do
aparelho (`mapa-das-portas.html#entrada-N`); sem entrada sabida, o endereço é o da página. No mapa,
a entrada da chegada acende e vai ao meio da janela, e outra chegada troca de entrada.

MORDIDA: devolver o `href=PAGINA_DO_MAPA` à dica reprova os endereços; tirar o `data-chegada` do
desenho da entrada no molde reprova a entrada acesa.
"""
from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import dicas_da_conexao as dicas
from hefesto_dualsense4unix.interface import onde

PAGINA = "mapa-das-portas.html"
JANELA = (760, 420)


def test_o_endereco_leva_a_entrada_so_com_o_numero_sabido() -> None:
    assert dicas.mapa_na_entrada("7") == f"{PAGINA}#entrada-7"
    assert dicas.mapa_na_entrada("") == PAGINA
    assert dicas.mapa_na_entrada("Entrada 7") == PAGINA, "o endereço leva o número, não o rótulo"


def test_as_tres_dicas_levam_a_entrada_no_ver_no_mapa() -> None:
    ordem = SimpleNamespace(chave="teclado-no-hub", destino="", acao="", por_que_importa=None)
    da_ordem = dicas.dica_da_ordem(ordem, "problema", slot=0, entrada="4")
    do_wifi = dicas.dica_do_wifi("caiu 3 vezes em 30 min", True, "causa", dicas.AJUSTE, entrada="9")
    do_receptor = dicas.dica_do_receptor("teclado", "3 teclas presas", "em 1 h", entrada="12")
    assert da_ordem.acao.href == f"{PAGINA}#entrada-4"
    assert do_wifi.acao.href == f"{PAGINA}#entrada-9"
    assert do_receptor.acao.href == f"{PAGINA}#entrada-12"
    assert dicas.dica_do_receptor("mouse", "x", "y").acao.href == PAGINA


def test_a_conexoes_acha_a_entrada_de_quem_ocupa_a_porta(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("o pacote da Conexões carrega o GTK")
    from hefesto_dualsense4unix.integrations import mapa_das_portas
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08

    monkeypatch.setattr(a08, "_declaracao", lambda: SimpleNamespace(mapa=object()))
    monkeypatch.setattr(mapa_das_portas, "porta_de",
                        lambda _mapa, caminho: {"3-1.4": "7"}.get(caminho))
    cena = {"portas": [{"id": "porta-aaaa:bbbb", "caminho": "3-1.4", "ocupa": "aaaa:bbbb"},
                       {"id": "porta-cccc:dddd", "caminho": "1-2", "ocupa": "cccc:dddd"}]}
    assert a08._a_entrada_de_quem_ocupa(cena, "aaaa:bbbb") == "7"
    assert a08._a_entrada_de_quem_ocupa(cena, "cccc:dddd") == "", "porta fora do mapa declarado"
    assert a08._a_entrada_de_quem_ocupa(cena, "ninguem") == ""
    monkeypatch.setattr(a08, "_declaracao", lambda: SimpleNamespace(mapa=None))
    assert a08._a_entrada_de_quem_ocupa(cena, "aaaa:bbbb") == ""


IR = ("(function(){ const p = [...document.querySelectorAll('.plug[data-porta]')];"
      " window.__alvos = [p[p.length - 1].dataset.porta, p[0].dataset.porta];"
      " location.hash = '#entrada-' + window.__alvos[QUAL]; return 'ok'; })()")
LER = """
(function(){
  const acesas = [...document.querySelectorAll('.plug[data-chegada="1"]')];
  const r = acesas.length ? acesas[0].getBoundingClientRect() : null;
  return JSON.stringify({
    pedida: window.__alvos[QUAL], acesas: acesas.map(e => e.dataset.porta),
    dentro: !!r && r.top >= 0 && r.left >= 0 && r.bottom <= innerHeight && r.right <= innerWidth});
})()
"""


def _no_webkit(passos: list[str]) -> list[Any]:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("abre o mapa das conexões num WebKit")
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    respostas: list[str] = []
    view = WebKit2.WebView()
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(*JANELA)
    view.set_size_request(*JANELA)
    janela.add(view)
    janela.show_all()
    fila = list(passos)

    def seguinte() -> bool:
        if not fila:
            Gtk.main_quit()
            return False

        def respondeu(v: Any, res: Any, _u: Any = None) -> None:
            try:
                respostas.append(v.evaluate_javascript_finish(res).to_string())
            except Exception as erro:
                respostas.append(f"ERRO {erro}")
            GLib.timeout_add(250, seguinte)

        view.evaluate_javascript(fila.pop(0), -1, None, None, None, respondeu, None)
        return False

    def carregou(_v: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            GLib.timeout_add(250, seguinte)

    view.connect("load-changed", carregou)
    view.load_uri(onde.pagina(PAGINA, publicado=False).as_uri())
    guarda = GLib.timeout_add(40000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert len(respostas) == len(passos), f"o WebKit parou no meio: {respostas}"
    return [json.loads(x) if x.startswith("{") else x for x in respostas]


def test_o_mapa_acende_e_centra_a_entrada_da_chegada() -> None:
    lidas = _no_webkit([IR.replace("QUAL", "0"), LER.replace("QUAL", "0"),
                        IR.replace("QUAL", "1"), LER.replace("QUAL", "1")])
    for lida in (lidas[1], lidas[3]):
        assert lida["acesas"] == [lida["pedida"]], lida
        assert lida["dentro"], f"a entrada da chegada ficou fora da janela: {lida}"
    assert lidas[1]["pedida"] != lidas[3]["pedida"]
