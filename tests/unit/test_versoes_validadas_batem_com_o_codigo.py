"""A matriz de versões publicada tem de bater com o que o código confere."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

tomllib = pytest.importorskip("tomllib", reason="tomllib exige Python 3.11+")

from tests.conftest import arvore_congelada

PAGINA = Path("docs/usage/versoes-validadas.md")


def _raiz_do_repo() -> Path:
    """A raiz de trabalho."""
    return Path(__file__).resolve().parents[2]


def _pagina() -> str:
    caminho = _raiz_do_repo() / PAGINA
    assert caminho.is_file(), (
        f"{PAGINA} sumiu. A página é o único lugar onde a pessoa que instala descobre "
        "em que versões isto funciona."
    )
    return caminho.read_text(encoding="utf-8")


def _doctor() -> str:
    return (arvore_congelada() / "scripts" / "doctor.sh").read_text(encoding="utf-8")


def _constante_do_doctor(nome: str) -> str:
    achado = re.search(rf'^readonly {nome}="([0-9.]+)"$', _doctor(), re.MULTILINE)
    assert achado, f"o doctor.sh não declara mais {nome}: a faixa do BlueZ mudou de lugar?"
    return achado.group(1)


def _baseline(caminho: str) -> dict[str, str]:
    dados: dict[str, str] = {}
    texto = (_raiz_do_repo() / caminho).read_text(encoding="utf-8")
    for linha in texto.splitlines():
        if linha and not linha.startswith("#") and "=" in linha:
            chave, _, valor = linha.partition("=")
            dados[chave] = valor
    return dados


def _linha_da_tabela(pagina: str, peca: str) -> str:
    linhas = [ln for ln in pagina.splitlines() if ln.startswith(f"| {peca} |")]
    assert linhas, f"a página não tem a linha «{peca}»"
    return linhas[0]


def _faixa_do_bluez() -> tuple[str, str, str]:
    return (
        _constante_do_doctor("_BZ_PISO"),
        _constante_do_doctor("_BZ_COM_O_UAF"),
        _constante_do_doctor("_BZ_TETO"),
    )


def test_a_faixa_do_bluez_bate() -> None:
    """A página diz a faixa que o `doctor.sh` decide: o piso, o aviso do 5.87 e o teto."""
    piso, uaf, teto = _faixa_do_bluez()
    linha = _linha_da_tabela(_pagina(), "BlueZ")
    assert f"`>= {piso}`" in linha, (
        f"o doctor.sh cobra piso {piso} e a linha do BlueZ não o diz. Atualize {PAGINA}."
    )
    assert f"`{uaf}`" in linha and f"{teto}" in linha, (
        f"o doctor.sh avisa no {uaf} e serve do {teto} em diante; a linha do BlueZ "
        f"tem de dizer os dois. Atualize {PAGINA}."
    )
    assert f"< {uaf}" not in linha and f"<= {uaf}" not in linha, (
        f"a linha do BlueZ fecha a faixa no {uaf}, e o doctor.sh serve do {teto} em diante"
    )


def test_o_bluez_que_o_instalador_oferece_e_o_do_baseline() -> None:
    """As duas páginas dizem a versão que o instalador constrói, lida do `BASELINE`."""
    oferecida = _baseline("assets/bluez-backport/BASELINE")["VERSAO_UPSTREAM"]
    pagina = _pagina()
    assert re.search(
        rf"^\| BlueZ \| {re.escape(oferecida)},", pagina, re.MULTILINE
    ), f"o BlueZ que roda com o instalador é o {oferecida}, e a tabela do que rodou diz outro"
    bluetooth = (_raiz_do_repo() / "docs/usage/bluetooth.md").read_text(encoding="utf-8")
    assert f"BlueZ {oferecida} corrigido" in bluetooth, (
        f"o instalador oferece o BlueZ {oferecida} e docs/usage/bluetooth.md diz outro número"
    )
    for velho in re.findall(r"BlueZ (5\.\d+) corrigido", bluetooth + pagina):
        assert velho == oferecida, (
            f"«BlueZ {velho} corrigido» nas páginas, e o instalador oferece o {oferecida}"
        )
    assert "nenhuma versão lançada a traz" not in pagina, (
        f"o {_faixa_do_bluez()[2]} já traz a correção: a página não pode dizer que nenhuma traz"
    )


def test_os_kernels_da_pagina_sao_os_que_os_modulos_validaram() -> None:
    """A linha do kernel lista os builds do `KERNELS_VALIDADOS` dos cinco módulos, e só eles."""
    validados: set[str] = set()
    for baseline in sorted((_raiz_do_repo() / "assets/dkms").glob("*/patch/BASELINE")):
        lista = _baseline(str(baseline.relative_to(_raiz_do_repo())))["KERNELS_VALIDADOS"]
        validados |= set(re.split(r"[ ,]+", lista.strip()))
    assert validados, "nenhum módulo declara KERNELS_VALIDADOS"
    linha = _linha_da_tabela(_pagina(), "Kernel")
    citados = set(re.findall(r"`(\d+\.\d+\.\d+-\d+)-generic`", linha))
    assert citados == validados, (
        f"a página cita {sorted(citados)} e os módulos validaram {sorted(validados)}. "
        f"Atualize {PAGINA}."
    )


def test_o_python_minimo_bate():
    """O `requires-python` do pyproject aparece na página."""
    dados = tomllib.loads(
        (_raiz_do_repo() / "pyproject.toml").read_text(encoding="utf-8")
    )
    exigido = dados["project"]["requires-python"]
    numero = re.search(r"(\d+\.\d+)", exigido).group(1)
    assert numero in _pagina(), (
        f"o pyproject exige Python {exigido} e a página não cita {numero}. "
        f"Atualize {PAGINA}."
    )


def test_o_kernel_da_pagina_e_o_que_roda():
    """A página diz quem decide o kernel, e nenhum `dkms.conf` volta a prender uma lista."""
    pagina = _pagina()
    assert "preparar-o-fonte.py" in pagina, (
        f"a página não diz mais quem decide se o módulo compila no kernel. Atualize {PAGINA}."
    )
    for conf in sorted((_raiz_do_repo() / "assets/dkms").glob("*/dkms.conf")):
        linhas = conf.read_text(encoding="utf-8").splitlines()
        assert all(
            "--exclusivo" in linha
            for linha in linhas
            if linha.startswith("BUILD_EXCLUSIVE_KERNEL=")
        ), (
            f"{conf.parent.name} voltou a prender o build a uma lista de kernels, e a página "
            "diz que ele compila no kernel que roda"
        )


@pytest.mark.parametrize(
    "assunto",
    ["Secure Boot", "kernel", "Debian", "COSMIC"],
)
def test_a_pagina_declara_o_que_nao_foi_testado(assunto):
    """A seção de honestidade não pode sumir."""
    pagina = _pagina()
    assert "não foi testado" in pagina.lower(), (
        "a seção do que não foi testado sumiu; sem essa seção a página promete mais do "
        "que a casa mediu"
    )
    assert assunto in pagina, f"a página deixou de mencionar {assunto!r} entre os limites"
