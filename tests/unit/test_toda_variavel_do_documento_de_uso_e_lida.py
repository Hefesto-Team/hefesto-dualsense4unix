"""Toda variável de ambiente que um documento de uso cita é lida pelo produto e vale
(OS-DOCUMENTOS-DE-USO-DIZEM-O-QUE-O-PRODUTO-FAZ-HOJE-01).

O guia dos atalhos contava «hoje são seis» e listava a `POLL_HZ`, que `daemon/main.py` lê, mas
que nunca vale: o único chamador do `run_daemon` (`daemon start`) passa o `--poll-hz`, de padrão
60, e o `or` nunca chega à variável. O texto mandava ajustar uma coisa que não ajustava.

O QUE A RÉGUA CONFERE: cada `HEFESTO_DUALSENSE4UNIX_*` citada em `docs/usage` existe em `src/`
como primeiro argumento de uma leitura do ambiente; a que tem sonda de efeito (a `POLL_HZ`) tem de
chegar ao número que o serviço usa pelo caminho em que ele sobe.

MORDIDAS: cite uma variável inventada no `hotkeys.md` (a primeira reprova); devolva a
`HEFESTO_DUALSENSE4UNIX_POLL_HZ` à lista do `hotkeys.md` (a sonda reprova, porque o CLI passa 60).
"""

from __future__ import annotations

import ast
import pathlib
import re

import pytest
from typer.testing import CliRunner

RAIZ = pathlib.Path(__file__).resolve().parents[2]
USO = RAIZ / "docs" / "usage"
FONTES = RAIZ / "src" / "hefesto_dualsense4unix"
VARIAVEL = re.compile(r"HEFESTO_DUALSENSE4UNIX_[A-Z0-9_]+")
LEITORES = {"getenv", "get", "numero_do_ambiente"}


def _citadas() -> dict[str, list[str]]:
    achadas: dict[str, list[str]] = {}
    for doc in sorted(USO.glob("*.md")):
        for nome in set(VARIAVEL.findall(doc.read_text(encoding="utf-8"))):
            achadas.setdefault(nome, []).append(doc.name)
    return achadas


def _lidas() -> set[str]:
    nomes: set[str] = set()
    for fonte in FONTES.rglob("*.py"):
        try:
            arvore = ast.parse(fonte.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        constantes = {
            alvo.id: no.value.value
            for no in arvore.body
            if isinstance(no, ast.Assign)
            and isinstance(no.value, ast.Constant)
            and isinstance(no.value.value, str)
            for alvo in no.targets
            if isinstance(alvo, ast.Name)
        }
        for no in ast.walk(arvore):
            argumento: ast.expr | None = None
            if isinstance(no, ast.Call) and no.args:
                alvo_da_chamada = no.func
                leitor = (
                    alvo_da_chamada.attr
                    if isinstance(alvo_da_chamada, ast.Attribute)
                    else getattr(alvo_da_chamada, "id", "")
                )
                if leitor in LEITORES:
                    argumento = no.args[0]
            elif isinstance(no, ast.Subscript):
                argumento = no.slice
            valor: object = None
            if isinstance(argumento, ast.Constant):
                valor = argumento.value
            elif isinstance(argumento, ast.Name):
                valor = constantes.get(argumento.id)
            if isinstance(valor, str) and VARIAVEL.fullmatch(valor):
                nomes.add(valor)
    return nomes


def test_toda_variavel_citada_em_docs_usage_e_lida_em_src() -> None:
    lidas = _lidas()
    sem_leitor = {n: docs for n, docs in _citadas().items() if n not in lidas}
    assert not sem_leitor, f"documento de uso cita variável que nada lê: {sem_leitor}"


def _a_poll_hz_chega_ao_servico(monkeypatch: pytest.MonkeyPatch) -> bool:
    from hefesto_dualsense4unix.cli.app import app
    from hefesto_dualsense4unix.daemon import main as principal

    recebido: dict[str, int | None] = {}

    def run_daemon_de_mentira(poll_hz: int | None = None) -> int:
        recebido["poll_hz"] = poll_hz
        return 0

    monkeypatch.setattr(principal, "run_daemon", run_daemon_de_mentira)
    monkeypatch.setenv("HEFESTO_DUALSENSE4UNIX_POLL_HZ", "250")
    resultado = CliRunner().invoke(app, ["daemon", "start"])
    assert resultado.exit_code == 0, resultado.output
    return principal.montar_a_configuracao(recebido["poll_hz"]).poll_hz == 250


SONDAS_DE_EFEITO = {"HEFESTO_DUALSENSE4UNIX_POLL_HZ": _a_poll_hz_chega_ao_servico}


@pytest.mark.parametrize("nome", sorted(SONDAS_DE_EFEITO))
def test_a_variavel_citada_vale_pelo_caminho_em_que_o_servico_sobe(
    nome: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    if nome not in _citadas():
        return
    assert SONDAS_DE_EFEITO[nome](monkeypatch), (
        f"{nome} está citada em docs/usage e o `daemon start` não a deixa valer")
