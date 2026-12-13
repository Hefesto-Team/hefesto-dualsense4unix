from __future__ import annotations

import asyncio
import inspect
import time
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from hefesto_dualsense4unix.app import ipc_bridge
from hefesto_dualsense4unix.daemon import protocolo_do_ipc
from hefesto_dualsense4unix.daemon.subsystems import external_mask as em
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems import hotkey
from hefesto_dualsense4unix.integrations import virtual_pad as vp
from hefesto_dualsense4unix.utils import xdg_paths
from tests.unit.apoio_o_p1_que_nasce_fora_do_tique_nasce_no_fio_de_nascimento import (  # noqa: F401
    _GUARDA_S,
    _PEDIDO,
    _TIQUE_S,
    _ate,
    _Ipc,
    _ninguem_esperou_o_p1,
    _no_laco,
    _Pad,
    _respondeu_depois_do_pad,
    _tique,
    mesa,
)


_P1 = "aabbcc000001"
_PEDIDAS = ("xbox", "nintendo")


@pytest.fixture(autouse=True)
def _lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(xdg_paths, "config_dir", lambda ensure=False: tmp_path)
    yield


@pytest.fixture
def ensaio(mesa: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    monkeypatch.setattr(mesa.daemon.controller, "primary_uniq", _P1, raising=False)
    original = vp.make_virtual_pad

    def _fabrica(flavor: Any, **kwargs: Any) -> Any:
        if kwargs.get("identity") == _P1:
            flavor = em.mascara_efetiva(_P1, flavor)
            kwargs = {**kwargs, "identity": None}
        return original(flavor, **kwargs)

    monkeypatch.setattr(vp, "make_virtual_pad", _fabrica)
    gravadas: list[tuple[str | None, Any]] = []

    def _gravar(modo: str, **kw: Any) -> str:
        pad = mesa.daemon._gamepad_device
        mesa.gravados.append((modo, pad))
        gravadas.append((kw.get("mascara"), pad))
        return "Ensaio"

    monkeypatch.setattr(mesa.daemon, "gravar_o_modo_escolhido", _gravar)
    tabelas: list[Any] = []
    monkeypatch.setattr(mesa.daemon, "_devolver_as_tabelas_do_perfil",
                        lambda: tabelas.append(mesa.daemon._gamepad_device))
    velho = _Pad(None, "dualsense", vp.CAMINHO_DUALSENSE, None)
    mesa.daemon._gamepad_device = velho
    mesa.daemon.config.gamepad_emulation_enabled = True
    return SimpleNamespace(m=mesa, velho=velho, gravadas=gravadas, tabelas=tabelas)


def _o_p1_novo(b: SimpleNamespace) -> Any:
    novo = b.m.estado.pads.get("None")
    atual = b.m.daemon._gamepad_device
    return atual if atual is not None and atual is novo else None


def _mascara_pela_ipc(b: SimpleNamespace, flavor: str) -> Any:
    ipc = _Ipc(b.m.daemon)
    cast(Any, ipc).store = None
    return _no_laco(b.m, lambda: ipc._handle_gamepad_mask_set({"flavor": flavor}))


@pytest.mark.parametrize("pedida", _PEDIDAS)
def test_o_modo_pela_ipc_diz_falhou_e_nao_grava(
    ensaio: SimpleNamespace, pedida: str,
) -> None:
    ensaio.m.estado.falhar = True
    resposta = _mascara_pela_ipc(ensaio, pedida)
    _respondeu_depois_do_pad(ensaio.m)
    assert resposta["status"] == "failed" and resposta["enabled"] is False, resposta
    assert resposta["motivo"] == "aparelho_nao_vestiu", resposta
    assert ensaio.gravadas == [], "o perfil guardou o modo que não vestiu"


@pytest.mark.parametrize("pedida", _PEDIDAS)
def test_o_modo_pela_ipc_responde_depois_do_pad_vestido(
    ensaio: SimpleNamespace, pedida: str,
) -> None:
    resposta = _mascara_pela_ipc(ensaio, pedida)
    novo = _o_p1_novo(ensaio)
    assert novo is not None and novo.flavor == pedida, "o P1 não nasceu no modo pedido"
    _respondeu_depois_do_pad(ensaio.m)
    assert resposta["status"] == "ok" and resposta["flavor"] == pedida, resposta
    assert ensaio.gravadas == [(pedida, novo)], (
        "o perfil guarda o modo uma vez, depois de o pad existir", ensaio.gravadas)


@pytest.mark.parametrize("ponte", [hotkey.PONTE_XBOX, hotkey.PONTE_DUALSENSE])
def test_o_ps_r3_repetido_em_voo_grava_o_modo_uma_vez_depois_do_pad(
    ensaio: SimpleNamespace, ponte: str,
) -> None:
    if ponte == hotkey.PONTE_DUALSENSE:
        ensaio.velho.caminho = vp.CAMINHO_XBOX
        ensaio.velho.flavor = "xbox"
    hotkey._aplicar_ponte(ensaio.m.daemon, ponte)
    _tique(ensaio.m)
    assert gp.o_p1_que_nasce(ensaio.m.daemon) is not None, "o primeiro pedido não está em voo"
    hotkey._aplicar_ponte(ensaio.m.daemon, ponte)
    assert ensaio.m.gravados == [], (
        "o pedido repetido gravou o modo antes de o pad existir", ensaio.m.gravados)
    assert ensaio.tabelas == [], "as tabelas do perfil voltaram antes de o pad existir"
    _ate(ensaio.m, lambda: _o_p1_novo(ensaio) is not None)
    _tique(ensaio.m)
    novo = _o_p1_novo(ensaio)
    assert len(ensaio.m.estado.pedidos) == 1, "o pedido igual pediu outro pad"
    _ninguem_esperou_o_p1(ensaio.m, "", "o PS + R3 ou o tique")
    assert ensaio.m.gravados == [("gamepad", novo)], ensaio.m.gravados
    assert ensaio.tabelas == [novo], ensaio.tabelas


def test_dois_pedidos_iguais_pela_ipc_esperam_o_mesmo_pad(ensaio: SimpleNamespace) -> None:
    ensaio.m.daemon._gamepad_device = None
    ensaio.m.daemon.config.gamepad_emulation_enabled = False
    ipc = _Ipc(ensaio.m.daemon)
    params = {"enabled": True, "caminho": "xbox", "origin": "manual"}

    async def _dois() -> list[Any]:
        primeiro = asyncio.ensure_future(ipc._handle_gamepad_emulation_set(dict(params)))
        limite = time.monotonic() + _GUARDA_S
        while _PEDIDO not in ensaio.m.estado.ordem:
            assert time.monotonic() < limite, "o primeiro pedido não chegou ao broker"
            await asyncio.sleep(_TIQUE_S)
        assert not ensaio.m.estado.soltar.is_set(), "o segundo pedido chegou fora do voo"
        segundo = asyncio.ensure_future(ipc._handle_gamepad_emulation_set(dict(params)))
        return list(await asyncio.gather(primeiro, segundo))

    respostas = _no_laco(ensaio.m, _dois)
    novo = _o_p1_novo(ensaio)
    assert novo is not None and len(ensaio.m.estado.pedidos) == 1
    _respondeu_depois_do_pad(ensaio.m)
    assert all(r["status"] == "ok" and r["enabled"] is True for r in respostas), respostas
    assert ensaio.m.gravados == [("gamepad", novo)], ensaio.m.gravados
    assert ensaio.tabelas == [novo], ensaio.tabelas


@pytest.mark.parametrize("rota", ["gamepad.emulation.set", "gamepad.mask.set"])
def test_o_teto_da_interface_e_o_prazo_do_daemon_com_folga(rota: str) -> None:
    teto = getattr(protocolo_do_ipc, "TETO_DO_GESTO_QUE_PEDE_O_P1_S", None)
    prazo = getattr(protocolo_do_ipc, "PRAZO_DO_P1_QUE_NASCE_S", None)
    assert teto is not None and prazo is not None, "o prazo e o teto não moram juntos"
    assert getattr(gp, "PRAZO_DO_P1_QUE_NASCE_S", None) is prazo, "o daemon espera por outro número"
    espera = inspect.signature(gp.esperar_o_p1_que_nasce).parameters["prazo_s"].default
    assert espera == prazo
    assert ipc_bridge.TETOS[rota] == teto > prazo, (
        f"{rota}: a interface desiste aos {ipc_bridge.TETOS[rota]} s, e o daemon "
        f"espera o P1 por {prazo} s")


@pytest.mark.parametrize("modo", ["gamepad", "desktop", "native"])
def test_a_transicao_de_modo_espera_cada_passo_pelo_teto_dele(
    monkeypatch: pytest.MonkeyPatch, modo: str,
) -> None:
    from hefesto_dualsense4unix.app.actions.jogar import painel
    from hefesto_dualsense4unix.interface.pacotes import a01_jogar, ponte

    chamadas: list[tuple[str, Any]] = []

    def _safe_call(rota: str, _params: Any = None, timeout: Any = None) -> tuple[bool, Any]:
        chamadas.append((rota, timeout))
        return True, {"status": "ok"}

    monkeypatch.setattr(ipc_bridge, "_safe_call", _safe_call)
    plano = painel.plano_do_modo(modo)
    assert plano, f"o painel não deu plano ao modo {modo}"
    assert a01_jogar._aplicar(ponte, plano) is True
    assert [m for m, _ in chamadas] == [m for m, _ in plano], "a 01 não despachou o plano"
    for metodo, prazo in chamadas:
        assert prazo == ipc_bridge.teto(metodo), (
            f"{metodo}: a transição espera {prazo} s, e a ponte declara "
            f"{ipc_bridge.teto(metodo)} s")
    if modo == "gamepad":
        assert dict(chamadas)["gamepad.emulation.set"] == (
            protocolo_do_ipc.TETO_DO_GESTO_QUE_PEDE_O_P1_S)
