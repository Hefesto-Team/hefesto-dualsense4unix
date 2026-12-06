"""O install nativo cita o caminho com espaço no atalho, na bandeja, no lançador e nas units.

O-INSTALL-NATIVO-CITA-O-CAMINHO-COM-ESPACO-NO-ATALHO-NA-BANDEJA-E-NO-GUARDA-01: cada escritor
passa pelo dono da linha (`scripts/atalho_do_pacote.sh` para o `Exec=` dos atalhos,
`_palavras_para_a_unit` para as units) e cada linha escrita é lida por quem a lê de verdade (o GLib
para o Desktop Entry, a separação do systemd para as units) e RODADA contra um gravador.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from hefesto_dualsense4unix.app.actions import atos_da_bandeja as bandeja
from hefesto_dualsense4unix.daemon import service_install
from hefesto_dualsense4unix.utils import repo_files, units_de_usuario
from tests.unit.test_a_janela_que_nao_sobe_diz_por_que_na_tela import (
    _rodar_o_install_de_mentira,
    _venv,
)

RAIZ = Path(__file__).resolve().parents[2]
INSTALL = RAIZ / "install.sh"
RENDERIZADOR = RAIZ / "scripts/atalho_do_pacote.sh"
APP_ID = "hefesto-dualsense4unix"
MENU = f"packaging/{APP_ID}.desktop"
BANDEJA = f"packaging/{APP_ID}-tray.desktop"
GUARDA = "assets/hefesto-steam-input-guard.service"
PASTAS_DIFICEIS = ("x y", "a&b|c#d", "p%q$r", 'h"i\\j')
GRAVADOR_SH = '#!/usr/bin/env bash\nprintf \'%s\\n\' "$0" "$@" > "$0.chamada"\n'
GRAVADOR_PY = (
    "import sys\n"
    "open(sys.argv[0] + '.chamada', 'w', encoding='utf-8').write('\\n'.join(sys.argv) + '\\n')\n"
)
AVULSOS = ("sentinela_do_wrapper.py", "proton_pin.py", "opcoes_por_jogo.py")

dificil = pytest.mark.parametrize("pasta", PASTAS_DIFICEIS)


def argv_do_systemd(linha: str) -> list[str]:
    """A linha de comando de uma unit como o systemd a entrega ao processo: palavras por espaço,
    aspas com escape C, depois `%%` e `$$` desfeitos; `%` ou `$` avulso reprova (ele o expande)."""
    palavras: list[str] = []
    atual: list[str] = []
    aspa = ""
    aberta = False
    i = 0
    while i < len(linha):
        c = linha[i]
        if c == "\\" and i + 1 < len(linha):
            atual.append({"n": "\n", "t": "\t", "s": " "}.get(linha[i + 1], linha[i + 1]))
            aberta = True
            i += 2
            continue
        if aspa:
            if c == aspa:
                aspa = ""
            else:
                atual.append(c)
        elif c in "\"'":
            aspa = c
            aberta = True
        elif c.isspace():
            if aberta:
                palavras.append("".join(atual))
                atual = []
                aberta = False
        else:
            atual.append(c)
            aberta = True
        i += 1
    assert not aspa, f"aspa aberta na linha da unit: {linha}"
    if aberta:
        palavras.append("".join(atual))
    for palavra in palavras:
        resto = palavra.replace("%%", "").replace("$$", "")
        assert "%" not in resto and "$" not in resto, f"o systemd expande isto: {palavra!r}"
    return [p.replace("%%", "%").replace("$$", "$") for p in palavras]


def funcoes_das_units() -> str:
    """As duas funções do `install.sh` que escrevem caminho numa unit, para rodar um trecho dele."""
    texto = INSTALL.read_text(encoding="utf-8")
    inicio = texto.index("_palavras_para_a_unit() {\n")
    return texto[inicio:texto.index("instalar_a_partida() {\n", inicio)]


def _argv_do_atalho(atalho: Path) -> list[str]:
    """O `Exec=` de um Desktop Entry como o GLib (quem lança o atalho) o parte."""
    gi = pytest.importorskip("gi", reason="o árbitro do Exec= é o GLib do sistema")
    gi.require_version("GLib", "2.0")
    from gi.repository import GLib

    chaves = GLib.KeyFile()
    chaves.load_from_file(str(atalho), GLib.KeyFileFlags.NONE)
    _ok, argv = GLib.shell_parse_argv(chaves.get_string("Desktop Entry", "Exec"))
    return [a.replace("%%", "%") for a in argv]


def _exec_do(atalho: Path) -> str:
    (linha,) = [x for x in atalho.read_text(encoding="utf-8").splitlines() if x.startswith("Exec=")]
    return linha[len("Exec="):]


PORTAO_COM_A_STEAM_FECHADA = '#!/usr/bin/env bash\nshift\nexec "$@"\n'


def _arvore(tmp_path: Path, pasta: str) -> Path:
    """Uma árvore de mentira numa pasta difícil: os modelos e o renderizador de verdade, um
    gravador no lugar de cada executável que os atalhos e o guarda chamam, e o portão da Steam
    viva (``scripts/steam_viva.sh``) que passa adiante, como com a Steam fechada."""
    arvore = tmp_path / pasta / "hefesto"
    for rel in (MENU, BANDEJA, GUARDA, "scripts/atalho_do_pacote.sh",
                "assets/hefesto-steam-input-guard.path", "assets/hefesto-steam-input-guard.timer"):
        (arvore / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(RAIZ / rel, arvore / rel)
    integracoes = arvore / "src/hefesto_dualsense4unix/integrations"
    integracoes.mkdir(parents=True)
    for nome in AVULSOS:
        (integracoes / nome).write_text(GRAVADOR_PY, encoding="utf-8")
    (arvore / ".venv/bin").mkdir(parents=True)
    for rel in ("run.sh", "scripts/disable_steam_input.sh", ".venv/bin/python"):
        (arvore / rel).write_text(GRAVADOR_SH, encoding="utf-8")
        (arvore / rel).chmod(0o755)
    (arvore / "scripts/steam_viva.sh").write_text(PORTAO_COM_A_STEAM_FECHADA, encoding="utf-8")
    return arvore


def _chamada(executavel: Path, prazo: float = 10.0) -> list[str]:
    gravada = Path(f"{executavel}.chamada")
    fim = time.monotonic() + prazo
    while not gravada.is_file() or not gravada.read_text(encoding="utf-8").endswith("\n"):
        assert time.monotonic() < fim, f"{executavel} não foi chamado"
        time.sleep(0.05)
    return gravada.read_text(encoding="utf-8").splitlines()


def _trecho(inicio: str, fim: str) -> str:
    texto = INSTALL.read_text(encoding="utf-8")
    comeco = texto.index(inicio)
    return texto[comeco:texto.index(fim, comeco) + len(fim)]


def _rodar_trecho(tmp_path: Path, trecho: str, ambiente: dict[str, str]) -> None:
    roteiro = tmp_path / "trecho.sh"
    roteiro.write_text(
        "set -euo pipefail\nwarn() { printf 'WARN %s\\n' \"$*\"; }\nok() { :; }\n"
        "_faria() { :; }\n" + funcoes_das_units() + trecho, encoding="utf-8")
    feito = subprocess.run(
        ["bash", str(roteiro)], capture_output=True, text=True, timeout=60, check=False,
        cwd=tmp_path, env={"PATH": "/usr/bin:/bin", **ambiente})
    assert feito.returncode == 0 and "WARN" not in feito.stdout, feito.stdout + feito.stderr


@dificil
@pytest.mark.parametrize(("modelo", "gesto"), [(MENU, "--gui"), (BANDEJA, "--tray")])
def test_o_renderizador_cita_a_raiz_nos_dois_modelos(
    tmp_path: Path, pasta: str, modelo: str, gesto: str
) -> None:
    arvore = _arvore(tmp_path, pasta)
    saida = tmp_path / "saida.desktop"
    subprocess.run(
        ["bash", str(RENDERIZADOR), str(RAIZ / modelo), str(saida), str(arvore / "run.sh"), gesto],
        check=True, capture_output=True, timeout=30)
    if shutil.which("desktop-file-validate"):
        validado = subprocess.run(
            ["desktop-file-validate", str(saida)], capture_output=True, text=True, check=False)
        assert not (validado.stdout + validado.stderr).strip(), validado.stdout + validado.stderr
    argv = _argv_do_atalho(saida)
    assert argv[-2:] == [str(arvore / "run.sh"), gesto], argv
    assert bandeja._argv_do_exec(_exec_do(saida)) == argv
    subprocess.run(argv, check=True, timeout=30)
    assert _chamada(arvore / "run.sh") == [str(arvore / "run.sh"), gesto]


def test_o_env_do_renderizador_entra_no_prefixo_e_o_modelo_sem_prefixo_ganha_um(
    tmp_path: Path,
) -> None:
    for modelo, esperado in (
        (MENU, ["env", "GDK_BACKEND=x11", "HEFESTO_NA_TELA=1", "/opt/h/run.sh", "--x"]),
        (BANDEJA, ["env", "GDK_BACKEND=x11", "/opt/h/run.sh", "--x"]),
    ):
        saida = tmp_path / Path(modelo).name
        subprocess.run(
            ["bash", str(RENDERIZADOR), "--env", "GDK_BACKEND=x11", str(RAIZ / modelo), str(saida),
             "/opt/h/run.sh", "--x"], check=True, capture_output=True, timeout=30)
        assert _argv_do_atalho(saida) == esperado
    recusado = subprocess.run(
        ["bash", str(RENDERIZADOR), "--env", "sem-igual", str(RAIZ / MENU), str(tmp_path / "x"),
         "/opt/h/run.sh"], capture_output=True, timeout=30, check=False)
    assert recusado.returncode == 2 and not (tmp_path / "x").exists()


@dificil
@pytest.mark.parametrize("xwayland", [0, 1])
def test_o_trecho_do_install_escreve_atalho_autostart_e_lancador_que_abrem(
    tmp_path: Path, pasta: str, xwayland: int
) -> None:
    """Roda o TRECHO REAL do install num lar de mentira e abre o que ele escreveu; a escolha
    desligada do autostart que já estava lá fica desligada."""
    arvore = _arvore(tmp_path, pasta)
    casa = tmp_path / pasta / "casa"
    menu = casa / f".local/share/applications/{APP_ID}.desktop"
    autostart = casa / f".config/autostart/{APP_ID}-tray.desktop"
    lancador = casa / f".local/bin/{APP_ID}-gui"
    menu.parent.mkdir(parents=True)
    autostart.parent.mkdir(parents=True)
    autostart.write_text(
        "[Desktop Entry]\nExec=/velho/run.sh --tray\nX-GNOME-Autostart-enabled=false\n",
        encoding="utf-8")
    _rodar_trecho(tmp_path, _trecho("_ATALHO_ENV=()\n", 'chmod +x "${LAUNCHER}"\nfi\n'), {
        "HOME": str(casa), "ROOT_DIR": str(arvore), "APP_ID": APP_ID, "DRY_RUN": "0",
        "FORCE_XWAYLAND": str(xwayland), "DESKTOP_TARGET": str(menu),
        "BIN_DIR": str(lancador.parent), "LAUNCHER": str(lancador)})
    run = arvore / "run.sh"
    prefixo = ["env", "GDK_BACKEND=x11"] if xwayland else ["env"]
    assert _argv_do_atalho(menu) == [*prefixo, "HEFESTO_NA_TELA=1", str(run), "--gui"]
    subprocess.run(_argv_do_atalho(menu), check=True, timeout=30)
    assert _chamada(run) == [str(run), "--gui"]

    texto = autostart.read_text(encoding="utf-8")
    assert "X-GNOME-Autostart-enabled=false\n" in texto and "Hidden=true\n" in texto
    assert _argv_do_atalho(autostart) == [str(run), "--tray"]
    assert sorted(p.name for p in autostart.parent.iterdir()) == [autostart.name]

    Path(f"{run}.chamada").unlink()
    subprocess.run([str(lancador), "um dois"], check=True, timeout=30,
                   env={"PATH": "/usr/bin:/bin", "HOME": str(casa)})
    assert _chamada(run) == [str(run), "--gui", "um dois"]


@dificil
def test_o_guarda_da_steam_roda_cada_passo_com_o_caminho_inteiro(
    tmp_path: Path, pasta: str
) -> None:
    """O trecho real do install escreve a unit; cada `Exec` escrito, partido como o systemd parte,
    roda e chega ao executável certo com o caminho num argumento só."""
    arvore = _arvore(tmp_path, pasta)
    unidades = tmp_path / pasta / "unidades"
    integracoes = arvore / "src/hefesto_dualsense4unix/integrations"
    _rodar_trecho(
        tmp_path,
        "_guard_ok=1\n" + _trecho("    _guard_linhas_que_saem=()\n", '    rm -f "${_guard_tmp}"\n')
        + '[[ "${_guard_ok}" -eq 1 ]]\n',
        {"ROOT_DIR": str(arvore), "USER_UNIT_DIR": str(unidades), "KEEP_STEAM_INPUT": "0",
         "NO_PROTON_PIN": "0", "SENTINELA_PY": str(integracoes / "sentinela_do_wrapper.py"),
         "PROTON_PIN_PY": str(integracoes / "proton_pin.py"),
         "OPCOES_POR_JOGO_PY": str(integracoes / "opcoes_por_jogo.py"),
         "PYTHON_DO_PINO": str(arvore / ".venv/bin/python")})
    unit = (unidades / "hefesto-steam-input-guard.service").read_text(encoding="utf-8")
    assert not re.search(r"__[A-Z_]+__", unit)
    comandos = [linha.split("=", 1)[1].lstrip("-") for linha in unit.splitlines()
                if linha.startswith(("ExecStartPre=", "ExecStart="))]
    assert len(comandos) == 6, comandos
    corrida = tmp_path / "corrida"
    corrida.mkdir()
    for comando in comandos:
        feito = subprocess.run(
            argv_do_systemd(comando), capture_output=True, text=True, timeout=60, check=False,
            env={"PATH": "/usr/bin:/bin", "RUNTIME_DIRECTORY": str(corrida)})
        assert feito.returncode == 0, (comando, feito.stdout, feito.stderr)
    assert not (corrida / "falhas").exists()
    assert _chamada(arvore / "scripts/disable_steam_input.sh")[1:] == ["--apply-quiet"]
    assert _chamada(integracoes / "sentinela_do_wrapper.py")[1:] == ["--reparar"]
    assert _chamada(arvore / ".venv/bin/python")[1:] == [
        str(integracoes / "proton_pin.py"), "--manter"]
    assert _chamada(integracoes / "opcoes_por_jogo.py")[1:] == ["--aplicar"]


def test_o_python_do_pino_fora_da_venv_sai_em_duas_palavras(tmp_path: Path) -> None:
    roteiro = funcoes_das_units() + (
        'PYTHON_DO_PINO=(/usr/bin/env python3)\n'
        '_palavras_para_a_unit "${PYTHON_DO_PINO[@]}" "/a b/pino.py" --manter\n')
    saida = subprocess.run(["bash", "-c", roteiro], capture_output=True, text=True, check=True)
    assert saida.stdout == '/usr/bin/env python3 "/a b/pino.py" --manter'
    assert argv_do_systemd(saida.stdout) == ["/usr/bin/env", "python3", "/a b/pino.py", "--manter"]


@dificil
@pytest.mark.parametrize("doente", [False, True])
def test_a_condicao_da_venv_e_a_presenca_guardam_o_caminho_inteiro(
    tmp_path: Path, pasta: str, doente: bool
) -> None:
    """O drop-in e a presença com o lar e a `.venv` em pasta difícil: a condição chega à função
    com os cinco argumentos inteiros (a `.venv` sã sobe, a doente pula) e o ping é um arquivo."""
    base = tmp_path / pasta
    (base / "arvore").mkdir(parents=True)
    venv = _venv(base / "arvore", doente=doente)
    casa, _ = _rodar_o_install_de_mentira(base / "install", venv, com_presenca=True)
    unidades = casa / ".config/systemd/user"
    (condicao,) = [
        x.split("=", 1)[1]
        for x in (unidades / f"{APP_ID}.service.d/10-a-venv-sa.conf").read_text().splitlines()
        if x.startswith("ExecCondition=")]
    argv = argv_do_systemd(condicao)
    partida = casa / f".local/share/{APP_ID}/partida"
    assert argv[3:] == [
        "--", str(partida / "saude_da_venv.sh"), str(venv), "/usr/bin/python3",
        str(partida / "partida_que_falhou.py"), str(partida / "ping_da_presenca.py")]
    feito = subprocess.run(
        argv, capture_output=True, text=True, timeout=60, check=False,
        env={"PATH": "/usr/bin:/bin", "HOME": str(casa), "XDG_STATE_HOME": str(casa / "estado"),
             "HEFESTO_BROKER_SOCKET": str(tmp_path / "nao-ha.sock")})
    assert feito.returncode == (1 if doente else 0), feito
    assert (casa / "estado" / APP_ID / "partida-que-falhou").exists() is doente

    (presenca,) = [
        x.split("=", 1)[1]
        for x in (unidades / f"{APP_ID}-presenca.service").read_text().splitlines()
        if x.startswith("ExecStart=")]
    assert argv_do_systemd(presenca.lstrip("-")) == [
        "/usr/bin/python3", "-I", str(partida / "ping_da_presenca.py")]


@dificil
def test_o_interruptor_da_bandeja_escreve_e_le_o_caminho_inteiro(
    tmp_path: Path, pasta: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O autostart de fábrica é, byte a byte, o que o renderizador dá ao modelo (a citação em
    Python e a do `atalho_do_pacote.sh` são a mesma regra), e `_linha_da_bandeja` devolve o
    `run.sh` da árvore, sem cair no `python -m`."""
    arvore = _arvore(tmp_path, pasta)
    alvo = tmp_path / pasta / "autostart" / f"{APP_ID}-tray.desktop"
    alvo.parent.mkdir()
    monkeypatch.setattr(
        repo_files, "encontrar_arquivo_do_repo",
        lambda rel, bases=None: arvore / rel if (arvore / rel).is_file() else None)
    monkeypatch.setattr(bandeja, "caminho_do_autostart", lambda: alvo)
    alvo.write_text(bandeja._o_autostart_de_fabrica(), encoding="utf-8")
    assert bandeja._linha_da_bandeja() == [str(arvore / "run.sh"), "--tray"]
    assert bandeja._linha_da_bandeja() == _argv_do_atalho(alvo)
    do_renderizador = tmp_path / "do-renderizador.desktop"
    subprocess.run(
        ["bash", str(RENDERIZADOR), str(arvore / BANDEJA), str(do_renderizador),
         str(arvore / "run.sh"), "--tray"], check=True, capture_output=True, timeout=30)
    assert alvo.read_text(encoding="utf-8") == do_renderizador.read_text(encoding="utf-8")

    (arvore / BANDEJA).unlink()
    with pytest.raises(RuntimeError, match="modelo do ícone na bandeja"):
        bandeja._o_autostart_de_fabrica()


@pytest.mark.parametrize("palavra", ["simples", "x y", "a&b|c#d", "p%q$r", 'h"i\\j', "c`d", ""])
def test_a_citacao_em_python_e_a_do_renderizador(tmp_path: Path, palavra: str) -> None:
    """MORDIDA: tire do `_palavra_do_exec` a troca do `%` por `%%`, ou a barra de um dos sinais."""
    exe = tmp_path / "exe"
    saida = tmp_path / "saida.desktop"
    subprocess.run(
        ["bash", str(RENDERIZADOR), str(RAIZ / BANDEJA), str(saida), str(exe), palavra],
        check=True, capture_output=True, timeout=30)
    (linha,) = [x for x in saida.read_text(encoding="utf-8").splitlines() if x.startswith("Exec=")]
    assert linha == "Exec=" + " ".join(map(bandeja._palavra_do_exec, (str(exe), palavra)))
    assert bandeja._argv_do_exec(linha.removeprefix("Exec=")) == [str(exe), palavra]


def test_sem_autostart_a_bandeja_sobe_pelo_modulo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bandeja, "caminho_do_autostart", lambda: tmp_path / "nao-ha.desktop")
    assert bandeja._linha_da_bandeja() == [
        sys.executable, "-m", "hefesto_dualsense4unix.cli.app", "tray"]


def test_nenhum_sed_nem_heredoc_do_install_poe_caminho_cru_numa_linha_de_comando() -> None:
    """Estático: caminho só entra em `Exec=` de atalho pelo renderizador e em unit pela função."""
    texto = INSTALL.read_text(encoding="utf-8")
    caminho = re.compile(
        r"\$\{[A-Za-z_]*(?:ROOT_DIR|VENV_DIR|HOME|_PY|_TARGET|PYTHON_DO_PINO|LAUNCHER)\b")
    trocas = re.findall(r'"s([|#/,])((?:[^"\\]|\\.)*)"', texto)
    assert trocas, "o install não tem mais `sed \"s…\"`: releia a régua"
    assert [t for _sep, t in trocas if caminho.search(t)] == []
    assert "@RAIZ@" not in texto and "_EXEC_LINE" not in texto
    cruas = [
        linha for linha in texto.splitlines()
        if re.match(r"Exec\w*=", linha)
        and "${" in re.sub(r"\$\(_palavras_para_a_unit [^\n]*\)$", "", linha)]
    assert cruas == []
    assert texto.count('bash "${ROOT_DIR}/scripts/atalho_do_pacote.sh"') == 2
    assert '_RUN_DO_LANCADOR="$(printf \'%q\' "${ROOT_DIR}/run.sh")"' in texto


@dificil
def test_o_install_service_escreve_a_unit_do_daemon_com_o_caminho_inteiro(
    tmp_path: Path, pasta: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O `daemon install-service` que o install roda, sem `~/.local/bin` no PATH, escreve o
    executável da `.venv` da árvore; o `ExecStart`, partido como o systemd parte, chega a ele
    inteiro. MORDIDA: devolva o `texto.replace(_BIN_NATIVO, …)` cru ao `renderizar`."""
    executavel = tmp_path / pasta / "hefesto/.venv/bin" / units_de_usuario.NOME_DO_PRODUTO
    executavel.parent.mkdir(parents=True)
    executavel.write_text(GRAVADOR_SH, encoding="utf-8")
    executavel.chmod(0o755)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("HEFESTO_DUALSENSE4UNIX_ASSETS_DIR", raising=False)
    monkeypatch.setattr(service_install.ServiceInstaller, "_systemctl", lambda self, *a, **k: None)
    monkeypatch.setattr(service_install, "executavel_do_produto", lambda: executavel)

    unit = service_install.ServiceInstaller().install().read_text(encoding="utf-8")

    (comando,) = [x.split("=", 1)[1] for x in unit.splitlines() if x.startswith("ExecStart=")]
    subprocess.run(argv_do_systemd(comando), check=True, timeout=30, env={"PATH": "/usr/bin:/bin"})
    assert _chamada(executavel) == [str(executavel), "daemon", "start", "--foreground"]


@pytest.mark.parametrize("palavra", ["/usr/bin/python3", *PASTAS_DIFICEIS, "c`d", "Área", ""])
def test_a_citacao_da_unit_em_python_e_a_do_install(palavra: str) -> None:
    """O `renderizar` dos formatos e o `install.sh` entregam ao systemd a mesma palavra inteira
    (o `[A-Z]` do bash segue o idioma da máquina, e o `Área` pode sair sem aspas só nele)."""
    roteiro = funcoes_das_units() + '_palavras_para_a_unit "$1"'
    do_install = subprocess.run(
        ["bash", "-c", roteiro, "--", palavra], capture_output=True, text=True, check=True).stdout
    do_python = units_de_usuario._palavra_da_unit(palavra)
    assert argv_do_systemd(do_python) == argv_do_systemd(do_install) == [palavra]
    if palavra.isascii():
        assert do_python == do_install
