"""O script da tela viva do Sistema lê o `.total` das recusas e o estado do dono único."""

from __future__ import annotations

import ast
import pathlib

import pytest

SCRIPT = pathlib.Path("scripts/tela/sistema_viva.py")


def _arvore() -> ast.Module:
    return ast.parse(SCRIPT.read_text(encoding="utf-8"))


def _funcao(nome: str) -> ast.FunctionDef:
    for no in ast.walk(_arvore()):
        if isinstance(no, ast.FunctionDef) and no.name == nome:
            return no
    raise AssertionError(f"{nome} sumiu do script")


def test_a_contagem_das_recusas_da_ponte_e_o_total() -> None:
    """A lista de relato guarda só as últimas 500: `len` para no teto, `.total` conta todas.

    MORDIDA: volte a conta para `len(janela.ponte.recusas)`.
    """
    contas = [
        no for no in ast.walk(_funcao("main"))
        if isinstance(no, ast.Call) and getattr(no.func, "id", None) == "len"
        and any("recusas" in ast.unparse(a) for a in no.args)
    ]
    assert not contas, "o script conta as recusas por `len`, que para no teto do relato"
    lidas = [
        no for no in ast.walk(_funcao("main"))
        if isinstance(no, ast.Attribute) and no.attr == "total"
        and "recusas" in ast.unparse(no.value)
    ]
    assert lidas, "o script não lê o `.total` das recusas da ponte"


def test_o_script_nao_tem_segundo_leitor_do_estado_do_servico() -> None:
    """Só o `daemon_status` do produto cruza a unit com o dono da vez.

    MORDIDA: devolva ao script o `_processo_vivo` e a matriz própria.
    """
    nomes = {
        no.name for no in ast.walk(_arvore()) if isinstance(no, ast.FunctionDef)
    }
    assert not nomes & {"_processo_vivo", "_lugares_do_pid"}, (
        "o script voltou a ler o pid por conta própria")
    chamadas = {
        getattr(c.func, "attr", getattr(c.func, "id", None))
        for c in ast.walk(_funcao("_status_do_daemon")) if isinstance(c, ast.Call)
    }
    assert "daemon_status" in chamadas
    assert "_systemctl" not in chamadas, "o estado do serviço não se pergunta ao systemctl daqui"


@pytest.mark.parametrize("estado", ["iniciando", "mudando", "online_avulso", "offline"])
def test_o_estado_do_script_e_o_que_o_dono_diz(
    estado: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cada estado do dono, inclusive `mudando` (activating/deactivating), chega como está."""
    from hefesto_dualsense4unix.app.actions import daemon_actions

    monkeypatch.setattr(daemon_actions, "daemon_status", lambda: estado)
    espaco: dict[str, object] = {}
    exec(
        compile(ast.Module([_funcao("_status_do_daemon")], []), str(SCRIPT), "exec"), espaco)
    assert espaco["_status_do_daemon"]() == estado  # type: ignore[operator]


def test_o_dono_que_levanta_vira_sem_resposta(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nem deu para perguntar: `None`, e a tela fica com o que tinha."""
    from hefesto_dualsense4unix.app.actions import daemon_actions

    def _levanta() -> str:
        raise OSError("sem systemd")

    monkeypatch.setattr(daemon_actions, "daemon_status", _levanta)
    espaco: dict[str, object] = {}
    exec(
        compile(ast.Module([_funcao("_status_do_daemon")], []), str(SCRIPT), "exec"), espaco)
    assert espaco["_status_do_daemon"]() is None  # type: ignore[operator]
