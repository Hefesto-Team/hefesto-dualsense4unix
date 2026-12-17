from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest
import structlog

from hefesto_dualsense4unix.core import escritor_cru as ec
from hefesto_dualsense4unix.daemon import connection as conn
from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from tests.unit.apoio_a_haptica_por_audio_e_o_alto_falante_chegam_ao_radio import (
    FORJA,
    MESA,
    MOTOR,
    VOZ,
    Mesa,
    no_do,
)
from tests.unit.apoio_steam_no_fisico_01_o_sequestro_se_corrige_em_um_segundo import (
    JOGO,
    _Controle,
    _daemon,
    _Mesa,
)

NOS = tuple(f"/dev/hidraw{40 + i}" for i in range(4))
UNIQS = tuple(f"aabbcc00003{i}" for i in range(1, 5))


def _daemon_real(*, nativo: bool) -> Any:
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
    from hefesto_dualsense4unix.testing import FakeController

    daemon = Daemon(controller=FakeController(), config=DaemonConfig())
    daemon._native_mode = nativo
    assert daemon.is_native_mode() is nativo
    return daemon


class _Governador:
    def __init__(self) -> None:
        self.pedidos: list[tuple[str, str]] = []

    def pedir_vaga(self, uniq: str, tipo: str) -> Any:
        from hefesto_dualsense4unix.daemon.subsystems.governador_do_radio import (
            MOTIVO_CHEIO,
            Recusa,
        )

        self.pedidos.append((uniq, tipo))
        return Recusa(uniq, "", tipo, MOTIVO_CHEIO)


@pytest.fixture
def sala(monkeypatch: pytest.MonkeyPatch) -> Any:
    m = Mesa(monkeypatch)
    yield m
    for ouvido in list(getattr(m.sub, "_ouvidos_do_radio", {}).values()):
        ouvido.descer()
    m.fechar()


def _voltas(sala: Mesa, n: int = 3) -> None:
    for _ in range(n):
        sala.volta()
        time.sleep(0.05)


@pytest.mark.parametrize("n", [1, 2, 3, 4], ids=["P1", "P1-P2", "P1-P3", "P1-P4"])
def test_no_nativo_o_fluxo_mudo_nao_sobe_ponte_nem_pede_vaga(sala: Mesa, n: int) -> None:
    quem = MESA[:n]
    sala.sub._daemon = _daemon_real(nativo=True)
    governador = _Governador()
    sala.sub.governador = governador
    sala.abrir_a_sala(*quem)
    _voltas(sala)
    assert governador.pedidos == [], (
        f"no Nativo o fluxo mudo pediu vaga ao rádio: {governador.pedidos}"
    )
    assert sala.sub._pontes == {}, f"subiu ponte sem som do jogo: {sorted(sala.sub._pontes)}"
    assert sala.canos == [], "abriu o hidraw sem som do jogo"


def test_no_nativo_a_ponte_sobe_quando_o_jogo_toca_e_so_a_de_quem_toca(sala: Mesa) -> None:
    sala.sub._daemon = _daemon_real(nativo=True)
    sala.abrir_a_sala(*MESA)
    _voltas(sala, 2)
    assert sala.sub._pontes == {}
    sala.fonte(no_do(MESA[1])).quadro = MOTOR
    sala.fonte(af.nome_do_sink(MESA[2])).quadro = VOZ
    sala.esperar(no_do(MESA[1]), True)
    sala.esperar(af.nome_do_sink(MESA[2]), True)
    _voltas(sala, 2)
    assert sorted(sala.sub._pontes) == sorted([MESA[1], MESA[2]])
    sala.esperar_o_fio(MESA[1], som=False, haptica=True)
    sala.esperar_o_fio(MESA[2], som=True, haptica=False)


def test_no_nativo_quem_tem_ponte_nao_tem_ouvido_e_o_fluxo_fechado_solta_o_ouvido(
    sala: Mesa,
) -> None:
    sala.sub._daemon = _daemon_real(nativo=True)
    sala.abrir_a_sala(MESA[0], MESA[1])
    _voltas(sala, 2)
    ouvidos = dict(sala.sub._ouvidos_do_radio)
    assert ouvidos, "no Nativo, o fluxo mudo não ganhou ouvido: a ponte nunca subiria"
    assert all(o.vivo for o in ouvidos.values())
    sala.fonte(no_do(MESA[0])).quadro = MOTOR
    sala.esperar(no_do(MESA[0]), True)
    for _ in range(20):
        sala.volta()
        if MESA[0] in sala.sub._pontes:
            break
        time.sleep(0.05)
    assert MESA[0] in sala.sub._pontes
    assert not [n for n, o in sala.sub._ouvidos_do_radio.items() if o.uniq == MESA[0]], (
        "a ponte subiu e o ouvido do mesmo controle ficou de pé na mesma volta"
    )
    sala.servidor.calar(FORJA)
    _voltas(sala, 2)
    assert dict(sala.sub._ouvidos_do_radio) == {}
    for ouvido in ouvidos.values():
        assert not ouvido.vivo, "o ouvido do fluxo que fechou ficou de pé"


def test_fora_do_nativo_a_ponte_segue_subindo_pelo_fluxo(sala: Mesa) -> None:
    sala.sub._daemon = _daemon_real(nativo=False)
    sala.abrir_a_sala(MESA[0])
    _voltas(sala, 1)
    assert MESA[0] in sala.sub._pontes
    assert dict(sala.sub._ouvidos_do_radio) == {}


ORDENS = ((0,), (2, 0), (3, 1, 0), (1, 3, 0, 2))


def _ate_subir(sala: Mesa, uniq: str) -> None:
    for _ in range(40):
        sala.volta()
        if uniq in sala.sub._pontes:
            return
        time.sleep(0.05)
    raise AssertionError(f"a ponte de {uniq} não subiu com o sinal")


@pytest.mark.parametrize("ordem", ORDENS, ids=["P1", "P3-P1", "P4-P2-P1", "P2-P4-P1-P3"])
def test_fora_do_nativo_o_fluxo_que_abre_e_fecha_mudo_nao_faz_a_ponte_subir_e_cair_em_laco(
    sala: Mesa, ordem: tuple[int, ...]
) -> None:
    sala.sub._daemon = _daemon_real(nativo=False)
    quem = [MESA[i] for i in ordem]
    for _ in range(5):
        sala.abrir_a_sala(*quem)
        _voltas(sala, 1)
        sala.servidor.calar(FORJA)
        _voltas(sala, 1)
    assert len(sala.canos) == len(quem), (
        f"o fluxo mudo que abre e fecha subiu a ponte {len(sala.canos)} vezes "
        f"para {len(quem)} controles: o laço de sobe e cai"
    )
    sala.abrir_a_sala(*quem)
    _voltas(sala, 1)
    assert sala.sub._pontes == {}, "a ponte que caiu vazia subiu de novo sem sinal"
    alvo = quem[-1]
    sala.fonte(af.nome_do_sink(alvo)).quadro = VOZ
    sala.esperar(af.nome_do_sink(alvo), True)
    _ate_subir(sala, alvo)
    sala.esperar_o_fio(alvo, som=True, haptica=False)
    assert sorted(sala.sub._pontes) == [alvo], "subiu ponte de quem não tem sinal"
    sala.fonte(af.nome_do_sink(alvo)).quadro = None
    sala.servidor.calar(FORJA)
    _voltas(sala, 1)
    sala.abrir_a_sala(*quem)
    _voltas(sala, 1)
    assert sorted(sala.sub._pontes) == [alvo], (
        "a ponte que levou som voltou a esperar sinal: o fluxo do jogo deixou de subi-la"
    )


@pytest.mark.parametrize("nativo", [False, True], ids=["fora-do-nativo", "nativo"])
@pytest.mark.parametrize("ordem", ORDENS[1:], ids=["P3-P1", "P4-P2-P1", "P2-P4-P1-P3"])
def test_o_tocador_do_proprio_hefesto_vivo_sem_sinal_no_no_nao_sobe_a_ponte_e_com_sinal_sobe(
    sala: Mesa, ordem: tuple[int, ...], nativo: bool
) -> None:
    from types import MappingProxyType, SimpleNamespace

    sala.sub._daemon = _daemon_real(nativo=False)
    quem = [MESA[i] for i in ordem]
    sala.abrir_a_sala(*quem)
    _voltas(sala, 1)
    sala.servidor.calar(FORJA)
    _voltas(sala, 1)
    assert sala.sub._pontes == {}
    sala.sub._daemon = _daemon_real(nativo=nativo)
    alvo = quem[0]
    marca = sala.sub._aparelho_de[alvo]
    sala.sub._tocadores = MappingProxyType({marca: SimpleNamespace(
        vivo=True, dono=alvo, nivel=(0, 0), parar=lambda: None)})
    for _ in range(3):
        sala.abrir_a_sala(*quem)
        _voltas(sala, 1)
        assert sala.sub._pontes == {}, (
            "o tocador do próprio Hefesto vivo, sem sinal no nó, subiu a ponte: o laço de sobe e cai"
        )
        sala.servidor.calar(FORJA)
        _voltas(sala, 1)
    sala.abrir_a_sala(*quem)
    _voltas(sala, 2)
    sala.fonte(no_do(alvo)).quadro = MOTOR
    sala.esperar(no_do(alvo), True)
    _ate_subir(sala, alvo)
    assert sorted(sala.sub._pontes) == [alvo], "subiu ponte de quem não tem sinal"


def test_a_ponte_derrubada_no_meio_da_leitura_diz_que_desceu_e_a_fonte_seca_diz_que_secou(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import os

    monkeypatch.setattr(af, "a_ponte_do_radio_pode_subir", lambda: (True, ""))

    def _saida(derrubar: bool) -> str:
        leituras = [0]
        ponte: Any = None

        def _fonte(quantos: int) -> bytes:
            leituras[0] += 1
            if leituras[0] < 3:
                return bytes(quantos)
            if derrubar:
                ponte._parar.set()
            return b""

        leitura, escrita = os.pipe()
        ponte = af.PonteDeSomPorRadio(
            uniq=MESA[0], abrir_hidraw=lambda: escrita, fonte_de_pcm=_fonte,
        )
        with structlog.testing.capture_logs() as registros:
            assert ponte.subir()
            ponte._thread.join(timeout=5.0)
        os.close(leitura)
        saidas = [r for r in registros if r.get("event") == "som_radio_ponte_saiu"]
        assert len(saidas) == 1, registros
        assert ponte.levou_algo() is False
        return str(saidas[0]["por_que"])

    assert _saida(derrubar=True) == "a ponte desceu"
    assert _saida(derrubar=False) == "a fonte do som secou"


def _vigiar(daemon: Any, *agoras: float) -> list[dict[str, Any]]:
    async def _roteiro() -> list[dict[str, Any]]:
        with structlog.testing.capture_logs() as registros:
            for agora in agoras:
                await conn.vigiar_o_sequestro(daemon, agora=agora)
        return registros

    return asyncio.run(_roteiro())


@pytest.mark.parametrize("n", [1, 4], ids=["P1", "P1-P4"])
def test_no_nativo_a_barra_do_jogo_nao_e_reescrita(n: int) -> None:
    mesa = _Mesa()
    for no in NOS[:n]:
        mesa.abertos.add(no)
        mesa.segurar(no, JOGO)
    controle = _Controle(dict(zip(UNIQS[:n], NOS[:n], strict=True)))
    daemon = _daemon(controle, mesa, nativo=True)
    registros = _vigiar(daemon, *(0.5 * i for i in range(30)))
    assert controle.reescritos == [], f"reescreveu a barra contra o jogo: {controle.reescritos}"
    eventos = {r["event"] for r in registros}
    assert not eventos & {"sequestro_reescrito", "sequestro_segue"}
    assert mesa.sondas == 0, "no Nativo a vigia varreu o /proc atrás de quem é o dono"
    assert ec.PASSO_DA_VIGIA_S < conn.RECONNECT_HOTPLUG_POLL_INTERVAL_SEC
    assert conn.vigia_do_sequestro_de(daemon).vigilante is False


def test_ao_entrar_no_nativo_a_reescrita_para_na_hora_e_volta_ao_sair() -> None:
    mesa = _Mesa()
    mesa.abertos.add(NOS[0])
    mesa.segurar(NOS[0], JOGO)
    controle = _Controle({UNIQS[0]: NOS[0]})
    nativo = [False]
    daemon = _daemon(controle, mesa, nativo=False)
    daemon.is_native_mode = lambda: nativo[0]
    _vigiar(daemon, 0.0, 1.0)
    fora = len(controle.reescritos)
    assert fora >= 1, "o contraste: fora do Nativo a vigia defende a barra"
    nativo[0] = True
    registros = _vigiar(daemon, 2.0, 3.0, 4.0, 5.0)
    assert len(controle.reescritos) == fora
    assert "sequestro_encerrado" in {r["event"] for r in registros}
    nativo[0] = False
    _vigiar(daemon, 6.0, 7.0)
    assert len(controle.reescritos) > fora, "fora do Nativo de novo, a vigia não voltou"


def test_no_nativo_quem_espera_a_vaga_com_som_segue_com_o_mesmo_ouvido(sala: Mesa) -> None:
    sala.sub._daemon = _daemon_real(nativo=True)
    governador = _Governador()
    sala.sub.governador = governador
    sala.abrir_a_sala(MESA[0])
    _voltas(sala, 2)
    ouvido = sala.sub._ouvidos_do_radio.get(no_do(MESA[0]))
    assert ouvido is not None and ouvido.vivo
    sala.fonte(no_do(MESA[0])).quadro = MOTOR
    sala.esperar(no_do(MESA[0]), True)
    fim = time.monotonic() + 2.0
    while time.monotonic() < fim:
        _voltas(sala, 1)
        assert sala.sub._ouvidos_do_radio.get(no_do(MESA[0])) is ouvido, (
            "o ouvido de quem espera a vaga desceu antes de a ponte subir"
        )
    assert ouvido.vivo
    assert [u for u, _ in governador.pedidos] and {u for u, _ in governador.pedidos} == {MESA[0]}, (
        "com o som do jogo, a vaga não foi pedida"
    )
    assert sala.sub._pontes == {}


def test_o_ouvido_do_no_pede_o_monitor_com_os_canais_do_no(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pedidos: list[dict[str, Any]] = []

    def _monitor(no: str, **kw: Any) -> tuple[Any, Any, str]:
        pedidos.append({"no": no, **kw})
        return None, None, "dublê"

    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _monitor)
    assert not af.OuvidoDoNo(
        no="som", uniq=UNIQS[0], canais=af.CANAIS_DO_ENCODER, papel="ouvido-som"
    ).subir()
    assert not af.OuvidoDaPlaca(placa="placa", uniq=UNIQS[0]).subir()
    assert [(p["no"], p["canais"], p["papel"]) for p in pedidos] == [
        ("som", af.CANAIS_DO_ENCODER, "ouvido-som"),
        ("placa", af.CANAIS_DA_HAPTICA, "placa"),
    ]


def test_o_ouvido_sem_fonte_espera_o_recuo_antes_de_abrir_outro_gravador(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from hefesto_dualsense4unix.daemon.subsystems import alto_falante as sub_af

    pedidos: list[str] = []

    def _monitor(no: str, **_kw: Any) -> tuple[Any, Any, str]:
        pedidos.append(no)
        return None, None, "dublê"

    relogio = {"agora": 100.0}
    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _monitor)
    monkeypatch.setattr(sub_af, "time", SimpleNamespace(monotonic=lambda: relogio["agora"]))
    saida = sub_af.AltoFalanteSubsystem()
    escutar = {f"no-{i}": (uniq, af.CANAIS_DO_ENCODER, "ouvido-som")
               for i, uniq in enumerate(UNIQS[:4])}

    for passo in range(5):
        relogio["agora"] = 100.0 + passo * 0.5
        saida._casar_os_ouvidos_do_radio(escutar)
    assert sorted(pedidos) == sorted(escutar), f"o ouvido sem fonte insistiu: {pedidos}"

    relogio["agora"] = 100.0 + sub_af.RECUO_DO_OUVIDO_SEM_FONTE_S
    saida._casar_os_ouvidos_do_radio(escutar)
    assert len(pedidos) == 8, "vencido o recuo, cada nó tenta de novo"

    outro = dict(escutar)
    outro["no-0"] = (UNIQS[1], af.CANAIS_DO_ENCODER, "ouvido-som")
    saida._casar_os_ouvidos_do_radio(outro)
    assert pedidos[8:] == ["no-0"]
    assert dict(saida._ouvidos_do_radio) == {}
