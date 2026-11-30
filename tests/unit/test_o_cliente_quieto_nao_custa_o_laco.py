"""O cliente quieto não custa o laço do serviço nem enche o diário.

A bandeja perguntava `profile.list` e `daemon.state_full` a cada 3 s com o menu fechado, e o
diário escrevia uma linha por volta lenta do laço. Agora a bandeja pergunta quando algo pode ter
mudado (as pastas de perfis, as marcas da sessão e o soquete do serviço, mais o menu que abre), e
o relógio de 60 s é só a rede de segurança. `laco_lento` e `ipc_lento` saem juntados por janela
de 60 s, com a contagem, a pior e a mediana.

MORDIDA: devolver `REDE_DA_BANDEJA_SEC = 3` reprova a régua da bandeja parada; tirar o
`laco_lento` da tabela do agregado reprova a régua das 200 voltas; olhar só o nome do arquivo
(sem a pasta vigiada que nasce) reprova a régua do soquete que nasce depois da bandeja; tirar a
escuta do item «Perfis» reprova a régua do menu de verdade.
"""
from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import structlog

from tests.conftest import exigir_gi_real

exigir_gi_real("o cliente quieto que não custa o laço")

from gi.repository import GLib as GLibDeVerdade

from hefesto_dualsense4unix.app import ipc_bridge
from hefesto_dualsense4unix.app import tray as mod
from hefesto_dualsense4unix.daemon.subsystems import vigia_do_laco as vl
from hefesto_dualsense4unix.utils import logging_config as lc
from hefesto_dualsense4unix.utils import xdg_paths


class _Relogio:
    """O GLib de mentira: os prazos andam quando o teste manda, e nenhum fio corre."""

    def __init__(self) -> None:
        self.agora = 0.0
        self.tarefas: list[list[Any]] = []

    def timeout_add_seconds(self, segundos: float, funcao: Any, *_a: Any) -> int:
        self.tarefas.append([self.agora + segundos, segundos, funcao])
        return len(self.tarefas)

    def timeout_add(self, ms: float, funcao: Any, *_a: Any) -> int:
        self.tarefas.append([self.agora + ms / 1000.0, None, funcao])
        return len(self.tarefas)

    def avancar(self, segundos: float) -> None:
        fim = self.agora + segundos
        while True:
            prontas = [t for t in self.tarefas if t[0] <= fim]
            if not prontas:
                break
            tarefa = min(prontas, key=lambda t: t[0])
            self.agora = tarefa[0]
            repetir = tarefa[2]()
            if repetir and tarefa[1] is not None:
                tarefa[0] = self.agora + tarefa[1]
            else:
                self.tarefas.remove(tarefa)
        self.agora = fim


class _Mesa:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        config = tmp_path / "config"
        runtime = tmp_path / "runtime"
        config.mkdir()
        runtime.mkdir()
        monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
        monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
        monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
        monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
        self.perfis = _pasta(xdg_paths.profiles_dir())
        self.config = _pasta(xdg_paths.config_dir())
        self.runtime = _pasta(xdg_paths.runtime_dir())
        self.relogio = _Relogio()
        monkeypatch.setattr(mod, "GLib", SimpleNamespace(
            timeout_add_seconds=self.relogio.timeout_add_seconds,
            timeout_add=self.relogio.timeout_add,
            Error=GLibDeVerdade.Error))

        def _direto(funcao: Any, ok: Any, falha: Any = None) -> None:
            try:
                resultado = funcao()
            except Exception as erro:
                if falha is not None:
                    falha(erro)
                return
            ok(resultado)

        monkeypatch.setattr(ipc_bridge, "run_in_thread", _direto)
        self.perguntas = {"profile.list": 0, "state_full": 0}
        self.bandeja = mod.AppTray(
            on_show_window=lambda: None,
            on_quit=lambda: None,
            on_list_profiles=self._listar,
            on_switch_profile=lambda _n: True,
            on_state=self._estado,
        )
        monkeypatch.setattr(mod.AppTray, "_render_profiles", lambda self, _p: None)
        monkeypatch.setattr(mod.AppTray, "_pintar_o_estado_dos_atos", lambda self, _s: None)

    def _listar(self) -> list[dict[str, Any]]:
        self.perguntas["profile.list"] += 1
        return []

    def _estado(self) -> dict[str, Any]:
        self.perguntas["state_full"] += 1
        return {}

    def total(self) -> int:
        return sum(self.perguntas.values())

    def bombear(self, quando_pronto: Any, prazo_s: float = 3.0) -> None:
        contexto = GLibDeVerdade.MainContext.default()
        limite = time.monotonic() + prazo_s
        while time.monotonic() < limite and not quando_pronto():
            contexto.iteration(False)
            time.sleep(0.01)

    def tocar(self, caminho: Path) -> None:
        caminho.write_text(str(time.monotonic()), encoding="utf-8")

    def esperar_a_conferencia(self) -> None:
        self.bombear(lambda: self.bandeja._conferencia_agendada)


def _pasta(caminho: Path) -> Path:
    caminho.mkdir(parents=True, exist_ok=True)
    return caminho


@pytest.fixture
def mesa(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    mesa = _Mesa(monkeypatch, tmp_path)
    yield mesa
    mesa.bandeja.stop()


def test_a_bandeja_parada_trinta_segundos_nao_pergunta_ao_servico(mesa: _Mesa) -> None:
    mesa.bandeja._armar_a_atualizacao()
    ao_armar = mesa.total()
    assert ao_armar == 2

    mesa.relogio.avancar(30.0)

    assert mesa.total() == ao_armar, mesa.perguntas


def test_a_rede_de_seguranca_pergunta_uma_vez_por_minuto(mesa: _Mesa) -> None:
    mesa.bandeja._armar_a_atualizacao()
    ao_armar = mesa.total()

    mesa.relogio.avancar(mod.REDE_DA_BANDEJA_SEC + 1)

    assert mesa.total() == ao_armar + 2, mesa.perguntas


def test_tocar_um_arquivo_de_perfil_pergunta_uma_vez(mesa: _Mesa) -> None:
    mesa.bandeja._armar_a_atualizacao()
    ao_armar = mesa.total()

    for volta in range(20):
        mesa.tocar(mesa.perfis / "novo.json")
        mesa.tocar(mesa.perfis / f"outro{volta}.json")
    mesa.esperar_a_conferencia()
    mesa.relogio.avancar(1.0)

    assert mesa.total() == ao_armar + 2, mesa.perguntas
    assert mesa.bandeja._conferencia_agendada is False


@pytest.mark.parametrize("pasta,nome", [
    ("config", "session.json"),
    ("config", "active_profile.txt"),
    ("config", "native_mode.flag"),
    ("runtime", "SOQUETE"),
])
def test_a_marca_da_sessao_e_o_soquete_tambem_acordam_a_bandeja(
    mesa: _Mesa, pasta: str, nome: str,
) -> None:
    nome = xdg_paths.ipc_socket_name() if nome == "SOQUETE" else nome
    mesa.bandeja._armar_a_atualizacao()
    ao_armar = mesa.total()

    mesa.tocar(getattr(mesa, pasta) / nome)
    mesa.esperar_a_conferencia()
    mesa.relogio.avancar(1.0)

    assert mesa.total() == ao_armar + 2, (nome, mesa.perguntas)


def test_a_pasta_do_soquete_que_nasce_depois_da_bandeja_tambem_a_acorda(mesa: _Mesa) -> None:
    """A bandeja do login sobe antes do serviço: a pasta e o soquete nascem juntos."""
    mesa.runtime.rmdir()
    mesa.bandeja._armar_a_atualizacao()
    ao_armar = mesa.total()

    mesa.runtime.mkdir()
    mesa.tocar(mesa.runtime / xdg_paths.ipc_socket_name())
    mesa.bombear(lambda: mesa.bandeja._conferencia_agendada, prazo_s=10.0)
    mesa.relogio.avancar(1.0)

    assert mesa.total() == ao_armar + 2, mesa.perguntas


def test_arquivo_que_nao_muda_o_menu_nao_acorda_a_bandeja(mesa: _Mesa) -> None:
    mesa.bandeja._armar_a_atualizacao()
    ao_armar = mesa.total()

    mesa.tocar(mesa.perfis / "rascunho.tmp")
    mesa.tocar(mesa.config / "notas.txt")
    mesa.tocar(mesa.runtime / "outro-soquete.sock")
    mesa.bombear(lambda: mesa.bandeja._conferencia_agendada, prazo_s=0.5)
    mesa.relogio.avancar(5.0)

    assert mesa.total() == ao_armar, mesa.perguntas


def test_abrir_o_menu_pergunta(mesa: _Mesa) -> None:
    mesa.bandeja._armar_a_atualizacao()
    ao_armar = mesa.total()

    mesa.bandeja._ao_abrir_o_menu()

    assert mesa.total() == ao_armar + 2


def test_o_menu_de_verdade_pergunta_quando_o_hospedeiro_o_abre(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O menu do `_start_deferred` pergunta quando o hospedeiro abre os Perfis.

    Medido em 29/11/2026 com o AppIndicator de verdade num barramento próprio: o `AboutToShow` e o
    `opened` do item raiz não emitem nada no `Gtk.Menu`; o `AboutToShow` do item «Perfis» emite o
    `activate` dele, e o `opened` emite o `show` do submenu.
    """
    from tests.unit import test_tray_a_listinha as base

    class _Indicador:
        _hefesto_ns = SimpleNamespace(IndicatorStatus=SimpleNamespace(ACTIVE=1, PASSIVE=0))

        @staticmethod
        def new(*_a: Any) -> Any:
            return _Indicador()

        def set_status(self, _s: Any) -> None:
            pass

        def set_title(self, _t: str) -> None:
            pass

        def set_menu(self, _m: Any) -> None:
            pass

    perguntas: list[str] = []
    monkeypatch.setattr(mod, "Gtk", base._GtkDeMentira)
    monkeypatch.setattr(mod, "Gdk", base._GdkDeMentira(base._Tela(1)))
    monkeypatch.setattr(base._Item, "set_submenu", lambda self, _m: None, raising=False)
    monkeypatch.setattr(mod, "GLib", SimpleNamespace(
        timeout_add_seconds=lambda *_a: 0, timeout_add=lambda *_a: 0))
    monkeypatch.setattr(mod.AppTray, "_resolve_indicator",
                        staticmethod(lambda _gi: (_Indicador, "cat")))
    monkeypatch.setattr(mod.AppTray, "_preferred_icon", staticmethod(lambda: "x"))
    monkeypatch.setattr(mod.AppTray, "_ensinar_o_caminho_do_icone", lambda self, _i: None)
    monkeypatch.setattr(mod.AppTray, "_vigiar_o_que_muda", lambda self: None)
    monkeypatch.setattr(mod.AppTray, "_tick_refresh", lambda self: perguntas.append("p") or True)
    bandeja = mod.AppTray(
        on_show_window=lambda: None, on_quit=lambda: None,
        on_list_profiles=lambda: [], on_switch_profile=lambda _n: True)
    assert bandeja._start_deferred() is True
    ao_subir = len(perguntas)

    bandeja._profiles_item.emitir("activate")
    assert len(perguntas) == ao_subir + 1
    bandeja._profiles_submenu.emitir("show")
    assert len(perguntas) == ao_subir + 2
    bandeja._menu.emitir("show")
    assert len(perguntas) == ao_subir + 3

    bandeja._refresh_inflight = True
    bandeja._profiles_submenu.emitir("show")
    assert len(perguntas) == ao_subir + 3


def test_a_mudanca_no_meio_da_pergunta_nao_se_perde(mesa: _Mesa) -> None:
    mesa.bandeja._refresh_inflight = True
    mesa.bandeja._tick_refresh()
    assert mesa.total() == 0

    mesa.bandeja._refresh_inflight = False
    mesa.bandeja._on_refresh_done(([], None))

    assert mesa.total() == 2


class _DiarioDeMentira:
    def __init__(self) -> None:
        self.linhas: list[tuple[str, dict[str, Any]]] = []

    def _anotar(self, evento: str, **campos: Any) -> None:
        self.linhas.append((evento, campos))

    warning = info = _anotar


class _Janelas:
    """O agregado do diário com o relógio e o fio do fim da janela nas mãos do teste."""

    def __init__(self) -> None:
        self.agora = 1000.0
        self.diario = _DiarioDeMentira()
        self.agendados: list[tuple[Any, Any]] = []
        self.agregado = lc.AgregadoDoDiario(relogio=lambda: self.agora)
        self.agregado.diario = self.diario
        self.agregado._agendar = (  # type: ignore[method-assign]
            lambda chave, janela, _s: self.agendados.append((chave, janela)))

    def dizer(self, evento: str, **campos: Any) -> None:
        corpo = {"event": evento, **campos}
        try:
            saiu = self.agregado(None, "warning", corpo)
        except structlog.DropEvent:
            return
        corpo = dict(saiu)
        corpo.pop("event", None)
        self.diario.linhas.append((evento, corpo))

    def fim(self) -> None:
        self.agora += lc.JANELA_DO_AGREGADO_S
        agendados, self.agendados = self.agendados, []
        for chave, janela in agendados:
            self.agregado._fechar(chave, janela)

    def linhas(self, evento: str) -> list[dict[str, Any]]:
        return [c for e, c in self.diario.linhas if e == evento]


def test_duzentas_voltas_lentas_em_um_minuto_dao_uma_linha_com_a_conta() -> None:
    janelas = _Janelas()
    vigia = vl.VigiaDoLaco(avisar=janelas.dizer)

    for volta in range(200):
        comeco = float(volta)
        pior = volta == 77
        vigia._amostra = (comeco + 0.01, "laco" if not pior else "poll", "x.py:1" if pior else "")
        vigia._voltas.append((comeco, comeco + (0.777 if pior else 0.12)))
        vigia._dizer_as_voltas()
    janelas.fim()

    linhas = janelas.linhas("laco_lento")
    assert len(linhas) == 2, linhas
    resumo = linhas[1]
    assert linhas[0]["ms"] == 120
    assert resumo["vezes"] + 1 == 200, resumo
    assert resumo["pior_ms"] == 777 and resumo["mediana_ms"] == 120, resumo
    assert resumo["tarefa"] == "poll" and resumo["onde"] == "x.py:1", resumo


def test_trezentos_pedidos_lentos_em_um_minuto_dao_uma_linha_com_a_conta() -> None:
    janelas = _Janelas()

    for pedido in range(300):
        janelas.dizer("ipc_lento", metodo="profile.list", ms=900 if pedido == 150 else 110)
    janelas.fim()

    linhas = janelas.linhas("ipc_lento")
    assert len(linhas) == 2, linhas
    assert linhas[1]["vezes"] + 1 == 300, linhas[1]
    assert linhas[1]["pior_ms"] == 900 and linhas[1]["mediana_ms"] == 110, linhas[1]
    assert linhas[1]["metodo"] == "profile.list"  # (noqa-acento)


def test_a_primeira_volta_lenta_depois_de_uma_janela_limpa_sai_na_hora() -> None:
    janelas = _Janelas()
    janelas.dizer("laco_lento", ms=150, tarefa="laco", onde="")
    assert len(janelas.linhas("laco_lento")) == 1
    janelas.dizer("laco_lento", ms=160, tarefa="laco", onde="")
    assert len(janelas.linhas("laco_lento")) == 1
    janelas.fim()
    janelas.agora += lc.JANELA_DO_AGREGADO_S * 10
    janelas.dizer("laco_lento", ms=170, tarefa="laco", onde="")
    assert len(janelas.linhas("laco_lento")) == 3
