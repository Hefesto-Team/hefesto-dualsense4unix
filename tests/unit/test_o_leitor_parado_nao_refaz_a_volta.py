from __future__ import annotations

import ast
import copy
import inspect
import socket
import textwrap
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from pydualsense.enums import ConnectionType, PlayerID, TriggerModes

from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.core import volta_do_leitor as vl
from hefesto_dualsense4unix.core.ds_output_report import BT_INPUT_CRC_SEED, bt_crc32


def _relato(radio: bool, contador: int, *, cruz: bool = False, giro: int = 0) -> bytes:
    corpo = bytearray(63)
    corpo[0:4] = bytes([128, 127, 129, 128])
    corpo[6] = contador & 0xFF
    corpo[7] = 0x08 | (0x20 if cruz else 0)
    corpo[15:27] = bytes([giro & 0xFF] * 12)
    corpo[27:31] = (contador * 4000).to_bytes(4, "little")
    corpo[32], corpo[36], corpo[52] = 0x05, 0x80, 0x18
    if not radio:
        return bytes([0x01]) + bytes(corpo)
    cru = bytearray(78)
    cru[0], cru[1] = 0x31, (contador & 0x0F) << 4
    cru[2:65] = corpo
    cru[-4:] = bt_crc32(bytes(cru[:-4]), seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    return bytes(cru)


@pytest.fixture(params=["cabo", "radio"])
def leitor(
        request: pytest.FixtureRequest,
        monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[bp._PinnedPyDualSense, bool]]:
    radio = request.param == "radio"
    monkeypatch.setattr(bp._PinnedPyDualSense, "sendReport", lambda self: None)
    nosso, deles = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    deles.send(_relato(radio, 0))
    h = bp._PinnedPyDualSense(
        f"/dev/hidraw-mentira-{request.param}".encode(), is_edge=False,
        dispositivo=bp._DispositivoPorFd(nosso.detach()))
    h.init()
    try:
        yield h, radio
    finally:
        fonte = h._fonte_do_lote
        if fonte is not None:
            fonte.encerrar()
        h.close()
        deles.close()


def test_o_relato_parado_nao_copia_o_estado_pelo_caminho_generico(
        leitor: tuple[bp._PinnedPyDualSense, bool], monkeypatch: pytest.MonkeyPatch) -> None:
    h, radio = leitor
    genericas: list[int] = []
    reconstruir = copy._reconstruct  # type: ignore[attr-defined]

    def contada(*a: Any, **k: Any) -> Any:
        genericas.append(1)
        return reconstruir(*a, **k)

    monkeypatch.setattr(copy, "_reconstruct", contada)
    for n in range(1, 61):
        h.readInput(_relato(radio, n, giro=n % 3))
    assert genericas == [], (
        f"a volta parada copiou o estado {len(genericas)} vezes pelo deepcopy genérico")


def test_a_copia_do_estado_e_inteira_e_solta_e_o_aperto_chega(
        leitor: tuple[bp._PinnedPyDualSense, bool]) -> None:
    h, radio = leitor
    apertos: list[bool] = []
    h.cross_pressed.subscribe(apertos.append)
    h.readInput(_relato(radio, 1, giro=7))
    h.readInput(_relato(radio, 2, giro=7))
    copia = copy.deepcopy(h.state)
    assert type(copia) is type(h.state)
    for nome, valor in vars(h.state).items():
        outro = getattr(copia, nome)
        if hasattr(valor, "__dict__"):
            assert outro is not valor, f"a peça {nome} do estado ficou presa ao original"
            assert vars(outro) == vars(valor), f"a peça {nome} copiou diferente"
            assert all(isinstance(v, bool | int | type(None)) for v in vars(valor).values())
        else:
            assert outro == valor, f"o campo {nome} copiou diferente"
    h.state.gyro.Pitch += 1
    assert copia.gyro.Pitch != h.state.gyro.Pitch
    h.readInput(_relato(radio, 3, cruz=True, giro=8))
    h.readInput(_relato(radio, 4, cruz=True, giro=9))
    h.readInput(_relato(radio, 5, giro=9))
    assert apertos == [True, False], f"o aperto e a soltura viraram {apertos}"
    assert h.state.gyro.Pitch == int.from_bytes(bytes([9, 9]), "little", signed=True)


def test_a_saida_parada_nao_remonta_o_quadro(
        leitor: tuple[bp._PinnedPyDualSense, bool], monkeypatch: pytest.MonkeyPatch) -> None:
    h, _ = leitor
    montados: list[int] = []
    montar = h._build_common

    def contado(**kw: Any) -> Any:
        montados.append(1)
        return montar(**kw)

    monkeypatch.setattr(h, "_build_common", contado)
    primeiro = h.prepareReport()
    for _ in range(60):
        assert h.prepareReport() == primeiro
    assert len(montados) <= 2, f"a saída parada remontou o quadro {len(montados)} vezes"


def _mudancas() -> list[tuple[str, Callable[[bp._PinnedPyDualSense], Any]]]:
    return [
        ("motor_esquerdo", lambda h: h.setLeftMotor(90)),
        ("motor_direito", lambda h: h.setRightMotor(40)),
        ("motor_solto", lambda h: (h.setLeftMotor(0), h.setRightMotor(0))),
        ("gatilho_modo", lambda h: h.triggerR.setMode(TriggerModes.Rigid)),
        ("gatilho_forca_no_lugar", lambda h: h.triggerR.setForce(1, 200)),
        ("gatilho_esquerdo_no_lugar", lambda h: h.triggerL.setForce(2, 90)),
        ("gatilho_cru", lambda h: setattr(h, "_raw_trigger_left", bytes([0x21] + [3] * 10))),
        ("volume_no_lugar", lambda h: h.set_audio_volumes(headphone=60)),
        ("preamp", lambda h: h.set_audio_volumes(preamp=2)),
        ("mic_mudo", lambda h: h.set_microphone_mute(True)),
        ("mic_luz", lambda h: h.set_microphone_led(True)),
        ("luzes_soltas", lambda h: setattr(h, "_suppress_leds", False)),
        ("cor", lambda h: h.light.setColorI(10, 20, 30)),
        ("numero", lambda h: setattr(h.light, "playerNumber", PlayerID.PLAYER_3)),
        ("brilho", lambda h: setattr(h, "_brilho_das_luzes", (h._brilho_das_luzes + 1) % 3)),
        ("escala_do_gatilho", lambda h: setattr(h, "_escala_do_gatilho", 0.5)),
        ("escala_da_vibracao", lambda h: (setattr(h, "_escala_da_vibracao", 0.5),
                                          h.setLeftMotor(200))),
        ("vibracao_v2", lambda h: setattr(h, "_vibracao_v2", True)),
    ]


def test_toda_mudanca_da_saida_remonta_o_quadro(
        leitor: tuple[bp._PinnedPyDualSense, bool]) -> None:
    h, _ = leitor
    for nome, mudar in _mudancas():
        antes = list(h.prepareReport())
        h.prepareReport()
        mudar(h)
        depois = h.prepareReport()
        assert depois != antes, f"a mudança {nome} não chegou ao quadro"
        guardado = h.prepareReport()
        h._quadro_guardado = None
        assert h.prepareReport() == guardado, f"o quadro guardado de {nome} difere do montado"


def _cadeias(funcao: Any, raizes: set[str]) -> set[str]:
    arvore = ast.parse(textwrap.dedent(inspect.getsource(funcao)))
    dentro = {id(filho) for no in ast.walk(arvore) if isinstance(no, ast.Attribute)
              for filho in [no.value]}
    achadas: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Call) and getattr(no.func, "id", None) == "getattr":
            alvo, nome = no.args[0], no.args[1]
            if isinstance(alvo, ast.Name) and alvo.id in raizes and isinstance(nome, ast.Constant):
                achadas.add(nome.value)
        if not isinstance(no, ast.Attribute) or id(no) in dentro:
            continue
        if not isinstance(no.ctx, ast.Load):
            continue
        partes: list[str] = []
        atual: ast.expr = no
        while isinstance(atual, ast.Attribute):
            partes.append(atual.attr)
            atual = atual.value
        if not isinstance(atual, ast.Name) or atual.id not in raizes:
            continue
        partes.reverse()
        if callable(getattr(bp._PinnedPyDualSense, partes[0], None)):
            continue
        achadas.add(".".join(partes[:2]))
    return achadas


def test_tudo_o_que_o_quadro_le_entra_na_chave() -> None:
    lidos: set[str] = set()
    for funcao in (bp._PinnedPyDualSense._build_common, bp._PinnedPyDualSense.prepareReport,
                   bp._reducao_do_handle, bp._a_reducao_pede_o_bit, bp._carimbar_a_reducao,
                   bp._motor_com_a_reducao, bp._forca_do_gatilho):
        lidos |= _cadeias(funcao, {"self", "handle"})
    lidos -= {"_quadro_guardado"}
    chave = _cadeias(vl.chave_da_saida, {"handle"})
    chave |= {c.split(".")[0] for c in chave}
    faltam = {c for c in lidos if c not in chave}
    assert not faltam, f"o quadro de saída lê {sorted(faltam)} sem que a chave o veja"
    assert {"light.TouchpadColor", "triggerR.forces", "_volumes_audio"} <= lidos


def test_o_outro_fio_nunca_ve_a_chave_nova_com_o_quadro_velho(
        leitor: tuple[bp._PinnedPyDualSense, bool]) -> None:
    h, radio = leitor
    h.prepareReport()
    servidos: list[tuple[list[int], list[int]]] = []
    dentro: list[bool] = []

    class NoMeioDaGuarda(type(h)):  # type: ignore[misc]
        def __setattr__(self, nome: str, valor: Any) -> None:
            super().__setattr__(nome, valor)
            if dentro or not nome.startswith(("_chave", "_quadro")):
                return
            dentro.append(True)
            comum = self._build_common(rumble_asserted=self._rumble_active)
            montar = rep.build_bt_report if radio else rep.build_usb_report
            servidos.append((list(self.prepareReport()), list(montar(comum))))
            dentro.clear()

    h.__class__ = NoMeioDaGuarda
    try:
        h.set_microphone_led(True)
        h.prepareReport()
    finally:
        h.__class__ = bp._PinnedPyDualSense
    assert servidos, "o quadro novo não se guardou"
    for servido, novo in servidos:
        assert servido == novo, "o outro fio recebeu o quadro velho sob a chave nova"


def test_o_quadro_do_radio_e_do_cabo_nao_se_misturam(
        leitor: tuple[bp._PinnedPyDualSense, bool]) -> None:
    h, radio = leitor
    quadro = h.prepareReport()
    h.conType = ConnectionType.USB if radio else ConnectionType.BT
    assert len(h.prepareReport()) != len(quadro), "a troca de transporte serviu o quadro velho"


def _com_bytes(radio: bool, contador: int, **mexer: int) -> bytes:
    cru = bytearray(_relato(radio, contador))
    base = 1 if radio else 0
    for nome, valor in mexer.items():
        if nome == "toque":
            cru[base + 33] ^= valor
            continue
        indice = {"l2": 5, "r2": 6, "botoes": 8, "misc": 9, "misc2": 10}[nome] + base
        cru[indice] = valor
    if radio:
        cru[-4:] = bt_crc32(bytes(cru[:-4]), seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    return bytes(cru)


def _assinar(h: bp._PinnedPyDualSense) -> list[tuple[str, bool]]:
    vistos: list[tuple[str, bool]] = []
    for evento in ("cross_pressed", "l2_changed", "r2_changed", "dpad_up", "r1_changed",
                   "ps_pressed", "microphone_pressed"):
        getattr(h, evento).subscribe(lambda v, e=evento: vistos.append((e, bool(v))))
    return vistos


def test_o_aperto_mais_curto_que_a_volta_chega_na_ordem(
        leitor: tuple[bp._PinnedPyDualSense, bool]) -> None:
    h, radio = leitor
    h._consumir_report(_relato(radio, 1))
    vistos = _assinar(h)
    parado = 0x08
    lote = [_relato(radio, 2), _com_bytes(radio, 3, botoes=parado | 0x20), _relato(radio, 4),
            _com_bytes(radio, 5, r2=200), _relato(radio, 6),
            _com_bytes(radio, 7, botoes=0x00), _com_bytes(radio, 8, botoes=0x00),
            _relato(radio, 9), _com_bytes(radio, 10, misc=0x02, misc2=0x05), _relato(radio, 11),
            _com_bytes(radio, 12, l2=90), _relato(radio, 13), _com_bytes(radio, 14, misc2=0x01),
            _relato(radio, 15)]
    h._consumir_lote(lote)
    assert vistos == [
        ("cross_pressed", True), ("cross_pressed", False),
        ("r2_changed", True), ("r2_changed", False),
        ("dpad_up", True), ("dpad_up", False),
        ("r1_changed", True), ("ps_pressed", True), ("microphone_pressed", True),
        ("r1_changed", False), ("ps_pressed", False), ("microphone_pressed", False),
        ("l2_changed", True), ("l2_changed", False), ("ps_pressed", True), ("ps_pressed", False),
    ], f"as bordas do lote chegaram como {vistos}"


def test_o_lote_sem_borda_decodifica_so_o_mais_novo(
        leitor: tuple[bp._PinnedPyDualSense, bool], monkeypatch: pytest.MonkeyPatch) -> None:
    h, radio = leitor
    h._consumir_report(_relato(radio, 1))
    decodificados: list[bytes] = []
    ler = h.readInput

    def contado(relato: Any) -> None:
        decodificados.append(bytes(relato))
        ler(relato)

    monkeypatch.setattr(h, "readInput", contado)
    lote = [_relato(radio, n, giro=n) for n in range(2, 10)]
    h._consumir_lote(lote)
    assert decodificados == [lote[-1]], f"o lote parado decodificou {len(decodificados)} relatos"
    decodificados.clear()
    lote = [_relato(radio, 10), _relato(radio, 11, cruz=True), _relato(radio, 12, cruz=True),
            _relato(radio, 13, giro=4)]
    h._consumir_lote(lote)
    assert decodificados == [lote[1], lote[3]], (
        f"o lote com um aperto decodificou {len(decodificados)} relatos fora da borda")
    assert h.state.cross is False and h.state.gyro.Pitch == 0x0404
    decodificados.clear()
    lote = [_relato(radio, 14), _com_bytes(radio, 15, toque=0x80), _relato(radio, 16),
            _relato(radio, 17)]
    h._consumir_lote(lote)
    assert decodificados == lote[1:], (
        f"o toque de um relato decodificou {len(decodificados)} relatos")


class _SemCopia(list[int]):
    def __iter__(self) -> Iterator[int]:
        raise AssertionError("o toque do rádio copiou o relato inteiro")


def test_o_lote_sem_borda_nao_conta_apertos_nem_copia_o_toque(
        leitor: tuple[bp._PinnedPyDualSense, bool], monkeypatch: pytest.MonkeyPatch) -> None:
    h, radio = leitor
    h._consumir_report(_relato(radio, 1))
    contagens: list[int] = []
    apertados = vl._apertados

    def contado(estado: Any) -> frozenset[str]:
        contagens.append(1)
        return apertados(estado)

    monkeypatch.setattr(vl, "_apertados", contado)
    h._consumir_lote([_relato(radio, n, giro=n) for n in range(2, 10)])
    assert contagens == [], f"o lote parado contou apertos {len(contagens)} vezes"
    assert h.state.gyro.Pitch == 0x0909
    h._consumir_lote([_relato(radio, 10), _relato(radio, 11, cruz=True), _relato(radio, 12)])
    assert len(contagens) == 4, f"o lote com um aperto contou {len(contagens)} vezes"
    vl.ler_o_toque_do_radio(h.state, _SemCopia(_relato(True, 13)))
    um, dois = h.state.trackPadTouch0, h.state.trackPadTouch1
    assert (um.isActive, um.ID, dois.isActive) == (True, 5, False)


class _Evdev:
    def __init__(self, vivo: bool) -> None:
        self.vivo = vivo

    def is_available(self) -> bool:
        return self.vivo

    def snapshot(self) -> Any:
        from hefesto_dualsense4unix.core.evdev_reader import EvdevSnapshot

        return EvdevSnapshot(buttons_pressed=frozenset({"cross"}))


@pytest.mark.parametrize("evdev", [True, False], ids=["com-evdev", "sem-evdev"])
def test_o_aperto_mais_curto_que_o_tique_chega_a_quem_le_o_estado(
        leitor: tuple[bp._PinnedPyDualSense, bool], evdev: bool,
        monkeypatch: pytest.MonkeyPatch) -> None:
    h, radio = leitor
    h.is_edge = True
    h.state.L4 = h.state.R4 = h.state.L5 = h.state.R5 = False
    for evento in (h.l4_changed, h.r4_changed, h.l5_changed, h.r5_changed):
        evento.available = True
    controle = bp.PyDualSenseController(evdev_reader=_Evdev(evdev))
    controle._ds = h
    h._consumir_report(_relato(radio, 1))
    guardados = {"fn_esquerdo", "fn_direito", "traseira_esquerda", "traseira_direita", "mic_btn"}

    def tique() -> set[str]:
        return set(controle.read_state().buttons_pressed) & guardados

    assert tique() == set()
    for n, (bit, nome) in enumerate(((0x10, "fn_esquerdo"), (0x20, "fn_direito"),
                                     (0x40, "traseira_esquerda"), (0x80, "traseira_direita"),
                                     (0x04, "mic_btn"))):
        h._consumir_lote([_relato(radio, 10 * n + 2), _com_bytes(radio, 10 * n + 3, misc2=bit),
                          _relato(radio, 10 * n + 4)])
        assert tique() == {nome}, f"o aperto de um relato em {nome} não chegou ao tique"
        assert tique() == set(), f"a soltura de {nome} não chegou ao tique seguinte"
    h._consumir_lote([_com_bytes(radio, 60, misc2=0x30), _com_bytes(radio, 61, misc2=0x20)])
    assert tique() == {"fn_esquerdo", "fn_direito"}
    assert tique() == {"fn_direito"}
    h._consumir_lote([_relato(radio, 62), _com_bytes(radio, 63, misc2=0x10), _relato(radio, 64)])
    h.state = vl.EstadoDoControle()
    assert tique() == set(), "o aperto guardado do controle que saiu vazou para o que entrou"
    assert controle.botoes_do_edge() == frozenset()
    h._consumir_lote([_relato(radio, 70), _com_bytes(radio, 71, misc2=0x44), _relato(radio, 72)])
    depois = vl.monotonic() + vl.PRAZO_DO_APERTO_S + 1
    monkeypatch.setattr(vl, "monotonic", lambda: depois)
    assert tique() == set(), "o aperto que ninguém colheu no prazo chegou atrasado, como toque fantasma"
    assert controle.botoes_do_edge() == frozenset()


def test_o_toque_sai_do_byte_do_ponto_no_cabo_e_no_radio(
        leitor: tuple[bp._PinnedPyDualSense, bool]) -> None:
    h, radio = leitor
    cru = bytearray(_relato(radio, 1))
    base = 1 if radio else 0
    cru[base + 33:base + 41] = bytes([0x03, 1000 & 0xFF, ((500 & 0x0F) << 4) | (1000 >> 8),
                                      500 >> 4, 0x80 | 0x09, 0, 0, 0])
    cru[base + 31], cru[base + 32] = 0x80, 0x00
    if radio:
        cru[-4:] = bt_crc32(bytes(cru[:-4]), seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    h._consumir_lote([bytes(cru)])
    um, dois = h.state.trackPadTouch0, h.state.trackPadTouch1
    assert (um.isActive, um.ID, um.X, um.Y) == (True, 3, 1000, 500), (
        f"o primeiro dedo saiu como {vars(um)}")
    assert (dois.isActive, dois.ID) == (False, 9), f"o segundo dedo saiu como {vars(dois)}"
    solto = bytearray(cru)
    solto[base + 33] |= 0x80
    if radio:
        solto[-4:] = bt_crc32(bytes(solto[:-4]), seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    assert vl.bordas_do_relato(bytes(solto), radio) != vl.bordas_do_relato(bytes(cru), radio), (
        "a chave das bordas não vê o dedo que sai do toque")
