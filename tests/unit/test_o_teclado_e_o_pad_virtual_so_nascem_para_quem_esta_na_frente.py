from __future__ import annotations

import ast
import asyncio
import os
import re
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from hefesto_dualsense4unix.daemon import lifecycle
from hefesto_dualsense4unix.integrations import a_acl_do_login
from hefesto_dualsense4unix.integrations.a_acl_do_login import (
    esperar_a_acl_do_login,
    olhar_a_frente,
)

RAIZ = Path(__file__).resolve().parents[2]
ASSETS = RAIZ / "assets"
LIFECYCLE = RAIZ / "src" / "hefesto_dualsense4unix" / "daemon" / "lifecycle.py"
DOCTOR = RAIZ / "scripts" / "doctor.sh"
INSTALL_UDEV = RAIZ / "scripts" / "install_udev.sh"
SERVICO = ASSETS / "hefesto-dualsense4unix.service"

_DO_NO_VIRTUAL = re.compile(r'KERNEL=="(uinput|uhid)"')
_MODO = re.compile(r'MODE="(\d+)"')

_como_root = pytest.mark.skipif(
    os.geteuid() == 0, reason="root grava todo nó: a espera não tem o que medir"
)


def _linhas_do_no_virtual() -> list[tuple[str, str, str]]:
    achadas: list[tuple[str, str, str]] = []
    for regra in sorted(ASSETS.glob("*.rules")):
        for linha in regra.read_text(encoding="utf-8").splitlines():
            codigo = linha.strip()
            if not codigo or codigo.startswith("#"):
                continue
            casou = _DO_NO_VIRTUAL.search(codigo)
            if casou:
                achadas.append((regra.name, casou.group(1), codigo))
    return achadas


def test_as_regras_do_no_virtual_so_dao_o_uaccess() -> None:
    linhas = _linhas_do_no_virtual()
    assert {no for _, no, _ in linhas} == {"uinput", "uhid"}, linhas
    for nome, _, codigo in linhas:
        assert "GROUP=" not in codigo, (
            f"{nome}: o grupo vale para a conta que ficou atrás (a troca de usuário, o ssh, o "
            f"linger) cria teclado virtual na sessão de quem está na frente: {codigo}"
        )
        modo = _MODO.search(codigo)
        if modo is not None:
            assert int(modo.group(1), 8) & 0o077 == 0, (
                f"{nome}: o modo abre o nó ao grupo ou aos outros: {codigo}"
            )
        assert 'TAG+="uaccess"' in codigo, f"{nome}: sem o uaccess, ninguém na frente abre"


def _o_olhar_anotado(abertos: list[object]) -> Callable[[object], int]:

    def _anotar(nos: object) -> int:
        abertos.append(nos)
        return -1

    return _anotar


def test_o_no_ja_gravavel_volta_na_hora_sem_abrir_o_olhar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no = tmp_path / "uinput"
    no.write_bytes(b"")
    no.chmod(0o600)

    abertos: list[object] = []
    monkeypatch.setattr(a_acl_do_login, "_abrir_o_olhar", _o_olhar_anotado(abertos))
    comeco = time.monotonic()
    assert esperar_a_acl_do_login([str(no)], 5.0) is True
    assert time.monotonic() - comeco < 0.5
    assert abertos == [], "o nó já se gravava e a espera abriu o inotify"


def test_o_no_ausente_nao_se_espera(tmp_path: Path) -> None:
    comeco = time.monotonic()
    assert esperar_a_acl_do_login([str(tmp_path / "uhid")], 5.0) is True
    assert time.monotonic() - comeco < 0.5


@pytest.fixture
def _sessao_a_caminho(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a_acl_do_login, "_estado_da_conta", lambda _uid: "active")


@_como_root
@pytest.mark.parametrize("estado", ["lingering", "offline", "closing", None])
def test_sem_sessao_da_conta_nao_se_espera(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, estado: str | None
) -> None:
    no = tmp_path / "uinput"
    no.write_bytes(b"")
    no.chmod(0o400)

    abertos: list[object] = []
    monkeypatch.setattr(a_acl_do_login, "_estado_da_conta", lambda _uid: estado)
    monkeypatch.setattr(a_acl_do_login, "_abrir_o_olhar", _o_olhar_anotado(abertos))
    comeco = time.monotonic()
    assert esperar_a_acl_do_login([str(no)], 5.0) is False
    assert time.monotonic() - comeco < 0.5
    assert abertos == [], "sem sessão da conta nenhuma ACL vem, e a espera abriu o inotify"


def test_o_estado_da_conta_vem_do_logind_sem_levantar() -> None:
    estado = a_acl_do_login._estado_da_conta(os.getuid())
    assert estado is None or estado.isalpha(), estado


@_como_root
@pytest.mark.usefixtures("_sessao_a_caminho")
def test_o_chmod_no_meio_acorda_a_espera(tmp_path: Path) -> None:
    no = tmp_path / "uhid"
    no.write_bytes(b"")
    no.chmod(0o400)
    antes = no.read_bytes()

    def _a_acl_chega() -> None:
        time.sleep(0.3)
        no.chmod(0o600)

    fio = threading.Thread(target=_a_acl_chega, daemon=True)
    comeco = time.monotonic()
    fio.start()
    try:
        assert esperar_a_acl_do_login([str(no)], 5.0) is True
        esperou = time.monotonic() - comeco
    finally:
        fio.join(5.0)
    assert 0.25 <= esperou < 3.0, f"a ACL chegou em 0,3 s e a espera durou {esperou:.2f} s"
    assert no.read_bytes() == antes, "a espera escreveu no nó"


@_como_root
@pytest.mark.usefixtures("_sessao_a_caminho")
def test_sem_a_acl_volta_falso_no_prazo(tmp_path: Path) -> None:
    no = tmp_path / "uinput"
    no.write_bytes(b"")
    no.chmod(0o400)
    comeco = time.monotonic()
    assert esperar_a_acl_do_login([str(no)], 0.5) is False
    esperou = time.monotonic() - comeco
    assert 0.45 <= esperou < 2.0, esperou


def test_os_nos_e_o_prazo_cabem_na_subida_do_servico() -> None:
    assert a_acl_do_login.NOS_DO_LOGIN == ("/dev/uinput", "/dev/uhid")
    casou = re.search(r"^TimeoutStartSec=(\d+)", SERVICO.read_text(encoding="utf-8"), re.M)
    assert casou is not None
    metade_da_partida = int(casou.group(1)) / 2
    assert metade_da_partida >= a_acl_do_login.PRAZO_DA_ACL_DO_LOGIN_S, (
        "a espera da ACL come a metade do TimeoutStartSec do serviço: o systemd o mataria na subida"
    )


def _a_arvore() -> ast.Module:
    return ast.parse(LIFECYCLE.read_text(encoding="utf-8"))


def _o_run() -> ast.AsyncFunctionDef:
    for no in ast.walk(_a_arvore()):
        if isinstance(no, ast.ClassDef) and no.name == "Daemon":
            for item in no.body:
                if isinstance(item, ast.AsyncFunctionDef) and item.name == "run":
                    return item
    raise AssertionError("Daemon.run sumiu do lifecycle")


def _nome(chamada: ast.Call) -> str:
    alvo = chamada.func
    if isinstance(alvo, ast.Attribute):
        return alvo.attr
    if isinstance(alvo, ast.Name):
        return alvo.id
    return ""


def _awaits(raiz: ast.AST, nome: str) -> list[ast.Await]:
    return [
        no
        for no in ast.walk(raiz)
        if isinstance(no, ast.Await) and isinstance(no.value, ast.Call) and _nome(no.value) == nome
    ]


def _as_esperas_fora_do_laco(raiz: ast.AST) -> list[ast.Await]:
    return [
        no
        for no in _awaits(raiz, "to_thread")
        if isinstance(no.value, ast.Call)
        and any(
            (isinstance(a, ast.Name) and a.id == "esperar_a_acl_do_login")
            or (isinstance(a, ast.Attribute) and a.attr == "esperar_a_acl_do_login")
            for a in no.value.args
        )
    ]


def test_a_subida_espera_a_acl_antes_do_primeiro_subir() -> None:
    run = _o_run()
    subidas = [
        no.lineno
        for no in _awaits(run, "subir")
        if isinstance(no.value, ast.Call)
        and any(isinstance(a, ast.Name) and a.id == "self" for a in no.value.args)
    ]
    assert subidas, "o run não sobe mais os subsystems com subir(self)"
    ajudantes = {
        no.name: no
        for no in _a_arvore().body
        if isinstance(no, ast.AsyncFunctionDef) and _as_esperas_fora_do_laco(no)
    }
    esperas = _as_esperas_fora_do_laco(run) + [
        no for nome in ajudantes for no in _awaits(run, nome)
    ]
    assert esperas, (
        "o run não espera a ACL do login fora do laço (asyncio.to_thread): sem a espera o "
        "primeiro nó virtual perde a corrida contra o logind no boot"
    )
    assert min(e.lineno for e in esperas) < min(subidas), (
        "a espera da ACL vem depois do primeiro subir(self): o pad, o mouse e o teclado já "
        "nasceram sem a ACL"
    )
    texto = " ".join(
        ast.unparse(e) for e in _as_esperas_fora_do_laco(run)
        + [x for a in ajudantes.values() for x in _as_esperas_fora_do_laco(a)]
    )
    assert "NOS_DO_LOGIN" in texto and "PRAZO_DA_ACL_DO_LOGIN_S" in texto, texto


def _doctor(funcao: str, *args: str, env: dict[str, str] | None = None) -> str:
    ambiente = {**os.environ, "DOCTOR_SH": str(DOCTOR), **(env or {})}
    roteiro = f'args=("$@"); set --; source "$DOCTOR_SH"; {funcao} "${{args[@]}}"'
    saida = subprocess.run(
        ["bash", "-c", roteiro, "_", *args],
        capture_output=True,
        text=True,
        env=ambiente,
        timeout=30,
        check=False,
    )
    return saida.stdout + saida.stderr


def test_o_doctor_passa_com_a_acl_de_quem_esta_na_frente(tmp_path: Path) -> None:
    no = tmp_path / "uinput"
    no.write_bytes(b"")
    no.chmod(0o600)
    saida = _doctor("_o_no_so_abre_a_quem_esta_na_frente", str(no), "gamepad virtual")
    assert "[ OK ]" in saida and "[WARN]" not in saida, saida
    assert "corrida" not in saida, saida


def _no_aberto_ao_grupo(pasta: Path) -> tuple[Path, str]:
    no = pasta / "uhid"
    no.write_bytes(b"")
    no.chmod(0o660)
    grupo = subprocess.run(
        ["stat", "-c", "%G", str(no)], capture_output=True, text=True, check=True
    ).stdout.strip()
    return no, grupo


def _ambiente_da_regra(grupo: str, regras: Path) -> dict[str, str]:
    return {
        "HEFESTO_DOCTOR_GRUPO_DA_REGRA_ANTIGA": grupo,
        "HEFESTO_DOCTOR_REGRAS_UDEV": str(regras),
    }


def test_o_doctor_avisa_o_no_que_ainda_abre_ao_grupo(tmp_path: Path) -> None:
    no, grupo = _no_aberto_ao_grupo(tmp_path)
    regras = tmp_path / "rules.d"
    regras.mkdir()
    (regras / "71-uhid.rules").write_text(
        f'KERNEL=="uhid", SUBSYSTEM=="misc", MODE="0660", GROUP="{grupo}", TAG+="uaccess"\n',
        encoding="utf-8",
    )
    saida = _doctor(
        "_o_no_so_abre_a_quem_esta_na_frente",
        str(no),
        "vibração nas duas máscaras",
        env=_ambiente_da_regra(grupo, regras),
    )
    assert "[WARN]" in saida and "install_udev.sh" in saida, saida


def test_o_doctor_nao_pede_reinstalar_com_a_regra_nova_e_o_no_do_boot(tmp_path: Path) -> None:
    no, grupo = _no_aberto_ao_grupo(tmp_path)
    regras = tmp_path / "rules.d"
    regras.mkdir()
    (regras / "71-uhid.rules").write_text(
        'KERNEL=="uhid", SUBSYSTEM=="misc", TAG+="uaccess"\n', encoding="utf-8"
    )
    saida = _doctor(
        "_o_no_so_abre_a_quem_esta_na_frente",
        str(no),
        "vibração nas duas máscaras",
        env=_ambiente_da_regra(grupo, regras),
    )
    assert "[WARN]" not in saida and "install_udev.sh" not in saida, saida
    assert "próximo boot" in saida, saida


def test_o_doctor_le_a_regra_que_o_udev_usa(tmp_path: Path) -> None:
    no, grupo = _no_aberto_ao_grupo(tmp_path)
    etc, pacote = tmp_path / "etc", tmp_path / "pacote"
    etc.mkdir()
    pacote.mkdir()
    (pacote / "71-uhid.rules").write_text(
        f'KERNEL=="uhid", SUBSYSTEM=="misc", MODE="0660", GROUP="{grupo}", TAG+="uaccess"\n',
        encoding="utf-8",
    )
    ambiente = {"HEFESTO_DOCTOR_GRUPO_DA_REGRA_ANTIGA": grupo,
                "HEFESTO_DOCTOR_REGRAS_UDEV": f"{etc} {pacote}"}
    saida = _doctor("_o_no_so_abre_a_quem_esta_na_frente", str(no), "vibração", env=ambiente)
    assert "[WARN]" in saida and str(pacote) in saida, saida
    (etc / "71-uhid.rules").write_text(
        'KERNEL=="uhid", SUBSYSTEM=="misc", TAG+="uaccess"\n', encoding="utf-8"
    )
    saida = _doctor("_o_no_so_abre_a_quem_esta_na_frente", str(no), "vibração", env=ambiente)
    assert "[WARN]" not in saida and "próximo boot" in saida, saida


class _DaemonDoBootComLinger:

    def __init__(self) -> None:
        self.config = lifecycle.DaemonConfig()
        self.config.mouse_emulation_enabled = False
        self.config.gamepad_emulation_enabled = True
        self.config.keyboard_emulation_enabled = True
        self._stop_event = asyncio.Event()
        self._keyboard_device: object | None = None
        self._o_olhar_da_acl: asyncio.Task[None] | None = None
        self.subidos: list[str] = []
        self.tabelas = 0

    def _start_mouse_emulation(self) -> bool:
        self.subidos.append("mouse")
        return True

    def _start_gamepad_emulation(self) -> bool:
        self.subidos.append("gamepad")
        return True

    def _start_keyboard_emulation(self) -> bool:
        self.subidos.append("keyboard")
        self._keyboard_device = object()
        return True

    def _levar_a_tabela_ao_teclado_novo(self) -> None:
        self.tabelas += 1


@_como_root
def test_o_boot_com_linger_sobe_os_nos_quando_a_conta_chega_a_frente(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Medido em 07/12/2026 nesta máquina: o serviço subiu aos 23,6 s (linger) e o login veio aos
    41,5 s; o pad do boot nasceu aos 27,8 s só pelo grupo. Sem o grupo, a ACL chega no login."""
    nos = (tmp_path / "uinput", tmp_path / "uhid")
    for no in nos:
        no.write_bytes(b"")
        no.chmod(0o400)
    monkeypatch.setattr(a_acl_do_login, "NOS_DO_LOGIN", tuple(map(str, nos)))
    monkeypatch.setattr(a_acl_do_login, "_estado_da_conta", lambda _uid: "lingering")
    daemon = _DaemonDoBootComLinger()

    async def _o_login() -> None:
        comeco = time.monotonic()
        await lifecycle._a_acl_do_login_antes_do_primeiro_no(daemon)
        assert time.monotonic() - comeco < 0.5, "sem sessão da conta a subida não espera"
        assert daemon.subidos == []
        await asyncio.sleep(0.2)
        for no in nos:
            no.chmod(0o600)
        tarefa = daemon._o_olhar_da_acl
        assert tarefa is not None, "sem a ACL na subida, nada ficou olhando o login"
        prazo = time.monotonic() + 3.0
        while daemon.tabelas == 0 and time.monotonic() < prazo:
            await asyncio.sleep(0.05)
        daemon._stop_event.set()
        await asyncio.wait_for(tarefa, 3.0)

    asyncio.run(_o_login())
    assert daemon.subidos == ["gamepad", "keyboard"], daemon.subidos
    assert daemon.tabelas == 1, "o teclado que nasceu depois não recebeu a tabela do perfil"


async def _a_primeira_chegada(nos: list[str], parada: asyncio.Event) -> bool:
    chegou: list[bool] = []

    async def _na_borda(na_frente: bool) -> None:
        chegou.append(na_frente)
        parada.set()

    await olhar_a_frente(nos, parada, _na_borda, estava_na_frente=False)
    return chegou == [True]


@_como_root
def test_a_parada_solta_o_olhar_que_espera_a_acl(tmp_path: Path) -> None:
    no = tmp_path / "uhid"
    no.write_bytes(b"")
    no.chmod(0o400)
    abertos_antes = len(os.listdir("/proc/self/fd"))

    async def _parar() -> bool:
        parada = asyncio.Event()
        asyncio.get_running_loop().call_later(0.2, parada.set)
        return await asyncio.wait_for(_a_primeira_chegada([str(no)], parada), 3.0)

    assert asyncio.run(_parar()) is False
    assert len(os.listdir("/proc/self/fd")) <= abertos_antes, "o inotify ficou aberto na parada"


@_como_root
def test_a_acl_que_chega_depois_acorda_pelo_inotify(tmp_path: Path) -> None:
    no = tmp_path / "uinput"
    no.write_bytes(b"")
    no.chmod(0o400)

    async def _chega() -> tuple[bool, float]:
        loop = asyncio.get_running_loop()
        loop.call_later(0.3, no.chmod, 0o600)
        comeco = time.monotonic()
        ok = await asyncio.wait_for(_a_primeira_chegada([str(no)], asyncio.Event()), 3.0)
        return ok, time.monotonic() - comeco

    ok, esperou = asyncio.run(_chega())
    assert ok is True
    assert 0.25 <= esperou < 2.0, esperou
