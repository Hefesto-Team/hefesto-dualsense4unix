"""O ZERO TRES SEIS SE MEDE NA MESA.

Decisão: D-2911-O-ZERO-TRES-SEIS-SE-MEDE-COM-CONTROLE-NEGATIVO-E-ESCADA.

O ensaio `a_ponte_em_fatias_no_ar.py` fecha a sessão com um controle negativo (0 pontes contra
0 pontes) que a tabela gravada tem de trazer, e sobe pontes além do teto uma por vez, parando na
primeira queda, só com `--alem-do-teto`. Tudo em dublê: nada toca rádio, daemon nem servidor de som.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.unit.test_a_ponte_se_conta_em_fatias_no_ar import (
    ADAPTADOR,
    _carregar,
    _INSTRUMENTO,
    SAIDA_SEM_PONTE,
    _Mesa,
    _rodar,
)

QUATRO = ("aabbcc0000a1", "aabbcc0000a2", "aabbcc0000a3", "aabbcc0000a4")


@pytest.fixture(scope="module")
def inst() -> Any:
    return _carregar(_INSTRUMENTO, "_regua_o_zero_tres_seis")


class _MesaDeQuatro(_Mesa):
    """Quatro controles; a ponte de número `cai_na` derruba todas, depois de `segundos` de pé."""

    def __init__(
        self, *, cai_na: int | None = None, segundos: float = 2.0, atraso: float = 0.0
    ) -> None:
        super().__init__()
        self.cai_na = cai_na
        self.segundos = segundos
        self.atraso = atraso
        self.desde: float | None = None
        self.inicio: dict[str, float] = {}
        self.de_pe = 0

    def tocar(self, uniq: str, dbfs: float | None) -> Any:
        self.inicio[uniq] = self.relogio.agora
        return super().tocar(uniq, dbfs)

    def estado(self) -> dict[str, Any] | None:
        pontes = [
            u
            for u, d in self.tocando.items()
            if d is not None and self.relogio.agora - self.inicio[u] >= self.atraso
        ]
        caiu = False
        if self.cai_na is not None and len(pontes) >= self.cai_na:
            if self.desde is None:
                self.desde = self.relogio.agora
            caiu = self.relogio.agora - self.desde >= self.segundos
        de_pe = [] if caiu else pontes
        self.de_pe = len(de_pe)
        controles = [
            {
                "uniq": u,
                "transport": "bt",
                "connected": True,
                "adaptador": ADAPTADOR,
                "hz_movimento": 187.5 - 93.75 * len(de_pe) / 4,
                "ponte_do_radio": "som" if u in de_pe else None,
            }
            for u in QUATRO
        ]
        return {"controllers": controles, "jogo_steam": {"lido": True, "appid": None}}

    def ar(self) -> dict[str, Any]:
        from hefesto_dualsense4unix.integrations.ar_do_adaptador import ArDoAdaptador

        return {
            ADAPTADOR: ArDoAdaptador(
                hci=0, endereco=ADAPTADOR, entrada_por_s=700.0,
                saida_por_s=SAIDA_SEM_PONTE + 93.75 * self.de_pe, conexoes=(),
            )
        }


def _janela(inst: Any, pontes: int, soma_hz: float, **kw: Any) -> Any:
    return inst.Janela(
        adaptador="1",
        rotulo="",
        controles=2,
        pontes=pontes,
        hz={"controle 1": soma_hz / 2, "controle 2": soma_hz / 2},
        **kw,
    )


class TestOControleNegativo:
    def test_a_sessao_fecha_com_uma_janela_sem_ponte(self, inst: Any, tmp_path: Path) -> None:
        """D-2911-O-ZERO-TRES-SEIS-SE-MEDE-COM-CONTROLE-NEGATIVO-E-ESCADA."""
        assert _rodar(inst, _Mesa(), tmp_path, "--medir") == 0
        linhas = [json.loads(x) for x in (tmp_path / "x.jsonl").read_text().splitlines()]
        assert [li["pontes"] for li in linhas] == [0, 1, 2, 0]

    def test_sem_controle_negativo_a_sessao_nao_se_repete(self, inst: Any, tmp_path: Path) -> None:
        assert _rodar(inst, _Mesa(), tmp_path, "--medir", "--sem-controle-negativo") == 0
        linhas = [json.loads(x) for x in (tmp_path / "x.jsonl").read_text().splitlines()]
        assert [li["pontes"] for li in linhas] == [0, 1, 2]

    def test_o_ruido_e_a_diferenca_entre_o_primeiro_e_o_ultimo_zero(self, inst: Any) -> None:
        janelas = [_janela(inst, 0, 350.0), _janela(inst, 1, 300.0), _janela(inst, 0, 340.0)]
        assert inst.ruido_do_zero(janelas) == {("1", 2): pytest.approx(20.0)}

    def test_um_zero_so_nao_diz_o_ruido(self, inst: Any) -> None:
        janelas = [_janela(inst, 0, 350.0), _janela(inst, 1, 300.0)]
        assert inst.ruido_do_zero(janelas) == {("1", 2): None}
        problemas = inst.conferir_o_controle_negativo(janelas)
        assert len(problemas) == 1 and "falta o controle negativo" in problemas[0]

    def test_ruido_dentro_do_limite_passa_e_fora_reprova(self, inst: Any) -> None:
        limite_hz = inst.RUIDO_MAXIMO_DO_ZERO / 2
        dentro = [
            _janela(inst, 0, 350.0),
            _janela(inst, 1, 300.0),
            _janela(inst, 0, 350.0 - limite_hz * 0.9),
        ]
        fora = [
            _janela(inst, 0, 350.0),
            _janela(inst, 1, 300.0),
            _janela(inst, 0, 350.0 - limite_hz * 1.5),
        ]
        assert inst.conferir_o_controle_negativo(dentro) == []
        problemas = inst.conferir_o_controle_negativo(fora)
        assert len(problemas) == 1 and "não separa a ponte do ruído" in problemas[0]

    def test_sem_tabela_gravada_nao_ha_o_que_cobrar(self, inst: Any) -> None:
        assert inst.conferir_o_controle_negativo(None) == []

    def test_a_janela_com_ponte_que_caiu_nao_conta_como_zero(self, inst: Any) -> None:
        janelas = [_janela(inst, 0, 350.0), _janela(inst, 0, 300.0, valida=False)]
        assert inst.ruido_do_zero(janelas) == {("1", 2): None}


class TestAEscadaAlemDoTeto:
    def test_sem_a_opcao_a_quinta_ponte_continua_recusada(
        self, inst: Any, tmp_path: Path
    ) -> None:
        mesa = _MesaDeQuatro()
        assert _rodar(inst, mesa, tmp_path, "--medir", "--pontes", "0,1,2,3,4,5") == 2
        assert any(inst.RECUSA_TRES_PONTES in e for e in mesa.escrito)
        assert mesa.toques == []

    def test_com_a_opcao_sobe_uma_por_vez_e_para_na_primeira_queda(
        self, inst: Any, tmp_path: Path
    ) -> None:
        mesa = _MesaDeQuatro(cai_na=3, segundos=2.0)
        codigo = _rodar(inst, mesa, tmp_path, "--medir", "--alem-do-teto", "--pontes", "0,1,2,3,4")
        assert codigo == 0
        linhas = [json.loads(x) for x in (tmp_path / "x.jsonl").read_text().splitlines()]
        assert [li["pontes"] for li in linhas] == [0, 1, 2, 3], "subiu a quarta depois da queda"
        assert linhas[2]["ate_cair_s"] is None
        assert linhas[3]["ate_cair_s"] is not None and linhas[3]["ate_cair_s"] <= 3.0
        assert any("a ponte caiu com 3 ponte(s)" in e for e in mesa.escrito)

    def test_sem_queda_a_escada_chega_ao_fim_e_fecha_com_o_zero(
        self, inst: Any, tmp_path: Path
    ) -> None:
        mesa = _MesaDeQuatro()
        codigo = _rodar(inst, mesa, tmp_path, "--medir", "--alem-do-teto", "--pontes", "0,1,2,3")
        assert codigo == 0
        linhas = [json.loads(x) for x in (tmp_path / "x.jsonl").read_text().splitlines()]
        assert [li["pontes"] for li in linhas] == [0, 1, 2, 3, 0]
        assert all(li["ate_cair_s"] is None for li in linhas)

    def test_ponte_que_ainda_nao_subiu_nao_conta_como_queda(
        self, inst: Any, tmp_path: Path
    ) -> None:
        mesa = _MesaDeQuatro(atraso=1.2)
        assert _rodar(inst, mesa, tmp_path, "--medir", "--pontes", "0,1") == 0
        linhas = [json.loads(x) for x in (tmp_path / "x.jsonl").read_text().splitlines()]
        assert linhas[1]["pontes"] == 1 and linhas[1]["ate_cair_s"] is None

    def test_a_ponte_que_cai_com_a_escada_ligada_nao_para_o_ensaio_dentro_do_teto(
        self, inst: Any, tmp_path: Path
    ) -> None:
        mesa = _MesaDeQuatro(cai_na=1, segundos=2.0)
        _rodar(inst, mesa, tmp_path, "--medir", "--pontes", "0,1,2")
        linhas = [json.loads(x) for x in (tmp_path / "x.jsonl").read_text().splitlines()]
        assert [li["pontes"] for li in linhas] == [0, 1, 2, 0], (
            "sem --alem-do-teto o ensaio não para na queda: a janela inválida fica fora da tabela"
        )
