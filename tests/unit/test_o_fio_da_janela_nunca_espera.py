"""O FIO DA JANELA NUNCA ESPERA — O-FIO-DA-JANELA-NUNCA-ESPERA-01.

O fio da janela é o do GTK. Medido no lar de mentira em 21/10/2026, antes da cura, ele
fazia em três minutos 6.103 aberturas no `/sys`, 178 no `/proc`, 187 varreduras do
`/sys/bus/usb/devices`, cinco subprocessos e uma conexão ao serviço; depois da primeira, nenhuma.
A régua de tempo roda o piloto oculto de verdade por 181 s de relógio de mentira, tique a
tique, sem pular nenhum (a regressão de 29/08 só aparecia aos 181 s), e reprova o tique acima
do teto e a espera proibida no fio da janela. As outras são as de cada cura, sem a janela.
"""
from __future__ import annotations

import ast
import math
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.unit.janela_aberta_comum import _args, _Estado, _gtk, _PonteDeMentira
from tests.unit.test_o_app_responde_na_hora import casa  # noqa: F401

RAIZ = Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src/hefesto_dualsense4unix/interface"


def _as_abas() -> tuple[str, ...]:
    if str(INTERFACE) not in sys.path:
        sys.path.insert(0, str(INTERFACE))
    import monta

    return tuple(monta.as_abas_do_produto())


ABAS = _as_abas()

SEGUNDOS_DA_REGUA = 181.0

SEGUNDOS_POR_ABA = SEGUNDOS_DA_REGUA / len(ABAS)

TETO_REAL_DE_UMA_ESPERA_S = 30.0

TETO_DO_TIQUE_MS = 400.0

PISO_DO_RELOGIO_DO_TIQUE = 0.9
"""Cada aba junta ao menos 90 % dos tiques do relógio do tique: o tique anda pelo estado novo e
o relógio é a rede (O-ESTADO-QUE-A-ABA-PEDE-01, parte D)."""

ESPERAM = ("subprocess.Popen", "os.system", "os.posix_spawn", "os.exec", "socket.connect",
           "time.sleep")

LEEM = ("open", "os.listdir", "os.scandir", "glob.glob")

PROC_DO_PROPRIO_PROCESSO = "/proc/self/"

FIOS_FORA_DO_DONO = {"abrir.py", "hefesto_vivo.py", "mesa_viva.py", "pacotes/a05_vibracao.py",
                     "pacotes/fios.py"}


_VIGIA = SimpleNamespace(ligado=False, principal=threading.main_thread().ident, achados=[])


def _sitio() -> str:
    """De onde, no pacote, o evento saiu (as três chamadas mais próximas)."""
    f: Any = sys._getframe(2)
    cadeia: list[str] = []
    while f is not None and len(cadeia) < 3:
        nome = f.f_code.co_filename
        if "hefesto_dualsense4unix/" in nome:
            cadeia.append(f"{nome.split('hefesto_dualsense4unix/', 1)[1]}:{f.f_lineno}")
        f = f.f_back
    return " <- ".join(cadeia) or "(fora do pacote)"


def _proibido(evento: str, args: tuple[Any, ...]) -> str:
    """O alvo do evento, se ele espera no fio da janela; `""` se pode."""
    if evento.startswith(ESPERAM):
        return str(args[1] if evento == "socket.connect" else args[:1])[:80]
    if evento in LEEM and args:
        alvo = str(args[0])
        if alvo.startswith(("/sys/", "/proc/")) and not alvo.startswith(
                PROC_DO_PROPRIO_PROCESSO):
            return alvo[:80]
    return ""


def _gancho(evento: str, args: tuple[Any, ...]) -> None:
    if not _VIGIA.ligado or threading.get_ident() != _VIGIA.principal:
        return
    alvo = _proibido(evento, args)
    if alvo:
        _VIGIA.ligado = False
        try:
            _VIGIA.achados.append(f"{evento} {alvo} · {_sitio()}")
        finally:
            _VIGIA.ligado = True


sys.addaudithook(_gancho)


@contextmanager
def _vigiando() -> Iterator[list[str]]:
    """Liga o gancho no fio da janela e devolve o que ele achou."""
    _VIGIA.achados = []
    _VIGIA.ligado = True
    try:
        yield _VIGIA.achados
    finally:
        _VIGIA.ligado = False


def _o_piloto_sem_servico(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, Any, Any]:
    """O GTK, o piloto e as ondas, com o serviço, o som e o microfone de mentira."""
    gtk = _gtk()
    from hefesto_dualsense4unix.app import audio_saida
    from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el
    from hefesto_dualsense4unix.integrations import ondas_de_som
    from hefesto_dualsense4unix.interface import hefesto_vivo as hv
    from hefesto_dualsense4unix.interface import mesa_viva

    monkeypatch.setattr(mesa_viva, "estado_do_daemon", _Estado(4))
    monkeypatch.setattr(hv, "ponte", _PonteDeMentira())
    monkeypatch.setattr(audio_saida, "rodar_leitura", lambda _argv: "")
    monkeypatch.setattr(el, "_rodar", lambda _argv: (1, ""))
    monkeypatch.setattr(ondas_de_som, "_LIGADO", [False])
    return gtk, hv, ondas_de_som


class _RelogioDeMentira:
    """O relógio e o agendador do piloto: o tempo só anda quando a régua manda."""

    def __init__(self) -> None:
        self.agora = 1000.0
        self.agendados: list[list[Any]] = []

    def __call__(self) -> float:
        return self.agora

    def agendar(self, intervalo_ms: int, fn: Callable[[], bool]) -> int:
        self.agendados.append([self.agora + intervalo_ms / 1000.0, intervalo_ms / 1000.0, fn])
        return len(self.agendados)

    def andar(self, segundos: float) -> int:
        """Anda `segundos`, disparando na ordem cada agendado que venceu; devolve quantos."""
        alvo = self.agora + segundos
        disparos = 0
        while True:
            vencidos = [a for a in self.agendados if a[0] <= alvo + 1e-9]
            if not vencidos:
                break
            proximo = min(vencidos, key=lambda a: a[0])
            self.agora = max(self.agora, proximo[0])
            disparos += 1
            if proximo[2]():
                proximo[0] += proximo[1]
            else:
                self.agendados.remove(proximo)
        self.agora = alvo
        return disparos


class _TempoDeMentira:
    """O módulo `time` com o `monotonic` do relógio de mentira."""

    def __init__(self, relogio: _RelogioDeMentira) -> None:
        self.monotonic = relogio

    def __getattr__(self, nome: str) -> Any:
        return getattr(time, nome)


def _a_interface_no_relogio(monkeypatch: pytest.MonkeyPatch, relogio: _RelogioDeMentira) -> None:
    """Os módulos da interface, fora o piloto (que recebe o relógio pela porta), no de mentira."""
    tempo = _TempoDeMentira(relogio)
    for modulo in list(sys.modules.values()):
        arquivo = str(getattr(modulo, "__file__", "") or "")
        if not arquivo.startswith(str(INTERFACE)) or arquivo.endswith("hefesto_vivo.py"):
            continue
        for nome, valor in list(vars(modulo).items()):
            if valor is time:
                monkeypatch.setattr(modulo, nome, tempo)
            elif valor is time.monotonic:
                monkeypatch.setattr(modulo, nome, relogio)


def _drenar_ate(gtk: Any, condicao: Callable[[], bool], teto_s: float) -> bool:
    """Roda o laço do GTK até a condição valer; o teto real só impede a régua de pendurar."""
    fim = time.perf_counter() + teto_s
    while not condicao():
        if time.perf_counter() > fim:
            return False
        gtk.main_iteration_do(True)
    while gtk.events_pending():
        gtk.main_iteration_do(False)
    return True


def _tres_minutos(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """O piloto oculto passa pelas abas no relógio de mentira, com o gancho no fio da janela."""
    gtk, hv, ondas_de_som = _o_piloto_sem_servico(monkeypatch)
    from gi.repository import GLib

    relogio = _RelogioDeMentira()
    _a_interface_no_relogio(monkeypatch, relogio)
    tiques_por_aba = math.ceil(SEGUNDOS_POR_ABA * 1000 / hv.TIQUE_MS)
    fora = SimpleNamespace(tiques={aba: [] for aba in ABAS}, achados=[], i=-1,
                           antes=[], parada="", t0=relogio.agora, morreu=None,
                           disparos=0, agendados=0, segundos=0.0, minimo=0)
    acordador = GLib.timeout_add(20, lambda: True)
    with hv._o_processo_da_janela():
        piloto = hv.Piloto(_args(sem_ondas=True), relogio=relogio, agendar=relogio.agendar)
        fora.minimo = math.floor(PISO_DO_RELOGIO_DO_TIQUE * SEGUNDOS_POR_ABA * 1000
                                 / hv.ms_do_relogio_do_tique(piloto))
        tique_original = piloto._tique

        def tique() -> bool:
            t0 = time.perf_counter()
            volta = bool(tique_original())
            custo = (time.perf_counter() - t0) * 1000
            if 0 <= fora.i < len(ABAS) and piloto.pagina == ABAS[fora.i]:
                fora.tiques[ABAS[fora.i]].append(custo)
            else:
                fora.antes.append(custo)
            if custo > TETO_DO_TIQUE_MS:
                fora.parada = fora.parada or (
                    f"o tique de {custo:.0f} ms aos {relogio.agora - fora.t0:.1f} s, na aba "
                    f"{fora.i} ({piloto.pagina})")
            return volta

        monkeypatch.setattr(piloto, "_tique", tique)

        def assentou() -> bool:
            return bool(piloto.pagina == ABAS[fora.i] and piloto.pronto)

        try:
            with _vigiando() as achados:
                for fora.i, aba in enumerate(ABAS):
                    piloto._ir(aba)
                    if not _drenar_ate(gtk, lambda: assentou() or bool(piloto.tela.morreu),
                                       TETO_REAL_DE_UMA_ESPERA_S):
                        fora.parada = fora.parada or f"a aba {aba} não assentou"
                        break
                    for _ in range(tiques_por_aba):
                        fora.disparos += relogio.andar(hv.TIQUE_MS / 1000.0)
                        if not _drenar_ate(gtk, lambda: not piloto._pintura_no_ar,
                                           TETO_REAL_DE_UMA_ESPERA_S):
                            fora.parada = fora.parada or (
                                f"a pintura não voltou aos {relogio.agora - fora.t0:.1f} s, "
                                f"na aba {aba}")
                            break
                        if piloto.tela.morreu or fora.parada:
                            break
                    if piloto.tela.morreu or fora.parada:
                        break
            fora.achados = list(achados)
        finally:
            fora.segundos = relogio.agora - fora.t0
            fora.agendados = len(relogio.agendados)
            fora.morreu = piloto.tela.morreu
            piloto.pronto = False
            GLib.source_remove(acordador)
            piloto._estado_vivo.parar()
            piloto.tela.janela.destroy()
            ondas_de_som.o_de_sempre().seguir({})
    return fora


@pytest.mark.no_cover
def test_tres_minutos_sem_o_fio_da_janela_esperar(
    casa: SimpleNamespace, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """Nove abas, 181 s de relógio de mentira: nenhum tique acima do teto e nenhuma espera.

    Prova da D-2210-O-FIO-DA-JANELA-NUNCA-ESPERA.
    """
    assert sys.gettrace() is None, "a cobertura está ligada durante a medida"
    fora = _tres_minutos(monkeypatch)
    assert fora.morreu is None, f"a janela fechou sozinha, antes da régua: {fora.morreu}"
    assert fora.agendados == 1, (
        f"o tique não nasceu no agendador que o piloto recebeu ({fora.agendados} agendados)")
    assert fora.segundos >= SEGUNDOS_DA_REGUA, (
        f"a régua viveu {fora.segundos:.1f} s de relógio, e não {SEGUNDOS_DA_REGUA:.0f}: "
        f"{fora.parada or 'sem parada'}")
    assert not fora.achados, (
        "o fio da janela esperou por fora do processo (subprocesso, IPC, `/sys`, `/proc`):\n  "
        + "\n  ".join(sorted(set(fora.achados))[:20]))
    acima = {aba: f"{max(t):.0f} ms" for aba, t in fora.tiques.items()
             if t and max(t) > TETO_DO_TIQUE_MS}
    assert not acima, f"tique acima do teto de {TETO_DO_TIQUE_MS:.0f} ms: {acima}"
    assert max(fora.antes, default=0) <= TETO_DO_TIQUE_MS, (
        f"tique fora das abas acima do teto de {TETO_DO_TIQUE_MS:.0f} ms: {fora.parada}")
    famintas = {aba: len(t) for aba, t in fora.tiques.items() if len(t) < fora.minimo}
    assert not famintas, (
        f"abas com menos de {fora.minimo} tiques em {SEGUNDOS_POR_ABA:.1f} s: "
        f"{famintas} (o tique parou, ou o laço andou devagar); {fora.parada or 'sem parada'}; "
        f"tiques fora das abas: {len(fora.antes)}, o maior de "
        f"{max(fora.antes, default=0):.0f} ms")


@pytest.mark.no_cover
def test_a_troca_pedida_na_primeira_carga_espera_a_pagina_e_nao_fecha_a_janela(
    casa: SimpleNamespace, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """A troca de aba pedida na primeira carga sai depois que a carga confirma, com a janela de pé.

    Medido em 30/10/2026: a troca no STARTED da primeira carga a cortava, o FINISHED vinha com a
    página em branco, a guarda da janela a lia como carga errada e fechava o laço em 1,5 s, sem
    tique nenhum, que é a reprovação intermitente da régua dos três minutos.
    """
    gtk, hv, ondas_de_som = _o_piloto_sem_servico(monkeypatch)
    from gi.repository import GLib, WebKit2

    alvo = ABAS[1]
    fora = SimpleNamespace(cortou=False, chegou=False)
    with hv._o_processo_da_janela():
        piloto = hv.Piloto(_args(sem_ondas=True))

        def no_comeco(_view: Any, evento: Any) -> None:
            if evento == WebKit2.LoadEvent.STARTED and not fora.cortou:
                fora.cortou = True
                piloto._ir(alvo)

        def olhar() -> bool:
            fora.chegou = piloto.pagina == alvo and piloto.pronto
            if piloto.tela.morreu is not None or fora.chegou:
                gtk.main_quit()
                return False
            return True

        piloto.view.connect("load-changed", no_comeco)
        vigia = GLib.timeout_add(50, olhar)
        guarda = GLib.timeout_add(30000, gtk.main_quit)
        try:
            gtk.main()
        finally:
            piloto.pronto = False
            GLib.source_remove(guarda)
            if not fora.chegou and piloto.tela.morreu is None:
                GLib.source_remove(vigia)
            piloto._estado_vivo.parar()
            piloto.tela.janela.destroy()
            ondas_de_som.o_de_sempre().seguir({})
    assert fora.cortou, "a primeira carga não começou: a troca não foi pedida no meio da carga"
    assert piloto.tela.morreu is None, f"a janela fechou sozinha: {piloto.tela.morreu}"
    assert fora.chegou, f"a troca pedida na primeira carga não chegou: a aba é {piloto.pagina}"


@pytest.mark.no_cover
def test_a_mesma_aba_pedida_na_primeira_carga_nao_recarrega_depois(
    casa: SimpleNamespace, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """Pedir na primeira carga a aba que a carga já traz não é troca: a página instalada fica.

    Medido em 30/10/2026: o pedido guardado recarregava a mesma aba depois de instalada, e
    o que o teste tinha posto na página (o vigia do recado) sumia com a carga nova, nos 12 casos
    de `test_o_recado_de_sucesso_pousa_no_cartao`.
    """
    gtk, hv, ondas_de_som = _o_piloto_sem_servico(monkeypatch)
    from gi.repository import GLib, WebKit2

    fora = SimpleNamespace(cargas=0, pronto_em=None)
    with hv._o_processo_da_janela():
        piloto = hv.Piloto(_args(sem_ondas=True))

        def no_comeco(_view: Any, evento: Any) -> None:
            if evento != WebKit2.LoadEvent.STARTED:
                return
            fora.cargas += 1
            if fora.cargas == 1:
                piloto._ir(hv._pagina_da_uri(piloto.view.get_uri()))

        def olhar() -> bool:
            if piloto.pronto and fora.pronto_em is None:
                fora.pronto_em = time.monotonic()
            passou = fora.pronto_em is not None and time.monotonic() - fora.pronto_em > 2.0
            if piloto.tela.morreu is not None or passou:
                gtk.main_quit()
                return False
            return True

        piloto.view.connect("load-changed", no_comeco)
        vigia = GLib.timeout_add(50, olhar)
        guarda = GLib.timeout_add(30000, gtk.main_quit)
        try:
            gtk.main()
        finally:
            piloto.pronto = False
            GLib.source_remove(guarda)
            if fora.pronto_em is None and piloto.tela.morreu is None:
                GLib.source_remove(vigia)
            piloto._estado_vivo.parar()
            piloto.tela.janela.destroy()
            ondas_de_som.o_de_sempre().seguir({})
    assert piloto.tela.morreu is None, f"a janela fechou sozinha: {piloto.tela.morreu}"
    assert fora.pronto_em is not None, "a primeira carga não se instalou"
    assert fora.cargas == 1, f"a aba pedida na primeira carga recarregou: {fora.cargas} cargas"


@pytest.mark.no_cover
def test_a_mesma_aba_pedida_depois_de_instalada_nao_recarrega(
    casa: SimpleNamespace, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """Pedir a aba que já está instalada não recarrega: a carga nova voltaria sem o bootstrap.

    Medido em 14/11/2026 no runner do CI: a primeira carga confirmou antes do pedido, o ``_ir``
    recarregou a mesma aba, o ``_carregou`` a leu como a mesma página pronta e não reinstalou, e
    os 12 casos de `test_o_recado_de_sucesso_pousa_no_cartao` acharam a página sem o vigia.
    """
    gtk, hv, ondas_de_som = _o_piloto_sem_servico(monkeypatch)
    from gi.repository import GLib, WebKit2

    fora = SimpleNamespace(cargas=0, pediu_em=None)
    with hv._o_processo_da_janela():
        piloto = hv.Piloto(_args(sem_ondas=True))

        def no_comeco(_view: Any, evento: Any) -> None:
            if evento == WebKit2.LoadEvent.STARTED:
                fora.cargas += 1

        def olhar() -> bool:
            if piloto.pronto and fora.pediu_em is None:
                fora.pediu_em = time.monotonic()
                piloto._ir(hv._pagina_da_uri(piloto.view.get_uri()))
            passou = fora.pediu_em is not None and time.monotonic() - fora.pediu_em > 2.0
            if piloto.tela.morreu is not None or passou:
                gtk.main_quit()
                return False
            return True

        piloto.view.connect("load-changed", no_comeco)
        vigia = GLib.timeout_add(50, olhar)
        guarda = GLib.timeout_add(30000, gtk.main_quit)
        try:
            gtk.main()
        finally:
            de_pe = piloto.pronto
            piloto.pronto = False
            GLib.source_remove(guarda)
            if fora.pediu_em is None and piloto.tela.morreu is None:
                GLib.source_remove(vigia)
            piloto._estado_vivo.parar()
            piloto.tela.janela.destroy()
            ondas_de_som.o_de_sempre().seguir({})
    assert piloto.tela.morreu is None, f"a janela fechou sozinha: {piloto.tela.morreu}"
    assert fora.pediu_em is not None, "a primeira carga não se instalou"
    assert fora.cargas == 1 and de_pe, (
        f"a aba pedida depois de instalada recarregou: {fora.cargas} cargas")


def test_os_fios_da_interface_nascem_por_um_dono_so() -> None:
    """Fio novo da interface nasce por `fios.soltar`, com nome; `threading.Thread` direto, não."""
    soltos = []
    for caminho in sorted(INTERFACE.rglob("*.py")):
        rel = caminho.relative_to(INTERFACE).as_posix()
        if rel in FIOS_FORA_DO_DONO:
            continue
        for no in ast.walk(ast.parse(caminho.read_text(encoding="utf-8"))):
            if not isinstance(no, ast.Call):
                continue
            if (getattr(no.func, "attr", None) or getattr(no.func, "id", None)) == "Thread":
                soltos.append(f"{rel}:{no.lineno}")
    assert not soltos, (
        "fio da interface nascendo fora do dono (`pacotes.fios.soltar`): " + ", ".join(soltos))


def test_o_fio_sem_nome_e_recusado_e_o_com_nome_sai_com_ele() -> None:
    """Sem nome não sobe; com nome, o fio leva o nome e é `daemon`."""
    from hefesto_dualsense4unix.interface.pacotes import fios

    with pytest.raises(ValueError):
        fios.soltar("", lambda: None)
    visto: list[str] = []
    fio = fios.soltar("hefesto-da-regua", lambda: visto.append(threading.current_thread().name))
    fio.join(5)
    assert visto == ["hefesto-da-regua"] and fio.daemon


@pytest.fixture
def na_janela() -> Iterator[Any]:
    """A chave que o processo da janela liga, ligada só durante o teste."""
    from hefesto_dualsense4unix.interface.pacotes import fios

    fios.ligar_a_janela()
    try:
        yield fios
    finally:
        fios.ligar_a_janela(False)


def _leitura_presa(valor: Any) -> tuple[Any, threading.Event, list[str]]:
    """Uma leitura que só volta quando a régua solta, e anota em que fio rodou."""
    solta = threading.Event()
    fios_que_leram: list[str] = []

    def ler(*_a: Any, **_k: Any) -> Any:
        fios_que_leram.append(threading.current_thread().name)
        solta.wait(10)
        return valor

    return ler, solta, fios_que_leram


def _esperar(condicao: Any, prazo_s: float = 5.0) -> bool:
    fim = time.monotonic() + prazo_s
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.01)
    return False


def test_a_primeira_faixa_lenta_da_09_nao_se_le_no_fio_da_janela(
        na_janela: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """No fio da janela, a primeira faixa lenta vai a um fio e o tique recebe o sinal."""
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema as a09

    valor: tuple[Any, ...] = ("auto", [], "bateria", "online_systemd", None)
    ler, solta, quem = _leitura_presa(valor)
    monkeypatch.setattr(a09, "_ler_a_faixa_lenta", ler)
    monkeypatch.setattr(a09, "_LENTO", {})
    monkeypatch.setattr(a09, "_LENTO_EM_VOO", [False])
    t0 = time.perf_counter()
    with pytest.raises(na_janela.AindaNaoChegou):
        a09._faixa_lenta({}, [])
    assert (time.perf_counter() - t0) < 0.5, "a primeira faixa lenta esperou no fio da janela"
    assert _esperar(lambda: quem), "a leitura não saiu"
    assert threading.main_thread().name not in quem, quem
    solta.set()
    assert _esperar(lambda: "valor" in a09._LENTO), "a leitura não voltou ao escaninho"
    assert a09._faixa_lenta({}, []) == valor


def test_as_leituras_baratas_da_09_nao_se_leem_no_fio_da_janela(
        na_janela: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """O `/sys/class/bluetooth` e o arquivo do `HOME` da 09 também vão ao fundo."""
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema as a09
    from hefesto_dualsense4unix.interface.pacotes import em_fundo

    ler, solta, quem = _leitura_presa(2)
    monkeypatch.setattr(a09, "_adaptadores", ler)
    monkeypatch.setattr(a09, "_sessao", lambda: "Wayland")
    monkeypatch.setattr(a09, "proton_fixado", lambda: False)
    monkeypatch.setattr(a09, "_BARATO", {})
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(em_fundo, "_FUNDO_EM_VOO", set())
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", False)
    with pytest.raises(na_janela.AindaNaoChegou):
        a09._leituras_baratas()
    assert _esperar(lambda: quem) and threading.main_thread().name not in quem, quem
    solta.set()
    assert _esperar(lambda: em_fundo.lido("baratas-da-09") is not None)
    assert a09._leituras_baratas()[0] == 2


def test_fora_da_janela_a_09_continua_lendo_na_hora(monkeypatch: pytest.MonkeyPatch) -> None:
    """O contrato das réguas fica: sem a janela, `_LENTO` vazio lê na hora, no fio de quem chama."""
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema as a09

    quem: list[str] = []
    valor: tuple[Any, ...] = ("auto", [], "bateria", "offline", None)

    def ler(*_a: Any, **_k: Any) -> tuple[Any, ...]:
        quem.append(threading.current_thread().name)
        return valor

    monkeypatch.setattr(a09, "_ler_a_faixa_lenta", ler)
    monkeypatch.setattr(a09, "_LENTO", {})
    assert a09._faixa_lenta({}, []) == valor
    assert quem == [threading.current_thread().name]


def test_o_sinal_atravessa_o_pacote_da_09_sem_virar_nao_deu(
        na_janela: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """O `except Exception` do pacote pinta «não deu»; a leitura no ar não é falha e passa."""
    from hefesto_dualsense4unix.interface import pacotes
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema as a09

    ler, solta, _quem = _leitura_presa(("auto", [], "bateria", "offline", None))
    monkeypatch.setattr(a09, "_ler_a_faixa_lenta", ler)
    monkeypatch.setattr(a09, "_LENTO", {})
    monkeypatch.setattr(a09, "_LENTO_EM_VOO", [False])
    try:
        with pytest.raises(na_janela.AindaNaoChegou):
            pacotes.pacote_da_pagina("09-sistema.html", pacotes.Contexto(state={}))
    finally:
        solta.set()


def test_as_conferencias_da_08_nao_se_leem_no_fio_de_quem_pinta(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """As três conferências do `/sys` e do `/proc` voltam pela última leitura, lida num fio."""
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
    from hefesto_dualsense4unix.interface.pacotes import em_fundo

    ler, solta, quem = _leitura_presa(["conferida"])
    monkeypatch.setattr(a08, "_ler_as_conferencias", ler)
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(em_fundo, "_FUNDO_EM_VOO", set())
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", False)
    t0 = time.perf_counter()
    assert a08._conferencias() == []
    assert (time.perf_counter() - t0) < 0.5, "o tique esperou as conferências"
    assert _esperar(lambda: quem) and threading.main_thread().name not in quem, quem
    solta.set()
    assert _esperar(lambda: em_fundo.lido("conferencias") is not None)
    assert a08._conferencias() == ["conferida"]


def test_a_primeira_mesa_do_radio_da_08_nao_se_le_no_fio_de_quem_pinta(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """A varredura do `/sys` dos adaptadores sai do tique; o botão continua relendo na hora."""
    from hefesto_dualsense4unix.integrations import mesa_de_radio
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
    from hefesto_dualsense4unix.interface.pacotes import em_fundo

    ler, solta, quem = _leitura_presa("mesa")
    monkeypatch.setattr(mesa_de_radio, "ler_a_mesa", ler)
    monkeypatch.setattr(a08, "_MESA_DO_RADIO", None)
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(em_fundo, "_FUNDO_EM_VOO", set())
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", False)
    assert a08._mesa_do_radio() is None
    assert _esperar(lambda: quem) and threading.main_thread().name not in quem, quem
    solta.set()
    assert _esperar(lambda: a08._MESA_DO_RADIO == "mesa")
    assert a08._mesa_do_radio() == "mesa"


def test_os_aparelhos_de_entrada_da_08_nao_se_leem_no_fio_de_quem_pinta(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2011-A-CONEXOES-LISTA-O-ACIONADOR-USB-AINDA-NAO-DECLARADO: a varredura sai do tique.

    A linha do aparelho ainda não declarado volta pela última varredura do `/sys/class/input`,
    lida num fio: o tique que pinta a 08 não abre o `/sys`.
    """
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
    from hefesto_dualsense4unix.interface.pacotes import em_fundo
    from hefesto_dualsense4unix.utils import maquina

    pedal = SimpleNamespace(chave="3553:b001:aa", nome="FootSwitch")
    ler, solta, quem = _leitura_presa([pedal])
    monkeypatch.setattr(maquina, "acionadores_possiveis", ler)
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(em_fundo, "_FUNDO_EM_VOO", set())
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", False)
    t0 = time.perf_counter()
    assert a08._os_acionadores_nao_declarados(None, [{"id": "lugar"}]) == []
    assert (time.perf_counter() - t0) < 0.5, "o tique esperou a varredura do /sys"
    assert _esperar(lambda: quem) and threading.main_thread().name not in quem, quem
    solta.set()
    assert _esperar(lambda: em_fundo.lido("acionadores") is not None)
    assert [x["nome"] for x in a08._os_acionadores_nao_declarados(None, [{"id": "lugar"}])] == [
        "FootSwitch"]


def test_a_largada_da_troca_de_pagina_sai_do_fio_da_janela_e_fica_na_fila(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Com a mesa, a largada roda num fio, e o gesto seguinte do controle entra atrás da largada."""
    from hefesto_dualsense4unix.interface import pacotes

    ordem: list[str] = []
    solta = threading.Event()

    def larga(_p: Any) -> None:
        ordem.append(f"largou em {threading.current_thread().name}")
        solta.wait(10)

    monkeypatch.setattr(pacotes, "LARGADAS", [larga])
    uniq = "aa:bb:cc:00:00:01"
    fio = pacotes.largar_o_que_as_abas_seguram(object(), mesa=[{"uniq": uniq}])
    assert fio is not None, "a troca de página largou no fio da janela"
    gesto = pacotes.na_fila([pacotes.fila_do_controle(uniq)], lambda: ordem.append("gesto"),
                            nome="gesto-da-regua")
    assert _esperar(lambda: ordem), "a largada não saiu"
    assert ordem == ["largou em largada"], ordem
    solta.set()
    gesto.join(5)
    assert ordem == ["largou em largada", "gesto"], ordem


def test_a_largada_da_saida_continua_no_fio_de_quem_fecha(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Sem `mesa` e sem fila no ar (o fim da janela), a largada continua na hora."""
    from hefesto_dualsense4unix.interface import pacotes

    quem: list[str] = []
    monkeypatch.setattr(pacotes, "LARGADAS",
                        [lambda _p: quem.append(threading.current_thread().name)])
    assert pacotes.largar_o_que_as_abas_seguram(object()) is None
    assert quem == [threading.current_thread().name]
