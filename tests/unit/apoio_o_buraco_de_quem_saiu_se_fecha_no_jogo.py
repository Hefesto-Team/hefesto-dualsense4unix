from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from hefesto_dualsense4unix.core.backend_pydualsense import PRIMARIO_RESERVA_SEC
from hefesto_dualsense4unix.daemon.subsystems.identity import prazo_do_lugar_guardado
from hefesto_dualsense4unix.integrations import uhid_gamepad, virtual_pad
from tests.unit.apoio_dois_vpads_nunca_tem_o_mesmo_mac import (
    KernelDoHidPlaystation,
    kernel_de_mentira,
)
from tests.unit.apoio_o_jogo_espera_a_carta_do_lugar_guardado import (  # noqa: F401
    P1,
    P2,
    TIQUE,
    TRANSPORTES,
    UNIQS,
    MesaDoJogo,
    Relogio,
    config_isolado,
    montar,
)

_FABRICA_REAL = virtual_pad.make_virtual_pad


MATRIZ = pytest.mark.parametrize(
    ("quantos", "transporte"),
    [(n, t) for n in (2, 3, 4) for t in TRANSPORTES],
    ids=[f"{n}-controles-{t}" for n in (2, 3, 4) for t in TRANSPORTES],
)


def _ticks_ate_o_fim_do_prazo(ja_passou: float) -> int:
    prazo = max(PRIMARIO_RESERVA_SEC, prazo_do_lugar_guardado())
    return int((prazo - ja_passou + TIQUE) / TIQUE) + 1


def _o_prazo_passa_e_o_usuario_renumera(ensaio: MesaDoJogo, ja_passou: float) -> None:
    ensaio.tique()
    tela = ensaio.a_tela()
    for _ in range(_ticks_ate_o_fim_do_prazo(ja_passou) - 1):
        ensaio.tique()
    assert ensaio.a_tela() == tela, "com o jogo aberto o prazo venceu (D-3009)"
    ensaio.reg.soltar_os_lugares_guardados(motivo="renumerar")
    ensaio.tique()


@pytest.fixture
def kernel(monkeypatch: pytest.MonkeyPatch) -> Iterator[KernelDoHidPlaystation]:
    with kernel_de_mentira(monkeypatch) as k:
        yield k


class MesaHonesta(MesaDoJogo):
    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, *, kernel: KernelDoHidPlaystation, **kw: Any
    ) -> None:
        self.kernel = kernel
        super().__init__(monkeypatch, **kw)
        a_casa_desce = uhid_gamepad._parar_na_casa

        def _parar_na_casa(pad: Any, **kw: Any) -> None:
            fd = getattr(pad, "_fd", None)
            a_casa_desce(pad, **kw)
            if kw.get("adiar"):
                uhid_gamepad.esperar_as_descidas()
            device = self.kernel.devices.get(fd) if fd is not None else None
            if device is None or not device.criado:
                self._morreu(pad)

        monkeypatch.setattr(uhid_gamepad, "_parar_na_casa", _parar_na_casa)
        self.vpad_do_p1.stop()
        self.vpads = []
        posto = self._nascer_vpad("dualsense", player=1, identity=None, allow_uhid=True)
        self.vpad_do_p1 = self.daemon._gamepad_device = posto

    def _nascer_vpad(
        self, flavor: Any, *, player: int = 1, identity: str | None = None, **kw: Any
    ) -> Any:
        pad = _FABRICA_REAL(flavor, player=player, identity=identity, **kw)
        if pad is None:
            return None
        if getattr(pad, "backend", None) != "uhid":
            pad.player = player
        pad.identidade = identity
        pad.vivo = True
        self.jogo.nasceu(pad)
        parar = pad.stop

        def _stop() -> None:
            if getattr(pad, "backend", None) != "uhid":
                self._morreu(pad)
            parar()

        pad.stop = _stop
        if getattr(pad, "backend", None) != "uhid":
            parar_sem_esperar = pad.parar_sem_esperar

            def _parar_sem_esperar() -> Any:
                self._morreu(pad)
                return parar_sem_esperar()

            pad.parar_sem_esperar = _parar_sem_esperar
        self.vpads.append(pad)
        return pad

    def _morreu(self, pad: Any) -> None:
        if getattr(pad, "vivo", False) and any(v is pad for v in self.vpads):
            pad.vivo = False
            self.jogo.morreu(pad)

    def conferir_invariantes(self) -> None:
        todos = self.vpads
        self.vpads = [v for v in todos if getattr(v, "backend", None) == "uhid"]
        try:
            super().conferir_invariantes()
        finally:
            self.vpads = todos
        assert not self.kernel.recusas, f"o kernel recusou: {self.kernel.recusas}"


def montar_honesto(
    monkeypatch: pytest.MonkeyPatch,
    kernel: KernelDoHidPlaystation,
    quantos: int,
    transporte: str = "mista",
) -> MesaHonesta:
    relogio = Relogio()
    ensaio = MesaHonesta(monkeypatch, kernel=kernel, relogio=relogio, tempo=relogio)
    for uniq, via in zip(UNIQS[:quantos], TRANSPORTES[transporte][:quantos], strict=True):
        ensaio.mesa.sentar(uniq, transporte=via)
    for _ in range(3):
        ensaio.tique()
    assert ensaio.dono_do_vpad_do_p1() == P1
    assert ensaio.o_jogo_ve() == {n + 1: UNIQS[n] for n in range(quantos)}
    assert ensaio.a_tela() == {UNIQS[n]: n + 1 for n in range(quantos)}
    assert all(getattr(v, "backend", None) == "uhid" for v in ensaio.vpads)
    return ensaio


