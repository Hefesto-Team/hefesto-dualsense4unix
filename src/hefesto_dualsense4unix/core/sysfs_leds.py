from __future__ import annotations

import functools
import glob
import os

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

LEDS_ROOT: str = os.environ.get("HEFESTO_DUALSENSE4UNIX_LEDS_ROOT", "/sys/class/leds")

_INDICATOR_SUFFIX = ":rgb:indicator"


@functools.lru_cache(maxsize=512)
def norm_mac(value: str | None) -> str | None:
    if not value:
        return None
    s = "".join(ch for ch in value.lower() if ch in "0123456789abcdef")
    return s or None


class SysfsLedNode:
    def __init__(self, indicator_dir: str, player_dirs: list[str]) -> None:
        self.indicator_dir = indicator_dir
        self.player_dirs = player_dirs
        self._last_write: tuple[tuple[int, int, int], int] | None = None
        self._last_players: tuple[bool, ...] | None = None
        self._skip_logged = False
        self._foreign_logged = False


    @property
    def _multi_intensity(self) -> str:
        return os.path.join(self.indicator_dir, "multi_intensity")

    @property
    def _indicator_brightness(self) -> str:
        return os.path.join(self.indicator_dir, "brightness")

    def writable(self) -> bool:
        return os.access(self._multi_intensity, os.W_OK)


    def get_rgb(self) -> tuple[int, int, int] | None:
        try:
            with open(self._multi_intensity) as fh:
                parts = fh.read().split()
        except OSError:
            return None
        if len(parts) != 3:
            return None
        try:
            r, g, b = (int(parts[0]), int(parts[1]), int(parts[2]))
        except ValueError:
            return None
        return (r, g, b)

    def _brightness_lido(self) -> int | None:
        try:
            with open(self._indicator_brightness) as fh:
                raw = fh.read().strip()
        except OSError:
            return None
        try:
            return int(raw or "0")
        except ValueError:
            return None

    def is_on(self) -> bool:
        valor = self._brightness_lido()
        return valor is not None and valor > 0


    @staticmethod
    def _write(path: str, data: str) -> bool:
        try:
            with open(path, "w") as fh:
                fh.write(data)
            return True
        except OSError as exc:
            logger.debug("sysfs_led_write_falhou", path=path, err=str(exc))
            return False

    def set_rgb(self, r: int, g: int, b: int, *, verify: bool = False) -> bool:
        r = max(0, min(255, int(r)))
        g = max(0, min(255, int(g)))
        b = max(0, min(255, int(b)))
        wanted = ((r, g, b), 255)
        if self._last_write == wanted:
            intruso: tuple[int, int, int] | None = None
            if verify:
                lido = self.get_rgb()
                if lido is not None and lido != (r, g, b):
                    intruso = lido
                else:
                    self._foreign_logged = False
            if intruso is None:
                if not self._skip_logged:
                    logger.info(
                        "lightbar_reassert_skip_cache",
                        node=self.indicator_dir,
                        rgb=(r, g, b),
                    )
                    self._skip_logged = True
                return True
            if not self._foreign_logged:
                logger.info(
                    "lightbar_escritor_estrangeiro",
                    node=self.indicator_dir,
                    lido=intruso,
                    esperado=(r, g, b),
                )
                self._foreign_logged = True
            self._last_write = None
        ok = True
        if self._brightness_lido() != 255:
            ok = self._write(self._indicator_brightness, "255")
        ok = self._write(self._multi_intensity, f"{r} {g} {b}") and ok
        self._last_write = wanted if ok else None
        return ok

    def invalidate_cache(self) -> None:
        self._last_write = None
        self._last_players = None

    def escrita(self) -> tuple[int, int, int] | None:
        return self._last_write[0] if self._last_write is not None else None

    def _padrao(self, bits: tuple[bool, ...]) -> tuple[bool, ...]:
        return tuple(bool(i < len(bits) and bits[i]) for i in range(len(self.player_dirs)))

    def set_players(self, bits: tuple[bool, bool, bool, bool, bool]) -> bool:
        if not self.player_dirs:
            return False
        padrao = self._padrao(bits)
        if self._last_players == padrao:
            return True
        ok = True
        for directory, aceso in zip(self.player_dirs, padrao, strict=True):
            ok = self._write(os.path.join(directory, "brightness"), "1" if aceso else "0") and ok
        self._last_players = padrao if ok else None
        return ok


    def set_players_verified(
        self, bits: tuple[bool, bool, bool, bool, bool]
    ) -> bool:
        if not self.player_dirs:
            return False
        ok = True
        for i, directory in enumerate(self.player_dirs):
            want = bool(i < len(bits) and bits[i])
            atual: bool | None = None
            try:
                with open(os.path.join(directory, "brightness")) as fh:
                    atual = int(fh.read().strip() or "0") > 0
            except (OSError, ValueError):
                atual = None
            if atual is not None and atual == want:
                continue
            ok = self._write(
                os.path.join(directory, "brightness"), "1" if want else "0"
            ) and ok
        self._last_players = self._padrao(bits) if ok else None
        return ok

    def cor_perdida(self, resolvida: tuple[int, int, int]) -> tuple[int, int, int] | None:
        lida = self.get_rgb()
        if lida is None or lida == tuple(resolvida):
            return None
        if self._last_write is not None and self._last_write[0] == lida:
            return None
        return lida


def discover() -> dict[str, SysfsLedNode]:
    out: dict[str, SysfsLedNode] = {}
    pattern = os.path.join(LEDS_ROOT, f"*{_INDICATOR_SUFFIX}")
    for indicator in glob.glob(pattern):
        try:
            real = os.path.realpath(indicator)
            hid_dir = os.path.dirname(os.path.dirname(real))
            name = os.path.basename(real)
            prefix = name[: -len(_INDICATOR_SUFFIX)] if name.endswith(_INDICATOR_SUFFIX) else name
            mac = _read_mac(hid_dir, prefix)
            players = sorted(
                glob.glob(os.path.join(LEDS_ROOT, f"{prefix}:white:player-*"))
            )
            node = SysfsLedNode(indicator, players)
            key = mac if mac else f"prefix:{prefix}"
            out[key] = node
        except OSError as exc:
            logger.debug("sysfs_led_discover_node_falhou", node=indicator, err=str(exc))
    return out


def _read_mac(hid_dir: str, prefix: str) -> str | None:
    uevent = os.path.join(hid_dir, "uevent")
    try:
        with open(uevent) as fh:
            for line in fh:
                if line.startswith("HID_UNIQ="):
                    mac = norm_mac(line.split("=", 1)[1].strip())
                    if mac:
                        return mac
    except OSError:
        pass
    uniq_path = os.path.join(hid_dir, "input", prefix, "uniq")
    try:
        with open(uniq_path) as fh:
            return norm_mac(fh.read().strip())
    except OSError:
        return None


__all__ = ["LEDS_ROOT", "SysfsLedNode", "discover", "norm_mac"]
