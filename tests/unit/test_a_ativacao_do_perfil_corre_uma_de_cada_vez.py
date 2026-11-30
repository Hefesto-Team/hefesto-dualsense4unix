"""A ativação do perfil corre uma de cada vez, e a escolha é relida dentro da vez.

A-ATIVACAO-DO-PERFIL-CORRE-UMA-DE-CADA-VEZ-01: uma `RLock` do processo cobre `_ativar`, e o
`so_se` de `activate` é relido dentro da trava. Mordidas: sem o `with _TRAVA_DA_ATIVACAO` os casos
1, 2b, 3 e 3b reprovam; com `Lock` no lugar da `RLock` o caso 4 trava no prazo; sem o
`so_se` do restore o caso 3 reprova; sem o `so_se` de `start_eventos_do_perfil` o caso 5.
"""
from __future__ import annotations

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.profiles import manager as manager_module
from hefesto_dualsense4unix.profiles.manager import (
    OutraAtivacaoEntrouError,
    ProfileManager,
)
from hefesto_dualsense4unix.testing import FakeController

PASSOS = (
    "apply",
    "apply_keyboard",
    "apply_button_actions",
    "apply_remapeamento",
    "apply_movimento",
    "apply_acessibilidade",
    "apply_emulation",
)
PRAZO_S = 10.0


class _Registro:
    """O que os dublês anotam: `(perfil, passo)` na ordem em que os passos rodaram."""

    def __init__(self) -> None:
        self.passos: list[tuple[str, str]] = []
        self.trava = threading.Lock()
        self.prende: tuple[str, str] | None = None
        self.dentro = threading.Event()
        self.solta = threading.Event()
        self.durante: Any = None

    def anotar(self, perfil: str, passo: str) -> None:
        with self.trava:
            self.passos.append((perfil, passo))
        if self.prende == (perfil, passo):
            self.dentro.set()
            assert self.solta.wait(PRAZO_S), "ninguém soltou o passo preso"
        if self.durante is not None and passo == "apply":
            self.durante(perfil)


class _GerenteDeMentira(ProfileManager):
    """O gerente de verdade com os `apply_*` trocados por anotações (sem aparelho nenhum)."""

    registro: _Registro


def _passo(nome: str) -> Any:
    def passo(self: _GerenteDeMentira, profile: Any, *_a: Any, **_k: Any) -> None:
        self.registro.anotar(profile.name, nome)

    return passo


for _nome in PASSOS:
    setattr(_GerenteDeMentira, _nome, _passo(_nome))


@pytest.fixture()
def registro(monkeypatch: pytest.MonkeyPatch) -> _Registro:
    """Um registro novo, o perfil lido de mentira e o gerente de mentira no lugar do real."""
    novo = _Registro()
    _GerenteDeMentira.registro = novo

    def lido(nome: str) -> tuple[Any, Any]:
        return SimpleNamespace(name=nome), SimpleNamespace(name=nome, priority=0)

    monkeypatch.setattr(manager_module, "_o_perfil_lido", lido)
    monkeypatch.setattr(manager_module, "_gatilhos_recusados", lambda _p: [])
    monkeypatch.setattr(manager_module, "ProfileManager", _GerenteDeMentira)
    return novo


def _gerente(store: StateStore) -> _GerenteDeMentira:
    return _GerenteDeMentira(controller=FakeController(), store=store)


def _por_perfil(passos: list[tuple[str, str]]) -> list[str]:
    """A ordem em que os perfis aparecem, colapsando as corridas seguidas do mesmo perfil."""
    ordem: list[str] = []
    for perfil, _ in passos:
        if not ordem or ordem[-1] != perfil:
            ordem.append(perfil)
    return ordem


def _em_fio(alvo: Any, *args: Any, **kwargs: Any) -> threading.Thread:
    fio = threading.Thread(target=alvo, args=args, kwargs=kwargs, daemon=True)
    fio.start()
    return fio


def test_caso_1_duas_ativacoes_de_perfis_diferentes_nao_se_intercalam(registro: _Registro) -> None:
    """Dois fios, duas instâncias, um perfil preso no `apply_keyboard`: as cadeias não se cruzam."""
    store = StateStore()
    registro.prende = ("alfa", "apply_keyboard")
    primeiro = _em_fio(_gerente(store).activate, "alfa", origin="autoswitch")
    assert registro.dentro.wait(PRAZO_S)
    segundo = _em_fio(_gerente(store).activate, "beta", origin="system")
    segundo.join(0.5)
    with registro.trava:
        entrou_antes_da_hora = [p for p in registro.passos if p[0] == "beta"]
    registro.solta.set()
    primeiro.join(PRAZO_S)
    segundo.join(PRAZO_S)
    assert not primeiro.is_alive() and not segundo.is_alive()
    assert entrou_antes_da_hora == [], "o segundo entrou no meio da cadeia do primeiro"
    assert registro.passos == [("alfa", p) for p in PASSOS] + [("beta", p) for p in PASSOS]
    assert _por_perfil(registro.passos) == ["alfa", "beta"]
    assert store.active_profile == "beta"


def test_caso_1b_o_perfil_ativo_e_o_do_ultimo_apply_emulation(registro: _Registro) -> None:
    """Em corrida de muitos fios, `active_profile` é o perfil do ÚLTIMO `apply_emulation`."""
    store = StateStore()
    nomes = [f"perfil{i}" for i in range(6)]
    fios = [_em_fio(_gerente(store).activate, nome, origin="autoswitch") for nome in nomes]
    for fio in fios:
        fio.join(PRAZO_S)
    assert not any(fio.is_alive() for fio in fios)
    cadeias = _por_perfil(registro.passos)
    assert sorted(cadeias) == sorted(nomes), "alguma cadeia foi cortada ao meio por outra"
    ultimos = [p for p in registro.passos if p[1] == "apply_emulation"]
    assert store.active_profile == ultimos[-1][0]


def test_caso_2_o_so_se_falso_nao_aplica_nada(registro: _Registro) -> None:
    store = StateStore()
    with pytest.raises(OutraAtivacaoEntrouError):
        _gerente(store).activate("alfa", origin="system", so_se=lambda: False)
    assert registro.passos == []
    assert store.active_profile is None
    _gerente(store).activate("alfa", origin="system", so_se=lambda: True)
    assert store.active_profile == "alfa"
    assert [p for _n, p in registro.passos] == list(PASSOS)


def test_caso_2b_o_so_se_e_relido_dentro_da_vez_e_nao_antes(registro: _Registro) -> None:
    """Quem espera a vez lê a guarda DEPOIS de a anterior terminar, nunca antes."""
    store = StateStore()
    registro.prende = ("alfa", "apply_keyboard")
    leituras: list[str | None] = []

    def guarda() -> bool:
        leituras.append(store.active_profile)
        return store.active_profile is None

    primeiro = _em_fio(_gerente(store).activate, "alfa", origin="autoswitch")
    assert registro.dentro.wait(PRAZO_S)
    erros: list[BaseException] = []

    def segundo_pede() -> None:
        try:
            _gerente(store).activate("beta", origin="system", so_se=guarda)
        except OutraAtivacaoEntrouError as exc:
            erros.append(exc)

    segundo = _em_fio(segundo_pede)
    segundo.join(0.5)
    assert leituras == [], "a guarda foi lida antes de a vez chegar"
    registro.solta.set()
    primeiro.join(PRAZO_S)
    segundo.join(PRAZO_S)
    assert leituras == ["alfa"]
    assert len(erros) == 1
    assert {n for n, _p in registro.passos} == {"alfa"}
    assert store.active_profile == "alfa"


def test_caso_3_o_restore_e_o_perfil_de_controle_conectado_terminam_com_um_so(
    registro: _Registro, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pool de dois fios, o evento preso no meio: fica o do evento, inteiro; o restore sai."""
    from hefesto_dualsense4unix.daemon import connection
    from hefesto_dualsense4unix.daemon.subsystems.eventos_do_perfil import EventosDoPerfil

    store = StateStore()
    daemon = SimpleNamespace(
        controller=SimpleNamespace(), store=store, _native_mode=False, _keyboard_device=None,
        appid_em_cena=None, bus=None,
    )
    pool = ThreadPoolExecutor(max_workers=2)

    async def run_blocking(fn: Any, *args: Any) -> Any:
        return await asyncio.get_running_loop().run_in_executor(pool, fn, *args)

    daemon._run_blocking = run_blocking
    monkeypatch.setattr(connection, "_o_nome_que_o_boot_restaura", lambda *_a, **_k: "alfa")
    motor = EventosDoPerfil(daemon, lambda _n: None, lambda: [])  # type: ignore[arg-type,return-value]
    pedidos: list[tuple[str, str, str]] = []
    original = ProfileManager._ativar

    def ativar_anotado(self: Any, name: str, **kw: Any) -> Any:
        try:
            feito = original(self, name, **kw)
        except OutraAtivacaoEntrouError:
            pedidos.append((name, kw["origin"], "barrada"))
            raise
        pedidos.append((name, kw["origin"], "entrou"))
        return feito

    monkeypatch.setattr(_GerenteDeMentira, "_ativar", ativar_anotado)
    falhas: list[BaseException] = []

    def restaurar() -> None:
        try:
            asyncio.run(connection.restore_last_profile(daemon))
        except BaseException as erro:
            falhas.append(erro)

    registro.prende = ("beta", "apply_keyboard")
    evento = pool.submit(
        _gerente(store).activate, "beta", origin="autoswitch",
        so_se=lambda: motor.pode_entrar("beta"),
    )
    assert registro.dentro.wait(PRAZO_S)
    restore = _em_fio(restaurar)
    restore.join(0.5)
    with registro.trava:
        do_restore_antes = [p for p in registro.passos if p[0] == "alfa"]
    registro.solta.set()
    evento.result(PRAZO_S)
    restore.join(PRAZO_S)
    pool.shutdown(wait=True)
    assert not restore.is_alive()
    assert not falhas, falhas
    assert pedidos == [("beta", "autoswitch", "entrou"), ("alfa", "system", "barrada")], (
        "o restore não chegou à ativação, ou não saiu pela guarda dentro da vez"
    )
    assert do_restore_antes == []
    assert registro.passos == [("beta", p) for p in PASSOS], "só o perfil do evento, inteiro"
    assert store.active_profile == "beta"


def test_caso_3b_a_ordem_inversa_o_evento_troca_a_escolha_que_entrou_primeiro(
    registro: _Registro,
) -> None:
    """A escolha entra primeiro e inteira; o evento, que a vez traz depois, a troca (ele pede)."""
    from hefesto_dualsense4unix.daemon.subsystems.eventos_do_perfil import EventosDoPerfil

    store = StateStore()
    daemon = SimpleNamespace(store=store, appid_em_cena=None)
    motor = EventosDoPerfil(daemon, lambda _n: None, lambda: [])  # type: ignore[arg-type,return-value]
    registro.prende = ("alfa", "apply_keyboard")
    primeiro = _em_fio(_gerente(store).activate, "alfa", origin="system")
    assert registro.dentro.wait(PRAZO_S)
    segundo = _em_fio(
        _gerente(store).activate, "beta", origin="autoswitch",
        so_se=lambda: motor.pode_entrar("beta"),
    )
    segundo.join(0.5)
    registro.solta.set()
    primeiro.join(PRAZO_S)
    segundo.join(PRAZO_S)
    assert _por_perfil(registro.passos) == ["alfa", "beta"]
    assert store.active_profile == "beta"


def test_caso_4_a_trava_e_reentrante_o_reaplicar_dentro_da_ativacao_nao_trava(
    registro: _Registro,
) -> None:
    """`apagar_o_freestyle` e `reaplicar` entram em `_ativar`: no mesmo fio, a trava reentra."""
    store = StateStore()
    gerente = _gerente(store)
    chamou = threading.Event()

    def no_meio(perfil: str) -> None:
        if perfil == "alfa" and not chamou.is_set():
            chamou.set()
            gerente.reaplicar("beta")

    registro.durante = no_meio
    fio = _em_fio(gerente.activate, "alfa", origin="autoswitch")
    fio.join(PRAZO_S)
    assert not fio.is_alive(), "a trava não reentrou: deadlock no mesmo fio"
    assert store.active_profile == "alfa"
    assert ("beta", "apply_emulation") in registro.passos


def test_caso_5_o_motor_de_eventos_passa_a_guarda_ao_activate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`start_eventos_do_perfil` liga o `so_se` ao `pode_entrar` do motor."""
    from hefesto_dualsense4unix.daemon.subsystems import eventos_do_perfil as modulo

    chamadas: list[tuple[str, str, Any]] = []

    class _Gerente:
        def activate(self, nome: str, *, origin: str, so_se: Any = None) -> None:
            chamadas.append((nome, origin, so_se))

    monkeypatch.setattr(manager_module, "gerente_do_daemon", lambda *_a, **_k: _Gerente())

    async def parado(self: Any) -> None:
        return None

    monkeypatch.setattr(modulo.EventosDoPerfil, "ouvir_as_conexoes", parado)
    monkeypatch.setattr(modulo.EventosDoPerfil, "perguntar_os_comandos", parado)
    store = SimpleNamespace(
        active_profile="outro", native_mode_active=False,
        manual_profile_lock_active=lambda _t: False,
    )

    async def run_blocking(fn: Any, *args: Any) -> Any:
        return fn(*args)

    daemon = SimpleNamespace(
        store=store, appid_em_cena=None, _run_blocking=run_blocking, _tasks=[], bus=None,
    )

    async def pedir() -> None:
        modulo.start_eventos_do_perfil(daemon)
        for tarefa in daemon._tasks:
            await tarefa
        await daemon._eventos_do_perfil._ativar("evento")

    asyncio.run(pedir())
    assert len(chamadas) == 1
    nome, origem, so_se = chamadas[0]
    assert (nome, origem) == ("evento", "autoswitch")
    assert callable(so_se), "o perfil de evento não passou a guarda `so_se`"
    assert so_se() is True
    store.active_profile = "evento"
    assert so_se() is False
    store.active_profile = "outro"
    store.manual_profile_lock_active = lambda _t: True
    assert so_se() is False


def test_caso_5b_o_erro_tipado_do_so_se_sai_calado_no_motor() -> None:
    from hefesto_dualsense4unix.daemon.subsystems.eventos_do_perfil import EventosDoPerfil

    store = SimpleNamespace(
        active_profile="outro", native_mode_active=False,
        manual_profile_lock_active=lambda _t: False,
    )
    daemon = SimpleNamespace(store=store, appid_em_cena=None)

    async def barrada(_nome: str) -> None:
        raise OutraAtivacaoEntrouError("outra entrou")

    motor = EventosDoPerfil(daemon, barrada, lambda: [])
    assert asyncio.run(motor._entrar(SimpleNamespace(name="evento"), "controle_conectado")) is False
