"""O-PRIMEIRO-TOQUE-NAO-ESPERA-O-TOCADOR-NASCER-01: o passo curto sobrevive à partida do tocador.

D-2911-O-PASSO-PEDIDO-NA-PARTIDA-DO-TOCADOR-SE-REPOE: o tocador é o real e o processo é de
mentira, que demora ``PARTIDA_S`` para nascer e lê o cano em tempo de áudio. A medida, no mesmo
instrumento: o nível e os lados valem por instante, e o passo de 60 ms pedido e já solto antes
de o processo ler sai em silêncio (sem a cura: zero amostras). O toque e o estalo são fila de
amostras, e já saem inteiros, só atrasados: as réguas deles abaixo registram isso.

O prazo de 3 s do processo segue, e o serial do sink não se guarda (escolha, não medida): os
dois ``pactl`` custam menos de 10 ms cada, e a reposição cobre qualquer duração de partida.

A MORDIDA (executada, com o md5 conferido na volta): o ``_carimbar_o_pedido`` sem corpo →
``test_o_passo_de_60_ms_pedido_na_partida_toca_inteiro`` e o do nível reprovam; um bloco no
mínimo por pedido, o pedido repetido anotado de novo ou a reposição sem teto → a rajada, o pedido
repetido e o que muda a cada quadro reprovam, um cada.
"""

from __future__ import annotations

import contextlib
import os
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

import numpy as np
import pytest

from hefesto_dualsense4unix.integrations import alto_falante_bt
from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
from hefesto_dualsense4unix.integrations import transiente_do_jogo as tj

PARTIDA_S = 0.08
PASSO_S = 0.06
BLOCO_S = eh.QUADROS_POR_BLOCO / eh.TAXA_DO_ENDPOINT
CANAIS = alto_falante_bt.CANAIS_DA_HAPTICA


class Cano:
    """O ``stdin`` do processo de mentira: a ponta de escrita de um cano de verdade."""

    def __init__(self) -> None:
        self.leitura, self.escrita = os.pipe()
        self.lido = bytearray()
        self.fim = threading.Event()
        self.fio = threading.Thread(target=self._ler, daemon=True)
        self.fio.start()

    def fileno(self) -> int:
        return self.escrita

    def close(self) -> None:
        self.fim.set()
        with contextlib.suppress(OSError):
            os.close(self.escrita)

    def _ler(self) -> None:
        while not self.fim.is_set():
            try:
                dados = os.read(self.leitura, 4096)
            except OSError:
                return
            if not dados:
                return
            self.lido.extend(dados)
            time.sleep(0.01 * len(dados) / (eh.QUADROS_POR_BLOCO * CANAIS * 4))


class Processo:
    def __init__(self) -> None:
        self.stdin = Cano()

    def poll(self) -> int | None:
        return None

    def kill(self) -> None:
        self.stdin.fim.set()

    def wait(self, timeout: float | None = None) -> int:
        return 0


class Ensaio:
    """Um tocador real com o processo de mentira que nasce em ``PARTIDA_S``."""

    def __init__(self, marca: str, partida_s: float = PARTIDA_S) -> None:
        self.processos: list[Processo] = []

        def lancar(*_a: Any, **_k: Any) -> Processo:
            time.sleep(partida_s)
            processo = Processo()
            self.processos.append(processo)
            return processo

        self.tocador = eh.TocadorDoRumble(
            marca,
            argv_de=lambda *_a: ["pw-cat"],
            lancar=lancar,
            conferir=lambda _r: None,
            ganho_da_via=lambda _d: 1.0,
        )

    def tocado(self, esperar_s: float) -> np.ndarray:
        time.sleep(esperar_s)
        self.tocador.parar()
        if not self.processos:
            return np.zeros((0, CANAIS))
        dados = bytes(self.processos[0].stdin.lido)
        dados = dados[: len(dados) - len(dados) % (CANAIS * 4)]
        return np.frombuffer(dados, "<f4").reshape(-1, CANAIS)


def _ms_nao_mudos(quadros: np.ndarray, canais: tuple[int, ...]) -> float:
    ativo = (np.abs(quadros[:, list(canais)]) > 1e-4).any(axis=1)
    return float(ativo.sum()) * 1000.0 / eh.TAXA_DO_ENDPOINT


@pytest.fixture
def ensaio() -> Iterator[Callable[[str, float], Ensaio]]:
    abertas: list[Ensaio] = []

    def nova(marca: str, partida_s: float = PARTIDA_S) -> Ensaio:
        b = Ensaio(marca, partida_s)
        abertas.append(b)
        return b

    yield nova
    for b in abertas:
        b.tocador.parar()


def _passo_dos_lados(b: Ensaio, par: tuple[int, int]) -> None:
    b.tocador.levar_os_lados(*par, sink="s", dono="d")
    time.sleep(PASSO_S)
    b.tocador.levar_os_lados(0, 0, sink="s", dono="d")


def test_o_passo_de_60_ms_pedido_na_partida_toca_inteiro(ensaio: Any) -> None:
    """Prova da D-2911-O-PASSO-PEDIDO-NA-PARTIDA-DO-TOCADOR-SE-REPOE."""
    b = ensaio("APARELHOAAAAAA")
    _passo_dos_lados(b, (200, 0))

    quadros = b.tocado(0.5)

    assert _ms_nao_mudos(quadros, (2, 3)) >= 0.7 * PASSO_S * 1000, "o passo ficou em branco"
    assert _ms_nao_mudos(quadros, (0, 1)) == 0.0


def test_o_nivel_do_rumble_de_60_ms_pedido_na_partida_toca_inteiro(ensaio: Any) -> None:
    b = ensaio("APARELHOBBBBBB")
    b.tocador.levar(255, 255, sink="s", dono="d")
    time.sleep(PASSO_S)
    b.tocador.calar()

    quadros = b.tocado(0.5)

    assert _ms_nao_mudos(quadros, (2, 3)) >= 0.7 * PASSO_S * 1000


def test_a_medida_sem_o_carimbo_o_passo_sai_em_branco(
    ensaio: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O instrumento da cura sem a cura: a perda aparece, zero amostras no passo."""
    monkeypatch.setattr(eh.TocadorDoRumble, "_carimbar_o_pedido", lambda self: None)
    b = ensaio("APARELHOCCCCCC")
    _passo_dos_lados(b, (200, 0))

    quadros = b.tocado(0.5)

    assert _ms_nao_mudos(quadros, (2, 3)) == 0.0


def test_a_duracao_do_passo_se_conserva(ensaio: Any) -> None:
    """O passo toca pelo tempo que durou, nem mais nem menos que um bloco de folga."""
    b = ensaio("APARELHODDDDDD")
    _passo_dos_lados(b, (255, 0))

    quadros = b.tocado(0.5)

    ms = _ms_nao_mudos(quadros, (2, 3))
    assert PASSO_S * 1000 * 0.7 <= ms <= PASSO_S * 1000 + 3 * BLOCO_S * 1000, ms


def test_o_passo_velho_demais_nao_toca_depois(ensaio: Any) -> None:
    """Depois de `REPOSICAO_MAXIMA_S` o pedaço velho nunca toca: o tocador lento não o repõe."""
    b = ensaio("APARELHOEEEEEE", partida_s=eh.REPOSICAO_MAXIMA_S + 0.3)
    _passo_dos_lados(b, (200, 0))

    quadros = b.tocado(eh.REPOSICAO_MAXIMA_S + 0.3 + 0.3)

    assert len(quadros) > 0
    assert _ms_nao_mudos(quadros, (2, 3)) == 0.0


def test_com_o_tocador_de_pe_o_nivel_segue_por_instante(ensaio: Any) -> None:
    """Quente, nada é carimbado: o caminho de sempre."""
    b = ensaio("APARELHOFFFFFF")
    b.tocador.levar(100, 100, sink="s", dono="d")
    time.sleep(PARTIDA_S + 0.2)
    assert b.tocador.vivo
    b.tocador.levar_os_lados(200, 0, sink="s", dono="d")
    b.tocador.levar_os_lados(0, 0, sink="s", dono="d")

    assert b.tocador._pedidos == []
    b.tocador.parar()


@pytest.mark.parametrize("lado", [(200, 0), (0, 200)])
def test_cada_motor_toca_no_canal_dele(ensaio: Any, lado: tuple[int, int]) -> None:
    b = ensaio("APARELHOGGGGGG")
    _passo_dos_lados(b, lado)

    quadros = b.tocado(0.5)

    canais_ativos = [c for c in (2, 3) if _ms_nao_mudos(quadros, (c,)) > 0]
    assert len(canais_ativos) == 1


def test_os_quatro_controles_repoem_cada_um_o_seu_passo(ensaio: Any) -> None:
    """Quatro tocadores nascem juntos (cabo ou rádio: o tocador é o mesmo): nenhum perde o passo."""
    quatro = [ensaio(f"APARELHO{n}{n}{n}{n}{n}{n}") for n in "1234"]
    for b in quatro:
        threading.Thread(target=_passo_dos_lados, args=(b, (200, 200)), daemon=True).start()

    saidas = [b.tocado(0.6) for b in quatro]

    for n, quadros in enumerate(saidas, start=1):
        assert _ms_nao_mudos(quadros, (2, 3)) >= 0.7 * PASSO_S * 1000, f"P{n} perdeu o passo"


def test_o_toque_de_60_ms_ja_saia_inteiro_com_o_tocador_frio(ensaio: Any) -> None:
    """O toque é fila de amostras: a partida o atrasa, e não o come."""
    b = ensaio("APARELHOHHHHHH")
    b.tocador.tocar_o_toque(1.0, "centro", 60, sink="s", dono="d")

    quadros = b.tocado(0.5)

    esperado = len(eh.forma_do_toque(1.0, 60))
    ativos = int((np.abs(quadros[:, 2]) > 1e-4).sum())
    assert ativos >= 0.6 * esperado, (ativos, esperado)


def test_o_estalo_ja_saia_inteiro_com_o_tocador_frio() -> None:
    """O estalo é recorte pronto: o processo lento o atrasa, e não o come."""
    pcm = (np.full(2 * 4800, 8000, dtype="<i2")).tobytes()
    recorte = tj.Recorte(0.0)
    recorte.pcm = pcm
    recorte._pronto.set()
    processos: list[Processo] = []

    def lancar(*_a: Any, **_k: Any) -> Processo:
        time.sleep(PARTIDA_S)
        processos.append(Processo())
        return processos[-1]

    tocador = tj.TocadorDoEstalo(
        "sink_de_teste",
        o_jogo_toca=lambda *_a: False,
        argv_de=lambda *_a: ["pw-cat"],
        lancar=lancar,
        conferir=lambda _r: None,
    )
    tocador.tocar(recorte)
    time.sleep(0.6)
    tocador.parar()

    lido = np.frombuffer(bytes(processos[0].stdin.lido), "<i2")
    assert int((lido == 8000).sum()) >= 0.9 * len(np.frombuffer(pcm, "<i2"))


def _rajada(b: Ensaio, duracao_s: float, intervalo_s: float, nivel: Callable[[int], int]) -> None:
    fim = time.monotonic() + duracao_s
    n = 0
    while time.monotonic() < fim:
        b.tocador.levar_os_lados(nivel(n), 0, sink="s", dono="d")
        n += 1
        time.sleep(intervalo_s)


def test_a_rajada_de_pedidos_na_partida_toca_pelo_tempo_que_durou(ensaio: Any) -> None:
    """O jogo que muda o pedido a cada 4 ms não estica a reposição (antes: 100 ms viravam 259)."""
    b = ensaio("APARELHOIIIIII", partida_s=0.15)
    inicio = time.monotonic()
    _rajada(b, 0.1, 0.004, lambda n: 200 - 10 * (n % 2))
    durou_ms = (time.monotonic() - inicio) * 1000
    b.tocador.levar_os_lados(0, 0, sink="s", dono="d")

    quadros = b.tocado(0.8)

    ms = _ms_nao_mudos(quadros, (2, 3))
    assert 0.7 * durou_ms <= ms <= durou_ms + 3 * BLOCO_S * 1000, (ms, durou_ms)


def test_o_mesmo_pedido_repetido_na_partida_nao_atrasa_o_tocador(ensaio: Any) -> None:
    """O jogo que repete o mesmo nível a cada quadro: nada a repor, o tocador fica de pé logo."""
    b = ensaio("APARELHOJJJJJJ", partida_s=0.15)
    _rajada(b, 0.15 + 0.25, 0.016, lambda _n: 120)

    assert b.tocador.vivo, "o pedido repetido virou reposição e atrasou o tocador"
    b.tocador.parar()


def test_o_pedido_que_muda_a_cada_quadro_desde_a_partida_tem_fim(ensaio: Any) -> None:
    """Pedido novo a cada quadro do jogo, desde o frio: a reposição para no teto e fica de pé."""
    b = ensaio("APARELHOKKKKKK", partida_s=0.15)
    _rajada(b, 0.15 + eh.REPOSICAO_MAXIMA_S + 0.4, 0.016, lambda n: 100 + 20 * (n % 2))

    assert b.tocador.vivo, "a reposição não terminou e o tocador nunca ficou de pé"
    b.tocador.parar()
