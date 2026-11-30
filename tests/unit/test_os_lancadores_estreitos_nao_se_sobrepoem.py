"""Os lançadores na janela estreita: nenhum texto por cima de outro, nenhum botão cortado.

A sonda abre o desenho da 07 num WebKit sob a tela de mentira, em cada vista, e mede cada linha da
fila: o nome, a contagem, o aviso do Proton e cada botão sem cruzar outro em mais de 1 px, cada
botão inteiro na linha e na parte visível da lista, sem corte por dentro, e a lista sem rolagem
horizontal.
A 940 px a linha do Lutris não cabe (medido em 30/11/2026): a régua fica em `xfail(strict=True)` até
o desenho escolhido (D-3011-OS-LANCADORES-ESTREITOS-SE-CORRIGEM), e a correção tira a marca.
MORDIDA (30/11/2026): com qualquer opção do desenho aplicada, a 940 px passa e a marca reprova por
passar; sem a opção, reprovam a sobreposição, o corte e a rolagem.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
DESENHO = RAIZ / "mockup" / "07-lancadores.html"
VISTAS = ((940, 809), (1212, 809), (1918, 840))
DECISAO = "D-3011-OS-LANCADORES-ESTREITOS-SE-CORRIGEM"

_SONDA = r"""
import json, pathlib, sys
from hefesto_dualsense4unix.utils.tela_de_mentira import garantir_tela_de_mentira
garantir_tela_de_mentira(anunciar=False)
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk
from hefesto_dualsense4unix.interface.janela import PonteDaTela

PAGINA = pathlib.Path(sys.argv[1])
VISTAS = json.loads(sys.argv[2])
MEDIR = '''
(function(){
  const fila = document.querySelector('.lanc-fila');
  const caixa = e => { const r = e.getBoundingClientRect();
    return [r.left, r.top, r.right, r.bottom].map(v => Math.round(v * 10) / 10); };
  const visivel = e => { const s = getComputedStyle(e);
    return s.display !== 'none' && s.visibility !== 'hidden' && e.getClientRects().length > 0; };
  const nome = e => (e.getAttribute('aria-label') || e.textContent || '').trim().slice(0, 40);
  const vf = caixa(fila);
  const x0 = vf[0] + fila.clientLeft, y0 = vf[1] + fila.clientTop;
  const vista = [x0, y0, x0 + fila.clientWidth, y0 + fila.clientHeight];
  const PECAS = '.lanc-nome, .lf-n, .lf-imped, .lanc-jogos, .lf-botoes .btn';
  const linhas = [...fila.querySelectorAll(':scope > .lf')].filter(visivel).map(lf => {
    const pecas = [...lf.querySelectorAll(PECAS)]
      .filter(e => visivel(e) && ((e.textContent || '').trim() !== '' || e.matches('.btn')))
      .map(e => ({quem: nome(e), botao: e.matches('.btn, .lf-imped'), caixa: caixa(e),
                  corte: e.scrollWidth - e.clientWidth}));
    return {linha: lf.getAttribute('data-lancador') || nome(lf), caixa: caixa(lf), pecas};
  });
  return JSON.stringify({vista, rola: [fila.scrollWidth, fila.clientWidth], linhas});
})()
'''
saida = {}
for largura, altura in VISTAS:
    ponte = PonteDaTela(folha=None)
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(largura, altura)
    janela.add(ponte.view)
    janela.show_all()
    ponte.view.load_uri(PAGINA.as_uri())
    fim = GLib.get_monotonic_time() + 4_000_000
    while GLib.get_monotonic_time() < fim:
        Gtk.main_iteration_do(False)
    caixa = {}
    ponte.perguntar(MEDIR, lambda v, e: caixa.update(v=v, e=repr(e) if e else ""))
    fim = GLib.get_monotonic_time() + 8_000_000
    while "v" not in caixa and GLib.get_monotonic_time() < fim:
        Gtk.main_iteration_do(False)
    saida[str(largura)] = json.loads(caixa["v"]) if caixa.get("v") else caixa
    janela.destroy()
print(json.dumps(saida))
"""


@pytest.fixture(scope="module")
def medida() -> dict[str, dict]:
    ambiente = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    filho = subprocess.run(
        [sys.executable, "-c", _SONDA, str(DESENHO), json.dumps(VISTAS)], env=ambiente,
        capture_output=True, text=True, timeout=240)
    from tests.conftest import a_sonda_do_webkit_subiu

    a_sonda_do_webkit_subiu(filho)
    return dict(json.loads(filho.stdout.strip().splitlines()[-1]))


def _cruzam(a: list[float], b: list[float]) -> bool:
    return min(a[2], b[2]) - max(a[0], b[0]) > 1 and min(a[3], b[3]) - max(a[1], b[1]) > 1


def _dentro(peca: list[float], caixa: list[float]) -> bool:
    return (peca[0] >= caixa[0] - 0.5 and peca[2] <= caixa[2] + 0.5
            and peca[1] >= caixa[1] - 0.5 and peca[3] <= caixa[3] + 0.5)


def defeitos_da_vista(m: dict) -> list[str]:
    """Os defeitos de uma largura medida: sobreposição, peça cortada e rolagem horizontal."""
    if "linhas" not in m:
        return [f"a sonda não mediu: {m}"]
    achados = []
    rola, vista = m["rola"], m["vista"]
    if rola[0] > rola[1] + 1:
        achados.append(f"a lista rola na horizontal ({rola[0]} > {rola[1]} px)")
    for linha in m["linhas"]:
        pecas = linha["pecas"]
        for i, a in enumerate(pecas):
            for b in pecas[i + 1:]:
                if _cruzam(a["caixa"], b["caixa"]):
                    achados.append(f"{linha['linha']}: «{a['quem']}» por cima de «{b['quem']}»")
            if not a["botao"]:
                continue
            if not _dentro(a["caixa"], linha["caixa"]):
                achados.append(f"{linha['linha']}: «{a['quem']}» sai da linha {a['caixa']}")
            elif not _dentro(a["caixa"], vista):
                achados.append(f"{linha['linha']}: «{a['quem']}» sai da parte visível da lista")
            if a["corte"] > 1:
                achados.append(f"{linha['linha']}: «{a['quem']}» corta {a['corte']} px por dentro")
    return achados


def _caso(largura: int, altura: int) -> object:
    marca = pytest.mark.xfail(
        largura == 940, strict=True,
        reason=f"a linha do Lutris não cabe a 940 px; espera o desenho escolhido ({DECISAO})")
    return pytest.param(largura, altura, marks=marca, id=f"{largura}x{altura}")


@pytest.mark.parametrize(("largura", "altura"), [_caso(w, h) for w, h in VISTAS])
def test_nenhum_texto_por_cima_de_outro_e_nenhum_botao_cortado(
        medida: dict[str, dict], largura: int, altura: int) -> None:
    m = medida[str(largura)]
    assert m.get("linhas"), f"a fila dos lançadores não foi medida a {largura}x{altura}: {m}"
    achados = defeitos_da_vista(m)
    assert not achados, f"a {largura}x{altura}: " + "; ".join(achados)


def test_a_regua_acusa_o_texto_por_cima_e_o_botao_fora() -> None:
    """A régua julga o que deve: uma medida forjada com os três defeitos dá os três achados."""
    forjada = {
        "rola": [460, 413], "vista": [0, 0, 413, 300],
        "linhas": [{"linha": "lutris", "caixa": [0, 0, 460, 36], "pecas": [
            {"quem": "Lutris", "botao": False, "caixa": [40, 4, 90, 18], "corte": 0},
            {"quem": "1 fora do Proton fixado", "botao": True, "caixa": [60, 8, 190, 28],
             "corte": 0},
            {"quem": "Configurar", "botao": True, "caixa": [380, 5, 456, 31], "corte": 9},
        ]}],
    }
    achados = defeitos_da_vista(forjada)
    assert any("rola na horizontal" in a for a in achados), achados
    assert any("por cima" in a for a in achados), achados
    assert any("Configurar" in a and "parte visível" in a for a in achados), achados
    assert any("corta 9 px" in a for a in achados), achados
    limpa = {"rola": [413, 413], "vista": [0, 0, 413, 300],
             "linhas": [{"linha": "steam", "caixa": [0, 0, 413, 36], "pecas": [
                 {"quem": "Steam", "botao": False, "caixa": [40, 4, 90, 18], "corte": 0},
                 {"quem": "Identificar", "botao": True, "caixa": [200, 5, 276, 31], "corte": 0},
             ]}]}
    assert defeitos_da_vista(limpa) == []
