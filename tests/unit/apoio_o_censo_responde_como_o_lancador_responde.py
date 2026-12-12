from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import lista_de_exclusao as lx


def plantar_o_registro(casa: Path, jogos: Iterable[str] | Mapping[str, Mapping[str, object]],
                       loja: str = "legendary") -> Path:
    extras = (({j: {} for j in jogos}) if not isinstance(jogos, Mapping)
              else {j: dict(v) for j, v in jogos.items()})
    if loja == "legendary":
        alvo = casa / "legendaryConfig/legendary/installed.json"
        atual = json.loads(alvo.read_text(encoding="utf-8")) if alvo.is_file() else {}
        for app, extra in extras.items():
            atual[app] = {"app_name": app, "is_dlc": False, "platform": "Windows", **extra}
    elif loja == "gog":
        alvo = casa / "gog_store/installed.json"
        atual = (json.loads(alvo.read_text(encoding="utf-8")) if alvo.is_file()
                 else {"installed": []})
        atual["installed"] += [{"appName": app, "platform": "windows", "is_dlc": False,
                                **extra} for app, extra in extras.items()]
    elif loja == "nile":
        alvo = casa / "nile_config/nile/installed.json"
        atual = json.loads(alvo.read_text(encoding="utf-8")) if alvo.is_file() else []
        atual += [{"id": app, "version": "1", **extra} for app, extra in extras.items()]
    else:  # pragma: no cover
        raise ValueError(loja)
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text(json.dumps(atual), encoding="utf-8")
    return alvo


@pytest.fixture
def _lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    lar = tmp_path / "lar"
    lar.mkdir()
    monkeypatch.setenv("HOME", str(lar))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(lar / ".config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(lar / ".local/share"))
    lx._DIVIDIDOS_DITOS.clear()
    return lar


