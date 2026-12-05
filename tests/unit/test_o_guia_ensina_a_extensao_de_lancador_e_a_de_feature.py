"""O-GUIA-ENSINA-A-EXTENSAO-DE-LANCADOR-E-A-DE-FEATURE-01 (a parte de 03/12/2026).

O ``mod novo --tipo lancador`` cria a extensão de lançador que passa no ``mod validar`` (que agora
confere o bloco ``lancador`` como o instalador) e cujo teste do leitor passa na pasta nova. O
contrato da porta abre com o índice dos campos do manifesto: cada campo do ``Manifesto`` tem uma
linha e o ponteiro para uma seção que existe, e o ``estilos`` tem a seção dele.

MORDIDAS (md5 conferido): tirar uma linha do índice reprova (05/12/2026); tirar o ``--tipo``
reprova e o ``validar`` sem a conferência do bloco ``lancador`` deixa passar o rótulo vazio
(04/12/2026).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from typer.testing import CliRunner

from hefesto_dualsense4unix.cli.cmd_mod import app
from hefesto_dualsense4unix.mods.manifesto import Manifesto

RAIZ = Path(__file__).resolve().parents[2]
CONTRATO = RAIZ / "docs" / "protocol" / "porta-das-modificacoes.md"
TITULO_DO_INDICE = "## Os campos do manifesto"
_LINHA = re.compile(r"^\| `([a-z_]+)` \| [^|]+ \| «([^»]+)» \|$")


def _rodar(*args: str) -> Any:
    return CliRunner().invoke(app, list(args))


def _de_lancador(tmp_path: Path) -> Path:
    pasta = tmp_path / "hefesto-mod-meu-emulador"
    resultado = _rodar("novo", "meu-emulador", "--tipo", "lancador", "--em", str(pasta))
    assert resultado.exit_code == 0, resultado.output
    return pasta


def test_o_novo_de_lancador_passa_no_validar_e_diz_o_que_pede(tmp_path: Path) -> None:
    pasta = _de_lancador(tmp_path)
    for arquivo in ("hefesto-mod.json", "leitor.py", "testes/test_leitor.py", "hefesto_mod.py",
                    "README.md", "LICENSE", "pytest.ini"):
        assert (pasta / arquivo).is_file(), arquivo
        assert "{{" not in (pasta / arquivo).read_text(encoding="utf-8"), arquivo
    lancador = json.loads((pasta / "hefesto-mod.json").read_text(encoding="utf-8"))["lancador"]
    assert lancador["janelas"] and lancador["titulo_do_jogo"]
    resultado = _rodar("validar", str(pasta))
    assert resultado.exit_code == 0, resultado.output
    assert "lancador" in resultado.output


def test_o_validar_confere_o_bloco_do_lancador_como_o_instalador(tmp_path: Path) -> None:
    pasta = _de_lancador(tmp_path)
    bruto = json.loads((pasta / "hefesto-mod.json").read_text(encoding="utf-8"))
    bruto["lancador"]["rotulo"] = ""  # (noqa-acento)
    (pasta / "hefesto-mod.json").write_text(json.dumps(bruto), encoding="utf-8")
    resultado = _rodar("validar", str(pasta))
    assert resultado.exit_code == 1, resultado.output
    assert "rotulo" in resultado.output  # (noqa-acento)


def test_o_tipo_que_nao_existe_recusa_e_nada_e_escrito(tmp_path: Path) -> None:
    pasta = tmp_path / "x"
    resultado = _rodar("novo", "x", "--tipo", "tema", "--em", str(pasta))
    assert resultado.exit_code == 1 and not pasta.exists()


def test_o_teste_do_leitor_que_o_molde_traz_passa_na_pasta_nova(tmp_path: Path) -> None:
    pasta = _de_lancador(tmp_path)
    feito = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-c",
         str(pasta / "pytest.ini"), "--rootdir", str(pasta)],
        cwd=pasta, capture_output=True, text=True, timeout=120,
        env={"PATH": os.environ.get("PATH", ""), "PYTHONPATH": "",
             "TMPDIR": os.environ.get("TMPDIR", "/tmp")})
    assert feito.returncode == 0, feito.stdout + feito.stderr


def _indice() -> dict[str, str]:
    texto = CONTRATO.read_text(encoding="utf-8")
    assert TITULO_DO_INDICE in texto, "o contrato não abre com o índice dos campos"
    trecho = texto.split(TITULO_DO_INDICE, 1)[1].split("\n## ", 1)[0]
    return {achado.group(1): achado.group(2)
            for linha in trecho.splitlines() if (achado := _LINHA.match(linha))}


def test_todo_campo_do_manifesto_esta_no_indice_e_aponta_para_uma_secao() -> None:
    indice = _indice()
    assert set(indice) == set(Manifesto.model_fields), (
        f"fora do índice: {sorted(set(Manifesto.model_fields) - set(indice))}; "
        f"no índice sem campo: {sorted(set(indice) - set(Manifesto.model_fields))}")
    titulos = {linha.lstrip("#").strip() for linha in
               CONTRATO.read_text(encoding="utf-8").splitlines() if linha.startswith("#")}
    sem_secao = {campo: secao for campo, secao in indice.items() if secao not in titulos}
    assert not sem_secao, f"o ponteiro não é uma seção do contrato: {sem_secao}"


def test_os_estilos_tem_a_secao_deles() -> None:
    assert _indice()["estilos"] == "Os estilos que a extensão pede"
