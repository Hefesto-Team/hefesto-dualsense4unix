"""«A FAIXA DELE» no painel do aparelho (desenho 2 aprovado em 04/10/2026; desde 05/10/2026 o
painel único não a repete, e a faixa mora só na aba Conexões).

O-APARELHO-SE-CORRIGE-ONDE-SE-CLICA-01, o defeito que o conferente achou: a mini-faixa do painel
(os 79 canais, pintado é o bom, vazio com a marca de quem o tomou, e a frase «perde para…» ou
«briga com…») não tinha sido feita. É a MESMA conta da aba 08 (`faixas_do_ar`), dita no painel.

Tudo de mentira: barramento ``usb9``, ``maquina.json`` no ``tmp_path``, cena fabricada à mão.

MORDIDAS: o JS que desenha a faixa; o ``faixa`` ou as ``etiquetas`` que o ``_aparelho`` volta a pôr
no dado; o ``modelo`` do lugar na cena; a marca de quem perde na célula ocupada.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.unit import test_o_aparelho_se_corrige_onde_se_clica as base
from tests.unit.test_o_aparelho_se_corrige_onde_se_clica import (  # noqa: F401
    _clicar,
    _js,
    _ler,
    _na_pagina,
    _teclado,
    disco,
)


from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from hefesto_dualsense4unix.interface.pacotes import em_fundo

from tests.conftest import skip_sem_gi_real

LER_A_FAIXA = r"""
(function(){
  const ed = document.getElementById('edita');
  const f = ed && !ed.hidden ? ed.querySelector('.faixa-dele') : null;
  const cont = k => f ? f.querySelectorAll('i.' + k).length : -1;
  return JSON.stringify({
    aberto: !!(ed && !ed.hidden),
    celulas: f ? f.querySelectorAll('i').length : -1,
    bons: cont('b'), perdidos: cont('p'), ocupados: cont('o'),
    marca: f && f.querySelector('i.p')
      ? f.querySelector('i.p').style.getPropertyValue('--marca') : '',
    titulo: f && f.querySelector('i.p') ? f.querySelector('i.p').title : '',
    texto: (ed && ed.querySelector('.faixa-dele-txt') || {innerText: ''}).innerText,
    marcas_txt: ed ? [...ed.querySelectorAll('.faixa-dele-txt i.marca-txt')].map(
      i => i.style.getPropertyValue('--marca') + '|' + (i.nextSibling || {}).textContent) : [],
    marca_visivel: ed && ed.querySelector('.faixa-dele-txt i.marca-txt')
      ? ed.querySelector('.faixa-dele-txt i.marca-txt').offsetWidth > 0 : false,
    rotulo: ed ? ed.innerText.toLowerCase().includes('a faixa dele') : false,
    aria: f ? f.getAttribute('aria-label') : '',
  });
})()
"""


def _faixa_de_mentira() -> dict[str, Any]:
    celulas = [["b", "", ""]] * 40 + [["p", "#c3e88d", "Wi-Fi"]] * 20 + [["b", "", ""]] * 19
    return {"celulas": celulas, "cor": "#f8f8f2", "texto": "perde para Wi-Fi",
            "partes": [["perde para ", ""], ["Wi-Fi", "#c3e88d"]]}


def test_o_dado_do_aparelho_nao_leva_a_faixa_nem_as_etiquetas(disco: Any) -> None:  # noqa: F811
    """A página não lê `faixa` nem `etiquetas` (a faixa mora na aba Conexões): o produtor não as
    monta, e `para_a_pagina` não pede mais a fonte das faixas."""
    from hefesto_dualsense4unix.interface import arranjo_desta_maquina
    from hefesto_dualsense4unix.utils.maquina import carregar_maquina

    fontes = {"carregar": carregar_maquina, "ler_o_barramento": lambda: base._censo(_teclado()),
              "ler_o_serial": lambda _no: ""}
    dado = arranjo_desta_maquina.para_a_pagina(**fontes)
    assert dado is not None
    (teclado,) = [a for a in dado["aparelhos"] if a.get("modelo") == "1111:0001"]
    assert "faixa" not in teclado and "etiquetas" not in teclado, sorted(teclado)
    with pytest.raises(TypeError):
        arranjo_desta_maquina.para_a_pagina(**fontes, faixas=lambda: {})


@skip_sem_gi_real
def test_o_painel_unico_nao_repete_a_faixa_que_a_aba_08_desenha(disco: Any) -> None:  # noqa: F811
    """Desenho aprovado de 05/10/2026 (conjunto «Conexões 3»): o painel único do Mapa traz Nome,
    Tipo e uma linha de estado do aparelho; a faixa dele mora na aba Conexões, que a desenha com
    a mesma conta. O dado não chega mais à página (o teste acima).

    MORDIDA: devolva o bloco ``faixa-dele`` ao ``htmlDoPainelDoAparelho`` e a régua reprova."""
    dado = _ler(_teclado())
    for a in dado["aparelhos"]:
        if a.get("modelo") == "1111:0001":
            a["faixa"] = _faixa_de_mentira()
    lidas, _m = _na_pagina([_js(dado), _clicar(".ap-btn[data-ap-abre]"), LER_A_FAIXA])
    f = lidas[2]
    assert f["aberto"], f
    assert f["celulas"] == -1 and not f["rotulo"] and f["texto"] == "", f


ADAPTADOR = "AA:BB:CC:00:00:0A"


def test_a_cena_inteira_diz_de_que_dongle_e_cada_adaptador(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Do BlueZ de mentira à cena: o lugar leva o `vid:pid` do rádio USB (a chave do painel)."""
    from hefesto_dualsense4unix.integrations.bluez_dbus import AdaptadorDoBluez
    from hefesto_dualsense4unix.integrations.mesa_de_radio import Adaptador, Mesa
    from hefesto_dualsense4unix.interface import pacotes
    from hefesto_dualsense4unix.utils.maquina import MaquinaConfig

    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    for nome in ("_ABERTO", "_CENA_NA_TELA", "_NIVEL_NA_TELA"):
        monkeypatch.setattr(a08, nome, {})
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", True)
    mesa = Mesa(adaptadores=(Adaptador(interface="hci0", no="9-2", vid="8888", pid="0008",
                                       busnum=9, devpath="2"),))
    monkeypatch.setattr(a08, "_mesa_do_radio", lambda recarregar=False: mesa)
    adaptador = AdaptadorDoBluez("/org/bluez/hci0", "hci0", ADAPTADOR, varrendo=False)
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: ((adaptador,), ()))
    monkeypatch.setattr(a08, "_ler_a_maquina", lambda: (MaquinaConfig(), {}))
    monkeypatch.setattr(a08, "_ler_o_wifi", lambda: None)
    monkeypatch.setattr(a08, "_ler_os_zumbis", lambda: {})
    cena = a08.cena_do_radio(pacotes.Contexto(state={"controllers": []}, mesa=[], conectados=[]))
    assert [lug["modelo"] for lug in cena["lugares"]] == ["8888:0008"]
