"""A sincronia com a TV se mede: a conta devolve o atraso conhecido e o ensaio recusa o que briga.

`scripts/ensaios/a_sincronia_com_a_tv.py` (29/11/2026) junta o som da TV, gravado pelo microfone de
outro controle, ao tato do controle, por clique. Aqui o WAV e o giro são sintéticos, com o clique
posto num atraso conhecido, e o estado do daemon é montado pela régua.

MORDIDA: com 50 ms a mais injetados no som gravado a medida sobe 50 ms; sem subtrair a latência
declarada do gravador a conta erra por essa latência; a diferença com o sinal trocado
inverte a leitura; o tato contado de outra origem que não o carimbo do clique erra o atraso
conhecido do giro.
"""

from __future__ import annotations

import importlib.util
import json
import random
import struct
import sys
import wave
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "ensaios" / "a_sincronia_com_a_tv.py"
PAGINA = RAIZ / "docs" / "protocol" / "latencia-do-tato.md"

TAXA = 48_000
INICIO = 1000.0
CARIMBOS = [1000.5, 1001.5, 1002.5]


def _carregar() -> ModuleType:
    spec = importlib.util.spec_from_file_location("a_sincronia_com_a_tv", SCRIPT)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


S = _carregar()


def _wav(caminho: Path, cliques_s: list[float], segundos: float = 4.0) -> None:
    """Ruído baixo e, em cada `cliques_s` (instantes absolutos), uma rajada de 5 ms."""
    acaso = random.Random(7)
    amostras = [acaso.uniform(-0.002, 0.002) for _ in range(int(segundos * TAXA))]
    for instante in cliques_s:
        inicio = round((instante - INICIO) * TAXA)
        for i in range(inicio, inicio + int(0.005 * TAXA)):
            amostras[i] = 0.5 if (i // 12) % 2 else -0.5
    with wave.open(str(caminho), "wb") as arq:
        arq.setnchannels(1)
        arq.setsampwidth(2)
        arq.setframerate(TAXA)
        arq.writeframes(struct.pack(f"<{len(amostras)}h", *(round(v * 32767) for v in amostras)))


def _tv(
    tmp_path: Path, atraso_ms: float, gravador_ms: float, declarado_ms: float,
) -> list[float | None]:
    caminho = tmp_path / "tv.wav"
    _wav(caminho, [c + (atraso_ms + gravador_ms) / 1000.0 for c in CARIMBOS])
    medidas: list[float | None] = S.atrasos_da_tv_ms(
        S.ler_o_wav(caminho, INICIO), CARIMBOS, declarado_ms,
    )
    return medidas


def test_a_conta_devolve_o_atraso_conhecido_da_tv(tmp_path: Path) -> None:
    for medido in _tv(tmp_path, 80.0, 20.0, 20.0):
        assert medido == pytest.approx(80.0, abs=1.5)


def test_cinquenta_ms_injetados_sobem_cinquenta_na_medida(tmp_path: Path) -> None:
    base = _tv(tmp_path, 80.0, 20.0, 20.0)
    mais = _tv(tmp_path, 130.0, 20.0, 20.0)
    for antes, depois in zip(base, mais, strict=True):
        assert antes is not None and depois is not None
        assert depois - antes == pytest.approx(50.0, abs=1.5)


def test_a_latencia_declarada_do_gravador_se_desconta(tmp_path: Path) -> None:
    sem_declarar = _tv(tmp_path, 80.0, 20.0, 0.0)
    declarando = _tv(tmp_path, 80.0, 20.0, 20.0)
    for cru, certo in zip(sem_declarar, declarando, strict=True):
        assert cru is not None and certo is not None
        assert cru - certo == pytest.approx(20.0, abs=0.01)


def test_clique_sem_som_e_none_e_nunca_zero(tmp_path: Path) -> None:
    caminho = tmp_path / "tv.wav"
    _wav(caminho, [CARIMBOS[0] + 0.1, CARIMBOS[2] + 0.1])
    medidas = S.atrasos_da_tv_ms(S.ler_o_wav(caminho, INICIO), CARIMBOS, 0.0)
    assert medidas[0] is not None and medidas[2] is not None
    assert medidas[1] is None


def test_a_gravacao_sem_ruido_antes_do_carimbo_nao_mede(tmp_path: Path) -> None:
    caminho = tmp_path / "tv.wav"
    _wav(caminho, [INICIO + 0.12])
    with pytest.raises(S.SemMedicao, match="ruído"):
        S.atrasos_da_tv_ms(S.ler_o_wav(caminho, INICIO), [INICIO + 0.05], 0.0)


def test_o_wav_de_8_bits_e_recusado(tmp_path: Path) -> None:
    caminho = tmp_path / "oito.wav"
    with wave.open(str(caminho), "wb") as arq:
        arq.setnchannels(1)
        arq.setsampwidth(1)
        arq.setframerate(8000)
        arq.writeframes(b"\x80" * 80)
    with pytest.raises(S.SemMedicao, match="16 bits"):
        S.ler_o_wav(caminho, 0.0)


def _giro(atrasos_ms: list[float | None], segundos: float = 4.0) -> list[list[float]]:
    """Quadros de 4 ms com ruído baixo e, em cada clique com atraso, 60 ms de vibração."""
    acaso = random.Random(11)
    quadros: list[list[float]] = []
    for n in range(int(segundos / 0.004)):
        t = INICIO + n * 0.004
        x, y, z = (acaso.uniform(-0.1, 0.1) for _ in range(3))
        for carimbo, atraso in zip(CARIMBOS, atrasos_ms, strict=True):
            if atraso is not None and 0 <= t - (carimbo + atraso / 1000.0) < 0.060:
                x += 40.0 if n % 2 else -40.0
        quadros.append([t, x, y, z])
    return quadros


def _quadros(atrasos_ms: list[float | None]) -> list[Any]:
    tato = S._do_tato()
    return [tato.Quadro(*q) for q in _giro(atrasos_ms)]


def test_o_tato_conta_do_carimbo_do_clique() -> None:
    for medido in S.tato_por_clique_ms(_quadros([130.0, 130.0, 130.0]), CARIMBOS):
        assert medido == pytest.approx(130.0, abs=4.5)


def test_cinquenta_ms_a_mais_no_giro_sobem_cinquenta_no_tato() -> None:
    base = S.tato_por_clique_ms(_quadros([130.0] * 3), CARIMBOS)
    mais = S.tato_por_clique_ms(_quadros([180.0] * 3), CARIMBOS)
    for antes, depois in zip(base, mais, strict=True):
        assert antes is not None and depois is not None
        assert depois - antes == pytest.approx(50.0, abs=4.5)


def test_clique_sem_vibracao_e_none_e_nunca_zero() -> None:
    medidas = S.tato_por_clique_ms(_quadros([130.0, None, 130.0]), CARIMBOS)
    assert medidas[0] is not None and medidas[2] is not None
    assert medidas[1] is None


def test_o_giro_fora_do_formato_nao_mede(tmp_path: Path) -> None:
    caminho = tmp_path / "giro.json"
    caminho.write_text(json.dumps([[1.0, 2.0]]), encoding="utf-8")
    with pytest.raises(S.SemMedicao, match="t, x, y, z"):
        S.ler_o_giro(caminho)


def test_a_diferenca_e_tato_menos_tv_e_pula_o_clique_sem_um_lado() -> None:
    assert S.diferencas_ms([130.0, None, 100.0], [100.0, 90.0, None]) == [30.0, None, None]
    assert S.diferencas_ms([80.0], [100.0]) == [-20.0]


def test_a_diferenca_de_listas_de_tamanhos_diferentes_nao_mede() -> None:
    with pytest.raises(S.SemMedicao, match="o clique tem de ser o mesmo"):
        S.diferencas_ms([1.0, 2.0], [1.0])


@pytest.mark.parametrize(
    ("mediana", "frase"),
    [
        (30.0, "o controle chega depois da TV"),
        (-30.0, "o controle chega antes da TV"),
        (0.0, "o controle e a TV chegam juntos"),
        (None, "sem medida"),
    ],
)
def test_a_leitura_segue_o_sinal_da_mediana(mediana: float | None, frase: str) -> None:
    assert S.veredito(mediana) == frase


ESTADO_LIVRE = {
    "controllers": [{"connected": True}, {"connected": True}],
    "jogo_steam": {"lido": True, "appid": None},
    "game_signal": {"authority": "daemon"},
}


def test_sem_recusa_com_dois_controles_sem_jogo_e_gravador_declarado() -> None:
    assert S.recusas(ESTADO_LIVRE, 20.0) == []


@pytest.mark.parametrize(
    ("estado", "gravador", "recusa"),
    [
        (ESTADO_LIVRE, None, S.RECUSA_SEM_GRAVADOR),
        (None, 20.0, S.RECUSA_SEM_ESTADO),
        ({**ESTADO_LIVRE, "jogo_steam": {"lido": True, "appid": 1234}}, 20.0, S.RECUSA_JOGO),
        ({**ESTADO_LIVRE, "game_signal": {"authority": "game"}}, 20.0, S.RECUSA_JOGO),
        ({**ESTADO_LIVRE, "jogo_steam": {"lido": False, "appid": None}}, 20.0,
         S.RECUSA_JOGO_INCERTO),
        ({**ESTADO_LIVRE, "jogo_steam": None}, 20.0, S.RECUSA_JOGO_INCERTO),
        ({**ESTADO_LIVRE, "game_signal": {"authority": "unknown"}}, 20.0, S.RECUSA_JOGO_INCERTO),
        ({k: v for k, v in ESTADO_LIVRE.items() if k != "game_signal"}, 20.0,
         S.RECUSA_JOGO_INCERTO),
        ({**ESTADO_LIVRE, "controllers": [{"connected": True}]}, 20.0, S.RECUSA_POUCOS_CONTROLES),
        (
            {**ESTADO_LIVRE, "controllers": [{"connected": True}, {"connected": False}]},
            20.0,
            S.RECUSA_POUCOS_CONTROLES,
        ),
        ({**ESTADO_LIVRE, "controllers": [{"connected": True}, {}]}, 20.0,
         S.RECUSA_POUCOS_CONTROLES),
    ],
)
def test_o_instrumento_recusa_o_que_briga_com_o_ensaio(
    estado: dict[str, Any] | None, gravador: float | None, recusa: str,
) -> None:
    assert recusa in S.recusas(estado, gravador)


def _pasta_do_ensaio(
    tmp_path: Path, tato_ms: list[float | None], estado: dict[str, Any],
) -> list[str]:
    _wav(tmp_path / "tv.wav", [c + 0.100 for c in CARIMBOS])
    (tmp_path / "carimbos.json").write_text(json.dumps(CARIMBOS), encoding="utf-8")
    (tmp_path / "giro.json").write_text(json.dumps(_giro(tato_ms)), encoding="utf-8")
    (tmp_path / "estado.json").write_text(json.dumps(estado), encoding="utf-8")
    return [
        "--carimbos", str(tmp_path / "carimbos.json"),
        "--gravacao", str(tmp_path / "tv.wav"),
        "--inicio-da-gravacao", str(INICIO),
        "--giro", str(tmp_path / "giro.json"),
        "--estado", str(tmp_path / "estado.json"),
        "--transporte", "cabo", "--controle", "P1",
    ]


def test_a_linha_de_comando_imprime_a_linha_da_tabela(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    args = _pasta_do_ensaio(tmp_path, [130.0, 130.0, 130.0], ESTADO_LIVRE)
    assert S.main([*args, "--latencia-do-gravador-ms", "20"]) == 0
    linhas = capsys.readouterr().out.strip().splitlines()
    assert linhas[0].startswith("| transporte |")
    assert linhas[2].startswith("| cabo | P1 | sem ponte | 3 de 3 |")
    assert "o controle chega depois da TV" in linhas[2]


def test_a_linha_de_comando_com_o_tato_antes_da_tv_le_antes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    args = _pasta_do_ensaio(tmp_path, [60.0, 60.0, 60.0], ESTADO_LIVRE)
    assert S.main([*args, "--latencia-do-gravador-ms", "0"]) == 0
    assert "o controle chega antes da TV" in capsys.readouterr().out


def test_a_linha_de_comando_recusa_sem_o_gravador_declarado(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    args = _pasta_do_ensaio(tmp_path, [130.0, 130.0, 130.0], ESTADO_LIVRE)
    assert S.main(args) == S.RC_RECUSADO
    assert S.RECUSA_SEM_GRAVADOR in capsys.readouterr().out


def test_a_linha_de_comando_com_jogo_aberto_recusa(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    args = _pasta_do_ensaio(tmp_path, [130.0] * 3, {**ESTADO_LIVRE, "jogo_steam": {"appid": 7}})
    assert S.main([*args, "--latencia-do-gravador-ms", "20"]) == S.RC_RECUSADO
    assert S.RECUSA_JOGO in capsys.readouterr().out


def test_a_pagina_do_tato_traz_a_secao_e_a_tabela_da_sincronia() -> None:
    texto = PAGINA.read_text(encoding="utf-8")
    assert "## A sincronia com a TV" in texto
    assert "scripts/ensaios/a_sincronia_com_a_tv.py" in texto
    assert S.CABECALHO_DA_TABELA.splitlines()[0] in texto
