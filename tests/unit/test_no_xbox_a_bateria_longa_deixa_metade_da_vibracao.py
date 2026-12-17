from __future__ import annotations

import hashlib
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon import ganho_da_haptica
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
from hefesto_dualsense4unix.integrations.uhid_gamepad import UhidDualSense
from hefesto_dualsense4unix.integrations.uinput_gamepad import UinputGamepad
from hefesto_dualsense4unix.profiles import schema
from hefesto_dualsense4unix.profiles.manager import (
    _controllers_na_economia,
    _controllers_to_rumble_scales,
)
from hefesto_dualsense4unix.profiles.schema import (
    LedsConfig,
    MatchAny,
    Profile,
    RumbleConfig,
)
from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import (  # noqa: F401
    _P1,
    _P2,
    _P3,
    _P4,
    _Controle,
    mesa,
)
from tests.unit.apoio_no_modo_xbox_a_haptica_fina import (  # noqa: F401
    _APARELHOS,
    _Backend,
    _Mundo,
    _no_cabo,
    mundo,
)

_QUATRO = (_P1, _P2, _P3, _P4)
_PEDIDO = (200, 200)
_METADE = 100


class _BackendComEscala(_Backend):

    def __init__(self, uniqs: tuple[str, ...]) -> None:
        super().__init__(uniqs)
        self.escalas: dict[str, float] = {}

    def escala_de(self, uniq: str) -> float | None:
        return self.escalas.get(norm_mac(uniq) or uniq)


@pytest.fixture(autouse=True)
def _ganho_limpo() -> Iterator[None]:
    ganho_da_haptica.GANHO.__init__()  # type: ignore[misc]
    yield
    schema.registrar_declaracao_da_mesa(None)
    ganho_da_haptica.GANHO.__init__()  # type: ignore[misc]


def _perfil() -> Profile:
    return Profile(
        name="economia", match=MatchAny(),
        leds=LedsConfig(lightbar=(0, 0, 255), lightbar_brightness=1.0),
        rumble=RumbleConfig(policy="balanceado"),
    )


def _montar(m: _Mundo, *, xbox: bool = True) -> None:
    backend = _BackendComEscala(_QUATRO)
    m.daemon.controller = backend
    m.backend = backend
    m.sub._daemon = m.daemon

    def _pad() -> Any:
        return UinputGamepad.for_flavor("xbox") if xbox else UhidDualSense(player=1)

    m.daemon._gamepad_device = _pad()
    coop = CoopManager(m.daemon)
    for uniq in _QUATRO[1:]:
        coop._players[uniq] = SimpleNamespace(
            vpad=_pad(), cedido_ao_primario=False, externo=False, no_p1=False
        )
    m.daemon._coop_manager = coop


def _economia_da_mesa(m: _Mundo) -> None:
    m.daemon.config.orcamento_da_mesa = lambda: "economia"


def _economia_do_cartao(m: _Mundo, uniq: str) -> None:
    chave = norm_mac(uniq)
    declaracao = SimpleNamespace(
        orcamento=SimpleNamespace(teto=None),
        controles={chave: SimpleNamespace(economia=True)},
    )
    schema.registrar_declaracao_da_mesa(lambda: declaracao)
    perfil = _perfil()
    vista = _controllers_na_economia(None, perfil, mesa=False, em_economia=frozenset({chave}))
    m.backend.escalas = dict(_controllers_to_rumble_scales(vista, perfil.rumble))


def _sem_economia_do_cartao(m: _Mundo) -> None:
    schema.registrar_declaracao_da_mesa(None)
    m.backend.escalas = {}


def _controles(m: _Mundo, no_radio: tuple[str, ...]) -> list[_Controle]:
    controles = []
    for lugar, uniq in enumerate(_QUATRO, 1):
        if uniq in no_radio:
            m.mesa.assentos[uniq] = lugar
            controles.append(_Controle(uniq, "bt", f"/dev/hidraw{lugar}"))
        else:
            controles.append(_no_cabo(m.mesa, uniq, lugar, *_APARELHOS[lugar - 1]))
    return controles


def _ganho_da_via(m: _Mundo, uniq: str, transporte: str) -> float:
    if transporte == "cabo":
        volumes = m.mesa.servidor.volumes[m.mesa.servidor.fluxo_do_laco(uniq)]
        return float(volumes[2]) * schema.HAPTICA_FATOR_MAX
    ponte = m.sub._pontes.get(uniq)
    if ponte is None:
        return float(ganho_da_haptica.GANHO.fator(uniq))
    return float(ponte.kw["ganho_da_haptica"]())


def _ao_dedo(m: _Mundo, uniq: str, transporte: str, *, haptica: bool) -> tuple[float, float]:
    pad = m.daemon._gamepad_device if uniq == _P1 else m.daemon._coop_manager._players[uniq].vpad
    if not haptica:
        efetivo = gp.apply_game_rumble(m.daemon, *_PEDIDO, target_uniq=uniq, vpad=pad)
        assert efetivo is not None and m.backend.do(uniq)[-1] == efetivo, "o HID não levou"
        return float(efetivo[0]), float(efetivo[1])
    controles = _controles(m, (uniq,) if transporte == "radio" else ())
    m.mesa.volta(*controles)
    gp.apply_game_rumble(m.daemon, *_PEDIDO, target_uniq=uniq, vpad=pad)
    m.mesa.volta(*controles)
    gp.apply_game_rumble(m.daemon, *_PEDIDO, target_uniq=uniq, vpad=pad)
    assert m.backend.do(uniq)[-1] == (0, 0), "a háptica não ficou de pé"
    ganho = _ganho_da_via(m, uniq, transporte)
    fraco, forte = m.tocador(uniq).nivel
    return fraco * ganho, forte * ganho


@pytest.mark.parametrize("haptica", [True, False], ids=["haptica", "motores"])
@pytest.mark.parametrize("transporte", ["cabo", "radio"])
@pytest.mark.parametrize("economia", ["mesa", "cartao"])
@pytest.mark.parametrize("uniq", _QUATRO, ids=["P1", "P2", "P3", "P4"])
def test_no_xbox_a_economia_deixa_ao_menos_metade_do_pedido(
    mundo: _Mundo, uniq: str, economia: str, transporte: str, haptica: bool
) -> None:
    _montar(mundo)
    if economia == "mesa":
        _economia_da_mesa(mundo)
    else:
        _economia_do_cartao(mundo, uniq)
    fraco, forte = _ao_dedo(mundo, uniq, transporte, haptica=haptica)
    assert fraco >= _METADE - 0.5 and forte >= _METADE - 0.5, (fraco, forte)
    assert fraco < _PEDIDO[0] and forte < _PEDIDO[1], "a economia deixou de economizar"


def test_na_mesa_mista_a_economia_do_cartao_nao_alcanca_o_vizinho(
    mundo: _Mundo,
) -> None:
    _montar(mundo)
    _economia_do_cartao(mundo, _P1)
    controles = _controles(mundo, (_P2,))
    mundo.mesa.volta(*controles)
    for uniq in (_P1, _P2):
        pad = mundo.daemon._gamepad_device if uniq == _P1 else (
            mundo.daemon._coop_manager._players[uniq].vpad)
        gp.apply_game_rumble(mundo.daemon, *_PEDIDO, target_uniq=uniq, vpad=pad)
    mundo.mesa.volta(*controles)
    for uniq in (_P1, _P2):
        pad = mundo.daemon._gamepad_device if uniq == _P1 else (
            mundo.daemon._coop_manager._players[uniq].vpad)
        gp.apply_game_rumble(mundo.daemon, *_PEDIDO, target_uniq=uniq, vpad=pad)
    assert mundo.tocador(_P2).nivel == _PEDIDO
    assert _ganho_da_via(mundo, _P2, "radio") == pytest.approx(1.5), "o vizinho perdeu o ganho"
    p1 = [n * _ganho_da_via(mundo, _P1, "cabo") for n in mundo.tocador(_P1).nivel]
    assert min(p1) >= _METADE - 0.5 and max(p1) < _PEDIDO[0], p1


def test_o_controle_que_sai_e_volta_pelo_outro_transporte_segue_com_o_piso(
    mundo: _Mundo,
) -> None:
    _montar(mundo)
    _economia_do_cartao(mundo, _P1)
    antes = _ao_dedo(mundo, _P1, "cabo", haptica=True)
    mundo.mesa.volta()
    depois = _ao_dedo(mundo, _P1, "radio", haptica=True)
    for fraco, forte in (antes, depois):
        assert fraco >= _METADE - 0.5 and forte >= _METADE - 0.5, (antes, depois)


def _sem_o_piso(m: _Mundo, xbox: bool, economia: bool) -> tuple[Any, ...]:
    _montar(m, xbox=xbox)
    if economia:
        _economia_da_mesa(m)
    controles = _controles(m, (_P2,))
    m.mesa.volta(*controles)
    saida: list[Any] = []
    for uniq in (_P1, _P2):
        pad = m.daemon._gamepad_device if uniq == _P1 else (
            m.daemon._coop_manager._players[uniq].vpad)
        saida.append(gp.apply_game_rumble(m.daemon, *_PEDIDO, target_uniq=uniq, vpad=pad))
    m.mesa.volta(*controles)
    saida.append(_ganho_da_via(m, _P1, "cabo"))
    saida.append(_ganho_da_via(m, _P2, "radio"))
    saida.append(tuple(m.backend.escritas))
    return tuple(saida)


@pytest.mark.parametrize(
    ("xbox", "economia", "esperado"),
    [
        (True, False, ((200, 200), (200, 200), 1.5, 1.5)),
        (False, True, ((60, 60), (60, 60), 0.3, 0.3)),
        (False, False, ((200, 200), (200, 200), 1.5, 1.5)),
    ],
    ids=["xbox-sem-economia", "dualsense-na-economia", "dualsense-sem-economia"],
)
def test_sem_economia_e_no_modo_dualsense_nada_muda(
    mundo: _Mundo, xbox: bool, economia: bool, esperado: tuple[Any, ...]
) -> None:
    saida = _sem_o_piso(mundo, xbox, economia)
    assert saida[:4] == esperado


def _bloco_do_toque(ganho_da_via: float, ganho_nosso: float) -> bytes:
    tocador = eh.TocadorDoRumble(
        "APARELHOTESTEX", argv_de=lambda *_a: [],
        ganho_da_via=lambda _d: ganho_da_via, ganho_nosso=lambda _d: ganho_nosso,
    )
    tocador.tocar_o_toque(0.5, "centro", 40, sink="", dono=_P1)
    return tocador.proximo_bloco((0, 0), (0, 0), 0)


def test_o_nosso_no_mesmo_endpoint_segue_sob_o_teto_de_sempre() -> None:
    hoje = np.frombuffer(_bloco_do_toque(0.3, 0.3), dtype="<f4")
    no_xbox = np.frombuffer(_bloco_do_toque(1.0, 0.3), dtype="<f4")
    assert np.allclose(no_xbox * 1.0, hoje * 0.3, atol=1e-6), "o nosso subiu com a via"
    sem_o_nosso = eh.TocadorDoRumble(
        "APARELHOTESTEX", argv_de=lambda *_a: [], ganho_da_via=lambda _d: 1.5)
    sem_o_nosso.tocar_o_toque(0.5, "centro", 40, sink="", dono=_P1)
    de_sempre = sem_o_nosso.proximo_bloco((0, 0), (0, 0), 0)
    assert hashlib.md5(_bloco_do_toque(1.5, 1.5)).digest() == hashlib.md5(de_sempre).digest()


def _tocador_do_nosso(via: float, nosso: float, quem: str, nivel: tuple[int, int]) -> bytes:
    from array import array

    tocador = eh.TocadorDoRumble(
        "APARELHOTESTEX", argv_de=lambda *_a: [],
        ganho_da_via=lambda _d: via, ganho_nosso=lambda _d: nosso,
    )
    tocador._dono = _P1
    if quem == "rumble":
        return tocador.proximo_bloco(nivel, nivel, 0)
    if quem == "corpo":
        tocador._corpos[("fonte", "esquerdo")] = array("f", [0.4] * 4096)
        return tocador.proximo_bloco(nivel, nivel, 0)
    if quem == "lados":
        tocador._lados, tocador._lados_valem_ate = (120, 80), float("inf")
        return tocador.proximo_bloco(nivel, nivel, 0)
    return tocador.bloco_da_reposicao(nivel, (120, 80), nivel, (120, 80), 0)


@pytest.mark.parametrize("quem", ["corpo", "lados", "lados-da-reposicao"])
def test_o_corpo_e_os_lados_descontam_a_via_neutra_e_o_rumble_nao(quem: str) -> None:
    hoje = np.frombuffer(_tocador_do_nosso(0.3, 0.3, quem, (0, 0)), dtype="<f4")
    no_xbox = np.frombuffer(_tocador_do_nosso(1.0, 0.3, quem, (0, 0)), dtype="<f4")
    assert np.abs(hoje).max() > 0.05, "o nosso não tocou"
    assert np.allclose(no_xbox, hoje * 0.3, atol=1e-6), "o nosso subiu com a via"
    rumble = np.frombuffer(_tocador_do_nosso(1.0, 1.0, "rumble", (90, 90)), dtype="<f4")
    rumble_so = rumble - np.frombuffer(_tocador_do_nosso(1.0, 1.0, "rumble", (0, 0)), dtype="<f4")
    junto = np.frombuffer(_tocador_do_nosso(1.0, 0.3, quem, (90, 90)), dtype="<f4")
    assert np.allclose(junto, rumble_so + no_xbox, atol=1e-5), "o desconto pegou o rumble do jogo"


def _peca_suave(m: _Mundo, monkeypatch: pytest.MonkeyPatch, mult: float) -> Profile:
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles.schema import ControllerOverrides, ControllerRumbleOverride

    chave = norm_mac(_P1)
    peca = ControllerOverrides(rumble=ControllerRumbleOverride(policy="custom", custom_mult=mult))
    perfil = _perfil().model_copy(update={"controllers": {chave: peca}})
    monkeypatch.setattr(loader, "load_profile", lambda _nome: perfil)
    m.daemon.store.active_profile = "economia"
    declaracao = SimpleNamespace(
        orcamento=SimpleNamespace(teto=None), controles={chave: SimpleNamespace(economia=True)})
    schema.registrar_declaracao_da_mesa(lambda: declaracao)
    vista = _controllers_na_economia(perfil.controllers, perfil, mesa=False,
                                     em_economia=frozenset({chave}))
    m.backend.escalas = dict(_controllers_to_rumble_scales(vista, perfil.rumble))
    return perfil


@pytest.mark.parametrize("haptica", [True, False], ids=["haptica", "motores"])
def test_a_peca_abaixo_da_economia_nao_vibra_mais_com_a_economia_ligada(
    mundo: _Mundo, monkeypatch: pytest.MonkeyPatch, haptica: bool
) -> None:
    _montar(mundo)
    perfil = _peca_suave(mundo, monkeypatch, 0.2)
    com = _ao_dedo(mundo, _P1, "cabo", haptica=haptica)
    schema.registrar_declaracao_da_mesa(None)
    mundo.backend.escalas = dict(_controllers_to_rumble_scales(perfil.controllers, perfil.rumble))
    sem = _ao_dedo(mundo, _P1, "cabo", haptica=haptica)
    assert max(sem) == pytest.approx(200 * 0.2 * (1.5 if haptica else 1.0), abs=1), sem
    assert max(com) <= max(sem) + 0.5, f"a economia ligada vibra mais: {com} contra {sem}"


class _Fio:
    def __init__(self) -> None:
        self.escrito: list[bytes] = []

    def write(self, dados: bytes) -> int:
        self.escrito.append(bytes(dados))
        return len(dados)


def _handle(*, radio: bool = False, vib: float = 1.0, gat: float = 1.0):
    from pydualsense.enums import ConnectionType
    from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

    from hefesto_dualsense4unix.core import backend_pydualsense as bp

    h = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    h.leftMotor = 0
    h.rightMotor = 0
    h.light = DSLight()
    h.audio = DSAudio()
    h.triggerL = DSTrigger()
    h.triggerR = DSTrigger()
    h.conType = ConnectionType.BT if radio else ConnectionType.USB
    h._suppress_leds = False
    h._rumble_active = False
    h._rumble_stop_pending = False
    h._bt_seq = 0
    h.device = _Fio()
    h._escala_da_vibracao = vib
    h._escala_do_gatilho = gat
    return h


def _common(report: list[int]) -> list[int]:
    from hefesto_dualsense4unix.core import ds_output_report as rep

    inicio = 3 if report[0] == rep.BT_REPORT_ID else 1
    return report[inicio : inicio + rep.COMMON_LEN]


@pytest.mark.parametrize("pedido", [200, 255])
@pytest.mark.parametrize("economia", ["mesa", "cartao"])
def test_no_report_de_verdade_o_firmware_nao_tira_o_piso_dos_motores(
    mundo: _Mundo, economia: str, pedido: int
) -> None:
    from hefesto_dualsense4unix.core import ds_output_report as rep
    from hefesto_dualsense4unix.profiles.manager import _base_da_vibracao

    _montar(mundo)
    if economia == "mesa":
        _economia_da_mesa(mundo)
    else:
        _economia_do_cartao(mundo, _P1)
    efetivo = gp.apply_game_rumble(
        mundo.daemon, pedido, pedido, target_uniq=_P1, vpad=mundo.daemon._gamepad_device)
    assert efetivo is not None
    base = _base_da_vibracao(_perfil().rumble) or 1.0
    escala = mundo.backend.escalas.get(norm_mac(_P1), 1.0) * base
    h = _handle(vib=escala)
    h.setLeftMotor(efetivo[1])
    h.setRightMotor(efetivo[0])
    c = _common(h.prepareReport())
    fracao = rep.fracao_do_firmware(c[rep.COMMON_REDUCE_MOTOR_POWER] & rep.REDUCAO_DA_VIBRACAO_MASK)
    ao_motor = (c[2] * fracao, c[3] * fracao)
    assert min(ao_motor) >= pedido / 2 - 1, ao_motor


@pytest.mark.parametrize("economia", ["mesa", "cartao"])
def test_a_tela_diz_o_mesmo_ganho_no_xbox_e_no_dualsense_na_economia(
    mundo: _Mundo, economia: str
) -> None:
    numeros: list[tuple[float, int]] = []
    for xbox in (True, False):
        ganho_da_haptica.GANHO.__init__()  # type: ignore[misc]
        _montar(mundo, xbox=xbox)
        if economia == "mesa":
            _economia_da_mesa(mundo)
        else:
            _economia_do_cartao(mundo, _P1)
        ganho_da_haptica.GANHO.ler_o_teto(mundo.daemon)
        numeros.append((
            ganho_da_haptica.GANHO.fator(_P1), ganho_da_haptica.GANHO.pct_que_vale(_P1)))
    (via_xbox, pct_xbox), (via_ds, pct_ds) = numeros
    assert via_xbox > via_ds, "a via do Xbox não ficou neutra"
    assert pct_xbox == pct_ds, f"a tela do Xbox diz {pct_xbox}, a do DualSense {pct_ds}"
