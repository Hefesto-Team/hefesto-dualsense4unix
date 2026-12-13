from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Iterable
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.integrations import a_acl_do_login
from hefesto_dualsense4unix.testing import FakeController

NOS_DE_VERDADE = ("/dev/uinput", "/dev/uhid")
TETO_S = 0.5


class _AMaquinaSemOGrupo:

    def __init__(self, monkeypatch: pytest.MonkeyPatch, estado: str | None = "active") -> None:
        self.ao_logind: list[int] = []
        self.ao_dev: list[str] = []
        self.esperas: list[tuple[bool, float]] = []
        self.canos: list[int] = []
        self._estado = estado
        acesso = os.access
        existe = os.path.exists

        def _o_acesso(caminho: Any, modo: int, *args: Any, **kwargs: Any) -> bool:
            texto = os.fsdecode(caminho)
            if texto in NOS_DE_VERDADE:
                self.ao_dev.append(texto)
                return False
            return acesso(caminho, modo, *args, **kwargs)

        def _o_existe(caminho: Any) -> bool:
            if isinstance(caminho, (str, bytes, os.PathLike)):
                texto = os.fsdecode(caminho)
                if texto in NOS_DE_VERDADE:
                    self.ao_dev.append(texto)
                    return True
            return existe(caminho)

        esperar = a_acl_do_login.esperar_a_acl_do_login

        def _a_espera_medida(nos: Iterable[str], prazo_s: float) -> bool:
            comeco = time.monotonic()
            chegou = esperar(nos, prazo_s)
            self.esperas.append((chegou, time.monotonic() - comeco))
            return chegou

        monkeypatch.setattr(os, "access", _o_acesso)
        monkeypatch.setattr(os.path, "exists", _o_existe)
        monkeypatch.setattr(a_acl_do_login, "_estado_da_conta", self._o_logind)
        monkeypatch.setattr(a_acl_do_login, "_abrir_o_olhar", self._o_olhar_que_nao_acorda)
        monkeypatch.setattr(a_acl_do_login, "PRAZO_DA_ACL_DO_LOGIN_S", 1.0)
        monkeypatch.setattr(a_acl_do_login, "esperar_a_acl_do_login", _a_espera_medida)

    def _o_logind(self, uid: int) -> str | None:
        self.ao_logind.append(uid)
        return self._estado

    def _o_olhar_que_nao_acorda(self, _nos: Iterable[str]) -> int:
        leitura, escrita = os.pipe()
        self.canos.append(escrita)
        return leitura

    def fechar(self) -> None:
        for escrita in self.canos:
            os.close(escrita)


async def _um_run_curto(maquina: _AMaquinaSemOGrupo) -> None:
    daemon = Daemon(
        controller=FakeController(transport="usb", states=[]),
        config=DaemonConfig(
            ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
            mouse_emulation_enabled=False, keyboard_emulation_enabled=False,
        ),
    )
    tarefa = asyncio.create_task(daemon.run())
    prazo = time.monotonic() + 10.0
    while not maquina.esperas and not tarefa.done() and time.monotonic() < prazo:
        await asyncio.sleep(0.01)
    daemon.stop()
    await asyncio.wait_for(tarefa, 15.0)


@pytest.fixture
def maquina(monkeypatch: pytest.MonkeyPatch) -> Any:
    aqui = _AMaquinaSemOGrupo(monkeypatch)
    yield aqui
    aqui.fechar()


def test_o_run_da_suite_nao_espera_a_acl_na_maquina_sem_o_grupo(maquina: Any) -> None:
    asyncio.run(_um_run_curto(maquina))
    assert maquina.esperas, "o run não passou pela espera da ACL do login"
    for chegou, esperou in maquina.esperas:
        assert esperou < TETO_S, (
            f"a espera da ACL durou {esperou:.2f} s num run da suíte: leu o /dev de verdade"
        )
        assert chegou, "os nós da suíte não se gravam: o run seguiu sem os nós virtuais"


def test_o_run_da_suite_nao_pergunta_ao_logind(maquina: Any) -> None:
    asyncio.run(_um_run_curto(maquina))
    assert maquina.esperas
    assert maquina.ao_logind == [], "o run da suíte perguntou ao logind de verdade"


def test_a_espera_da_suite_nao_olha_o_dev(maquina: Any) -> None:
    comeco = time.monotonic()
    chegou = a_acl_do_login.esperar_a_acl_do_login(
        a_acl_do_login.NOS_DO_LOGIN, a_acl_do_login.PRAZO_DA_ACL_DO_LOGIN_S
    )
    assert time.monotonic() - comeco < TETO_S
    assert chegou is True
    assert maquina.ao_dev == [], f"a espera perguntou ao /dev de verdade: {maquina.ao_dev}"
    assert a_acl_do_login.NOS_DO_LOGIN == NOS_DE_VERDADE, "a suíte trocou a constante de produção"
