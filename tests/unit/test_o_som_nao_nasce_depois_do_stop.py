"""O nó e a ponte do som não nascem depois do stop.

Sprint O-NO-E-A-PONTE-DO-SOM-NAO-NASCEM-DEPOIS-DO-STOP-01. Quem cria (a volta
de reconciliação) e quem derruba (o stop) partilham uma porta: com essa porta
fechada, o gerenciador não ergue nó, e o que a volta sobe depois do `_parar`
desce no mesmo passo, sem entrar nos dicionários. As réguas prendem a volta
num `Event` para o stop cair no meio da volta. Nada de servidor de som de
verdade: o nó, a ponte e o ouvido são dublês que contam o que subiram e o
que desceram.
"""

from __future__ import annotations

import asyncio
import threading
from types import SimpleNamespace
from typing import Any, ClassVar

import pytest

from hefesto_dualsense4unix.daemon.subsystems import alto_falante as mod
from hefesto_dualsense4unix.daemon.subsystems.governador_do_radio import Vaga
from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh

P1, P2, P3, P4 = (f"aa:bb:cc:00:00:0{i}" for i in range(1, 5))
NO_CABO = (P1, P2)
NO_RADIO = (P3, P4)
ESPERA = 5.0


class _Servidor:
    """Os módulos que os nós do Hefesto puseram no servidor de som de mentira."""

    def __init__(self) -> None:
        self.modulos: list[tuple[str, str]] = []

    def do_hefesto(self) -> list[tuple[str, str]]:
        return [m for m in self.modulos if m[0] in ("module-null-sink", "module-loopback")]


class _NoDeMentira:
    """O nó de um controle: no cabo, `module-null-sink` mais o `module-loopback`."""

    def __init__(self, uniq: str, servidor: _Servidor, *, segurar: Any = None) -> None:
        self.uniq = uniq
        self._servidor = servidor
        self._segurar = segurar
        self._meus = [("module-null-sink", uniq)]
        if uniq in NO_CABO:
            self._meus.append(("module-loopback", uniq))
        self.paradas = 0

    def iniciar(self) -> bool:
        if self._segurar is not None:
            self._segurar()
        self._servidor.modulos.extend(self._meus)
        return True

    def parar(self) -> None:
        self.paradas += 1
        self._servidor.modulos = [m for m in self._servidor.modulos if m not in self._meus]


class _PonteDeMentira:
    """A ponte do rádio: o hidraw e a vaga ficam presos enquanto a ponte está no ar."""

    criadas: ClassVar[list[_PonteDeMentira]] = []

    def __init__(self, **kw: Any) -> None:
        self.uniq = str(kw["uniq"])
        self.vaga = kw.get("vaga")
        self.no_ar = False
        self.descidas = 0
        self.motivo = ""

    def subir(self) -> bool:
        _PonteDeMentira.criadas.append(self)
        self.no_ar = True
        return True

    def descer(self, **_kw: Any) -> bool:
        self.no_ar = False
        self.descidas += 1
        return True


class _Ouvido:
    """O ouvido do rádio (Nativo) e o da placa (cabo), pela forma que a volta usa."""

    def __init__(self, **kw: Any) -> None:
        self.uniq = str(kw.get("uniq", ""))
        self.placa = kw.get("placa")
        self.vivo = False
        self.descidas = 0
        self.motivo = ""

    def subir(self) -> bool:
        self.vivo = True
        return True

    def descer(self) -> None:
        self.vivo = False
        self.descidas += 1


class _Governador:
    """O governador com a forma real: toda ponte do rádio pede a própria vaga."""

    ao_autorizar: Any = None

    def iniciar(self) -> None:
        return None

    def pedir_vaga(self, uniq: str, tipo: str) -> Vaga:
        return Vaga(uniq=uniq, adaptador="hci-de-mentira", tipo=tipo)

    def parar(self, *_a: Any, **_k: Any) -> None:
        return None


@pytest.fixture
def mesa(monkeypatch: pytest.MonkeyPatch) -> Any:
    """O servidor de mentira com o som tocando nos nós do P3 e do P4 (rádio)."""
    from tests.unit.test_a_haptica_do_radio_obedece_ao_sinal import ServidorDeSom
    from tests.unit.test_haptica_por_radio_01_a_ponte_troca_de_modo import (
        _EndpointDeMentira,
    )

    servidor = ServidorDeSom()
    for uniq in NO_RADIO:
        servidor.tocar(af.nome_do_sink(uniq), "77")
    monkeypatch.setattr(af, "rodar_pactl", servidor)
    monkeypatch.setattr(af, "a_ponte_do_radio_pode_subir", lambda: (True, ""))
    monkeypatch.setattr(af, "PonteDeSomPorRadio", _PonteDeMentira)
    monkeypatch.setattr(eh, "EndpointDeHaptica", _EndpointDeMentira)
    monkeypatch.setattr(eh, "endpoints_de_pe", lambda *a, **k: {})
    monkeypatch.setattr(eh, "varrer_endpoints_orfaos", lambda *a, **k: None)
    monkeypatch.setattr(mod, "ESPERA_DA_VOLTA_S", 0.05)
    _PonteDeMentira.criadas = []
    return servidor


def _controles() -> list[Any]:
    return [
        mod.ControleNaLista(
            uniq=u,
            caminho=f"/dev/hidraw-de-mentira{i}",
            transporte="usb" if u in NO_CABO else "rádio",
        )
        for i, u in enumerate((P1, P2, P3, P4))
    ]


def test_a_volta_que_passa_do_join_nao_ergue_no_nem_ponte(
    mesa: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A volta presa no `pactl` passa dos 2 s do `join`, e o stop segue sem a volta.

    P1 e P2 no cabo, P3 e P4 no rádio. A volta fica presa na fonte do monitor
    do P3, antes de subir a ponte; o stop passa do `join` e, já descendo o que
    tinha, solta a volta e espera que a volta acabe. A volta não pode deixar ponte nos
    dicionários nem mandar o servidor erguer nó. MORDIDAS: tirar o teste de
    `_parar` em `_casar_as_pontes` deixa a ponte do P3 e a do P4; tirar o
    `fechar()` do começo do `stop` faz o gerenciador erguer os quatro nós,
    com o `module-loopback` do P1 e do P2.
    """
    servidor = _Servidor()
    erguidos: list[str] = []

    def _fabrica(uniq: str) -> _NoDeMentira:
        erguidos.append(uniq)
        return _NoDeMentira(uniq, servidor)

    gerenciador = mod.GerenciadorDeNosDeSom(fabrica=_fabrica)
    na_fonte, solta = threading.Event(), threading.Event()

    def _fonte_presa(id_do_no: str, **kw: Any) -> tuple[Any, Any, str]:
        if not na_fonte.is_set():
            na_fonte.set()
            assert solta.wait(ESPERA), "a régua não soltou a volta"
        return bytes, None, ""

    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _fonte_presa)
    sub = mod.AltoFalanteSubsystem(
        gerenciador=gerenciador,
        fonte_de_controles=_controles,
        daemon=SimpleNamespace(),
        governador=_Governador(),
    )
    volta: dict[str, threading.Thread | None] = {}

    parar_o_governador = _Governador.parar

    def _parar_o_governador(self: Any, *a: Any, **k: Any) -> Any:
        """O passo do stop depois do `join`: a volta sai do `pactl` lento aqui."""
        solta.set()
        thread = volta["thread"]
        if thread is not None:
            thread.join(ESPERA)
        return parar_o_governador(self, *a, **k)

    monkeypatch.setattr(_Governador, "parar", _parar_o_governador)

    async def _cena() -> None:
        await sub.start(SimpleNamespace(controller=None, store=None))
        volta["thread"] = sub._thread
        assert await asyncio.to_thread(na_fonte.wait, ESPERA), "a volta não chegou à fonte"
        await sub.stop()

    asyncio.run(_cena())
    thread = volta["thread"]
    assert thread is not None
    thread.join(ESPERA)
    assert not thread.is_alive(), "a volta não terminou"

    sem_vaga = [p.uniq for p in _PonteDeMentira.criadas if not isinstance(p.vaga, Vaga)]
    assert sem_vaga == [], f"a ponte subiu sem pedir a vaga ao governador: {sem_vaga!r}"
    pontes_no_ar = [p.uniq for p in _PonteDeMentira.criadas if p.no_ar]
    assert pontes_no_ar == [], f"ponte do rádio no ar depois do stop: {pontes_no_ar!r}"
    assert sub._pontes == {}, f"pontes guardadas depois do stop: {sorted(sub._pontes)!r}"
    assert dict(sub._tocadores) == {} and dict(sub._estalos) == {}
    assert dict(sub._ouvidos_do_radio) == {} and dict(sub._ouvidos_das_placas) == {}
    assert servidor.do_hefesto() == [], f"módulos do Hefesto no servidor: {servidor.do_hefesto()!r}"
    assert gerenciador.nos == {}
    assert erguidos == [], f"o gerenciador ergueu nó depois do stop: {erguidos!r}"


def test_o_parar_e_depois_o_reconciliar_nao_ergue_nada() -> None:
    """A reprodução do auditor: `parar()`, depois `reconciliar([...])`.

    MORDIDA: tirar o teste da porta em `reconciliar` e em `_erguer` faz o
    nó subir (e, mesmo descendo em seguida pela descida tardia, o servidor
    recebeu o `load-module`).
    """
    servidor = _Servidor()
    erguidos: list[str] = []

    def _fabrica(uniq: str) -> _NoDeMentira:
        erguidos.append(uniq)
        return _NoDeMentira(uniq, servidor)

    gerenciador = mod.GerenciadorDeNosDeSom(fabrica=_fabrica)
    gerenciador.parar()
    gerenciador.reconciliar(["aabbcc0000ff"])
    gerenciador.reconciliar(_controles())

    assert gerenciador.nos == {}, f"nós de pé depois do parar: {gerenciador.nos!r}"
    assert erguidos == []
    assert servidor.do_hefesto() == []


def test_o_no_cujo_iniciar_termina_depois_do_parar_desce() -> None:
    """O `iniciar` (dois `load-module` no cabo) ainda corre quando o `parar` passa.

    O nó só entraria em `_nos` depois, e o `parar` já o tinha esvaziado: ele
    ficava no servidor, fora do alcance de qualquer stop. MORDIDA: tirar a
    descida do nó tardio.
    """
    servidor = _Servidor()
    entrou, segura = threading.Event(), threading.Event()
    nos: list[_NoDeMentira] = []

    def _segurar() -> None:
        entrou.set()
        assert segura.wait(ESPERA), "a régua não soltou o iniciar"

    def _fabrica(uniq: str) -> _NoDeMentira:
        no = _NoDeMentira(uniq, servidor, segurar=_segurar)
        nos.append(no)
        return no

    gerenciador = mod.GerenciadorDeNosDeSom(fabrica=_fabrica)
    volta = threading.Thread(target=gerenciador.reconciliar, args=([P1],))
    volta.start()
    assert entrou.wait(ESPERA)
    gerenciador.parar()
    segura.set()
    volta.join(ESPERA)
    assert not volta.is_alive()

    assert [n.paradas for n in nos] == [1], "o nó tardio não desceu"
    assert servidor.do_hefesto() == [], f"ficou no servidor: {servidor.do_hefesto()!r}"
    assert gerenciador.nos == {}


def test_o_stop_reabre_no_start_com_o_gerenciador_de_sempre() -> None:
    """A porta fechada pelo stop reabre no start seguinte: o nó volta a nascer."""
    servidor = _Servidor()

    def _fabrica(uniq: str) -> _NoDeMentira:
        return _NoDeMentira(uniq, servidor)

    gerenciador = mod.GerenciadorDeNosDeSom(fabrica=_fabrica)
    gerenciador.parar()
    abrir = getattr(gerenciador, "abrir", None)
    assert callable(abrir), "o gerenciador não tem como reabrir a porta"
    abrir()
    gerenciador.reconciliar([P1, P3])
    assert sorted(gerenciador.nos) == sorted([P1, P3])
    gerenciador.parar()
    assert servidor.do_hefesto() == []


def test_tocador_e_ouvidos_depois_do_parar_nao_ficam(monkeypatch: pytest.MonkeyPatch) -> None:
    """O tocador do rumble e os ouvidos (rádio no Nativo, placa no cabo) não nascem parados.

    MORDIDA: tirar o teste de `_parar` onde a volta guarda o ouvido deixa os
    dois ouvidos no ar e nos dicionários.
    """
    criados: list[_Ouvido] = []

    def _novo(**kw: Any) -> _Ouvido:
        ouvido = _Ouvido(**kw)
        criados.append(ouvido)
        return ouvido

    monkeypatch.setattr(af, "OuvidoDoNo", _novo)
    monkeypatch.setattr(af, "OuvidoDaPlaca", _novo)
    sub = mod.AltoFalanteSubsystem(daemon=SimpleNamespace())
    sub._parar.set()

    assert sub._tocador_do_aparelho("aparelho-1") is None
    assert dict(sub._tocadores) == {}
    sub._casar_os_ouvidos_do_radio({af.nome_do_sink(P3): (P3, 4, "ouvido-som")})
    sub._casar_os_ouvidos_das_placas({P1: "alsa_output.placa-de-mentira"})

    assert dict(sub._ouvidos_do_radio) == {} and dict(sub._ouvidos_das_placas) == {}
    assert [o.vivo for o in criados] == [False] * len(criados)


class _Relogio:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


class _SinoDeMentira:
    """O `_acordar` da volta num relógio de mentira: o `wait` anda o relógio até o prazo ou o
    próximo evento da régua; passado o fim, para a volta."""

    def __init__(self, relogio: _Relogio, sub: Any, fim: float, eventos: list[Any]) -> None:
        self._relogio, self._sub, self._fim = relogio, sub, fim
        self._eventos = sorted(eventos, key=lambda e: e[0])
        self._tocado = False

    def set(self) -> None:
        self._tocado = True

    def clear(self) -> None:
        self._tocado = False

    def is_set(self) -> bool:
        return self._tocado

    def wait(self, falta: float) -> bool:
        if self._tocado:
            return True
        alvo = self._relogio.t + falta
        if self._eventos and self._eventos[0][0] <= min(alvo, self._fim):
            quando, acao = self._eventos.pop(0)
            self._relogio.t = quando
            acao()
            return self._tocado
        if alvo >= self._fim:
            self._relogio.t = self._fim
            self._sub._parar.set()
            return True
        self._relogio.t = alvo
        return False


class _RetratoVivo:
    vivo = True

    def __init__(self) -> None:
        self.marcas: dict[str, int] = {}

    def marca(self, tipos: Any = None) -> int:
        return sum(self.marcas.get(t, 0) for t in (tipos or ()))

    def mudou(self, tipo: str) -> None:
        self.marcas[tipo] = self.marcas.get(tipo, 0) + 1


class _Loja:
    def __init__(self) -> None:
        self.contadores: dict[str, int] = {}

    def bump(self, nome: str, delta: int = 1) -> int:
        self.contadores[nome] = self.contadores.get(nome, 0) + delta
        return self.contadores[nome]


def _a_volta_no_relogio(
    monkeypatch: pytest.MonkeyPatch, eventos: list[Any], *, fim: float = 125.0, prazo: Any = None
) -> tuple[list[float], _Loja, Any, _RetratoVivo]:
    from hefesto_dualsense4unix.integrations import retrato_do_som

    relogio = _Relogio()
    retrato = _RetratoVivo()
    monkeypatch.setattr(retrato_do_som, "RETRATO", retrato)
    monkeypatch.setattr(mod, "time", SimpleNamespace(monotonic=relogio))
    controles: list[Any] = []
    sub = mod.AltoFalanteSubsystem(fonte_de_controles=lambda: list(controles))
    loja = _Loja()
    sub._store = loja
    sub._passos = SimpleNamespace(isolado=lambda _n: _Nada())
    monkeypatch.setattr(sub, "_as_placas_de_agora", lambda: frozenset())
    monkeypatch.setattr(sub, "_a_mesa_do_som_mudou", lambda: False)
    monkeypatch.setattr(sub, "_as_placas_mudaram", lambda: False)
    voltas: list[float] = []
    monkeypatch.setattr(sub, "_reconciliar", lambda _g: voltas.append(relogio.t))
    gerenciador = SimpleNamespace(nos={}, dormir=lambda _s: False, prazo=lambda: prazo)
    sub._gerenciador = gerenciador
    sub._acordar = _SinoDeMentira(relogio, sub, fim, [
        (t, (lambda a=acao: a(sub, retrato, controles))) for t, acao in eventos
    ])
    sub._loop()
    return voltas, loja, sub, retrato


class _Nada:
    def __enter__(self) -> None:
        return None

    def __exit__(self, *_a: Any) -> None:
        return None


def test_sem_evento_a_volta_dorme_e_a_rede_sem_mudanca_e_pulada(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A-VOLTA-DO-SOM-SO-DEPOIS-DO-EVENTO-01, itens 2 e 3: em 125 s sem evento, uma volta (a da
    subida) e as duas redes puladas. MORDIDAS: o `RECONCILIA_S` de volta a 5 s (24 voltas); tirar
    o pulo da rede (3 voltas)."""
    voltas, loja, _sub, _r = _a_volta_no_relogio(monkeypatch, [])
    assert voltas == [0.0]
    assert loja.contadores == {"som.volta.voltas": 1, "som.volta.puladas": 2}


def test_o_evento_do_som_gera_uma_volta_na_hora(monkeypatch: pytest.MonkeyPatch) -> None:
    def _as_saidas_mudaram(sub: Any, retrato: _RetratoVivo, _c: Any) -> None:
        retrato.mudou("sinks")
        sub._acordar.set()

    def _so_um_fluxo(sub: Any, retrato: _RetratoVivo, _c: Any) -> None:
        retrato.mudou("sink-inputs")
        sub._acordar.set()

    def _pedido(sub: Any, _r: Any, _c: Any) -> None:
        sub._acordar_a_volta("mesa")

    voltas, loja, _s, _r = _a_volta_no_relogio(
        monkeypatch, [(30.0, _as_saidas_mudaram), (40.0, _so_um_fluxo), (50.0, _pedido)]
    )
    assert voltas == [0.0, 30.0, 50.0], "o fluxo de um nó do cabo não pede a volta sozinho"
    assert loja.contadores == {"som.volta.voltas": 3, "som.volta.puladas": 1}


def test_a_rede_com_algo_mudado_volta_e_o_prazo_declarado_acorda_na_hora(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _controle_entrou_sem_aviso(_s: Any, _r: Any, controles: list[Any]) -> None:
        controles.append(mod.ControleNaLista(uniq=P1, caminho="/dev/hidraw-x", transporte="usb"))

    voltas, _l, _s, _r = _a_volta_no_relogio(monkeypatch, [(20.0, _controle_entrou_sem_aviso)])
    assert voltas == [0.0, 60.0], "a rede volta quando o que a volta leu mudou"
    voltas, _l, _s, _r = _a_volta_no_relogio(monkeypatch, [], prazo=10.0)
    assert voltas == [0.0, 10.0], "a caixa recusada declarou 10 s; o prazo vencido não repete"


def test_o_sinal_da_placa_do_cabo_nao_acorda_a_volta_e_o_do_radio_acorda() -> None:
    """Item 5. MORDIDA: devolver o `OUVIDO.escutar(self._acordar_a_volta)`."""
    from hefesto_dualsense4unix.integrations.alto_falante_bt import OUVIDO

    sub = mod.AltoFalanteSubsystem(daemon=SimpleNamespace())
    placa = "alsa_output.usb-Sony-placa-de-mentira"
    sub._ouvidos_das_placas = mod.MappingProxyType({P1: SimpleNamespace(placa=placa, vivo=True)})
    sub._acordar.clear()
    OUVIDO.ouvir(placa, True)
    assert not sub._acordar.is_set() and not sub._volta_pedida
    OUVIDO.ouvir(af.nome_do_sink(P3), True)
    assert sub._acordar.is_set() and sub._volta_pedida
    OUVIDO.ouvir(placa, False)
    OUVIDO.ouvir(af.nome_do_sink(P3), False)


def test_a_volta_le_o_sinal_so_nas_pontes_do_radio() -> None:
    """A caracterização do item 5: dentro do serviço de som, o sinal de um nó só se lê no
    ``_casar_as_pontes`` (que só passa pelos controles do rádio) e no ``haptica_no_ar``, fora da
    volta. Um passo novo que leia o sinal reprova aqui, e o item 5 se revê."""
    import ast
    import inspect

    arvore = ast.parse(inspect.getsource(mod.AltoFalanteSubsystem))
    leitores = {
        metodo.name
        for metodo in ast.walk(arvore)
        if isinstance(metodo, ast.FunctionDef)
        for no in ast.walk(metodo)
        if isinstance(no, ast.Attribute) and no.attr in ("_o_no_tem_sinal", "_a_frente_toca")
        and isinstance(no.ctx, ast.Load)
    }
    assert leitores == {"_casar_as_pontes", "haptica_no_ar", "_a_frente_toca"}
    pontes = inspect.getsource(mod.AltoFalanteSubsystem._casar_as_pontes)
    assert "e_radio(" in pontes


def test_a_fonte_escolhida_pede_a_volta() -> None:
    """Com a rede de 60 s, a escolha de Mix ou Efeitos na tela não espera a rede."""
    sub = mod.AltoFalanteSubsystem(daemon=SimpleNamespace())
    sub._acordar.clear()
    assert sub.escolher_a_fonte(P1, af.FONTE_MIX)
    assert sub._acordar.is_set() and sub._volta_pedida
