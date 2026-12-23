from __future__ import annotations

from typing import Any


from tests.unit.test_aba07_lancadores import (  # noqa: F401
    ctx,
    lar,
)
from tests.unit.apoio_a_coluna_agora_e_o_parar_tudo_vem_do_servico import (  # noqa: F401
    _entrar,
    _porta,
    curto,
)
from tests.unit.apoio_a_janela_da_extensao import (  # noqa: F401
    _manifesto_e4 as _manifesto,
    _PonteE4 as _Ponte,
    _pecas as _pecas_geridas,
    _servico,
    janela,
)
from tests.unit.apoio_a_lista_da_janela_configurar_nao_pula_ao_clicar_um_efeito import (  # noqa: F401
    pagina_fresca,
)

ABA = "Luz"


def _pecas() -> dict[str, Any]:
    return {"aparelhos_controles": {"grupo": ABA}}


VISTAS = ((1918, 840), (1212, 809))

SONDA = r"""
import json, pathlib, sys
from hefesto_dualsense4unix.utils.tela_de_mentira import garantir_tela_de_mentira
garantir_tela_de_mentira(anunciar=False)
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk
from hefesto_dualsense4unix.interface.janela import PonteDaTela

PAGINA = pathlib.Path(sys.argv[1])
CASOS = json.loads(sys.stdin.read())

RESPOSTA_S = 60

PRONTA = ("location.protocol === 'file:' && document.readyState === 'complete'"
          " && document.fonts.status === 'loaded' ? 'ok' : ''")

def esperar(caixa, segundos):
    fim = GLib.get_monotonic_time() + int(segundos * 1_000_000)
    while "v" not in caixa and GLib.get_monotonic_time() < fim:
        Gtk.main_iteration_do(False)

def ate_pronta(ponte, prazo=30):
    fim = GLib.get_monotonic_time() + int(prazo * 1_000_000)
    while GLib.get_monotonic_time() < fim:
        caixa = {}
        ponte.perguntar(PRONTA, lambda v, e: caixa.update(v=v))
        esperar(caixa, RESPOSTA_S)
        if caixa.get("v") == "ok":
            return
        esperar({}, 0.02)

saida = {}
for chave, (largura, altura, passos) in CASOS.items():
    ponte = PonteDaTela(folha=None)
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(largura, altura)
    janela.add(ponte.view)
    janela.show_all()
    ponte.view.load_uri(PAGINA.as_uri())
    ate_pronta(ponte)
    lidos = []
    for tipo, corpo in passos:
        if tipo == "espera":
            esperar({}, corpo)
            continue
        if tipo == "ate":
            condicao, prazo = corpo
            fim = GLib.get_monotonic_time() + int(prazo * 1_000_000)
            while GLib.get_monotonic_time() < fim:
                caixa = {}
                ponte.perguntar(condicao, lambda v, e: caixa.update(v=v))
                esperar(caixa, RESPOSTA_S)
                if caixa.get("v") == "ok":
                    break
                esperar({}, 0.05)
            continue
        caixa = {}
        ponte.perguntar(corpo, lambda v, e: caixa.update(v=v, e=repr(e) if e else ""))
        esperar(caixa, RESPOSTA_S)
        if "v" not in caixa:
            caixa["e"] = f"sem resposta em {RESPOSTA_S} s"
        lidos.append(caixa.get("v") if not caixa.get("e") else {"erro": caixa["e"]})
    saida[chave] = lidos
    janela.destroy()
print(json.dumps(saida))
"""


_ABRIR = """(function(h){
  const cc = document.getElementById('mod-controles');
  location.hash = '#' + cc.closest('.tela-nova').id;
  cc.innerHTML = h;
  const tela = cc.closest('.mj-tela'), aba = tela.previousElementSibling.previousElementSibling;
  aba.checked = true;
  return 'ok';
})(%s)"""


