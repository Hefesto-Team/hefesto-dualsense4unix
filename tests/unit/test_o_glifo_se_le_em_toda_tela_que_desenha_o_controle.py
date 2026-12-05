"""D-0312-O-PISO-DO-GLIFO-VALE-EM-TODA-TELA-QUE-DESENHA-O-CONTROLE: o glifo se lê a 3:1.

Na folha gerada, sem tela: o símbolo da face de cada modelo contra o forro do botão (o tom da
zona a meia luz sobre o da casca e o fundo da tela), e a letra do analógico contra o miolo. No
WebKit, em cada página que traz o controle (04, 05, 08 e a calibração, no desenho e no
publicado): o desenho de todos os modelos entra no lugar do da página e cada glifo à vista é
medido contra o que fica por baixo, modelo a modelo e sem modelo, e também o controle que a
página já traz. Medido este, a folha que a página traz sai antes de o
desenho novo entrar: no produto o bloco dos controles se troca inteiro, com a folha nova junto.
MORDIDA: `a_que_pinta` devolvendo a legível da borda (2,2:1) reprova o White nas duas réguas.
"""

from __future__ import annotations

import importlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.utils.color_contrast import razao_contraste

RAIZ = Path(__file__).resolve().parents[2]
FOLHA = RAIZ / "src/hefesto_dualsense4unix/interface/ds_limpo.svg"
PAGINAS = ["04-iluminacao.html", "05-vibracao.html", "08-conexoes.html", "calibrar-sensores.html"]

MEDIR = r"""
  const GEO = 'path,polygon,circle,ellipse,rect,line,polyline,text';
  const luz = s => { const v = (s.match(/[\d.]+/g) || []).slice(0, 3).map(Number).map(c => {
      c /= 255; return c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4; });
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
  const contraste = (a, b) => {
    const [x, y] = [luz(a), luz(b)].sort((p, q) => q - p); return (x + .05) / (y + .05); };
  const rgb = c => /^rgb/.test(c) && !/rgba\(.*, 0\)$/.test(c);
  const acima = (e, f) => { for (let n = e; n && n.nodeType === 1; n = n.parentNode) f(n); };
  const opacidade = e => { let o = 1; acima(e, n => o *= +getComputedStyle(n).opacity); return o; };
  const some = e => { let s = false; acima(e, n => { const c = getComputedStyle(n);
    s = s || c.display === 'none' || c.visibility === 'hidden'; }); return s; };
  const tinta = g => { const cores = new Set();
    for (const e of g.querySelectorAll(GEO)) { const c = getComputedStyle(e);
      if (rgb(c.fill) && e.tagName !== 'line' && +c.fillOpacity !== 0) cores.add(c.fill);
      if (rgb(c.stroke) && parseFloat(c.strokeWidth) > 0) cores.add(c.stroke); }
    return [...cores]; };
  const fundo = e => { let cor = '';
    acima(e, n => { if (!cor && !(n instanceof SVGElement)) {
      const c = getComputedStyle(n).backgroundColor; if (rgb(c)) cor = c; } });
    return cor || 'rgb(0, 0, 0)'; };
  const mistura = (f, t, a) => { const p = s => (s.match(/[\d.]+/g) || []).slice(0, 3).map(Number);
    const [x, y] = [p(f), p(t)];
    return 'rgb(' + x.map((c, i) => Math.round(c * (1 - a) + y[i] * a)).join(', ') + ')'; };
  const tintas = c => { const u = c.fill.match(/url\("?#([^")]+)"?\)/);
    if (!u) return [c.fill];
    const molde = document.getElementById(u[1]);
    return [...molde.querySelectorAll('rect')].map(e => getComputedStyle(e).fill)
      .concat([...molde.querySelectorAll('stop')].map(e => getComputedStyle(e).stopColor))
      .filter(rgb); };
  const sob = (svg, g) => {
    const r = g.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    const camadas = [...svg.querySelectorAll(GEO)].filter(e => {
      const c = getComputedStyle(e);
      if (typeof e.isPointInFill !== 'function') return false;
      if (e.closest('[id*="glifo-"], defs, .alvo')) return false;
      if (!(rgb(c.fill) || /^url/.test(c.fill)) || some(e)) return false;
      if (opacidade(e) === 0 || +c.fillOpacity === 0) return false;
      const pt = svg.createSVGPoint(); pt.x = x; pt.y = y;
      return e.isPointInFill(pt.matrixTransform(e.getScreenCTM().inverse())); });
    let fundos = [fundo(svg)];
    for (const e of camadas) {
      const c = getComputedStyle(e), a = +c.fillOpacity * opacidade(e);
      fundos = fundos.flatMap(f => tintas(c).map(t => mistura(f, t, a)));
    }
    return fundos;
  };
  const mede = svg => [...svg.querySelectorAll('[id*="glifo-"]')].filter(
      g => !some(g) && opacidade(g) > 0 && g.getBoundingClientRect().width > .2).map(g => {
    const cores = tinta(g), fundos = sob(svg, g);
    let pior = cores.length && fundos.length ? 99 : 0;
    for (const c of cores) for (const f of fundos) pior = Math.min(pior, contraste(c, f));
    return [g.id.replace(/^.*glifo-/, ''), +pior.toFixed(2)]; });
  const com_glifo = s => s.querySelector('[id*="glifo-"]') && !some(s)
    && s.getBoundingClientRect().width > 4;
"""

POE_TODOS_OS_MODELOS = "(function(){" + MEDIR + r"""
  const da_pagina = {};
  for (const svg of [...document.querySelectorAll('svg')].filter(com_glifo))
    da_pagina[svg.dataset.colorway || ''] = mede(svg);
  window.__da_pagina = da_pagina;
  document.querySelectorAll('style[id$="cores-do-dualsense-folha"]').forEach(f => f.remove());
  const alvo = [...document.querySelectorAll('svg')].find(com_glifo);
  if (!alvo) return 'sem desenho';
  const caixa = document.createElement('div');
  caixa.innerHTML = __DESENHO__;
  const novo = caixa.querySelector('svg');
  novo.setAttribute('class', alvo.getAttribute('class'));
  novo.id = 'regua-do-glifo';
  alvo.parentNode.insertBefore(novo, alvo);
  alvo.style.display = 'none';
  return 'ok';
})()
"""

MEDE = "(function(){" + MEDIR + r"""
  const saida = {da_pagina: window.__da_pagina || {}, de_todos: {}};
  const regua = document.getElementById('regua-do-glifo');
  if (regua) {
    const modelos = [...new Set((regua.querySelector('style').textContent
      .match(/svg\[data-colorway="[^"]+"\]\{/g) || []).map(s => s.slice(19, -3)))];
    for (const cw of ['', ...modelos]) {
      regua.dataset.colorway = cw; saida.de_todos[cw] = mede(regua); }
  }
  return JSON.stringify(saida);
})()
"""


def _gerador() -> Any:
    sys.path.insert(0, str(RAIZ / "scripts"))
    import gerar_cores_do_dualsense as gerador

    return gerador


def _modelos_da_folha() -> dict[str, dict[str, str]]:
    folha = FOLHA.read_text(encoding="utf-8")
    return {cw: dict(re.findall(r"--z-([a-z_-]+):([^;]+)", corpo))
            for cw, corpo in re.findall(r'svg\[data-colorway="([^"]+)"\]\{([^}]*)\}', folha)}


def _rgb(hexa: str) -> tuple[int, int, int]:
    return int(hexa[1:3], 16), int(hexa[3:5], 16), int(hexa[5:7], 16)


def test_na_folha_o_simbolo_e_a_letra_do_analogico_se_leem_em_todo_modelo() -> None:
    """Prova da D-0312-O-PISO-DO-GLIFO-VALE-EM-TODA-TELA-QUE-DESENHA-O-CONTROLE."""
    gerador = _gerador()
    folha = FOLHA.read_text(encoding="utf-8")
    modelos = _modelos_da_folha()
    assert len(modelos) >= 28, f"a régua leu só {len(modelos)} modelos"
    medidos = 0
    zonas = gerador.modelos()
    for cw, cores in modelos.items():
        simbolo = cores["simbolos"].strip()
        if simbolo.startswith("#"):
            medidos += 1
            fundos = gerador.fundos_do_forro(
                cores["botoes_face"].strip(), gerador.casca_do_lado(zonas[cw], cores, "casca_dir"))
            assert len(fundos) >= 2
            razao = min(razao_contraste(_rgb(simbolo), _rgb(f)) for f in fundos)
            assert razao >= gerador.RAZAO_DO_GLIFO == 3.0, f"{cw}: símbolo {simbolo} a {razao:.2f}"
            conta = gerador.tintas_do_modelo(cw, zonas[cw])["simbolos"]
            assert simbolo.lower() == conta.lower()
        miolo = cores["analogicos"].strip()
        faixas = list(gerador.HACHURA_SEM_HEX) if miolo.startswith("url(") else [miolo]
        regra = re.search(rf'svg\[data-colorway="{cw}"\] :is\(\[id\$="glifo-stick_l"\],'
                          r'\[id\$="glifo-stick_r"\]\)\{color:(#[0-9a-f]{6})', folha)
        letra = regra.group(1) if regra else gerador.LETRA_DO_ANALOGICO
        razao = min(razao_contraste(_rgb(letra), _rgb(f)) for f in faixas)
        assert razao >= 3.0, f"{cw}: a letra do analógico {letra} a {razao:.2f} sobre {faixas}"
    assert medidos >= 25, f"só {medidos} símbolos com cor medida"
    topo = (FOLHA.parent / "topo.html").read_text(encoding="utf-8")
    assert f"{{fill:{gerador.MIOLO_SEM_MODELO} !important}}" in topo, (
        "o miolo sem modelo do topo.html mudou de cor e a letra do gerador não o seguiu")


@pytest.mark.parametrize(("cor", "fundos"), [
    ("#5f5f60", ["#21222c"]), ("#f8f8f2", ["#e4e0d8"]), ("#c8ccda", ["#8fbf3a"]),
    ("#1a1a1c", ["#282a36"]), ("#c8102e", ["#21222c"]), ("#f8f8f2", ["#5a5a64", "#8a8a96"]),
])
def test_o_tom_que_se_le_guarda_a_matiz_e_alcanca_o_piso(cor: str, fundos: list[str]) -> None:
    """Prova da D-0312-O-GLIFO-DO-MAPA-TEM-PISO-DE-CONTRASTE."""
    import colorsys

    def matiz(hexa: str) -> tuple[float, float]:
        h, _l, sat = colorsys.rgb_to_hls(*(c / 255 for c in _rgb(hexa)))
        return h, sat

    def razao(hexa: str) -> float:
        return min(razao_contraste(_rgb(hexa), _rgb(f)) for f in fundos)

    lido = _gerador().tom_que_se_le(cor, fundos)
    assert razao(lido) >= 3.0
    if razao(cor) >= 3:
        assert lido == cor, "a cor que já se lê não se mexe"
    elif matiz(cor)[1] > .1:
        assert abs(matiz(lido)[0] - matiz(cor)[0]) < .02, (cor, lido)


def test_no_desenho_de_teclas_cheias_o_glifo_se_le_sobre_a_tecla_em_todo_modelo() -> None:
    """O controle vivo da janela das extensões: o glifo vai claro ou escuro pela tecla que o
    carrega. MORDIDA: `mapa.css_do_contraste` sem as regras por modelo reprova o White."""
    from hefesto_dualsense4unix.interface import controle_vivo as cv
    from hefesto_dualsense4unix.interface import mapa

    gerador = _gerador()
    claro, escuro, neutro = (mapa._cor_do_tema(n) for n in ("branco", "app-bg", "sem-plastico"))
    zona_de = mapa._zonas()
    glifos = sorted(set(re.findall(r'id="glifo-([a-z0-9_]+)"', FOLHA.read_text(encoding="utf-8"))))
    assert mapa.css_do_contraste().splitlines()[0].strip().startswith(".mc svg.ds .sobre{")
    medidos = 0
    for cw, cores in _modelos_da_folha().items():
        escuros = cv.pintura_do_modelo(cw)[1]
        for pid in glifos:
            tecla = cores.get(zona_de.get(pid, "casca-solida"), neutro).strip()
            faixas = (list(gerador.HACHURA_SEM_HEX) if tecla.startswith("url(")
                      else [tecla if tecla.startswith("#") else neutro])
            cor = escuro if pid in escuros else claro
            razao = min(razao_contraste(_rgb(cor), _rgb(f)) for f in faixas)
            medidos += 1
            assert razao >= 3.0, f"{cw}, {pid}: glifo {cor} a {razao:.2f} sobre {faixas}"
    assert medidos >= 28 * 17, medidos


@pytest.mark.parametrize("publicado", [False, True], ids=["desenho", "publicado"])
@pytest.mark.parametrize("arquivo", PAGINAS)
def test_em_cada_pagina_todo_glifo_a_vista_se_le_em_todo_modelo(
    arquivo: str, publicado: bool,
) -> None:
    """Prova da D-0312-O-PISO-DO-GLIFO-VALE-EM-TODA-TELA-QUE-DESENHA-O-CONTROLE."""
    from tests.conftest import exigir_gi_real

    exigir_gi_real("abre as páginas que desenham o controle num WebKit")
    from hefesto_dualsense4unix.interface import onde
    from tests.unit.test_a_secao_cabe_o_painel_aberto import _no_webkit

    importlib.import_module("hefesto_dualsense4unix.interface.pacotes")
    monta = importlib.import_module("hefesto_dualsense4unix.interface.monta")
    desenho = monta.svg("rg", "white", todos_os_modelos=True)
    lido = _no_webkit(
        onde.pagina(arquivo, publicado=publicado), 0,
        prepara=POE_TODOS_OS_MODELOS.replace("__DESENHO__", json.dumps(desenho)), mede=MEDE)
    todos = lido["de_todos"]
    assert len(todos) >= 29, f"{arquivo}: a régua mediu só {len(todos)} modelos"
    for cw, pares in todos.items():
        assert len(pares) >= 16, f"{arquivo}, {cw or 'sem modelo'}: só {len(pares)} glifos à vista"
        fracos = [(g, c) for g, c in pares if c < 3]
        assert not fracos, f"{arquivo}, modelo {cw or 'sem modelo'}: glifo apagado {fracos}"
    assert lido["da_pagina"], f"{arquivo}: nenhum controle desenhado na página"
    for cw, pares in lido["da_pagina"].items():
        fracos = [(g, c) for g, c in pares if c < 3]
        assert not fracos, f"{arquivo}, o controle {cw} da página: glifo apagado {fracos}"
