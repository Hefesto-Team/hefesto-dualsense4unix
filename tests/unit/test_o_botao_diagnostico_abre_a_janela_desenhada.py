"""O botão «Diagnóstico» no pé do cartão do controle abre a janela desenhada.

D-3011-O-TESTE-VIRA-DIAGNOSTICO e D-3011-A-JANELA-DO-DIAGNOSTICO-COMO-DESENHADA: a linha «Testar o
controle» saiu do cartão, e em cada cartão de controle ligado entra o botão largo «Diagnóstico»,
que abre a janela `#diagnostico` (a escolha do controle, o que pede atenção, o que está certo e os
três botões do pé). Esta etapa é só o desenho com o botão vivo: o gesto abre a janela e recusa o
clique solto; a procura é de outra etapa.

MORDIDA: tire o `@gesto("08-conexoes.html", "diagnostico")` da camada ou o `href` do botão e a prova
do gesto e a do clique reprovam.
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import sys
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import pacotes
from hefesto_dualsense4unix.interface.pacotes import camada

RAIZ = pathlib.Path(__file__).resolve().parents[2]
MOCKUP = RAIZ / "mockup" / "08-conexoes.html"
PAGINA = "08-conexoes.html"


def _doc() -> str:
    return MOCKUP.read_text(encoding="utf-8")


def test_cada_cartao_tem_o_botao_e_a_pagina_tem_uma_janela() -> None:
    doc = _doc()
    assert doc.count('data-gesto="diagnostico"') == 4
    assert len(re.findall(r'<a class="btn gc-diag" href="#diagnostico"', doc)) == 4
    assert doc.count('id="diagnostico"') == 1
    assert doc.count("<span>Diagnóstico</span></a>") == 4
    assert ">Testar o controle</a>" not in doc, "a linha «Teste» do cartão voltou"


def test_a_janela_tem_o_que_foi_desenhado() -> None:
    doc = _doc()
    janela = doc[doc.index('id="diagnostico"'):]
    janela = janela[:janela.index('<div class="ferramentas">')]
    assert 'data-gesto="diagnostico-quem"' in janela
    assert re.search(r"\d coisas? (?:pedem|pede) atenção", janela)
    assert "Tudo certo" in janela
    for botao in ("Corrigir", "Testar à mão", "Procurar de novo",
                  "Copiar o resultado"):
        assert f">{botao}<" in janela, botao
    assert 'href="#testar-controle"' in janela, "o «Testar à mão» abre o teste de hoje"


def test_o_gesto_existe_na_camada_das_janelas_e_recusa_o_clique_solto() -> None:
    assert camada.CAMADA[(PAGINA, "diagnostico")] == camada.JANELA
    gesto = pacotes.gesto_da_pagina(PAGINA, "diagnostico")
    assert gesto is not None
    with pytest.raises(ValueError, match="em qual controle"):
        gesto(None, {}, None)
    assert gesto(None, {"uniq": "aa:bb:cc:00:00:01"}, None) is None


@pytest.fixture(scope="module")
def tela() -> Any:
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        pytest.skip("sem servidor gráfico: rode sob `xvfb-run -a` (pulo não é verde)")
    sys.path.insert(0, str(RAIZ / "scripts"))
    import regua_de_tela

    t = regua_de_tela.Tela(MOCKUP, titulo_esperado="Hefesto", largura=1212, altura=809)
    t.avancar(1.0)
    yield t
    t.fechar()


_LER = r"""(function(){
  const j = document.getElementById('diagnostico'), c = j.querySelector('.tn-cx');
  const r = c.getBoundingClientRect(), e = getComputedStyle(c);
  return JSON.stringify({hash: location.hash, display: getComputedStyle(j).display,
    visivel: e.visibility, largura: Math.round(r.width), altura: Math.round(r.height)});
})()"""


@pytest.mark.parametrize("cartao", ["p1", "p2"])
def test_o_clique_no_botao_abre_a_janela(tela: Any, cartao: str) -> None:
    tela.executar("(function(){location.hash='';return 'ok';})()")
    antes = json.loads(tela.executar(_LER))
    assert antes["display"] == "none", antes
    tela.clicar(f".gc-{cartao} .gc-diag")
    tela.avancar(0.3)
    depois = json.loads(tela.executar(_LER))
    assert depois["hash"] == "#diagnostico", depois
    assert depois["display"] == "flex" and depois["visivel"] == "visible", depois
    assert depois["largura"] >= 500 and depois["altura"] >= 300, depois
