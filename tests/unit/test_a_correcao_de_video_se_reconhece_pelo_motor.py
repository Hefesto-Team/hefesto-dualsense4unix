#!/usr/bin/env python3
"""O jogo que o motor faz abrir cinza no Proton recebe a correção de vídeo conhecida, sozinho.

Bibliotecas e lares de mentira, jogos falsos com os bytes do `.pck` (cabeçalho `GDPC`, bloco
`ECFG`): o jogo novo, o já instalado, quem já tem opção escrita, o jogo fora do atalho e a Steam
aberta. O que a
pessoa escreveu vence; o que a regra pôs se desfaz.
"""

from __future__ import annotations

import csv
import os
import struct
import time
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import correcoes_de_video as video
from hefesto_dualsense4unix.integrations import opcoes_por_jogo as opj
from hefesto_dualsense4unix.integrations import steam_launch_options as slo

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
    """Os bytes de um `.pck` do Godot: cabeçalho, enchimento de arquivos e o `project.binary`."""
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
    """Um `localconfig.vdf` com a árvore canônica e uma `LaunchOptions` por jogo."""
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
    """Um HOME de mentira com a Steam, o `config.vdf` do Proton, a conta logada e os diretórios."""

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
        """O jogo com manifesto e pasta; com `config`, o `.pck` ao lado do `.exe`."""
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
    """ARRANQUE a leitura do `ECFG` (ou o `maior < 4`) e este teste cai: a versão e as chaves saem
    do `.pck`, o `.pck` de Godot 3 não é projeto 4 e o diretório cifrado não dá regra nenhuma."""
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
    """O dado é a regra: cada degrau tem fonte e confiança, e `lugar` diz onde a opção entra."""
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
    """ARRANQUE o `definir` do `manter` e a tabela fica vazia; ARRANQUE a leitura do `ECFG` e a
    regra não casa. O jogo novo (sem bloco no vdf) ganha a linha do atalho com o argumento."""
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
    """Adiado não é falha: a Steam viva engole o vdf, e o vdf só muda quando a Steam fecha."""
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
    """ARRANQUE a checagem de `linha is not None` no passo do jogo e a regra sobrescreve a linha
    escrita à mão."""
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
    """A linha que já está na tabela, byte a byte o texto do degrau, vira registro `adotada`: o caso
    do jogo medido, posto à mão antes da regra existir."""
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
    """A lápide dura: a regra não volta na próxima hora nem depois de o jogo atualizar; `liberar`
    a tira."""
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
    """ARRANQUE o `placa_serve` (ou a lista) e a Intel de Skylake recebe um argumento que o motor
    ignora nessa placa. Máquina com duas placas: com uma Intel da lista entre as placas, o
    degrau é o do wined3d."""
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
    """Godot 4 com o OpenGL nativo, sem `.pck`, cifrado, Godot 3, sem Proton e `override.cfg`."""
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
    """O segundo degrau entra quando uma sessão no primeiro deixa o `godot.log` dizendo ANGLE. Log
    vazio, log antigo ou log sem ANGLE é «não sei»: nunca avanço."""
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
    """Desligado, a linha posta pela regra sai (tabela e vdf); a adotada fica."""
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
    """ARRANQUE a `dica` do que tirar e o `aplicar` deixaria o argumento no vdf; o que a pessoa
    escreveu na mesma linha (`MANGOHUD=1`) sobrevive."""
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
    """O guarda chama `opcoes_por_jogo --aplicar`: o mesmo passo serve ao novo e ao instalado."""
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
    """Os PCI id Intel do `force_angle_on_devices` da 4.4.1 (`main.cpp`) estão todos no dado, e o
    vizinho que a lista não traz (Haswell GT1, Kaby Lake) fica fora: começa no primeiro degrau."""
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
    """ARRANQUE o `lembrar_a_linha` do desfazer e o argumento fica no vdf: a linha posta à mão
    nunca passou pelo `aplicar`, e sem o texto anotado o `aplicar` não sabe o que subtrair."""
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
    """ARRANQUE o `_faixas_do_projeto` e a Intel da lista pula o argumento que, neste projeto, o
    motor obedece: sem `fallback_to_angle`, o Godot nem confere a lista de placas."""
    casa.instala(
        SISTER, "SisterFall", {**ANGLE, "rendering/gl_compatibility/fallback_to_angle": False}
    )
    casa.placas(INTEL_SKYLAKE)
    casa.manter()
    assert casa.tabela() == {SISTER: GRAU_1}
    assert casa.registro()["jogos"][SISTER]["degrau"] == 1


def test_o_renderizador_escolhido_no_campo_da_steam_tambem_vence(casa: Casa) -> None:
    """ARRANQUE o `--rendering-method` da busca e o argumento do driver entra por cima do método
    que a pessoa escolheu no campo da Steam."""
    casa.instala(SISTER, "SisterFall", ANGLE)
    casa.escreve_vdf({SISTER: slo.com_o_atalho("%command% --rendering-method forward_plus")})
    assert _acoes(casa.manter()) == [(SISTER, "ja_tem_video")]
    assert casa.tabela() == {}


def test_o_desfazer_tudo_do_desinstalar_deixa_a_linha_adotada(casa: Casa) -> None:
    """ARRANQUE o filtro da origem no `desfazer_tudo` e o desinstalar leva a linha que já estava na
    tabela antes da regra: a adotada é da pessoa, e fica na tabela e no vdf."""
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
    """ARRANQUE a conferência do vdf no `concluir` e a tabela solta o jogo com a Steam aberta: o
    `aplicar` seguinte não sabe mais do jogo, e o argumento fica no vdf para sempre."""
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
    """Um `appcache/appinfo.vdf` v29 com `config/launch`: `(executável, oslist, betakey)`."""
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
    """ARRANQUE o corte da versão no `_faixas_do_projeto` e a Intel da lista pula o argumento que
    o Godot 4.6 obedece: sob o Wine ele não confere a lista (PR 110268), e o 4.5 ainda confere."""
    casa.instala(SISTER, "SisterFall", ANGLE, menor=6, remendo=0)
    casa.instala(OUTRO, "Antigo", ANGLE, menor=5, remendo=1)
    casa.placas(INTEL_SKYLAKE)
    casa.manter()
    assert casa.tabela() == {SISTER: GRAU_1, OUTRO: GRAU_2}


def test_o_projeto_do_opengl_nativo_numa_placa_da_lista_cai_no_angle_e_recebe_o_wined3d(
    casa: Casa,
) -> None:
    """ARRANQUE a regra `godot4-angle-pela-placa` (ou o `lista-angle` do `placa_serve`) e o
    projeto do OpenGL nativo segue no ANGLE sobre o DXVK na Intel da lista. Só de 4.2 a 4.5, só
    com o recuo ao ANGLE ligado e só na placa da lista; o driver ausente é o `opengl3` do motor."""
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
    """ARRANQUE o `o_argumento_chega` (ou a leitura do `appinfo.vdf`) e o argumento vai ao
    lançador do estúdio, que não o repassa ao jogo. Entrada de Linux e de beta não contam, a
    barra invertida e a caixa do nome não enganam, e sem o cache o argumento vale."""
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
    """ARRANQUE o avanço do registrado no `_passo_de_um_registrado` e o argumento fica preso no
    lançador que a atualização da Steam pôs na frente do jogo."""
    casa.instala(SISTER, "SisterFall", ANGLE)
    _lanca(casa, {SISTER: [("SisterFall.exe", None, None)]})
    assert _acoes(casa.manter()) == [(SISTER, "posta")]
    assert casa.tabela() == {SISTER: GRAU_1}
    _lanca(casa, {SISTER: [("SisterFall_Launcher.exe", None, None)]})
    assert _acoes(casa.manter()) == [(SISTER, "avancou")]
    assert casa.tabela() == {SISTER: GRAU_2}
    assert casa.registro()["jogos"][SISTER]["degrau"] == 2


def test_o_avanco_pelo_log_tambem_pesa_a_versao_e_o_lancador(casa: Casa, tmp_path: Path) -> None:
    """ARRANQUE o `_faixas_do_projeto` ou o `argumento_chega` do `_talvez_avancar` e o avanço pelo
    `godot.log` erra o degrau que o primeiro já acertou: no 4.6 a Intel da lista não pula o
    argumento, e com o lançador no meio o argumento é pulado também no avanço."""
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
