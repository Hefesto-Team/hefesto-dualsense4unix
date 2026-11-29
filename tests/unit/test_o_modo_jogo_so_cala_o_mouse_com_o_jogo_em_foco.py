"""D-2911-O-MODO-JOGO-E-ENQUANTO-O-JOGO-ESTA-EM-FOCO — o «modo jogo» do perfil segue o foco.

O perfil de jogo com `suppress_desktop_emulation` cala o mouse e o teclado do desktop só com o jogo
em foco; fora dele (área de trabalho, a interface) os devolve, e o foco de volta no jogo cala de
novo. O gesto manual vence até a próxima troca de perfil. Não recria nem para o pad virtual.
"""
from __future__ import annotations

import ast
import asyncio
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

import pytest

from hefesto_dualsense4unix.daemon import lifecycle as lifecycle_mod
from hefesto_dualsense4unix.daemon.lifecycle import (
    FOLGA_FORA_DO_JOGO_SEC,
    LEITURA_DO_FOCO_DA_SUPRESSAO_SEC,
    SEGUIU_CALOU,
    SEGUIU_IGUAL,
    SEGUIU_ESPERA,
    SEGUIU_SEM_LEITURA,
    SEGUIU_SEM_OPINIAO,
    SEGUIU_SOLTOU,
    Daemon,
)
from hefesto_dualsense4unix.profiles.schema import (
    MatchAny,
    MatchCriteria,
    Profile,
    ProfileModeConfig,
)
from hefesto_dualsense4unix.integrations import jogos_locais
from hefesto_dualsense4unix.testing import FakeController

JOGO = "steam_app_2455140"
AREA_DE_TRABALHO = "cosmic-files"
A_INTERFACE = "hefesto-dualsense4unix"
JOGO_DE_LANCADOR = "jogo-de-lancador.x86_64"
_A_PORTA_DO_CADERNO = jogos_locais.jogos_de_janela_prontos


class _Relogio:
    def __init__(self) -> None:
        self.agora = 1000.0

    def monotonic(self) -> float:
        return self.agora

    def passa(self, seg: float) -> None:
        self.agora += seg


@pytest.fixture
def relogio(monkeypatch: pytest.MonkeyPatch) -> _Relogio:
    falso = _Relogio()
    monkeypatch.setattr(lifecycle_mod, "time", SimpleNamespace(monotonic=falso.monotonic))
    return falso


@pytest.fixture(autouse=True)
def _sem_notificacao(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    avisos: list[bool] = []
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.desktop_notifications."
        "notify_emulation_suppressed",
        avisos.append,
    )
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.jogos_locais.jogos_de_janela_prontos", lambda: []
    )
    return avisos


@pytest.fixture
def daemon() -> Daemon:
    return Daemon(controller=FakeController())


def _perfil_de_jogo(flavor: Literal["dualsense", "xbox"] = "dualsense") -> Profile:
    return Profile(
        name="jogo_com_modo_jogo",
        match=MatchCriteria(window_class=[JOGO]),
        priority=80,
        suppress_desktop_emulation=True,
        mode=ProfileModeConfig(kind="gamepad", gamepad_flavor=flavor, caminho=flavor),
    )


def _foco(daemon: Daemon, classe: str) -> None:
    daemon.store.record_window_detect_read("x11", classe)


def _passa_e_segue(daemon: Daemon, relogio: _Relogio, seg: float) -> str:
    relogio.passa(seg)
    return daemon.seguir_o_foco_na_supressao()


def _fora_do_jogo_ate_soltar(daemon: Daemon, relogio: _Relogio) -> str:
    daemon.seguir_o_foco_na_supressao()
    espera = FOLGA_FORA_DO_JOGO_SEC + LEITURA_DO_FOCO_DA_SUPRESSAO_SEC
    return _passa_e_segue(daemon, relogio, espera)


def test_foco_na_area_de_trabalho_devolve_e_foco_no_jogo_cala(
    relogio: _Relogio, daemon: Daemon
) -> None:
    """D-2911-O-MODO-JOGO-E-ENQUANTO-O-JOGO-ESTA-EM-FOCO."""
    _foco(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    assert daemon._emulation_suppressed is True

    _foco(daemon, AREA_DE_TRABALHO)
    assert _fora_do_jogo_ate_soltar(daemon, relogio) == SEGUIU_SOLTOU
    assert daemon._emulation_suppressed is False

    _foco(daemon, JOGO)
    assert _passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC) == SEGUIU_CALOU
    assert daemon._emulation_suppressed is True


def test_a_interface_em_foco_devolve_o_mouse(relogio: _Relogio, daemon: Daemon) -> None:
    _foco(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    _foco(daemon, A_INTERFACE)
    _fora_do_jogo_ate_soltar(daemon, relogio)
    assert daemon._emulation_suppressed is False


def test_o_pisca_do_alt_tab_nao_solta(relogio: _Relogio, daemon: Daemon) -> None:
    _foco(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    _foco(daemon, AREA_DE_TRABALHO)
    daemon.seguir_o_foco_na_supressao()
    assert _passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC) == SEGUIU_ESPERA
    _foco(daemon, JOGO)
    _passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    _foco(daemon, AREA_DE_TRABALHO)
    _passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    assert daemon._emulation_suppressed is True


def test_o_gesto_manual_vence_ate_a_troca_de_perfil(relogio: _Relogio, daemon: Daemon) -> None:
    _foco(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    daemon.set_emulation_suppressed(False)
    assert daemon._supressao_do_perfil_pede is False

    _foco(daemon, AREA_DE_TRABALHO)
    _passa_e_segue(daemon, relogio, 5.0)
    _foco(daemon, JOGO)
    assert _passa_e_segue(daemon, relogio, 5.0) == SEGUIU_SEM_OPINIAO
    assert daemon._emulation_suppressed is False

    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="manual")
    assert daemon._emulation_suppressed is True
    assert daemon._supressao_do_perfil_pede is True


def test_o_gesto_manual_que_cala_fica_calado_fora_do_jogo(
    relogio: _Relogio, daemon: Daemon
) -> None:
    daemon.set_emulation_suppressed(True)
    _foco(daemon, AREA_DE_TRABALHO)
    _passa_e_segue(daemon, relogio, 5.0)
    _passa_e_segue(daemon, relogio, 5.0)
    assert daemon._emulation_suppressed is True


@pytest.mark.parametrize("flavor", ["dualsense", "xbox"])
def test_a_regra_e_a_mesma_em_todo_modo_e_nao_toca_o_pad_virtual(
    relogio: _Relogio,
    daemon: Daemon,
    monkeypatch: pytest.MonkeyPatch,
    flavor: Literal["dualsense", "xbox"],
) -> None:
    tocou: list[str] = []
    daemon._gamepad_device = object()
    for nome in ("_stop_gamepad_emulation", "set_gamepad_emulation", "_start_gamepad_emulation"):
        monkeypatch.setattr(daemon, nome, lambda *a, _n=nome, **k: tocou.append(_n), raising=False)
    daemon.config.gamepad_flavor = flavor

    _foco(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(flavor), origin="launch")
    _foco(daemon, AREA_DE_TRABALHO)
    _fora_do_jogo_ate_soltar(daemon, relogio)
    assert daemon._emulation_suppressed is False
    _foco(daemon, JOGO)
    _passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    assert daemon._emulation_suppressed is True
    assert tocou == []
    assert daemon._gamepad_device is not None


def test_o_vai_e_vem_do_foco_nao_notifica_o_desktop(
    relogio: _Relogio, daemon: Daemon, _sem_notificacao: list[bool]
) -> None:
    _foco(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    avisos_do_perfil = list(_sem_notificacao)
    _foco(daemon, AREA_DE_TRABALHO)
    _fora_do_jogo_ate_soltar(daemon, relogio)
    _foco(daemon, JOGO)
    _passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    assert _sem_notificacao == avisos_do_perfil


def test_perfil_de_programa_comum_segue_o_que_sempre_fez(
    relogio: _Relogio, daemon: Daemon
) -> None:
    comum = Profile(
        name="navegador_calado",
        match=MatchCriteria(window_class=["firefox"]),
        priority=10,
        suppress_desktop_emulation=True,
    )
    _foco(daemon, "firefox")
    daemon.apply_profile_suppression(True, profile=comum, origin="autoswitch")
    _foco(daemon, AREA_DE_TRABALHO)
    _passa_e_segue(daemon, relogio, 5.0)
    assert _passa_e_segue(daemon, relogio, 5.0) == SEGUIU_SEM_OPINIAO
    assert daemon._emulation_suppressed is True


def test_perfil_novo_sem_a_supressao_solta_ao_sair_do_jogo(
    relogio: _Relogio, daemon: Daemon
) -> None:
    _foco(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    outro = Profile(
        name="outro_jogo",
        match=MatchCriteria(window_class=["steam_app_9"]),
        priority=80,
        mode=ProfileModeConfig(kind="gamepad", gamepad_flavor="dualsense", caminho="dualsense"),
    )
    daemon.apply_profile_suppression(False, profile=outro, origin="autoswitch")
    assert daemon._emulation_suppressed is True
    _foco(daemon, AREA_DE_TRABALHO)
    _fora_do_jogo_ate_soltar(daemon, relogio)
    assert daemon._emulation_suppressed is False
    assert daemon._suppress_from_profile is False
    _foco(daemon, JOGO)
    _passa_e_segue(daemon, relogio, 5.0)
    assert daemon._emulation_suppressed is False


def test_catch_all_sem_opiniao_nao_tira_o_pedido(relogio: _Relogio, daemon: Daemon) -> None:
    _foco(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    geral = Profile(name="perfil_geral", match=MatchAny(), priority=0)
    daemon.apply_profile_suppression(False, profile=geral, origin="autoswitch")
    assert daemon._supressao_do_perfil_pede is True


@pytest.mark.parametrize("cega", [None, "unknown"])
def test_sem_leitura_do_foco_o_modo_jogo_fica_como_esta(
    relogio: _Relogio, daemon: Daemon, cega: str | None
) -> None:
    _foco(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    daemon.store.record_window_detect_read("x11", cega, reason="sem_foco")
    daemon.seguir_o_foco_na_supressao()
    assert _passa_e_segue(daemon, relogio, 5.0) == SEGUIU_SEM_LEITURA
    assert _passa_e_segue(daemon, relogio, 5.0) == SEGUIU_SEM_LEITURA
    assert daemon._emulation_suppressed is True


def test_detector_que_nunca_leu_nao_solta_o_modo_jogo(
    relogio: _Relogio, daemon: Daemon
) -> None:
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    daemon.seguir_o_foco_na_supressao()
    _passa_e_segue(daemon, relogio, 5.0)
    assert _passa_e_segue(daemon, relogio, 5.0) == SEGUIU_SEM_LEITURA
    assert daemon._emulation_suppressed is True


def test_o_laco_do_poll_segue_o_foco_antes_de_ler_a_supressao() -> None:
    raiz = Path(__file__).resolve().parents[2]
    fonte = raiz / "src" / "hefesto_dualsense4unix" / "daemon" / "lifecycle.py"
    laco = next(
        no
        for no in ast.walk(ast.parse(fonte.read_text(encoding="utf-8")))
        if isinstance(no, ast.AsyncFunctionDef) and no.name == "_poll_loop"
    )
    segue = [
        no.lineno
        for no in ast.walk(laco)
        if isinstance(no, ast.Call)
        and isinstance(no.func, ast.Attribute)
        and no.func.attr == "seguir_o_foco_na_supressao"
    ]
    le = [
        no.lineno
        for no in ast.walk(laco)
        if isinstance(no, ast.Assign)
        and any(isinstance(a, ast.Name) and a.id == "emu_active" for a in no.targets)
    ]
    assert segue and le and min(segue) < min(le)


def test_o_caderno_caduco_chega_a_supressao_pela_releitura_fora_do_laco(
    relogio: _Relogio, daemon: Daemon, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No laço, a supressão só lê o caderno pronto; o caduco é relido no fio de fundo e chega.

    MORDIDA: faça `_janela_de_jogo_em_foco` consultar `jogos_de_janela` (relê no fio de quem
    pergunta): a régua do laço reprova a cadeia até o `subprocess`.
    """
    monkeypatch.setattr(jogos_locais, "jogos_de_janela_prontos", _A_PORTA_DO_CADERNO)
    monkeypatch.setattr(jogos_locais, "_NOMES_DAS_JANELAS", (("velha",), [], {}))
    monkeypatch.setattr(jogos_locais, "_relendo", False)
    monkeypatch.setattr(jogos_locais, "_relido_em", float("-inf"))
    monkeypatch.setattr(jogos_locais, "_assinatura_que_estourou", None)
    monkeypatch.setattr(jogos_locais, "assinatura_das_janelas", lambda *_a, **_k: ("nova",))
    solta = threading.Event()
    fios: list[str] = []

    def reler(*_a: object, **_k: object) -> list[jogos_locais.JogoLocal]:
        fios.append(threading.current_thread().name)
        solta.wait(3.0)
        return [jogos_locais.JogoLocal(
            appid="", nome="Jogo de Lançador", fonte="lancador", chave=JOGO_DE_LANCADOR)]

    monkeypatch.setattr(jogos_locais, "jogos_com_janela", reler)
    perfil = Profile(
        name="jogo_de_lancador",
        match=MatchCriteria(window_class=[JOGO_DE_LANCADOR]),
        priority=80,
        suppress_desktop_emulation=True,
    )

    async def no_laco() -> tuple[list[str], str]:
        do_laco = threading.current_thread().name
        seguiu: list[str] = []
        _foco(daemon, JOGO_DE_LANCADOR)
        daemon.apply_profile_suppression(True, profile=perfil, origin="launch")
        seguiu.append(_fora_do_jogo_ate_soltar(daemon, relogio))
        assert jogos_locais._NOMES_DAS_JANELAS[0] == ("velha",)
        solta.set()
        for _ in range(300):
            if jogos_locais._NOMES_DAS_JANELAS[0] == ("nova",):
                break
            await asyncio.sleep(0.01)
        seguiu.append(_passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC))
        seguiu.append(_passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC))
        return seguiu, do_laco

    seguiu, do_laco = asyncio.run(no_laco())
    assert seguiu == [SEGUIU_SOLTOU, SEGUIU_CALOU, SEGUIU_IGUAL]
    assert daemon._emulation_suppressed is True
    assert fios and do_laco not in fios, f"o caderno foi relido no fio do laço: {fios}"
