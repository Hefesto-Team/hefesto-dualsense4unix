from __future__ import annotations

from typing import Any

import pytest

from hefesto_dualsense4unix.core import physical_report_reader as prr
from hefesto_dualsense4unix.core.virtual_motion import (
    FAIXA_ACELEROMETRO,
    FAIXA_GIROSCOPIO,
    REGISTRO,
    TAMANHO_DA_JANELA,
    EstadoDosSensores,
    RegistroDeSensores,
    chave_de_sensor,
    janela_com_sensores,
    sensores_vivos_na_janela,
)
from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import (
    ControllerOverrides,
    ControllerSensoresOverride,
    MatchAny,
    Profile,
)

PECA = "aa:bb:cc:00:00:01"
OUTRA = "aa:bb:cc:00:00:02"

JANELA_VIVA = bytes(range(1, TAMANHO_DA_JANELA + 1))


@pytest.fixture(autouse=True)
def _registro_limpo() -> Any:
    REGISTRO.limpar()
    yield
    REGISTRO.limpar()


def test_desligar_o_giro_nao_toca_no_acelerometro() -> None:
    fora = janela_com_sensores(JANELA_VIVA, giroscopio=False)
    assert fora[FAIXA_GIROSCOPIO] == bytes(6)
    assert fora[FAIXA_ACELEROMETRO] == JANELA_VIVA[FAIXA_ACELEROMETRO]


def test_desligar_o_acelerometro_nao_toca_no_giro() -> None:
    fora = janela_com_sensores(JANELA_VIVA, acelerometro=False)
    assert fora[FAIXA_ACELEROMETRO] == bytes(6)
    assert fora[FAIXA_GIROSCOPIO] == JANELA_VIVA[FAIXA_GIROSCOPIO]


def test_o_touchpad_e_o_relogio_atravessam_o_interruptor() -> None:
    fora = janela_com_sensores(JANELA_VIVA, giroscopio=False, acelerometro=False)
    assert fora[12:] == JANELA_VIVA[12:], "o timestamp/touchpad foi junto"


def test_com_os_dois_ligados_a_janela_volta_sem_copia() -> None:
    assert janela_com_sensores(JANELA_VIVA) is JANELA_VIVA


def test_janela_de_tamanho_errado_volta_verbatim() -> None:
    torta = b"\x01\x02\x03"
    assert janela_com_sensores(torta, giroscopio=False) is torta


def test_a_faixa_de_cada_sensor_casa_com_a_do_vpad() -> None:
    from hefesto_dualsense4unix.integrations import uhid_gamepad as ug

    assert TAMANHO_DA_JANELA == ug._MOTION_WINDOW_LEN
    assert FAIXA_GIROSCOPIO.start + ug._MOTION_WINDOW_START == 15
    assert FAIXA_ACELEROMETRO.start + ug._MOTION_WINDOW_START == 21
    assert FAIXA_ACELEROMETRO.stop + ug._MOTION_WINDOW_START == 27


def test_sem_entrada_os_dois_nascem_ligados() -> None:
    assert RegistroDeSensores().estado(PECA) == EstadoDosSensores(True, True)


def test_desligar_um_nao_liga_o_outro_de_volta() -> None:
    reg = RegistroDeSensores()
    reg.definir(PECA, giroscopio=False, acelerometro=False)
    assert reg.definir(PECA, giroscopio=True) == EstadoDosSensores(True, False)


def test_o_registro_e_por_peca() -> None:
    reg = RegistroDeSensores()
    reg.definir(PECA, giroscopio=False)
    assert reg.estado(OUTRA).giroscopio is True


def test_voltar_a_tudo_ligado_apaga_a_entrada() -> None:
    reg = RegistroDeSensores()
    reg.definir(PECA, giroscopio=False)
    reg.definir(PECA, giroscopio=True)
    assert reg.desligados() == {}


def test_o_endereco_casa_em_maiuscula_e_minuscula() -> None:
    reg = RegistroDeSensores()
    reg.definir(PECA.upper(), giroscopio=False)
    assert reg.estado(PECA).giroscopio is False


class _VpadDeMentira:
    def __init__(self) -> None:
        self.janelas: list[bytes] = []

    def forward_motion(self, window: bytes) -> None:
        self.janelas.append(bytes(window))


def _reader_com_peca(vpad: Any, uniq: str | None) -> Any:
    leitor = prr.PhysicalReportReader(
        path_provider=lambda: None, vpad=vpad, jogo_aberto=lambda: True
    )
    leitor._uniq_aberto = uniq
    return leitor


def test_a_janela_que_chega_ao_vpad_perde_o_giro() -> None:
    vpad = _VpadDeMentira()
    leitor = _reader_com_peca(vpad, PECA)
    REGISTRO.definir(PECA, giroscopio=False)

    leitor._emit(JANELA_VIVA, 1.0)

    assert vpad.janelas, "o vpad não recebeu janela nenhuma"
    saiu = vpad.janelas[-1]
    assert sensores_vivos_na_janela(saiu) == EstadoDosSensores(False, True)
    assert saiu[FAIXA_ACELEROMETRO] == JANELA_VIVA[FAIXA_ACELEROMETRO]


def test_sem_saber_de_quem_e_a_janela_o_filtro_nao_age() -> None:
    vpad = _VpadDeMentira()
    leitor = _reader_com_peca(vpad, None)
    REGISTRO.definir(PECA, giroscopio=False)

    leitor._emit(JANELA_VIVA, 1.0)

    assert vpad.janelas[-1] == JANELA_VIVA


def test_o_cache_do_reader_guarda_o_que_o_fisico_mandou() -> None:
    vpad = _VpadDeMentira()
    leitor = _reader_com_peca(vpad, PECA)
    REGISTRO.definir(PECA, giroscopio=False, acelerometro=False)

    leitor._emit(JANELA_VIVA, 1.0)

    assert leitor._last_window == JANELA_VIVA


def test_uniq_do_hidraw_recusa_caminho_que_nao_e_hidraw() -> None:
    assert prr.uniq_do_hidraw("/dev/input/event22") is None
    assert prr.uniq_do_hidraw("") is None


def test_uniq_do_hidraw_le_o_hid_uniq_do_sysfs(tmp_path: Any) -> None:
    no = tmp_path / "hidraw9" / "device"
    no.mkdir(parents=True)
    (no / "uevent").write_text(
        f"DRIVER=playstation\nHID_UNIQ={PECA.upper()}\n", encoding="utf-8"
    )
    original = prr._RAIZ_HIDRAW
    try:
        prr._RAIZ_HIDRAW = str(tmp_path)
        assert prr.uniq_do_hidraw("/dev/hidraw9") == PECA
    finally:
        prr._RAIZ_HIDRAW = original


class _MotionDeMentira:
    def __init__(self, uniq: str, node: Any) -> None:
        self.uniq = uniq
        self.grab_state = "off"
        self.parado = False

    def start(self) -> bool:
        return True

    def stop(self) -> None:
        self.parado = True

    def set_grab(self, grab: bool) -> bool:
        self.grab_state = "held" if grab else "off"
        return True

    def snapshot(self) -> Any:  # pragma: no cover
        raise AssertionError("esta régua não lê valor")


def _hub_com_dublês(relogio: Any) -> tuple[SensorHub, dict[str, _MotionDeMentira]]:
    criados: dict[str, _MotionDeMentira] = {}

    def fabrica(uniq: str, node: Any) -> _MotionDeMentira:
        criados[uniq] = _MotionDeMentira(uniq, node)
        return criados[uniq]

    hub = SensorHub(
        motion_factory=fabrica,
        touch_factory=lambda u, n: _MotionDeMentira(u, n),
        gamepad_factory=lambda u, n: _MotionDeMentira(u, n),
        descobrir_motion=lambda: {PECA: "/dev/input/event22", OUTRA: "/dev/x"},
        descobrir_touch=dict,
        descobrir_gamepad=dict,
        relogio=relogio,
        auto_manutencao=False,
    )
    return hub, criados


def test_o_no_de_movimento_fica_exclusivo_quando_o_usuario_desliga() -> None:
    agora = [100.0]
    hub, criados = _hub_com_dublês(lambda: agora[0])
    hub.leitura(PECA)
    hub.reconciliar()
    assert criados[PECA].grab_state == "off", "grab sem quem usa pedir nada"

    REGISTRO.definir(PECA, giroscopio=False)
    hub.reconciliar()

    assert criados[PECA].grab_state == "held"
    assert hub.grab_do_movimento(PECA) == "held"


def test_ligar_de_volta_solta_o_no() -> None:
    agora = [100.0]
    hub, criados = _hub_com_dublês(lambda: agora[0])
    hub.leitura(PECA)
    REGISTRO.definir(PECA, giroscopio=False)
    hub.reconciliar()
    assert criados[PECA].grab_state == "held"

    REGISTRO.definir(PECA, giroscopio=True)
    hub.reconciliar()

    assert criados[PECA].grab_state == "off"


def test_desligar_uma_peca_nao_graba_o_no_da_vizinha() -> None:
    agora = [100.0]
    hub, criados = _hub_com_dublês(lambda: agora[0])
    hub.leitura(PECA)
    hub.leitura(OUTRA)
    REGISTRO.definir(PECA, giroscopio=False)
    hub.reconciliar()

    assert criados[PECA].grab_state == "held"
    assert criados[OUTRA].grab_state == "off"


def test_o_reader_do_movimento_sobrevive_a_gui_fechada() -> None:
    agora = [100.0]
    hub, criados = _hub_com_dublês(lambda: agora[0])
    hub.leitura(PECA)
    REGISTRO.definir(PECA, giroscopio=False)
    hub.reconciliar()
    reader = criados[PECA]

    agora[0] += SensorHub._DEMANDA_TTL_S + 60.0
    hub.reconciliar()

    assert not reader.parado, "o reader do sensor desligado foi podado"
    assert hub.grab_do_movimento(PECA) == "held"


def test_a_gui_fechada_ainda_poda_quem_esta_ligado() -> None:
    agora = [100.0]
    hub, criados = _hub_com_dublês(lambda: agora[0])
    hub.leitura(OUTRA)
    hub.reconciliar()
    reader = criados[OUTRA]

    agora[0] += SensorHub._DEMANDA_TTL_S + 60.0
    hub.reconciliar()

    assert reader.parado
    assert hub.grab_do_movimento(OUTRA) == "sem_reader"


def test_o_reader_de_motion_de_verdade_sabe_grabar() -> None:
    from hefesto_dualsense4unix.core.evdev_reader import (
        EvdevReader,
        MotionSensorReader,
        TouchpadReader,
    )

    for classe in (MotionSensorReader, EvdevReader, TouchpadReader):
        leitor = classe(device_path=None, target_uniq=PECA)
        assert leitor.grab_state == "off"
        assert leitor.set_grab(True) is True
        assert leitor.grab_state == "pending", classe.__name__


def test_o_grab_volta_a_pendente_quando_o_no_cai() -> None:
    from hefesto_dualsense4unix.core.evdev_reader import MotionSensorReader

    leitor = MotionSensorReader(device_path=None, target_uniq=PECA)
    leitor.set_grab(True)
    leitor._grab_state = "held"
    leitor._reset_on_disconnect()
    assert leitor.grab_state == "pending"


class _StoreVazia:
    active_profile = None

    def snapshot(self) -> Any:  # pragma: no cover
        raise AssertionError("o applier de sensor não lê o store")


def test_o_perfil_desliga_o_sensor_daquela_peca() -> None:
    gerente = ProfileManager(
        controller=object(),  # type: ignore[arg-type]
        store=_StoreVazia(),  # type: ignore[arg-type]
    )
    perfil = Profile(
        name="uma_peca_so",
        match=MatchAny(),
        controllers={
            PECA: ControllerOverrides(
                sensores=ControllerSensoresOverride(giroscopio=False)
            )
        },
    )
    relatorio = gerente.apply_controller_sensores(perfil)

    assert REGISTRO.estado(PECA) == EstadoDosSensores(False, True)
    assert relatorio == {f"sensores:{chave_de_sensor(PECA)}": "giro=off accel=on"}
    assert REGISTRO.estado(OUTRA).giroscopio is True


def test_a_peneira_do_endereco_e_a_mesma_do_resto_da_casa() -> None:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    for endereco in (PECA, PECA.upper(), "aabbcc000001", "e8:47:3a:00:00:0f"):
        assert chave_de_sensor(endereco) == norm_mac(endereco)


def test_perfil_sem_a_secao_leva_ao_padrao_e_nao_ao_que_o_anterior_deixou() -> None:
    REGISTRO.definir(PECA, giroscopio=False)
    gerente = ProfileManager(
        controller=object(),  # type: ignore[arg-type]
        store=_StoreVazia(),  # type: ignore[arg-type]
    )
    perfil = Profile(
        name="sem_opiniao",
        match=MatchAny(),
        controllers={PECA: ControllerOverrides()},
    )
    gerente.apply_controller_sensores(perfil)

    assert REGISTRO.estado(PECA).giroscopio is True, "o giro ficou como o perfil anterior deixou"


def test_o_esquema_recusa_campo_que_ele_nao_aplica() -> None:
    with pytest.raises(ValueError):
        ControllerSensoresOverride.model_validate({"touchpad": False})


@pytest.fixture
def perfis(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    from hefesto_dualsense4unix.profiles import loader as loader_module

    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _dir(ensure: bool = False) -> Any:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(loader_module, "profiles_dir", _dir)
    return alvo


class _StoreDeMentira:
    def __init__(self, ativo: str | None) -> None:
        self.active_profile = ativo


class _HubDeMentira:
    def __init__(self, grab: str = "held") -> None:
        self.grab = grab
        self.reconciliou = 0

    def reconciliar(self) -> None:
        self.reconciliou += 1

    def grab_do_movimento(self, uniq: str) -> str:
        return self.grab


def _handlers(*, ativo: str | None, primario: str | None, nativo: bool = False) -> Any:
    from types import SimpleNamespace

    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin

    class _H(IpcHandlersMixin):
        def __init__(self) -> None:
            self.store = _StoreDeMentira(ativo)  # type: ignore[assignment]
            self.controller = SimpleNamespace(  # type: ignore[assignment]
                describe_controllers=lambda: (
                    [{"connected": True, "uniq": primario}] if primario else []
                )
            )
            self.daemon = SimpleNamespace(  # type: ignore[assignment]
                is_native_mode=lambda: nativo
            )
            self._sensor_hub = _HubDeMentira()

    return _H()


def _chamar(h: Any, **params: Any) -> dict[str, Any]:
    import asyncio

    return asyncio.run(h._handle_sensor_set(params))


def test_o_metodo_desliga_grava_e_diz_o_alcance(perfis: Any) -> None:
    from hefesto_dualsense4unix.profiles import loader as loader_module
    from hefesto_dualsense4unix.profiles.loader import save_profile
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_que_vale

    save_profile(Profile(name="Ensaio", match=MatchAny()))
    h = _handlers(ativo="Ensaio", primario=PECA)

    corpo = _chamar(h, uniq=PECA, giroscopio=False)

    assert corpo["status"] == "ok"
    assert corpo["giroscopio"] is False and corpo["acelerometro"] is True
    assert corpo["gravado"] is True
    assert corpo["alcance"] == {"report": "aplicado", "evdev": "held"}
    assert corpo["ressalva"] is None
    assert REGISTRO.estado(PECA).giroscopio is False
    dele = (o_que_vale(loader_module.load_profile("Ensaio")).controllers or {})[
        chave_de_sensor(PECA)
    ]
    assert dele.sensores is not None and dele.sensores.giroscopio is False


def test_em_modo_nativo_a_resposta_diz_o_que_nao_alcanca(perfis: Any) -> None:
    from hefesto_dualsense4unix.profiles.loader import save_profile

    save_profile(Profile(name="Ensaio", match=MatchAny()))
    h = _handlers(ativo="Ensaio", primario=PECA, nativo=True)

    corpo = _chamar(h, uniq=PECA, giroscopio=False)

    assert corpo["alcance"]["report"] == "nao_se_aplica"
    assert "hidraw" in (corpo["ressalva"] or "")
    assert "Nativo" in (corpo["ressalva"] or "")


def test_ligar_de_volta_nao_tem_ressalva(perfis: Any) -> None:
    from hefesto_dualsense4unix.profiles.loader import save_profile

    save_profile(Profile(name="Ensaio", match=MatchAny()))
    h = _handlers(ativo="Ensaio", primario=PECA, nativo=True)
    _chamar(h, uniq=PECA, giroscopio=False)

    corpo = _chamar(h, uniq=PECA, giroscopio=True)

    assert corpo["giroscopio"] is True
    assert corpo["ressalva"] is None


def test_sem_perfil_ativo_o_interruptor_vale_e_vai_ao_computador(perfis: Any) -> None:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_computador

    h = _handlers(ativo=None, primario=PECA)

    corpo = _chamar(h, uniq=PECA, giroscopio=False)

    assert corpo["status"] == "ok" and corpo["gravado"] is True
    assert corpo["onde"] == "computador"
    assert REGISTRO.estado(PECA).giroscopio is False
    sensores = o_computador().controles[chave_de_sensor(PECA)].sensores
    assert sensores is not None and sensores.giroscopio is False


def test_a_mesa_vazia_recusa_dizendo(perfis: Any) -> None:
    h = _handlers(ativo="Ensaio", primario=None)

    corpo = _chamar(h, giroscopio=False)

    assert corpo["status"] == "sem_controle"
    assert "POR PEÇA" in corpo["motivo"]


def test_endereco_que_nao_e_mac_recusa_antes_do_disco(perfis: Any) -> None:
    h = _handlers(ativo="Ensaio", primario=None)

    corpo = _chamar(h, uniq="path:/dev/input/event9", giroscopio=False)

    assert corpo["status"] == "sem_endereco"


def test_sem_nenhum_dos_dois_campos_levanta(perfis: Any) -> None:
    h = _handlers(ativo="Ensaio", primario=PECA)
    with pytest.raises(ValueError, match="ao menos um"):
        _chamar(h, uniq=PECA)


@pytest.mark.parametrize("valor", [1, "true", None, 0.0])
def test_tipo_errado_levanta_antes_do_disco(perfis: Any, valor: Any) -> None:
    h = _handlers(ativo="Ensaio", primario=PECA)
    with pytest.raises(ValueError, match="boolean"):
        _chamar(h, uniq=PECA, giroscopio=valor)


