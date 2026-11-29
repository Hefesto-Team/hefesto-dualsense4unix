"""A fila recusa ciclo de espera: o `depois_de` que fecha a volta prende a corrente inteira.

O portão `scripts/check_colisao_de_sprints.py` lia o `depois_de` par a par, só para não acusar a
colisão já serializada; a corrente A espera B espera C espera A passava com rc=0 e prendia 19
sprints (03/11/2026). Agora o portão monta o grafo das sprints `aberta` e
`espera-teste-no-aparelho` e reprova cada ciclo com a corrente na mensagem, nos dois modos que o
despacho chama: sem argumento e `--abertas`. Sprint `feita`, `absorvida`, `caducou` ou de id que não
existe não prende ninguém.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import exigir_insumo_fora_do_git

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "check_colisao_de_sprints.py"

exigir_insumo_fora_do_git("scripts/check_colisao_de_sprints.py")

_spec = importlib.util.spec_from_file_location("_colisao_do_ciclo", SCRIPT)
assert _spec and _spec.loader
colisao = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(colisao)


def _sprint(nome: str, espera: list[str], estado: str = "aberta") -> str:
    linhas = [
        "---",
        f"sprint: {nome}",
        f"estado: {estado}",
        "posse:",
        f"  {nome}:",
        f"    - arquivo-de-{nome.lower()}.py",
        "cria: []",
        "ensaio: false",
        "depois_de:",
        *[f"  - {e}" for e in espera],
        "nao_toca: []",
        "---",
        "",
        "# o corpo, que a régua nunca lê",
        "",
    ]
    return "\n".join(linhas)


def _pasta(tmp_path: Path, **sprints: str) -> Path:
    pasta = tmp_path / "sprints"
    pasta.mkdir()
    for nome, texto in sprints.items():
        (pasta / f"2026-11-29-{nome}.md").write_text(texto, encoding="utf-8")
    return pasta


def _roda(pasta: Path, *modo: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--pasta", str(pasta), "--raiz", str(pasta), *modo],
        capture_output=True,
        text=True,
        check=False,
    )


def _anotadas(pasta: Path) -> dict[Path, dict[str, Any]]:
    anotadas, divida, erros = colisao.carrega(pasta)
    assert divida == [] and erros == []
    return dict(anotadas)


def _tres_em_ciclo(estado_do_meio: str = "aberta") -> dict[str, str]:
    return {
        "A-UM": _sprint("A-UM", ["A-TRES"]),
        "A-DOIS": _sprint("A-DOIS", ["A-UM"], estado_do_meio),
        "A-TRES": _sprint("A-TRES", ["A-DOIS"]),
    }


@pytest.mark.parametrize("modo", [(), ("--abertas",)])
def test_o_ciclo_de_tres_reprova_com_a_corrente_inteira(
    tmp_path: Path, modo: tuple[str, ...]
) -> None:
    feito = _roda(_pasta(tmp_path, **_tres_em_ciclo()), *modo)
    assert feito.returncode == 1, feito.stdout + feito.stderr
    assert "ciclo(s) de espera" in feito.stderr
    assert "A-DOIS -> A-UM -> A-TRES -> A-DOIS" in feito.stderr


@pytest.mark.parametrize("modo", [(), ("--abertas",)])
def test_a_mesma_corrente_sem_a_ultima_aresta_passa(tmp_path: Path, modo: tuple[str, ...]) -> None:
    sprints = _tres_em_ciclo()
    sprints["A-UM"] = _sprint("A-UM", [])
    feito = _roda(_pasta(tmp_path, **sprints), *modo)
    assert feito.returncode == 0, feito.stdout + feito.stderr
    assert "ciclo" not in feito.stderr


def test_sprint_feita_no_meio_nao_fecha_ciclo(tmp_path: Path) -> None:
    pasta = _pasta(tmp_path, **_tres_em_ciclo("feita"))
    assert colisao.ciclos_de_espera(_anotadas(pasta)) == []
    assert _roda(pasta).returncode == 0
    assert _roda(pasta, "--abertas").returncode == 0


def test_espera_teste_no_aparelho_fecha_ciclo_como_a_aberta(tmp_path: Path) -> None:
    pasta = _pasta(tmp_path, **_tres_em_ciclo("espera-teste-no-aparelho"))
    assert colisao.ciclos_de_espera(_anotadas(pasta)) == [["A-DOIS", "A-UM", "A-TRES", "A-DOIS"]]


def test_a_sprint_que_espera_a_si_mesma_e_ciclo(tmp_path: Path) -> None:
    pasta = _pasta(tmp_path, **{"A-SO": _sprint("A-SO", ["A-SO"])})
    assert colisao.ciclos_de_espera(_anotadas(pasta)) == [["A-SO", "A-SO"]]
    assert _roda(pasta).returncode == 1


def test_espera_de_id_que_nao_existe_nao_prende(tmp_path: Path) -> None:
    pasta = _pasta(tmp_path, **{"A-UM": _sprint("A-UM", ["NAO-EXISTE-01", "A-DOIS"]),
                                "A-DOIS": _sprint("A-DOIS", [])})
    assert colisao.ciclos_de_espera(_anotadas(pasta)) == []


def test_dois_ciclos_separados_saem_os_dois(tmp_path: Path) -> None:
    pasta = _pasta(tmp_path, **{
        "A-UM": _sprint("A-UM", ["A-DOIS"]), "A-DOIS": _sprint("A-DOIS", ["A-UM"]),
        "B-UM": _sprint("B-UM", ["B-DOIS"]), "B-DOIS": _sprint("B-DOIS", ["B-UM"]),
        "C-SOLTA": _sprint("C-SOLTA", ["A-UM"]),
    })
    assert colisao.ciclos_de_espera(_anotadas(pasta)) == [
        ["A-DOIS", "A-UM", "A-DOIS"], ["B-DOIS", "B-UM", "B-DOIS"]]
    feito = _roda(pasta)
    assert "2 ciclo(s) de espera" in feito.stderr and "C-SOLTA" not in feito.stderr


def test_a_cadeia_comprida_sem_volta_passa_sem_estourar_a_pilha(tmp_path: Path) -> None:
    n = 1500
    nomes = {f"S-{i:04d}": _sprint(f"S-{i:04d}", [f"S-{i + 1:04d}"] if i < n - 1 else [])
             for i in range(n)}
    assert colisao.ciclos_de_espera(_anotadas(_pasta(tmp_path, **nomes))) == []
