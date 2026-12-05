"""A janela que não sobe diz por quê (A-JANELA-QUE-NAO-SOBE-DIZ-POR-QUE-NA-TELA-01).

Com a `.venv` doente (a distribuição subiu o Python) nada da presença, da condição do
serviço nem do motivo pode depender da venv: o ping sai pelo Python do sistema, o serviço
pula a partida e grava o motivo, o `run.sh` o diz no stderr e o `doctor.sh` o lê. Sem
terminal, o `--gui`, o `--tray` e o hotplug abrem a janela mínima
(D-0512-A-PARTIDA-QUE-FALHOU-TEM-UMA-FRASE-E-O-REINSTALAR), que roda no GTK do
`/usr/bin/python3 -I`. MORDIDAS: `__PYTHON__` da venv de volta na troca do install; sem o ping
em `venv_condicao_da_partida`; o `run.sh` só no `echo` (05/12: as três da janela reprovam).
"""
from __future__ import annotations

import importlib.util
import json
import os
import pty
import shlex
import socket
import subprocess
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType

import pytest

RAIZ = Path(__file__).resolve().parents[2]
INSTALL = RAIZ / "install.sh"
RUN = RAIZ / "run.sh"
SAUDE = RAIZ / "scripts/lib/saude_da_venv.sh"
PING = RAIZ / "scripts/ping_da_presenca.py"
PARTIDA = RAIZ / "scripts/partida_que_falhou.py"
SISTEMA_PY = Path("/usr/bin/python3")


def _modulo(caminho: Path, nome: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(nome, caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _versao_do_sistema() -> tuple[int, int]:
    saida = subprocess.run(
        [str(SISTEMA_PY), "-c", "import sys;print(sys.version_info[0], sys.version_info[1])"],
        capture_output=True, text=True, check=True, timeout=30,
    )
    maior, menor = saida.stdout.split()
    return int(maior), int(menor)


@contextmanager
def _broker_de_mentira() -> Iterator[tuple[str, list[str]]]:
    """Um soquete UNIX que responde `ok` a cada linha e guarda as linhas recebidas.

    Mora numa pasta curta própria (o `tmp_path` passa do limite do AF_UNIX), apagada no fim.
    """
    with tempfile.TemporaryDirectory() as curta, _servir(Path(curta) / "b.sock") as servido:
        yield servido


@contextmanager
def _servir(soquete: Path) -> Iterator[tuple[str, list[str]]]:
    caminho = str(soquete)
    recebidas: list[str] = []
    servidor = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    servidor.bind(caminho)
    servidor.listen(8)
    servidor.settimeout(0.2)
    parar = threading.Event()

    def servir() -> None:
        while not parar.is_set():
            try:
                con, _ = servidor.accept()
            except (TimeoutError, OSError):
                continue
            with con:
                con.settimeout(2.0)
                buf = b""
                try:
                    while b"\n" not in buf:
                        dados = con.recv(4096)
                        if not dados:
                            break
                        buf += dados
                except OSError:
                    continue
                if b"\n" in buf:
                    recebidas.append(buf.split(b"\n", 1)[0].decode("utf-8"))
                    con.sendall(b'{"ok": true, "cmd": "ping"}\n')

    fio = threading.Thread(target=servir, daemon=True)
    fio.start()
    try:
        yield caminho, recebidas
    finally:
        parar.set()
        fio.join(timeout=5)
        servidor.close()


def _venv(pasta: Path, *, doente: bool) -> Path:
    venv = pasta / ".venv"
    (venv / "bin").mkdir(parents=True)
    maior, menor = _versao_do_sistema()
    if doente:
        versao = f"{maior}.{menor - 1}.9"
        (venv / "lib" / f"python{maior}.{menor - 1}").mkdir(parents=True)
    else:
        versao = f"{maior}.{menor}.0"
    (venv / "pyvenv.cfg").write_text(f"home = /usr/bin\nversion = {versao}\n", encoding="utf-8")
    (venv / "bin/python").symlink_to(SISTEMA_PY)
    return venv


def _definicoes_do_install() -> str:
    texto = INSTALL.read_text(encoding="utf-8")
    inicio = texto.index("readonly PARTIDA_DIR=")
    fim = texto.index("anotar_o_pedido_ao_servico() {", inicio)
    return 'DAEMON_UNIT_NAME="hefesto-dualsense4unix.service"\n' + texto[inicio:fim]


def _bloco_da_presenca() -> str:
    texto = INSTALL.read_text(encoding="utf-8")
    corpo = texto.index("PRESENCA_UNIT_SRC=")
    fim = texto.index('\nif [[ "${SKIP_KERNEL_WATCH}" -eq 1 ]]; then', corpo)
    return texto[corpo:fim]


def _rodar_o_install_de_mentira(
    pasta: Path, venv: Path, *, com_presenca: bool
) -> tuple[Path, subprocess.CompletedProcess[str]]:
    """O trecho do install que põe a partida, o drop-in e a presença, num HOME de mentira."""
    casa = pasta / "casa"
    casa.mkdir(parents=True)
    falsos = pasta / "bin"
    falsos.mkdir()
    systemctl = falsos / "systemctl"
    systemctl.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    systemctl.chmod(0o755)
    unidades = casa / ".config" / "systemd" / "user"
    roteiro = (
        "set -euo pipefail\n"
        'warn() { printf "WARN: %s\\n" "$*"; }\n'
        '_faria() { printf "FARIA: %s\\n" "$*"; }\n'
        f"SKIP_SYSTEMD=0\nDRY_RUN=0\nROOT_DIR='{RAIZ}'\nVENV_DIR='{venv}'\nAPP_ID=x\n"
        f"DAEMON_USER_UNIT_DIR='{unidades}'\n"
        f"{_definicoes_do_install()}\n"
        + (f"{_bloco_da_presenca()}\n" if com_presenca else "instalar_a_partida\n")
    )
    feito = subprocess.run(
        ["bash", "-c", roteiro], capture_output=True, text=True, timeout=60, check=False,
        env={"PATH": f"{falsos}:/usr/bin:/bin", "HOME": str(casa)},
    )
    assert feito.returncode == 0, feito.stdout + feito.stderr
    return casa, feito


def _diretiva(texto: str, nome: str) -> str:
    (linha,) = [x for x in texto.splitlines() if x.startswith(f"{nome}=")]
    return linha.split("=", 1)[1]


def test_o_ping_da_unit_gerada_chega_ao_broker_sem_a_venv(tmp_path: Path) -> None:
    """A presença com a venv doente: o ping sai pelo Python do sistema e o broker o recebe."""
    arvore = tmp_path / "arvore"
    arvore.mkdir()
    venv = _venv(arvore, doente=True)
    casa, _ = _rodar_o_install_de_mentira(tmp_path / "install", venv, com_presenca=True)
    unit = casa / ".config/systemd/user/hefesto-dualsense4unix-presenca.service"
    exec_start = _diretiva(unit.read_text(encoding="utf-8"), "ExecStart")
    assert exec_start.startswith("-/"), exec_start
    argv = shlex.split(exec_start.lstrip("-"))
    assert argv[1] == "-I" and "-m" not in argv, argv
    assert str(venv) not in exec_start
    assert Path(argv[2]).is_file() and Path(argv[2]).parent.parent.name == "hefesto-dualsense4unix"
    with _broker_de_mentira() as (soquete, recebidas):
        saida = subprocess.run(
            argv, capture_output=True, timeout=30, check=False,
            env={"PATH": "/usr/bin:/bin", "HEFESTO_BROKER_SOCKET": soquete},
        )
    assert saida.returncode == 0, saida
    assert [json.loads(x) for x in recebidas] == [{"cmd": "ping"}]


def test_sem_broker_o_ping_sai_1_e_nao_quebra(tmp_path: Path) -> None:
    saida = subprocess.run(
        [str(SISTEMA_PY), "-I", str(PING)], capture_output=True, timeout=30, check=False,
        env={"PATH": "/usr/bin:/bin", "HEFESTO_BROKER_SOCKET": str(tmp_path / "nao-ha.sock")},
    )
    assert saida.returncode == 1, saida


def test_o_ping_avulso_e_o_do_pacote_falam_a_mesma_linha_no_mesmo_soquete() -> None:
    """O contrato do ping tem dois leitores e um teste que os compara."""
    from hefesto_dualsense4unix.integrations import hidraw_broker_client as pacote

    avulso = _modulo(PING, "ping_da_presenca_avulso")
    assert avulso.DEFAULT_SOCKET_PATH == pacote.DEFAULT_SOCKET_PATH
    assert avulso.SOCKET_PATH_ENV == pacote.SOCKET_PATH_ENV
    with _broker_de_mentira() as (soquete, recebidas):
        cliente = pacote.HidrawBrokerClient(soquete)
        try:
            assert cliente.ping() is True
        finally:
            cliente.close()
        assert avulso.pingar(soquete) is True
    assert len(recebidas) == 2
    assert recebidas[0] == recebidas[1], recebidas


def _condicao_do_drop_in(pasta: Path, venv: Path) -> tuple[Path, list[str]]:
    casa, _ = _rodar_o_install_de_mentira(pasta, venv, com_presenca=False)
    drop_in = casa / ".config/systemd/user/hefesto-dualsense4unix.service.d/10-a-venv-sa.conf"
    linha = _diretiva(drop_in.read_text(encoding="utf-8"), "ExecCondition")
    assert "$" not in linha.replace("$$", "") and "%" not in linha, linha
    return casa, shlex.split(linha.replace("$$", "$"))


def _estado(casa: Path) -> Path:
    return casa / "estado" / "hefesto-dualsense4unix" / "partida-que-falhou"


def test_a_condicao_da_venv_doente_pula_grava_e_avisa_o_broker(tmp_path: Path) -> None:
    arvore = tmp_path / "arvore"
    arvore.mkdir()
    venv = _venv(arvore, doente=True)
    casa, argv = _condicao_do_drop_in(tmp_path / "install", venv)
    with _broker_de_mentira() as (soquete, recebidas):
        saida = subprocess.run(
            argv, capture_output=True, text=True, timeout=60, check=False,
            env={"PATH": "/usr/bin:/bin", "HOME": str(casa), "XDG_STATE_HOME": str(casa / "estado"),
                 "HEFESTO_BROKER_SOCKET": soquete},
        )
    assert saida.returncode == 1, saida
    motivo = _estado(casa).read_text(encoding="utf-8")
    maior, menor = _versao_do_sistema()
    assert f"{maior}.{menor - 1}" in motivo and f"{maior}.{menor}" in motivo, motivo
    assert [json.loads(x) for x in recebidas] == [{"cmd": "ping"}]


def test_a_condicao_da_venv_sa_deixa_subir_e_apaga_o_motivo_antigo(tmp_path: Path) -> None:
    arvore = tmp_path / "arvore"
    arvore.mkdir()
    venv = _venv(arvore, doente=False)
    casa, argv = _condicao_do_drop_in(tmp_path / "install", venv)
    _estado(casa).parent.mkdir(parents=True)
    _estado(casa).write_text("a .venv era velha\n", encoding="utf-8")
    with _broker_de_mentira() as (soquete, recebidas):
        saida = subprocess.run(
            argv, capture_output=True, text=True, timeout=60, check=False,
            env={"PATH": "/usr/bin:/bin", "HOME": str(casa), "XDG_STATE_HOME": str(casa / "estado"),
                 "HEFESTO_BROKER_SOCKET": soquete},
        )
    assert saida.returncode == 0, saida
    assert not _estado(casa).exists()
    assert recebidas == []


def test_o_daemon_do_pacote_nao_leva_a_condicao_da_venv() -> None:
    """A condição é do install nativo (drop-in); a unit de `assets/` serve a todo formato."""
    unit = (RAIZ / "assets/hefesto-dualsense4unix.service").read_text(encoding="utf-8")
    assert "ExecCondition" not in unit


_DUBLE_DA_PARTIDA = """import json, os, sys
with open(os.environ["PARTIDA_RECEBEU"], "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
"""


def _arvore_do_run(pasta: Path, *, venv: str, duble: bool = False) -> Path:
    arvore = pasta / "arvore"
    (arvore / "scripts/lib").mkdir(parents=True)
    (arvore / "run.sh").write_text(RUN.read_text(encoding="utf-8"), encoding="utf-8")
    (arvore / "scripts/lib/saude_da_venv.sh").write_text(
        SAUDE.read_text(encoding="utf-8"), encoding="utf-8")
    (arvore / "scripts/partida_que_falhou.py").write_text(
        _DUBLE_DA_PARTIDA if duble else PARTIDA.read_text(encoding="utf-8"), encoding="utf-8")
    if venv == "doente":
        _venv(arvore, doente=True)
    return arvore


@contextmanager
def _terminal() -> Iterator[int]:
    """Um pseudoterminal para o stdin: quem roda o `run.sh` está num terminal."""
    mestre, escravo = pty.openpty()
    try:
        yield escravo
    finally:
        os.close(escravo)
        os.close(mestre)


def _o_que_a_partida_recebeu(recebeu: Path) -> list[list[str]]:
    if not recebeu.is_file():
        return []
    return [json.loads(linha) for linha in recebeu.read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("modo", ["--gui", "--tray", "--daemon"])
def test_o_run_com_a_venv_doente_diz_no_stderr_grava_o_motivo_e_sai_1(
    tmp_path: Path, modo: str
) -> None:
    arvore = _arvore_do_run(tmp_path, venv="doente")
    estado = tmp_path / "estado"
    with _terminal() as tty:
        feito = subprocess.run(
            ["bash", str(arvore / "run.sh"), modo], stdin=tty, capture_output=True, text=True,
            timeout=30, check=False, env={**os.environ, "XDG_STATE_HOME": str(estado)},
        )
    assert feito.returncode == 1, feito
    assert feito.stdout == ""
    assert "./install.sh" in feito.stderr and "Python" in feito.stderr
    gravado = (estado / "hefesto-dualsense4unix" / "partida-que-falhou").read_text(
        encoding="utf-8")
    assert gravado.strip() in feito.stderr


def test_o_run_sem_a_pasta_da_venv_manda_ao_install_e_nao_ao_bootstrap(tmp_path: Path) -> None:
    arvore = _arvore_do_run(tmp_path, venv="ausente")
    estado = tmp_path / "estado"
    with _terminal() as tty:
        feito = subprocess.run(
            ["bash", str(arvore / "run.sh"), "--gui"], stdin=tty, capture_output=True, text=True,
            timeout=30, check=False, env={**os.environ, "XDG_STATE_HOME": str(estado)},
        )
    assert feito.returncode == 1, feito
    assert "./install.sh" in feito.stderr
    assert "dev_bootstrap" not in feito.stdout + feito.stderr
    assert (estado / "hefesto-dualsense4unix" / "partida-que-falhou").is_file()


@pytest.mark.parametrize("modo", ["--gui", "--tray", "--daemon"])
def test_sem_terminal_a_tela_e_a_bandeja_abrem_a_janela_com_o_motivo(
    tmp_path: Path, modo: str
) -> None:
    arvore = _arvore_do_run(tmp_path, venv="doente", duble=True)
    recebeu = tmp_path / "recebeu"
    feito = subprocess.run(
        ["bash", str(arvore / "run.sh"), modo], stdin=subprocess.DEVNULL, capture_output=True,
        text=True, timeout=30, check=False,
        env={**os.environ, "XDG_STATE_HOME": str(tmp_path / "estado"),
             "PARTIDA_RECEBEU": str(recebeu)},
    )
    assert feito.returncode == 1, feito
    chamadas = _o_que_a_partida_recebeu(recebeu)
    janelas = [c for c in chamadas if c[0] == "janela"]
    if modo == "--daemon":
        assert janelas == [], "o serviço tem a condição própria; a janela é da tela e da bandeja"
        return
    assert len(janelas) == 1, chamadas
    _verbo, raiz, motivo = janelas[0]
    assert Path(raiz) == arvore
    assert "Python" in motivo and motivo in feito.stderr


def test_com_terminal_a_frase_fica_no_terminal_e_a_janela_nao_abre(tmp_path: Path) -> None:
    arvore = _arvore_do_run(tmp_path, venv="doente", duble=True)
    recebeu = tmp_path / "recebeu"
    with _terminal() as tty:
        feito = subprocess.run(
            ["bash", str(arvore / "run.sh"), "--gui"], stdin=tty, capture_output=True,
            text=True, timeout=30, check=False,
            env={**os.environ, "XDG_STATE_HOME": str(tmp_path / "estado"),
                 "PARTIDA_RECEBEU": str(recebeu)},
        )
    assert feito.returncode == 1, feito
    assert "./install.sh" in feito.stderr
    assert [c[0] for c in _o_que_a_partida_recebeu(recebeu)] == ["gravar"]


def _lancador_do_install(run: Path) -> str:
    texto = INSTALL.read_text(encoding="utf-8")
    inicio = texto.index('cat > "${LAUNCHER}" <<LAUNCH\n') + len('cat > "${LAUNCHER}" <<LAUNCH\n')
    fim = texto.index("\nLAUNCH\n", inicio)
    corpo = texto[inicio:fim]
    gerado = subprocess.run(
        ["bash", "-c", f"_RUN_DO_LANCADOR={shlex.quote(shlex.quote(str(run)))}\n"
                       f"cat <<LAUNCH\n{corpo}\nLAUNCH\n"],
        capture_output=True, text=True, timeout=30, check=True,
    )
    return gerado.stdout


def test_o_hotplug_passa_pelo_lancador_e_abre_a_janela(tmp_path: Path) -> None:
    unidade = (RAIZ / "assets/hefesto-dualsense4unix-gui-hotplug.service").read_text(
        encoding="utf-8")
    assert _diretiva(unidade, "ExecStart") == "%h/.local/bin/hefesto-dualsense4unix-gui"
    arvore = _arvore_do_run(tmp_path, venv="doente", duble=True)
    (arvore / "run.sh").chmod(0o755)
    lancador = tmp_path / "hefesto-dualsense4unix-gui"
    lancador.write_text(_lancador_do_install(arvore / "run.sh"), encoding="utf-8")
    lancador.chmod(0o755)
    recebeu = tmp_path / "recebeu"
    subprocess.run(
        [str(lancador)], stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=True,
        env={**os.environ, "XDG_STATE_HOME": str(tmp_path / "estado"),
             "PARTIDA_RECEBEU": str(recebeu)},
    )
    for _ in range(100):
        if any(c[0] == "janela" for c in _o_que_a_partida_recebeu(recebeu)):
            break
        threading.Event().wait(0.1)
    janelas = [c for c in _o_que_a_partida_recebeu(recebeu) if c[0] == "janela"]
    assert len(janelas) == 1, _o_que_a_partida_recebeu(recebeu)
    assert Path(janelas[0][1]) == arvore and "Python" in janelas[0][2]


def test_o_reinstalar_abre_o_primeiro_terminal_que_existe_e_sem_nenhum_copia() -> None:
    partida = _modulo(PARTIDA, "partida_que_falhou_terminais")
    raiz = "/opt/o hefesto"
    existem = {"cosmic-term": "/usr/bin/cosmic-term", "xterm": "/usr/bin/xterm"}
    linha = partida.linha_do_terminal(raiz, existem.get)
    assert linha is not None
    assert linha[:2] == ["/usr/bin/cosmic-term", "-e"]
    assert linha[-1] == "/opt/o hefesto/install.sh"
    gnome = partida.linha_do_terminal(raiz, {"gnome-terminal": "/g", "xterm": "/x"}.get)
    assert gnome is not None and gnome[:2] == ["/g", "--"]
    xdg = partida.linha_do_terminal(raiz, {"xdg-terminal-exec": "/t", "xterm": "/x"}.get)
    assert xdg is not None and xdg[:2] == ["/t", "bash"]
    assert [nome for nome, _ in partida.TERMINAIS] == [
        "xdg-terminal-exec", "x-terminal-emulator", "gnome-terminal", "konsole", "cosmic-term",
        "xterm"]
    assert partida.linha_do_terminal(raiz, lambda _nome: None) is None
    assert partida.comando_a_copiar(raiz) == "'/opt/o hefesto/install.sh'"


def test_uma_janela_por_vez(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    partida = _modulo(PARTIDA, "partida_que_falhou_vez")
    primeira = partida.tomar_a_vez()
    assert primeira is not None
    try:
        assert partida.tomar_a_vez() is None
        sem_tela = {"PATH": "/usr/bin:/bin", "XDG_RUNTIME_DIR": str(tmp_path),
                    "XDG_STATE_HOME": str(tmp_path / "estado")}
        segunda = subprocess.run(
            [str(SISTEMA_PY), "-I", str(PARTIDA), "janela", "/opt/x", "motivo"], env=sem_tela,
            capture_output=True, text=True, timeout=30, check=False,
        )
        assert segunda.returncode == 0, "com a vez tomada, a segunda sai sem tentar o GTK"
    finally:
        primeira.close()
    terceira = partida.tomar_a_vez()
    assert terceira is not None
    terceira.close()


_PILOTO_DA_JANELA = """
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("partida", sys.argv[1])
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
def esvaziar():
    while Gtk.events_pending():
        Gtk.main_iteration()
abertos = []
saida = {}
janela, pecas = p.montar_a_janela(sys.argv[2], sys.argv[3], procurar=lambda _n: None)
janela.show_all(); esvaziar()
saida["titulo"] = janela.get_title()
saida["frase"] = pecas["frase"].get_text()
saida["dica"] = pecas["frase"].get_tooltip_text()
saida["botoes"] = [pecas["fechar"].get_label(), pecas["reinstalar"].get_label()]
saida["principal"] = pecas["reinstalar"].get_style_context().has_class("suggested-action")
pecas["reinstalar"].clicked(); esvaziar()
saida["sem_terminal"] = pecas["reinstalar"].get_label()
saida["visivel_sem_terminal"] = janela.get_visible()
destruida = []
janela2, pecas2 = p.montar_a_janela(
    sys.argv[2], sys.argv[3], procurar={"xterm": "/usr/bin/xterm"}.get,
    abrir=lambda linha, **kw: abertos.append([linha, sorted(kw)]))
janela2.connect("destroy", lambda _j: destruida.append(True))
janela2.show_all(); esvaziar()
pecas2["reinstalar"].clicked(); esvaziar()
saida["abriu"] = abertos
saida["fechou_ao_abrir"] = bool(destruida)
janela3, pecas3 = p.montar_a_janela(sys.argv[2], sys.argv[3], procurar=lambda _n: None)
fechada = []
janela3.connect("destroy", lambda _j: fechada.append(True))
janela3.show_all(); esvaziar()
pecas3["fechar"].clicked(); esvaziar()
saida["fechar_fecha"] = bool(fechada)
print(json.dumps(saida))
"""


def test_a_janela_tem_a_frase_o_motivo_na_dica_e_os_dois_botoes(tmp_path: Path) -> None:
    """A prova da D-0512-A-PARTIDA-QUE-FALHOU-TEM-UMA-FRASE-E-O-REINSTALAR, no GTK do sistema."""
    if not os.environ.get("DISPLAY"):
        pytest.skip("sem tela (rode com xvfb-run -a)")
    motivo = "a .venv é do Python 3.11, e o sistema agora está no 3.12"
    ambiente = {k: v for k, v in os.environ.items() if k != "WAYLAND_DISPLAY"}
    ambiente.update({"GDK_BACKEND": "x11", "HOME": str(tmp_path), "NO_AT_BRIDGE": "1"})
    feito = subprocess.run(
        [str(SISTEMA_PY), "-I", "-c", _PILOTO_DA_JANELA, str(PARTIDA), "/opt/o hefesto", motivo],
        env=ambiente, capture_output=True, text=True, timeout=60, check=False,
    )
    assert feito.returncode == 0, feito.stderr
    saida = json.loads(feito.stdout.strip().splitlines()[-1])
    assert saida["titulo"] == "Hefesto"
    assert saida["frase"] == "O Hefesto precisa ser reinstalado."
    assert saida["dica"] == motivo, "o motivo mora na dica da frase, não no texto"
    assert saida["botoes"] == ["Fechar", "Reinstalar"] and saida["principal"]
    assert saida["sem_terminal"] == "Comando copiado" and saida["visivel_sem_terminal"]
    linha, chaves = saida["abriu"][0]
    assert linha[:2] == ["/usr/bin/xterm", "-e"] and linha[-1] == "/opt/o hefesto/install.sh"
    assert "start_new_session" in chaves
    assert saida["fechou_ao_abrir"] and saida["fechar_fecha"]


def test_o_dono_do_motivo_grava_le_e_apaga(tmp_path: Path) -> None:
    ambiente = {"PATH": "/usr/bin:/bin", "XDG_STATE_HOME": str(tmp_path)}

    def chamar(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([str(SISTEMA_PY), "-I", str(PARTIDA), *args], env=ambiente,
                              capture_output=True, text=True, timeout=30, check=False)

    assert chamar("ler").returncode == 1
    motivo = "a .venv é do Python 3.11,\ne o sistema agora está no 3.12"
    assert chamar("gravar", motivo).returncode == 0
    lido = chamar("ler")
    assert lido.returncode == 0
    assert lido.stdout == "a .venv é do Python 3.11, e o sistema agora está no 3.12\n"
    assert chamar("limpar").returncode == 0
    assert chamar("ler").returncode == 1
    assert chamar("limpar").returncode == 0


def _funcao_do_doctor(nome: str) -> str:
    texto = (RAIZ / "scripts/doctor.sh").read_text(encoding="utf-8")
    inicio = texto.index(f"{nome}() {{")
    return texto[inicio:texto.index("\n}\n", inicio) + 3]


@pytest.mark.parametrize("venv", ["sa", "ausente"])
def test_o_doctor_avisa_a_partida_que_falhou_e_cala_quando_nao_ha(
    tmp_path: Path, venv: str
) -> None:
    """O `check_venv_da_arvore` de verdade, com a venv sã ou sem a pasta da venv."""
    arvore = tmp_path / "arvore"
    (arvore / "scripts/lib").mkdir(parents=True)
    (arvore / "scripts/lib/saude_da_venv.sh").write_text(
        SAUDE.read_text(encoding="utf-8"), encoding="utf-8")
    if venv == "sa":
        _venv(arvore, doente=False)
    roteiro = "\n".join([
        'pass() { printf "[ OK ] %s\\n" "$*"; }',
        'warn() { printf "[WARN] %s\\n" "$*"; }',
        'fail() { printf "[FAIL] %s\\n" "$*"; }',
        "esta_instalacao_e_um_checkout() { return 0; }",
        "conselho_de_instalacao() { printf 'rode ./install.sh'; }",
        _funcao_do_doctor("check_venv_da_arvore"),
        _funcao_do_doctor("_avisa_a_partida_que_falhou"),
        "check_venv_da_arvore",
    ])

    def doctor(estado: Path) -> str:
        return subprocess.run(
            ["bash", "-c", roteiro], capture_output=True, text=True, timeout=30, check=False,
            env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "ROOT_DIR": str(arvore),
                 "XDG_STATE_HOME": str(estado)},
        ).stdout

    assert "[WARN]" not in doctor(tmp_path / "vazio")
    gravado = tmp_path / "estado" / "hefesto-dualsense4unix"
    gravado.mkdir(parents=True)
    (gravado / "partida-que-falhou").write_text("o python da .venv não roda\n", encoding="utf-8")
    dito = doctor(tmp_path / "estado")
    assert "[FAIL]" not in dito, dito
    assert "[WARN]" in dito and "o python da .venv não roda" in dito and "./install.sh" in dito


def test_o_install_apaga_o_motivo_quando_a_venv_volta_sa(tmp_path: Path) -> None:
    texto = INSTALL.read_text(encoding="utf-8")
    inicio = texto.index('if [[ "${DRY_RUN:-0}" -ne 1 && -f "${ROOT_DIR}/scripts/partida_que')
    bloco = texto[inicio:texto.index("\nfi\n", inicio) + 4]
    assert texto.index('_PY_DO_GTK="${VENV_DIR}/bin/python"') > inicio
    estado = tmp_path / "estado" / "hefesto-dualsense4unix"
    estado.mkdir(parents=True)
    (estado / "partida-que-falhou").write_text("velha\n", encoding="utf-8")
    feito = subprocess.run(
        ["bash", "-c", f"set -euo pipefail\nDRY_RUN=0\nROOT_DIR='{RAIZ}'\n"
                       f"_VENV_PYTHON='{SISTEMA_PY}'\n{bloco}"],
        capture_output=True, text=True, timeout=30, check=False,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path),
             "XDG_STATE_HOME": str(tmp_path / "estado")},
    )
    assert feito.returncode == 0, feito
    assert not (estado / "partida-que-falhou").exists()


def _trechos_do_uninstall() -> str:
    texto = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    estados = texto[texto.index("readonly ESTADO_DO_XDG="):]
    estados = estados[:estados.index("\nfi\n") + 4]
    linhas = [x for x in texto.splitlines()
              if "hefesto-dualsense4unix.service.d" in x and x.startswith(("rm ", "rmdir "))]
    assert len(linhas) == 2, linhas
    marca = 'if [[ -d "${HOME}/.local/share/hefesto-dualsense4unix/partida" ]]'
    partida = texto[texto.index(marca):]
    partida = partida[:partida.index("\ndone\n") + 6]
    return estados + "\n".join(linhas) + "\n" + partida


def test_o_uninstall_tira_o_ping_o_drop_in_e_o_motivo(tmp_path: Path) -> None:
    """O que o install pôs na partida sai pelos trechos de verdade do `uninstall.sh`."""
    arvore = tmp_path / "arvore"
    arvore.mkdir()
    venv = _venv(arvore, doente=True)
    casa, _ = _rodar_o_install_de_mentira(tmp_path / "install", venv, com_presenca=False)
    drop_in = casa / ".config/systemd/user/hefesto-dualsense4unix.service.d/10-a-venv-sa.conf"
    partida = casa / ".local/share/hefesto-dualsense4unix/partida"
    assert drop_in.is_file() and (partida / "ping_da_presenca.py").is_file()
    estado = casa / ".local/state/hefesto-dualsense4unix"
    estado.mkdir(parents=True)
    (estado / "partida-que-falhou").write_text("velha\n", encoding="utf-8")
    roteiro = (
        "set -u\n"
        f'case "${{HOME}}" in "{casa}") ;; *) echo "HOME de verdade" >&2; exit 90 ;; esac\n'
        "log() { :; }\nAPP_ID=hefesto-dualsense4unix\n" + _trechos_do_uninstall() + "\n"
    )
    feito = subprocess.run(["bash", "-c", roteiro], capture_output=True, text=True, timeout=30,
                           check=False, env={"HOME": str(casa), "PATH": "/usr/bin:/bin"})
    assert feito.returncode == 0, feito.stderr
    assert not drop_in.exists() and not drop_in.parent.exists()
    assert not partida.exists()
    assert not (estado / "partida-que-falhou").exists()
