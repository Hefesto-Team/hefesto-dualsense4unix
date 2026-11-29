"""O-PAD-VIRTUAL-DO-BOOT-ESPERA-O-UHID-E-O-BROKER-01: o boot espera o uhid e o broker.

D-2911-O-BOOT-ESPERA-O-BIND-DO-UHID-NO-FIO: nos primeiros minutos depois de o
kernel subir, o bind lento do uhid é espera no fio do nascimento (prazo longo,
uma vez só), e não degrau para o uinput. O prazo longo e a janela são decisão
pelo padrão (a medida do bind em boot de verdade é de quem mede no aparelho: o diário
agora traz `bind_ms` em `vpad_uhid_ativo`). A fábrica de verdade roda com o nó
de kernel de mentira cujo bind demora o tempo que a régua manda.

O broker de verdade recusa quem a resposta guardada do logind ainda não vê na
frente; a sessão que assenta dentro da validade passa no pedido seguinte.
"""

from __future__ import annotations

import socket
from collections.abc import Iterator
from typing import Any

import pytest

from hefesto_dualsense4unix.broker import hidraw_broker as hb
from hefesto_dualsense4unix.integrations import uhid_gamepad, virtual_pad
from hefesto_dualsense4unix.integrations.uhid_gamepad import UhidDualSense
from hefesto_dualsense4unix.integrations.uinput_gamepad import UinputGamepad
from hefesto_dualsense4unix.integrations.virtual_pad import (
    UHID_BIND_TIMEOUT_S,
    make_virtual_pad,
    motivo_da_degradacao,
)
from tests.unit.test_o_broker_serve_quem_esta_na_frente import (  # noqa: F401
    OUTRA,
    O_USUARIO,
    LogindFalso,
    _broker,
    logind,
)

BIND_LENTO_S = 1.2
MESAS = {
    "3 cabos e 1 radio": {1: "usb", 2: "usb", 3: "usb", 4: "bt"},
    "1 cabo e 3 radios": {1: "usb", 2: "bt", 3: "bt", 4: "bt"},
    "2 e 2": {1: "usb", 2: "bt", 3: "usb", 4: "bt"},
    "so o P3": {3: "usb"},
}


class UptimeDeMentira:
    def __init__(self, segundos: float | None) -> None:
        self.segundos = segundos

    def __call__(self) -> float | None:
        return self.segundos


@pytest.fixture
def kernel(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """O nó uhid de mentira: o bind demora `bind_s`, e cada espera fica anotada."""
    estado: dict[str, Any] = {"bind_s": BIND_LENTO_S, "esperas": []}

    def esperar(self: UhidDualSense, timeout_s: float = 2.0) -> bool:
        estado["esperas"].append(timeout_s)
        return bool(timeout_s >= estado["bind_s"])

    monkeypatch.setattr(UinputGamepad, "start", lambda self: True)
    monkeypatch.setattr(uhid_gamepad, "uhid_available", lambda: True)
    monkeypatch.setattr(UhidDualSense, "start", lambda self: True)
    monkeypatch.setattr(UhidDualSense, "stop", lambda self: None)
    monkeypatch.setattr(UhidDualSense, "wait_for_bind", esperar)
    virtual_pad._paciencia_do_boot["gasta"] = False
    yield estado
    virtual_pad._paciencia_do_boot["gasta"] = False


def _subiu_ha(monkeypatch: pytest.MonkeyPatch, segundos: float | None) -> None:
    monkeypatch.setattr(virtual_pad, "segundos_desde_o_boot", UptimeDeMentira(segundos))


def test_o_bind_de_1_2_s_no_boot_nasce_uhid_sem_degradar(
    kernel: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Prova da D-2911-O-BOOT-ESPERA-O-BIND-DO-UHID-NO-FIO."""
    _subiu_ha(monkeypatch, 40.0)

    pad = make_virtual_pad("dualsense", player=1, caminho="dualsense")

    assert isinstance(pad, UhidDualSense)
    assert motivo_da_degradacao(pad) is None
    assert kernel["esperas"] == [virtual_pad.UHID_BIND_TIMEOUT_DO_BOOT_S]


def test_fora_do_boot_o_prazo_e_o_de_sempre_e_o_uinput_entra(
    kernel: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    _subiu_ha(monkeypatch, virtual_pad.JANELA_DO_BOOT_S + 1)

    pad = make_virtual_pad("dualsense", player=1, caminho="dualsense")

    assert isinstance(pad, UinputGamepad)
    assert motivo_da_degradacao(pad) == "uhid_bind_falhou"
    assert kernel["esperas"] == [UHID_BIND_TIMEOUT_S]


def test_sem_ler_o_uptime_vale_o_prazo_de_sempre(
    kernel: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    _subiu_ha(monkeypatch, None)

    make_virtual_pad("dualsense", player=1, caminho="dualsense")

    assert kernel["esperas"] == [UHID_BIND_TIMEOUT_S]


def test_o_uhid_que_nunca_binda_gasta_a_paciencia_uma_vez_so(
    kernel: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Passado o prazo medido o uinput entra como hoje, e os outros jogadores não fazem fila."""
    kernel["bind_s"] = 1e9
    _subiu_ha(monkeypatch, 40.0)

    pads = [make_virtual_pad("dualsense", player=n, caminho="dualsense") for n in (1, 2, 3, 4)]

    assert all(isinstance(p, UinputGamepad) for p in pads)
    assert all(motivo_da_degradacao(p) == "uhid_bind_falhou" for p in pads)
    longa = virtual_pad.UHID_BIND_TIMEOUT_DO_BOOT_S
    assert kernel["esperas"] == [longa, *[UHID_BIND_TIMEOUT_S] * 3]


@pytest.mark.parametrize("mesa", sorted(MESAS))
@pytest.mark.parametrize("modo", ["dualsense", "xbox"])
def test_os_quatro_juntos_nascem_cada_um_no_seu_lugar(
    mesa: str, modo: str, kernel: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sem ramo de jogador nem de transporte: cabo ou rádio, nasce o que o modo pede."""
    _subiu_ha(monkeypatch, 90.0)
    jogadores = MESAS[mesa]

    pads = {
        n: make_virtual_pad("dualsense", player=n, caminho=modo, identity=f"aa:bb:cc:00:00:{n:02x}")
        for n in jogadores
    }

    esperado = UhidDualSense if modo == "dualsense" else UinputGamepad
    assert set(pads) == set(jogadores)
    for n, pad in pads.items():
        assert isinstance(pad, esperado), (mesa, n)
        assert motivo_da_degradacao(pad) is None, (mesa, n)


def test_o_prazo_antigo_reprova(kernel: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    """A mordida: com o prazo do boot igual ao velho, o bind de 1,2 s degrada."""
    _subiu_ha(monkeypatch, 40.0)
    monkeypatch.setattr(virtual_pad, "UHID_BIND_TIMEOUT_DO_BOOT_S", UHID_BIND_TIMEOUT_S)

    pad = make_virtual_pad("dualsense", player=1, caminho="dualsense")

    assert motivo_da_degradacao(pad) == "uhid_bind_falhou"


def _recusados(eventos: list[tuple[str, dict[str, object]]]) -> list[object]:
    return [c["motivo"] for e, c in eventos if e == "peer_rejected"]


def _aceitos(eventos: list[tuple[str, dict[str, object]]]) -> list[object]:
    return [c["peer_uid"] for e, c in eventos if e == "peer_accepted"]


def test_o_broker_com_a_sessao_que_assentou_atende_sem_esperar_a_validade(
    logind: LogindFalso,  # noqa: F811
) -> None:
    eventos: list[tuple[str, dict[str, object]]] = []
    agora = [100.0]
    logind.na_frente("greeter", OUTRA)
    broker, cliente = _broker(logind, agora, eventos)
    cliente(OUTRA)
    logind.na_frente("c2", O_USUARIO)
    agora[0] += hb.VALIDADE_DA_RECUSA_S + 0.05
    assert agora[0] - 100.0 < hb.VALIDADE_DA_SESSAO_S

    cliente(O_USUARIO)

    assert _aceitos(eventos) == [OUTRA, O_USUARIO]
    assert _recusados(eventos) == []
    del broker


def test_a_rajada_de_recusas_nao_vira_rajada_de_loginctl(
    logind: LogindFalso,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    eventos: list[tuple[str, dict[str, object]]] = []
    agora = [100.0]
    logind.na_frente("c2", O_USUARIO)
    perguntas: list[int] = []
    de_verdade = hb.uid_da_sessao_ativa

    def contada() -> int | None:
        perguntas.append(1)
        return de_verdade()

    monkeypatch.setattr(hb, "uid_da_sessao_ativa", contada)
    broker, cliente = _broker(logind, agora, eventos)
    for _ in range(20):
        cliente(OUTRA)
        agora[0] += 0.001

    assert len(perguntas) <= 2
    assert set(_recusados(eventos)) == {"nao_e_quem_esta_na_frente"}
    del broker


def test_a_recusa_antiga_do_broker_reprova(
    logind: LogindFalso,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A mordida: sem a repergunta, a sessão que assentou dentro da validade é recusada."""
    monkeypatch.setattr(
        hb.BrokerState, "reperguntar_antes_de_recusar", lambda self: self.uid_autorizado()
    )
    eventos: list[tuple[str, dict[str, object]]] = []
    agora = [100.0]
    logind.na_frente("greeter", OUTRA)
    broker, cliente = _broker(logind, agora, eventos)
    cliente(OUTRA)
    logind.na_frente("c2", O_USUARIO)
    agora[0] += hb.VALIDADE_DA_RECUSA_S + 0.05

    cliente(O_USUARIO)

    assert _recusados(eventos) == ["nao_e_quem_esta_na_frente"]
    del broker


def test_o_socket_do_cliente_recusado_recebe_o_motivo(
    logind: LogindFalso,  # noqa: F811
) -> None:
    eventos: list[tuple[str, dict[str, object]]] = []
    logind.na_frente("c2", O_USUARIO)
    broker, cliente = _broker(logind, [100.0], eventos)

    recusado: socket.socket = cliente(OUTRA)

    assert b"reject_nao_e_quem_esta_na_frente" in recusado.recv(256)
    del broker
