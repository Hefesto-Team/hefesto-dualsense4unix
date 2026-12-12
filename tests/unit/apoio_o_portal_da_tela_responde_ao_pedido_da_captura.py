from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest


_CONFIG = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-BUS Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:path={soquete}</listen>
  <auth>EXTERNAL</auth>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
"""

_SEM_INTERFACE = "org.freedesktop.DBus.Error.UnknownMethod"


def _ha_pipewiresrc() -> bool:
    try:
        import gi

        gi.require_version("Gst", "1.0")
        from gi.repository import Gst
    except (ImportError, ValueError):
        return False
    Gst.init(None)
    return Gst.ElementFactory.find("pipewiresrc") is not None


_SEM_DBUS = shutil.which("dbus-daemon") is None


@pytest.fixture
def barramento(tmp_path: Path) -> Iterator[str]:
    soquete = tmp_path / "barramento"
    config = tmp_path / "barramento.conf"
    config.write_text(_CONFIG.format(soquete=soquete), encoding="utf-8")
    processo = subprocess.Popen(
        ["dbus-daemon", "--config-file", str(config), "--print-address", "--nofork",
         "--nopidfile"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    assert processo.stdout is not None
    endereco = processo.stdout.readline().strip()
    try:
        assert endereco, "o dbus-daemon particular não disse o endereço"
        yield endereco
    finally:
        processo.terminate()
        processo.wait(timeout=5)


