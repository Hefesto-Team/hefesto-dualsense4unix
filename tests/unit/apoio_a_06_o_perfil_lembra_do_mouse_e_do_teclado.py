from __future__ import annotations

import pathlib
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
for _p in (str(RAIZ / "src"), str(RAIZ / "src" / "hefesto_dualsense4unix" / "interface")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


UM = "aa:bb:cc:00:00:01"
OUTRO = "aa:bb:cc:00:00:02"

VIVO = {"enabled": True, "speed": 3, "scroll_speed": 1}


@pytest.fixture
def pac():
    import pacotes

    return pacotes


class PonteDeMentira:
    def __init__(self, recusa: str = "") -> None:
        self.recusa = recusa
        self.chamadas: list[tuple[str, dict]] = []

    def resultado(self, metodo: str, **params):
        self.chamadas.append((metodo, params))
        if metodo == self.recusa:
            return {"status": "failed", "bloqueio": "sem_device"}
        return {"status": "ok"}

    def chamar(self, metodo: str, **params):
        self.chamadas.append((metodo, params))
        return True

    def profile_reaplicar(self, nome: str, *, prender: bool = False):
        self.chamadas.append(("profile.reaplicar", {"nome": nome}))
        return {"status": "ok"}

    def profile_switch(self, nome: str):  # pragma: no cover
        self.chamadas.append(("profile.switch", {"nome": nome}))
        return True

    @property
    def metodos(self) -> list[str]:
        return [m for m, _ in self.chamadas]


def _semear(nome: str, *, speed: int = 3, scroll: int = 1, enabled: bool = True,
            teclado: bool | None = True, com_mouse: bool = True) -> pathlib.Path:
    from hefesto_dualsense4unix.profiles.loader import save_profile
    from hefesto_dualsense4unix.profiles.schema import (
        MatchAny,
        Profile,
        ProfileMouseConfig,
    )

    prof = Profile(
        name=nome,
        match=MatchAny(),
        mouse=(ProfileMouseConfig(enabled=enabled, speed=speed, scroll_speed=scroll)
               if com_mouse else None),
        teclado_emulado=teclado,
    )
    return save_profile(prof, origem="regua")


def _ctx(pac, *, perfil: str = "regua", conectados: int = 1, **estado):
    st = {
        "active_profile": perfil,
        "mouse_emulation": dict(VIVO),
        "keyboard_emulation": {"enabled": True},
    }
    st.update(estado)
    corpos = [{"uniq": u, "connected": True, "is_primary": i == 0}
              for i, u in enumerate((UM, OUTRO)[:conectados])]
    return pac.Contexto(state=st, mesa=[], conectados=corpos, estados={})


