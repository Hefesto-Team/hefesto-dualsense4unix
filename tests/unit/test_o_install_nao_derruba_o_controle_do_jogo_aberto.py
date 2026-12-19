from __future__ import annotations

import asyncio
import fcntl
import hashlib
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions import troca_no_fim_do_jogo as troca
from hefesto_dualsense4unix.broker.hidraw_broker import BrokerState
from hefesto_dualsense4unix.daemon import lifecycle
from hefesto_dualsense4unix.integrations import quem_o_jogo_le, uhid_gamepad

RAIZ = Path(__file__).resolve().parents[2]
CAMADA = RAIZ / "scripts/lib/camada_de_maquina.sh"
PID_ACIMA_DO_TETO_DO_KERNEL = "4999999"


def _funcao(texto: str, nome: str) -> str:
    inicio = texto.index(f"{nome}() {{")
    fim = texto.index("\n}\n", inicio) + 3
    return texto[inicio:fim]


def _proc(tmp_path: Path, *, jogo: bool) -> Path:
    raiz = tmp_path / ("proc-com-jogo" if jogo else "proc-sem-jogo")
    (raiz / PID_ACIMA_DO_TETO_DO_KERNEL).mkdir(parents=True)
    ambiente = b"HOME=/x\0"
    if jogo:
        ambiente += quem_o_jogo_le.ENV_DO_JOGO.encode() + b"=/compat/1234\0"
    (raiz / PID_ACIMA_DO_TETO_DO_KERNEL / "environ").write_bytes(ambiente)
    (raiz / "self").mkdir()
    return raiz


def _install_broker_host(
    tmp_path: Path, *, jogo: bool, ja_pendente: str = ""
) -> tuple[list[str], Path]:
    texto = CAMADA.read_text(encoding="utf-8")
    diario = tmp_path / "sudo.txt"
    pendencia = tmp_path / "runtime" / "troca-no-fim-do-jogo"
    if ja_pendente:
        pendencia.parent.mkdir(parents=True, exist_ok=True)
        pendencia.write_text(ja_pendente, encoding="utf-8")
    roteiro = "\n".join([
        _funcao(texto, "jogo_em_cena"),
        _funcao(texto, "arquivo_da_troca_adiada"),
        _funcao(texto, "adiar_para_o_fim_do_jogo"),
        _funcao(texto, "cumprir_a_troca"),
        _funcao(texto, "install_broker_host"),
        f'sudo() {{ printf "%s\\n" "$*" >> "{diario}"; return 0; }}',
        "warn() { :; }",
        "_render_broker_units() { return 0; }",
        "SKIP_UDEV=0",
        "install_broker_host",
    ])
    ambiente = {
        **os.environ,
        "ROOT_DIR": str(RAIZ),
        "HOME": str(tmp_path / "lar"),
        "HEFESTO_RAIZ_PROC": str(_proc(tmp_path, jogo=jogo)),
        "HEFESTO_TROCA_NO_FIM_DO_JOGO": str(pendencia),
    }
    feito = subprocess.run(["bash", "-c", roteiro], env=ambiente, capture_output=True,
                           text=True, check=False, timeout=60)
    assert feito.returncode == 0, feito.stderr
    linhas = diario.read_text(encoding="utf-8").splitlines() if diario.exists() else []
    return linhas, pendencia


def test_com_jogo_aberto_o_broker_nao_morre_e_a_troca_espera(tmp_path: Path) -> None:
    chamadas, pendencia = _install_broker_host(tmp_path, jogo=True)
    assert not [c for c in chamadas if "SIGKILL" in c or "restart" in c], chamadas
    assert any("install -Dm755" in c for c in chamadas), "o binário novo vai ao disco igual"
    assert pendencia.read_text(encoding="utf-8").split() == ["broker"]


def test_sem_jogo_o_broker_troca_na_hora_como_antes(tmp_path: Path) -> None:
    chamadas, pendencia = _install_broker_host(tmp_path, jogo=False)
    assert any("kill -s SIGKILL hefesto-hidraw-broker.service" in c for c in chamadas)
    assert any("restart hefesto-hidraw-broker.service" in c for c in chamadas)
    assert not pendencia.exists()


def test_o_install_sem_jogo_cumpre_a_troca_que_um_anterior_adiou(tmp_path: Path) -> None:
    chamadas, pendencia = _install_broker_host(tmp_path, jogo=False, ja_pendente="broker\ndaemon\n")
    assert any("restart hefesto-hidraw-broker.service" in c for c in chamadas)
    assert pendencia.read_text(encoding="utf-8").split() == ["daemon"]


def test_cumprir_o_ultimo_item_apaga_a_pendencia(tmp_path: Path) -> None:
    texto = CAMADA.read_text(encoding="utf-8")
    pendencia = tmp_path / "rt" / "troca"
    roteiro = "".join(_funcao(texto, f) for f in (
        "arquivo_da_troca_adiada", "adiar_para_o_fim_do_jogo", "cumprir_a_troca",
    )) + "adiar_para_o_fim_do_jogo daemon\ncumprir_a_troca recarga\ncumprir_a_troca daemon\n"
    subprocess.run(["bash", "-c", roteiro], check=True, timeout=30,
                   env={**os.environ, "HEFESTO_TROCA_NO_FIM_DO_JOGO": str(pendencia)})
    assert not pendencia.exists()


def test_a_pendencia_nao_repete_o_item(tmp_path: Path) -> None:
    texto = CAMADA.read_text(encoding="utf-8")
    pendencia = tmp_path / "rt" / "troca"
    roteiro = "".join(_funcao(texto, f) for f in (
        "arquivo_da_troca_adiada", "adiar_para_o_fim_do_jogo",
    )) + (
        "adiar_para_o_fim_do_jogo broker\nadiar_para_o_fim_do_jogo daemon\n"
        "adiar_para_o_fim_do_jogo broker\n"
    )
    subprocess.run(["bash", "-c", roteiro], check=True, timeout=30,
                   env={**os.environ, "HEFESTO_TROCA_NO_FIM_DO_JOGO": str(pendencia)})
    assert pendencia.read_text(encoding="utf-8").split() == ["broker", "daemon"]


@pytest.mark.parametrize("jogo", [True, False])
def test_a_pergunta_do_install_e_a_do_produto(tmp_path: Path, jogo: bool) -> None:
    raiz = _proc(tmp_path, jogo=jogo)
    esperado = 0 if jogo else quem_o_jogo_le.SEM_JOGO
    assert quem_o_jogo_le.main(["--ha-jogo", "--proc", str(raiz)]) == esperado
    feito = subprocess.run(
        ["python3", "-I", str(RAIZ / "src/hefesto_dualsense4unix/integrations/quem_o_jogo_le.py"),
         "--ha-jogo", "--proc", str(raiz)],
        capture_output=True, check=False, timeout=30,
    )
    assert feito.returncode == esperado, feito.stderr


def _processo_do_proton(
    raiz: Path, pid: int, comm: str, *, prefixo: str = "/compat/ferramenta",
    descritores: tuple[str, ...] | None = ("/dev/null",), extra: bytes = b"",
) -> None:
    pasta = raiz / str(pid)
    pasta.mkdir(parents=True)
    (pasta / "comm").write_text(f"{comm}\n", encoding="utf-8")
    (pasta / "cmdline").write_bytes(comm.encode() + b"\0")
    (pasta / "stat").write_text(f"{pid} ({comm}) S 1 1", encoding="utf-8")
    ambiente = f"{quem_o_jogo_le.ENV_DO_JOGO}={prefixo}\0".encode()
    (pasta / "environ").write_bytes(ambiente + extra)
    if descritores is None:
        return
    (pasta / "fd").mkdir()
    for numero, alvo in enumerate(descritores):
        (pasta / "fd" / str(numero)).symlink_to(alvo)


def _ha_jogo(raiz: Path, tmp_path: Path) -> bool:
    vazia = str(tmp_path / "sem-aparelho")
    return quem_o_jogo_le.ha_jogo_aberto(str(raiz), vazia, vazia, meu_pid=1)


def test_o_compilador_que_ficou_no_wine_nao_conta_como_jogo(tmp_path: Path) -> None:
    raiz = tmp_path / "proc"
    for pid, comm in enumerate(
        ("wineserver", "services.exe", "winedevice.exe", "VBCSCompiler.ex"), start=4999990
    ):
        _processo_do_proton(raiz, pid, comm)
    assert not _ha_jogo(raiz, tmp_path)


@pytest.mark.parametrize("video", ["/dev/dri/renderD128", "/dev/nvidiactl"])
def test_o_prefixo_que_usa_a_placa_de_video_conta_por_inteiro(tmp_path: Path, video: str) -> None:
    raiz = tmp_path / "proc"
    _processo_do_proton(raiz, 4999990, "winedevice.exe")
    _processo_do_proton(raiz, 4999991, "Jogo.exe", descritores=("/dev/null", video))
    _processo_do_proton(raiz, 4999992, "winedevice.exe", prefixo="/compat/outra-ferramenta")
    assert _ha_jogo(raiz, tmp_path)
    conta = {
        pid: quem_o_jogo_le.conta_como_jogo(
            "winedevice.exe", "winedevice.exe", pid=pid, meu_pid=1, raiz_proc=str(raiz))
        for pid in (4999990, 4999992)
    }
    assert conta == {4999990: True, 4999992: False}


@pytest.mark.parametrize("extra", [b"SteamGameId=1234\0", b"UMU_ID=umu-1234\0"])
def test_o_jogo_que_ainda_nao_abriu_o_video_conta_pela_identidade(
    tmp_path: Path, extra: bytes
) -> None:
    raiz = tmp_path / "proc"
    _processo_do_proton(raiz, 4999990, "Jogo.exe", extra=extra)
    _processo_do_proton(raiz, 4999991, "winedevice.exe")
    assert _ha_jogo(raiz, tmp_path)


def test_sem_poder_ler_os_descritores_o_prefixo_conta_como_jogo(tmp_path: Path) -> None:
    raiz = tmp_path / "proc"
    _processo_do_proton(raiz, 4999990, "Jogo.exe", descritores=None)
    assert _ha_jogo(raiz, tmp_path)


def _maquina_com_o_pad(tmp_path: Path, comm: str, cmdline: str, cgroup: str) -> list[str]:
    hid = tmp_path / "sys/class/hidraw/hidraw7/device"
    hid.mkdir(parents=True)
    (hid / "uevent").write_text("HID_PHYS=hefesto-vpad-1\nHID_UNIQ=02:fe:00:00:00:01\n")
    (tmp_path / "dev").mkdir()
    (tmp_path / "dev/hidraw7").write_bytes(b"")
    pasta = tmp_path / "proc/700"
    (pasta / "fd").mkdir(parents=True)
    (pasta / "comm").write_text(comm + "\n")
    (pasta / "cmdline").write_bytes(cmdline.replace(" ", "\0").encode() + b"\0")
    (pasta / "environ").write_bytes(b"HOME=/x\0")
    (pasta / "cgroup").write_text(cgroup)
    (pasta / "stat").write_text(f"700 ({comm}) S 1 700\n")
    (pasta / "fd/3").symlink_to(tmp_path / "dev/hidraw7")
    return [str(tmp_path / r) for r in ("proc", "sys", "dev")]


_EMULADOR = ("retroarch", "/usr/bin/retroarch -L snes9x",
             "0::/user.slice/user-1000.slice/user@1000.service/app.slice/app-r-1.scope\n")
_DE_FUNDO = ("sunshine", "/usr/bin/sunshine",
             "0::/user.slice/user-1000.slice/user@1000.service/app.slice/sunshine.service\n")
_MONITOR_DE_ATIVIDADE = (
    "aw-watcher-afk",
    "/opt/activitywatch/aw-watcher-afk/aw-watcher-afk",
    "0::/user.slice/user-1000.slice/session-c2.scope\n",
)


def test_o_install_ve_o_emulador_que_segura_o_pad(tmp_path: Path) -> None:
    proc, sys_, dev = _maquina_com_o_pad(tmp_path, *_EMULADOR)
    argv = ["--ha-jogo", "--proc", proc, "--sys", sys_, "--dev", dev]
    assert quem_o_jogo_le.main(argv) == 0
    ambiente = {k: v for k, v in os.environ.items()
                if k not in ("XDG_RUNTIME_DIR", "WAYLAND_DISPLAY")}
    feito = subprocess.run(
        ["python3", "-I", str(RAIZ / "src/hefesto_dualsense4unix/integrations/quem_o_jogo_le.py"),
         *argv],
        capture_output=True, check=False, timeout=30, env=ambiente,
    )
    assert feito.returncode == 0, feito.stderr


@pytest.mark.parametrize(
    ("comm", "cmdline"),
    [
        ("aw-watcher-afk", "/opt/activitywatch/aw-watcher-afk/aw-watcher-afk"),
        ("python3", "/usr/bin/python3 /usr/bin/aw-watcher-input"),
    ],
)
def test_monitor_de_atividade_no_pad_nao_conta_como_jogo_aberto(
    tmp_path: Path, comm: str, cmdline: str
) -> None:
    proc, sys_, dev = _maquina_com_o_pad(
        tmp_path, comm, cmdline, "0::/user.slice/user-1000.slice/session-c2.scope\n"
    )
    argv = ["--ha-jogo", "--proc", proc, "--sys", sys_, "--dev", dev]
    assert quem_o_jogo_le.main(argv) == quem_o_jogo_le.SEM_JOGO
    ambiente = {k: v for k, v in os.environ.items()
                if k not in ("XDG_RUNTIME_DIR", "WAYLAND_DISPLAY")}
    feito = subprocess.run(
        ["python3", "-I", str(RAIZ / "src/hefesto_dualsense4unix/integrations/quem_o_jogo_le.py"),
         *argv],
        capture_output=True, check=False, timeout=30, env=ambiente,
    )
    assert feito.returncode == quem_o_jogo_le.SEM_JOGO, feito.stderr


@pytest.mark.parametrize(
    ("leitor", "sai"),
    [(_EMULADOR, False), (_DE_FUNDO, True), (_MONITOR_DE_ATIVIDADE, True)],
)
def test_o_leitor_de_fundo_no_pad_nao_prende_a_troca_adiada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, leitor: tuple[str, str, str], sai: bool
) -> None:
    proc, sys_, dev = _maquina_com_o_pad(tmp_path, *leitor)
    for nome, raiz in (("RAIZ_PROC", proc), ("RAIZ_SYS", sys_), ("RAIZ_DEV", dev)):
        monkeypatch.setattr(quem_o_jogo_le, nome, raiz)
    monkeypatch.setattr(quem_o_jogo_le, "RAIZ_RUNTIME", str(tmp_path))
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("daemon\n", encoding="utf-8")
    disparos: list[list[str]] = []
    monkeypatch.setattr(troca, "disparar", lambda itens: disparos.append(list(itens)))
    daemon = type("Daemon", (), {})()
    for instante in (0.0, 10.0):
        asyncio.run(lifecycle._a_troca_que_o_jogo_adiou(daemon, relogio=lambda i=instante: i))
    assert disparos == ([["daemon"]] if sai else [])


def test_a_vigia_sobe_numa_unidade_propria_so_com_pendencia(tmp_path: Path) -> None:
    texto = CAMADA.read_text(encoding="utf-8")
    pendencia = tmp_path / "rt" / "troca"
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    diario = tmp_path / "systemd-run.txt"
    (bin_ / "systemd-run").write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{diario}"\n')
    (bin_ / "systemd-run").chmod(0o755)
    python = tmp_path / "python"
    python.write_text("#!/bin/sh\n")
    python.chmod(0o755)
    roteiro = "".join(_funcao(texto, f) for f in (
        "arquivo_da_troca_adiada", "adiar_para_o_fim_do_jogo", "vigiar_o_fim_do_jogo",
    )) + (
        f'vigiar_o_fim_do_jogo "{python}"\n'
        "adiar_para_o_fim_do_jogo daemon\n"
        f'vigiar_o_fim_do_jogo "{python}"\n'
    )
    subprocess.run(["bash", "-c", roteiro], check=True, timeout=30, env={
        **os.environ, "PATH": f"{bin_}:{os.environ['PATH']}",
        "HEFESTO_TROCA_NO_FIM_DO_JOGO": str(pendencia),
    })
    chamadas = diario.read_text(encoding="utf-8").splitlines()
    assert len(chamadas) == 1, chamadas
    assert "--user" in chamadas[0] and "--unit=hefesto-troca-no-fim-do-jogo" in chamadas[0]
    assert f"--setenv=HEFESTO_TROCA_NO_FIM_DO_JOGO={pendencia}" in chamadas[0]
    assert chamadas[0].endswith("hefesto_dualsense4unix.app.actions.troca_no_fim_do_jogo --esperar")


def _estado(tmp_path: Path, binario: Path) -> BrokerState:
    return BrokerState(
        allowed_uid=os.getuid(),
        ops=object(),
        validator=lambda _n: None,
        dev_root="/dev",
        log=lambda *_a, **_k: None,
        sleep_fn=lambda _s: None,
        binario=str(binario),
        marca_do_reinicio=str(tmp_path / "run" / "reinicio-sem-abrir"),
    )


def test_o_broker_com_o_mesmo_binario_nao_troca(tmp_path: Path) -> None:
    binario = tmp_path / "hefesto-hidraw-broker"
    binario.write_text("velho", encoding="utf-8")
    estado = _estado(tmp_path, binario)
    assert estado._cmd_trocar_se_mudou()["troca"] is False
    assert not estado.trocar
    assert not (tmp_path / "run" / "reinicio-sem-abrir").exists()


def test_o_broker_com_binario_novo_sai_sem_abrir_os_nos(tmp_path: Path) -> None:
    binario = tmp_path / "hefesto-hidraw-broker"
    binario.write_text("velho", encoding="utf-8")
    estado = _estado(tmp_path, binario)
    binario.write_text("novo", encoding="utf-8")
    assert hashlib.sha256(b"novo").hexdigest() != estado._sha_do_binario
    resposta = estado._cmd_trocar_se_mudou()
    assert resposta["ok"] and resposta["troca"] is True
    assert estado.trocar
    assert (tmp_path / "run" / "reinicio-sem-abrir").is_file()


def test_a_troca_colhe_na_ordem_e_ignora_o_estranho() -> None:
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("recarga\nlixo\ndaemon\nbroker\n", encoding="utf-8")
    assert troca.colher_a_troca() == ["broker", "daemon", "recarga"]
    assert not troca.troca_pendente()


def test_a_troca_aplica_o_broker_antes_do_daemon() -> None:
    ordem: list[str] = []

    def rodar(cmd: Any) -> bool:
        ordem.append("daemon" if "restart" in cmd else "recarga")
        return True

    def broker() -> bool:
        ordem.append("broker")
        return True

    feitos = troca.aplicar(["recarga", "broker", "daemon"], pedir_ao_broker=broker, rodar=rodar,
                           jogo_aberto=lambda: False)
    assert ordem == feitos == ["broker", "daemon", "recarga"]


def test_o_jogo_que_abre_depois_da_colheita_fica_com_o_controle() -> None:
    respostas = iter([False, True])
    ordem: list[str] = []
    feitos = troca.aplicar(
        ["broker", "daemon", "recarga"],
        pedir_ao_broker=lambda: ordem.append("broker") is None,
        rodar=lambda cmd: ordem.append(" ".join(cmd)) is None,
        jogo_aberto=lambda: next(respostas),
    )
    assert feitos == ordem == ["broker"]
    assert troca.arquivo_da_troca().read_text(encoding="utf-8").split() == ["daemon", "recarga"]


def test_a_espera_conta_o_jogo_fechado_de_vez() -> None:
    espera = troca.EsperaSemJogo(espera_s=10.0)
    assert not espera.fechou_de_vez(False, 0.0)
    assert not espera.fechou_de_vez(False, 9.0)
    assert not espera.fechou_de_vez(True, 9.5)
    assert not espera.fechou_de_vez(False, 12.0)
    assert not espera.fechou_de_vez(False, 21.0)
    assert espera.fechou_de_vez(False, 22.0)


def test_a_colheita_e_de_um_so() -> None:
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("daemon\n", encoding="utf-8")
    assert troca.colher_a_troca() == ["daemon"]
    assert troca.colher_a_troca() == []
    assert not list(troca.arquivo_da_troca().parent.glob(".*colhida*"))


def test_a_vigia_espera_o_jogo_fechar_de_vez_troca_e_sai() -> None:
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("broker\ndaemon\n", encoding="utf-8")
    agora = [0.0]
    jogo = {0.0: True, 2.0: True, 4.0: False, 6.0: True}
    aplicados: list[list[str]] = []

    def aplicar_os(itens: Any) -> list[str]:
        aplicados.append(list(itens))
        return list(itens)

    rc = troca.esperar(
        jogo_aberto=lambda: jogo.get(agora[0], False),
        aplicar_os=aplicar_os,
        relogio=lambda: agora[0],
        dormir=lambda s: agora.__setitem__(0, agora[0] + s),
        prazo_s=600.0,
    )
    assert rc == 0
    assert aplicados == [["broker", "daemon"]]
    assert agora[0] >= 8.0 + troca.ESPERA_SEM_JOGO_S
    assert not troca.troca_pendente()


def test_a_vigia_sai_no_prazo_e_deixa_a_pendencia() -> None:
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("daemon\n", encoding="utf-8")
    agora = [0.0]
    rc = troca.esperar(
        jogo_aberto=lambda: True,
        aplicar_os=lambda itens: pytest.fail("trocou com o jogo aberto"),
        relogio=lambda: agora[0],
        dormir=lambda s: agora.__setitem__(0, agora[0] + s),
        prazo_s=60.0,
    )
    assert rc == 0
    assert troca.troca_pendente()


def test_a_segunda_vigia_sai_sem_tocar_em_nada() -> None:
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("daemon\n", encoding="utf-8")
    trava = troca.arquivo_da_troca().with_name(f".{troca.ARQUIVO}.vigia")
    with open(trava, "w") as primeira:
        fcntl.flock(primeira, fcntl.LOCK_EX)
        rc = troca.esperar(
            jogo_aberto=lambda: pytest.fail("a segunda vigia perguntou pelo jogo"),
            aplicar_os=lambda itens: pytest.fail("a segunda vigia trocou"),
            dormir=lambda s: pytest.fail("a segunda vigia esperou"),
        )
    assert rc == 0
    assert troca.troca_pendente()


@pytest.mark.parametrize("jogo", [True, False])
def test_o_daemon_dispara_a_troca_so_com_o_jogo_fechado(
    monkeypatch: pytest.MonkeyPatch, jogo: bool
) -> None:
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("broker\ndaemon\n", encoding="utf-8")
    disparos: list[list[str]] = []
    monkeypatch.setattr(uhid_gamepad, "JOGO_ABERTO", lambda: jogo)
    monkeypatch.setattr(troca, "disparar", lambda itens: disparos.append(list(itens)))
    daemon = type("Daemon", (), {})()
    for instante in (0.0, 2.0, 4.0):
        asyncio.run(lifecycle._a_troca_que_o_jogo_adiou(daemon, relogio=lambda i=instante: i))
    assert disparos == []
    for instante in (10.0, 12.0):
        asyncio.run(lifecycle._a_troca_que_o_jogo_adiou(daemon, relogio=lambda i=instante: i))
    if jogo:
        assert disparos == []
        assert troca.troca_pendente()
    else:
        assert disparos == [["broker", "daemon"]]
        assert not troca.troca_pendente()


def test_o_disparo_que_falha_devolve_a_pendencia(monkeypatch: pytest.MonkeyPatch) -> None:
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("daemon\nrecarga\n", encoding="utf-8")
    monkeypatch.setattr(uhid_gamepad, "JOGO_ABERTO", lambda: False)

    def falha(itens: Any) -> None:
        raise OSError("sem systemd-run")

    monkeypatch.setattr(troca, "disparar", falha)
    daemon = type("Daemon", (), {})()
    for instante in (0.0, 10.0):
        asyncio.run(lifecycle._a_troca_que_o_jogo_adiou(daemon, relogio=lambda i=instante: i))
    assert troca.arquivo_da_troca().read_text(encoding="utf-8").split() == ["daemon", "recarga"]
