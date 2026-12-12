from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from tests.unit.apoio_o_efeito_de_acionamento_ganha_a_variante_de_cada_estilo import _armas
from tests.unit.apoio_o_jogo_manda_e_na_ausencia_o_perfil_ganha import (
    EFEITO_DO_PERFIL,
    _handle_que_monta_o_report,
    _NoDeLed,
)

P = tuple(f"AA:BB:CC:00:00:0{i}" for i in range(1, 5))
CABO, RADIO = "cabo", "radio"
MODOS = (tv.MODO_DUALSENSE, tv.MODO_XBOX)
MODO_DA_VIBRACAO = 0x26


class _Mesa:
    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, estilo: str, conexoes: dict[str, str],
        modo: str = tv.MODO_DUALSENSE, escolha: str | None = None,
    ) -> None:
        monkeypatch.setattr(tv, "estilo_ativo", lambda _d: estilo)
        monkeypatch.setattr(tv, "_controle_na_economia", lambda _u: False)
        monkeypatch.setattr(tv, "_mults_no_report", lambda _d, _u: (1.0, 1.0))
        monkeypatch.setattr(tv, "fator_da_cena", lambda _d: 1.0)
        self.conexoes = conexoes
        self.ctl = bp.PyDualSenseController()
        self.ctl._handles = {}
        self.ctl._sysfs = {}
        self.ctl.set_game_authority_provider(lambda: "game")
        self.rumble: list[tuple[str, int, int]] = []
        pelo_produto = self.ctl.set_rumble_for

        def rumble(uniq: str, fraco: int, forte: int) -> bool:
            self.rumble.append((uniq, fraco, forte))
            return pelo_produto(uniq, fraco, forte)

        self.ctl.set_rumble_for = rumble  # type: ignore[method-assign]
        for mac, transporte in conexoes.items():
            handle = _handle_que_monta_o_report(transporte)
            self.ctl._handles[mac] = handle
            self.ctl._sysfs[mac] = _NoDeLed()
            uniq = norm_mac(mac) or mac
            self.ctl._desired_by_uniq[uniq] = bp._DesiredOutput(
                trigger_left=EFEITO_DO_PERFIL, trigger_right=EFEITO_DO_PERFIL)
            self.ctl._desired_owner_by_uniq[uniq] = {
                "trigger_left": bp._LAYER_PROFILE, "trigger_right": bp._LAYER_PROFILE}
            for disco in ("left", "right"):
                bp.PyDualSenseController._apply_trigger(handle, disco, EFEITO_DO_PERFIL)
        self.daemon = SimpleNamespace(controller=self.ctl, _alto_falante_subsystem=None)
        self.motor = tv.TatoVivo(tv.atuadores_de_producao(self.daemon))
        self.motor.ligado = True
        self.motor.armas_do_gatilho = _armas(estilo)
        self.daemon._tato_vivo = self.motor
        if escolha is not None:
            self.motor.escolhas_de_imersao = {
                norm_mac(mac) or mac: escolha for mac in conexoes}
        self.estado = {mac: tv.EstadoDoCanal(modo, ha_jogo=True) for mac in conexoes}
        self.receita = tv.receita_do_estilo(_estilo(estilo))
        self.perfil = {mac: self.no_fio(mac) for mac in conexoes}
        self.vistos: dict[str, list[tuple[tuple[int, int], bytes, bytes]]] = {
            mac: [] for mac in conexoes}

    def ritmo_no_lado(self, mac: str, lado: str) -> bool:
        return self.receita.gatilho_no_ritmo and self.motor.armas_do_gatilho.de(
            mac, lado) is not None

    def no_fio(self, mac: str) -> tuple[tuple[int, int], bytes, bytes]:
        handle = self.ctl._handles[mac]
        common = handle._build_common(
            rumble_asserted=handle._rumble_active or handle._rumble_stop_pending)
        report = handle.prepareReport()
        if self.conexoes[mac] == RADIO:
            assert report == list(rep.build_bt_report(common, seq=0)), "caiu no upstream"
            inicio = 3
        else:
            assert report == list(rep.build_usb_report(common)), "caiu no upstream"
            inicio = 1
        largura = bp.GAME_TRIGGER_BLOCK_LEN
        return (
            (report[inicio + 2], report[inicio + 3]),
            bytes(report[inicio + 21: inicio + 21 + largura]),
            bytes(report[inicio + 10: inicio + 10 + largura]),
        )

    def evento(self, mac: str, lado: str, t: float, tipo: str = tv.TIPO_DEDO,
               segurou: float = 0.0) -> None:
        self.motor.anotar(tv.Evento(t, mac, tipo, lado, 1.0, None, segurou))

    def correr(self, desde: float, ate: float) -> None:
        t = desde
        while t <= ate + 1e-9:
            self.motor.tique(t, self.estado.get, self.receita, tuple(self.conexoes))
            for mac in self.conexoes:
                self.vistos[mac].append(self.no_fio(mac))
            t += tv.INTERVALO_S

    def lado_no_fio(self, mac: str, lado: str) -> list[bytes]:
        indice = 1 if lado == tv.LADO_ESQUERDO else 2
        return [visto[indice] for visto in self.vistos[mac]]  # type: ignore[misc]


def _estilo(chave: str) -> Any:
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import POR_CHAVE

    return POR_CHAVE[chave]


def _vibrou(blocos: list[bytes]) -> bool:
    return any(b[0] == MODO_DA_VIBRACAO for b in blocos)


