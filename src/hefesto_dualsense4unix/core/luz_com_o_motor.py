from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any, cast

from pydualsense.enums import ConnectionType

from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.core.ds_output_report import BT_REPORT_ID, BT_REPORT_LEN, USB_REPORT_LEN
from hefesto_dualsense4unix.core.lightbar_gatilho import common_das_luzes
from hefesto_dualsense4unix.core.sysfs_leds import LuzNaVibracao
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

RESPIRO_DA_VIBRACAO_S: float = 0.5
ECO_DO_KERNEL_S: float = 0.05

_BYTES_DO_MOTOR = (
    (0, rep.VALID_FLAG0_COMPATIBLE_VIBRATION | rep.VALID_FLAG0_HAPTICS_SELECT),
    (1, rep.VALID_FLAG1_MOTOR_POWER),
    (2, 0xFF),
    (3, 0xFF),
    (rep.COMMON_REDUCE_MOTOR_POWER, 0xFF),
    (rep.COMMON_VALID_FLAG2, rep.VALID_FLAG2_COMPATIBLE_VIBRATION2),
)


class LuzComOMotor:
    ds_thread: bool
    connected: bool
    conType: Any  # noqa: N815
    leftMotor: int  # noqa: N815
    rightMotor: int  # noqa: N815
    writeReport: Callable[..., int | None]  # noqa: N815
    _build_common: Callable[..., bytearray]
    _dizer_o_quadro_que_nao_montou: Callable[[BaseException], None]
    _escritor_da_luz: Any
    _luz_na_vibracao: LuzNaVibracao | None = None
    _motor_parou_em: float = float("-inf")
    _rumble_active: bool = False
    _rumble_stop_pending: bool = False
    _output_muted: bool = False

    def soltar_o_motor_preso(self) -> None:
        if getattr(self, "conType", None) != ConnectionType.USB:
            return
        try:
            self.writeReport(list(rep.build_usb_report(bytearray(rep.COMMON_LEN))))
        except Exception as exc:
            logger.debug("soltura_do_motor_preso_falhou", err=str(exc))

    def _track_rumble_transition(self) -> None:
        active = bool(self.leftMotor or self.rightMotor)
        if active:
            self._rumble_active = True
        elif self._rumble_active:
            self._motor_parou_em = time.monotonic()
            self._rumble_active = False
            self._rumble_stop_pending = True

    def vibrando(self) -> bool:
        if self._output_muted or not self.ds_thread or not self.connected:
            return False
        return (
            self._rumble_active
            or self._rumble_stop_pending
            or time.monotonic() - self._motor_parou_em < RESPIRO_DA_VIBRACAO_S
        )

    def _pintar_com_o_motor(
        self, cor: tuple[int, int, int] | None, jogador: tuple[bool, ...] | None
    ) -> bool:
        common = common_das_luzes(cor, cast(Any, jogador))
        radio = self.conType == ConnectionType.BT
        try:
            quadro = rep.build_bt_report(common) if radio else rep.build_usb_report(common)
            return self.writeReport(list(quadro)) in (None, len(quadro))
        except OSError as exc:
            logger.debug("luz_com_o_motor_falhou", err=str(exc))
            return False

    def _devolver_a_luz_ao_kernel(self) -> None:
        luz = self._luz_na_vibracao
        if luz is None or not luz.espera() or luz.vibrando():
            return
        escritor = self._escritor_da_luz
        if escritor is None:
            luz.devolver()
        elif escritor.ocioso():
            escritor.pedir("devolver", {}, lambda _dados: luz.devolver(), lambda _a, b: b)

    def _o_kernel_acabou_de_acender(self, agora: float) -> bool:
        luz = self._luz_na_vibracao
        return (
            luz is not None
            and self._rumble_active
            and agora - luz.kernel_em < ECO_DO_KERNEL_S
        )

    def _com_o_motor(self, quadro: list[int]) -> list[int]:
        if self._output_muted or not self._rumble_active:
            return quadro
        inicio = {USB_REPORT_LEN: 1, BT_REPORT_LEN: 3}.get(len(quadro))
        if inicio is None or quadro[0] not in (rep.USB_REPORT_ID, BT_REPORT_ID):
            return quadro
        try:
            inteiro = self._build_common(rumble_asserted=True)
        except Exception as exc:
            self._dizer_o_quadro_que_nao_montou(exc)
            return quadro
        novo = list(quadro)
        for onde, mascara in _BYTES_DO_MOTOR:
            novo[inicio + onde] |= inteiro[onde] & mascara
        return novo
