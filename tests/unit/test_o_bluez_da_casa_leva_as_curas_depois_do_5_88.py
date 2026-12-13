from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
ASSETS = RAIZ / "assets" / "bluez-backport"
CHANGELOG = ASSETS / "debian" / "changelog.hefesto"
R7 = "5.88-0ubuntu0.1~hefesto24.04.7"

_TRAILERS_DE_PESSOA = {"Reported-by", "Signed-off-by", "Reviewed-by", "Tested-by", "Acked-by",
                       "Suggested-by"}


def _baseline() -> dict[str, str]:
    valores: dict[str, str] = {}
    for linha in (ASSETS / "BASELINE").read_text(encoding="utf-8").splitlines():
        if linha and not linha.startswith("#") and "=" in linha:
            chave, valor = linha.split("=", 1)
            valores[chave] = valor
    return valores


def _curto(nome: str) -> str:
    return "-".join(nome.split("-")[:2])


def _do_upstream() -> list[str]:
    return _baseline()["PATCHES_R7"].split()[2:]


def _entrada_r7() -> str:
    texto = CHANGELOG.read_text(encoding="utf-8")
    inicio = texto.index(f"bluez ({R7}) noble;")
    return texto[inicio : texto.index("\n -- ", inicio)]


def test_a_revisao_7_e_o_5_88_com_a_casa_e_o_master_conferido() -> None:
    base = _baseline()
    assert base["REVISAO_ULTIMA"] == "7"
    assert f"{base['VERSAO_BASE']}~hefesto24.04.7" == R7
    assert base["PATCHES_R7"].split()[:2] == base["PATCHES_R6"].split()
    assert base["SHA256_DEVICE_C_R7"] == base["SHA256_DEVICE_C_R6"]
    assert re.fullmatch(r"[0-9a-f]{40}", base["MASTER_CONFERIDO_R7"])
    assert CHANGELOG.read_text(encoding="utf-8").startswith(f"bluez ({R7}) noble;")
    assert "Cobre a segurança da distro até: 5.72-0ubuntu5.8\n" in _entrada_r7() + "\n"


@pytest.mark.parametrize("nome", _do_upstream())
def test_cada_cura_do_master_abre_com_o_commit_e_tem_o_hash(nome: str) -> None:
    commit, sha = _baseline()[f"UPSTREAM_{_curto(nome)}"].split()
    arquivo = ASSETS / "patches" / nome
    assert arquivo.read_text(encoding="utf-8").startswith(f"From {commit} ")
    assert hashlib.sha256(arquivo.read_bytes()).hexdigest() == sha


def test_a_leva_do_upstream_e_a_serie_na_ordem() -> None:
    leva = re.search(r"Leva do upstream: (.+)\n", _entrada_r7() + "\n")
    assert leva, _entrada_r7()
    commits = [_baseline()[f"UPSTREAM_{_curto(n)}"].split()[0] for n in _do_upstream()]
    curtos = leva.group(1).split()
    assert len(curtos) == len(commits) == 27
    for curto, inteiro in zip(curtos, commits, strict=True):
        assert inteiro.startswith(curto), (curto, inteiro)


@pytest.mark.parametrize("nome", _do_upstream())
def test_a_mensagem_so_leva_trailer_de_pessoa_e_o_diff_nao_toca_o_input(nome: str) -> None:
    texto = (ASSETS / "patches" / nome).read_text(encoding="utf-8")
    mensagem, diff = texto.split("\n---\n", 1)
    trailers = set(re.findall(r"^([A-Z][A-Za-z]*(?:-[a-z]+)*-by):", mensagem, re.M))
    assert trailers <= _TRAILERS_DE_PESSOA, (nome, trailers - _TRAILERS_DE_PESSOA)
    tocados = re.findall(r"^diff --git a/(\S+) ", diff, re.M)
    assert tocados and not any(t.startswith("profiles/input/") for t in tocados), tocados
