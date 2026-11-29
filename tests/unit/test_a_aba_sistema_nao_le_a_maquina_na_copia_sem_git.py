"""O formato da instalação responde pela `curas_da_casa.MAQUINA`, com ou sem `.git`."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import curas_da_casa, storm_doctor


@pytest.fixture(autouse=True)
def _sem_memoria() -> None:
    storm_doctor._dono_pelo.cache_clear()


def _sem_processo(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    nascidos: list[object] = []

    def _nasceu(*args: object, **kwargs: object) -> None:
        nascidos.append(args)
        raise AssertionError(f"processo direto: {args}")

    monkeypatch.setattr(subprocess, "run", _nasceu)
    monkeypatch.setattr(subprocess, "Popen", _nasceu)
    return nascidos


def _formato(raiz: Path) -> str:
    return storm_doctor.formato_desta_instalacao(
        e_checkout=False, marca_flatpak=raiz / "nao-existe", raiz_do_codigo=raiz / "storm.py"
    )


def test_o_formato_sai_da_maquina_de_mentira(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    nascidos = _sem_processo(monkeypatch)
    perguntas: list[list[str]] = []

    def _dpkg(argv: object) -> str | None:
        lista = list(argv)  # type: ignore[call-overload]
        perguntas.append(lista)
        return "hefesto: /x\n" if lista[0] == "dpkg" else None

    monkeypatch.setattr(curas_da_casa, "MAQUINA", curas_da_casa.Maquina(comando=_dpkg))
    assert _formato(tmp_path) == storm_doctor.FORMATO_DEBIAN
    assert [p[0] for p in perguntas] == ["pacman", "dpkg"]
    assert perguntas[-1][1:] == ["-S", str(tmp_path / "storm.py")]
    assert nascidos == []


def test_maquina_muda_da_formato_desconhecido_sem_processo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    nascidos = _sem_processo(monkeypatch)
    monkeypatch.setattr(
        curas_da_casa, "MAQUINA", curas_da_casa.Maquina(comando=lambda _argv: None)
    )
    assert _formato(tmp_path) == storm_doctor.FORMATO_DESCONHECIDO
    assert nascidos == []


def test_a_resposta_de_uma_maquina_nao_vale_para_outra(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        curas_da_casa, "MAQUINA",
        curas_da_casa.Maquina(comando=lambda a: "x" if a[0] == "rpm" else None),
    )
    assert _formato(tmp_path) == storm_doctor.FORMATO_FEDORA
    monkeypatch.setattr(
        curas_da_casa, "MAQUINA", curas_da_casa.Maquina(comando=lambda _a: None)
    )
    assert _formato(tmp_path) == storm_doctor.FORMATO_DESCONHECIDO
