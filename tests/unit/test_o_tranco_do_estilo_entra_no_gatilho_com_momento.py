"""O padrão do «Do estilo» entra no gatilho mesmo quando o efeito dele tem momento próprio.

D-0112-O-DO-ESTILO-DOS-MOTORES-VAI-AO-GATILHO, nota de 01/12: o padrão que o estilo pede deixa de
ceder ao momento do efeito do gatilho (Esportes nos dois, Furtivo no L2, Aventura no R2, Souls no
L2) e se soma a ele no mesmo dedo; a arma do ritmo segue mandando no R2 (FPS, Ação, Terror).

Roda o ``TatoVivo`` com os atuadores de produção, os momentos do perfil automático do estilo e o
``PyDualSenseController`` do produto (0x02 no cabo, 0x31 no rádio); a régua lê o report montado.
"""
from __future__ import annotations

import pytest

from hefesto_dualsense4unix.daemon.subsystems import padroes_de_vibracao as pv
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from tests.unit.test_o_do_estilo_dos_motores_vai_ao_gatilho import (
    CABO,
    MODOS,
    P,
    RADIO,
    _estilo,
    _Mesa,
    _vibrou,
)
from tests.unit.test_o_efeito_de_acionamento_ganha_a_variante_de_cada_estilo import _automatico

DECISAO = "D-0112-O-DO-ESTILO-DOS-MOTORES-VAI-AO-GATILHO"


class _MesaComMomentos(_Mesa):
    """A mesa com a receita e os momentos que o perfil automático do estilo liga."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, estilo: str,
                 conexoes: dict[str, str], modo: str = tv.MODO_DUALSENSE) -> None:
        super().__init__(monkeypatch, estilo, conexoes, modo)
        perfil = _automatico(estilo)
        self.receita = tv.receita_do_perfil(perfil)
        self.motor.momentos = tv.planos_do_perfil(perfil)
        self.estilo = estilo

    def tem_momento(self, mac: str, lado: str) -> bool:
        return self.motor.momentos.do(mac, lado) is not None

    def gesto(self, mac: str, lado: str, t: float) -> None:
        """O gesto que toca o padrão do estilo: o aperto, ou a soltura (Coice, Onda do Furtivo)."""
        padrao = pv.padrao_no_gatilho(pv.DO_ESTILO, self.estilo)
        assert padrao is not None
        if pv.toca_na_soltura(padrao, self.estilo):
            self.evento(mac, lado, t, tv.TIPO_SOLTA, segurou=3.0)
        else:
            self.evento(mac, lado, t)


def _com_momento_e_sem_arma() -> list[tuple[str, str]]:
    """Cada (estilo, lado) em que o efeito do estilo tem momento e o padrão do estilo cai ali."""
    casos = []
    for estilo, padrao in sorted(pv.POR_ESTILO.items()):
        if padrao in pv.DO_LADO_DO_SOM:
            continue
        perfil = _automatico(estilo)
        momentos = tv.planos_do_perfil(perfil)
        ritmo = tv.lados_do_ritmo_no_perfil(perfil, P[0])
        for lado in pv.lados_do_padrao(padrao, estilo, ritmo):
            if momentos.do(P[0], lado) is not None:
                casos.append((estilo, lado))
    return casos


CASOS = _com_momento_e_sem_arma()


def test_a_regua_tem_os_casos_que_a_escolha_nomeia() -> None:
    assert {("esportes", tv.LADO_ESQUERDO), ("esportes", tv.LADO_DIREITO),
            ("furtivo", tv.LADO_ESQUERDO), ("aventura", tv.LADO_DIREITO),
            ("souls", tv.LADO_ESQUERDO)} <= set(CASOS)


@pytest.mark.parametrize(("estilo", "lado"), CASOS, ids=[f"{e}-{lado}" for e, lado in CASOS])
@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("transporte", [CABO, RADIO])
def test_o_padrao_do_estilo_entra_no_gatilho_que_tem_momento(
    transporte: str, modo: str, estilo: str, lado: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No lado com momento, o gesto do estilo vibra o gatilho; os motores ficam em zero.

    MORDIDA: devolver o ``do_momento`` ao que o ``AtuadorDoPadraoNoGatilho`` de produção espera
    e o gatilho com momento não vibra nunca (Esportes, Furtivo, Aventura, Souls).
    """
    mac = P[0]
    mesa = _MesaComMomentos(monkeypatch, estilo, {mac: transporte}, modo)
    assert mesa.tem_momento(mac, lado)
    mesa.gesto(mac, lado, 0.0)
    mesa.correr(0.0, 2.5)
    assert _vibrou(mesa.lado_no_fio(mac, lado)), "o padrão cedeu ao momento do efeito"
    assert all(visto[0] == (0, 0) for visto in mesa.vistos[mac]), "o corpo vibrou"
    assert not mesa.rumble, "o padrão foi aos motores"
    assert not mesa.motor.pendentes


@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("transporte", [CABO, RADIO])
def test_a_arma_segue_mandando_no_r2(
    transporte: str, modo: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No Terror o R2 tem momento e arma: a arma manda, e o padrão não entra ali."""
    mac = P[0]
    mesa = _MesaComMomentos(monkeypatch, "terror", {mac: transporte}, modo)
    assert mesa.tem_momento(mac, tv.LADO_DIREITO)
    mesa.gesto(mac, tv.LADO_DIREITO, 0.0)
    mesa.correr(0.0, 2.5)
    assert not _vibrou(mesa.lado_no_fio(mac, tv.LADO_DIREITO)), "o padrão passou por cima da arma"


@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("transportes", [
    (CABO, CABO, CABO, CABO),
    (RADIO, RADIO, RADIO, RADIO),
    (CABO, RADIO, CABO, RADIO),
    (RADIO, CABO, RADIO, CABO),
], ids=["4-cabos", "4-radios", "cabo-na-frente", "radio-na-frente"])
@pytest.mark.parametrize("ordem", [(0, 1, 2, 3), (3, 1, 0, 2)], ids=["p1-primeiro", "p4-primeiro"])
def test_p1_a_p4_cada_um_sente_o_padrao_no_gatilho_com_momento(
    modo: str, transportes: tuple[str, ...], ordem: tuple[int, ...],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Esportes, a mesa inteira: cada controle que aperta vibra o gatilho dele, com momento."""
    ligados = {P[i]: transportes[i] for i in ordem}
    mesa = _MesaComMomentos(monkeypatch, "esportes", ligados, modo)
    lados = {P[i]: (tv.LADO_ESQUERDO if i % 2 else tv.LADO_DIREITO) for i in range(4)}
    apertam = [P[i] for i in ordem[:3]]
    for n, mac in enumerate(apertam):
        mesa.gesto(mac, lados[mac], n * 0.05)
    mesa.correr(0.0, 2.5)
    for mac in ligados:
        assert all(visto[0] == (0, 0) for visto in mesa.vistos[mac]), mac
        vibrou = _vibrou(mesa.lado_no_fio(mac, lados[mac]))
        assert vibrou == (mac in apertam), mac
    assert not mesa.rumble


def _sem_repetir(blocos: list[bytes]) -> list[bytes]:
    return [b for i, b in enumerate(blocos) if i == 0 or b != blocos[i - 1]]


@pytest.mark.parametrize(("estilo", "lado"), [("aventura", tv.LADO_DIREITO),
                                              ("esportes", tv.LADO_ESQUERDO)])
@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("transporte", [CABO, RADIO])
def test_o_momento_espera_o_padrao_inteiro_e_volta_depois(
    transporte: str, modo: str, estilo: str, lado: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Com o dedo no gatilho, o padrão toca todos os passos dele e o momento volta no fim.

    MORDIDA: tirar o ``padrao_no_gatilho.toca`` do que o ``AtuadorDosMomentos`` de produção
    espera e o momento da Aventura escreve por cima do primeiro passo da Onda.
    """
    mac = P[0]
    mesa = _MesaComMomentos(monkeypatch, estilo, {mac: transporte}, modo)
    monkeypatch.setattr(mesa.motor.borda_do_dedo, "apertado", lambda _u, _l: True)
    mesa.correr(0.0, 0.5)
    mesa.gesto(mac, lado, 0.55)
    mesa.correr(0.55, 3.0)
    padrao = pv.padrao_no_gatilho(pv.DO_ESTILO, estilo)
    assert padrao is not None
    forca = tv.FORCA_DO_DEGRAU[_estilo(estilo).vibracao]
    passos = _sem_repetir([tv.bloco_do_passo_no_gatilho(max(e, d), forca)
                           for _ms, e, d in pv.PADROES[padrao]])
    vistos = _sem_repetir(mesa.lado_no_fio(mac, lado))
    inicio = next((i for i, b in enumerate(vistos) if vistos[i:i + len(passos)] == passos), None)
    assert inicio is not None, "o momento escreveu por cima de um passo do padrão"
    perfil = mesa.perfil[mac][1 if lado == tv.LADO_ESQUERDO else 2]
    assert vistos[-1] not in (perfil, *passos), "o momento não voltou depois do padrão"
