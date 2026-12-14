import json
import subprocess
import sys
from importlib import metadata
from pathlib import Path

import pytest

pytest.importorskip("tomllib")

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "lista_do_que_o_produto_usa.py"


def _rodar(tmp_path: Path, trava: str) -> tuple[int, dict]:
    arquivo = tmp_path / "travas.txt"
    arquivo.write_text(trava, encoding="utf-8")
    saida = tmp_path / "fora" / "lista.json"
    feito = subprocess.run(
        [sys.executable, str(SCRIPT), "--trava", str(arquivo), "--saida", str(saida)],
        capture_output=True, text=True, timeout=60, check=False)
    return feito.returncode, json.loads(saida.read_text(encoding="utf-8")) if saida.exists() else {}


def _por_nome(lista: dict) -> dict[str, list[dict]]:
    achados: dict[str, list[dict]] = {}
    for componente in lista["components"]:
        achados.setdefault(componente["name"], []).append(componente)
    return achados


def test_a_dependencia_a_mais_na_trava_aparece_na_lista(tmp_path: Path) -> None:
    rc, lista = _rodar(tmp_path, "rich==15.0.0\n"
                                 "numpy==2.2.6 ; python_full_version < '3.11'\n"
                                 "numpy==2.5.5 ; python_full_version >= '3.11'\n"
                                 "Pacote_De.Mentira==1.2.3\n")
    assert rc == 0
    assert lista["bomFormat"] == "CycloneDX" and lista["specVersion"] == "1.5"
    assert lista["metadata"]["component"]["name"] == "hefesto-dualsense4unix"
    componentes = _por_nome(lista)
    assert sorted(componentes) == ["numpy", "pacote-de-mentira", "rich"]
    assert [c["properties"] for c in componentes["numpy"]] == [
        [{"name": "python:marcador", "value": f"python_full_version {faixa} '3.11'"}] for faixa in ("<", ">=")]
    mentira = componentes["pacote-de-mentira"][0]
    assert mentira["version"] == "1.2.3"
    assert mentira["purl"] == "pkg:pypi/pacote-de-mentira@1.2.3"
    assert "licenses" not in mentira and "properties" not in mentira
    assert len({c["bom-ref"] for c in lista["components"]}) == 4


def test_a_licenca_vem_do_metadado_instalado_na_mesma_versao(tmp_path: Path) -> None:
    versao = metadata.version("packaging")
    rc, lista = _rodar(tmp_path, f"packaging=={versao}\npackaging=={versao}.post999\n")
    assert rc == 0
    instalada, outra = _por_nome(lista)["packaging"]
    assert instalada.get("licenses") and "licenses" not in outra


def test_a_trava_vazia_nao_grava_lista(tmp_path: Path) -> None:
    rc, lista = _rodar(tmp_path, "# nada travado\n")
    assert rc == 2 and lista == {}
