"""A release não sai com alerta de código de gravidade alta aberto, e o CodeQL lê o JavaScript.

O-CODEQL-VOLTA-A-LER-O-JAVASCRIPT-01. A configuração padrão do GitHub lia só `python` e `actions`;
o `.github/workflows/codeql.yml` lê as três linguagens, aponta o `codeql-config.yml` e roda na tag.
O `guarda-ci` do `release.yml` espera o CodeQL da tag e reprova com alerta alto ou crítico aberto:
o passo é executado de verdade, com um `gh` de mentira que responde como a API (estado, gravidade
e `ref`).

Prova da D-2911-A-RELEASE-NAO-SAI-COM-ALERTA-ALTO-DE-CODIGO-ABERTO.

A MORDIDA: troque no passo os níveis lidos por um que nenhum alerta tem e o teste do alerta aberto
passa a aprovar; volte a regex do `_BLOCO_DE_SCRIPT` a `</script\\s*>` e o teste do fechamento
com atributo reprova; tire o `--exit-status` do `gh run watch` (o `gh` de verdade, sem ele, sai 0
com o run vermelho) e o teste do run vermelho reprova.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[2]
RELEASE = RAIZ / ".github" / "workflows" / "release.yml"
CODEQL = RAIZ / ".github" / "workflows" / "codeql.yml"
CONFIG = RAIZ / ".github" / "codeql" / "codeql-config.yml"

GH_DE_MENTIRA = """#!/usr/bin/env python3
import json, os, re, subprocess, sys
args = sys.argv[1:]
dados = json.load(open(os.environ["GH_DADOS"]))
jq = args[args.index("--jq") + 1] if "--jq" in args else "."
if args[:2] == ["run", "watch"]:
    open(os.environ["GH_LOG"], "a").write("watch " + args[2] + "\\n")
    sys.exit(dados.get("watch_rc", 0) if "--exit-status" in args else 0)
if args[0] != "api":
    sys.exit(2)
if dados.get("api_rc"):
    sys.stderr.write("gh: HTTP 500\\n")
    sys.exit(dados["api_rc"])
url = next(a for a in args[1:] if "/" in a and not a.startswith("-"))
rota, _, consulta = url.partition("?")
param = dict(p.split("=", 1) for p in consulta.split("&") if "=" in p)
if rota.endswith("/actions/workflows/codeql.yml/runs"):
    saida = {"workflow_runs": dados["runs"]}
elif rota.endswith("/code-scanning/alerts"):
    ref = param.get("ref", "refs/heads/main")
    saida = [
        a for a in dados["alertas"]
        if a["state"] == param["state"] and a["ref"] == ref
        and param["severity"] in (a["rule"].get("security_severity_level"), a["rule"]["severity"])
    ]
else:
    sys.exit(3)
resposta = subprocess.run(["jq", "-r", jq], input=json.dumps(saida), capture_output=True, text=True)
sys.stdout.write(resposta.stdout)
sys.exit(resposta.returncode)
"""

TAG = "v9.9.9"


def _alerta(numero: int, estado: str, nivel: str, ref: str = f"refs/tags/{TAG}") -> dict[str, Any]:
    return {
        "number": numero,
        "state": estado,
        "ref": ref,
        "rule": {"id": "js/xss-through-dom", "severity": "error", "security_severity_level": nivel},
        "most_recent_instance": {"location": {"path": "mockup/mapa-das-portas.html"}},
    }


def _passos(fluxo: Path, job: str) -> list[dict[str, Any]]:
    dados = yaml.safe_load(fluxo.read_text(encoding="utf-8"))
    return list(dados["jobs"][job]["steps"])


def _passo_do_guarda() -> dict[str, Any]:
    achados = [
        p for p in _passos(RELEASE, "guarda-ci") if "code-scanning/alerts" in str(p.get("run", ""))
    ]
    assert len(achados) == 1, "o guarda-ci tem de ter UM passo que lê os alertas de código"
    return achados[0]


def _rodar_o_passo(
    tmp_path: Path, passo: dict[str, Any], dados: dict[str, Any]
) -> subprocess.CompletedProcess[str]:
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    gh = bin_ / "gh"
    gh.write_text(GH_DE_MENTIRA, encoding="utf-8")
    gh.chmod(0o755)
    sono = bin_ / "sleep"
    sono.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    sono.chmod(0o755)
    arquivo = tmp_path / "dados.json"
    arquivo.write_text(json.dumps(dados), encoding="utf-8")
    ambiente = {
        "PATH": f"{bin_}:{os.environ['PATH']}",
        "HOME": str(tmp_path),
        "GH_DADOS": str(arquivo),
        "GH_LOG": str(tmp_path / "gh.log"),
        "GH_TOKEN": "x",
        "REPO": "casa/produto",
        "TAG": TAG,
    }
    return subprocess.run(
        ["bash", "-c", str(passo["run"])],
        cwd=RAIZ,
        env=ambiente,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _corrida(alertas: list[dict[str, Any]], **resto: Any) -> dict[str, Any]:
    return {"runs": [{"id": 77, "created_at": "2026-11-29T10:00:00Z"}], "alertas": alertas, **resto}


def test_a_tag_com_alerta_alto_aberto_reprova_e_diz_qual(tmp_path: Path) -> None:
    """Prova da D-2911-A-RELEASE-NAO-SAI-COM-ALERTA-ALTO-DE-CODIGO-ABERTO."""
    r = _rodar_o_passo(tmp_path, _passo_do_guarda(), _corrida([_alerta(41, "open", "high")]))
    assert r.returncode != 0, r.stdout + r.stderr
    assert "#41 js/xss-through-dom mockup/mapa-das-portas.html" in r.stdout


def test_alerta_critico_aberto_tambem_reprova(tmp_path: Path) -> None:
    r = _rodar_o_passo(tmp_path, _passo_do_guarda(), _corrida([_alerta(42, "open", "critical")]))
    assert r.returncode != 0, r.stdout + r.stderr


@pytest.mark.parametrize(
    "alertas",
    [
        [],
        [_alerta(43, "dismissed", "high")],
        [_alerta(44, "fixed", "high")],
        [_alerta(45, "open", "medium")],
        [_alerta(46, "open", "high", ref="refs/heads/main")],
    ],
    ids=["vazio", "dispensado", "corrigido", "so-medio", "alerta-so-da-main"],
)
def test_sem_alerta_alto_aberto_na_tag_passa_depois_de_esperar_o_run(
    tmp_path: Path, alertas: list[dict[str, Any]]
) -> None:
    r = _rodar_o_passo(tmp_path, _passo_do_guarda(), _corrida(alertas))
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "gh.log").read_text(encoding="utf-8") == "watch 77\n"


def test_o_gh_que_falha_reprova_em_vez_de_dizer_sem_alerta(tmp_path: Path) -> None:
    r = _rodar_o_passo(tmp_path, _passo_do_guarda(), _corrida([], api_rc=1))
    assert r.returncode != 0, "sem leitura não há «sem alerta»"


def test_a_tag_sem_run_do_codeql_reprova(tmp_path: Path) -> None:
    r = _rodar_o_passo(tmp_path, _passo_do_guarda(), {"runs": [], "alertas": []})
    assert r.returncode != 0
    assert "Nenhum run do codeql.yml" in r.stdout


def test_o_run_do_codeql_vermelho_reprova(tmp_path: Path) -> None:
    r = _rodar_o_passo(tmp_path, _passo_do_guarda(), _corrida([], watch_rc=1))
    assert r.returncode != 0


def test_o_guarda_pode_ler_os_alertas_e_todo_job_que_entrega_o_espera() -> None:
    dados = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))
    assert dados["jobs"]["guarda-ci"]["permissions"]["security-events"] == "read"
    for job in ("integridade", "github-release", "pypi"):
        assert "guarda-ci" in dados["jobs"][job]["needs"], job


def test_o_codeql_le_as_tres_linguagens_com_o_config_e_na_tag() -> None:
    dados = yaml.safe_load(CODEQL.read_text(encoding="utf-8"))
    gatilho = dados.get("on", dados.get(True))
    assert gatilho["push"]["tags"] == ["v*"] and "workflow_dispatch" in gatilho
    job = dados["jobs"]["varrer"]
    assert sorted(job["strategy"]["matrix"]["linguagem"]) == [
        "actions",
        "javascript-typescript",
        "python",
    ]
    assert job["permissions"]["security-events"] == "write"
    passos = {p["uses"].split("@")[0]: p for p in job["steps"]}
    assert (
        passos["github/codeql-action/init"]["with"]["config-file"]
        == "./.github/codeql/codeql-config.yml"
    )
    assert (
        passos["github/codeql-action/analyze"]["with"]["category"]
        == "/language:${{ matrix.linguagem }}"
    )
    assert all(re.search(r"@[0-9a-f]{40}$", p["uses"]) for p in job["steps"]), (
        "as actions andam por SHA"
    )


def test_o_config_ignora_as_copias_congeladas() -> None:
    """O config ignora só as cópias congeladas que existem; a pasta que sai do mockup sai dali."""
    ignorados = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))["paths-ignore"]
    assert "docs/research/**" in ignorados
    assert ("mockup/congelados/**" in ignorados) == (RAIZ / "mockup" / "congelados").is_dir()


def test_a_regua_de_prosa_fecha_o_script_que_tem_atributo_na_tag_de_fechamento() -> None:
    sys.path.insert(0, str(RAIZ / "scripts"))
    try:
        import prosa_do_codigo
    finally:
        sys.path.remove(str(RAIZ / "scripts"))
    for tag in ("script", "style"):
        html = f"<{tag}>\n// c1\nx=1;</{tag} foo>\n<p>fora</p>"
        bloco = getattr(prosa_do_codigo, f"_BLOCO_DE_{'SCRIPT' if tag == 'script' else 'ESTILO'}")
        achou = bloco.search(html)
        assert achou is not None and achou.group(3) == f"</{tag} foo>", tag
    limpo = prosa_do_codigo.sem_comentario("<script>\n// c1\nx=1;</script foo>\n", ".html")
    assert "c1" not in limpo
