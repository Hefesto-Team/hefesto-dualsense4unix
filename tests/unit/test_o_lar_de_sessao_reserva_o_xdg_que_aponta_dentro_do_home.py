"""LAR-DE-SESSAO-XDG-01: o lar de sessão é dono das pastas que os `XDG_*` apontam dentro do HOME.

A régua do espelho: em cada forma de HOME (a padrão e a da faixa leve do `rodar-a-suite.sh`,
com `XDG_CONFIG_HOME=$HOME/config`), a pasta do produto que o `XDG_*` da sessão aponta nasce
no dublê, e o disco não a resolve para o lar real. A régua de fim a fim: dois pytest aninhados
seguidos, com HOMEs diferentes, gravam fora do caso (fixture de módulo) e em dois casos; a
guarda do real fica calada e nada nasce no lar de quem roda. O porquê está em
`docs/research/o-porque-dos-modulos.md`.
"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from tests import conftest as berco

_PRODUTO = "hefesto-dualsense4unix"

_FORMAS_DO_LAR = {
    "padrão": {},
    "faixa": {
        "XDG_CONFIG_HOME": "config",
        "XDG_DATA_HOME": "data",
        "XDG_CACHE_HOME": "cache",
        "XDG_STATE_HOME": "state",
    },
}

_NINHO = '''
from pathlib import Path

import pytest

CASOS = []


@pytest.fixture(scope="module", autouse=True)
def _grava_fora_do_caso():
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir, state_dir

    profiles_dir().mkdir(parents=True, exist_ok=True)
    (profiles_dir() / "fora-do-caso.json").write_text("{}", encoding="utf-8")
    (state_dir(ensure=True) / "fora-do-caso.txt").write_text("1", encoding="utf-8")


def _grava_no_caso(tmp_path):
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    destino = profiles_dir()
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "do-caso.json").write_text("{}", encoding="utf-8")
    assert destino.resolve().is_relative_to(tmp_path.resolve()), destino
    CASOS.append(destino)


def test_o_primeiro_caso(tmp_path):
    _grava_no_caso(tmp_path)


def test_o_segundo_caso(tmp_path):
    _grava_no_caso(tmp_path)
    assert len(CASOS) == 2 and CASOS[0] != CASOS[1], CASOS
'''


@pytest.fixture(scope="session")
def repo() -> Path:
    return Path(berco.__file__).resolve().parents[1]


def _montar_a_casa(raiz: Path, forma: str) -> tuple[Path, dict[str, str]]:
    """Um lar de quem roda, na forma pedida, e as `XDG_*` que apontam para ele."""
    casa = raiz / f"casa-{forma}"
    xdg: dict[str, str] = {}
    for var, sub in _FORMAS_DO_LAR[forma].items():
        (casa / sub).mkdir(parents=True)
        xdg[var] = str(casa / sub)
    (casa / ".config" / "gtk-3.0").mkdir(parents=True)
    return casa, xdg


def _o_que_nasceu_na_casa(casa: Path) -> list[str]:
    return sorted(
        str(p.relative_to(casa)) for p in casa.rglob("*")
        if _PRODUTO in p.relative_to(casa).parts and not p.is_symlink()
    )


@pytest.mark.parametrize("forma", sorted(_FORMAS_DO_LAR))
def test_o_xdg_da_sessao_cai_numa_pasta_do_duble(
    forma: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    casa, xdg = _montar_a_casa(tmp_path, forma)
    for var, _padrao in berco._VARS_DO_LAR[1:]:
        monkeypatch.delenv(var, raising=False)
    for var, valor in xdg.items():
        monkeypatch.setenv(var, valor)
    duble = tmp_path / "duble"
    monkeypatch.setattr(berco, "_LAR_REAL", [casa])

    berco._espelhar_o_lar(casa, duble, berco._folhas_do_produto(casa))

    for var, padrao in berco._VARS_DO_LAR[1:]:
        alvo = Path(berco._destino_no_duble(var, padrao, duble)) / _PRODUTO
        assert alvo.is_dir(), f"{forma}: {var} → {alvo} não nasceu no dublê"
        assert Path(os.path.realpath(alvo)).is_relative_to(duble.resolve()), (
            f"{forma}: {var} da sessão é {alvo}, que o disco resolve para "
            f"{os.path.realpath(alvo)}: a pasta do produto do lar de sessão é a do lar real, "
            "e a guarda recusa toda escrita feita fora de um caso."
        )
    assert (duble / ".config" / "gtk-3.0").is_symlink()


def _rodar_o_ninho(
    raiz: Path, repo: Path, forma: str
) -> tuple[Path, subprocess.CompletedProcess[str]]:
    quintal = raiz / f"quintal-{forma}"
    quintal.mkdir()
    (quintal / "conftest.py").symlink_to(repo / "tests" / "conftest.py")
    (quintal / "test_ninho.py").write_text(textwrap.dedent(_NINHO), encoding="utf-8")
    casa, xdg = _montar_a_casa(raiz, forma)
    ambiente = dict(os.environ)
    for var, _padrao in berco._VARS_DO_LAR:
        ambiente.pop(var, None)
    ambiente.update(xdg)
    ambiente["HOME"] = str(casa)
    ambiente["PYTHONPATH"] = str(repo / "src")
    ambiente["PYTEST_ADDOPTS"] = ""
    ambiente["HEFESTO_SEM_CANARIO_FS"] = "1"
    ambiente.pop(berco._LAR_DESLIGADO_ENV, None)
    ambiente.pop(berco._GUARDA_DESLIGADA_ENV, None)
    saida = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_ninho.py"],
        cwd=str(quintal), env=ambiente, capture_output=True, text=True, timeout=300,
    )
    return casa, saida


def test_dois_casos_seguidos_com_homes_diferentes_gravam_cada_um_no_seu_lar(
    tmp_path: Path, repo: Path
) -> None:
    for forma in ("padrão", "faixa"):
        casa, saida = _rodar_o_ninho(tmp_path, repo, forma)
        relato = saida.stdout + saida.stderr
        assert berco._GUARDA_PORTAO not in relato, (
            f"{forma}: a guarda recusou a escrita do lar de sessão — o espelho deixou a pasta "
            f"do produto como link para o lar de quem roda.\n{relato[-3000:]}"
        )
        assert saida.returncode == 0, f"{forma}:\n{relato[-3000:]}"
        assert "2 passed" in relato, f"{forma}:\n{relato[-3000:]}"
        assert _o_que_nasceu_na_casa(casa) == [], (
            f"{forma}: a suíte gravou no lar de quem a roda: {_o_que_nasceu_na_casa(casa)}"
        )
