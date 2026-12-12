#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import re
import sys
from typing import Any

import pytest
from tests.unit import servico_de_mentira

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
    assert a09.LINHAS_DO_STATUS == DO_STATUS, a09.LINHAS_DO_STATUS
    assert tuple(ids[:2]) == DO_STATUS, ids
    assert not set(ids[2:]) & set(DO_STATUS), ids
    todos = ids + re.findall(r'data-id="([^"]+)"', str(pac.get("exame-lista") or ""))
    assert len(todos) == len(set(todos)), todos
    pilulas = _pilulas(coluna)
    assert len(pilulas) >= 2, pilulas
    for glifo, palavra in pilulas:
        assert glifo.strip() and palavra.strip(), (
            f"a pílula {palavra!r} saiu sem glifo — quem não distingue verde de "
            "laranja perde a leitura do estado.")


@pytest.mark.parametrize(
    ("matriz", "esperado"),
    [("online_systemd", "online_systemd"), ("online_avulso", "online_avulso"),
     ("iniciando", "iniciando")])
def test_o_estado_do_servico_vem_da_matriz_de_tres_fontes(a09, matriz, esperado):
    servico_de_mentira.instalar(JanelaDeMentira(status=matriz))
    assert a09._status_do_daemon(ESTADO) == esperado, (
        f"a matriz respondeu {matriz!r} e a aba disse "
        f"{a09._status_do_daemon(ESTADO)!r} — os dois estados que a camada de "
        "tela sabe escrever e nunca recebe.")


def test_o_daemon_que_responde_nao_e_chamado_de_desligado(a09):
    servico_de_mentira.instalar(JanelaDeMentira(status="offline"))
    assert a09._status_do_daemon(ESTADO) == "online_avulso"
    assert a09._status_do_daemon(None) == "offline"


def test_o_exame_ganha_o_vigia_do_steam_input(a09, ctx, monkeypatch):
    monkeypatch.setattr(a09._daemon, "medir_guarda_do_steam_input",
                        lambda: ("WARN", "o vigia do Steam Input está morto"))
    frases = [f for _, f, *_tema in (a09._achados(ESTADO, pode_perguntar=False) or [])]
    assert "o vigia do Steam Input está morto" in frases, (
        f"o vigia do Steam Input não chegou ao exame — a lista tem {len(frases)} "
        "linhas e a janela antiga mostraria uma a mais.")


def test_o_prontuario_de_sete_segundos_nunca_roda_no_tique(a09, monkeypatch):
    from hefesto_dualsense4unix.integrations import prontuario_dos_jogos

    chamou: list[dict] = []

    def _censo(*args, **kw):
        chamou.append(kw)
        return None

    monkeypatch.setattr(prontuario_dos_jogos, "levantar_censo", _censo)
    a09._achados(ESTADO, pode_perguntar=False)
    assert not chamou, (
        "a varredura de 7 s foi disparada pela leitura SÍNCRONA da faixa lenta "
        "— a que roda dentro do laço do GTK.")

    a09._achados(ESTADO, pode_perguntar=True)
    for _ in range(200):
        if not a09._PRONTUARIO_EM_VOO[0]:
            break
        import time as _t

        _t.sleep(0.01)
    assert chamou, ("a releitura tem de perguntar — sem isso o prontuário nunca "
                    "chega ao exame e a linha some para sempre.")
    assert chamou[0].get("examinar") is False, (
        "a releitura voltou a varrer os executáveis de todo jogo instalado. "
        f"O pacote pediu o censo com {chamou[0]!r}, e o `examinar=True` é o que fez o "
        "tique da 09 custar 1.329 ms num teto de 100 — treze vezes o teto, com "
        "a mesa parada. Esta tela lê UM campo do censo, e ele não depende de "
        "ler executável nenhum (`prontuario_dos_jogos.py:429`).")


def test_a_primeira_leitura_e_sincrona_e_a_releitura_e_thread(a09, ctx):
    valor = a09._faixa_lenta(ESTADO)
    assert len(valor) == 5 and valor[0] is not None, (
        "a primeira leitura da faixa lenta chegou vazia — a primeira pintura "
        "escreveria travessão em cinco lugares e a tela piscaria de 'não sei' "
        "para o valor.")
    a09._LENTO["quando"] = 0.0
    a09._faixa_lenta(ESTADO)
    assert a09._LENTO_EM_VOO[0] or a09._LENTO["quando"] != 0.0, (
        "a releitura não saiu do laço do GTK.")


def test_decisao_2_o_nome_curto_na_tela_e_o_inteiro_na_dica(a09):
    vendo = {**ESTADO, "window_detect_seeing": True,
             "window_detect_current_class": "com.system76.CosmicTerm"}
    saida = a09._com_quem_esta_na_frente("Ligado", vendo)
    assert saida is not None
    assert ">CosmicTerm</span>" in saida, (
        f"a tela mostra o nome inteiro e a decisão pediu o CURTO: {saida!r}")
    assert 'title="com.system76.CosmicTerm"' in saida, (
        f"o nome INTEIRO tem de estar na dica: {saida!r}")

    assert a09._curto("Hefesto-Dualsense4Unix") == "Hefesto-Dualsense4Unix"


def test_o_nome_da_janela_so_aparece_com_o_detector_vendo(a09):
    cego = {**ESTADO, "window_detect_seeing": False,
            "window_detect_last_class": "Hefesto-Dualsense4Unix"}
    assert a09._quem_esta_na_frente(cego) == "", (
        "a linha nomeou uma janela com o detector CEGO — e o `last_class` não "
        "decai, então esse nome é de horas atrás.")
    assert a09._com_quem_esta_na_frente("Sem ver a janela agora", cego) is None


def test_decisao_10_o_serial_de_fabrica_aparece_inteiro(a09, ctx):
    texto = a09.pacote(ctx)[a09.REGISTRO]
    assert a09.ROTULO_DA_IDENTIDADE in texto
    assert SERIAL_DE_MENTIRA in texto, (
        "o serial saiu cortado, e a decisão pediu INTEIRO.")
    antes_do_diario = texto.split(a09.ROTULO_DO_DIARIO, 1)[0]
    assert SERIAL_DE_MENTIRA in antes_do_diario, texto
    assert a09.SEM_SERIAL_LIDO in texto, (
        "o controle do rádio não deu serial, e a linha dele tem de dizer isso "
        "em vez de mostrar um travessão que lê como defeito.")


def test_o_autostart_manda_enable_ou_disable_conforme_o_lido(a09, ctx, monkeypatch):
    import pacotes

    acao = pacotes.gesto_da_pagina("09-sistema.html", "autostart")
    assert acao is not None, (
        "`autostart` voltou a não ter dono — o clique cai em `[gesto sem dono]`, "
        "no stdout do processo.")

    janela = JanelaDeMentira()
    servico_de_mentira.instalar(janela)
    monkeypatch.setattr(a09, "_autostart", lambda: "enabled")
    acao(ctx, {}, None)
    assert janela.comandos == [["disable", a09._unidade()]], (
        f"com o autostart LIGADO o clique tem de desligar. Mandou: "
        f"{janela.comandos}")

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
    assert not janela.comandos, "recusou e mandou o comando assim mesmo."


def test_o_reiniciar_faz_reset_failed_antes(a09, ctx):
    janela = JanelaDeMentira()
    servico_de_mentira.instalar(janela)
    acao = __import__("pacotes").gesto_da_pagina("09-sistema.html", "reiniciar")
    acao(ctx, {}, None)
    assert janela.comandos == [["reset-failed", a09._unidade()],
                               ["restart", a09._unidade()]], (
        f"o restart foi sem `reset-failed`: {janela.comandos}")
    assert len(a09.reposicoes) == 1, (
        f"a reposição do lançador foi chamada {len(a09.reposicoes)} vez(es) no dublê")


def test_o_systemctl_que_falha_recusa_dizendo(a09, ctx):
    servico_de_mentira.instalar(JanelaDeMentira(rc=1))
    acao = __import__("pacotes").gesto_da_pagina("09-sistema.html", "reiniciar")
    with pytest.raises(RuntimeError) as erro:
        acao(ctx, {}, None)
    assert "Failed to enable unit." in str(erro.value)
    assert a09.reposicoes == [], "o restart falhou e o lançador foi reposto assim mesmo"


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
    assert not p.chamou, "recusou e mandou `daemon.resume` assim mesmo."

    import pacotes

    pausado = pacotes.Contexto(state={**ESTADO, "paused": True}, mesa=[],
                               conectados=list(ESTADO["controllers"]), estados={})
    a09._LENTO.clear()
    botao = pacotes.gesto_da_pagina("09-sistema.html", "parar-ou-retomar")
    carga = botao(pausado, {}, p)
    assert p.chamou == ["daemon.resume"], (
        "com a pausa ATIVA o botão do serviço tem de retomar — um clique, sem "
        "pergunta.")
    assert carga["blocos"]['[data-gesto="parar-ou-retomar"]'] != a09.CONFIRMA


def test_os_que_ficam_sem_motor_estao_declarados_com_a_razao(a09):
    import pacotes

    com_dono = {g for (pg, g) in pacotes.GESTOS if pg == a09.PAGINA}
    assert set(a09.SEM_MOTOR) <= set(a09.DESTRUTIVOS), (
        "há nome em `SEM_MOTOR` que não é um dos cinco destrutivos desta "
        f"página: {sorted(set(a09.SEM_MOTOR) - set(a09.DESTRUTIVOS))}")
    for nome, razao in a09.SEM_MOTOR.items():
        assert nome not in com_dono, (
            f"`{nome}` ganhou dono e continua declarado como sem motor. "
            "Se o ato saiu do handler da janela velha, tire-o desta lista.")
        assert len(razao) > 20, f"`{nome}` está declarado sem razão escrita."
    for nome in a09.DESTRUTIVOS:
        if nome not in a09.SEM_MOTOR:
            assert nome in com_dono, (
                f"`{nome}` saiu da declaração e continua sem dono — o botão "
                "voltou a ser morto e nenhuma lista o diz.")
    assert len(com_dono) >= a09.PISO_DA_ABA
