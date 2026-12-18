from __future__ import annotations

from collections.abc import MutableMapping, Sequence
from typing import Any

import pytest
import structlog

from hefesto_dualsense4unix.integrations import alto_falante_bt as afb
from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
from hefesto_dualsense4unix.integrations import haptica_bt
from hefesto_dualsense4unix.integrations import haptica_do_cabo as hc
from hefesto_dualsense4unix.integrations.audio_ks_dualsense import MARCA_DO_LACO_DO_CABO
from hefesto_dualsense4unix.integrations.haptica_do_cabo import (
    HapticaDoCabo,
    RotaDoCabo,
    chave_do_aparelho,
)
from hefesto_dualsense4unix.profiles.schema import HAPTICA_PCT_MAX, fator_da_haptica
from tests.unit import pactl_json_de_mentira as pj

_DONO = "aa:bb:cc:00:00:0b"
_MARCA = "APARELHOBRANCO"
_ROTA = RotaDoCabo(captura="61157", destino="60332", dono=_DONO)
_NORMA = 65536
_CANAIS = ("front-left", "front-right", "rear-left", "rear-right")


def _bruto(fator: float) -> int:
    return 0 if fator <= 0 else round(fator ** (1 / 3) * _NORMA)


def _nome_da_midia() -> str:
    return f"{MARCA_DO_LACO_DO_CABO}{chave_do_aparelho(_MARCA)} output"


class _Servidor:
    def __init__(self, *, aplica: bool = True) -> None:
        self.fluxos: dict[int, dict[str, Any]] = {}
        self.guardado: dict[str, list[int]] = {}
        self.escritas: list[list[str]] = []
        self.aplica = aplica
        self._proximo = 300

    def nasce(self, nome: str) -> int:
        self._proximo += 1
        volume = list(self.guardado.get(nome, [_NORMA] * 4))
        self.fluxos[self._proximo] = {"nome": nome, "volume": volume}
        return self._proximo

    def restaura(self, indice: int, volume: Sequence[int]) -> None:
        self.fluxos[indice]["volume"] = list(volume)

    def motores(self, indice: int) -> list[int]:
        return list(self.fluxos[indice]["volume"][2:])

    def __call__(self, argv: list[str]) -> str | None:
        if pj.e_lista_json(argv, "sink-inputs"):
            return pj.texto(*(
                {**pj.fluxo(i, 60332, props={
                    "media.name": f["nome"],
                    "node.name": "output." + f["nome"].removesuffix(" output"),
                }), "channel_map": ",".join(_CANAIS), "volume": {
                    canal: {"value": v, "value_percent": f"{round(v * 100 / _NORMA)}%",
                            "db": "0.00 dB"}
                    for canal, v in zip(_CANAIS, f["volume"], strict=True)}}
                for i, f in self.fluxos.items()))
        if argv[:2] == ["pactl", "set-sink-input-volume"]:
            self.escritas.append(list(argv))
            indice = int(argv[2])
            if indice not in self.fluxos or not pj.o_pactl_aceita_os_volumes(argv[3:]):
                return None
            if self.aplica:
                volume = [_bruto(float(v)) for v in argv[3:]]
                self.fluxos[indice]["volume"] = volume
                self.guardado[self.fluxos[indice]["nome"]] = volume
            return ""
        return ""


class _Lacos:
    def __init__(self) -> None:
        self.ligados: set[str] = set()

    def esta_ligado(self, chave: str) -> bool:
        return chave in self.ligados

    def ligar(self, chave: str, **_kw: object) -> bool:
        self.ligados.add(chave)
        return True

    def desligar(self, chave: str) -> None:
        self.ligados.discard(chave)


@pytest.fixture
def servidor(monkeypatch: pytest.MonkeyPatch) -> _Servidor:
    s = _Servidor()
    monkeypatch.setattr(afb, "_rodar", s)
    return s


def _linhas(
    diario: list[MutableMapping[str, Any]], evento: str
) -> list[MutableMapping[str, Any]]:
    return [r for r in diario if r["event"] == evento and r["log_level"] == "info"]


def test_os_126_por_cento_sao_o_fator_dois() -> None:
    assert _bruto(2.0) == 82570
    assert round(_bruto(2.0) * 100 / _NORMA) == 126


def test_o_laco_que_nasce_depois_recebe_o_ganho_na_passada_seguinte(servidor: _Servidor) -> None:
    servidor.guardado[_nome_da_midia()] = [_NORMA, _NORMA, 0, 0]
    cabo = HapticaDoCabo(_Lacos())
    with structlog.testing.capture_logs() as diario:
        cabo.casar({_MARCA: _ROTA}, {_MARCA: 2.0})
        assert not cabo.leva_os_motores(_MARCA)
        indice = servidor.nasce(_nome_da_midia())
        assert servidor.motores(indice) == [0, 0], "o fluxo nasce com o volume guardado"
        for _ in range(3):
            cabo.casar({_MARCA: _ROTA}, {_MARCA: 2.0})
    assert servidor.motores(indice) == [82570, 82570]
    assert cabo.leva_os_motores(_MARCA)
    assert len(servidor.escritas) == 1, f"escreveu {len(servidor.escritas)} vezes"
    assert len(_linhas(diario, "haptica_do_cabo_portao")) == 1
    assert _linhas(diario, "haptica_do_cabo_portao_falhou") == [], (
        "a passada em que o laço acabou de subir não é falha")


def test_o_stream_restore_que_chega_depois_nao_decide_o_ganho(servidor: _Servidor) -> None:
    indice = servidor.nasce(_nome_da_midia())
    cabo = HapticaDoCabo(_Lacos())
    cabo.casar({_MARCA: _ROTA}, {_MARCA: 2.0})
    cabo.casar({_MARCA: _ROTA}, {_MARCA: 2.0})
    assert servidor.motores(indice) == [82570, 82570]
    servidor.restaura(indice, [_NORMA, _NORMA, 0, 0])
    cabo.casar({_MARCA: _ROTA}, {_MARCA: 2.0})
    assert servidor.motores(indice) == [82570, 82570], "a restauração velha ficou no fluxo"


def test_o_pactl_que_responde_sem_aplicar_nao_confirma(servidor: _Servidor) -> None:
    servidor.aplica = False
    indice = servidor.nasce(_nome_da_midia())
    cabo = HapticaDoCabo(_Lacos())
    with structlog.testing.capture_logs() as diario:
        for _ in range(3):
            cabo.casar({_MARCA: _ROTA}, {_MARCA: 0.5})
    assert servidor.motores(indice) == [_NORMA, _NORMA]
    assert not cabo.leva_os_motores(_MARCA), "o rc 0 passou por volume aplicado"
    assert len(servidor.escritas) == 3, "cada passada tenta de novo"
    falhas = _linhas(diario, "haptica_do_cabo_portao_falhou")
    assert [(r["motivo"], r["uniq"]) for r in falhas] == [("fluxo_nao_confirmou", _DONO)]
    assert _linhas(diario, "haptica_do_cabo_portao") == []


def test_o_fluxo_que_ja_nasce_no_ganho_nao_se_reescreve(servidor: _Servidor) -> None:
    servidor.guardado[_nome_da_midia()] = [_NORMA, _NORMA, _bruto(2.0), _bruto(2.0)]
    servidor.nasce(_nome_da_midia())
    cabo = HapticaDoCabo(_Lacos())
    with structlog.testing.capture_logs() as diario:
        cabo.casar({_MARCA: _ROTA}, {_MARCA: 2.0})
        cabo.casar({_MARCA: _ROTA}, {_MARCA: 2.0})
    assert servidor.escritas == []
    assert cabo.leva_os_motores(_MARCA)
    assert len(_linhas(diario, "haptica_do_cabo_portao")) == 1


def test_o_ganho_novo_chega_ao_fluxo_e_ao_proximo_laco(servidor: _Servidor) -> None:
    lacos = _Lacos()
    indice = servidor.nasce(_nome_da_midia())
    cabo = HapticaDoCabo(lacos)
    cabo.casar({_MARCA: _ROTA}, {_MARCA: 2.0})
    cabo.casar({_MARCA: _ROTA}, {_MARCA: 2.0})
    cabo.casar({_MARCA: _ROTA}, {_MARCA: 0.5})
    assert servidor.motores(indice) == [_bruto(0.5)] * 2
    cabo.soltar(_MARCA)
    del servidor.fluxos[indice]
    novo = servidor.nasce(_nome_da_midia())
    assert servidor.motores(novo) == [_bruto(0.5)] * 2, "a restauração só repete a última escrita"


def test_o_laco_que_nao_nasce_diz_a_falha_uma_vez(servidor: _Servidor) -> None:
    cabo = HapticaDoCabo(_Lacos())
    with structlog.testing.capture_logs() as diario:
        for _ in range(4):
            cabo.casar({_MARCA: _ROTA}, {_MARCA: 1.0})
    falhas = _linhas(diario, "haptica_do_cabo_portao_falhou")
    assert [r["motivo"] for r in falhas] == ["sem_fluxo_do_laco"]


def test_quatro_no_cabo_cada_um_no_seu_ganho(servidor: _Servidor) -> None:
    ganhos = {"APARELHOGHJKMN": 2.0, "APARELHOPQRSTU": 1.0, "APARELHOVWXYZG": 0.5,
              "APARELHOHJKMNP": 0.0}
    rotas = {marca: RotaDoCabo(captura=f"{611 + n}", destino=f"{603 + n}",
                               dono=f"aa:bb:cc:00:00:0{n + 1}")
             for n, marca in enumerate(ganhos)}
    nome = {m: f"{MARCA_DO_LACO_DO_CABO}{chave_do_aparelho(m)} output" for m in ganhos}
    servidor.guardado[nome["APARELHOGHJKMN"]] = [_NORMA, _NORMA, 0, 0]
    servidor.guardado[nome["APARELHOVWXYZG"]] = [_NORMA, _NORMA, _bruto(2.0), _bruto(2.0)]
    cabo = HapticaDoCabo(_Lacos())
    cabo.casar(rotas, ganhos)
    indice = {marca: servidor.nasce(nome[marca]) for marca in ganhos}
    cabo.casar(rotas, ganhos)
    cabo.casar(rotas, ganhos)
    for marca, ganho in ganhos.items():
        assert servidor.motores(indice[marca]) == [_bruto(ganho)] * 2, marca
        assert cabo.leva_os_motores(marca) is (ganho > 0), marca
    escritas = len(servidor.escritas)
    servidor.restaura(indice["APARELHOVWXYZG"], [_NORMA, _NORMA, 0, 0])
    cabo.casar(rotas, ganhos)
    assert servidor.motores(indice["APARELHOVWXYZG"]) == [_bruto(0.5)] * 2
    assert [e[2] for e in servidor.escritas[escritas:]] == [str(indice["APARELHOVWXYZG"])]


_PCTS = (25, 50, 75, HAPTICA_PCT_MAX)
_AMOSTRA = 12000


def _via_do_cabo(fator: float) -> float:
    return float((hc.bruto_do_fator(float(hc.volume_dos_motores(fator))) / hc.VOLUME_NORMAL) ** 3)


def _via_do_radio(fator: float) -> float:
    saiu = haptica_bt.ConversorDeHaptica(ganho=fator)._para_int8(_AMOSTRA)
    saiu = saiu - 256 if saiu > haptica_bt._PICO_INT8 else saiu
    return (saiu / haptica_bt._PICO_INT8) / (_AMOSTRA / haptica_bt._PICO_INT16)


def _teto_dos_atuadores(fator: float) -> float:
    tocador = eh.TocadorDoRumble("prova", argv_de=lambda *_a: [], ganho_da_via=lambda _dono: fator)
    return float(tocador.tetos_da_mistura()[2])


@pytest.mark.parametrize("pct", _PCTS)
def test_a_via_aplica_o_mesmo_ganho_no_cabo_e_no_radio(pct: int) -> None:
    fator = fator_da_haptica(pct)
    assert _via_do_cabo(fator) == pytest.approx(fator, rel=0.01)
    assert _via_do_radio(fator) == pytest.approx(_via_do_cabo(fator), rel=0.03)


@pytest.mark.parametrize("pct", _PCTS)
def test_a_mistura_chega_ao_mesmo_nivel_nos_dois_e_nao_passa_do_fundo_de_escala(pct: int) -> None:
    fator = fator_da_haptica(pct)
    teto = _teto_dos_atuadores(fator)
    no_cabo, no_radio = teto * _via_do_cabo(fator), teto * _via_do_radio(fator)
    assert no_cabo == pytest.approx(no_radio, rel=0.03)
    assert no_cabo == pytest.approx(eh.TETO_DA_MISTURA * min(fator, 1.0), rel=0.01)


def test_fora_da_faixa_o_no_do_cabo_fica_calado() -> None:
    assert hc.volume_dos_motores(-3) == "0.0000"
    assert hc.bruto_do_fator(0) == 0
