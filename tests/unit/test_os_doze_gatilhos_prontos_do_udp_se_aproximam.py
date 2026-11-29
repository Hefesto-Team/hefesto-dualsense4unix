"""D-2911-APROXIMAR-EM-VEZ-DE-RECUSAR-OS-GATILHOS-PRONTOS-DO-UDP.

Os doze modos prontos do protocolo UDP dos mods viram o preset mais próximo.

O mod que manda `Hard`, `Soft`, `VibrateTrigger` e os outros nove pelo ordinal do enum
`TriggerMode` do protocolo UDP dos mods pinta o gatilho do jogador pedido, na camada do jogo, com uma
resistência ou vibração parecida, e o contador de chave fixa `udp.trigger.aproximado`
sobe. A tabela é da casa, sem byte da tabela do aplicativo de terceiro.
"""
from __future__ import annotations

import json

import pytest

from hefesto_dualsense4unix.core.trigger_effects import (
    PRESET_FACTORIES,
    bloco_do_efeito,
    build_from_name,
)
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.udp_server import (
    CONTADOR_DO_PRONTO_APROXIMADO,
    UDP_APROXIMACAO_DOS_PRONTOS,
    UDP_CANNED_TRIGGER_MODES,
    UdpHandler,
    resolve_numbered_trigger_mode,
)
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.testing.fake_controller import FakeControllerCommand

UNIQ = "aabbcc000001"
ORDINAIS_PRONTOS = sorted(UDP_CANNED_TRIGGER_MODES)
FORCA_DA_RESISTENCIA = {
    "VerySoft": 1, "Soft": 2, "Medium": 4, "Hard": 5, "VeryHard": 7, "Hardest": 8,
}


class _ComCamadaDoJogo(FakeController):
    def uniqs_do_destino(self) -> list[str]:
        return [UNIQ]

    def set_game_trigger_for(self, uniq: str, side: str, bloco: bytes) -> bool:
        self.commands.append(
            FakeControllerCommand("set_game_trigger_for", (uniq, side, bytes(bloco)))
        )
        return True


def _mk() -> tuple[UdpHandler, _ComCamadaDoJogo, StateStore]:
    fc = _ComCamadaDoJogo(transport="usb")
    fc.connect()
    store = StateStore()
    return UdpHandler(controller=fc, store=store), fc, store


def _manda(
    handler: UdpHandler, ordinal: int, side: int = 2, extra: list[int] | None = None
) -> None:
    pkt = {"instructions": [{"type": 1, "parameters": [0, side, ordinal, *(extra or [])]}]}
    handler.handle_datagram(json.dumps(pkt).encode(), ("127.0.0.1", 1))


def _pintados(fc: FakeController) -> list[tuple[str, bytes]]:
    return [(c.payload[1], c.payload[2]) for c in fc.commands if c.kind == "set_game_trigger_for"]


@pytest.mark.parametrize("ordinal", ORDINAIS_PRONTOS)
def test_cada_um_dos_doze_pinta_o_gatilho_e_conta(ordinal: int) -> None:
    """Prova da D-2911-APROXIMAR-EM-VEZ-DE-RECUSAR-OS-GATILHOS-PRONTOS-DO-UDP."""
    handler, fc, store = _mk()
    _manda(handler, ordinal)
    nome, params = UDP_APROXIMACAO_DOS_PRONTOS[ordinal]
    assert nome in PRESET_FACTORIES
    esperado = bloco_do_efeito(build_from_name(nome, list(params)))
    assert _pintados(fc) == [("right", esperado)]
    assert store.counter(CONTADOR_DO_PRONTO_APROXIMADO) == 1
    assert store.counter("udp.error.TriggerUpdate") == 0
    assert store.counter("udp.applied.TriggerUpdate") == 1


def test_a_tabela_cobre_exatamente_os_doze_prontos() -> None:
    assert sorted(UDP_APROXIMACAO_DOS_PRONTOS) == ORDINAIS_PRONTOS
    assert len(ORDINAIS_PRONTOS) == 12


def test_a_forca_cresce_de_muito_macio_a_o_mais_duro() -> None:
    forcas = []
    for ordinal, nome in UDP_CANNED_TRIGGER_MODES.items():
        if nome in FORCA_DA_RESISTENCIA:
            preset, params = resolve_numbered_trigger_mode(ordinal, [])
            assert preset == "Resistance"
            assert params[0] == 0
            assert params[1] == FORCA_DA_RESISTENCIA[nome]
            forcas.append((params[1], nome))
    ordem = [n for _, n in sorted(forcas)]
    assert ordem == ["VerySoft", "Soft", "Medium", "Hard", "VeryHard", "Hardest"]


def test_rigid_vira_rigid_e_os_vibrates_viram_vibration_com_a_frequencia_do_nome() -> None:
    nomes = {n: o for o, n in UDP_CANNED_TRIGGER_MODES.items()}
    assert resolve_numbered_trigger_mode(nomes["Rigid"], [])[0] == "Rigid"
    for nome in ("VibrateTrigger", "VibrateTriggerPulse", "VibrateTrigger10Hz"):
        assert resolve_numbered_trigger_mode(nomes[nome], [])[0] == "Vibration"
    assert resolve_numbered_trigger_mode(nomes["VibrateTrigger10Hz"], [])[1][2] == 10


def test_os_dois_lados_e_o_indice_do_jogador_valem_para_os_prontos() -> None:
    handler, fc, _ = _mk()
    _manda(handler, 4, side=1)
    _manda(handler, 4, side=2)
    assert [lado for lado, _ in _pintados(fc)] == ["left", "right"]


def test_parametro_que_o_mod_manda_no_pronto_nao_muda_o_efeito() -> None:
    a, fa, _ = _mk()
    b, fb, _ = _mk()
    _manda(a, 4)
    _manda(b, 4, extra=[9, 9, 9])
    assert _pintados(fa) == _pintados(fb)


def test_o_modo_desconhecido_continua_recusado_e_o_contador_nao_sobe() -> None:
    handler, fc, store = _mk()
    _manda(handler, 99)
    assert store.counter("udp.error.TriggerUpdate") == 1
    assert store.counter(CONTADOR_DO_PRONTO_APROXIMADO) == 0
    assert _pintados(fc) == []


def test_o_modo_traduzido_nao_conta_como_aproximado() -> None:
    handler, _, store = _mk()
    _manda(handler, 13, extra=[5, 6])
    assert store.counter(CONTADOR_DO_PRONTO_APROXIMADO) == 0
    assert store.counter("udp.applied.TriggerUpdate") == 1


def test_sem_controle_de_destino_nao_conta() -> None:
    fc = FakeController(transport="usb")
    fc.connect()
    store = StateStore()
    handler = UdpHandler(controller=fc, store=store)
    _manda(handler, 4)
    assert store.counter(CONTADOR_DO_PRONTO_APROXIMADO) == 0
    assert store.counter("udp.error.TriggerUpdate") == 1
