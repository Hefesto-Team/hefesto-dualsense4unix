"""TELA-DO-USUARIO-02 — nenhum instrumento de `scripts/` abre janela na tela do usuário."""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SCRIPTS = RAIZ / "scripts"

_CHAMA_A_GUARDA = re.compile(r"^garantir_tela_de_mentira\(", re.M)

JANELAS_DO_PRODUTO = {"scripts/partida_que_falhou.py": "run.sh"}

def _abre_janela_no_codigo(caminho: Path) -> bool:
    try:
        arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError):
        return False
    for no in ast.walk(arvore):
        if isinstance(no, ast.Expr) and isinstance(no.value, ast.Constant):
            continue
        if isinstance(no, ast.Attribute):
            alvo = f"{getattr(no.value, 'id', '')}.{no.attr}"
            if alvo in {"Gtk.Window", "Gtk.main", "WebKit2.WebView"}:
                return True
    return False


def _instrumentos_que_abrem_janela() -> list[Path]:
    achados = []
    for p in sorted(SCRIPTS.rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        if str(p.relative_to(RAIZ)) in JANELAS_DO_PRODUTO:
            continue
        if _abre_janela_no_codigo(p):
            achados.append(p)
    return achados


def test_a_regua_acha_instrumentos_para_medir() -> None:
    """Régua que não acha nada dá verde sobre o vazio."""
    achados = _instrumentos_que_abrem_janela()
    assert len(achados) >= 15, (
        f"só {len(achados)} instrumentos casaram — a busca quebrou, e uma "
        "régua que não acha ninguém passa sempre."
    )


def test_todo_instrumento_que_abre_janela_chama_a_guarda() -> None:
    """A METADE QUE IMPORTA — e a metade cobre o script que ainda não existe."""
    sem_guarda = [
        p.relative_to(RAIZ)
        for p in _instrumentos_que_abrem_janela()
        if not _CHAMA_A_GUARDA.search(p.read_text(encoding="utf-8"))
    ]
    assert not sem_guarda, (
        "estes instrumentos abrem `Gtk.Window` e não chamam a guarda — a "
        "janela deles nasce na tela de quem usa:\n  "
        + "\n  ".join(str(p) for p in sem_guarda)
        + "\n\nPonha no topo, antes do `import gi`:\n"
        "    from hefesto_dualsense4unix.utils.tela_de_mentira import (\n"
        "        garantir_tela_de_mentira,\n    )\n"
        "    garantir_tela_de_mentira()"
    )


def test_a_guarda_desvia_e_se_anuncia() -> None:
    """A guarda age, e DIZ que agiu — um 1x1 inexplicado vira diagnóstico errado."""
    from hefesto_dualsense4unix.utils import tela_de_mentira as tm

    fonte = Path(tm.__file__ or "").read_text(encoding="utf-8")
    assert "HEFESTO_NA_TELA" in fonte, "sem escape declarado, alguém força na marra"
    assert "file=sys.stderr" in fonte, "o desvio tem de se anunciar"
    assert "pkill" not in fonte, "matar por padrão é proibido nesta casa"
    assert "proc.terminate()" in fonte and "proc.kill()" in fonte


def test_a_guarda_e_idempotente_e_nao_mexe_em_sessao_ja_headless() -> None:
    """Chamar duas vezes não sobe duas telas; sem sessão viva, não faz nada."""
    from hefesto_dualsense4unix.utils import tela_de_mentira as tm

    antes_display = os.environ.get("DISPLAY")
    primeira = tm.garantir_tela_de_mentira(anunciar=False)
    segunda = tm.garantir_tela_de_mentira(anunciar=False)
    assert primeira == segunda
    assert os.environ.get("DISPLAY") == antes_display


def test_a_janela_do_produto_em_scripts_abre_mesmo_e_o_produto_a_chama() -> None:
    """A janela da partida que falhou é do produto e só o `run.sh` a chama."""
    for caminho, quem_chama in JANELAS_DO_PRODUTO.items():
        alvo = RAIZ / caminho
        assert _abre_janela_no_codigo(alvo), f"{caminho} não abre janela: saia da lista"
        assert not _CHAMA_A_GUARDA.search(alvo.read_text(encoding="utf-8")), (
            f"{caminho} é a janela que a pessoa vê; a guarda a esconderia")
        assert caminho in (RAIZ / quem_chama).read_text(encoding="utf-8"), (
            f"{quem_chama} não chama {caminho}: a exceção virou brecha")
