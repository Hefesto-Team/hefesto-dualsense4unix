"""OS-LANCADORES-IGUAIS-E-A-LISTA-DE-EXCLUSAO-01 — as réguas."""

from __future__ import annotations

import asyncio
import inspect
import json
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest

from hefesto_dualsense4unix.daemon.lifecycle import (
    ORIGEM_EXCLUSAO,
    Daemon,
    DaemonConfig,
)
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.integrations import audio_ks_dualsense as ks
from hefesto_dualsense4unix.integrations import camadas_vulkan as cv
from hefesto_dualsense4unix.integrations import cura_por_estrada as cpe
from hefesto_dualsense4unix.integrations import lista_de_exclusao as lx
from hefesto_dualsense4unix.integrations import proton_pin
from hefesto_dualsense4unix.integrations import sentinela_do_wrapper as sw
from hefesto_dualsense4unix.integrations import steam_launch_options as slo
from hefesto_dualsense4unix.profiles import loader as loader_module
from hefesto_dualsense4unix.profiles.autoswitch import AutoSwitcher
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import session
from tests.unit.test_a_cura_do_engasgo_alcanca_todos_os_prefixos import EPIC
from tests.unit.test_a_cura_do_engasgo_alcanca_todos_os_prefixos import (
    _registro as _registro_com_camadas,
)
from tests.unit.test_hefesto_launch_wrapper import (
    _PROBE,
    _FakeDaemon,
    _path_sem_game_mode,
    _runtime_dir,
    _socket_path,
    _write_env_file,
)
from tests.unit.test_proton_pin import PIN_NAME, _config_vdf
from tests.unit.test_o_censo_responde_como_o_lancador_responde import plantar_o_registro
from tests.unit.test_sentinela_do_wrapper_01_a_steam_comeu_o_hefesto_launch import (
    _vdf as _localconfig,
)
from tests.unit import a_exclusao_de_antes as antiga

_CHAVE = "steam_app_9921777"
_APPID = "9921777"


@pytest.fixture(autouse=True)
def _config_de_mentira(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path / "lar"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "lar" / ".local" / "state"))
    return tmp_path


def _nas_listas(appid: str) -> dict[str, bool]:
    def tem(caminho: Path) -> bool:
        try:
            texto = caminho.read_text(encoding="utf-8")
        except FileNotFoundError:
            return False
        return appid in slo.parse_steam_input_allowlist(texto)

    return {
        "entrada": tem(slo.steam_input_allowlist_path()),
        "pino": tem(proton_pin.fora_do_pino_path()),
        "atalho": tem(slo.sem_wrapper_path()),
    }


def test_a_regua_nao_escreve_na_config_do_usuario(_config_de_mentira: Path) -> None:
    """A trava das outras: se o desvio cair, as três listas apontariam para a"""
    for caminho in (slo.steam_input_allowlist_path(), proton_pin.fora_do_pino_path(),
                    slo.sem_wrapper_path(), lx.caminho(), Path.home()):
        assert _config_de_mentira in caminho.parents, caminho


def test_a_exclusao_nunca_toca_na_lista_do_steam_input() -> None:
    """A CORREÇÃO DE 21/09, e tem dois lados."""
    slo.add_appid_to_steam_input_allowlist("9967153", nota="manual")
    assert not hasattr(lx, "migrar_a_lista_velha"), (
        "a migração da lista do Steam Input voltou — a migração desligaria a vibração "
        "do FICTICIO03")
    antiga.adicionar("steam_app_9967153", lancador="steam", nome="FICTICIO03")
    assert _nas_listas("9967153")["entrada"] is True
    lx.tirar("steam_app_9967153")
    assert _nas_listas("9967153")["entrada"] is True, (
        "tirar da exclusão apagou a marca que QUEM USA pôs no Steam Input")
    antiga.adicionar(_CHAVE, lancador="steam", nome="Guardiões")
    assert _nas_listas(_APPID)["entrada"] is False


def test_tirar_sai_das_duas() -> None:
    """ARRANQUE o laço do `tirar` e este teste reprova: a exclusão viraria mão"""
    antiga.adicionar(_CHAVE, lancador="steam", nome="Guardiões")
    assert lx.tirar(_CHAVE) == "removido"
    assert _nas_listas(_APPID) == {"entrada": False, "pino": False, "atalho": False}
    assert not lx.contem(_CHAVE)


def test_tirar_nao_apaga_a_escolha_anterior_do_usuario() -> None:
    """ARRANQUE o `if status == "adicionado"` (registre toda lista) e este"""
    assert slo.marcar_jogo_sem_wrapper(_APPID, nota="manual") == "adicionado"
    antiga.adicionar(_CHAVE, lancador="steam", nome="Guardiões")
    (entrada,) = lx.ler()
    assert "atalho" not in entrada.escritas
    lx.tirar(_CHAVE)
    assert _nas_listas(_APPID)["atalho"] is True, (
        "o «Tirar» apagou uma escolha que quem usa tinha feito antes da exclusão")
    assert _nas_listas(_APPID)["pino"] is False


def test_a_linha_de_comando_do_pino_passa_pelo_dono() -> None:
    """Um dono só para o formato do `jogos_fora_do_pino.txt`: a CLI e a lista"""
    assert "nomear_fora_do_pino" in inspect.getsource(proton_pin._cmd_fora_do_pino)
    assert "devolver_ao_pino" in inspect.getsource(proton_pin._cmd_de_volta_ao_pino)


@pytest.fixture
def _steam_fechada(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(proton_pin, "steam_running", lambda: False)
    monkeypatch.setattr(proton_pin, "steam_game_running", lambda: False)


def _pinar(tmp_path: Path, jogos: list[str]) -> tuple[Path, Path]:
    vdf = tmp_path / "config.vdf"
    vdf.write_text(_config_vdf({"9924912": "proton_11"}), encoding="utf-8")
    estado = tmp_path / "estado" / "proton-pin-lock.json"
    r = proton_pin.lock_games_to_pinned_proton(
        tool_name=PIN_NAME, appids=jogos, config_vdf=vdf, state_path=estado)
    assert r["status"] == "locked", r
    return vdf, estado


def test_destravar_um_jogo_devolve_so_ele(tmp_path: Path, _steam_fechada: None) -> None:
    """ARRANQUE o recorte `changes={alvo: …}` (passe o registro inteiro) e este"""
    vdf, estado = _pinar(tmp_path, ["9931993", "9939437"])
    r = proton_pin.destravar_um_jogo("9931993", config_vdf=vdf, state_path=estado)
    assert r["status"] == "destravado" and r["reverted"] == 1, r
    mapa = proton_pin.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))
    assert "9931993" not in mapa, "o jogo excluído continua pinado"
    assert mapa.get("9939437") == PIN_NAME, "o OUTRO jogo perdeu o pino"
    registro = json.loads(estado.read_text(encoding="utf-8"))
    assert "9931993" not in registro["changes"]
    assert "9939437" in registro["changes"], "o registro do outro jogo sumiu"


def test_destravar_nao_desfaz_o_proton_que_o_usuario_trocou(
        tmp_path: Path, _steam_fechada: None) -> None:
    """A regra do desinstalar, recortada: se quem usa trocou o Proton do jogo DEPOIS"""
    vdf, estado = _pinar(tmp_path, ["9931993"])
    texto = vdf.read_text(encoding="utf-8")
    vdf.write_text(texto.replace(f'"{PIN_NAME}"', '"proton_9"', 2), encoding="utf-8")
    trocado = proton_pin.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))
    assert trocado.get("9931993") == "proton_9"
    r = proton_pin.destravar_um_jogo("9931993", config_vdf=vdf, state_path=estado)
    assert r["status"] == "destravado" and r["reverted"] == 0, r
    assert proton_pin.extract_compat_tool_mapping(
        vdf.read_text(encoding="utf-8")).get("9931993") == "proton_9"
    assert "9931993" not in json.loads(estado.read_text(encoding="utf-8"))["changes"]


def test_destravar_com_a_steam_aberta_nao_toca_em_nada(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _steam_fechada: None) -> None:
    """ARRANQUE o `_steam_gate()` e este teste reprova: a Steam viva regrava o"""
    vdf, estado = _pinar(tmp_path, ["9931993"])
    antes = vdf.read_text(encoding="utf-8"), estado.read_text(encoding="utf-8")
    monkeypatch.setattr(proton_pin, "steam_running", lambda: True)
    r = proton_pin.destravar_um_jogo("9931993", config_vdf=vdf, state_path=estado)
    assert r["status"] == "recusado", r
    assert (vdf.read_text(encoding="utf-8"), estado.read_text(encoding="utf-8")) == antes


def test_destravar_o_que_nao_e_nosso_e_noop(tmp_path: Path, _steam_fechada: None) -> None:
    vdf, estado = _pinar(tmp_path, ["9931993"])
    antes = vdf.read_text(encoding="utf-8")
    r = proton_pin.destravar_um_jogo("424242", config_vdf=vdf, state_path=estado)
    assert (r["status"], r["reason"]) == ("noop", "nao_era_nosso")
    assert vdf.read_text(encoding="utf-8") == antes


_DO_USUARIO = "VKD3D_CONFIG=no_upload_hvv %command%"


@pytest.fixture
def _steam_fechada_no_atalho(monkeypatch: pytest.MonkeyPatch) -> None:
    for modulo in (slo, sw):
        monkeypatch.setattr(modulo, "steam_running", lambda: False)
        monkeypatch.setattr(modulo, "steam_game_running", lambda: False)


def _biblioteca(tmp_path: Path) -> Path:
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_localconfig({
        "9931993": slo.migrate_value(_DO_USUARIO),
        "9939437": slo.WRAPPER_LAUNCH,
    }), encoding="utf-8")
    return vdf


def test_tirar_o_atalho_tira_so_o_jogo_pedido(
        tmp_path: Path, _steam_fechada_no_atalho: None) -> None:
    """ARRANQUE o filtro `so_os_jogos` do `transform_vdf_text` e este teste"""
    vdf = _biblioteca(tmp_path)
    r = slo.tirar_o_atalho_dos_jogos(["9931993"], vdfs=[vdf])
    apps = slo.read_apps_by_appid(vdf.read_text(encoding="utf-8"))
    assert [i["appid"] for i in r["removed"]] == ["9931993"], r
    assert apps["9931993"] == _DO_USUARIO, "a linha do usuário não sobreviveu"
    assert slo.WRAPPER_PREFIX in (apps["9939437"] or ""), "o OUTRO jogo perdeu o atalho"


def test_tirar_o_atalho_com_a_steam_aberta_nao_toca(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        _steam_fechada_no_atalho: None) -> None:
    vdf = _biblioteca(tmp_path)
    antes = vdf.read_text(encoding="utf-8")
    monkeypatch.setattr(slo, "steam_running", lambda: True)
    r = slo.tirar_o_atalho_dos_jogos(["9931993"], vdfs=[vdf])
    assert [e["reason"] for e in r["errors"]] == ["steam_aberta"], r
    assert vdf.read_text(encoding="utf-8") == antes


def test_o_vigia_tira_o_atalho_de_quem_esta_na_lista(
        tmp_path: Path, _steam_fechada_no_atalho: None) -> None:
    """ARRANQUE o `recusados_com_wrapper` do censo e este teste reprova: o"""
    vdf = _biblioteca(tmp_path)
    assert slo.marcar_jogo_sem_wrapper("9931993") == "adicionado"
    status, censo, resultado = sw.reparar_ou_adiar(
        vdfs=[vdf], registro=tmp_path / "visto.json")
    assert status == sw.REPARO_FEITO, (status, censo)
    assert resultado is not None
    assert [i["appid"] for i in resultado["removed"]] == ["9931993"]
    apps = slo.read_apps_by_appid(vdf.read_text(encoding="utf-8"))
    assert apps["9931993"] == _DO_USUARIO
    assert slo.WRAPPER_PREFIX in (apps["9939437"] or "")


def test_o_vigia_nao_repoe_o_atalho_de_quem_esta_na_lista(
        tmp_path: Path, _steam_fechada_no_atalho: None) -> None:
    """O avesso, que já valia e tem de continuar valendo: o jogo da lista sem"""
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_localconfig({"9931993": _DO_USUARIO}), encoding="utf-8")
    slo.marcar_jogo_sem_wrapper("9931993")
    status, _, _ = sw.reparar_ou_adiar(vdfs=[vdf], registro=tmp_path / "visto.json")
    assert status == sw.REPARO_NADA
    assert slo.read_apps_by_appid(vdf.read_text(encoding="utf-8"))["9931993"] == _DO_USUARIO


@pytest.fixture
def _steam_do_teste(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        _steam_fechada: None, _steam_fechada_no_atalho: None) -> tuple[Path, Path, Path]:
    """Os três arquivos da Steam apontados para a pasta de teste — nenhum"""
    config_vdf, estado = _pinar(tmp_path, ["9931993", "9939437"])
    biblioteca = _biblioteca(tmp_path)
    monkeypatch.setattr(proton_pin, "default_config_vdf", lambda home=None: config_vdf)
    monkeypatch.setattr(proton_pin, "default_lock_state_path", lambda home=None: estado)
    monkeypatch.setattr(slo, "discover_vdfs", lambda home=None: [biblioteca])
    return config_vdf, estado, biblioteca


_O_WRAPPER = Path(__file__).resolve().parents[2] / "assets" / "hefesto-launch.sh"


@pytest.fixture
def _runtime_com_daemon() -> Iterator[Path]:
    """Daemon de mentira de pé: sem a lista, o wrapper EXPORTARIA as envs — é"""
    base = _runtime_dir()
    daemon = _FakeDaemon(_socket_path(base))
    try:
        yield base
    finally:
        daemon.stop()
        shutil.rmtree(base, ignore_errors=True)


def _lancar(runtime: Path, casa: Path, appid: str, *, com_config: bool = True
            ) -> tuple[subprocess.CompletedProcess[str], Path]:
    estado = casa / "estado"
    _write_env_file(estado, "default.env", ["SDL_JOYSTICK_HIDAPI=0"])
    env = {
        "PATH": _path_sem_game_mode(runtime),
        "XDG_RUNTIME_DIR": str(runtime),
        "XDG_STATE_HOME": str(estado),
        "SteamAppId": appid,
    }
    if com_config:
        env["HOME"] = str(casa / "casa-vazia")
        env["XDG_CONFIG_HOME"] = str(casa)
    r = subprocess.run(["sh", str(_O_WRAPPER), "sh", "-c", _PROBE], env=env,
                       capture_output=True, text=True, timeout=15, check=False)
    return r, estado / "hefesto-dualsense4unix" / "launch_env" / "last_run"


def test_o_jogo_excluido_abre_sem_nada_do_hefesto(
        tmp_path: Path, _runtime_com_daemon: Path) -> None:
    """ARRANQUE o `if jogo_excluido` do wrapper e este teste reprova: com a"""
    assert antiga.adicionar("steam_app_9931993", lancador="steam", nome="Wo Long") == "adicionado"
    fora, marca_fora = _lancar(_runtime_com_daemon, tmp_path, "9931993")
    assert fora.returncode == 0, fora.stderr
    assert "HIDAPI=|" in fora.stdout, fora.stdout
    assert not marca_fora.exists(), "o marcador de lançamento do Hefesto foi gravado"

    dentro, marca_dentro = _lancar(_runtime_com_daemon, tmp_path, "9939437")
    assert "HIDAPI=0|" in dentro.stdout, "o controle: sem a lista, as envs chegam"
    assert marca_dentro.exists()


def test_steam_app_1_nao_casa_steam_app_15(
        tmp_path: Path, _runtime_com_daemon: Path) -> None:
    """As aspas dos dois lados do número: excluir um jogo não exclui o de"""
    antiga.adicionar("steam_app_9931993", lancador="steam", nome="Wo Long")
    r, _ = _lancar(_runtime_com_daemon, tmp_path, "159966")
    assert "HIDAPI=0|" in r.stdout, r.stdout


def test_sem_home_o_jogo_abre_do_mesmo_jeito(
        tmp_path: Path, _runtime_com_daemon: Path) -> None:
    """O wrapper roda com `set -u`: um `$HOME` cru na leitura da lista"""
    r, _ = _lancar(_runtime_com_daemon, tmp_path, "9931993", com_config=False)
    assert r.returncode == 0, r.stderr
    assert "IGNORE=" in r.stdout, r.stdout


@pytest.fixture
def _prefixo_curado(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        _steam_do_teste: tuple[Path, Path, Path]) -> Path:
    """O prefixo de um jogo que o Hefesto já tocou: o device KS gravado e a"""
    compatdata = tmp_path / "steamapps" / "compatdata"
    raiz = compatdata / "9931993"
    (raiz / "pfx").mkdir(parents=True)
    texto = ks.texto_novo(_registro_com_camadas((EPIC, "00000000")),
                          [ks.Controle(pid=0x0CE6, bus=3, dev=28, usec=None)], 1)
    (raiz / "pfx" / "system.reg").write_text(texto, encoding="utf-8")
    monkeypatch.setattr(cv, "pastas_compatdata", lambda home=None: [compatdata])
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "estado-das-camadas"))
    assert cv.curar_um_prefixo(raiz, appid="9931993").desligadas
    assert _nossos_blocos_ks(raiz)
    return raiz


def _nossos_blocos_ks(raiz: Path) -> list[str]:
    texto = (raiz / "pfx" / "system.reg").read_text(encoding="utf-8")
    return [b for b in ks._blocos(texto) if ks.e_bloco_nosso(b)]


def _epic_ligada(raiz: Path) -> bool:
    camadas = cv.ler_camadas(raiz / "pfx" / "system.reg", prefixo=raiz)
    return next(c for c in camadas if c.caminho_windows == EPIC).ligada


def test_o_botao_vulkan_pula_o_jogo_excluido(_prefixo_curado: Path) -> None:
    """ARRANQUE o `excluir` do `curar_todos` e este teste reprova: o botão da"""
    cv.aplicar_no_prefixo(cv.prefixo_de_jogo(_prefixo_curado, appid="9931993"), religar=True,
                          pela_exclusao=True)
    cv.curar_todos(excluir=["9931993"])
    assert _epic_ligada(_prefixo_curado)
    cv.curar_todos()
    assert not _epic_ligada(_prefixo_curado), "o controle: sem o excluir, o botão cura"


def test_os_appids_da_lista_sao_so_os_de_steam() -> None:
    antiga.adicionar("steam_app_9931993", lancador="steam", nome="Wo Long")
    antiga.adicionar("retroarch", lancador="emulador", nome="RetroArch")
    assert lx.appids() == ["9931993"]


_JANELA = "steam_app_9931993"


class _NativoCapturado:
    """O `set_native_mode` do daemon trocado por um que só registra — a régua"""

    def __init__(self, daemon: Daemon, monkeypatch: pytest.MonkeyPatch) -> None:
        self.chamadas: list[tuple[bool, str]] = []

        def _nativo(enabled: bool, *, reapply: bool = True,
                    restore_stash: bool = False, origin: str = "manual") -> bool:
            self.chamadas.append((enabled, origin))
            daemon._native_mode = enabled
            return enabled

        monkeypatch.setattr(daemon, "set_native_mode", _nativo)


@pytest.fixture
def _daemon(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Daemon:
    """O flag do Modo Nativo vai para a pasta do teste: o lar de mentira da"""
    casa = tmp_path / "config-do-daemon"
    monkeypatch.setattr(session, "config_dir", lambda ensure=False: casa.mkdir(
        parents=True, exist_ok=True) or casa)
    return Daemon(controller=FakeController(), config=DaemonConfig())


def test_a_janela_excluida_liga_o_modo_nativo(
        _daemon: Daemon, monkeypatch: pytest.MonkeyPatch) -> None:
    nativo = _NativoCapturado(_daemon, monkeypatch)
    _daemon.aplicar_a_exclusao(chave=_JANELA)
    _daemon.aplicar_a_exclusao(chave=_JANELA)
    assert nativo.chamadas == [(True, ORIGEM_EXCLUSAO)], "um pedido por episódio"
    _daemon.reverter_a_exclusao()
    assert nativo.chamadas[-1] == (False, ORIGEM_EXCLUSAO)
    assert _daemon._exclusao_viva is None


def test_o_modo_nativo_do_usuario_nao_e_desligado_pela_exclusao(
        _daemon: Daemon, monkeypatch: pytest.MonkeyPatch) -> None:
    """ARRANQUE o `ligou_nativo` e este teste reprova: sair do jogo excluído"""
    nativo = _NativoCapturado(_daemon, monkeypatch)
    _daemon._native_mode = True
    _daemon.aplicar_a_exclusao(chave=_JANELA)
    _daemon.reverter_a_exclusao()
    assert nativo.chamadas == []
    assert _daemon._native_mode is True


def test_a_posse_da_exclusao_atravessa_o_reinicio(
        _daemon: Daemon, monkeypatch: pytest.MonkeyPatch) -> None:
    """ARRANQUE a leitura da posse do `_carregar_o_modo_nativo` e este teste"""
    _NativoCapturado(_daemon, monkeypatch)
    _daemon.aplicar_a_exclusao(chave=_JANELA)

    renascido = Daemon(controller=FakeController(), config=DaemonConfig())
    nativo = _NativoCapturado(renascido, monkeypatch)
    renascido._carregar_o_modo_nativo()
    assert renascido._native_mode is True
    assert renascido._exclusao_viva is not None
    assert renascido._exclusao_viva.chave == _JANELA
    renascido.reverter_a_exclusao()
    assert nativo.chamadas == [(False, ORIGEM_EXCLUSAO)]


class _EspiaoDaExclusao:
    def __init__(self) -> None:
        self.aplicadas: list[str] = []
        self.revertidas = 0
        self.modo_padrao: list[str] = []

    def aplicar(self, *, chave: str) -> str:
        self.aplicadas.append(chave)
        return "aplicado"

    def reverter(self) -> str:
        self.revertidas += 1
        return "aplicado"

    def modo_jogo_padrao(self, *, wm_class: str = "") -> str:
        self.modo_padrao.append(wm_class)
        return "aplicado"


def _o_autoswitch(espiao: _EspiaoDaExclusao) -> AutoSwitcher:
    controle = FakeController()
    controle.connect()
    store = StateStore()
    return AutoSwitcher(
        manager=ProfileManager(controller=controle, store=store),
        window_reader=lambda: {},
        store=store,
        modo_jogo_padrao_applier=espiao.modo_jogo_padrao,
        modo_jogo_padrao_reverter=lambda **_: "aplicado",
        exclusao_applier=espiao.aplicar,
        exclusao_reverter=espiao.reverter,
        exclusao_reader=lx.contem,
    )


def test_a_janela_excluida_nao_pede_perfil_nem_modo_jogo(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """ARRANQUE o `_na_exclusao` do tique e este teste reprova: o jogo que quem usa"""
    monkeypatch.setattr(loader_module, "profiles_dir", lambda ensure=False: tmp_path)
    antiga.adicionar(_JANELA, lancador="steam", nome="Wo Long")
    espiao = _EspiaoDaExclusao()
    sw = _o_autoswitch(espiao)
    for t in (0.0, 0.6, 60.0):
        sw._tick({"wm_class": _JANELA, "wm_name": "Wo Long"}, t)
    assert espiao.aplicadas == [_JANELA] * 3
    assert espiao.modo_padrao == []
    assert sw._current_profile is None

    sw._tick({"wm_class": "firefox", "wm_name": "Mozilla"}, 61.0)
    assert espiao.revertidas == 1


def test_fora_da_lista_nada_muda(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loader_module, "profiles_dir", lambda ensure=False: tmp_path)
    espiao = _EspiaoDaExclusao()
    sw = _o_autoswitch(espiao)
    sw._tick({"wm_class": _JANELA, "wm_name": "Wo Long"}, 0.0)
    sw._tick({"wm_class": "firefox"}, 1.0)
    assert espiao.aplicadas == [] and espiao.revertidas == 0


def test_a_subida_liga_os_tres_fios(monkeypatch: pytest.MonkeyPatch) -> None:
    """ARRANQUE um dos três fios da partida e este teste reprova: o"""
    from hefesto_dualsense4unix.daemon.subsystems import autoswitch as sub
    from hefesto_dualsense4unix.profiles import autoswitch as perfis
    from hefesto_dualsense4unix.profiles import manager as gerente

    capturado: dict[str, object] = {}

    class _Captura:
        def __init__(self, **kwargs: object) -> None:
            capturado.update(kwargs)

        def disabled(self) -> bool:
            return True

    monkeypatch.setattr(sub, "_ensure_display_env", lambda: None)
    monkeypatch.setattr(sub, "_build_diag_window_reader", lambda store: lambda: {})
    monkeypatch.setattr(perfis, "AutoSwitcher", _Captura)
    monkeypatch.setattr(gerente, "gerente_do_daemon", lambda *a, **k: object())
    daemon = SimpleNamespace(
        store=StateStore(),
        aplicar_a_exclusao=lambda **_: "aplicado",
        reverter_a_exclusao=lambda: "aplicado",
    )
    asyncio.run(sub.start_autoswitch(daemon))  # type: ignore[arg-type]
    assert capturado["exclusao_applier"] is daemon.aplicar_a_exclusao
    assert capturado["exclusao_reverter"] is daemon.reverter_a_exclusao
    assert capturado["exclusao_reader"] is lx.contem


@pytest.fixture()
def _aba07(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple]:
    """O desenho e o pacote da aba 07, com a VIGIA parada."""
    from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07

    monkeypatch.setattr(a07.VIGIA, "agora", lambda: None)
    monkeypatch.setattr(a07.VIGIA, "ler", lambda: None)
    monkeypatch.setattr(a07.VIGIA, "esquecer", lambda: None)
    a07._ESCOLHA.limpar()
    yield desenho, a07
    a07._ESCOLHA.limpar()


def _o_dia_bom(desenho) -> object:
    """A Steam em ordem e os outros achados — os cartões no estado LOCALIZADO."""
    achados = tuple((item.chave, f"/opt/{item.chave}") for item in desenho.EMBUTIDOS
                    if item.chave != desenho.STEAM)
    return desenho.Leitura(com_wrapper=("9900620", "9900440"), instalados=2,
                           onde_estao=achados)


def _o_dia_do_reparo(desenho) -> object:
    """A Steam com um jogo SEM o atalho — o estado do «Consertar»."""
    achados = tuple((item.chave, f"/opt/{item.chave}") for item in desenho.EMBUTIDOS
                    if item.chave != desenho.STEAM)
    return desenho.Leitura(com_wrapper=("9900620",), instalados=2,
                           reparaveis=(("9900440", "Um jogo", "nunca recebeu o atalho"),),
                           onde_estao=achados)


@pytest.mark.parametrize("dia", ["bom", "reparo"])
def test_os_cartoes_localizados_tem_a_mesma_fileira(_aba07, dia: str) -> None:
    """Os cartões ACHADOS oferecem os mesmos botões — o pedido, *"todos os"""
    desenho, _a07 = _aba07
    lida = _o_dia_bom(desenho) if dia == "bom" else _o_dia_do_reparo(desenho)
    cartoes = desenho.cartoes(lida)
    assert len(cartoes) >= 3, [c.chave for c in cartoes]
    for lanc in cartoes:
        esperado = [a.rotulo for a in desenho.fileira_comum(lanc.chave)]
        rotulos = [a.rotulo for a in lanc.acoes]
        assert rotulos[:len(esperado)] == esperado, (lanc.chave, rotulos)


def test_nenhum_botao_do_cartao_nasce_sem_gesto(_aba07) -> None:
    """O «Criar perfil para um jogo» era um botão SEM gesto (§1 da sprint)."""
    desenho, _a07 = _aba07
    for lanc in desenho.cartoes(_o_dia_bom(desenho)):
        mortos = [a.rotulo for a in lanc.acoes if not a.gesto]
        assert not mortos, (lanc.chave, mortos)


def _retroarch_da_extensao(monkeypatch: pytest.MonkeyPatch, a07) -> None:
    """O RetroArch virou extensão (19/10/2026): o cartão dele vem da extensão, sem leitor."""
    item = a07.desenho.SemCenso("retroarch", "RetroArch", ("org.libretro.RetroArch",),
                                ("retroarch",), janelas=("com.libretro.RetroArch",),
                                modificacao="retroarch")
    monkeypatch.setattr(a07, "_declarados", lambda: (item,))


def test_o_emulador_nao_promete_exclusao_por_rom(_aba07, monkeypatch) -> None:
    """Um processo para todas as ROMs (§4.3): a lista oferece UMA linha."""
    _desenho, a07 = _aba07
    _retroarch_da_extensao(monkeypatch, a07)
    jogos, janelas, emulador = a07._jogos_para_escolher("retroarch", "RetroArch", None)
    assert emulador and len(jogos) == 1
    assert jogos[0].chave == "emulador:retroarch"
    assert "com.libretro.RetroArch" in janelas[jogos[0].chave]


def test_a_linha_do_emulador_nao_diz_que_foi_a_ultima_aberta(_aba07, monkeypatch) -> None:
    """A linha única do emulador nasce marcada, sem o «o último que você abriu»."""
    desenho, a07 = _aba07
    _retroarch_da_extensao(monkeypatch, a07)
    for modo in (desenho.CRIAR_PERFIL, desenho.EXCLUIR):
        jogos, _janelas, emulador = a07._jogos_para_escolher("retroarch", "RetroArch", None)
        miolo = desenho.miolo_da_escolha_html(modo, "RetroArch", jogos, emulador=emulador)
        assert " checked" in miolo
        assert desenho.O_ULTIMO_QUE_ABRIU not in miolo
    steam = [desenho.JogoParaEscolher(chave="steam_app_1", nome="Wo Long", marcado=True)]
    assert desenho.O_ULTIMO_QUE_ABRIU in desenho.miolo_da_escolha_html(
        desenho.EXCLUIR, "Steam", steam)


def test_a_exclusao_do_emulador_casa_pela_janela_medida(_aba07, monkeypatch) -> None:
    """A janela do RetroArch diz `com.libretro.RetroArch`, e o flatpak é `org.`"""
    _desenho, a07 = _aba07
    _retroarch_da_extensao(monkeypatch, a07)
    jogos, janelas, _ = a07._jogos_para_escolher("retroarch", "RetroArch", None)
    antiga.adicionar(jogos[0].chave, lancador="retroarch", nome=jogos[0].nome,
                     janelas=janelas[jogos[0].chave])
    assert lx.contem("com.libretro.RetroArch")
    assert lx.contem("COM.LIBRETRO.RETROARCH")
    assert not lx.contem("steam_app_9931993")


class _Ctx:
    state: dict | None = None


def _escolher(monkeypatch: pytest.MonkeyPatch, a07, modo: str) -> None:
    monkeypatch.setattr(
        a07, "_jogos_para_escolher",
        lambda lancador, nome, state: (
            [a07.desenho.JogoParaEscolher(chave=_JANELA, nome="Wo Long")], {}, False))
    a07._abrir_a_escolha(modo, a07.desenho.STEAM, None)


def test_criar_perfil_passa_pelo_gravador_da_aba_perfis(
        _aba07, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2109-O-CRIAR-PERFIL-LEVA-A-ABA-PERFIS: um gravador, dois caminhos de"""
    from hefesto_dualsense4unix.interface.pacotes import a10_perfis

    desenho, a07 = _aba07
    pedidos: list[tuple] = []
    monkeypatch.setattr(a10_perfis, "criar_para_o_jogo",
                        lambda ctx, p, *, classes, nome_do_jogo:
                        pedidos.append((classes, nome_do_jogo)) or "ok")
    monkeypatch.setattr(a07, "_perfis_que_casam", lambda: (set(), set()))
    _escolher(monkeypatch, a07, desenho.CRIAR_PERFIL)
    a07.criar_perfil_do_jogo(_Ctx(), {"v": _JANELA}, None)
    assert pedidos == [((_JANELA,), "Wo Long")]


_APP_DO_HEROIC = "63a665088eb1480298f1e57943b225d8"
_NOSSOS_NO_HEROIC = (("PROTON_DISABLE_HIDRAW", "0x054c/0x0ce6"),
           ("SDL_GAMECONTROLLER_IGNORE_DEVICES", "0x054c/0x0ce6"))
_DO_USUARIO_NO_HEROIC = (("MANGOHUD", "1"),)


def _lista(pares: tuple[tuple[str, str], ...]) -> list[dict[str, str]]:
    return [{"key": k, "value": v} for k, v in pares]


def _chaves_do_jogo(arquivo: Path) -> list[str]:
    jogo = json.loads(arquivo.read_text(encoding="utf-8"))[_APP_DO_HEROIC]
    return [e["key"] for e in jogo["enviromentOptions"]]


def _heroic_de_mentira(*, com_copia: bool) -> tuple[Path, Path]:
    """O Heroic flatpak no lar de mentira, com o Guardiões na biblioteca."""
    casa = Path.home() / ".var/app/com.heroicgameslauncher.hgl/config/heroic"
    (casa / "store_cache").mkdir(parents=True)
    globais = _lista(_NOSSOS_NO_HEROIC + _DO_USUARIO_NO_HEROIC)
    (casa / "config.json").write_text(json.dumps(
        {"defaultSettings": {"enviromentOptions": globais}}), encoding="utf-8")
    (casa / "store_cache" / "umu.json").write_text(
        json.dumps({f"legendary_{_APP_DO_HEROIC}": "umu-9921777"}), encoding="utf-8")
    (casa / "store_cache" / "legendary_library.json").write_text(json.dumps(
        {"library": [{"app_name": _APP_DO_HEROIC, "title": "Guardiões", "is_installed": True,
                      "install": {"executable": "retail/gotg.exe"}}]}), encoding="utf-8")
    plantar_o_registro(casa, [_APP_DO_HEROIC])
    prefixo = Path.home() / "Games/Heroic/Prefixes/Guardioes"
    copia = casa / "GamesConfig" / f"{_APP_DO_HEROIC}.json"
    if com_copia:
        copia.parent.mkdir(parents=True)
        copia.write_text(json.dumps(
            {_APP_DO_HEROIC: {"enviromentOptions": _lista(
                _NOSSOS_NO_HEROIC + _DO_USUARIO_NO_HEROIC),
                              "winePrefix": str(prefixo)},
             "version": "v0", "explicit": True}, indent=2), encoding="utf-8")
    return casa, copia


def test_o_jogo_sem_copia_ganha_a_lista_propria_e_a_volta_a_apaga() -> None:
    """Sem cópia o jogo segue a lista GLOBAL — que a carona reescreve com o"""
    _casa, copia = _heroic_de_mentira(com_copia=False)
    assert antiga.adicionar(_CHAVE, lancador="heroic", nome="Guardiões") == "adicionado"
    assert _chaves_do_jogo(copia) == ["MANGOHUD"]
    assert lx.tirar(_CHAVE) == "removido"
    assert not copia.exists(), "a cópia que nasceu da exclusão ficou depois do «Tirar»"


def test_tirar_devolve_a_copia_byte_a_byte() -> None:
    """ARRANQUE o `devolver_ao_jogo_do_heroic` do `tirar` e este teste reprova:"""
    _casa, copia = _heroic_de_mentira(com_copia=True)
    antes = json.loads(copia.read_text(encoding="utf-8"))
    antiga.adicionar(_CHAVE, lancador="heroic", nome="Guardiões")
    assert lx.tirar(_CHAVE) == "removido"
    assert json.loads(copia.read_text(encoding="utf-8")) == antes


def test_a_volta_nao_passa_por_cima_do_que_o_usuario_mudou() -> None:
    """Quem usa trocou o `MANGOHUD` do jogo depois da exclusão: a volta repõe o"""
    _casa, copia = _heroic_de_mentira(com_copia=True)
    antiga.adicionar(_CHAVE, lancador="heroic", nome="Guardiões")
    raiz = json.loads(copia.read_text(encoding="utf-8"))
    raiz[_APP_DO_HEROIC]["enviromentOptions"] = _lista((("MANGOHUD", "0"),))
    copia.write_text(json.dumps(raiz), encoding="utf-8")
    lx.tirar(_CHAVE)
    pares = {(e["key"], e["value"]) for e in
             json.loads(copia.read_text(encoding="utf-8"))[_APP_DO_HEROIC]["enviromentOptions"]}
    assert pares == {("MANGOHUD", "0"), *_NOSSOS_NO_HEROIC}


def test_a_carona_mantem_a_copia_do_excluido_limpa(tmp_path: Path) -> None:
    """O Heroic aberto regrava a cópia com o que tinha na memória quando quem usa"""
    casa, copia = _heroic_de_mentira(com_copia=True)
    antiga.adicionar(_CHAVE, lancador="heroic", nome="Guardiões")
    raiz = json.loads(copia.read_text(encoding="utf-8"))
    raiz[_APP_DO_HEROIC]["enviromentOptions"] = _lista(_NOSSOS_NO_HEROIC + _DO_USUARIO_NO_HEROIC)
    copia.write_text(json.dumps(raiz), encoding="utf-8")
    amb = tmp_path / "launch_env"
    amb.mkdir()
    (amb / "default.env").write_text("SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6\n")
    cpe.curar_todas_as_estradas(lar=Path.home(), pasta_do_ambiente=amb,
                                raiz_sistema=tmp_path / "sistema")
    assert _chaves_do_jogo(copia) == ["MANGOHUD"]
    globais = [e["key"] for e in json.loads((casa / "config.json").read_text(
        encoding="utf-8"))["defaultSettings"]["enviromentOptions"]]
    assert "SDL_GAMECONTROLLER_IGNORE_DEVICES" in globais, (
        "o controle: a lista global dos outros jogos continua com o Hefesto")


def _caixa_do_retroarch(tmp_path: Path) -> Path:
    """O RetroArch flatpak instalado no lar de mentira, com o nosso na caixa."""
    ativo = Path.home() / ".local/share/flatpak/app/org.libretro.RetroArch/current/active"
    ativo.mkdir(parents=True)
    (ativo / "metadata").write_text("[Application]\nname=org.libretro.RetroArch\n")
    override = Path.home() / ".local/share/flatpak/overrides/org.libretro.RetroArch"
    override.parent.mkdir(parents=True)
    override.write_text("[Environment]\nSDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6\n")
    amb = Path.home() / ".local/state/hefesto-dualsense4unix/launch_env"
    amb.mkdir(parents=True)
    (amb / "default.env").write_text("SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6\n")
    return override


_JANELAS_DO_RETROARCH = ("org.libretro.RetroArch", "retroarch", "com.libretro.RetroArch")


def test_a_carona_nao_repoe_o_ambiente_na_caixa_excluida(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """ARRANQUE o filtro das caixas do `curar_todas_as_estradas` e este teste"""
    from tests.unit.as_caixas_das_extensoes import ligar

    ligar(monkeypatch)
    override = _caixa_do_retroarch(tmp_path)
    antiga.adicionar("emulador:retroarch", lancador="retroarch",
                     nome="RetroArch — todos os jogos", janelas=_JANELAS_DO_RETROARCH)
    escritos = cpe.curar_todas_as_estradas(lar=Path.home(), raiz_sistema=tmp_path / "sistema")
    assert "retroarch" not in escritos
    assert "IGNORE" not in (override.read_text() if override.exists() else "")
    assert lx.tirar("emulador:retroarch") == "removido"
    assert "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6" in override.read_text(), (
        "fora da lista, a caixa não recebeu o ambiente de volta")


def test_o_device_ks_nao_volta_ao_prefixo_do_jogo_excluido(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """ARRANQUE o filtro dos `prefixos_excluidos` da carona do device KS e este"""
    from hefesto_dualsense4unix.daemon import launch_env

    _heroic_de_mentira(com_copia=True)
    prefixo = Path.home() / "Games/Heroic/Prefixes/Guardioes"
    (prefixo / "pfx").mkdir(parents=True)
    (prefixo / "pfx" / "system.reg").write_text("WINE REGISTRY Version 2\n\n", encoding="utf-8")
    monkeypatch.setattr(cv, "prefixos_dos_lancadores", lambda *a, **k: [prefixo])
    monkeypatch.setattr(ks, "controles_do_registro",
                        lambda *a, **k: [ks.Controle(pid=0x0CE6, bus=1, dev=7, usec=42)])
    antiga.adicionar(_CHAVE, lancador="heroic", nome="Guardiões")
    assert launch_env._device_ks_nos_lancadores()["prefixos"] == 0
    assert "HEFESTOKS" not in (prefixo / "pfx" / "system.reg").read_text(encoding="utf-8")
    lx.tirar(_CHAVE)
    assert launch_env._device_ks_nos_lancadores()["escritos"] == 1, (
        "o controle: fora da lista, o prefixo volta a receber o device")


