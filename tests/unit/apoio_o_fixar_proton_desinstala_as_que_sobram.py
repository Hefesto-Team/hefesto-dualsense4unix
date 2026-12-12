from __future__ import annotations

import sys
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import proton_pin as pp

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

PINO = "GE-Proton11-7-x86_64"


def _vdf(mapeamento: dict[str, str]) -> str:
    linhas = [
        '"InstallConfigStore"', "{", '\t"Software"', "\t{", '\t\t"Valve"',
        "\t\t{", '\t\t\t"Steam"', "\t\t\t{", '\t\t\t\t"CompatToolMapping"',
        "\t\t\t\t{",
    ]
    for app, nome in mapeamento.items():
        linhas += [
            f'\t\t\t\t\t"{app}"', "\t\t\t\t\t{",
            f'\t\t\t\t\t\t"name"\t\t"{nome}"',
            '\t\t\t\t\t\t"config"\t\t""',
            '\t\t\t\t\t\t"priority"\t\t"250"',
            "\t\t\t\t\t}",
        ]
    linhas += ["\t\t\t\t}", "\t\t\t}", "\t\t}", "\t}", "}"]
    return "\n".join(linhas) + "\n"


def _ferramenta(compat: Path, pasta: str, nome: str | None = None) -> Path:
    alvo = compat / pasta
    alvo.mkdir(parents=True)
    interno = nome or pasta
    (alvo / "compatibilitytool.vdf").write_text(
        '"compatibilitytools"\n{\n  "compat_tools"\n  {\n'
        f'    "{interno}" // Internal name of this tool\n    {{\n'
        '      "install_path" "."\n      "display_name" "x"\n    }\n  }\n}\n',
        encoding="utf-8")
    (alvo / "proton").write_bytes(b"x" * 1000)
    (alvo / "version").write_text("1 x\n", encoding="utf-8")
    (alvo / pp.MANIFEST_BASENAME).write_text(
        '{"installed_by": "hefesto-dualsense4unix"}', encoding="utf-8")
    return alvo


@pytest.fixture
def steam(tmp_path: Path) -> Path:
    casa = tmp_path / "casa"
    raiz = casa / ".steam" / "steam"
    (raiz / "config").mkdir(parents=True)
    (raiz / "steamapps").mkdir()
    compat = raiz / "compatibilitytools.d"
    for pasta in ("GE-Proton10-34", "GE-Proton11-1", "GE-Proton11-3",
                  "GE-Proton11-6-x86_64", PINO):
        _ferramenta(compat, pasta)
    return casa


def _mapa(casa: Path, mapeamento: dict[str, str]) -> None:
    (casa / ".steam" / "steam" / "config" / "config.vdf").write_text(
        _vdf(mapeamento), encoding="utf-8")


def _nomes(sobras: list[pp.VersaoQueSobra]) -> set[str]:
    return {s.pasta.name for s in sobras}


