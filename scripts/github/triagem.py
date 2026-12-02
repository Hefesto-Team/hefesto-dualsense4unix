#!/usr/bin/env python3
"""A triagem das issues: a de formulário sem a saída do `doctor` ganha o rótulo e o comando.

  triagem.py --evento EVENTO.json --repo DONO/NOME             diz o que faria (JSON numa linha)
  triagem.py --evento EVENTO.json --repo DONO/NOME --aplicar   faz, pelo `gh` (o `GH_TOKEN` vem do fluxo)

Quem a chama é `.github/workflows/rotulos.yml`, a cada issue aberta ou editada. A decisão é uma
função pura (`decidir`): o corpo da issue, os seus rótulos e a autoria entram, e sai o que pôr, o
que tirar e se há o que comentar. Quem mantém o repositório (`OWNER`, `MEMBER`, `COLLABORATOR`) e
abre a issue sem o campo do formulário não é relato de fora: não recebe rótulo nem comentário.
"""
from __future__ import annotations

import argparse
import ast
import functools
import importlib.util
import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

PACOTE = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"

CAMPO = "Saída do doctor"
ROTULO = "precisa do doctor"
ROTULOS_QUE_PEDEM = ("bug", "jogo ou emulador")
AUTORIAS_DE_CASA = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})
SEM_RESPOSTA = {"", "_no response_", "n/a", "na", "nada", "-"}
MINIMO_DE_LETRAS = 20
COMENTARIO = (
    "Obrigado pelo relato. Para a gente conseguir repetir o problema, falta a saída do comando abaixo. "
    "Rode no terminal, edite a issue e cole o resultado no campo «Saída do doctor»:\n\n"
    "```\nhefesto-dualsense4unix doctor --para-colar\n```\n"
)
COMENTARIO_DO_ENDERECO = (
    "Obrigado pelo relato. A saída colada no campo «Saída do doctor» traz o endereço inteiro de um "
    "controle ou do adaptador, e a issue é pública. Rode o comando abaixo no terminal, edite a issue "
    "e troque o campo pelo resultado, que sai sem endereço e sem o nome da sua conta:\n\n"
    "```\nhefesto-dualsense4unix doctor --para-colar\n```\n"
)


def _constante(arquivo: Path, nome: str) -> Any:
    for no in ast.parse(arquivo.read_text(encoding="utf-8")).body:
        if isinstance(no, ast.Assign) and any(
            isinstance(alvo, ast.Name) and alvo.id == nome for alvo in no.targets
        ):
            return ast.literal_eval(no.value)
    raise LookupError(f"{nome} não está em {arquivo}")


def _modulo_da_biblioteca_padrao(caminho: Path) -> Any:
    spec = importlib.util.spec_from_file_location(f"{caminho.stem}_da_triagem", caminho)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


@functools.cache
def _mascarador() -> Callable[[str], str]:
    """A máscara da casa (`core/formas_do_endereco.py`), lida do arquivo, só com a biblioteca padrão.

    O fluxo roda `python3` puro, sem as dependências do produto: o módulo da máscara e o dono do
    prefixo do controle virtual (`core/numeros_da_sony.py`) importam só a biblioteca padrão, e o
    bit do MAC derivado, que a máscara leria do `uhid_gamepad` (e com ele o produto inteiro), vem
    da constante do arquivo.
    """
    modulo = _modulo_da_biblioteca_padrao(PACOTE / "core" / "formas_do_endereco.py")
    sony = _modulo_da_biblioteca_padrao(PACOTE / "core" / "numeros_da_sony.py")
    primeiro, segundo = sony.PREFIXO_DO_MAC_DO_PAD.lower().split(":")
    bit = _constante(PACOTE / "integrations" / "uhid_gamepad.py", "_VPAD_MAC_BIT_DERIVADO")
    modulo.__dict__["_o_virtual"] = lambda: ((primeiro, segundo), bit)
    return modulo.mascarar  # type: ignore[no-any-return]


def saida_do_campo(corpo: str) -> str | None:
    """O que a pessoa escreveu no campo do `doctor` (None quando o corpo não tem o campo)."""
    achou = re.search(
        rf"^### {re.escape(CAMPO)}[ \t]*\n(.*?)(?=^### |\Z)", corpo or "", re.DOTALL | re.MULTILINE)
    if achou is None:
        return None
    texto = re.sub(r"^```\w*\n?|\n?```\s*$", "", achou.group(1).strip())
    return texto.strip()


def tem_endereco_inteiro(texto: str) -> bool:
    """Há identidade de aparelho à mostra, em qualquer das formas que a máscara da casa conhece."""
    return _mascarador()(texto) != texto


def decidir(corpo: str, rotulos: list[str], acao: str, autoria: str = "") -> dict[str, Any]:
    """O que fazer com a issue: `adicionar`, `remover` e `comentar` (só ao abrir).

    `autoria` é a `author_association` do evento. Quem mantém o repositório e não preencheu o
    campo do formulário não relata de fora: nada se pede.

    O campo com endereço de controle inteiro também ganha o rótulo, e `endereco` pede o comentário
    que manda editar a issue com a saída de `--para-colar`.
    """
    pede = any(r in rotulos for r in ROTULOS_QUE_PEDEM) or saida_do_campo(corpo) is not None
    if autoria.upper() in AUTORIAS_DE_CASA and saida_do_campo(corpo) is None:
        pede = False
    if not pede:
        return {"adicionar": [], "remover": [], "comentar": False}
    saida = saida_do_campo(corpo)
    falta = saida is None or saida.lower() in SEM_RESPOSTA or len(saida) < MINIMO_DE_LETRAS
    if falta and ROTULO not in rotulos:
        return {"adicionar": [ROTULO], "remover": [], "comentar": acao == "opened"}
    if falta:
        return {"adicionar": [], "remover": [], "comentar": False}
    if saida is not None and tem_endereco_inteiro(saida):
        if ROTULO in rotulos:
            return {"adicionar": [], "remover": [], "comentar": False}
        return {"adicionar": [ROTULO], "remover": [], "comentar": True, "endereco": True}
    if ROTULO in rotulos:
        return {"adicionar": [], "remover": [ROTULO], "comentar": False}
    return {"adicionar": [], "remover": [], "comentar": False}


def _gh(*args: str) -> None:
    subprocess.run(["gh", *args], check=True)


def principal(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    ap.add_argument("--evento", type=Path, required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--aplicar", action="store_true")
    a = ap.parse_args(argv)
    evento = json.loads(a.evento.read_text(encoding="utf-8"))
    issue = evento["issue"]
    if "pull_request" in issue:
        print("triagem: é um PR, não uma issue; nada a fazer")
        return 0
    rotulos = [x["name"] for x in issue.get("labels", [])]
    d = decidir(
        issue.get("body") or "", rotulos, evento.get("action", ""),
        issue.get("author_association") or "",
    )
    print(json.dumps(d, ensure_ascii=False))
    if not a.aplicar:
        return 0
    numero = str(issue["number"])
    for r in d["adicionar"]:
        _gh("issue", "edit", numero, "--repo", a.repo, "--add-label", r)
    for r in d["remover"]:
        _gh("issue", "edit", numero, "--repo", a.repo, "--remove-label", r)
    if d["comentar"]:
        _gh(
            "issue", "comment", numero, "--repo", a.repo, "--body",
            COMENTARIO_DO_ENDERECO if d.get("endereco") else COMENTARIO,
        )
    return 0


if __name__ == "__main__":
    sys.exit(principal())
