from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from hefesto_dualsense4unix.utils import identidade, pedido_ao_servico, units_de_usuario
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.repo_files import (
    bases_de_instalacao,
    como_atualizar_esta_instalacao,
)

logger = get_logger(__name__)

SERVICE_NORMAL = identidade.atual().unit_daemon

SYSTEM_UNIT_DIRS: list[Path] = [
    Path("/usr/lib/systemd/user"),
    Path("/etc/systemd/user"),
]


def user_unit_dir() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "systemd" / "user"


_SEM_SYSTEMD_DE_USUARIO = (
    "hefesto-dualsense4unix.service não instalada.\n"
    "Para instalar via systemd --user:\n"
    "  hefesto-dualsense4unix daemon install-service\n"
    "Para iniciar em foreground sem systemd:\n"
    "  hefesto-dualsense4unix daemon start --foreground"
)


def _systemctl_de_usuario_disponivel() -> bool:
    if shutil.which("systemctl") is None:
        return False
    try:
        resultado = subprocess.run(
            ["systemctl", "--user", "is-system-running"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return bool(resultado.stdout.strip())


def find_assets_dir() -> Path:
    override = os.environ.get("HEFESTO_DUALSENSE4UNIX_ASSETS_DIR")
    if override:
        return Path(override)

    for base in bases_de_instalacao():
        candidate = base / "assets"
        if (candidate / SERVICE_NORMAL).exists():
            return candidate

    raise FileNotFoundError("assets/ não encontrado (nem via HEFESTO_DUALSENSE4UNIX_ASSETS_DIR)")


class UnitNaoInstalavelError(RuntimeError):
    ...


def executavel_do_produto() -> Path | None:
    nome = units_de_usuario.NOME_DO_PRODUTO
    achado = shutil.which(nome)
    if achado and Path(achado).name == nome:
        return Path(achado)
    if sys.argv and sys.argv[0]:
        arg0 = Path(sys.argv[0])
        if arg0.name == nome and arg0.is_file():
            return arg0.absolute()
    ao_lado = Path(sys.executable).parent / nome if sys.executable else None
    if ao_lado is not None and ao_lado.is_file():
        return ao_lado
    return None


@dataclass
class ServiceInstaller:
    dry_run: bool = False
    quem: str = "instalacao-do-servico"
    motivo: str = ""

    def install(self, *, enable: bool = False) -> Path:
        try:
            assets = find_assets_dir()
        except FileNotFoundError as exc:
            raise UnitNaoInstalavelError(
                "não achei o modelo da unit nesta instalação (assets/): "
                f"{como_atualizar_esta_instalacao()}."
            ) from exc
        src = assets / SERVICE_NORMAL
        if not src.exists():
            raise UnitNaoInstalavelError(f"o modelo da unit não existe: {src}")
        executavel = executavel_do_produto()
        if executavel is None:
            raise UnitNaoInstalavelError(
                "não achei o executável hefesto-dualsense4unix para escrever na unit "
                "(nem no PATH, nem ao lado do Python). Ponha a pasta dele no PATH e rode de novo."
            )

        texto = units_de_usuario.renderizar(
            src.read_text(encoding="utf-8"),
            bin_dir=executavel.parent,
            python=sys.executable or "/usr/bin/python3",
        )
        unit_dir = user_unit_dir()
        dst = unit_dir / SERVICE_NORMAL
        if not self.dry_run:
            unit_dir.mkdir(parents=True, exist_ok=True)
            dst.write_text(texto, encoding="utf-8")
        logger.info("service_rendered", src=str(src), dst=str(dst), exec=str(executavel))

        self._systemctl("daemon-reload")
        if enable:
            self._systemctl("enable", SERVICE_NORMAL)
            logger.info("service_enabled", unit=SERVICE_NORMAL)

        return dst

    def uninstall(self) -> list[Path]:
        removed: list[Path] = []
        self._disable_if_installed(SERVICE_NORMAL)
        dst = user_unit_dir() / SERVICE_NORMAL
        if dst.exists():
            if not self.dry_run:
                dst.unlink()
            removed.append(dst)
        self._systemctl("daemon-reload")
        return removed

    def start(self) -> None:
        self._anotar_o_pedido("start")
        self._systemctl("start", SERVICE_NORMAL)

    def stop(self) -> None:
        self._anotar_o_pedido("stop")
        self._systemctl("stop", SERVICE_NORMAL)

    def restart(self) -> None:
        self._anotar_o_pedido("restart")
        self._systemctl("restart", SERVICE_NORMAL)

    def _anotar_o_pedido(self, verbo: str) -> None:
        if not self.dry_run:
            pedido_ao_servico.anotar(verbo, self.quem, self.motivo)

    def enable(self) -> None:
        self._systemctl("enable", SERVICE_NORMAL, check=False)
        self.start()

    def disable(self) -> None:
        self._disable_if_installed(SERVICE_NORMAL)
        self.stop()

    def status_text(self) -> str:
        if not _systemctl_de_usuario_disponivel():
            return _SEM_SYSTEMD_DE_USUARIO
        if self.detect_installed_unit() is None:
            return _SEM_SYSTEMD_DE_USUARIO
        result = self._systemctl(
            "status", SERVICE_NORMAL, capture=True, check=False
        )
        if result is None:
            return ""
        stdout = (getattr(result, "stdout", "") or "").strip()
        stderr = (getattr(result, "stderr", "") or "").strip()
        if stdout and stderr:
            return f"{stdout}\n\n[stderr]\n{stderr}"
        return stdout or stderr

    def detect_installed_unit(self) -> str | None:
        candidates = [user_unit_dir() / SERVICE_NORMAL]
        candidates.extend(d / SERVICE_NORMAL for d in SYSTEM_UNIT_DIRS)
        for path in candidates:
            if path.exists():
                return "hefesto-dualsense4unix"
        return None

    def _disable_if_installed(self, name: str) -> None:
        if (user_unit_dir() / name).exists():
            self._systemctl("disable", name, check=False)

    def _systemctl(
        self,
        *args: str,
        capture: bool = False,
        check: bool = True,
    ) -> subprocess.CompletedProcess[str] | None:
        cmd = ["systemctl", "--user", *args]
        logger.debug("systemctl_call", cmd=cmd, dry_run=self.dry_run)
        if self.dry_run:
            return None
        try:
            return subprocess.run(
                cmd,
                check=check,
                capture_output=True,
                text=True,
            )
        except FileNotFoundError as exc:
            raise RuntimeError(
                "systemctl não encontrado — distro sem systemd"
            ) from exc


__all__ = [
    "SERVICE_NORMAL",
    "ServiceInstaller",
    "UnitNaoInstalavelError",
    "executavel_do_produto",
    "find_assets_dir",
    "user_unit_dir",
]

