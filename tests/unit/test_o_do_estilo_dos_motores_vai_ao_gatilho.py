"""O «Do estilo» dos motores vai ao gatilho que apertou.

D-0112-O-DO-ESTILO-DOS-MOTORES-VAI-AO-GATILHO: o «Padrão dos motores» em «Do estilo» (guardado,
ou valendo pela lista sem escolha) leva o que o estilo pede no gesto do gatilho ao gatilho daquele
lado, e os motores ficam em zero; no fim, o lado volta ao efeito do perfil. Revoga a parte da
D-0311-A-LISTA-SEM-ESCOLHA-SEGUE-O-ESTILO-DO-PERFIL que mandava o padrão do estilo aos motores.

Roda o ``TatoVivo`` com os atuadores de produção e o ``PyDualSenseController`` do produto, com
handles que montam o report do fio (0x02 no cabo, 0x31 no rádio); só o hidraw é dublê. A régua
lê o report montado a cada tique: os bytes dos motores e os onze de cada gatilho.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon.subsystems import padroes_de_vibracao as pv
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from tests.unit.test_o_efeito_de_acionamento_ganha_a_variante_de_cada_estilo import _armas
from tests.unit.test_o_jogo_manda_e_na_ausencia_o_perfil_ganha import (
    EFEITO_DO_PERFIL,
    _handle_que_monta_o_report,
    _NoDeLed,
)

DECISAO = "D-0112-O-DO-ESTILO-DOS-MOTORES-VAI-AO-GATILHO"
P = tuple(f"AA:BB:CC:00:00:0{i}" for i in range(1, 5))
CABO, RADIO = "cabo", "radio"
MODOS = (tv.MODO_DUALSENSE, tv.MODO_XBOX)
ESTILOS_NO_APERTO = tuple(
    estilo for estilo, padrao in sorted(pv.POR_ESTILO.items())
    if padrao not in pv.NA_SOLTURA and padrao not in pv.DO_LADO_DO_SOM
    and pv.na_soltura_do_estilo(padrao, estilo) is None)
ESCOLHAS_DO_ESTILO = (None, pv.DO_ESTILO)
DISCO = {tv.LADO_ESQUERDO: "left", tv.LADO_DIREITO: "right"}
MODO_DA_VIBRACAO = 0x26


class _Mesa:
    """De um a quatro DualSense no controlador do produto, cada um no transporte dele."""

    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, estilo: str, conexoes: dict[str, str],
        modo: str = tv.MODO_DUALSENSE, escolha: str | None = None,
    ) -> None:
        monkeypatch.setattr(tv, "estilo_ativo", lambda _d: estilo)
        monkeypatch.setattr(tv, "_controle_na_economia", lambda _u: False)
        monkeypatch.setattr(tv, "_mults_no_report", lambda _d, _u: (1.0, 1.0))
        monkeypatch.setattr(tv, "fator_da_cena", lambda _d: 1.0)
        self.conexoes = conexoes
        self.ctl = bp.PyDualSenseController()
        self.ctl._handles = {}
        self.ctl._sysfs = {}
        self.ctl.set_game_authority_provider(lambda: "game")
        self.rumble: list[tuple[str, int, int]] = []
        pelo_produto = self.ctl.set_rumble_for

        def rumble(uniq: str, fraco: int, forte: int) -> bool:
            self.rumble.append((uniq, fraco, forte))
            return pelo_produto(uniq, fraco, forte)

        self.ctl.set_rumble_for = rumble  # type: ignore[method-assign]
        for mac, transporte in conexoes.items():
            handle = _handle_que_monta_o_report(transporte)
            self.ctl._handles[mac] = handle
            self.ctl._sysfs[mac] = _NoDeLed()
            uniq = norm_mac(mac) or mac
            self.ctl._desired_by_uniq[uniq] = bp._DesiredOutput(
                trigger_left=EFEITO_DO_PERFIL, trigger_right=EFEITO_DO_PERFIL)
            self.ctl._desired_owner_by_uniq[uniq] = {
                "trigger_left": bp._LAYER_PROFILE, "trigger_right": bp._LAYER_PROFILE}
            for disco in ("left", "right"):
                bp.PyDualSenseController._apply_trigger(handle, disco, EFEITO_DO_PERFIL)
        self.daemon = SimpleNamespace(controller=self.ctl, _alto_falante_subsystem=None)
        self.motor = tv.TatoVivo(tv.atuadores_de_producao(self.daemon))
        self.motor.ligado = True
        self.motor.armas_do_gatilho = _armas(estilo)
        self.daemon._tato_vivo = self.motor
        if escolha is not None:
            self.motor.escolhas_de_imersao = {
                norm_mac(mac) or mac: escolha for mac in conexoes}
        self.estado = {mac: tv.EstadoDoCanal(modo, ha_jogo=True) for mac in conexoes}
        self.receita = tv.receita_do_estilo(_estilo(estilo))
        self.perfil = {mac: self.no_fio(mac) for mac in conexoes}
        self.vistos: dict[str, list[tuple[tuple[int, int], bytes, bytes]]] = {
            mac: [] for mac in conexoes}

    def ritmo_no_lado(self, mac: str, lado: str) -> bool:
        """O ritmo do tiro escreve neste lado: o estilo de rajada com arma ali."""
        return self.receita.gatilho_no_ritmo and self.motor.armas_do_gatilho.de(
            mac, lado) is not None

    def no_fio(self, mac: str) -> tuple[tuple[int, int], bytes, bytes]:
        """O que o report montado leva: ``(motores, gatilho esquerdo, gatilho direito)``."""
        handle = self.ctl._handles[mac]
        common = handle._build_common(
            rumble_asserted=handle._rumble_active or handle._rumble_stop_pending)
        report = handle.prepareReport()
        if self.conexoes[mac] == RADIO:
            assert report == list(rep.build_bt_report(common, seq=0)), "caiu no upstream"
            inicio = 3
        else:
            assert report == list(rep.build_usb_report(common)), "caiu no upstream"
            inicio = 1
        largura = bp.GAME_TRIGGER_BLOCK_LEN
        return (
            (report[inicio + 2], report[inicio + 3]),
            bytes(report[inicio + 21: inicio + 21 + largura]),
            bytes(report[inicio + 10: inicio + 10 + largura]),
        )

    def evento(self, mac: str, lado: str, t: float, tipo: str = tv.TIPO_DEDO,
               segurou: float = 0.0) -> None:
        self.motor.anotar(tv.Evento(t, mac, tipo, lado, 1.0, None, segurou))

    def correr(self, desde: float, ate: float) -> None:
        t = desde
        while t <= ate + 1e-9:
            self.motor.tique(t, self.estado.get, self.receita, tuple(self.conexoes))
            for mac in self.conexoes:
                self.vistos[mac].append(self.no_fio(mac))
            t += tv.INTERVALO_S

    def lado_no_fio(self, mac: str, lado: str) -> list[bytes]:
        indice = 1 if lado == tv.LADO_ESQUERDO else 2
        return [visto[indice] for visto in self.vistos[mac]]  # type: ignore[misc]


def _estilo(chave: str) -> Any:
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import POR_CHAVE

    return POR_CHAVE[chave]


def _outro(lado: str) -> str:
    return tv.LADO_DIREITO if lado == tv.LADO_ESQUERDO else tv.LADO_ESQUERDO


def _vibrou(blocos: list[bytes]) -> bool:
    return any(b[0] == MODO_DA_VIBRACAO for b in blocos)


@pytest.mark.parametrize("escolha", ESCOLHAS_DO_ESTILO, ids=["sem-escolha", "do-estilo"])
@pytest.mark.parametrize("lado", [tv.LADO_ESQUERDO, tv.LADO_DIREITO])
@pytest.mark.parametrize("estilo", ESTILOS_NO_APERTO)
@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("transporte", [CABO, RADIO])
def test_o_do_estilo_vai_ao_gatilho_e_os_motores_ficam_em_zero(
    transporte: str, modo: str, estilo: str, lado: str, escolha: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D-0112-O-DO-ESTILO-DOS-MOTORES-VAI-AO-GATILHO: no aperto, o report leva a vibração no
    gatilho que apertou, os motores em zero o tempo todo, e o lado volta ao perfil no fim.

    MORDIDA: devolver ao ``padrao_que_vale`` o padrão do estilo e o report sai com os motores
    tocando o Tranco a cada aperto (o corpo vibra), nos dois transportes e nos dois modos.

    O lado em que o ritmo do tiro de um estilo de rajada tem arma (o R2 da Ação e do Terror)
    fica com o ritmo: ali o padrão cede, e o corpo segue quieto.
    """
    mac = P[0]
    mesa = _Mesa(monkeypatch, estilo, {mac: transporte}, modo, escolha)
    motores, *_ = mesa.perfil[mac]
    assert motores == (0, 0)
    perfil = mesa.perfil[mac][1]
    mesa.evento(mac, lado, 0.0)
    mesa.correr(0.0, 2.5)
    assert all(visto[0] == (0, 0) for visto in mesa.vistos[mac]), "o corpo vibrou"
    assert not mesa.rumble, "o padrão foi aos motores"
    apertado = mesa.lado_no_fio(mac, lado)
    if mesa.ritmo_no_lado(mac, lado):
        assert not _vibrou(apertado), "o padrão passou por cima da arma do ritmo"
        return
    assert _vibrou(apertado), "o gatilho que apertou não vibrou"
    assert set(mesa.lado_no_fio(mac, _outro(lado))) == {perfil}, "o outro gatilho mudou"
    assert apertado[-1] == perfil, "o gatilho não voltou ao perfil"
    assert not mesa.motor.pendentes


def test_a_vibracao_no_gatilho_segue_os_passos_do_padrao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O Tranco do Souls no gatilho: golpe, respiro, golpe menor, respiro, e o perfil de volta."""
    mac = P[0]
    mesa = _Mesa(monkeypatch, "souls", {mac: CABO})
    perfil = mesa.perfil[mac][2]
    mesa.evento(mac, tv.LADO_DIREITO, 0.0)
    mesa.correr(0.0, 1.0)
    forca = tv.FORCA_DO_DEGRAU[_estilo("souls").vibracao]
    passos = [tv.bloco_do_passo_no_gatilho(max(e, d), forca)
              for _ms, e, d in pv.PADROES["tranco"]]
    vistos = mesa.lado_no_fio(mac, tv.LADO_DIREITO)
    sem_repetir = [b for i, b in enumerate(vistos) if i == 0 or b != vistos[i - 1]]
    assert sem_repetir == [*passos, perfil]


@pytest.mark.parametrize("estilo", ["fps", "furtivo"])
def test_o_que_o_estilo_pede_na_soltura_tambem_vai_ao_gatilho(
    estilo: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O Coice do FPS e a Onda do Furtivo (dois segundos no L2) vibram o gatilho ao soltar."""
    mac = P[0]
    lado = tv.LADO_ESQUERDO
    mesa = _Mesa(monkeypatch, estilo, {mac: RADIO})
    mesa.evento(mac, lado, 0.0)
    mesa.correr(0.0, 0.3)
    assert not _vibrou(mesa.lado_no_fio(mac, lado)), "vibrou no aperto"
    mesa.evento(mac, lado, 2.5, tv.TIPO_SOLTA, segurou=2.5)
    mesa.correr(2.5, 5.0)
    assert _vibrou(mesa.lado_no_fio(mac, lado))
    assert all(visto[0] == (0, 0) for visto in mesa.vistos[mac])
    assert not mesa.rumble


def test_o_padrao_escolhido_segue_nos_motores_e_nao_no_gatilho(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Só o «Do estilo» muda: o Tranco escolhido na lista segue no corpo, e o gatilho fica."""
    mac = P[0]
    mesa = _Mesa(monkeypatch, "souls", {mac: CABO}, escolha="tranco")
    perfil = mesa.perfil[mac][1]
    mesa.evento(mac, tv.LADO_ESQUERDO, 0.0)
    mesa.correr(0.0, 1.0)
    assert any(visto[0] != (0, 0) for visto in mesa.vistos[mac])
    assert set(mesa.lado_no_fio(mac, tv.LADO_ESQUERDO)) == {perfil}


def test_o_traco_nao_toca_nem_o_gatilho_nem_os_motores(monkeypatch: pytest.MonkeyPatch) -> None:
    mac = P[0]
    mesa = _Mesa(monkeypatch, "souls", {mac: CABO}, escolha=pv.SEM_EFEITO)
    mesa.evento(mac, tv.LADO_DIREITO, 0.0)
    mesa.correr(0.0, 1.0)
    assert set(mesa.vistos[mac]) == {mesa.perfil[mac]}


@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("transportes", [
    (CABO, CABO, CABO, CABO),
    (RADIO, RADIO, RADIO, RADIO),
    (CABO, RADIO, CABO, RADIO),
    (RADIO, CABO, RADIO, CABO),
], ids=["4-cabos", "4-radios", "cabo-na-frente", "radio-na-frente"])
@pytest.mark.parametrize("ordem", [(0, 1, 2, 3), (3, 1, 0, 2)], ids=["p1-primeiro", "p4-primeiro"])
def test_cada_controle_da_mesa_vibra_so_o_gatilho_que_ele_apertou(
    modo: str, transportes: tuple[str, ...], ordem: tuple[int, ...],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """P1 a P4, cabo e rádio em toda ordem: o aperto de um nunca toca o outro, nem o corpo."""
    ligados = {P[i]: transportes[i] for i in ordem}
    mesa = _Mesa(monkeypatch, "souls", ligados, modo)
    lados = {P[i]: (tv.LADO_ESQUERDO if i % 2 else tv.LADO_DIREITO) for i in range(4)}
    apertam = [P[i] for i in ordem[:3]]
    for n, mac in enumerate(apertam):
        mesa.evento(mac, lados[mac], n * 0.05)
    mesa.correr(0.0, 2.5)
    for mac in ligados:
        assert all(visto[0] == (0, 0) for visto in mesa.vistos[mac]), mac
        perfil = mesa.perfil[mac][1]
        if mac in apertam:
            assert _vibrou(mesa.lado_no_fio(mac, lados[mac])), mac
            assert set(mesa.lado_no_fio(mac, _outro(lados[mac]))) == {perfil}, mac
        else:
            assert set(mesa.vistos[mac]) == {mesa.perfil[mac]}, mac
        assert mesa.vistos[mac][-1] == mesa.perfil[mac], mac
    assert not mesa.rumble


def test_o_jogo_que_escreve_o_gatilho_manda(monkeypatch: pytest.MonkeyPatch) -> None:
    """O jogo que pinta o gatilho cala o padrão do estilo, e os motores seguem em zero."""
    mac = P[0]
    mesa = _Mesa(monkeypatch, "souls", {mac: CABO})
    mesa.estado[mac] = tv.EstadoDoCanal(
        tv.MODO_DUALSENSE, ha_jogo=True, visto_ha_s={"trigger": 0.1})
    mesa.evento(mac, tv.LADO_DIREITO, 0.0)
    mesa.correr(0.0, 1.0)
    assert set(mesa.vistos[mac]) == {mesa.perfil[mac]}
    assert not mesa.rumble


def test_no_nativo_nada_toca(monkeypatch: pytest.MonkeyPatch) -> None:
    mac = P[0]
    mesa = _Mesa(monkeypatch, "souls", {mac: RADIO}, tv.MODO_NATIVO)
    mesa.evento(mac, tv.LADO_DIREITO, 0.0)
    mesa.correr(0.0, 1.0)
    assert set(mesa.vistos[mac]) == {mesa.perfil[mac]}
    assert not mesa.rumble


class _MesaComDeFora(_Mesa):
    """A mesa com controles sem gatilho adaptativo (Pro, 8BitDo) no co-op: o motor é o do nó."""

    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, estilo: str, conexoes: dict[str, str],
        de_fora: tuple[str, ...], modo: str = tv.MODO_DUALSENSE, escolha: str | None = None,
    ) -> None:
        super().__init__(monkeypatch, estilo, conexoes, modo, escolha)
        self.de_fora = de_fora
        self.no: list[tuple[str, int, int]] = []
        self.daemon._coop_manager = SimpleNamespace(_players={
            mac: SimpleNamespace(externo=True, reader=SimpleNamespace(), vpad=None,
                                 motion_reader=None)
            for mac in de_fora})
        monkeypatch.setattr(
            "hefesto_dualsense4unix.daemon.subsystems.gamepad.vibrar_o_externo",
            lambda _d, _m, u, fraco, forte: self.no.append((u, fraco, forte)) or (fraco, forte))
        for mac in de_fora:
            self.estado[mac] = tv.EstadoDoCanal(modo, ha_jogo=True)
            if escolha is not None:
                self.motor.escolhas_de_imersao[norm_mac(mac) or mac] = escolha

    def correr(self, desde: float, ate: float) -> None:
        uniqs = (*self.conexoes, *self.de_fora)
        t = desde
        while t <= ate + 1e-9:
            self.motor.tique(t, self.estado.get, self.receita, uniqs)
            for mac in self.conexoes:
                self.vistos[mac].append(self.no_fio(mac))
            t += tv.INTERVALO_S

    def corpo(self, mac: str) -> list[tuple[int, int]]:
        return [(fraco, forte) for u, fraco, forte in self.no if u == mac]


def _o_gesto_do_estilo(mesa: _Mesa, mac: str, estilo: str, lado: str) -> None:
    """O gesto em que o padrão do estilo toca: o aperto, a soltura ou o estalo do som."""
    padrao = pv.POR_ESTILO[estilo]
    if padrao in pv.DO_LADO_DO_SOM:
        mesa.evento(mac, lado, 0.0, tv.TIPO_SOM)
    elif padrao in pv.NA_SOLTURA or pv.na_soltura_do_estilo(padrao, estilo) is not None:
        mesa.evento(mac, lado, 0.0)
        mesa.evento(mac, lado, 2.5, tv.TIPO_SOLTA, segurou=2.5)
    else:
        mesa.evento(mac, lado, 0.0)


def _lado_sem_arma(estilo: str) -> str:
    """O lado em que o estilo toca o padrão sem a arma do ritmo por cima (o L2 da rajada)."""
    regra = pv.na_soltura_do_estilo(pv.POR_ESTILO[estilo], estilo)
    if regra is not None and regra.lado is not None:
        return regra.lado
    if estilo in tv.ESTILOS_DE_RAJADA:
        return tv.LADO_ESQUERDO
    return tv.LADO_DIREITO


@pytest.mark.parametrize("escolha", ESCOLHAS_DO_ESTILO, ids=["sem-escolha", "do-estilo"])
@pytest.mark.parametrize("estilo", sorted(pv.POR_ESTILO))
@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("transporte", [CABO, RADIO])
def test_o_controle_sem_gatilho_adaptativo_vibra_o_corpo_com_o_do_estilo(
    transporte: str, modo: str, estilo: str, escolha: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pro e 8BitDo: o «Do estilo» vibra o corpo pelo motor do nó, e termina em zero; o
    DualSense da mesma mesa segue no gatilho, sem corpo.

    MORDIDA: tirar o ``sem_gatilho_adaptativo`` do ``padrao_que_vale`` de produção e o corpo do
    controle de fora fica parado em todo estilo.
    """
    ds, de_fora = P[0], P[1]
    mesa = _MesaComDeFora(monkeypatch, estilo, {ds: transporte}, (de_fora,), modo, escolha)
    lado = _lado_sem_arma(estilo)
    _o_gesto_do_estilo(mesa, de_fora, estilo, lado)
    mesa.correr(0.0, 5.0)
    corpo = mesa.corpo(de_fora)
    assert any(f or F for f, F in corpo), "o corpo do controle de fora não vibrou"
    assert corpo[-1] == (0, 0), "o corpo não voltou a zero"
    assert not mesa.rumble, "o DualSense ganhou corpo"
    assert set(mesa.vistos[ds]) == {mesa.perfil[ds]}, "o DualSense mudou sem gesto"


@pytest.mark.parametrize("escolha", ESCOLHAS_DO_ESTILO, ids=["sem-escolha", "do-estilo"])
@pytest.mark.parametrize("estilo", sorted(tv.ESTILOS_DE_RAJADA))
@pytest.mark.parametrize("posicao", [0, 1, 2, 3], ids=["p1", "p2", "p3", "p4"])
@pytest.mark.parametrize("modo", MODOS)
def test_no_r2_da_arma_o_dualsense_segue_a_arma_e_o_corpo_de_fora_recebe_o_estilo(
    modo: str, posicao: int, estilo: str, escolha: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No R2 com a arma do ritmo (Ação, Terror, FPS), o gatilho do DualSense segue a arma e o
    padrão do estilo não entra nele; o corpo do Pro e do 8BitDo recebe o padrão mesmo com arma
    (nota de 01/12, noite, na D-0112-O-DO-ESTILO-DOS-MOTORES-VAI-AO-GATILHO), em P1 a P4.

    MORDIDA: devolver ao ``AtuadorDosMotores`` de produção o ``cede`` que cala o lado da arma no
    controle sem gatilho adaptativo e o corpo do controle de fora fica parado no R2.
    """
    de_fora = P[posicao]
    ds = next(mac for mac in P if mac != de_fora)
    mesa = _MesaComDeFora(monkeypatch, estilo, {ds: CABO}, (de_fora,), modo, escolha)
    assert mesa.ritmo_no_lado(ds, tv.LADO_DIREITO)
    _o_gesto_do_estilo(mesa, ds, estilo, tv.LADO_DIREITO)
    _o_gesto_do_estilo(mesa, de_fora, estilo, tv.LADO_DIREITO)
    mesa.correr(0.0, 5.0)
    forca = tv.FORCA_DO_DEGRAU[_estilo(estilo).vibracao]
    do_padrao = {tv.bloco_do_passo_no_gatilho(max(e, d), forca)
                 for _ms, e, d in pv.PADROES[pv.POR_ESTILO[estilo]] if max(e, d)}
    assert not do_padrao & set(mesa.lado_no_fio(ds, tv.LADO_DIREITO)), (
        "o estilo passou por cima da arma")
    corpo = mesa.corpo(de_fora)
    assert any(f or F for f, F in corpo), "a arma calou o estilo no corpo do controle de fora"
    assert corpo[-1] == (0, 0), "o corpo não voltou a zero"
    assert not mesa.rumble, "o DualSense ganhou corpo"


@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("posicao", [0, 1, 2, 3], ids=["p1", "p2", "p3", "p4"])
@pytest.mark.parametrize("transportes", [(CABO, RADIO, CABO), (RADIO, RADIO, RADIO)],
                         ids=["misturada", "radios"])
def test_na_mesa_misturada_cada_um_toca_onde_tem(
    modo: str, posicao: int, transportes: tuple[str, ...], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Um controle de fora em P1, P2, P3 ou P4 e DualSense no resto: o aperto do DualSense vibra o
    gatilho dele, o do controle de fora vibra o corpo dele, e um nunca toca o outro."""
    de_fora = P[posicao]
    duais = [mac for mac in P if mac != de_fora]
    mesa = _MesaComDeFora(
        monkeypatch, "souls", dict(zip(duais, transportes, strict=True)), (de_fora,), modo)
    mesa.evento(duais[0], tv.LADO_DIREITO, 0.0)
    mesa.evento(de_fora, tv.LADO_DIREITO, 0.02)
    mesa.correr(0.0, 2.5)
    assert _vibrou(mesa.lado_no_fio(duais[0], tv.LADO_DIREITO))
    assert any(f or F for f, F in mesa.corpo(de_fora))
    assert mesa.corpo(de_fora)[-1] == (0, 0)
    assert not mesa.rumble, "um DualSense ganhou corpo"
    for mac in duais[1:]:
        assert set(mesa.vistos[mac]) == {mesa.perfil[mac]}, mac


def test_o_padrao_escolhido_no_controle_de_fora_segue_no_corpo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O Tranco escolhido na lista toca no corpo do controle de fora, como em todo controle."""
    ds, de_fora = P[0], P[1]
    mesa = _MesaComDeFora(monkeypatch, "souls", {ds: CABO}, (de_fora,), escolha="tranco")
    mesa.evento(de_fora, tv.LADO_DIREITO, 0.0)
    mesa.correr(0.0, 1.0)
    assert any(f or F for f, F in mesa.corpo(de_fora))


def test_o_traco_no_controle_de_fora_nao_toca_o_corpo(monkeypatch: pytest.MonkeyPatch) -> None:
    ds, de_fora = P[0], P[1]
    mesa = _MesaComDeFora(monkeypatch, "souls", {ds: CABO}, (de_fora,), escolha=pv.SEM_EFEITO)
    mesa.evento(de_fora, tv.LADO_DIREITO, 0.0)
    mesa.correr(0.0, 1.0)
    assert not mesa.corpo(de_fora)

LADOS_DO_SOM = (tv.LADO_ESQUERDO, tv.LADO_DIREITO, tv.LADO_CENTRO)


@pytest.mark.parametrize("escolha", ESCOLHAS_DO_ESTILO, ids=["sem-escolha", "do-estilo"])
@pytest.mark.parametrize("lado", LADOS_DO_SOM)
@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("transporte", [CABO, RADIO])
def test_a_pancada_da_luta_vai_ao_gatilho_do_lado_do_som(
    transporte: str, modo: str, lado: str, escolha: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Pancada do lado da Luta, que nasce do som, vibra o gatilho do lado do som (o do centro,
    os dois), os motores em zero o tempo todo, e o lado volta ao perfil no fim.

    MORDIDA: devolver a Pancada ao ``padrao_que_vale`` (e tirá-la do ``padrao_no_gatilho``) e o
    report sai com os motores tocando a cada estalo, e o gatilho parado.
    """
    mac = P[0]
    mesa = _Mesa(monkeypatch, "luta", {mac: transporte}, modo, escolha)
    perfil = mesa.perfil[mac][1]
    mesa.evento(mac, lado, 0.0, tv.TIPO_SOM)
    mesa.correr(0.0, 1.0)
    assert all(visto[0] == (0, 0) for visto in mesa.vistos[mac]), "o corpo vibrou"
    assert not mesa.rumble, "a Pancada foi aos motores"
    lados = (tv.LADO_ESQUERDO, tv.LADO_DIREITO) if lado == tv.LADO_CENTRO else (lado,)
    for um in lados:
        assert _vibrou(mesa.lado_no_fio(mac, um)), f"o gatilho {um} não vibrou"
        assert mesa.lado_no_fio(mac, um)[-1] == perfil, f"o gatilho {um} não voltou ao perfil"
    for outro in {tv.LADO_ESQUERDO, tv.LADO_DIREITO} - set(lados):
        assert set(mesa.lado_no_fio(mac, outro)) == {perfil}, "o outro gatilho mudou"
    assert not mesa.motor.pendentes


def test_a_pancada_nao_toca_no_aperto(monkeypatch: pytest.MonkeyPatch) -> None:
    """A Pancada é do som: o aperto do gatilho na Luta não a toca, nem no gatilho nem no corpo."""
    mac = P[0]
    mesa = _Mesa(monkeypatch, "luta", {mac: CABO})
    mesa.evento(mac, tv.LADO_DIREITO, 0.0)
    mesa.correr(0.0, 1.0)
    assert set(mesa.vistos[mac]) == {mesa.perfil[mac]}
    assert not mesa.rumble


@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("transportes", [
    (CABO, CABO, CABO, CABO),
    (RADIO, RADIO, RADIO, RADIO),
    (CABO, RADIO, CABO, RADIO),
], ids=["4-cabos", "4-radios", "misturada"])
def test_a_pancada_de_cada_controle_fica_no_gatilho_dele(
    modo: str, transportes: tuple[str, ...], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """P1 a P4: o estalo de um controle vibra só o gatilho dele, e o corpo de ninguém."""
    ligados = {P[i]: transportes[i] for i in (3, 1, 0, 2)}
    mesa = _Mesa(monkeypatch, "luta", ligados, modo)
    lados = {P[i]: (tv.LADO_ESQUERDO if i % 2 else tv.LADO_DIREITO) for i in range(4)}
    ouvem = [P[0], P[2], P[3]]
    for n, mac in enumerate(ouvem):
        mesa.evento(mac, lados[mac], n * 0.05, tv.TIPO_SOM)
    mesa.correr(0.0, 1.0)
    for mac in ligados:
        assert all(visto[0] == (0, 0) for visto in mesa.vistos[mac]), mac
        if mac in ouvem:
            assert _vibrou(mesa.lado_no_fio(mac, lados[mac])), mac
        else:
            assert set(mesa.vistos[mac]) == {mesa.perfil[mac]}, mac
        assert mesa.vistos[mac][-1] == mesa.perfil[mac], mac
    assert not mesa.rumble
