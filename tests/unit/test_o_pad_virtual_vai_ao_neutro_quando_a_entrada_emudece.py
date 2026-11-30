"""O-PAD-VIRTUAL-VAI-AO-NEUTRO-QUANDO-A-ENTRADA-EMUDECE-01: o de fora que cala vai ao centro.

O nó de movimento (« (IMU)») do Pro Controller e do 8BitDo é o relógio do mudo deles:
`MotionSensorReader.mudo` com o piso do leitor do hidraw, e o `forward_all` o pergunta como
pergunta ao do DualSense. O pad uinput vai ao centro por `o_pad_da_peca_muda_repousa`; o do uhid
e do gadget, só pelo `soltar_por_mudo`, que `_o_de_fora_calou_ou_voltou` chama uma vez por virada.
Pads de verdade (`UhidDualSense`, um uinput de ensaio no Xbox), o relógio de mentira, o
`forward_all` do produto; nada abre um nó, dorme ou fala com o aparelho.
"""

from __future__ import annotations

import contextlib
import functools
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import evdev_reader as er
from hefesto_dualsense4unix.core.evdev_reader import MotionSensorReader
from hefesto_dualsense4unix.core.physical_report_reader import REPOUSO_DO_MUDO_S
from hefesto_dualsense4unix.core.virtual_motion import REGISTRO
from hefesto_dualsense4unix.daemon.subsystems import coop as coop_mod
from hefesto_dualsense4unix.daemon.subsystems.gamepad import o_pad_da_peca_muda_repousa
from hefesto_dualsense4unix.integrations import uhid_gamepad as uhid

_ECODES = SimpleNamespace(
    EV_SYN=0, SYN_REPORT=0, SYN_DROPPED=3, EV_ABS=3, EV_MSC=4,
    ABS_X=0, ABS_Y=1, ABS_Z=2, ABS_RX=3, ABS_RY=4, ABS_RZ=5,
)
_MAC = {2: "aa:bb:cc:00:00:02", 3: "aa:bb:cc:00:00:03", 4: "aa:bb:cc:00:00:04"}
_SEGURADO = (230, 40, 128, 128, 0, 255)
_CENTRO = (128, 128, 128, 128, 0, 0)
_APERTADO = frozenset({"cross", "r2"})


class _Relogio:
    def __init__(self) -> None:
        self.agora = 50.0

    def __call__(self) -> float:
        return self.agora


class _NoDeMovimento:
    def absinfo(self, _codigo: int) -> object:
        raise OSError(22, "Invalid argument")


def _no_aberto(relogio: _Relogio, *, falou: bool = True) -> MotionSensorReader:
    """O leitor do nó « (IMU)» aberto pelo gancho do laço de reconexão, com o relógio de mentira."""
    leitor = MotionSensorReader(device_path=Path("/nao/existe"), target_uniq=_MAC[2])
    leitor._relogio_da_taxa = relogio
    no = _NoDeMovimento()
    leitor._active_dev = no
    leitor._on_device_opened(no)
    if falou:
        _pacote(leitor, relogio)
    return leitor


def _pacote(leitor: MotionSensorReader, relogio: _Relogio) -> None:
    sec = int(relogio.agora)
    usec = round((relogio.agora - sec) * 1e6)
    leitor._handle_event(SimpleNamespace(type=0, code=0, sec=sec, usec=usec), _ECODES)


class _PadDoXbox:
    """O pad uinput do Xbox pelo contrato que o laço usa: eixos, botões e a vibração."""

    backend = "uinput"

    def __init__(self) -> None:
        self.eixos = _CENTRO
        self.botoes: frozenset[str] = frozenset()

    def forward_analog(self, *, lx: int, ly: int, rx: int, ry: int, l2: int, r2: int) -> None:
        self.eixos = (lx, ly, rx, ry, l2, r2)

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        self.botoes = frozenset(pressed)

    def pump_ff(self) -> None:
        return None


def _pad_do_uhid(relogio: _Relogio, caminho: str, jogador: int) -> uhid.UhidDualSense:
    leitura, escrita = os.pipe()
    os.set_blocking(leitura, False)
    os.set_blocking(escrita, False)
    pad = uhid.UhidDualSense(
        player=jogador, product=0x0CE6, time_fn=relogio, sleep_fn=lambda _s: None
    )
    pad._fd = escrita
    pad._leitura_de_ensaio = leitura  # type: ignore[attr-defined]
    if caminho == "gadget":
        pad._gadget = uhid._GadgetDoPad(
            cliente=None, fd=-1, gadget="g", serial=f"hefesto-pad-{jogador}"
        )
    return pad


def _fechar(pad: Any) -> None:
    fd = getattr(pad, "_fd", None)
    for alvo in (fd, getattr(pad, "_leitura_de_ensaio", None)):
        if isinstance(alvo, int) and alvo >= 0:
            with contextlib.suppress(OSError):
                os.close(alvo)
    if fd is not None:
        pad._fd = None
        pad._gadget = None


def _o_pad(caminho: str, relogio: _Relogio, jogador: int) -> Any:
    return _PadDoXbox() if caminho == "xbox" else _pad_do_uhid(relogio, caminho, jogador)


def _segura(pad: Any) -> None:
    pad.forward_analog(
        lx=_SEGURADO[0], ly=_SEGURADO[1], rx=_SEGURADO[2], ry=_SEGURADO[3],
        l2=_SEGURADO[4], r2=_SEGURADO[5],
    )
    pad.forward_buttons(_APERTADO)


def _eixos(pad: Any) -> tuple[int, ...]:
    return tuple(pad.eixos if isinstance(pad, _PadDoXbox) else pad._axes)


def _botoes(pad: Any) -> frozenset[str]:
    return frozenset(pad.botoes if isinstance(pad, _PadDoXbox) else pad._buttons)


def _de_fora(
    numero: int, pad: Any, relogio_do_mudo: Any, *, no_p1: bool = False
) -> Any:
    return coop_mod._SecondaryPlayer(
        identity=_MAC.get(numero, "aa:bb:cc:00:00:01"),
        evdev_path=f"/dev/input/event{numero}",
        reader=SimpleNamespace(snapshot=lambda: SimpleNamespace()),  # type: ignore[arg-type]
        player_index=numero,
        vpad=pad,
        externo=True,
        no_p1=no_p1,
        relogio_do_mudo=relogio_do_mudo,
    )


def _laco(jogador: Any) -> bool:
    """O par de chamadas do `forward_all` para quem fala ou cala; True = o pad ficou em repouso."""
    leitor = jogador.motion_reader or coop_mod._o_relogio_que_ouve(jogador)
    coop_mod._o_de_fora_calou_ou_voltou(jogador, leitor)
    if o_pad_da_peca_muda_repousa(jogador.vpad, leitor):
        return True
    _segura(jogador.vpad)
    return False


def test_o_no_que_nunca_falou_nunca_e_mudo() -> None:
    """Sem pacote desde que abriu (sem IMU, ou ainda no primeiro) é «não sei»."""
    relogio = _Relogio()
    leitor = _no_aberto(relogio, falou=False)
    for _ in range(40):
        relogio.agora += 0.5
        assert leitor.mudo is False


def test_o_no_que_falava_e_cala_declara_o_mudo_no_mesmo_piso_do_hidraw() -> None:
    relogio = _Relogio()
    leitor = _no_aberto(relogio)
    assert leitor._piso_do_mudo == REPOUSO_DO_MUDO_S
    relogio.agora += REPOUSO_DO_MUDO_S - 0.05
    assert leitor.mudo is False
    relogio.agora += 0.1
    assert leitor.mudo is True
    _pacote(leitor, relogio)
    assert leitor.mudo is False


def test_o_no_que_fala_sem_parar_trinta_segundos_nunca_repousa() -> None:
    relogio = _Relogio()
    leitor = _no_aberto(relogio)
    for _ in range(30 * 66):
        relogio.agora += 1 / 66
        _pacote(leitor, relogio)
        assert leitor.mudo is False


def test_o_no_fechado_ou_que_acabou_de_reabrir_nao_e_mudo() -> None:
    """O cabo puxado é do `_reset_on_disconnect`; o nó reaberto recomeça em «não sei»."""
    relogio = _Relogio()
    leitor = _no_aberto(relogio)
    relogio.agora += 5.0
    assert leitor.mudo is True
    leitor._zerar_a_taxa(aberto=True)
    assert leitor.mudo is False
    _pacote(leitor, relogio)
    relogio.agora += 5.0
    assert leitor.mudo is True
    leitor._active_dev = None
    assert leitor.mudo is False


@pytest.mark.parametrize("caminho", ["xbox", "uhid", "gadget"])
@pytest.mark.parametrize("numero", [2, 3, 4])
def test_o_de_fora_que_cala_vai_ao_centro_e_a_volta_devolve_a_mao(
    caminho: str, numero: int
) -> None:
    relogio = _Relogio()
    pad = _o_pad(caminho, relogio, numero)
    try:
        jogador = _de_fora(numero, pad, _no_aberto(relogio))
        assert _laco(jogador) is False
        assert _eixos(pad) == _SEGURADO and _botoes(pad) == _APERTADO
        relogio.agora += 0.2
        assert _laco(jogador) is False
        assert _eixos(pad) == _SEGURADO
        relogio.agora += 0.3
        assert _laco(jogador) is True
        assert _eixos(pad) == _CENTRO and not _botoes(pad)
        relogio.agora += 3.0
        assert _laco(jogador) is True
        assert _eixos(pad) == _CENTRO and not _botoes(pad)
        _pacote(jogador.relogio_do_mudo, relogio)
        assert _laco(jogador) is False
        assert _eixos(pad) == _SEGURADO and _botoes(pad) == _APERTADO
    finally:
        _fechar(pad)


@pytest.mark.parametrize("caminho", ["uhid", "gadget"])
def test_o_de_fora_que_dirige_o_pad_do_p1_repousa_e_volta_pelo_mesmo_pad(caminho: str) -> None:
    """O Pro sozinho dirige o pad do P1: o relógio é do jogador, o repouso vai ao pad emprestado."""
    relogio = _Relogio()
    pad = _pad_do_uhid(relogio, caminho, 1)
    try:
        jogador = _de_fora(1, pad, _no_aberto(relogio), no_p1=True)
        _laco(jogador)
        relogio.agora += 1.0
        assert _laco(jogador) is True
        assert pad.peca_muda is True and tuple(pad._axes) == _CENTRO
        _pacote(jogador.relogio_do_mudo, relogio)
        assert _laco(jogador) is False
        assert pad.peca_muda is False and tuple(pad._axes) == _SEGURADO
    finally:
        _fechar(pad)


def test_na_mesa_mista_so_quem_calou_vai_ao_centro() -> None:
    """Dois de fora (um cala, outro fala) e um DualSense com o leitor dele: um não vira o outro."""
    relogio = _Relogio()
    calado = _de_fora(2, _o_pad("uhid", relogio, 2), _no_aberto(relogio))
    falando = _de_fora(3, _o_pad("xbox", relogio, 3), _no_aberto(relogio))
    dualsense_pad = _o_pad("uhid", relogio, 4)
    dualsense: Any = coop_mod._SecondaryPlayer(
        identity=_MAC[4], evdev_path="/dev/input/event4",
        reader=SimpleNamespace(), player_index=4, vpad=dualsense_pad,  # type: ignore[arg-type]
        motion_reader=SimpleNamespace(mudo=False),
    )
    try:
        for jogador in (calado, falando, dualsense):
            _laco(jogador)
        relogio.agora += 0.3
        _pacote(falando.relogio_do_mudo, relogio)
        relogio.agora += 0.3
        _pacote(falando.relogio_do_mudo, relogio)
        assert _laco(calado) is True
        assert _laco(falando) is False
        assert calado.vpad.peca_muda is True
        assert _eixos(falando.vpad) == _SEGURADO
        _laco(dualsense)
        assert dualsense_pad.peca_muda is False
        assert dualsense.calou_pelo_relogio is False
    finally:
        _fechar(calado.vpad)
        _fechar(dualsense_pad)


def test_o_forward_all_do_produto_repousa_o_de_fora_mudo_sem_ler_o_snapshot() -> None:
    """O `forward_all` de verdade: o de fora com o nó calado não tem o `snapshot()` lido."""
    relogio = _Relogio()
    lidos: list[str] = []
    cenarios = []
    for numero, caminho in ((2, "uhid"), (3, "xbox")):
        pad = _o_pad(caminho, relogio, numero)
        _segura(pad)
        jogador = _de_fora(numero, pad, _no_aberto(relogio))
        jogador.reader = SimpleNamespace(snapshot=lambda: lidos.append("snapshot"))
        cenarios.append(jogador)
    relogio.agora += 1.0
    gerente = SimpleNamespace(
        _ordem_pendente=False,
        _recolher_os_cedidos=lambda: None,
        _andar_a_fila=lambda: None,
        _promote_pending=lambda: None,
        _daemon=SimpleNamespace(store=None),
        _players={j.identity: j for j in cenarios},
        _espera=lambda _p: False,
    )
    try:
        with contextlib.suppress(AttributeError):
            coop_mod.CoopManager.forward_all(gerente)  # type: ignore[arg-type]
        assert lidos == []
        for jogador in cenarios:
            assert _eixos(jogador.vpad) == _CENTRO and not _botoes(jogador.vpad)
        assert cenarios[0].vpad.peca_muda is True
    finally:
        for jogador in cenarios:
            _fechar(jogador.vpad)


def test_o_relogio_nasce_com_o_de_fora_que_tem_mac_e_so_com_ele(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    subiu: list[str | None] = []

    class _Leitor:
        sobe = True

        def __init__(self, device_path: Path | None = None, target_uniq: str | None = None) -> None:
            self.alvo = target_uniq
            self.parou = False

        def start(self) -> bool:
            subiu.append(self.alvo)
            return type(self).sobe

        def stop(self) -> None:
            self.parou = True

    monkeypatch.setattr(er, "MotionSensorReader", _Leitor)
    gerente = SimpleNamespace(_relogio_tentado_em={})
    armar = coop_mod.CoopManager._armar_o_relogio_do_de_fora

    de_fora = _de_fora(2, _PadDoXbox(), None)
    de_fora.reader = SimpleNamespace()
    armar(gerente, de_fora)  # type: ignore[arg-type]
    assert subiu == [_MAC[2]] and isinstance(de_fora.relogio_do_mudo, _Leitor)
    armar(gerente, de_fora)  # type: ignore[arg-type]
    assert subiu == [_MAC[2]], "armar duas vezes não sobe um segundo leitor"

    sem_mac = _de_fora(3, _PadDoXbox(), None)
    sem_mac.identity = "path:/dev/input/event9"
    armar(gerente, sem_mac)  # type: ignore[arg-type]
    de_dualsense = _de_fora(4, _PadDoXbox(), None)
    de_dualsense.externo = False
    armar(gerente, de_dualsense)  # type: ignore[arg-type]
    assert subiu == [_MAC[2]]
    assert sem_mac.relogio_do_mudo is None and de_dualsense.relogio_do_mudo is None

    _Leitor.sobe = False
    sem_no = _de_fora(3, _PadDoXbox(), None)
    armar(gerente, sem_no)  # type: ignore[arg-type]
    assert subiu == [_MAC[2], _MAC[3]] and sem_no.relogio_do_mudo is None


def test_parar_o_relogio_para_o_leitor_e_devolve_o_pad_que_ficou_em_repouso() -> None:
    relogio = _Relogio()
    pad = _pad_do_uhid(relogio, "uhid", 2)
    try:
        jogador = _de_fora(2, pad, _no_aberto(relogio))
        _laco(jogador)
        relogio.agora += 1.0
        assert _laco(jogador) is True and pad.peca_muda is True
        gerente = SimpleNamespace(_relogio_tentado_em={_MAC[2]: 1.0})
        coop_mod.CoopManager._parar_o_relogio_do_de_fora(gerente, jogador)  # type: ignore[arg-type]
        assert jogador.relogio_do_mudo is None
        assert pad.peca_muda is False and jogador.calou_pelo_relogio is False
        assert gerente._relogio_tentado_em == {}
    finally:
        _fechar(pad)


def test_o_no_que_ainda_nao_existia_e_procurado_de_novo_a_cada_tanto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tentativas: list[str] = []
    sem_relogio = _de_fora(2, _PadDoXbox(), None)
    com_relogio = _de_fora(3, _PadDoXbox(), SimpleNamespace(esquecer_o_silencio=lambda: None))
    em_espera = _de_fora(4, _PadDoXbox(), None)
    em_espera.a_espera = True
    agora = [1000.0]
    monkeypatch.setattr(coop_mod, "time", SimpleNamespace(monotonic=lambda: agora[0]))

    def _armar(jogador: Any) -> None:
        tentativas.append(jogador.identity)
        gerente._relogio_tentado_em[jogador.identity] = agora[0]

    gerente = SimpleNamespace(
        _players={j.identity: j for j in (sem_relogio, com_relogio, em_espera)},
        _relogio_tentado_em={},
        _armar_o_relogio_do_de_fora=_armar,
        _daemon=SimpleNamespace(),
    )
    procurar = coop_mod.CoopManager._rearmar_os_relogios_dos_de_fora
    procurar(gerente)  # type: ignore[arg-type]
    assert tentativas == [_MAC[2]]
    agora[0] += coop_mod._RELOGIO_DO_DE_FORA_TENTA_S - 1.0
    procurar(gerente)  # type: ignore[arg-type]
    assert tentativas == [_MAC[2]]
    agora[0] += 1.0
    procurar(gerente)  # type: ignore[arg-type]
    assert tentativas == [_MAC[2], _MAC[2]]


def test_o_tique_do_promote_procura_o_no_que_faltava() -> None:
    chamadas: list[str] = []
    gerente = SimpleNamespace(
        _players={},
        _rearmar_os_relogios_dos_de_fora=lambda: chamadas.append("rearmou"),
        _na_ordem_da_carta=lambda _pendentes: [],
    )
    coop_mod.CoopManager._promote_pending(gerente)  # type: ignore[arg-type]
    assert chamadas == ["rearmou"]


def test_o_de_fora_que_some_do_lugar_para_o_relogio_junto_com_os_leitores() -> None:
    parados: list[str] = []
    jogador = _de_fora(2, None, object())
    jogador.reader = SimpleNamespace(
        set_grab=lambda _v: None, stop=lambda: parados.append("evdev")
    )
    gerente = SimpleNamespace(
        _parar_o_relogio_do_de_fora=lambda p: parados.append(f"relogio:{p.identity}"),
        _zerar_rumble_do_jogador=lambda _i: None,
        _numero_e_indice=lambda _p: {},
    )
    coop_mod.CoopManager._parar_no_lugar(gerente, jogador)  # type: ignore[arg-type]
    assert "relogio:" + _MAC[2] in parados and jogador.a_espera is True


def _nada(*_args: Any) -> None:
    return None


def test_o_de_fora_que_sai_da_mesa_para_o_relogio_junto() -> None:
    """O `_teardown_player` para o relógio do de fora: o leitor do nó de movimento não sobra."""
    parado: list[str] = []
    jogador = _de_fora(2, None, SimpleNamespace(stop=lambda: parado.append("relogio")))
    jogador.reader = SimpleNamespace(set_grab=_nada, stop=_nada)
    gerente = SimpleNamespace(
        _players={jogador.identity: jogador}, _relogio_tentado_em={_MAC[2]: 1.0},
        _calib_prazo={}, _calib_sem_leitura=set(), _pronto_desde={}, _recusas_do_numero={},
        _nascendo=None, _tirar_da_fila=_nada, _soltar_o_esconderijo=_nada, _levantar=_nada,
        _revert_single_player_led=_nada, _materialize_launch_env=_nada, player_count=lambda: 0,
    )
    gerente._parar_o_relogio_do_de_fora = functools.partial(
        coop_mod.CoopManager._parar_o_relogio_do_de_fora, gerente  # type: ignore[arg-type]
    )
    coop_mod.CoopManager._teardown_player(gerente, jogador.identity)  # type: ignore[arg-type]
    assert parado == ["relogio"]
    assert jogador.relogio_do_mudo is None and gerente._relogio_tentado_em == {}


@pytest.mark.parametrize("segura", ["held", "pending"])
def test_o_no_que_o_hub_segura_pelo_sensor_desligado_nao_vira_mudo(segura: str) -> None:
    """O sensor Desligado faz o hub segurar o nó de movimento: o silêncio é dele, não do rádio."""
    relogio = _Relogio()
    pad = _pad_do_uhid(relogio, "uhid", 2)
    hub = SimpleNamespace(estado="off")
    hub.grab_do_movimento = lambda _uniq: hub.estado
    jogador = _de_fora(2, pad, _no_aberto(relogio))
    gerente = SimpleNamespace(
        _players={jogador.identity: jogador},
        _relogio_tentado_em={},
        _daemon=SimpleNamespace(_garantir_sensor_hub=lambda: hub),
    )
    manter = coop_mod.CoopManager._rearmar_os_relogios_dos_de_fora
    try:
        REGISTRO.definir(_MAC[2], giroscopio=False)
        manter(gerente)  # type: ignore[arg-type]
        _pacote(jogador.relogio_do_mudo, relogio)
        relogio.agora += 1.0
        assert _laco(jogador) is False
        assert _eixos(pad) == _SEGURADO and pad.peca_muda is False
        REGISTRO.definir(_MAC[2], giroscopio=True)
        hub.estado = segura
        manter(gerente)  # type: ignore[arg-type]
        relogio.agora += 1.0
        assert _laco(jogador) is False and pad.peca_muda is False
        hub.estado = "off"
        manter(gerente)  # type: ignore[arg-type]
        assert jogador.relogio_surdo is False
        assert _laco(jogador) is False, "o silêncio de quando o hub segurava não vira mudo"
        _pacote(jogador.relogio_do_mudo, relogio)
        relogio.agora += 1.0
        assert _laco(jogador) is True and pad.peca_muda is True
    finally:
        REGISTRO.definir(_MAC[2], giroscopio=True)
        _fechar(pad)
