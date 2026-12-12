from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
from typing import Any

import pytest

from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    ctx,
    lar,
)
from tests.unit.test_a_janela_da_extensao_age_e_gere_os_aparelhos import (  # noqa: F401
    VIVO,
    _Ponte,
    janela,
)
from tests.unit.apoio_a_lista_da_janela_configurar_nao_pula_ao_clicar_um_efeito import (  # noqa: F401
    ENDERECO,
    MOD,
    VISTAS,
    pagina_fresca,
    pecas_do_pareado,
)

SEM_APARELHOS = {**VIVO, "aparelhos": []}
PRAZO_DA_JANELA_S = 30.0
A_JANELA_EXISTE = ("document.readyState === 'complete' && document.getElementById('mod-janela')"
                   " ? 'ok' : ''")


def no_webkit(pagina: pathlib.Path, casos: dict[str, tuple[int, int, list[list[Any]]]]
              ) -> dict[str, list[Any]]:
    from tests.unit.apoio_o_aparelho_da_extensao_diz_os_controles_dele import SONDA

    casos = {caso: (w, h, [["ate", [A_JANELA_EXISTE, PRAZO_DA_JANELA_S]], *passos])
             for caso, (w, h, passos) in casos.items()}
    filho = subprocess.run([sys.executable, "-c", SONDA, str(pagina)], input=json.dumps(casos),
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
                           capture_output=True, text=True, timeout=600)
    from tests.conftest import a_sonda_do_webkit_subiu

    a_sonda_do_webkit_subiu(filho)
    return dict(json.loads(filho.stdout.strip().splitlines()[-1]))


def montada(janela: Any, estado: dict[str, Any]) -> str:
    a07, instalar, abrir = janela
    instalar(mod_id=MOD, **pecas_do_pareado())
    a07._MEXIDA.limpar()
    return str(abrir(_Ponte(estado), mod_id=MOD)["blocos"]["#mod-janela"])


_ABRIR = """(function(endereco, h){
  if (!document.getElementById('mod-janela')) return 'a página não tem a janela #mod-janela';
  location.hash = endereco;
  window.__hef.pintar({blocos: {'#mod-janela': h}});
  const j = document.getElementById('mod-janela');
  const rot = [...j.querySelectorAll('.mj-abas > label')].find(l => l.textContent === 'Aparelhos');
  if (!rot) return 'sem a aba';
  rot.click();
  return 'ok';
})(%s, %s)"""
_LER = """(function(){
  const j = document.getElementById('mod-janela');
  const r = e => { if (!e) return null; const x = e.getBoundingClientRect();
    return {x: x.left, y: x.top, d: x.right, b: x.bottom}; };
  const fileira = j.querySelector('FILEIRA');
  return JSON.stringify({botao: r(fileira.querySelector('.mj-acao')), fileira: r(fileira),
    aviso: r(j.querySelector('.mj-ap-vazio')), lista: r(j.querySelector('#mod-aparelhos')),
    cartoes: j.querySelectorAll('#mod-aparelhos .mj-ap').length});
})()""".replace("FILEIRA", '[id^="mod-acoes-"]')


_MEDIDAS: dict[str, dict[str, Any]] = {}


@pytest.fixture
def medidas(janela: Any, pagina_fresca: pathlib.Path) -> dict[str, dict[str, Any]]:
    from hefesto_dualsense4unix.interface import hefesto_vivo

    if _MEDIDAS:
        return _MEDIDAS
    casos = {}
    for nome, estado in (("sem", SEM_APARELHOS), ("com", VIVO)):
        html = montada(janela, estado)
        for w, h in VISTAS:
            casos[f"{nome}@{w}x{h}"] = (w, h, [
                ["js", hefesto_vivo.BOOTSTRAP],
                ["js", _ABRIR % (json.dumps(ENDERECO), json.dumps(html))],
                ["espera", 0.3], ["js", _LER]])
    lidos = no_webkit(pagina_fresca, casos)
    saida = {}
    for caso, (_, abriu, lido) in lidos.items():
        assert abriu == "ok", (caso, abriu)
        saida[caso] = json.loads(lido)
    print(json.dumps(saida, ensure_ascii=False))
    _MEDIDAS.update(saida)
    return _MEDIDAS


