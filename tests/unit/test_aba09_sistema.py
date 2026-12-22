from __future__ import annotations

import pathlib
import re
import sys
from typing import Any
import pytest
from tests.unit import servico_de_mentira
import mmap
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path
from hefesto_dualsense4unix.integrations import curas_da_casa as cc
from hefesto_dualsense4unix.integrations import exame_da_mesa
from hefesto_dualsense4unix.integrations import storm_doctor
from tests.unit.dkms_de_mentira import ko_do_dkms
import json
import threading
from hefesto_dualsense4unix.integrations import storm_doctor as exame_do_dono
from hefesto_dualsense4unix.interface import sistema as tela
from hefesto_dualsense4unix.interface.pacotes import Contexto
from hefesto_dualsense4unix.interface.pacotes import a09_sistema as a09_todo
from hefesto_dualsense4unix.app.actions import ambiente_na_tela
from hefesto_dualsense4unix.interface import sistema as aba_sistema
import time
from hefesto_dualsense4unix.app.actions import atualizador as at
from hefesto_dualsense4unix.interface import atualizacoes as tela_pergunta
from hefesto_dualsense4unix.interface import pacotes
from hefesto_dualsense4unix.interface.pacotes import atualizacoes as gestos
import contextlib
import html
import io
import os


RAIZ = pathlib.Path(__file__).resolve().parents[2]


sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))


PAGINA = RAIZ / "src/hefesto_dualsense4unix/interface/paginas/09-sistema.html"


SERIAL_DE_MENTIRA = "ZZZ0ZZ###########"


ESTADO = {
    "active_profile": "meu_perfil",
    "paused": False,
    "rumble_policy": "balanceado",
    "window_detect_backend": "xlib",
    "window_detect_seeing": False,
    "window_detect_reason": "sem_foco_x",
    "controllers": [
        {"uniq": "aa:bb:cc:00:00:01", "connected": True, "transport": "usb",
         "player_slot": 1, "serial": SERIAL_DE_MENTIRA, "modelo": "White"},
        {"uniq": "aa:bb:cc:00:00:02", "connected": True, "transport": "bt",
         "player_slot": 2, "serial": None, "modelo": None},
    ],
}


class JanelaDeMentira:
    def __init__(self, status="online_systemd", texto="● unidade ativa", rc=0):
        self.status, self.texto, self.rc = status, texto, rc
        self.comandos: list[list[str]] = []

    def _daemon_status(self):
        return self.status

    def _systemctl_status_text(self, unit):
        return self.texto

    def _invoke_systemctl(self, args, capture=False, check=False):
        self.comandos.append(list(args))

        class R:
            returncode = self.rc
            stderr = "" if self.rc == 0 else "Failed to enable unit."

        return R()


DO_STATUS = ("hefesto-estado", "hefesto-troca-de-perfil")


@pytest.fixture
def a09(monkeypatch):
    from pacotes import a09_sistema as mod

    from hefesto_dualsense4unix.app.actions.config.secao_orcamento import (
        PERFIL_BATERIA_LONGA,
        TETO_POR_PERFIL,
    )
    from hefesto_dualsense4unix.utils.maquina import gravar_maquina

    gravar_maquina({"orcamento": {"teto": TETO_POR_PERFIL[PERFIL_BATERIA_LONGA]}})

    servico_de_mentira.instalar(JanelaDeMentira())
    monkeypatch.setattr(mod, "_autostart", lambda: "enabled")
    from hefesto_dualsense4unix.integrations import reposicao_dos_lancadores as rl

    reposicoes: list[None] = []

    def _repor_de_mentira() -> rl.Recibo:
        reposicoes.append(None)
        return rl.Recibo()

    monkeypatch.setattr(rl, "repor", _repor_de_mentira)
    monkeypatch.setattr(mod, "reposicoes", reposicoes, raising=False)
    mod._LENTO.clear()
    mod._LENTO_EM_VOO[0] = False
    mod._PRONTUARIO.clear()
    mod._PRONTUARIO_EM_VOO[0] = False
    mod._PAINEL[0] = None
    yield mod
    servico_de_mentira.desinstalar()
    mod._LENTO.clear()
    mod._PRONTUARIO.clear()
    mod._PAINEL[0] = None


@pytest.fixture
def ctx():
    import pacotes

    return pacotes.Contexto(
        state=ESTADO, mesa=[], conectados=list(ESTADO["controllers"]), estados={})


def _pilulas(html: str) -> list[tuple[str, str]]:
    return re.findall(r'<span class="selo [a-z]+"><span class="sg">([^<]*)</span>([^<]*)</span>',
                      html)


def _com_avisos_a_mais(
    a09: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch, quantos: int,
) -> None:
    exame = list(a09._achados(ctx.state) or [])
    exame += [("[WARN]", f"aviso de prova {i}.") for i in range(quantos)]
    monkeypatch.setattr(a09, "_achados", lambda *_a, **_k: exame)
    a09._LENTO.clear()


@pytest.mark.parametrize("avisos", [0, 2])
def test_o_pacote_emite_o_glifo_de_cada_linha_do_status(a09, ctx, monkeypatch, avisos):
    _com_avisos_a_mais(a09, ctx, monkeypatch, avisos)
    pac = a09.pacote(ctx)
    coluna = pac[a09.CAMPO_DO_STATUS]
    ids = re.findall(r'data-id="([^"]+)"', coluna)
    assert a09.LINHAS_DO_STATUS == DO_STATUS
    assert tuple(ids[:2]) == DO_STATUS
    assert not set(ids[2:]) & set(DO_STATUS)
    todos = ids + re.findall(r'data-id="([^"]+)"', str(pac.get("exame-lista") or ""))
    assert len(todos) == len(set(todos))
    pilulas = _pilulas(coluna)
    assert len(pilulas) >= 2
    for glifo, palavra in pilulas:
        assert glifo.strip() and palavra.strip()


@pytest.mark.parametrize(
    ("matriz", "esperado"),
    [("online_systemd", "online_systemd"), ("online_avulso", "online_avulso"),
     ("iniciando", "iniciando")])
def test_o_estado_do_servico_vem_da_matriz_de_tres_fontes(a09, matriz, esperado):
    servico_de_mentira.instalar(JanelaDeMentira(status=matriz))
    assert a09._status_do_daemon(ESTADO) == esperado


def test_o_daemon_que_responde_nao_e_chamado_de_desligado(a09):
    servico_de_mentira.instalar(JanelaDeMentira(status="offline"))
    assert a09._status_do_daemon(ESTADO) == "online_avulso"
    assert a09._status_do_daemon(None) == "offline"


def test_o_exame_ganha_o_vigia_do_steam_input(a09, ctx, monkeypatch):
    monkeypatch.setattr(a09._daemon, "medir_guarda_do_steam_input",
                        lambda: ("WARN", "o vigia do Steam Input está morto"))
    frases = [f for _, f, *_tema in (a09._achados(ESTADO, pode_perguntar=False) or [])]
    assert "o vigia do Steam Input está morto" in frases


def test_o_prontuario_de_sete_segundos_nunca_roda_no_tique(a09, monkeypatch):
    from hefesto_dualsense4unix.integrations import prontuario_dos_jogos

    chamou: list[dict] = []

    def _censo(*args, **kw):
        chamou.append(kw)
        return None

    monkeypatch.setattr(prontuario_dos_jogos, "levantar_censo", _censo)
    a09._achados(ESTADO, pode_perguntar=False)
    assert not chamou

    a09._achados(ESTADO, pode_perguntar=True)
    for _ in range(200):
        if not a09._PRONTUARIO_EM_VOO[0]:
            break
        import time as _t

        _t.sleep(0.01)
    assert chamou
    assert chamou[0].get("examinar") is False


def test_a_primeira_leitura_e_sincrona_e_a_releitura_e_thread(a09, ctx):
    valor = a09._faixa_lenta(ESTADO)
    assert len(valor) == 5 and valor[0] is not None
    a09._LENTO["quando"] = 0.0
    a09._faixa_lenta(ESTADO)
    assert a09._LENTO_EM_VOO[0] or a09._LENTO["quando"] != 0.0


def test_decisao_2_o_nome_curto_na_tela_e_o_inteiro_na_dica(a09):
    vendo = {**ESTADO, "window_detect_seeing": True,
             "window_detect_current_class": "com.system76.CosmicTerm"}
    saida = a09._com_quem_esta_na_frente("Ligado", vendo)
    assert saida is not None
    assert ">CosmicTerm</span>" in saida
    assert 'title="com.system76.CosmicTerm"' in saida

    assert a09._curto("Hefesto-Dualsense4Unix") == "Hefesto-Dualsense4Unix"


def test_o_nome_da_janela_so_aparece_com_o_detector_vendo(a09):
    cego = {**ESTADO, "window_detect_seeing": False,
            "window_detect_last_class": "Hefesto-Dualsense4Unix"}
    assert a09._quem_esta_na_frente(cego) == ""
    assert a09._com_quem_esta_na_frente("Sem ver a janela agora", cego) is None


def test_decisao_10_o_serial_de_fabrica_aparece_inteiro(a09, ctx):
    texto = a09.pacote(ctx)[a09.REGISTRO]
    assert a09.ROTULO_DA_IDENTIDADE in texto
    assert SERIAL_DE_MENTIRA in texto
    antes_do_diario = texto.split(a09.ROTULO_DO_DIARIO, 1)[0]
    assert SERIAL_DE_MENTIRA in antes_do_diario
    assert a09.SEM_SERIAL_LIDO in texto


def test_o_autostart_manda_enable_ou_disable_conforme_o_lido(a09, ctx, monkeypatch):
    import pacotes

    acao = pacotes.gesto_da_pagina("09-sistema.html", "autostart")
    assert acao is not None

    janela = JanelaDeMentira()
    servico_de_mentira.instalar(janela)
    monkeypatch.setattr(a09, "_autostart", lambda: "enabled")
    acao(ctx, {}, None)
    assert janela.comandos == [["disable", a09._unidade()]]

    janela.comandos.clear()
    monkeypatch.setattr(a09, "_autostart", lambda: "disabled")
    acao(ctx, {}, None)
    assert janela.comandos == [["enable", a09._unidade()]]


def test_o_autostart_recusa_quando_nao_sabe_o_estado(a09, ctx, monkeypatch):
    janela = JanelaDeMentira()
    servico_de_mentira.instalar(janela)
    monkeypatch.setattr(a09, "_autostart", lambda: None)
    acao = __import__("pacotes").gesto_da_pagina("09-sistema.html", "autostart")
    with pytest.raises(RuntimeError):
        acao(ctx, {}, None)
    assert not janela.comandos


def test_o_reiniciar_faz_reset_failed_antes(a09, ctx):
    janela = JanelaDeMentira()
    servico_de_mentira.instalar(janela)
    acao = __import__("pacotes").gesto_da_pagina("09-sistema.html", "reiniciar")
    acao(ctx, {}, None)
    assert janela.comandos == [["reset-failed", a09._unidade()],
                               ["restart", a09._unidade()]]
    assert len(a09.reposicoes) == 1


def test_o_systemctl_que_falha_recusa_dizendo(a09, ctx):
    servico_de_mentira.instalar(JanelaDeMentira(rc=1))
    acao = __import__("pacotes").gesto_da_pagina("09-sistema.html", "reiniciar")
    with pytest.raises(RuntimeError) as erro:
        acao(ctx, {}, None)
    assert "Failed to enable unit." in str(erro.value)
    assert a09.reposicoes == []


def test_o_retomar_recusa_quando_nao_ha_pausa(a09, ctx):
    class PonteDeMentira:
        def __init__(self):
            self.chamou = []

        def chamar_detalhado(self, metodo, **kw):
            self.chamou.append(metodo)
            return True, None

    p = PonteDeMentira()
    with pytest.raises(RuntimeError) as erro:
        a09.retomar(ctx, {}, p)
    assert "não está pausado" in str(erro.value)
    assert not p.chamou

    import pacotes

    pausado = pacotes.Contexto(state={**ESTADO, "paused": True}, mesa=[],
                               conectados=list(ESTADO["controllers"]), estados={})
    a09._LENTO.clear()
    botao = pacotes.gesto_da_pagina("09-sistema.html", "parar-ou-retomar")
    carga = botao(pausado, {}, p)
    assert p.chamou == ["daemon.resume"]
    assert carga["blocos"]['[data-gesto="parar-ou-retomar"]'] != a09.CONFIRMA


def test_os_que_ficam_sem_motor_estao_declarados_com_a_razao(a09):
    import pacotes

    com_dono = {g for (pg, g) in pacotes.GESTOS if pg == a09.PAGINA}
    assert set(a09.SEM_MOTOR) <= set(a09.DESTRUTIVOS)
    for nome, razao in a09.SEM_MOTOR.items():
        assert nome not in com_dono
        assert len(razao) > 20
    for nome in a09.DESTRUTIVOS:
        if nome not in a09.SEM_MOTOR:
            assert nome in com_dono
    assert len(com_dono) >= a09.PISO_DA_ABA


RAIZ_cura = Path(__file__).resolve().parents[2]


DOCTOR = RAIZ_cura / "scripts" / "doctor.sh"


KERNEL = "7.2.18-76070218-generic"


MARCA_BZ = "report dropped, %llu so far"


MARCA_PORTAL = "hefesto-cosmic-protocols-92/client-toolkit/src/screencopy/dispatch.rs"


class Lar:
    def __init__(self, base: Path) -> None:
        self.base = base
        self.sys_module = base / "sys" / "module"
        self.dkms = base / "dkms"
        self.assets = base / "assets"
        self.cache = base / "cache"
        self.apt = base / "apt"
        self.apt.mkdir()
        (self.apt / cc.PREF_DO_PORTAL).write_text("Package: xdg-desktop-portal-cosmic\n")
        (self.assets / "bluez-backport").mkdir(parents=True)
        (self.assets / "bluez-backport" / "BASELINE").write_text(
            f"MARCA_hefesto-0002={MARCA_BZ}\n")
        (self.assets / "pipewire-backport").mkdir()
        (self.assets / "pipewire-backport" / "BASELINE").write_text("PW_VERSAO_UPSTREAM=1.6.11\n")
        (self.assets / "portal-cosmic-backport").mkdir()
        self.portal = base / "xdg-desktop-portal-cosmic"
        (self.assets / "portal-cosmic-backport" / "BASELINE").write_text(
            f"PORTAL_PACOTE=xdg-desktop-portal-cosmic\nPORTAL_EXEC={self.portal}\n"
            f"SUFIXO=+0~hefesto1\nMARCA_cosmic-protocols-92={MARCA_PORTAL}\n")
        self.bluetoothd = base / "bluetoothd"
        self.bluetoothd.write_bytes(b"\x7fELF ... " + MARCA_BZ.encode() + b" ...")
        self.portal.write_bytes(b"\x7fELF ... " + MARCA_PORTAL.encode() + b" ...")
        self.dpkg = {"bluez": "5.88-0ubuntu0.1~hefesto24.04.6",
                     "libpipewire-0.3-modules": "1.6.11-0~hefesto24.04.1",
                     "xdg-desktop-portal-cosmic": "1.11.0~1792525517~24.04~f448ddf+0~hefesto1",
                     "cosmic-comp": "1.0.0"}
        self.modinfo: dict[str, tuple[str, str]] = {}
        self.carregados: dict[str, str] = {}
        for pacote, nome, _rotulo in cc.MODULOS:
            (self.dkms / pacote / "1.0.0").mkdir(parents=True)
            (self.dkms / pacote / "1.0.0" / f"fonte-{KERNEL}.txt").write_text("cache\nok\n")
            ko = ko_do_dkms(base, self.dkms, pacote, f"{nome}.ko.zst", kernel=KERNEL)
            self.modinfo[nome] = (str(ko), f"SRC{nome.upper()}")
        self.carregar("hid_playstation", "SRCHID_PLAYSTATION")

    def carregar(self, nome: str, srcversion: str) -> None:
        (self.sys_module / nome).mkdir(parents=True, exist_ok=True)
        (self.sys_module / nome / "srcversion").write_text(srcversion + "\n")

    def depmod(self) -> None:
        dep = self.cache / "raiz" / "lib" / "modules" / KERNEL / "modules.dep"
        dep.parent.mkdir(parents=True, exist_ok=True)
        dep.write_text("depmod\n")

    def comando(self, argv: Sequence[str]) -> str | None:
        if argv[0] == "modinfo" and argv[-1] in self.modinfo:
            arquivo, src = self.modinfo[argv[-1]]
            return f"filename:       {arquivo}\nsrcversion:     {src}\nlicense:        GPL\n"
        if argv[0] == "dpkg-query" and argv[-1] in self.dpkg:
            return f"ii |{self.dpkg[argv[-1]]}\n"
        if argv[:2] == ["systemctl", "show"]:
            return f"{{ path={self.bluetoothd} ; argv[]={self.bluetoothd} ; ignore_errors=no }}\n"
        return None

    def maquina(self) -> cc.Maquina:
        return cc.Maquina(sys_module=self.sys_module, dkms=self.dkms, assets=self.assets,
                          cache=self.cache, kernel=KERNEL, comando=self.comando,
                          preferencias_do_apt=self.apt)


@pytest.fixture
def lar(tmp_path: Path) -> Lar:
    return Lar(tmp_path)


def _estados(lar: Lar) -> dict[str, str]:
    return {c.id: c.estado for c in cc.curas(lar.maquina())}


def test_as_quatro_de_pe_dao_verde(lar: Lar) -> None:
    assert _estados(lar) == {"dkms": cc.VALE, "bluetooth": cc.VALE, "som": cc.VALE,
                             "portal": cc.VALE}
    total = cc.resumo(cc.curas(lar.maquina()))
    assert total.estado == cc.VALE and total.nome == "Correções do sistema"
    assert storm_doctor.check_curas_da_casa(cc.curas(lar.maquina()))[0] == storm_doctor.OK


def test_o_kernel_novo_sem_fonte_derruba_o_modulo(lar: Lar) -> None:
    (lar.dkms / "hefesto-hid-nintendo" / "1.0.0" / f"fonte-{KERNEL}.txt").write_text(
        "sem-fonte\no kernel não traz o fonte\n")
    cura = cc.modulos_da_casa(lar.maquina())
    assert cura.estado == cc.CAIU
    assert cura.frase == (
        f"O driver do controle Nintendo do Hefesto ficou de fora no kernel {KERNEL}")
    assert cura.dica == cc.RODE_O_INSTALADOR


def test_o_modulo_de_fabrica_e_o_reinicio_pendente(lar: Lar) -> None:
    lar.modinfo["rtw88_usb"] = (f"/lib/modules/{KERNEL}/kernel/drivers/rtw88_usb.ko.zst", "X")
    fabrica = cc.modulos_da_casa(lar.maquina()).frase
    assert fabrica == f"O driver do Wi-Fi USB é o de fábrica no kernel {KERNEL}"
    lar.modinfo["rtw88_usb"] = (f"{lar.base}/lib/modules/{KERNEL}/updates/dkms/rtw88_usb.ko.zst",
                                "NOVO")
    lar.carregar("rtw88_usb", "VELHO")
    cura = cc.modulos_da_casa(lar.maquina())
    assert (cura.frase, cura.dica) == ("O driver do Wi-Fi USB em uso não é o do Hefesto",
                                       cc.REINICIE)


def test_o_bluez_da_distro_derruba_o_bluetooth(lar: Lar) -> None:
    lar.bluetoothd.write_bytes(b"\x7fELF bluez da distro")
    cura = cc.bluetooth(lar.maquina())
    assert cura.estado == cc.CAIU and "sem as correções do Hefesto" in cura.frase


def test_a_marca_se_acha_lendo_em_fatias_e_nunca_pelo_mapa(
        lar: Lar, monkeypatch: pytest.MonkeyPatch) -> None:
    def recusar(*_a: object, **_k: object) -> None:
        raise AssertionError("varrer pelo mapa segura a trava do interpretador enquanto o disco lê")

    monkeypatch.setattr(mmap, "mmap", recusar)
    monkeypatch.setattr(cc, "FATIA_DA_BUSCA", 16)
    marca = MARCA_BZ.encode()
    for antes in (0, 1, 9, 15, 16, 17, 40):
        lar.bluetoothd.write_bytes(b"\x7f" * antes + marca + b"\x00" * 21)
        assert cc.bluetooth(lar.maquina()).estado == cc.VALE
    for sem in (b"", b"\x7f" * 40 + marca[:-1], b"\x7f" * 9 + marca[:14] + b"\x00" + marca[14:]):
        lar.bluetoothd.write_bytes(sem)
        assert cc.bluetooth(lar.maquina()).estado == cc.CAIU
    lar.bluetoothd.unlink()
    assert cc.bluetooth(lar.maquina()).estado == cc.NAO_SE_APLICA


def test_o_pipewire_da_distro_so_cai_se_for_mais_velho(lar: Lar) -> None:
    lar.dpkg["libpipewire-0.3-modules"] = "1.6.8-1pop1~1787688714~24.04~fdff050"
    assert cc.som(lar.maquina()).estado == cc.CAIU
    lar.dpkg["libpipewire-0.3-modules"] = "1.6.12-1pop1"
    assert cc.som(lar.maquina()).estado == cc.VALE


def test_o_portal_sem_a_marca_cai_e_o_que_ja_cura_de_cima_vale(lar: Lar) -> None:
    lar.portal.write_bytes(b"\x7fELF portal do pop")
    lar.dpkg["xdg-desktop-portal-cosmic"] = "1.12.0~1794000000~24.04~aaaaaaa"
    assert cc.portal(lar.maquina()).estado == cc.CAIU
    curadas = lar.cache / "portal-cosmic-backport" / "A-ORIGEM-JA-CURA.txt"
    curadas.parent.mkdir(parents=True)
    curadas.write_text("1.12.0~1794000000~24.04~aaaaaaa\n")
    assert cc.portal(lar.maquina()).estado == cc.VALE


def test_o_portal_de_cima_que_o_ajudante_instalou_vale_pela_lista_legivel(lar: Lar) -> None:
    lar.portal.write_bytes(b"\x7fELF portal do pop")
    lar.dpkg["xdg-desktop-portal-cosmic"] = "1.12.0~1794000000~24.04~aaaaaaa"
    assert cc.portal(lar.maquina()).estado == cc.CAIU
    legivel = lar.base / "legivel"
    legivel.mkdir()
    (legivel / "portal-a-origem-ja-cura.txt").write_text("1.12.0~1794000000~24.04~aaaaaaa\n")
    maquina = lar.maquina()
    assert cc.portal(cc.Maquina(**{**maquina.__dict__, "legivel": legivel})).estado == cc.VALE


def test_o_portal_da_distro_sem_o_com_tela_nao_se_aplica_e_nao_vira_aviso(lar: Lar) -> None:
    lar.portal.write_bytes(b"\x7fELF portal do pop")
    lar.dpkg["xdg-desktop-portal-cosmic"] = "1.12.0~1794000000~24.04~aaaaaaa"
    assert cc.portal(lar.maquina()).dica == "Rode o instalador do Hefesto de novo, com --com-tela."
    (lar.apt / cc.PREF_DO_PORTAL).unlink()
    assert cc.portal(lar.maquina()).estado == cc.NAO_SE_APLICA
    assert cc.linhas_de_aviso(cc.curas(lar.maquina())) == []


def test_outra_distro_nao_se_aplica_nunca_vermelho(lar: Lar, tmp_path: Path) -> None:
    vazio = tmp_path / "vazio"
    vazio.mkdir()
    outra = cc.Maquina(sys_module=vazio, dkms=vazio, assets=lar.assets, cache=vazio,
                       kernel=KERNEL, comando=lambda _argv: None)
    assert {c.estado for c in cc.curas(outra)} == {cc.NAO_SE_APLICA}
    assert cc.resumo(cc.curas(outra)).estado == cc.NAO_SE_APLICA
    assert storm_doctor.check_curas_da_casa(cc.curas(outra))[0] == storm_doctor.INFO


def test_a_que_caiu_vira_o_aviso_do_exame_e_do_boot(lar: Lar) -> None:
    lar.bluetoothd.write_bytes(b"sem marca")
    lar.dpkg["libpipewire-0.3-modules"] = "1.6.8-1pop1"
    respostas = cc.curas(lar.maquina())
    tag, frase = storm_doctor.check_curas_da_casa(respostas)
    assert tag == storm_doctor.WARN
    assert frase.startswith("O Bluetooth voltou ao da distribuição")
    assert "(e mais 1)" in frase and frase.endswith(cc.RODE_O_INSTALADOR)
    assert len(cc.linhas_de_aviso(respostas)) == 2
    relatorio = storm_doctor.storm_report(
        lar.base, quirks_text="", dropin_dir=lar.base, rules_dir=lar.base, snd_quirk_text="",
        snd_conf_path=lar.base / "x.conf", cards_text="", curas=respostas)
    assert relatorio[6] == (tag, frase)


def test_o_suporte_ao_controle_diz_quando_o_driver_e_o_de_fabrica(lar: Lar) -> None:
    modulos = lar.base / "modules"
    modulos.write_text("hid_playstation 61440 0 - Live 0x0000000000000000\n")
    certo = exame_da_mesa.suporte_ao_controle(modulos=modulos, maquina=lar.maquina())
    assert certo.estado == exame_da_mesa.ESTADO_CERTO
    lar.modinfo["hid_playstation"] = (f"/lib/modules/{KERNEL}/kernel/hid-playstation.ko", "F")
    lar.depmod()
    fabrica = exame_da_mesa.suporte_ao_controle(modulos=modulos, maquina=lar.maquina())
    assert fabrica.estado == exame_da_mesa.ESTADO_ATENCAO
    assert fabrica.porque.startswith("O driver do DualSense é o de fábrica")
    assert fabrica.cura == cc.RODE_O_INSTALADOR


def test_a_notificacao_sai_uma_vez_por_kernel(lar: Lar, tmp_path: Path) -> None:
    lar.bluetoothd.write_bytes(b"sem marca")
    respostas = cc.curas(lar.maquina())
    estado = tmp_path / "estado" / cc.ARQUIVO_DO_AVISO
    ditas: list[tuple[str, str]] = []

    def notificar(titulo: str, corpo: str) -> bool:
        ditas.append((titulo, corpo))
        return True

    def avisar(kernel: str) -> bool | None:
        maquina = cc.Maquina(kernel=kernel, comando=lambda _a: None)
        return cc.avisar_uma_vez_por_kernel(respostas, maquina=maquina, estado=estado,
                                            notificar=notificar)

    assert avisar(KERNEL) is True
    assert avisar(KERNEL) is None
    assert avisar("7.2.19-generic") is True
    assert [t for t, _c in ditas] == [cc.ROTULO, cc.ROTULO]
    assert ditas[0][1].startswith("O Bluetooth voltou ao da distribuição")


def test_a_notificacao_recusada_fica_para_depois(lar: Lar, tmp_path: Path) -> None:
    lar.bluetoothd.write_bytes(b"sem marca")
    estado = tmp_path / cc.ARQUIVO_DO_AVISO
    feito = cc.avisar_uma_vez_por_kernel(cc.curas(lar.maquina()), maquina=lar.maquina(),
                                         estado=estado, notificar=lambda _t, _c: False)
    assert feito is False and not estado.exists()
    assert cc.avisar_uma_vez_por_kernel(cc.curas(lar.maquina()), maquina=lar.maquina(),
                                        estado=estado, notificar=lambda _t, _c: True) is True


def test_o_boot_tenta_de_novo_quando_a_sessao_ainda_nao_subiu(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.core import system_check

    respostas = iter([False, False, True])
    monkeypatch.setattr(cc, "avisar_uma_vez_por_kernel", lambda: next(respostas))
    dormidas: list[float] = []
    system_check.avisar_da_infra_no_boot(dormir=dormidas.append)
    assert dormidas == [system_check.ESPERA_DO_AVISO_DAS_CURAS_S] * 2


def test_a_suite_le_um_lar_vazio_e_o_boot_nao_avisa() -> None:
    from hefesto_dualsense4unix.core import system_check

    assert {c.estado for c in cc.curas_de_agora()} == {cc.NAO_SE_APLICA}
    assert not any("Hefesto" in aviso and "distribuição" in aviso
                   for aviso in system_check.system_warnings())


def _doctor(funcao: str, env: dict[str, str]) -> str:
    feito = subprocess.run(
        ["bash", "-c", f'set --; source "{DOCTOR}"; {funcao}; true'], capture_output=True,
        text=True, timeout=60, check=False,
        env={"PATH": "/usr/bin:/bin", "HOME": "/nao-existe", **env})
    return feito.stdout


@pytest.mark.parametrize(("timeouts", "acusa"), [(10, True), (9, False)])
def test_o_doctor_acusa_a_morte_do_pro_pelo_radio_so_na_cascata(
    tmp_path: Path, timeouts: int, acusa: bool
) -> None:
    instancia = "0005:057E:2009.0003"
    linhas = [f"nintendo {instancia}: timeout waiting for input report"] * timeouts
    linhas.append(f"nintendo {instancia}: joycon_enforce_subcmd_rate: exceeded max attempts")
    (tmp_path / "diario.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    falso = tmp_path / "journalctl"
    falso.write_text(f"#!/bin/bash\ncat '{tmp_path / 'diario.txt'}'\n", encoding="utf-8")
    falso.chmod(0o755)

    saida = _doctor("check_hid_nintendo_bt_cascade", {"PATH": f"{tmp_path}:/usr/bin:/bin"})

    assert (f"instância {instancia}" in saida) is acusa, (
        f"plataforma.diagnostico_morte_radio: {saida!r}"
    )


@pytest.mark.skipif(shutil.which("dpkg") is None, reason="o doctor confere o BlueZ pelo dpkg")
@pytest.mark.parametrize("com_a_marca", [True, False])
def test_o_doctor_e_o_dono_respondem_igual_no_bluez(lar: Lar, com_a_marca: bool) -> None:
    if not com_a_marca:
        lar.bluetoothd.write_bytes(b"sem marca")
    saida = _doctor("check_bluez_curas_do_backport", {
        "HEFESTO_DOCTOR_BLUETOOTHD": str(lar.bluetoothd),
        "HEFESTO_DOCTOR_BLUEZ_BASELINE": str(lar.assets / "bluez-backport" / "BASELINE")})
    doctor_passa = "[ OK ]" in saida and "[WARN]" not in saida
    assert doctor_passa == (cc.bluetooth(lar.maquina()).estado == cc.VALE)


@pytest.mark.parametrize(("estado", "cai"), [("cache", False), ("fabrica", False),
                                             ("sem-fonte", True)])
def test_o_doctor_e_o_dono_respondem_igual_no_fonte_do_dkms(lar: Lar, estado: str,
                                                           cai: bool) -> None:
    (lar.dkms / "hefesto-hid-nintendo" / "1.0.0" / f"fonte-{KERNEL}.txt").write_text(
        f"{estado}\no kernel não traz o fonte\n")
    saida = _doctor(f"_dkms_veredito hefesto-hid-nintendo 1.0.0 {KERNEL}",
                    {"HEFESTO_DKMS_TREE": str(lar.dkms)})
    assert bool(saida.strip()) == cai
    assert (cc.modulos_da_casa(lar.maquina()).estado == cc.CAIU) == cai


def test_o_reinicio_se_pede_por_cada_um_dos_quatro_sinais(lar: Lar, tmp_path: Path) -> None:
    raiz = tmp_path / "raiz"
    (raiz / "lib/modules" / KERNEL).mkdir(parents=True)
    (raiz / "proc").mkdir()
    (raiz / "proc/stat").write_text("cpu 1 2 3\nbtime 1000\n")
    (raiz / "proc/version").write_text(f"Linux version {KERNEL} (x) #1762794000~1 SMP\n")
    lar.dpkg[f"linux-image-{KERNEL}"] = "7.2.15-76070215.1762794000~1~24.04"
    maquina = cc.Maquina(**{**lar.maquina().__dict__, "raiz": raiz})
    assert cc.pede_reinicio(maquina) == ""
    assert cc.pede_reinicio(maquina, trocou_em=900.0) == ""
    assert cc.pede_reinicio(maquina, trocou_em=1100.0)
    lar.dpkg[f"linux-image-{KERNEL}"] = "7.2.15-76070215.1762790000~2~24.04"
    assert cc.pede_reinicio(maquina) == "O kernel em uso foi trocado no disco"
    lar.dpkg[f"linux-image-{KERNEL}"] = "7.2.15-76070215.1762794000~1~24.04"
    (raiz / "lib/modules" / KERNEL).rmdir()
    assert cc.pede_reinicio(maquina) == "O kernel em uso saiu do disco"
    (raiz / "lib/modules" / KERNEL).mkdir()
    (raiz / "run").mkdir()
    (raiz / "run/reboot-required").touch()
    assert cc.pede_reinicio(maquina) == "O sistema pede o reinício"


def _linha(cls: str, txt: str) -> dict[str, Any]:
    selo = {"ok": "OK", "aviso": "AVISO", "nt": "NOTA"}[cls]
    return {"selo": selo, "cls": cls, "g": "x", "txt": txt}


def _exame_completo(**trocas: tuple[str, str]) -> dict[str, Any]:
    linhas = [
        _linha("ok", "cura do travamento do USB ativa"),
        _linha("ok", "áudio presente nos 2 controles no cabo"),
        _linha("ok", "quirk anti-storm ativo (054c:0ce6)"),
        _linha("ok", "Steam Input desligado para o DualSense"),
        _linha("ok", "WirePlumber configurado"),
        _linha("ok", "regra áudio-off inativa — o mic e o fone estão liberados."),
    ]
    for posicao, (cls, txt) in trocas.items():
        linhas[int(posicao.removeprefix("p"))] = _linha(cls, txt)
    return {"linhas": linhas, "vazio": ""}


def _estado(controles: int = 2, vpads: int = 2, native: bool = False,
            emulacao: bool = True) -> dict[str, Any]:
    return {"controllers": [{"connected": True, "transport": "usb"} for _ in range(controles)],
            "rumble_ff": {"vpads": vpads}, "native_mode": native,
            "gamepad_emulation": {"enabled": emulacao}}


def _status(state: dict[str, Any]) -> list[dict[str, Any]]:
    return [dict(tela.status_do_bluetooth(1, state))]


def _textos(saida: dict[str, Any]) -> list[tuple[str, str]]:
    return [(a["cls"], a.get("curta") or a["txt"]) for a in saida["linhas"]]


def _do_exame(saida: dict[str, Any]) -> dict[str, Any]:
    return {"linhas": saida["linhas"][len(a09_todo.LINHAS_DO_STATUS):]}


def test_o_exame_so_mostra_os_quatro_temas() -> None:
    estado = _estado()
    saida = _do_exame(a09_todo._so_o_que_a_tela_mostra(_exame_completo(), _status(estado), estado))
    assert _textos(saida) == [
        ("ok", "Bluetooth: 1 adaptador · 0 controles"),
        ("ok", "Steam Input desligado para o DualSense"),
        ("ok", "Áudio roteado"),
        ("ok", "Um gamepad virtual por jogador"),
    ]
    html_ = a09_todo._html_do_exame(saida)
    assert html_.count('class="saude') == 4
    assert 'href="08-conexoes.html#rd-secao"' in html_
    assert "title=" not in html_
    assert "Steam Input desligado" in html_


def test_o_aviso_fica_laranja_no_tema_e_fora_dele() -> None:
    estado = _estado()
    exame = _exame_completo(p3=("aviso", "Steam Input ligado para 2 jogos"),
                            p4=("aviso", "o ajuste de áudio do hefesto não está instalado"),
                            p2=("nt", "quirk não aplicável"))
    saida = _do_exame(a09_todo._so_o_que_a_tela_mostra(exame, _status(estado), estado))
    cls = [a["cls"] for a in saida["linhas"]]
    assert cls == ["ok", "aviso", "aviso", "ok"]
    textos = [a.get("curta") or a["txt"] for a in saida["linhas"]]
    assert "o ajuste de áudio do hefesto não está instalado" in saida["linhas"][2]["dica"]
    assert not any("quirk não aplicável" in t for t in textos)
    html_ = a09_todo._html_do_exame(saida)
    assert html_.count('class="selo aviso"') == 2
    assert 'class="selo falha"' not in html_


def test_o_audio_que_nao_esta_bem_diz_a_frase_e_nao_o_rotulo_do_ok() -> None:
    estado = _estado()
    exame = _exame_completo(p1=("aviso", "áudio ausente em 1 dos 2 controles no cabo"))
    saida = a09_todo._so_o_que_a_tela_mostra(exame, _status(estado), estado)
    audio = saida["linhas"][a09_todo.TEMAS.index("audio")]
    assert audio["cls"] == "aviso"
    assert "Áudio roteado" not in json.dumps(saida, ensure_ascii=False)


def test_exame_incompleto_mostra_o_que_nao_esta_bem_sem_adivinhar_a_posicao() -> None:
    estado = _estado()
    exame = {"linhas": [_linha("ok", "alguma coisa"), _linha("aviso", "algo falhou"),
                        _linha("nt", "uma nota")], "vazio": ""}
    saida = a09_todo._so_o_que_a_tela_mostra(exame, _status(estado), estado)
    assert _textos(saida)[3:] == [("nt", "Steam Input: sem leitura"),
                                  ("nt", "Áudio: sem leitura"),
                                  ("ok", "Um gamepad virtual por jogador")]
    assert _textos(saida)[0] == ("aviso", "Algo falhou")
    assert saida["linhas"][3]["dica"] == "uma nota"


def test_exame_que_nao_respondeu_diz_isso_numa_linha_de_nota() -> None:
    estado = _estado()
    exame = {"linhas": [],
             "vazio": "O exame não respondeu — não dá para dizer o que esta máquina tem."}
    saida = a09_todo._so_o_que_a_tela_mostra(exame, _status(estado), estado)
    for tema in ("steam-input", "audio"):
        linha = saida["linhas"][a09_todo.TEMAS.index(tema)]
        assert linha["cls"] == "nt"
        assert "O exame não respondeu" in linha["dica"]


def test_as_posicoes_do_exame_sao_as_do_dono(tmp_path: pathlib.Path) -> None:
    pasta = tmp_path / "vazio"
    pasta.mkdir()
    relatorio = exame_do_dono.storm_report(
        home=pasta, quirks_text="", dropin_dir=pasta, rules_dir=pasta, snd_quirk_text="",
        snd_conf_path=pasta / "x.conf", cards_text="", controles_no_cabo=None)
    assert relatorio[a09_todo.POSICAO_NO_EXAME["steam-input"]] == exame_do_dono.check_steam_input(pasta)
    assert relatorio[a09_todo.POSICAO_NO_EXAME["audio"]] == exame_do_dono.check_snd_audio_healthy(
        "", controles_no_cabo=None)
    assert len(relatorio) >= a09_todo.LINHAS_DO_EXAME_COMPLETO


@pytest.mark.parametrize(("estado", "cls", "texto"), [
    (_estado(2, 2), "ok", "Um gamepad virtual por jogador"),
    (_estado(4, 4), "ok", "Um gamepad virtual por jogador"),
    (_estado(2, 0), "falha", "Nenhum gamepad virtual subiu"),
    (_estado(2, 1), "nt", "1 de 2 controles com gamepad virtual"),
    (_estado(2, 0, native=True), "nt", "Modo Nativo: sem gamepad virtual"),
    (_estado(2, 0, emulacao=False), "nt", "Gamepad virtual: emulação desligada"),
    ({"controllers": []}, "nt", "Gamepads virtuais: sem leitura do serviço"),
    (None, "nt", "Gamepads virtuais: sem leitura do serviço"),
])
def test_a_linha_do_gamepad_virtual(estado: Any, cls: str, texto: str) -> None:
    linha = a09_todo.linha_do_gamepad_por_jogador(estado)
    assert (linha["cls"], linha["txt"]) == (cls, texto)


@pytest.mark.parametrize("estado", [
    _estado(0, 0), _estado(0, 0, native=True), _estado(0, 0, emulacao=False)])
def test_sem_controle_a_linha_do_gamepad_diz_nenhum_controle(estado: Any) -> None:
    linha = a09_todo.linha_do_gamepad_por_jogador(estado)
    assert (linha["cls"], linha["txt"]) == ("nt", "Nenhum controle ligado")


def test_linha_do_status_e_do_exame_falam_pela_dica_curta() -> None:
    saida = a09_todo.linha_do_status({"id": "hefesto-estado", "selo": "LIGADO", "cls": "ok", "g": "✓",
                                 "txt": "Serviço", "dica": "Roda por trás."})
    assert 'data-dica="Serviço. Roda por trás."' in saida
    assert "title=" not in saida


@pytest.fixture
def casa(monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path) -> pathlib.Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setattr(a09_todo._vigia, "_recarregar_o_systemd", lambda: True)
    a09_todo._LENTO.clear()
    a09_todo._BARATO.clear()
    a09_todo._ULTIMO_CLIQUE_DAS_CORRECOES.clear()
    return tmp_path


def _ctx(estado: dict[str, Any] | None = None) -> Contexto:
    return Contexto(state=estado if estado is not None else _estado(), mesa=[], conectados=[],
                    estados={})


def test_o_pacote_pinta_duas_linhas_de_status_quatro_de_exame_e_os_dois_campos_novos(
        monkeypatch: pytest.MonkeyPatch, casa: pathlib.Path) -> None:
    ctx = _ctx()
    achados = [("[OK]", "cura do travamento do USB ativa"),
               ("[OK]", "áudio presente nos 2 controles no cabo"),
               ("[OK]", "quirk anti-storm ativo (054c:0ce6)"),
               ("[OK]", "Steam Input desligado para o DualSense"),
               ("[OK]", "WirePlumber configurado"),
               ("[OK]", "regra áudio-off inativa — o mic e o fone estão liberados.")]
    leitura = tela.Leitura(status="online_systemd", autostart="enabled", state=ctx.state,
                           achados=achados, deteccao=None, ambiente=None, perfil=None,
                           sessao="Wayland · COSMIC", adaptadores=1)
    monkeypatch.setattr(a09_todo, "_leitura", lambda _c: leitura)
    monkeypatch.setattr(a09_todo, "_faixa_lenta",
                        lambda *_a, **_k: ("enabled", achados, None, "online_systemd", "—"))
    monkeypatch.setattr(a09_todo, "_avisos_do_produto", lambda _c: [])
    fora = a09_todo.pacote(ctx)
    assert "fita-chips" not in fora
    assert fora[a09_todo.CAMPO_DO_STATUS].count('class="saude') == 2
    assert fora["exame-lista"].count('class="saude') == 4
    assert "ambiente" not in fora[a09_todo.CAMPO_DO_STATUS].lower()
    assert fora[a09_todo.CAMPO_DAS_CORRECOES] is True
    assert fora[a09_todo.CAMPO_DO_TAMANHO] == "100"
    for morto in ("proton-fixado", "vulkan-corrigido"):
        assert morto not in fora
    a09_todo._guardar_o_interruptor(False)
    a09_todo.guardar_o_tamanho(125)
    outra = a09_todo.pacote(ctx)
    assert outra[a09_todo.CAMPO_DAS_CORRECOES] is False
    assert outra[a09_todo.CAMPO_DO_TAMANHO] == "125"


def _mesa_de(quantos: int) -> list[dict[str, Any]]:
    return [{"pref": f"p{i}", "uniq": f"02fe0000000{i}", "jogador": i,
             "cor": "white" if i == 1 else "", "nome": "White" if i == 1 else "",
             "via": "USB" if i == 1 else "BT", "transporte": "usb" if i == 1 else "bt",
             "alvo": i == 1, "mascara": "DualSense"} for i in range(1, quantos + 1)]


@pytest.mark.parametrize("quantos", [1, 2, 4])
def test_o_tique_da_09_com_controles_na_mesa_nao_escreve_a_fita(
        monkeypatch: pytest.MonkeyPatch, casa: pathlib.Path, quantos: int) -> None:
    mesa = _mesa_de(quantos)
    estado = _estado(controles=quantos)
    leitura = tela.Leitura(status="online_systemd", autostart="enabled", state=estado,
                           achados=[], deteccao=None, ambiente=None, perfil=None,
                           sessao="Wayland · COSMIC", adaptadores=1)
    monkeypatch.setattr(a09_todo, "_leitura", lambda _c: leitura)
    monkeypatch.setattr(a09_todo, "_faixa_lenta",
                        lambda *_a, **_k: ("enabled", [], None, "online_systemd", "—"))
    monkeypatch.setattr(a09_todo, "_avisos_do_produto", lambda _c: [])
    ctx = Contexto(state=estado, mesa=mesa, conectados=estado["controllers"], estados={})
    fora = a09_todo.pacote(ctx)
    assert a09_todo.CAMPO_DO_STATUS in fora
    assert "fita-chips" not in fora


def test_o_interruptor_alterna_e_o_duplo_clique_reaplica(
        monkeypatch: pytest.MonkeyPatch, casa: pathlib.Path) -> None:
    clique = [100_000.0]
    reaplicou: list[str] = []
    monkeypatch.setattr(a09_todo, "_reaplicar_as_correcoes",
                        lambda: reaplicou.append("sim") or "Reaplicado.")
    arquivo = a09_todo._vigia.caminho_do_interruptor()
    assert a09_todo._vigia.interruptor_ligado() is True

    a09_todo.correcoes_automaticas(_ctx(), {"carimbo": clique[0]}, None)
    assert arquivo.read_text(encoding="utf-8") == "desligado\n"
    assert a09_todo._vigia.interruptor_ligado() is False
    assert reaplicou == []

    clique[0] += 2000.0
    a09_todo.correcoes_automaticas(_ctx(), {"carimbo": clique[0]}, None)
    assert arquivo.read_text(encoding="utf-8") == "ligado\n"
    assert reaplicou == []

    clique[0] += 2000.0
    a09_todo.correcoes_automaticas(_ctx(), {"carimbo": clique[0]}, None)
    clique[0] += 200.0
    a09_todo.correcoes_automaticas(_ctx(), {"carimbo": clique[0]}, None)
    assert a09_todo._vigia.interruptor_ligado() is True
    assert reaplicou == ["sim"]

    clique[0] += 200.0
    a09_todo.correcoes_automaticas(_ctx(), {"carimbo": clique[0]}, None)
    assert a09_todo._vigia.interruptor_ligado() is False
    assert reaplicou == ["sim"]


def test_o_duplo_clique_nao_espera_o_systemd_do_primeiro(
        monkeypatch: pytest.MonkeyPatch, casa: pathlib.Path) -> None:
    clique = [100_000.0]
    reaplicou: list[str] = []
    monkeypatch.setattr(a09_todo, "_reaplicar_as_correcoes",
                        lambda: reaplicou.append("sim") or "Reaplicado.")
    solta = threading.Event()
    vistos: list[bool] = []

    def garantir_lento() -> str:
        solta.wait(5)
        vistos.append(a09_todo._vigia.interruptor_ligado())
        return "escrito"

    monkeypatch.setattr(a09_todo._vigia, "garantir", garantir_lento)
    primeiro = threading.Thread(target=a09_todo.correcoes_automaticas,
                                args=(_ctx(), {"carimbo": clique[0]}, None))
    primeiro.start()
    primeiro.join(1.0)
    voltou = not primeiro.is_alive()
    clique[0] += 200.0
    if voltou:
        a09_todo.correcoes_automaticas(_ctx(), {"carimbo": clique[0]}, None)
    solta.set()
    primeiro.join(5)
    for _ in range(50):
        if len(vistos) >= 2:
            break
        threading.Event().wait(0.05)
    assert voltou
    assert reaplicou == ["sim"]
    assert vistos == [True, True]


def test_reaplicar_roda_o_doctor_os_lancadores_o_vulkan_e_o_proton(
        monkeypatch: pytest.MonkeyPatch, casa: pathlib.Path) -> None:
    from hefesto_dualsense4unix.integrations import camadas_vulkan as cv
    from hefesto_dualsense4unix.integrations import cura_por_estrada as cpe

    chamou: list[str] = []
    monkeypatch.setattr(a09_todo._daemon, "medir_jogos_com_steam_input", lambda: [])
    monkeypatch.setattr(a09_todo, "_rodar_os_consertos",
                        lambda jogos: chamou.append("consertos") or {"ran": 1, "missing": 0,
                                                                     "steam_input": None,
                                                                     "steam_input_jogos": jogos})
    monkeypatch.setattr(cpe, "curar_todas_as_estradas", lambda **k: chamou.append("estradas") or [])
    monkeypatch.setattr(cv, "gravar_camadas_da_steam_fora",
                        lambda fora, *a, **k: chamou.append(f"vulkan={fora}"))
    monkeypatch.setattr(a09_todo, "_o_pino", lambda: (None, None))
    recibo = a09_todo._reaplicar_as_correcoes()
    assert chamou == ["consertos", "estradas", "vulkan=True"]
    assert recibo


def test_o_tamanho_so_aceita_os_tres_da_lista(casa: pathlib.Path) -> None:
    assert a09_todo.tamanho_da_interface() == 100
    for v in (125, 150, 100):
        a09_todo.tamanho_da_interface_gesto(_ctx(), {"v": str(v)}, None)
        assert a09_todo.tamanho_da_interface() == v
    for ruim in ("", "130", "abc", "-100", "0"):
        antes = a09_todo._arquivo_do_tamanho().read_text(encoding="utf-8")
        with pytest.raises(ValueError, match="tamanho"):
            a09_todo.tamanho_da_interface_gesto(_ctx(), {"v": ruim}, None)
        assert a09_todo._arquivo_do_tamanho().read_text(encoding="utf-8") == antes
    a09_todo._arquivo_do_tamanho().write_text("999\n", encoding="utf-8")
    assert a09_todo.tamanho_da_interface() == 100
    a09_todo._arquivo_do_tamanho().write_text("# nota\n150%\n", encoding="utf-8")
    assert a09_todo.tamanho_da_interface() == 150


class _Ponte:
    def __init__(self, destino: pathlib.Path | None) -> None:
        self.destino = destino
        self.pedidos: list[tuple[str, str]] = []

    def salvar_arquivo(self, titulo: str, sugestao: str = "", **_: Any) -> str | None:
        self.pedidos.append((titulo, sugestao))
        return str(self.destino) if self.destino else None


def test_salvar_o_registro_grava_o_painel_mascarado(
        monkeypatch: pytest.MonkeyPatch, casa: pathlib.Path) -> None:
    mac = "aa:bb:cc:12:34:44"
    estado = _estado()
    estado["controllers"][0]["uniq"] = mac
    a09_todo._para_o_painel(f"controle {mac} ligado")
    destino = casa / "guardado.txt"
    ponte = _Ponte(destino)
    try:
        a09_todo.salvar_registro(_ctx(estado), {}, ponte)
    finally:
        a09_todo._limpar_o_painel()
    texto = destino.read_text(encoding="utf-8")
    assert "ligado" in texto
    assert mac not in texto
    assert ponte.pedidos and ponte.pedidos[0][0] == "Onde guardar o registro"
    assert ponte.pedidos[0][1].endswith("hefesto-registro.txt")


def test_salvar_o_registro_cancelado_nao_grava_nada(casa: pathlib.Path) -> None:
    a09_todo._para_o_painel("algum texto")
    try:
        a09_todo.salvar_registro(_ctx(), {}, _Ponte(None))
    finally:
        a09_todo._limpar_o_painel()
    assert list(casa.glob("*.txt")) == []


MEDIR = r"""
(function () {
  const q = document.querySelector('.quadro.estica');
  const log = document.querySelector('.registro > .log');
  const r = (e) => { const b = e.getBoundingClientRect(); return [b.top, b.bottom, b.height]; };
  return JSON.stringify({
    quadro: r(q), log: r(log), innerH: innerHeight,
    scrollH: document.documentElement.scrollHeight,
    linhas: document.querySelectorAll('.status3 .saude').length,
    ajudas: document.querySelectorAll('.ajuda').length,
    cadeados: Array.from(document.querySelectorAll('.cadeado')).map(b => b.textContent.trim()),
  });
})()
"""


def _na_tela(tamanho: tuple[int, int]) -> dict[str, Any]:
    from tests.unit import apoio_o_mapa_das_conexoes_cabe_na_aba as vizinha

    anterior = vizinha.NO_ENSAIO
    vizinha.NO_ENSAIO = True
    try:
        lido = vizinha._no_webkit("09-sistema.html", tamanho, [MEDIR])[0]
    finally:
        vizinha.NO_ENSAIO = anterior
    assert isinstance(lido, dict)
    return lido


@pytest.mark.parametrize("tamanho", [(1212, 700), (1212, 809)])
def test_o_registro_cabe_em_1212x700(tamanho: tuple[int, int]) -> None:
    lido = _na_tela(tamanho)
    assert lido["linhas"] == 7
    assert lido["ajudas"] == 0
    assert lido["log"][1] <= lido["quadro"][1] + 0.5
    assert lido["scrollH"] <= lido["innerH"] + 1
    assert lido["log"][2] > 20


PALAVRA = "Hefesto"


class TestOQueFicaComOHefesto:
    def test_quem_enxerga_a_janela_e_o_programa(self) -> None:
        vendo = ambiente_na_tela.descrever_display_grafico(
            {"window_detect_backend": "cosmic", "window_detect_seeing": True}
        )
        assert PALAVRA in vendo

    def test_a_dica_sem_fonte_do_ambiente_fala_do_programa(self) -> None:
        dica = aba_sistema.linha_do_ambiente(None).dica
        assert PALAVRA in dica


@pytest.fixture
def lar_pergunta(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_RUNTIME_DIR", "run")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setattr(gestos, "TELA", {**gestos.TELA, "vista": "", "perguntou": False,
                                         "escondida": 0.0, "sujo": True, "enviado": "",
                                         "aba": "", "vez": 0, "calculado": None,
                                         "calculando": False, "prazo": None, "rede_em": None,
                                         "do_ctx": None})
    return casa


def _peca(ident: str, *, de: str = "1.0", para: str = "1.1", grupo: str = "infra",
          volta: int = 1) -> at.Peca:
    def nada(_passo: at.Passo, _dados: dict[str, Any]) -> None:
        return None

    return at.Peca(ident, ident.capitalize(), f"dica de {ident}", "todos",
                   lambda _rede: at.Versoes(de, para), nada, nada, nada, grupo=grupo,
                   volta=volta, reinstalacao=at.Reinstalacao(nada, nada, nada))


LISTA = [_peca("hefesto", grupo="hefesto"), _peca("proton"), _peca("python"),
         _peca("kernel", para="1.0"), _peca("bluetooth", volta=2)]


@pytest.fixture
def registro(monkeypatch: pytest.MonkeyPatch) -> list[at.Peca]:
    monkeypatch.setattr(at, "pecas", lambda: list(LISTA))
    at.conferir(rede=True, lista=LISTA)
    return LISTA


class _PonteDaPergunta:
    def __init__(self) -> None:
        self.scripts: list[str] = []

    def rodar(self, script: str) -> None:
        self.scripts.append(script)


def _ctx_pergunta() -> pacotes.Contexto:
    return pacotes.Contexto(state={})


def _gesto(nome: str, **o: Any) -> Any:
    return pacotes.GESTOS[("*", nome)](_ctx_pergunta(), o, None)


@pytest.mark.usefixtures("lar_pergunta")
def test_o_mapa_agrupa_o_que_ha_para_baixar_e_so_a_nova_e_marcavel_inteira(
        registro: list[at.Peca]) -> None:
    at.mudar_a_escolha(peca="python", marcada=False)
    corpo = tela_pergunta.html_da_pergunta(gestos.conferencia_vista(), {"sozinho": False, "dias": 7},
                                  jogo_aberto=False)
    assert "Com o Hefesto" not in corpo and "mp-l fixa" not in corpo
    assert re.search(r'<div class="mp-l ok"><span class="mp-i">(?:(?!</div>).)*?'
                     r'<span class="mp-n"[^>]*>Bluetooth</span>', corpo)
    nomes = re.findall(r'class="mp-n"[^>]*>([^<]+)<', corpo)
    assert nomes == ["Hefesto", "Proton", "Bluetooth", "Python", "Kernel"]
    assert 'data-v="bluetooth"' not in corpo
    assert re.search(r'Atualizar tudo <span class="n">2</span>', corpo)
    assert '<input type="checkbox" class="mp-m" data-gesto="peca-da-atualizacao" ' \
           'data-v="python">' in corpo
    assert re.search(r'<label class="mp-l nova">(?:(?!</label>).)*?data-v="proton"', corpo)
    assert re.search(r'<div class="mp-l ok">(?:(?!</div>).)*?'
                     r'<button class="mp-re" data-gesto="reinstalar-a-peca" data-v="kernel"', corpo)
    assert 'class="mp-m" data-gesto="peca-da-atualizacao" data-v="kernel"' not in corpo
    assert gestos.tela.ids_para_atualizar(gestos.conferencia_vista()) == ["hefesto", "proton"]


@pytest.mark.usefixtures("lar_pergunta")
def test_com_jogo_aberto_a_pergunta_espera(registro: list[at.Peca]) -> None:
    corpo = tela_pergunta.html_da_pergunta(gestos.conferencia_vista(), {"sozinho": True, "dias": 7},
                                  jogo_aberto=True)
    assert 'class="pendente"' in corpo
    assert f'data-dica="{tela_pergunta.DICA_DO_JOGO}">Atualizar tudo' in corpo
    assert 'tn-cx mapa auto"' in corpo and "cadeado" not in corpo


@pytest.mark.usefixtures("lar_pergunta")
def test_a_marca_age_so_na_troca_e_guarda_a_escolha(registro: list[at.Peca]) -> None:
    _gesto("peca-da-atualizacao", v="proton", evento="click")
    assert at.ler_a_escolha().marcadas.get("proton") is None
    _gesto("peca-da-atualizacao", v="proton", evento="change")
    assert at.ler_a_escolha().marcadas["proton"] is False
    _gesto("peca-da-atualizacao", v="proton", evento="change")
    assert at.ler_a_escolha().marcadas["proton"] is True
    with pytest.raises(ValueError):
        _gesto("peca-da-atualizacao", v="bluetooth", evento="change")
    _gesto("pecas-do-grupo", v="0", evento="change")
    assert gestos.tela.ids_para_atualizar(gestos.conferencia_vista()) == ["hefesto"]


@pytest.mark.usefixtures("lar_pergunta")
def test_o_sozinho_e_o_prazo_ficam_guardados(registro: list[at.Peca]) -> None:
    _gesto("atualizar-sozinho")
    assert at.ler_a_escolha().sozinho is True
    _gesto("prazo-da-atualizacao", v="1")
    assert at.ler_a_escolha().dias == at.DIAS_PADRAO + 1
    for _ in range(at.DIAS_PADRAO + 5):
        _gesto("prazo-da-atualizacao", v="-1")
    assert at.ler_a_escolha().dias == at.DIAS_MINIMO


@pytest.mark.usefixtures("lar_pergunta")
def test_atualizar_solta_so_as_marcadas(registro: list[at.Peca],
                                        monkeypatch: pytest.MonkeyPatch) -> None:
    soltas: list[list[str]] = []
    monkeypatch.setattr(at, "soltar", lambda ids, **_k: soltas.append(list(ids)) or True)
    at.mudar_a_escolha(peca="proton", marcada=False)
    gestos.TELA["vista"] = "pergunta"
    _gesto("atualizacoes-atualizar")
    assert soltas == [["hefesto", "python"]]
    assert gestos.TELA["vista"] == ""
    assert at.ler_a_escolha().perguntada_em > 0


@pytest.mark.usefixtures("lar_pergunta")
def test_so_o_botao_reinstalar_poe_a_peca_em_dia_na_fila_e_apertar_de_novo_tira(
        registro: list[at.Peca], monkeypatch: pytest.MonkeyPatch) -> None:
    soltas: list[tuple[list[str], list[str]]] = []
    monkeypatch.setattr(at, "soltar", lambda ids, reinstalar=(), **_k: soltas.append(
        (list(ids), list(reinstalar))) or True)
    assert tela_pergunta.ids_para_atualizar(gestos.conferencia_vista()) == ["hefesto", "proton", "python"]
    for _ in range(2):
        with pytest.raises(ValueError):
            _gesto("peca-da-atualizacao", v="kernel", evento="change")
    assert "kernel" not in at.ler_a_escolha().marcadas
    assert tela_pergunta.ids_para_atualizar(gestos.conferencia_vista()) == \
        ["hefesto", "proton", "python"], "a caixa da peça em dia não põe a peça na fila"
    _gesto(tela_pergunta.GESTO_DA_REINSTALACAO, v="kernel", evento="click")
    vista = gestos.conferencia_vista()
    assert tela_pergunta.ids_para_atualizar(vista) == ["hefesto", "proton", "python", "kernel"]
    corpo = tela_pergunta.html_da_pergunta(vista, {"sozinho": False, "dias": 7}, jogo_aberto=False)
    assert 'Atualizar tudo <span class="n">4</span>' in corpo
    assert re.search(r'<button class="mp-re vai" data-gesto="reinstalar-a-peca" data-v="kernel"'
                     r'[^>]*aria-pressed="true"[^>]*>✓ Reinstalar</button>', corpo)
    assert 'class="mp-m" checked data-gesto="peca-da-atualizacao" data-v="kernel"' not in corpo
    _gesto(tela_pergunta.GESTO_DA_REINSTALACAO, v="kernel", evento="click")
    vista = gestos.conferencia_vista()
    assert tela_pergunta.ids_para_atualizar(vista) == ["hefesto", "proton", "python"]
    assert re.search(r'<button class="mp-re" [^>]*aria-pressed="false"[^>]*>Reinstalar</button>',
                     tela_pergunta.html_do_mapa(vista))
    with pytest.raises(ValueError):
        _gesto(tela_pergunta.GESTO_DA_REINSTALACAO, v="python", evento="click")
    _gesto(tela_pergunta.GESTO_DA_REINSTALACAO, v="kernel", evento="click")
    _gesto("atualizacoes-atualizar")
    assert soltas == [(["hefesto", "proton", "python"], ["kernel"])], "a em dia vai só pedida"
    assert "kernel" not in tela_pergunta.ids_para_atualizar(gestos.conferencia_vista())


def _andamento(selo: str, motivo: str = "") -> dict[str, Any]:
    return {"inicio": 123.0, "pecas": [
        {"id": "kernel", "nome": "Kernel", "de": "7.2.15", "para": "7.2.18", "etapas":
         {"baixar": "feito", "instalar": "erro" if selo == "falhou" else "feito"}, "pct": 55,
         "selo": selo, "motivo": motivo, "contagens": []},
        {"id": "proton", "nome": "GE-Proton", "de": "11-7", "para": "11-12", "etapas": {},
         "pct": 90, "selo": "aplicando", "motivo": "", "contagens":
         [{"qual": "Steam", "feitos": 41, "de": 58}]}],
        "total": {"feitas": 0, "de": 2, "pct": 40, "falhas": 1 if selo == "falhou" else 0},
        "reinicio": {"etapas": {}, "pct": 0, "selo": "fila"}}


@pytest.mark.usefixtures("lar_pergunta")
def test_a_falha_diz_o_porque_na_dica_e_oferece_tentar_de_novo() -> None:
    corpo = tela_pergunta.html_do_andamento(_andamento("falhou", "o apt não instalou"), rodando=True)
    assert '<span class="mp-s falhou" data-dica="Falhou: o apt não instalou">!</span>' in corpo
    assert ">o apt não instalou<" not in corpo
    assert 'data-gesto="atualizacoes-tentar"' in corpo
    assert 'class="and-barra" data-dica="Steam 41/58"' in corpo
    assert '<span class="mp-s aplicando" data-dica="Aplicando"></span>' in corpo
    assert 'data-gesto="atualizacoes-parar"' in corpo
    fim = tela_pergunta.html_do_andamento(_andamento("pronta"), rodando=False)
    assert "atualizacoes-tentar" not in fim and "atualizacoes-parar" not in fim


def _tique(ponte: _PonteDaPergunta, pagina: str) -> None:
    gestos.pintar(ponte, pagina, None, em_fundo=False)
    gestos.TELA["sujo"] = True
    gestos.pintar(ponte, pagina, None, em_fundo=False)


@pytest.mark.usefixtures("lar_pergunta")
def test_a_caixa_repinta_so_quando_muda(registro: list[at.Peca],
                                        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(at, "hora_da_pergunta", lambda _agora=None: False)
    ponte = _PonteDaPergunta()
    _tique(ponte, "01-jogar.html")
    _tique(ponte, "01-jogar.html")
    assert ponte.scripts == []
    _gesto("atualizacoes-abrir")
    _tique(ponte, "01-jogar.html")
    _tique(ponte, "01-jogar.html")
    assert len(ponte.scripts) == 1 and "Atualizar tudo" in ponte.scripts[0]
    _tique(ponte, "09-sistema.html")
    assert len(ponte.scripts) == 2
    _gesto("atualizacoes-fechar")
    _tique(ponte, "09-sistema.html")
    assert len(ponte.scripts) == 3 and '"", "hef-atualizacoes"' in ponte.scripts[2]


@pytest.mark.usefixtures("lar_pergunta")
def test_a_leitura_velha_nao_reabre_a_caixa_fechada(registro: list[at.Peca]) -> None:
    ponte = _PonteDaPergunta()
    gestos.TELA["vista"] = "pergunta"
    gestos.pintar(ponte, "01-jogar.html", None, em_fundo=False)
    velho = gestos.TELA["calculado"]
    _gesto("atualizacoes-fechar")
    gestos.TELA["calculado"] = velho
    gestos.pintar(ponte, "01-jogar.html", None, em_fundo=False)
    assert all("Atualizar tudo" not in s for s in ponte.scripts)


@pytest.mark.usefixtures("lar_pergunta")
def test_o_andamento_aparece_em_qualquer_aba_e_o_fim_fechado_nao_volta(
        registro: list[at.Peca], monkeypatch: pytest.MonkeyPatch) -> None:
    andamento = _andamento("pronta")
    andamento["inicio"] = 1000.0
    at._gravar_json(at._estado() / at.ARQUIVO_DO_ANDAMENTO, andamento)
    assert "and-total" in gestos.conteudo(None, agora=1010.0)
    _gesto("atualizacoes-fechar")
    assert at.ler_o_andamento()["visto"] is True
    gestos.TELA["escondida"] = 0.0
    assert gestos.conteudo(None, agora=1020.0) == ""


@pytest.mark.usefixtures("lar_pergunta")
def test_o_fim_vale_uma_hora_a_contar_do_fim_e_nao_do_inicio(registro: list[at.Peca]) -> None:
    andamento = _andamento("falhou", "o apt não instalou")
    andamento.update({"inicio": 1000.0, "fim_em": 1000.0 + 6 * 3600, "fase": at.PARADO})
    at._gravar_json(at._estado() / at.ARQUIVO_DO_ANDAMENTO, andamento)
    assert 'data-gesto="atualizacoes-tentar"' in gestos.conteudo(None, agora=1010.0 + 6 * 3600)
    del andamento["fim_em"]
    at._gravar_json(at._estado() / at.ARQUIVO_DO_ANDAMENTO, andamento)
    assert gestos.conteudo(None, agora=1000.0 + 2 * 86400) == ""


@pytest.mark.usefixtures("lar_pergunta")
@pytest.mark.parametrize("motivo", ["a Steam está aberta", "trabalho em voo", "jogo aberto",
                                    "install em curso"])
def test_com_a_fila_esperando_o_mapa_abre_e_o_atualizar_se_apaga(
        registro: list[at.Peca], motivo: str) -> None:
    andamento = _andamento("esperando", motivo)
    andamento.update({"inicio": 1000.0, "fase": at.ESPERA})
    at._gravar_json(at._estado() / at.ARQUIVO_DO_ANDAMENTO, andamento)
    trava = at._a_trava()
    assert trava is not None
    try:
        corpo = gestos.conteudo(None, agora=1010.0)
        assert f'<span class="pendente">{motivo[:1].upper() + motivo[1:]}</span>' in corpo
        _gesto("atualizacoes-abrir")
        mapa = gestos.conteudo(None, agora=1010.0)
        assert 'class="mp-lista' in mapa and "and-total" not in mapa
        assert re.search(r'class="btn principal apagado" data-gesto="atualizacoes-atualizar" '
                         rf'data-dica="{tela_pergunta.DICA_DA_FILA}"', mapa)
        _gesto("atualizacoes-fechar")
        assert "and-total" in gestos.conteudo(None, agora=1010.0)
    finally:
        import os

        os.close(trava)


@pytest.mark.usefixtures("lar_pergunta")
def test_tentar_de_novo_com_a_fila_viva_vira_pedido_e_sem_fila_abre_outra(
        registro: list[at.Peca], monkeypatch: pytest.MonkeyPatch) -> None:
    at._gravar_json(at._estado() / at.ARQUIVO_DO_ANDAMENTO, _andamento("falhou", "x"))
    soltas: list[list[str]] = []
    monkeypatch.setattr(at, "soltar", lambda ids, **_k: soltas.append(list(ids)) or False)
    with pytest.raises(RuntimeError, match="não abriu"):
        _gesto("atualizacoes-tentar")
    assert soltas == [["kernel"]]
    trava = at._a_trava()
    assert trava is not None
    try:
        _gesto("atualizacoes-tentar")
    finally:
        import os

        os.close(trava)
    assert soltas == [["kernel"]] and at._pedido_de_tentar() == ["kernel"]


@pytest.mark.usefixtures("lar_pergunta")
def test_a_pergunta_nasce_sozinha_uma_vez_quando_o_prazo_vence(
        registro: list[at.Peca], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(at, "hora_da_pergunta", lambda _agora=None: True)
    assert "Agora não" in gestos.conteudo(None)
    _gesto("atualizacoes-agora-nao")
    assert gestos.conteudo(None) == ""


@pytest.mark.usefixtures("lar_pergunta")
def test_o_andamento_ausente_ou_meio_escrito_e_sem_andamento(registro: list[at.Peca]) -> None:
    arquivo = at._estado() / at.ARQUIVO_DO_ANDAMENTO
    for estragado in ('{"pecas": [{"id": "ker', '{"pecas": "x", "inicio": 5}',
                      '{"pecas": [{"id": "k"}], "inicio": "ontem"}', "[]"):
        arquivo.write_text(estragado, encoding="utf-8")
        assert gestos.conteudo(None, agora=10.0) == ""
    arquivo.unlink()
    assert gestos.conteudo(None, agora=10.0) == ""


@pytest.mark.usefixtures("lar_pergunta")
def test_o_hefesto_tem_voltar_a_anterior_e_so_o_oferece_no_canal_publicado() -> None:
    from hefesto_dualsense4unix.app.actions import pecas_do_atualizador as pa

    hefesto = next(p for p in pa.registro() if p.id == "hefesto")
    assert hefesto.voltar is not None and hefesto.anterior is not None
    anteriores = {"hefesto": {"nome": "Hefesto", "agora": "0.9.5.2", "anterior": "0.9.5.1"},
                  "kernel": {"nome": "Kernel", "agora": "7.2.18", "anterior": "7.2.15"}}
    voltam = [p.id for p in pa.registro() if p.voltar is not None]
    corpo = tela_pergunta.html_das_anteriores(anteriores, voltam)
    assert 'data-v="kernel"' in corpo and 'data-v="hefesto"' in corpo


@pytest.mark.usefixtures("lar_pergunta")
def test_o_portal_e_a_gdk_sobem_pelo_motor_na_volta_2(monkeypatch: pytest.MonkeyPatch,
                                                      tmp_path: Path) -> None:
    from hefesto_dualsense4unix.app.actions import pecas_do_atualizador as pa

    ajudante = tmp_path / "atualizador-raiz"
    ajudante.write_text("")
    pedidos: list[list[str]] = []

    def comando(argv: list[str], **_k: Any) -> tuple[int, str]:
        pedidos.append(list(argv))
        return 0, ""

    monkeypatch.setattr(pa, "AJUDANTE", ajudante)
    monkeypatch.setattr(pa, "_comando", comando)
    monkeypatch.setattr(pa, "_instalados", lambda *_p: {
        pa.PACOTE_DO_PORTAL: "1.0.0~1780000000+0~hefesto1"})
    monkeypatch.setattr(pa, "_atualizar_a_lista_do_apt", lambda _rede: None)
    monkeypatch.setattr(pa, "_portal_no_apt", lambda: "1.0.0~1780000000")
    pecas = {p.id: p for p in pa.registro()}
    for ident in ("bluetooth", "som", "portal", "gdk"):
        assert pecas[ident].volta == 1 and pecas[ident].instalar is not None
    versoes = pa.versoes_do_portal(True)
    assert versoes.instalada == "1.0.0"
    assert versoes.completa == "1.0.0~1780000000+0~hefesto1"
    estados = {i["id"]: i["estado"]
               for i in at.conferir(rede=True, lista=[pecas["portal"]])["pecas"]}
    assert estados == {"portal": at.EM_DIA}
    assert pedidos == [["sudo", "-n", str(ajudante), "backport-reinstalavel", "portal"]]
    assert tela_pergunta.ORDEM_NA_TELA.index("gdk") < tela_pergunta.ORDEM_NA_TELA.index("python")


@pytest.mark.usefixtures("lar_pergunta")
def test_a_aba_sistema_tem_a_secao_e_o_reler_atalhos() -> None:
    from hefesto_dualsense4unix.interface import aba09
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema

    assert aba09.ROTULO_ATUALIZAR == "Reler atalhos"
    for campo in (a09_sistema.CAMPO_DO_SOZINHO, a09_sistema.CAMPO_DO_PRAZO,
                  a09_sistema.CAMPO_DAS_NOVAS):
        assert f'data-campo="{campo}"' in aba09.MIOLO
    assert 'data-gesto="atualizacoes-abrir"' in aba09.MIOLO
    campos = a09_sistema.campos_das_atualizacoes()
    assert campos[a09_sistema.CAMPO_DO_PRAZO] == str(at.DIAS_PADRAO)
    assert campos[a09_sistema.CAMPO_DO_SOZINHO] is False
    assert campos[a09_sistema.CAMPO_DAS_NOVAS] == ""


@pytest.mark.usefixtures("lar_pergunta")
def test_no_cartao_a_versao_e_curta_e_a_inteira_vai_a_dica() -> None:
    conferencia = {"pecas": [
        {"id": "nvidia", "nome": "Driver Nvidia", "estado": "nova", "de": "595.104.02",
         "para": "595.110.07", "marcada": True, "volta": 1, "dica": "nvidia-driver-595"},
        {"id": "portal", "nome": "Portal do COSMIC", "estado": "fixa", "volta": 2,
         "de": "1.11.0~1792525517~24.04~f448ddf+0~hefesto1", "dica": "A captura"},
        {"id": "sistema", "nome": "Pacotes do sistema", "estado": "em_dia", "de": "24.04",
         "para": "24.04", "rotulo": "12 pacotes", "marcada": True, "volta": 1}]}
    mapa = tela_pergunta.html_do_mapa(conferencia)
    assert ('data-dica="nvidia-driver-595 · 595.104.02 → 595.110.07"' in mapa)
    assert ('<span class="mp-v">595.104.02<span class="seta">→</span>'
            '<span class="nv">595.110.07</span></span>') in mapa
    assert 'data-dica="A captura · 1.11.0~1792525517~24.04~f448ddf+0~hefesto1 · ' in mapa
    assert '<span class="mp-v"><span class="nv">1.11.0</span></span>' in mapa
    assert '<span class="mp-v"><span class="nv">12 pacotes</span></span>' in mapa
    assert tela_pergunta.versao_curta("1:2.40-1ubuntu1") == "2.40-1ubuntu1"
    assert tela_pergunta.versao_curta("11-12") == "11-12"
    caixa = re.sub(r"\s+", "", tela_pergunta.CSS)
    assert ".hef-atualiza.tn-cx.mapa{width:min(760px,calc(100vw-32px));" \
           "max-height:calc(100vh-32px)}" in caixa


@pytest.mark.usefixtures("lar_pergunta")
def test_o_jogo_aberto_diz_o_nome_que_a_steam_ja_sabe(registro: list[at.Peca],
                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    monkeypatch.setattr(slo, "nome_do_appid", lambda appid, home=None:
                        "Jogo um" if appid == "4242" else None)
    monkeypatch.setattr(gestos, "_jogo_aberto", lambda _ctx_pergunta: True)
    at.conferir(rede=True, lista=LISTA)
    gestos.TELA["vista"] = "pergunta"
    ctx = SimpleNamespace(state={"jogo_steam": {"lido": True, "appid": 4242}})
    html = gestos.conteudo(ctx)
    assert ('<div class="pendente"><span>Jogo aberto:</span><span class="jogo">Jogo um</span>'
            '<span>· espera</span></div>') in html
    for estado in ({"jogo_steam": {"lido": True, "appid": None}}, {}, None):
        html = gestos.conteudo(SimpleNamespace(state=estado))
        assert '<div class="pendente"><span>Jogo aberto</span><span>· espera</span></div>' in html


@pytest.mark.usefixtures("lar_pergunta")
def test_o_jogo_de_fora_da_steam_diz_o_nome_do_perfil_de_jogo_que_entrou(
        registro: list[at.Peca], monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from hefesto_dualsense4unix.profiles import schema
    from hefesto_dualsense4unix.profiles.loader import save_profile

    monkeypatch.setattr(schema, "_CLASSES_DE_JOGO_CONHECIDAS",
                        frozenset({"heroic-jogo-de-mentira"}))
    save_profile(schema.Profile(name="Jogo do Heroic",
                                match=schema.MatchCriteria(window_class=["heroic-jogo-de-mentira"]),
                                priority=80))
    save_profile(schema.Profile(name="Outro de jogo", nome_do_jogo="Nome dado na aba",
                                match=schema.MatchCriteria(window_class=["heroic-jogo-de-mentira"]),
                                priority=80))
    save_profile(schema.Profile(name="Só a janela",
                                match=schema.MatchCriteria(window_class=["um-editor"]),
                                priority=10))
    monkeypatch.setattr(gestos, "_jogo_aberto", lambda _ctx_pergunta: True)
    at.conferir(rede=True, lista=LISTA)
    gestos.TELA["vista"] = "pergunta"

    def pendente(estado: dict[str, Any]) -> str:
        html = gestos.conteudo(SimpleNamespace(state=estado))
        return re.search(r'<div class="pendente">.*?</div>', html).group(0)

    sem_steam = {"jogo_steam": {"lido": True, "appid": None}}
    assert "<span class=\"jogo\">Jogo do Heroic</span>" in pendente(
        {**sem_steam, "active_profile": "Jogo do Heroic"})
    assert "<span class=\"jogo\">Nome dado na aba</span>" in pendente(
        {**sem_steam, "active_profile": "Outro de jogo"})
    for ativo in ("Só a janela", "Perfil que não existe", None):
        assert pendente({**sem_steam, "active_profile": ativo}) == (
            '<div class="pendente"><span>Jogo aberto</span><span>· espera</span></div>')


@pytest.mark.usefixtures("lar_pergunta")
def test_a_linha_que_reinstala_diz_reinstalar_e_a_que_sobe_diz_de_para() -> None:
    sobe = {**_andamento("fila")["pecas"][0], "fazer": "subir"}
    refaz = {**sobe, "fazer": "reinstalar", "de": "11-12", "para": "11-12"}
    assert "→" in tela_pergunta._linha_do_andamento(sobe) and "mp-chip" not in \
        tela_pergunta._linha_do_andamento(sobe)
    linha = tela_pergunta._linha_do_andamento(refaz)
    assert f'<span class="mp-chip">{at.ROTULO_DE_REINSTALAR}</span>' in linha
    assert "→" not in linha and linha.count("11-12") == 1
    feita = tela_pergunta._linha_do_andamento({**refaz, "selo": at.PRONTA})
    assert f'<span class="mp-chip">{at.ROTULO_DA_REINSTALADA}</span>' in feita
    assert '<div class="mp-l ok">' in feita


def _linha_da_fila(ident: str, selo: str, fazer: str = at.SUBIR) -> dict[str, Any]:
    return {"id": ident, "nome": ident.upper(), "de": "1", "para": "1" if fazer == at.REINSTALAR
            else "2", "fazer": fazer, "etapas": {}, "pct": 100 if selo == at.PRONTA else 0,
            "selo": selo, "motivo": "", "contagens": []}


@pytest.mark.usefixtures("lar_pergunta")
def test_a_fila_lista_na_ordem_da_fila_conta_as_linhas_e_a_preparada_fica_sem_visto() -> None:
    andamento = {"inicio": 1.0, "fase": at.ANDANDO, "pecas": [
        _linha_da_fila("python", at.PREPARADA), _linha_da_fila("kernel", at.PRONTA, at.REINSTALAR),
        _linha_da_fila("dkms", at.INSTALANDO), _linha_da_fila("sistema", at.FILA),
        _linha_da_fila("proton", at.FILA), _linha_da_fila("hefesto", at.FILA)],
        "reinicio": {"etapas": {}, "pct": 0, "selo": at.FILA},
        "total": {"feitas": 4, "de": 9, "pct": 49, "falhas": 0}}
    corpo = tela_pergunta.html_do_andamento(andamento, rodando=True)
    nomes = re.findall(r'class="mp-n"[^>]*>([^<]+)<', corpo)
    assert nomes == ["PYTHON", "KERNEL", "DKMS", "SISTEMA", "PROTON", "HEFESTO", "Serviço"]
    assert f"1 de {len(nomes)}" in corpo and "4 de 9" not in corpo
    python = re.search(r'<div class="mp-l preparada">.*?</div>', corpo).group(0)
    assert f'<span class="mp-chip">{at.ROTULO_DA_PREPARADA}</span>' in python
    assert f'<span class="mp-s preparada" data-dica="{at.ROTULO_DA_PREPARADA}">◐</span>' in python
    assert "✓" not in python
    assert re.findall(r'class="mp-l ([a-z-]*)"', corpo).count("ok") == 1


@pytest.mark.usefixtures("lar_pergunta")
def test_a_fila_parada_diz_parada_oferece_continuar_e_o_x_fecha(
        monkeypatch: pytest.MonkeyPatch) -> None:
    parada = {**_andamento("fila"), "fase": at.PARADO}
    corpo = tela_pergunta.html_do_andamento(parada, rodando=False)
    assert tela_pergunta.PARADA in corpo and tela_pergunta.NA_FILA not in corpo
    assert 'data-gesto="atualizacoes-continuar"' in corpo and 'data-dica="Fechar"' in corpo
    parando = tela_pergunta.html_do_andamento(_andamento("aplicando"), rodando=True, parando=True)
    assert tela_pergunta.PARANDO in parando and "disabled" in parando
    soltas: list[tuple[list[str], list[str]]] = []
    monkeypatch.setattr(at, "soltar", lambda ids, reinstalar=(), **_k: soltas.append(
        (list(ids), list(reinstalar))) or True)
    parada["pecas"][1]["fazer"] = at.REINSTALAR
    at._gravar_json(at._estado() / at.ARQUIVO_DO_ANDAMENTO, parada)
    _gesto("atualizacoes-continuar")
    assert soltas == [(["kernel"], ["proton"])], "a reinstalação pedida segue pedida"


@pytest.mark.usefixtures("lar_pergunta")
def test_so_a_espera_que_a_steam_segura_oferece_fechar_e_continuar(registro: list[at.Peca]) -> None:
    import os

    botao = 'data-gesto="atualizacoes-fechar-a-steam"'
    da_steam = {**_andamento("esperando", "a Steam está aberta"), "inicio": 1000.0,
                "fase": at.ESPERA, "espera": {"peca": "kernel", "motivo": "a Steam está aberta"}}
    do_jogo = {**_andamento("esperando", at.O_JOGO_ABERTO), "inicio": 1000.0,
               "fase": at.ESPERA_O_JOGO}
    jogo_da_steam = pacotes.Contexto(state={"jogo_steam": {"appid": 9900001}})
    trava = at._a_trava()
    assert trava is not None
    try:
        for andamento, ctx, oferece in ((da_steam, None, True), (do_jogo, None, False),
                                        (do_jogo, _ctx_pergunta(), False), (do_jogo, jogo_da_steam, True)):
            at._gravar_json(at._estado() / at.ARQUIVO_DO_ANDAMENTO, andamento)
            corpo = gestos.conteudo(ctx, agora=1010.0)
            assert (botao in corpo and "Fechar e continuar" in corpo) is oferece
    finally:
        os.close(trava)
    _gesto("atualizacoes-fechar-a-steam")
    assert (at._runtime() / at.PEDIDO_DE_FECHAR_A_STEAM).exists()


@pytest.mark.usefixtures("lar_pergunta")
def test_o_fim_que_pede_reinicio_oferece_reiniciar_agora_ou_depois() -> None:
    botao = 'data-gesto="atualizacoes-reiniciar-o-computador"'
    fim = {**_andamento("pronta"), "fase": at.FIM}
    assert botao not in tela_pergunta.html_do_andamento(fim, rodando=False)
    corpo = tela_pergunta.html_do_andamento(fim, rodando=False, pede_reinicio="O sistema pede o reinício")
    rodape = corpo.split('class="tn-rod"')[1]
    assert tela_pergunta.REINICIE in corpo and botao in rodape
    depois = re.search(r'<button class="btn empurra" data-gesto="atualizacoes-fechar">'
                       rf'{tela_pergunta.REINICIAR_DEPOIS}</button><button class="btn borda-verde" '
                       rf'{botao}[^>]*>{tela_pergunta.REINICIAR_AGORA}</button>', rodape)
    assert depois
    assert botao not in tela_pergunta.html_do_andamento(
        fim, rodando=True, pede_reinicio="O sistema pede o reinício")


@pytest.mark.usefixtures("lar_pergunta")
def test_o_registro_abre_na_caixa_com_copiar_e_salvar(lar_pergunta: Path,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    at.caminho_do_registro().write_text("primeira <fila>\n", encoding="utf-8")
    at._gravar_json(at._estado() / at.ARQUIVO_DO_ANDAMENTO,
                    {**_andamento("pronta"), "fase": at.FIM, "fim_em": time.time()})
    _gesto("atualizacoes-registro")
    corpo = gestos.conteudo(None)
    assert "primeira &lt;fila&gt;" in corpo and "Copiar" in corpo and "Salvar" in corpo
    copiado: list[str] = []
    from hefesto_dualsense4unix.utils import area_de_transferencia

    monkeypatch.setattr(area_de_transferencia, "por",
                        lambda texto: copiado.append(texto) or True)
    _gesto("atualizacoes-registro-copiar")
    assert copiado == ["primeira <fila>\n"]
    monkeypatch.setenv("XDG_DOWNLOAD_DIR", str(lar_pergunta / "baixados"))
    _gesto("atualizacoes-registro-salvar")
    salvos = list((lar_pergunta / "baixados").iterdir())
    assert len(salvos) == 1 and salvos[0].read_text(encoding="utf-8") == "primeira <fila>\n"
    _gesto("atualizacoes-fechar")
    assert gestos.conteudo(None) == ""


@pytest.mark.usefixtures("lar_pergunta")
def test_cada_fila_comeca_um_registro_novo_e_guarda_o_anterior() -> None:
    at.caminho_do_registro().write_text("da fila velha\n", encoding="utf-8")
    at.rodar([], lista=[], jogo_aberto=lambda: False, reiniciar=lambda: True,
             reabrir=lambda: True, dormir=lambda _s: None)
    assert "da fila velha" not in at.caminho_do_registro().read_text(encoding="utf-8") \
        if at.caminho_do_registro().exists() else True
    anterior = at.caminho_do_registro().with_name(at.REGISTRO + ".1")
    assert anterior.read_text(encoding="utf-8") == "da fila velha\n"


@pytest.mark.usefixtures("lar_pergunta")
def test_a_janela_nao_tem_vermelho_e_o_aplicando_gira_com_o_giratorio_da_casa() -> None:
    from hefesto_dualsense4unix.interface.movimento_da_casa import (
        DA_CASA,
        folha_do_giro,
        svg_em_url,
    )

    assert "var(--red)" not in tela_pergunta.CSS and "vermelh" not in tela_pergunta.CSS
    corpos = [tela_pergunta.html_do_andamento(_andamento(selo), rodando=rodando,
                                     pede_reinicio="A atualização trocou o kernel")
              for selo in ("aplicando", "falhou", "pronta") for rodando in (True, False)]
    corpos.append(tela_pergunta.html_da_pergunta_do_reinicio())
    for corpo in corpos:
        assert "vermelh" not in corpo
    assert '<span class="mp-s aplicando" data-dica="Aplicando"></span>' in corpos[0]
    giro = folha_do_giro(".hef-atualiza .mp-s.aplicando")
    assert tela_pergunta.CSS.endswith(giro) and svg_em_url(DA_CASA.giro) in giro
    assert "@media (prefers-reduced-motion:no-preference){.hef-atualiza .mp-s.aplicando" \
        "{animation:hef-gira " in giro


sys.path.insert(0, str(RAIZ / "src"))


sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))


PAGINA_botao = "09-sistema.html"


PUBLICADA = RAIZ / "src/hefesto_dualsense4unix/interface/paginas" / PAGINA_botao


ARMAM = ("parar-ou-retomar", "restaurar-de-fabrica")


PERGUNTA_E_O_TITLE = ("parar-ou-retomar", "restaurar-de-fabrica")


RECUSAS = ("atualizar", "corrigir-modo")


REPOUSO = "repouso da régua"


class JanelaDoBotao:
    def __init__(self) -> None:
        self.status = "online_systemd"
        self.comandos: list[list[str]] = []

    def _daemon_status(self) -> str:
        return self.status

    def _systemctl_status_text(self, unit: str) -> str:
        return "● unidade ativa"

    def _is_service_active(self) -> str:
        return "active"

    def _daemon_pid_alive(self) -> bool:
        return False

    def _find_repo_file(self, relpath: str) -> pathlib.Path:
        return pathlib.Path("/nao-existe") / relpath

    def _invoke_systemctl(self, args, capture=False, check=False):
        self.comandos.append(list(args))

        class R:
            returncode = 0
            stderr = ""

        return R()

    def atos(self) -> list[str]:
        return [a[0] for a in self.comandos if a and a[0] != "reset-failed"]


def _limpar(mod: Any) -> None:
    mod._LENTO.clear()
    mod._ARMADO.clear()
    mod._PAINEL[0] = None
    mod._PERGUNTA.clear()


@pytest.fixture
def a09_botao(monkeypatch):
    from pacotes import a09_sistema as mod

    servico_de_mentira.instalar(JanelaDoBotao())
    monkeypatch.setattr(mod, "_autostart", lambda: "enabled")
    _limpar(mod)
    yield mod
    servico_de_mentira.desinstalar()
    _limpar(mod)


@pytest.fixture
def janela(a09_botao):
    return servico_de_mentira.atual()


@pytest.fixture
def ctx_botao():
    import pacotes

    return pacotes.Contexto(state={"paused": False, "controllers": []},
                            mesa=[], conectados=[], estados={})


@pytest.fixture
def pin(monkeypatch, tmp_path):
    from hefesto_dualsense4unix.integrations import proton_pin

    conf = tmp_path / "proton-pin.conf"
    conf.write_text("# conf de prova\n", encoding="utf-8")
    estado: dict[str, Any] = {"steam": False, "conf": lambda: conf, "travou": [],
                              "com": [], "pino": True}
    monkeypatch.setattr(proton_pin, "default_pin_conf_path",
                        lambda: estado["conf"]())
    monkeypatch.setattr(proton_pin, "pino_instalado_nesta_maquina",
                        lambda: estado["pino"])
    monkeypatch.setattr(proton_pin, "steam_running", lambda: estado["steam"])
    monkeypatch.setattr(proton_pin, "default_lock_state_path",
                        lambda *a, **k: tmp_path / "proton-lock-state.json")
    monkeypatch.setattr(proton_pin, "lock_proton_for_all_games",
                        lambda *a, **k: (estado["travou"].append(a),
                                         estado["com"].append(k))[0] or {})
    return estado


@pytest.fixture
def armaveis(a09_botao, pin, monkeypatch, tmp_path):
    from hefesto_dualsense4unix.app.actions import footer_actions

    asset = tmp_path / "personalizado.json"
    asset.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(footer_actions, "_meu_perfil_asset", lambda: asset)
    monkeypatch.setattr(a09_botao._daemon, "medir_jogos_com_steam_input", lambda: [])
    return pin


def _clique(texto: str) -> dict[str, str]:
    return {"texto": texto}


def _gesto_botao(nome: str) -> Any:
    import pacotes

    acao = pacotes.gesto_da_pagina(PAGINA_botao, nome)
    assert acao is not None
    return acao


def _title_publicado(nome: str) -> str:
    for tag in re.findall(r"<button\b[^>]*>", PUBLICADA.read_text(encoding="utf-8")):
        if f'data-gesto="{nome}"' in tag:
            achado = re.search(r'(?:data-dica|title)="([^"]*)"', tag)
            return html.unescape(achado.group(1)) if achado else ""
    return ""


def _sem_quebra(texto: str) -> str:
    return " ".join(str(texto).split())


def _vencer(mod: Any) -> None:
    mod._ARMADO["ate"] -= mod.segundos_para_confirmar() + 1


def test_o_painel_em_repouso_nao_pede_o_diario(monkeypatch):
    from hefesto_dualsense4unix.app.actions import daemon_actions as da

    pedidos: list[list[str]] = []

    class R:
        stdout = "● unidade"
        stderr = ""

    monkeypatch.setattr(da, "invoke_systemctl",
                        lambda args, **k: pedidos.append(list(args)) or R())

    assert da.systemctl_status_text("hefesto.service") == "● unidade"
    (args,) = pedidos
    assert args[:2] == ["status", "hefesto.service"]
    assert "-n" in args and args[args.index("-n") + 1] == "0"


def test_a_chave_do_clique_que_so_arma_e_a_do_piloto(a09_botao):
    pytest.importorskip("gi", reason="o piloto importa o GTK")
    import hefesto_vivo as hv

    assert a09_botao.ARMOU == hv.CHAVE_DO_CLIQUE_QUE_SO_ARMOU


@pytest.mark.parametrize("nome", ARMAM)
def test_o_clique_1_arma_pergunta_e_nao_age(a09_botao, ctx_botao, janela, armaveis, nome):
    carga = _gesto_botao(nome)(ctx_botao, _clique(a09_botao._rotulo_do_desenho(nome)), None)

    assert carga.get(a09_botao.ARMOU) is True
    assert a09_botao._armado_agora() == nome
    assert carga["blocos"][f'[data-gesto="{nome}"]'] == a09_botao.CONFIRMA
    texto = carga.get("mesa", {}).get(a09_botao.REGISTRO, "")
    assert texto == a09_botao._PAINEL[0]
    assert texto.rstrip().endswith(a09_botao.CLIQUE_DE_NOVO)
    if nome in PERGUNTA_E_O_TITLE:
        dica = _title_publicado(nome)
        assert dica
        assert _sem_quebra(dica) in _sem_quebra(texto)
    assert janela.atos() == []
    assert armaveis["travou"] == []


def test_o_clique_2_limpa_o_painel_antes_de_agir(a09_botao, ctx_botao, janela):
    a09_botao.desligar(ctx_botao, _clique(a09_botao._rotulo_do_desenho(a09_botao.DESLIGAR)), None)
    a09_botao.desligar(ctx_botao, _clique(a09_botao.CONFIRMA), None)

    assert janela.atos() == ["stop"]
    assert a09_botao._PAINEL[0] is None
    assert a09_botao._no_painel(REPOUSO) == REPOUSO


def test_a_pergunta_vencida_sai_no_tique_seguinte(a09_botao, ctx_botao):
    carga = a09_botao.desligar(ctx_botao, _clique(a09_botao._rotulo_do_desenho(a09_botao.DESLIGAR)), None)
    pergunta = carga["mesa"][a09_botao.REGISTRO]
    assert a09_botao._no_painel(REPOUSO) == pergunta

    _vencer(a09_botao)

    assert a09_botao._no_painel(REPOUSO) == REPOUSO


def test_a_recusa_de_outro_botao_tira_a_pergunta_no_tique(a09_botao, ctx_botao, pin, monkeypatch):
    a09_botao.desligar(ctx_botao, _clique(a09_botao._rotulo_do_desenho(a09_botao.DESLIGAR)), None)
    def nao_gravou(_ligar):
        raise OSError(13, "Permissão negada")

    monkeypatch.setattr(a09_botao._bandeja, "bandeja_ligada", lambda: False)
    monkeypatch.setattr(a09_botao._bandeja, "escolher_a_bandeja", nao_gravou)
    with pytest.raises(RuntimeError):
        a09_botao.bandeja(ctx_botao, {}, None)

    assert a09_botao._armado_agora() == ""
    assert a09_botao._no_painel(REPOUSO) == REPOUSO


@pytest.fixture
def so_o_proton(a09_botao, monkeypatch):
    from hefesto_dualsense4unix.integrations import camadas_vulkan as cv
    from hefesto_dualsense4unix.integrations import cura_por_estrada as cpe

    monkeypatch.setattr(a09_botao._daemon, "medir_jogos_com_steam_input", lambda: [])
    monkeypatch.setattr(a09_botao, "_rodar_os_consertos", lambda jogos: {
        "ran": 0, "missing": 0, "steam_input": None, "steam_input_jogos": jogos})
    monkeypatch.setattr(cpe, "curar_todas_as_estradas", lambda **k: [])
    monkeypatch.setattr(cpe, "frase_das_estradas", lambda r: "")
    monkeypatch.setattr(cv, "gravar_camadas_da_steam_fora", lambda ligar: None)
    monkeypatch.setattr(cv, "frase_do_ato", lambda ligar: "")
    monkeypatch.setattr(a09_botao, "proton_fixado", lambda: False)
    return a09_botao


def test_o_proton_com_a_steam_aberta_nao_trava_e_diz_porque(so_o_proton, pin):
    pin["steam"] = True
    recibo = so_o_proton._reaplicar_as_correcoes()

    assert "A Steam está aberta" in recibo
    assert pin["travou"] == []


def test_o_proton_sem_o_pino_no_disco_diz_a_frase_dele(so_o_proton, pin):
    pin["pino"] = False
    recibo = so_o_proton._reaplicar_as_correcoes()

    assert so_o_proton._daemon.frase_sem_o_proton_pinado() in recibo
    assert pin["travou"] == []


def test_o_proton_no_duplo_clique_trava_todo_jogo(so_o_proton, pin):
    with contextlib.redirect_stderr(io.StringIO()):
        so_o_proton._reaplicar_as_correcoes()

    assert len(pin["travou"]) == 1
    assert pin["com"][0].get("todos") is True


def _sem_caminho() -> None:
    return None


def _levanta() -> None:
    raise FileNotFoundError("proton-pin.conf")


@pytest.mark.parametrize("como", ["arquivo-ausente", "sem-caminho", "levanta"])
def test_o_proton_sem_o_conf_recusa_em_vez_de_rebentar(so_o_proton, pin, tmp_path, como):
    pin["conf"] = {"arquivo-ausente": lambda: tmp_path / "nao-existe.conf",
                   "sem-caminho": _sem_caminho, "levanta": _levanta}[como]

    recibo = so_o_proton._reaplicar_as_correcoes()

    assert so_o_proton._daemon.frase_sem_o_proton_pinado() in recibo
    assert pin["travou"] == []


def test_os_consertos_so_rodam_o_vigia_da_steam(a09_botao, monkeypatch):
    import subprocess

    rodou: list[list[str]] = []

    class Proc:
        returncode = 0
        stdout = "[steam-input] resultado=aplicado\n"
        stderr = ""

    def run(args, **_k):
        rodou.append([pathlib.Path(args[1]).name, *args[2:]])
        return Proc()

    monkeypatch.setattr(subprocess, "run", run)
    a09_botao._rodar_os_consertos([])

    assert rodou == [["disable_steam_input.sh", "--apply-quiet"]]


@pytest.mark.parametrize("publicado", [True, False], ids=["publicado", "mockup"])
def test_o_ver_os_plugins_nao_esta_em_pagina_nenhuma(a09_botao, publicado):
    import onde

    corpo = onde.pagina(PAGINA_botao, publicado=publicado).read_text(encoding="utf-8")
    assert 'data-gesto="ver-plugins"' not in corpo
    assert "Ver os plugins" not in corpo
    assert a09_botao.BOTOES_CINZAS == ("reiniciar",)


ROTEIRO = (
    ("recusa", "atualizar"), ("recusa", "corrigir-modo"),
    ("arma", "parar-ou-retomar"), ("foto", "depois-a-pergunta-do-parar"),
    ("arma", "restaurar-de-fabrica"),
    ("vence", "restaurar-de-fabrica"), ("foto", "depois-a-pergunta-vencida"),
    ("rearma", "restaurar-de-fabrica"),
    ("steam", "aberta"), ("duplo", "correcoes-automaticas"), ("steam", "fechada"),
    ("foto", "depois-o-recibo-do-duplo-clique"),
)


PASSO_MS = 50


TETO_S = 10.0


TETO_DO_ROTEIRO_S = 180.0


TRECHO = 40


VIGIAR_E_CLICAR = r"""
(function(sel, marco){
  const b = document.querySelector(sel);
  if(!b) return 'NAO ACHEI ' + sel;
  window.__reguaTrilhas = window.__reguaTrilhas || {};
  const trilha = window.__reguaTrilhas[marco] = [];
  let visto = null;
  function anotar(){
    const el = document.querySelector(sel);
    const assinatura = el
      ? el.className + '|' + (el.getAttribute('data-hef-voo') || '') : '';
    if(assinatura === visto) return;
    visto = assinatura;
    trilha.push({t: performance.now(), classes: el ? el.className : '',
                 voo: el ? (el.getAttribute('data-hef-voo') || '') : ''});
  }
  new MutationObserver(anotar).observe(document.documentElement,
    {subtree: true, childList: true, attributes: true});
  anotar();
  b.click();
  return 'cliquei';
})(%s, %s)
"""


DUPLO_CLIQUE = r"""
(function(sel){
  const b = document.querySelector(sel);
  if(!b) return 'NAO ACHEI ' + sel;
  b.click(); b.click();
  return 'cliquei duas vezes';
})(%s)
"""


LER_A_TRILHA = r"""
(function(marco){
  const t = (window.__reguaTrilhas || {})[marco];
  return JSON.stringify({agora: performance.now(), trilha: t === undefined ? null : t});
})(%s)
"""


LER_O_PAINEL = r"""
(function(g){
  const p = document.querySelector('[data-campo="registro-texto"]');
  const b = document.querySelector('[data-gesto="' + g + '"]');
  return JSON.stringify({painel: p ? (p.textContent || '').trim() : null,
                         rotulo: b ? (b.textContent || '').trim() : null});
})(%s)
"""


LER_A_TELA = r"""
(function(frase){
  const em = function(atr){
    return Array.prototype.filter.call(document.querySelectorAll('[' + atr + ']'),
      function(e){ return (e.getAttribute(atr) || '').indexOf(frase) >= 0; }).length;
  };
  const visivel = document.body ? (document.body.innerText || '') : '';
  return JSON.stringify({
    recados: document.querySelectorAll('.hef-recado').length,
    visivel: visivel.indexOf(frase) >= 0,
    dica: em('data-hef-dica'),
    title: em('title'),
  });
})(%s)
"""


def _pousou(trilha: list[dict]) -> dict | None:
    voou = False
    for foto in trilha:
        if foto.get("voo"):
            voou = True
        elif voou:
            return foto
    return None


def _acesas(trilha: list[dict]) -> list[dict]:
    return [foto for foto in trilha
            if {"hef-deu-certo", "hef-recusou"} & set(str(foto["classes"]).split())]


@pytest.fixture(scope="module")
def na_tela(tmp_path_factory) -> dict:
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")

    import argparse
    import time as _time

    import hefesto_vivo as hv
    from hefesto_dualsense4unix.app.actions import footer_actions
    from hefesto_dualsense4unix.integrations import camadas_vulkan as cv
    from hefesto_dualsense4unix.integrations import cura_por_estrada as cpe
    from hefesto_dualsense4unix.integrations import proton_pin
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    a9 = sys.modules[hv.pacotes.gesto_da_pagina(PAGINA_botao, "atualizar").__module__]

    berco = tmp_path_factory.mktemp("sistema-botoes")
    conf = berco / "proton-pin.conf"
    conf.write_text("# conf de prova\n", encoding="utf-8")
    asset = berco / "personalizado.json"
    asset.write_text("{}", encoding="utf-8")
    steam = {"aberta": False, "janela": "nao_fechou"}
    travou: list[object] = []
    fechou: list[object] = []
    guardou: list[bool] = []
    reaplicou: list[str] = []
    leitura = a9._tela.Leitura(
        status="online_systemd", autostart=True, state={"paused": False},
        achados=None, deteccao=None, ambiente=None, perfil=None)

    def janela_da_steam(fn: object, *_a: object, **_k: object) -> tuple[str, None]:
        fechou.append(fn)
        return (steam["janela"], None)

    dubles: dict[tuple[Any, str], Any] = {
        (proton_pin, "default_pin_conf_path"): lambda: conf,
        (proton_pin, "pino_instalado_nesta_maquina"): lambda: True,
        (proton_pin, "steam_running"): lambda: steam["aberta"],
        (proton_pin, "lock_proton_for_all_games"): lambda *a, **k: travou.append(a) or {},
        (slo, "with_steam_closed"): janela_da_steam,
        (footer_actions, "_meu_perfil_asset"): lambda: asset,
        (a9._daemon, "medir_jogos_com_steam_input"): lambda: [],
        (a9, "_guardar_o_interruptor"): guardou.append,
        (a9._vigia, "interruptor_ligado"): lambda *a, **k: True,
        (a9._vigia, "garantir"): lambda *a, **k: "escrito",
        (a9, "_rodar_os_consertos"): lambda jogos: reaplicou.append("consertos") or {
            "ran": 1, "missing": 0, "steam_input": None, "steam_input_jogos": jogos},
        (cpe, "curar_todas_as_estradas"): lambda **k: reaplicou.append("estradas") or [],
        (cv, "gravar_camadas_da_steam_fora"): lambda fora, *a, **k: reaplicou.append(
            f"vulkan={fora}"),
        (a9, "_leitura"): lambda _ctx: leitura,
        (hv.mesa_viva, "estado_do_daemon"): lambda *a, **k: {
            "active_profile": "regua", "paused": False, "controllers": []},
        (hv.ponte, "chamar"): lambda *a, **k: False,
        (hv.ponte, "chamar_detalhado"): lambda *a, **k: (False, None),
    }
    velhos = {chave: getattr(*chave) for chave in dubles}
    pacote_velho = hv.pacotes.PACOTES.get(PAGINA_botao)
    for (dono, nome), valor in dubles.items():
        setattr(dono, nome, valor)
    servico_de_mentira.instalar(JanelaDoBotao())
    _limpar(a9)
    hv.pacotes.PACOTES[PAGINA_botao] = lambda _ctx: {
        a9.REGISTRO: a9._no_painel(REPOUSO), "blocos": a9.blocos_dos_botoes(True)}

    args = argparse.Namespace(
        oculta=True, segundos=0.0, passear=False, parada=900, foto="",
        abre=PAGINA_botao, prova_no_aparelho=False, entre=2500, espera=1200,
        incluir_perigosos=False, prova_clique="", sem_cor=True,
        prova_de_mockup=False, voltas_por_aba=8, teto_de_mockup=-1,
        sem_cravado=False, sem_selo=False,
    )
    piloto = hv.Piloto(args)
    faltou: dict[str, str] = {}
    fora: dict[str, Any] = {"faltou": faltou, "travou": travou, "fechou": fechou,
                            "guardou": guardou, "reaplicou": reaplicou,
                            "clique_de_novo": a9.CLIQUE_DE_NOVO}
    diario = io.StringIO()
    no_ar = {"sim": True}
    passos = list(ROTEIRO)
    fotos = os.environ.get("SISTEMA_BOTOES_FOTOS", "")

    def js(valor: object) -> str:
        return json.dumps(valor)

    def esperar(marco: str, pergunta: str, achar, depois, o_que: str) -> None:
        comeco = _time.monotonic()

        def perguntar() -> bool:
            if no_ar["sim"]:
                piloto.ponte.perguntar(pergunta, respondeu)
            return False

        def respondeu(valor, erro) -> None:
            if not no_ar["sim"]:
                return
            lido = None
            if erro is None and valor is not None:
                try:
                    lido = json.loads(str(valor))
                except ValueError:
                    lido = None
            achado = None if lido is None else achar(lido)
            if achado is not None:
                fora[marco] = achado
                depois()
            elif _time.monotonic() - comeco >= TETO_S:
                visto = f"ERRO {erro}" if erro is not None else repr(lido)
                faltou[marco] = (f"{o_que} — não chegou em {TETO_S:.0f} s; a "
                                 f"última leitura foi …{visto[-400:]}")
                depois()
            else:
                GLib.timeout_add(PASSO_MS, perguntar)

        perguntar()

    def clicar(gesto_: str, marco: str) -> None:
        piloto.ponte.perguntar(
            VIGIAR_E_CLICAR % (js(f'[data-gesto="{gesto_}"]'), js(marco)),
            lambda v, e: fora.__setitem__(f"{marco}:clique", str(v)))

    def proximo() -> None:
        if not passos:
            fora["diario"] = diario.getvalue()
            Gtk.main_quit()
            return
        tipo, alvo = passos.pop(0)
        if tipo == "steam":
            steam["aberta"] = alvo == "aberta"
            proximo()
        elif tipo == "foto":
            if fotos:
                piloto.tela.fotografar(str(pathlib.Path(fotos) / f"{alvo}.png"))
            proximo()
        elif tipo == "janela":
            steam["janela"] = alvo
            proximo()
        elif tipo == "recusa":
            recusa(alvo)
        elif tipo == "recibo":
            recusa(alvo, recibo=True)
        elif tipo in ("arma", "rearma"):
            arma(alvo, f"{tipo}:{alvo}")
        elif tipo == "duplo":
            duplo(alvo)
        else:
            vence(alvo)

    def recusa(gesto_: str, recibo: bool = False) -> None:
        marco = f"{'recibo' if recibo else 'recusa'}:{gesto_}"

        def assentou_a_recusa(lido: dict) -> dict | None:
            trilha = lido.get("trilha")
            if not isinstance(trilha, list):
                return None
            pouso = _pousou(trilha)
            if pouso is None:
                return None
            if lido["agora"] - pouso["t"] < hv.MS_DA_PISCADA + 300:
                return None
            return {"pouso": pouso, "trilha": trilha}

        def ler_a_tela() -> None:
            desfecho = list(piloto.desfechos.get(f"{PAGINA_botao}:{gesto_}", ()))
            fora[f"{marco}:desfecho"] = desfecho
            frase = str(desfecho[1]).split(": ", 1)[-1] if len(desfecho) == 2 else ""
            fora[f"{marco}:frase"] = frase
            if recibo:
                esperar(f"{marco}:painel", LER_O_PAINEL % js(gesto_),
                        lambda lido: lido if "Steam fica" in (lido.get("painel") or "")
                        else None, proximo, "o painel dizer o recibo do jogo aberto")
                return
            esperar(f"{marco}:tela", LER_A_TELA % js(frase[:TRECHO] or "sem frase de recusa"),
                    lambda lido: lido, proximo, f"a leitura da tela depois do {gesto_}")

        def agora_clica() -> None:
            clicar(gesto_, marco)
            esperar(marco, LER_A_TRILHA % js(marco), assentou_a_recusa, ler_a_tela,
                    f"o {gesto_} pousar e a piscada passar")

        if a9._armado_agora() == gesto_:
            esperar(f"{marco}:armado", LER_O_PAINEL % js(gesto_),
                    lambda lido: lido if lido.get("rotulo") == a9.CONFIRMA else None,
                    agora_clica, f"o {gesto_} vestir «Confirma?»")
        else:
            agora_clica()

    def arma(gesto_: str, marco: str) -> None:
        def pousou_e_passou(lido: dict) -> dict | None:
            trilha = lido.get("trilha")
            if not isinstance(trilha, list):
                return None
            pouso = _pousou(trilha)
            if pouso is None or lido["agora"] - pouso["t"] < hv.MS_DA_PISCADA + 300:
                return None
            return {"pouso": pouso, "trilha": trilha}

        def ler_o_painel() -> None:
            fora[f"{marco}:desfecho"] = list(
                piloto.desfechos.get(f"{PAGINA_botao}:{gesto_}", ()))
            esperar(f"{marco}:painel", LER_O_PAINEL % js(gesto_),
                    lambda lido: lido if lido.get("rotulo") == a9.CONFIRMA else None,
                    proximo, f"o {gesto_} vestir «Confirma?»")

        clicar(gesto_, marco)
        esperar(marco, LER_A_TRILHA % js(marco), pousou_e_passou, ler_o_painel,
                f"o {gesto_} pousar e o prazo da piscada passar")

    def duplo(gesto_: str) -> None:
        marco = f"duplo:{gesto_}"
        piloto.ponte.perguntar(
            DUPLO_CLIQUE % js(f'[data-gesto="{gesto_}"]'),
            lambda v, e: fora.__setitem__(f"{marco}:clique", str(v)))
        esperar(f"{marco}:painel", LER_O_PAINEL % js(gesto_),
                lambda lido: lido if "Steam está aberta" in (lido.get("painel") or "")
                else None, proximo, "o painel dizer o recibo do duplo clique")

    def vence(gesto_: str) -> None:
        a9._ARMADO["ate"] = 0.0
        desenho = a9._rotulo_do_desenho(gesto_)
        esperar(f"vence:{gesto_}", LER_O_PAINEL % js(gesto_),
                lambda lido: lido if (lido.get("painel") == REPOUSO
                                      and lido.get("rotulo") == desenho) else None,
                proximo, "o tique tirar a pergunta vencida e repor o rótulo")

    def comecar() -> bool:
        if not (piloto.pagina == PAGINA_botao and piloto.pronto):
            return True
        esperar("repouso", LER_O_PAINEL % js("desligar"),
                lambda lido: lido if lido.get("painel") == REPOUSO else None,
                em_repouso, "o painel em repouso")
        return False

    def em_repouso() -> None:
        if fotos:
            piloto.tela.fotografar(str(pathlib.Path(fotos) / "depois-repouso.png"))
        proximo()

    GLib.timeout_add(300, lambda: piloto._ir(PAGINA_botao) and False)
    GLib.timeout_add(600, comecar)
    guarda = GLib.timeout_add(int(TETO_DO_ROTEIRO_S * 1000), Gtk.main_quit)
    try:
        limite = _time.monotonic() + TETO_DO_ROTEIRO_S
        with contextlib.redirect_stderr(diario):
            while "diario" not in fora and _time.monotonic() < limite:
                Gtk.main()
    finally:
        no_ar["sim"] = False
        GLib.source_remove(guarda)
        piloto.pronto = False
        piloto.tela.janela.destroy()
        for (dono, nome), valor in velhos.items():
            setattr(dono, nome, valor)
        if pacote_velho is None:
            hv.pacotes.PACOTES.pop(PAGINA_botao, None)
        else:
            hv.pacotes.PACOTES[PAGINA_botao] = pacote_velho
        _limpar(a9)
        servico_de_mentira.desinstalar()
    assert "diario" in fora
    return fora


def _marco(medido: dict, marco: str) -> Any:
    falta = medido["faltou"].get(marco)
    assert falta is None
    assert marco in medido
    return medido[marco]


@pytest.mark.parametrize("gesto_", RECUSAS)
def test_na_tela_a_recusa_veste_o_botao_e_nao_escreve(na_tela: dict, gesto_: str) -> None:
    marco = f"recusa:{gesto_}"
    assert na_tela.get(f"{marco}:clique") == "cliquei"
    desfecho = _marco(na_tela, f"{marco}:desfecho")
    assert desfecho and desfecho[0] == "recusou dizendo"

    classes = str(_marco(na_tela, marco)["pouso"]["classes"]).split()
    assert "hef-recusou" in classes and "hef-deu-certo" not in classes

    tela = _marco(na_tela, f"{marco}:tela")
    assert tela == {"recados": 0, "visivel": False, "dica": 0, "title": 0}

    prefixo = f"[gesto falhou] {PAGINA_botao} · {gesto_}: "
    assert any(linha.startswith(prefixo)
               for linha in str(na_tela["diario"]).splitlines())


def test_na_tela_nenhum_clique_fixou_o_proton_nem_fechou_a_steam(na_tela: dict) -> None:
    _marco(na_tela, "rearma:restaurar-de-fabrica")
    _marco(na_tela, "duplo:correcoes-automaticas:painel")
    assert na_tela["travou"] == []
    assert na_tela["fechou"] == []


def test_na_tela_o_duplo_clique_das_correcoes_reaplica_e_deixa_o_recibo(na_tela: dict) -> None:
    marco = "duplo:correcoes-automaticas"
    assert na_tela.get(f"{marco}:clique") == "cliquei duas vezes"
    painel = str(_marco(na_tela, f"{marco}:painel")["painel"])
    assert "A Steam está aberta" in painel
    assert na_tela["guardou"] == [False, True]
    assert na_tela["reaplicou"] == ["consertos", "estradas", "vulkan=True"]


@pytest.mark.parametrize("marco", [f"arma:{g}" for g in ARMAM]
                         + ["rearma:restaurar-de-fabrica"])
def test_na_tela_o_clique_que_arma_nao_pisca_e_pergunta(na_tela: dict, marco: str) -> None:
    gesto_ = marco.split(":", 1)[1]
    assert na_tela.get(f"{marco}:clique") == "cliquei"
    assert _marco(na_tela, f"{marco}:desfecho") == ["aplicou", ""]
    armou = _marco(na_tela, marco)
    assert _acesas(armou["trilha"]) == []

    painel = str(_marco(na_tela, f"{marco}:painel")["painel"])
    assert na_tela["clique_de_novo"] in painel
    if gesto_ in PERGUNTA_E_O_TITLE:
        assert _sem_quebra(_title_publicado(gesto_)) in _sem_quebra(painel)


def test_na_tela_a_pergunta_vencida_sai_no_tique(na_tela: dict) -> None:
    lido = _marco(na_tela, "vence:restaurar-de-fabrica")
    assert lido["painel"] == REPOUSO


O_SELETOR_ESPERA_SEM_PRAZO = "D-2012-O-SELETOR-DE-ARQUIVO-ESPERA-A-ESCOLHA-SEM-PRAZO"


def test_o_seletor_de_arquivo_abre_no_fio_da_janela(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("gi", reason="o piloto importa o GTK")
    import types

    import hefesto_vivo as hv

    principal = threading.main_thread()
    fios: list[tuple[str, threading.Thread]] = []

    class DialogoDeMentira:
        def __init__(self, **_: Any) -> None:
            fios.append(("criou", threading.current_thread()))

        def add_buttons(self, *_: Any) -> None:
            fios.append(("botoes", threading.current_thread()))

        def run(self) -> Any:
            fios.append(("run", threading.current_thread()))
            return hv.Gtk.ResponseType.ACCEPT

        def get_filename(self) -> str:
            return "/lar/receita.json"

        def destroy(self) -> None:
            fios.append(("destroy", threading.current_thread()))

    monkeypatch.setattr(hv, "Gtk", types.SimpleNamespace(
        FileChooserDialog=DialogoDeMentira, FileChooserAction=hv.Gtk.FileChooserAction,
        ResponseType=hv.Gtk.ResponseType, FileFilter=hv.Gtk.FileFilter))
    piloto = hv.Piloto.__new__(hv.Piloto)
    piloto.args = types.SimpleNamespace(oculta=False)
    piloto.tela = types.SimpleNamespace(janela=None)

    respostas: list[str | None] = []
    trabalho = threading.Thread(target=lambda: respostas.append(
        piloto._escolher_arquivo("Escolha a receita")), daemon=True)
    trabalho.start()
    trabalho.join(timeout=0.5)
    esperou = trabalho.is_alive() and respostas == [] and fios == []
    antes = [(nome, fio.name) for nome, fio in fios]
    contexto = hv.GLib.MainContext.default()
    prazo = time.monotonic() + 5
    while trabalho.is_alive() and time.monotonic() < prazo:
        contexto.iteration(False)
        time.sleep(0.005)
    trabalho.join(timeout=1)
    for _ in range(50):
        if not contexto.pending():
            break
        contexto.iteration(False)

    assert esperou, (O_SELETOR_ESPERA_SEM_PRAZO, antes)
    assert respostas == ["/lar/receita.json"]
    assert [nome for nome, _ in fios] == ["criou", "botoes", "run", "destroy"]
    assert all(fio is principal for _, fio in fios), [(n, f.name) for n, f in fios]

    fios.clear()
    assert piloto._salvar_arquivo("Onde guardar o perfil") == "/lar/receita.json"
    assert all(fio is principal for _, fio in fios) and fios

    fios.clear()
    piloto.args.oculta = True
    respostas.clear()
    trabalho = threading.Thread(target=lambda: respostas.append(
        piloto._escolher_arquivo("Escolha a receita")), daemon=True)
    trabalho.start()
    trabalho.join(timeout=5)
    assert respostas == [None] and fios == []
