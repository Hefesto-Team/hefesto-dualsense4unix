from __future__ import annotations

import contextlib
import json
import os
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from evdev import ecodes
from pydualsense.enums import ConnectionType
from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core.evdev_reader import EvdevReader
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager, _SecondaryPlayer
from hefesto_dualsense4unix.integrations.uinput_gamepad import (
    BOTOES_POR_FLAVOR,
    BUTTON_TO_UINPUT,
    UinputGamepad,
)
from hefesto_dualsense4unix.utils.maquina import (
    FRASE_SEM_PERMISSAO_DE_LER,
    MaquinaConfig,
    chave_do_acionador,
    fundir_declaracao,
)

MACS = tuple(f"AA:BB:CC:00:00:0{n}" for n in range(1, 5))
UNIQS = tuple(m.replace(":", "").lower() for m in MACS)
TRANSPORTES = (ConnectionType.USB, ConnectionType.BT, ConnectionType.USB, ConnectionType.BT)
MASCARAS = ("dualsense", "xbox")

NOME = "Acionador de mentira"
FISICO = "usb-0000:00:14.0-9/input0"
VENDOR, PRODUCT = "1234", "abcd"
CHAVE = chave_do_acionador(VENDOR, PRODUCT, NOME, FISICO)
TECLA_1 = ecodes.KEY_ENTER
PEDAL = ecodes.KEY_SPACE


def _handle(transporte: ConnectionType) -> Any:
    inst = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    inst.leftMotor = 0
    inst.rightMotor = 0
    inst.light = DSLight()
    inst.audio = DSAudio()
    inst.triggerL = DSTrigger()
    inst.triggerR = DSTrigger()
    inst.conType = transporte
    inst._suppress_leds = True
    inst._rumble_active = False
    inst._rumble_stop_pending = False
    inst._bt_seq = 0
    inst._raw_trigger_right = None
    inst._raw_trigger_left = None
    inst.connected = True
    return inst


class _No:
    def __init__(self) -> None:
        self.teclas: set[int] = set()
        self.l2: int | None = None

    def write(self, tipo: int, codigo: int, valor: int) -> None:
        if tipo == ecodes.EV_KEY:
            (self.teclas.add if valor else self.teclas.discard)(codigo)
        elif tipo == ecodes.EV_ABS and codigo == ecodes.ABS_Z:
            self.l2 = valor

    def syn(self) -> None:
        pass


def _botao_do_pad(pad: UinputGamepad, nome: str) -> str:
    return str(BOTOES_POR_FLAVOR.get(pad.mascara_no_jogo, BUTTON_TO_UINPUT)[nome])


def _pad(mascara: str) -> tuple[UinputGamepad, _No]:
    no = _No()
    pad = UinputGamepad(flavor=mascara)
    pad._device = no
    pad._ecodes = ecodes
    return pad, no


class _Leitor:
    grab_state = "held"

    def snapshot(self) -> Any:
        return SimpleNamespace(lx=128, ly=128, rx=128, ry=128, l2_raw=0, r2_raw=0,
                               buttons_pressed=frozenset())


class _Acionador:
    def __init__(self) -> None:
        self.fila: list[Any] = []
        self.preso = False
        self.fechado = False
        self.saiu = False
        self.fd, self._escreve = os.pipe()

    def apertar(self, codigo: int, valor: int = 1) -> None:
        self.fila.append(SimpleNamespace(type=ecodes.EV_KEY, code=codigo, value=valor))
        os.write(self._escreve, b"!")

    def read_one(self) -> Any:
        if self.saiu:
            raise OSError(19, "No such device")
        if not self.fila:
            return None
        os.read(self.fd, 1)
        return self.fila.pop(0)

    def grab(self) -> None:
        self.preso = True

    def ungrab(self) -> None:
        self.preso = False

    def close(self) -> None:
        self.fechado = True
        for fd in (self.fd, self._escreve):
            with contextlib.suppress(OSError):
                os.close(fd)


def _sys_de_mentira(raiz: Path) -> Path:
    for evento, nome, fisico, vendor, product in (
            ("event3", "Teclado da casa", "usb-0000:00:14.0-1/input0", "046d", "c31c"),
            ("event7", NOME, FISICO, VENDOR, PRODUCT)):
        dentro = raiz / evento / "device"
        (dentro / "id").mkdir(parents=True)
        (dentro / "name").write_text(nome + "\n")
        (dentro / "phys").write_text(fisico + "\n")
        (dentro / "id" / "vendor").write_text(vendor + "\n")
        (dentro / "id" / "product").write_text(product + "\n")
    return raiz


class _Mesa:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mascara: str,
                 controle: str | None, teclas: dict[str, str] | None = None) -> None:
        monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
        monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
        reader = EvdevReader(device_path=None)
        reader._device_path = None
        backend = bp.PyDualSenseController(evdev_reader=reader)
        backend._handles = {mac: _handle(t) for mac, t in zip(MACS, TRANSPORTES, strict=True)}
        backend._primary_key = MACS[0]
        pads = [_pad(mascara) for _ in UNIQS]
        self.pads = [pad for pad, _ in pads]
        self.nos = [no for _, no in pads]
        self.acionador = _Acionador()
        self.abertos: list[str] = []
        self.em_jogo = False
        self.agora = 0.0

        def abrir(evento: str) -> Any:
            self.abertos.append(evento)
            return self.acionador

        self.ponte = gp.PonteDosAcionadores(
            raiz=_sys_de_mentira(tmp_path / "input"), abrir=abrir, relogio=lambda: self.agora)
        declarado = {} if controle is None else {CHAVE: {
            "nome": NOME, "controle": controle,
            "teclas": teclas if teclas is not None else {str(TECLA_1): "cross",
                                                         str(PEDAL): "l2"}}}
        self.daemon = SimpleNamespace(
            store=StateStore(),
            controller=SimpleNamespace(primary_uniq=UNIQS[0]),
            config=SimpleNamespace(coop_enabled=True, gamepad_flavor=mascara),
            identity_registry=None,
            _gamepad_device=self.pads[0],
            _coop_manager=None,
            _hotkey_manager=None,
            _maquina=MaquinaConfig.model_validate({"acionadores": declarado}),
            _ponte_dos_acionadores=self.ponte,
            _janela_de_jogo_em_foco=lambda: self.em_jogo,
        )
        self.coop = CoopManager(self.daemon)
        for n, uniq in enumerate(UNIQS[1:], 2):
            self.coop._players[uniq] = _SecondaryPlayer(
                identity=uniq, evdev_path=f"/dev/input/event{n + 10}",
                reader=cast(Any, _Leitor()), player_index=n, vpad=self.pads[n - 1])

    def tique(self) -> None:
        estado = SimpleNamespace(raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128,
                                 l2_raw=0, r2_raw=0)
        gp.andar_os_acionadores(self.daemon)
        gp.dispatch_gamepad(self.daemon, estado, frozenset())
        self.coop.forward_all()

    def com_a_cruz(self) -> list[bool]:
        cruz = [cast(int, getattr(ecodes, _botao_do_pad(pad, "cross"))) for pad in self.pads]
        return [c in no.teclas for c, no in zip(cruz, self.nos, strict=True)]


@pytest.fixture
def mesas() -> Any:
    criadas: list[_Mesa] = []
    yield criadas
    for mesa in criadas:
        mesa.ponte.parar()


@pytest.mark.parametrize("mascara", MASCARAS)
@pytest.mark.parametrize("jogador", range(4))
def test_a_tecla_do_acionador_sai_como_o_botao_escolhido_no_pad_daquele_controle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mesas: list[_Mesa], mascara: str,
    jogador: int,
) -> None:
    mesa = _Mesa(monkeypatch, tmp_path, mascara, UNIQS[jogador])
    mesas.append(mesa)
    mesa.tique()
    assert mesa.abertos == ["event7"], "a ponte abre só o aparelho declarado, achado pelo /sys"
    assert mesa.com_a_cruz() == [False] * 4

    mesa.acionador.apertar(TECLA_1)
    mesa.tique()
    esperado = [n == jogador for n in range(4)]
    assert mesa.com_a_cruz() == esperado

    mesa.acionador.apertar(TECLA_1, 2)
    mesa.tique()
    assert mesa.com_a_cruz() == esperado

    mesa.acionador.apertar(TECLA_1, 0)
    mesa.tique()
    assert mesa.com_a_cruz() == [False] * 4


@pytest.mark.parametrize("mascara", MASCARAS)
@pytest.mark.parametrize("jogador", range(4))
def test_o_pedal_no_l2_aperta_o_gatilho_inteiro(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mesas: list[_Mesa], mascara: str,
    jogador: int,
) -> None:
    mesa = _Mesa(monkeypatch, tmp_path, mascara, UNIQS[jogador])
    mesas.append(mesa)
    mesa.acionador.apertar(PEDAL)
    mesa.tique()
    assert [no.l2 for no in mesa.nos] == [255 if n == jogador else 0 for n in range(4)]
    mesa.acionador.apertar(PEDAL, 0)
    mesa.tique()
    assert [no.l2 for no in mesa.nos] == [0, 0, 0, 0]


def test_sem_o_mapeamento_a_tecla_nao_chega_a_pad_nenhum(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mesas: list[_Mesa],
) -> None:
    mesa = _Mesa(monkeypatch, tmp_path, "dualsense", None)
    mesas.append(mesa)
    mesa.acionador.apertar(TECLA_1)
    mesa.tique()
    assert mesa.abertos == []
    assert mesa.com_a_cruz() == [False] * 4


def test_a_tecla_sem_botao_escolhido_nao_vira_botao(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mesas: list[_Mesa],
) -> None:
    mesa = _Mesa(monkeypatch, tmp_path, "dualsense", UNIQS[0], {str(PEDAL): "circle"})
    mesas.append(mesa)
    mesa.acionador.apertar(TECLA_1)
    mesa.tique()
    assert mesa.com_a_cruz() == [False] * 4


def test_fora_do_jogo_o_aparelho_e_do_sistema_e_no_jogo_fica_preso(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mesas: list[_Mesa],
) -> None:
    mesa = _Mesa(monkeypatch, tmp_path, "dualsense", UNIQS[0])
    mesas.append(mesa)
    mesa.tique()
    assert not mesa.acionador.preso
    mesa.em_jogo, mesa.agora = True, gp.OLHAR_O_FOCO_A_CADA_S
    mesa.tique()
    assert mesa.acionador.preso
    mesa.em_jogo, mesa.agora = False, 2 * gp.OLHAR_O_FOCO_A_CADA_S
    mesa.tique()
    assert not mesa.acionador.preso
    mesa.em_jogo, mesa.agora = True, 3 * gp.OLHAR_O_FOCO_A_CADA_S
    mesa.tique()
    assert mesa.acionador.preso
    from hefesto_dualsense4unix.daemon.subsystems import rumble

    for nome in ("_largar_o_p1_que_nasce", "stop_motion_reader", "soltar_a_ativacao",
                 "_materialize_launch_env"):
        monkeypatch.setattr(gp, nome, lambda d: None)
    monkeypatch.setattr(rumble, "zero_motors_on_mode_exit", lambda d: None)
    mesa.daemon._gamepad_device = None
    gp.stop_gamepad_emulation(cast(Any, mesa.daemon), persist=False, release_grab=False)
    assert not mesa.acionador.preso and mesa.acionador.fechado


def test_o_aparelho_que_sai_da_porta_solta_a_tecla_e_volta_quando_volta(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mesas: list[_Mesa],
) -> None:
    mesa = _Mesa(monkeypatch, tmp_path, "dualsense", UNIQS[0])
    mesas.append(mesa)
    mesa.acionador.apertar(TECLA_1)
    mesa.tique()
    assert mesa.com_a_cruz()[0]
    mesa.acionador.saiu = True
    mesa.tique()
    assert mesa.com_a_cruz() == [False] * 4
    mesa.acionador.saiu = False
    mesa.agora = gp.PROCURAR_O_ACIONADOR_A_CADA_S
    mesa.tique()
    assert mesa.abertos == ["event7", "event7"]


def test_a_declaracao_que_esquece_o_acionador_fecha_o_aparelho(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mesas: list[_Mesa],
) -> None:
    mesa = _Mesa(monkeypatch, tmp_path, "dualsense", UNIQS[0])
    mesas.append(mesa)
    mesa.tique()
    bruto = fundir_declaracao(mesa.daemon._maquina.model_dump(), {"acionadores": {CHAVE: None}})
    mesa.daemon._maquina = MaquinaConfig.model_validate(bruto)
    mesa.tique()
    assert mesa.acionador.fechado


def test_daemon_sem_declaracao_nao_cria_ponte_nem_le_o_sys() -> None:
    for maquina in (None, MaquinaConfig(), SimpleNamespace(acionadores=object())):
        daemon = SimpleNamespace(_maquina=maquina)
        gp.andar_os_acionadores(daemon)
        assert gp.ponte_dos_acionadores(daemon) is None
        assert not hasattr(daemon, "_ponte_dos_acionadores")


def test_o_maquina_json_guarda_o_acionador_pela_chave_sem_endereco() -> None:
    assert CHAVE.startswith(f"{VENDOR}:{PRODUCT}:") and len(CHAVE) == 18
    assert FISICO not in CHAVE
    doc = MaquinaConfig.model_validate({"acionadores": {CHAVE: {
        "controle": UNIQS[2], "teclas": {"28": "cross", "57": "l2"}}}})
    assert doc.acionadores[CHAVE].teclas == {"28": "cross", "57": "l2"}
    junto = fundir_declaracao(doc.model_dump(), {"acionadores": {CHAVE: {"teclas": {"57": None}}}})
    assert MaquinaConfig.model_validate(junto).acionadores[CHAVE].teclas == {"28": "cross"}
    ruins: tuple[dict[str, Any], ...] = (
        {"x": {}}, {CHAVE: {"teclas": {"28": "ps"}}},
        {CHAVE: {"teclas": {"tecla": "cross"}}}, {CHAVE: {"controle": "02fe000000ff"}})
    for ruim in ruins:
        with pytest.raises(ValueError):
            MaquinaConfig.model_validate({"acionadores": ruim})
    assert json.loads(doc.model_dump_json())["acionadores"][CHAVE]["controle"] == UNIQS[2]


def test_dois_acionadores_iguais_em_portas_diferentes_sao_dois() -> None:
    outro = chave_do_acionador(VENDOR, PRODUCT, NOME, "usb-0000:00:14.0-4/input0")
    assert outro != CHAVE and outro.split(":")[:2] == CHAVE.split(":")[:2]
    assert chave_do_acionador(VENDOR, PRODUCT, NOME, FISICO) == CHAVE


RAIZ = Path(__file__).resolve().parents[2]
LUGAR = "AA:BB:CC:00:00:F0"
PLASTICOS = ("Cosmic Red", "Starlight Blue", "White", "Galactic Purple")
COLORWAYS = ("cosmic-red", "starlight-blue", "white", "galactic-purple")


@pytest.fixture
def a08() -> Any:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.pacotes.a08_conexoes`, que carrega o GTK")
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    a08_conexoes._RASCUNHO = None
    yield a08_conexoes
    a08_conexoes._RASCUNHO = None


class _Ponte:
    def __init__(self) -> None:
        self.chamadas: list[dict[str, Any]] = []

    def machine_declare(self, declaracao: dict[str, Any]) -> tuple[bool, str | None]:
        from hefesto_dualsense4unix.utils import maquina

        self.chamadas.append(declaracao)
        maquina.gravar_maquina_com_descartes(declaracao)
        return True, None


def _declarado(teclas: dict[str, str] | None = None) -> MaquinaConfig:
    return MaquinaConfig.model_validate({"acionadores": {CHAVE: {
        "controle": UNIQS[1], "teclas": teclas or {str(TECLA_1): "cross", str(PEDAL): "l2"}}}})


def _cena(a08: Any, monkeypatch: pytest.MonkeyPatch, declaracao: MaquinaConfig) -> dict[str, Any]:
    ctx = SimpleNamespace(mesa=[{"uniq": MACS[i], "nome": PLASTICOS[i], "cor": COLORWAYS[i]}
                                for i in range(4)])
    cena = {"aparelhos": a08._os_acionadores_declarados(declaracao, [{"id": LUGAR}]),
            "lugares": [{"id": LUGAR}],
            "quem_recebe": a08._quem_recebe_da_mesa(ctx, declaracao),
            "colorway_de": a08._colorways_da_mesa(ctx)}
    monkeypatch.setattr(a08, "_CENA_NA_TELA", cena)
    monkeypatch.setattr(a08, "_declaracao", lambda: declaracao)
    return cena


def test_o_clique_no_desenho_escolhe_o_botao_e_o_guardar_declara_pela_chave(
        a08: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.utils import maquina

    _cena(a08, monkeypatch, _declarado())
    monkeypatch.setattr(a08, "_reler_a_declaracao", lambda: None)
    ponte = _Ponte()
    assert a08.usar_como_botoes(None, {"alvo": CHAVE}, ponte) == {"armou": True}
    a08.acionador_botao(None, {"entrada": "circle", "forma": {"tecla": str(TECLA_1),
                                                               "acionador-quem": UNIQS[3]}}, ponte)
    a08.acionador_botao(None, {"entrada": "stick_r", "forma": {"tecla": str(PEDAL)}}, ponte)
    with pytest.raises(ValueError):
        a08.acionador_botao(None, {"entrada": "ps", "forma": {"tecla": str(PEDAL)}}, ponte)
    assert ponte.chamadas == []
    a08.acionador_guardar(None, {"forma": {"acionador-quem": UNIQS[3]}}, ponte)
    assert ponte.chamadas == [{"acionadores": {CHAVE: {
        "nome": None, "controle": UNIQS[3],
        "teclas": {str(TECLA_1): "circle", str(PEDAL): "r3"}}}}]
    gravado = maquina.carregar_maquina().acionadores[CHAVE]
    assert (gravado.controle, gravado.teclas) == (UNIQS[3], {str(TECLA_1): "circle",
                                                               str(PEDAL): "r3"})
    assert a08._RASCUNHO is None


def test_a_tecla_nova_chega_numa_thread_e_o_aparelho_nunca_fica_preso(
        a08: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import time

    _cena(a08, monkeypatch, _declarado({str(TECLA_1): "cross"}))
    monkeypatch.setattr(a08, "_RAIZ_DAS_ENTRADAS", str(_sys_de_mentira(tmp_path / "input")))
    acionador = _Acionador()
    abertos: list[str] = []

    def abrir(evento: str) -> _Acionador:
        abertos.append(evento)
        acionador.apertar(PEDAL, 0)
        acionador.apertar(PEDAL, 1)
        return acionador

    monkeypatch.setattr(a08, "_ABRIR_O_EVENTO", abrir)
    a08.usar_como_botoes(None, {"alvo": CHAVE}, None)
    assert a08.acionador_nova_tecla(None, {}, None) == {"armou": True}
    fim = time.monotonic() + 5
    while a08._RASCUNHO.esperando and time.monotonic() < fim:
        time.sleep(0.01)
    assert abertos == ["event7"] and acionador.fechado and not acionador.preso
    assert a08._RASCUNHO.teclas[-1] == [PEDAL, "Tecla 2", None]
    assert a08._RASCUNHO.sel == PEDAL
    teclas = a08.campos_do_acionador(a08._CENA_NA_TELA)["acionador-teclas"]
    assert f'value="{PEDAL}" data-linha="tecla" checked' in teclas


def test_o_aparelho_desligado_recusa_esperar_a_tecla(
        a08: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _cena(a08, monkeypatch, _declarado())
    (tmp_path / "vazio").mkdir()
    monkeypatch.setattr(a08, "_RAIZ_DAS_ENTRADAS", str(tmp_path / "vazio"))
    monkeypatch.setattr(a08, "_ABRIR_O_EVENTO", lambda e: pytest.fail("abriu sem aparelho"))
    with pytest.raises(RuntimeError, match="não está ligado"):
        a08.acionador_nova_tecla(None, {}, None)


def test_o_aparelho_que_o_sistema_nao_deixa_ler_falha_o_clique_e_nao_fica_esperando(
        a08: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _cena(a08, monkeypatch, _declarado())
    monkeypatch.setattr(a08, "_RAIZ_DAS_ENTRADAS", str(_sys_de_mentira(tmp_path / "input")))

    def recusar(evento: str) -> Any:
        raise PermissionError(13, "Permission denied", f"/dev/input/{evento}")

    monkeypatch.setattr(a08, "_ABRIR_O_EVENTO", recusar)
    a08.usar_como_botoes(None, {"alvo": CHAVE}, None)
    with pytest.raises(RuntimeError, match=re.escape(FRASE_SEM_PERMISSAO_DE_LER)):
        a08.acionador_nova_tecla(None, {}, None)
    assert not a08._RASCUNHO.esperando


def test_sem_a_cor_lida_os_controles_se_separam_pela_via(a08: Any) -> None:
    ctx = SimpleNamespace(mesa=[
        {"uniq": MACS[0], "nome": "DualSense", "cor": "", "via": "USB"},
        {"uniq": MACS[1], "nome": "DualSense", "cor": "", "via": "BT"},
        {"uniq": MACS[2], "nome": "White", "cor": "white", "via": "BT"}])
    assert a08._quem_recebe_da_mesa(ctx, MaquinaConfig()) == [
        (UNIQS[0], "DualSense · USB"), (UNIQS[1], "DualSense · BT"), (UNIQS[2], "White")]


def test_tirar_todas_as_teclas_esquece_o_acionador(
        a08: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    _cena(a08, monkeypatch, _declarado())
    monkeypatch.setattr(a08, "_reler_a_declaracao", lambda: None)
    ponte = _Ponte()
    a08.usar_como_botoes(None, {"alvo": CHAVE}, ponte)
    for linha in a08._RASCUNHO.teclas:
        linha[2] = None
    a08.acionador_guardar(None, {"forma": {}}, ponte)
    assert ponte.chamadas == [{"acionadores": {CHAVE: None}}]


def test_os_quatro_gestos_novos_tem_linha_na_camada(a08: Any) -> None:
    from hefesto_dualsense4unix.interface.pacotes import camada

    for nome in ("usar-como-botoes", "acionador-nova-tecla", "acionador-botao",
                 "acionador-guardar"):
        assert ("08-conexoes.html", nome) in camada.CAMADA, nome


def test_o_tique_da_pagina_escreve_a_janela_do_acionador(
        a08: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.interface import aba08

    monkeypatch.setattr(a08, "cena_do_radio", lambda _ctx: aba08.CENA_DO_RADIO)
    monkeypatch.setattr(a08, "_CENA_NA_TELA", {})
    campos = a08.campos_do_radio(None)
    assert not set(campos) & {c for c in a08.campos_da_secao(aba08.CENA_DO_RADIO)
                              if c.startswith("acionador-")}
    assert campos["acionador-desenho"] == "cosmic-red"
    assert campos["acionador-titulo"] == "Acionador USB · usar como botões de"
    assert ">Pedal<" in campos["acionador-teclas"] and ">L2<" in campos["acionador-teclas"]
    assert 'selected>Cosmic Red' in campos["acionador-quem"]
    assert campos["acionador-brilho"] == (
        "#acionador #ac-cross .peca,#acionador #ac-circle .peca,#acionador #ac-l2 .peca"
        "{fill:#bd93f9 !important}")


def test_a_tecla_que_perdeu_o_botao_sai_do_maquina_json(
        a08: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.utils import maquina

    maquina.gravar_maquina_com_descartes(_declarado().model_dump(exclude_none=True))
    _cena(a08, monkeypatch, _declarado())
    monkeypatch.setattr(a08, "_reler_a_declaracao", lambda: None)
    ponte = _Ponte()
    a08.usar_como_botoes(None, {"alvo": CHAVE}, ponte)
    next(t for t in a08._RASCUNHO.teclas if t[0] == PEDAL)[2] = None
    a08.acionador_guardar(None, {"forma": {}}, ponte)
    assert ponte.chamadas[-1]["acionadores"][CHAVE]["teclas"] == {str(TECLA_1): "cross",
                                                                  str(PEDAL): None}
    assert maquina.carregar_maquina().acionadores[CHAVE].teclas == {str(TECLA_1): "cross"}


_CLICAR_O_CIRCULO = r"""
(function(){
  const radio = document.querySelectorAll('#acionador .ac-tecla input')[1];
  const g = document.querySelector('#acionador g[data-entrada="circle"]');
  if (!radio || !g) { return 'sem a tecla 2 ou o círculo'; }
  radio.checked = true;
  g.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true}));
  return 'clicou';
})()
"""


def test_o_clique_no_botao_do_desenho_sai_do_ouvinte_do_piloto_com_a_tecla() -> None:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("abre a página num WebKit")
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    from hefesto_dualsense4unix.interface import hefesto_vivo, onde

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    mensagens: list[dict[str, Any]] = []
    respostas: list[str] = []
    ucm = WebKit2.UserContentManager()
    ucm.register_script_message_handler("hefesto")
    ucm.connect("script-message-received::hefesto",
                lambda _u, r: mensagens.append(json.loads(r.get_js_value().to_string())))
    view = WebKit2.WebView.new_with_user_content_manager(ucm)
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(1212, 809)
    janela.add(view)
    janela.show_all()
    fila = [hefesto_vivo.BOOTSTRAP, _CLICAR_O_CIRCULO]

    def seguinte() -> bool:
        if not fila:
            GLib.timeout_add(300, lambda: (Gtk.main_quit(), False)[1])
            return False
        js = fila.pop(0)

        def respondeu(v: Any, res: Any, _u: Any = None) -> None:
            try:
                respostas.append(v.evaluate_javascript_finish(res).to_string())
            except Exception as erro:
                respostas.append(f"ERRO {erro}")
            GLib.idle_add(seguinte)

        view.evaluate_javascript(js, -1, None, None, None, respondeu, None)
        return False

    def carregou(_v: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            seguinte()

    view.connect("load-changed", carregou)
    view.load_uri(onde.pagina("08-conexoes.html", publicado=False).as_uri())
    guarda = GLib.timeout_add(30000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert respostas == ["ok", "clicou"], respostas
    gestos = [m for m in mensagens if m.get("gesto") == "acionador-botao"]
    assert len(gestos) == 1, f"o clique no Círculo não saiu do ouvinte: {mensagens}"
    assert gestos[0]["entrada"] == "circle"
    assert gestos[0]["forma"]["tecla"] == "257"
