from __future__ import annotations

from types import SimpleNamespace
from typing import Any


from hefesto_dualsense4unix.core import roteador_de_movimento as rot
from tests.unit.apoio_do_giro import tique_de


def _arranjo(**kw: Any) -> rot.ArranjoDeMovimento:
    base: dict[str, Any] = {"destino": rot.DESTINO_ANALOGICO_DIREITO}
    base.update(kw)
    return rot.ArranjoDeMovimento(**base)


_EC = SimpleNamespace(EV_SYN=0, EV_ABS=3, SYN_REPORT=0,
                      ABS_RX=3, ABS_RY=4, ABS_RZ=5, ABS_X=0, ABS_Y=1, ABS_Z=2)


class _Hub:
    def __init__(self, *, velocidade: Any = (0.0, 0.0, 0.0),
                 angulo: Any = None, levanta: bool = False) -> None:
        self._velocidade = velocidade
        self._angulo = angulo
        self._levanta = levanta
        self.drenagens = 0

    def aceleracao_do_movimento(self, uniq: str) -> Any:
        return (0.0, 1.0, 0.0)

    def velocidade_do_movimento(self, uniq: str) -> Any:
        if self._levanta:
            raise RuntimeError("o hub caiu")
        return self._velocidade

    def angulo_do_movimento(self, uniq: str) -> Any:
        self.drenagens += 1
        if self._levanta:
            raise RuntimeError("o hub caiu")
        return self._angulo or tique_de(self._velocidade)


def _daemon_do_tamanho_do_real(hub: Any, **campos: Any) -> SimpleNamespace:
    from types import MethodType

    from hefesto_dualsense4unix.daemon.lifecycle import Daemon

    daemon = SimpleNamespace(
        _ipc_server=SimpleNamespace(_garantir_sensor_hub=lambda: hub), **campos)
    daemon._garantir_sensor_hub = MethodType(Daemon._garantir_sensor_hub, daemon)
    return daemon


_P2, _P3, _P4 = "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04"


