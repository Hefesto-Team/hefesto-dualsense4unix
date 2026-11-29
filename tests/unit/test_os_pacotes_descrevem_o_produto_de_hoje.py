"""Os pacotes descrevem o produto de hoje, e o flake tem lock
(OS-PACOTES-DESCREVEM-O-PRODUTO-DE-HOJE-E-O-FLAKE-TEM-LOCK-01).

O que `apt show` e o PyPI mostram a quem chega falava da janela GTK de nove abas que saiu em
06/09/2026, o banner do AppImage citava um nome de bundle que a release não publica, e o PKGBUILD do
repositório rodava com `sha256sums=('SKIP')`. O `validar-caducos.py` varre `packaging/` e
`assets/appimage/` (com `control`, `PKGBUILD`, `.spec` e `.sh`), e o nix.yml constrói com o lock.

MORDIDAS: devolva «GTK3 com 9 abas» ao control (o validar-caducos reprova), tire `packaging` do
`RAIZES_VIVAS`, tire o `prepare()` do PKGBUILD, volte o nome velho do bundle no banner, ou volte o
`--no-write-lock-file` ao nix.yml — cada uma reprova.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CADUCOS = RAIZ / "scripts" / "validar-caducos.py"

_spec = importlib.util.spec_from_file_location("validar_caducos_dos_pacotes", CADUCOS)
assert _spec and _spec.loader
caducos = importlib.util.module_from_spec(_spec)
sys.modules["validar_caducos_dos_pacotes"] = caducos
_spec.loader.exec_module(caducos)


def _ler(rel: str) -> str:
    return (RAIZ / rel).read_text(encoding="utf-8")


def test_a_varredura_de_caducos_cobre_os_arquivos_de_pacote() -> None:
    assert "packaging" in caducos.RAIZES_VIVAS and "assets/appimage" in caducos.RAIZES_VIVAS
    visto = {a.relative_to(RAIZ).as_posix() for a in caducos._arquivos_vivos(RAIZ)}
    for arquivo in (
        "packaging/debian/control", "packaging/arch/PKGBUILD",
        "packaging/fedora/hefesto-dualsense4unix.spec", "assets/appimage/entrypoint.sh",
    ):
        assert arquivo in visto, f"a varredura não olha {arquivo}"


def test_os_literais_caducos_dos_pacotes_chegam_inteiros_a_varredura() -> None:
    por_id = {c.id: c.literais for c in caducos.carrega_caducos(RAIZ / "docs/data/caducos.csv")}
    descricao = por_id["instalacao.descricao-gtk3-de-9-abas@instalacao"]
    assert {"GTK3 com 9 abas", "9-tab GTK3"} <= set(descricao)
    assert por_id["instalacao.mantenedor-example-com@instalacao"] == ("noreply@example.com",)
    assert {"sair de Alpha (v4.0+)"} <= set(por_id["instalacao.pacote-arch-de-3-4-0@instalacao"])


def test_o_repositorio_nao_publica_nenhum_fato_caduco() -> None:
    saida = subprocess.run([sys.executable, str(CADUCOS), "--all"], cwd=RAIZ, capture_output=True,
                           text=True, check=False)
    assert saida.returncode == 0, saida.stdout[-600:]


def test_a_descricao_velha_devolvida_ao_control_reprova(tmp_path: Path) -> None:
    (tmp_path / "docs/data").mkdir(parents=True)
    shutil.copy2(RAIZ / "docs/data/caducos.csv", tmp_path / "docs/data/caducos.csv")
    (tmp_path / "packaging/debian").mkdir(parents=True)
    controle = _ler("packaging/debian/control")
    texto = controle.replace("uma janela com nove abas", "GUI GTK3 com 9 abas")
    (tmp_path / "packaging/debian/control").write_text(texto, encoding="utf-8")
    saida = subprocess.run([sys.executable, str(CADUCOS), "--all", "--raiz", str(tmp_path)],
                           capture_output=True, text=True, check=False)
    assert saida.returncode == 1 and "packaging/debian/control" in saida.stdout


def test_o_control_o_spec_e_o_banner_dizem_o_produto_de_hoje() -> None:
    controle = _ler("packaging/debian/control")
    assert "uma janela com nove abas" in controle and "9 abas" not in controle
    assert "example.com" not in controle and "Homepage: https://github.com/" in controle
    spec = _ler("packaging/fedora/hefesto-dualsense4unix.spec")
    assert "a window with nine tabs" in spec and "9-tab" not in spec
    banner = _ler("assets/appimage/entrypoint.sh")
    assert "GUI GTK3" not in banner
    assert "Hefesto-Dualsense4Unix-${HEFESTO_VERSION}-x86_64.flatpak" in banner
    release = _ler(".github/workflows/release.yml")
    assert "Hefesto-Dualsense4Unix-${VERSION}-x86_64.flatpak" in release, "o nome do bundle mudou"


def test_o_pyproject_declara_os_pythons_que_os_pacotes_usam() -> None:
    classes = re.findall(r'"Programming Language :: Python :: (3\.\d+)"', _ler("pyproject.toml"))
    esperadas = [f"3.{n}" for n in range(10, 15)]
    assert classes == esperadas, f"os classificadores deviam ir de 3.10 a 3.14: {classes}"


def test_o_nix_constroi_com_o_lock_e_falha_sem_ele() -> None:
    fluxo = _ler(".github/workflows/nix.yml")
    assert "--no-write-lock-file" not in fluxo
    assert fluxo.count("--no-update-lock-file") == 2
    assert "test -f flake.lock" in fluxo
    lock = RAIZ / "flake.lock"
    if lock.is_file():
        dados = json.loads(lock.read_text(encoding="utf-8"))
        assert dados["nodes"]["nixpkgs"]["locked"]["rev"], "o lock não trava a revisão do nixpkgs"


def _prepare_do_pkgbuild(soma: str, ambiente: str = "") -> subprocess.CompletedProcess[str]:
    script = (f"source packaging/arch/PKGBUILD; sha256sums=({soma}); {ambiente} "
              "error() { echo \"$@\" >&2; }; prepare")
    return subprocess.run(["bash", "-c", script], cwd=RAIZ, capture_output=True, text=True,
                          check=False)


def test_o_pkgbuild_do_repositorio_recusa_rodar_com_skip() -> None:
    recusado = _prepare_do_pkgbuild("'SKIP'")
    assert recusado.returncode != 0 and "PKGBUILD da release" in recusado.stderr
    assert _prepare_do_pkgbuild("'" + "a" * 64 + "'").returncode == 0, "a soma real tem de passar"
    assert _prepare_do_pkgbuild("'SKIP'", "HEFESTO_PKGBUILD_SO_LOCAL=1;").returncode == 0
    assert "HEFESTO_PKGBUILD_SO_LOCAL=1 makepkg" in _ler(".github/workflows/release.yml")


def test_o_readme_do_arch_diz_a_versao_de_hoje_e_manda_usar_o_pkgbuild_da_release() -> None:
    leia = _ler("packaging/arch/README.md")
    for velho in ("v3.4.0", "v4.0+", "GUI GTK3"):
        assert velho not in leia, velho
    assert "pacotes-<versão>" in leia and "recusa" in leia
