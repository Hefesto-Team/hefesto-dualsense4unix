from __future__ import annotations

import asyncio
import threading
from types import MethodType, SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import connection as cn
from hefesto_dualsense4unix.daemon import lifecycle as lc
from hefesto_dualsense4unix.daemon.subsystems import hotkey as hk
from hefesto_dualsense4unix.daemon.subsystems.vigia_do_laco import POOL_DE_FUNDO, PoolQueDizQuem
from hefesto_dualsense4unix.integrations.eleicao_de_microfone import ResultadoDaEleicao

_TETO_DA_ESPERA_S = 0.5
_OS_OUTROS_LACOS = ("sinal_do_jogo", "steam_jogo", "som_do_sistema", "luz_do_mic")
_JOGADORES = [f"aa:bb:cc:00:00:0{n}" for n in range(1, 5)]
_FIO_DO_FUNDO = "hefesto-fundo"


class _SentinelaPresa:
    def __init__(self) -> None:
        self.entrou = threading.Event()
        self.solta = threading.Event()

    def sondar(self, nos: list[str], agora: float, *, forcar: bool) -> Any:
        self.entrou.set()
        self.solta.wait(5)
        return SimpleNamespace(algum=False, pids=lambda no: []), ()


def _daemon_de_mentira() -> Any:
    controle = SimpleNamespace(
        consumir_pinturas_de_lightbar=lambda: 1,
        nos_hidraw_por_uniq=lambda: {"aa:bb:cc:00:00:01": "/dev/hidraw-de-mentira"},
    )
    daemon = SimpleNamespace(
        controller=controle,
        is_native_mode=lambda: False,
        _executor_de_fundo=None,
        _is_stopping=lambda: False,
    )
    daemon._run_fundo = MethodType(lc.Daemon._run_fundo, daemon)
    return daemon


def test_um_trabalho_lento_por_laco_nao_segura_o_resto_do_fundo(monkeypatch: pytest.MonkeyPatch) -> None:
    sentinela = _SentinelaPresa()
    monkeypatch.setattr(cn, "sentinela_de_escritor_cru_de", lambda daemon: sentinela)
    daemon = _daemon_de_mentira()

    async def _cenario() -> float:
        sonda = asyncio.create_task(cn.vigiar_escritor_cru(daemon, forcar=True))
        assert await asyncio.to_thread(sentinela.entrou.wait, 2)
        presos = [asyncio.create_task(daemon._run_fundo(sentinela.solta.wait, 5))
                  for _ in _OS_OUTROS_LACOS]
        await asyncio.sleep(0.05)
        laco = asyncio.get_running_loop()
        comeco = laco.time()
        assert await asyncio.wait_for(daemon._run_fundo(lambda: 0.5), 2) == 0.5
        espera = laco.time() - comeco
        sentinela.solta.set()
        assert await sonda == 0
        assert all(await asyncio.gather(*presos))
        return espera

    try:
        espera = asyncio.run(_cenario())
    finally:
        sentinela.solta.set()
        if daemon._executor_de_fundo is not None:
            daemon._executor_de_fundo.shutdown(wait=True)
    assert espera < _TETO_DA_ESPERA_S
    janela = daemon._executor_de_fundo.colher_a_janela()
    assert janela[f"poll.{POOL_DE_FUNDO}.lentas"] == 0


class _SomPreso:
    def __init__(self) -> None:
        self.entrou = threading.Event()
        self.solta = threading.Event()
        self.fios: list[str] = []
        self.pico = 0
        self.eleito: str | None = None
        self.fonte_do_eleito: str | None = None
        self._dentro = 0
        self._trava = threading.Lock()

    def _falar_com_o_som(self) -> None:
        with self._trava:
            self.fios.append(threading.current_thread().name)
            self._dentro += 1
            self.pico = max(self.pico, self._dentro)
        self.entrou.set()
        self.solta.wait(5)
        with self._trava:
            self._dentro -= 1

    def eleger_o_controle(self, uniq: str, conectados: list[str]) -> ResultadoDaEleicao:
        self._falar_com_o_som()
        self.eleito = uniq
        return ResultadoDaEleicao(ok=True, ativo="fonte")

    def passar_o_padrao(
        self, no_ar: list[str], conectados: list[str], calou: str | None = None
    ) -> ResultadoDaEleicao:
        self._falar_com_o_som()
        return ResultadoDaEleicao(ok=True)


def _daemon_dos_dois_pools(som: _SomPreso) -> Any:
    luzes: list[tuple[bool, str | None]] = []
    controle = SimpleNamespace(
        describe_controllers=lambda: [{"uniq": uniq} for uniq in _JOGADORES],
        set_mic_led=lambda aceso, uniq=None: luzes.append((aceso, uniq)),
    )
    daemon = SimpleNamespace(
        controller=controle,
        luzes=luzes,
        _eleitor_de_microfone=som,
        _executor=PoolQueDizQuem(max_workers=2, thread_name_prefix="hefesto-hid"),
        _executor_de_fundo=None,
        _is_stopping=lambda: False,
    )
    daemon._run_blocking = MethodType(lc.Daemon._run_blocking, daemon)
    daemon._run_fundo = MethodType(lc.Daemon._run_fundo, daemon)
    return daemon


def _fechar_os_pools(daemon: Any) -> None:
    daemon._executor.shutdown(wait=True)
    if daemon._executor_de_fundo is not None:
        daemon._executor_de_fundo.shutdown(wait=True)


@pytest.mark.parametrize("quantos", [1, 2, 3, 4])
def test_a_escolha_do_microfone_presa_no_som_nao_segura_a_escrita_no_controle(quantos: int) -> None:
    som = _SomPreso()
    daemon = _daemon_dos_dois_pools(som)
    jogadores = _JOGADORES[:quantos]

    async def _cenario() -> tuple[float, list[ResultadoDaEleicao]]:
        gestos = [asyncio.create_task(hk._eleger_ou_devolver(daemon, uniq, False))
                  for uniq in jogadores]
        assert await asyncio.to_thread(som.entrou.wait, 2)
        await asyncio.sleep(0.05)
        laco = asyncio.get_running_loop()
        comeco = laco.time()
        assert await asyncio.wait_for(daemon._run_blocking(lambda: 7), 2) == 7
        espera = laco.time() - comeco
        som.solta.set()
        return espera, list(await asyncio.gather(*gestos))

    try:
        espera, resultados = asyncio.run(_cenario())
    finally:
        som.solta.set()
        _fechar_os_pools(daemon)
    assert espera < _TETO_DA_ESPERA_S
    assert daemon._executor.colher_a_janela()["poll.pool.lentas"] == 0
    assert len(som.fios) == quantos
    assert all(fio.startswith(_FIO_DO_FUNDO) for fio in som.fios)
    assert som.pico == 1
    assert all(resultado.ok for resultado in resultados)
    assert sorted(daemon.luzes) == sorted((True, uniq) for uniq in jogadores)


def test_o_que_fala_com_o_som_no_gesto_do_microfone_roda_no_fundo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    som = _SomPreso()
    som.solta.set()
    daemon = _daemon_dos_dois_pools(som)
    fios: dict[str, str] = {}
    gravada = "hefesto_mic_aabbcc000002"

    def _espiar(nome: str, resposta: Any) -> Any:
        def _espiao(*_args: Any) -> Any:
            fios[nome] = threading.current_thread().name
            return resposta

        return _espiao

    monkeypatch.setattr(hk, "_o_herdeiro_e_de_quem_esta_no_ar", _espiar("herdeiro", True))
    monkeypatch.setattr(hk, "_a_escolha_gravada_e_deste_controle", _espiar("gravada", gravada))
    no_ar = hk._no_ar_da_sessao(daemon)
    for uniq in _JOGADORES:
        no_ar.entrou(uniq)

    async def _cenario() -> None:
        assert (await hk._passar_o_padrao_ou_devolver(daemon, som, no_ar, _JOGADORES[0])).ok
        fios["quem_calou"] = som.fios[-1]
        morto = await hk.passar_o_padrao_do_no_morto(
            daemon, som, None, herdeiro_e_de_controle=False
        )
        assert morto is not None and morto.ok
        fios["no_morto"] = som.fios[-1]
        assert await hk.passar_o_padrao_do_no_morto(
            daemon, som, "hefesto_mic_voz_aabbcc000003", herdeiro_e_de_controle=True
        ) is None
        assert await hk._a_escolha_gravada_e_deste(daemon, _JOGADORES[1]) == gravada

    try:
        asyncio.run(_cenario())
    finally:
        _fechar_os_pools(daemon)
    assert len(som.fios) == 2
    assert sorted(fios) == ["gravada", "herdeiro", "no_morto", "quem_calou"]
    assert {nome: fio.startswith(_FIO_DO_FUNDO) for nome, fio in fios.items()} == dict.fromkeys(fios, True)
    assert daemon._executor.colher_a_janela()["poll.pool.lentas"] == 0


def test_o_disco_do_ato_do_microfone_grava_no_fundo(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.utils import maquina

    daemon = _daemon_dos_dois_pools(_SomPreso())
    gravados: list[tuple[str, str, bool]] = []
    monkeypatch.setattr(
        maquina, "gravar_o_mudo_do_microfone",
        lambda chave, mudo: gravados.append((threading.current_thread().name, chave, mudo)) or True)
    feita = SimpleNamespace(feita=True)
    ato: Any = SimpleNamespace(
        uniq=_JOGADORES[1], ligado=False, canal_no_sistema=feita, firmware=feita)
    try:
        asyncio.run(hk._o_disco_guarda_o_ato(daemon, ato))
    finally:
        _fechar_os_pools(daemon)
    assert [(chave, mudo) for _, chave, mudo in gravados] == [
        (maquina.chave_do_controle(_JOGADORES[1]), True)]
    assert gravados[0][0].startswith(_FIO_DO_FUNDO), (
        f"o disco do mudo rodou em {gravados[0][0]}, o pool que escreve no controle")
    assert daemon._executor.colher_a_janela()["poll.pool.lentas"] == 0
