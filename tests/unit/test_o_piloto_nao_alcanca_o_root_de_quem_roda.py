"""O piloto de tela nunca alcança o root de quem roda: o sudo e o ajudante são de mentira.

O-PILOTO-DE-TELA-NAO-LE-A-MAQUINA-NEM-ALCANCA-O-SUDO-01 (29/11/2026). A conferência que a janela
de atualizações dispara (`atualizador.conferir(rede=True)`) chamava `sudo -n atualizador-raiz ...`
seis vezes no lar de mentira, com o ajudante da máquina (`/usr/local/lib/...`): o diário do sudo de
quem roda mostrava as consultas. O piloto passa a declarar, antes de abrir a janela, um `sudo` e um
ajudante que recusam e anotam, e a foto não muda com o install da máquina. O roteiro de tela
guarda o mesmo no `bin/` próprio (`docs/process`, ignorado pelo git).
"""

from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
VIVO = INTERFACE / "hefesto_vivo.py"

_DECLARADO = r"""
import os, subprocess, sys
sys.path.insert(0, sys.argv[1])
import hefesto_vivo as hv
pasta = hv.declarar_a_raiz_de_mentira()
print("PASTA", pasta)
print("AJUDANTE", os.environ["HEFESTO_AJUDANTE"])
volta = subprocess.run(["sudo", "-n", "-l", os.environ["HEFESTO_AJUDANTE"], "apt-lista"],
                       capture_output=True, text=True, check=False)
print("SUDO-RC", volta.returncode, volta.stderr.strip())
from hefesto_dualsense4unix.app.actions import pecas_do_atualizador as pecas
print("PECAS-AJUDANTE", pecas.AJUDANTE)
try:
    pecas._raiz("apt-lista")
except Exception as erro:
    print("RAIZ", type(erro).__name__, erro)
log = open(os.environ["HEFESTO_RAIZ_DE_MENTIRA_LOG"], encoding="utf-8").read()
print("LOG", log.replace(chr(10), " | "))
"""

_ALCANCADO = r"""
import sys
sys.path.insert(0, sys.argv[1])
import hefesto_vivo as hv
try:
    hv.declarar_a_raiz_de_mentira(achar=lambda _nome: "/opt/da-maquina/sudo")
except SystemExit as fim:
    print("SAIU", fim.code)
else:
    print("SUBIU")
"""


_RELATADO = r"""
import os, subprocess, sys
sys.path.insert(0, sys.argv[1])
import hefesto_vivo as hv
pasta = hv.declarar_a_raiz_de_mentira()
subprocess.run(["sudo", "-n", "/x/atualizador-raiz", "apt-lista"], capture_output=True, check=False)
hv._relatar_a_raiz_recusada(pasta)
print("PASTA-SOME", not pasta.exists())
"""


_PELO_MAIN = r"""
import os, sys
sys.path.insert(0, sys.argv[1])
import hefesto_vivo as hv
def _piloto(_args):
    primeira = os.environ["PATH"].split(os.pathsep)[0]
    print("PATH-DE-MENTIRA", os.path.basename(primeira).startswith("hv-raiz-"))
    print("AJUDANTE", os.environ.get("HEFESTO_AJUDANTE", "-"))
    raise SystemExit(0)
hv.Piloto = _piloto
sys.argv = ["hefesto_vivo", "--sem-ondas", *sys.argv[2:]]
hv.main()
"""


def _sob_xvfb(codigo: str, *argumentos: str, na_tela: str | None = None) -> str:
    lar = Path(tempfile.mkdtemp(prefix="vr-"))
    try:
        ambiente = {**os.environ, "HOME": str(lar), "TMPDIR": str(lar),
                    "PYTHONPATH": str(RAIZ / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
        ambiente.pop("HEFESTO_AJUDANTE", None)
        ambiente.pop("HEFESTO_NA_TELA", None)
        if na_tela is not None:
            ambiente["HEFESTO_NA_TELA"] = na_tela
        proc = subprocess.run(
            ["xvfb-run", "-a", sys.executable, "-c", codigo, *argumentos],
            env=ambiente, capture_output=True, text=True, timeout=180, check=False)
    finally:
        shutil.rmtree(lar, ignore_errors=True)
    return proc.stdout + proc.stderr


def _linha(saida: str, chave: str) -> str:
    return next((x for x in saida.splitlines() if x.startswith(chave + " ")), "")


def test_o_sudo_e_o_ajudante_do_piloto_recusam_e_anotam() -> None:
    """MORDIDA: tirar a pasta de mentira da frente do `PATH` em `declarar_a_raiz_de_mentira` —
    o `sudo` do teste é o da máquina e o rc deixa de ser 1 com a frase do dublê."""
    saida = _sob_xvfb(_DECLARADO, str(INTERFACE))
    assert "SUDO-RC 1 sudo: a password is required" in saida, saida[-1500:]
    pasta = _linha(saida, "PASTA").split(" ", 1)[1]
    assert _linha(saida, "AJUDANTE") == f"AJUDANTE {pasta}/atualizador-raiz", saida[-1500:]
    assert "sudo -n -l" in _linha(saida, "LOG"), saida[-1500:]


def test_o_atualizador_pergunta_ao_ajudante_de_mentira_e_nao_ao_da_maquina() -> None:
    """MORDIDA: voltar o `AJUDANTE` do `pecas_do_atualizador` para o caminho fixo do install — o
    atualizador consulta o ajudante da máquina e a foto muda com o install da máquina."""
    saida = _sob_xvfb(_DECLARADO, str(INTERFACE))
    pasta = _linha(saida, "PASTA").split(" ", 1)[1]
    esperado = f"PECAS-AJUDANTE {pasta}/atualizador-raiz"
    assert _linha(saida, "PECAS-AJUDANTE") == esperado, saida[-1500:]
    assert _linha(saida, "RAIZ").startswith("RAIZ RaizSaiuError"), saida[-1500:]
    assert f"sudo -n {pasta}/atualizador-raiz apt-lista" in _linha(saida, "LOG"), saida[-1500:]


def test_o_piloto_recusa_subir_com_o_sudo_da_maquina_ao_alcance() -> None:
    """MORDIDA: tirar a conferência do `achar("sudo")` ao fim de `declarar_a_raiz_de_mentira` — o
    piloto sobe com o `sudo` que o `PATH` achar."""
    saida = _sob_xvfb(_ALCANCADO, str(INTERFACE))
    assert "SUBIU" not in saida, saida[-1500:]
    assert "SAIU GUARDA: o sudo é /opt/da-maquina/sudo, não o de mentira" in saida, saida[-1500:]


def test_o_main_declara_a_raiz_de_mentira_antes_de_criar_o_piloto() -> None:
    """MORDIDA: tirar a chamada do `main()` — a janela abre com o root de quem roda ao alcance."""
    arvore = ast.parse(VIVO.read_text(encoding="utf-8"))
    main = next(n for n in arvore.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    declara = [n.lineno for n in ast.walk(main) if isinstance(n, ast.Call)
               and getattr(n.func, "id", "") == "declarar_a_raiz_de_mentira"]
    cria = [n.lineno for n in ast.walk(main) if isinstance(n, ast.Call)
            and getattr(n.func, "id", "") == "Piloto"]
    assert declara and cria and min(declara) < min(cria), (declara, cria)


def test_o_piloto_relata_as_consultas_recusadas_e_some_com_a_pasta() -> None:
    """MORDIDA: tirar o `print` de `_relatar_a_raiz_recusada` — o piloto cala as consultas de root
    que o produto fez, e quem roda a foto não sabe que houve."""
    saida = _sob_xvfb(_RELATADO, str(INTERFACE))
    esperado = "[raiz de mentira] 1 chamada(s) recusada(s): sudo -n /x/atualizador-raiz apt-lista"
    assert esperado in saida, saida[-1500:]
    assert "PASTA-SOME True" in saida, saida[-1500:]


def test_a_janela_de_quem_usa_guarda_o_sudo_e_o_ajudante_do_install() -> None:
    """A janela que `abrir.entrada` manda à tela (`HEFESTO_NA_TELA=1`, sem `--oculta`) passa pelo
    mesmo `main()` e segue com o `sudo` do sistema e o ajudante do install; senão o Atualizar e o
    install lançado pela janela herdariam o dublê que recusa. MORDIDA: declarar sem a pergunta de
    `o_piloto_e_o_instrumento` — a janela de quem usa sobe com o `sudo` de mentira."""
    saida = _sob_xvfb(_PELO_MAIN, str(INTERFACE), na_tela="1")
    assert _linha(saida, "PATH-DE-MENTIRA") == "PATH-DE-MENTIRA False", saida[-1500:]
    assert _linha(saida, "AJUDANTE") == "AJUDANTE -", saida[-1500:]


def test_o_piloto_oculto_ou_fora_da_tela_declara_a_raiz_de_mentira_pelo_main() -> None:
    """O instrumento (o `--oculta`, ou o piloto sem `HEFESTO_NA_TELA=1`, que a guarda leva à tela de
    mentira) sobe pelo `main()` com o `sudo` e o ajudante de mentira. MORDIDA: devolver falso em
    `o_piloto_e_o_instrumento` — o piloto oculto alcança o root de quem roda."""
    for na_tela, extra in (("1", ("--oculta",)), (None, ())):
        saida = _sob_xvfb(_PELO_MAIN, str(INTERFACE), *extra, na_tela=na_tela)
        assert _linha(saida, "PATH-DE-MENTIRA") == "PATH-DE-MENTIRA True", (na_tela, saida[-1500:])
        assert _linha(saida, "AJUDANTE").endswith("/atualizador-raiz"), (na_tela, saida[-1500:])
