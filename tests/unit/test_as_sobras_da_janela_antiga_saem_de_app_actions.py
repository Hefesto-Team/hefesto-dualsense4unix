"""As sobras da janela antiga saem de app/actions (AS-SOBRAS-DA-JANELA-ANTIGA-...-01).

Nove funções sem leitor, três atributos, as constantes lidas só por essas funções e a unit
digitada à mão saíram; a unit vem do dono (``identidade.atual().unit_daemon``).

MORDIDAS: devolver qualquer um dos nomes à classe ou ao arquivo reprova a lista; devolver a
unit como literal em ``troca_no_fim_do_jogo`` reprova a leitura do dono.
"""
from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from hefesto_dualsense4unix.app.actions import base, troca_no_fim_do_jogo
from hefesto_dualsense4unix.utils import identidade

PREFIXO = "hefesto_dualsense4unix.app.actions."

SAIRAM = (
    ("base", "WidgetAccessMixin", "_toast_do_relancar"),
    ("base", "WidgetAccessMixin", "_RESP_DEPOIS"),
    ("base", "WidgetAccessMixin", "_RESP_FECHAR_E_ABRIR"),
    ("carona_do_wrapper", "CaronaDoWrapperMixin", "_carona_toast"),
    ("daemon_actions", "DaemonActionsMixin", "_toast_daemon"),
    ("daemon_actions", "DaemonActionsMixin", "_STEAM_READY_CORPO"),
    ("daemon_actions", "DaemonActionsMixin", "_daemon_autostart_guard"),
    ("daemon_actions", "DaemonActionsMixin", "_daemon_autostart_attempts"),
    ("emulation_actions", "EmulationActionsMixin", "_mic_is_on"),
    ("emulation_actions", "EmulationActionsMixin", "_toast_keyboard"),
    ("emulation_actions", "EmulationActionsMixin", "_toast_emulation"),
    ("emulation_actions", "EmulationActionsMixin", "_toast_camadas"),
    ("emulation_actions", None, "_e_vpad_do_hefesto"),
    ("emulation_actions", None, "_VPAD_UNIQ_PREFIX"),
    ("emulation_actions", None, "_UINPUT_SUBTREE"),
    ("emulation_actions", None, "_VPAD_NOMES_EM_UINPUT"),
    ("home_actions", None, "_mode_label"),
)


@pytest.mark.parametrize(("arquivo", "classe", "nome"), SAIRAM)
def test_o_nome_sem_leitor_saiu(arquivo: str, classe: str | None, nome: str) -> None:
    dono = importlib.import_module(PREFIXO + arquivo)
    alvo = getattr(dono, classe) if classe else dono
    assert not hasattr(alvo, nome), f"{arquivo}.{classe or ''}.{nome} voltou sem leitor"


def test_a_base_ficou_com_o_que_as_abas_leem() -> None:
    assert hasattr(base.WidgetAccessMixin, "_get")
    assert hasattr(base.WidgetAccessMixin, "_status_toast")


def test_a_unit_da_troca_vem_do_dono() -> None:
    assert identidade.atual().unit_daemon == troca_no_fim_do_jogo.UNIT_DO_DAEMON
    fonte = Path(troca_no_fim_do_jogo.__file__).read_text(encoding="utf-8")
    assert identidade.atual().unit_daemon not in fonte
