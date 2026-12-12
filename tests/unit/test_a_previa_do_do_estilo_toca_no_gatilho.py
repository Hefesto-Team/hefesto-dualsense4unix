from __future__ import annotations

import pytest

from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon.subsystems import padroes_de_vibracao as pv
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from tests.unit.apoio_o_do_estilo_dos_motores_vai_ao_gatilho import (
    CABO,
    MODOS,
    P,
    RADIO,
    _estilo,
    _Mesa,
    _vibrou,
)


class _MesaDaPrevia(_Mesa):
    def __init__(self, monkeypatch: pytest.MonkeyPatch, estilo: str, conexoes: dict[str, str],
                 modo: str = tv.MODO_DUALSENSE, externos: tuple[str, ...] = ()) -> None:
        super().__init__(monkeypatch, estilo, conexoes, modo, pv.DO_ESTILO)
        controles = [tv.Controle(mac, None, externo=mac in externos)
                     for mac in (*conexoes, *externos)]
        escolhas = {norm_mac(mac) or mac: pv.DO_ESTILO for mac in (*conexoes, *externos)}
        armas = self.motor.armas_do_gatilho
        monkeypatch.setattr(tv, "controles_do_daemon", lambda _d: controles)
        monkeypatch.setattr(tv, "_ler_a_receita", lambda _nome: self.receita)
        monkeypatch.setattr(tv, "escolhas_de_imersao_ativas", lambda _d: escolhas)
        monkeypatch.setattr(tv, "armas_do_gatilho_ativas", lambda _d: armas)
        self.estilo = estilo

    def provar(self, mac: str, t: float = 0.0) -> dict[str, object]:
        return tv.provar_o_padrao(self.daemon, mac, agora=t)


def _passos(estilo: str) -> list[bytes]:
    padrao = pv.padrao_no_gatilho(pv.DO_ESTILO, estilo)
    assert padrao is not None
    forca = tv.FORCA_DO_DEGRAU[_estilo(estilo).vibracao]
    passos = [tv.bloco_do_passo_no_gatilho(max(e, d), forca) for _ms, e, d in pv.PADROES[padrao]]
    return [b for i, b in enumerate(passos) if i == 0 or b != passos[i - 1]]


def _sem_repetir(blocos: list[bytes]) -> list[bytes]:
    return [b for i, b in enumerate(blocos) if i == 0 or b != blocos[i - 1]]


ESTILOS = sorted(pv.POR_ESTILO)


@pytest.mark.parametrize("estilo", ESTILOS)
@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("transporte", [CABO, RADIO])
def test_a_previa_toca_o_padrao_do_estilo_no_gatilho_e_volta_ao_perfil(
    transporte: str, modo: str, estilo: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    mac = P[0]
    mesa = _MesaDaPrevia(monkeypatch, estilo, {mac: transporte}, modo)
    resposta = mesa.provar(mac)
    assert resposta["status"] == "ok", resposta
    ritmo = [lado for lado in (tv.LADO_ESQUERDO, tv.LADO_DIREITO) if mesa.ritmo_no_lado(mac, lado)]
    padrao = resposta["padrao"]
    lados = pv.lados_do_padrao(padrao, estilo, ritmo)  # type: ignore[arg-type]
    assert list(lados) == resposta["lados"]
    assert lados, "a prévia não tem onde tocar"
    mesa.correr(0.0, 3.0)
    assert all(visto[0] == (0, 0) for visto in mesa.vistos[mac]), "o corpo vibrou"
    assert not mesa.rumble, "a prévia foi aos motores"
    for lado in (tv.LADO_ESQUERDO, tv.LADO_DIREITO):
        indice = 1 if lado == tv.LADO_ESQUERDO else 2
        perfil = mesa.perfil[mac][indice]
        vistos = mesa.lado_no_fio(mac, lado)
        if lado in lados:
            assert _sem_repetir(vistos) == [*_passos(estilo), perfil], lado
        else:
            assert not _vibrou(vistos), f"a prévia tocou no {lado}, fora do estilo"
    assert not mesa.motor.pendentes
    assert not mesa.motor.prova_no_ar(10.0)


@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("transportes", [(CABO, RADIO, CABO, RADIO), (RADIO, RADIO, RADIO, RADIO)],
                         ids=["misturada", "radios"])
@pytest.mark.parametrize("quem", [0, 1, 2, 3], ids=["p1", "p2", "p3", "p4"])
def test_a_previa_de_um_controle_so_toca_nele(
    modo: str, transportes: tuple[str, ...], quem: int, monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _MesaDaPrevia(monkeypatch, "esportes", dict(zip(P, transportes, strict=True)), modo)
    assert mesa.provar(P[quem])["status"] == "ok"
    mesa.correr(0.0, 2.0)
    for n, mac in enumerate(P):
        if n == quem:
            assert _vibrou(mesa.lado_no_fio(mac, tv.LADO_ESQUERDO)), mac
        else:
            assert set(mesa.vistos[mac]) == {mesa.perfil[mac]}, mac
    assert not mesa.rumble


def test_a_previa_cede_ao_jogo_ao_nativo_e_ao_radio_sem_cota(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for como in ("jogo", "nativo", "radio"):
        mac = P[0]
        modo = tv.MODO_NATIVO if como == "nativo" else tv.MODO_DUALSENSE
        mesa = _MesaDaPrevia(monkeypatch, "souls", {mac: RADIO}, modo)
        if como == "jogo":
            mesa.estado[mac] = tv.EstadoDoCanal(
                tv.MODO_DUALSENSE, ha_jogo=True, visto_ha_s={"trigger": 0.1})
        if como == "radio":
            mesa.motor.radio_cede = lambda _u: True
        mesa.provar(mac)
        mesa.correr(0.0, 2.0)
        assert set(mesa.vistos[mac]) == {mesa.perfil[mac]}, como


def test_o_controle_sem_gatilho_e_o_estilo_sem_padrao_nao_tocam(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _MesaDaPrevia(monkeypatch, "souls", {P[0]: CABO}, externos=(P[1],))
    assert mesa.provar(P[1])["status"] == "sem_gatilho"
    assert mesa.provar("AA:BB:CC:00:00:09")["status"] == "sem_controle"
    sem = _MesaDaPrevia(monkeypatch, "corrida", {P[0]: CABO})
    assert sem.provar(P[0])["status"] == "sem_padrao"
    sem.correr(0.0, 1.0)
    assert set(sem.vistos[P[0]]) == {sem.perfil[P[0]]}


def test_a_previa_liga_o_motor_so_enquanto_toca() -> None:
    passo = object.__new__(tv.Passo)
    passo.motor = tv.TatoVivo()
    assert not passo._com_os_pedidos(tv.DESLIGADA, 0.0).ligada
    passo.motor.provas["aa:bb:cc:00:00:01"] = 1.0
    assert passo._com_os_pedidos(tv.DESLIGADA, 0.5).ligada
    assert not passo._com_os_pedidos(tv.DESLIGADA, 1.5).ligada
