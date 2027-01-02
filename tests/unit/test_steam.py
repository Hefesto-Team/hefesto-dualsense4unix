from __future__ import annotations

from pathlib import Path
import pytest
from hefesto_dualsense4unix.integrations import steam_launch_options as slo
import shutil
import socket
import subprocess
import tarfile
import threading
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any
from hefesto_dualsense4unix.daemon import launch_env
from hefesto_dualsense4unix.integrations import prontuario_dos_jogos as pdj
from hefesto_dualsense4unix.integrations import proton_pin as pp
from hefesto_dualsense4unix.integrations import steam_em_caixa as sec
from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho
from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07
from tests.conftest import exigir_caixa_do_bwrap
import os
import signal
from hefesto_dualsense4unix.integrations import reposicao_dos_lancadores as rl
from hefesto_dualsense4unix.integrations import steam_launcher
import sys
from hefesto_dualsense4unix.core import escritor_cru
import re
from hefesto_dualsense4unix.integrations import steam_input_ponte as ponte
from hefesto_dualsense4unix.interface import aba01
from hefesto_dualsense4unix.interface import onde
from hefesto_dualsense4unix.interface.pacotes import a01_jogar as aba
from tests.unit.apoio_o_modo_sai_do_steam_input import DaemonDeMentira
from tests.unit.apoio_o_modo_sai_do_steam_input import _a_maquina
from tests.unit.apoio_o_modo_sai_do_steam_input import _aceso
from tests.unit.apoio_o_modo_sai_do_steam_input import _clicar
from tests.unit.apoio_o_modo_sai_do_steam_input import _ctx
from tests.unit.apoio_o_modo_sai_do_steam_input import _parar_a_vigia
from tests.unit.apoio_o_modo_sai_do_steam_input import _ponte_de_pe
from tests.unit.apoio_steam_input_01_o_chip_que_acende_por_jogo import APPID
from tests.unit.apoio_steam_input_01_o_chip_que_acende_por_jogo import _valor
from tests.unit.apoio_steam_input_01_o_chip_que_acende_por_jogo import lar  # noqa: F401
from tests.unit import apoio_o_modo_sai_do_steam_input as _modo
from tests.unit import apoio_steam_input_01_o_chip_que_acende_por_jogo as _chip
import struct
import textwrap
import zlib
from hefesto_dualsense4unix.integrations import atalhos_da_steam as atalhos
from hefesto_dualsense4unix.integrations import jogos_locais
from hefesto_dualsense4unix.integrations import sentinela_do_wrapper as sentinela
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import PINO as PINO_S6
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import _config_vdf
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import _jogo
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import _pino_na
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import _steam_de_verdade
import builtins
import io
from collections.abc import Callable
from hefesto_dualsense4unix.integrations import quem_o_jogo_le as qjl
from hefesto_dualsense4unix.integrations import quem_segura_o_pad as qsp
from hefesto_dualsense4unix.integrations import contratos_de_fora as cf
from tests.unit.apoio_o_steam_input_por_jogo_segue_a_lista import _montar_lar
import ast
from collections.abc import Mapping
from collections.abc import Sequence
from hefesto_dualsense4unix.daemon.subsystems import hotkey
from hefesto_dualsense4unix.integrations import ambiente_do_jogo as adj
from hefesto_dualsense4unix.integrations import fora_do_servico as fds
from tests.conftest import exigir_gi_real


_TAB = "\t"


def _vdf(launch_options: dict[str, str]) -> str:
    blocos = "".join(
        f'{_TAB * 5}"{appid}"\n{_TAB * 5}{{\n'
        f'{_TAB * 6}"LaunchOptions"{_TAB * 2}"{valor}"\n'
        f"{_TAB * 5}}}\n"
        for appid, valor in launch_options.items()
    )
    return (
        '"UserLocalConfigStore"\n{\n'
        f'{_TAB}"Software"\n{_TAB}{{\n'
        f'{_TAB * 2}"Valve"\n{_TAB * 2}{{\n'
        f'{_TAB * 3}"Steam"\n{_TAB * 3}{{\n'
        f'{_TAB * 4}"apps"\n{_TAB * 4}{{\n'
        f"{blocos}"
        f"{_TAB * 4}}}\n{_TAB * 3}}}\n{_TAB * 2}}}\n{_TAB}}}\n}}\n"
    )


@pytest.fixture()
def steam_fechada(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(slo, "steam_running", lambda: False)
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)


@pytest.fixture()
def a_steam_desfaz(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    historico: list[str] = []
    troca = Path.replace

    def _replace(self: Path, alvo: str | Path) -> Path:
        if self.name.endswith(".hefesto-tmp"):
            destino = Path(alvo)
            historico.append(destino.name)
            self.write_text(destino.read_text(encoding="utf-8"), encoding="utf-8")
        return troca(self, alvo)

    monkeypatch.setattr(Path, "replace", _replace)
    return historico


_steam_fechada = pytest.fixture(_chip._steam_fechada.__wrapped__)
_vigia_limpa = pytest.fixture(_chip._vigia_limpa.__wrapped__)
_sem_pendencia = pytest.fixture(_modo._sem_pendencia.__wrapped__)


def test_o_apply_que_a_steam_desfez_nao_vira_aplicado(
    tmp_path: Path, steam_fechada: None, a_steam_desfaz: list[str]
) -> None:
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_vdf({"9900620": "MANGOHUD=1 %command%"}), encoding="utf-8")

    resultado = slo.apply_wrapper_to_all_games(vdfs=[vdf])

    assert a_steam_desfaz, "o dublê da Steam nunca foi chamado: o teste não mede nada"
    assert resultado["applied"] == []
    assert [(e["appid"], e["reason"]) for e in resultado["errors"]] == [
        ("9900620", slo.MOTIVO_NAO_FIRMOU)
    ]


def test_o_apply_que_firmou_continua_aplicado(tmp_path: Path, steam_fechada: None) -> None:
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_vdf({"9900620": "MANGOHUD=1 %command%"}), encoding="utf-8")

    resultado = slo.apply_wrapper_to_all_games(vdfs=[vdf])

    assert [a["appid"] for a in resultado["applied"]] == ["9900620"]
    assert resultado["errors"] == []
    assert slo.nao_firmaram(vdf, ["9900620"], com_wrapper=True) == []


def test_o_relatorio_do_apply_nomeia_o_jogo_que_nao_firmou(
    tmp_path: Path,
    steam_fechada: None,
    a_steam_desfaz: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_vdf({"9900620": "%command%"}), encoding="utf-8")

    rc = slo.main(["--apply", "--vdf", str(vdf)])

    saida = capsys.readouterr().out
    assert rc == 1
    assert "o jogo 9900620 não ficou como gravei" in saida


def test_o_atalho_que_a_steam_devolveu_nao_vira_removido(
    tmp_path: Path, steam_fechada: None
) -> None:
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_vdf({"9900620": slo._vdf_escape(slo.WRAPPER_LAUNCH)}), encoding="utf-8")
    original = vdf.read_text(encoding="utf-8")
    troca = Path.replace

    def _devolve(self: Path, alvo: str | Path) -> Path:
        if self.name.endswith(".hefesto-tmp"):
            self.write_text(original, encoding="utf-8")
        return troca(self, alvo)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(Path, "replace", _devolve)
        resultado = slo.tirar_o_atalho_dos_jogos(["9900620"], vdfs=[vdf])

    assert resultado["removed"] == []
    assert [(e["appid"], e["reason"]) for e in resultado["errors"]] == [
        ("9900620", slo.MOTIVO_NAO_FIRMOU)
    ]


def test_o_atalho_tirado_e_lido_de_volta_como_tirado(tmp_path: Path, steam_fechada: None) -> None:
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_vdf({"9900620": slo._vdf_escape(slo.WRAPPER_LAUNCH)}), encoding="utf-8")

    resultado = slo.tirar_o_atalho_dos_jogos(["9900620"], vdfs=[vdf])

    assert [r["appid"] for r in resultado["removed"]] == ["9900620"]
    assert slo.nao_firmaram(vdf, ["9900620"], com_wrapper=False) == []


def test_o_migrate_que_a_steam_desfez_sai_como_erro(
    tmp_path: Path, a_steam_desfaz: list[str]
) -> None:
    veneno = f"{slo.IGNORE_SIGNATURE} %command%"
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_vdf({"9900620": veneno}), encoding="utf-8")

    with pytest.raises(OSError, match=slo.MOTIVO_NAO_FIRMOU):
        slo.process_vdf(vdf, "migrate")


def test_o_migrate_que_firmou_devolve_o_que_mudou(tmp_path: Path) -> None:
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_vdf({"9900620": f"{slo.IGNORE_SIGNATURE} %command%"}), encoding="utf-8")

    mudadas, _ = slo.process_vdf(vdf, "migrate")

    assert mudadas == 1


class _Portas:
    def __init__(self, levanta: str | None) -> None:
        self.levanta = levanta
        self.batidas: list[list[str]] = []
        self.de_pe = False

    def abrir(self, cmd: list[str], **_k: object) -> None:
        self.batidas.append(list(cmd))
        if cmd[0] == self.levanta:
            self.de_pe = True


@pytest.fixture()
def portas_da_steam(monkeypatch: pytest.MonkeyPatch):
    def _monta(levanta: str | None) -> _Portas:
        portas = _Portas(levanta)
        monkeypatch.setattr(slo.shutil, "which", lambda n: f"/usr/bin/{n}")
        monkeypatch.setattr(slo.fora_do_servico, "abrir", portas.abrir)
        return portas

    return _monta


def test_reabrir_tenta_a_proxima_porta_quando_a_primeira_nao_levantou_a_steam(
    portas_da_steam,
) -> None:
    portas = portas_da_steam("xdg-open")

    voltou = slo.reopen_steam(de_pe=lambda: portas.de_pe, dormir=lambda _s: None, espera_s=2)

    assert voltou is True
    assert portas.batidas == [["steam"], ["xdg-open", "steam://open/main"]]


def test_reabrir_nao_bate_na_segunda_porta_quando_a_primeira_levantou(portas_da_steam) -> None:
    portas = portas_da_steam("steam")

    voltou = slo.reopen_steam(de_pe=lambda: portas.de_pe, dormir=lambda _s: None, espera_s=2)

    assert voltou is True
    assert portas.batidas == [["steam"]]


def test_reabrir_diz_que_nao_voltou_quando_nenhuma_porta_levanta_a_steam(portas_da_steam) -> None:
    portas = portas_da_steam(None)

    voltou = slo.reopen_steam(de_pe=lambda: portas.de_pe, dormir=lambda _s: None, espera_s=2)

    assert voltou is False
    assert len(portas.batidas) == 2


def test_reabrir_nao_espera_quando_a_steam_ja_esta_de_pe(portas_da_steam) -> None:
    portas_da_steam(None)
    esperas: list[float] = []

    voltou = slo.reopen_steam(de_pe=lambda: True, dormir=esperas.append, espera_s=30)

    assert voltou is True
    assert esperas == []


RAIZ = Path(__file__).resolve().parents[2]


PINO = "GE-Proton11-7-x86_64"


CAIXA_FLATPAK = ".var/app/com.valvesoftware.Steam"


CAIXA_SNAP = "snap/steam/common"


OVERRIDE = ".local/share/flatpak/overrides/com.valvesoftware.Steam"


def _vdf_s2(appids: tuple[str, ...] = ("9900620", "9931993")) -> str:
    blocos = "".join(
        f'{_TAB * 5}"{a}"\n{_TAB * 5}{{\n{_TAB * 6}"playtime"{_TAB * 2}"42"\n{_TAB * 5}}}\n'
        for a in appids
    )
    return (
        '"UserLocalConfigStore"\n{\n'
        f'{_TAB}"Software"\n{_TAB}{{\n'
        f'{_TAB * 2}"Valve"\n{_TAB * 2}{{\n'
        f'{_TAB * 3}"Steam"\n{_TAB * 3}{{\n'
        f'{_TAB * 4}"apps"\n{_TAB * 4}{{\n'
        f"{blocos}"
        f"{_TAB * 4}}}\n{_TAB * 3}}}\n{_TAB * 2}}}\n{_TAB}}}\n}}\n"
    )


def _steam_na_caixa(casa: Path, relativo: str) -> Path:
    raiz = casa / relativo / ".steam/steam"
    (raiz / "config").mkdir(parents=True)
    (raiz / "steamapps").mkdir(parents=True)
    (raiz / "steam.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    conta = raiz / "userdata/12345678/config"
    conta.mkdir(parents=True)
    vdf = conta / "localconfig.vdf"
    vdf.write_text(_vdf_s2(), encoding="utf-8")
    return vdf


def _tarball(onde: Path) -> Path:
    src = onde / "tar-src" / PINO
    src.mkdir(parents=True)
    (src / "proton").write_text("#!/usr/bin/env python3\n", encoding="utf-8")
    (src / "version").write_text(f"1 {PINO}\n", encoding="utf-8")
    tarball = onde / f"{PINO}.tar.gz"
    with tarfile.open(tarball, "w:gz") as tar:
        tar.add(src, arcname=PINO)
    return tarball


@pytest.fixture()
def casa(monkeypatch: pytest.MonkeyPatch, _o_runtime_do_caso: Path) -> Iterator[Path]:
    pasta = _o_runtime_do_caso / "c"
    lar = pasta / "lar"
    lar.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(lar))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(lar / ".config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(lar / ".cache"))
    monkeypatch.setenv("XDG_STATE_HOME", str(lar / ".local/state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(lar / ".local/share"))
    monkeypatch.setenv(sec.ENV_DOS_PERFIS_DO_SNAP, str(pasta / "perfis-vazios"))
    monkeypatch.setattr(slo, "steam_running", lambda: False)
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)
    monkeypatch.setattr(pp, "steam_running", lambda: False)
    monkeypatch.setattr(pp, "steam_game_running", lambda: False)
    yield lar
    shutil.rmtree(pasta, ignore_errors=True)


@pytest.fixture()
def wrapper_do_lar(casa: Path) -> Path:
    bin_ = casa / sec.BIN_RELATIVO
    bin_.mkdir(parents=True)
    wrapper = bin_ / "hefesto-launch"
    shutil.copy(RAIZ / "assets/hefesto-launch.sh", wrapper)
    wrapper.chmod(0o755)
    (bin_ / "arquivo_de_terceiro.py").write_text("# ajudante\n", encoding="utf-8")
    return wrapper


def _perfil_do_snap_que_deixa(casa: Path) -> None:
    pasta = casa.parent / "perfis-vazios"
    pasta.mkdir(exist_ok=True)
    (pasta / "snap.steam.steam").write_text(
        "profile snap.steam.steam {\n  /run/user/*/hefesto-dualsense4unix/** rw,\n}\n",
        encoding="utf-8",
    )


class TestAFalhaDaCaixaNaoSomeCalada:
    def test_o_disco_que_recusa_aparece_nos_erros_do_apply(
        self, casa: Path, wrapper_do_lar: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        vdf = _steam_na_caixa(casa, CAIXA_FLATPAK)

        def _recusa(_caixa: object) -> list[str]:
            raise OSError("disco cheio de mentira")

        monkeypatch.setattr(sec, "preparar", _recusa)

        resultado = slo.apply_wrapper_to_all_games(vdfs=[vdf])

        motivos = [x["reason"] for x in resultado["errors"]]
        assert any("disco cheio de mentira" in m for m in motivos), motivos
        assert len(resultado["applied"]) == 2


class TestOAtalhoEntraNaCaixa:


    def test_o_override_de_antes_troca_a_pasta_inteira_pela_porta_da_caixa(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        vdf = _steam_na_caixa(casa, CAIXA_FLATPAK)
        arquivo = casa / OVERRIDE
        arquivo.parent.mkdir(parents=True)
        arquivo.write_text(
            "[Context]\nfilesystems=xdg-download;xdg-run/hefesto-dualsense4unix;\n",
            encoding="utf-8")

        slo.apply_wrapper_to_all_games(vdfs=[vdf])

        assert _o_que_o_flatpak_monta(casa) == ["xdg-download",
                                                "xdg-run/hefesto-dualsense4unix/caixa"]
        slo.main(["--strip", "--vdf", str(vdf)])
        assert _o_que_o_flatpak_monta(casa) == ["xdg-download"]


    def test_o_override_so_nosso_some_com_o_uninstall(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        vdf = _steam_na_caixa(casa, CAIXA_FLATPAK)
        slo.apply_wrapper_to_all_games(vdfs=[vdf])
        assert (casa / OVERRIDE).is_file()

        slo.main(["--strip", "--vdf", str(vdf)])

        assert not (casa / OVERRIDE).exists()


class TestOSnapEstrito:

    def test_com_o_perfil_que_cita_o_servico_o_snap_recebe_como_o_flatpak(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        _perfil_do_snap_que_deixa(casa)
        vdf = _steam_na_caixa(casa, CAIXA_SNAP)

        resultado = slo.apply_wrapper_to_all_games(vdfs=[vdf])

        assert len(resultado["applied"]) == 2
        assert (casa / CAIXA_SNAP / sec.BIN_RELATIVO / "hefesto-launch").is_file()
        assert not (casa / OVERRIDE).exists()
        assert sec.frase_de_quem_recusa(casa) == ""

    def test_o_snap_que_recusa_ainda_perde_o_veneno_legado_na_migracao(
        self, casa: Path
    ) -> None:
        vdf = _steam_na_caixa(casa, CAIXA_SNAP)
        vdf.write_text(
            _vdf_s2(("9931993",)).replace(
                f'{_TAB * 6}"playtime"{_TAB * 2}"42"',
                f'{_TAB * 6}"LaunchOptions"{_TAB * 2}"{slo.IGNORE_SIGNATURE} %command%"',
            ), encoding="utf-8")

        rc = slo.main(["--migrate", "--vdf", str(vdf)])

        assert rc == 0
        assert slo.IGNORE_SIGNATURE not in vdf.read_text(encoding="utf-8")
        assert slo.WRAPPER_PREFIX not in vdf.read_text(encoding="utf-8")


class TestOAmbienteNaCasaDaCaixa:
    def _estado_do_lar(self, casa: Path) -> Path:
        origem = casa / sec.AMBIENTE_RELATIVO
        origem.mkdir(parents=True)
        (origem / "default.env").write_text("SDL_X=1\n", encoding="utf-8")
        (origem / "steam_app_77.env").write_text("SDL_X=2\n", encoding="utf-8")
        return origem

    def test_o_ambiente_materializado_vai_para_a_casa_da_caixa_e_poda_o_velho(
        self, casa: Path
    ) -> None:
        _steam_na_caixa(casa, CAIXA_FLATPAK)
        origem = self._estado_do_lar(casa)
        destino = casa / CAIXA_FLATPAK / sec.AMBIENTE_RELATIVO
        destino.mkdir(parents=True)
        (destino / "steam_app_1.env").write_text("velho\n", encoding="utf-8")

        launch_env._espelhar_nas_caixas(origem, {"default.env", "steam_app_77.env"})

        assert (destino / "default.env").read_text(encoding="utf-8") == "SDL_X=1\n"
        assert (destino / "steam_app_77.env").read_text(encoding="utf-8") == "SDL_X=2\n"
        assert not (destino / "steam_app_1.env").exists()

    def test_a_materializacao_do_servico_chega_a_casa_da_caixa(
        self, casa: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _steam_na_caixa(casa, CAIXA_FLATPAK)
        origem = casa / sec.AMBIENTE_RELATIVO
        origem.mkdir(parents=True)
        monkeypatch.setattr(launch_env, "launch_env_dir", lambda ensure=False: origem)
        servico = SimpleNamespace(
            is_native_mode=lambda: False,
            config=SimpleNamespace(gamepad_emulation_enabled=True, gamepad_flavor="dualsense"),
            _gamepad_device=SimpleNamespace(backend="uhid"),
            _coop_manager=None,
            controller=SimpleNamespace(),
        )

        launch_env.materialize_launch_env(servico)

        copia = casa / CAIXA_FLATPAK / sec.AMBIENTE_RELATIVO / "default.env"
        assert copia.is_file()
        assert copia.read_text(encoding="utf-8") == (origem / "default.env").read_text(
            encoding="utf-8")

    def test_o_snap_que_recusa_nao_recebe_o_ambiente(self, casa: Path) -> None:
        _steam_na_caixa(casa, CAIXA_SNAP)
        origem = self._estado_do_lar(casa)

        launch_env._espelhar_nas_caixas(origem, {"default.env"})

        assert not (casa / CAIXA_SNAP / ".local").exists()

    def test_um_estado_de_fora_do_lar_nao_vai_para_a_casa_de_ninguem(
        self, casa: Path, tmp_path: Path
    ) -> None:
        _steam_na_caixa(casa, CAIXA_FLATPAK)
        (tmp_path / "default.env").write_text("x\n", encoding="utf-8")

        escritos = sec.espelhar_o_ambiente(tmp_path, {"default.env"}, casa)

        assert escritos == []
        assert not (casa / CAIXA_FLATPAK / ".local").exists()


class TestOProtonFixadoNaCaixa:
    @pytest.fixture()
    def release(self, casa: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
        tarball = _tarball(casa.parent / "release")
        conf = casa.parent / "proton-pin.conf"
        conf.write_text(
            f"name={PINO}\nurl=https://exemplo.invalido/{PINO}.tar.gz\n"
            f"sha256={pp.sha256_of_file(tarball)}\n", encoding="utf-8")
        estado: dict[str, object] = {"baixou": 0, "conf": conf}

        def _baixar(_url: str, destino: Path) -> None:
            estado["baixou"] = int(str(estado["baixou"])) + 1
            destino.write_bytes(tarball.read_bytes())

        monkeypatch.setattr(pp, "baixar_a_release", _baixar)
        monkeypatch.setattr(pp, "baixar_a_ultima_do_ge",
                            lambda *_a, **_k: pp.Atualizacao("nao_consultado"))
        return estado

    def test_o_pino_se_extrai_no_compatibilitytools_da_caixa_do_flatpak(
        self, casa: Path, release: dict[str, object]
    ) -> None:
        _steam_na_caixa(casa, CAIXA_FLATPAK)

        rc = pp.main(["--ensure", "--conf", str(release["conf"]),
                      "--cache-dir", str(casa / "cache")])

        compat = casa / CAIXA_FLATPAK / ".steam/steam/compatibilitytools.d"
        assert rc == 0
        assert pp.default_compat_dir(casa) == compat
        assert pp.pinned_proton_installed(PINO, compat)
        assert not (casa / ".steam").exists()

    def test_a_steam_nativa_vence_a_da_caixa(self, casa: Path) -> None:
        _steam_na_caixa(casa, CAIXA_FLATPAK)
        nativa = casa / ".steam/steam"
        (nativa / "steamapps").mkdir(parents=True)
        (nativa / "steam.sh").write_text("", encoding="utf-8")

        assert pp.default_steam_root(casa) == nativa
        assert pp.steam_root_ou_recusa(casa).raiz == nativa

    def test_o_snap_sem_o_perfil_guarda_o_pino_no_cache_e_diz_a_frase(
        self, casa: Path, release: dict[str, object], capsys: pytest.CaptureFixture[str]
    ) -> None:
        _steam_na_caixa(casa, CAIXA_SNAP)

        rc = pp.main(["--ensure", "--conf", str(release["conf"]),
                      "--cache-dir", str(casa / "cache")])

        saida = capsys.readouterr().out
        assert rc == pp.RC_STEAM_NA_CAIXA
        assert sec.FRASE_DO_SNAP in saida, saida
        assert (casa / "cache" / f"{PINO}.tar.gz").is_file()
        assert not (casa / CAIXA_SNAP / ".steam/steam/compatibilitytools.d").exists()

    def test_o_snap_que_deixa_recebe_o_pino_como_o_flatpak(
        self, casa: Path, release: dict[str, object]
    ) -> None:
        _perfil_do_snap_que_deixa(casa)
        _steam_na_caixa(casa, CAIXA_SNAP)

        rc = pp.main(["--ensure", "--conf", str(release["conf"]),
                      "--cache-dir", str(casa / "cache")])

        assert rc == 0
        assert pp.pinned_proton_installed(
            PINO, casa / CAIXA_SNAP / ".steam/steam/compatibilitytools.d")


class TestAPastaDaCaixaNuncaEFonteDeProtonDoHost:
    @pytest.fixture()
    def conf(self, casa: Path) -> dict[str, str]:
        tarball = _tarball(casa.parent / "release")
        cache = casa / "cache"
        cache.mkdir()
        shutil.copy(tarball, cache / tarball.name)
        return {"name": PINO, "url": f"https://exemplo.invalido/{PINO}.tar.gz",
                "sha256": pp.sha256_of_file(tarball)}

    def _proton_plantado(self, compat: Path, nome: str) -> Path:
        pasta = compat / nome
        pasta.mkdir(parents=True)
        (pasta / "proton").write_text("#!/bin/sh\necho da caixa\n", encoding="utf-8")
        (pasta / "version").write_text(f"1 {nome}\n", encoding="utf-8")
        return pasta

    def test_o_heroic_do_host_nao_aponta_para_o_proton_da_caixa(
        self, casa: Path, conf: dict[str, str]
    ) -> None:
        _steam_na_caixa(casa, CAIXA_FLATPAK)
        compat = pp.default_compat_dir(casa)
        self._proton_plantado(compat, PINO)
        heroic = casa / ".config/heroic"
        heroic.mkdir(parents=True)

        achado = pp.onde_o_heroic_ve_o_pino(heroic, PINO, conf=conf, compat=compat,
                                           cache=casa / "cache")

        assert achado == heroic / "tools/proton" / PINO
        assert not sec.mora_na_caixa(achado)
        assert "da caixa" not in (achado / "proton").read_text(encoding="utf-8")

    def test_o_proton_mais_novo_plantado_na_caixa_nao_vira_o_pino(
        self, casa: Path, conf: dict[str, str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.integrations import qualificar_proton as qp

        _steam_na_caixa(casa, CAIXA_FLATPAK)
        compat = pp.default_compat_dir(casa)
        self._proton_plantado(compat, PINO)
        self._proton_plantado(compat, "GE-Proton12-1")
        monkeypatch.setattr(qp, "ficha", lambda *_a, **_k: SimpleNamespace(passou=True))
        monkeypatch.setattr(qp, "reprovada_pela_rodada", lambda *_a, **_k: False)

        assert pp.pino_que_vale(conf, compat) == PINO
        heroic = casa / ".config/heroic"
        heroic.mkdir(parents=True)
        achado = pp.onde_o_heroic_ve_o_pino(heroic, pp.pino_que_vale(conf, compat), conf=conf,
                                           compat=compat, cache=casa / "cache")
        assert achado == heroic / "tools/proton" / PINO

    def test_a_steam_nativa_segue_fonte_do_heroic(self, casa: Path, conf: dict[str, str]) -> None:
        nativa = casa / ".steam/steam"
        (nativa / "steamapps").mkdir(parents=True)
        (nativa / "steam.sh").write_text("", encoding="utf-8")
        compat = pp.default_compat_dir(casa)
        self._proton_plantado(compat, PINO)
        heroic = casa / ".config/heroic"
        heroic.mkdir(parents=True)

        assert pp.onde_o_heroic_ve_o_pino(heroic, PINO, conf=conf, compat=compat,
                                          cache=casa / "cache") == compat / PINO


class TestOQueQuemUsaLe:
    def test_o_cartao_da_steam_diz_o_snap_so_quando_a_caixa_recusa(self, casa: Path) -> None:
        steam = desenho.Lancador(
            chave=desenho.STEAM, nome="Steam", selo="localizado", jogos="48 jogos",
            diz="", presente=True, fora_do_pino="<span>outro</span>")
        a07._DA_CAIXA["recusa"] = sec.FRASE_DO_SNAP
        try:
            fila = a07._fila_de([steam])
            assert sec.ROTULO_DO_SNAP == "Snap: jogos sem o Hefesto"
            assert f">{sec.ROTULO_DO_SNAP}<" in fila[0].fora_do_pino
            assert 'class="lf-imped"' in fila[0].fora_do_pino
            assert sec.FRASE_DO_SNAP in fila[0].fora_do_pino
            a07._DA_CAIXA["recusa"] = ""
            assert a07._fila_de([steam])[0].fora_do_pino == "<span>outro</span>"
        finally:
            a07._DA_CAIXA["recusa"] = ""

    def test_a_leitura_do_disco_guarda_a_frase_do_snap(
        self, casa: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _steam_na_caixa(casa, CAIXA_SNAP)
        assert a07._a_caixa_que_recusa() == sec.FRASE_DO_SNAP
        _perfil_do_snap_que_deixa(casa)
        assert a07._a_caixa_que_recusa() == ""

    def test_o_doctor_diz_o_que_alcanca_e_o_que_falta(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        vdf = _steam_na_caixa(casa, CAIXA_FLATPAK)
        _steam_na_caixa(casa, CAIXA_SNAP)

        antes = sec.linhas_do_doctor(casa)
        assert any("falta o atalho na casa da caixa e o soquete" in m for _t, m in antes), antes
        slo.apply_wrapper_to_all_games(vdfs=[vdf])
        linhas = sec.linhas_do_doctor(casa)

        assert ("[ OK ]", "Steam do Flatpak: o Hefesto alcança os jogos") in linhas
        assert ("[WARN]", f"Steam do Snap: {sec.FRASE_DO_SNAP}") in linhas

    def test_o_prontuario_nao_pula_calado_o_snap_que_recusa(self, casa: Path) -> None:
        _steam_na_caixa(casa, CAIXA_SNAP)

        censo = pdj.levantar_censo(casa, allowlist=[], examinar=False, pontes={})

        assert censo.erros == [sec.FRASE_DO_SNAP]

    def test_o_prontuario_le_o_vdf_da_caixa_do_flatpak(self, casa: Path) -> None:
        vdf = _steam_na_caixa(casa, CAIXA_FLATPAK)
        vdf.write_text(
            _vdf_s2(("9900620",)).replace(
                f'{_TAB * 6}"playtime"{_TAB * 2}"42"',
                f'{_TAB * 6}"LaunchOptions"{_TAB * 2}"MANGOHUD=1 %command%"'),
            encoding="utf-8")

        censo = pdj.levantar_censo(casa, allowlist=[], examinar=False, pontes={})

        assert censo.erros == []


def _soquete_de_mentira(onde: Path) -> tuple[socket.socket, threading.Thread]:
    pasta = onde / "run/hefesto-dualsense4unix"
    (pasta / "caixa").mkdir(parents=True)
    (pasta / "mods.sock").write_text("", encoding="utf-8")
    servidor = socket.socket(socket.AF_UNIX)
    servidor.bind(str(pasta / "hefesto-dualsense4unix.sock"))
    servidor.listen(4)
    with socket.socket(socket.AF_UNIX) as porta_da_caixa:
        porta_da_caixa.bind(str(pasta / "caixa/hefesto-dualsense4unix.sock"))

    def _atender() -> None:
        while True:
            try:
                conexao, _ = servidor.accept()
            except OSError:
                return
            conexao.close()

    fio = threading.Thread(target=_atender, daemon=True)
    fio.start()
    return servidor, fio


_ATALHO_DE_MENTIRA = """#!/bin/sh
d="$XDG_RUNTIME_DIR/hefesto-dualsense4unix"
[ -S "$d/caixa/hefesto-dualsense4unix.sock" ] && echo "porta da caixa: presente"
[ -S "$d/hefesto-dualsense4unix.sock" ] && echo "soquete inteiro: presente"
[ -e "$d/mods.sock" ] && echo "pasta de execução: presente"
exec env "$@"
"""


def _o_que_o_flatpak_monta(lar: Path) -> list[str]:
    import configparser

    leitor = configparser.ConfigParser(interpolation=None)
    leitor.optionxform = str  # type: ignore[assignment,method-assign]
    leitor.read(lar / ".local/share/flatpak/overrides/com.valvesoftware.Steam", encoding="utf-8")
    return [x for x in leitor.get("Context", "filesystems", fallback="").split(";") if x]


class TestOAtalhoRodaDentroDaCaixa:
    def _rodar_na_caixa(self, casa: Path, comando: list[str]) -> str:
        exigir_caixa_do_bwrap()
        runtime = casa.parent / "run"
        vistas = ["--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
                  "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
                  "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
                  "--bind", str(casa / CAIXA_FLATPAK), "/home/caixa",
                  "--setenv", "HOME", "/home/caixa",
                  "--setenv", "XDG_RUNTIME_DIR", "/run/user/1000",
                  "--setenv", "PATH", "/usr/bin:/bin", "--dir", "/run/user/1000"]
        for item in _o_que_o_flatpak_monta(casa):
            if item.startswith("xdg-run/"):
                relativo = item.removeprefix("xdg-run/")
                vistas += ["--bind", str(runtime / relativo), f"/run/user/1000/{relativo}"]
        feito = subprocess.run(
            ["bwrap", *vistas, "--unshare-pid", "--new-session", *comando],
            capture_output=True, text=True, timeout=60, check=False)
        assert feito.returncode == 0, feito.stderr
        return feito.stdout

    def test_o_atalho_acha_o_wrapper_na_casa_da_caixa_e_alcanca_so_a_porta_da_caixa(
        self, casa: Path
    ) -> None:
        bin_ = casa / sec.BIN_RELATIVO
        bin_.mkdir(parents=True)
        (bin_ / "hefesto-launch").write_text(_ATALHO_DE_MENTIRA, encoding="utf-8")
        (bin_ / "hefesto-launch").chmod(0o755)
        vdf = _steam_na_caixa(casa, CAIXA_FLATPAK)
        servidor, _fio = _soquete_de_mentira(casa.parent)
        try:
            slo.apply_wrapper_to_all_games(vdfs=[vdf])
            saida = self._rodar_na_caixa(
                casa, ["sh", "-c", slo._WRAPPER_INNER, "hefesto-launch", "echo", "jogo"])
        finally:
            servidor.close()

        assert "porta da caixa: presente" in saida, saida
        assert "soquete inteiro" not in saida, saida
        assert "pasta de execução" not in saida, saida
        assert saida.rstrip().endswith("jogo")

    def test_sem_o_wrapper_na_casa_o_jogo_abre_do_mesmo_jeito(self, casa: Path) -> None:
        _steam_na_caixa(casa, CAIXA_FLATPAK)

        saida = self._rodar_na_caixa(
            casa, ["sh", "-c", slo._WRAPPER_INNER, "hefesto-launch", "echo", "jogo"])

        assert saida == "jogo\n"


class TestACaixaNaoLevaAEscritaParaFora:
    def _caixa(self, casa: Path) -> sec.Caixa:
        caixa = sec.caixa_do_vdf(_steam_na_caixa(casa, CAIXA_FLATPAK))
        assert caixa is not None
        return caixa


    def test_a_pasta_da_caixa_apontada_para_fora_recusa_e_nao_escreve_no_host(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        caixa = self._caixa(casa)
        fora = casa / "fora-da-caixa"
        fora.mkdir()
        (caixa.casa / ".local").mkdir(parents=True, exist_ok=True)
        (caixa.casa / ".local/share").symlink_to(fora)

        with pytest.raises(OSError):
            sec.preparar(caixa)

        assert list(fora.iterdir()) == []

    def test_o_estado_da_caixa_apontado_para_fora_nao_recebe_o_ambiente(self, casa: Path) -> None:
        caixa = self._caixa(casa)
        origem = casa / sec.AMBIENTE_RELATIVO
        origem.mkdir(parents=True)
        (origem / "default.env").write_text("SDL_X=1\n", encoding="utf-8")
        fora = casa / "fora-do-estado"
        fora.mkdir()
        (caixa.casa / ".local").mkdir(parents=True, exist_ok=True)
        (caixa.casa / ".local/state").symlink_to(fora)

        with pytest.raises(OSError):
            sec.espelhar_o_ambiente(origem, {"default.env"}, home=casa)

        assert list(fora.iterdir()) == []


class TestAPortaDaCaixaSoDaOAmbiente:
    def _servidor(self, casa: Path) -> Any:
        from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
        from hefesto_dualsense4unix.daemon.state_store import StateStore
        from hefesto_dualsense4unix.profiles.manager import ProfileManager
        from hefesto_dualsense4unix.testing import FakeController

        controle = FakeController(transport="usb")
        controle.connect()
        guardado = StateStore()
        pasta = casa.parent / "run/hefesto-dualsense4unix"
        pasta.mkdir(parents=True)
        return IpcServer(controller=controle, store=guardado,
                         profile_manager=ProfileManager(controller=controle, store=guardado),
                         socket_path=pasta / "hefesto-dualsense4unix.sock")

    @staticmethod
    async def _pedir(caminho: Path, metodo: str, params: dict[str, Any]) -> Any:
        import asyncio
        import json

        leitor, escritor = await asyncio.open_unix_connection(str(caminho))
        escritor.write(json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params}).encode() + b"\n")
        await escritor.drain()
        linha = await asyncio.wait_for(leitor.readline(), 10)
        escritor.close()
        return json.loads(linha)

    def test_a_porta_da_caixa_atende_so_o_status_e_devolve_so_o_ambiente(
        self, casa: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import asyncio

        from hefesto_dualsense4unix.daemon.ipc_server import CODE_METHOD_NOT_FOUND

        pedidos: list[object] = []

        def _ambiente(_servico: object, params: object, *_resto: object) -> dict[str, object]:
            pedidos.append(params)
            if isinstance(params, dict) and params.get("appid"):
                return {"ambiente": {"linhas": ["SDL_X=1"], "receita": []}}
            return {}

        monkeypatch.setattr(launch_env, "o_ambiente_no_status", _ambiente)
        servidor = self._servidor(casa)

        async def _rodar() -> list[Any]:
            await servidor.start()
            try:
                caixa = servidor.socket_da_caixa
                return [
                    await self._pedir(caixa, "daemon.status", {"appid": 9931993, "folha": 1}),
                    await self._pedir(caixa, "led.set", {"rgb": [1, 2, 3]}),
                    await self._pedir(caixa, "daemon.status", {}),
                    await self._pedir(servidor.socket_path, "daemon.status", {}),
                ]
            finally:
                await servidor.stop()

        status, led, ping, principal = asyncio.run(_rodar())

        assert status["result"] == {"ambiente": {"linhas": ["SDL_X=1"], "receita": []}}
        assert pedidos[0] == {"appid": 9931993}
        assert led["error"]["code"] == CODE_METHOD_NOT_FOUND
        assert ping["result"] == {}
        assert "connected" in principal["result"]
        caixa = servidor.socket_da_caixa
        assert not caixa.exists() and caixa.parent.is_dir()


CLIENTE = 100


WEBHELPER = 101


class Mesa:
    def __init__(self, raiz: Path, lar: Path) -> None:
        self.raiz = raiz
        self.lar = lar
        self.agora = 0.0
        self.sinais: list[tuple[int, int]] = []
        self.abertos: list[list[str]] = []
        self.cliente_teimoso = False
        self.volta_do_webhelper: float | None = None
        self._morto_em: float | None = None
        raiz.mkdir(parents=True, exist_ok=True)

    def processo(self, pid: int, comm: str, argv: list[str], *, lar: Path | None = None,
                 inicio: str = "4242", uid: int | None = None,
                 como_o_chromium: bool = False) -> None:
        pasta = self.raiz / str(pid)
        pasta.mkdir(parents=True, exist_ok=True)
        dono = os.getuid() if uid is None else uid
        (pasta / "status").write_text(f"Name:\t{comm}\nUid:\t{dono}\t{dono}\t{dono}\t{dono}\n")
        (pasta / "comm").write_text(comm + "\n")
        (pasta / "cmdline").write_bytes("\0".join(argv).encode() + b"\0")
        casa = self.lar if lar is None else lar
        environ = (" ".join(argv) + "\0" * 8 if como_o_chromium
                   else f"PATH=/usr/bin\0HOME={casa}\0")
        (pasta / "environ").write_bytes(environ.encode())
        campos = ["S"] + ["0"] * 18 + [inicio] + ["0"] * 5
        (pasta / "stat").write_text(f"{pid} ({comm}) " + " ".join(campos) + "\n")

    def a_steam_do_usuario(self, *, lar: Path | None = None) -> None:
        self.processo(CLIENTE, "steam",
                      ["/x/.steam/debian-installation/ubuntu12_32/steam", "-srt-logger-opened"],
                      lar=lar)
        self.webhelper(lar=lar)

    def webhelper(self, *, lar: Path | None = None) -> None:
        self.processo(WEBHELPER, "steamwebhelper",
                      ["./steamwebhelper", f"-steampid={CLIENTE}", "-lang=pt"], lar=lar,
                      como_o_chromium=True)

    def morre(self, pid: int) -> None:
        for arq in (self.raiz / str(pid)).glob("*"):
            arq.unlink()
        (self.raiz / str(pid)).rmdir()

    def dormir(self, s: float) -> None:
        self.agora += s
        if (self._morto_em is not None and self.volta_do_webhelper is not None
                and self.agora >= self._morto_em + self.volta_do_webhelper
                and (self.raiz / str(CLIENTE)).exists()):
            self.webhelper()
            self._morto_em = None

    def sinalizar(self, pid: int, sig: int) -> None:
        self.sinais.append((pid, sig))
        if not (self.raiz / str(pid)).exists():
            raise ProcessLookupError(pid)
        if pid == CLIENTE and self.cliente_teimoso:
            return
        if pid == WEBHELPER:
            self._morto_em = self.agora
        self.morre(pid)

    def abrir(self, argv: list[str], **_k: Any) -> object:
        self.abertos.append(list(argv))
        return object()


@pytest.fixture
def mesa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Mesa:
    lar = tmp_path / "lar"
    lar.mkdir()
    mesa = Mesa(tmp_path / "proc", lar)
    monkeypatch.setattr(slo, "subprocess", SimpleNamespace(
        Popen=mesa.abrir, DEVNULL=subprocess.DEVNULL))
    monkeypatch.setattr(slo, "shutil", SimpleNamespace(which=lambda n: f"/usr/bin/{n}"))
    return mesa


def _parar(mesa: Mesa) -> bool:
    return slo.stop_steam(proc=mesa.raiz, lar=mesa.lar, dormir=mesa.dormir,
                          sinalizar=mesa.sinalizar)


def test_o_stop_steam_nao_diz_fechada_com_o_cliente_vivo(mesa: Mesa) -> None:
    mesa.a_steam_do_usuario()
    mesa.cliente_teimoso = True
    mesa.volta_do_webhelper = 9.0
    assert _parar(mesa) is False
    assert (mesa.raiz / str(CLIENTE)).exists()


def test_o_fechar_tira_a_steam_inteira_pelo_pid(mesa: Mesa) -> None:
    mesa.a_steam_do_usuario()
    assert _parar(mesa) is True
    assert mesa.sinais[:2] == [(CLIENTE, signal.SIGTERM), (WEBHELPER, signal.SIGTERM)]
    assert not any(mesa.raiz.iterdir())


def test_com_o_home_trocado_nenhum_processo_leva_sinal(mesa: Mesa, tmp_path: Path) -> None:
    mesa.a_steam_do_usuario(lar=tmp_path / "home-do-usuario")
    assert _parar(mesa) is True
    assert mesa.sinais == []
    assert mesa.abertos == []
    assert (mesa.raiz / str(WEBHELPER)).exists()


def test_o_pid_reciclado_nao_leva_o_tiro(mesa: Mesa, monkeypatch: pytest.MonkeyPatch) -> None:
    mesa.processo(CLIENTE, "steam", ["/x/ubuntu12_32/steam"], inicio="novo")
    velho = slo.ProcessoDaSteam(CLIENTE, "cliente", str(mesa.lar), "velho")
    monkeypatch.setattr(slo, "steam_deste_lar", lambda *a, **k: [velho])
    _parar(mesa)
    assert mesa.sinais == []


def test_o_cliente_se_acha_pelo_steampid_do_webhelper(mesa: Mesa) -> None:
    mesa.processo(CLIENTE, "steam", ["/app/bin/steam-wrapper"])
    mesa.webhelper()
    papeis = {x.pid: x.papel for x in slo.processos_da_steam(mesa.raiz)}
    assert papeis == {CLIENTE: "cliente", WEBHELPER: "webhelper"}


def test_o_pid_que_o_webhelper_cita_so_e_cliente_se_for_a_steam(mesa: Mesa) -> None:
    steam = f"{mesa.lar}/.local/share/Steam"
    mesa.processo(300, "steam", [f"{steam}/ubuntu12_32/steam", "-srt-logger-opened"])
    mesa.processo(301, "steamwebhelper",
                  [f"{steam}/ubuntu12_64/steamwebhelper", "-steampid=7", "-lang=pt"],
                  como_o_chromium=True)
    mesa.processo(7, "systemd", ["/usr/lib/systemd/systemd", "--user"])
    assert {x.pid for x in slo.processos_da_steam(mesa.raiz)} == {300, 301}
    assert _parar(mesa) is True
    assert {pid for pid, _ in mesa.sinais} == {300, 301}
    assert (mesa.raiz / "7").exists()


def test_o_lar_e_o_usuario_se_conferem(mesa: Mesa, tmp_path: Path) -> None:
    mesa.processo(200, "heroic", ["heroic"])
    mesa.processo(201, "heroic", ["heroic"], lar=tmp_path / "outro")
    mesa.processo(202, "steam", ["steam"], lar=mesa.lar / "snap/steam/common")
    mesa.processo(203, "heroic", ["heroic"], uid=os.getuid() + 1)
    assert slo.e_deste_lar(200, mesa.raiz, mesa.lar)
    assert not slo.e_deste_lar(201, mesa.raiz, mesa.lar)
    assert slo.e_deste_lar(202, mesa.raiz, mesa.lar)
    assert not slo.e_deste_lar(203, mesa.raiz, mesa.lar)
    assert not slo.e_deste_lar(999, mesa.raiz, mesa.lar)


def _o_dono_reabre(monkeypatch: pytest.MonkeyPatch, abertos: list[list[str]]) -> None:
    monkeypatch.setattr(slo, "ha_porta_de_reabrir", lambda: True)
    monkeypatch.setattr(slo, "reopen_steam", lambda **_k: abertos.append(["steam"]) or True)


def test_a_steam_de_outro_lar_nao_ganha_outra(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    abertos: list[list[str]] = []
    _o_dono_reabre(monkeypatch, abertos)
    monkeypatch.setattr(slo, "processos_da_steam", lambda *a, **k: [
        slo.ProcessoDaSteam(CLIENTE, "cliente", str(tmp_path / "home-do-usuario"), "1")])
    assert steam_launcher.open_or_focus_steam() is False
    assert abertos == []


def test_a_steam_deste_lar_na_bandeja_ainda_se_mostra(monkeypatch: pytest.MonkeyPatch) -> None:
    abertos: list[list[str]] = []
    _o_dono_reabre(monkeypatch, abertos)
    monkeypatch.setattr(slo, "processos_da_steam", lambda *a, **k: [
        slo.ProcessoDaSteam(CLIENTE, "cliente", str(Path.home()), "1")])
    assert steam_launcher.open_or_focus_steam() is True
    assert abertos == [["steam"]]


def test_o_abrir_o_lancador_mostra_a_steam_que_esta_na_bandeja(
        monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos: list[list[str]] = []
    monkeypatch.setattr(slo, "steam_running", lambda: True)
    monkeypatch.setattr(slo.fora_do_servico, "abrir",
                        lambda cmd, **_k: pedidos.append(list(cmd)))
    monkeypatch.setattr(slo.shutil, "which", lambda n: f"/usr/bin/{n}")
    assert slo.reopen_steam() is True
    assert pedidos == [["steam"]]


def test_a_foto_do_reiniciar_so_ve_o_lancador_deste_lar(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rl, "_rodar", lambda argv: __import__("subprocess").CompletedProcess(
        argv, 0, "300\n301\n", ""))
    monkeypatch.setattr(rl, "_pids_de_flatpak", lambda app: [])
    monkeypatch.setattr(slo, "e_deste_lar", lambda pid, *a, **k: pid == 300)
    heroic = next(x for x in rl.LANCADORES if x.chave == "heroic")
    assert rl.pids_de(heroic) == [300]


def test_o_webhelper_sem_home_e_do_lar_do_cliente(mesa: Mesa) -> None:
    mesa.a_steam_do_usuario()
    lares = {x.pid: x.lar for x in slo.processos_da_steam(mesa.raiz)}
    assert lares == {CLIENTE: str(mesa.lar), WEBHELPER: str(mesa.lar)}
    assert slo.e_deste_lar(WEBHELPER, mesa.raiz, mesa.lar)


def test_sem_home_no_environ_o_lar_vem_da_pasta_do_binario(mesa: Mesa) -> None:
    mesa.processo(CLIENTE, "steam",
                  [f"{mesa.lar}/.steam/debian-installation/ubuntu12_32/steam"],
                  como_o_chromium=True)
    assert [x.lar for x in slo.processos_da_steam(mesa.raiz)] == [str(mesa.lar)]
    assert slo.steam_deste_lar(mesa.raiz, mesa.lar)


def test_a_steam_de_lar_que_nao_se_le_nao_e_fechada_nem_leva_sinal(mesa: Mesa) -> None:
    mesa.processo(CLIENTE, "steam", ["/opt/steam/ubuntu12_32/steam"], como_o_chromium=True)
    mesa.cliente_teimoso = True
    assert slo.steam_de_pe(mesa.raiz, mesa.lar)
    assert _parar(mesa) is False
    assert mesa.sinais == []


def test_o_ps_nao_recusa_a_steam_de_lar_que_nao_se_le(monkeypatch: pytest.MonkeyPatch) -> None:
    abertos: list[list[str]] = []
    _o_dono_reabre(monkeypatch, abertos)
    monkeypatch.setattr(slo, "processos_da_steam", lambda *a, **k: [
        slo.ProcessoDaSteam(CLIENTE, "cliente", "", "1")])
    assert steam_launcher.open_or_focus_steam() is True
    assert abertos == [["steam"]]


_PROC_COM_A_STEAM: dict[str, tuple[str, str]] = {
    "100": ("cosmic-comp", "/usr/bin/cosmic-comp"),
    "4242": (
        "steam",
        "/home/usuario/.local/share/Steam/ubuntu12_32/steam",
    ),
    "4243": (
        "srt-bwrap",
        "/home/usuario/.steam/root/ubuntu12_64/steamrt64/steam-runtime "
        "-- /usr/bin/steam",
    ),
    "9000": ("pipewire", "/usr/bin/pipewire"),
    "9100": ("bash", "/bin/bash -c pgrep -f steamrt64/steam"),
}


_PIDS_ESPERADOS = [4242, 4243, 9100]


class _ProcDaSteamContado:
    def __init__(
        self,
        mapa: dict[str, tuple[str, str]] | None = None,
        *,
        erro: BaseException | None = None,
    ) -> None:
        self.mapa = dict(_PROC_COM_A_STEAM if mapa is None else mapa)
        self.varreduras = 0
        self.abertos: list[tuple[str, str]] = []
        self._erro = erro

    def listdir(self, path):
        if str(path) != "/proc":
            return _LISTDIR_REAL(path)
        self.varreduras += 1
        if self._erro is not None:
            raise self._erro
        return [*self.mapa, "self", "cpuinfo", "uptime"]

    def comm_de_pid(self, pid) -> str:
        self.abertos.append((str(pid), "comm"))
        return self.mapa.get(str(pid), ("", ""))[0]

    def cmdline_de_pid(self, pid) -> str:
        self.abertos.append((str(pid), "cmdline"))
        return self.mapa.get(str(pid), ("", ""))[1]


@pytest.fixture
def proc_da_steam(monkeypatch):
    def _instalar(
        mapa: dict[str, tuple[str, str]] | None = None,
        *,
        erro: BaseException | None = None,
    ) -> _ProcDaSteamContado:
        contador = _ProcDaSteamContado(mapa, erro=erro)
        monkeypatch.setattr(escritor_cru.os, "listdir", contador.listdir)
        monkeypatch.setattr(escritor_cru, "_comm_de_pid", contador.comm_de_pid)
        monkeypatch.setattr(escritor_cru, "cmdline_de_pid", contador.cmdline_de_pid)
        return contador

    return _instalar


class _RelogioFalso:
    def __init__(self, agora: float = 0.0) -> None:
        self.agora = agora

    def monotonic(self) -> float:
        return self.agora


@pytest.fixture
def _sem_foto_herdada():
    escritor_cru.invalidar_pids_da_steam()
    slo.invalidar_varredura_de_proc()
    yield
    escritor_cru.invalidar_pids_da_steam()
    slo.invalidar_varredura_de_proc()


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_a_varredura_acha_a_steam_pelos_dois_criterios(proc_da_steam) -> None:
    proc_da_steam()

    assert escritor_cru.pids_da_steam(agora=0.0) == _PIDS_ESPERADOS


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_o_comm_e_lido_e_nao_deduzido_do_argv(proc_da_steam) -> None:
    contador = proc_da_steam()
    escritor_cru.pids_da_steam(agora=0.0)

    assert ("4242", "comm") in contador.abertos, (
        "o produto não leu `/proc/4242/comm` — se ele achou a Steam sem isso, "
        f"achou por outra regra. Abriu: {contador.abertos}"
    )
    assert "steamrt64/steam" not in _PROC_COM_A_STEAM["4242"][1], (
        "o dublê deixou de morder: o pid 4242 só prova a regra do `comm` "
        "enquanto a cmdline dele NÃO casar a agulha da outra regra"
    )


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_a_cmdline_so_e_lida_quando_o_comm_nao_resolveu(proc_da_steam) -> None:
    contador = proc_da_steam()
    escritor_cru.pids_da_steam(agora=0.0)

    assert ("4242", "cmdline") not in contador.abertos, (
        "o `comm` casou e o produto foi ler a cmdline assim mesmo — é um "
        f"`open` a mais por processo da Steam. Abriu: {contador.abertos}"
    )
    por_pid = [p for p, _ in contador.abertos]
    assert max(por_pid.count(p) for p in set(por_pid)) <= 2, (
        f"algum pid custou mais de dois arquivos: {contador.abertos}"
    )


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_cinco_tiques_dentro_da_validade_varrem_uma_vez(proc_da_steam) -> None:
    contador = proc_da_steam()

    for tique in range(5):
        assert escritor_cru.pids_da_steam(agora=float(tique)) == _PIDS_ESPERADOS

    assert contador.varreduras == 1, (
        "a janela aberta continua varrendo `/proc` por tique: esperava UMA "
        f"varredura para cinco perguntas, contei {contador.varreduras}"
    )


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_a_regua_sabe_recusar(proc_da_steam, monkeypatch) -> None:
    contador = proc_da_steam()
    monkeypatch.setattr(escritor_cru, "VALIDADE_DO_VEREDITO_S", 0.0)

    for tique in range(5):
        escritor_cru.pids_da_steam(agora=float(tique))

    assert contador.varreduras == 5, (
        "a régua não enxerga varredura: com a validade em zero os cinco "
        f"tiques tinham de custar cinco varreduras, e contei {contador.varreduras}"
    )


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_a_foto_vence_a_validade_e_a_varredura_volta(proc_da_steam) -> None:
    contador = proc_da_steam()

    escritor_cru.pids_da_steam(agora=0.0)
    escritor_cru.pids_da_steam(agora=4.999)
    assert contador.varreduras == 1
    escritor_cru.pids_da_steam(agora=5.0)
    assert contador.varreduras == 2, (
        "a foto venceu e o produto não foi olhar de novo"
    )


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_forcar_ignora_a_foto(proc_da_steam) -> None:
    contador = proc_da_steam()

    escritor_cru.pids_da_steam(agora=0.0)
    escritor_cru.pids_da_steam(agora=0.5, forcar=True)
    assert contador.varreduras == 2


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_o_caminho_da_janela_inteiro_paga_uma_varredura_so(
    proc_da_steam, monkeypatch
) -> None:
    contador = proc_da_steam()
    relogio = _RelogioFalso()
    monkeypatch.setattr(escritor_cru, "time", relogio)
    monkeypatch.setattr(escritor_cru, "_MEMORIA_DA_STEAM", None)
    monkeypatch.setattr(escritor_cru, "_ultima_foto_de_pids", None)

    for tique in range(5):
        relogio.agora = tique * 1.0
        escritor_cru.holders_de_hidraw()

    assert contador.varreduras == 1, (
        f"o caminho da janela ainda varre por tique: {contador.varreduras}"
    )


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_o_sentinela_forcado_joga_a_foto_fora(proc_da_steam) -> None:
    contador = proc_da_steam()

    escritor_cru.pids_da_steam(agora=0.0)
    assert contador.varreduras == 1

    sentinela = escritor_cru.SentinelaDeEscritorCru(sonda=lambda nos: {})
    sentinela.sondar(["/dev/hidraw0"], 0.1, forcar=True)

    assert escritor_cru._ultima_foto_de_pids is None, (
        "o `forcar=True` do sentinela deixou a foto de pids em pé — o cache "
        "novo transformou o contrato dele em mentira"
    )


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_proc_ilegivel_degrada_e_nao_levanta(proc_da_steam) -> None:
    contador = proc_da_steam(erro=OSError("sem /proc"))

    assert escritor_cru.pids_da_steam(agora=0.0) == []
    assert contador.varreduras == 1


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_o_proc_ilegivel_do_escritor_cru_nao_vira_negativo_carimbado(
    proc_da_steam,
) -> None:
    contador = proc_da_steam(erro=OSError("sem /proc"))

    escritor_cru.pids_da_steam(agora=0.0)
    escritor_cru.pids_da_steam(agora=1.0)

    assert contador.varreduras == 2, (
        "um `/proc` ilegível virou negativo carimbado: o produto parou de "
        "tentar por cinco segundos com base numa leitura que nunca aconteceu"
    )


REAPER = (
    "/home/usuario/.steam/debian-installation/ubuntu12_32/reaper "
    "SteamLaunch AppId=9931993 -- /.../proton waitforexitandrun /.../Launcher.exe"
)


class _SemMarker:
    @staticmethod
    def read_last_run_marker():
        return None

    @staticmethod
    def read_last_run_pid():
        return None


class _ProcContado:
    def __init__(self, mapa: dict[str, str]) -> None:
        self.mapa = mapa
        self.varreduras = 0
        self.cmdlines: list[str] = []

    def listdir(self, path):
        if str(path) != "/proc":
            return _LISTDIR_REAL(path)
        self.varreduras += 1
        return [*self.mapa, "self", "cpuinfo"]

    def cmdline_of(self, pid) -> str:
        self.cmdlines.append(str(pid))
        return self.mapa.get(str(pid), "")


_LISTDIR_REAL = slo.os.listdir


@pytest.fixture
def proc_contado(monkeypatch):
    def _instalar(mapa: dict[str, str]) -> _ProcContado:
        contador = _ProcContado(mapa)
        monkeypatch.delenv("HEFESTO_RAIZ_PROC", raising=False)
        monkeypatch.setattr(slo, "_cmdline_of", contador.cmdline_of)
        monkeypatch.setattr(slo.os, "listdir", contador.listdir)
        monkeypatch.setitem(
            sys.modules, "hefesto_dualsense4unix.daemon.launch_env", _SemMarker()
        )
        return contador

    return _instalar


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_cinco_tiques_sem_jogo_varrem_proc_uma_vez(proc_contado) -> None:
    contador = proc_contado({"100": "cosmic-comp", "101": "pipewire"})

    for tique in range(5):
        assert slo._steam_launch_cmdline(agora=float(tique)) is None

    assert contador.varreduras == 1, (
        "o jogo fechado continua custando uma varredura de `/proc` por "
        f"pergunta: esperava 1 para cinco tiques, contei {contador.varreduras}"
    )


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_a_regua_da_varredura_sabe_recusar(proc_contado, monkeypatch) -> None:
    contador = proc_contado({"100": "cosmic-comp"})
    monkeypatch.setattr(slo, "VALIDADE_DA_VARREDURA_S", 0.0)

    for tique in range(5):
        slo._steam_launch_cmdline(agora=float(tique))

    assert contador.varreduras == 5, (
        "a régua não enxerga varredura: com a validade em zero os cinco "
        f"tiques tinham de varrer cinco vezes, e contei {contador.varreduras}"
    )


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_jogo_fora_do_wrapper_custa_um_open_por_tique(proc_contado) -> None:
    contador = proc_contado({"100": "cosmic-comp", "200": REAPER})

    for tique in range(5):
        assert slo._steam_launch_cmdline(agora=float(tique)) == REAPER

    assert contador.varreduras == 1, (
        f"varreu `/proc` {contador.varreduras} vezes com o jogo aberto — a "
        "reconfirmação por pid não está segurando"
    )
    assert contador.cmdlines[-4:] == ["200"] * 4, (
        "os quatro tiques depois da varredura tinham de ler UM cmdline (o do "
        f"jogo) e leram {contador.cmdlines[-4:]}"
    )


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_o_jogo_que_fechou_e_notado_no_tique_seguinte(proc_contado) -> None:
    contador = proc_contado({"200": REAPER})
    assert slo._steam_launch_cmdline(agora=0.0) == REAPER

    contador.mapa.clear()
    assert slo._steam_launch_cmdline(agora=1.0) is None, (
        "o produto continuou dizendo que há jogo aberto depois de o jogo "
        "fechar — é a mentira que guarda gesto destrutivo"
    )


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_proc_ilegivel_nao_vira_cinco_segundos_de_negativo(monkeypatch) -> None:
    tentativas: list[str] = []

    def _boom(path):
        if str(path) != "/proc":
            return _LISTDIR_REAL(path)
        tentativas.append(str(path))
        raise OSError("sem /proc")

    monkeypatch.delenv("HEFESTO_RAIZ_PROC", raising=False)
    monkeypatch.setattr(slo.os, "listdir", _boom)
    monkeypatch.setitem(
        sys.modules, "hefesto_dualsense4unix.daemon.launch_env", _SemMarker()
    )

    assert slo._steam_launch_cmdline(agora=0.0) is None
    assert slo._steam_launch_cmdline(agora=1.0) is None
    assert len(tentativas) == 2, (
        "um `/proc` ilegível virou negativo carimbado: o produto parou de "
        "tentar por cinco segundos com base numa leitura que nunca aconteceu"
    )


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_gesto_destrutivo_varre_de_verdade(proc_contado) -> None:
    contador = proc_contado({"100": "cosmic-comp"})
    assert slo._steam_launch_cmdline(agora=0.0) is None

    contador.mapa["200"] = REAPER
    assert slo._steam_launch_cmdline(agora=1.0) is None

    slo.invalidar_varredura_de_proc()
    assert slo.steam_game_running() is True, (
        "o caminho que vai FECHAR a Steam aceitou um negativo velho — com um "
        "jogo aberto, esse é o caminho que mata progresso não salvo de quem joga"
    )


def _secao(corpo: str, classe: str) -> str:
    achado = re.search(
        rf'<div class="hef-modo {classe}">\s*<div class="escada"[^>]*>(.*?)</div>',
        corpo, re.S)
    assert achado, f"a seção `{classe}` sumiu do mockup da 01"
    return achado.group(1)


@pytest.mark.usefixtures("_steam_fechada", "_vigia_limpa", "_sem_pendencia")
@pytest.mark.parametrize("publicado", [True, False], ids=["publicada", "desenho"])
def test_os_botoes_de_cada_lado_do_interruptor(publicado: bool) -> None:
    corpo = onde.pagina("01-jogar.html", publicado=publicado).read_text(encoding="utf-8")
    ligado = re.findall(r'data-gesto="(modo-[a-z-]+)"', _secao(corpo, "so-ligado"))
    desligado = _secao(corpo, "so-desligado")
    assert ligado == ["modo-dualsense", "modo-xbox", "modo-navegacao"], ligado
    assert re.findall(r'data-gesto="(modo-[a-z-]+)"', desligado) == [
        "modo-nativo", "modo-steam", "modo-nintendo"]
    classes = re.findall(r'<span class="([^"]+)"[^>]*data-gesto="modo-', desligado)
    assert [c.replace(" on", "") for c in classes] == ["degrau"] * 3, (
        f"os botões do Desligado não têm o estilo dos do Ligado: {classes}")
    assert "fixo" not in desligado and "Modo Nativo" not in desligado


@pytest.mark.usefixtures("_steam_fechada", "_vigia_limpa", "_sem_pendencia")
def test_a_tabela_dos_dois_botoes_do_desligado() -> None:
    assert tuple(aba.o_que_o_chip_faz(aba.CHIP_DO_NATIVO)) == ("native", None, False)
    assert tuple(aba.o_que_o_chip_faz(aba.CHIP_DO_STEAM_INPUT)) == ("native", None, True)


@pytest.mark.usefixtures("_steam_fechada", "_vigia_limpa", "_sem_pendencia")
@pytest.mark.parametrize("jogo_aberto", [False, True], ids=["jogo-fechado", "jogo-aberto"])
def test_o_nativo_tira_a_steam_do_jogo(lar, monkeypatch, jogo_aberto) -> None:
    _ponte_de_pe()
    _a_maquina(monkeypatch, jogo_aberto=jogo_aberto, steam_aberta=False)
    ctx = _ctx(aberto=jogo_aberto, modo="native")
    daemon = DaemonDeMentira(ctx.state, jogo_aberto=jogo_aberto)
    _parar_a_vigia(monkeypatch)
    assert _aceso(ctx) == aba.CHIP_DO_STEAM_INPUT

    _clicar(aba.CHIP_DO_NATIVO, ctx, daemon)

    assert APPID not in ponte.ler_allowlist(), "o «Nativo» deixou o jogo na lista"
    assert _valor(lar, APPID) == ponte.DESLIGADO, (
        f"a Steam fechada e o vdf ficou {_valor(lar, APPID)!r} depois do «Nativo»")
    assert _aceso(ctx) == aba.CHIP_DO_NATIVO
    assert ctx.state["native_mode"] is True


@pytest.mark.usefixtures("_steam_fechada", "_vigia_limpa", "_sem_pendencia")
def test_o_steam_input_do_desligado_nao_liga_o_hefesto(lar, monkeypatch) -> None:
    _a_maquina(monkeypatch, jogo_aberto=False, steam_aberta=False)
    ctx = _ctx(aberto=False, modo="native")
    daemon = DaemonDeMentira(ctx.state)
    _parar_a_vigia(monkeypatch)

    _clicar(aba.CHIP_DO_STEAM_INPUT, ctx, daemon)

    assert ctx.state["native_mode"] is True
    assert ctx.state["gamepad_emulation"]["enabled"] is False
    assert APPID in ponte.ler_allowlist()
    assert _valor(lar, APPID) == ponte.LIGADO
    assert aba.pacote(ctx)["hef-posicao"] == "desligado"
    assert _aceso(ctx) == aba.CHIP_DO_STEAM_INPUT


@pytest.mark.usefixtures("_steam_fechada", "_vigia_limpa", "_sem_pendencia")
def test_no_ligado_a_lista_nao_acende_o_steam_input(lar) -> None:
    _ponte_de_pe()
    fora = aba._estado_da_tela(_ctx(aberto=True).state)
    assert (fora["hef-posicao"], fora["modo-aceso"], fora["steam-input-aceso"]) == (
        "ligado", "dualsense", "")


@pytest.mark.usefixtures("_steam_fechada", "_vigia_limpa", "_sem_pendencia")
def test_o_gerador_le_o_nativo_do_dono() -> None:
    nativo = next(m for m in aba01.DO_DESLIGADO if m["chave"] == aba.CHIP_DO_NATIVO)
    assert nativo["rot"] == aba.ROTULO_DO_NATIVO == aba._rotulo_do_chip(aba.CHIP_DO_NATIVO)


CONTA = "1000"


JANELA = (-1234567890) & 0xFFFFFFFF


LINUX = (-1111111111) & 0xFFFFFFFF


SEM_NUMERO_EXE = '"/jogos/emulador/retro.exe"'


SEM_NUMERO_NOME = "Sem número"


SEM_NUMERO = zlib.crc32((SEM_NUMERO_EXE + SEM_NUMERO_NOME).encode()) | 0x80000000


OPT_OUT = (-1000000007) & 0xFFFFFFFF


def _cs(texto: bytes | str) -> bytes:
    return (texto.encode() if isinstance(texto, str) else texto) + b"\x00"


def _texto(chave: str, valor: bytes | str) -> bytes:
    return b"\x01" + _cs(chave) + _cs(valor)


def _inteiro(chave: str, valor: int) -> bytes:
    return b"\x02" + _cs(chave) + struct.pack("<I", valor)


def _entrada(indice: int, *, appid: int | None, nome: bytes | str, exe: str,
             opcoes: str | None, resto: bytes = b"") -> bytes:
    corpo = b""
    if appid is not None:
        corpo += b"\x02" + _cs("appid") + struct.pack("<I", appid)
    corpo += _texto("AppName", nome) + _texto("Exe", exe) + _texto("StartDir", "/jogos")
    corpo += _texto("icon", "") + _texto("ShortcutPath", "")
    if opcoes is not None:
        corpo += _texto("LaunchOptions", opcoes)
    corpo += _inteiro("IsHidden", 0) + _inteiro("LastPlayTime", 1_700_000_000)
    corpo += b"\x00" + _cs("tags") + _texto("0", "favorito") + b"\x08" + resto
    return b"\x00" + _cs(str(indice)) + corpo + b"\x08"


def _arquivo(*entradas: bytes) -> bytes:
    return b"\x00" + _cs("shortcuts") + b"".join(entradas) + b"\x08\x08"


def _jogos(opcoes_janela: str | None = "", opcoes_linux: str | None = "-fullscreen %command%",
           opcoes_opt_out: str | None = "") -> bytes:
    return _arquivo(
        _entrada(0, appid=JANELA, nome="Jogo do Açaí", exe='"/jogos/gog/jogo.exe"',
                 opcoes=opcoes_janela),
        _entrada(1, appid=LINUX, nome="Emulador Nativo", exe='"/usr/bin/retroarch"',
                 opcoes=opcoes_linux),
        _entrada(2, appid=OPT_OUT, nome=b"Antigo \xe9 fora do utf8", exe='"/jogos/x/velho.EXE"',
                 opcoes=opcoes_opt_out),
    )


@pytest.fixture()
def lar_s6(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "lar"
    casa.mkdir()
    monkeypatch.setenv("HOME", str(casa))
    for nome, rel in (("XDG_CONFIG_HOME", ".config"), ("XDG_CACHE_HOME", ".cache"),
                      ("XDG_DATA_HOME", ".local/share"), ("XDG_STATE_HOME", ".local/state")):
        monkeypatch.setenv(nome, str(casa / rel))
    for modulo in (slo, pp, sentinela):
        monkeypatch.setattr(modulo, "steam_running", lambda: False)
        monkeypatch.setattr(modulo, "steam_game_running", lambda: False)

    def _sem_rede(host: object, *_a: object, **_k: object) -> list[object]:
        raise OSError(f"o teste foi à rede: {host}")

    monkeypatch.setattr(socket, "getaddrinfo", _sem_rede)
    return casa


def _conta(lar_s6: Path, bruto: bytes | None = None) -> tuple[Path, Path]:
    raiz = lar_s6 / ".steam/steam"
    pasta = raiz / "userdata" / CONTA / "config"
    pasta.mkdir(parents=True, exist_ok=True)
    local = pasta / "localconfig.vdf"
    local.write_text(
        '"UserLocalConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n'
        '\t\t\t\t"apps"\n\t\t\t\t{\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n', encoding="utf-8")
    atalho = pasta / "shortcuts.vdf"
    atalho.write_bytes(_jogos() if bruto is None else bruto)
    return local, atalho


def test_o_leitor_traz_numero_sem_sinal_nome_exe_e_opcoes() -> None:
    achados = {a.appid: a for a in atalhos.atalhos_do_bruto(_jogos())}

    assert set(achados) == {str(JANELA), str(LINUX), str(OPT_OUT)}
    assert achados[str(JANELA)].nome == "Jogo do Açaí"
    assert achados[str(JANELA)].exe == '"/jogos/gog/jogo.exe"'
    assert achados[str(LINUX)].opcoes == "-fullscreen %command%"
    assert achados[str(JANELA)].e_do_windows
    assert achados[str(OPT_OUT)].e_do_windows
    assert not achados[str(LINUX)].e_do_windows


def test_a_entrada_sem_o_campo_do_numero_usa_o_que_a_steam_deriva() -> None:
    bruto = _arquivo(_entrada(0, appid=None, nome=SEM_NUMERO_NOME, exe=SEM_NUMERO_EXE, opcoes=""))

    assert [a.appid for a in atalhos.atalhos_do_bruto(bruto)] == [str(SEM_NUMERO)]


def test_o_arquivo_cortado_nao_se_le_e_nunca_levanta_pelo_caminho_do_disco(tmp_path: Path) -> None:
    bruto = _jogos()
    arquivo = tmp_path / "shortcuts.vdf"
    arquivo.write_bytes(bruto[:60])

    with pytest.raises(ValueError):
        atalhos.atalhos_do_bruto(bruto[:60])
    assert atalhos.atalhos_do_arquivo(arquivo) == []
    assert atalhos.atalhos_do_arquivo(tmp_path / "nao-existe.vdf") == []
    with pytest.raises(ValueError, match="shortcuts"):
        atalhos.atalhos_do_bruto(b"\x00outra\x00\x08")


def test_o_catalogo_e_o_nome_do_jogo_trazem_os_jogos_de_fora(lar_s6: Path) -> None:
    _conta(lar_s6)
    _steam_de_verdade(lar_s6)
    _jogo(lar_s6 / ".steam/steam", "9949958", "Um Jogo da Loja")

    jogos = {j.appid: j.nome for j in jogos_locais.jogos_da_biblioteca_steam(lar_s6)}

    assert jogos[str(JANELA)] == "Jogo do Açaí"
    assert jogos[str(LINUX)] == "Emulador Nativo"
    assert jogos["9949958"] == "Um Jogo da Loja"
    assert slo.nome_do_appid(str(JANELA), lar_s6) == "Jogo do Açaí"
    assert slo.rotulo_do_jogo(str(JANELA), lar_s6) == f"Jogo do Açaí (appid {JANELA})"


def test_o_jogo_de_fora_adicionado_depois_entra_na_lista_de_jogos_ja_lida(
        lar_s6: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.profiles import jogo_desinstalado as catalogo

    monkeypatch.setattr(catalogo, "_NOMES_DOS_JOGOS", None)
    _, atalho = _conta(lar_s6)
    atalho.unlink()
    _steam_de_verdade(lar_s6)
    _jogo(lar_s6 / ".steam/steam", "9949958", "Um Jogo da Loja")

    antes = catalogo.nomes_dos_jogos()
    atalho.write_bytes(_jogos())
    depois = catalogo.nomes_dos_jogos()

    assert str(JANELA) not in antes
    assert depois[str(JANELA)] == "Jogo do Açaí"
    assert depois["9949958"] == "Um Jogo da Loja"


def test_o_apply_poe_o_atalho_nas_opcoes_do_jogo_de_fora_e_o_resto_passa_igual(
        lar_s6: Path) -> None:
    local, atalho = _conta(lar_s6)

    res = slo.apply_wrapper_to_all_games(
        home=lar_s6, excluir=[str(OPT_OUT)], vdfs=[local])

    esperado = _jogos(
        opcoes_janela=slo.WRAPPER_LAUNCH,
        opcoes_linux=slo.com_o_atalho("-fullscreen %command%"),
    )
    assert atalho.read_bytes() == esperado
    assert res["errors"] == []
    aplicados = {a["appid"] for a in res["applied"] if a["vdf"] == str(atalho)}
    assert aplicados == {str(JANELA), str(LINUX)}
    assert {"vdf": str(atalho), "appid": str(OPT_OUT), "reason": "opt_out_da_usuaria"} \
        in res["skipped"]
    assert any(p.name.startswith("shortcuts.vdf.bak.hefesto-launch-")
               for p in atalho.parent.iterdir())


def test_o_apply_repetido_nao_escreve_de_novo(lar_s6: Path) -> None:
    local, atalho = _conta(lar_s6)
    slo.apply_wrapper_to_all_games(home=lar_s6, vdfs=[local])
    firmado = atalho.read_bytes()
    copias = sorted(p.name for p in atalho.parent.iterdir())

    res = slo.apply_wrapper_to_all_games(home=lar_s6, vdfs=[local])

    assert atalho.read_bytes() == firmado
    assert sorted(p.name for p in atalho.parent.iterdir()) == copias
    assert res["applied"] == []
    assert {s["reason"] for s in res["skipped"] if s["vdf"] == str(atalho)} == {"ja_tem_wrapper"}


def test_a_entrada_sem_o_campo_das_opcoes_ganha_o_campo_no_fim_do_dicionario(lar_s6: Path) -> None:
    bruto = _arquivo(_entrada(0, appid=JANELA, nome="Sem Campo", exe='"/j/a.exe"', opcoes=None))
    local, atalho = _conta(lar_s6, bruto)

    slo.apply_wrapper_to_all_games(home=lar_s6, vdfs=[local])

    novo = atalho.read_bytes()
    assert [a.opcoes for a in atalhos.atalhos_do_arquivo(atalho)] == [slo.WRAPPER_LAUNCH]
    campo = b"\x01LaunchOptions\x00" + slo.WRAPPER_LAUNCH.encode() + b"\x00"
    assert novo.replace(campo, b"", 1) == bruto


def test_a_steam_aberta_ou_o_jogo_aberto_nao_deixam_escrever_nos_atalhos(
        lar_s6: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    local, atalho = _conta(lar_s6)
    antes = atalho.read_bytes()
    monkeypatch.setattr(slo, "steam_running", lambda: True)

    res = slo.apply_wrapper_to_all_games(home=lar_s6, vdfs=[local])

    assert atalho.read_bytes() == antes
    assert [e["reason"] for e in res["errors"]] == ["steam_aberta"]


def test_tirar_o_atalho_de_um_jogo_de_fora_so_toca_nele(lar_s6: Path) -> None:
    local, atalho = _conta(lar_s6)
    slo.apply_wrapper_to_all_games(home=lar_s6, vdfs=[local])

    res = slo.tirar_o_atalho_dos_jogos([str(LINUX)], home=lar_s6, vdfs=[local])

    assert atalho.read_bytes() == _jogos(opcoes_janela=slo.WRAPPER_LAUNCH,
                                         opcoes_linux="-fullscreen %command%",
                                         opcoes_opt_out=slo.WRAPPER_LAUNCH)
    assert [r["appid"] for r in res["removed"] if r["vdf"] == str(atalho)] == [str(LINUX)]


def test_o_strip_do_desinstalar_devolve_os_jogos_de_fora_como_estavam(lar_s6: Path) -> None:
    local, atalho = _conta(lar_s6)
    original = atalho.read_bytes()
    slo.apply_wrapper_to_all_games(home=lar_s6, vdfs=[local])
    assert atalho.read_bytes() != original

    assert slo.process_atalhos(local) == 3
    assert atalho.read_bytes() == original


def test_o_censo_conta_o_jogo_de_fora_sem_o_atalho_e_depois_com_ele(lar_s6: Path) -> None:
    local, atalho = _conta(lar_s6)
    registro = lar_s6 / "visto.json"

    antes = sentinela.censo_do_wrapper(lar_s6, [local], registro=registro, recusados=[], anotar=False)

    assert {j.appid for j in antes.faltantes} == {str(JANELA), str(LINUX), str(OPT_OUT)}
    assert {j.appid: j.vdf for j in antes.faltantes}[str(JANELA)] == str(atalho)
    assert "Jogo do Açaí" in {j.appid: j.rotulo for j in antes.faltantes}[str(JANELA)]
    assert antes.com_wrapper == []

    slo.apply_wrapper_to_all_games(home=lar_s6, vdfs=[local])
    depois = sentinela.censo_do_wrapper(lar_s6, [local], registro=registro, recusados=[],
                                        anotar=False)

    assert depois.faltantes == []
    assert sorted(depois.com_wrapper) == sorted([str(JANELA), str(LINUX), str(OPT_OUT)])


def test_o_pino_alcanca_o_jogo_de_fora_do_windows_e_deixa_o_nativo(lar_s6: Path) -> None:
    _conta(lar_s6)
    raiz = _steam_de_verdade(lar_s6)
    _pino_na(raiz)
    _jogo(raiz, "9949958")
    vdf = raiz / "config" / "config.vdf"

    assert pp.list_installed_appids(lar_s6) == sorted(
        {"9949958", str(JANELA), str(OPT_OUT)}, key=int)

    conf = {"name": PINO_S6, "url": "https://exemplo.invalido/x.tar.gz", "sha256": "0" * 64}
    pp.lock_proton_for_all_games(conf=conf, home=lar_s6, config_vdf=vdf,
                                 state_path=lar_s6 / "lock.json", todos=True,
                                 compat_dir=raiz / "compatibilitytools.d")

    mapa = pp.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))
    assert mapa.get(str(JANELA)) == PINO_S6
    assert mapa.get(str(OPT_OUT)) == PINO_S6
    assert str(LINUX) not in mapa


def test_com_o_global_no_pino_o_jogo_de_fora_sem_entrada_sai_fora_do_proton_fixado(
        lar_s6: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import impedimentos_da_steam as imp

    _conta(lar_s6)
    raiz = _steam_de_verdade(lar_s6)
    _pino_na(raiz)
    _jogo(raiz, "9949958")
    (raiz / "config" / "config.vdf").write_text(_config_vdf({"0": PINO_S6}), encoding="utf-8")
    conf = lar_s6 / "proton-pin.conf"
    conf.write_text(f"name={PINO_S6}\nurl=https://exemplo.invalido/x.tar.gz\nsha256={'0' * 64}\n",
                    encoding="utf-8")
    monkeypatch.setattr(pp, "default_pin_conf_path", lambda: conf)

    fora = imp._fora_do_proton_fixado(lar_s6)

    assert str(JANELA) in fora
    assert str(OPT_OUT) in fora
    assert "9949958" not in fora
    assert str(LINUX) not in fora


def test_o_strip_pela_linha_de_comando_do_desinstalar_alcanca_os_jogos_de_fora(
        lar_s6: Path) -> None:
    local, atalho = _conta(lar_s6)
    original = atalho.read_bytes()
    slo.apply_wrapper_to_all_games(home=lar_s6, vdfs=[local])
    assert atalho.read_bytes() != original

    assert slo.main(["--strip", "--vdf", str(local)]) == 0
    assert atalho.read_bytes() == original


def test_o_avulso_sem_a_estrutura_do_produto_ainda_poe_o_atalho_no_jogo_de_fora(
        tmp_path: Path) -> None:
    integracoes = Path(slo.__file__).resolve().parent
    entrada = tmp_path / "entrada.vdf"
    entrada.write_bytes(_jogos())
    saida = tmp_path / "saida.vdf"
    codigo = textwrap.dedent(f"""
        import importlib.abc, sys
        class Barra(importlib.abc.MetaPathFinder):
            def find_spec(self, nome, caminho=None, alvo=None):
                if nome.split(".")[0] == "structlog":
                    raise ModuleNotFoundError(nome)
        sys.meta_path.insert(0, Barra())
        sys.path.insert(0, {str(integracoes)!r})
        import steam_launch_options as s
        assert "hefesto_dualsense4unix.daemon.launch_env" not in sys.modules
        novo, aplicados, _ = s.apply_wrapper_atalhos_bruto(open({str(entrada)!r}, "rb").read())
        open({str(saida)!r}, "wb").write(novo)
        print(",".join(aplicados))
    """)

    r = subprocess.run([sys.executable, "-I", "-c", codigo], capture_output=True, text=True,
                       cwd=tmp_path, check=False,
                       env={"HOME": str(tmp_path), "PATH": os.environ.get("PATH", "/usr/bin:/bin")})

    assert r.returncode == 0, r.stderr
    assert set(r.stdout.strip().split(",")) == {str(JANELA), str(LINUX), str(OPT_OUT)}
    primeiro = next(iter(atalhos.atalhos_do_bruto(saida.read_bytes())))
    assert primeiro.opcoes == slo.WRAPPER_LAUNCH


PID_STEAM = "4100"


PID_JOGO = "4200"


PID_FILHO = "4300"


def _processo(raiz: Path, pid: str, *, comm: str, cmdline: str = "", environ: str = "",
              pai: int = 1) -> None:
    pasta = raiz / pid
    pasta.mkdir(parents=True)
    (pasta / "comm").write_text(comm + "\n", encoding="utf-8")
    (pasta / "cmdline").write_bytes(cmdline.replace(" ", "\0").encode() + b"\0")
    (pasta / "environ").write_bytes(environ.replace(" ", "\0").encode() + b"\0")
    (pasta / "status").write_text(f"Uid:\t{os.getuid()}\t{os.getuid()}\n", encoding="utf-8")
    (pasta / "stat").write_text(f"{pid} ({comm}) S {pai} 0 0 0\n", encoding="utf-8")


@pytest.fixture
def raiz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    pasta = tmp_path / "proc"
    pasta.mkdir()
    monkeypatch.setenv("HEFESTO_RAIZ_PROC", str(pasta))
    monkeypatch.setattr(qjl, "RAIZ_PROC", None)
    slo.invalidar_varredura_de_proc()
    return pasta


def _com_a_steam(raiz: Path) -> None:
    _processo(
        raiz, PID_STEAM, comm="steam",
        cmdline="/home/x/.steam/ubuntu12_32/steam -silent",
        environ=f"HOME={os.environ['HOME']}",
    )


def _com_o_jogo(raiz: Path) -> None:
    _processo(
        raiz, PID_JOGO, comm="game",
        cmdline="/x/reaper SteamLaunch AppId=4242 -- /x/game",
        environ="STEAM_COMPAT_DATA_PATH=/compat/4242",
    )


def test_a_steam_da_raiz_de_mentira_e_a_que_as_perguntas_veem(raiz: Path) -> None:
    assert slo.processos_da_steam() == []
    assert slo.steam_de_pe() is False
    _com_a_steam(raiz)

    achados = slo.processos_da_steam()
    assert [(x.pid, x.papel) for x in achados] == [(int(PID_STEAM), "cliente")]
    assert slo.steam_de_pe() is True
    assert slo.steam_running() is True
    assert [x.pid for x in slo.steam_deste_lar()] == [int(PID_STEAM)]
    assert slo.e_deste_lar(int(PID_STEAM)) is True


def test_o_fechar_da_steam_sinaliza_a_steam_da_raiz(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _com_a_steam(raiz)
    monkeypatch.setattr(shutil, "which", lambda *_a, **_k: None)
    tiros: list[tuple[int, int]] = []

    fechou = slo.stop_steam(dormir=lambda _s: None, sinalizar=lambda p, s: tiros.append((p, s)))

    assert fechou is False
    assert tiros == [(int(PID_STEAM), signal.SIGTERM), (int(PID_STEAM), signal.SIGKILL)]


def _espiar_o_proc_da_maquina(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    lidos: list[str] = []

    def anotando(original: Callable[..., Any]) -> Callable[..., Any]:
        def espiado(caminho: Any = ".", *args: Any, **kwargs: Any) -> Any:
            if isinstance(caminho, (str, os.PathLike)):
                texto = os.fspath(caminho)
                if isinstance(texto, str) and (texto == "/proc" or texto.startswith("/proc/")):
                    lidos.append(texto)
            return original(caminho, *args, **kwargs)

        return espiado

    monkeypatch.setattr(os, "listdir", anotando(os.listdir))
    monkeypatch.setattr(os, "scandir", anotando(os.scandir))
    monkeypatch.setattr(io, "open", anotando(io.open))
    monkeypatch.setattr(builtins, "open", anotando(builtins.open))
    return lidos


def test_a_raiz_vazia_nao_ve_a_steam_nem_o_jogo_de_quem_roda(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lidos = _espiar_o_proc_da_maquina(monkeypatch)

    assert slo.processos_da_steam() == []
    assert slo.steam_de_pe() is False
    assert slo.steam_deste_lar() == []
    assert slo.e_deste_lar(os.getpid()) is False
    assert slo.appids_de_jogo_vivos() == set()
    assert slo.stop_steam(dormir=lambda _s: None, sinalizar=lambda _p, _s: None) is True
    assert qjl.pids_de_jogo() == set()
    assert qjl.descendentes([1]) == []
    assert qjl.seguradores({1: str(raiz / "event0")}) == []
    assert qjl.por_que_conta(
        "jogo", "jogo", pid=os.getpid(), meu_pid=0, compositores=set
    ) == (True, "aplicativo aberto que lê o controle")
    assert qjl.ha_jogo_aberto(raiz_sys=str(raiz), raiz_dev=str(raiz)) is False
    assert lidos == [], sorted(set(lidos))


def test_o_jogo_da_raiz_de_mentira_e_o_que_a_pergunta_ve(raiz: Path) -> None:
    _com_o_jogo(raiz)

    assert slo.appids_de_jogo_vivos() == {4242}
    assert qjl.pids_de_jogo() == {int(PID_JOGO)}
    assert qjl.ha_jogo_aberto(raiz_sys=str(raiz), raiz_dev=str(raiz)) is True


def test_os_descendentes_se_contam_pela_raiz_de_mentira(raiz: Path) -> None:
    _com_o_jogo(raiz)
    _processo(raiz, PID_FILHO, comm="filho", pai=int(PID_JOGO))

    assert qjl.descendentes([int(PID_JOGO)]) == [int(PID_FILHO)]


def test_a_raiz_dada_a_mao_vale_mais_que_a_do_ambiente(raiz: Path, tmp_path: Path) -> None:
    _com_a_steam(raiz)
    outra = tmp_path / "outra"
    outra.mkdir()

    assert slo.steam_de_pe(outra) is False
    assert slo.processos_da_steam(outra) == []
    assert qjl.pids_de_jogo(outra) == set()
    assert slo.steam_de_pe() is True


def test_a_pergunta_do_jogo_aberto_nao_le_de_novo_o_ambiente_de_quem_ja_leu(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(qjl, "_LIDOS_POR_PROGRAMA", {})
    for n in range(40):
        _processo(raiz, str(5000 + n), comm="bash", environ=" ".join(f"V{i}=x" for i in range(30)))
        (raiz / str(5000 + n) / "exe").symlink_to("/usr/bin/bash")
    _com_o_jogo(raiz)
    lidos: list[str] = []
    bruto = qjl._bruto

    def contar(caminho: str) -> bytes:
        if caminho.endswith("environ"):
            lidos.append(caminho)
        return bruto(caminho)

    monkeypatch.setattr(qjl, "_bruto", contar)
    assert qjl.ha_jogo_aberto(raiz_sys=str(raiz), raiz_dev=str(raiz)) is True
    assert len(lidos) >= 41
    lidos.clear()
    assert qjl.ha_jogo_aberto(raiz_sys=str(raiz), raiz_dev=str(raiz)) is True
    assert qjl.pids_de_jogo() == {int(PID_JOGO)}
    assert all(f"/{PID_JOGO}/" in c for c in lidos), sorted(set(lidos))
    shutil.rmtree(raiz / PID_JOGO)
    (raiz / "5001" / "exe").unlink()
    (raiz / "5001" / "exe").symlink_to("/x/game")
    (raiz / "5001" / "environ").write_bytes(b"SteamGameId=4242\0")
    lidos.clear()
    assert qjl.pids_de_jogo() == set()
    assert qjl.ha_jogo_aberto(raiz_sys=str(raiz), raiz_dev=str(raiz)) is True
    assert [c for c in lidos if "/5001/" not in c] == []


def test_com_o_jogo_assinado_a_pergunta_nao_varre_os_descritores_de_todos(
    raiz: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(qjl, "_LIDOS_POR_PROGRAMA", {})
    hid = tmp_path / "sys/class/hidraw/hidraw7/device"
    hid.mkdir(parents=True)
    (hid / "uevent").write_text("HID_PHYS=hefesto-vpad-1\nHID_UNIQ=02:fe:00:00:00:01\n")
    (tmp_path / "dev").mkdir()
    (tmp_path / "dev/hidraw7").write_bytes(b"")
    _processo(raiz, "5000", comm="retroarch", cmdline="/usr/bin/retroarch -L snes9x")
    (raiz / "5000/cgroup").write_text("0::/user.slice/app.slice/app-r-1.scope\n")
    (raiz / "5000/fd").mkdir()
    (raiz / "5000/fd/3").symlink_to(tmp_path / "dev/hidraw7")
    varridas: list[str] = []
    varrer = qjl._varrer

    def contar(alvos: dict[int, str], raiz_proc: str, todos: bool) -> Any:
        varridas.append(raiz_proc)
        return varrer(alvos, raiz_proc, todos)

    monkeypatch.setattr(qjl, "_varrer", contar)
    raizes = {"raiz_proc": str(raiz), "raiz_sys": str(tmp_path / "sys"),
              "raiz_dev": str(tmp_path / "dev")}
    assert qjl.ha_jogo_aberto(**raizes) is True
    assert varridas == [str(raiz)]
    _com_o_jogo(raiz)
    varridas.clear()
    assert qjl.ha_jogo_aberto(**raizes) is True
    assert varridas == []


def _com_descritor(raiz: Path, pid: str, alvo: Path, *, comm: str = "bash") -> None:
    _processo(raiz, pid, comm=comm)
    (raiz / pid / "fd").mkdir()
    (raiz / pid / "fd" / "3").symlink_to(alvo)


def _relogio_de_um_segundo_por_leitura(monkeypatch: pytest.MonkeyPatch) -> None:
    agora = [0.0]

    def relogio() -> float:
        agora[0] += 1.0
        return agora[0]

    monkeypatch.setattr(qjl, "time", SimpleNamespace(monotonic=relogio))
    monkeypatch.setattr(qjl, "ORCAMENTO_DA_VARREDURA_S", 2.5)
    monkeypatch.setattr(qjl, "_descritores_dos_nos", lambda *_a: None)


def test_a_varredura_que_estoura_o_prazo_diz_onde_parou_e_retoma_dali(
    raiz: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no = tmp_path / "hidraw9"
    no.write_text("", encoding="utf-8")
    for pid in ("10", "20", "30", "40"):
        _com_descritor(raiz, pid, no)
    alvos = {no.stat().st_ino: str(no)}
    _relogio_de_um_segundo_por_leitura(monkeypatch)
    parou: list[int] = []
    primeira, inteira = qjl._varrer(alvos, str(raiz), True, 0, parou)
    assert ([s.pid for s in primeira], inteira, parou) == ([10, 20], False, [30])
    segunda, inteira = qjl._varrer(alvos, str(raiz), True, parou[0], [])
    assert ([s.pid for s in segunda], inteira) == ([30, 40], True)


@pytest.mark.parametrize("find", ["o do PC", "nenhum", "um que não entende a pergunta"])
def test_a_varredura_nao_le_um_a_um_os_descritores_do_jogo(
    raiz: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, find: str
) -> None:
    no = tmp_path / "hidraw9"
    no.write_text("", encoding="utf-8")
    _com_descritor(raiz, "20", tmp_path / "hidraw90", comm="outro")
    _com_descritor(raiz, "30", no, comm="winedevice.exe")
    for n in range(4, 304):
        (raiz / "30" / "fd" / str(n)).symlink_to("anon_inode:[eventfd]")
    surdo = tmp_path / "find"
    surdo.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    surdo.chmod(0o755)
    onde_mora = {"o do PC": shutil.which("find"), "nenhum": None}.get(find, str(surdo))
    monkeypatch.setattr(qjl.shutil, "which", lambda _nome: onde_mora)
    lidos: list[str] = []
    ler = qjl._alvo_do_link
    monkeypatch.setattr(qjl, "_alvo_do_link", lambda link: lidos.append(link) or ler(link))
    achados, inteira = qjl._varrer({no.stat().st_ino: str(no)}, str(raiz), True)
    assert ([(s.pid, s.nome, s.no) for s in achados], inteira) == ([(30, "winedevice.exe", str(no))], True)
    assert len(lidos) == (1 if find == "o do PC" else 302)


class _VigiaQuieto:
    def mexeram(self, alvos: dict[int, str]) -> bool:
        return False


def test_quem_segura_os_pads_completa_a_resposta_na_pergunta_seguinte(
    raiz: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no = tmp_path / "hidraw9"
    no.write_text("", encoding="utf-8")
    outro = tmp_path / "arquivo"
    outro.write_text("", encoding="utf-8")
    for pid in ("10", "20", "30"):
        _com_descritor(raiz, pid, outro)
    _com_descritor(raiz, "40", no, comm="jogo.exe")
    pads = {"p1": SimpleNamespace(mac="02:fe:00:00:00:01", name="pad")}
    opcoes = {
        "raiz_proc": str(raiz),
        "resolver": lambda uniq, **_k: {"hidraw": str(no), "hidraw_ino": no.stat().st_ino},
        "raiz_dev": str(tmp_path),
        "meu_pid": 1,
    }
    _relogio_de_um_segundo_por_leitura(monkeypatch)
    ditos: list[dict[str, int]] = []
    monkeypatch.setattr(qsp, "_diz_quem_aprovou",
                        lambda achados, *_a: ditos.append({d: s.pid for d, s in achados.items()}))
    quem = qsp.QuemSeguraOsPads(vigia=_VigiaQuieto())
    assert quem(pads, **opcoes) == {}
    assert ditos == []
    resposta = quem(pads, **opcoes)
    assert {dono: s.pid for dono, s in resposta.items()} == {"p1": 40}
    assert quem(pads, **opcoes) == resposta
    assert ditos == [{"p1": 40}]


def test_a_memoria_dos_pads_soma_os_pedacos_e_so_fecha_no_ultimo(
    raiz: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no = tmp_path / "hidraw9"
    no.write_text("", encoding="utf-8")
    for pid in ("10", "20", "30", "40"):
        _com_descritor(raiz, pid, no)
    alvos = {no.stat().st_ino: str(no)}
    _relogio_de_um_segundo_por_leitura(monkeypatch)
    memoria = qjl._MemoriaDosPads()
    monkeypatch.setattr(memoria, "_mexeram", lambda _alvos: False)
    achados, inteira = memoria.varrer(alvos, str(raiz))
    assert ([s.pid for s in achados], inteira) == ([10, 20], False)
    achados, inteira = memoria.varrer(alvos, str(raiz))
    assert ([s.pid for s in achados], inteira) == ([10, 20, 30, 40], True)
    assert memoria.varrer(alvos, str(raiz)) == (achados, True)


RAIZES = (".steam/steam", ".local/share/Steam", ".var/app/com.valvesoftware.Steam/.steam/steam")


GE = "GE-Proton11-12-x86_64"


APPID_s8 = "9900040"


def _casa(home: Path, raiz: str, *, buildid: str | None) -> cf.Ambiente:
    steam = home / raiz
    pasta = steam / "compatibilitytools.d" / GE
    pasta.mkdir(parents=True)
    (pasta / "toolmanifest.vdf").write_text(
        f'"manifest"\n{{\n  "commandline" "/proton %verb%"\n  "require_tool_appid" "{APPID_s8}"\n}}\n',
        encoding="utf-8",
    )
    (steam / "steamapps").mkdir()
    if buildid is not None:
        (steam / "steamapps" / f"appmanifest_{APPID_s8}.acf").write_text(
            f'"AppState"\n{{\n\t"appid"\t\t"{APPID_s8}"\n\t"buildid"\t\t"{buildid}"\n}}\n',
            encoding="utf-8",
        )
    return cf.Ambiente(home=home, env={})


def _recibo(monkeypatch: pytest.MonkeyPatch, runtime: str, veredito: str = "passou") -> None:
    linha = {"versão": GE, "veredito": veredito, "runtime": runtime}
    monkeypatch.setattr(cf, "_o_recibo_do_proton", lambda: [linha])


def _linha(amb: cf.Ambiente) -> tuple[str, str]:
    contrato = next(c for c in cf.CONTRATOS if c.id == "runtime-do-proton")
    ((tag, mensagem),) = cf.linhas_do_doctor(amb, [contrato])
    return tag, mensagem


@pytest.mark.parametrize("raiz", RAIZES)
def test_o_buildid_igual_ao_recibo_cala(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raiz: str
) -> None:
    _recibo(monkeypatch, "26116036")
    assert _linha(_casa(tmp_path, raiz, buildid="26116036"))[0] == "[ OK ]"


@pytest.mark.parametrize("raiz", RAIZES)
def test_o_buildid_diferente_avisa_com_os_dois_numeros(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raiz: str
) -> None:
    _recibo(monkeypatch, "26116036")
    tag, mensagem = _linha(_casa(tmp_path, raiz, buildid="26300001"))
    assert tag == "[WARN]", mensagem
    assert "o runtime da Steam mudou depois da prova do Proton fixado" in mensagem
    assert "26116036" in mensagem and "26300001" in mensagem


@pytest.mark.parametrize("raiz", RAIZES)
def test_sem_o_manifesto_do_runtime_e_ausente(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raiz: str
) -> None:
    _recibo(monkeypatch, "26116036")
    tag, mensagem = _linha(_casa(tmp_path, raiz, buildid=None))
    assert tag == "[INFO]" and "biblioteca nenhuma" in mensagem, mensagem


def test_a_linha_que_nao_passou_nao_e_prova(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _recibo(monkeypatch, "26116036", veredito="não medida")
    tag, mensagem = _linha(_casa(tmp_path, RAIZES[0], buildid="26300001"))
    assert tag == "[INFO]" and "não tem a rodada" in mensagem, mensagem


def test_sem_steam_e_informacao(tmp_path: Path) -> None:
    assert _linha(cf.Ambiente(home=tmp_path / "ninguem", env={}))[0] == "[INFO]"


def test_o_recibo_vem_do_dono() -> None:
    linhas = cf._o_recibo_do_proton()
    assert linhas and all("runtime" in linha for linha in linhas)


VERSAO = "4.0.20261021.265997"


def _com_a_versao_instalada(home: Path, raiz: str, versao: str) -> None:
    steam = home / raiz
    acf = steam / "steamapps" / f"appmanifest_{APPID_s8}.acf"
    acf.write_text(
        f'"AppState"\n{{\n\t"appid"\t\t"{APPID_s8}"\n\t"installdir"\t\t"SteamLinuxRuntime_4"\n'
        '\t"buildid"\t\t"26116036"\n}\n',
        encoding="utf-8",
    )
    pasta = steam / "steamapps" / "common" / "SteamLinuxRuntime_4"
    pasta.mkdir(parents=True)
    (pasta / "VERSIONS.txt").write_text(
        f"#Name\tVersion\ndepot\t{versao}\t\t\t# Overall version number\n",
        encoding="utf-8",
    )


@pytest.mark.parametrize("raiz", RAIZES)
def test_a_versao_da_imagem_no_recibo_cala_quando_o_runtime_instalado_e_a_mesma(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raiz: str
) -> None:
    _recibo(monkeypatch, VERSAO)
    amb = _casa(tmp_path, raiz, buildid="26116036")
    _com_a_versao_instalada(tmp_path, raiz, VERSAO)
    assert _linha(amb)[0] == "[ OK ]"


@pytest.mark.parametrize("raiz", RAIZES)
def test_a_versao_da_imagem_diferente_da_instalada_avisa_com_as_duas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raiz: str
) -> None:
    _recibo(monkeypatch, VERSAO)
    amb = _casa(tmp_path, raiz, buildid="26116036")
    _com_a_versao_instalada(tmp_path, raiz, "4.0.20261110.268882")
    tag, mensagem = _linha(amb)
    assert tag == "[WARN]", mensagem
    assert VERSAO in mensagem and "4.0.20261110.268882" in mensagem


def test_o_recibo_com_buildid_de_steam_continua_a_valer_com_o_versions_instalado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _recibo(monkeypatch, "26116036")
    amb = _casa(tmp_path, RAIZES[0], buildid="26116036")
    _com_a_versao_instalada(tmp_path, RAIZES[0], VERSAO)
    assert _linha(amb)[0] == "[ OK ]"


_ANTES = b'\t"SteamController_PSSupport"\t\t"0"'


_COM_BYTE = b'\t"Apelido"\t\t"caf\xe9"\n' + _ANTES


@pytest.fixture()
def lar_s9(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    casa = _montar_lar(tmp_path)
    assert casa["home"].resolve() != Path.home().resolve()
    bruto = casa["vdf"].read_bytes()
    assert _ANTES in bruto
    casa["vdf"].write_bytes(bruto.replace(_ANTES, _COM_BYTE))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(casa["home"] / ".config"))
    monkeypatch.setattr(ponte, "steam_running", lambda: False)
    monkeypatch.setattr(ponte, "steam_game_running", lambda: False)
    return casa


def _byte_igual(antes: bytes, depois: bytes) -> None:
    assert b'"caf\xe9"' in depois, "o byte 0xe9 não saiu igual ao que entrou"
    assert depois.count(b"\xe9") == antes.count(b"\xe9") == 1
    assert b"\xef\xbf\xbd" not in depois


def test_o_ligar_passa_o_byte_igual(lar_s9: dict[str, Path]) -> None:
    antes = lar_s9["vdf"].read_bytes()
    status, _, detalhe = ponte.garantir_ponte(lar_s9["home"])
    assert status == ponte.PONTE_LIGADA, detalhe
    depois = lar_s9["vdf"].read_bytes()
    assert depois != antes
    _byte_igual(antes, depois)


def test_o_desligar_fora_da_lista_passa_o_byte_igual(lar_s9: dict[str, Path]) -> None:
    antes = lar_s9["vdf"].read_bytes()
    status, detalhe = ponte.garantir_fora_da_lista_desligado(lar_s9["home"])
    assert status == ponte.PONTE_DESLIGADA, detalhe
    depois = lar_s9["vdf"].read_bytes()
    assert depois != antes
    _byte_igual(antes, depois)


def test_gravar_vdf_continua_passando_o_byte_igual(lar_s9: dict[str, Path], tmp_path: Path) -> None:
    origem = tmp_path / "novo.vdf"
    origem.write_bytes(lar_s9["vdf"].read_bytes())
    ponte.gravar_vdf(lar_s9["vdf"], origem)
    assert lar_s9["vdf"].read_bytes() == origem.read_bytes()


_RAIZ = Path(__file__).resolve().parents[2]


_INTEGRACOES = _RAIZ / "src" / "hefesto_dualsense4unix" / "integrations"


_CGROUP_DO_DAEMON = (
    "/user.slice/user-1000.slice/user@1000.service/app.slice/"
    "hefesto-dualsense4unix.service"
)


_CGROUP_DO_PAINEL = (
    "/user.slice/user-1000.slice/user@1000.service/app.slice/"
    "app-cosmic-com.system76.CosmicAppList-2665262.scope"
)


_DENTRO_DO_SERVICO = fds.Contexto(
    gerenciador=True,
    herdaria="dentro do serviço hefesto-dualsense4unix.service",
    oom_do_gerenciador=100,
)


class _Executar:
    def __init__(self, *codigos: int, erro: str = "") -> None:
        self.codigos = list(codigos) or [0]
        self.erro = erro
        self.chamadas: list[list[str]] = []

    def __call__(
        self, cmd: Sequence[str], env: Mapping[str, str]
    ) -> subprocess.CompletedProcess[str]:
        self.chamadas.append(list(cmd))
        rc = self.codigos.pop(0) if len(self.codigos) > 1 else self.codigos[0]
        return subprocess.CompletedProcess(cmd, rc, stdout="", stderr=self.erro)


def _popen_proibido(*_a: Any, **_k: Any) -> object:
    raise AssertionError("a Steam nasceu por Popen de dentro do serviço")


def _a_steam_pelo_gerenciador(
    monkeypatch: pytest.MonkeyPatch, executar: _Executar, *, de_pe_antes: bool = False
) -> None:
    monkeypatch.setattr(slo.shutil, "which", lambda n: f"/usr/bin/{n}")
    monkeypatch.setattr(slo, "processos_da_steam", lambda *a, **k: [])
    monkeypatch.setattr(slo, "steam_running", lambda: de_pe_antes or bool(executar.chamadas))
    monkeypatch.setattr(slo.subprocess, "Popen", _popen_proibido)
    monkeypatch.setattr(fds, "contexto_atual", lambda **_k: _DENTRO_DO_SERVICO)
    monkeypatch.setattr(fds, "_executar_de_verdade", executar)


def _depois_do_traco(cmd: list[str]) -> list[str]:
    return cmd[cmd.index("--") + 1 :]


class TestADoDaemonNasceFora:
    @pytest.mark.parametrize("de_pe_antes", [False, True], ids=["fechada", "de_pe"])
    def test_a_steam_do_botao_ps_nasce_numa_unidade(
        self, de_pe_antes: bool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        executar = _Executar(0)
        _a_steam_pelo_gerenciador(monkeypatch, executar, de_pe_antes=de_pe_antes)
        assert steam_launcher.open_or_focus_steam() is True
        assert len(executar.chamadas) == 1
        cmd = executar.chamadas[0]
        assert cmd[:2] == ["systemd-run", "--user"]
        assert "--scope" not in cmd, "um scope é filho do daemon e herda nice e oom"
        assert "--property=Type=exec" in cmd
        assert "--property=ExitType=cgroup" in cmd
        assert "--property=OOMScoreAdjust=100" in cmd
        assert "--property=StandardOutput=null" in cmd
        assert "--property=StandardError=null" in cmd
        assert _depois_do_traco(cmd) == ["steam"]
        unidade = next(a for a in cmd if a.startswith("--unit="))
        assert unidade.startswith("--unit=app-hefesto-steam-")
        assert unidade.endswith(".service")

    def test_o_comando_proprio_do_ps_nasce_fora(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        chamadas: list[dict[str, Any]] = []

        def _abrir(argv: Sequence[str], **kwargs: Any) -> fds.Abertura:
            chamadas.append({"argv": list(argv), **kwargs})
            return fds.Abertura(caminho="unidade", motivo="teste", unidade="u")

        monkeypatch.setattr(fds, "abrir", _abrir)
        monkeypatch.setenv("VIRTUAL_ENV", "/tmp/venv-de-mentira")
        daemon = SimpleNamespace(
            config=SimpleNamespace(
                ps_button_action="custom", ps_button_command=["meu-programa", "--x"]
            ),
            _emulation_suppressed=False,
            store=SimpleNamespace(native_mode_active=False),
            _keyboard_device=None,
        )
        gesto = hotkey.build_ps_solo_callback(daemon)
        gesto()
        assert gesto.esperar(5.0)
        assert [c["argv"] for c in chamadas] == [["meu-programa", "--x"]]
        assert "VIRTUAL_ENV" not in chamadas[0]["env"]

    def test_o_servico_do_daemon_herda_e_o_painel_nao(self) -> None:
        assert fds.motivo_de_herdar(
            cgroup=_CGROUP_DO_DAEMON, nice=5, oom=200, oom_do_gerenciador=100
        ) == "dentro do serviço hefesto-dualsense4unix.service"
        assert fds.motivo_de_herdar(
            cgroup=_CGROUP_DO_PAINEL, nice=0, oom=0, oom_do_gerenciador=100
        ) is None
        assert fds.motivo_de_herdar(
            cgroup=_CGROUP_DO_PAINEL, nice=5, oom=0, oom_do_gerenciador=100
        ) == "nice 5"
        assert fds.motivo_de_herdar(
            cgroup=_CGROUP_DO_PAINEL, nice=0, oom=200, oom_do_gerenciador=100
        ) == "oom_score_adj 200"

    def test_o_contexto_le_o_proc_e_o_piso_do_gerenciador(self, tmp_path: Path) -> None:
        proc = tmp_path / "proc"
        (proc / "self").mkdir(parents=True)
        (proc / "self" / "cgroup").write_text(f"0::{_CGROUP_DO_DAEMON}\n")
        campos = ["S", "1"] + ["0"] * 13 + ["25", "5"] + ["0"] * 30
        (proc / "self" / "stat").write_text("4242 (python) " + " ".join(campos) + "\n")
        (proc / "self" / "oom_score_adj").write_text("200\n")
        (proc / "1703").mkdir()
        (proc / "1703" / "oom_score_adj").write_text("100\n")
        runtime = tmp_path / "run"
        (runtime / "systemd").mkdir(parents=True)
        (runtime / "systemd" / "private").write_text("")
        env = {"MANAGERPID": "1703", "XDG_RUNTIME_DIR": str(runtime)}

        ctx = fds.contexto_atual(environ=env, raiz_proc=str(proc))
        assert ctx.herdaria == "dentro do serviço hefesto-dualsense4unix.service"
        assert ctx.oom_do_gerenciador == 100

        cg = tmp_path / "cgroup" / "user.slice" / "user-1000.slice" / "user@1000.service"
        (cg / "init.scope").mkdir(parents=True)
        (cg / "init.scope" / "cgroup.procs").write_text("1703\n1755\n")
        assert fds.oom_do_gerenciador(
            cgroup=_CGROUP_DO_PAINEL,
            environ={},
            raiz_proc=str(proc),
            raiz_cgroup=str(tmp_path / "cgroup"),
        ) == 100


def _ambiente_do_filho(cmd: list[str], do_gerenciador: Mapping[str, str]) -> dict[str, str]:
    env = dict(do_gerenciador)
    env["INVOCATION_ID"] = "da-unidade-nova"
    for arg in cmd[: cmd.index("--")]:
        if arg.startswith("--setenv="):
            nome, _, valor = arg.removeprefix("--setenv=").partition("=")
            env[nome] = valor
    for arg in cmd:
        if arg.startswith("--property=UnsetEnvironment="):
            for nome in arg.split("=", 2)[2].split():
                env.pop(nome, None)
    return env


class TestOAmbienteChegaAoFilho:
    @pytest.fixture()
    def daemon_sujo(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, str]:
        venv = tmp_path / "venv"
        sujo = {
            "VIRTUAL_ENV": str(venv),
            "CONDA_PREFIX": str(tmp_path / "conda"),
            "PYTHONPATH": "/algum/src",
            "PATH": f"{venv}/bin:/usr/local/bin:/usr/bin:/usr/games",
            "INVOCATION_ID": "do-daemon",
            "JOURNAL_STREAM": "10:30588975",
            "MANAGERPID": "1703",
            "SYSTEMD_EXEC_PID": "2491964",
            "MEMORY_PRESSURE_WATCH": "/sys/fs/cgroup/do/daemon/memory.pressure",
            "WAYLAND_DISPLAY": "wayland-1",
            "DISPLAY": ":0",
            "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/1000/bus",
            "XDG_RUNTIME_DIR": "/run/user/1000",
            "COM_DOLAR": "a$b",
        }
        for nome, valor in sujo.items():
            monkeypatch.setenv(nome, valor)
        return sujo

    def test_o_filho_recebe_o_ambiente_limpo_e_nada_da_unidade_do_daemon(
        self, daemon_sujo: dict[str, str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        executar = _Executar(0)
        _a_steam_pelo_gerenciador(monkeypatch, executar)
        assert steam_launcher.open_or_focus_steam() is True
        cmd = executar.chamadas[0]
        do_gerenciador = {"VIRTUAL_ENV": "/venv/do/gerenciador", "LANG": "C.UTF-8"}
        filho = _ambiente_do_filho(cmd, do_gerenciador)

        esperado = adj.ambiente_limpo(daemon_sujo)
        for nome in fds.VARIAVEIS_DA_UNIDADE:
            esperado.pop(nome, None)
        for nome, valor in esperado.items():
            assert filho.get(nome) == valor, f"{nome} não chegou ao filho como o dono o limpou"
        for nome in adj.VARIAVEIS_DO_INTERPRETADOR:
            assert nome not in filho, f"{nome} atravessou para a Steam"
        assert f"{daemon_sujo['VIRTUAL_ENV']}/bin" not in filho["PATH"].split(":")
        assert filho["INVOCATION_ID"] == "da-unidade-nova"
        assert "JOURNAL_STREAM" not in filho
        assert "MEMORY_PRESSURE_WATCH" not in filho
        assert filho["COM_DOLAR"] == "a$b"

    def test_variavel_que_o_systemd_run_recusaria_fica_de_fora(self) -> None:
        mantidas, fora = fds.ambiente_da_unidade(
            {
                "BASH_FUNC_x%%": "() { :; }",
                "COM_QUEBRA": "a\nb",
                "SURROGATE": "a\udcffb",
                "TAB_PODE": "a\tb",
                "PATH": "/usr/bin",
            }
        )
        assert mantidas == {"TAB_PODE": "a\tb", "PATH": "/usr/bin"}
        assert fora == ("BASH_FUNC_x%%", "COM_QUEBRA", "SURROGATE")

    def test_o_dolar_do_comando_nao_vira_variavel(self) -> None:
        cmd = fds.argv_da_unidade(
            ["prog", "a$b", "${HOME}"], {}, unidade="u.service", forma="ExitType=cgroup", oom=None
        )
        assert _depois_do_traco(cmd) == ["prog", "a$$b", "$${HOME}"]
        assert not any(a.startswith("--property=OOMScoreAdjust") for a in cmd)

    def test_a_pasta_de_trabalho_vem_so_de_quem_a_passa(self, tmp_path: Path) -> None:
        sem = fds.argv_da_unidade(["prog"], {}, unidade="u.service", forma="ExitType=cgroup",
                                  oom=None)
        com = fds.argv_da_unidade(["prog"], {}, unidade="u.service", forma="ExitType=cgroup",
                                  oom=None, pasta_de_trabalho=tmp_path)
        assert not any(a.startswith("--working-directory") for a in sem)
        assert [a for a in com if a not in sem] == [f"--working-directory={tmp_path}"]


class _Popen:
    def __init__(self) -> None:
        self.chamadas: list[dict[str, Any]] = []

    def __call__(self, cmd: list[str], **kwargs: Any) -> object:
        self.chamadas.append({"cmd": list(cmd), **kwargs})
        return object()


class TestOPopenDeSempre:
    def test_sem_systemd_de_usuario(self) -> None:
        popen = _Popen()
        ctx = fds.Contexto(gerenciador=False, herdaria="dentro do serviço x.service",
                           oom_do_gerenciador=None)
        ab = fds.abrir(["steam"], env={"PATH": "/usr/bin"}, contexto=ctx,
                       executar=_Executar(0), popen=popen)
        assert ab.caminho == "popen"
        assert popen.chamadas[0]["cmd"] == ["steam"]
        assert popen.chamadas[0]["start_new_session"] is True
        assert popen.chamadas[0]["env"] == {"PATH": "/usr/bin"}

    def test_quem_chama_ja_e_da_pessoa(self) -> None:
        popen = _Popen()
        executar = _Executar(0)
        ctx = fds.Contexto(gerenciador=True, herdaria=None, oom_do_gerenciador=100)
        assert fds.abrir(["steam"], env={}, contexto=ctx, executar=executar,
                         popen=popen).caminho == "popen"
        assert executar.chamadas == []

    def test_systemd_antigo_cai_no_killmode_process(self) -> None:
        executar = _Executar(1, 0, erro="Unknown assignment: ExitType=cgroup")
        ab = fds.abrir(["steam"], env={}, contexto=_DENTRO_DO_SERVICO,
                       executar=executar, popen=_popen_proibido)
        assert ab.caminho == "unidade"
        assert "--property=ExitType=cgroup" in executar.chamadas[0]
        assert "--property=KillMode=process" in executar.chamadas[1]
        assert "Unknown assignment" in ab.tentativas[0]

    def test_o_systemd_run_que_recusa_as_duas_cai_no_popen(self) -> None:
        popen = _Popen()
        ab = fds.abrir(["steam"], env={}, contexto=_DENTRO_DO_SERVICO,
                       executar=_Executar(1, erro="Failed to connect to bus"), popen=popen)
        assert ab.caminho == "popen"
        assert len(ab.tentativas) == 2
        assert popen.chamadas[0]["cmd"] == ["steam"]

    def test_sem_resposta_nao_abre_duas_vezes(self) -> None:
        def _pendurado(cmd: Sequence[str], _env: Mapping[str, str]) -> Any:
            raise subprocess.TimeoutExpired(list(cmd), fds.ESPERA_DO_SYSTEMD_RUN_S)

        ab = fds.abrir(["steam"], env={}, contexto=_DENTRO_DO_SERVICO,
                       executar=_pendurado, popen=_popen_proibido)
        assert ab.caminho == "unidade"
        assert ab.unidade is not None

    def test_o_systemd_run_de_verdade_espera_o_teto_do_dono(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        esperas: dict[str, float] = {}

        def _run(cmd: Sequence[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            esperas[cmd[0]] = kwargs["timeout"]
            return subprocess.CompletedProcess(list(cmd), 0, stdout="", stderr="")

        monkeypatch.setattr(fds.subprocess, "run", _run)
        monkeypatch.setattr(fds, "_a_suite_esta_rodando", lambda: False)
        fds._executar_de_verdade(["systemd-run", "--user", "--", "steam"], {})
        assert esperas["systemd-run"] == fds.ESPERA_DO_SYSTEMD_RUN_S

    def test_o_programa_numa_str_nao_se_parte_em_letras(self) -> None:
        executar = _Executar(0)
        fds.abrir("steam", env={}, contexto=_DENTRO_DO_SERVICO,
                  executar=executar, popen=_popen_proibido)
        assert _depois_do_traco(executar.chamadas[0]) == ["steam"]

        popen = _Popen()
        fds.abrir("steam", env={}, contexto=fds.Contexto(
            gerenciador=True, herdaria=None, oom_do_gerenciador=100), popen=popen)
        assert popen.chamadas[0]["cmd"] == ["steam"]


class TestASuiteNaoAbreUnidade:
    def test_o_systemd_run_de_verdade_recusa_sob_a_suite(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:

        def _run_proibido(*_a: Any, **_k: Any) -> Any:
            raise AssertionError("a suíte chegou ao gerenciador de verdade")

        monkeypatch.setattr(fds.subprocess, "run", _run_proibido)
        popen = _Popen()
        ab = fds.abrir(["steam"], env={}, contexto=_DENTRO_DO_SERVICO, popen=popen)
        assert ab.caminho == "popen"
        assert "a suíte está no ar" in ab.tentativas[0]


_DONOS = {
    _INTEGRACOES / "steam_launcher.py": 0,
    _INTEGRACOES / "steam_launch_options.py": 1,
    _INTEGRACOES / "reposicao_dos_lancadores.py": 0,
    _RAIZ / "src" / "hefesto_dualsense4unix" / "daemon" / "subsystems" / "hotkey.py": 0,
}


_PEDEM_AO_DONO = frozenset({_INTEGRACOES / "steam_launcher.py"})


@pytest.mark.parametrize("arquivo", list(_DONOS), ids=lambda p: p.name)
def test_nenhum_aplicativo_nasce_por_popen_fora_do_dono(arquivo: Path) -> None:
    arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
    popens = [
        no for no in ast.walk(arvore)
        if isinstance(no, ast.Call)
        and isinstance(no.func, ast.Attribute)
        and no.func.attr == "Popen"
    ]
    assert len(popens) == _DONOS[arquivo], (
        f"{arquivo.name}: Popen nas linhas {[n.lineno for n in popens]}"
    )
    abrires = [
        no for no in ast.walk(arvore)
        if isinstance(no, ast.Call)
        and isinstance(no.func, ast.Attribute)
        and no.func.attr == "abrir"
        and isinstance(no.func.value, ast.Name)
        and no.func.value.id == "fora_do_servico"
    ]
    if arquivo in _PEDEM_AO_DONO:
        assert not abrires, f"{arquivo.name} voltou a abrir a Steam por conta própria"
    else:
        assert abrires, f"{arquivo.name} não abre nada pelo dono"


LINHA_914 = (
    "SDL_JOYSTICK_HIDAPI=0 SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6 "
    "__GL_SHADER_DISK_CACHE=1 __GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1 %command%"
)


def _vdf_s11(launch_options: dict[str, str]) -> str:
    blocos = []
    for appid, valor in launch_options.items():
        blocos.append(
            f'{_TAB * 5}"{appid}"\n{_TAB * 5}{{\n'
            f'{_TAB * 6}"LaunchOptions"{_TAB * 2}"{valor}"\n'
            f'{_TAB * 6}"playtime"{_TAB * 2}"42"\n'
            f"{_TAB * 5}}}\n"
        )
    apps = "".join(blocos)
    return (
        '"UserLocalConfigStore"\n{\n'
        f'{_TAB}"Software"\n{_TAB}{{\n'
        f'{_TAB * 2}"Valve"\n{_TAB * 2}{{\n'
        f'{_TAB * 3}"Steam"\n{_TAB * 3}{{\n'
        f'{_TAB * 4}"apps"\n{_TAB * 4}{{\n'
        f"{apps}"
        f"{_TAB * 4}}}\n{_TAB * 3}}}\n{_TAB * 2}}}\n{_TAB}}}\n}}\n"
    )


def test_migrate_linha_914_vira_a_string_constante_do_wrapper():
    assert slo.migrate_value(LINHA_914) == slo.WRAPPER_LAUNCH


def test_migrate_preserva_opcoes_genuinas_do_usuario():
    valor = f"MANGOHUD=1 {LINHA_914}"
    migrado = slo.migrate_value(valor)
    assert migrado == f"{slo.WRAPPER_PREFIX} MANGOHUD=1 %command%"
    assert slo.IGNORE_SIGNATURE not in migrado


def test_migrate_sem_command_explicita_o_placeholder():
    valor = f"{slo.IGNORE_SIGNATURE} -fullscreen"
    migrado = slo.migrate_value(valor)
    assert migrado == f"{slo.WRAPPER_LAUNCH} -fullscreen"


def test_migrate_e_idempotente():
    uma_vez = slo.migrate_value(LINHA_914)
    assert slo.migrate_value(uma_vez) == uma_vez


def test_strip_da_linha_914_preserva_shader_cache_byte_a_byte():
    assert slo.strip_value(LINHA_914) == (
        "__GL_SHADER_DISK_CACHE=1 __GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1 %command%"
    )


def test_strip_nao_caca_hidapi_solto():
    valor = "SDL_JOYSTICK_HIDAPI=0 %command%"
    assert slo.strip_value(valor) == valor


def test_strip_remove_o_wrapper_e_colapsa_linha_que_era_so_nossa():
    assert slo.strip_value(slo.WRAPPER_LAUNCH) == ""


LINHA_ESTENDIDA = (
    "SDL_JOYSTICK_HIDAPI=0 "
    "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6,0x057e/0x2009 %command%"
)


LINHA_NOSSO_PAR_EM_SEGUNDO = (
    "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x057e/0x2009,0x054c/0x0ce6 %command%"
)


LINHA_FORA_DO_ALCANCE = (
    'SDL_GAMECONTROLLER_IGNORE_DEVICES="0x054c/0x0ce6,0x057e/0x2009" %command%'
)


def test_a_subtracao_tira_o_nosso_par_e_deixa_o_do_usuario():
    assert slo.subtrair_nosso_ignore(LINHA_ESTENDIDA) == (
        "SDL_JOYSTICK_HIDAPI=0 "
        "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x057e/0x2009 %command%"
    )


def test_a_subtracao_alcanca_o_nosso_par_em_qualquer_posicao():
    assert slo.subtrair_nosso_ignore(LINHA_NOSSO_PAR_EM_SEGUNDO) == (
        "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x057e/0x2009 %command%"
    )
    no_meio = ("SDL_GAMECONTROLLER_IGNORE_DEVICES="
               "0x057e/0x2009,0x054c/0x0ce6,0x28de/0x1205 %command%")
    assert slo.subtrair_nosso_ignore(no_meio) == (
        "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x057e/0x2009,0x28de/0x1205 %command%"
    )


def test_a_lista_que_fica_vazia_leva_a_atribuicao_inteira():
    assert slo.subtrair_nosso_ignore(
        "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6 %command%"
    ) == "%command%"


def test_a_subtracao_devolve_byte_a_byte_a_linha_que_nao_e_nossa():
    for valor in (
        "MANGOHUD=1 %command%",
        "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x057e/0x2009 %command%",
        "SDL_JOYSTICK_HIDAPI=0 %command%",
        LINHA_FORA_DO_ALCANCE,
    ):
        assert slo.subtrair_nosso_ignore(valor) == valor, valor


def test_migrate_subtrai_o_nosso_par_da_lista_estendida():
    migrado = slo.migrate_value(LINHA_ESTENDIDA)
    assert migrado.startswith(slo.WRAPPER_PREFIX + " ")
    assert "0x057e/0x2009" in migrado, "o device que O USUÁRIO escondeu foi jogado fora"
    assert "0x054c/0x0ce6" not in migrado, "o nosso par continua envenenando a linha"


def test_migrate_nao_embrulha_o_que_nao_alcanca():
    assert slo.migrate_value(LINHA_FORA_DO_ALCANCE) == LINHA_FORA_DO_ALCANCE


def test_migrate_ve_o_nosso_par_mesmo_quando_ele_nao_e_o_primeiro():
    migrado = slo.migrate_value(LINHA_NOSSO_PAR_EM_SEGUNDO)
    assert migrado.startswith(slo.WRAPPER_PREFIX + " ")
    assert "0x054c/0x0ce6" not in migrado
    assert "0x057e/0x2009" in migrado


def test_strip_subtrai_o_nosso_par_da_lista_estendida():
    assert slo.strip_value(LINHA_ESTENDIDA) == (
        "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x057e/0x2009 %command%"
    )


def _sem_o_atalho(valor: str) -> str:
    return valor.replace(slo.WRAPPER_PREFIX, "", 1).strip()


def test_nenhum_caminho_deixa_fragmento_sem_igual_pendurado():
    fontes = (
        LINHA_ESTENDIDA,
        LINHA_NOSSO_PAR_EM_SEGUNDO,
        "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x057e/0x2009,0x054c/0x0ce6,0x28de/0x1205 %command%",
        "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6 %command%",
        "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6,0x057e/0x2009 VKD3D_CONFIG=dxr %command%",
        LINHA_914,
    )
    for fonte in fontes:
        for resultado in (
            slo.subtrair_nosso_ignore(fonte),
            _sem_o_atalho(slo.migrate_value(fonte)),
            _sem_o_atalho(slo.strip_value(fonte)),
        ):
            for token in resultado.split():
                assert token == "%command%" or "=" in token, (fonte, resultado)


def test_has_poison_ve_o_nosso_par_em_qualquer_posicao():
    assert slo.has_poison(LINHA_914) is True
    assert slo.has_poison(LINHA_ESTENDIDA) is True
    assert slo.has_poison(LINHA_NOSSO_PAR_EM_SEGUNDO) is True
    assert slo.has_poison(LINHA_FORA_DO_ALCANCE) is True
    assert slo.has_poison("SDL_GAMECONTROLLER_IGNORE_DEVICES=0x057e/0x2009") is False
    assert slo.has_poison("MANGOHUD=1 %command%") is False
    assert slo.has_extended_ignore(LINHA_914) is False
    assert slo.has_extended_ignore(LINHA_ESTENDIDA) is False
    assert slo.has_extended_ignore(LINHA_NOSSO_PAR_EM_SEGUNDO) is False
    assert slo.has_extended_ignore(LINHA_FORA_DO_ALCANCE) is True


def test_transform_migra_a_linha_estendida_nos_dois_modos():
    texto = _vdf_s11({"9931993": LINHA_ESTENDIDA})
    for modo in ("migrate", "strip"):
        novo, mudadas = slo.transform_vdf_text(texto, modo)
        assert mudadas == 1, modo
        assert "0x054c/0x0ce6" not in novo, modo
        assert "0x057e/0x2009" in novo, modo


def test_transform_nao_toca_o_que_a_subtracao_nao_alcanca():
    texto = _vdf_s11({"9931993": slo._vdf_escape(LINHA_FORA_DO_ALCANCE)})
    for modo in ("migrate", "strip"):
        novo, mudadas = slo.transform_vdf_text(texto, modo)
        assert mudadas == 0, modo
        assert novo == texto, modo


def test_main_migra_a_linha_estendida_preservando_a_parte_do_usuario(
    tmp_path, monkeypatch, capsys
):
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_vdf_s11({"9931993": LINHA_ESTENDIDA}), encoding="utf-8")
    monkeypatch.setattr(slo, "steam_running", lambda: False)
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)
    rc = slo.main(["--migrate", "--vdf", str(vdf)])
    assert rc == 0
    depois = vdf.read_text(encoding="utf-8")
    assert "hefesto-launch" in depois
    assert "0x057e/0x2009" in depois, "o device que O USUÁRIO escondeu foi jogado fora"
    assert "0x054c/0x0ce6" not in depois
    capsys.readouterr()


def test_main_ainda_reporta_o_que_nao_alcanca(tmp_path, monkeypatch, capsys):
    vdf = tmp_path / "localconfig.vdf"
    original = _vdf_s11({"9931993": slo._vdf_escape(LINHA_FORA_DO_ALCANCE)})
    vdf.write_text(original, encoding="utf-8")
    monkeypatch.setattr(slo, "steam_running", lambda: False)
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)
    rc = slo.main(["--migrate", "--vdf", str(vdf)])
    assert rc == 0
    assert vdf.read_text(encoding="utf-8") == original
    out = capsys.readouterr().out
    assert "não sei desmontar" in out
    assert "manualmente" in out


def test_strip_remove_o_wrapper_preservando_o_resto():
    valor = f"{slo.WRAPPER_PREFIX} MANGOHUD=1 %command%"
    assert slo.strip_value(valor) == "MANGOHUD=1 %command%"


def test_transform_migrate_so_toca_linhas_envenenadas():
    texto = _vdf_s11({"9931993": LINHA_914, "9900620": "MANGOHUD=1 %command%"})
    novo, mudadas = slo.transform_vdf_text(texto, "migrate")
    assert mudadas == 1
    assert slo.IGNORE_SIGNATURE not in novo
    assert '"MANGOHUD=1 %command%"' in novo
    assert slo._vdf_escape(slo.WRAPPER_LAUNCH) in novo
    assert '"playtime"' in novo


def test_transform_respeita_escaping_de_aspas_do_usuario():
    valor_escapado = 'sh -c \\"echo oi\\" %command%'
    texto = _vdf_s11({"9900620": valor_escapado})
    novo, mudadas = slo.transform_vdf_text(texto, "migrate")
    assert mudadas == 0
    assert novo == texto


def test_transform_strip_remove_novo_e_legado():
    texto = _vdf_s11(
        {
            "9931993": slo._vdf_escape(slo.WRAPPER_LAUNCH),
            "9900440": LINHA_914,
            "9900620": "MANGOHUD=1 %command%",
        }
    )
    novo, mudadas = slo.transform_vdf_text(texto, "strip")
    assert mudadas == 2
    assert slo._vdf_escape(slo.WRAPPER_PREFIX) not in novo
    assert slo.IGNORE_SIGNATURE not in novo
    assert '"MANGOHUD=1 %command%"' in novo
    assert "__GL_SHADER_DISK_CACHE=1" in novo


def test_migrate_depois_strip_zera_o_nosso_rastro():
    texto = _vdf_s11({"9931993": LINHA_914})
    migrado, _ = slo.transform_vdf_text(texto, "migrate")
    limpo, _ = slo.transform_vdf_text(migrado, "strip")
    assert '"LaunchOptions"\t\t""' in limpo


def test_process_vdf_dry_run_nao_toca_no_arquivo(tmp_path: Path):
    vdf = tmp_path / "localconfig.vdf"
    original = _vdf_s11({"9931993": LINHA_914})
    vdf.write_text(original, encoding="utf-8")
    changed, diff = slo.process_vdf(vdf, "migrate", dry_run=True)
    assert changed == 1
    assert diff
    assert vdf.read_text(encoding="utf-8") == original
    assert list(tmp_path.glob("*.bak.*")) == []


def test_process_vdf_migra_com_backup_e_e_idempotente(tmp_path: Path):
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_vdf_s11({"9931993": LINHA_914}), encoding="utf-8")
    changed, _ = slo.process_vdf(vdf, "migrate")
    assert changed == 1
    backups = list(tmp_path.glob("localconfig.vdf.bak.hefesto-launch-*"))
    assert len(backups) == 1
    assert slo.IGNORE_SIGNATURE in backups[0].read_text(encoding="utf-8")
    changed2, _ = slo.process_vdf(vdf, "migrate")
    assert changed2 == 0
    assert len(list(tmp_path.glob("*.bak.*"))) == 1


def test_main_recusa_migrar_com_steam_aberta(tmp_path, monkeypatch, capsys):
    vdf = tmp_path / "localconfig.vdf"
    original = _vdf_s11({"9931993": LINHA_914})
    vdf.write_text(original, encoding="utf-8")
    monkeypatch.setattr(slo, "steam_running", lambda: True)
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)
    rc = slo.main(["--migrate", "--vdf", str(vdf)])
    assert rc == 3
    assert vdf.read_text(encoding="utf-8") == original
    out = capsys.readouterr().out
    assert "Steam está aberta" in out
    assert "regrava o arquivo ao sair" in out


def test_main_recusa_com_jogo_da_steam_aberto(tmp_path, monkeypatch, capsys):
    vdf = tmp_path / "localconfig.vdf"
    original = _vdf_s11({"9931993": LINHA_914})
    vdf.write_text(original, encoding="utf-8")
    monkeypatch.setattr(slo, "steam_running", lambda: True)
    monkeypatch.setattr(slo, "steam_game_running", lambda: True)
    parou = []
    monkeypatch.setattr(slo, "stop_steam", lambda: parou.append(True) or True)

    for args in (
        ["--migrate", "--vdf", str(vdf)],
        ["--migrate", "--stop-steam", "--vdf", str(vdf)],
        ["--strip", "--stop-steam", "--vdf", str(vdf)],
    ):
        rc = slo.main(args)
        assert rc == 3, args
        assert vdf.read_text(encoding="utf-8") == original

    assert parou == []
    out = capsys.readouterr().out
    assert "JOGO" in out
    assert "MATARIA" in out


def test_main_migra_com_steam_fechada(tmp_path, monkeypatch, capsys):
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_vdf_s11({"9931993": LINHA_914}), encoding="utf-8")
    monkeypatch.setattr(slo, "steam_running", lambda: False)
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)
    rc = slo.main(["--migrate", "--vdf", str(vdf)])
    assert rc == 0
    texto = vdf.read_text(encoding="utf-8")
    assert slo.IGNORE_SIGNATURE not in texto
    assert slo._vdf_escape(slo.WRAPPER_LAUNCH) in texto


def test_main_migrate_em_vdf_de_sandbox_so_remove_o_veneno(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HEFESTO_PERFIS_DO_SNAP", str(tmp_path / "sem-perfis"))
    sandbox = (
        tmp_path / "snap/steam/common/.steam/steam/userdata"
        / "12345678/config"
    )
    sandbox.mkdir(parents=True)
    vdf = sandbox / "localconfig.vdf"
    original = _vdf_s11({"9931993": LINHA_914})
    vdf.write_text(original, encoding="utf-8")
    monkeypatch.setattr(slo, "steam_running", lambda: False)
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)

    rc = slo.main(["--migrate", "--vdf", str(vdf)])
    assert rc == 0
    texto = vdf.read_text(encoding="utf-8")
    assert slo.IGNORE_SIGNATURE not in texto
    assert slo._vdf_escape(slo.WRAPPER_PREFIX) not in texto
    assert "Steam do Snap" in capsys.readouterr().out

    rc = slo.main(["--strip", "--vdf", str(vdf)])
    assert rc == 0
    assert slo.IGNORE_SIGNATURE not in vdf.read_text(encoding="utf-8")


def test_main_status_relata_sem_tocar(tmp_path, monkeypatch, capsys):
    vdf = tmp_path / "localconfig.vdf"
    original = _vdf_s11({"9931993": LINHA_914})
    vdf.write_text(original, encoding="utf-8")
    monkeypatch.setattr(slo, "steam_running", lambda: True)
    rc = slo.main(["--status", "--vdf", str(vdf)])
    assert rc == 0
    assert vdf.read_text(encoding="utf-8") == original
    assert "veneno" in capsys.readouterr().out


def _vdf_sem_launch_options(appid: str) -> str:
    return (
        '"UserLocalConfigStore"\n{\n'
        f'{_TAB}"Software"\n{_TAB}{{\n'
        f'{_TAB * 2}"Valve"\n{_TAB * 2}{{\n'
        f'{_TAB * 3}"Steam"\n{_TAB * 3}{{\n'
        f'{_TAB * 4}"apps"\n{_TAB * 4}{{\n'
        f'{_TAB * 5}"{appid}"\n{_TAB * 5}{{\n'
        f'{_TAB * 6}"playtime"{_TAB * 2}"42"\n'
        f"{_TAB * 5}}}\n"
        f"{_TAB * 4}}}\n{_TAB * 3}}}\n{_TAB * 2}}}\n{_TAB}}}\n}}\n"
    )


def test_apply_wrapper_prefixa_preservando_opcoes_do_usuario():
    texto = _vdf_s11({"9900620": "MANGOHUD=1 %command%"})
    novo, aplicados, pulados = slo.apply_wrapper_vdf_text(texto)
    assert aplicados == ["9900620"]
    assert pulados == []
    valores = slo.read_launch_options_by_appid(novo)
    assert valores["9900620"] == f"{slo.WRAPPER_PREFIX} MANGOHUD=1 %command%"


_LINHAS_DO_USUARIO = {
    'eval $( echo "%command%" | sed "s/Launcher/Jogo/" )': "nome=Jogo ",
    "cd /tmp && %command%": "pwd=/tmp ",
    "ulimit -n 512 && %command%": "nofile=512 ",
    "export X=1; %command%": "x=1 ",
    "VAR=1 %command%": "var=1 ",
    "gamemoderun %command% -arg": "args=-arg",
}


@pytest.fixture
def lar_do_atalho(tmp_path: Path) -> Path:
    atalho = tmp_path / slo.WRAPPER_HOME_RELPATH
    atalho.parent.mkdir(parents=True)
    atalho.write_text('#!/bin/sh\nexport HEFESTO_ATALHO=1\nexec env "$@"\n')
    atalho.chmod(0o755)
    (tmp_path / "bin").mkdir()
    gamemoderun = tmp_path / "bin" / "gamemoderun"
    gamemoderun.write_text('#!/bin/sh\nexec "$@"\n')
    gamemoderun.chmod(0o755)
    for nome in ("Jogo", "Launcher"):
        jogo = tmp_path / nome
        jogo.write_text(
            '#!/bin/sh\necho "atalho=${HEFESTO_ATALHO:-} x=${X:-} var=${VAR:-} pwd=$(pwd) '
            'nofile=$(ulimit -n) nome=$(basename "$0") args=$*"\n'
        )
        jogo.chmod(0o755)
    return tmp_path


@pytest.mark.parametrize("linha", sorted(_LINHAS_DO_USUARIO))
def test_o_atalho_entra_no_trecho_que_abre_o_jogo(lar_do_atalho: Path, linha: str) -> None:
    migrada = slo.migrate_value(linha)
    assert slo.atalho_no_lugar(migrada)
    assert slo.strip_value(migrada) == linha
    jogo = lar_do_atalho / ("Launcher" if "sed" in linha else "Jogo")
    rodou = subprocess.run(
        ["/bin/sh", "-c", migrada.replace("%command%", str(jogo))],
        capture_output=True, text=True, check=False,
        env={"HOME": str(lar_do_atalho), "PATH": f"{lar_do_atalho}/bin:/usr/bin:/bin"},
    )
    assert rodou.returncode == 0, rodou.stderr
    assert rodou.stdout.startswith("atalho=1 ")
    assert _LINHAS_DO_USUARIO[linha] in rodou.stdout + " "


def test_a_linha_quebrada_de_hoje_se_recompoe_e_a_que_nao_se_compoe_fica() -> None:
    quebrada = f"{slo.WRAPPER_PREFIX} cd /tmp && %command%"
    ambiguas = {
        "9900621": "eval %command%",
        "9900622": 'eval `echo "%command%" | sed s/Launcher/Jogo/`',
        "9900623": "eval $(echo %command% | sed s/Launcher/Jogo/)",
    }
    texto = _vdf_s11({"9900620": slo._vdf_escape(quebrada), **{
        a: slo._vdf_escape(v) for a, v in ambiguas.items()
    }})
    novo, aplicados, pulados = slo.apply_wrapper_vdf_text(texto)
    valores = slo.read_launch_options_by_appid(novo)
    assert valores["9900620"] == f"cd /tmp && {slo.WRAPPER_PREFIX} %command%"
    assert {a: valores[a] for a in ambiguas} == ambiguas
    assert aplicados == ["9900620"]
    assert sorted(pulados) == [(a, slo.LINHA_QUE_NAO_SE_COMPOE) for a in sorted(ambiguas)]
    assert slo.apply_wrapper_vdf_text(novo)[1] == []
    from hefesto_dualsense4unix.integrations import opcoes_por_jogo as opj

    desejada = opj.linha_desejada("VAR=1 %command%", com_atalho=True)
    composta = opj.compor_linha(quebrada, desejada)
    assert composta == f"cd /tmp && {slo.WRAPPER_PREFIX} VAR=1 %command%"


def test_o_status_conta_o_atalho_em_qualquer_forma(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    linhas = [slo.migrate_value(x) for x in sorted(_LINHAS_DO_USUARIO)]
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_vdf_s11({str(9900700 + n): slo._vdf_escape(x) for n, x in enumerate(linhas)}))
    slo._report_status([vdf])
    assert f"chamadas do wrapper hefesto-launch:     {len(linhas)}" in capsys.readouterr().out


def test_apply_wrapper_insere_launch_options_em_jogo_sem_nenhuma():
    texto = _vdf_sem_launch_options("9931993")
    novo, aplicados, pulados = slo.apply_wrapper_vdf_text(texto)
    assert aplicados == ["9931993"]
    assert pulados == []
    valores = slo.read_launch_options_by_appid(novo)
    assert valores["9931993"] == slo.WRAPPER_LAUNCH
    assert '"playtime"' in novo


def test_apply_wrapper_e_idempotente_e_reporta_skip():
    texto = _vdf_s11({"9900620": "MANGOHUD=1 %command%"})
    uma_vez, _, _ = slo.apply_wrapper_vdf_text(texto)
    duas_vezes, aplicados, pulados = slo.apply_wrapper_vdf_text(uma_vez)
    assert duas_vezes == uma_vez
    assert aplicados == []
    assert pulados == [("9900620", "ja_tem_wrapper")]


def test_apply_wrapper_remove_veneno_legado_junto():
    texto = _vdf_s11({"9931993": LINHA_914})
    novo, aplicados, _ = slo.apply_wrapper_vdf_text(texto)
    assert aplicados == ["9931993"]
    assert slo.IGNORE_SIGNATURE not in novo
    assert slo.read_launch_options_by_appid(novo)["9931993"] == slo.WRAPPER_LAUNCH


def test_apply_wrapper_migra_o_ignore_estendido():
    texto = _vdf_s11({"9931993": LINHA_ESTENDIDA, "9900620": ""})
    novo, aplicados, pulados = slo.apply_wrapper_vdf_text(texto)
    assert "9931993" in aplicados
    assert aplicados == ["9931993", "9900620"]
    assert ("9931993", "ignore_estendido") not in pulados
    linha = slo.read_launch_options_by_appid(novo)["9931993"]
    assert linha.startswith(slo.WRAPPER_PREFIX + " ")
    assert "0x057e/0x2009" in linha, "o device que O USUÁRIO escondeu foi jogado fora"
    assert "0x054c/0x0ce6" not in linha


def test_apply_wrapper_ainda_pula_o_que_nao_alcanca():
    texto = _vdf_s11({"9931993": slo._vdf_escape(LINHA_FORA_DO_ALCANCE), "9900620": ""})
    novo, aplicados, pulados = slo.apply_wrapper_vdf_text(texto)
    assert ("9931993", "ignore_estendido") in pulados
    assert aplicados == ["9900620"]
    assert slo.read_launch_options_by_appid(novo)["9931993"] == LINHA_FORA_DO_ALCANCE


def test_apply_wrapper_to_all_games_recusa_com_steam_aberta(tmp_path, monkeypatch):
    vdf = tmp_path / "localconfig.vdf"
    original = _vdf_s11({"9900620": "MANGOHUD=1 %command%"})
    vdf.write_text(original, encoding="utf-8")
    monkeypatch.setattr(slo, "steam_running", lambda: True)
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)
    resultado = slo.apply_wrapper_to_all_games(vdfs=[vdf])
    assert resultado["applied"] == []
    assert resultado["errors"] == [{"vdf": "", "appid": "", "reason": "steam_aberta"}]
    assert vdf.read_text(encoding="utf-8") == original


def test_apply_wrapper_to_all_games_recusa_com_jogo_aberto(tmp_path, monkeypatch):
    vdf = tmp_path / "localconfig.vdf"
    original = _vdf_s11({"9900620": ""})
    vdf.write_text(original, encoding="utf-8")
    monkeypatch.setattr(slo, "steam_running", lambda: True)
    monkeypatch.setattr(slo, "steam_game_running", lambda: True)
    resultado = slo.apply_wrapper_to_all_games(vdfs=[vdf])
    assert resultado["errors"] == [
        {"vdf": "", "appid": "", "reason": "jogo_da_steam_aberto"}
    ]
    assert vdf.read_text(encoding="utf-8") == original


def test_apply_wrapper_to_all_games_aplica_com_backup(tmp_path, monkeypatch):
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(
        _vdf_s11({"9900620": "MANGOHUD=1 %command%", "9900440": slo._vdf_escape(slo.WRAPPER_LAUNCH)}),
        encoding="utf-8",
    )
    monkeypatch.setattr(slo, "steam_running", lambda: False)
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)
    resultado = slo.apply_wrapper_to_all_games(vdfs=[vdf])
    assert [a["appid"] for a in resultado["applied"]] == ["9900620"]
    assert [(s["appid"], s["reason"]) for s in resultado["skipped"]] == [
        ("9900440", "ja_tem_wrapper")
    ]
    assert resultado["errors"] == []
    assert len(list(tmp_path.glob("localconfig.vdf.bak.hefesto-launch-*"))) == 1
    valores = slo.read_launch_options_by_appid(vdf.read_text(encoding="utf-8"))
    assert valores["9900620"].startswith(slo.WRAPPER_PREFIX)


def test_apply_wrapper_to_all_games_dry_run_nao_toca(tmp_path, monkeypatch):
    vdf = tmp_path / "localconfig.vdf"
    original = _vdf_sem_launch_options("9931993")
    vdf.write_text(original, encoding="utf-8")
    monkeypatch.setattr(
        slo, "steam_running", lambda: (_ for _ in ()).throw(AssertionError)
    )
    resultado = slo.apply_wrapper_to_all_games(vdfs=[vdf], dry_run=True)
    assert [a["appid"] for a in resultado["applied"]] == ["9931993"]
    assert vdf.read_text(encoding="utf-8") == original
    assert list(tmp_path.glob("*.bak.*")) == []


def test_apply_wrapper_to_all_games_vdf_nao_utf8_vira_erro_por_vdf(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(slo, "steam_running", lambda: False)
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)
    ruim = tmp_path / "ruim" / "localconfig.vdf"
    ruim.parent.mkdir()
    ruim.write_bytes(b'"UserLocalConfigStore"\n{\n\xff byte invalido\n}\n')
    bom = tmp_path / "bom" / "localconfig.vdf"
    bom.parent.mkdir()
    bom.write_text(_vdf_s11({"9900620": "MANGOHUD=1 %command%"}), encoding="utf-8")

    resultado = slo.apply_wrapper_to_all_games(vdfs=[ruim, bom])
    assert [e["vdf"] for e in resultado["errors"]] == [str(ruim)]
    assert [a["appid"] for a in resultado["applied"]] == ["9900620"]
    assert slo.read_launch_options_by_appid(bom.read_text(encoding="utf-8"))[
        "9900620"
    ].startswith(slo.WRAPPER_PREFIX)


def test_main_strip_vdf_nao_utf8_nao_estoura_traceback(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(slo, "steam_running", lambda: False)
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)
    ruim = tmp_path / "ruim" / "localconfig.vdf"
    ruim.parent.mkdir()
    ruim.write_bytes(b'"UserLocalConfigStore"\n{\n\xff\n}\n')
    bom = tmp_path / "bom" / "localconfig.vdf"
    bom.parent.mkdir()
    bom.write_text(_vdf_s11({"9931993": LINHA_914}), encoding="utf-8")

    rc = slo.main(["--strip", "--vdf", str(ruim), "--vdf", str(bom)])
    assert rc == 1
    out = capsys.readouterr().out
    assert "ERRO" in out
    assert str(ruim) in out
    assert slo.IGNORE_SIGNATURE not in bom.read_text(encoding="utf-8")


def test_apply_wrapper_to_all_games_pula_vdf_do_snap_que_nao_deixa(tmp_path, monkeypatch):
    monkeypatch.setenv("HEFESTO_PERFIS_DO_SNAP", str(tmp_path / "sem-perfis"))
    sandbox = (
        tmp_path / "snap/steam/common/.steam/steam/userdata"
        / "12345678/config"
    )
    sandbox.mkdir(parents=True)
    vdf = sandbox / "localconfig.vdf"
    original = _vdf_s11({"9900620": ""})
    vdf.write_text(original, encoding="utf-8")
    monkeypatch.setattr(slo, "steam_running", lambda: False)
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)
    resultado = slo.apply_wrapper_to_all_games(vdfs=[vdf])
    assert resultado["applied"] == []
    assert resultado["skipped"] == [
        {"vdf": str(vdf), "appid": "", "reason": "sandbox"}
    ]
    assert vdf.read_text(encoding="utf-8") == original


class _RelogioFalsoS11:
    def __init__(self) -> None:
        self.dormido: list[float] = []

    def sleep(self, segundos: float) -> None:
        self.dormido.append(segundos)

    def time(self) -> float:
        return 1000.0 + sum(self.dormido)


class _SubprocessFalso:
    SubprocessError = Exception
    DEVNULL = -3

    def __init__(self) -> None:
        self.popen: list[list[str]] = []
        self.run_args: list[list[str]] = []

    def Popen(self, args, **_kwargs):  # noqa: N802
        self.popen.append(list(args))
        return None

    def run(self, args, **_kwargs):
        self.run_args.append(list(args))
        return SimpleNamespace(returncode=0, stdout="", stderr="")


def _prepara_stop_steam(monkeypatch, *, vivo_por: int, com_steam_no_path=True):
    relogio = _RelogioFalsoS11()
    subproc = _SubprocessFalso()
    estado = {"restantes": vivo_por, "consultas": 0}

    def _steam_running() -> bool:
        estado["consultas"] += 1
        if estado["restantes"] > 0:
            estado["restantes"] -= 1
            return True
        return False

    monkeypatch.setattr(slo, "time", relogio)
    monkeypatch.setattr(slo, "subprocess", subproc)
    monkeypatch.setattr(slo, "steam_running", _steam_running)
    monkeypatch.setattr(slo, "steam_deste_lar", lambda *_a, **_k: [])
    monkeypatch.setattr(
        slo,
        "shutil",
        SimpleNamespace(
            which=lambda _n: "/usr/bin/steam" if com_steam_no_path else None
        ),
    )
    return relogio, subproc, estado


def test_stop_steam_sem_steam_viva_e_no_op(monkeypatch):
    relogio, subproc, _ = _prepara_stop_steam(monkeypatch, vivo_por=0)
    assert slo.stop_steam() is True
    assert subproc.popen == []
    assert subproc.run_args == []
    assert relogio.dormido == []


def test_stop_steam_usa_shutdown_e_nao_escala_para_pkill(monkeypatch):
    relogio, subproc, _ = _prepara_stop_steam(monkeypatch, vivo_por=1)

    assert slo.stop_steam() is True

    assert subproc.popen == [["steam", "-shutdown"]]
    assert subproc.run_args == []
    assert relogio.dormido == [2, 2]


def test_stop_steam_escala_por_pid_e_nunca_pelo_nome(monkeypatch):
    relogio, subproc, _ = _prepara_stop_steam(monkeypatch, vivo_por=100)
    alvo = slo.ProcessoDaSteam(4242, "cliente", "/lar", "77")
    monkeypatch.setattr(slo, "steam_deste_lar", lambda *_a, **_k: [alvo])
    monkeypatch.setattr(slo, "_inicio", lambda _pasta: "77")
    sinais: list[tuple[int, int]] = []

    assert slo.stop_steam(sinalizar=lambda pid, sig: sinais.append((pid, sig))) is False

    assert subproc.popen == [["steam", "-shutdown"]]
    assert subproc.run_args == []
    assert sinais == [(4242, slo.signal.SIGTERM), (4242, slo.signal.SIGKILL)]
    assert relogio.dormido == [2] * 15 + [3, 3, 2]


def test_stop_steam_para_no_term_quando_ele_resolve(monkeypatch):
    relogio, subproc, _ = _prepara_stop_steam(monkeypatch, vivo_por=17)
    sinais: list[tuple[int, int]] = []
    alvo = slo.ProcessoDaSteam(4242, "cliente", "/lar", "77")
    monkeypatch.setattr(slo, "steam_deste_lar", lambda *_a, **_k: [alvo])
    monkeypatch.setattr(slo, "_inicio", lambda _pasta: "77")

    assert slo.stop_steam(sinalizar=lambda pid, sig: sinais.append((pid, sig))) is True

    assert subproc.run_args == []
    assert sinais == [(4242, slo.signal.SIGTERM)]
    assert relogio.dormido == [2] * 15 + [3, 2]


def test_stop_steam_sem_binario_steam_vai_direto_ao_sinal(monkeypatch):
    relogio, subproc, _ = _prepara_stop_steam(
        monkeypatch, vivo_por=100, com_steam_no_path=False
    )

    assert slo.stop_steam() is False

    assert subproc.popen == []
    assert subproc.run_args == []
    assert relogio.dormido == [3, 3, 2]


def test_with_steam_closed_recusa_com_jogo_aberto_antes_de_tudo(monkeypatch):
    chamadas = {"stop": 0, "reopen": 0, "executou": 0}
    monkeypatch.setattr(slo, "steam_game_running", lambda: True)
    monkeypatch.setattr(slo, "steam_running", lambda: True)
    monkeypatch.setattr(
        slo, "stop_steam", lambda: chamadas.__setitem__("stop", chamadas["stop"] + 1)
    )
    monkeypatch.setattr(
        slo,
        "reopen_steam",
        lambda: chamadas.__setitem__("reopen", chamadas["reopen"] + 1),
    )

    status, resultado = slo.with_steam_closed(
        lambda: chamadas.__setitem__("executou", 1)
    )

    assert status == slo.STEAM_JANELA_JOGO_ABERTO
    assert resultado is None
    assert chamadas == {"stop": 0, "reopen": 0, "executou": 0}


def test_with_steam_closed_steam_ja_fechada_nao_fecha_nem_reabre(monkeypatch):
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)
    monkeypatch.setattr(slo, "steam_running", lambda: False)
    monkeypatch.setattr(slo, "stop_steam", lambda: pytest.fail("não devia fechar"))
    monkeypatch.setattr(slo, "reopen_steam", lambda: pytest.fail("não devia reabrir"))

    status, resultado = slo.with_steam_closed(lambda: "feito")

    assert (status, resultado) == (slo.STEAM_JANELA_OK, "feito")


def test_with_steam_closed_fecha_roda_e_reabre(monkeypatch):
    ordem: list[str] = []
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)
    monkeypatch.setattr(slo, "steam_running", lambda: True)
    monkeypatch.setattr(
        slo, "stop_steam", lambda: (ordem.append("stop"), True)[1]
    )
    monkeypatch.setattr(slo, "reopen_steam", lambda: ordem.append("reopen"))

    status, resultado = slo.with_steam_closed(
        lambda: (ordem.append("executou"), 42)[1]
    )

    assert (status, resultado) == (slo.STEAM_JANELA_OK, 42)
    assert ordem == ["stop", "executou", "reopen"]


def test_with_steam_closed_steam_teimosa_nao_edita_nada(monkeypatch):
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)
    monkeypatch.setattr(slo, "steam_running", lambda: True)
    monkeypatch.setattr(slo, "stop_steam", lambda: False)
    monkeypatch.setattr(slo, "reopen_steam", lambda: pytest.fail("não reabre o que não fechou"))

    status, resultado = slo.with_steam_closed(lambda: pytest.fail("não devia rodar"))

    assert status == slo.STEAM_JANELA_NAO_FECHOU
    assert resultado is None


def test_with_steam_closed_reabre_mesmo_com_excecao_na_acao(monkeypatch):
    ordem: list[str] = []
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)
    monkeypatch.setattr(slo, "steam_running", lambda: True)
    monkeypatch.setattr(slo, "stop_steam", lambda: True)
    monkeypatch.setattr(slo, "reopen_steam", lambda: ordem.append("reopen"))

    def _explode():
        raise OSError("disco sumiu")

    with pytest.raises(OSError):
        slo.with_steam_closed(_explode)

    assert ordem == ["reopen"]


def test_allowlist_path_respeita_xdg(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert slo.steam_input_allowlist_path() == (
        tmp_path / "hefesto-dualsense4unix" / "steam_input_apps.txt"
    )


def test_allowlist_nasce_com_cabecalho_quando_nao_existe(tmp_path):
    alvo = tmp_path / "sub" / "steam_input_apps.txt"

    assert slo.add_appid_to_steam_input_allowlist(9942223, path=alvo) == "adicionado"

    texto = alvo.read_text(encoding="utf-8")
    assert texto.startswith("# hefesto-dualsense4unix")
    assert slo.parse_steam_input_allowlist(texto) == ["9942223"]


def test_allowlist_preserva_cabecalho_e_comentarios_existentes(tmp_path):
    alvo = tmp_path / "steam_input_apps.txt"
    original = "# cabeçalho da usuária\n# não me apague\n9942223\n"
    alvo.write_text(original, encoding="utf-8")

    assert slo.add_appid_to_steam_input_allowlist(9900620, path=alvo) == "adicionado"

    texto = alvo.read_text(encoding="utf-8")
    assert texto.startswith(original)
    assert slo.parse_steam_input_allowlist(texto) == ["9942223", "9900620"]


def test_allowlist_nao_duplica(tmp_path):
    alvo = tmp_path / "steam_input_apps.txt"
    alvo.write_text("# topo\n9942223\n", encoding="utf-8")
    antes = alvo.read_text(encoding="utf-8")

    assert slo.add_appid_to_steam_input_allowlist("9942223", path=alvo) == "ja_estava"

    assert alvo.read_text(encoding="utf-8") == antes


def test_allowlist_appid_apenas_comentado_e_readicionado(tmp_path):
    alvo = tmp_path / "steam_input_apps.txt"
    alvo.write_text("# topo\n# 9900620 desliguei este\n", encoding="utf-8")

    assert slo.add_appid_to_steam_input_allowlist(9900620, path=alvo) == "adicionado"

    assert "9900620" in slo.parse_steam_input_allowlist(
        alvo.read_text(encoding="utf-8")
    )


def test_allowlist_sem_quebra_de_linha_final_nao_gruda_appids(tmp_path):
    alvo = tmp_path / "steam_input_apps.txt"
    alvo.write_text("# topo\n9942223", encoding="utf-8")

    slo.add_appid_to_steam_input_allowlist(9900620, path=alvo)

    assert slo.parse_steam_input_allowlist(
        alvo.read_text(encoding="utf-8")
    ) == ["9942223", "9900620"]


@pytest.mark.parametrize("torto", ["", "abc", "12a", None])
def test_allowlist_recusa_appid_nao_numerico(tmp_path, torto):
    alvo = tmp_path / "steam_input_apps.txt"
    assert (
        slo.add_appid_to_steam_input_allowlist(torto, path=alvo) == "appid_invalido"
    )
    assert not alvo.exists()


def test_allowlist_erro_de_io_nao_levanta(tmp_path, monkeypatch):
    alvo = tmp_path / "steam_input_apps.txt"
    monkeypatch.setattr(
        Path, "read_text", lambda *a, **k: (_ for _ in ()).throw(OSError("boom"))
    )
    assert slo.add_appid_to_steam_input_allowlist(9900620, path=alvo) == "erro"


def test_allowlist_grava_a_nota_como_comentario(tmp_path):
    alvo = tmp_path / "steam_input_apps.txt"
    slo.add_appid_to_steam_input_allowlist(9900620, path=alvo, nota="marcado pela GUI")
    texto = alvo.read_text(encoding="utf-8")
    assert "# marcado pela GUI\n9900620\n" in texto
    assert slo.parse_steam_input_allowlist(texto) == ["9900620"]


def test_allowlist_remove_o_appid_e_preserva_cabecalho_e_comentarios(tmp_path):
    alvo = tmp_path / "steam_input_apps.txt"
    alvo.write_text(
        "# cabeçalho da usuária\n# não me apague\n9942223\n9900620\n", encoding="utf-8"
    )

    assert slo.remove_appid_from_steam_input_allowlist(9942223, path=alvo) == "removido"

    texto = alvo.read_text(encoding="utf-8")
    assert texto == "# cabeçalho da usuária\n# não me apague\n9900620\n"


def test_allowlist_remove_leva_o_comentario_inline_junto(tmp_path):
    alvo = tmp_path / "steam_input_apps.txt"
    alvo.write_text("# topo\n9900620 # marcado pela GUI\n", encoding="utf-8")

    assert slo.remove_appid_from_steam_input_allowlist("9900620", path=alvo) == "removido"

    assert alvo.read_text(encoding="utf-8") == "# topo\n"


def test_allowlist_remove_deixa_a_nota_orfa_de_proposito(tmp_path):
    alvo = tmp_path / "steam_input_apps.txt"
    slo.add_appid_to_steam_input_allowlist(9900620, path=alvo, nota="marcado pela GUI")

    slo.remove_appid_from_steam_input_allowlist(9900620, path=alvo)

    texto = alvo.read_text(encoding="utf-8")
    assert "# marcado pela GUI" in texto
    assert slo.parse_steam_input_allowlist(texto) == []


def test_allowlist_remove_appid_ausente_nao_reescreve(tmp_path):
    alvo = tmp_path / "steam_input_apps.txt"
    alvo.write_text("# topo\n9942223\n", encoding="utf-8")
    antes = alvo.read_text(encoding="utf-8")

    assert slo.remove_appid_from_steam_input_allowlist(9900620, path=alvo) == "nao_estava"

    assert alvo.read_text(encoding="utf-8") == antes


def test_allowlist_remove_appid_so_comentado_e_nao_estava(tmp_path):
    alvo = tmp_path / "steam_input_apps.txt"
    alvo.write_text("# topo\n# 9900620 desliguei este\n", encoding="utf-8")

    assert slo.remove_appid_from_steam_input_allowlist(9900620, path=alvo) == "nao_estava"

    assert "# 9900620 desliguei este" in alvo.read_text(encoding="utf-8")


def test_allowlist_remove_sem_arquivo_nao_cria_nada(tmp_path):
    alvo = tmp_path / "sub" / "steam_input_apps.txt"

    assert slo.remove_appid_from_steam_input_allowlist(9900620, path=alvo) == "nao_estava"

    assert not alvo.exists()


@pytest.mark.parametrize("torto", ["", "abc", "12a", None])
def test_allowlist_remove_recusa_appid_nao_numerico(tmp_path, torto):
    alvo = tmp_path / "steam_input_apps.txt"
    alvo.write_text("# topo\n9900620\n", encoding="utf-8")

    assert (
        slo.remove_appid_from_steam_input_allowlist(torto, path=alvo)
        == "appid_invalido"
    )
    assert alvo.read_text(encoding="utf-8") == "# topo\n9900620\n"


def test_allowlist_remove_erro_de_io_nao_levanta(tmp_path, monkeypatch):
    alvo = tmp_path / "steam_input_apps.txt"
    alvo.write_text("# topo\n9900620\n", encoding="utf-8")
    monkeypatch.setattr(
        Path, "write_text", lambda *a, **k: (_ for _ in ()).throw(OSError("boom"))
    )
    assert slo.remove_appid_from_steam_input_allowlist(9900620, path=alvo) == "erro"


def test_allowlist_ida_e_volta_devolve_o_arquivo_ao_estado_util(tmp_path):
    alvo = tmp_path / "steam_input_apps.txt"

    assert slo.add_appid_to_steam_input_allowlist(9942223, path=alvo) == "adicionado"
    assert slo.remove_appid_from_steam_input_allowlist(9942223, path=alvo) == "removido"
    assert slo.parse_steam_input_allowlist(alvo.read_text(encoding="utf-8")) == []
    assert slo.add_appid_to_steam_input_allowlist(9942223, path=alvo) == "adicionado"
    assert slo.parse_steam_input_allowlist(alvo.read_text(encoding="utf-8")) == [
        "9942223"
    ]


def _acoes() -> Any:
    exigir_gi_real("test_steam: importa código da janela GTK")
    from hefesto_dualsense4unix.app.actions import daemon_actions

    return daemon_actions


class TestFormatSteamJanelaRecusa:
    def test_ok_nao_e_recusa(self) -> None:
        assert _acoes().format_steam_janela_recusa("ok") is None


    def test_nao_fechou_explica_o_porque(self) -> None:
        msg = _acoes().format_steam_janela_recusa("nao_fechou")
        assert msg and "regrava o arquivo ao sair" in msg

    @pytest.mark.parametrize("torto", [None, "", "qualquer", 7])
    def test_status_desconhecido_e_recusa_honesta(self, torto: object) -> None:
        msg = _acoes().format_steam_janela_recusa(torto)
        assert msg and "Pronto" not in msg


class TestFormatFixSafe:
    def test_adiado_diz_que_adiou_e_aponta_o_botao_certo(self) -> None:
        msg = _acoes().format_fix_safe_result(
            {
                "ran": 2,
                "missing": 0,
                "steam_input": (0, "[steam-input] resultado=adiado-steam-aberta\n"),
            }
        )
        assert "NÃO foi desligado" in msg
        assert "duplo clique em «Permitir correções automáticas»" in msg
        assert "Deixar tudo pronto" not in msg

    def test_aplicado_relata_o_que_mudou(self) -> None:
        msg = _acoes().format_fix_safe_result(
            {
                "ran": 2,
                "missing": 0,
                "steam_input": (0, "[steam-input] resultado=aplicado\n"),
                "steam_input_jogos": ["Ficticio07 (appid 9931993)"],
            }
        )
        assert "Ficticio07 (appid 9931993)" in msg
        assert "voltou a ser entregue pelo Hefesto" in msg
        assert "sequestra" not in msg
        assert "Deixar tudo pronto" not in msg

    def test_erro_do_script_nao_vira_sucesso(self) -> None:
        msg = _acoes().format_fix_safe_result(
            {"ran": 2, "missing": 0, "steam_input": (1, "[steam-input] resultado=erro\n")}
        )
        assert "NÃO mudou" in msg
        assert "erro 1" in msg

    def test_scripts_ausentes(self) -> None:
        msg = _acoes().format_fix_safe_result({"ran": 0, "missing": 2, "steam_input": None})
        assert "Não encontrei os scripts" in msg

    @pytest.mark.parametrize("torto", [None, "ok", 7, []])
    def test_fora_do_contrato_e_recusa(self, torto: object) -> None:
        msg = _acoes().format_fix_safe_result(torto)
        assert "Não consegui aplicar" in msg


class TestFormatGameBroken:
    def test_adicionado_diz_o_proximo_passo(self) -> None:
        msg = _acoes().format_game_broken_result(status="adicionado", appid=9942223)
        assert "9942223" in msg
        assert "Feche e abra o jogo" in msg

    def test_ja_estava_nao_finge_novidade(self) -> None:
        msg = _acoes().format_game_broken_result(status="ja_estava", appid=9900620)
        assert "já estava marcado" in msg

    def test_sem_jogo_pede_o_que_falta(self) -> None:
        msg = _acoes().format_game_broken_result(status="sem_jogo")
        assert "Não descobri qual é o jogo" in msg

    def test_erro_nao_vira_sucesso(self) -> None:
        assert "Não consegui anotar" in _acoes().format_game_broken_result(status="erro")

    def test_nunca_pronuncia_steam_input_nem_launch_option(self) -> None:
        for status in ("adicionado", "ja_estava", "sem_jogo", "erro"):
            msg = _acoes().format_game_broken_result(status=status, appid=1)
            assert "Steam Input" not in msg
            assert "inicialização" not in msg

    def test_nao_promete_o_que_o_usuario_mediu_ao_contrario(self) -> None:
        for status in ("adicionado", "ja_estava"):
            msg = _acoes().format_game_broken_result(status=status, appid=9942223)
            assert "sai da frente" not in msg
            assert "dobrado" in msg, "o defeito que a marca cura é o dobrado"
        adicionado = _acoes().format_game_broken_result(status="adicionado", appid=9942223)
        assert "gatilhos continuam valendo" in adicionado
