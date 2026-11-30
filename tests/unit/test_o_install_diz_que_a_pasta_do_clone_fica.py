"""O fim do install diz que a pasta do clone fica; o desinstalador mora fora do clone.

O install nativo mora no clone. O fim do install diz isso, e o `hefesto-desinstalar` gravado fora
do clone repassa os argumentos ao `uninstall.sh` ou, sem a pasta, diz como desfazer. MORDIDAS (a
rodar em 30/11): tirar `gravar_o_desinstalador` do passo 5 reprova o caso da raiz apagada; trocar
a frase da pasta no bloco final reprova a régua do texto; tirar o link da remoção reprova o
uninstall.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
INSTALL = (RAIZ / "install.sh").read_text(encoding="utf-8")
UNINSTALL = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")


def _bloco_final() -> str:
    marca = INSTALL.index(" Hefesto - DualSense4Unix instalado\\n'\nprintf '─")
    inicio = INSTALL.rindex("\nprintf '\\n'\n", 0, marca) + 1
    return INSTALL[inicio:INSTALL.index("\nAPP_ID_FLATPAK_ANTIGO", inicio)]


def _funcao_do_install(nome: str) -> str:
    inicio = INSTALL.index(f"{nome}() {{")
    return INSTALL[inicio:INSTALL.index("\n}\n", inicio) + 3]


def test_o_fim_do_install_diz_que_a_pasta_fica_e_mostra_o_desinstalador() -> None:
    bloco = _bloco_final()
    assert "é o Hefesto instalado: não a apague nem a mova" in bloco
    assert '"$(_comando_a_digitar hefesto-desinstalar)"' in bloco
    assert "./uninstall.sh" not in bloco


def test_nenhuma_linha_de_saida_do_install_manda_rodar_o_uninstall_relativo() -> None:
    """O corpo do desinstalador fica fora: é a fala dele, de dentro do clone novo."""
    corpo = INSTALL[INSTALL.index("cat <<'CORPO'\n"):INSTALL.index("\nCORPO\n")]
    relativas = [
        linha.strip() for linha in INSTALL.replace(corpo, "").splitlines()
        if "printf" in linha and re.search(r"(?<![\w/}])\./uninstall\.sh", linha)
    ]
    assert relativas == []


def _gravar(tmp_path: Path, raiz: Path) -> tuple[Path, Path]:
    casa = tmp_path / "casa"
    (casa / ".local/bin").mkdir(parents=True)
    roteiro = "\n".join([
        "set -euo pipefail",
        f"BIN_DIR='{casa}/.local/bin'",
        f"ROOT_DIR='{raiz}'",
        'readonly DESINSTALADOR_TARGET="${HOME}/.local/share/hefesto-dualsense4unix/bin/'
        'hefesto-desinstalar"',
        _funcao_do_install("gravar_o_desinstalador"),
        "gravar_o_desinstalador",
    ])
    feito = subprocess.run(["bash", "-c", roteiro], capture_output=True, text=True, timeout=30,
                           check=False, env={"PATH": "/usr/bin:/bin", "HOME": str(casa)})
    assert feito.returncode == 0, feito
    alvo = casa / ".local/share/hefesto-dualsense4unix/bin/hefesto-desinstalar"
    return alvo, casa / ".local/bin/hefesto-desinstalar"


def _raiz_de_mentira(tmp_path: Path) -> Path:
    raiz = tmp_path / "clone do hefesto"
    raiz.mkdir()
    script = raiz / "uninstall.sh"
    script.write_text('#!/usr/bin/env bash\nprintf "UNINSTALL %s\\n" "$*"\n', encoding="utf-8")
    script.chmod(0o755)
    return raiz


def test_o_desinstalador_gravado_repassa_os_argumentos_intactos(tmp_path: Path) -> None:
    alvo, link = _gravar(tmp_path, _raiz_de_mentira(tmp_path))
    assert alvo.is_file() and os.access(alvo, os.X_OK)
    assert link.is_symlink() and link.resolve() == alvo.resolve()
    feito = subprocess.run([str(link), "--dry-run", "--keep-steam-input"], capture_output=True,
                           text=True, timeout=30, check=False)
    assert feito.returncode == 0, feito
    assert feito.stdout == "UNINSTALL --dry-run --keep-steam-input\n"


def test_com_a_pasta_apagada_ele_diz_como_desfazer_e_nao_toca_em_nada(tmp_path: Path) -> None:
    raiz = _raiz_de_mentira(tmp_path)
    alvo, link = _gravar(tmp_path, raiz)
    (raiz / "uninstall.sh").unlink()
    raiz.rmdir()
    casa = tmp_path / "casa"
    antes = sorted(str(p) for p in casa.rglob("*"))
    feito = subprocess.run([str(link), "--dry-run"], capture_output=True, text=True, timeout=30,
                           check=False, env={"PATH": "/usr/bin:/bin", "HOME": str(casa)})
    assert feito.returncode != 0
    assert feito.stdout == ""
    assert "git clone" in feito.stderr and "./uninstall.sh" in feito.stderr
    assert str(raiz) in feito.stderr
    assert sorted(str(p) for p in casa.rglob("*")) == antes
    assert alvo.is_file()


def test_o_dry_run_do_install_lista_o_gesto() -> None:
    inicio = INSTALL.index('step "5/11"')
    passo = INSTALL[inicio:INSTALL.index('step "5b"', inicio)]
    assert '_faria "gravar o desinstalador ${DESINSTALADOR_TARGET}' in passo
    assert passo.index("_faria") < passo.index("\ngravar_o_desinstalador\n")


def _trecho_do_uninstall() -> str:
    inicio = UNINSTALL.index('readonly DESINSTALADOR_TARGET="')
    marca = 'rmdir "${HOME}/.local/share/hefesto-dualsense4unix/bin"'
    return UNINSTALL[inicio:UNINSTALL.index("\n", UNINSTALL.index(marca, inicio))]


def _rodar_o_trecho(lar: Path) -> None:
    roteiro = (
        'set -u\n'
        f'case "${{HOME}}" in "{lar}") ;; *) echo "HOME de verdade" >&2; exit 90 ;; esac\n'
        "log() { :; }\n" + _trecho_do_uninstall() + "\n"
    )
    feito = subprocess.run(["bash", "-c", roteiro], capture_output=True, text=True, timeout=30,
                           check=False, env={"HOME": str(lar), "PATH": "/usr/bin:/bin"})
    assert feito.returncode == 0, feito.stderr


def test_o_uninstall_tira_o_desinstalador_e_o_link_dele(tmp_path: Path) -> None:
    alvo, link = _gravar(tmp_path, _raiz_de_mentira(tmp_path))
    lar = tmp_path / "casa"
    assert lar.resolve() != Path(os.path.expanduser("~")).resolve()
    _rodar_o_trecho(lar)
    assert not alvo.exists() and not link.is_symlink() and not link.exists()
    assert not alvo.parent.exists()


def test_o_uninstall_nao_toca_no_arquivo_de_outro_com_o_mesmo_nome(tmp_path: Path) -> None:
    alvo, link = _gravar(tmp_path, _raiz_de_mentira(tmp_path))
    link.unlink()
    link.write_text("de outro\n", encoding="utf-8")
    _rodar_o_trecho(tmp_path / "casa")
    assert link.read_text(encoding="utf-8") == "de outro\n"
    assert not alvo.exists()


def test_as_paginas_de_uso_dizem_que_a_pasta_fica() -> None:
    for caminho in ("README.md", "docs/usage/instalacao.md"):
        texto = " ".join((RAIZ / caminho).read_text(encoding="utf-8").split())
        assert "é o Hefesto instalado" in texto, caminho
        assert "não a apague nem a mova" in texto, caminho
    uso = (RAIZ / "docs/usage/instalacao.md").read_text(encoding="utf-8")
    assert "hefesto-desinstalar" in uso
