from __future__ import annotations

import io
import os
import socket
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa o `interface.hefesto_vivo` e a bandeja, que carregam o GTK")

from hefesto_dualsense4unix.app import ipc_bridge, tray
from hefesto_dualsense4unix.app.actions import atualizador as at
from hefesto_dualsense4unix.app.actions import home_actions as ha
from hefesto_dualsense4unix.app.actions import recarga_do_install as recarga
from hefesto_dualsense4unix.app.actions import versao_ao_abrir as va
from hefesto_dualsense4unix.app.arranque import de_outro_confinamento
from hefesto_dualsense4unix.core import ativacao_de_botao as ab
from hefesto_dualsense4unix.core import escritor_cru as ec
from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.integrations import cor_do_plastico as cp
from hefesto_dualsense4unix.integrations import desktop_notifications as dn
from hefesto_dualsense4unix.integrations import mapa_das_portas, tela_do_jogo
from hefesto_dualsense4unix.integrations import proton_pin as pp
from hefesto_dualsense4unix.integrations import registro_da_instalacao as rdi
from hefesto_dualsense4unix.integrations.censo_do_barramento import Aparelho, Barramento, Censo
from hefesto_dualsense4unix.interface import abrir, gerar, mesa_viva
from hefesto_dualsense4unix.interface import controle_vivo as cv
from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.interface import frases_banidas
from hefesto_dualsense4unix.interface import hefesto_vivo as hv
from hefesto_dualsense4unix.interface import regua_do_mockup as regua
from hefesto_dualsense4unix.interface.pacotes import a05_vibracao as a05
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from hefesto_dualsense4unix.interface.pacotes import a09_sistema as a09
from hefesto_dualsense4unix.interface.pacotes import em_fundo
from hefesto_dualsense4unix.interface.pacotes import nome_do_jogador as nj
from hefesto_dualsense4unix.interface.pacotes import primeiros_passos as passos
from hefesto_dualsense4unix.mods import porta as modulo_da_porta
from hefesto_dualsense4unix.utils import maquina
from hefesto_dualsense4unix.utils.maquina import FaceDeclarada, MapaDaMesa, PortaDeclarada

TRANSPORTES = ("usb", "bt")
JOGADORES = (1, 2, 3, 4)
MODOS = (modos.NO_SERVICO_DUALSENSE, modos.NO_SERVICO_XBOX, modos.NO_SERVICO_NAVEGACAO)
HOSTIL = 'x"><img src=x onerror=alert(1)>'


class _PonteQueAnota:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple[Any, ...]]] = []

    def rumble_stop(self, uniq: str | None = None) -> bool:
        self.chamadas.append(("rumble_stop", (uniq,)))
        return True

    def rumble_passthrough(self, enabled: bool = True, uniq: str | None = None) -> bool:
        self.chamadas.append(("rumble_passthrough", (enabled, uniq)))
        return True

    def haptica_testar(self, uniq: str, ligado: bool) -> tuple[bool, dict[str, Any] | None]:
        self.chamadas.append(("haptica_testar", (uniq, ligado)))
        return True, {"status": "ok"}


class _DaemonQueCai:
    def __init__(self, pasta: Path) -> None:
        self.caminho = str(pasta / "s")
        self.aceitas = 0
        self._srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._srv.bind(self.caminho)
        self._srv.listen(4)
        threading.Thread(target=self._aceitar, daemon=True).start()

    def _aceitar(self) -> None:
        import json

        while True:
            try:
                conn, _ = self._srv.accept()
            except OSError:
                return
            self.aceitas += 1
            with conn, conn.makefile("rb") as arq:
                linha = arq.readline()
                if linha:
                    pedido = json.loads(linha)
                    conn.sendall((json.dumps({"jsonrpc": "2.0", "id": pedido["id"],
                                              "result": {"ok": 1}}) + "\n").encode())

    def desligar(self) -> None:
        self._srv.close()


def _no_sysfs(pasta: Path, **arquivos: str) -> None:
    pasta.mkdir(parents=True)
    for nome, valor in arquivos.items():
        (pasta / nome).write_text(valor)


def test_o_leitor_da_tela_fecha_a_tag_no_sinal_certo() -> None:
    clique = '<a href="#" onclick="if (history.length > 1) {history.back()}">Cancelar</a>'
    assert frases_banidas.texto_visivel(clique).split() == ["Cancelar"]
    assert frases_banidas.texto_visivel("<a data-x='a > b' href=\"#\">Guardar</a>").split() == [
        "Guardar"]


def test_o_jogo_dispensado_cala_o_aviso_do_wrapper(monkeypatch: pytest.MonkeyPatch) -> None:
    sem_wrapper = {"gamepad_emulation": {"wrapper_used": False},
                   "window_detect_current_class": "steam_app_9921738"}
    monkeypatch.setattr(ha, "o_usuario_ja_respondeu_sobre", lambda _a: False)
    assert ha.aviso_do_wrapper(sem_wrapper) == ha.WRAPPER_MISSING_TEXT
    monkeypatch.setattr(ha, "o_usuario_ja_respondeu_sobre", lambda _a: True)
    assert ha.aviso_do_wrapper(sem_wrapper) is None


@pytest.mark.parametrize("flavor", ["xbox", "dualsense"])
def test_o_aparelho_uhid_e_um_dualsense_vivo_em_todo_modo(flavor: str) -> None:
    estado = {"gamepad_emulation": {"enabled": True, "flavor": flavor, "backend": "uhid"}}
    assert ha.mascara_viva(estado) == "dualsense"
    assert ha.mascara_do_aparelho(estado) == "dualsense"


def test_o_selo_do_pintor_casa_com_o_proprio_elemento() -> None:
    cravados = regua._campos_cravados(
        '<div data-controle="p1">'
        '<b data-campo="degrau" data-hef-alvo="classe" data-hef-quando="a">A</b>'
        '<b data-campo="degrau" data-hef-alvo="classe" data-hef-quando="b">B</b>'
        '</div><span data-campo="solto">x</span>')
    vivos = [("degrau", "p1", "classe", "", True), ("degrau", "p1", "classe", "", False),
             ("solto", "", "texto", "x", False)]
    assert regua._selos_alinhados(cravados, vivos) == [True, False, False]
    assert regua._selos_alinhados(cravados, [vivos[1], vivos[0], vivos[2]]) == [
        False, True, False]


def test_a_regua_le_o_vazio_como_travessao_e_o_atributo_vazio_como_vazio() -> None:
    assert regua._como_a_tela_escreveria("") == regua.TRAVESSAO
    assert regua._como_a_tela_escreveria(None) == regua.TRAVESSAO
    campo = regua._Campo(chave="desenho", dono="p1", alvo="atributo", valor="")
    assert regua._declarado_neste_elemento(campo, regua.TRAVESSAO) == ""


def test_a_montagem_da_aba_que_ficou_para_tras_nao_avisa() -> None:
    avisou, soltar = threading.Event(), threading.Event()
    montagem = em_fundo.Montagem(avisar=avisou.set)
    montagem.pedir("09-sistema.html", lambda: soltar.wait(5) and {"valor": 1})
    montagem.pedir("10-perfis.html", lambda: None)
    soltar.set()
    assert not avisou.wait(0.3)


def test_so_as_tres_copias_mais_novas_da_configuracao_ficam() -> None:
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir, state_dir

    config_dir().mkdir(parents=True, exist_ok=True)
    (config_dir() / "gui_preferences.json").write_text("{}")
    feitas = [va.guardar_a_configuracao(f"{n:040x}") for n in range(5)]
    assert all(f is not None for f in feitas)
    pasta = state_dir() / va.PASTA_DAS_COPIAS
    ficaram = sorted(p.name for p in pasta.iterdir())
    assert len(ficaram) == va.COPIAS_GUARDADAS == 3
    assert ficaram == sorted(f.name for f in feitas if f)[-3:]
    assert (pasta / ficaram[-1] / "gui_preferences.json").read_text() == "{}"


def test_cada_marco_da_abertura_se_anota_uma_vez() -> None:
    piloto = SimpleNamespace(_abertura={})
    hv._marcar_a_abertura(piloto, "estado")
    primeiro = piloto._abertura["estado"]
    hv._marcar_a_abertura(piloto, "estado")
    hv._marcar_a_abertura(piloto, "")
    assert piloto._abertura == {"estado": primeiro}
    hv._marcar_a_abertura(SimpleNamespace(), "estado")


def test_o_servico_mudo_diz_que_demorou_e_o_parado_diz_desligado() -> None:
    ipc_bridge._O_DESFECHO_DO_FIO.estado = ipc_bridge.MUDO
    erro = ipc_bridge.erro_sem_resposta()
    assert isinstance(erro, ipc_bridge.ServicoDemorouError)
    assert str(erro) == ipc_bridge.FRASE_DO_SERVICO_QUE_DEMOROU
    outro: list[str] = []
    fio = threading.Thread(target=lambda: outro.append(ipc_bridge.desfecho_da_ultima_chamada()))
    fio.start()
    fio.join()
    assert outro == [ipc_bridge.ATENDEU]
    ipc_bridge._O_DESFECHO_DO_FIO.estado = ipc_bridge.PARADO
    assert str(ipc_bridge.erro_sem_resposta()) == ipc_bridge.FRASE_DO_SERVICO_PARADO
    ipc_bridge._O_DESFECHO_DO_FIO.estado = ipc_bridge.ATENDEU


def test_as_paginas_se_geram_quando_faltam_ou_quando_a_fonte_mudou(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    feitas: list[Path] = []
    monkeypatch.setattr(gerar, "gerar", feitas.append)
    for nome in gerar.PAGINAS.values():
        (tmp_path / nome).write_text("x")
    assert gerar.garantir(tmp_path, em_dia=True) is False
    os.utime(tmp_path / gerar.BASE, (1, 1))
    assert gerar.garantir(tmp_path) is False
    assert gerar.garantir(tmp_path, em_dia=True) is True
    assert feitas == [tmp_path]


def test_a_janela_da_troca_nasce_na_tela_e_na_aba_pedida(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bandeja = recarga.bandeja
    pasta = tmp_path / "bin"
    pasta.mkdir()
    (pasta / bandeja.LANCADOR_DO_PAINEL).write_text("#!/bin/sh\n")
    (pasta / bandeja.LANCADOR_DO_PAINEL).chmod(0o755)
    monkeypatch.setenv("PATH", str(pasta))
    abertas: list[tuple[list[str], dict[str, str]]] = []
    assert recarga.abrir_a_janela({"WAYLAND_DISPLAY": "w"}, "04-iluminacao.html",
                                  abrir=lambda argv, env, **_k: abertas.append((argv, env)))
    (argv, env), = abertas
    assert argv[1:] == ["--abre", "04-iluminacao.html"]
    assert env["HEFESTO_NA_TELA"] == "1" and env["WAYLAND_DISPLAY"] == "w"


def test_o_install_sem_janela_aberta_diz_e_nao_abre_nenhuma(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(recarga, "janelas_abertas", lambda: [])
    monkeypatch.setattr(recarga.bandeja, "bandejas_da_sessao", lambda: [])
    abertas: list[str] = []
    frases = recarga.recarregar(abrir=lambda _t, a: bool(abertas.append(a)),
                                subir_a_bandeja=lambda: False)
    assert frases == ["janela: nenhuma aberta", "ícone na bandeja: desligado pela escolha"]
    assert abertas == []


@pytest.mark.parametrize(("frase", "palavra"), [
    ("O texto ficaria ilegível: «--fg» sobre «--app-bg» dá 1,2.", "Ilegível"),
    ("O arquivo não foi gravado: Permissão negada.", "Não gravou"),
    ("O arquivo não foi apagado: Permissão negada.", "Não apagou"),
    ("O tema não troca cor nenhuma.", "Não ligou"),
])
def test_a_palavra_curta_da_recusa_diz_o_que_nao_aconteceu(frase: str, palavra: str) -> None:
    assert exp.recusa_curta(frase) == palavra
    assert f">{palavra}</span>" in exp.nota_curta(frase)


def test_os_descartados_chegam_com_o_rotulo_da_secao(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.app.actions.config import secao_mesa, secao_orcamento

    monkeypatch.setattr(ipc_bridge, "_safe_call", lambda *a, **k: (
        True, {"ok": True, "descartados": ["mesa", "orcamento"]}))
    assert ipc_bridge.machine_declare_detalhado({"mesa": {"linha_de_visada": "livre"}}) == (
        True, None, (secao_mesa.TITULO, secao_orcamento.TITULO))


@pytest.mark.parametrize("jogador", JOGADORES)
def test_o_nome_livre_se_escreve_como_texto_na_conexoes(jogador: int) -> None:
    c = {"nome": HOSTIL, "via": "USB", "jogador": jogador, "uniq": f"aa:bb:cc:00:00:0{jogador}"}
    for saida in (a08.rotulo_curto_do_controle(c), a08.rotulo_do_controle(c)):
        assert "<img" not in saida, saida


def test_a_extensao_que_o_servico_roda_e_do_produto(monkeypatch: pytest.MonkeyPatch) -> None:
    ambientes = {7: b"PATH=/usr/bin\0HEFESTO_MOD_ID=toque\0", 8: b"PATH=/usr/bin\0"}
    monkeypatch.setattr(ec, "_ler_do_proc", lambda pid, _nome: ambientes[pid])
    assert ec._e_extensao(7) is True and ec._e_extensao(8) is False


def test_fechar_a_janela_por_erro_devolve_o_controle_em_teste(
        monkeypatch: pytest.MonkeyPatch) -> None:
    a05.parar_o_teste()
    ponte = _PonteQueAnota()
    monkeypatch.setattr(hv, "ponte", ponte)
    a05._EM_TESTE.add("aa:bb:cc:00:00:01")
    try:
        with pytest.raises(RuntimeError), hv._o_processo_da_janela():
            raise RuntimeError("a janela caiu")
    finally:
        a05.parar_o_teste()
    assert ("rumble_passthrough", (True, "aa:bb:cc:00:00:01")) in ponte.chamadas


def test_o_canal_do_estado_reconecta_uma_vez_quando_o_daemon_reinicia(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pasta = Path(__import__("tempfile").mkdtemp(prefix="fio", dir="/tmp"))
    daemon = _DaemonQueCai(pasta)
    monkeypatch.setattr(mesa_viva, "socket_do_daemon", lambda: daemon.caminho)
    canal = mesa_viva.CanalDoEstado(timeout=1.0)
    try:
        assert canal.pedir("daemon.state_full") == {"ok": 1}
        assert canal.pedir("daemon.state_full") == {"ok": 1}
        assert daemon.aceitas == 2
    finally:
        canal.fechar()
        daemon.desligar()
        __import__("shutil").rmtree(pasta, ignore_errors=True)


def test_as_edicoes_do_ghost_e_do_astro_bot_se_reconhecem() -> None:
    for gravado in ("Ghost of Yōtei Limited Edition", "ghost of yotei limited edition"):
        achada = cp.cor_do_nome(gravado)
        assert achada is not None and achada.codigo == "Z7"
    cor = cp.cor_do_codigo("ZC")
    assert cor is not None and cor.nome == "Astro Bot Joyful Limited Edition"


def test_a_janela_so_avisa_quando_a_parada_muda() -> None:
    avisos: list[bool] = []
    vista = hv.AVistaDaJanela(mudou=lambda: avisos.append(vista.parada))
    vista.focou(True)
    vista.focou(True)
    vista.pagina(False)
    vista.pagina(True)
    vista.focou(False)
    assert avisos == [False, True]


def test_quem_oferece_o_exe_no_linux_nao_conta_como_nativo() -> None:
    lancamentos = {"0": {"executable": "Outro.exe", "config": {"oslist": "windows"}},
                   "1": {"executable": "Outro", "config": {"oslist": "linux"}},
                   "2": {"executable": "Comum"}}
    assert pp._executaveis_no_linux({"appinfo": {"config": {"launch": lancamentos}}}) == (
        "Outro", "Comum")


@pytest.mark.parametrize("jogador", JOGADORES)
def test_o_nome_gravado_na_maquina_vence_o_do_bluetooth(
        jogador: int, monkeypatch: pytest.MonkeyPatch) -> None:
    endereco = f"aa:bb:cc:00:00:0{jogador}"
    monkeypatch.setattr(nj, "_DA_MAQUINA", None)
    assert maquina.gravar_o_nome_do_controle(endereco, "Ana")
    antigo = SimpleNamespace(nome="Antigo", endereco=endereco.upper(), conectado=True,
                             icone="input-gaming", classe=None, modalias="")
    assert nj.nomes_dos_aparelhos((antigo,)) == {nj.mac(endereco): "Ana"}


def test_o_aviso_dito_uma_vez_nao_se_repete(monkeypatch: pytest.MonkeyPatch) -> None:
    from jeepney import MessageType
    from jeepney.io import blocking

    class _Conexao:
        def send_and_get_reply(self, _msg: Any, timeout: float = 0) -> Any:
            return SimpleNamespace(header=SimpleNamespace(
                message_type=MessageType.method_return), body=(1,))

        def close(self) -> None:
            pass

    monkeypatch.setenv(dn.AVISO_DE_VERDADE_NA_SUITE, "1")
    monkeypatch.setattr(blocking, "open_dbus_connection", lambda **_k: _Conexao())
    monkeypatch.setattr(dn.barramento_do_sistema, "sessao_de_pe", lambda *_a: True)
    dn.reset_once_cache()
    try:
        assert dn.notify("a", once_key="x") is True
        assert dn.notify("a", once_key="x") is False
    finally:
        dn.reset_once_cache()


def test_a_fila_nao_conta_a_bateria_do_controle_como_a_do_pc(tmp_path: Path) -> None:
    _no_sysfs(tmp_path / "ps-controller-battery-aa", scope="Device", type="Battery",
              status="Discharging", capacity="5")
    assert at.falta_energia(tmp_path) == ""
    _no_sysfs(tmp_path / "BAT0", type="Battery", status="Discharging", capacity="20")
    assert at.falta_energia(tmp_path) == "ligue na tomada: a bateria está em 20%"


def test_sem_display_nenhum_a_bandeja_pergunta(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tray, "Gdk", SimpleNamespace(
        Display=SimpleNamespace(get_default=lambda: None)))
    assert tray.AppTray._ha_tela_para_perguntar() is True


def _bandeja(**k: Any) -> tray.AppTray:
    return tray.AppTray(on_show_window=lambda: None, on_quit=lambda: None,
                        on_list_profiles=lambda: [], on_switch_profile=lambda _n: True, **k)


def test_a_bandeja_que_pinta_o_modo_nao_pede_a_troca() -> None:
    pedidos: list[Any] = []
    bandeja = _bandeja(on_set_modo=pedidos.append)
    bandeja._chamar_sem_cair = pedidos.append  # type: ignore[method-assign]
    bandeja._pintando_o_modo = True
    bandeja._ao_escolher_o_modo(SimpleNamespace(get_active=lambda: True), True)
    assert pedidos == []


def test_sem_resposta_do_dbus_a_bandeja_nao_avisa(monkeypatch: pytest.MonkeyPatch) -> None:
    avisos: list[str] = []
    monkeypatch.setattr(tray, "statusnotifierwatcher_available", lambda: None)
    monkeypatch.setattr(tray, "_bandeja_xembed_de_pe", lambda: False)
    monkeypatch.setattr(tray.AppTray, "_maybe_notify_tray_missing",
                        staticmethod(lambda: avisos.append("aviso")))
    bandeja = _bandeja(on_sem_hospedeiro=lambda: avisos.append("sem"))
    assert bandeja._probe_watcher_with_retries(tray._WATCHER_PROBE_RETRIES - 1) is False
    assert avisos == []


def test_a_escolha_da_tela_nao_conta_o_writeback(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for nome, estado in (("card0-HDMI-A-1", "disconnected"), ("card0-DP-2", "unknown"),
                         ("card0-eDP-1", "connected"), ("card0-Writeback-1", "unknown"),
                         ("card1-HDMI-A-1", "connected")):
        _no_sysfs(tmp_path / nome, status=estado)
    monkeypatch.setattr(tela_do_jogo, "RAIZ_DRM", tmp_path)
    assert tela_do_jogo.conectores() == {"DP-2": True, "HDMI-A-1": True, "eDP-1": True}


def test_os_perfis_do_disco_se_conferem_uma_vez_por_assinatura(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.profiles import sanidade

    perguntas: list[int] = []
    monkeypatch.setattr(sanidade, "verificar_perfis_do_disco", lambda: perguntas.append(1) or [])
    monkeypatch.setattr(a09, "_PERFIS", {})
    assert a09.linhas_dos_perfis() == [] and a09.linhas_dos_perfis() == []
    assert perguntas == [1]


def test_o_recorte_da_foto_nao_sai_da_pagina() -> None:
    r = hv.RESPIRO_DA_FOTO_PX
    assert hv.recorte_da_foto({"x0": 4, "y0": 0, "x1": 50, "y1": 10}, 1.0, 1212, 809) == (
        0, 0, 46 + 2 * r, 10 + 2 * r)


@pytest.mark.parametrize(("pedido", "forma"), [
    ("salvar", "gesto"), ("salvar@p2", "gesto@linha"), ("salvar@p2=1", "gesto@linha=valor")])
def test_a_prova_clique_diz_a_forma_do_endereco(pedido: str, forma: str) -> None:
    assert hv._forma_do_endereco(pedido) == forma


def test_a_linha_que_ja_tem_hora_nao_ganha_outra() -> None:
    disco = io.BytesIO()
    fila = abrir._FilaDoDiario(disco)
    try:
        fila.write(b"2026-11-06T19:48:34.123456 [info] x\nsem hora\n")
        assert fila.escoar(6.0)
        com, sem = disco.getvalue().decode().splitlines()
    finally:
        fila.close()
    assert com == "2026-11-06T19:48:34.123456 [info] x"
    assert sem.endswith(" sem hora") and sem[:4].isdigit()


def test_o_modulo_do_proprio_snap_nao_e_de_outro_confinamento(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SNAP", "/snap/hefesto/3")
    assert de_outro_confinamento("/snap/hefesto/3/lib/x.so") is False
    monkeypatch.delenv("SNAP")
    assert de_outro_confinamento("/snap/hefesto/3/lib/x.so") is True
    assert de_outro_confinamento("/usr/lib/x.so") is False


def test_a_velocidade_dita_so_vale_na_entrada_vazia(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mapa_das_portas, "serial_do_no", lambda _no: "")
    teclado = Aparelho(no="/sys/de-mentira/9-1", nome_do_kernel="9-1", vid="1111", pid="0001",
                       produto="Teclado de prova", especie="Teclado", classe="03",
                       subclasse="01", protocolo="01", velocidade_mbps=480.0)
    censo = Censo(aparelhos=(teclado,), barramentos=(
        Barramento(no="/sys/usb9", nome_do_kernel="usb9", velocidade_mbps=480.0),))
    mapa = MapaDaMesa(faces=[FaceDeclarada(nome="Frente", portas=["1", "2"])],
                      portas={"1": PortaDeclarada(caminho="9-1", usb=3),
                              "2": PortaDeclarada(usb=3)})
    ensaio = mapa_das_portas.mesa_do_motor(mapa, censo)
    usb = {e.n: e.usb for f in ensaio.mesa.faces for e in f.entradas}
    assert (usb["1"], usb["2"]) == (2, 3)


def test_os_primeiros_passos_voltam_so_no_boot_do_reinicio_pendente(tmp_path: Path) -> None:
    raiz = tmp_path / "raiz"
    (raiz / "etc/udev/rules.d").mkdir(parents=True)
    (raiz / rdi.REGRA_DO_CABO).write_text("x")
    (raiz / rdi.REGRA_DO_VIRTUAL).write_text("x")
    registro = rdi.montar(["/etc/sudoers.d/49-hefesto-bt-ponte: mover controle"],
                          ["o grupo hefesto"], [], "reiniciar", raiz=raiz)
    registro.boot = "boot-a"
    marca = passos.Marca(regras=registro.gravadas())
    assert passos.deve_abrir(registro, marca, "boot-a") is True
    assert passos.deve_abrir(registro, marca, "boot-b") is False


def test_o_desenho_acende_so_o_que_a_extensao_escreveu_no_controle_escolhido() -> None:
    estado = {"ligado": True, "limiar": 4, "ao_vivo": {
        "controles": [{"jogador": 1, "cor": "Starlight Blue"}, {"jogador": 2, "cor": "White"}],
        "escritas": [{"canal": "gatilho", "controle": 0, "ha_ms": 300},
                     {"canal": "luz", "controle": 1, "ha_ms": 200},
                     {"canal": "som", "controle": 0, "ha_ms": 1900}]}}
    assert cv.vivo_de(estado, None, [1, 3, 6]).acesos == frozenset({"gatilho"})
    assert cv.vivo_de(estado, 1, [1, 3, 6]).acesos == frozenset({"luz"})


@pytest.mark.parametrize(("ritmo", "tempos"), [
    ("gravado", [0.0, 0.2, 0.5]), ("rapido", [0.0, 0.1, 0.25]), ("devagar", [0.0, 0.4, 1.0])])
def test_o_botao_toca_a_sequencia_no_ritmo_e_com_intervalo_minimo(
        ritmo: str, tempos: list[float]) -> None:
    passos_ = [{"botao": "cross", "ms": 200}, {"botao": "circle", "ms": 300},
               {"botao": "square", "ms": 0}]
    tocada = ab.pronta_para_tocar({"passos": passos_, "ritmo": ritmo})
    assert [t for _b, t in tocada.passos] == pytest.approx(tempos)
    curta = ab.pronta_para_tocar({"passos": [{"botao": "cross", "ms": 1},
                                             {"botao": "circle", "ms": 0}]})
    assert curta.passos[1][1] == pytest.approx(ab.INTERVALO_MINIMO_S)


def test_o_reinicio_pronto_fica_gravado() -> None:
    andamento = at._Andamento([], {}, {})
    at._rodar_o_servico(andamento, lambda: True, lambda: True)
    assert at._ler_json(at._estado() / at.ARQUIVO_DO_ANDAMENTO)["reinicio"]["selo"] == at.PRONTA


def test_a_versao_se_compara_por_partes() -> None:
    assert at.ordem("5.9") < at.ordem("5.10")
    assert at.ordem("11-7") < at.ordem("11-12")
    assert at.Versoes("5.9", "5.10").tem_nova()
    assert not at.Versoes("5.10", "5.9").tem_nova()


def test_o_teto_do_mods_acao_cobre_o_prazo_da_resposta_lido_da_porta(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(modulo_da_porta, "PRAZO_DA_RESPOSTA_S", 3.0)
    assert ipc_bridge.teto("mods.acao") == 3.0 + ipc_bridge.FOLGA_DA_RESPOSTA_DA_EXTENSAO_S
    assert ipc_bridge.teto("mods.agora") == ipc_bridge.TETO_PADRAO_S
