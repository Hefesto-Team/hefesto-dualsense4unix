from __future__ import annotations

from typing import Any

from hefesto_dualsense4unix.core.ds_output_report import (
    BT_REPORT_LEN,
    COMMON_LEN,
    VALID_FLAG1_RELEASE_LEDS,
    build_bt_report,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


def build_bt_release_leds_report(seq: int = 0) -> bytes:
    common = bytearray(COMMON_LEN)
    common[1] = VALID_FLAG1_RELEASE_LEDS
    return bytes(build_bt_report(common, seq=seq))


def send_release_leds(handle: Any) -> bool:
    try:
        report = build_bt_release_leds_report()
        writer = getattr(handle, "writeReport", None)
        if callable(writer):
            writer(list(report))
            return True
        device = getattr(handle, "device", handle)
        written = device.write(report)
        ok = written is None or int(written) == len(report)
        if not ok:
            logger.warning(
                "lightbar_reset_write_incompleto", written=written, len=len(report)
            )
        return ok
    except Exception as exc:
        logger.warning("lightbar_reset_falhou", err=str(exc))
        return False


def should_reclaim_on_wake(
    transport: str,
    desired_rgb: tuple[int, int, int] | None,
    current_sysfs_rgb: tuple[int, int, int] | None,
    kernel_default: tuple[int, int, int],
) -> bool:
    if transport != "bt":
        return False
    if desired_rgb is None or tuple(desired_rgb) == tuple(kernel_default):
        return False
    if current_sysfs_rgb is None:
        return False
    return tuple(current_sysfs_rgb) == tuple(kernel_default)


__all__ = [
    "BT_REPORT_LEN",
    "build_bt_release_leds_report",
    "send_release_leds",
    "should_reclaim_on_wake",
]
