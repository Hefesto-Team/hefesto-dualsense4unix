"""A troca automática de perfil acorda pelo foco, pelas pastas e pela memória do serviço.

Medido em 06/12/2026 (fundo-03): o fio `hefesto-autoswitch` a 2,8 % de um núcleo e 404 trocas/s.

MORDIDAS: ignorar os descritores volta à sondagem; sem o `_prazo_do_debounce` a troca sem evento
se perde; sem uma pasta de `_pastas_das_entradas` o perfil gravado se perde; o `drenar` do X que
lê um evento só deixa o resto no buffer; a régua reprova entrada nova sem despertar; ligar as
pastas só na subida perde o dono que arma depois; a subida sem o aviso do caderno perde a memória
do serviço; a lista dos perfis sem a ficha relê a pasta a cada volta.
"""
from __future__ import annotations

import ast
import asyncio
import dataclasses
import inspect
import socket
import time
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import o_dono_do_evento as ode
from hefesto_dualsense4unix.daemon import caderno_do_tique
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import autoswitch as sub
from hefesto_dualsense4unix.integrations.window_backends import cosmic_toplevel as ct
from hefesto_dualsense4unix.integrations.window_backends.xlib import XlibBackend
from hefesto_dualsense4unix.profiles import autoswitch as auto
from hefesto_dualsense4unix.profiles import jogo_desinstalado as jd
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.autoswitch import AutoSwitcher
from hefesto_dualsense4unix.profiles.loader import save_profile
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import MatchAny, MatchCriteria, Profile
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import session
from hefesto_dualsense4unix.utils.escrita_inteira import esperar_a_fila


TETO_S = 0.3
"""O aviso acorda em ms; o teto folga para a máquina carregada, longe dos 2 s da sondagem e dos
30 s da rede."""
TETO_DO_AVISO_S = 1.5
"""O aviso do disco faz a volta inteira (o fio da troca lê a pasta, a escolha e a biblioteca):
com 8 laços no mesmo núcleo a volta leva 0,75 s de parede (06/12/2026). Sem o aviso nada lê
antes dos 30 s da rede, e o relógio mais perto é o dos 2 s da sondagem: o teto fica abaixo dele."""


class _Despertar:
    """O backend de mentira: um `socketpair` que avisa, e o `drenar` que consome o aviso."""

    def __init__(self) -> None:
        self.nosso, self.dele = socket.socketpair()
        self.nosso.setblocking(False)
        self.sem_evento = False

    def fds(self) -> list[int] | None:
        return None if self.sem_evento else [self.nosso.fileno()]

    def drenar(self) -> bool:
        lido = b""
        try:
            while True:
                lido += self.nosso.recv(64)
        except BlockingIOError:
            pass
        return bool(lido)

    def avisar(self) -> None:
        self.dele.send(b"x")


@pytest.fixture
def perfis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Os perfis semeados, já fechados no disco: o ``save_profile`` deixa o ``fsync`` e o fecho
    do fd ao fio da durabilidade, e o fecho que chega depois do olhar da pasta (com a fila
    herdada do teste anterior) sobe a geração no meio da medida (06/12/2026)."""
    alvo = tmp_path / "perfis"
    alvo.mkdir()
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: alvo)
    monkeypatch.setenv(loader.SEED_SKIP_ENV_VAR, "1")
    save_profile(Profile(name="doom", match=MatchCriteria(window_class=["Doom"]), priority=10))
    save_profile(Profile(name="pessoal", match=MatchAny(), priority=0))
    assert esperar_a_fila(10.0), "o fsync adiado dos perfis da fixture não fechou"
    return alvo


@pytest.fixture
def dono(tmp_path: Path) -> Iterator[ode.DonoDoEvento]:
    (tmp_path / "e").mkdir()
    (tmp_path / "n").mkdir()
    assert ode.armar(entradas=str(tmp_path / "e"), nos=str(tmp_path / "n"))
    try:
        armado = ode.dono_armado()
        assert armado is not None
        yield armado
    finally:
        ode.desarmar()


def _troca(janela: dict[str, str], despertar: _Despertar | None, **kw: Any) -> AutoSwitcher:
    fc = FakeController()
    fc.connect()
    leituras: list[float] = []

    def ler() -> dict[str, str]:
        leituras.append(time.monotonic())
        return dict(janela)

    sw = AutoSwitcher(manager=ProfileManager(controller=fc), window_reader=ler,
                      despertar=despertar, **kw)
    sw.leituras = leituras  # type: ignore[attr-defined]
    return sw


async def _ate(condicao: Any, teto_s: float) -> float:
    t0 = time.monotonic()
    while not condicao():
        if time.monotonic() - t0 > teto_s:
            break
        await asyncio.sleep(0.005)
    return time.monotonic() - t0


async def _parar(sw: AutoSwitcher) -> None:
    sw.stop()
    await asyncio.wait_for(sw._task, 2.0)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_sem_evento_a_janela_se_le_uma_vez_e_o_aviso_le_na_hora(
    perfis: Path, dono: ode.DonoDoEvento,
) -> None:
    despertar = _Despertar()
    sw = _troca({"wm_class": "firefox"}, despertar, poll_interval_sec=0.1, debounce_sec=0.0)
    sw.start()
    await asyncio.sleep(1.5)
    leituras = sw.leituras  # type: ignore[attr-defined]
    assert len(leituras) == 1, f"{len(leituras)} leituras em 1,5 s sem evento"
    despertar.avisar()
    t0 = time.monotonic()
    gasto = await _ate(lambda: len(leituras) == 2, 1.0)
    assert len(leituras) == 2 and gasto < TETO_S, f"o aviso leu em {gasto * 1000:.0f} ms"
    assert leituras[1] >= t0
    await _parar(sw)


@pytest.mark.asyncio
@pytest.mark.parametrize("despertar", ["sem-descritor", "nulo-da-subida"])
async def test_o_backend_sem_aviso_segue_sondando(perfis: Path, despertar: str) -> None:
    """O backend sem descritor (o nulo da subida sem `DISPLAY`, o wlrctl, o KWin) se sonda a
    `poll_interval_sec`. Medido em 06/12/2026 (20h31 a 20h32): o `drenar` dele diz sempre «pode
    ter mudado», a espera voltava na hora, e o fio `hefesto-autoswitch` girou a 100 % de um núcleo
    o minuto inteiro do nulo (45 s de CPU; no lar, 51 leituras em 3 s). MORDIDA: voltar a cada
    `drenar` verdadeiro, com ou sem descritor, dá centenas de leituras."""
    from hefesto_dualsense4unix.integrations.window_backends.null import NullBackend
    from hefesto_dualsense4unix.integrations.window_detect import WindowReaderDiag

    assert auto.DEFAULT_POLL_INTERVAL_SEC == 2.0
    if despertar == "nulo-da-subida":
        aviso: Any = WindowReaderDiag(NullBackend())
    else:
        aviso = _Despertar()
        aviso.sem_evento = True
        aviso.drenar = lambda: True
    sw = _troca({"wm_class": "firefox"}, aviso, poll_interval_sec=0.1)
    sw.start()
    await asyncio.sleep(0.65)
    await _parar(sw)
    leituras = len(sw.leituras)  # type: ignore[attr-defined]
    assert 5 <= leituras <= 9, f"{leituras} leituras em 0,65 s sondando a cada 0,1 s"


@pytest.mark.asyncio
async def test_a_janela_do_jogo_troca_o_perfil_no_aviso_mais_o_debounce(perfis: Path) -> None:
    janela = {"wm_class": "firefox"}
    despertar = _Despertar()
    sw = _troca(janela, despertar, debounce_sec=0.3)
    sw.start()
    await asyncio.sleep(0.2)
    janela["wm_class"] = "Doom"
    despertar.avisar()
    gasto = await _ate(lambda: sw._current_profile == "doom", 2.0)
    await _parar(sw)
    assert sw._current_profile == "doom" and gasto < 0.3 + TETO_S, f"{gasto * 1000:.0f} ms"


def test_o_debounce_de_saida_vira_o_prazo_da_espera(perfis: Path) -> None:
    save_profile(Profile(name="desenho", match=MatchCriteria(window_class=["Inkscape"]),
                         priority=10))
    session.save_last_profile("pessoal")
    sw = _troca({}, None, debounce_sec=0.5, debounce_saida_sec=12.0)
    sw._tick({"wm_class": "Inkscape"}, 0.0)
    assert sw._proximo_prazo() == 0.5
    sw._tick({"wm_class": "Inkscape"}, 0.6)
    assert sw._current_profile == "desenho" and sw._proximo_prazo() is None
    sw._tick({"wm_class": "firefox"}, 10.0)
    assert sw._proximo_prazo() == 22.0
    sw._tick({"wm_class": "firefox"}, 22.1)
    assert sw._current_profile == "pessoal"


@pytest.mark.asyncio
async def test_o_perfil_gravado_e_a_escolha_acordam_sem_evento_de_janela(
    perfis: Path, dono: ode.DonoDoEvento,
) -> None:
    loop = asyncio.get_running_loop()
    loop.add_reader(dono.descritor, dono.drenar)
    try:
        sw = _troca({"wm_class": "Quake"}, _Despertar(), debounce_sec=0.0)
        sw.start()
        await asyncio.sleep(0.2)
        leituras = sw.leituras  # type: ignore[attr-defined]
        assert len(leituras) == 1
        save_profile(Profile(name="quake", match=MatchCriteria(window_class=["Quake"]),
                             priority=10))
        gasto = await _ate(lambda: sw._current_profile == "quake", 2 * TETO_DO_AVISO_S)
        assert sw._current_profile == "quake" and gasto < TETO_DO_AVISO_S, (
            f"{gasto * 1000:.0f} ms")
        antes = len(leituras)
        session.save_last_profile("pessoal")
        gasto = await _ate(lambda: len(leituras) > antes, 2 * TETO_DO_AVISO_S)
        assert len(leituras) > antes and gasto < TETO_DO_AVISO_S, "a escolha gravada não acordou"
        antes = len(leituras)
        jd._mexeu()
        gasto = await _ate(lambda: len(leituras) > antes, 2 * TETO_DO_AVISO_S)
        assert len(leituras) > antes and gasto < TETO_DO_AVISO_S, (
            "a biblioteca que mudou não acordou")
        await _parar(sw)
    finally:
        loop.remove_reader(dono.descritor)


@pytest.mark.asyncio
async def test_a_biblioteca_que_mudou_acorda_so_pelo_ouvinte(perfis: Path) -> None:
    """A biblioteca que muda acorda a troca pelo próprio ouvinte, com os outros caminhos calados.

    Sem dono do evento nem prazo perto (sondagem e rede a 60 s), só o ouvinte da biblioteca
    acorda a volta. No caso do perfil gravado a volta seguinte vinha por outro caminho, e tirar o
    ouvinte não reprovava. MORDIDA: `_ouvir_a_biblioteca` sem o ouvinte não lê em 3 s."""
    sw = _troca({"wm_class": "Quake"}, _Despertar(), debounce_sec=0.0,
                poll_interval_sec=60.0, rede_sec=60.0)
    sw.start()
    leituras = sw.leituras  # type: ignore[attr-defined]
    await _ate(lambda: len(leituras) >= 1, 5.0)
    await asyncio.sleep(0.5)
    antes = len(leituras)
    assert antes >= 1, "a troca não leu a janela na subida"
    assert loader.prazo_da_semeadura() is None
    jd._mexeu()
    gasto = await _ate(lambda: len(leituras) > antes, 3.0)
    await _parar(sw)
    assert len(leituras) > antes, f"a biblioteca que mudou não acordou a troca em {gasto:.1f} s"


def test_a_memoria_do_servico_acorda_pelo_caderno() -> None:
    store = StateStore()
    acordou: list[int] = []
    jogo = {"appid": None}
    daemon = SimpleNamespace(store=store, controller=None, display_authority="daemon")
    sw = SimpleNamespace(acordar=lambda: acordou.append(1),
                         jogo_em_cena_reader=lambda: jogo["appid"])
    sub._avisar_a_troca_automatica(daemon, sw)
    mudancas = [
        lambda: store.set_active_profile("doom"),
        lambda: store.set_freestyle_ligado(True),
        lambda: store.set_native_mode_active(True, "manual"),
        lambda: store.mark_manual_profile_lock(time.monotonic() + 60),
        lambda: jogo.__setitem__("appid", 440),
        lambda: setattr(daemon, "display_authority", "game"),
    ]
    for i, mudar in enumerate(mudancas, start=1):
        mudar()
        caderno_do_tique.acordar_quem_espera(daemon)
        assert len(acordou) == i, f"a mudança {i} não acordou a troca automática"
    caderno_do_tique.acordar_quem_espera(daemon)
    assert len(acordou) == len(mudancas), "a memória parada acordou"


def _lidos_do_store() -> set[str]:
    arvore = ast.parse(inspect.getsource(auto))
    nomes: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Attribute) and isinstance(no.value, (ast.Name, ast.Attribute)):
            dono_do_nome = no.value.attr if isinstance(no.value, ast.Attribute) else no.value.id
            if dono_do_nome == "store" and not no.attr.startswith("set_"):
                nomes.add(no.attr)
        if (isinstance(no, ast.Call) and getattr(no.func, "id", "") == "getattr"
                and len(no.args) >= 2 and isinstance(no.args[1], ast.Constant)
                and "store" in ast.unparse(no.args[0])):
            nomes.add(str(no.args[1].value))
    return nomes


def test_toda_entrada_do_tique_tem_quem_acorde() -> None:
    entradas = {c.name for c in dataclasses.fields(auto._OQueOTiqueLeu)} | _lidos_do_store()
    sem = sorted(entradas - set(auto.DESPERTAR_DE_CADA_ENTRADA))
    assert not sem, f"entradas do _tick sem despertar em DESPERTAR_DE_CADA_ENTRADA: {sem}"
    lidos = set(inspect.getsource(sub._o_que_o_tique_le_do_servico).split("store.")[1:])
    lidos_da_memoria = {t.split("(")[0].split(",")[0].strip() for t in lidos}
    da_memoria = {k for k, v in auto.DESPERTAR_DE_CADA_ENTRADA.items()
                  if v.startswith("o aviso do serviço") and k != "jogo_em_cena"}
    assert da_memoria <= lidos_da_memoria, sorted(da_memoria - lidos_da_memoria)


class _DisplayDeMentira:
    def __init__(self, eventos: list[Any]) -> None:
        self.eventos = list(eventos)

    def pending_events(self) -> int:
        return len(self.eventos)

    def next_event(self) -> Any:
        return self.eventos.pop(0)

    def intern_atom(self, nome: str) -> int:
        return {"_NET_ACTIVE_WINDOW": 300, "_NET_WM_NAME": 301}[nome]


def test_o_drenar_do_x_esvazia_o_buffer_e_ve_so_a_janela_e_o_titulo() -> None:
    from Xlib import X

    x = XlibBackend()
    x._connected = True
    outro = SimpleNamespace(type=X.PropertyNotify, atom=999)
    ativa = SimpleNamespace(type=X.PropertyNotify, atom=300)
    x._display = _DisplayDeMentira([outro, outro, ativa, outro])
    assert x.drenar() is True
    assert x._display.eventos == [], "o drenar deixou evento no buffer do python-xlib"
    x._display.eventos = [outro, SimpleNamespace(type=X.ConfigureNotify, atom=300)]
    assert x.drenar() is False


def _mensagem_do_titulo(objeto: int, titulo: str) -> bytes:
    corpo = ct._texto_no_fio(titulo)
    return ct._mensagem(objeto, ct._TOP_EV_TITLE, corpo)


def test_o_drenar_do_cosmic_ve_o_titulo_da_janela_ativa() -> None:
    nosso, dele = socket.socketpair()
    nosso.setblocking(False)
    cosmic = ct.CosmicToplevelBackend()
    cosmic._soquete = nosso
    janela = ct._Janela()
    janela.app_id, janela.ativada = "jogo", True
    cosmic._janelas = {7: janela}
    try:
        assert cosmic.fds() == [nosso.fileno()]
        dele.send(_mensagem_do_titulo(7, "Fase 2"))
        assert cosmic.drenar() is True
        dele.send(_mensagem_do_titulo(7, "Fase 2"))
        assert cosmic.drenar() is False
    finally:
        cosmic.fechar()
        dele.close()


@pytest.mark.asyncio
async def test_o_dono_que_arma_depois_da_subida_liga_as_pastas(
    perfis: Path, tmp_path: Path,
) -> None:
    sw = _troca({"wm_class": "Quake"}, _Despertar(), poll_interval_sec=0.1, debounce_sec=0.0)
    sw.start()
    await asyncio.sleep(0.35)
    leituras = sw.leituras  # type: ignore[attr-defined]
    assert len(leituras) >= 3, "sem o dono armado, a espera não ficou na da sondagem"
    (tmp_path / "e").mkdir()
    (tmp_path / "n").mkdir()
    assert ode.armar(entradas=str(tmp_path / "e"), nos=str(tmp_path / "n"))
    dono = ode.dono_armado()
    assert dono is not None
    loop = asyncio.get_running_loop()
    loop.add_reader(dono.descritor, dono.drenar)
    try:
        await asyncio.sleep(0.3)
        antes = len(leituras)
        await asyncio.sleep(0.5)
        assert len(leituras) == antes, "com o dono armado, a troca seguiu sondando"
        save_profile(Profile(name="quake", match=MatchCriteria(window_class=["Quake"]),
                             priority=10))
        gasto = await _ate(lambda: sw._current_profile == "quake", 1.0)
        assert sw._current_profile == "quake" and gasto < TETO_S, (
            f"o perfil gravado depois do dono armado não acordou ({gasto * 1000:.0f} ms)")
        await _parar(sw)
    finally:
        loop.remove_reader(dono.descritor)
        ode.desarmar()


def test_a_subida_liga_o_aviso_do_caderno(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.profiles import manager as gerente

    class _Captura:
        def __init__(self, **kwargs: Any) -> None:
            self.jogo_em_cena_reader = kwargs["jogo_em_cena_reader"]
            self.despertar = kwargs["despertar"]

        def disabled(self) -> bool:
            return False

        def start(self) -> None:
            return None

        def acordar(self) -> None:
            return None

    leitor = SimpleNamespace(fds=lambda: None, drenar=lambda: False)
    monkeypatch.setattr(sub, "_ensure_display_env", lambda: None)
    monkeypatch.setattr(sub, "_build_diag_window_reader", lambda store: leitor)
    monkeypatch.setattr(auto, "AutoSwitcher", _Captura)
    monkeypatch.setattr(gerente, "gerente_do_daemon", lambda *a, **k: object())
    daemon = SimpleNamespace(store=StateStore(), controller=None)
    asyncio.run(sub.start_autoswitch(daemon))  # type: ignore[arg-type]
    assert daemon._autoswitch.despertar is leitor
    assert "autoswitch" in daemon._avisos_do_tique, "a subida não ligou o aviso do caderno"
    assert callable(daemon._tirar_o_aviso_do_autoswitch)


def test_a_lista_dos_perfis_se_guarda_pela_ficha_da_pasta(
    perfis: Path, dono: ode.DonoDoEvento, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(loader, "_maybe_seed_presets", lambda: None)
    real = loader._ler_todos_os_perfis
    lidas: list[int] = []

    def contar(*, copiar: bool) -> Any:
        lidas.append(1)
        return real(copiar=copiar)

    monkeypatch.setattr(loader, "_ler_todos_os_perfis", contar)
    for _ in range(10):
        nomes = {p.name for p in loader.perfis_para_consulta()}
    assert lidas == [1], f"{len(lidas)} leituras da pasta em 10 consultas sem mudança"
    save_profile(Profile(name="quake", match=MatchCriteria(window_class=["Quake"]), priority=10))
    nomes = {p.name for p in loader.perfis_para_consulta()}
    assert len(lidas) == 2 and "quake" in nomes, "o perfil gravado não releu a lista"
