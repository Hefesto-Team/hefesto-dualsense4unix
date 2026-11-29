"""O-SERVICO-NAO-DISPUTA-O-GIL-COM-O-CONTROLE-01: o trabalho de vazão não prende o GIL por amostra.

O DSP do tato e do rumble passa o bloco inteiro de uma vez (o número de chamadas Python não
cresce com as amostras); a varredura do ``/proc`` só abre o ambiente do processo novo; a lista
dos perfis não copia fundo o perfil que não mudou.

AS MORDIDAS (executadas, uma a uma, com o md5 conferido na volta):

* o ``misturar_o_toque`` amostra por amostra → ``test_o_dsp_nao_anda_amostra_por_amostra``;
* o ``_Biquad.passar`` de uma amostra → ``test_o_dsp_nao_anda_amostra_por_amostra``;
* o ``pids_de_jogo`` sem a memória por programa → ``test_a_varredura_so_abre_o_processo_novo``;
* o ``list_profiles`` pelo ``load_all_profiles`` → ``test_a_lista_dos_perfis_nao_copia_fundo``;
* o ``_origem_do_alvo`` lendo o grafo a toda volta →
  ``test_o_grafo_do_ouvido_so_se_le_quando_o_som_muda``;
* o ``_origem_do_alvo`` sem o prazo de segurança → o mesmo teste;
* a guarda que guarda qualquer resposta (``SEM_NO``) →
  ``test_o_grafo_do_ouvido_se_le_toda_volta_sem_retrato_vivo_e_sem_link_de_pe``;
* a origem guardada que sobrevive ao ``_ligar`` e ao ``_calar`` →
  ``test_a_origem_guardada_nao_passa_para_o_gravador_novo``;
* a origem guardada que vale com o PCM parado →
  ``test_o_pcm_que_para_rele_o_grafo_na_volta_seguinte``.
"""
from __future__ import annotations

import math
import os
import random
import sys
from array import array
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
from hefesto_dualsense4unix.integrations import quem_o_jogo_le as q
from hefesto_dualsense4unix.integrations import transiente_do_jogo as tj
from hefesto_dualsense4unix.integrations.alto_falante_bt import OrigemDoGravador
from hefesto_dualsense4unix.profiles import formas_de_haptica as fh
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import MatchCriteria, Profile
from hefesto_dualsense4unix.testing import FakeController

AMOSTRAS = 4800


def _chamadas(f: Callable[[], object]) -> int:
    """Quantas chamadas, Python e C, a função faz: o laço por amostra faz uma por amostra."""
    contadas = [0]

    def contar(_quadro: Any, _evento: str, _arg: Any) -> None:
        contadas[0] += 1

    sys.setprofile(contar)
    try:
        f()
    finally:
        sys.setprofile(None)
    return contadas[0]


def test_o_dsp_nao_anda_amostra_por_amostra() -> None:
    """D-1911-O-TRABALHO-DE-VAZAO-NAO-PRENDE-O-GIL: menos de uma chamada a cada 4 amostras."""
    bloco = bytes(AMOSTRAS * 16)
    toque = array("f", [0.3 * math.sin(i / 7) for i in range(AMOSTRAS)])
    pcm = array("h", [int(8000 * math.sin(i / 30)) for i in range(2 * AMOSTRAS)]).tobytes()
    padrao = tv.padrao_de({"golpes": [[0, 120, 80, 0.8], [100, 200, 160, 0.6]], "repete": True})
    filtro, teto = fh.FiltroDoCorpo(), fh.TetoDoCorpo()
    casos: dict[str, Callable[[], object]] = {
        "misturar_o_toque": lambda: eh.misturar_o_toque(bloco, toque, 0, (2, 3)),
        "FiltroDoCorpo.processar": lambda: filtro.processar(pcm),
        "TetoDoCorpo.passar": lambda: teto.passar(toque),
        "amostras_de": lambda: tv.amostras_de(padrao, 50.0, AMOSTRAS, 0.8, 120.0),
    }
    caras = {nome: _chamadas(f) for nome, f in casos.items()}
    assert all(n < AMOSTRAS / 4 for n in caras.values()), caras


def _recursao(biquad: fh._Biquad, x: list[float]) -> list[float]:
    x1 = x2 = y1 = y2 = 0.0
    saida = []
    for v in x:
        y = biquad.b0 * v + biquad.b1 * x1 + biquad.b2 * x2 - biquad.a1 * y1 - biquad.a2 * y2
        x2, x1, y2, y1 = x1, v, y1, y
        saida.append(y)
    return saida


@pytest.mark.parametrize("tipo,corte", [("passa-alta", fh.CORTE_BAIXO_HZ),
                                        ("passa-baixa", fh.CORTE_ALTO_HZ)])
def test_o_filtro_em_bloco_e_a_recursao_de_sempre(tipo: str, corte: int) -> None:
    """D-1911-O-TRABALHO-DE-VAZAO-NAO-PRENDE-O-GIL: pedaços de todo tamanho, a mesma saída."""
    sorte = random.Random(19)
    x = [sorte.uniform(-1.0, 1.0) for _ in range(3000)]
    esperado = _recursao(fh._Biquad(tipo, corte, fh.TAXA), x)
    biquad, saida, de = fh._Biquad(tipo, corte, fh.TAXA), [], 0
    for tamanho in (1, 2, 255, 256, 257, 480, 1, 999, 749):
        saida.extend(biquad.passar(np.array(x[de:de + tamanho])).tolist())
        de += tamanho
    assert de == len(x)
    assert max(abs(a - b) for a, b in zip(esperado, saida, strict=True)) < 1e-9


def _proc(base: Path, processos: dict[int, tuple[str, bool]]) -> Path:
    for pid, (programa, jogo) in processos.items():
        pasta = base / str(pid)
        pasta.mkdir(parents=True, exist_ok=True)
        env = f"{q.ENV_DO_JOGO}=/prefixo\0HOME=/x\0" if jogo else "HOME=/x\0"
        (pasta / "environ").write_bytes(env.encode())
        exe = pasta / "exe"
        if exe.is_symlink():
            exe.unlink()
        exe.symlink_to(programa)
    return base


@pytest.fixture
def ambientes_abertos(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    abertos: list[str] = []
    bruto = q._bruto

    def contar(caminho: str) -> bytes:
        if caminho.endswith("/environ"):
            abertos.append(caminho)
        return bruto(caminho)

    monkeypatch.setattr(q, "_bruto", contar)
    yield abertos


def test_a_varredura_so_abre_o_processo_novo(
    tmp_path: Path, ambientes_abertos: list[str]
) -> None:
    """D-1911-O-TRABALHO-DE-VAZAO-NAO-PRENDE-O-GIL: o ambiente se lê no processo novo e no exec."""
    base = _proc(tmp_path / "proc", {11: ("/jogo", True), 22: ("/bash", False)})
    assert q.pids_de_jogo(base) == {11}
    assert len(ambientes_abertos) == 2
    ambientes_abertos.clear()
    assert q.pids_de_jogo(base) == {11}
    assert ambientes_abertos == [], "a varredura sem processo novo releu o ambiente de todos"
    _proc(base, {22: ("/wine64", True), 33: ("/outro", False)})
    assert q.pids_de_jogo(base) == {11, 22}, "o exec de um processo não se viu"
    assert sorted(ambientes_abertos) == [f"{base}/22/environ", f"{base}/33/environ"]


@pytest.fixture
def perfis_isolados(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def pasta(ensure: bool = False) -> Path:
        return alvo

    monkeypatch.setattr(loader, "profiles_dir", pasta)
    loader.ligar_a_leitura_pela_assinatura()
    try:
        yield alvo
    finally:
        loader.desligar_a_leitura_pela_assinatura()


def test_a_lista_dos_perfis_nao_copia_fundo(perfis_isolados: Path) -> None:
    """D-1911-O-TRABALHO-DE-VAZAO-NAO-PRENDE-O-GIL: o perfil que não mudou volta o mesmo."""
    loader.save_profile(Profile(name="corrida", match=MatchCriteria(window_class=["corrida"])))
    for arquivo in perfis_isolados.glob("*.json"):
        os.utime(arquivo, (1_700_000_000, 1_700_000_000))
    gerente = ProfileManager(controller=FakeController())
    antes = {p.name: p for p in gerente.list_profiles()}
    depois = {p.name: p for p in gerente.list_profiles()}
    assert "corrida" in depois
    assert depois["corrida"] is antes["corrida"], "cada profile.list copiou fundo cada perfil"


class _OuvidoDeMentira:
    """O ouvido do produto com gravador de mentira, o relógio falso e a marca do retrato à mão."""

    def __init__(self, resposta: object, marca: int | None) -> None:
        self.agora = 100.0
        self.marca = marca
        self.resposta = resposta
        self.leituras = 0
        fluxo = tj.FluxoDoJogo(78, 719, "village.exe", 4242, ident=171)
        self.ouvido = tj.OuvidoDoJogo(
            lambda: True,
            achar_o_fluxo=lambda: fluxo,
            montar_argv=lambda f: ["pw-record", f"--target={f.serial}"],
            abrir=lambda _argv: type("G", (), {
                "stdout": type("S", (), {"read": staticmethod(lambda _n: b"")})(),
                "poll": staticmethod(lambda: None)})(),
            derrubar=lambda proc, **_k: None,
            conferir_o_alvo=self._conferir,
            marca_do_som=lambda: self.marca,
            relogio=lambda: self.agora,
        )

    def _conferir(self, _rotulo: str) -> Any:
        self.leituras += 1
        return self.resposta

    def volta(self, passar_s: float = tj.PROCURA_S) -> None:
        self.agora += passar_s
        self.ouvido._ultimo_pcm = self.agora
        self.ouvido.uma_volta()


def test_o_grafo_do_ouvido_so_se_le_quando_o_som_muda() -> None:
    """D-1911-O-TRABALHO-DE-VAZAO-NAO-PRENDE-O-GIL: sem aviso do servidor, o grafo inteiro não
    passa pelo `json.loads` a cada volta; com aviso, ou passado o prazo de segurança, passa."""
    origem = OrigemDoGravador(171, 719, "village.exe")
    mesa = _OuvidoDeMentira(origem, marca=7)
    mesa.volta()
    mesa.volta()
    assert mesa.leituras == 1, "a primeira volta liga o gravador, e a segunda o confere"
    antes = mesa.leituras
    for _ in range(12):
        mesa.volta()
    lidas_em_60_s = mesa.leituras - antes
    assert lidas_em_60_s <= 5, f"o grafo foi lido {lidas_em_60_s} vezes em 60 s sem aviso"
    assert lidas_em_60_s >= 3, "sem rede de segurança: a queda de link muda fica cega"
    antes = mesa.leituras
    mesa.volta()
    mesa.marca = 8
    mesa.volta()
    assert mesa.leituras == antes + 1, "o aviso do servidor não mandou reler o grafo"


def test_o_grafo_do_ouvido_se_le_toda_volta_sem_retrato_vivo_e_sem_link_de_pe() -> None:
    """D-1911-O-TRABALHO-DE-VAZAO-NAO-PRENDE-O-GIL: a guarda é só da origem de um link de pé,
    e só com o retrato vivo (marca ``None`` = ninguém avisa, então lê sempre)."""
    origem = OrigemDoGravador(171, 719, "village.exe")
    sem_retrato = _OuvidoDeMentira(origem, marca=None)
    for _ in range(7):
        sem_retrato.volta()
    assert sem_retrato.leituras == 6, "sem retrato vivo a guarda não vale"
    sem_no = _OuvidoDeMentira(tj.SEM_NO, marca=3)
    for _ in range(7):
        sem_no.volta()
    assert sem_no.leituras == 6, "o nó que o grafo ainda não mostrou foi guardado como resposta"
    caiu = _OuvidoDeMentira(origem, marca=3)
    caiu.volta()
    caiu.volta()
    caiu.resposta = tj.SEM_LINK
    caiu.marca = 4
    caiu.volta()
    assert caiu.ouvido.contadores["religadas"] == 1, "a queda de link com aviso não religou"


def test_a_origem_guardada_nao_passa_para_o_gravador_novo() -> None:
    """D-1911-O-TRABALHO-DE-VAZAO-NAO-PRENDE-O-GIL: o gravador que sai e volta em outro fluxo
    relê o grafo, mesmo sem aviso do servidor; a origem do gravador de antes daria alvo errado."""
    fluxos = iter([tj.FluxoDoJogo(78, 719, "village.exe", 4242, ident=171),
                   tj.FluxoDoJogo(79, 720, "village.exe", 4242, ident=172)])
    atual: list[tj.FluxoDoJogo] = [next(fluxos)]
    saiu: list[int | None] = [None]
    mesa = _OuvidoDeMentira(OrigemDoGravador(171, 719, "village.exe"), marca=7)
    mesa.ouvido._achar_o_fluxo = lambda: atual[0]
    mesa.ouvido._abrir = lambda _argv: type("G", (), {
        "stdout": type("S", (), {"read": staticmethod(lambda _n: b"")})(),
        "poll": staticmethod(lambda: saiu[0])})()
    mesa.volta()
    mesa.volta()
    assert mesa.leituras == 1
    saiu[0] = 0
    atual[0] = next(fluxos)
    mesa.resposta = OrigemDoGravador(172, 720, "village.exe")
    mesa.volta()
    saiu[0] = None
    assert mesa.ouvido.contadores["gravacoes"] == 2, "o gravador não voltou"
    mesa.volta()
    assert mesa.leituras == 2, "o gravador novo foi conferido pela origem do de antes"
    assert mesa.ouvido.contadores["alvo_errado"] == 0


def test_o_pcm_que_para_rele_o_grafo_na_volta_seguinte() -> None:
    """D-1911-O-TRABALHO-DE-VAZAO-NAO-PRENDE-O-GIL: a origem guardada só vale com o PCM chegando.
    A queda de link sem aviso do servidor cala o PCM, e a volta seguinte relê o grafo e religa
    por ``link_caido``, sem esperar o prazo de segurança nem passar pelo destino."""
    refeitos: list[object] = []
    motivos: list[str] = []
    mesa = _OuvidoDeMentira(OrigemDoGravador(171, 719, "village.exe"), marca=7)
    perder = mesa.ouvido._perder

    def refazer(fluxo: object) -> bool:
        refeitos.append(fluxo)
        return True

    def perder_anotando(motivo: str) -> None:
        motivos.append(motivo)
        perder(motivo)

    mesa.ouvido._refazer_o_destino = refazer
    mesa.ouvido._perder = perder_anotando  # type: ignore[method-assign]
    mesa.volta()
    mesa.volta()
    assert mesa.leituras == 1
    mesa.resposta = tj.SEM_LINK
    mesa.agora += tj.PROCURA_S
    mesa.ouvido.uma_volta()
    assert mesa.leituras == 2, "o PCM parou e a origem guardada respondeu pelo grafo"
    assert mesa.ouvido.contadores["religadas"] == 1, "a queda de link sem aviso não religou"
    assert motivos == [tj.MOTIVO_LINK_CAIDO] and not refeitos
