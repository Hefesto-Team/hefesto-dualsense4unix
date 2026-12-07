"""Os externos se pedem só no evento — OS-EXTERNOS-SO-NO-HOTPLUG-01.

Medido em 06/12/2026, antes da cura: a janela pedia `controller.list {external: true}` a cada 4 s
em toda aba (15 por minuto), e cada pedido varria `/dev/input` e o `/proc` da Steam no serviço
(mediana 229 ms, pior 1 723 ms). Agora o pedido sai só ao abrir a 01 ou a 08, quando um nó nasce
ou sai de `/dev/input` (inotify), quando a Steam muda no estado e no gesto da aba; com a janela
parada, ele se guarda para a volta.
"""
from __future__ import annotations

import pathlib
import re
import time
from types import SimpleNamespace
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")

from gi.repository import GLib

from hefesto_dualsense4unix.interface import hefesto_vivo as hv
from tests.unit.janela_aberta_comum import (
    _correr,
    _fase,
    _passos_de,
    _teto_da_fase_s,
    publicar_as_de_hoje,
)

RAIZ = pathlib.Path(__file__).resolve().parents[2]
PACOTES = RAIZ / "src/hefesto_dualsense4unix/interface/pacotes"

TIQUES_DE_UM_MINUTO = 600


def _piloto(pagina: str = "01-jogar.html") -> Any:
    piloto = object.__new__(hv.Piloto)
    piloto.pagina = pagina
    piloto._escondida = False
    piloto._escondida_desde = 0.0
    piloto._pintada = None
    piloto._mesa_de_agora = []
    piloto._externos = []
    piloto._externos_no_ar = False
    piloto._externos_sujos = False
    piloto._externos_no_diario = hv.UmaLinhaPorMudanca("[externos]")
    piloto._vigia_das_entradas = None
    piloto._hotplug_agendado = False
    piloto._estado_vivo = SimpleNamespace(pausar=lambda: None, retomar=lambda: None,
                                          ultimo=lambda: (None, None, 0))
    return piloto


@pytest.fixture()
def pedidos(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    feitos: list[str] = []

    def resultado(metodo: str, timeout: float | None = None, **params: Any) -> Any:
        feitos.append(metodo)
        return {"external": []}

    monkeypatch.setattr(hv.ponte, "resultado", resultado)
    monkeypatch.setattr(hv.pacotes.fios, "soltar", lambda _nome, fn: fn())
    monkeypatch.setattr(hv, "_soltar_as_ondas", lambda: None)
    monkeypatch.setattr(hv.pacotes, "largar_o_que_as_abas_seguram", lambda *_a, **_k: None)
    return feitos


def _rodar_o_laco(segundos: float) -> None:
    fim = time.monotonic() + segundos
    contexto = GLib.MainContext.default()
    while time.monotonic() < fim:
        contexto.iteration(False)
        time.sleep(0.005)


def test_fora_das_abas_dos_externos_nenhum_pedido(pedidos: list[str]) -> None:
    """Na 04 nenhum evento pede; na 01 cada evento pede uma vez."""
    piloto = _piloto("04-iluminacao.html")
    for motivo in ("aba", "hotplug", "steam", "gesto", "volta"):
        piloto._pedir_os_externos(motivo)
    assert pedidos == []
    piloto.pagina = "01-jogar.html"
    piloto._pedir_os_externos("aba")
    assert pedidos == ["controller.list"]


def test_o_no_novo_em_dev_input_pede_uma_vez(
        pedidos: list[str], tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Três nós em 100 ms são uma rajada: um pedido, depois da espera; o que não é entrada, nada."""
    monkeypatch.setattr(hv, "RAIZ_DAS_ENTRADAS", str(tmp_path))
    piloto = _piloto()
    piloto._vigiar_as_entradas()
    piloto._vigiar_as_entradas()
    _rodar_o_laco(0.2)
    (tmp_path / "mouse0").write_text("")
    _rodar_o_laco(0.6)
    assert pedidos == [], "um nó que não é event/js pediu os externos"
    for nome in ("event7", "event8", "js2"):
        (tmp_path / nome).write_text("")
        time.sleep(0.03)
    _rodar_o_laco(hv.ESPERA_DO_HOTPLUG_MS / 1000 + 0.5)
    assert pedidos == ["controller.list"], f"a rajada de três nós pediu {len(pedidos)} vezes"
    (tmp_path / "event7").unlink()
    _rodar_o_laco(hv.ESPERA_DO_HOTPLUG_MS / 1000 + 0.5)
    assert len(pedidos) == 2, "o nó que saiu não pediu de novo"


def test_a_steam_que_abre_pede_os_externos() -> None:
    chamados: list[str] = []
    piloto = SimpleNamespace(_pedir_os_externos=chamados.append)
    st = {"jogo_steam": None, "steam_input": {"ligado": False}}
    hv._a_steam_mudou(piloto, st)
    hv._a_steam_mudou(piloto, dict(st))
    assert chamados == [], "a primeira leitura e a igual pediram"
    hv._a_steam_mudou(piloto, {**st, "jogo_steam": {"appid": 1}})
    hv._a_steam_mudou(piloto, {**st, "jogo_steam": {"appid": 1}})
    hv._a_steam_mudou(piloto, {**st, "jogo_steam": {"appid": 1},
                               "steam_input": {"ligado": True}})
    assert chamados == ["steam", "steam"]


def test_a_janela_parada_guarda_o_pedido_para_a_volta(pedidos: list[str]) -> None:
    piloto = _piloto()
    piloto._a_janela_mudou(True)
    piloto._pedir_os_externos("hotplug")
    piloto._pedir_os_externos("steam")
    assert pedidos == [], "a janela parada pediu os externos"
    piloto._a_janela_mudou(False)
    assert pedidos == ["controller.list"], "a volta não fez o pedido guardado (ou fez dois)"
    piloto._a_janela_mudou(True)
    piloto._a_janela_mudou(False)
    assert len(pedidos) == 1, "a volta sem evento guardado pediu"


def test_o_evento_com_um_pedido_no_ar_pede_de_novo_quando_ele_volta(
        pedidos: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """O evento que chega com um pedido no ar se guarda, e o pedido que volta pede de novo uma vez
    (o «no ar» e o «sujo» andam sob uma trava só). A mordida: sem o «de novo», o nó se perde."""
    piloto = _piloto()
    piloto._externos_no_ar = True
    piloto._pedir_os_externos("hotplug")
    assert pedidos == [] and piloto._externos_sujos
    piloto._externos_no_ar = False

    def no_meio(metodo: str, timeout: float | None = None, **_params: Any) -> Any:
        pedidos.append(metodo)
        if len(pedidos) == 1:
            piloto._pedir_os_externos("hotplug")
        return {"external": []}

    monkeypatch.setattr(hv.ponte, "resultado", no_meio)
    piloto._pedir_os_externos("aba")
    assert pedidos == ["controller.list"] and not piloto._externos_no_ar
    _rodar_o_laco(0.1)
    assert pedidos == ["controller.list"] * 2, "o evento guardado não pediu quando o outro voltou"
    _rodar_o_laco(0.1)
    assert len(pedidos) == 2, "o pedido que voltou sem evento guardado pediu de novo"


def _paginas_que_leem_os_externos() -> set[str]:
    paginas = set()
    for arquivo in PACOTES.glob("*.py"):
        texto = arquivo.read_text(encoding="utf-8")
        if "ctx.externos" not in texto:
            continue
        achada = re.search(r'@registrar\("([^"]+)"\)', texto) or re.search(
            r'^PAGINA\s*=\s*"([^"]+)"', texto, re.M)
        assert achada, f"{arquivo.name} lê os externos e não diz a página"
        paginas.add(achada.group(1))
    return paginas


def test_toda_aba_que_le_os_externos_os_pede() -> None:
    """Uma fonte só: toda aba que lê `ctx.externos` está em `ABAS_COM_OS_EXTERNOS`, e nada mais."""
    assert _paginas_que_leem_os_externos() == set(hv.ABAS_COM_OS_EXTERNOS)


@pytest.fixture(scope="module")
def publicado_de_hoje(tmp_path_factory: pytest.TempPathFactory) -> pathlib.Path:
    return publicar_as_de_hoje(tmp_path_factory)


def _um_minuto(fora: Any, _piloto: Any, _t: float) -> bool:
    return not _fase(fora, "um minuto", fora.comeco, _passos_de(fora, TIQUES_DE_UM_MINUTO),
                     _teto_da_fase_s(fora, TIQUES_DE_UM_MINUTO), pelo_passo=True)


@pytest.mark.parametrize(("aba", "esperados"), [("01-jogar.html", 1),
                                                ("04-iluminacao.html", 0)])
def test_um_minuto_de_aba_parada_pede_so_ao_abrir(
        publicado_de_hoje: pathlib.Path, aba: str, esperados: int,
        tmp_path: pathlib.Path) -> None:
    """A medida: um minuto do produto numa aba sem evento (antes, 15 pedidos em qualquer aba)."""
    fora = _correr(publicado_de_hoje, aba, 2, _um_minuto,
                   ajuste=lambda mp, h: mp.setattr(h, "RAIZ_DAS_ENTRADAS", str(tmp_path)))
    assert "um minuto" not in fora.famintas, fora.famintas
    dentro = [x for x in fora.no_passo if x.t >= fora.comeco]
    medidos = dentro[-1].externos - (0 if aba == "01-jogar.html" else dentro[0].externos)
    assert medidos == esperados, (
        f"{medidos} pedido(s) do inventário em {len(dentro)} passos na {aba}")
