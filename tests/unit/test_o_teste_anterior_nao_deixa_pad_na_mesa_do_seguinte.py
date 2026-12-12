from __future__ import annotations

from collections.abc import Iterator

import pytest

from hefesto_dualsense4unix.integrations.uhid_gamepad import (
    esperar_as_descidas,
    parar_fora_do_tique,
)
from tests.unit.apoio_dois_vpads_nunca_tem_o_mesmo_mac import (
    KernelDoHidPlaystation,
    kernel_de_mentira,
)
from tests.unit.apoio_o_buraco_de_quem_saiu_se_fecha_no_jogo import (
    MesaHonesta,
    _o_prazo_passa_e_o_usuario_renumera,
    montar_honesto,
)
from tests.unit.apoio_o_jogo_espera_a_carta_do_lugar_guardado import (  # noqa: F401
    MATRIZ,
    UNIQS,
    config_isolado,
)


@pytest.fixture
def kernel(monkeypatch: pytest.MonkeyPatch) -> Iterator[KernelDoHidPlaystation]:
    with kernel_de_mentira(monkeypatch) as k:
        yield k


def _o_jogo_nao_ve(ensaio: MesaHonesta, vpad: object) -> None:
    assert not getattr(vpad, "vivo", True), "o pad parado segue vivo no ensaio"
    assert all(v is not vpad for v in ensaio.jogo.ve()[1].values()), (
        f"o jogo segue vendo o pad parado: {ensaio.jogo.ve()[1]}"
    )


@pytest.mark.usefixtures("config_isolado")
class TestOPadParadoNoTiqueSaiDoJogo:
    @MATRIZ
    def test_quem_sai_e_quem_renasce_atras_dele_saem_do_jogo(
        self, monkeypatch: pytest.MonkeyPatch, kernel: KernelDoHidPlaystation,
        quantos: int, transporte: str,
    ) -> None:
        ensaio = montar_honesto(monkeypatch, kernel, quantos, transporte)
        antes = {u: ensaio.vpad_de(u) for u in UNIQS[1:quantos]}
        assert all(getattr(v, "backend", None) == "uhid" for v in antes.values())

        ensaio.mesa.levantar(UNIQS[1])
        _o_prazo_passa_e_o_usuario_renumera(ensaio, 0.0)

        parados = [v for u, v in antes.items() if ensaio.vpad_de(u) is not v]
        assert len(parados) == quantos - 1, "quem saiu ou quem ficou atrás não desceu"
        for velho in parados:
            _o_jogo_nao_ve(ensaio, velho)
        ensaio.o_jogo_segue_a_tela()

    @MATRIZ
    def test_a_parada_no_tique_e_a_do_stop_saem_do_jogo_igual(
        self, monkeypatch: pytest.MonkeyPatch, kernel: KernelDoHidPlaystation,
        quantos: int, transporte: str,
    ) -> None:
        ensaio = montar_honesto(monkeypatch, kernel, quantos, transporte)
        no_tique = ensaio.vpad_de(UNIQS[quantos - 1])
        posto = ensaio.vpad_do_p1

        parar_fora_do_tique(no_tique)
        esperar_as_descidas()
        _o_jogo_nao_ve(ensaio, no_tique)
        posto.stop()
        _o_jogo_nao_ve(ensaio, posto)
