from __future__ import annotations

import csv
import os
import struct
import time
from pathlib import Path
from types import SimpleNamespace
import pytest
from hefesto_dualsense4unix.integrations import correcoes_de_video as video
from hefesto_dualsense4unix.integrations import opcoes_por_jogo as opj
from hefesto_dualsense4unix.integrations import steam_launch_options as slo
import contextlib
import functools
import hashlib
import io
import json
import shutil
import socket
import tarfile
import threading
from typing import Any
from hefesto_dualsense4unix.app.actions import atualizador as at
from hefesto_dualsense4unix.app.actions import pecas_do_atualizador as pa
from hefesto_dualsense4unix.app.actions import troca_no_fim_do_jogo as troca
from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
from hefesto_dualsense4unix.integrations import proton_pin as pp
from hefesto_dualsense4unix.interface import atualizacoes as tela
from tests.unit.apoio_o_fixar_proton_desinstala_as_que_sobram import _vdf
from hefesto_dualsense4unix.integrations import camadas_vulkan as cv
from collections.abc import Callable
import typer
from hefesto_dualsense4unix.cli import cmd_doctor
from hefesto_dualsense4unix.integrations import qualificar_proton as qp
import http.server
from collections.abc import Iterator
import shlex
import sys
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import PINO
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import _config_vdf
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import _mapa
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import download_local  # noqa: F401
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import lar  # noqa: F401
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import mesa  # noqa: F401
from tests.unit import apoio_o_pino_chega_a_qualquer_computador as _apoio_o_pino_chega_a_qualquer_computador
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import _pino_na
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import _steam_de_verdade
import textwrap
from hefesto_dualsense4unix.integrations import jogos_locais
from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import _jogo
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import _tarball
from tests.conftest import exigir_caixa_do_bwrap
from hefesto_dualsense4unix.integrations import cache_da_placa as cdp, shaders_da_steam as sds
import importlib.util
from tests.unit.apoio_o_fixar_proton_desinstala_as_que_sobram import PINO as PINO_P11
from tests.unit.apoio_o_fixar_proton_desinstala_as_que_sobram import _mapa as _mapa_p11
from tests.unit.apoio_o_fixar_proton_desinstala_as_que_sobram import _nomes
from tests.unit.apoio_o_fixar_proton_desinstala_as_que_sobram import steam as _casa_com_steam
import subprocess
from hefesto_dualsense4unix.integrations import contratos_de_fora as cf
from tests.conftest import exigir_gi_real
from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07, atualizacoes as gestos
import argparse


RAIZ = Path(__file__).resolve().parents[2]


CONTA = "1234"


STEAMID64 = str(76561197960265728 + int(CONTA))


SISTER = "5393560"


OUTRO = "5393561"


ANGLE = {
    "rendering/renderer/rendering_method": "gl_compatibility",
    "rendering/gl_compatibility/driver.windows": "opengl3_angle",
}


D3D12 = {
    "rendering/renderer/rendering_method": "forward_plus",
    "rendering/rendering_device/driver.windows": "d3d12",
}


GRAU_1 = "%command% --rendering-driver opengl3"


GRAU_2 = "PROTON_USE_WINED3D=1 %command%"


NVIDIA = (0x10DE, 0x2882)


INTEL_SKYLAKE = (0x8086, 0x1912)


AMD = (0x1002, 0x73DF)


def pck_de_mentira(
    config: dict[str, str | bool],
    *,
    cifrado: bool = False,
    maior: int = 4,
    menor: int = 4,
    remendo: int = 1,
    com_enchimento: bool = False,
) -> bytes:
    corpo = b"ECFG" + struct.pack("<I", len(config))
    for chave, valor in config.items():
        nome = chave.encode()
        if isinstance(valor, bool):
            variante = struct.pack("<II", 1, int(valor))
        else:
            texto = valor.encode()
            variante = struct.pack("<II", 4, len(texto)) + texto + b"\0" * ((-len(texto)) % 4)
        corpo += struct.pack("<I", len(nome)) + nome
        if com_enchimento:
            corpo += b"\0" * ((-len(nome)) % 4)
        corpo += struct.pack("<I", len(variante)) + variante
    cabeca = b"GDPC" + struct.pack("<IIIII", 2, maior, menor, remendo, int(cifrado))
    return cabeca + b"\0" * 64 + corpo + b"\0" * 32


def vdf_com_blocos(blocos: dict[str, str]) -> str:
    jogos = "".join(
        f'\t\t\t\t\t"{a}"\n\t\t\t\t\t{{\n\t\t\t\t\t\t"LaunchOptions"\t\t"{slo._vdf_escape(o)}"\n'
        "\t\t\t\t\t}\n"
        for a, o in blocos.items()
    )
    return (
        '"UserLocalConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n'
        f'\t\t\t{{\n\t\t\t\t"apps"\n\t\t\t\t{{\n{jogos}\t\t\t\t}}\n\t\t\t}}\n\t\t}}\n\t}}\n}}\n'
    )


class Casa:
    def __init__(self, raiz: Path) -> None:
        self.home = raiz / "casa"
        self.config = self.home / ".config"
        self.estado = self.home / ".local" / "state"
        self.steam = self.home / ".steam" / "steam"
        self.steamapps = self.steam / "steamapps"
        self.drm = raiz / "drm"
        self.vdf = self.steam / "userdata" / CONTA / "config" / "localconfig.vdf"
        self.vdf.parent.mkdir(parents=True)
        self.escreve_vdf({})
        (self.steam / "config").mkdir()
        (self.steam / "config" / "loginusers.vdf").write_text(
            f'"users"\n{{\n\t"{STEAMID64}"\n\t{{\n\t\t"MostRecent"\t\t"1"\n\t}}\n}}\n',
            encoding="utf-8",
        )
        self.com_proton()
        self.steamapps.mkdir()
        self.config.mkdir(parents=True)
        self.placas(NVIDIA)

    def escreve_vdf(self, blocos: dict[str, str]) -> None:
        self.vdf.write_text(vdf_com_blocos(blocos), encoding="utf-8")

    def com_proton(self, ferramenta: str = "proton_experimental") -> None:
        mapeamento = (
            f'\t\t\t\t\t"0"\n\t\t\t\t\t{{\n\t\t\t\t\t\t"name"\t\t"{ferramenta}"\n'
            '\t\t\t\t\t\t"config"\t\t""\n\t\t\t\t\t\t"priority"\t\t"75"\n\t\t\t\t\t}\n'
            if ferramenta
            else ""
        )
        (self.steam / "config" / "config.vdf").write_text(
            '"InstallConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n'
            '\t\t\t{\n\t\t\t\t"CompatToolMapping"\n\t\t\t\t{\n'
            f"{mapeamento}\t\t\t\t}}\n\t\t\t}}\n\t\t}}\n\t}}\n}}\n",
            encoding="utf-8",
        )

    def placas(self, *placas: tuple[int, int]) -> None:
        for numero, (vendor, device) in enumerate(placas):
            pasta = self.drm / f"card{numero}" / "device"
            pasta.mkdir(parents=True, exist_ok=True)
            (pasta / "vendor").write_text(f"{vendor:#06x}\n", encoding="utf-8")
            (pasta / "device").write_text(f"{device:#06x}\n", encoding="utf-8")

    def instala(
        self, appid: str, nome: str, config: dict[str, str | bool] | None = None, **opcoes: object
    ) -> Path:
        (self.steamapps / f"appmanifest_{appid}.acf").write_text(
            f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{nome}"\n'
            f'\t"installdir"\t\t"{nome}"\n}}\n',
            encoding="utf-8",
        )
        pasta = self.steamapps / "common" / nome
        pasta.mkdir(parents=True)
        (pasta / f"{nome}.exe").write_bytes(b"MZ" + b"\0" * 64)
        if config is not None:
            (pasta / f"{nome}.pck").write_bytes(pck_de_mentira(config, **opcoes))  # type: ignore[arg-type]
        return pasta

    def tabela(self) -> dict[str, str]:
        return opj.ler(self.config)

    def escreve_tabela(self, **jogos: str) -> None:
        opj.gravar({a.removeprefix("j"): o for a, o in jogos.items()}, self.config)

    def manter(self, **extra: object) -> dict:
        return video.manter(
            self.home, config_home=self.config, estado_home=self.estado, drm=self.drm, **extra
        )  # type: ignore[arg-type]

    def aplicar(self) -> dict:
        return opj.aplicar(self.home, config_home=self.config, estado_home=self.estado)  # type: ignore[return-value]

    def concluir(self) -> list[dict]:
        return video.concluir(config_home=self.config, estado_home=self.estado)

    def registro(self) -> dict:
        return video.ler_o_registro(self.estado)

    def linha_no_vdf(self, appid: str) -> list[str]:
        lidas = opj.opcoes_lidas_do_jogo(self.vdf.read_text(encoding="utf-8"), appid)
        return [slo._vdf_unescape(v) for v in lidas]


@pytest.fixture
def casa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Casa:
    c = Casa(tmp_path)
    monkeypatch.setenv("HOME", str(c.home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(c.config))
    monkeypatch.setenv("XDG_STATE_HOME", str(c.estado))
    monkeypatch.setattr(opj, "steam_running", lambda: False)
    monkeypatch.setattr(opj, "steam_game_running", lambda: False)
    monkeypatch.setattr(opj, "ler_jogos_sem_wrapper", lambda *_a, **_k: [])
    monkeypatch.setattr(video, "ler_jogos_sem_wrapper", lambda *_a, **_k: [])
    return c


def _acoes(resultado: dict) -> list[tuple[str, str]]:
    return [(a["appid"], a["feito"]) for a in resultado["atos"]]


def test_o_pck_se_le_com_e_sem_enchimento_na_chave_e_o_cifrado_e_nao_sei(tmp_path: Path) -> None:
    for enchimento in (False, True):
        arquivo = tmp_path / f"a{enchimento}.pck"
        arquivo.write_bytes(pck_de_mentira({**ANGLE, "debug/x": True}, com_enchimento=enchimento))
        (projeto,) = video.projetos_do_pck(arquivo)
        assert projeto.versao == (4, 4, 1)
        assert projeto.config == {**ANGLE, "debug/x": "true"}
    cifrado = tmp_path / "c.pck"
    cifrado.write_bytes(pck_de_mentira(ANGLE, cifrado=True))
    (lido,) = video.projetos_do_pck(cifrado)
    assert lido.config is None
    antigo = tmp_path / "g3.pck"
    antigo.write_bytes(pck_de_mentira(ANGLE, maior=3, menor=5, remendo=0))
    assert video.projetos_do_pck(antigo) == []
    (tmp_path / "x.pck").write_bytes(("isto não é pck" * 20).encode())
    assert video.projetos_do_pck(tmp_path / "x.pck") == []


def test_o_pck_embutido_no_fim_do_exe_tambem_se_le(tmp_path: Path) -> None:
    pacote = pck_de_mentira(ANGLE)
    exe = tmp_path / "Jogo.exe"
    exe.write_bytes(
        b"MZ" + b"ECFG" * 8 + b"\0" * 100 + pacote + struct.pack("<Q", len(pacote)) + b"GDPC"
    )
    (projeto,) = video.projetos_do_pck(exe, embutido=True)
    assert projeto.config == ANGLE
    assert [p.pck for p in video.projetos_do_jogo(tmp_path)] == [exe]


def test_o_dado_traz_as_regras_com_fonte_e_o_texto_bate_com_o_lugar() -> None:
    lista = video.regras()
    assert {r.id for r in lista} == {"godot4-angle", "godot4-d3d12-amd", "godot4-angle-pela-placa"}
    angle = next(r for r in lista if r.id == "godot4-angle")
    assert [(d.degrau, d.texto) for d in angle.degraus] == [(1, GRAU_1), (2, GRAU_2)]
    for regra in lista:
        for degrau in regra.degraus:
            assert degrau.fonte and degrau.confianca
            partes = degrau.texto.split("%command%")
            assert len(partes) == 2
            assert bool(partes[1].strip()) == (degrau.lugar == "depois")
            assert bool(partes[0].strip()) == (degrau.lugar == "antes")
    with (RAIZ / "docs/data/correcoes-de-video.csv").open(encoding="utf-8") as arquivo:
        cabecalho = next(lin for lin in csv.reader(x for x in arquivo if not x.startswith("#")))
    assert cabecalho[:5] == ["id", "motor", "versao_minima", "chaves", "degrau"]


def test_o_jogo_novo_recebe_o_primeiro_degrau_na_tabela_e_no_vdf(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    resultado = casa.manter()
    assert resultado["status"] == "ok"
    assert _acoes(resultado) == [(SISTER, "posta")]
    assert casa.tabela() == {SISTER: GRAU_1}
    entrada = casa.registro()["jogos"][SISTER]
    assert entrada["regra"] == "godot4-angle" and entrada["degrau"] == 1
    assert entrada["origem"] == "regra" and entrada["linha"] == GRAU_1
    assert entrada["assinatura"]["motor"] == "godot 4.4.1"
    relato = casa.aplicar()
    assert relato["status"] == opj.APLICADO, relato
    (viva,) = casa.linha_no_vdf(SISTER)
    assert viva == slo.com_o_atalho(GRAU_1)
    assert "--rendering-driver opengl3" in viva and slo.tem_o_atalho(viva)


def test_o_jogo_ja_instalado_com_bloco_entra_pelo_mesmo_laco(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.escreve_vdf({SISTER: slo.WRAPPER_LAUNCH})
    assert _acoes(casa.manter()) == [(SISTER, "posta")]
    assert casa.aplicar()["status"] == opj.APLICADO
    assert casa.linha_no_vdf(SISTER) == [slo.com_o_atalho(GRAU_1)]
    assert _acoes(casa.manter()) == []


def test_o_jogo_fora_do_atalho_recebe_a_correcao_sem_o_atalho(
    casa: Casa, monkeypatch: pytest.MonkeyPatch
) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    monkeypatch.setattr(opj, "ler_jogos_sem_wrapper", lambda *_a, **_k: [SISTER])
    casa.manter()
    assert casa.aplicar()["status"] == opj.APLICADO
    assert casa.linha_no_vdf(SISTER) == [GRAU_1]


def test_com_a_steam_aberta_a_tabela_ja_tem_a_linha_e_o_vdf_espera(
    casa: Casa, monkeypatch: pytest.MonkeyPatch
) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.escreve_vdf({SISTER: slo.WRAPPER_LAUNCH})
    antes = casa.vdf.read_text(encoding="utf-8")
    monkeypatch.setattr(opj, "steam_running", lambda: True)
    casa.manter()
    assert casa.tabela() == {SISTER: GRAU_1}
    assert casa.aplicar()["status"] == opj.ADIADO_STEAM
    assert casa.vdf.read_text(encoding="utf-8") == antes
    monkeypatch.setattr(opj, "steam_running", lambda: False)
    assert casa.aplicar()["status"] == opj.APLICADO
    assert casa.linha_no_vdf(SISTER) == [slo.com_o_atalho(GRAU_1)]


def test_a_linha_que_a_pessoa_escreveu_na_tabela_vence_e_nada_se_acrescenta(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.escreve_tabela(**{f"j{SISTER}": "MANGOHUD=1 %command%"})
    bytes_antes = opj.tabela_path(casa.config).read_bytes()
    resultado = casa.manter()
    assert _acoes(resultado) == [(SISTER, "linha_sua")]
    assert opj.tabela_path(casa.config).read_bytes() == bytes_antes
    assert casa.registro()["jogos"] == {}
    assert not video.caminho_do_registro(casa.estado).exists()


def test_a_opcao_de_video_escrita_no_campo_da_steam_vence(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.instala(OUTRO, "Outro", ANGLE)
    casa.escreve_vdf(
        {
            SISTER: slo.com_o_atalho("%command% --rendering-driver opengl3"),
            OUTRO: slo.com_o_atalho("PROTON_USE_WINED3D=1 %command%"),
        }
    )
    resultado = casa.manter()
    assert sorted(_acoes(resultado)) == [(SISTER, "ja_tem_video"), (OUTRO, "ja_tem_video")]
    assert casa.tabela() == {}


def test_a_linha_identica_a_de_um_degrau_e_adotada_sem_mexer_na_tabela(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.escreve_tabela(**{f"j{SISTER}": GRAU_1})
    bytes_antes = opj.tabela_path(casa.config).read_bytes()
    assert _acoes(casa.manter()) == [(SISTER, "adotada")]
    assert opj.tabela_path(casa.config).read_bytes() == bytes_antes
    entrada = casa.registro()["jogos"][SISTER]
    assert entrada["origem"] == "adotada" and entrada["degrau"] == 1
    assert _acoes(casa.manter()) == []


def test_a_pessoa_que_editou_a_linha_automatica_leva_a_linha_e_a_regra_nao_volta(
    casa: Casa,
) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.manter()
    casa.escreve_tabela(**{f"j{SISTER}": "%command% --rendering-driver opengl3 -windowed"})
    assert _acoes(casa.manter()) == [(SISTER, "solta")]
    assert casa.registro()["jogos"] == {}
    assert _acoes(casa.manter()) == [(SISTER, "linha_sua")]
    assert casa.tabela() == {SISTER: "%command% --rendering-driver opengl3 -windowed"}


def test_a_pessoa_que_tirou_a_linha_deixa_a_lapide_e_so_a_mao_de_quem_joga_a_tira(
    casa: Casa,
) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.manter()
    opj.tirar(SISTER, casa.config, casa.estado)
    assert _acoes(casa.manter()) == [(SISTER, "lapide")]
    assert "godot4-angle" in casa.registro()["lapides"][SISTER]
    assert casa.registro()["jogos"] == {}
    assert _acoes(casa.manter()) == [(SISTER, "lapide_antiga")]
    assert casa.tabela() == {}
    assert video.liberar(SISTER, estado_home=casa.estado)
    assert _acoes(casa.manter()) == [(SISTER, "posta")]


def test_a_placa_intel_da_lista_comeca_no_segundo_degrau_e_a_nvidia_no_primeiro(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.placas(NVIDIA, INTEL_SKYLAKE)
    casa.manter()
    assert casa.tabela() == {SISTER: GRAU_2}
    assert casa.registro()["jogos"][SISTER]["degrau"] == 2
    assert video.placa_serve("exceto-lista-angle", [NVIDIA])
    assert not video.placa_serve("exceto-lista-angle", [INTEL_SKYLAKE])
    assert video.placa_serve("exceto-lista-angle", [(0x8086, 0x5912)])


def test_a_regra_do_d3d12_so_vale_com_placa_amd(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", D3D12)
    assert casa.manter()["atos"] == []
    assert casa.tabela() == {}
    casa.placas(AMD)
    casa.manter()
    assert casa.tabela() == {SISTER: "%command% --rendering-driver vulkan"}
    assert casa.registro()["jogos"][SISTER]["regra"] == "godot4-d3d12-amd"


def test_o_jogo_que_nao_casa_nao_recebe_nada(casa: Casa) -> None:
    casa.instala(
        "1",
        "NativoGl",
        {
            "rendering/renderer/rendering_method": "gl_compatibility",
            "rendering/gl_compatibility/driver.windows": "opengl3",
        },
    )
    casa.instala("2", "SemPck")
    casa.instala("3", "Cifrado", ANGLE, cifrado=True)
    casa.instala("4", "Godot3", ANGLE, maior=3, menor=5, remendo=0)
    pasta = casa.instala("5", "ComOverride", ANGLE)
    (pasta / "override.cfg").write_text(
        '[rendering]\ngl_compatibility/driver="opengl3"\n', encoding="utf-8"
    )
    casa.instala("6", "Forward", {"rendering/renderer/rendering_method": "forward_plus"})
    assert casa.manter()["atos"] == []
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.com_proton("")
    assert casa.manter()["atos"] == []
    assert casa.tabela() == {}


def test_o_dado_do_log_so_avanca_com_o_log_novo_que_diz_angle(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.escreve_vdf({SISTER: slo.WRAPPER_LAUNCH})
    casa.manter()
    casa.aplicar()
    log = (
        casa.steamapps
        / "compatdata"
        / SISTER
        / "pfx/drive_c/users/steamuser/AppData/Roaming"
        / "Godot/app_userdata/SisterFall/logs/godot.log"
    )
    log.parent.mkdir(parents=True)
    futuro = time.time() + 60
    log.write_text("", encoding="utf-8")
    os.utime(log, (futuro, futuro))
    assert casa.manter()["atos"] == []
    log.write_text("OpenGL API 3.3.0 NVIDIA 570 - Compatibility\n", encoding="utf-8")
    os.utime(log, (futuro, futuro))
    assert casa.manter()["atos"] == []
    log.write_text("OpenGL API OpenGL ES 3.0.0 (ANGLE 2.1)\n", encoding="utf-8")
    os.utime(log, (futuro - 7200, futuro - 7200))
    assert casa.manter()["atos"] == []
    os.utime(log, (futuro, futuro))
    resultado = casa.manter()
    assert _acoes(resultado) == [(SISTER, "avancou")]
    assert casa.tabela() == {SISTER: GRAU_2}
    assert casa.registro()["jogos"][SISTER]["degrau"] == 2
    assert casa.aplicar()["status"] == opj.APLICADO
    (viva,) = casa.linha_no_vdf(SISTER)
    assert "PROTON_USE_WINED3D=1" in viva and "--rendering-driver" not in viva
    assert casa.manter()["atos"] == []


def test_a_mao_passa_ao_degrau_seguinte_e_no_ultimo_diz_que_nao_ha_outro(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.manter()
    args = {"config_home": casa.config, "estado_home": casa.estado, "drm": casa.drm}
    assert video.proxima(SISTER, casa.home, **args) == "avancou"
    assert casa.tabela() == {SISTER: GRAU_2}
    assert video.proxima(SISTER, casa.home, **args) == "ultimo_degrau"
    assert video.proxima(OUTRO, casa.home, **args) == "sem_registro"


def test_o_interruptor_geral_desfaz_o_da_regra_e_deixa_o_adotado(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.instala(OUTRO, "Outro", ANGLE)
    casa.escreve_tabela(**{f"j{OUTRO}": GRAU_1})
    casa.escreve_vdf({SISTER: slo.WRAPPER_LAUNCH, OUTRO: slo.WRAPPER_LAUNCH})
    casa.manter()
    assert casa.aplicar()["status"] == opj.APLICADO
    assert casa.registro()["jogos"][OUTRO]["origem"] == "adotada"
    video.caminho_do_interruptor_de_video(casa.config).parent.mkdir(parents=True, exist_ok=True)
    video.caminho_do_interruptor_de_video(casa.config).write_text("desligado\n", encoding="utf-8")
    assert _acoes(casa.manter()) == [(SISTER, "desfeita")]
    assert casa.tabela()[SISTER] == "%command%"
    assert casa.aplicar()["status"] == opj.APLICADO
    assert [a["feito"] for a in casa.concluir()] == ["fechada"]
    assert casa.tabela() == {OUTRO: GRAU_1}
    assert casa.linha_no_vdf(SISTER) == [slo.WRAPPER_LAUNCH]
    assert casa.linha_no_vdf(OUTRO) == [slo.com_o_atalho(GRAU_1)]
    assert set(casa.registro()["jogos"]) == {OUTRO}
    assert _acoes(casa.manter()) == []


def test_o_desfazer_por_jogo_tira_a_linha_do_vdf_deixa_a_lapide_e_o_resto_da_linha_da_pessoa(
    casa: Casa,
) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.escreve_vdf({SISTER: slo.WRAPPER_LAUNCH})
    casa.manter()
    casa.aplicar()
    texto = casa.vdf.read_text(encoding="utf-8")
    casa.vdf.write_text(
        texto.replace("%command% --rendering-driver", "MANGOHUD=1 %command% --rendering-driver"),
        encoding="utf-8",
    )
    assert (
        video.tirar(SISTER, casa.home, config_home=casa.config, estado_home=casa.estado)
        == "desfeita"
    )
    assert casa.aplicar()["status"] == opj.APLICADO
    (viva,) = casa.linha_no_vdf(SISTER)
    assert "--rendering-driver" not in viva and "MANGOHUD=1" in viva
    assert [a["feito"] for a in casa.concluir()] == ["fechada"]
    assert casa.tabela() == {}
    assert "godot4-angle" in casa.registro()["lapides"][SISTER]
    assert _acoes(casa.manter()) == [(SISTER, "lapide_antiga")]
    assert (
        video.tirar(SISTER, casa.home, config_home=casa.config, estado_home=casa.estado)
        == "sem_registro"
    )


def test_o_jogo_que_atualiza_e_deixa_de_casar_perde_a_linha_da_regra(casa: Casa) -> None:
    pasta = casa.instala(SISTER, "SisterFall", ANGLE)
    casa.escreve_vdf({SISTER: slo.WRAPPER_LAUNCH})
    casa.manter()
    casa.aplicar()
    (pasta / "SisterFall.pck").write_bytes(
        pck_de_mentira(
            {
                "rendering/renderer/rendering_method": "gl_compatibility",
                "rendering/gl_compatibility/driver.windows": "opengl3",
            },
            remendo=2,
        )
    )
    assert _acoes(casa.manter()) == [(SISTER, "desfeita")]
    casa.aplicar()
    casa.concluir()
    assert casa.tabela() == {}
    assert casa.linha_no_vdf(SISTER) == [slo.WRAPPER_LAUNCH]
    assert casa.registro()["lapides"] == {}


def test_o_desfazer_tudo_e_o_que_o_desinstalar_chama(
    casa: Casa, monkeypatch: pytest.MonkeyPatch
) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.escreve_vdf({SISTER: slo.WRAPPER_LAUNCH})
    casa.manter()
    casa.aplicar()
    atos = video.desfazer_tudo(casa.home, config_home=casa.config, estado_home=casa.estado)
    assert [a["feito"] for a in atos] == ["desfeita"]
    casa.aplicar()
    casa.concluir()
    assert casa.tabela() == {} and casa.registro()["jogos"] == {}
    assert casa.linha_no_vdf(SISTER) == [slo.WRAPPER_LAUNCH]


def test_a_tabela_ilegivel_nao_recebe_nada_e_o_registro_nao_nasce(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    opj.tabela_path(casa.config).parent.mkdir(parents=True, exist_ok=True)
    opj.tabela_path(casa.config).write_bytes(b"\xff\xfe\x00\x80 lixo \xff" * 4)
    antes = opj.tabela_path(casa.config).read_bytes()
    resultado = casa.manter()
    assert resultado["status"] == "tabela_ilegivel"
    assert opj.tabela_path(casa.config).read_bytes() == antes
    assert not video.caminho_do_registro(casa.estado).exists()


def test_o_dry_run_nao_escreve_nada(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    resultado = casa.manter(dry_run=True)
    assert _acoes(resultado) == [(SISTER, "posta")]
    assert not opj.tabela_path(casa.config).exists()
    assert not video.caminho_do_registro(casa.estado).exists()


def test_o_doctor_diz_o_que_foi_posto_e_por_que_e_o_que_ficou_para_a_pessoa(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.instala(OUTRO, "Outro", ANGLE)
    casa.escreve_tabela(**{f"j{OUTRO}": "MANGOHUD=1 %command%"})
    casa.manter()
    frases = video.relatar(
        casa.home, config_home=casa.config, estado_home=casa.estado, drm=casa.drm
    )
    sister = next(f for f in frases if f.startswith("SisterFall"))
    assert "Godot 4.4.1" in sister and "driver.windows=opengl3_angle" in sister
    assert f"«{GRAU_1}»" in sister and "godot4-angle, degrau 1 de 2" in sister
    assert "posto pela regra" in sister
    outro = next(f for f in frases if f.startswith("Outro"))
    assert "a linha da tabela é sua" in outro
    casa.instala("5393562", "Terceiro", ANGLE)
    casa.escreve_tabela(**{f"j{OUTRO}": "MANGOHUD=1 %command%", "j5393562": GRAU_2})
    terceiro = next(
        f
        for f in video.relatar(
            casa.home, config_home=casa.config, estado_home=casa.estado, drm=casa.drm
        )
        if f.startswith("Terceiro")
    )
    assert "já é a do degrau 2" in terceiro


def test_o_aplicar_da_linha_de_comando_roda_a_regra_antes_e_conclui_depois(
    casa: Casa, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.escreve_vdf({SISTER: slo.WRAPPER_LAUNCH})
    monkeypatch.setattr(video, "PASTA_DO_DRM", casa.drm)
    assert opj.main(["--aplicar"]) == 0
    assert casa.tabela() == {SISTER: GRAU_1}
    assert casa.linha_no_vdf(SISTER) == [slo.com_o_atalho(GRAU_1)]
    assert "[correcao-de-video] 5393560: posta" in capsys.readouterr().out


def test_o_interruptor_se_liga_e_desliga_pela_linha_de_comando(
    casa: Casa, capsys: pytest.CaptureFixture[str]
) -> None:
    assert video.interruptor_ligado(casa.config)
    assert video.main(["--desligar"]) == 0
    assert not video.interruptor_ligado(casa.config)
    assert video.main(["--ligar"]) == 0
    assert video.interruptor_ligado(casa.config)
    capsys.readouterr()


IDS_INTEL_DA_LISTA_DO_MOTOR = (
    0x0042, 0x0046, 0x010A, 0x0102, 0x0116, 0x0126, 0x0112, 0x0122, 0x015A, 0x0152,
    0x0162, 0x0166, 0x016A, 0x0F30, 0x0F31, 0x0A1E, 0x0A16, 0x0412, 0x0416, 0x0426,
    0x0D12, 0x0D16, 0x041A, 0x0422, 0x042A, 0x0A26, 0x0A22, 0x0A2A, 0x0A2B, 0x0A2E,
    0x0D22, 0x0D26, 0x0D2A, 0x0D2B, 0x0D2E, 0x22B0, 0x22B1, 0x22B2, 0x22B3, 0x161E,
    0x1616, 0x1612, 0x1626, 0x162B, 0x1622, 0x162A, 0x1902, 0x1906, 0x1916, 0x1912,
    0x191B, 0x191D, 0x191E, 0x1926, 0x1927, 0x193B, 0x193D,
)


def test_o_dado_das_placas_cobre_as_familias_da_lista_do_motor() -> None:
    faixas = video.faixas_do_angle()
    assert all(v == 0x8086 and de <= ate for v, de, ate in faixas)
    for pci in IDS_INTEL_DA_LISTA_DO_MOTOR:
        assert not video.placa_serve("exceto-lista-angle", [(0x8086, pci)], faixas), hex(pci)
    assert not video.placa_serve("exceto-lista-angle", [(0x8086, 0x5A85)], faixas)
    assert video.placa_serve("exceto-lista-angle", [(0x8086, 0x0402)], faixas)
    assert not video.placa_serve("exceto-lista-angle", [(0x8086, 0x0126)], faixas)
    assert video.placa_serve("exceto-lista-angle", [(0x8086, 0x3E92)], faixas)
    assert video.placa_serve("amd", [AMD], faixas)
    assert not video.placa_serve("amd", [AMD, NVIDIA], faixas)
    assert not video.placa_serve("amd", [], faixas)


def test_a_adotada_que_o_aplicar_nunca_anotou_tambem_sai_do_vdf(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.escreve_vdf({SISTER: slo.com_o_atalho(GRAU_1)})
    casa.escreve_tabela(**{f"j{SISTER}": GRAU_1})
    assert _acoes(casa.manter()) == [(SISTER, "adotada")]
    assert opj.ler_registro(casa.estado) == {}
    video.tirar(SISTER, casa.home, config_home=casa.config, estado_home=casa.estado)
    assert casa.aplicar()["status"] == opj.APLICADO
    assert casa.linha_no_vdf(SISTER) == [slo.WRAPPER_LAUNCH]
    assert [a["feito"] for a in casa.concluir()] == ["fechada"]
    assert casa.tabela() == {}


def test_o_projeto_que_desliga_o_recuo_ao_angle_comeca_no_primeiro_degrau_em_toda_placa(
    casa: Casa,
) -> None:
    casa.instala(
        SISTER, "SisterFall", {**ANGLE, "rendering/gl_compatibility/fallback_to_angle": False}
    )
    casa.placas(INTEL_SKYLAKE)
    casa.manter()
    assert casa.tabela() == {SISTER: GRAU_1}
    assert casa.registro()["jogos"][SISTER]["degrau"] == 1


def test_o_renderizador_escolhido_no_campo_da_steam_tambem_vence(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.escreve_vdf({SISTER: slo.com_o_atalho("%command% --rendering-method forward_plus")})
    assert _acoes(casa.manter()) == [(SISTER, "ja_tem_video")]
    assert casa.tabela() == {}


def test_o_desfazer_tudo_do_desinstalar_deixa_a_linha_adotada(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.instala(OUTRO, "Outro", ANGLE)
    casa.escreve_tabela(**{f"j{OUTRO}": GRAU_1})
    casa.escreve_vdf({SISTER: slo.WRAPPER_LAUNCH, OUTRO: slo.WRAPPER_LAUNCH})
    casa.manter()
    assert casa.aplicar()["status"] == opj.APLICADO
    atos = video.desfazer_tudo(casa.home, config_home=casa.config, estado_home=casa.estado)
    assert [(a["appid"], a["feito"]) for a in atos] == [(SISTER, "desfeita")]
    casa.aplicar()
    casa.concluir()
    assert casa.tabela() == {OUTRO: GRAU_1}
    assert casa.linha_no_vdf(OUTRO) == [slo.com_o_atalho(GRAU_1)]
    assert casa.linha_no_vdf(SISTER) == [slo.WRAPPER_LAUNCH]


def test_o_desfazer_com_a_steam_aberta_so_fecha_depois_que_o_vdf_perde_a_linha(
    casa: Casa, monkeypatch: pytest.MonkeyPatch
) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.escreve_vdf({SISTER: slo.WRAPPER_LAUNCH})
    casa.manter()
    assert casa.aplicar()["status"] == opj.APLICADO
    monkeypatch.setattr(opj, "steam_running", lambda: True)
    video.desfazer_tudo(casa.home, config_home=casa.config, estado_home=casa.estado)
    assert casa.aplicar()["status"] == opj.ADIADO_STEAM
    assert casa.concluir() == []
    assert casa.tabela() == {SISTER: "%command%"}
    monkeypatch.setattr(opj, "steam_running", lambda: False)
    assert casa.aplicar()["status"] == opj.APLICADO
    assert [a["feito"] for a in casa.concluir()] == ["fechada"]
    assert casa.tabela() == {}
    assert casa.linha_no_vdf(SISTER) == [slo.WRAPPER_LAUNCH]


NATIVO = {"rendering/renderer/rendering_method": "gl_compatibility"}


Lancamento = tuple[str, str | None, str | None]


def appinfo_de_mentira(apps: dict[str, list[Lancamento]]) -> bytes:
    tabela: list[str] = []

    def chave(nome: str) -> bytes:
        if nome not in tabela:
            tabela.append(nome)
        return struct.pack("<I", tabela.index(nome))

    def texto(nome: str, valor: str) -> bytes:
        return b"\x01" + chave(nome) + valor.encode() + b"\0"

    corpo = b""
    for appid, lancamentos in apps.items():
        entradas = b""
        for i, (executavel, so, beta) in enumerate(lancamentos):
            config = (texto("oslist", so) if so is not None else b"") + (
                texto("betakey", beta) if beta is not None else b""
            )
            entrada = texto("executable", executavel)
            if config:
                entrada += b"\x00" + chave("config") + config + b"\x08"
            entradas += b"\x00" + chave(str(i)) + entrada + b"\x08"
        vdf = (
            b"\x00" + chave("appinfo")
            + b"\x02" + chave("appid") + struct.pack("<i", int(appid))
            + b"\x00" + chave("config") + b"\x00" + chave("launch") + entradas + b"\x08\x08"
            + b"\x08\x08"
        )
        cabecalho = struct.pack("<IIQ", 2, 0, 0) + b"\0" * 20 + struct.pack("<I", 1) + b"\0" * 20
        entrada_do_app = cabecalho + vdf
        corpo += struct.pack("<II", int(appid), len(entrada_do_app)) + entrada_do_app
    corpo += struct.pack("<I", 0)
    strings = struct.pack("<I", len(tabela)) + b"".join(s.encode() + b"\0" for s in tabela)
    return struct.pack("<IIq", 0x07564429, 1, 16 + len(corpo)) + corpo + strings


def _lanca(casa: Casa, apps: dict[str, list[Lancamento]]) -> None:
    destino = casa.steam / "appcache" / "appinfo.vdf"
    destino.parent.mkdir(exist_ok=True)
    destino.write_bytes(appinfo_de_mentira(apps))


def test_o_godot_4_6_nao_confere_a_lista_no_wine_e_o_argumento_vale_em_toda_placa(
    casa: Casa,
) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE, menor=6, remendo=0)
    casa.instala(OUTRO, "Antigo", ANGLE, menor=5, remendo=1)
    casa.placas(INTEL_SKYLAKE)
    casa.manter()
    assert casa.tabela() == {SISTER: GRAU_1, OUTRO: GRAU_2}


def test_o_projeto_do_opengl_nativo_numa_placa_da_lista_cai_no_angle_e_recebe_o_wined3d(
    casa: Casa,
) -> None:
    casa.instala("11", "SemDriver", NATIVO)
    casa.instala(
        "12", "ComDriver", {**NATIVO, "rendering/gl_compatibility/driver.windows": "opengl3"}
    )
    casa.instala("13", "Novo", NATIVO, menor=6, remendo=0)
    casa.instala(
        "14", "SemRecuo", {**NATIVO, "rendering/gl_compatibility/fallback_to_angle": False}
    )
    casa.instala("15", "SemAngle", NATIVO, menor=1, remendo=0)
    assert casa.manter()["atos"] == []
    casa.placas(INTEL_SKYLAKE)
    casa.manter()
    assert casa.tabela() == {"11": GRAU_2, "12": GRAU_2}
    assert casa.registro()["jogos"]["11"]["regra"] == "godot4-angle-pela-placa"
    assert video.placa_serve("lista-angle", [NVIDIA, INTEL_SKYLAKE])
    assert not video.placa_serve("lista-angle", [NVIDIA])
    assert not video.placa_serve("lista-angle", [])


def test_o_lancador_no_meio_pula_o_argumento_e_a_variavel_passa_aos_filhos(casa: Casa) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.instala(OUTRO, "Direto", ANGLE)
    casa.instala("21", "Misto", ANGLE)
    casa.instala("22", "SemCache", ANGLE)
    _lanca(
        casa,
        {
            SISTER: [("SisterFall_Launcher.exe", "windows", None), ("SisterFall", "linux", None)],
            OUTRO: [(".\\DIRETO.exe", None, None), ("Lancador.exe", None, "teste")],
            "21": [("Misto.exe", None, None), ("Misto_Launcher.exe", None, None)],
        },
    )
    casa.manter()
    assert casa.tabela() == {SISTER: GRAU_2, OUTRO: GRAU_1, "21": GRAU_2, "22": GRAU_1}
    casa.instala("23", "Vulkan", D3D12)
    _lanca(casa, {"23": [("Vulkan_Launcher.exe", None, None)]})
    casa.placas(AMD)
    assert "23" not in {a["appid"] for a in casa.manter()["atos"]}


def test_a_linha_do_argumento_avanca_quando_a_steam_passa_a_lancar_o_lancador(
    casa: Casa,
) -> None:
    casa.instala(SISTER, "SisterFall", ANGLE)
    _lanca(casa, {SISTER: [("SisterFall.exe", None, None)]})
    assert _acoes(casa.manter()) == [(SISTER, "posta")]
    assert casa.tabela() == {SISTER: GRAU_1}
    _lanca(casa, {SISTER: [("SisterFall_Launcher.exe", None, None)]})
    assert _acoes(casa.manter()) == [(SISTER, "avancou")]
    assert casa.tabela() == {SISTER: GRAU_2}
    assert casa.registro()["jogos"][SISTER]["degrau"] == 2


def test_o_avanco_pelo_log_tambem_pesa_a_versao_e_o_lancador(casa: Casa, tmp_path: Path) -> None:
    dado = tmp_path / "regras.csv"
    dado.write_text(
        "id,motor,versao_minima,chaves,degrau,lugar,texto,placa,fonte,confianca\n"
        "escada,godot,4.2,rendering/renderer/rendering_method=gl_compatibility,1,antes,"
        "UM=1 %command%,todas,1,moderada\n"
        "escada,godot,4.2,,2,depois,%command% --dois,exceto-lista-angle,1,moderada\n"
        "escada,godot,4.2,,3,antes,TRES=1 %command%,todas,1,moderada\n",
        encoding="utf-8",
    )
    escada = video.regras(dado)
    casa.instala(SISTER, "SisterFall", ANGLE, menor=6, remendo=0)
    casa.instala(OUTRO, "Direto", ANGLE, menor=6, remendo=0)
    _lanca(
        casa,
        {SISTER: [("SisterFall_Launcher.exe", None, None)], OUTRO: [("Direto.exe", None, None)]},
    )
    casa.placas(INTEL_SKYLAKE)
    casa.escreve_vdf({SISTER: slo.WRAPPER_LAUNCH, OUTRO: slo.WRAPPER_LAUNCH})
    casa.manter(regras_=escada)
    casa.aplicar()
    assert casa.tabela() == {SISTER: "UM=1 %command%", OUTRO: "UM=1 %command%"}
    futuro = time.time() + 60
    for appid, nome in ((SISTER, "SisterFall"), (OUTRO, "Direto")):
        log = (
            casa.steamapps / "compatdata" / appid / "pfx/drive_c/users/steamuser/AppData/Roaming"
            / f"Godot/app_userdata/{nome}/logs/godot.log"
        )
        log.parent.mkdir(parents=True)
        log.write_text("OpenGL API OpenGL ES 3.0.0 (ANGLE 2.1)\n", encoding="utf-8")
        os.utime(log, (futuro, futuro))
    assert sorted(_acoes(casa.manter(regras_=escada))) == [(SISTER, "avancou"), (OUTRO, "avancou")]
    assert casa.tabela() == {SISTER: "TRES=1 %command%", OUTRO: "%command% --dois"}


VELHA = "GE-Proton11-7-x86_64"


NOVA = "GE-Proton11-12-x86_64"


MAIS_VELHA = "GE-Proton11-5-x86_64"


URL_DO_TAR = f"https://exemplo.invalid/{NOVA}.tar.gz"


URL_DA_SOMA = f"https://exemplo.invalid/{NOVA}.sha512sum"


@pytest.fixture
def lar_p2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_RUNTIME_DIR", "run")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))
    return casa


@pytest.fixture
def trava_da_rede_p2(monkeypatch: pytest.MonkeyPatch) -> Any:
    pedidos: list[object] = []

    def _conectar(sock: socket.socket, endereco: object) -> None:
        pedidos.append(endereco)
        raise OSError(f"o teste foi à rede: {endereco}")

    def _resolver(host: object, *_a: object, **_k: object) -> list[object]:
        pedidos.append(host)
        raise OSError(f"o teste foi à rede: {host}")

    monkeypatch.setattr(socket.socket, "connect", _conectar)
    monkeypatch.setattr(socket, "getaddrinfo", _resolver)
    yield pedidos
    assert not pedidos, f"o teste foi à rede: {pedidos}"


def _tarball_p2(tmp: Path, nome: str) -> bytes:
    origem = _proton_de_mentira_p10(tmp / "origem" / nome)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(origem, arcname=nome)
    return buf.getvalue()


class _Rede:
    def __init__(self, mapa: dict[str, bytes]) -> None:
        self.mapa = mapa

    def ler(self, url: str) -> bytes:
        if url not in self.mapa:
            raise OSError("sem rede")
        return self.mapa[url]

    def baixar(self, url: str, destino: Path, passo: at.Passo, _sha: str = "") -> None:
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(self.ler(url))
        passo.fracao(1.0)


@pytest.fixture
def steam(lar_p2: Path, trava_da_rede_p2: Any, tmp_path: Path,
          monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    raiz = lar_p2 / ".steam" / "steam"
    (raiz / "config").mkdir(parents=True)
    (raiz / "steamapps").mkdir()
    _proton_de_mentira_p10(raiz / "compatibilitytools.d" / VELHA)
    (raiz / "compatibilitytools.d" / VELHA / pp.MANIFEST_BASENAME).write_text(
        "{}", encoding="utf-8")
    (raiz / "config" / "config.vdf").write_text(_vdf({"10": VELHA, "20": VELHA}),
                                                encoding="utf-8")
    cache = pp.default_cache_dir()
    cache.mkdir(parents=True)
    (cache / f"{VELHA}.tar.gz").write_bytes(_tarball_p2(tmp_path / "v", VELHA))
    (cache / f"{MAIS_VELHA}.tar.gz").write_bytes(b"sobra de uma subida antiga")
    nova = _tarball_p2(tmp_path / "n", NOVA)
    release = {"tag_name": "GE-Proton11-12", "assets": [
        {"name": f"{NOVA}.tar.gz", "browser_download_url": URL_DO_TAR},
        {"name": f"{NOVA}.sha512sum", "browser_download_url": URL_DA_SOMA}]}
    rede = _Rede({pp.GE_ULTIMA_API: json.dumps(release).encode(), URL_DO_TAR: nova,
                  URL_DA_SOMA: f"{hashlib.sha512(nova).hexdigest()}  x\n".encode()})
    monkeypatch.setattr(pp, "_steam_gate", lambda: None)
    monkeypatch.setattr(pp, "_ler_da_rede", rede.ler)
    monkeypatch.setattr(pp, "baixar_a_ultima_do_ge",
                        functools.partial(pp.baixar_a_ultima_do_ge, ler=rede.ler))
    monkeypatch.setattr(pa, "_baixar", rede.baixar)
    monkeypatch.setattr(censo, "proton_em_uso",
                        lambda *a, **k: censo.ProtonEmUso(frozenset(), ()))
    monkeypatch.setattr(censo, "casas_do_heroic", lambda *a, **k: ((), ()))
    monkeypatch.setattr(troca, "_jogo_aberto", lambda: False)
    return {"raiz": raiz, "compat": raiz / "compatibilitytools.d", "cache": cache,
            "vdf": raiz / "config" / "config.vdf", "rede": rede}


def _so_o_proton() -> list[at.Peca]:
    return [p for p in pa.registro() if p.id == "proton"]


def _rodar(lista: list[at.Peca], ids: list[str], **k: Any) -> int:
    at.conferir(rede=True, lista=lista)
    return at.rodar(ids, lista=lista, jogo_aberto=lambda: False, reiniciar=lambda: True,
                    reabrir=lambda: True, dormir=k.pop("dormir", lambda _s: None), **k)


def _tarballs(cache: Path) -> list[str]:
    return sorted(p.name.removesuffix(".tar.gz") for p in cache.glob("*.tar.gz"))


def _a_velha_pela_rede(steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> list[str]:
    guardado = (steam["cache"] / f"{VELHA}.tar.gz").read_bytes()
    pedidos: list[str] = []

    def de_novo(url: str, destino: Path) -> None:
        pedidos.append(url)
        destino.write_bytes(guardado)

    monkeypatch.setattr(pp, "baixar_a_release", de_novo)
    return pedidos


def test_o_proton_sobe_troca_os_jogos_apaga_a_velha_na_mesma_passada_e_ela_volta_pela_rede(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos = _a_velha_pela_rede(steam, monkeypatch)
    lista = _so_o_proton()
    assert _rodar(lista, ["proton"]) == 0, at.ler_o_andamento()
    linha = at.ler_o_andamento()["pecas"][0]
    assert linha["selo"] == at.PRONTA and linha["etapas"] == dict.fromkeys(at.ETAPAS, "feito")
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {NOVA}
    assert sorted(p.name for p in steam["compat"].iterdir()) == [NOVA]
    assert _tarballs(steam["cache"]) == [NOVA]
    assert at.ler_as_anteriores()["proton"]["anterior"] == "11-7"
    assert at.voltar("proton", lista=lista) == ""
    assert pedidos == [pp._load_conf(None)["url"]]
    assert sorted(p.name for p in steam["compat"].iterdir()) == [VELHA]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {VELHA}


def test_o_proton_que_nao_sobe_nao_apaga_nada(steam: dict[str, Any],
                                              monkeypatch: pytest.MonkeyPatch) -> None:
    def _nao_extrai(*_a: object, **_k: object) -> None:
        raise OSError("o tar não abriu")

    monkeypatch.setattr(pp, "ensure_pinned_proton", _nao_extrai)
    lista = _so_o_proton()
    assert _rodar(lista, ["proton"]) == 1
    assert at.ler_o_andamento()["pecas"][0]["selo"] == at.FALHOU
    assert sorted(p.name for p in steam["compat"].iterdir()) == [VELHA]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {VELHA}
    assert VELHA in _tarballs(steam["cache"])


def test_o_vigia_tambem_apaga_a_anterior_na_mesma_passada_e_o_voltar_a_baixa(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    cache, compat = steam["cache"], steam["compat"]
    _a_velha_pela_rede(steam, monkeypatch)
    _subir_a_nova(steam)
    pp.apagar_as_sobras()
    assert _tarballs(cache) == [NOVA]
    assert pp._ler_registro(cache).get("anterior") == VELHA
    assert sorted(p.name for p in compat.iterdir()) == [NOVA]
    lista = _so_o_proton()
    assert at.anteriores_a_mostrar(lista)["proton"]["anterior"] == "11-7"
    monkeypatch.setattr(pp, "_steam_gate", lambda: "steam_aberta")
    assert at.voltar("proton", lista=lista) == "a Steam está aberta"
    monkeypatch.setattr(pp, "_steam_gate", lambda: None)
    assert sorted(p.name for p in compat.iterdir()) == [NOVA]
    assert at.voltar("proton", lista=lista) == ""
    assert sorted(p.name for p in compat.iterdir()) == [VELHA]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {VELHA}
    assert "proton" not in at.anteriores_a_mostrar(lista)


def _subir_a_nova(steam: dict[str, Any]) -> None:
    cache, compat, rede = steam["cache"], steam["compat"], steam["rede"]

    def baixar(url: str, destino: Path) -> None:
        destino.write_bytes(rede.ler(url))

    assert pp.baixar_a_ultima_do_ge(cache, forcar=True, baixar=baixar).estado == "baixada"
    conf = pp._load_conf(None)
    assert pp.instalar_a_ultima_do_cache(conf, compat_dir=compat, cache_dir=cache).estado \
        == "instalada"
    pp.lock_proton_for_all_games(conf=conf, todos=True)


def test_a_anterior_sai_do_cache_logo_e_ainda_volta_pela_rede(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    cache, compat = steam["cache"], steam["compat"]
    pedidos = _a_velha_pela_rede(steam, monkeypatch)
    _subir_a_nova(steam)
    registro = pp._ler_registro(cache)
    assert registro.get("anterior_url") == pp._load_conf(None)["url"]
    pp.apagar_as_sobras()
    assert _tarballs(cache) == [NOVA]
    lista = _so_o_proton()
    assert at.anteriores_a_mostrar(lista)["proton"]["anterior"] == "11-7"
    assert at.voltar("proton", lista=lista) == ""
    assert pedidos == [registro["anterior_url"]]
    assert sorted(p.name for p in compat.iterdir()) == [VELHA]


def test_a_anterior_sem_rede_recusa_e_nao_mexe_em_nada(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    cache, compat = steam["cache"], steam["compat"]
    _subir_a_nova(steam)
    pp.apagar_as_sobras()
    assert _tarballs(cache) == [NOVA]

    def sem_rede(url: str, destino: Path) -> None:
        raise OSError("sem rede")

    monkeypatch.setattr(pp, "baixar_a_release", sem_rede)
    lista = _so_o_proton()
    assert at.voltar("proton", lista=lista) == f"{VELHA} não voltou do cache"
    assert sorted(p.name for p in compat.iterdir()) == [NOVA]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {NOVA}
    assert at.anteriores_a_mostrar(lista)["proton"]["anterior"] == "11-7"


def test_a_volta_sem_rede_nao_escreve_na_tela_e_o_fato_vai_ao_log(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from structlog.testing import capture_logs

    from hefesto_dualsense4unix.interface.pacotes import atualizacoes as pacote

    cache, compat = steam["cache"], steam["compat"]
    _subir_a_nova(steam)
    pp.apagar_as_sobras()

    def sem_rede(url: str, destino: Path) -> None:
        raise OSError("sem rede")

    monkeypatch.setattr(pp, "baixar_a_release", sem_rede)
    monkeypatch.setattr(at, "_jogo_aberto", lambda: False)
    monkeypatch.setattr(pacote, "_repintar", lambda: None)
    monkeypatch.setattr(at, "pecas", _so_o_proton)
    with capture_logs() as registro, pytest.raises(RuntimeError):
        pacote.voltar(None, {"v": "proton"}, None)
    assert at.anteriores_a_mostrar(_so_o_proton())["proton"]["anterior"] == "11-7"
    html = tela.html_das_anteriores(at.anteriores_a_mostrar(_so_o_proton()), ["proton"])
    assert pp.NAO_VOLTOU_DO_CACHE not in html and "Voltar a 11-7" in html

    pp._gravar_registro(cache, {**pp._ler_registro(cache), "marcadas_pelo_autor": [NOVA]})
    with capture_logs() as registro_da_fila, pytest.raises(at.EtapaFalhouError) as erro:
        pa._instalar_o_proton(at.Passo(), {})
    linha = tela._linha_do_andamento({"id": "proton", "nome": "GE-Proton", "selo": at.FALHOU,
                                      "motivo": str(erro.value), "de": "11-12"})
    assert pp.NAO_VOLTOU_DO_CACHE not in linha, linha
    assert sorted(p.name for p in compat.iterdir()) == [NOVA]
    for eventos in (registro, registro_da_fila):
        assert [e.get("versao") for e in eventos
                if e["event"] == "proton_nao_voltou_do_cache"] == [VELHA], eventos


def test_o_endereco_de_cada_versao_baixada_fica_no_registro(steam: dict[str, Any]) -> None:
    cache = steam["cache"]
    _subir_a_nova(steam)
    registro = pp._ler_registro(cache)
    assert pp._url_da(NOVA, pp._load_conf(None), registro) == URL_DO_TAR
    for n in (13, 14, 15):
        pp._gravar_registro(cache, {"name": f"GE-Proton11-{n}-x86_64",
                                    "url": f"https://exemplo.invalid/{n}.tar.gz", "sha256": "0" * 64})
    guardados = pp._ler_registro(cache)["url_de"]
    assert list(guardados) == [f"GE-Proton11-{n}-x86_64" for n in (13, 14, 15)]


def test_a_anterior_sem_endereco_fica_no_cache(steam: dict[str, Any]) -> None:
    cache = steam["cache"]
    _subir_a_nova(steam)
    registro = pp._ler_registro(cache)
    pp._gravar_registro(cache, {**registro, "anterior_url": ""})
    pp.apagar_as_sobras()
    assert _tarballs(cache) == [NOVA, VELHA]


def test_o_download_seguinte_nao_apaga_a_soma_da_anterior(steam: dict[str, Any]) -> None:
    cache = steam["cache"]
    _subir_a_nova(steam)
    antes = pp._ler_registro(cache)
    pp._gravar_registro(cache, {"name": "GE-Proton11-13-x86_64",
                                "url": "https://exemplo.invalid/x.tar.gz", "sha256": "0" * 64})
    depois = pp._ler_registro(cache)
    for chave in ("anterior", "anterior_sha256", "anterior_em", "anterior_url"):
        assert depois.get(chave) == antes.get(chave), chave


def test_a_extracao_viva_nao_e_sobra_e_o_apagar_espera_a_trava(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    compat, cache = steam["compat"], steam["cache"]
    viva = compat / f".{NOVA}.hefesto-extract-{os.getpid()}"
    (viva / NOVA).mkdir(parents=True)
    pp.apagar_as_sobras()
    assert viva.is_dir()
    shutil.rmtree(viva)
    soma = pp.sha256_of_file
    durante: list[bool] = []

    def no_meio_da_extracao(caminho: Path) -> str:
        fio = threading.Thread(target=pp.apagar_as_sobras)
        fio.start()
        fio.join(0.5)
        durante.append(fio.is_alive())
        monkeypatch.setattr(pp, "sha256_of_file", soma)
        fios.append(fio)
        return soma(caminho)

    fios: list[threading.Thread] = []
    monkeypatch.setattr(pp, "sha256_of_file", no_meio_da_extracao)
    pp._extract_verified_tarball(cache / f"{VELHA}.tar.gz", VELHA, compat)
    fios[0].join(10)
    assert durante == [True]
    assert pp.pinned_proton_installed(VELHA, compat)


def test_a_versao_que_reprova_na_ficha_nao_se_extrai_de_novo(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:

    cache, compat = steam["cache"], steam["compat"]
    assert pp.baixar_a_ultima_do_ge(cache, forcar=True, baixar=lambda url, destino:
                                    destino.write_bytes(steam["rede"].ler(url))).estado == "baixada"
    monkeypatch.setattr(qp, "ficha", lambda pasta, *_a, **_k: qp.Ficha(
        versao=pasta.name, faltas=["sem a string do contrato"]))
    extraidas: list[str] = []
    extrair = pp._extract_verified_tarball
    monkeypatch.setattr(pp, "_extract_verified_tarball", lambda tar, nome, pasta: (
        extraidas.append(nome), extrair(tar, nome, pasta))[1])
    conf = pp._load_conf(None)
    for _ in range(3):
        feito = pp.instalar_a_ultima_do_cache(conf, compat_dir=compat, cache_dir=cache)
        assert feito.estado == "reprovou" and "sem a string do contrato" in feito.detalhe
    assert extraidas == [NOVA]
    assert "sem a string do contrato" in pa.versoes_do_proton(True).revisar
    monkeypatch.setattr(qp, "contrato_da_ficha", lambda: "outro contrato")
    pp.instalar_a_ultima_do_cache(conf, compat_dir=compat, cache_dir=cache)
    assert extraidas == [NOVA, NOVA]


def test_o_vigia_com_jogo_aberto_nao_baixa(steam: dict[str, Any],
                                          monkeypatch: pytest.MonkeyPatch) -> None:

    baixadas: list[object] = []
    monkeypatch.setattr(pp, "baixar_a_ultima_do_ge", lambda *a, **k: baixadas.append(a))
    monkeypatch.setattr(pp, "_jogo_aberto", lambda: True)
    args = argparse.Namespace(cache_dir=None, compat_dir=None, offline=False)
    pp._atualizar_o_proton(pp._load_conf(None), args, "manter", forcar=False)
    assert baixadas == []


def _tar_do_umu(caminho: Path) -> Path:
    with tarfile.open(caminho, "w") as tar:
        info = tarfile.TarInfo("umu/umu-run")
        info.size, info.mode = 10, 0o755
        tar.addfile(info, io.BytesIO(b"#!/bin/sh\n"))
    return caminho


@pytest.mark.usefixtures("lar_p2")
@pytest.mark.usefixtures("trava_da_rede_p2")
def test_o_umu_troca_o_link_apaga_as_velhas_e_o_pacote_baixado(lar_p2: Path) -> None:
    pasta_do_cache = pa._cache() / "umu"
    pasta_do_cache.mkdir(parents=True)
    dados: dict[str, Any] = {}
    for versao in ("1.4.2", "1.4.3", "1.4.4"):
        tar = _tar_do_umu(pasta_do_cache / f"umu-launcher-{versao}-zipapp.tar")
        dados = {"tar": str(tar), "tag": versao}
        dados.update(pa._instalar_o_umu(at.Passo(), dados))
        pa._aplicar_o_umu(at.Passo(), dados)
    casa = lar_p2 / ".local" / "bin" / "umu-run"
    assert "1.4.4" in str(casa.resolve())
    assert sorted(p.name for p in pa._pasta_do_umu().iterdir()) == ["1.4.3", "1.4.4", "atual"]
    assert (sorted(p.name for p in pasta_do_cache.iterdir()) == [
        "umu-launcher-1.4.4-zipapp.tar"])


def _peca_do_python(feito: list[str]) -> at.Peca:
    def baixar(_p: at.Passo, _d: dict[str, Any]) -> dict[str, Any]:
        return {"pacotes": {"evdev": ["1.9.3", "2.0.0"]}}

    return at.Peca("python", "Python", "As bibliotecas", "O serviço",
                   lambda rede: at.Versoes("", "1" if rede else None, rotulo="1 pacote",
                                           nova=True),
                   baixar, None, None, lambda anterior: feito.append(str(anterior.get("dados"))))


@pytest.mark.usefixtures("lar_p2")
@pytest.mark.usefixtures("trava_da_rede_p2")
def test_a_peca_sem_numero_de_versao_tambem_volta_pela_tela() -> None:
    feito: list[str] = []
    lista = [_peca_do_python(feito)]
    assert _rodar(lista, ["python"]) == 0
    html = tela.html_das_anteriores(at.ler_as_anteriores(), ["python"])
    assert 'data-gesto="voltar-a-anterior" data-v="python"' in html, html
    assert ">Voltar a <" not in html and ">Voltar a  <" not in html
    assert at.voltar("python", lista=lista, jogo_aberto=lambda: False) == ""
    assert feito and "evdev" in feito[0]


@pytest.mark.usefixtures("lar_p2")
@pytest.mark.usefixtures("trava_da_rede_p2")
def test_o_comando_que_trava_calado_respeita_o_teto() -> None:
    inicio = time.monotonic()
    rc, ultima = pa._comando(["sleep", "8"], teto_s=0.5)
    assert time.monotonic() - inicio < 5
    assert rc == 124, (rc, ultima)


@pytest.mark.usefixtures("lar_p2")
@pytest.mark.usefixtures("trava_da_rede_p2")
def test_o_teto_solta_a_fila_mesmo_com_o_grupo_fora_do_alcance(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    import signal

    pids: list[int] = []

    def _recusado(_pgid: int, _sinal: int) -> None:
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(os, "killpg", _recusado)
    inicio = time.monotonic()
    try:
        rc, ultima = pa._comando(["sh", "-c", "echo $$; exec sleep 30"], teto_s=0.5,
                                 linha=lambda t: pids.extend([int(t)] if t.isdigit() else []))
    finally:
        for pid in pids:
            with contextlib.suppress(OSError):
                os.kill(pid, signal.SIGKILL)
    assert time.monotonic() - inicio < 20
    assert rc == 124, (rc, ultima)
    assert pids


def _peca(ident: str, feito: list[str], *, espera: list[bool] | None = None,
          falha: str = "") -> at.Peca:
    def instalar(_p: at.Passo, _d: dict[str, Any]) -> None:
        if espera is not None and not espera[0]:
            raise at.EsperaError("há trabalho em voo", lambda: espera[0])
        if falha:
            raise at.EtapaFalhouError(falha)
        feito.append(ident)

    return at.Peca(ident, ident.upper(), "dica", "todos",
                   lambda rede: at.Versoes("1.0", "1.1" if rede else None),
                   None, instalar, None, lambda _a: None)


@pytest.mark.usefixtures("lar_p2")
@pytest.mark.usefixtures("trava_da_rede_p2")
def test_o_clique_no_atualizar_termina_cada_peca_num_dos_tres_estados(
        monkeypatch: pytest.MonkeyPatch) -> None:

    feito: list[str] = []
    livre = [False]
    vistas: list[str] = []
    lista = [_peca("a", feito), _peca("b", feito, espera=livre),
             _peca("c", feito, falha="sem rede")]
    monkeypatch.setattr(at, "pecas", lambda: lista)
    at.conferir(rede=True, lista=lista)

    def dormir(_s: float) -> None:
        vistas.append(tela.html_do_andamento(at.ler_o_andamento(), rodando=True))
        livre[0] = True

    def soltar(ids: list[str]) -> bool:
        at.rodar(ids, lista=lista, jogo_aberto=lambda: False,
                 reiniciar=lambda: True, reabrir=lambda: True, dormir=dormir)
        return True

    monkeypatch.setattr(at, "soltar", soltar)
    gestos.TELA.update({"vista": "pergunta"})
    gestos.atualizar(None, {}, None)  # type: ignore[arg-type]
    assert vistas and "Esperando: há trabalho em voo" in vistas[0]
    fim = tela.html_do_andamento(at.ler_o_andamento(), rodando=False)
    assert feito == ["a", "b"]
    assert fim.count('class="mp-l ok"') == 3
    assert "Falhou: sem rede" in fim
    assert 'data-gesto="atualizacoes-tentar"' in fim


def _marcar_a_nova(steam: dict[str, Any], *, lista: list[dict[str, Any]]) -> None:
    release = json.loads(steam["rede"].mapa[pp.GE_ULTIMA_API])
    marcada = {**release, "name": "GE-Proton11-12 Released - bugged, do not use."}
    steam["rede"].mapa[pp.GE_ULTIMA_API] = json.dumps(marcada).encode()
    steam["rede"].mapa[pp.GE_RELEASES_API] = json.dumps([marcada, *lista]).encode()


def test_a_versao_que_o_autor_marca_nao_sobe_e_a_instalada_volta_a_anterior(
        steam: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:

    cache, compat = steam["cache"], steam["compat"]
    _marcar_a_nova(steam, lista=[])
    assert pp.baixar_a_ultima_do_ge(cache, forcar=True).estado == "marcada"
    assert _tarballs(cache) == [MAIS_VELHA, VELHA]
    assert NOVA in pp.marcadas_no_registro(pp._ler_registro(cache))

    pp._gravar_registro(cache, {**pp._ler_registro(cache), "marcadas_pelo_autor": []})
    steam["rede"].mapa[pp.GE_ULTIMA_API] = json.dumps(
        {**json.loads(steam["rede"].mapa[pp.GE_ULTIMA_API]), "name": "GE-Proton11-12"}).encode()
    _subir_a_nova(steam)
    assert sorted(p.name for p in compat.iterdir()) == [NOVA, VELHA]
    _marcar_a_nova(steam, lista=[])
    args = argparse.Namespace(cache_dir=cache, compat_dir=compat, offline=False)
    pp._atualizar_o_proton(pp._load_conf(None), args, "manter", forcar=True)
    dito = capsys.readouterr().out
    assert f"atualizar: voltou {VELHA}" in dito, dito
    assert sorted(p.name for p in compat.iterdir()) == [VELHA]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {VELHA}
    assert pp.instalar_a_ultima_do_cache(pp._load_conf(None), compat_dir=compat,
                                         cache_dir=cache).estado in ("segurada", "marcada")


def test_a_escolha_feita_na_steam_depois_do_pino_fica_e_volta_com_o_pino_mais_novo(
        steam: dict[str, Any]) -> None:
    vdf = steam["vdf"]
    _subir_a_nova(steam)
    texto = vdf.read_text(encoding="utf-8")
    assert pp.extract_compat_tool_mapping(texto)["10"] == NOVA
    vdf.write_text(texto.replace(f'"{NOVA}"', '"proton_hotfix"', 1), encoding="utf-8")
    assert pp.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))["10"] \
        == "proton_hotfix"

    pp.lock_proton_for_all_games(conf=pp._load_conf(None), todos=True)
    mapa = pp.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))
    assert mapa["10"] == "proton_hotfix"
    assert mapa["20"] == NOVA
    assert pp.ler_jogos_fora_do_pino() == ["10"]
    assert pp.devolver_os_que_o_pino_alcancou(NOVA) == []

    assert pp.devolver_os_que_o_pino_alcancou("GE-Proton11-13-x86_64") == ["10"]
    assert pp.ler_jogos_fora_do_pino() == []
    pp.lock_proton_for_all_games(conf=pp._load_conf(None), todos=True)
    assert pp.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))["10"] == NOVA


MEIO = "GE-Proton11-10-x86_64"


def _preso_na_marcada_sem_anterior(steam: dict[str, Any], tmp_path: Path, *,
                                   pre: bool = False) -> None:
    cache, compat, rede = steam["cache"], steam["compat"], steam["rede"]
    _subir_a_nova(steam)
    pp.apagar_as_sobras()
    registro = pp._ler_registro(cache)
    pp._gravar_registro(cache, {**{k: v for k, v in registro.items()
                                   if not k.startswith("anterior")},
                                "anterior": "", "anterior_sha256": "", "anterior_url": ""})
    shutil.rmtree(compat / VELHA, ignore_errors=True)
    (cache / f"{VELHA}.tar.gz").unlink(missing_ok=True)
    meio = _tarball_p2(tmp_path / "m", MEIO)
    url_do_meio = f"https://exemplo.invalid/{MEIO}.tar.gz"
    rede.mapa[url_do_meio] = meio
    rede.mapa[f"https://exemplo.invalid/{MEIO}.sha512sum"] = \
        f"{hashlib.sha512(meio).hexdigest()}  x\n".encode()
    release_do_meio = {"tag_name": "GE-Proton11-10", "name": "GE-Proton11-10 Released",
                       "published_at": "2026-01-02T00:00:00Z",
                       "assets": [
                           {"name": f"{MEIO}.tar.gz", "browser_download_url": url_do_meio},
                           {"name": f"{MEIO}.sha512sum",
                            "browser_download_url": f"https://exemplo.invalid/{MEIO}.sha512sum"}]}
    if pre:
        release = json.loads(rede.mapa[pp.GE_ULTIMA_API])
        rede.mapa[pp.GE_ULTIMA_API] = json.dumps({**release, "prerelease": True}).encode()
        rede.mapa[pp.GE_RELEASES_API] = json.dumps(
            [{**release, "prerelease": True}, release_do_meio]).encode()
    else:
        _marcar_a_nova(steam, lista=[release_do_meio])
    pp._gravar_registro(cache, {**pp._ler_registro(cache), "consultada_em": 0})
    assert pp._ler_registro(cache).get("anterior") == ""
    assert sorted(p.name for p in compat.iterdir()) == [NOVA]


def _release_do_ge(rede: _Rede, tmp: Path, nome: str, dias: float) -> dict[str, Any]:
    url = f"https://exemplo.invalid/{nome}"
    if f"{url}.tar.gz" not in rede.mapa:
        corpo = _tarball_p2(tmp / nome, nome)
        rede.mapa[f"{url}.tar.gz"] = corpo
        rede.mapa[f"{url}.sha512sum"] = f"{hashlib.sha512(corpo).hexdigest()}  x\n".encode()
    return {"name": nome, "published_at": time.strftime(
        "%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - dias * at.DIA_S)), "assets": [
        {"name": f"{nome}{fim}", "browser_download_url": f"{url}{fim}"}
        for fim in (".tar.gz", ".sha512sum")]}


@pytest.fixture
def subida(steam: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
           capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    rede = steam["rede"]
    pedidos: list[str] = []

    def ler(url: str) -> bytes:
        pedidos.append(url)
        return rede.ler(url)

    def publicar(nome: str, dias: float, *outras: dict[str, Any]) -> None:
        release = _release_do_ge(rede, tmp_path, nome, dias)
        rede.mapa[pp.GE_ULTIMA_API] = json.dumps(release).encode()
        rede.mapa[pp.GE_RELEASES_API] = json.dumps([release, *outras]).encode()

    def passo(*args: str) -> str:
        capsys.readouterr()
        assert pp.main(list(args)) == 0
        return capsys.readouterr().out

    def retrato() -> tuple[str, list[str]]:
        return (hashlib.md5(steam["vdf"].read_bytes()).hexdigest(),
                sorted(p.name for p in steam["compat"].iterdir()))

    monkeypatch.setattr(pp, "baixar_a_ultima_do_ge", functools.partial(
        pp.baixar_a_ultima_do_ge, ler=ler,
        baixar=lambda url, destino: destino.write_bytes(ler(url))))
    publicar(NOVA, 15)
    passo("--manter", "--offline")
    return {**steam, "pedidos": pedidos, "publicar": publicar, "passo": passo, "retrato": retrato}


def _versoes_do_mapa(steam: dict[str, Any]) -> set[str]:
    return set(pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8")).values())


@pytest.mark.parametrize("comando", ["--manter", "--atualizar"])
@pytest.mark.parametrize("no_cache", [False, True])
def test_com_a_chave_desligada_a_versao_so_sobe_pelo_gesto(
        subida: dict[str, Any], comando: str, no_cache: bool) -> None:
    if no_cache:
        assert pp.baixar_a_ultima_do_ge(subida["cache"], forcar=True).estado == "baixada"
        pp._gravar_registro(subida["cache"], {**pp._ler_registro(subida["cache"]),
                                              "consultada_em": 0})
    antes = subida["retrato"]()
    assert subida["passo"](comando).count(f"atualizar: espera_o_gesto {NOVA}") == 1
    assert subida["retrato"]() == antes
    assert (NOVA in _tarballs(subida["cache"])) is no_cache

    subida["pedidos"].clear()
    subida["vdf"].write_text(_vdf({"10": VELHA, "20": VELHA, "30": "proton_11"}), encoding="utf-8")
    subida["passo"]("--manter")
    assert subida["pedidos"] == []
    assert _versoes_do_mapa(subida) == {VELHA}

    assert _rodar(_so_o_proton(), ["proton"]) == 0, at.ler_o_andamento()
    assert _versoes_do_mapa(subida) == {NOVA}


UM_MINUTO = 60 / at.DIA_S


@pytest.mark.parametrize("comando", ["--manter", "--atualizar"])
@pytest.mark.parametrize(("escolha", "perguntada_ha", "publicada_ha", "sobe"), [
    ({"sozinho": True}, 8, 14 + UM_MINUTO, True),
    ({"sozinho": True}, 6, 15, False),
    ({"sozinho": True}, 8, 3 + 5 / 24, False),
    ({"sozinho": True, "quarentena": 3}, 8, 13, False),
    ({"sozinho": True, "quarentena": 0}, 8, 13, False),
    ({"sozinho": True, "quarentena": 20}, 8, 15, False),
    ({"sozinho": True, "marcadas": {"proton": False}}, 8, 15, False),
    ({"sozinho": False}, 8, 15, False)])
def test_o_vigia_da_steam_e_o_do_atualizador_dao_a_mesma_resposta(
        subida: dict[str, Any], monkeypatch: pytest.MonkeyPatch, comando: str,
        escolha: dict[str, Any], perguntada_ha: float, publicada_ha: float, sobe: bool) -> None:
    subida["publicar"](NOVA, publicada_ha)
    at.gravar_a_escolha(at.Escolha(
        dias=7, perguntada_em=time.time() - perguntada_ha * at.DIA_S, **escolha))
    guardada = at.ler_a_escolha()
    soltas: list[str] = []
    monkeypatch.setattr(at, "pecas", _so_o_proton)
    assert at._conferir_e_soltar(lambda ids: bool(soltas.extend(ids)), time.time)
    assert soltas == (["proton"] if sobe else [])
    assert at.ler_a_escolha() == guardada

    if comando == "--atualizar":
        assert pp.baixar_a_ultima_do_ge(subida["cache"], forcar=True).estado == "baixada"
        registro = pp._ler_registro(subida["cache"])
        del registro["publicada_em"]
        pp._gravar_registro(subida["cache"], registro)
        if not sobe:
            subida["passo"]("--manter")
            assert _versoes_do_mapa(subida) == {VELHA}
    dito = subida["passo"](comando)
    assert (f"atualizar: instalada {NOVA}" in dito) is sobe, dito
    assert (f"atualizar: espera_o_gesto {NOVA}" in dito) is not sobe, dito
    subida["passo"]("--manter", "--offline")
    assert _versoes_do_mapa(subida) == {NOVA if sobe else VELHA}
    if sobe:
        subida["publicar"]("GE-Proton11-13-x86_64", 15)
        soltas.clear()
        assert at._conferir_e_soltar(lambda ids: bool(soltas.extend(ids)), time.time)
        assert soltas == []
        assert "espera_o_gesto GE-Proton11-13-x86_64" in subida["passo"]("--atualizar")


@pytest.mark.parametrize("quarentena", [0, 3])
@pytest.mark.parametrize(("publicada_ha", "sobe"), [(13, False), (14 + UM_MINUTO, True)])
def test_a_fila_sozinha_segura_o_proton_14_dias_e_o_sistema_segue_no_prazo_geral(
        subida: dict[str, Any], monkeypatch: pytest.MonkeyPatch, quarentena: int,
        publicada_ha: float, sobe: bool) -> None:
    subida["publicar"](NOVA, publicada_ha)
    at.gravar_a_escolha(at.Escolha(sozinho=True, quarentena=quarentena))
    recebidos: dict[str, Any] = {}

    def baixar(_p: at.Passo, dados: dict[str, Any]) -> None:
        recebidos.update(dados)

    sistema = at.Peca("sistema", "Sistema", "", "", lambda _rede: at.Versoes(
        "1", "2", publicada_em=time.time() - (3 + UM_MINUTO) * at.DIA_S), baixar)
    lista = [*_so_o_proton(), sistema]
    assert at.novas(at.conferir(lista=lista), sozinha_em=time.time()) \
        == [*(["proton"] if sobe else []), "sistema"]
    na_tela = {p["id"]: p["sobe_em"] for p in gestos.conferencia_vista()["pecas"]}
    assert na_tela == {"sistema": 0.0, "proton": 0.0 if sobe else pytest.approx(
        time.time() + at.DIA_S, abs=60)}
    desmarcada = gestos._com_a_escolha(
        at.ler_a_conferencia(), at.Escolha(sozinho=True, marcadas={"proton": False}))
    assert not any(p["sobe_em"] for p in desmarcada["pecas"])
    pedida: dict[str, Any] = {}
    with monkeypatch.context() as m:
        m.setattr(at, "rodar", lambda _ids, **k: pedida.update(k) or 0)
        assert at.main(["--rodar", "--sozinha", "proton", "sistema"]) == 0
    cortes = {k: v for k, v in pedida.items() if k.startswith("corte")}
    assert _rodar(lista, ["proton", "sistema"], **cortes) == 0, at.ler_o_andamento()
    assert _versoes_do_mapa(subida) == {NOVA if sobe else VELHA}
    assert recebidos.get("corte") == (pytest.approx(time.time() - 3 * at.DIA_S, abs=60)
                                      if quarentena else None)


@pytest.mark.parametrize("a_steam", ["fechada", "aberta no começo"])
def test_a_primeira_instalacao_traz_a_mais_nova_que_passou_da_quarentena(
        subida: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        a_steam: str) -> None:
    shutil.rmtree(subida["compat"])
    subida["publicar"](NOVA, 1, _release_do_ge(subida["rede"], tmp_path, MEIO, 10))
    if a_steam != "fechada":
        monkeypatch.setattr(pp, "_steam_gate", lambda: "steam_aberta")
        assert f"espera_a_steam {MEIO}" in subida["passo"]("--atualizar")
        _proton_de_mentira_p10(subida["compat"] / VELHA)
        monkeypatch.setattr(pp, "_steam_gate", lambda: None)
        assert f"instalada {MEIO}" in subida["passo"]("--atualizar", "--offline")
    else:
        assert f"instalada {MEIO}" in subida["passo"]("--atualizar")
    subida["passo"]("--manter", "--offline")
    assert _versoes_do_mapa(subida) == {MEIO}


def test_a_marcada_pelo_autor_volta_a_que_ja_rodava_com_a_chave_desligada(
        subida: dict[str, Any], tmp_path: Path) -> None:
    cache = subida["cache"]
    _subir_a_nova(subida)
    pp._gravar_registro(cache, {**pp._ler_registro(cache), "consultada_em": 0,
                                "marcadas_pelo_autor": [MAIS_VELHA]})
    mais_nova = "GE-Proton11-13-x86_64"
    _marcar_a_nova(subida, lista=[_release_do_ge(subida["rede"], tmp_path, mais_nova, 15)])
    dito = subida["passo"]("--manter")
    assert f"espera_o_gesto {mais_nova}" in dito and f"voltou {VELHA}" in dito, dito
    assert _versoes_do_mapa(subida) == {VELHA}
    assert pp.marcadas_no_registro(pp._ler_registro(cache)) == {MAIS_VELHA, NOVA}


def test_preso_na_marcada_sem_anterior_o_atualizar_vai_para_a_mais_nova_sem_marca(
        steam: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch) -> None:

    cache, compat = steam["cache"], steam["compat"]
    _preso_na_marcada_sem_anterior(steam, tmp_path)
    monkeypatch.setattr(pp, "baixar_a_ultima_do_ge", functools.partial(
        pp.baixar_a_ultima_do_ge, baixar=lambda url, destino: destino.write_bytes(
            steam["rede"].ler(url))))
    args = argparse.Namespace(conf=None, cache_dir=cache, compat_dir=compat, offline=False)
    assert pp._cmd_atualizar(args) == 0
    dito = capsys.readouterr().out
    assert f"atualizar: voltou {MEIO}" in dito, dito
    assert sorted(p.name for p in compat.iterdir()) == [MEIO]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {MEIO}
    assert _tarballs(cache) == [MEIO]


@pytest.mark.parametrize("sozinho", [False, True])
def test_quem_sai_da_marcada_sem_anterior_tambem_espera_a_quarentena(
        subida: dict[str, Any], tmp_path: Path, sozinho: bool) -> None:
    _preso_na_marcada_sem_anterior(subida, tmp_path)
    at.mudar_a_escolha(sozinho=sozinho)
    antes, nova = subida["retrato"](), "GE-Proton11-13-x86_64"
    recente = _release_do_ge(subida["rede"], tmp_path, nova, 13)
    _marcar_a_nova(subida, lista=[recente])
    subida["passo"]("--atualizar")
    assert subida["retrato"]() == antes
    assert nova not in _tarballs(subida["cache"])
    assert pp.baixar_a_ultima_do_ge(subida["cache"], forcar=True).versao == nova
    subida["passo"]("--atualizar")
    assert subida["retrato"]() == antes
    _marcar_a_nova(subida, lista=[recente, _release_do_ge(subida["rede"], tmp_path, MEIO, 15)])
    assert f"voltou {MEIO}" in subida["passo"]("--atualizar")
    assert _versoes_do_mapa(subida) == {MEIO}


def test_preso_na_marcada_sem_anterior_o_botao_da_tela_sai_dela(
        steam: dict[str, Any], tmp_path: Path) -> None:
    cache, compat = steam["cache"], steam["compat"]
    _preso_na_marcada_sem_anterior(steam, tmp_path)
    versoes = pa.versoes_do_proton(True)
    assert (versoes.instalada, versoes.publicada) == ("11-12", "11-10")
    assert versoes.tem_nova()
    assert _rodar(_so_o_proton(), ["proton"]) == 0, at.ler_o_andamento()
    assert sorted(p.name for p in compat.iterdir()) == [MEIO]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {MEIO}
    assert _tarballs(cache) == [MEIO]


def test_o_pre_lancamento_nao_sobe(steam: dict[str, Any], tmp_path: Path) -> None:
    cache = steam["cache"]
    _preso_na_marcada_sem_anterior(steam, tmp_path, pre=True)
    feito = pp.baixar_a_ultima_do_ge(
        cache, forcar=True, baixar=lambda url, destino: destino.write_bytes(
            steam["rede"].ler(url)))
    assert (feito.estado, feito.versao) == ("baixada", MEIO), feito
    assert NOVA in pp.marcadas_no_registro(pp._ler_registro(cache))


def test_sem_como_rodar_a_ficha_a_nova_nao_sobe_nem_fica_na_steam(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:

    cache, compat = steam["cache"], steam["compat"]
    assert pp.baixar_a_ultima_do_ge(cache, forcar=True, baixar=lambda url, destino:
                                    destino.write_bytes(steam["rede"].ler(url))).estado == "baixada"

    def sem_ficha(*_a: object, **_k: object) -> qp.Ficha:
        raise OSError("a ficha não roda")

    monkeypatch.setattr(qp, "ficha", sem_ficha)
    feito = pp.instalar_a_ultima_do_cache(pp._load_conf(None), compat_dir=compat, cache_dir=cache)
    assert feito.estado != "instalada", feito
    assert sorted(p.name for p in compat.iterdir()) == [VELHA]


def test_a_velha_que_um_jogo_fora_do_pino_usa_fica_e_o_pacote_dela_sai(
        steam: dict[str, Any]) -> None:
    vdf, compat, cache = steam["vdf"], steam["compat"], steam["cache"]
    _subir_a_nova(steam)
    texto = vdf.read_text(encoding="utf-8")
    vdf.write_text(texto.replace(f'"{NOVA}"', f'"{VELHA}"', 1), encoding="utf-8")
    pp.lock_proton_for_all_games(conf=pp._load_conf(None), todos=True)
    assert pp.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))["10"] == VELHA
    pp.apagar_as_sobras()
    assert sorted(p.name for p in compat.iterdir()) == [NOVA, VELHA]
    assert _tarballs(cache) == [NOVA]


def test_a_velha_em_uso_agora_fica(steam: dict[str, Any]) -> None:
    import subprocess
    import sys

    compat, cache = steam["compat"], steam["cache"]
    _subir_a_nova(steam)
    vivo = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)",
                             str(compat / VELHA / "proton")])
    try:
        pp.apagar_as_sobras()
        assert sorted(p.name for p in compat.iterdir()) == [NOVA, VELHA]
    finally:
        vivo.kill()
        vivo.wait()
    pp.apagar_as_sobras()
    assert sorted(p.name for p in compat.iterdir()) == [NOVA]
    assert _tarballs(cache) == [NOVA]


def test_a_nova_reprovada_na_ficha_sai_do_cache_e_nao_se_baixa_de_novo(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:

    cache, compat = steam["cache"], steam["compat"]
    baixados: list[str] = []

    def baixar(url: str, destino: Path) -> None:
        baixados.append(url)
        destino.write_bytes(steam["rede"].ler(url))

    monkeypatch.setattr(qp, "ficha", lambda pasta, *_a, **_k: qp.Ficha(
        versao=pasta.name, faltas=["sem a string do contrato"] if pasta.name == NOVA else []))
    assert pp.baixar_a_ultima_do_ge(cache, forcar=True, baixar=baixar).estado == "baixada"
    conf = pp._load_conf(None)
    assert pp.instalar_a_ultima_do_cache(conf, compat_dir=compat, cache_dir=cache).estado \
        == "reprovou"
    pp.apagar_as_sobras()
    assert NOVA not in _tarballs(cache)
    for forcar in (True, False):
        feito = pp.baixar_a_ultima_do_ge(cache, forcar=forcar, baixar=baixar)
        assert feito.estado == "reprovou" and "sem a string" in feito.detalhe, feito
    assert baixados == [URL_DO_TAR]
    assert pp.instalar_a_ultima_do_cache(conf, compat_dir=compat, cache_dir=cache).estado \
        != "instalada"
    assert sorted(p.name for p in compat.iterdir()) == [VELHA]


def test_a_sem_marca_reprovada_na_ficha_nao_se_extrai_a_cada_passada_e_a_marcada_segue(
        steam: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch) -> None:


    cache, compat = steam["cache"], steam["compat"]
    _preso_na_marcada_sem_anterior(steam, tmp_path)
    monkeypatch.setattr(qp, "ficha", lambda pasta, *_a, **_k: qp.Ficha(
        versao=pasta.name, faltas=["sem a string do contrato"] if pasta.name == MEIO else []))
    monkeypatch.setattr(pp, "baixar_a_ultima_do_ge", functools.partial(
        pp.baixar_a_ultima_do_ge, baixar=lambda url, destino: destino.write_bytes(
            steam["rede"].ler(url))))
    extraidas: list[str] = []
    extrair = pp._extract_verified_tarball
    monkeypatch.setattr(pp, "_extract_verified_tarball", lambda tar, nome, pasta: (
        extraidas.append(nome), extrair(tar, nome, pasta))[1])
    args = argparse.Namespace(conf=None, cache_dir=cache, compat_dir=compat, offline=False)
    for _ in range(3):
        assert pp._cmd_atualizar(args) == 0
    dito = capsys.readouterr().out
    assert "sem a string do contrato" in dito, dito
    assert extraidas == [MEIO]
    assert sorted(p.name for p in compat.iterdir()) == [NOVA]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {NOVA}
    assert MEIO not in _tarballs(cache)


@pytest.mark.parametrize("caminho", ["linha de comando", "botão da tela"])
def test_preso_na_marcada_sem_anterior_e_de_cache_vazio_baixa_a_sem_marca_e_troca(
        steam: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        caminho: str) -> None:

    cache, compat = steam["cache"], steam["compat"]
    _preso_na_marcada_sem_anterior(steam, tmp_path)
    for pacote in cache.glob("*.tar.gz"):
        pacote.unlink()
    registro = pp._ler_registro(cache)
    assert registro["name"] == NOVA and not registro.get("anterior")
    assert _tarballs(cache) == [] and sorted(p.name for p in compat.iterdir()) == [NOVA]
    if caminho == "linha de comando":
        monkeypatch.setattr(pp, "baixar_a_ultima_do_ge", functools.partial(
            pp.baixar_a_ultima_do_ge, baixar=lambda url, destino: destino.write_bytes(
                steam["rede"].ler(url))))
        args = argparse.Namespace(conf=None, cache_dir=cache, compat_dir=compat, offline=False)
        assert pp._cmd_atualizar(args) == 0
    else:
        assert pa.versoes_do_proton(True).tem_nova()
        assert _rodar(_so_o_proton(), ["proton"]) == 0, at.ler_o_andamento()
    assert sorted(p.name for p in compat.iterdir()) == [MEIO]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {MEIO}
    assert _tarballs(cache) == [MEIO]


def test_a_volta_das_camadas_apaga_a_escolha_e_a_steam_volta_a_decidir(tmp_path: Path) -> None:
    cv.gravar_camadas_da_steam_fora(True, config_home=tmp_path)
    assert cv.camadas_da_steam_fora(tmp_path)
    cv.gravar_camadas_da_steam_fora(False, config_home=tmp_path)
    assert not cv.camadas_da_steam_fora(tmp_path)
    assert not cv.caminho_da_escolha(tmp_path).exists()


FIXADA = "GE-Proton11-7-x86_64"


SHA = "a" * 64


RECIBO_PASSOU = f"""\
versão,sha256,ficha,rodada,veredito,prova,data
{FIXADA},{SHA},passou,herdada,passou,,2026-10-16
"""


RECIBO_SEM_A_FIXADA = """\
versão,sha256,ficha,rodada,veredito,prova,data
GE-Proton11-8-x86_64,bbbb,passou,herdada,passou,,2026-10-16
"""


SCRIPT_DO_PROTON = "import os\n"


def _proton_de_mentira(compat: Path, nome: str, *, cumpre_o_contrato: bool = True) -> Path:
    pasta = compat / nome
    wine = pasta / "files" / "lib" / "wine"
    wine.mkdir(parents=True)
    (pasta / "proton").write_text(SCRIPT_DO_PROTON, encoding="utf-8")
    (pasta / "version").write_text(f"1 {nome}\n", encoding="utf-8")
    if cumpre_o_contrato:
        for _componente, arquivos, texto in qp.CONTRATO_DE_STRINGS:
            alvo = wine / arquivos[0]
            alvo.parent.mkdir(parents=True, exist_ok=True)
            with alvo.open("ab") as f:
                f.write(texto.encode("ascii") + b"\0")
    return pasta


def _linhas(
    compat: Path,
    *,
    recibo: str | None,
    pino_sha: str = SHA,
    pino: bool = True,
    mapa: dict[str, str] | None = None,
) -> list[tuple[str, str]]:
    return qp.linhas_do_doctor(
        recibo=qp.ler_recibo(recibo) if recibo is not None else None,
        pino={"name": FIXADA, "sha256": pino_sha} if pino else None,
        compat_dir=compat,
        mapa_dos_jogos=mapa or {},
        nome_do_jogo=lambda appid: f"Jogo {appid}",
    )


def _tags(linhas: list[tuple[str, str]]) -> list[str]:
    return [tag for tag, _ in linhas]


def test_o_fixado_com_recibo_passou_e_ok(tmp_path: Path) -> None:
    _proton_de_mentira(tmp_path, FIXADA)
    linhas = _linhas(tmp_path, recibo=RECIBO_PASSOU)
    assert linhas[0] == (
        qp.TAG_OK,
        f"o Proton fixado ({FIXADA}) tem o recibo «passou» com o mesmo sha256",
    )
    assert qp.TAG_WARN not in _tags(linhas), linhas


def test_o_fixado_sem_recibo_avisa(tmp_path: Path) -> None:
    _proton_de_mentira(tmp_path, FIXADA)
    linhas = _linhas(tmp_path, recibo=RECIBO_SEM_A_FIXADA)
    avisos = [msg for tag, msg in linhas if tag == qp.TAG_WARN]
    assert any("não tem linha no recibo" in msg for msg in avisos), linhas


def test_o_fixado_com_outro_sha256_avisa(tmp_path: Path) -> None:
    _proton_de_mentira(tmp_path, FIXADA)
    linhas = _linhas(tmp_path, recibo=RECIBO_PASSOU, pino_sha="c" * 64)
    assert any(tag == qp.TAG_WARN and "sha256" in msg for tag, msg in linhas), linhas


def test_o_fixado_que_sumiu_do_disco_avisa(tmp_path: Path) -> None:
    linhas = _linhas(tmp_path, recibo=RECIBO_PASSOU)
    assert any(
        tag == qp.TAG_WARN and FIXADA in msg and "não está em" in msg for tag, msg in linhas
    ), linhas


def test_sem_o_recibo_na_instalacao_diz_e_nao_avisa(tmp_path: Path) -> None:
    _proton_de_mentira(tmp_path, FIXADA)
    linhas = _linhas(tmp_path, recibo=None)
    assert qp.TAG_WARN not in _tags(linhas), linhas
    assert any("recibo" in msg and "não veio" in msg for _, msg in linhas), linhas


def test_sem_o_pino_na_instalacao_diz_e_nao_avisa(tmp_path: Path) -> None:
    linhas = _linhas(tmp_path, recibo=RECIBO_PASSOU, pino=False)
    assert qp.TAG_WARN not in _tags(linhas), linhas
    assert any("proton-pin.conf" in msg for _, msg in linhas), linhas


def test_o_instalado_que_o_recibo_reprovou_avisa(tmp_path: Path) -> None:
    _proton_de_mentira(tmp_path, FIXADA)
    _proton_de_mentira(tmp_path, "GE-Proton11-8-x86_64")
    recibo = (
        RECIBO_PASSOU
        + "GE-Proton11-8-x86_64,bbbb,passou,a háptica não chegou,reprovou,háptica,2026-10-17\n"
    )
    linhas = _linhas(tmp_path, recibo=recibo)
    da_oito = [(t, m) for t, m in linhas if m.startswith("GE-Proton11-8-x86_64:")]
    assert da_oito and da_oito[0][0] == qp.TAG_WARN, linhas
    assert "reprovou (háptica)" in da_oito[0][1]


def test_o_instalado_que_passou_mas_a_ficha_de_hoje_nao_confere_avisa(tmp_path: Path) -> None:
    _proton_de_mentira(tmp_path, FIXADA, cumpre_o_contrato=False)
    linhas = _linhas(tmp_path, recibo=RECIBO_PASSOU)
    da_fixada = [(t, m) for t, m in linhas if m.startswith(f"{FIXADA}: recibo")]
    assert da_fixada and da_fixada[0][0] == qp.TAG_WARN, linhas


def test_o_instalado_sem_recibo_e_so_informacao(tmp_path: Path) -> None:
    _proton_de_mentira(tmp_path, FIXADA)
    _proton_de_mentira(tmp_path, "GE-Proton9-27", cumpre_o_contrato=False)
    linhas = _linhas(tmp_path, recibo=RECIBO_PASSOU)
    do_outro = [(t, m) for t, m in linhas if m.startswith("GE-Proton9-27:")]
    assert do_outro and do_outro[0][0] == qp.TAG_INFO, linhas
    assert "sem recibo" in do_outro[0][1]


def test_cada_jogo_aparece_na_versao_em_que_roda(tmp_path: Path) -> None:
    _proton_de_mentira(tmp_path, FIXADA)
    linhas = _linhas(tmp_path, recibo=RECIBO_PASSOU, mapa={"9900010": FIXADA, "9900020": FIXADA,
                                                            "0": FIXADA})
    do_mapa = [(t, m) for t, m in linhas if m.startswith(f"{FIXADA}: Jogo")]
    assert do_mapa == [(qp.TAG_INFO, f"{FIXADA}: Jogo 9900010, Jogo 9900020")], linhas


def test_o_jogo_cujo_proton_de_terceiros_sumiu_do_disco_avisa_pelo_nome(tmp_path: Path) -> None:
    _proton_de_mentira(tmp_path, FIXADA)
    linhas = _linhas(
        tmp_path, recibo=RECIBO_PASSOU, mapa={"9900010": "GE-Proton10-34", "9900020": "proton_10"}
    )
    avisos = [m for t, m in linhas if t == qp.TAG_WARN]
    assert avisos == ["Jogo 9900010 usa(m) o GE-Proton10-34, que sumiu de " + str(tmp_path)], linhas
    assert any(m == "proton_10: Jogo 9900020" for _, m in linhas)


def test_o_nome_interno_da_pasta_conta_como_presente(tmp_path: Path) -> None:
    pasta = _proton_de_mentira(tmp_path, FIXADA)
    (pasta / "compatibilitytool.vdf").write_text(
        '"compatibilitytools"\n{\n  "compat_tools"\n  {\n'
        '    "GE-Proton-apelido" // x\n    {\n    }\n  }\n}\n',
        encoding="utf-8",
    )
    linhas = _linhas(tmp_path, recibo=RECIBO_PASSOU, mapa={"9900010": "GE-Proton-apelido"})
    assert qp.TAG_WARN not in _tags(linhas), linhas


@pytest.fixture
def doctor_sem_o_resto(monkeypatch: pytest.MonkeyPatch) -> Callable[[list[tuple[str, str]]], int]:
    async def sem_daemon() -> list[tuple[str, str]]:
        return []

    monkeypatch.setattr(cmd_doctor, "_find_doctor_sh", lambda: None)
    monkeypatch.setattr(cmd_doctor, "_avisar_ausente", lambda *a, **k: None)
    monkeypatch.setattr(cmd_doctor, "_print_storm_block", lambda: 0)
    monkeypatch.setattr(cmd_doctor, "_print_bloco_perfis", lambda: False)
    for bloco in ("_print_bloco_contratos", "_print_bloco_janela_nativa", "_print_bloco_extensoes",
                  "_print_bloco_steam_em_caixa", "_print_bloco_receitas"):
        monkeypatch.setattr(cmd_doctor, bloco, lambda: 0)
    monkeypatch.setattr(cmd_doctor, "_daemon_checks", sem_daemon)

    def rodar(linhas_do_proton: list[tuple[str, str]]) -> int:
        monkeypatch.setattr(
            qp, "linhas_do_doctor_desta_maquina", lambda home=None: linhas_do_proton
        )
        with pytest.raises(typer.Exit) as saiu:
            cmd_doctor.doctor_cmd()
        return int(saiu.value.exit_code)

    return rodar


def test_o_doctor_imprime_o_bloco_do_proton_fixado(
    doctor_sem_o_resto: Callable[[list[tuple[str, str]]], int], capsys: pytest.CaptureFixture[str]
) -> None:
    rc = doctor_sem_o_resto([(qp.TAG_OK, "o Proton fixado (X) tem o recibo")])
    saida = capsys.readouterr().out
    assert "== Proton fixado" in saida
    assert "[ OK ] o Proton fixado (X) tem o recibo" in saida
    assert rc == 0


def test_o_aviso_do_proton_fixado_sobe_o_codigo_de_saida(
    doctor_sem_o_resto: Callable[[list[tuple[str, str]]], int],
) -> None:
    assert doctor_sem_o_resto([(qp.TAG_WARN, "o pino não tem linha no recibo")]) == 1


def test_o_recibo_e_achado_onde_a_instalacao_o_pos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.utils import repo_files

    share = tmp_path / "share" / "hefesto-dualsense4unix"
    (share / "docs" / "data").mkdir(parents=True)
    (share / qp.CAMINHO_DO_RECIBO).write_text(RECIBO_PASSOU, encoding="utf-8")
    monkeypatch.setattr(repo_files, "bases_de_instalacao", lambda: (share,))
    assert qp.caminho_do_recibo() == share / qp.CAMINHO_DO_RECIBO


def test_o_recibo_e_o_pino_desta_casa_dao_ok_no_doctor(tmp_path: Path) -> None:
    from hefesto_dualsense4unix.integrations import proton_pin as pp

    conf = pp.default_pin_conf_path()
    assert conf is not None
    nome = pp.parse_pin_conf(conf.read_text(encoding="utf-8"))["name"]
    compat = tmp_path / ".steam" / "steam" / "compatibilitytools.d"
    compat.mkdir(parents=True)
    (compat.parent / "steamapps").mkdir()
    _proton_de_mentira(compat, nome)
    linhas = qp.linhas_do_doctor_desta_maquina(home=tmp_path)
    assert linhas[0][0] == qp.TAG_OK, linhas
    assert nome in linhas[0][1]
    assert qp.TAG_WARN not in _tags(linhas), linhas


def test_sem_steam_na_maquina_o_doctor_nao_avisa_o_proton_fora_do_disco(
    tmp_path: Path,
) -> None:
    linhas = qp.linhas_do_doctor_desta_maquina(home=tmp_path)
    assert qp.TAG_WARN not in _tags(linhas), linhas
    assert any(t == qp.TAG_INFO and "nenhuma Steam" in x for t, x in linhas), linhas
    assert any(t == qp.TAG_OK and "recibo «passou»" in x for t, x in linhas), linhas


def test_sem_steam_o_pino_que_diverge_do_recibo_ainda_avisa(tmp_path: Path) -> None:
    linhas = qp.linhas_do_doctor(
        recibo=qp.ler_recibo(RECIBO_PASSOU),
        pino={"name": FIXADA, "sha256": "b" * 64},
        compat_dir=tmp_path / "nao-existe",
        mapa_dos_jogos={"9900010": "GE-Proton9-1"},
        nome_do_jogo=lambda appid: f"Jogo {appid}",
        sem_steam="nenhuma Steam encontrada nesta máquina",
    )
    assert _tags(linhas).count(qp.TAG_WARN) == 1, linhas
    assert not any("Jogo 9900010" in x for _, x in linhas), linhas


CORPO = bytes(range(256)) * 4096


CORTE = 300_000


NOME = "GE-Proton10-99"


DO_VIGIA = f"{NOME}-x86_64"


class _Servidor:
    def __init__(self, cortes: list[int | None], em_pedacos: bool = False,
                 honra_range: bool = True) -> None:
        self.pedidos: list[str | None] = []
        self.cortes = list(cortes)
        dono = self

        class _H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self) -> None:
                faixa = self.headers.get("Range")
                dono.pedidos.append(faixa)
                ini = 0
                if faixa and honra_range:
                    ini = int(faixa.split("=")[1].rstrip("-"))
                    if ini >= len(CORPO):
                        self.send_response(416)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {ini}-{len(CORPO) - 1}/{len(CORPO)}")
                else:
                    self.send_response(200)
                dados = CORPO[ini:]
                corte = dono.cortes.pop(0) if dono.cortes else None
                if em_pedacos:
                    self.send_header("Transfer-Encoding", "chunked")
                    self.end_headers()
                    if corte is not None:
                        parte = dados[:corte]
                        self.wfile.write(f"{len(parte):x}\r\n".encode() + parte + b"\r\n")
                        self.wfile.flush()
                        self.close_connection = True
                        return
                    self.wfile.write(f"{len(dados):x}\r\n".encode() + dados + b"\r\n0\r\n\r\n")
                    return
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados if corte is None else dados[:corte])
                if corte is not None:
                    self.wfile.flush()
                    self.close_connection = True

            def log_message(self, *_a: object) -> None:
                return

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}/{NOME}.tar.gz"

    def fecha(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()


@pytest.fixture()
def cortando() -> Iterator[_Servidor]:
    srv = _Servidor([CORTE])
    yield srv
    srv.fecha()


def _conf(url: str, sha: str | None = None) -> dict[str, str]:
    return {"name": NOME, "url": url, "sha256": sha or hashlib.sha256(CORPO).hexdigest()}


def test_o_baixador_cortado_levanta_e_guarda_o_parcial_para_o_range(
        tmp_path: Path, cortando: _Servidor) -> None:
    parcial = tmp_path / f"{NOME}.tar.gz.hefesto-download"

    with pytest.raises(OSError, match="incompleto"):
        pp.baixar_a_release(cortando.url, parcial)
    assert parcial.stat().st_size == CORTE

    pp.baixar_a_release(cortando.url, parcial)

    assert parcial.read_bytes() == CORPO
    assert cortando.pedidos == [None, f"bytes={CORTE}-"]


def test_o_corpo_em_pedacos_cortado_tambem_e_incompleto_e_retoma(tmp_path: Path) -> None:
    srv = _Servidor([CORTE], em_pedacos=True)
    parcial = tmp_path / "x.hefesto-download"
    try:
        with pytest.raises(OSError, match="incompleto"):
            pp.baixar_a_release(srv.url, parcial)
        assert parcial.stat().st_size == CORTE
        pp.baixar_a_release(srv.url, parcial)
        assert parcial.read_bytes() == CORPO
    finally:
        srv.fecha()


def test_o_servidor_que_ignora_o_range_recomeca_do_zero_e_confere_o_tamanho(
        tmp_path: Path) -> None:
    srv = _Servidor([CORTE], honra_range=False)
    parcial = tmp_path / "x.hefesto-download"
    try:
        with pytest.raises(OSError, match="incompleto"):
            pp.baixar_a_release(srv.url, parcial)
        pp.baixar_a_release(srv.url, parcial)
        assert parcial.read_bytes() == CORPO
    finally:
        srv.fecha()


def test_o_install_cortado_guarda_o_parcial_e_a_segunda_vez_continua(
        tmp_path: Path, cortando: _Servidor) -> None:
    cache = tmp_path / "cache"
    parcial = cache / f"{NOME}.tar.gz.hefesto-download"

    primeira = pp.adiantar_para_o_cache(_conf(cortando.url), cache_dir=cache,
                                        downloader=pp.baixar_a_release)

    assert primeira.state == "unavailable"
    assert "incompleto" in primeira.detail
    assert "checksum" not in primeira.detail
    assert parcial.stat().st_size == CORTE

    segunda = pp.adiantar_para_o_cache(_conf(cortando.url), cache_dir=cache,
                                       downloader=pp.baixar_a_release)

    assert segunda.state == "em_cache"
    assert (cache / f"{NOME}.tar.gz").read_bytes() == CORPO
    assert not parcial.exists()
    assert cortando.pedidos == [None, f"bytes={CORTE}-"]


def test_o_install_com_o_tamanho_certo_e_o_sha_errado_apaga_o_parcial(
        tmp_path: Path) -> None:
    srv = _Servidor([])
    cache = tmp_path / "cache"
    try:
        res = pp.adiantar_para_o_cache(_conf(srv.url, "0" * 64), cache_dir=cache,
                                       downloader=pp.baixar_a_release)
    finally:
        srv.fecha()

    assert res.state == "checksum_mismatch"
    assert not (cache / f"{NOME}.tar.gz.hefesto-download").exists()


def _release(url: str) -> dict[str, object]:
    return {"tag_name": NOME, "published_at": "2026-01-01T00:00:00Z", "assets": [
        {"name": f"{NOME}-x86_64.tar.gz", "browser_download_url": url},
        {"name": f"{NOME}-x86_64.sha512sum", "browser_download_url": "http://x/soma"}]}


def _ler_de_mentira(url: str, sha512: str) -> object:
    def ler(endereco: str) -> bytes:
        if endereco == pp.GE_ULTIMA_API:
            return json.dumps(_release(url)).encode()
        return f"{sha512}  {NOME}-x86_64.tar.gz\n".encode()
    return ler


def test_o_vigia_cortado_guarda_o_parcial_e_a_segunda_vez_continua(
        tmp_path: Path, cortando: _Servidor) -> None:
    cache = tmp_path / "cache"
    parcial = cache / f"{DO_VIGIA}.tar.gz.hefesto-download"
    ler = _ler_de_mentira(cortando.url, hashlib.sha512(CORPO).hexdigest())

    primeira = pp.baixar_a_ultima_do_ge(cache, ler=ler, forcar=True)  # type: ignore[arg-type]

    assert primeira.estado == "falhou"
    assert "incompleto" in primeira.detalhe
    assert parcial.stat().st_size == CORTE

    segunda = pp.baixar_a_ultima_do_ge(cache, ler=ler, forcar=True)  # type: ignore[arg-type]

    assert segunda.estado == "baixada"
    assert (cache / f"{DO_VIGIA}.tar.gz").read_bytes() == CORPO
    assert cortando.pedidos == [None, f"bytes={CORTE}-"]


def test_o_vigia_com_o_tamanho_certo_e_o_sha_errado_apaga_o_parcial(tmp_path: Path) -> None:
    srv = _Servidor([])
    cache = tmp_path / "cache"
    ler = _ler_de_mentira(srv.url, "0" * 128)
    try:
        res = pp.baixar_a_ultima_do_ge(cache, ler=ler, forcar=True)  # type: ignore[arg-type]
    finally:
        srv.fecha()

    assert res.estado == "checksum"
    assert not (cache / f"{DO_VIGIA}.tar.gz.hefesto-download").exists()


trava_da_rede = pytest.fixture(name="trava_da_rede")(_apoio_o_pino_chega_a_qualquer_computador.trava_da_rede.__wrapped__)


ESCOLHIDO = "proton_11"


JOGO = "9949958"


class _Vigia:
    def __init__(self, raiz: Path, conf: Path, casa: Path,
                 capsys: pytest.CaptureFixture[str]) -> None:
        self.raiz, self.conf, self.casa, self.capsys = raiz, conf, casa, capsys

    def volta(self) -> list[str]:
        assert pp.main(["--manter", "--conf", str(self.conf),
                        "--state", str(self.casa / "estado.json")]) == 0
        return self.capsys.readouterr().out.splitlines()

    def mapa(self) -> dict[str, str]:
        return _mapa(self.raiz)


@pytest.fixture()
def vigia(mesa: Path, download_local: dict, lar: Path,
          capsys: pytest.CaptureFixture[str]) -> _Vigia:
    return _Vigia(mesa, download_local["conf"], lar, capsys)


@pytest.fixture()
def no_diario(monkeypatch: pytest.MonkeyPatch, vigia: _Vigia) -> _Vigia:
    monkeypatch.setattr(pp, "escreve_no_diario", lambda: True)
    (vigia.raiz / "config" / "config.vdf").write_text(
        _config_vdf({"0": PINO, JOGO: ESCOLHIDO}), encoding="utf-8")
    return vigia


def _ditas(linhas: list[str]) -> list[str]:
    return [x for x in linhas if "--fora-do-pino" in x]


@pytest.mark.usefixtures("trava_da_rede")
def test_o_vigia_que_reaponta_um_jogo_de_outro_proton_deixa_a_linha_no_diario(
    no_diario: _Vigia,
) -> None:
    linhas = no_diario.volta()

    assert no_diario.mapa()[JOGO] == PINO
    ditas = _ditas(linhas)
    assert len(ditas) == 1, linhas
    assert f"{JOGO} estava no {ESCOLHIDO}" in ditas[0] and f"passou para o {PINO}" in ditas[0]
    comando = shlex.split(ditas[0].rsplit(": ", 1)[1])
    assert comando[0] == sys.executable
    assert Path(comando[1]) == Path(pp.__file__).resolve()
    assert comando[2:] == ["--fora-do-pino", JOGO]


@pytest.mark.usefixtures("trava_da_rede")
def test_o_appid_gravado_pelo_fora_do_pino_nao_e_reapontado_pelo_manter_seguinte(
    no_diario: _Vigia,
) -> None:
    linha = _ditas(no_diario.volta())[0]
    assert pp.main(shlex.split(linha.rsplit(": ", 1)[1])[2:]) == 0
    no_diario.capsys.readouterr()

    volta = no_diario.volta()
    assert no_diario.mapa()[JOGO] == ESCOLHIDO, volta
    seguinte = no_diario.volta()
    assert no_diario.mapa()[JOGO] == ESCOLHIDO, seguinte
    assert not [x for x in _ditas(volta + seguinte) if JOGO in x]


@pytest.mark.usefixtures("trava_da_rede")
def test_o_jogo_que_ganha_a_entrada_nova_nao_ganha_linha(vigia: _Vigia) -> None:
    linhas = vigia.volta()
    assert vigia.mapa()[JOGO] == PINO
    assert not _ditas(linhas), linhas


NATIVO_P7 = ".local/share/bottles"


FLATPAK = ".var/app/com.usebottles.bottles/data/bottles"


VELHO = "GE-Proton9-20"


SODA = "soda-7.0-9"


ABERTO = "o Bottles está aberto: o Proton fixado entra quando ele fechar"


(DE_FABRICA,) = (f for f in censo.SEM_CARTAO if f.bloco.chave == "bottles")


def _runners(casa: Path) -> Path:
    _proton_de_mentira_p10(casa / "runners" / VELHO)
    (casa / "runners" / SODA / "bin").mkdir(parents=True)
    (casa / "runners" / SODA / "bin" / "wine").write_text("#!/bin/sh\n", encoding="utf-8")
    return casa / "runners"


def _garrafa(casa: Path, pasta: str, runner: str, nome: str = "") -> Path:
    arquivo = casa / "bottles" / pasta / "bottle.yml"
    arquivo.parent.mkdir(parents=True)
    arquivo.write_text(
        "Arch: win64\nDXVK: dxvk-2.3\nEnvironment: Gaming\n"
        f"Name: {nome or pasta}\nPath: {pasta}\nRunner: {runner}\nWindows: win10\n",
        encoding="utf-8")
    return arquivo


def _runner(arquivo: Path) -> str:
    return next(linha.split(":", 1)[1].strip()
                for linha in arquivo.read_text(encoding="utf-8").splitlines()
                if linha.startswith("Runner:"))


@pytest.mark.usefixtures("trava_da_rede")
@pytest.mark.parametrize("rel", [NATIVO_P7, FLATPAK], ids=["nativo", "flatpak"])
def test_a_garrafa_pelo_proton_vai_ao_pino_na_runners_da_casa(
        lar_p8: Path, conf: dict[str, str], rel: str) -> None:
    _pino_na(_steam_de_verdade(lar_p8))
    casa = lar_p8 / rel
    runners = _runners(casa)
    arquivo = _garrafa(casa, "Jogo-Velho", VELHO, "Jogo Velho")
    antes = arquivo.read_text(encoding="utf-8")

    feito = _apontar(lar_p8, conf)

    assert _runner(arquivo) == PINO
    assert pp.pinned_proton_installed(PINO, runners)
    assert arquivo.read_text(encoding="utf-8") == antes.replace(f"Runner: {VELHO}",
                                                               f"Runner: {PINO}")
    assert feito.reescritas == 1 and feito.fora == ()
    assert list(arquivo.parent.glob("bottle.yml.bak.hefesto-proton-*"))
    assert "Bottles" in pp.quem_usa_o_proton(lar_p8)


@pytest.mark.usefixtures("trava_da_rede")
def test_a_garrafa_pelo_wine_fica_e_e_dita_sem_extrair_o_pino(
        lar_p8: Path, conf: dict[str, str]) -> None:
    _pino_na(_steam_de_verdade(lar_p8))
    casa = lar_p8 / NATIVO_P7
    runners = _runners(casa)
    arquivo = _garrafa(casa, "Pelo-Wine", SODA, "Um Programa")
    sistema = _garrafa(casa, "Do-Sistema", "sys-wine-9.0")
    antes = (arquivo.read_bytes(), sistema.read_bytes())

    feito = _apontar(lar_p8, conf)

    assert (arquivo.read_bytes(), sistema.read_bytes()) == antes
    assert feito.reescritas == 0
    assert feito.fora == (censo.ForaDoPino("bottles", "Do-Sistema", censo.PORQUE_PELO_WINE),
                          censo.ForaDoPino("bottles", "Um Programa", censo.PORQUE_PELO_WINE))
    assert not pp.pinned_proton_installed(PINO, runners)


@pytest.mark.usefixtures("trava_da_rede")
@pytest.mark.parametrize(("nome", "dito"), [
    ("Meu\u00a0Jogo", "Meu Jogo"), ("Dois \U0001f3ae\u200d\U0001f579", "Dois \U0001f3ae \U0001f579"),
    ("L" * 230, "L" * 200)], ids=["espaco-duro", "emoji-composto", "longo"])
def test_a_garrafa_de_nome_incomum_e_dita_pelo_nome_e_nao_vira_o_lancador_inteiro(
        lar_p8: Path, conf: dict[str, str], nome: str, dito: str) -> None:
    _runners(lar_p8 / NATIVO_P7)
    _garrafa(lar_p8 / NATIVO_P7, "Incomum", SODA, nome)

    assert _apontar(lar_p8, conf).fora == (
        censo.ForaDoPino("bottles", dito, censo.PORQUE_PELO_WINE),)


@pytest.mark.usefixtures("trava_da_rede")
def test_o_runner_que_nao_se_olha_nao_segura_as_outras_garrafas(
        lar_p8: Path, conf: dict[str, str]) -> None:
    for rel in (FLATPAK, NATIVO_P7):
        _runners(lar_p8 / rel)
    torta = _garrafa(lar_p8 / FLATPAK, "Torta", "r" * 300)
    arquivos = [_garrafa(lar_p8 / rel, "Jogo-Velho", VELHO) for rel in (FLATPAK, NATIVO_P7)]
    antes = torta.read_bytes()

    assert _apontar(lar_p8, conf) == censo.FixadoNoLancador(
        2, (censo.ForaDoPino("bottles", "Torta", censo.PORQUE_ILEGIVEL),))
    assert [_runner(a) for a in arquivos] == [PINO, PINO] and torta.read_bytes() == antes


@pytest.mark.usefixtures("trava_da_rede")
def test_o_segundo_lancadores_nao_reescreve_nada(
        lar_p8: Path, conf: dict[str, str], tmp_path: Path) -> None:
    casa = lar_p8 / FLATPAK
    _runners(casa)
    arquivo = _garrafa(casa, "Jogo-Velho", VELHO)
    arquivo_conf = tmp_path / "proton-pin.conf"
    arquivo_conf.write_text("".join(f"{k}={v}\n" for k, v in conf.items()), encoding="utf-8")
    argv = ["--lancadores", "--conf", str(arquivo_conf)]

    assert pp.main(argv) == 0
    depois_da_primeira = arquivo.read_bytes(), arquivo.stat().st_ino
    copias = sorted(arquivo.parent.glob("bottle.yml.bak.*"))
    assert _runner(arquivo) == PINO

    assert pp.main(argv) == 0
    assert (arquivo.read_bytes(), arquivo.stat().st_ino) == depois_da_primeira
    assert sorted(arquivo.parent.glob("bottle.yml.bak.*")) == copias
    assert _apontar(lar_p8, conf).reescritas == 0


@pytest.mark.usefixtures("trava_da_rede")
def test_o_bottles_aberto_nao_e_escrito_e_e_dito(
        lar_p8: Path, conf: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    _pino_na(_steam_de_verdade(lar_p8))
    casa = lar_p8 / NATIVO_P7
    _runners(casa)
    arquivo = _garrafa(casa, "Jogo-Velho", VELHO)
    antes = arquivo.read_bytes()
    monkeypatch.setattr(censo, "programa_aberto", lambda comandos: "bottles" in comandos)

    feito = _apontar(lar_p8, conf)

    assert arquivo.read_bytes() == antes and feito.reescritas == 0
    assert feito.fora == (censo.ForaDoPino("bottles", "", ABERTO),
                          censo.ForaDoPino("bottles", "Jogo-Velho", censo.PORQUE_AINDA_NAO))


@pytest.mark.usefixtures("trava_da_rede")
def test_so_medir_nao_escreve_nem_extrai(lar_p8: Path, conf: dict[str, str]) -> None:
    casa = lar_p8 / NATIVO_P7
    runners = _runners(casa)
    arquivo = _garrafa(casa, "Jogo-Velho", VELHO)
    _garrafa(casa, "Pelo-Wine", SODA)
    antes = arquivo.read_bytes()

    medida = _apontar(lar_p8, conf, escrever=False)

    assert arquivo.read_bytes() == antes
    assert not pp.pinned_proton_installed(PINO, runners)
    assert medida.fora == (censo.ForaDoPino("bottles", "", censo.PORQUE_SEM_O_PINO),
                           censo.ForaDoPino("bottles", "Pelo-Wine", censo.PORQUE_PELO_WINE))

    _proton_de_mentira_p10(runners / PINO)
    medida = _apontar(lar_p8, conf, escrever=False)

    assert arquivo.read_bytes() == antes and medida.reescritas == 0
    assert censo.ForaDoPino("bottles", "Jogo-Velho", censo.PORQUE_AINDA_NAO) in medida.fora


@pytest.mark.usefixtures("trava_da_rede")
def test_o_runner_entre_aspas_e_o_runner_que_saiu_do_disco(
        lar_p8: Path, conf: dict[str, str]) -> None:
    casa = lar_p8 / NATIVO_P7
    _runners(casa)
    aspas = _garrafa(casa, "Aspas", f"'{VELHO}'", "'Com Aspas'")
    sumiu = _garrafa(casa, "Sumiu", "GE-Proton8-1")
    wine_ge = _garrafa(casa, "Wine-GE", "wine-ge-proton8-26")
    antes = wine_ge.read_bytes()
    quebrada = casa / "bottles" / "Quebrada" / "bottle.yml"
    quebrada.parent.mkdir(parents=True)
    quebrada.write_text("Name: Quebrada\nArch: win64\n", encoding="utf-8")

    feito = _apontar(lar_p8, conf)

    assert _runner(aspas) == PINO and _runner(sumiu) == PINO
    assert wine_ge.read_bytes() == antes
    assert feito.reescritas == 2
    assert feito.fora == (censo.ForaDoPino("bottles", "Quebrada", censo.PORQUE_ILEGIVEL),
                          censo.ForaDoPino("bottles", "Wine-GE", censo.PORQUE_PELO_WINE))


@pytest.mark.usefixtures("trava_da_rede")
@pytest.mark.parametrize(("argv", "aberto"), [
    (["/usr/bin/bottles"], True),
    (["/usr/bin/python3", "/app/bin/bottles"], True),
    (["/usr/bin/python3", "-sP", "/usr/bin/bottles", "--no-update"], True),
    (["vim", "bottles"], False),
    (["/usr/bin/python3", "-m", "http.server", "bottles"], False),
    (["/usr/bin/bottles-cli", "list"], False),
], ids=["nativo", "script", "script-com-opcao", "outro-programa", "outro-script", "a-cli"])
def test_o_bottles_aberto_e_o_processo_do_bottles(
        tmp_path: Path, argv: list[str], aberto: bool) -> None:
    proc = tmp_path / "proc"
    (proc / "self").mkdir(parents=True)
    (proc / "41").mkdir()
    (proc / "41" / "status").write_text(f"Uid:\t{os.getuid()}\n", encoding="utf-8")
    (proc / "41" / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
    assert censo.programa_aberto(DE_FABRICA.bloco.comandos, proc) is aberto


@pytest.mark.usefixtures("trava_da_rede")
def test_as_duas_casas_com_o_bottles_aberto_ganham_o_proton_e_esperam(
        lar_p8: Path, conf: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    arquivos = []
    for rel in (FLATPAK, NATIVO_P7):
        _runners(lar_p8 / rel)
        arquivos.append(_garrafa(lar_p8 / rel, "Jogo-Velho", VELHO))
    monkeypatch.setattr(censo, "programa_aberto", lambda comandos: "bottles" in comandos)

    feito = _apontar(lar_p8, conf)

    assert [_runner(a) for a in arquivos] == [VELHO, VELHO]
    assert all(pp.pinned_proton_installed(PINO, lar_p8 / rel / "runners") for rel in (FLATPAK, NATIVO_P7))
    assert feito.fora == (censo.ForaDoPino("bottles", "", ABERTO),
                          censo.ForaDoPino("bottles", "Jogo-Velho", censo.PORQUE_AINDA_NAO)) * 2

    monkeypatch.setattr(censo, "programa_aberto", lambda comandos: False)
    assert _apontar(lar_p8, conf) == censo.FixadoNoLancador(2, ())
    assert [_runner(a) for a in arquivos] == [PINO, PINO]


@pytest.mark.usefixtures("trava_da_rede")
def test_o_ge_mais_novo_da_runners_e_o_pino_da_casa(lar_p8: Path, conf: dict[str, str]) -> None:
    casa = lar_p8 / NATIVO_P7
    _runners(casa)
    _proton_de_mentira_p10(casa / "runners" / MAIS_NOVO)
    fica = _garrafa(casa, "Fica", MAIS_NOVO)
    sobe = _garrafa(casa, "Sobe", VELHO)

    feito = _apontar(lar_p8, conf)

    assert (_runner(fica), _runner(sobe)) == (MAIS_NOVO, MAIS_NOVO)
    assert feito == censo.FixadoNoLancador(1, ())


@pytest.mark.usefixtures("trava_da_rede")
def test_sem_python_no_path_e_com_a_casa_noutro_disco_a_garrafa_tambem_vai_ao_pino(
        lar_p8: Path, conf: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    disco = tmp_path / "disco de jogos é meu" / "bottles"
    _runners(disco)
    arquivo = _garrafa(disco, "Jogo é bom", VELHO)
    (lar_p8 / NATIVO_P7).parent.mkdir(parents=True)
    (lar_p8 / NATIVO_P7).symlink_to(disco)
    monkeypatch.setenv("PATH", str(tmp_path / "vazio"))

    assert _apontar(lar_p8, conf).reescritas == 1
    assert _runner(arquivo) == PINO


def _outro_de_fabrica(raiz: Path) -> tuple[censo.LancadorDeFabrica, ...]:
    pasta = raiz / "mods/de_fabrica/frascos"
    pasta.mkdir(parents=True)
    (raiz / "utils").symlink_to(Path(censo.__file__).resolve().parents[1] / "utils")
    for nome in ("fixador.py", censo.NOME_DO_MANIFESTO):
        texto = (censo.PASTA_DE_FABRICA / "bottles" / nome).read_text(encoding="utf-8")
        (pasta / nome).write_text(texto.replace("bottles", "frascos").replace(
            "Bottles", "Frascos"), encoding="utf-8")
    return censo.lancadores_de_fabrica(pasta.parent)


@pytest.mark.usefixtures("trava_da_rede")
def test_outro_lancador_de_fabrica_se_fixa_pela_mesma_porta_sem_o_nucleo_saber_o_nome(
        lar_p8: Path, conf: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(censo, "SEM_CARTAO", _outro_de_fabrica(tmp_path / "pacote"))
    _runners(lar_p8 / NATIVO_P7)
    do_bottles = _garrafa(lar_p8 / NATIVO_P7, "Jogo", VELHO)
    casa = lar_p8 / ".local/share/frascos"
    _runners(casa)
    (casa / "bottles").mkdir()
    shutil.move(_garrafa(casa, "Jogo", VELHO).parents[1], casa / "frascos")
    _garrafa(casa, "Programa", SODA)
    shutil.move(casa / "bottles/Programa", casa / "frascos/Programa")

    feito = _apontar(lar_p8, conf)

    assert _runner(casa / "frascos/Jogo/bottle.yml") == PINO
    assert feito == censo.FixadoNoLancador(
        1, (censo.ForaDoPino("frascos", "Programa", censo.PORQUE_PELO_WINE),))
    assert pp.quem_usa_o_proton(lar_p8) == ("Frascos",)
    assert _runner(do_bottles) == VELHO


@pytest.mark.usefixtures("trava_da_rede")
@pytest.mark.parametrize(("campo", "valor"), [
    ("cartao", "sim"), ("proton_em", []), ("proton_em", [".local/share/outra/runners"]),
    ("proton_em", ".local/share/bottles/runners"), ("fixador", None)])
def test_o_manifesto_de_fabrica_torto_se_recusa(campo: str, valor: object) -> None:
    bloco = json.loads((censo.PASTA_DE_FABRICA / "bottles" / censo.NOME_DO_MANIFESTO).read_text(
        encoding="utf-8"))["lancador"]
    censo._lancador_de_fabrica("bottles", bloco, Path("/x"))
    torto = {k: v for k, v in {**bloco, campo: valor}.items() if v is not None}
    with pytest.raises(ValueError, match="cartao" if campo == "cartao" else "proton_em"):
        censo._lancador_de_fabrica("bottles", torto, Path("/x"))


def _atalho(pasta: Path, nome: str, exec_: str, *extra: str) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f"{nome}.desktop").write_text(
        "\n".join(("[Desktop Entry]", "Type=Application", f"Name={nome.title()}",
                   f"Exec={exec_}", "Categories=Game;", *extra)) + "\n", encoding="utf-8")


@pytest.mark.usefixtures("trava_da_rede")
def test_o_atalho_do_umu_avulso_e_dito_e_o_de_outro_programa_nao(
        lar_p8: Path, conf: dict[str, str]) -> None:
    _pino_na(_steam_de_verdade(lar_p8))
    meus = lar_p8 / ".local/share/applications"
    sistema = lar_p8 / "sistema/applications"
    _atalho(meus, "corrida", "env PROTONPATH=GE-Proton WINEPREFIX=/p umu-run /p/corrida.exe")
    _atalho(meus, "pelo-caminho", "/usr/bin/umu-run /p/jogo.exe")
    _atalho(meus, "do-lutris", "lutris lutris:rungameid/7")
    _atalho(meus, "escondido", "umu-run /p/x.exe", "Hidden=true")
    _atalho(sistema, "escondido", "umu-run /p/x.exe")
    _atalho(sistema, "parecido", "meu-umu-runner /p/x.exe")
    _atalho(sistema, "de-fora", "umu-run /p/de-fora.exe")

    feito = _apontar(lar_p8, conf)

    assert feito.fora == (censo.ForaDoPino("umu", "Corrida", censo.PORQUE_UMU_AVULSO),
                          censo.ForaDoPino("umu", "Pelo-Caminho", censo.PORQUE_UMU_AVULSO))
    assert "umu" in pp.quem_usa_o_proton(lar_p8)
    assert censo.atalhos_do_umu_avulso() == ("Corrida", "Pelo-Caminho", "De-Fora")


@pytest.mark.usefixtures("trava_da_rede")
def test_sem_bottles_nem_umu_nada_muda(lar_p8: Path, conf: dict[str, str]) -> None:
    _pino_na(_steam_de_verdade(lar_p8))
    feito = _apontar(lar_p8, conf)
    assert feito == censo.FixadoNoLancador()
    assert pp.quem_usa_o_proton(lar_p8) == ("Steam",)


@pytest.mark.usefixtures("trava_da_rede")
def test_o_bottles_e_o_umu_sem_cartao_aparecem_na_linha_outros(
        lar_p8: Path, conf: dict[str, str]) -> None:

    _pino_na(_steam_de_verdade(lar_p8))
    casa = lar_p8 / NATIVO_P7
    _runners(casa)
    _garrafa(casa, "Pelo-Wine", SODA, "Minha garrafa")
    _atalho(lar_p8 / ".local/share/applications", "jogo", "umu-run /p/jogo.exe")

    fora = a07._fora_do_pino()
    lida = desenho.Leitura(do_disco=desenho.DoDisco(fora_do_pino=fora))
    cartoes = desenho.cartoes(lida)
    fila = a07._fila_de(cartoes, outros=desenho.os_outros(lida, cartoes))
    linha = exp.fila_html(fila[-1])
    na_aba = a07._resposta(lida)["blocos"][".lanc-fila"]

    assert {chave for chave, _ in fora} == {"bottles", "umu"}
    assert not {"bottles", "umu"} & {c.chave for c in cartoes}
    assert fila[-1].chave == "outros" and fila[-1].avulsa
    assert 'data-lancador="outros"' in linha and ">2 fora do Proton fixado<" in linha
    assert f"Minha garrafa (Bottles): {censo.PORQUE_PELO_WINE}" in linha
    assert f"Jogo (umu-run): {censo.PORQUE_UMU_AVULSO}" in linha
    assert "btn" not in linha and "data-gesto" not in linha
    assert 'tabindex="0"' in linha
    assert linha in na_aba


@pytest.mark.usefixtures("trava_da_rede")
def test_sem_nada_de_fora_nao_ha_linha_outros_e_o_exemplo_e_o_que_o_produto_pinta() -> None:

    cartoes = desenho.cartoes(None)
    assert desenho.os_outros(None, cartoes) is None
    assert [f.chave for f in a07._fila_de(cartoes)] == [c.chave for c in cartoes]
    exemplo = next(f for f in exp.LANCADORES if f.chave == "outros")
    assert exemplo.fora_do_pino == desenho.fora_do_pino_html(
        (("Minha garrafa (Bottles)", censo.PORQUE_PELO_WINE),
         ("Jogo do atalho (umu-run)", censo.PORQUE_UMU_AVULSO)), avulsa=True)


@pytest.mark.usefixtures("trava_da_rede")
def test_quem_virou_extensao_sem_te_la_entra_em_outros_pelo_nome_da_fila() -> None:

    lida = desenho.Leitura(
        do_disco=desenho.DoDisco(fora_do_pino=(("lutris", (("", censo.PORQUE_SEM_A_EXTENSAO),)),)),
        viraram_extensao=(("lutris", "Lutris", "https://example.invalid/hefesto-mod-lutris"),))
    outros = desenho.os_outros(lida, desenho.cartoes(lida))

    assert outros is not None
    assert f"Lutris: {censo.PORQUE_SEM_A_EXTENSAO}" in outros.fora_do_pino
    assert "lutris:" not in outros.fora_do_pino


NATIVO_P8 = ".config/heroic"


FLATPAK_P8 = ".var/app/com.heroicgameslauncher.hgl/config/heroic"


MAIS_NOVO = "GE-Proton11-10"


SEM_A_STRING = "x86_64-windows/mmdevapi.dll:PROTON_ENABLE_MHWILDS_USB_AUDIO"


@pytest.fixture()
def lar_p8(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "lar"
    casa.mkdir()
    monkeypatch.setenv("HOME", str(casa))
    for nome, rel in (("XDG_CONFIG_HOME", ".config"), ("XDG_CACHE_HOME", ".cache"),
                      ("XDG_DATA_HOME", ".local/share"), ("XDG_STATE_HOME", ".local/state")):
        monkeypatch.setenv(nome, str(casa / rel))
    monkeypatch.setattr(pp, "steam_running", lambda: False)
    monkeypatch.setattr(pp, "steam_game_running", lambda: False)
    monkeypatch.setattr(censo, "heroic_aberto", lambda: False)
    monkeypatch.setattr(censo, "programa_aberto", lambda comandos, proc=None: False)
    monkeypatch.setattr(censo, "lancadores_das_extensoes", lambda lugares=None: ())
    monkeypatch.setattr(jogos_locais, "pastas_de_atalhos",
                        lambda: [casa / ".local/share/applications", casa / "sistema/applications"])

    def _sem_rede(_url: str, _destino: Path) -> None:
        raise AssertionError("a régua foi à rede")

    monkeypatch.setattr(pp, "baixar_a_release", _sem_rede)
    monkeypatch.setattr(pp, "baixar_a_ultima_do_ge",
                        lambda *_a, **_k: pp.Atualizacao("nao_consultado"))
    return casa


@pytest.fixture()
def conf(tmp_path: Path, lar_p8: Path) -> dict[str, str]:
    tarball = _tarball(tmp_path / "release")
    cache = lar_p8 / ".cache/hefesto-dualsense4unix/proton"
    cache.mkdir(parents=True)
    shutil.copy2(tarball, cache / tarball.name)
    return {"name": PINO, "url": "https://exemplo.invalido/x.tar.gz",
            "sha256": pp.sha256_of_file(tarball)}


def _escrever(arquivo: Path, dado: object) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(json.dumps(dado), encoding="utf-8")


def _jogo_do_heroic(pasta: Path, app: str, ferramenta: dict[str, str]) -> Path:
    arquivo = pasta / "GamesConfig" / f"{app}.json"
    _escrever(arquivo, {app: {"wineVersion": ferramenta, "winePrefix": "/p"}, "version": "v0"})
    return arquivo


def _ferramenta(arquivo: Path, app: str) -> dict[str, str]:
    ferramenta: dict[str, str] = json.loads(arquivo.read_text(encoding="utf-8"))[app]["wineVersion"]
    return ferramenta


def _proton(onde: str, nome: str = VELHO) -> dict[str, str]:
    return {"bin": f"{onde}/{nome}/proton", "name": f"Proton - {nome}", "type": "proton"}


def _apontar(lar_p8: Path, conf: dict[str, str], **k: object) -> censo.FixadoNoLancador:
    return pp.apontar_os_lancadores_para_o_pino(
        lar_p8, conf=conf, compat_dir=lar_p8 / ".steam/steam/compatibilitytools.d",
        cache_dir=lar_p8 / ".cache/hefesto-dualsense4unix/proton", **k)  # type: ignore[arg-type]


@pytest.mark.usefixtures("trava_da_rede")
def test_o_minimo_e_o_11_7_e_o_conf_do_produto_o_cumpre() -> None:
    assert pp.PROTON_MINIMO == (11, 7)
    vendido = pp.parse_pin_conf((RAIZ / "assets" / "proton-pin.conf").read_text(encoding="utf-8"))
    assert qp.ordem_da_versao(vendido["name"]) >= pp.PROTON_MINIMO, vendido["name"]


@pytest.mark.usefixtures("trava_da_rede")
def test_steam_todo_jogo_e_o_atalho_de_fora_vao_ao_pino(lar_p8: Path, conf: dict[str, str]) -> None:
    raiz = _steam_de_verdade(lar_p8)
    _pino_na(raiz)
    _jogo(raiz, "9949958")
    vdf = raiz / "config" / "config.vdf"
    vdf.write_text(_config_vdf({"9949958": "proton_9", "3456789012": VELHO}), encoding="utf-8")
    pp.lock_proton_for_all_games(conf=conf, home=lar_p8, config_vdf=vdf,
                                 state_path=lar_p8 / "lock.json", todos=True,
                                 compat_dir=raiz / "compatibilitytools.d")
    mapa = pp.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))
    assert mapa == {"0": PINO, "9949958": PINO, "3456789012": PINO}, mapa


@pytest.mark.usefixtures("trava_da_rede")
def test_o_heroic_nativo_vai_ao_pino_mesmo_com_o_proton_proprio(
        lar_p8: Path, conf: dict[str, str]) -> None:
    raiz = _steam_de_verdade(lar_p8)
    pino = _pino_na(raiz)
    heroic = lar_p8 / NATIVO_P8
    jogo = _jogo_do_heroic(heroic, "abc", _proton(f"{heroic}/tools/proton"))
    _escrever(heroic / "config.json", {"defaultSettings": {"wineVersion": {
        "bin": "/opt/wine/bin/wine", "name": "Wine - 9", "type": "wine"}}})

    feito = _apontar(lar_p8, conf)

    assert _ferramenta(jogo, "abc")["bin"] == f"{pino}/proton"
    assert _ferramenta(jogo, "abc")["name"] == f"Proton - {PINO}"
    padrao = json.loads((heroic / "config.json").read_text(encoding="utf-8"))
    assert padrao["defaultSettings"]["wineVersion"]["bin"] == f"{pino}/proton"
    assert feito.reescritas == 2 and feito.fora == ()
    assert list(heroic.glob("**/*.bak.hefesto-proton-*"))


@pytest.mark.usefixtures("trava_da_rede")
def test_o_heroic_do_flatpak_ganha_o_pino_dentro_da_caixa(
        lar_p8: Path, conf: dict[str, str]) -> None:
    raiz = _steam_de_verdade(lar_p8)
    _pino_na(raiz)
    caixa = lar_p8 / FLATPAK_P8
    jogo = _jogo_do_heroic(caixa, "xyz", _proton(f"{caixa}/tools/proton"))

    feito = _apontar(lar_p8, conf)

    dentro = caixa / "tools" / "proton" / PINO
    assert pp.pinned_proton_installed(PINO, caixa / "tools" / "proton")
    assert _ferramenta(jogo, "xyz")["bin"] == f"{dentro}/proton"
    assert feito.fora == ()


@pytest.mark.usefixtures("trava_da_rede")
def test_sem_steam_o_heroic_recebe_o_pino_do_cache(lar_p8: Path, conf: dict[str, str]) -> None:
    heroic = lar_p8 / NATIVO_P8
    jogo = _jogo_do_heroic(heroic, "abc", _proton("/outro/lugar"))
    _apontar(lar_p8, conf)
    assert _ferramenta(jogo, "abc")["bin"] == f"{heroic}/tools/proton/{PINO}/proton"
    assert not (lar_p8 / ".steam").exists()


@pytest.mark.usefixtures("trava_da_rede")
@pytest.mark.parametrize("rel", [NATIVO_P8, FLATPAK_P8], ids=["nativo", "flatpak"])
def test_o_ge_mais_novo_da_casa_do_heroic_que_passa_na_ficha_e_o_pino_da_casa(
        lar_p8: Path, conf: dict[str, str], rel: str) -> None:
    _pino_na(_steam_de_verdade(lar_p8))
    casa = lar_p8 / rel
    novo = _proton_de_mentira_p10(casa / "tools" / "proton" / MAIS_NOVO)
    fica = _jogo_do_heroic(casa, "fica", _proton(f"{casa}/tools/proton", MAIS_NOVO))
    antes = fica.read_bytes()
    sobe = _jogo_do_heroic(casa, "sobe", _proton("/outro"))

    feito = _apontar(lar_p8, conf)

    assert fica.read_bytes() == antes
    assert _ferramenta(sobe, "sobe")["bin"] == f"{novo}/proton"
    assert feito.reescritas == 1 and feito.fora == ()
    assert not pp.pinned_proton_installed(PINO, casa / "tools" / "proton")
    assert _apontar(lar_p8, conf).reescritas == 0


@pytest.mark.usefixtures("trava_da_rede")
@pytest.mark.parametrize("rel", [NATIVO_P8, FLATPAK_P8], ids=["nativo", "flatpak"])
def test_o_ge_mais_novo_da_casa_que_reprova_na_ficha_vai_ao_pino(
        lar_p8: Path, conf: dict[str, str], rel: str) -> None:
    raiz = _steam_de_verdade(lar_p8)
    pino = _pino_na(raiz)
    casa = lar_p8 / rel
    _proton_de_mentira_p10(casa / "tools" / "proton" / "GE-Proton11-9", sem=SEM_A_STRING)
    jogo = _jogo_do_heroic(casa, "j", _proton(f"{casa}/tools/proton", "GE-Proton11-9"))

    feito = _apontar(lar_p8, conf)

    onde = pino if rel == NATIVO_P8 else casa / "tools" / "proton" / PINO
    assert _ferramenta(jogo, "j")["bin"] == f"{onde}/proton"
    assert feito.reescritas == 1 and feito.fora == ()


@pytest.mark.usefixtures("trava_da_rede")
def test_o_jogo_pelo_wine_fica_e_e_dito(lar_p8: Path, conf: dict[str, str]) -> None:
    _pino_na(_steam_de_verdade(lar_p8))
    heroic = lar_p8 / NATIVO_P8
    wine = {"bin": "/opt/wine/bin/wine", "name": "Wine - 9", "type": "wine"}
    jogo = _jogo_do_heroic(heroic, "w", wine)
    antes = jogo.read_bytes()

    feito = _apontar(lar_p8, conf)

    assert jogo.read_bytes() == antes
    assert feito.fora == (censo.ForaDoPino("heroic", "w", censo.PORQUE_PELO_WINE),)


@pytest.mark.usefixtures("trava_da_rede")
def test_a_dica_diz_o_titulo_do_jogo_e_nao_a_chave(lar_p8: Path, conf: dict[str, str]) -> None:
    _pino_na(_steam_de_verdade(lar_p8))
    heroic = lar_p8 / NATIVO_P8
    _jogo_do_heroic(heroic, "k9f2", {"bin": "/opt/wine/bin/wine", "name": "W", "type": "wine"})
    _jogo_do_heroic(heroic, "semtitulo", {"bin": "/opt/wine/bin/wine", "name": "W", "type": "wine"})
    _escrever(heroic / "store_cache/legendary_library.json", {"library": [
        {"app_name": "k9f2", "title": "Corrida de Inverno", "is_installed": True}]})
    _escrever(heroic / "legendaryConfig/legendary/installed.json",
              {"k9f2": {"app_name": "k9f2", "install_path": "/j", "platform": "Windows"}})

    feito = _apontar(lar_p8, conf)

    assert sorted(f.jogo for f in feito.fora) == ["Corrida de Inverno", "semtitulo"], feito.fora


@pytest.mark.usefixtures("trava_da_rede")
def test_o_jogo_nativo_do_linux_nao_conta(lar_p8: Path, conf: dict[str, str]) -> None:
    _pino_na(_steam_de_verdade(lar_p8))
    heroic = lar_p8 / NATIVO_P8
    _escrever(heroic / "gog_store" / "installed.json", {"installed": [
        {"appName": "nat", "platform": "linux", "install_path": "/j"}]})
    jogo = _jogo_do_heroic(heroic, "nat", {"bin": "", "name": "", "type": "wine"})
    feito = _apontar(lar_p8, conf)
    assert feito.fora == () and _ferramenta(jogo, "nat")["bin"] == ""


@pytest.mark.usefixtures("trava_da_rede")
def test_o_heroic_aberto_nao_e_escrito_e_e_dito(
        lar_p8: Path, conf: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    _pino_na(_steam_de_verdade(lar_p8))
    jogo = _jogo_do_heroic(lar_p8 / NATIVO_P8, "abc", _proton("/outro"))
    antes = jogo.read_bytes()
    monkeypatch.setattr(censo, "heroic_aberto", lambda: True)

    feito = _apontar(lar_p8, conf)

    assert jogo.read_bytes() == antes and feito.reescritas == 0
    assert censo.ForaDoPino("heroic", "", censo.PORQUE_HEROIC_ABERTO) in feito.fora


@pytest.mark.usefixtures("trava_da_rede")
def test_so_medir_nao_escreve_e_diz_quem_esta_fora(lar_p8: Path, conf: dict[str, str]) -> None:
    _pino_na(_steam_de_verdade(lar_p8))
    caixa = lar_p8 / FLATPAK_P8
    jogo = _jogo_do_heroic(lar_p8 / NATIVO_P8, "abc", _proton("/outro"))
    _jogo_do_heroic(caixa, "xyz", _proton("/outro"))
    antes = jogo.read_bytes()

    medida = _apontar(lar_p8, conf, escrever=False)

    assert jogo.read_bytes() == antes
    assert not (caixa / "tools").exists()
    assert set(medida.fora) == {
        censo.ForaDoPino("heroic", "abc", censo.PORQUE_AINDA_NAO),
        censo.ForaDoPino("heroic", "", censo.PORQUE_SEM_O_PINO)}


@pytest.mark.usefixtures("trava_da_rede")
def test_o_que_nao_se_le_ou_nao_se_extrai_e_dito(lar_p8: Path, conf: dict[str, str],
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    _jogo_do_heroic(lar_p8 / NATIVO_P8, "abc", _proton("/outro"))

    def _sem_disco(*_a: object, **_k: object) -> None:
        raise PermissionError(13, "Permissão negada")

    monkeypatch.setattr(pp, "ensure_pinned_proton", _sem_disco)
    assert _apontar(lar_p8, conf).fora == (
        censo.ForaDoPino("heroic", "", censo.PORQUE_SEM_O_PINO),)

    monkeypatch.setattr(censo, "pastas_que_existem", _sem_disco)
    assert _apontar(lar_p8, conf).fora == (
        censo.ForaDoPino("heroic", "", censo.PORQUE_ILEGIVEL),)
    assert pp.quem_usa_o_proton(lar_p8) == ()


FIXADOR = textwrap.dedent("""\
    import json, os, pathlib
    jogos = pathlib.Path(os.environ["HOME"]) / ".config/lutris/games"
    fixados = 0
    for yml in sorted(jogos.glob("*.yml")):
        texto = yml.read_text()
        nome = os.environ["HEFESTO_PROTON_NOME"]
        novo = texto.replace("version: GE-Proton9-20", "version: " + nome)
        if novo != texto:
            yml.write_text(novo)
            fixados += 1
    fora = [{"nome": "Um do Wine", "porque": "roda pelo Wine"}]
    print(json.dumps({"fixados": fixados, "fora": fora}))
""")


def _extensao_do_lutris(lar_p8: Path, monkeypatch: pytest.MonkeyPatch, *,
                        com_fixador: bool) -> Path:
    pasta = lar_p8 / ".local/share/hefesto-dualsense4unix/mods/lutris"
    pasta.mkdir(parents=True)
    (pasta / "fixar.py").write_text(FIXADOR, encoding="utf-8")
    bloco: dict[str, object] = {"rotulo": "Lutris", "comandos": ["lutris"],
                                "leitor": {"executar": ["python3", "ler.py"]}}
    if com_fixador:
        bloco["fixador"] = {"executar": ["python3", "fixar.py"], "fontes": [".config/lutris"]}
    lido = censo.lancador_da_modificacao("lutris", bloco, pasta)
    monkeypatch.setattr(censo, "lancadores_das_extensoes",
                        lambda lugares=None: (censo.LancadorDaExtensao(lido),))
    monkeypatch.setattr(censo, "ler_por_processo", lambda leitor, **_k: censo.BibliotecaDoLancador(
        "Lutris", censo.LIDO, None, [censo.JogoDoLancador("j1", "Um Jogo", proton=VELHO)]))
    yml = lar_p8 / ".config/lutris/games/um-jogo.yml"
    yml.parent.mkdir(parents=True)
    yml.write_text(f"game:\n  exe: /x\nwine:\n  version: {VELHO}\n", encoding="utf-8")
    return yml


@pytest.mark.usefixtures("trava_da_rede")
@pytest.mark.parametrize("caixa", [False, True], ids=["sem-bwrap", "na-caixa-do-bwrap"])
def test_o_lutris_pela_extensao_fixa_pelo_manifesto(
        lar_p8: Path, conf: dict[str, str], monkeypatch: pytest.MonkeyPatch, caixa: bool) -> None:
    if caixa:
        exigir_caixa_do_bwrap()
    _pino_na(_steam_de_verdade(lar_p8))
    yml = _extensao_do_lutris(lar_p8, monkeypatch, com_fixador=True)

    feito = _apontar(lar_p8, conf, bwrap=caixa)

    assert f"version: {PINO}" in yml.read_text(encoding="utf-8")
    assert feito.reescritas == 1
    assert feito.fora == (censo.ForaDoPino("lutris", "Um do Wine", "roda pelo Wine"),)


def test_o_mod_ligar_diz_por_que_o_proton_nao_foi_fixado(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.cli import cmd_mod

    fora = [("", "falta o bubblewrap"), ("Um", "aberto"), ("Dois", "aberto"), ("Três", "ilegível")]
    monkeypatch.setattr(pp, "fixar_a_extensao_que_ligou", lambda _id: censo.FixadoNoLancador(
        0, tuple(censo.ForaDoPino("lutris", jogo, porque) for jogo, porque in fora)))
    ditas: list[str] = []
    monkeypatch.setattr(cmd_mod, "_dizer", ditas.append)
    cmd_mod._fixar_o_proton_da_extensao(
        SimpleNamespace(id="lutris", lancador={"fixador": {"executar": ["x"]}}))
    assert ditas == ["Proton não fixado: falta o bubblewrap.",
                     "Proton não fixado em 2 jogos: aberto.",
                     "Proton não fixado em Três: ilegível."]


@pytest.mark.usefixtures("trava_da_rede")
def test_a_extensao_sem_fixador_e_dita_na_aba(
        lar_p8: Path, conf: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    _pino_na(_steam_de_verdade(lar_p8))
    yml = _extensao_do_lutris(lar_p8, monkeypatch, com_fixador=False)
    antes = yml.read_bytes()
    feito = _apontar(lar_p8, conf)
    assert yml.read_bytes() == antes
    assert feito.fora == (censo.ForaDoPino("lutris", "Um Jogo", censo.PORQUE_SEM_FIXADOR),)


@pytest.mark.usefixtures("trava_da_rede")
def test_o_lutris_no_disco_sem_a_extensao_e_dito(lar_p8: Path, conf: dict[str, str]) -> None:
    _pino_na(_steam_de_verdade(lar_p8))
    (lar_p8 / ".config/lutris/games").mkdir(parents=True)
    feito = _apontar(lar_p8, conf)
    assert feito.fora == (censo.ForaDoPino("lutris", "", censo.PORQUE_SEM_A_EXTENSAO),)


@pytest.mark.usefixtures("trava_da_rede")
def test_o_fixador_do_manifesto_e_conferido() -> None:
    base = {"rotulo": "Lutris", "comandos": ["lutris"]}
    for ruim in ({"executar": ["fixar.py"]}, {"executar": ["fixar.py"], "fontes": ["/etc"]},
                 {"executar": ["fixar.py"], "fontes": ["../fora"]}):
        with pytest.raises(ValueError, match="fixador"):
            censo.lancador_da_modificacao("lutris", {**base, "fixador": ruim}, Path("/x"))


@pytest.mark.usefixtures("trava_da_rede")
def test_o_jogo_instalado_depois_entra_na_volta_do_vigia(
        lar_p8: Path, conf: dict[str, str], tmp_path: Path) -> None:
    heroic = lar_p8 / NATIVO_P8
    _jogo_do_heroic(heroic, "primeiro", _proton("/outro"))
    arquivo_conf = tmp_path / "proton-pin.conf"
    arquivo_conf.write_text("".join(f"{k}={v}\n" for k, v in conf.items()), encoding="utf-8")
    argv = ["--manter", "--conf", str(arquivo_conf), "--state", str(lar_p8 / "estado.json")]
    assert pp.main(argv) == 0

    novo = _jogo_do_heroic(heroic, "depois", _proton("/outro"))
    assert pp.main(argv) == 0

    assert _ferramenta(novo, "depois")["bin"] == f"{heroic}/tools/proton/{PINO}/proton"


@pytest.mark.usefixtures("trava_da_rede")
def test_o_cartao_diz_quantos_jogos_ficaram_fora_e_por_que() -> None:
    item = next(x for x in desenho.procurados(()) if x.chave == "heroic")
    fora = (("w", censo.PORQUE_PELO_WINE), ("", censo.PORQUE_HEROIC_ABERTO))
    cartao = desenho.cartao_sem_censo(item, "/casa/.config/heroic",
                                      desenho.DoDisco(fora_do_pino=(("heroic", fora),)))
    assert cartao.selo == "warn"
    assert "1 fora do Proton fixado" in cartao.diz
    assert f"w: {censo.PORQUE_PELO_WINE}" in cartao.diz
    limpo = desenho.cartao_sem_censo(item, "/casa/.config/heroic", desenho.DoDisco())
    assert limpo.selo == "localizado" and "Proton" not in limpo.diz


@pytest.mark.usefixtures("trava_da_rede")
def test_a_linha_do_lancador_na_aba_mostra_o_que_ficou_fora() -> None:

    fora = (("w", censo.PORQUE_PELO_WINE),)
    lida = desenho.Leitura(onde_estao=(("heroic", "/casa/.config/heroic"),),
                           do_disco=desenho.DoDisco(fora_do_pino=(("heroic", fora),)))
    linhas = {f.chave: exp.fila_html(f) for f in a07._fila_de(desenho.cartoes(lida))}
    assert "1 fora do Proton fixado" in linhas["heroic"], linhas["heroic"]
    assert censo.PORQUE_PELO_WINE in linhas["heroic"]
    assert "Proton fixado" not in linhas["steam"]
    exemplo = next(f for f in exp.LANCADORES if f.chave == "lutris")
    assert (exemplo.fora_do_pino == desenho.fora_do_pino_html(
        (("Corrida de Inverno", censo.PORQUE_PELO_WINE),)))


@pytest.mark.usefixtures("trava_da_rede")
def test_a_aba_agrupa_o_que_ficou_fora_por_cartao(monkeypatch: pytest.MonkeyPatch) -> None:

    medida = censo.FixadoNoLancador(0, (
        censo.ForaDoPino("heroic", "w", censo.PORQUE_PELO_WINE),
        censo.ForaDoPino("lutris", "", censo.PORQUE_SEM_FIXADOR),
        censo.ForaDoPino("heroic", "abc", censo.PORQUE_AINDA_NAO)))
    pedidos: list[bool] = []

    def _medir(**k: object) -> censo.FixadoNoLancador:
        pedidos.append(bool(k.get("escrever", True)))
        return medida

    monkeypatch.setattr(pp, "apontar_os_lancadores_para_o_pino", _medir)
    assert a07._fora_do_pino() == (
        ("heroic", (("w", censo.PORQUE_PELO_WINE), ("abc", censo.PORQUE_AINDA_NAO))),
        ("lutris", (("", censo.PORQUE_SEM_FIXADOR),)))
    assert pedidos == [False]


VDF = (
    '"InstallConfigStore"\n{\n\t"ShaderCacheManager"\n\t{\n\t\t"DisableShaderCache"\t\t"1"\n\t}\n'
    '\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n'
    '\t\t\t\t"ShaderCacheManager"\n\t\t\t\t{\n%s'
    '\t\t\t\t\t"App"\n\t\t\t\t\t{\n\t\t\t\t\t\t"DisableShaderCache"\t\t"1"\n\t\t\t\t\t}\n'
    "\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n"
)


LINHA = '\t\t\t\t\t"DisableShaderCache"\t\t"%s"\n'


@pytest.fixture
def lar_p9(tmp_path, monkeypatch):
    raiz = tmp_path / ".steam" / "steam"
    (raiz / "config").mkdir(parents=True)
    vdf = raiz / "config" / "config.vdf"
    vdf.write_text(VDF % "", encoding="utf-8")
    juntado = raiz / "steamapps" / "shadercache/10/nvidiav1/GLCache/a/b"
    juntado.mkdir(parents=True)
    _tamanho(juntado / "steamapp_merged_shader_cache.bin", 2**32)
    placa = tmp_path / "nvidia"
    placa.touch()
    monkeypatch.setattr(sds, "PLACA_NVIDIA", placa)
    monkeypatch.setattr(sds, "_steam_gate", lambda: None)
    return tmp_path, vdf, juntado / "steamapp_merged_shader_cache.bin"


def _tamanho(arquivo: Path, tamanho: int) -> None:
    with arquivo.open("wb") as aberto:
        aberto.truncate(tamanho)


@pytest.mark.parametrize("antes", ["", LINHA % "0"])
def test_o_arquivo_que_estoura_desliga_e_o_uninstall_devolve(lar_p9, antes):
    home, vdf, _juntado = lar_p9
    vdf.write_text(VDF % antes, encoding="utf-8")
    assert sds.aplicar(home) == sds.DESLIGADO
    assert vdf.read_text(encoding="utf-8") == VDF % (LINHA % "1")
    assert sds.aplicar(home) == sds.NADA
    assert sds.devolver(home) == sds.DEVOLVIDO
    assert vdf.read_text(encoding="utf-8") == VDF % antes
    assert sds.devolver(home) == sds.NADA


@pytest.mark.parametrize("falta", ["placa", "tamanho"])
def test_sem_o_defeito_nada_se_escreve(lar_p9, falta):
    home, vdf, juntado = lar_p9
    if falta == "placa":
        sds.PLACA_NVIDIA.unlink()
    else:
        _tamanho(juntado, 2**32 - 1)
    assert sds.aplicar(home) == sds.NADA
    assert vdf.read_text(encoding="utf-8") == VDF % ""
    assert not sds.estado_path(home).exists()


@pytest.mark.parametrize("religado", ["", LINHA % "0"])
def test_quem_religa_na_steam_nao_e_contrariado(lar_p9, religado):
    home, vdf, _juntado = lar_p9
    assert sds.aplicar(home) == sds.DESLIGADO
    vdf.write_text(VDF % religado, encoding="utf-8")
    assert sds.aplicar(home) == sds.ESCOLHA_DA_PESSOA
    assert sds.devolver(home) == sds.DEVOLVIDO
    assert vdf.read_text(encoding="utf-8") == VDF % religado


def test_quem_ja_tinha_desligado_continua_desligado_depois_do_uninstall(lar_p9):
    home, vdf, _juntado = lar_p9
    vdf.write_text(VDF % (LINHA % "1"), encoding="utf-8")
    assert sds.aplicar(home) == sds.NADA
    assert sds.devolver(home) == sds.NADA
    assert vdf.read_text(encoding="utf-8") == VDF % (LINHA % "1")


def test_com_a_steam_aberta_espera(lar_p9, monkeypatch):
    home, vdf, _juntado = lar_p9
    monkeypatch.setattr(sds, "_steam_gate", lambda: "steam_aberta")
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    assert sds.main(["--aplicar"]) == sds.RC_ADIADO
    assert vdf.read_text(encoding="utf-8") == VDF % ""
    assert not sds.estado_path(home).exists()


def test_a_escrita_que_falha_tenta_de_novo_na_proxima(lar_p9, monkeypatch):
    home, _vdf, _juntado = lar_p9

    def cheio(*_args, **_kw):
        raise OSError("disco cheio")

    with monkeypatch.context() as m:
        m.setattr(sds, "escrever_de_terceiro", cheio)
        with pytest.raises(OSError, match="disco cheio"):
            sds.aplicar(home)
    assert sds.aplicar(home) == sds.DESLIGADO


def test_a_instalacao_nao_desliga_o_precache_sozinha_e_devolve_o_que_desligou():
    raiz = Path(__file__).resolve().parents[2]
    unit = (raiz / "assets/hefesto-steam-input-guard.service").read_text(encoding="utf-8")
    instalador = (raiz / "install.sh").read_text(encoding="utf-8")
    for texto in (unit, instalador):
        assert "--aplicar" not in "".join(
            linha for linha in texto.splitlines() if "SHADERS_DA_STEAM" in linha)
    assert "__STEAM_VIVA__ --senao /usr/bin/env python3 __SHADERS_DA_STEAM__ --devolver" in unit
    assert '"__SHADERS_DA_STEAM__=$(_palavras_para_a_unit' in instalador
    assert 'python3 "${SHADERS_DA_STEAM_PY}" --devolver' in instalador


@pytest.fixture
def versao_do_meio(lar_p9, monkeypatch):
    home, vdf, _juntado = lar_p9
    assert sds.aplicar(home) == sds.DESLIGADO
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    camadas = home / ".config/hefesto-dualsense4unix/camadas_da_steam_fora.env"
    camadas.parent.mkdir(parents=True)
    camadas.write_text(
        "# velho\nDISABLE_VK_LAYER_VALVE_steam_overlay_1=1\n"
        "DISABLE_VK_LAYER_VALVE_steam_fossilize_1=1\n", encoding="utf-8")
    return home, vdf, camadas


def test_o_que_a_versao_do_meio_desligou_volta_com_a_steam_fechada(versao_do_meio):
    home, vdf, camadas = versao_do_meio
    assert sds.main(["--devolver"]) == 0
    assert vdf.read_text(encoding="utf-8") == VDF % ""
    assert not sds.estado_path(home).exists()
    linhas = camadas.read_text(encoding="utf-8").splitlines()
    assert "DISABLE_VK_LAYER_VALVE_steam_overlay_1=1" in linhas
    assert not any("fossilize" in linha for linha in linhas)
    assert sds.main(["--devolver"]) == 0
    assert vdf.read_text(encoding="utf-8") == VDF % ""


def test_com_a_steam_aberta_a_volta_fica_pendente(versao_do_meio, monkeypatch):
    home, vdf, _camadas = versao_do_meio
    with monkeypatch.context() as m:
        m.setattr(sds, "_steam_gate", lambda: "steam_aberta")
        assert sds.main(["--devolver"]) == sds.RC_ADIADO
        assert vdf.read_text(encoding="utf-8") == VDF % (LINHA % "1")
        assert sds.estado_path(home).exists()
    assert sds.main(["--devolver"]) == 0
    assert vdf.read_text(encoding="utf-8") == VDF % ""


def test_o_config_que_nao_abre_guarda_o_registro_e_volta_depois(lar_p9):
    home, vdf, _juntado = lar_p9
    outra = home / ".local/share/Steam/config/config.vdf"
    outra.parent.mkdir(parents=True)
    outra.write_text(VDF % (LINHA % "0"), encoding="utf-8")
    assert sds.aplicar(home) == sds.DESLIGADO
    inteiro = vdf.read_bytes()
    vdf.write_bytes(inteiro + b"\xff")
    with pytest.raises(OSError, match="UTF-8"):
        sds.devolver(home)
    assert outra.read_text(encoding="utf-8") == VDF % (LINHA % "0")
    assert vdf.read_bytes() == inteiro + b"\xff"
    vdf.write_bytes(inteiro)
    assert sds.devolver(home) == sds.DEVOLVIDO
    assert vdf.read_text(encoding="utf-8") == VDF % ""
    assert not sds.estado_path(home).exists()


def test_o_que_a_pessoa_desligou_fica_desligado(lar_p9, monkeypatch):
    home, vdf, _juntado = lar_p9
    vdf.write_text(VDF % (LINHA % "1"), encoding="utf-8")
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    assert sds.main(["--devolver"]) == 0
    assert vdf.read_text(encoding="utf-8") == VDF % (LINHA % "1")


@pytest.fixture
def doctor_do_precache(lar_p9, monkeypatch, doctor_sem_o_resto, capsys):
    home, vdf, _juntado = lar_p9
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)

    def rodar(**como: bool) -> tuple[int, str]:
        monkeypatch.setattr(
            qp, "linhas_do_doctor_desta_maquina", lambda home=None: [])
        with pytest.raises(typer.Exit) as saiu:
            cmd_doctor.doctor_cmd(**como)
        return int(saiu.value.exit_code), capsys.readouterr().out

    return home, vdf, rodar


def _o_bloco_do_precache(saida: str) -> list[str]:
    _antes, _titulo, depois = saida.partition("== pré-cache de shaders da Steam ==\n")
    return [linha for linha in depois.split("\n== ")[0].splitlines() if linha.strip()]


def test_o_doctor_diz_o_precache_desligado_fora_do_hefesto(doctor_do_precache):
    _home, vdf, rodar = doctor_do_precache
    vdf.write_text(VDF % (LINHA % "1"), encoding="utf-8")
    rc, saida = rodar()
    linhas = _o_bloco_do_precache(saida)
    assert linhas == [
        f"[WARN] desligado fora do Hefesto em {vdf}: a Steam recompila os shaders a cada abertura "
        "do jogo; religa-se nas configurações da Steam, em Pré-cache de shaders: "
        "steam steam://settings/downloads"], saida
    assert rc == 1
    assert vdf.read_text(encoding="utf-8") == VDF % (LINHA % "1")


def test_o_doctor_diz_que_o_precache_do_hefesto_volta_com_a_steam_fechada(doctor_do_precache):
    home, vdf, rodar = doctor_do_precache
    assert sds.aplicar(home) == sds.DESLIGADO
    _rc, saida = rodar()
    assert _o_bloco_do_precache(saida) == [
        f"[INFO] desligado pelo Hefesto em {vdf}: volta quando a Steam fechar"], saida


@pytest.mark.parametrize("antes", ["", LINHA % "0"])
def test_o_precache_ligado_e_uma_linha_ok_com_os_indices_acima_de_4_gib(doctor_do_precache, antes):
    _home, vdf, rodar = doctor_do_precache
    vdf.write_text(VDF % antes, encoding="utf-8")
    rc, saida = rodar()
    assert _o_bloco_do_precache(saida) == [
        f"[ OK ] ligado em {vdf}; 1 índice(s) juntado(s) da NVIDIA acima de 4 GiB"], saida
    assert rc == 0


def test_o_config_ilegivel_diz_o_motivo_sem_excecao(doctor_do_precache):
    _home, vdf, rodar = doctor_do_precache
    vdf.write_bytes((VDF % (LINHA % "1")).encode() + b"\xff")
    _rc, saida = rodar()
    linhas = _o_bloco_do_precache(saida)
    assert len(linhas) == 1 and linhas[0].startswith(f"[WARN] não consegui ler {vdf}: "), saida
    assert "UTF-8" in linhas[0]


def test_duas_raizes_da_steam_dao_uma_linha_por_arquivo_tambem_no_json(doctor_do_precache):
    home, vdf, rodar = doctor_do_precache
    outra = home / ".local/share/Steam/config/config.vdf"
    outra.parent.mkdir(parents=True)
    outra.write_text(VDF % (LINHA % "1"), encoding="utf-8")
    _rc, saida = rodar()
    linhas = _o_bloco_do_precache(saida)
    assert len(linhas) == 2, saida
    assert any(str(vdf) in linha and linha.startswith("[ OK ]") for linha in linhas)
    assert any(str(outra) in linha and "fora do Hefesto" in linha for linha in linhas)
    _rc, saida = rodar(como_json=True)
    achados = [a for a in json.loads(saida) if a["bloco"] == "pré-cache de shaders da Steam"]
    assert sorted(a["tag"] for a in achados) == ["OK", "WARN"], achados
    _rc, saida = rodar(para_colar=True)
    assert "~/.local/share/Steam/config/config.vdf" in "".join(_o_bloco_do_precache(saida))


SCRIPT_DA_FIXADA = '''\
class Session:
    def init_session(self):
        if "sdlinput" in self.compat_config:
            self.env["PROTON_DISABLE_HIDRAW"] = "1"
            if "SDL_GAMECONTROLLER_IGNORE_DEVICES" in self.env:
                del self.env["SDL_GAMECONTROLLER_IGNORE_DEVICES"]
        if "PROTON_USE_XALIA" not in self.env:
            self.env["PROTON_USE_XALIA"] = "1"
'''


def _proton_de_mentira_p10(raiz: Path, script: str = SCRIPT_DA_FIXADA, sem: str = "") -> Path:
    (raiz / "files/lib/wine/x86_64-unix").mkdir(parents=True)
    (raiz / "files/lib/wine/x86_64-windows").mkdir(parents=True)
    (raiz / "proton").write_text(script, encoding="utf-8")
    (raiz / "version").write_text(f"1 {raiz.name}\n", encoding="utf-8")
    conteudos: dict[str, bytes] = {}
    for _comp, arquivos, texto in qp.CONTRATO_DE_STRINGS:
        if f"{arquivos[0]}:{texto}" == sem:
            continue
        dado = texto.encode("utf-16-le") if texto == "PROTON_DISABLE_HIDRAW" else texto.encode()
        alvo = arquivos[-1] if texto == "PROTON_DISABLE_HIDRAW" else arquivos[0]
        conteudos[alvo] = conteudos.get(alvo, b"\x00") + dado + b"\x00"
    for relativo, dado in conteudos.items():
        (raiz / "files/lib/wine" / relativo).write_bytes(dado)
    return raiz


ENVS = (
    "SDL_GAMECONTROLLER_IGNORE_DEVICES",
    "PROTON_DISABLE_HIDRAW",
    "PROTON_USE_XALIA",
    "PROTON_SONY_AUTO_XINPUT",
)


def test_a_ficha_da_fixada_passa(tmp_path: Path) -> None:
    fixada = _proton_de_mentira_p10(tmp_path / "GE-Proton11-7")
    f = qp.ficha(fixada, fixada, ENVS)
    assert f.passou, f.faltas
    assert f.mudancas == []


def test_a_ficha_reprova_sem_a_env_do_mhwilds_no_mmdevapi(tmp_path: Path) -> None:
    fixada = _proton_de_mentira_p10(tmp_path / "fixada")
    candidata = _proton_de_mentira_p10(
        tmp_path / "candidata",
        sem="x86_64-windows/mmdevapi.dll:PROTON_ENABLE_MHWILDS_USB_AUDIO",
    )
    f = qp.ficha(candidata, fixada, ENVS)
    assert not f.passou
    assert any("mmdevapi" in falta and "MHWILDS" in falta for falta in f.faltas)


def test_a_ficha_acha_a_string_em_utf16_e_reprova_quando_some(tmp_path: Path) -> None:
    candidata = _proton_de_mentira_p10(
        tmp_path / "c", sem="x86_64-unix/winebus.so:PROTON_DISABLE_HIDRAW"
    )
    f = qp.ficha(candidata, None, ENVS)
    assert any("PROTON_DISABLE_HIDRAW" in falta for falta in f.faltas)


def test_a_ficha_marca_o_del_do_ignore_num_ramo_novo(tmp_path: Path) -> None:
    fixada = _proton_de_mentira_p10(tmp_path / "fixada")
    script = SCRIPT_DA_FIXADA + '''\
        if self.env.get("PROTON_ENABLE_WAYLAND") == "1":
            del self.env["SDL_GAMECONTROLLER_IGNORE_DEVICES"]
        self.env.setdefault("PROTON_SONY_AUTO_XINPUT", "1")
'''
    candidata = _proton_de_mentira_p10(tmp_path / "candidata", script)
    f = qp.ficha(candidata, fixada, ENVS)
    assert f.passou
    assert any(
        "SDL_GAMECONTROLLER_IGNORE_DEVICES apaga" in m and "PROTON_ENABLE_WAYLAND" in m
        for m in f.mudancas
    ), f.mudancas
    assert any("PROTON_SONY_AUTO_XINPUT padrão" in m for m in f.mudancas)
    assert "mudança de ramo" in f.resumo()


def test_a_ficha_reprova_o_proton_da_valve_sem_as_envs_sony(tmp_path: Path) -> None:
    valve = tmp_path / "proton-10"
    (valve / "files/lib/wine/x86_64-unix").mkdir(parents=True)
    (valve / "proton").write_text(SCRIPT_DA_FIXADA, encoding="utf-8")
    f = qp.ficha(valve, None, ENVS)
    assert any("PROTON_KEEP_SONY_AUDIO_ENDPOINT_VISIBLE" in falta for falta in f.faltas)


RECIBO = """\
versão,sha256,ficha,rodada,veredito,prova,data
GE-Proton11-7-x86_64,{a},passou,herdada,passou,,2026-10-16
GE-Proton11-8-x86_64,{b},passou,a háptica não chegou,reprovou,háptica,2026-10-17
"""


def _pino(nome: str, sha: str) -> dict[str, str]:
    return {"name": nome, "url": "u", "sha256": sha}


def test_o_pino_com_versao_sem_a_linha_passou_reprova() -> None:
    recibo = qp.ler_recibo(RECIBO.format(a="a" * 64, b="b" * 64))
    assert qp.o_pino_sem_recibo(_pino("GE-Proton11-7-x86_64", "a" * 64), recibo) == []
    assert qp.o_pino_sem_recibo(_pino("GE-Proton11-8-x86_64", "b" * 64), recibo)
    assert qp.o_pino_sem_recibo(_pino("GE-Proton11-9-x86_64", "c" * 64), recibo)
    assert qp.o_pino_sem_recibo(_pino("GE-Proton11-7-x86_64", "d" * 64), recibo)


def test_entre_duas_que_passam_fica_a_mais_recente() -> None:
    texto = RECIBO.format(a="a" * 64, b="b" * 64).replace(
        "a háptica não chegou,reprovou,háptica", "passou,passou,"
    )
    recibo = qp.ler_recibo(texto)
    assert qp.a_mais_recente_que_passa(recibo) == "GE-Proton11-8-x86_64"
    assert qp.o_pino_sem_recibo(_pino("GE-Proton11-7-x86_64", "a" * 64), recibo)
    assert qp.o_pino_sem_recibo(_pino("GE-Proton11-8-x86_64", "b" * 64), recibo) == []


def test_a_linha_do_recibo_so_passa_com_a_ficha_e_a_rodada() -> None:
    f = qp.Ficha(versao="GE-Proton11-8-x86_64")
    assert ",passou,passou,," in qp.linha_do_recibo(f, "b" * 64, "passou", "2026-10-17")
    assert ",reprovou," in qp.linha_do_recibo(f, "b" * 64, "gatilho", "2026-10-17")
    f.faltas.append("winepulse: sem Speaker__sink")
    assert ",reprovou," in qp.linha_do_recibo(f, "b" * 64, "passou", "2026-10-17")


def _rodada():
    caminho = RAIZ / "scripts/ensaios/a_rodada_do_proton_candidato.py"
    spec = importlib.util.spec_from_file_location("a_rodada_do_proton_candidato", caminho)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def test_a_rodada_recusa_fora_da_vm_e_do_ci() -> None:
    r = _rodada()
    assert not r.na_vm_ou_no_ci({}, ("sh", "-c", "echo none; exit 1"))
    assert r.na_vm_ou_no_ci({}, ("sh", "-c", "echo kvm"))
    assert r.na_vm_ou_no_ci({"CI": "true"}, ("false",))


def test_a_matriz_cobre_vpads_transportes_mascaras_e_wayland() -> None:
    casos = _rodada().matriz()
    assert len(casos) == 2 * 2 * 3 * 2
    assert {c.mascara for c in casos} == {"dualsense", "xbox", "nintendo"}


@pytest.mark.parametrize(
    ("estrago", "prova"),
    [
        ("canais", "háptica sem endpoint"),
        ("eco", "não chegou aos canais 3-4"),
        ("gatilho", "chegou diferente"),
        ("tom", "microfone"),
        ("ks", "devices KS"),
    ],
)
def test_a_rodada_julga_cada_prova(estrago: str, prova: str) -> None:
    r = _rodada()
    caso = r.Caso(1, "cabo", "dualsense", False)
    saida = "\n".join([
        '{"prova":"contagem","hid_sony":1,"ks_por_container":{"c1":'
        + str(2 if estrago == "ks" else 1) + "}}",
        '{"prova":"haptica","achou":true,"canais":'
        + str(2 if estrago == "canais" else 4) + ',"tocou":true}',
        '{"prova":"gatilho","escreveu":true,"bytes":"0204"}',
        '{"prova":"microfone","achou":true,"fracao_no_tom":0.9}',
        '{"prova":"fim","container_sony":"c1"}',
    ])
    lado = r.MedidaDoOutroLado(
        eco_rl_rr=0.1 if estrago == "eco" else 0.9,
        bytes_no_uhid="0205" if estrago == "gatilho" else "0204",
        tom_posto=estrago != "tom",
    )
    falhas = r.julgar(caso, r.ler_sonda(saida), lado)
    assert any(prova in f for f in falhas), falhas


def test_a_rodada_inteira_passa() -> None:
    r = _rodada()
    saida = "\n".join([
        '{"prova":"contagem","hid_sony":1,"ks_por_container":{"c1":1}}',
        '{"prova":"haptica","achou":true,"canais":4,"tocou":true}',
        '{"prova":"gatilho","escreveu":true,"bytes":"0204"}',
        '{"prova":"microfone","achou":true,"fracao_no_tom":0.9}',
        '{"prova":"fim","container_sony":"c1"}',
    ])
    caso = r.Caso(1, "cabo", "dualsense", False)
    assert r.julgar(caso, r.ler_sonda(saida), r.MedidaDoOutroLado(0.9, "0204", True)) == []


steam_p11 = _casa_com_steam


DO_LUTRIS = ".config/lutris"


FLATPAK_DO_LUTRIS = ".var/app/net.lutris.Lutris/config/lutris"


DO_HEROIC = ".config/heroic"


FLATPAK_DO_HEROIC = ".var/app/com.heroicgameslauncher.hgl/config/heroic"


TODAS = {"GE-Proton10-34", "GE-Proton11-1", "GE-Proton11-3", "GE-Proton11-6-x86_64"}


def _yml(casa: Path, onde: str, relativo: str, texto: str) -> None:
    alvo = casa / onde / relativo
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text(texto, encoding="utf-8")


def _jogo_do_lutris(casa: Path, versao: str, *, nome: str = "jogo", onde: str = DO_LUTRIS) -> None:
    _yml(casa, onde, f"games/{nome}.yml", f"game:\n  exe: /x\nwine:\n  version: {versao}\n")


def _extensao_que_le(monkeypatch: pytest.MonkeyPatch, *versoes: str,
                     estado: str = censo.LIDO) -> None:
    bloco = censo.LancadorDaModificacao(
        chave="lutris", rotulo="Lutris",
        leitor=censo.LeitorPorProcesso("lutris", "Lutris", ("python3", "leitor.py"), Path("/x")))
    monkeypatch.setattr(censo, "lancadores_das_extensoes",
                        lambda lugares=None: (censo.LancadorDaExtensao(bloco),))
    jogos = [censo.JogoDoLancador(f"j{i}", f"Jogo {i}", proton=v) for i, v in enumerate(versoes)]
    monkeypatch.setattr(censo, "ler_por_processo",
                        lambda leitor, **_k: censo.BibliotecaDoLancador("Lutris", estado, None,
                                                                        jogos))


def _jogo_do_heroic_p11(casa: Path, versao: str, *, app: str = "abc123", onde: str = DO_HEROIC,
                    com_bin: bool = True) -> None:
    ferramenta = {"bin": (f"{casa}/.steam/steam/compatibilitytools.d/{versao}/proton"
                          if com_bin else ""), "name": versao, "type": "proton"}
    _yml(casa, onde, f"GamesConfig/{app}.json", json.dumps(
        {app: {"wineVersion": ferramenta, "winePrefix": "/p"}, "version": "v0", "explicit": True}))


def _sobras(casa: Path) -> set[str]:
    _mapa_p11(casa, {"1": PINO_P11})
    return _nomes(pp.versoes_que_sobram(casa, pino=PINO_P11))


def test_so_a_steam_sobram_as_quatro(steam_p11: Path) -> None:
    assert _sobras(steam_p11) == TODAS


def test_o_proton_de_um_jogo_da_extensao_fica(steam_p11: Path,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    _jogo_do_lutris(steam_p11, "GE-Proton11-1")
    _extensao_que_le(monkeypatch, "GE-Proton11-1")
    assert _sobras(steam_p11) == TODAS - {"GE-Proton11-1"}


def test_o_lutris_no_disco_sem_a_extensao_mantem_tudo(steam_p11: Path) -> None:
    _jogo_do_lutris(steam_p11, "GE-Proton11-1")
    assert _sobras(steam_p11) == set()
    assert "lutris" in censo.proton_em_uso(steam_p11).duvida


def test_a_extensao_que_nao_le_mantem_tudo(steam_p11: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _jogo_do_lutris(steam_p11, "GE-Proton11-1")
    _extensao_que_le(monkeypatch, estado=censo.ILEGIVEL)
    assert _sobras(steam_p11) == set()


def test_o_proton_de_um_jogo_do_heroic_fica(steam_p11: Path) -> None:
    _jogo_do_heroic_p11(steam_p11, "GE-Proton10-34")
    assert _sobras(steam_p11) == TODAS - {"GE-Proton10-34"}


def test_o_proton_padrao_do_heroic_fica(steam_p11: Path) -> None:
    _yml(steam_p11, DO_HEROIC, "config.json", json.dumps({"defaultSettings": {"wineVersion": {
        "bin": "", "name": "GE-Proton11-3", "type": "proton"}}}))
    assert _sobras(steam_p11) == TODAS - {"GE-Proton11-3"}


def test_o_heroic_que_so_grava_o_bin_conta_pela_pasta(steam_p11: Path) -> None:
    ferramenta = {"bin": f"{steam_p11}/.steam/steam/compatibilitytools.d/GE-Proton11-1/proton",
                  "name": "Proton - GE-Proton 11-1", "type": "proton"}
    _yml(steam_p11, DO_HEROIC, "GamesConfig/x.json", json.dumps({"x": {"wineVersion": ferramenta}}))
    assert _sobras(steam_p11) == TODAS - {"GE-Proton11-1"}


def test_o_flatpak_do_heroic_conta_como_o_nativo(steam_p11: Path) -> None:
    _jogo_do_heroic_p11(steam_p11, "GE-Proton10-34", onde=FLATPAK_DO_HEROIC)
    assert _sobras(steam_p11) == TODAS - {"GE-Proton10-34"}


def test_o_lutris_flatpak_sem_a_extensao_tambem_mantem_tudo(steam_p11: Path) -> None:
    _jogo_do_lutris(steam_p11, "GE-Proton11-1", onde=FLATPAK_DO_LUTRIS)
    assert _sobras(steam_p11) == set()


def test_a_caixa_da_letra_nao_decide(steam_p11: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _extensao_que_le(monkeypatch, "ge-proton11-1")
    assert _sobras(steam_p11) == TODAS - {"GE-Proton11-1"}


def test_os_tres_lancadores_juntos_so_um_sai(steam_p11: Path,
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    _jogo_do_lutris(steam_p11, "GE-Proton11-1")
    _extensao_que_le(monkeypatch, "GE-Proton11-1")
    _jogo_do_heroic_p11(steam_p11, "GE-Proton10-34")
    _mapa_p11(steam_p11, {"1": PINO_P11, "2": "GE-Proton11-3"})
    assert _nomes(pp.versoes_que_sobram(steam_p11, pino=PINO_P11)) == {"GE-Proton11-6-x86_64"}


def test_o_censo_responde_o_que_cada_lancador_usa(steam_p11: Path,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    _jogo_do_lutris(steam_p11, "GE-Proton11-1")
    _extensao_que_le(monkeypatch, "GE-Proton11-1")
    _jogo_do_heroic_p11(steam_p11, "GE-Proton10-34")
    uso = censo.proton_em_uso(steam_p11)
    assert {"GE-Proton11-1", "GE-Proton10-34"} <= uso.versoes
    assert uso.duvida == ()


def test_o_json_do_heroic_ilegivel_mantem_tudo(steam_p11: Path) -> None:
    _yml(steam_p11, DO_HEROIC, "GamesConfig/quebrado.json", '{"x": {"wineVersion": ')
    assert _sobras(steam_p11) == set()
    assert censo.proton_em_uso(steam_p11).duvida


def test_o_config_do_heroic_ilegivel_mantem_tudo(steam_p11: Path) -> None:
    _yml(steam_p11, DO_HEROIC, "config.json", "{ isto não é json")
    assert _sobras(steam_p11) == set()


def test_um_arquivo_bom_nao_apaga_a_duvida_do_outro(steam_p11: Path) -> None:
    _jogo_do_heroic_p11(steam_p11, "GE-Proton10-34", app="bom")
    _yml(steam_p11, DO_HEROIC, "GamesConfig/ruim.json", '{"ruim": {"wineVersion": [')
    assert _sobras(steam_p11) == set()


ROTEIRO = RAIZ / "scripts" / "install_ucm_dualsense.sh"


IDS = ("ge-por-versao", "proton-da-valve-sem-som", "sdl-por-versao", "ucm-de-um-dono-so")


def _contrato(ident: str) -> cf.Contrato:
    return next(c for c in cf.CONTRATOS if c.id == ident)


def _linha(amb: cf.Ambiente, ident: str) -> tuple[str, str]:
    ((tag, mensagem),) = cf.linhas_do_doctor(amb, [_contrato(ident)])
    return tag, mensagem


class _Casa:
    def __init__(self, base: Path) -> None:
        self.home = base / "casa"
        self.usr = base / "raiz"
        self.steam = self.home / ".steam" / "steam"
        (self.steam / "config").mkdir(parents=True)
        (self.steam / "steamapps" / "common").mkdir(parents=True)
        (self.steam / "compatibilitytools.d").mkdir()
        self.usr.mkdir()
        self.mapa: dict[str, str] = {}

    @property
    def amb(self) -> cf.Ambiente:
        return cf.Ambiente(home=self.home, env={}, raiz=self.usr)

    def ge(
        self,
        pasta: str,
        *,
        version: str | None = None,
        script: str | None = None,
        interno: str | None = None,
    ) -> Path:
        alvo = self.steam / "compatibilitytools.d" / pasta
        alvo.mkdir()
        if version is not None:
            (alvo / "version").write_text(version, encoding="utf-8")
        if script is not None:
            (alvo / "proton").write_text(script, encoding="utf-8")
        if interno is not None:
            (alvo / "compatibilitytool.vdf").write_text(
                f'"compatibilitytools"\n{{\n  "compat_tools"\n  {{\n    "{interno}" // nome\n'
                '    {\n      "install_path" "."\n    }\n  }\n}\n',
                encoding="utf-8",
            )
        return alvo

    def valve(self, pasta: str, *, com_env: bool, com_script: bool = True) -> Path:
        alvo = self.steam / "steamapps" / "common" / pasta
        alvo.mkdir()
        if com_script:
            texto = f'env["{cf.ENV_DA_PILHA_DE_SOM}"] = "1"\n' if com_env else "# sem a env\n"
            (alvo / "proton").write_text(texto, encoding="utf-8")
        return alvo

    def instalado(self, appid: str, nome: str) -> None:
        (self.steam / "steamapps" / f"appmanifest_{appid}.acf").write_text(
            f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{nome}"\n'
            f'\t"installdir"\t\t"{nome}"\n}}\n',
            encoding="utf-8",
        )

    def jogo(self, appid: str, nome: str, ferramenta: str) -> None:
        self.instalado(appid, nome)
        self.padrao(ferramenta, appid=appid)

    def padrao(self, ferramenta: str, *, appid: str = "0") -> None:
        self.mapa[appid] = ferramenta
        linhas = [
            '"InstallConfigStore"', "{", '\t"Software"', "\t{", '\t\t"Valve"', "\t\t{",
            '\t\t\t"Steam"', "\t\t\t{", '\t\t\t\t"CompatToolMapping"', "\t\t\t\t{",
        ]
        for app, nome_da_ferramenta in self.mapa.items():
            linhas += [
                f'\t\t\t\t\t"{app}"', "\t\t\t\t\t{",
                f'\t\t\t\t\t\t"name"\t\t"{nome_da_ferramenta}"',
                '\t\t\t\t\t\t"config"\t\t""', '\t\t\t\t\t\t"priority"\t\t"250"',
                "\t\t\t\t\t}",
            ]
        linhas += ["\t\t\t\t}", "\t\t\t}", "\t\t}", "\t}", "}"]
        vdf = self.steam / "config" / "config.vdf"
        vdf.write_text("\n".join(linhas) + "\n", encoding="utf-8")

    def sdl(self, onde: str, versao: str) -> None:
        pasta = self.usr / onde if not onde.startswith("steam:") else (
            self.steam / "steamapps" / "common" / "SteamLinuxRuntime_4" / onde[6:]
            / "files" / "lib" / "x86_64-linux-gnu"
        )
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / f"libSDL3.so.0.{versao}").write_bytes(b"")


@pytest.fixture
def casa_p12(tmp_path: Path) -> _Casa:
    return _Casa(tmp_path)


@pytest.mark.parametrize("pasta", ["GE-Proton11-4-x86_64", "GE-Proton11-7-x86_64"])
def test_ge_dentro_da_faixa_calada(casa_p12: _Casa, pasta: str) -> None:
    casa_p12.ge(pasta)
    assert _linha(casa_p12.amb, "ge-por-versao")[0] == "[ OK ]"


_SCRIPT_COM_O_FALLBACK = """
def setup(self, appid):
    if appid in [
        "1580240",
    ]:
        self.env.setdefault("PROTON_SONY_AUTO_XINPUT", "0")
    self.env.setdefault("PROTON_SONY_AUTO_XINPUT", "1")
"""


_SCRIPT_SEM_O_FALLBACK = """
def setup(self, appid):
    if appid in ["1904"]:
        self.env["PROTON_SONY_HIDRAW_XINPUT"] = "1"
"""


def test_ge_11_8_avisa_o_que_mudou(casa_p12: _Casa) -> None:
    casa_p12.ge("GE-Proton11-8-x86_64", script=_SCRIPT_COM_O_FALLBACK)
    tag, mensagem = _linha(casa_p12.amb, "ge-por-versao")
    assert tag == "[WARN]", mensagem
    assert "GE-Proton11-8-x86_64" in mensagem
    assert "PROTON_SONY_AUTO_XINPUT=1" in mensagem and "lista por appid" in mensagem
    assert "modo escolhido" in mensagem
    assert "cat ~/.steam/steam/compatibilitytools.d/GE-Proton*/version" in mensagem


def test_ge_novo_sem_o_fallback_no_script_calado(casa_p12: _Casa) -> None:
    casa_p12.ge("GE-Proton11-99-x86_64", script=_SCRIPT_SEM_O_FALLBACK)
    assert _linha(casa_p12.amb, "ge-por-versao")[0] == "[ OK ]"


def test_o_fallback_e_lido_no_script_e_nao_no_numero(casa_p12: _Casa) -> None:
    casa_p12.ge("GE-Proton11-99-x86_64", script=_SCRIPT_COM_O_FALLBACK)
    tag, mensagem = _linha(casa_p12.amb, "ge-por-versao")
    assert tag == "[WARN]" and "PROTON_SONY_AUTO_XINPUT=1" in mensagem, mensagem
    assert "posterior" not in mensagem, mensagem


def test_ge_antes_da_pilha_do_controle_avisa(casa_p12: _Casa) -> None:
    casa_p12.ge("GE-Proton11-3-x86_64")
    tag, mensagem = _linha(casa_p12.amb, "ge-por-versao")
    assert tag == "[WARN]" and "anterior ao 11-4" in mensagem, mensagem


def test_ge_com_nome_que_nao_diz_a_versao_le_o_arquivo_version(casa_p12: _Casa) -> None:
    casa_p12.ge("GE-Proton-meu", version="1789520217 GE-Proton11-3\n")
    assert _linha(casa_p12.amb, "ge-por-versao")[0] == "[WARN]"
    casa_p12.ge("GE-Proton-outro", version="lixo\n")
    assert "GE-Proton-outro" not in _linha(casa_p12.amb, "ge-por-versao")[1]


def test_o_ge_bom_ao_lado_nao_apaga_o_aviso_do_outro(casa_p12: _Casa) -> None:
    casa_p12.ge("GE-Proton11-7-x86_64")
    casa_p12.ge("GE-Proton11-8-x86_64", script=_SCRIPT_COM_O_FALLBACK)
    tag, mensagem = _linha(casa_p12.amb, "ge-por-versao")
    assert tag == "[WARN]" and "GE-Proton11-8-x86_64" in mensagem, mensagem
    assert "GE-Proton11-7-x86_64" not in mensagem, mensagem


_SCRIPT_DO_GE = """
        if appid in [
            "111",  # Jogo Um
            "999",
        ]:
            self.env["PROTON_SONY_HIDRAW_XINPUT"] = "1"

        if appid in ["222"]:
            # self.env["PROTON_SONY_HIDRAW_XINPUT"] = "1"
            self.env.setdefault("PROTON_SONY_DUALSENSE_AS_DUALSHOCK4", "1")

        if appid in ["444"]:
            self.env["PROTON_ENABLE_HIDRAW"] = "1"
"""


def test_a_lista_por_appid_le_o_efeito_de_cada_jogo() -> None:
    assert cf._trocas_por_appid(_SCRIPT_DO_GE) == {
        "111": {"XInput"},
        "999": {"XInput"},
        "222": {"DualShock 4"},
    }


def test_o_jogo_na_lista_do_ge_e_avisado_pelo_nome(casa_p12: _Casa) -> None:
    casa_p12.ge("GE-Proton11-7-x86_64", script=_SCRIPT_DO_GE)
    casa_p12.jogo("111", "Jogo Um", "GE-Proton11-7-x86_64")
    casa_p12.jogo("222", "Jogo Dois", "GE-Proton11-7-x86_64")
    casa_p12.jogo("444", "Jogo Quatro", "GE-Proton11-7-x86_64")
    tag, mensagem = _linha(casa_p12.amb, "ge-por-versao")
    assert tag == "[WARN]", mensagem
    assert "como XInput a Jogo Um" in mensagem and "como DualShock 4 a Jogo Dois" in mensagem
    assert "Jogo Quatro" not in mensagem and "modo Xbox" in mensagem


def test_o_jogo_da_lista_noutro_proton_nao_e_avisado(casa_p12: _Casa) -> None:
    casa_p12.ge("GE-Proton11-7-x86_64", script=_SCRIPT_DO_GE)
    casa_p12.jogo("111", "Jogo Um", "proton_10")
    assert _linha(casa_p12.amb, "ge-por-versao")[0] == "[ OK ]"


def test_o_padrao_da_steam_leva_a_lista_aos_jogos_sem_escolha(casa_p12: _Casa) -> None:
    interno = "GE-Proton11-7-x86_64"
    casa_p12.ge("GE-Proton-meu", version="GE-Proton11-7", script=_SCRIPT_DO_GE, interno=interno)
    casa_p12.padrao("GE-Proton11-7-x86_64")
    casa_p12.instalado("111", "Jogo Um")
    casa_p12.jogo("222", "Jogo Dois", "proton_10")
    tag, mensagem = _linha(casa_p12.amb, "ge-por-versao")
    assert tag == "[WARN]", mensagem
    assert "Jogo Um" in mensagem and "Jogo Dois" not in mensagem


def test_a_raiz_da_steam_por_link_nao_dobra_o_aviso(tmp_path: Path) -> None:
    casa_p12 = _Casa(tmp_path)
    real = casa_p12.home / ".local" / "share" / "Steam"
    real.parent.mkdir(parents=True)
    casa_p12.steam.rename(real)
    casa_p12.steam.symlink_to(real)
    casa_p12.ge("GE-Proton11-3-x86_64")
    mensagem = _linha(casa_p12.amb, "ge-por-versao")[1]
    assert mensagem.count("GE-Proton11-3-x86_64") == 1, mensagem


def test_sem_ge_ou_sem_steam_e_informacao(casa_p12: _Casa, tmp_path: Path) -> None:
    assert _linha(casa_p12.amb, "ge-por-versao")[0] == "[INFO]"
    vazia = cf.Ambiente(home=tmp_path / "ninguem", env={}, raiz=tmp_path / "raiz")
    assert _linha(vazia, "ge-por-versao")[0] == "[INFO]"


def test_jogo_no_proton_da_valve_sem_a_env_avisa_o_nome_e_o_que_se_perde(casa_p12: _Casa) -> None:
    casa_p12.valve("Proton 10.0", com_env=False)
    casa_p12.jogo("111", "Jogo Um", "proton_10")
    casa_p12.jogo("222", "Jogo Dois", "GE-Proton11-7-x86_64")
    tag, mensagem = _linha(casa_p12.amb, "proton-da-valve-sem-som")
    assert tag == "[WARN]", mensagem
    assert "Proton 10.0: Jogo Um" in mensagem and "Jogo Dois" not in mensagem
    assert "vibração pelo som" in mensagem and "device KS" in mensagem


def test_proton_da_valve_que_traz_a_env_cala(casa_p12: _Casa) -> None:
    casa_p12.valve("Proton 10.0", com_env=True)
    casa_p12.jogo("111", "Jogo Um", "proton_10")
    assert _linha(casa_p12.amb, "proton-da-valve-sem-som")[0] == "[ OK ]"


def test_proton_da_valve_sem_jogo_nenhum_nao_tira_nada_de_ninguem(casa_p12: _Casa) -> None:
    casa_p12.valve("Proton Hotfix", com_env=False)
    casa_p12.jogo("222", "Jogo Dois", "GE-Proton11-7-x86_64")
    assert _linha(casa_p12.amb, "proton-da-valve-sem-som")[0] == "[ OK ]"


@pytest.mark.parametrize(
    ("pasta", "chave"),
    [
        ("Proton 10.0", "proton_10"),
        ("Proton Hotfix", "proton_hotfix"),
        ("Proton - Experimental", "proton_experimental"),
        ("Proton 11.0", "proton_11"),
        ("Proton 5.13", "proton_513"),
        ("Proton 6.3", "proton_63"),
        ("Proton 9.0 (Beta)", "proton_9"),
    ],
)
def test_o_nome_da_pasta_vira_o_nome_do_mapa_da_steam(casa_p12: _Casa, pasta: str, chave: str) -> None:
    assert cf._chave_do_proton_da_valve(pasta) == chave
    casa_p12.valve(pasta, com_env=False)
    casa_p12.jogo("333", "Terceiro Jogo", chave)
    assert _linha(casa_p12.amb, "proton-da-valve-sem-som")[0] == "[WARN]"


def test_o_padrao_da_steam_num_proton_da_valve_nao_sai_como_zero(casa_p12: _Casa) -> None:
    casa_p12.valve("Proton 10.0", com_env=False)
    casa_p12.padrao("proton_10")
    tag, mensagem = _linha(casa_p12.amb, "proton-da-valve-sem-som")
    assert tag == "[WARN]", mensagem
    assert "o padrão da Steam" in mensagem and ": 0" not in mensagem


def test_residuo_sem_o_script_nao_e_proton_instalado(casa_p12: _Casa) -> None:
    casa_p12.valve("Proton 11.0", com_env=False, com_script=False)
    assert _linha(casa_p12.amb, "proton-da-valve-sem-som")[0] == "[INFO]"


def test_sdl_3_4_no_runtime_da_steam_e_o_medido(casa_p12: _Casa) -> None:
    casa_p12.sdl("steam:steamrt4_platform_4.0.20260928.262390", "4.16")
    assert _linha(casa_p12.amb, "sdl-por-versao")[0] == "[ OK ]"


def test_sdl_depois_do_3_4_avisa_onde_achou(casa_p12: _Casa) -> None:
    casa_p12.sdl("steam:steamrt4_platform_4.0.20260928.262390", "5.0")
    tag, mensagem = _linha(casa_p12.amb, "sdl-por-versao")
    assert tag == "[WARN]", mensagem
    assert "SDL 3.5.0" in mensagem and "054c:0ce6" in mensagem and "0df2" not in mensagem


def test_sdl_do_sistema_depois_do_3_4_tambem_avisa(casa_p12: _Casa) -> None:
    casa_p12.sdl("usr/lib/x86_64-linux-gnu", "6.2")
    assert _linha(casa_p12.amb, "sdl-por-versao")[0] == "[WARN]"


def test_sdl_antes_do_3_4_cala(casa_p12: _Casa) -> None:
    casa_p12.sdl("usr/lib64", "2.30")
    assert _linha(casa_p12.amb, "sdl-por-versao")[0] == "[ OK ]"


def test_so_o_runtime_mais_novo_vale(casa_p12: _Casa) -> None:
    casa_p12.sdl("steam:steamrt4_platform_4.0.20260316.216358", "5.0")
    casa_p12.sdl("steam:steamrt4_platform_4.0.20260928.262390", "4.16")
    assert _linha(casa_p12.amb, "sdl-por-versao")[0] == "[ OK ]"


def test_sem_libsdl3_e_informacao(casa_p12: _Casa) -> None:
    assert _linha(casa_p12.amb, "sdl-por-versao")[0] == "[INFO]"


def _ucm(casa_p12: _Casa, *, upstream: bool, hefesto: bool) -> None:
    raiz = casa_p12.usr / "usr" / "share" / "alsa" / "ucm2" / "USB-Audio"
    raiz.mkdir(parents=True, exist_ok=True)
    if upstream:
        (raiz / "Sony").mkdir(exist_ok=True)
        (raiz / "Sony" / "DualSense-PS5-HiFi.conf").write_text("Syntax 4\n", encoding="utf-8")
    if hefesto:
        (raiz / "Hefesto").mkdir(exist_ok=True)
        (raiz / "Hefesto" / "DualSense-HiFi.conf").write_text("Syntax 4\n", encoding="utf-8")


def test_o_do_sistema_sem_o_nosso_avisa_que_a_haptica_some(casa_p12: _Casa) -> None:
    _ucm(casa_p12, upstream=True, hefesto=False)
    tag, mensagem = _linha(casa_p12.amb, "ucm-de-um-dono-so")
    assert tag == "[WARN]", mensagem
    assert "Sony/DualSense-PS5-HiFi.conf" in mensagem and "háptica" in mensagem
    assert "scripts/install_ucm_dualsense.sh" in mensagem and "--remover" not in mensagem


@pytest.mark.parametrize(("upstream", "hefesto"), [(True, True), (False, True), (False, False)])
def test_o_nosso_por_cima_ou_nenhum_cala(casa_p12: _Casa, upstream: bool, hefesto: bool) -> None:
    _ucm(casa_p12, upstream=upstream, hefesto=hefesto)
    assert _linha(casa_p12.amb, "ucm-de-um-dono-so")[0] == "[ OK ]"


def test_sem_alsa_ucm_conf_e_informacao(casa_p12: _Casa) -> None:
    assert _linha(casa_p12.amb, "ucm-de-um-dono-so")[0] == "[INFO]"


def _roteiro(base: Path, *, upstream: bool) -> tuple[subprocess.CompletedProcess[str], Path]:
    ucm = base / "ucm2"
    (ucm / "conf.d" / "USB-Audio").mkdir(parents=True)
    (ucm / "ucm.conf").write_text('Directory "conf.d/${var:Driver}"\n', encoding="utf-8")
    if upstream:
        do_sistema = ucm / "USB-Audio" / "Sony" / "DualSense-PS5-HiFi.conf"
        do_sistema.parent.mkdir(parents=True)
        do_sistema.write_text("Syntax 4\n", encoding="utf-8")
    sysfs = base / "sys"
    hub = sysfs / "devices" / "pci0000:00" / "0000:0c:00.3" / "usb1"
    hub.mkdir(parents=True)
    dispositivos = sysfs / "bus" / "usb" / "devices"
    dispositivos.mkdir(parents=True)
    (dispositivos / "usb1").symlink_to(hub)
    feito = subprocess.run(
        ["bash", str(ROTEIRO), "--raiz-ucm", str(ucm), "--sysfs", str(sysfs)],
        capture_output=True, text=True, check=False, timeout=60,
    )
    return feito, ucm


def test_o_roteiro_grava_o_nosso_mesmo_com_o_do_sistema(tmp_path: Path) -> None:
    feito, ucm = _roteiro(tmp_path, upstream=True)
    assert feito.returncode == 0, feito.stderr
    assert (ucm / "USB-Audio" / "Hefesto" / "DualSense-HiFi.conf").is_file(), feito.stdout
    assert list((ucm / "conf.d" / "USB-Audio").glob("*.conf"))
    assert (ucm / "USB-Audio" / "Sony" / "DualSense-PS5-HiFi.conf").is_file()


def test_sem_o_upstream_o_roteiro_grava_como_sempre(tmp_path: Path) -> None:
    feito, ucm = _roteiro(tmp_path, upstream=False)
    assert feito.returncode == 0, feito.stderr
    assert (ucm / "USB-Audio" / "Hefesto" / "DualSense-HiFi.conf").is_file()
    assert list((ucm / "conf.d" / "USB-Audio").glob("*.conf"))


def test_os_quatro_contratos_estao_no_doctor_e_dizem_o_que_conferir() -> None:
    for ident in IDS:
        contrato = _contrato(ident)
        assert contrato.conferir and contrato.promessa


_PP_MODNAME = "hefesto_dualsense4unix.integrations.proton_pin"


def _acoes_p13() -> Any:
    exigir_gi_real("o botão da trava do Proton")
    from hefesto_dualsense4unix.app.actions import daemon_actions

    return daemon_actions


class TestFormatDoResultado:
    def test_contagens_int_com_tool(self) -> None:
        msg = _acoes_p13().format_proton_lock_result(
            {"locked": 3, "skipped": 1, "errors": 0, "tool": "GE-Proton10-34"}
        )
        assert "3 jogo(s)" in msg
        assert "GE-Proton10-34" in msg
        assert "backup" in msg
        assert "1 jogo(s) ficaram como estavam" in msg
        assert "falharam" not in msg

    def test_listas_no_lugar_de_contagens(self) -> None:
        msg = _acoes_p13().format_proton_lock_result(
            {"locked": ["42", "77"], "skipped": [], "errors": ["99"]}
        )
        assert "2 jogo(s)" in msg
        assert "1 jogo(s) falharam" in msg

    def test_applied_e_sinonimo_de_locked(self) -> None:
        msg = _acoes_p13().format_proton_lock_result({"applied": 2, "errors": 0})
        assert "2 jogo(s)" in msg
        assert "Pronto" in msg

    def test_nada_a_mudar(self) -> None:
        msg = _acoes_p13().format_proton_lock_result(
            {"locked": 0, "skipped": 0, "errors": 0}
        )
        assert "Nada a mudar" in msg

    def test_so_erros_nao_diz_pronto(self) -> None:
        msg = _acoes_p13().format_proton_lock_result(
            {"locked": 0, "skipped": 0, "errors": 2}
        )
        assert "Pronto" not in msg
        assert "2 jogo(s) falharam" in msg

    @pytest.mark.parametrize("torto", [None, "ok", 7, ["lista"]])
    def test_resposta_fora_do_contrato_e_recusa_honesta(
        self, torto: object
    ) -> None:
        msg = _acoes_p13().format_proton_lock_result(torto)
        assert "Pronto" not in msg
        assert "Não consegui travar o Proton" in msg

    def test_campos_ausentes_viram_zero(self) -> None:
        assert "Nada a mudar" in _acoes_p13().format_proton_lock_result({})

    def test_bool_nao_conta_como_int(self) -> None:
        assert "Nada a mudar" in _acoes_p13().format_proton_lock_result({"locked": True})

    def test_tool_nao_string_e_ignorada(self) -> None:
        msg = _acoes_p13().format_proton_lock_result({"locked": 1, "tool": 10})
        assert "1 jogo(s)" in msg
        assert "10" not in msg.replace("1 jogo", "")


class TestModuloRealExpoeOSimbolo:
    def test_proton_pin_real_expoe_lock_proton_for_all_games(self) -> None:
        import importlib

        pp_real = importlib.import_module(_PP_MODNAME)
        lock_fn = getattr(pp_real, "lock_proton_for_all_games", None)
        assert lock_fn is not None
        assert callable(lock_fn)


PIN_NAME = "GE-Proton10-34"


CONF_OK = f"""
# comentário
name={PIN_NAME}
url=https://example.invalid/{PIN_NAME}.tar.gz
sha256={"ab" * 32}
"""


_TAB = "\t"


def test_parse_conf_ignora_comentarios_e_normaliza_sha():
    conf = pp.parse_pin_conf(CONF_OK.replace("ab" * 32, "AB" * 32))
    assert conf["name"] == PIN_NAME
    assert conf["sha256"] == "ab" * 32


@pytest.mark.parametrize("faltando", ["name", "url", "sha256"])
def test_parse_conf_explode_sem_chave_obrigatoria(faltando):
    linhas = [
        linha
        for linha in CONF_OK.splitlines()
        if not linha.startswith(f"{faltando}=")
    ]
    with pytest.raises(ValueError, match=faltando):
        pp.parse_pin_conf("\n".join(linhas))


def test_parse_conf_explode_com_sha256_torto():
    with pytest.raises(ValueError, match="sha256"):
        pp.parse_pin_conf(CONF_OK.replace("ab" * 32, "deadbeef"))


def _make_tarball(tmp_path: Path, name: str = PIN_NAME) -> Path:
    src = tmp_path / "tar-src" / name
    src.mkdir(parents=True)
    (src / "proton").write_text("#!/usr/bin/env python3\n", encoding="utf-8")
    (src / "version").write_text(f"1752000000 {name}\n", encoding="utf-8")
    (src / "files").mkdir()
    (src / "files" / "bin.txt").write_text("x", encoding="utf-8")
    tarball = tmp_path / f"{name}.tar.gz"
    with tarfile.open(tarball, "w:gz") as tar:
        tar.add(src, arcname=name)
    return tarball


def _conf_para(tarball: Path) -> dict[str, str]:
    return {
        "name": PIN_NAME,
        "url": "https://example.invalid/pin.tar.gz",
        "sha256": pp.sha256_of_file(tarball),
    }


def test_ensure_extrai_do_cache_e_depois_vira_noop_offline(tmp_path):
    tarball = _make_tarball(tmp_path)
    conf = _conf_para(tarball)
    compat = tmp_path / "compat"
    cache = tmp_path / "cache"
    cache.mkdir()
    tarball.rename(cache / f"{PIN_NAME}.tar.gz")

    chamadas: list[str] = []

    def downloader(url: str, dest: Path) -> None:
        chamadas.append(url)

    r1 = pp.ensure_pinned_proton(
        conf, compat_dir=compat, cache_dir=cache, downloader=downloader
    )
    assert r1.state == "installed_from_cache"
    assert (compat / PIN_NAME / "proton").is_file()
    manifest = json.loads(
        (compat / PIN_NAME / pp.MANIFEST_BASENAME).read_text(encoding="utf-8")
    )
    assert manifest["sha256"] == conf["sha256"]

    r2 = pp.ensure_pinned_proton(
        conf, compat_dir=compat, cache_dir=cache, downloader=downloader
    )
    assert r2.state == "already"
    assert chamadas == []


def test_ensure_respeita_instalacao_preexistente_sem_manifesto(tmp_path):
    conf = {"name": PIN_NAME, "url": "https://x.invalid/t.tar.gz", "sha256": "ab" * 32}
    compat = tmp_path / "compat"
    (compat / PIN_NAME).mkdir(parents=True)
    (compat / PIN_NAME / "proton").write_text("#!", encoding="utf-8")
    (compat / PIN_NAME / "version").write_text("x", encoding="utf-8")
    r = pp.ensure_pinned_proton(
        conf, compat_dir=compat, cache_dir=tmp_path / "cache", downloader=None
    )
    assert r.state == "already"
    assert "pré-existente" in r.detail


def test_ensure_checksum_errado_no_cache_aborta_sem_extrair(tmp_path):
    tarball = _make_tarball(tmp_path)
    conf = _conf_para(tarball)
    conf["sha256"] = "00" * 32
    compat = tmp_path / "compat"
    cache = tmp_path / "cache"
    cache.mkdir()
    tarball.rename(cache / f"{PIN_NAME}.tar.gz")
    r = pp.ensure_pinned_proton(
        conf, compat_dir=compat, cache_dir=cache, downloader=None
    )
    assert r.state == "checksum_mismatch"
    assert not (compat / PIN_NAME).exists()


def test_ensure_download_verificado_entra_e_alimenta_o_cache(tmp_path):
    tarball = _make_tarball(tmp_path)
    conf = _conf_para(tarball)
    compat = tmp_path / "compat"
    cache = tmp_path / "cache"

    def downloader(url: str, dest: Path) -> None:
        dest.write_bytes(tarball.read_bytes())

    r = pp.ensure_pinned_proton(
        conf, compat_dir=compat, cache_dir=cache, downloader=downloader
    )
    assert r.state == "downloaded"
    assert (compat / PIN_NAME / "proton").is_file()
    assert (cache / f"{PIN_NAME}.tar.gz").is_file()


def test_ensure_download_corrompido_nao_extrai_nem_envenena_o_cache(tmp_path):
    conf = {"name": PIN_NAME, "url": "https://x.invalid/t.tar.gz", "sha256": "ab" * 32}
    compat = tmp_path / "compat"
    cache = tmp_path / "cache"

    def downloader(url: str, dest: Path) -> None:
        dest.write_bytes(b"tarball corrompido (fixture)")

    r = pp.ensure_pinned_proton(
        conf, compat_dir=compat, cache_dir=cache, downloader=downloader
    )
    assert r.state == "checksum_mismatch"
    assert not (compat / PIN_NAME).exists()
    assert list(cache.glob("*.tar.gz")) == []


def test_ensure_sem_cache_e_sem_rede_e_pendencia_honesta(tmp_path):
    conf = {"name": PIN_NAME, "url": "https://x.invalid/t.tar.gz", "sha256": "ab" * 32}
    r = pp.ensure_pinned_proton(
        conf,
        compat_dir=tmp_path / "compat",
        cache_dir=tmp_path / "cache",
        downloader=None,
    )
    assert r.state == "unavailable"


def _config_vdf_p14(ctm_entries: dict[str, str] | None) -> str:
    ctm = ""
    if ctm_entries is not None:
        blocos = "".join(
            f'{_TAB * 5}"{appid}"\n{_TAB * 5}{{\n'
            f'{_TAB * 6}"name"{_TAB * 2}"{nome}"\n'
            f'{_TAB * 6}"config"{_TAB * 2}""\n'
            f'{_TAB * 6}"priority"{_TAB * 2}"250"\n'
            f"{_TAB * 5}}}\n"
            for appid, nome in ctm_entries.items()
        )
        ctm = (
            f'{_TAB * 4}"CompatToolMapping"\n{_TAB * 4}{{\n'
            f"{blocos}{_TAB * 4}}}\n"
        )
    return (
        '"InstallConfigStore"\n{\n'
        f'{_TAB}"Software"\n{_TAB}{{\n'
        f'{_TAB * 2}"Valve"\n{_TAB * 2}{{\n'
        f'{_TAB * 3}"Steam"\n{_TAB * 3}{{\n'
        f'{_TAB * 4}"ShaderCacheManager"\n{_TAB * 4}{{\n'
        f'{_TAB * 5}"HasCurrentBucket"{_TAB * 2}"1"\n'
        f"{_TAB * 4}}}\n"
        f"{ctm}"
        f'{_TAB * 4}"AutoUpdateWindowEnabled"{_TAB * 2}"1"\n'
        f"{_TAB * 3}}}\n{_TAB * 2}}}\n{_TAB}}}\n}}\n"
    )


def test_build_cria_o_bloco_quando_ausente_com_global_e_appids():
    texto, changes = pp.build_compat_tool_mapping(
        _config_vdf_p14(None), tool_name=PIN_NAME, appids=["9931993", "9939437"]
    )
    mapping = pp.extract_compat_tool_mapping(texto)
    assert mapping == {
        "0": PIN_NAME,
        "9931993": PIN_NAME,
        "9939437": PIN_NAME,
    }
    assert changes["0"]["action"] == "added"
    assert changes["0"]["previous_name"] == ""
    assert changes["0"]["ctm_created"] == "1"
    assert set(changes) == {"0", "9931993", "9939437"}
    assert '"priority"\t\t"75"' in texto
    assert '"priority"\t\t"250"' in texto
    assert '"HasCurrentBucket"\t\t"1"' in texto


def test_build_troca_entrada_existente_e_registra_o_nome_anterior():
    original = _config_vdf_p14({"0": "proton_11", "9939437": PIN_NAME})
    texto, changes = pp.build_compat_tool_mapping(
        original, tool_name=PIN_NAME, appids=["9939437"]
    )
    assert pp.extract_compat_tool_mapping(texto)["0"] == PIN_NAME
    assert changes == {"0": {"action": "replaced", "previous_name": "proton_11"}}
    diferentes = [
        (a, b)
        for a, b in zip(original.splitlines(), texto.splitlines(), strict=True)
        if a != b
    ]
    assert len(diferentes) == 1
    assert '"name"' in diferentes[0][0]


def test_build_e_idempotente():
    original = _config_vdf_p14({"0": PIN_NAME, "9939437": PIN_NAME})
    texto, changes = pp.build_compat_tool_mapping(
        original, tool_name=PIN_NAME, appids=["9939437"]
    )
    assert texto == original
    assert changes == {}


def test_build_explode_em_arquivo_que_nao_e_config_vdf():
    with pytest.raises(ValueError, match="Software/Valve/Steam"):
        pp.build_compat_tool_mapping(
            '"Outro"\n{\n}\n', tool_name=PIN_NAME, appids=[]
        )


def test_remove_do_que_foi_adicionado_e_roundtrip_byte_a_byte():
    original = _config_vdf_p14({"9924912": "proton_11"})
    travado, changes = pp.build_compat_tool_mapping(
        original, tool_name=PIN_NAME, appids=["9931993"]
    )
    revertido, n = pp.remove_compat_tool_mapping(
        travado, tool_name=PIN_NAME, changes=changes
    )
    assert n == 2
    assert revertido == original


def test_remove_fecha_roundtrip_no_caso_sem_ctm_previo():
    original = _config_vdf_p14(None)
    travado, changes = pp.build_compat_tool_mapping(
        original, tool_name=PIN_NAME, appids=["9931993", "9939437"]
    )
    assert "CompatToolMapping" in travado
    revertido, n = pp.remove_compat_tool_mapping(
        travado, tool_name=PIN_NAME, changes=changes
    )
    assert n == 3
    assert "CompatToolMapping" not in revertido
    assert revertido == original


def test_remove_preserva_bloco_criado_por_nos_se_usuaria_assumiu_uma_entrada():
    original = _config_vdf_p14(None)
    travado, changes = pp.build_compat_tool_mapping(
        original, tool_name=PIN_NAME, appids=["9931993"]
    )
    mudado = travado.replace(
        f'"name"\t\t"{PIN_NAME}"', '"name"\t\t"proton_experimental"', 1
    )
    revertido, n = pp.remove_compat_tool_mapping(
        mudado, tool_name=PIN_NAME, changes=changes
    )
    assert "CompatToolMapping" in revertido
    assert "proton_experimental" in revertido
    assert n == 1


def test_remove_restaura_o_nome_anterior_de_entrada_trocada():
    original = _config_vdf_p14({"0": "proton_11"})
    travado, changes = pp.build_compat_tool_mapping(
        original, tool_name=PIN_NAME, appids=[]
    )
    revertido, n = pp.remove_compat_tool_mapping(
        travado, tool_name=PIN_NAME, changes=changes
    )
    assert n == 1
    assert revertido == original


def test_remove_nao_toca_entrada_que_a_usuaria_mudou_depois_do_lock():
    travado, changes = pp.build_compat_tool_mapping(
        _config_vdf_p14(None), tool_name=PIN_NAME, appids=["9931993"]
    )
    mudado = travado.replace(
        f'"name"\t\t"{PIN_NAME}"', '"name"\t\t"proton_experimental"', 1
    )
    revertido, n = pp.remove_compat_tool_mapping(
        mudado, tool_name=PIN_NAME, changes=changes
    )
    mapping = pp.extract_compat_tool_mapping(revertido)
    assert "proton_experimental" in mapping.values()
    assert n < len(changes)


@pytest.fixture()
def steam_fechada(monkeypatch):
    monkeypatch.setattr(pp, "steam_running", lambda: False)
    monkeypatch.setattr(pp, "steam_game_running", lambda: False)


def test_lock_recusa_com_steam_aberta_sem_tocar_no_vdf(tmp_path, monkeypatch):
    monkeypatch.setattr(pp, "steam_running", lambda: True)
    monkeypatch.setattr(pp, "steam_game_running", lambda: False)
    vdf = tmp_path / "config.vdf"
    original = _config_vdf_p14(None)
    vdf.write_text(original, encoding="utf-8")
    r = pp.lock_games_to_pinned_proton(
        tool_name=PIN_NAME,
        appids=["9931993"],
        config_vdf=vdf,
        state_path=tmp_path / "state.json",
    )
    assert r["status"] == "recusado"
    assert r["reason"] == "steam_aberta"
    assert vdf.read_text(encoding="utf-8") == original


def test_lock_recusa_jogo_aberto_com_precedencia(tmp_path, monkeypatch):
    monkeypatch.setattr(pp, "steam_running", lambda: True)
    monkeypatch.setattr(pp, "steam_game_running", lambda: True)
    vdf = tmp_path / "config.vdf"
    vdf.write_text(_config_vdf_p14(None), encoding="utf-8")
    r = pp.lock_games_to_pinned_proton(
        tool_name=PIN_NAME,
        appids=[],
        config_vdf=vdf,
        state_path=tmp_path / "state.json",
    )
    assert r["reason"] == "jogo_da_steam_aberto"


def test_lock_escreve_backup_estado_e_unlock_reverte_tudo(
    tmp_path, steam_fechada
):
    vdf = tmp_path / "config.vdf"
    original = _config_vdf_p14({"9924912": "proton_11"})
    vdf.write_text(original, encoding="utf-8")
    state = tmp_path / "state" / "proton-pin-lock.json"

    r = pp.lock_games_to_pinned_proton(
        tool_name=PIN_NAME,
        appids=["9931993"],
        config_vdf=vdf,
        state_path=state,
    )
    assert r["status"] == "locked"
    assert pp.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))[
        "0"
    ] == PIN_NAME
    backups = list(tmp_path.glob("config.vdf.bak.hefesto-proton-*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == original
    registro = json.loads(state.read_text(encoding="utf-8"))
    assert registro["tool_name"] == PIN_NAME
    assert set(registro["changes"]) == {"0", "9931993"}

    u = pp.unlock_games_from_pinned_proton(config_vdf=vdf, state_path=state)
    assert u["status"] == "unlocked"
    assert u["reverted"] == 2
    assert vdf.read_text(encoding="utf-8") == original
    assert not state.exists()


def test_lock_repetido_e_noop_e_preserva_o_registro_original(
    tmp_path, steam_fechada
):
    vdf = tmp_path / "config.vdf"
    vdf.write_text(_config_vdf_p14({"0": "proton_11"}), encoding="utf-8")
    state = tmp_path / "state.json"
    r1 = pp.lock_games_to_pinned_proton(
        tool_name=PIN_NAME, appids=[], config_vdf=vdf, state_path=state
    )
    assert r1["status"] == "locked"
    r2 = pp.lock_games_to_pinned_proton(
        tool_name=PIN_NAME, appids=[], config_vdf=vdf, state_path=state
    )
    assert r2["status"] == "noop"
    registro = json.loads(state.read_text(encoding="utf-8"))
    assert registro["changes"]["0"]["previous_name"] == "proton_11"


def test_unlock_sem_estado_e_noop_sem_tocar_no_vdf(tmp_path, steam_fechada):
    vdf = tmp_path / "config.vdf"
    original = _config_vdf_p14({"0": PIN_NAME})
    vdf.write_text(original, encoding="utf-8")
    u = pp.unlock_games_from_pinned_proton(
        config_vdf=vdf, state_path=tmp_path / "inexistente.json"
    )
    assert u["status"] == "noop"
    assert u["reason"] == "sem_estado"
    assert vdf.read_text(encoding="utf-8") == original


def test_lock_falha_do_estado_nao_deixa_o_vdf_pinado_sem_reversao(
    tmp_path, steam_fechada, monkeypatch
):
    vdf = tmp_path / "config.vdf"
    original = _config_vdf_p14({"0": "proton_11"})
    vdf.write_text(original, encoding="utf-8")
    state = tmp_path / "state" / "proton-pin-lock.json"

    def boom(*_a, **_k):
        raise OSError("estado somente-leitura (fixture)")

    monkeypatch.setattr(pp, "_merge_lock_state", boom)
    r = pp.lock_games_to_pinned_proton(
        tool_name=PIN_NAME, appids=["9931993"], config_vdf=vdf, state_path=state
    )
    assert r["status"] == "erro"
    assert vdf.read_text(encoding="utf-8") == original
    assert not state.exists()


def test_lock_proton_for_all_games_zero_arg_traduz_o_contrato_da_gui(
    tmp_path, steam_fechada
):
    steamapps = tmp_path / ".steam/steam/steamapps"
    steamapps.mkdir(parents=True)
    (steamapps / "appmanifest_9931993.acf").write_text(
        '"AppState"\n{\n\t"appid"\t\t"9931993"\n\t"name"\t\t"Ficticio07"\n}\n',
        encoding="utf-8",
    )
    (steamapps / "compatdata" / "9931993").mkdir(parents=True)
    pino = tmp_path / ".steam/steam/compatibilitytools.d" / PIN_NAME
    pino.mkdir(parents=True)
    (pino / "proton").write_text("#!/bin/sh\n", encoding="utf-8")
    (pino / "version").write_text(f"1 {PIN_NAME}\n", encoding="utf-8")
    vdf = tmp_path / "config.vdf"
    vdf.write_text(_config_vdf_p14(None), encoding="utf-8")
    state = tmp_path / "state" / "proton-pin-lock.json"
    conf = {"name": PIN_NAME, "url": "https://x.invalid/t.tar.gz", "sha256": "ab" * 32}

    result = pp.lock_proton_for_all_games(
        conf=conf, home=tmp_path, config_vdf=vdf, state_path=state
    )
    assert set(result) >= {"locked", "skipped", "errors", "tool"}
    assert result["tool"] == PIN_NAME
    assert result["errors"] == 0
    assert result["locked"] == 2
    mapping = pp.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))
    assert mapping["0"] == PIN_NAME
    assert mapping["9931993"] == PIN_NAME
    assert state.exists()


def test_lock_proton_for_all_games_e_chamavel_sem_argumentos():
    import inspect

    assert callable(pp.lock_proton_for_all_games)
    for p in inspect.signature(pp.lock_proton_for_all_games).parameters.values():
        assert p.kind in (p.KEYWORD_ONLY, p.VAR_KEYWORD)
        assert p.kind == p.VAR_KEYWORD or p.default is not inspect.Parameter.empty


@pytest.mark.parametrize(
    ("nome", "major"),
    [
        ("GE-Proton10-34", 10),
        ("GE-Proton9-27", 9),
        ("proton_9", 9),
        ("proton_8", 8),
        ("proton_63", 6),
        ("proton_513", 5),
        ("proton_411", 4),
        ("proton_316", 3),
        ("proton_10", 10),
        ("proton_11", 11),
        ("proton_experimental", None),
        ("steamlinuxruntime", None),
        ("", None),
    ],
)
def test_proton_major(nome, major):
    assert pp.proton_major(nome) == major


def test_report_completo(tmp_path):
    conf = {"name": PIN_NAME, "url": "https://x.invalid/t.tar.gz", "sha256": "ab" * 32}
    compat = tmp_path / "compat"
    (compat / PIN_NAME).mkdir(parents=True)
    (compat / PIN_NAME / "proton").write_text("#!", encoding="utf-8")
    (compat / PIN_NAME / "version").write_text("x", encoding="utf-8")
    (compat / PIN_NAME / pp.MANIFEST_BASENAME).write_text(
        json.dumps({"sha256": "ab" * 32}), encoding="utf-8"
    )
    texto = _config_vdf_p14({"0": PIN_NAME, "9924912": "proton_9", "9949958": "proton_11"})
    report = pp.proton_pin_report(
        conf,
        compat_dir=compat,
        config_vdf_text=texto,
        installed_appids=["9924912", "9949958", "9931993"],
    )
    assert report["pinned_present"] is True
    assert report["pinned_manifest_ok"] is True
    assert report["global_is_pinned"] is True
    assert report["games_off_pin"] == ["9924912", "9949958"]
    assert report["games_leaky_proton"] == [("9924912", "proton_9")]


def test_report_sem_pin_presente_e_global_alheio(tmp_path):
    conf = {"name": PIN_NAME, "url": "https://x.invalid/t.tar.gz", "sha256": "ab" * 32}
    texto = _config_vdf_p14({"0": "proton_9"})
    report = pp.proton_pin_report(
        conf,
        compat_dir=tmp_path / "compat",
        config_vdf_text=texto,
        installed_appids=["42"],
    )
    assert report["pinned_present"] is False
    assert report["global_is_pinned"] is False
    assert report["games_off_pin"] == ["42"]
    assert report["games_leaky_proton"] == [("42", "proton_9")]


def test_list_installed_appids_filtra_ferramentas(tmp_path):
    steamapps = tmp_path / ".steam/steam/steamapps"
    steamapps.mkdir(parents=True)

    def manifest(appid: str, nome: str) -> None:
        (steamapps / f"appmanifest_{appid}.acf").write_text(
            f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n'
            f'\t"name"\t\t"{nome}"\n}}\n',
            encoding="utf-8",
        )

    manifest("9931993", "Jogo Fictício 07")
    manifest("9924912", "ELDEN RING")
    manifest("9956114", "Proton 9.0 (Beta)")
    manifest("9932567", "Steam Linux Runtime 3.0 (sniper)")
    manifest("9904579", "Steamworks Common Redistributables")
    assert pp.list_installed_appids(home=tmp_path) == ["9924912", "9931993"]


_VDF_COM_ESCOLHA_DO_USUARIO = """"UserLocalConfigStore"
{
\t"Software"
\t{
\t\t"Valve"
\t\t{
\t\t\t"Steam"
\t\t\t{
\t\t\t\t"CompatToolMapping"
\t\t\t\t{
\t\t\t\t\t"9949958"
\t\t\t\t\t{
\t\t\t\t\t\t"name"\t\t"proton_11"
\t\t\t\t\t\t"config"\t\t""
\t\t\t\t\t\t"priority"\t\t"250"
\t\t\t\t\t}
\t\t\t\t}
\t\t\t}
\t\t}
\t}
}
"""


def test_o_lock_nao_atropela_o_proton_que_o_usuario_escolheu() -> None:
    texto, changes = pp.build_compat_tool_mapping(
        _VDF_COM_ESCOLHA_DO_USUARIO,
        tool_name="GE-Proton10-34",
        appids=["9949958"],
    )

    assert changes["9949958"]["action"] == "preservado", (
        "o lock diz ter feito "
        f"{changes['9949958']['action']} num jogo em que o usuário JÁ tinha escolhido "
        "o Proton — foi assim que o FICTICIO04 perdeu o microfone em 14/08"
    )
    assert changes["9949958"]["previous_name"] == "proton_11"
    assert '"name"\t\t"proton_11"' in texto
    corpo = texto.split('"9949958"', 1)[1].split("}", 1)[0]
    assert "GE-Proton10-34" not in corpo


def test_quem_nao_tinha_escolha_continua_ganhando_o_proton_validado() -> None:
    _, changes = pp.build_compat_tool_mapping(
        _VDF_COM_ESCOLHA_DO_USUARIO,
        tool_name="GE-Proton10-34",
        appids=["9949958", "9917022"],
    )
    assert changes["9917022"]["action"] == "added"
    assert changes["9949958"]["action"] == "preservado"


def test_a_contagem_nao_chama_de_travado_o_que_foi_preservado() -> None:
    changes = {
        "0": {"action": "added", "previous_name": ""},
        "9917022": {"action": "added", "previous_name": ""},
        "9949958": {"action": "preservado", "previous_name": "proton_11"},
    }
    locked = sum(
        1 for c in changes.values()
        if isinstance(c, dict) and c.get("action") != "preservado"
    )
    preservados = sum(
        1 for c in changes.values()
        if isinstance(c, dict) and c.get("action") == "preservado"
    )
    assert (locked, preservados) == (2, 1)


ROTA_DO_PROTON_NO_CONTRATO = (
    "x86_64-windows/hidclass.sys:PROTON_SONY_WINDOWS_DEVICE_NAMES",
    "x86_64-unix/winebus.so:PROTON_SONY_DUALSENSE_AS_DUALSHOCK4",
    "x86_64-unix/winebus.so:PROTON_SONY_HIDRAW_XINPUT",
    "x86_64-windows/lsteamclient.dll:PROTON_STEAMINPUT_XINPUT_FALLBACK",
)


@pytest.mark.parametrize("sem", ROTA_DO_PROTON_NO_CONTRATO)
def test_a_ficha_reprova_o_ge_sem_uma_das_variaveis_da_rota_do_dualsense(
    tmp_path: Path, sem: str
) -> None:
    inteiro = qp.ficha(_proton_de_mentira_p10(tmp_path / "inteiro"), None, ENVS)
    assert inteiro.passou, inteiro.faltas
    candidata = _proton_de_mentira_p10(tmp_path / "candidata", sem=sem)
    f = qp.ficha(candidata, None, ENVS)
    variavel = sem.rpartition(":")[2]
    assert any(variavel in falta for falta in f.faltas), f.faltas


GIB = 2**30


def cache_de_mentira(raiz: Path, appid: str, tamanho: int, *, indice_parado_ha: int = 0,
                     base: Path | None = None) -> Path:
    folha = (base or raiz / f"steamapps/shadercache/{appid}/nvidiav1") / "GLCache/driver/jogo"
    folha.mkdir(parents=True)
    _tamanho(folha / "steamapp_shader_cache1.bin", tamanho)
    indice = folha / "steamapp_shader_cache1.toc"
    indice.touch()
    agora = time.time()
    os.utime(indice, (agora - indice_parado_ha,) * 2)
    return folha


def por_nas_opcoes(raiz: Path, opcoes: dict[str, str]) -> None:
    apps = "".join(f'"{a}"\n{{\n"LaunchOptions"\t\t"{linha}"\n}}\n' for a, linha in opcoes.items())
    vdf = raiz / "userdata/1234/config/localconfig.vdf"
    vdf.parent.mkdir(parents=True, exist_ok=True)
    abre = "".join(f'"{n}"\n{{\n' for n in ("UserLocalConfigStore", "Software", "Valve", "Steam", "apps"))
    vdf.write_text(f"{abre}{apps}{chr(125) * 5}\n".replace("}}}}}", "}\n}\n}\n}\n}"), encoding="utf-8")


@pytest.fixture
def steam_com_nvidia(tmp_path, monkeypatch):
    raiz = Path.home() / ".steam/steam"
    (raiz / "config").mkdir(parents=True)
    (raiz / "steamapps").mkdir()
    placa = tmp_path / "nvidia"
    placa.touch()
    monkeypatch.setattr(sds, "PLACA_NVIDIA", placa)
    monkeypatch.setattr(pp, "_steam_gate", lambda: None)
    return raiz


def _travar(raiz: Path, pino: str, appids: list[str]) -> int:
    resultado = pp.lock_games_to_pinned_proton(
        tool_name=pino, appids=appids, config_vdf=raiz / "config/config.vdf", todos=True)
    return pp._travar_e_contar(resultado, mirados=len(appids), prefixo="lock", pino=pino)


def test_a_troca_do_proton_recomeca_o_cache_da_placa_so_de_quem_trocou(steam_com_nvidia, capsys):
    raiz = steam_com_nvidia
    trocou, igual = cache_de_mentira(raiz, "10", GIB), cache_de_mentira(raiz, "20", GIB)
    nativo, do_padrao = cache_de_mentira(raiz, "30", GIB), cache_de_mentira(raiz, "40", GIB)
    (raiz / "steamapps/compatdata/40").mkdir(parents=True)
    vdf = raiz / "config/config.vdf"
    vdf.write_text(_vdf({"0": "GE-Proton11-1", "10": "GE-Proton11-1", "20": "GE-Proton11-7"}), encoding="utf-8")
    assert _travar(raiz, "GE-Proton11-7", ["10", "20"]) == 0
    dito = capsys.readouterr().out
    assert not trocou.exists() and igual.is_dir()
    assert not do_padrao.exists() and nativo.is_dir()
    assert "appid 10 mudou de Proton" in dito and "a próxima abertura compila os shaders uma vez" in dito
    assert "appid 20 mudou" not in dito
    sobra, _do_padrao = cdp.sobras()
    assert (sobra.appid, sobra.motivo) == ("10", cdp.PROTON_TROCADO)
    assert (sobra.pasta / "driver/jogo/steamapp_shader_cache1.bin").stat().st_size == GIB
    novo = cache_de_mentira(raiz, "10", GIB)
    assert _travar(raiz, "GE-Proton11-7", ["10", "20"]) == 0
    assert novo.is_dir() and "mudou de Proton" not in capsys.readouterr().out


def test_o_destravar_recomeca_o_cache_e_o_desinstalar_tira_as_sobras(steam_com_nvidia, capsys):
    raiz = steam_com_nvidia
    (raiz / "config/config.vdf").write_text(_vdf({"0": "proton_9", "10": "proton_9"}), encoding="utf-8")
    assert _travar(raiz, "GE-Proton11-7", ["10"]) == 0
    folha = cache_de_mentira(raiz, "10", GIB)
    assert pp.main(["--unlock"]) == 0
    dito = capsys.readouterr().out
    assert not folha.exists() and cdp.sobras() == []
    assert "o cache de shaders de antes" in dito and "unlock: appid 10 mudou de Proton" in dito
    cache_de_mentira(raiz, "10", 5 * GIB)
    assert cdp.antes_de_abrir("10")
    pp.default_lock_state_path().write_text("cortado", encoding="utf-8")
    assert pp.main(["--unlock"]) == 1 and cdp.sobras() == []


def test_o_jogo_que_sai_do_pino_diz_que_a_proxima_abertura_compila(steam_com_nvidia, capsys):
    raiz = steam_com_nvidia
    (raiz / "config/config.vdf").write_text(_vdf({"0": "proton_9", "10": "proton_9"}), encoding="utf-8")
    assert _travar(raiz, "GE-Proton11-7", ["10"]) == 0
    folha = cache_de_mentira(raiz, "10", GIB)
    capsys.readouterr()
    assert pp.destravar_os_de_fora(fora=["10"]) == ["10"]
    assert not folha.exists() and "manter: appid 10 mudou de Proton" in capsys.readouterr().out


def test_a_sobra_vencida_sai_com_a_steam_aberta(steam_com_nvidia, monkeypatch):
    cache_de_mentira(steam_com_nvidia, "10", 5 * GIB)
    assert cdp.antes_de_abrir("10")
    for passo in ("_atualizar_o_proton", "_manter_os_lancadores"):
        monkeypatch.setattr(pp, passo, lambda *_a, **_k: None)
    monkeypatch.setenv(pp.MARCA_DA_STEAM_VIVA, "1")
    assert pp.main(["--manter"]) == 3 and len(cdp.sobras()) == 1
    monkeypatch.setattr(cdp, "PRAZO_DAS_SOBRAS_S", -1)
    assert pp.main(["--manter"]) == 3 and cdp.sobras() == []


def test_a_sobra_fica_o_prazo_e_sai_pelo_vigia_e_pelo_limpar(steam_com_nvidia, monkeypatch, tmp_path, capsys):
    from hefesto_dualsense4unix.cli import cmd_limpar

    raiz = steam_com_nvidia
    fora = tmp_path / "outro-disco"
    por_nas_opcoes(raiz, {"10": f"__GL_SHADER_DISK_CACHE_PATH={fora} %command%"})
    da_steam, da_opcao = cache_de_mentira(raiz, "10", 5 * GIB), cache_de_mentira(raiz, "10", 5 * GIB, base=fora)
    assert len(cdp.antes_de_abrir("10")) == 2
    assert not da_steam.exists() and not da_opcao.exists() and len(cdp.sobras()) == 2
    por_nas_opcoes(raiz, {})
    pp._apagar_e_dizer("manter")
    assert len(cdp.sobras()) == 2
    cmd_limpar.limpar_cmd(seco=True)
    assert str(fora) in capsys.readouterr().out and len(cdp.sobras()) == 2
    with monkeypatch.context() as depois:
        depois.setattr(cdp, "PRAZO_DAS_SOBRAS_S", -1)
        pp._apagar_e_dizer("manter")
    assert cdp.sobras() == [] and [*fora.glob("hefesto-sobra-*")] == []
    cache_de_mentira(raiz, "20", 5 * GIB)
    assert cdp.antes_de_abrir("20")
    cmd_limpar.limpar_cmd(seco=False)
    assert cdp.sobras() == []


def _do_bloco_da_placa(rodar) -> tuple[int, list[str]]:
    rc, saida = rodar()
    _antes, _titulo, depois = saida.partition("== cache de shaders da placa ==\n")
    return rc, [linha for linha in depois.split("\n== ")[0].splitlines() if linha.strip()]


def test_o_doctor_diz_o_cache_da_placa_e_o_que_foi_posto_por_fora(doctor_do_precache):
    home, _vdf_p9, rodar = doctor_do_precache
    raiz = home / ".steam/steam"
    cache_de_mentira(raiz, "11", GIB)
    assert _do_bloco_da_placa(rodar) == (0, [])
    cache_de_mentira(raiz, "12", int(3.5 * GIB))
    cache_de_mentira(raiz, "13", int(4.5 * GIB))
    cache_de_mentira(raiz, "14", GIB, indice_parado_ha=2 * cdp.FOLGA_DO_INDICE_S)
    por_nas_opcoes(raiz, {"15": "__GL_SHADER_DISK_CACHE_SIZE=99 %command%",
                          "16": "PROTON_LOG=1 __GL_SHADER_DISK_CACHE_PATH=~/x %command%",
                          "17": "%command% __GL_SHADER_DISK_CACHE_PATH=/x"})
    rc, linhas = _do_bloco_da_placa(rodar)
    por_jogo = {n: [li for li in linhas if f"appid {n}:" in li] for n in range(10, 18)}
    assert rc == 1 and len(linhas) == 5 and not (por_jogo[10] or por_jogo[11] or por_jogo[17])
    assert por_jogo[12][0].startswith("[INFO]") and "3,5 GiB, perto do teto" in por_jogo[12][0]
    assert por_jogo[13][0].startswith("[WARN]") and "4,5 GiB, e com 4 GiB a placa para" in por_jogo[13][0]
    assert "parou de registrar" in por_jogo[14][0] and "recomeça na próxima abertura" in por_jogo[14][0]
    assert "tire delas __GL_SHADER_DISK_CACHE_SIZE=99: steam steam://gameproperties/15" in por_jogo[15][0]
    assert "__GL_SHADER_DISK_CACHE_PATH=~/x: steam steam://gameproperties/16" in por_jogo[16][0]
    sds.PLACA_NVIDIA.unlink()
    assert _do_bloco_da_placa(rodar) == (0, []) and cdp.antes_de_abrir("13", home) == []
