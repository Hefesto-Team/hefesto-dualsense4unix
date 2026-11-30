"""O mapa das entradas nunca mostra o exemplo no lugar da leitura.

Três frentes, uma por causa: o carimbo torto do diário não derruba a leitura; a leitura que levanta
vira ``sem-leitura`` na página (a abertura, o Examinar e a gravação); e, dentro do produto, a
primeira pintura espera a entrega em vez de desenhar os aparelhos de 24/08.
"""

from __future__ import annotations

import json
import math
import os
import pathlib
import threading
from typing import Any, cast

import pytest

from hefesto_dualsense4unix.integrations import diario_do_usb
from hefesto_dualsense4unix.integrations.censo_do_barramento import Barramento, Censo
from hefesto_dualsense4unix.interface import arranjo_desta_maquina, onde, pagina_do_mapa
from hefesto_dualsense4unix.interface.pacotes import a12_mapa_das_portas
from hefesto_dualsense4unix.utils.maquina import (
    FaceDeclarada,
    MaquinaConfig,
    MapaDaMesa,
    PortaDeclarada,
)
from tests.conftest import skip_sem_gi_real

RAIZ = pathlib.Path(__file__).resolve().parents[2]

_AGORA = 1_700_000_000.0


def _o_mapa() -> MapaDaMesa:
    return MapaDaMesa(
        faces=[FaceDeclarada(nome="Frente", portas=["1", "2"], perto=True)],
        portas={"1": PortaDeclarada(caminho="9-1"), "2": PortaDeclarada(caminho=None)})


def _o_censo() -> Censo:
    return Censo(aparelhos=(), barramentos=(
        Barramento(no="/sys/usb9", nome_do_kernel="usb9", velocidade_mbps=480.0),))


def _o_arranjo_com_o_diario(linhas: list[dict[str, Any]]) -> dict[str, Any]:
    dado = arranjo_desta_maquina.para_a_pagina(
        carregar=lambda: MaquinaConfig(mapa=_o_mapa()),
        ler_o_barramento=_o_censo,
        ler_o_serial=lambda _no: "",
        ler_o_diario=lambda: linhas,
        boot_id=lambda: "boot-a")
    assert dado is not None
    return dado


def _linha(o_que: str, carimbo: Any) -> dict[str, Any]:
    return {"o_que": o_que, "carimbo": carimbo, "tipo": "Bluetooth", "vid": "aa", "pid": "bb",
            "no": "/sys/usb9/9-1", "boot_id": "boot-a", "produto": "Adaptador"}


TORTOS = [1e30, -1e30, math.nan, math.inf, "ontem", None, True]


@pytest.mark.parametrize("torto", TORTOS, ids=repr)
def test_o_carimbo_torto_do_diario_nao_derruba_a_leitura(torto: Any) -> None:
    bom = _linha("entrou", _AGORA - 60)
    dado = _o_arranjo_com_o_diario([
        _linha(diario_do_usb.COMECOU_A_OUVIR, torto), bom, _linha("saiu", torto),
        _linha("entrou", torto)])
    linhas = dado["registro"]["linhas"]
    assert [x["evento"] for x in linhas] == ["Entrou"], linhas
    assert "Ouvindo desde" not in dado["registro"]["ouvindo"]


@pytest.mark.parametrize("torto", TORTOS, ids=repr)
def test_o_diario_so_de_carimbos_tortos_diz_que_ainda_nao_ha_registro(torto: Any) -> None:
    dado = _o_arranjo_com_o_diario([_linha(diario_do_usb.COMECOU_A_OUVIR, torto),
                                    _linha("entrou", torto)])
    assert dado["registro"]["linhas"] == []
    assert dado["registro"]["ouvindo"] == arranjo_desta_maquina._SEM_REGISTRO


def test_o_carimbo_bom_continua_no_registro() -> None:
    dado = _o_arranjo_com_o_diario([
        _linha(diario_do_usb.COMECOU_A_OUVIR, _AGORA - 90), _linha("entrou", _AGORA - 60),
        _linha("saiu", _AGORA - 30)])
    assert [x["evento"] for x in dado["registro"]["linhas"]] == ["Saiu", "Entrou"]
    assert dado["registro"]["ouvindo"].startswith("Ouvindo desde")


def test_a_leitura_que_levanta_vira_sem_leitura_com_a_causa_no_stderr(
        capsys: pytest.CaptureFixture[str]) -> None:
    def levanta() -> dict[str, Any] | None:
        raise OverflowError("carimbo")

    dado, porque = arranjo_desta_maquina.lido_ou_porque(levanta)
    assert dado is None and porque == pagina_do_mapa.SEM_LEITURA
    assert "OverflowError" in capsys.readouterr().err
    assert arranjo_desta_maquina.js_sem_leitura(porque) == (
        'window.hefestoSemLeitura("sem-leitura")')


def test_a_leitura_que_devolve_none_diz_o_porque_de_sempre() -> None:
    dado, porque = arranjo_desta_maquina.lido_ou_porque(lambda: None)
    assert dado is None and porque in pagina_do_mapa.FRASES_SEM_LEITURA


def test_o_arranjo_lido_passa_inteiro() -> None:
    corpo = {"quando": "agora"}
    assert arranjo_desta_maquina.lido_ou_porque(lambda: corpo) == (corpo, "")


def test_o_porque_sem_leitura_nao_levanta_com_o_mapa_torto() -> None:
    class Torto:
        @property
        def faces(self) -> list[Any]:
            raise RuntimeError("torto")

    class Documento:
        mapa = Torto()

    assert arranjo_desta_maquina.porque_sem_leitura(lambda: Documento()) == (
        pagina_do_mapa.SEM_LEITURA)


def test_o_examinar_que_levanta_diz_sem_leitura(monkeypatch: pytest.MonkeyPatch) -> None:
    def levanta(**_fontes: Any) -> None:
        raise OverflowError("carimbo")

    monkeypatch.setattr(arranjo_desta_maquina, "reexaminar", levanta)
    resposta = a12_mapa_das_portas.reexaminar(cast(Any, None), {}, None)
    assert resposta == {arranjo_desta_maquina.CHAVE_SEM_LEITURA: pagina_do_mapa.SEM_LEITURA}


def test_a_gravacao_cuja_releitura_levanta_diz_sem_leitura(
        monkeypatch: pytest.MonkeyPatch) -> None:
    def levanta(**_fontes: Any) -> None:
        raise OverflowError("carimbo")

    class Recibo:
        gravou = True
        motivo = ""

    monkeypatch.setattr(arranjo_desta_maquina, "depois_de_gravar", levanta)
    monkeypatch.setattr(a12_mapa_das_portas, "_o_rascunho_da_08_caducou", lambda: None)
    resposta = a12_mapa_das_portas._gravou(Recibo())
    assert resposta == {arranjo_desta_maquina.CHAVE_SEM_LEITURA: pagina_do_mapa.SEM_LEITURA}


def _o_piloto_de_mentira(perguntas: list[str]) -> Any:
    from hefesto_dualsense4unix.interface import hefesto_vivo

    class _Ponte:
        def perguntar(self, js: str, volta: Any) -> None:
            perguntas.append(js)

    class _Piloto:
        _arranjo_entregue = hefesto_vivo.Piloto._arranjo_entregue
        _entregar = hefesto_vivo.Piloto._entregar
        _o_arranjo_relido = hefesto_vivo.Piloto._o_arranjo_relido
        _entregar_o_arranjo = hefesto_vivo.Piloto._entregar_o_arranjo
        _leva_do_arranjo = hefesto_vivo.Piloto._leva_do_arranjo

        def __init__(self) -> None:
            self.pagina = arranjo_desta_maquina.PAGINA
            self.ponte = _Ponte()
            self.cegueiras: list[str] = []

    return _Piloto()


def test_a_resposta_sem_leitura_do_gesto_chega_a_pagina_como_sem_leitura() -> None:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa o piloto, que carrega o GTK")
    perguntas: list[str] = []
    piloto = _o_piloto_de_mentira(perguntas)
    resposta = {arranjo_desta_maquina.CHAVE_SEM_LEITURA: pagina_do_mapa.SEM_LEITURA, "x": 1}
    restou = piloto._o_arranjo_relido(arranjo_desta_maquina.PAGINA, resposta)
    assert restou == {"x": 1}
    assert perguntas == [arranjo_desta_maquina.js_sem_leitura(pagina_do_mapa.SEM_LEITURA)]


def test_o_fio_da_abertura_que_levanta_manda_sem_leitura(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa o piloto, que carrega o GTK")
    from gi.repository import GLib

    leu = threading.Event()

    def para_a_pagina(**_fontes: Any) -> None:
        leu.set()
        raise OverflowError("carimbo")

    monkeypatch.setattr(arranjo_desta_maquina, "para_a_pagina", para_a_pagina)
    perguntas: list[str] = []
    from hefesto_dualsense4unix.interface import hefesto_vivo

    hefesto_vivo.Piloto._entregar_o_arranjo(_o_piloto_de_mentira(perguntas))
    assert leu.wait(5), "a leitura não aconteceu"
    contexto = GLib.MainContext.default()
    for _ in range(300):
        if perguntas:
            break
        contexto.iteration(False)
        leu.wait(0.01)
    assert perguntas == [arranjo_desta_maquina.js_sem_leitura(pagina_do_mapa.SEM_LEITURA)], (
        "a leitura levantou e a página ficou sem resposta, no desenho de exemplo")


_LER_A_ABERTURA = r"""
(function(){
  var q = function(s){ return document.querySelector(s); };
  var vis = function(el){ return !!el && !el.hidden && el.getBoundingClientRect().height > 0; };
  return JSON.stringify({
    faces: document.querySelectorAll('#faces .face-cab').length,
    palco: vis(q('.palco')),
    quando: (q('#de-quando') || {}).textContent || '',
    corpo: document.body.innerText
  });
})()
"""


def _a_pagina_no_produto(destino: pathlib.Path) -> pathlib.Path:
    texto = (onde.ENSAIO / arranjo_desta_maquina.PAGINA).read_text(encoding="utf-8")
    marca = '<html lang="pt-BR">'
    assert texto.count(marca) == 1
    alvo = destino / arranjo_desta_maquina.PAGINA
    alvo.write_text(texto.replace(marca, '<html lang="pt-BR" class="hef-esperando">'),
                    encoding="utf-8")
    return alvo


def _tela(pagina: pathlib.Path) -> Any:
    import sys

    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        pytest.skip("sem servidor gráfico: rode sob `xvfb-run -a` (pulo não é verde)")
    sys.path.insert(0, str(RAIZ / "scripts"))
    import regua_de_tela

    return regua_de_tela.Tela(pagina, titulo_esperado="o mapa das entradas",
                              largura=1280, altura=900)


def _ler(tela: Any) -> dict[str, Any]:
    lido: dict[str, Any] = json.loads(tela.executar(_LER_A_ABERTURA))
    return lido


@skip_sem_gi_real
def test_no_produto_a_primeira_pintura_espera_a_entrega(tmp_path: pathlib.Path) -> None:
    tela = _tela(_a_pagina_no_produto(tmp_path))
    try:
        tela.avancar(0.3)
        lido = _ler(tela)
        assert lido["faces"] == 0 and not lido["palco"], lido
        for exemplo in ("Leitura de exemplo", "8 de 16 entradas", "Hub na Entrada 4"):
            assert exemplo.lower() not in lido["corpo"].lower(), exemplo
        assert "24/08" not in lido["quando"], lido["quando"]
        sem_leitura = arranjo_desta_maquina.js_sem_leitura(pagina_do_mapa.SEM_LEITURA)
        assert tela.executar(sem_leitura) == "ok"
        depois = _ler(tela)
        assert depois["quando"] == pagina_do_mapa.FRASES_SEM_LEITURA[pagina_do_mapa.SEM_LEITURA]
        assert depois["faces"] == 0
    finally:
        tela.fechar()


@skip_sem_gi_real
def test_no_produto_a_leitura_que_chega_desenha_o_gabinete(tmp_path: pathlib.Path) -> None:
    tela = _tela(_a_pagina_no_produto(tmp_path))
    try:
        dado = arranjo_desta_maquina.para_a_pagina(
            carregar=lambda: MaquinaConfig(mapa=_o_mapa()), ler_o_barramento=_o_censo,
            ler_o_serial=lambda _no: "")
        assert dado is not None
        assert tela.executar(arranjo_desta_maquina.js_da_entrega(dado)) == "ok"
        lido = _ler(tela)
        assert lido["faces"] == 1 and lido["palco"], lido
        assert "Leitura de exemplo" not in lido["corpo"]
    finally:
        tela.fechar()


def test_a_pagina_so_espera_com_o_canal_e_a_espera_do_produto() -> None:
    texto = (onde.ENSAIO / arranjo_desta_maquina.PAGINA).read_text(encoding="utf-8")
    assert "function esperaAEntrega()" in texto
    assert "window.webkit.messageHandlers" in texto and '"hef-esperando"' in texto
    assert texto.rstrip().endswith("</html>")
