"""MASCARA-PERSISTE-01 — a máscara fica, até QUEM USA mudar na interface.

Decisão, 22/08/2026: *"a máscara deveria ficar independente do jogo, até
que eu mude na interface novamente."*

**E «QUEM USA MUDAR» NÃO É «UM PERFIL PASSAR» — corrigido em 21/09/2026.** A leitura
de 22/08 fez o perfil de um jogo escrever o padrão da MÁQUINA, e o preço está
no §1 de `test_a_mascara_do_perfil_nao_vira_o_padrao_da_maquina`: um perfil
entre 29 levou a máquina inteira para Xbox, e quem usa perdeu giroscópio,
acelerômetro e touchpad em todos os jogos. A decisão do produto não mudou; o que
mudou foi quem conta como «quem usa».

Medido no journal da máquina do usuário no mesmo dia, e o que foi medido derruba a
hipótese óbvia: **não é fechar o jogo que reverte a máscara**. A máscara viva
ficou em `dualsense` das 19:02 às 19:41, com jogo abrindo e fechando e com o
autoswitch passando pelo perfil "Navegação" no meio. Quem reverte é a **borda
de processo** — `gamepad_emulation.flag` guardava o `xbox` do último gesto
manual (03:37), e todo restart do daemon relia o disco:

    19:41:33 pid=833705 ... mascara=dualsense ... gamepad_emulation_stopped
    19:41:35 pid=926017 gamepad_emulation_started      flavor=xbox

Com `xbox` não existem touchpad, giroscópio nem acelerômetro — eles só existem
no descritor DualSense. Era isso que sumia.

O segundo revertedor, do mesmo tronco: o stash do Modo Nativo capturava a
máscara do DISCO (`load_gamepad_emulation`), não a do vpad vivo. Entrar e sair
do Modo Nativo devolvia o `xbox` do flag por cima do `dualsense` do perfil.

Estes testes olham o ARQUIVO, de propósito — a suíte monkeypatcha
`save_gamepad_emulation` em vários lugares e não enxergaria a regressão. É a
mesma escolha, e pelo mesmo motivo, de `test_gamepad_persist_so_manual.py`,
que guarda a metade LIGA/DESLIGA da R-07 e continua valendo inteira.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
    EMU_APLICADO,
    EMU_BLOQUEADO_POR_JOGO,
    EMU_DESLIGADO,
)
from hefesto_dualsense4unix.profiles.schema import Profile
from hefesto_dualsense4unix.testing.fake_controller import FakeController
from hefesto_dualsense4unix.utils import session as session_mod
from hefesto_dualsense4unix.utils.session import (
    _GAMEPAD_DISABLED_FLAG_FILE,
    _GAMEPAD_EMULATION_FLAG_FILE,
    load_gamepad_emulation,
    save_gamepad_emulation,
)


@pytest.fixture
def flag(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isola o config_dir e devolve o caminho do flag da máscara."""
    monkeypatch.setattr(session_mod, "config_dir", lambda ensure=False: tmp_path)
    return tmp_path / _GAMEPAD_EMULATION_FLAG_FILE


@pytest.fixture
def daemon() -> Daemon:
    return Daemon(controller=FakeController(), config=DaemonConfig())


class _Vpad:
    def __init__(self, flavor: str) -> None:
        self.flavor = flavor
        self.backend = "uhid"

    def stop(self) -> None:  # pragma: no cover
        return


def _perfil_de_jogo(flavor: str | None) -> Profile:
    """Perfil COM opinião (criteria), como o do Ficticio07."""
    mode: dict[str, Any] = {"kind": "gamepad"}
    if flavor is not None:
        mode["gamepad_flavor"] = flavor
    return Profile.model_validate(
        {
            "name": "Ficticio07",
            "version": 1,
            "match": {"type": "criteria", "window_class": ["steam_app_1599660"]},
            "priority": 97,
            "mode": mode,
        }
    )


def _vpad_obedece(daemon: Daemon, monkeypatch: pytest.MonkeyPatch) -> list[str | None]:
    """Dublê do seam de emulação que TROCA A MÁSCARA VIVA de verdade."""
    pedidos: list[str | None] = []

    def _desfecho(
        enabled: bool, flavor: str | None = None, *, origin: str = "manual"
    ) -> str:
        pedidos.append(flavor)
        daemon.config.gamepad_emulation_enabled = enabled
        if not enabled:
            daemon._gamepad_device = None
            return EMU_DESLIGADO
        alvo = flavor or daemon.config.gamepad_flavor
        daemon.config.gamepad_flavor = alvo
        daemon._gamepad_device = _Vpad(alvo)
        return EMU_APLICADO

    monkeypatch.setattr(daemon, "set_gamepad_emulation_desfecho", _desfecho)
    return pedidos


def _vpad_desobedece(
    daemon: Daemon, monkeypatch: pytest.MonkeyPatch, *, desfecho: str
) -> None:
    """Dublê que responde `desfecho` e NÃO troca a máscara viva."""

    def _fixo(
        enabled: bool, flavor: str | None = None, *, origin: str = "manual"
    ) -> str:
        return desfecho

    monkeypatch.setattr(daemon, "set_gamepad_emulation_desfecho", _fixo)


def test_a_regua_ve_o_arquivo(flag: Path) -> None:
    """Sanidade do arranjo: sem isolar o config_dir, o resto não prova nada."""
    assert not flag.exists()
    save_gamepad_emulation(True, "xbox")
    assert flag.read_text(encoding="utf-8").strip() == "xbox"
    assert load_gamepad_emulation() == (True, "xbox")


def test_a_mascara_do_perfil_nao_vira_o_padrao_da_maquina(
    daemon: Daemon, flag: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """**ESTA RÉGUA MEDIA A CAUSA DO DEFEITO DO USUÁRIO, e foi invertida em"""
    save_gamepad_emulation(True, "xbox")
    _vpad_obedece(daemon, monkeypatch)

    perfil = _perfil_de_jogo("dualsense")
    assert daemon.apply_profile_mode(perfil.mode, profile=perfil) == "aplicado"

    assert daemon._gamepad_device is not None
    assert daemon._gamepad_device.flavor == "dualsense"
    assert flag.read_text(encoding="utf-8").strip() == "xbox", (
        "o perfil de um jogo voltou a promover a máscara dele a padrão da "
        "máquina — é o contágio que tirou o giroscópio do FICTICIO03")


def test_o_boot_devolve_o_xbox_que_o_vazamento_deixou(
    daemon: Daemon, flag: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A outra metade: o arquivo do usuário JÁ está com o `xbox` do contágio."""
    from hefesto_dualsense4unix.daemon.lifecycle import (
        _a_mascara_do_usuario_sem_o_vazamento,
    )

    save_gamepad_emulation(True, "xbox")

    assert _a_mascara_do_usuario_sem_o_vazamento("xbox") == "dualsense"
    assert flag.read_text(encoding="utf-8").strip() == "dualsense"
    assert _a_mascara_do_usuario_sem_o_vazamento("dualsense") == "dualsense"


def test_perfil_sem_opiniao_de_mascara_nao_escreve_nada(
    daemon: Daemon, flag: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`gamepad_flavor: null` é ausência de pedido (E1 da ESCOLHA-DO-USUARIO-VENCE-01)."""
    save_gamepad_emulation(True, "xbox")
    _vpad_obedece(daemon, monkeypatch)

    perfil = _perfil_de_jogo(None)
    daemon.apply_profile_mode(perfil.mode, profile=perfil)

    assert flag.read_text(encoding="utf-8").strip() == "xbox"


def test_sem_opiniao_e_sem_vpad_de_pe_nao_carimba_o_default(
    daemon: Daemon, flag: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O caso que faz a guarda de `flavor` vazio valer a linha que ocupa."""
    save_gamepad_emulation(True, "xbox")
    daemon.config.gamepad_emulation_enabled = False
    daemon._gamepad_device = None
    _vpad_desobedece(daemon, monkeypatch, desfecho="falhou")

    perfil = _perfil_de_jogo(None)
    daemon.apply_profile_mode(perfil.mode, profile=perfil)

    assert daemon._gamepad_device is None
    assert flag.read_text(encoding="utf-8").strip() == "xbox"


def test_o_desligado_de_proposito_do_usuario_nao_e_ressuscitado(
    daemon: Daemon, tmp_path: Path, flag: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A metade da R-07 que NÃO mudou: o eixo do LIGA/DESLIGA."""
    save_gamepad_emulation(False)
    assert (tmp_path / _GAMEPAD_DISABLED_FLAG_FILE).exists()
    _vpad_obedece(daemon, monkeypatch)

    perfil = _perfil_de_jogo("dualsense")
    daemon.apply_profile_mode(perfil.mode, profile=perfil)

    assert not flag.exists(), (
        "um perfil ressuscitou o vpad que o usuário desligou de propósito"
    )
    assert (tmp_path / _GAMEPAD_DISABLED_FLAG_FILE).exists()


@pytest.mark.parametrize("desfecho", ["falhou", "recusado_steam_input"])
def test_so_grava_o_que_o_vpad_vestiu_de_verdade(
    daemon: Daemon, flag: Path, monkeypatch: pytest.MonkeyPatch, desfecho: str
) -> None:
    """ELO-MUDO-01: a gravação responde pelo EFEITO, não pelo transporte."""
    save_gamepad_emulation(True, "xbox")
    daemon.config.gamepad_emulation_enabled = True
    daemon._gamepad_device = _Vpad("xbox")
    _vpad_desobedece(daemon, monkeypatch, desfecho=desfecho)

    perfil = _perfil_de_jogo("dualsense")
    daemon.apply_profile_mode(perfil.mode, profile=perfil)

    assert flag.read_text(encoding="utf-8").strip() == "xbox"


def test_mascara_adiada_por_jogo_aberto_nao_chega_ao_disco(
    daemon: Daemon, flag: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O gate R-04 recusou: nada mudou, nem na mão do usuário nem no disco."""
    save_gamepad_emulation(True, "xbox")
    daemon.config.gamepad_emulation_enabled = True
    daemon._gamepad_device = _Vpad("xbox")
    daemon._game_signal = type("Sinal", (), {"authority": "game"})()
    _vpad_desobedece(daemon, monkeypatch, desfecho=EMU_BLOQUEADO_POR_JOGO)

    perfil = _perfil_de_jogo("dualsense")
    assert (
        daemon.apply_profile_mode(perfil.mode, profile=perfil) == "adiado_jogo_aberto"
    )

    assert flag.read_text(encoding="utf-8").strip() == "xbox"
    assert daemon._gamepad_device.flavor == "xbox"


def test_a_mascara_do_perfil_atravessa_o_modo_nativo(
    daemon: Daemon, flag: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O segundo revertedor: o stash do Modo Nativo lia a máscara do DISCO."""
    save_gamepad_emulation(True, "xbox")
    daemon.config.gamepad_emulation_enabled = True
    daemon.config.gamepad_flavor = "dualsense"
    daemon._gamepad_device = _Vpad("dualsense")

    monkeypatch.setattr(daemon, "_release_controller_to_game", lambda: None)
    monkeypatch.setattr(daemon, "_reapply_last_profile", lambda: None)
    monkeypatch.setattr(daemon, "_zero_rumble_motors", lambda: None)
    monkeypatch.setattr(session_mod, "save_native_mode", lambda *a, **k: None)

    daemon.set_native_mode(True, origin="profile")
    assert daemon._native_emu_stash["gamepad"] == [True, "dualsense"], (
        "o stash guardou a máscara do disco, não a que o jogo estava vendo"
    )

    pedidos: list[tuple[bool, str | None]] = []

    def _voltou(
        enabled: bool,
        flavor: str | None = None,
        *,
        origin: str = "manual",
        caminho: str | None = None,
    ) -> bool:
        pedidos.append((enabled, flavor))
        return enabled

    monkeypatch.setattr(daemon, "set_gamepad_emulation", _voltou)
    daemon.set_native_mode(False, reapply=False, restore_stash=True, origin="profile")

    assert pedidos == [(True, "dualsense")], (
        "sair do Modo Nativo devolveu a máscara do último gesto manual por cima "
        "da máscara do perfil"
    )
