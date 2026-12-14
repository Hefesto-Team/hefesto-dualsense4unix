from __future__ import annotations

import asyncio
import functools
import threading
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest
import structlog

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon import lifecycle
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import coop as coop_mod
from hefesto_dualsense4unix.daemon.subsystems import external_mask as em
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.integrations import virtual_pad as vp
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.schema import MatchAny, Profile, ProfileModeConfig
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import session, xdg_paths

_SALVAR_EMULACAO_REAL = session.save_gamepad_emulation
_PREFERENCIA_REAL = session.load_gamepad_preference

P1 = "aabbcc000001"


class _Vpad:
    def __init__(self, mascara: str, identity: str | None, caminho: str | None) -> None:
        self.flavor = mascara
        self.identity = identity
        self.backend = "uhid" if vp.quer_uhid(caminho, mascara) else "uinput"
        vp._pendurar_o_caminho(self, vp.caminho_resolvido(caminho, mascara))
        self.parado = False

    def stop(self) -> None:
        self.parado = True


def _fabrica(flavor: Any, *, identity: Any = None, caminho: Any = None, **_kw: Any) -> _Vpad:
    return _Vpad(em.mascara_efetiva(identity, flavor), identity, caminho)


def _parar(daemon: Any, *, persist: bool = True, release_grab: bool = True) -> None:
    if daemon._gamepad_device is not None:
        daemon._gamepad_device.stop()
    daemon._gamepad_device = None
    daemon.config.gamepad_emulation_enabled = False


class _Store:
    native_mode_active = False

    def bump(self, *_a: Any, **_k: Any) -> None:
        return None


class _Daemon:
    def __init__(self) -> None:
        self.config = SimpleNamespace(
            gamepad_flavor="dualsense",
            gamepad_emulation_enabled=False,
            gamepad_caminho=None,
            gamepad_caminho_global=None,
            coop_enabled=True,
            rumble_active=(0, 0),
        )
        self.controller = SimpleNamespace(
            primary_uniq=P1, hidraw_path=lambda uniq=None: None
        )
        self._gamepad_device: Any = None
        self._mouse_device = None
        self._coop_manager: Any = None
        self.store = _Store()
        self._emu_lock = threading.Lock()
        self._native_mode = False
        self._emu_manual_ts = 0.0
        self._mode_from_profile: Any = None
        self._mascara_adiada_por_jogo: Any = None
        self._gamepad_multi_log = ""
        self._last_rebackend_ts = float("-inf")
        self.display_authority = "unknown"
        self._devolver_as_tabelas_do_perfil = lambda: None
        for nome in (
            "set_gamepad_emulation",
            "set_gamepad_emulation_desfecho",
            "aplicar_gamepad_para_multiplos_controles",
            "_log_gamepad_multi",
            "_restore_emulation_from_stash",
            "_esquecer_mascara_adiada",
        ):
            setattr(self, nome, functools.partial(getattr(lifecycle.Daemon, nome), self))

    def set_native_mode(self, enabled: bool, **_kw: Any) -> bool:
        self._native_mode = bool(enabled)
        return True

    def is_native_mode(self) -> bool:
        return self._native_mode

    def contar_controles_fisicos(self) -> int:
        return 2


def _dublar_a_borda(monkeypatch: pytest.MonkeyPatch, nascidos: list[Any]) -> None:
    def _fabrica_que_conta(flavor: Any, **kw: Any) -> _Vpad:
        pad = _fabrica(flavor, **kw)
        nascidos.append(pad)
        return pad

    monkeypatch.setattr(vp, "make_virtual_pad", _fabrica_que_conta)
    dubles: dict[str, Any] = {
        "_set_controller_grab": lambda d, g: None,
        "_materialize_launch_env": lambda d: None,
        "start_motion_reader": lambda d, dev: None,
        "read_primary_calibration": lambda d: None,
        "make_primary_rumble_sink": lambda d: None,
        "make_primary_replica_sinks": lambda d: {},
        "controller_allows_uhid": lambda d: True,
        "vpad_vivo": lambda dev: True,
        "_deve_promover_backend": lambda *a, **k: False,
    }
    for nome, valor in dubles.items():
        monkeypatch.setattr(gp, nome, valor)


@pytest.fixture
def _ensaio(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    _dublar_a_borda(monkeypatch, [])
    monkeypatch.setattr(gp, "stop_gamepad_emulation", _parar)
    monkeypatch.setattr(coop_mod, "numero_do_nome_do_primario", lambda d, fallback=1: 1)
    monkeypatch.setattr(
        coop_mod, "get_coop_manager",
        lambda d: SimpleNamespace(sync=lambda force=False, origem=None: None),
    )
    monkeypatch.setattr(session, "save_gamepad_emulation", lambda *a, **k: None)
    monkeypatch.setattr(session, "load_gamepad_preference", lambda: (None, None))
    (xdg_paths.config_dir(ensure=True) / em.ARQUIVO_DE_MASCARAS_DE_ANTES).unlink(missing_ok=True)
    yield


def _mesa_no_modo_xbox(mascara: str | None = None) -> _Daemon:
    d = _Daemon()
    if mascara is not None:
        d.config.gamepad_flavor = mascara
    desfecho = gp.start_gamepad_emulation_desfecho(d, None, origin="profile", caminho="xbox")
    assert desfecho == gp.EMU_APLICADO, "premissa do ensaio"
    assert vp.caminho_do_vpad(d._gamepad_device) == "xbox"
    assert gp.caminho_da_sessao(d) == "xbox"
    return d


def _pela_ordem_do_coop(d: _Daemon) -> None:
    coop = coop_mod.CoopManager(d)  # type: ignore[arg-type]
    coop._derrubar_para_renascer(coop_mod._CHAVE_DO_P1)
    coop._reerguer_o_p1()


def _pelo_revive(d: _Daemon) -> None:
    _parar(d)
    d.config.gamepad_emulation_enabled = True
    assert gp.upgrade_primary_vpad_to_uhid(d) is True  # type: ignore[arg-type]


def _pela_saida_do_modo_nativo(d: _Daemon) -> None:
    _parar(d)
    d._native_emu_stash = {"gamepad": [True, "dualsense"]}  # type: ignore[attr-defined]
    d._restore_emulation_from_stash()


def _por_dois_controles_na_mesa(d: _Daemon) -> None:
    _parar(d)
    assert d.aplicar_gamepad_para_multiplos_controles() == lifecycle.APLICADO


def _pelo_juiz_das_mascaras(d: _Daemon) -> None:
    d.config.gamepad_flavor = "dualsense"
    assert gp.reconciliar_as_mascaras(d) == gp.EMU_APLICADO


RESTARTS: dict[str, tuple[Any, str | None]] = {
    "ordem_do_coop": (_pela_ordem_do_coop, None),
    "revive_pos_falha_total": (_pelo_revive, None),
    "saida_do_modo_nativo": (_pela_saida_do_modo_nativo, None),
    "dois_controles_na_mesa": (_por_dois_controles_na_mesa, None),
    "mascara_reconciliada": (_pelo_juiz_das_mascaras, "nintendo"),
}


@pytest.mark.usefixtures("_ensaio")
@pytest.mark.parametrize("motivo", sorted(RESTARTS))
def test_todo_restart_renasce_no_modo_do_dono(motivo: str) -> None:
    restart, mascara = RESTARTS[motivo]
    d = _mesa_no_modo_xbox(mascara)
    with structlog.testing.capture_logs() as diario:
        restart(d)

    assert d._gamepad_device is not None, "o restart não reergueu o pad"
    assert vp.caminho_do_vpad(d._gamepad_device) == "xbox", (
        f"o restart `{motivo}` escolheu o modo por conta própria: o pad voltou "
        f"{vp.caminho_do_vpad(d._gamepad_device)!r} com o dono em Xbox"
    )
    assert gp.caminho_da_sessao(d) == "xbox", "o restart mexeu no dono"
    assert {"event": "p1_reerguido", "motivo": motivo, "caminho": "xbox"} in [
        {k: r.get(k) for k in ("event", "motivo", "caminho")} for r in diario
    ], (
        "o restart não disse quem pediu: foi o buraco do diário de 27/09"
    )


@pytest.mark.usefixtures("_ensaio")
@pytest.mark.parametrize(
    ("dono", "backend"), [("dualsense", "uhid"), ("xbox", "uinput")], ids=["dualsense", "xbox"]
)
def test_a_promocao_segue_o_dono_e_nao_o_pad_velho(dono: str, backend: str) -> None:
    d = _Daemon()
    d.config.gamepad_emulation_enabled = True
    d.config.gamepad_caminho = dono
    velho = _Vpad("dualsense", P1, "dualsense")
    velho.backend = "uinput"
    d._gamepad_device = velho
    from hefesto_dualsense4unix.integrations import uhid_gamepad

    assert vp.motivo_da_degradacao(velho) is not None, "premissa: o pad velho é queda"
    with pytest.MonkeyPatch.context() as mp, structlog.testing.capture_logs() as diario:
        mp.setattr(uhid_gamepad, "uhid_available", lambda: True)
        assert gp.upgrade_primary_vpad_to_uhid(d) is True  # type: ignore[arg-type]
    assert d._gamepad_device.backend == backend
    assert vp.caminho_do_vpad(d._gamepad_device) == dono
    assert {"event": "p1_reerguido", "motivo": "promocao_uhid", "caminho": dono} in [
        {k: r.get(k) for k in ("event", "motivo", "caminho")} for r in diario
    ], "a promoção não disse quem pediu"


@pytest.fixture
def _arquivo_do_caminho() -> Iterator[Any]:
    pasta = xdg_paths.config_dir(ensure=True)
    alvo = pasta / "gamepad_caminho.flag"
    marca = pasta / session.MARCA_DO_CAMINHO_DEVOLVIDO
    alvo.unlink(missing_ok=True)
    marca.unlink(missing_ok=True)
    yield alvo
    alvo.unlink(missing_ok=True)
    marca.unlink(missing_ok=True)


class _DaemonDoGesto:
    def __init__(self) -> None:
        self.config = SimpleNamespace(gamepad_caminho=None, gamepad_caminho_global=None)

    def _janela_de_jogo_em_foco(self) -> bool:
        return False


def test_o_gesto_fora_do_jogo_grava_com_a_origem(_arquivo_do_caminho: Any) -> None:
    gp._guardar_o_caminho(_DaemonDoGesto(), "xbox", origin="manual")  # type: ignore[arg-type]

    assert session.load_gamepad_caminho_com_origem() == ("xbox", "gesto_fora_do_jogo")


def test_a_escolha_do_usuario_com_origem_sobrevive_aos_boots(_arquivo_do_caminho: Any) -> None:
    gp._guardar_o_caminho(_DaemonDoGesto(), "xbox", origin="manual")  # type: ignore[arg-type]

    for _boot in range(2):
        lido = lifecycle._a_escolha_do_usuario_sem_o_vazamento(
            *session.load_gamepad_caminho_com_origem()
        )
        assert lido == "xbox", "o boot desfez o Xbox que quem usa escolheu"
    assert session.load_gamepad_caminho_com_origem() == ("xbox", "gesto_fora_do_jogo")


def test_o_legado_sem_origem_volta_uma_vez(_arquivo_do_caminho: Any) -> None:
    _arquivo_do_caminho.write_text("xbox\n", encoding="utf-8")

    primeiro = lifecycle._a_escolha_do_usuario_sem_o_vazamento(
        *session.load_gamepad_caminho_com_origem()
    )
    assert primeiro == "dualsense"
    assert session.load_gamepad_caminho_com_origem() == ("dualsense", "migracao_unica")

    _arquivo_do_caminho.write_text("xbox\n", encoding="utf-8")
    segundo = lifecycle._a_escolha_do_usuario_sem_o_vazamento(
        *session.load_gamepad_caminho_com_origem()
    )
    assert segundo == "xbox", "a migração rodou duas vezes"


def test_arquivo_ilegivel_e_ninguem_escolheu(_arquivo_do_caminho: Any) -> None:
    _arquivo_do_caminho.write_text("{quebrado", encoding="utf-8")
    assert session.load_gamepad_caminho_com_origem() == (None, None)


@pytest.fixture
def _lar(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> Any:
    for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state")):
        monkeypatch.setenv(var, str(tmp_path / sub))
    casa = xdg_paths.config_dir(ensure=True)
    if not str(casa).startswith(str(tmp_path)):
        pytest.exit(f"a régua ia ler o config_dir de verdade: {casa}", returncode=3)
    return casa


DE_FORA = "Desktop do Usuário"


@pytest.fixture
def _lar_do_boot(monkeypatch: pytest.MonkeyPatch, _lar: Any) -> Iterator[list[Any]]:
    monkeypatch.setattr(session, "load_gamepad_preference", _PREFERENCIA_REAL)
    _SALVAR_EMULACAO_REAL(True, "dualsense")
    session.save_last_profile(DE_FORA)
    loader.save_profile(
        Profile(
            name=DE_FORA,
            match=MatchAny(),
            mode=ProfileModeConfig(kind="gamepad", caminho="xbox"),
        ),
        origem="teste",
    )
    nascidos: list[Any] = []
    _dublar_a_borda(monkeypatch, nascidos)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.launch_env.materialize_launch_env",
        lambda daemon: None,
    )
    yield nascidos


def _config_do_boot() -> lifecycle.DaemonConfig:
    return lifecycle.DaemonConfig(  # type: ignore[arg-type]
        poll_hz=200, ipc_enabled=False, udp_enabled=False,
        autoswitch_enabled=False, mouse_emulation_enabled=False,
        keyboard_emulation_enabled=False, ps_button_action="none",
        mic_button_toggles_system=False,
    )


async def _o_boot(
    *, com_foco: bool, controle: Any = None, nome: str = DE_FORA
) -> lifecycle.Daemon:
    store = StateStore()
    estado = ControllerState(
        battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
        transport="usb", buttons_pressed=frozenset(),
    )
    daemon = lifecycle.Daemon(
        controller=controle or FakeController(transport="usb", states=[estado]),
        bus=EventBus(), store=store, config=_config_do_boot(),
    )
    corrida = asyncio.create_task(daemon.run())
    try:
        for _ in range(600):
            if store.active_profile == nome and store.counter("poll.tick"):
                break
            await asyncio.sleep(0.01)
        assert store.active_profile == nome, f"o boot não restaurou a escolha feita ({nome!r})"
        if com_foco:
            from hefesto_dualsense4unix.profiles.manager import gerente_do_daemon

            gerente_do_daemon(daemon, store=store).activate(
                nome, origin="autoswitch"
            )
    finally:
        daemon.stop()
        await corrida
    return daemon


@pytest.mark.parametrize("com_foco", [False, True], ids=["sem-foco", "com-foco"])
def test_o_boot_nasce_no_modo_do_perfil_uma_vez(
    com_foco: bool, _lar_do_boot: list[Any]
) -> None:
    with structlog.testing.capture_logs() as diario:
        daemon = asyncio.run(_o_boot(com_foco=com_foco))

    partidas = [r for r in diario if r["event"] == "gamepad_emulation_started"]
    assert [r.get("caminho") for r in partidas] == ["xbox"], (
        f"o boot subiu {len(partidas)} pad(s) do P1: {[r.get('caminho') for r in partidas]}"
    )
    assert len(_lar_do_boot) == 1, "o P1 nasceu mais de uma vez"
    assert vp.caminho_do_vpad(_lar_do_boot[0]) == "xbox"
    assert gp.caminho_da_sessao(daemon) == "xbox", "o dono da sessão não diz o modo do perfil"
    assert {"event": "modo_do_boot_pelo_perfil", "perfil": DE_FORA, "caminho": "xbox"} in [
        {k: r.get(k) for k in ("event", "perfil", "caminho")} for r in diario
    ]


def test_sem_perfil_que_opine_o_boot_e_o_de_sempre(
    _lar_do_boot: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    loader.save_profile(
        Profile(name=DE_FORA, match=MatchAny()), origem="teste"
    )
    with structlog.testing.capture_logs() as diario:
        daemon = asyncio.run(_o_boot(com_foco=False))
    partidas = [r.get("caminho") for r in diario if r["event"] == "gamepad_emulation_started"]
    assert partidas == ["dualsense"]
    assert gp.caminho_da_sessao(daemon) is None


@pytest.mark.parametrize("com_foco", [False, True], ids=["sem-foco", "com-foco"])
def test_o_boot_veste_a_mascara_do_perfil_uma_vez(
    com_foco: bool, _lar_do_boot: list[Any]
) -> None:
    loader.save_profile(
        Profile(
            name=DE_FORA,
            match=MatchAny(),
            mode=ProfileModeConfig(kind="gamepad", gamepad_flavor="xbox", caminho="xbox"),
        ),
        origem="teste",
    )
    with structlog.testing.capture_logs() as diario:
        asyncio.run(_o_boot(com_foco=com_foco))

    partidas = [r for r in diario if r["event"] == "gamepad_emulation_started"]
    assert [(r.get("caminho"), r.get("flavor")) for r in partidas] == [("xbox", "xbox")], (
        f"o boot subiu {len(partidas)} pad(s) do P1: "
        f"{[(r.get('caminho'), r.get('flavor')) for r in partidas]}"
    )
    assert len(_lar_do_boot) == 1 and _lar_do_boot[0].flavor == "xbox"


def test_o_boot_restaura_a_escolha_de_janela_e_nasce_no_modo_do_usuario(
    _lar_do_boot: list[Any],
) -> None:
    from hefesto_dualsense4unix.profiles.schema import MatchCriteria

    loader.save_profile(
        Profile(
            name="Jogo de janela",
            match=MatchCriteria(window_class=["jogo-de-janela"]),
            mode=ProfileModeConfig(kind="gamepad", caminho="xbox"),
        ),
        origem="teste",
    )
    loader.save_profile(Profile(name="Outro", match=MatchAny()), origem="teste")
    session.save_last_profile("Jogo de janela")
    session.save_active_marker("Outro")
    assert session.resolve_boot_profile() == "Jogo de janela", "premissa: a escolha de quem usa"
    with structlog.testing.capture_logs() as diario:
        daemon = asyncio.run(_o_boot(com_foco=False, nome="Jogo de janela"))

    partidas = [r.get("caminho") for r in diario if r["event"] == "gamepad_emulation_started"]
    assert partidas == ["xbox"], (
        f"o boot não nasceu no modo do perfil que o restore ativou: {partidas}"
    )
    assert gp.caminho_da_sessao(daemon) == "xbox"


def _perfis_do_g3() -> None:
    loader.save_profile(
        Profile(
            name=DE_FORA,
            match=MatchAny(),
            mode=ProfileModeConfig(kind="gamepad", gamepad_flavor="dualsense", caminho="xbox"),
        ),
        origem="teste",
    )
    loader.save_profile(
        Profile(
            name="Future Knight",
            match=MatchAny(),
            mode=ProfileModeConfig(kind="gamepad", gamepad_flavor="xbox", caminho="xbox"),
        ),
        origem="teste",
    )


def _daemon_do_g3() -> tuple[lifecycle.Daemon, Any]:
    from hefesto_dualsense4unix.profiles.manager import gerente_do_daemon

    controle = FakeController(transport="usb")
    controle.primary_uniq = P1  # type: ignore[attr-defined]
    store = StateStore()
    daemon = lifecycle.Daemon(controller=controle, store=store, config=_config_do_boot())
    return daemon, gerente_do_daemon(daemon, store=store)


@pytest.mark.usefixtures("_ensaio")
@pytest.mark.parametrize("origem", ["autoswitch", "manual", "launch"])
def test_o_perfil_que_entra_veste_o_p1_na_mesma_ativacao(
    origem: str, _lar: Any
) -> None:
    _perfis_do_g3()
    daemon, gerente = _daemon_do_g3()
    gerente.activate(DE_FORA, origin="autoswitch")
    assert daemon._gamepad_device is not None
    assert (daemon._gamepad_device.flavor, vp.caminho_do_vpad(daemon._gamepad_device)) == (
        "dualsense", "xbox"), "premissa: o Freestyle veste o P1 de DualSense no Xbox"

    gerente.activate("Future Knight", origin=origem)

    assert daemon._gamepad_device.flavor == "xbox", (
        "a máscara do perfil do jogo não chegou ao P1: a do Freestyle seguiu vestida (G3)"
    )
    assert vp.caminho_do_vpad(daemon._gamepad_device) == "xbox"


@pytest.mark.usefixtures("_ensaio")
@pytest.mark.parametrize("mascara", [None, "dualsense"], ids=["sem-mascara", "dualsense"])
@pytest.mark.parametrize("origem", ["autoswitch", "manual", "launch"])
def test_o_perfil_sem_caminho_nao_herda_o_xbox_do_anterior(
    origem: str, mascara: str | None, _lar: Any
) -> None:
    loader.save_profile(
        Profile(
            name=DE_FORA,
            match=MatchAny(),
            mode=ProfileModeConfig(kind="gamepad", caminho="xbox"),
        ),
        origem="teste",
    )
    loader.save_profile(
        Profile(
            name="Jogo sem caminho",
            match=MatchAny(),
            mode=ProfileModeConfig(kind="gamepad", gamepad_flavor=mascara),
        ),
        origem="teste",
    )
    daemon, gerente = _daemon_do_g3()
    gerente.activate(DE_FORA, origin="autoswitch")
    assert gp.caminho_da_sessao(daemon) == "xbox", "premissa: o Freestyle pôs o Xbox"

    gerente.activate("Jogo sem caminho", origin=origem)

    pad = daemon._gamepad_device
    assert (vp.caminho_do_vpad(pad), pad.backend) == ("dualsense", "uhid"), (
        "o perfil sem caminho herdou o Xbox do Freestyle: "
        f"{(vp.caminho_do_vpad(pad), pad.backend)}"
    )
    assert gp.caminho_da_sessao(daemon) is None, "o dono seguiu com o caminho do anterior"


APPID_DO_G3 = 9931993


@pytest.mark.usefixtures("_ensaio")
def test_o_arme_com_o_modo_ja_de_pe_veste_a_mascara_do_jogo(
    _lar: Any, tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.daemon import launch_env as le

    _perfis_do_g3()
    daemon, gerente = _daemon_do_g3()
    gerente.activate(DE_FORA, origin="autoswitch")
    assert daemon._gamepad_device is not None
    assert daemon._gamepad_device.flavor == "dualsense", "premissa: a máscara do Freestyle"
    perfil = loader.load_profile("Future Knight")
    (tmp_path / "last_run").write_text(
        f"appid={APPID_DO_G3}\nepoch=1000\npid=1\n", encoding="utf-8"
    )
    monkeypatch.setattr(le, "_steam_profiles", lambda d: [(APPID_DO_G3, perfil)])
    monkeypatch.setattr(le, "steam_input_appids", lambda: set())
    monkeypatch.setattr(le, "materialize_launch_env", lambda d: None)

    resultado = le.arm_launch_profile(daemon, base_dir=tmp_path, now=1001.0)

    assert resultado is not None and resultado["armado"] is True, resultado
    assert daemon._gamepad_device.flavor == "xbox", (
        f"o arme não vestiu a máscara do jogo no P1 (resultado: {resultado})"
    )
    assert vp.caminho_do_vpad(daemon._gamepad_device) == "xbox"
    assert resultado["convergiu"] is True


from tests.unit.apoio_o_jogo_espera_a_carta_do_lugar_guardado import (  # noqa: F401
    UNIQS,
    MesaDoJogo,
    Relogio,
    config_isolado,
)

BRANCO, VERMELHO, ROXO, AZUL = UNIQS[:4]
FILA_DO_USUARIO = (BRANCO, VERMELHO, ROXO, AZUL)


def _gravar_a_fila_do_usuario() -> None:
    from hefesto_dualsense4unix.daemon.subsystems.identity import ControllerIdentityRegistry

    anterior = ControllerIdentityRegistry(clock=Relogio())
    anterior.sync_connected(list(FILA_DO_USUARIO))


TRANSPORTES = {
    "usb": ("usb", "usb", "usb", "usb"),
    "bt": ("bt", "bt", "bt", "bt"),
    "mista": ("usb", "bt", "usb", "bt"),
}


def _a_mesa_do_boot(
    monkeypatch: pytest.MonkeyPatch,
    chegada: tuple[str, ...],
    *,
    jogo: bool = False,
    transporte: str = "bt",
) -> MesaDoJogo:
    from hefesto_dualsense4unix.daemon.subsystems.identity import make_auto_output_provider

    _gravar_a_fila_do_usuario()
    ensaio = MesaDoJogo(monkeypatch, relogio=(r := Relogio()), tempo=r, jogo=jogo)
    ensaio.reg.load()
    ensaio.inst.set_auto_output_provider(make_auto_output_provider(ensaio.reg))
    pelo = dict(zip(FILA_DO_USUARIO, TRANSPORTES[transporte], strict=True))
    for uniq in chegada:
        ensaio.mesa.sentar(uniq, transporte=pelo[uniq])
    return ensaio


def _recriacoes_do_p1(diario: list[dict[str, Any]]) -> list[Any]:
    return [
        r.get("recriar")
        for r in diario
        if r["event"] == "coop_ordem_recriada" and "p1" in (r.get("recriar") or [])
    ]


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("transporte", sorted(TRANSPORTES))
@pytest.mark.parametrize("jogo", [False, True], ids=["sem-jogo", "com-jogo"])
def test_o_p1_e_a_carta_1_e_nao_quem_conectou_primeiro(
    monkeypatch: pytest.MonkeyPatch, jogo: bool, transporte: str
) -> None:
    ensaio = _a_mesa_do_boot(
        monkeypatch, (ROXO, BRANCO, VERMELHO, AZUL), jogo=jogo, transporte=transporte
    )
    vpad_do_p1 = ensaio.vpad_do_p1
    with structlog.testing.capture_logs() as diario:
        for _ in range(4):
            ensaio.tique()

    assert ensaio.a_tela() == {u: n + 1 for n, u in enumerate(FILA_DO_USUARIO)}, (
        "premissa: a lâmpada segue a fila gravada"
    )
    assert ensaio.inst.primary_uniq == BRANCO, (
        f"o primário é {ensaio.inst.primary_uniq}, e a carta 1 é o branco"
    )
    assert _recriacoes_do_p1(diario) == [], (
        f"o co-op recriou o vpad do P1 para pô-lo em ordem: {_recriacoes_do_p1(diario)}"
    )
    assert ensaio.daemon._gamepad_device is vpad_do_p1 and vpad_do_p1.vivo
    assert ensaio.o_jogo_ve() == {n + 1: u for n, u in enumerate(FILA_DO_USUARIO)}
    ensaio.o_jogo_segue_a_tela()


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("transporte", sorted(TRANSPORTES))
@pytest.mark.parametrize("jogo", [False, True], ids=["sem-jogo", "com-jogo"])
def test_o_servico_que_volta_da_a_cada_um_o_numero_guardado_no_primeiro_nascimento(
    monkeypatch: pytest.MonkeyPatch, jogo: bool, transporte: str
) -> None:
    ensaio = _a_mesa_do_boot(
        monkeypatch, (BRANCO, AZUL, ROXO, VERMELHO), jogo=jogo, transporte=transporte
    )
    with structlog.testing.capture_logs() as diario:
        ensaio.connect()
        ensaio.inst.read_state()
        for _ in range(2):
            ensaio.coop.sync()
        assert ensaio.a_tela() == {u: n + 1 for n, u in enumerate(FILA_DO_USUARIO)}, (
            "a abertura não sentou cada um no número guardado"
        )
        for _ in range(4):
            ensaio.tique()

    assert [r for r in diario if r["event"] == "coop_ordem_recriada"] == [], (
        "o co-op derrubou e recriou pad para corrigir um número que já estava guardado"
    )
    nascidos = [(v.identidade, v.player) for v in ensaio.vpads[1:]]  # type: ignore[attr-defined]
    assert list(dict.fromkeys(nascidos)) == [(VERMELHO, 2), (ROXO, 3), (AZUL, 4)], (
        f"alguém nasceu com o número da ordem de chegada: {nascidos}"
    )
    ensaio.o_jogo_segue_a_tela()


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("jogo", [False, True], ids=["sem-jogo", "com-jogo"])
def test_o_numero_que_o_usuario_troca_na_tela_leva_o_posto(
    monkeypatch: pytest.MonkeyPatch, jogo: bool
) -> None:
    ensaio = _a_mesa_do_boot(monkeypatch, (BRANCO, VERMELHO, ROXO, AZUL), jogo=jogo)
    for _ in range(3):
        ensaio.tique()
    assert ensaio.inst.primary_uniq == BRANCO

    ensaio.reg.escolha_da_mao({VERMELHO: 1, BRANCO: 2, ROXO: 3, AZUL: 4})
    ensaio.reg.liberar_as_lampadas()
    assert ensaio.a_tela()[VERMELHO] == 1, "premissa: o vermelho acende o 1"

    with structlog.testing.capture_logs() as diario:
        assert ensaio.inst.seguir_a_carta() is True
    assert ensaio.inst.primary_uniq == VERMELHO
    assert [r.get("uniq") for r in diario if r["event"] == "primario_segue_a_carta"], (
        "o diário não disse que o posto seguiu a carta"
    )
    assert ensaio.inst.seguir_a_carta() is False, "a segunda pergunta não muda nada"

    for _ in range(4):
        ensaio.tique()
    assert ensaio.inst.primary_uniq == VERMELHO
    assert ensaio.dono_do_vpad_do_p1() == VERMELHO
    ensaio.o_jogo_segue_a_tela()


class _ControleQueSegueACarta(FakeController):
    def __init__(self, **kw: Any) -> None:
        super().__init__(**kw)
        self.perguntas = 0

    def seguir_a_carta(self) -> bool:
        self.perguntas += 1
        return False


def test_o_tique_lento_pergunta_a_carta(_lar_do_boot: list[Any]) -> None:
    estado = ControllerState(
        battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
        transport="usb", buttons_pressed=frozenset(),
    )
    controle = _ControleQueSegueACarta(transport="usb", states=[estado])
    asyncio.run(_o_boot(com_foco=False, controle=controle))
    assert controle.perguntas >= 1, "o tique lento não perguntou a carta ao backend"


def _numero_aceso(ensaio: MesaDoJogo, uniq: str) -> int | None:
    from hefesto_dualsense4unix.core.led_control import player_led_pattern

    with ensaio.inst._io_lock:
        bits = ensaio.inst._merged_desired_for_key(uniq, incluir_coop=True).player_leds
    return next((n for n in range(1, 9) if player_led_pattern(n) == bits), None)


def _nome_do_microfone(ensaio: MesaDoJogo, uniq: str) -> int | None:
    from hefesto_dualsense4unix.daemon.subsystems.base import numero_do_assento_na_mesa

    conectados = [c for c in ensaio.inst.describe_controllers() if c.get("connected")]
    return numero_do_assento_na_mesa(conectados, uniq, daemon=ensaio.daemon)


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("jogo", [False, True], ids=["sem-jogo", "com-jogo"])
def test_a_carta_1_sai_e_os_outros_seguem_2_3_4(
    monkeypatch: pytest.MonkeyPatch, jogo: bool
) -> None:
    ensaio = _a_mesa_do_boot(monkeypatch, FILA_DO_USUARIO, jogo=jogo)
    for _ in range(3):
        ensaio.tique()
    ficaram = FILA_DO_USUARIO[1:]
    assert {u: _numero_aceso(ensaio, u) for u in FILA_DO_USUARIO} == {
        u: n + 1 for n, u in enumerate(FILA_DO_USUARIO)
    }, "premissa: a mesa acende 1, 2, 3 e 4"

    ensaio.mesa.levantar(BRANCO)
    for _ in range(5):
        ensaio.tique()
        assert {u: _numero_aceso(ensaio, u) for u in ficaram} == {
            VERMELHO: 2, ROXO: 3, AZUL: 4
        }, "a lâmpada de quem ficou mudou de número"
        assert {u: _nome_do_microfone(ensaio, u) for u in ficaram} == {
            VERMELHO: 2, ROXO: 3, AZUL: 4
        }, "o nome do microfone de quem ficou mudou de número"


def test_quem_esta_fora_na_troca_nao_toma_o_numero_de_quem_esta_na_mesa() -> None:
    from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager, _SecondaryPlayer
    from hefesto_dualsense4unix.daemon.subsystems.identity import ControllerIdentityRegistry

    registro = ControllerIdentityRegistry(clock=(relogio := Relogio()))
    registro.sync_connected(list(FILA_DO_USUARIO))
    relogio.avancar(2.0)
    registro.sync_connected([BRANCO, VERMELHO, AZUL])
    daemon = SimpleNamespace(
        config=lifecycle.DaemonConfig(coop_enabled=True),
        controller=SimpleNamespace(primary_uniq=BRANCO),
        identity_registry=registro,
    )
    coop = CoopManager(daemon)  # type: ignore[arg-type]
    for uniq, indice in ((ROXO, 4), (VERMELHO, 3), (AZUL, 2)):
        coop._players[uniq] = _SecondaryPlayer(
            identity=uniq, evdev_path="/dev/input/event90", reader=None,  # type: ignore[arg-type]
            player_index=indice,
        )

    assert coop.numeros_de_jogador() == {BRANCO: 1, ROXO: 3, VERMELHO: 2, AZUL: 4}


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("jogo", [False, True], ids=["sem-jogo", "com-jogo"])
def test_o_numero_novo_repinta_a_lampada_sem_hotplug(
    monkeypatch: pytest.MonkeyPatch, jogo: bool
) -> None:
    ensaio = _a_mesa_do_boot(monkeypatch, FILA_DO_USUARIO, jogo=jogo)
    for _ in range(3):
        ensaio.tique()
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.InputDirWatch.poll", lambda _self: False
    )
    ensaio.reg.escolha_da_mao({BRANCO: 1, ROXO: 2, VERMELHO: 3, AZUL: 4})
    ensaio.reg.liberar_as_lampadas()
    for _ in range(3):
        ensaio.tique()

    assert {u: _numero_aceso(ensaio, u) for u in FILA_DO_USUARIO} == {
        BRANCO: 1, ROXO: 2, VERMELHO: 3, AZUL: 4
    }, "a lâmpada ficou com o número de antes"
