from __future__ import annotations

import json
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import onde
from tests.conftest import recolhe_a_pagina


NO_ENSAIO = False
QUAL = "publicada"


MEDIR = r"""
(function(){
  const q = s => document.querySelector(s);
  const r = el => el.getBoundingClientRect();
  const corpo = q('.pagina > .corpo'), painel = q('#painel');
  const visivel = el => !el.closest('button');
  const palavras = [], linhas = new Set();
  const anda = document.createTreeWalker(painel, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = anda.nextNode())) {
    const p = n.parentElement;
    if (!p || !visivel(p) || p.closest('.dica')) continue;
    n.textContent.split(/\s+/).filter(w => /[A-Za-zÀ-ÿ0-9]/.test(w)).forEach(w => palavras.push(w));
  }
  const chapas = [...document.querySelectorAll('#faces .chapa')];
  const resumo = q('#painel > p');
  const alturaDaLinha = resumo ? parseFloat(getComputedStyle(resumo).lineHeight) : 0;
  return JSON.stringify({
    modo: (q('.modo[aria-pressed="true"]') || {}).textContent,
    corpo: [corpo.scrollHeight, corpo.clientHeight], corpo_top: r(corpo).top,
    corpo_bottom: r(corpo).bottom,
    caixa: [Math.round(r(q('.pagina')).left), Math.round(r(q('.pagina')).top),
            Math.round(r(q('.pagina')).width), Math.round(r(q('.pagina')).height)],
    resumo: resumo ? {altura: r(resumo).height, retangulos: resumo.getClientRects().length,
                      linha: alturaDaLinha, texto: resumo.innerText} : null,
    palavras: palavras.length, texto: (painel.innerText || '').replace(/\s+/g, ' ').trim(),
    legenda_bottom: r(q('#legenda')).bottom,
    primeira_chapa_top: chapas.length ? r(chapas[0]).top : null,
    faces_bottom: r(q('#faces')).bottom, bandeja_bottom: r(q('.palco > .bandeja')).bottom,
    lista: [q('#bandeja').scrollHeight, q('#bandeja').clientHeight],
    titulo_da_bandeja: (q('.bandeja h3') || {}).textContent,
    chapas: chapas.map(c => ({n: c.querySelectorAll(':scope > .soquete').length,
      linhas: [...new Set([...c.querySelectorAll(':scope > .soquete')]
        .map(s => Math.round(r(s).top)))]})),
    ids_reexaminar: document.querySelectorAll('[id="reexaminar"]').length,
    ja_movi: !!q('#painel .ja-movi'),
    entao: (function(){ const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      let n, achou = false; while ((n = w.nextNode())) {
        if (n.parentElement && !n.parentElement.closest('script,style')
            && /\bentao\b/i.test(n.textContent)) achou = true; }
      return achou; })(),
    pergunta: (q('#chamada-mao') || {}).innerText || null,
    pergunta_e_escolhas: q('#chamada-mao') && q('#painel .escolhas .escolha')
      ? [Math.round(r(q('#chamada-mao')).top), Math.round(r(q('#painel .escolhas .escolha')).top),
         Math.round(r(q('#chamada-mao')).bottom),
         Math.round(r(q('#painel .escolhas .escolha')).bottom)]
      : null,
    nao_presumo: /n[ãa]o presumo/i.test(painel.innerText),
    porques: [...document.querySelectorAll('#faces .porque')]
      .map(e => e.textContent.trim()).filter(Boolean),
    faces_null: /\bnull\b|\bundefined\b/i.test(q('#faces').innerText),
  });
})()
"""


@recolhe_a_pagina
def _no_webkit(
    pagina: str, tamanho: tuple[int, int], passos: list[str], ancora: str = ""
) -> list[Any]:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("abre a página num WebKit")
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    from hefesto_dualsense4unix.interface import hefesto_vivo

    respostas: list[str] = []
    view = WebKit2.WebView()
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(*tamanho)
    view.set_size_request(*tamanho)
    janela.add(view)
    janela.show_all()
    fila = [hefesto_vivo.BOOTSTRAP, *passos]

    def seguinte() -> bool:
        if not fila:
            Gtk.main_quit()
            return False

        def respondeu(v: Any, res: Any, _u: Any = None) -> None:
            try:
                respostas.append(v.evaluate_javascript_finish(res).to_string())
            except Exception as erro:
                respostas.append(f"ERRO {erro}")
            GLib.timeout_add(80, seguinte)

        view.evaluate_javascript(fila.pop(0), -1, None, None, None, respondeu, None)
        return False

    def carregou(_v: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            GLib.timeout_add(50, seguinte)

    view.connect("load-changed", carregou)
    view.load_uri(
        onde.pagina(pagina, publicado=not NO_ENSAIO).as_uri() + (f"#{ancora}" if ancora else "")
    )
    guarda = GLib.timeout_add(40000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert len(respostas) == len(passos) + 1, f"o WebKit parou no meio ({QUAL}): {respostas}"
    return [json.loads(x) if x.startswith(("{", "[")) else x for x in respostas[1:]]


