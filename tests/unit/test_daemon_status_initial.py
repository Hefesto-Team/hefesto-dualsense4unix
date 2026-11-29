"""O localizador dos arquivos do repositório da aba Sistema (BUG-GUI-REPO-ROOT-OFFBYONE-01)."""
from __future__ import annotations

from hefesto_dualsense4unix.app.actions import daemon_actions


def test_find_repo_file_resolve_raiz_do_repo() -> None:
    """BUG-GUI-REPO-ROOT-OFFBYONE-01 (H3 da auditoria): find_repo_file achava a raiz errada."""
    found = daemon_actions.find_repo_file("scripts/install_snd_quirk.sh")
    assert found is not None, "não resolveu — find_repo_file quebrado (parents errado)"
    assert found.name == "install_snd_quirk.sh"
    assert found.is_file()
    assert daemon_actions.find_repo_file("run.sh") is not None
