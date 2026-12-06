"""No Nativo e no Steam Input o laço ouve os gestos, e só o «Próximo modo» age.

O giro da barra da aba Jogar passa pelo Nativo e pelo Steam Input, e a volta é pelo controle: o
`_poll_loop` entrega os botões aos atalhos também com o Modo Nativo ligado, pelo cabo e pelo
rádio, antes de congelar o tique. Os outros atos do gesto esperam o controle voltar ao Hefesto.

MORDIDAS: tirar a chamada de `observar_os_atalhos` do ramo do Nativo no `_poll_loop` deixa o
gravador vazio; tirar o portão do Nativo de `_AtosDoGesto.fazer` deixa o PS + cima trocar de perfil
com o jogo dono do controle.
"""
from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from hefesto_dualsense4unix.core import acoes_do_gesto as ag
from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.daemon.subsystems import hotkey
from hefesto_dualsense4unix.testing import FakeController


def _estado(transporte: str) -> ControllerState:
    return ControllerState(  # type: ignore[call-arg]
        battery_pct=80, connected=True, transport=transporte, l2_raw=0, r2_raw=0)


@pytest.mark.asyncio
@pytest.mark.parametrize("transporte", ["usb", "bt"])
async def test_no_nativo_o_laco_entrega_o_ps_r3_aos_atalhos(
    monkeypatch: pytest.MonkeyPatch, transporte: str,
) -> None:
    monkeypatch.setattr("hefesto_dualsense4unix.daemon.lifecycle.INPUT_GRACE_SEC", 0.0)

    class _Snap:
        buttons_pressed = ["ps", "r3"]  # noqa: RUF012

    fc = FakeController(transport=transporte, states=[  # type: ignore[arg-type]
        _estado(transporte) for _ in range(40)])
    evdev = MagicMock()
    evdev.is_available.return_value = True
    evdev.snapshot.return_value = _Snap()
    fc._evdev = evdev
    daemon = Daemon(
        controller=fc,
        config=DaemonConfig(
            poll_hz=200, ipc_enabled=False, udp_enabled=False,
            autoswitch_enabled=False, mouse_emulation_enabled=False,
            keyboard_emulation_enabled=False,
        ),
    )
    daemon._native_mode = True
    daemon._carregar_o_modo_nativo = lambda: None  # type: ignore[method-assign]
    ouvidos: list[frozenset[str]] = []
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.subsystems.poll.observar_os_atalhos",
        lambda d, botoes, **_k: ouvidos.append(frozenset(botoes)))

    tarefa = asyncio.create_task(daemon.run())
    prazo = time.monotonic() + 5.0
    while daemon.store.counter("input.settling.tick") < 5 and time.monotonic() < prazo:
        await asyncio.sleep(0.005)
    daemon.stop()
    await tarefa

    assert daemon.store.counter("input.settling.tick") >= 5, "o laço não girou no Nativo"
    assert frozenset({"ps", "r3"}) in ouvidos, f"no Nativo ({transporte}) o gesto não foi ouvido"


def _atos(nativo: bool) -> tuple[Any, list[str]]:
    feitos: list[str] = []
    daemon = SimpleNamespace(
        _native_mode=nativo, _maquina=None,
        set_emulation_suppressed=lambda *a, **_k: feitos.append("suspender"),
    )
    atos = hotkey._AtosDoGesto.__new__(hotkey._AtosDoGesto)
    atos.daemon = daemon
    atos._tarefas = set()
    atos._fios = {}
    atos._corrotinas = {
        ag.MODO_SEGUINTE: lambda: feitos.append("modo"),
        ag.PERFIL_SEGUINTE: lambda: feitos.append("perfil+"),
    }
    return atos, feitos


@pytest.mark.parametrize("nativo", [False, True], ids=["hefesto", "nativo"])
def test_no_nativo_so_o_proximo_modo_age(nativo: bool) -> None:
    atos, feitos = _atos(nativo)
    for gesto, faz in (("ps_r3", ag.MODO_SEGUINTE), ("ps_cima", ag.PERFIL_SEGUINTE),
                       ("ps_options", ag.SUSPENDER)):
        atos.fazer(gesto, ag.EscolhaDoGesto(faz), None)
    if nativo:
        assert feitos == ["modo"], feitos
    else:
        assert feitos == ["modo", "perfil+", "suspender"], feitos


@pytest.mark.parametrize(
    ("alvo", "ligar"),
    [(hotkey.MODO_STEAM_INPUT, True), (hotkey.MODO_NATIVO, False),
     (hotkey.MODO_NINTENDO, False), (hotkey.PONTE_DUALSENSE, False)],
)
def test_a_steam_segue_o_modo_do_giro(
    monkeypatch: pytest.MonkeyPatch, alvo: str, ligar: bool,
) -> None:
    """Só o Steam Input põe o jogo da vez na lista; todo outro modo o tira, e o vdf segue pelo dono.

    MORDIDA: trocar o ``ligar`` por ``True`` deixa a Steam com o controle no Nativo.
    """
    from hefesto_dualsense4unix.daemon import launch_env
    from hefesto_dualsense4unix.integrations import steam_input_do_modo

    feitos: list[tuple[str, str, bool]] = []
    monkeypatch.setattr(steam_input_do_modo, "a_vontade",
                        lambda a, lig: feitos.append(("lista", a, lig)) or "adicionado")
    monkeypatch.setattr(steam_input_do_modo, "a_ponte",
                        lambda a, lig, fica=None: feitos.append(("vdf", a, lig)) or ("ok",))
    monkeypatch.setattr(launch_env, "materialize_launch_env", lambda d: None)
    hotkey._a_steam_segue_o_modo(SimpleNamespace(), 4242, alvo)  # type: ignore[arg-type]
    assert feitos == [("lista", "4242", ligar), ("vdf", "4242", ligar)], feitos


def test_sem_jogo_da_vez_a_lista_nao_e_tocada(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import steam_input_do_modo

    monkeypatch.setattr(steam_input_do_modo, "a_vontade",
                        lambda *a: pytest.fail("a lista foi tocada sem jogo da vez"))
    hotkey._a_steam_segue_o_modo(SimpleNamespace(), None, hotkey.MODO_NATIVO)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("do_wrapper", "agora", "antes", "esperado"),
    [(None, "steam_app_4242", None, 4242), (None, "unknown", "steam_app_4242", 4242),
     (None, "firefox", "steam_app_4242", None), (777, "steam_app_4242", None, 777)],
    ids=["em-foco", "leitura-cega", "fora-do-jogo", "wrapper-primeiro"],
)
def test_o_jogo_da_vez_do_gesto_inclui_o_jogo_aberto_sem_o_wrapper(
    monkeypatch: pytest.MonkeyPatch, do_wrapper: int | None, agora: str, antes: str | None,
    esperado: int | None,
) -> None:
    """O jogo aberto pela Steam sem o wrapper também sai da lista no Nativo e entra no Steam Input.

    MORDIDA: devolver só o ``launch_session_appid`` deixa o jogo em foco fora do giro.
    """
    from hefesto_dualsense4unix.daemon import launch_env

    monkeypatch.setattr(launch_env, "launch_session_appid", lambda **_k: do_wrapper)
    daemon = SimpleNamespace(store=SimpleNamespace(
        window_detect_current_class=agora, window_detect_last_class=antes))
    assert hotkey._appid_do_jogo_da_vez(daemon) == esperado  # type: ignore[arg-type]


@pytest.mark.parametrize("transporte", ["usb", "bt"])
@pytest.mark.parametrize("nativo", [False, True], ids=["hefesto", "nativo"])
def test_o_ps_segurado_pelo_laco_suspende_fora_do_nativo_e_cala_no_nativo(
    monkeypatch: pytest.MonkeyPatch, transporte: str, nativo: bool,
) -> None:
    """D-0312-A-SAIDA-DO-MODO-ACESSIVEL-E-O-PS-SEGURADO-POR-2-S: o PS segurado chega pelo laço.

    Fora do Nativo a supressão vira uma vez; no Nativo o gesto é ouvido e a supressão não muda.
    MORDIDAS: desligar o ``on_saida`` no ``start_hotkey_manager`` reprova o caso fora do Nativo;
    deixar a saída furar o portão do Nativo reprova o caso do Nativo.
    """
    from hefesto_dualsense4unix.daemon.subsystems import poll
    from hefesto_dualsense4unix.integrations import desktop_notifications

    avisos: list[bool] = []
    monkeypatch.setattr(desktop_notifications, "notify_emulation_suppressed", avisos.append)
    fc = FakeController(transport=transporte, states=[_estado(transporte)])  # type: ignore[arg-type]
    evdev = MagicMock()
    evdev.is_available.return_value = True
    fc._evdev = evdev
    daemon = Daemon(
        controller=fc,
        config=DaemonConfig(
            poll_hz=60, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
            mouse_emulation_enabled=False, keyboard_emulation_enabled=False,
        ),
    )
    daemon._native_mode = nativo
    hotkey.start_hotkey_manager(daemon)
    eventos = [poll.observar_os_atalhos(daemon, frozenset(), now=0.0)]
    t = 1 / 60
    while t < 3.0:
        eventos.append(poll.observar_os_atalhos(daemon, frozenset({"ps"}), now=t))
        t += 1 / 60
    eventos.append(poll.observar_os_atalhos(daemon, frozenset(), now=t))

    assert eventos.count("ps_saida") == 1, f"o detector não ouviu o PS segurado ({transporte})"
    if nativo:
        assert (daemon._emulation_suppressed, avisos) == (False, []), avisos
    else:
        assert (daemon._emulation_suppressed, avisos) == (True, [True]), avisos


class _LeitorDoLaco:
    """O leitor evdev de mentira; o que perdeu o nó segue com o último retrato, como o real."""

    def __init__(self) -> None:
        self.de_pe = True
        self.botoes: frozenset[str] = frozenset()

    def is_available(self) -> bool:
        return self.de_pe

    def snapshot(self) -> SimpleNamespace:
        return SimpleNamespace(buttons_pressed=self.botoes)


class _HubDoLaco:
    def __init__(self, leitores: dict[str, _LeitorDoLaco]) -> None:
        self._gamepad = leitores

    def entradas(self, uniq: str) -> dict[str, Any] | None:
        leitor = self._gamepad.get(uniq)
        return None if leitor is None else {"buttons": sorted(leitor.snapshot().buttons_pressed)}


_P1, _P2 = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02"


@pytest.mark.parametrize("fonte", ["posto", "coop", "passivo"])
@pytest.mark.parametrize("perde_o_no", [False, True], ids=["lido", "sem-o-no"])
def test_o_ps_segurado_sai_pelo_controle_que_o_segura_em_toda_fonte_do_laco(
    monkeypatch: pytest.MonkeyPatch, fonte: str, perde_o_no: bool,
) -> None:
    """A saída sai na soltura do P2 do co-op e do passivo como na do P1; sem o nó, nada.

    MORDIDAS: o ``lido`` só do primeiro controle da mão deixa o P2 sem saída; o ``lido`` sempre
    verdadeiro deixa o retrato velho do leitor que perdeu o nó disparar.
    """
    from hefesto_dualsense4unix.daemon.subsystems import poll
    from hefesto_dualsense4unix.integrations.hotkey_daemon import HotkeyManager, quem_faz_o_gesto

    monkeypatch.setattr(poll, "observar_o_gesto_da_vaga", lambda *_a: None)
    quem = _P1 if fonte == "posto" else _P2
    leitor, outro = _LeitorDoLaco(), _LeitorDoLaco()
    jogadores = {_P2: SimpleNamespace(reader=leitor)} if fonte == "coop" else {}
    feitos: list[str | None] = []
    daemon = SimpleNamespace(
        controller=SimpleNamespace(
            primary_uniq=_P1, alvos_conectados=lambda: {"a": _P1, "b": _P2},
            _evdev=leitor if fonte == "posto" else outro),
        _coop_manager=SimpleNamespace(
            _players=jogadores,
            live_snapshots=lambda: {m: j.reader.snapshot() for m, j in jogadores.items()},
            numeros_de_jogador=lambda: dict.fromkeys(jogadores, 2)),
        _garantir_sensor_hub=lambda: _HubDoLaco({_P2: leitor} if fonte == "passivo" else {}),
        _hotkey_manager=HotkeyManager(on_saida=lambda: feitos.append(quem_faz_o_gesto())),
    )

    def tique(t: float) -> None:
        poll.observar_os_atalhos(daemon, poll.evdev_buttons_once(daemon), now=t)

    tique(0.0)
    leitor.botoes = frozenset({"ps"})
    if perde_o_no:
        leitor.de_pe = False
    t = 1 / 60
    while t < 2.5:
        tique(t)
        t += 1 / 60
    assert feitos == [], (fonte, "a saída disparou com o PS ainda apertado", feitos)
    leitor.botoes = frozenset()
    tique(t)

    assert feitos == ([] if perde_o_no else [quem]), (fonte, feitos)
