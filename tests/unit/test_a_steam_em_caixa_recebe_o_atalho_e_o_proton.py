"""A Steam em Flatpak ou Snap recebe o atalho e o Proton fixado.

D-2811-A-STEAM-EM-CAIXA-RECEBE-O-ATALHO-E-O-PROTON: o Hefesto alcança a Steam em caixa. O atalho
entra no vdf da caixa (a queda para ``exec env`` o torna seguro), o wrapper e o ambiente
materializado nascem na casa que a caixa vê, o Flatpak ganha o soquete do serviço por um override
de usuário e o Proton fixado se extrai no ``compatibilitytools.d`` da caixa. O Snap estrito só entra
quando o perfil do AppArmor dele cita o serviço; sem isso vale a frase, e nada é escrito nele.

Tudo em lar de mentira: nenhuma Steam, nenhum jogo e nenhum arquivo do lar real é tocado.
"""
from __future__ import annotations

import os
import shutil
import socket
import stat
import subprocess
import tarfile
import threading
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import launch_env
from hefesto_dualsense4unix.integrations import prontuario_dos_jogos as pdj
from hefesto_dualsense4unix.integrations import proton_pin as pp
from hefesto_dualsense4unix.integrations import steam_em_caixa as sec
from hefesto_dualsense4unix.integrations import steam_launch_options as slo
from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho
from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07
from tests.conftest import exigir_caixa_do_bwrap

RAIZ = Path(__file__).resolve().parents[2]
INSTALL = (RAIZ / "install.sh").read_text(encoding="utf-8")

PINO = "GE-Proton11-7-x86_64"
_TAB = "\t"
CAIXA_FLATPAK = ".var/app/com.valvesoftware.Steam"
CAIXA_SNAP = "snap/steam/common"
OVERRIDE = ".local/share/flatpak/overrides/com.valvesoftware.Steam"


def _vdf(appids: tuple[str, ...] = ("9900620", "9931993")) -> str:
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
    """Uma Steam de verdade dentro da casa da caixa; devolve o ``localconfig.vdf``."""
    raiz = casa / relativo / ".steam/steam"
    (raiz / "config").mkdir(parents=True)
    (raiz / "steamapps").mkdir(parents=True)
    (raiz / "steam.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    conta = raiz / "userdata/12345678/config"
    conta.mkdir(parents=True)
    vdf = conta / "localconfig.vdf"
    vdf.write_text(_vdf(), encoding="utf-8")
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
    """O lar de mentira: HOME e os XDG presos nele, a Steam e o jogo fechados, o Snap sem perfil.

    Mora no runtime curto do caso: as portas do serviço cabem nos 108 bytes do ``AF_UNIX`` com
    qualquer ``TMPDIR`` de quem roda (o do fecho estourava)."""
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
    """O wrapper e o ajudante que o install pôs no ``bin`` do lar."""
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
        """MORDIDA: devolva o ``except OSError: continue`` ao ``preparar_as_caixas``."""
        vdf = _steam_na_caixa(casa, CAIXA_FLATPAK)

        def _recusa(_caixa: object) -> list[str]:
            raise OSError("disco cheio de mentira")

        monkeypatch.setattr(sec, "preparar", _recusa)

        resultado = slo.apply_wrapper_to_all_games(vdfs=[vdf])

        motivos = [x["reason"] for x in resultado["errors"]]
        assert any("disco cheio de mentira" in m for m in motivos), motivos
        assert len(resultado["applied"]) == 2


class TestOAtalhoEntraNaCaixa:
    def test_o_flatpak_recebe_o_atalho_no_vdf_e_o_wrapper_na_casa_da_caixa(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        """D-2811-A-STEAM-EM-CAIXA-RECEBE-O-ATALHO-E-O-PROTON:
        MORDIDA: devolva o pulo «sandbox» no ``apply_wrapper_to_all_games``."""
        vdf = _steam_na_caixa(casa, CAIXA_FLATPAK)

        resultado = slo.apply_wrapper_to_all_games(vdfs=[vdf])

        assert [x["appid"] for x in resultado["applied"]] == ["9900620", "9931993"]
        assert resultado["skipped"] == [] and resultado["errors"] == []
        assert vdf.read_text(encoding="utf-8").count(slo._vdf_escape(slo.WRAPPER_PREFIX)) == 2
        copia = casa / CAIXA_FLATPAK / sec.BIN_RELATIVO / "hefesto-launch"
        assert copia.read_bytes() == wrapper_do_lar.read_bytes()
        assert copia.stat().st_mode & stat.S_IXUSR
        assert (casa / CAIXA_FLATPAK / sec.BIN_RELATIVO / "arquivo_de_terceiro.py").is_file()
        assert (casa / CAIXA_FLATPAK / sec.AMBIENTE_RELATIVO).is_dir()

    def test_o_wrapper_da_caixa_acompanha_o_do_lar_a_cada_apply(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        """O install reaplica a cada versão: a cópia da caixa não fica para trás."""
        vdf = _steam_na_caixa(casa, CAIXA_FLATPAK)
        slo.apply_wrapper_to_all_games(vdfs=[vdf])
        wrapper_do_lar.write_text("#!/bin/sh\n# versão nova\n", encoding="utf-8")

        slo.apply_wrapper_to_all_games(vdfs=[vdf])

        copia = casa / CAIXA_FLATPAK / sec.BIN_RELATIVO / "hefesto-launch"
        assert "versão nova" in copia.read_text(encoding="utf-8")

    def test_o_flatpak_ganha_o_soquete_no_override_sem_tocar_no_resto(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        """O override de usuário que já existia segue de pé; o nosso item entra uma vez só."""
        vdf = _steam_na_caixa(casa, CAIXA_FLATPAK)
        arquivo = casa / OVERRIDE
        arquivo.parent.mkdir(parents=True)
        arquivo.write_text(
            "[Context]\nshared=network;\nfilesystems=xdg-download;\n\n"
            "[Environment]\nFOO=bar\n", encoding="utf-8")

        slo.apply_wrapper_to_all_games(vdfs=[vdf])
        slo.apply_wrapper_to_all_games(vdfs=[vdf])

        texto = arquivo.read_text(encoding="utf-8")
        assert "filesystems=xdg-download;xdg-run/hefesto-dualsense4unix/caixa;" in texto
        assert texto.count("xdg-run/hefesto-dualsense4unix") == 1
        assert "shared=network;" in texto and "FOO=bar" in texto

    def test_o_flatpak_sem_override_nasce_com_o_soquete(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        vdf = _steam_na_caixa(casa, CAIXA_FLATPAK)

        slo.apply_wrapper_to_all_games(vdfs=[vdf])

        assert (casa / OVERRIDE).read_text(encoding="utf-8") == (
            "[Context]\nfilesystems=xdg-run/hefesto-dualsense4unix/caixa;\n")

    def test_o_override_de_antes_troca_a_pasta_inteira_pela_porta_da_caixa(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        """MORDIDA: devolva ``SOQUETE_DO_SERVICO = "xdg-run/hefesto-dualsense4unix"``."""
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

    def test_o_uninstall_recolhe_a_caixa_e_deixa_o_que_nao_e_nosso(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        vdf = _steam_na_caixa(casa, CAIXA_FLATPAK)
        arquivo = casa / OVERRIDE
        arquivo.parent.mkdir(parents=True)
        arquivo.write_text("[Context]\nshared=network;\n", encoding="utf-8")
        slo.apply_wrapper_to_all_games(vdfs=[vdf])
        assert "xdg-run/hefesto-dualsense4unix/caixa" in arquivo.read_text(encoding="utf-8")

        rc = slo.main(["--strip", "--vdf", str(vdf)])

        assert rc == 0
        assert slo.WRAPPER_PREFIX not in vdf.read_text(encoding="utf-8")
        assert not (casa / CAIXA_FLATPAK / ".local/share/hefesto-dualsense4unix").exists()
        assert not (casa / CAIXA_FLATPAK / ".local/state/hefesto-dualsense4unix").exists()
        assert arquivo.read_text(encoding="utf-8") == "[Context]\nshared=network;\n"

    def test_o_override_so_nosso_some_com_o_uninstall(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        vdf = _steam_na_caixa(casa, CAIXA_FLATPAK)
        slo.apply_wrapper_to_all_games(vdfs=[vdf])
        assert (casa / OVERRIDE).is_file()

        slo.main(["--strip", "--vdf", str(vdf)])

        assert not (casa / OVERRIDE).exists()

    def test_excluir_um_jogo_tira_o_atalho_dele_tambem_na_caixa(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        vdf = _steam_na_caixa(casa, CAIXA_FLATPAK)
        slo.apply_wrapper_to_all_games(vdfs=[vdf])

        resultado = slo.tirar_o_atalho_dos_jogos(["9900620"], vdfs=[vdf])

        assert [x["appid"] for x in resultado["removed"]] == ["9900620"]
        assert resultado["skipped"] == []
        texto = vdf.read_text(encoding="utf-8")
        assert texto.count(slo._vdf_escape(slo.WRAPPER_PREFIX)) == 1


class TestOSnapEstrito:
    def test_sem_o_perfil_o_snap_fica_de_fora_e_nada_e_escrito(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        """MORDIDA: faça ``a_caixa_recusa`` devolver sempre False e o Snap passa a ser escrito."""
        vdf = _steam_na_caixa(casa, CAIXA_SNAP)
        original = vdf.read_text(encoding="utf-8")

        resultado = slo.apply_wrapper_to_all_games(vdfs=[vdf])

        assert resultado["applied"] == []
        assert resultado["skipped"] == [{"vdf": str(vdf), "appid": "", "reason": "sandbox"}]
        assert vdf.read_text(encoding="utf-8") == original
        assert not (casa / CAIXA_SNAP / ".local").exists()
        assert sec.frase_de_quem_recusa(casa) == sec.FRASE_DO_SNAP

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
            _vdf(("9931993",)).replace(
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
        """MORDIDA: tire a chamada ``_espelhar_nas_caixas`` da parte de fora do lançamento."""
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
        """MORDIDA: tire o ``_espelhar_nas_caixas`` da parte de fora do lançamento."""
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
        """O ensaio da suíte tem o próprio estado: ele nunca escreve na caixa de quem roda."""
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
        """MORDIDA: tire o ramo da caixa do ``default_steam_root``."""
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
    """O ``compatibilitytools.d`` da caixa só recebe: o host nunca lê nem aponta Proton ali."""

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
        """MORDIDA: tire o ``mora_na_caixa`` da vista do ``_o_pino_que_a_casa_ve``."""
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
        """D-2911-O-PROTON-DA-CAIXA-NUNCA-E-FONTE-DO-HOST:
        MORDIDA: tire o ``mora_na_caixa`` do ``pino_que_vale_ou_motivo``."""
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
        """MORDIDA: tire o ``_o_aviso_da_steam_em_caixa`` da fila."""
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
            _vdf(("9900620",)).replace(
                f'{_TAB * 6}"playtime"{_TAB * 2}"42"',
                f'{_TAB * 6}"LaunchOptions"{_TAB * 2}"MANGOHUD=1 %command%"'),
            encoding="utf-8")

        censo = pdj.levantar_censo(casa, allowlist=[], examinar=False, pontes={})

        assert censo.erros == []

    def test_o_install_diz_a_frase_do_snap_e_nao_manda_o_flatpak_para_o_cache(self) -> None:
        assert "steam_em_caixa.py\" --frase" in INSTALL
        assert "Steam Flatpak/Snap fica inteira de fora" not in INSTALL
        assert "a Steam do Snap desta máquina não deixa o Hefesto fixar o Proton" in INSTALL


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
    """O override lido como o Flatpak o lê (keyfile, ``[Context]``), sem o parser do produto."""
    import configparser

    leitor = configparser.ConfigParser(interpolation=None)
    leitor.optionxform = str  # type: ignore[assignment,method-assign]
    leitor.read(lar / ".local/share/flatpak/overrides/com.valvesoftware.Steam", encoding="utf-8")
    return [x for x in leitor.get("Context", "filesystems", fallback="").split(";") if x]


class TestOAtalhoRodaDentroDaCaixa:
    """O atalho de mentira roda num ``bwrap`` com as vistas da caixa: o ``$HOME`` da caixa e, só no
    Flatpak com o override, o ``xdg-run`` do serviço."""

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
        """MORDIDA: devolva ``SOQUETE_DO_SERVICO = "xdg-run/hefesto-dualsense4unix"``."""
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
        """A queda do atalho: ``exec env``. Pior caso, o jogo abre; nunca o launch quebra."""
        _steam_na_caixa(casa, CAIXA_FLATPAK)

        saida = self._rodar_na_caixa(
            casa, ["sh", "-c", slo._WRAPPER_INNER, "hefesto-launch", "echo", "jogo"])

        assert saida == "jogo\n"


class TestACaixaNaoLevaAEscritaParaFora:
    """O lar da caixa é escrito pela Steam e pelos jogos: o Hefesto não segue link plantado nele."""

    def _caixa(self, casa: Path) -> sec.Caixa:
        caixa = sec.caixa_do_vdf(_steam_na_caixa(casa, CAIXA_FLATPAK))
        assert caixa is not None
        return caixa

    def test_o_link_no_lugar_do_temporario_nao_escreve_no_host(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        """MORDIDA: devolva ao ``_atomico`` o temporário de nome fixo do ``write_bytes``."""
        caixa = self._caixa(casa)
        alvo = casa / "do-host.txt"
        alvo.write_text("do host\n", encoding="utf-8")
        caixa.bin.mkdir(parents=True)
        for nome in ("hefesto-launch", "arquivo_de_terceiro.py"):
            (caixa.bin / f"{nome}.tmp-hefesto").symlink_to(alvo)
        (caixa.bin / "hefesto-launch").symlink_to(alvo)

        sec.preparar(caixa)

        assert alvo.read_text(encoding="utf-8") == "do host\n"
        assert not (caixa.bin / "hefesto-launch").is_symlink()
        assert (caixa.bin / "hefesto-launch").read_bytes() == wrapper_do_lar.read_bytes()

    def test_a_pasta_da_caixa_apontada_para_fora_recusa_e_nao_escreve_no_host(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        """MORDIDA: devolva ao ``_atomico`` o ``mkdir(parents=True)`` que atravessa link."""
        caixa = self._caixa(casa)
        fora = casa / "fora-da-caixa"
        fora.mkdir()
        (caixa.casa / ".local").mkdir(parents=True, exist_ok=True)
        (caixa.casa / ".local/share").symlink_to(fora)

        with pytest.raises(OSError):
            sec.preparar(caixa)

        assert list(fora.iterdir()) == []

    def test_o_estado_da_caixa_apontado_para_fora_nao_recebe_o_ambiente(self, casa: Path) -> None:
        """MORDIDA: devolva o ``caixa.ambiente.mkdir(parents=True)`` ao ``espelhar_o_ambiente``."""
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


class TestODesfazerNaoAtravessaLinkDaCaixa:
    """O uninstall apaga só o que o Hefesto pôs na caixa, e nunca por um link plantado na caixa."""

    def test_o_local_share_apontado_para_o_host_recusa_e_nao_apaga_o_host(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        """MORDIDA: devolva ao ``recolher`` o ``rmtree`` sobre ``casa / relativo``."""
        caixa = sec.caixa_do_vdf(_steam_na_caixa(casa, CAIXA_FLATPAK))
        assert caixa is not None
        do_host = casa / "dados-do-host"
        (do_host / sec.NOME_DO_PRODUTO).mkdir(parents=True)
        (do_host / sec.NOME_DO_PRODUTO / "perfil.json").write_text("{}\n", encoding="utf-8")
        (caixa.casa / ".local").mkdir(parents=True, exist_ok=True)
        (caixa.casa / ".local/share").symlink_to(do_host)

        with pytest.raises(OSError):
            sec.recolher(caixa)

        assert (do_host / sec.NOME_DO_PRODUTO / "perfil.json").read_text(encoding="utf-8") == "{}\n"

    def test_o_link_dentro_da_arvore_sai_e_o_alvo_dele_fica(
        self, casa: Path, wrapper_do_lar: Path
    ) -> None:
        caixa = sec.caixa_do_vdf(_steam_na_caixa(casa, CAIXA_FLATPAK))
        assert caixa is not None
        sec.preparar(caixa)
        do_host = casa / "outra-pasta-do-host"
        do_host.mkdir()
        (do_host / "guardado.txt").write_text("fica\n", encoding="utf-8")
        (caixa.bin / "atalho").symlink_to(do_host)

        sec.recolher(caixa)

        assert not (caixa.casa / ".local/share" / sec.NOME_DO_PRODUTO).exists()
        assert (do_host / "guardado.txt").read_text(encoding="utf-8") == "fica\n"


class TestAPortaDaCaixaSoDaOAmbiente:
    """O serviço abre ao lado do socket a porta que a caixa alcança: só o ambiente do lançamento."""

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

    def test_a_porta_da_caixa_de_mentira_cabe_no_af_unix_com_folga(self, casa: Path) -> None:
        """O lar mora no runtime curto do caso: a porta mede 85 bytes no lote e 93 no fecho; no
        berço do ``TMPDIR`` dava 102 e 108, e o fecho de 02/12 reprovou: ``AF_UNIX path too long``.

        MORDIDA: devolva o lar a ``tempfile.mkdtemp(prefix="hc")``."""
        porta = self._servidor(casa).socket_da_caixa
        assert len(os.fsencode(porta)) <= 100, porta

    def test_a_porta_da_caixa_atende_so_o_status_e_devolve_so_o_ambiente(
        self, casa: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """D-2911-A-CAIXA-DA-STEAM-SO-VE-A-PORTA-MINIMA:
        MORDIDA: dê à porta da caixa o dispatcher inteiro (``metodos=None``)."""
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
