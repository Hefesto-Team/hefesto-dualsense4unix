from __future__ import annotations

from pathlib import Path

import pytest

from hefesto_dualsense4unix.daemon.subsystems import rumble
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager, _SecondaryPlayer
from tests.unit.test_mesa_cheia_05_o_rumble_mira import _Mesa


class _PadDoJogo:
    def __init__(self, par: tuple[int, int], backend: str = "uhid") -> None:
        self.ff_last_sent = par
        self.backend = backend
        self.anotados: list[tuple[int, int]] = []

    def registrar_rumble_no_fisico(self, weak: int, strong: int) -> None:
        self.anotados.append((weak, strong))


def _mesa(tmp_path: Path, p1: _PadDoJogo | None = None, **outros: _PadDoJogo) -> _Mesa:
    mesa = _Mesa(tmp_path)
    mesa.daemon._gamepad_device = p1
    mesa.daemon._alto_falante_subsystem = None
    mesa.daemon.is_native_mode = lambda: False
    coop = CoopManager(mesa.daemon)
    for indice, (nome, pad) in enumerate(outros.items(), start=2):
        uniq = mesa.uniqs[int(nome[1]) - 1]
        coop._players[uniq] = _SecondaryPlayer(
            identity=uniq, evdev_path=f"/dev/input/event9{indice}", reader=None,  # type: ignore[arg-type]
            player_index=indice, vpad=pad,  # type: ignore[arg-type]
        )
    mesa.daemon._coop_manager = coop
    return mesa


def _ultimo(mesa: _Mesa, uniq: str) -> tuple[int | None, int | None]:
    motores = mesa.motores_de(uniq)
    fraco = [v for lado, v in motores if lado == "right"]
    forte = [v for lado, v in motores if lado == "left"]
    return (fraco[-1] if fraco else None, forte[-1] if forte else None)


async def _fixar(mesa: _Mesa, uniq: str | None, par: tuple[int, int] = (200, 200)) -> float:
    pedido: dict[str, object] = {"weak": par[0], "strong": par[1]}
    if uniq is not None:
        pedido["uniq"] = uniq
    assert (await mesa.server._handle_rumble_set(pedido))["status"] == "ok"
    return max(em or 0.0 for _w, _s, em in rumble.pares_fixados(mesa.config).values())


@pytest.mark.asyncio
@pytest.mark.parametrize("pad, esperado", [(None, (0, 0)), (_PadDoJogo((40, 0)), (12, 0))])
async def test_a_ociosidade_devolve_o_que_o_jogo_pede(
    tmp_path: Path, pad: _PadDoJogo | None, esperado: tuple[int, int]
) -> None:
    mesa = _mesa(tmp_path, pad)
    mesa.config.rumble_policy = "economia"
    p1 = mesa.uniqs[0]
    em = await _fixar(mesa, p1)

    rumble.reassert_rumble(mesa.daemon, em + 3.1)

    assert rumble.pares_fixados(mesa.config) == {}
    assert _ultimo(mesa, p1) == esperado, mesa.motores_de(p1)
    if pad is None:
        assert getattr(mesa.handles[p1], "_rumble_stop_pending", False) is True
    else:
        assert pad.anotados == [esperado]


@pytest.mark.asyncio
@pytest.mark.parametrize("com_uniq", [True, False])
async def test_o_passthrough_devolve_o_que_o_jogo_pede(tmp_path: Path, com_uniq: bool) -> None:
    mesa = _mesa(tmp_path, _PadDoJogo((40, 0)))
    p1 = mesa.uniqs[0]
    await _fixar(mesa, p1 if com_uniq else None)

    pedido: dict[str, object] = {"enabled": True}
    if com_uniq:
        pedido["uniq"] = p1
    await mesa.server._handle_rumble_passthrough(pedido)

    assert mesa.config.rumble_active is None
    assert _ultimo(mesa, p1) == (40, 0)
    for outro in mesa.uniqs[1:]:
        assert _ultimo(mesa, outro) in ((None, None), (0, 0))


@pytest.mark.asyncio
async def test_o_parar_e_o_soltar_no_meio_do_jogo_devolvem_a_vibracao(tmp_path: Path) -> None:
    mesa = _mesa(tmp_path, _PadDoJogo((0, 90), backend="uinput"))
    p1 = mesa.uniqs[0]
    await _fixar(mesa, p1)
    await mesa.server._handle_rumble_stop({"uniq": p1})
    assert _ultimo(mesa, p1) == (0, 0)

    await mesa.server._handle_rumble_passthrough({"enabled": True, "uniq": p1})

    assert _ultimo(mesa, p1) == (0, 90)


@pytest.mark.asyncio
async def test_p1_e_p2_na_mesma_mesa_voltam_cada_um_ao_seu_pedido(tmp_path: Path) -> None:
    mesa = _mesa(tmp_path, _PadDoJogo((40, 0)), p2=_PadDoJogo((0, 90), backend="uinput"))
    p1, p2, p3 = mesa.uniqs[0], mesa.uniqs[1], mesa.uniqs[2]
    await _fixar(mesa, p1)
    em = await _fixar(mesa, p2, (150, 30))
    await _fixar(mesa, p3, (10, 10))

    await mesa.server._handle_rumble_passthrough({"enabled": True, "uniq": p2})
    assert _ultimo(mesa, p2) == (0, 90)
    assert set(rumble.pares_fixados(mesa.config)) == {p1, p3}

    mesa.limpar_motores()
    rumble.reassert_rumble(mesa.daemon, em + 3.1)

    assert _ultimo(mesa, p1) == (40, 0)
    assert _ultimo(mesa, p3) == (0, 0)
    assert mesa.motores_de(p2) == []


@pytest.mark.asyncio
async def test_o_par_da_mesa_inteira_fica_no_controle_que_outro_solta(tmp_path: Path) -> None:
    mesa = _mesa(tmp_path, _PadDoJogo((40, 0)))
    p1 = mesa.uniqs[0]
    rumble.fixar_par(mesa.config, None, 200, 200, 1.0, so_este=True)
    rumble.fixar_par(mesa.config, p1, 100, 100, 2.0, so_este=True)

    await mesa.server._handle_rumble_passthrough({"enabled": True, "uniq": p1})

    assert mesa.motores_de(p1) == []


@pytest.mark.asyncio
async def test_o_perfil_com_passthrough_devolve_o_que_o_jogo_pede(tmp_path: Path) -> None:
    mesa = _mesa(tmp_path)
    daemon = mesa.daemon_de_verdade()
    daemon._gamepad_device = _PadDoJogo((40, 0))
    p1, p2 = mesa.uniqs[0], mesa.uniqs[1]
    rumble.fixar_par(mesa.config, p1, 200, 200, 1.0, so_este=True)
    rumble.fixar_par(mesa.config, p2, 200, 200, 2.0, so_este=True)

    daemon.apply_profile_rumble_passthrough(True)

    assert mesa.config.rumble_active is None
    assert _ultimo(mesa, p1) == (40, 0)
    assert _ultimo(mesa, p2) == (0, 0)


@pytest.mark.asyncio
async def test_no_modo_nativo_a_soltura_nao_escreve(tmp_path: Path) -> None:
    mesa = _mesa(tmp_path, _PadDoJogo((40, 0)))
    mesa.daemon.is_native_mode = lambda: True
    p1 = mesa.uniqs[0]
    rumble.fixar_par(mesa.config, p1, 200, 200, 1.0, so_este=True)

    rumble.reassert_rumble(mesa.daemon, 4.2)

    assert mesa.motores_de(p1) == []
