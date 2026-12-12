from __future__ import annotations

import stat
from pathlib import Path

import pytest

from hefesto_dualsense4unix.broker import hidraw_broker as hb


O_USUARIO = 4001
OUTRA = 4000


class LogindFalso:
    def __init__(self, raiz: Path) -> None:
        self.estado = raiz / "estado"
        self.script = raiz / "loginctl"
        self.script.write_text(
            "#!/bin/sh\n"
            f'estado="{self.estado}"\n'
            'case "$1" in\n'
            "  show-seat)\n"
            '    [ "$2" = seat0 ] || exit 1\n'
            '    sed -n "s/^sessao=//p" "$estado"\n'
            "    ;;\n"
            "  show-session)\n"
            '    sed -n "s/^user:$2=//p" "$estado"\n'
            "    ;;\n"
            "  *) exit 1 ;;\n"
            "esac\n",
            encoding="utf-8",
        )
        self.script.chmod(self.script.stat().st_mode | stat.S_IXUSR)
        self.vazio()

    def na_frente(self, sessao: str, uid: int) -> None:
        self.estado.write_text(f"sessao={sessao}\nuser:{sessao}={uid}\n", encoding="utf-8")

    def vazio(self) -> None:
        self.estado.write_text("sessao=\n", encoding="utf-8")


@pytest.fixture
def logind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> LogindFalso:
    falso = LogindFalso(tmp_path)
    monkeypatch.setenv(hb.LOGINCTL_ENV, str(falso.script))
    return falso


def _estado(logind: LogindFalso, agora: list[float]) -> hb.BrokerState:
    return hb.BrokerState(
        allowed_uid=None,
        ops=object(),
        quem_esta_na_frente=hb.uid_da_sessao_ativa,
        relogio=lambda: agora[0],
        log=lambda *a, **k: None,
    )


