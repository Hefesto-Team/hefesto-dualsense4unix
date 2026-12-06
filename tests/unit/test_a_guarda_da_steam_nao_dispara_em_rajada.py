"""A guarda da Steam não dispara em rajada (07/11/2026).

A Steam regrava em rajada o que o `.path` vigia (hoje, só o `localconfig.vdf` de cada conta), e o
`.path` não vigia enquanto a unidade `oneshot` sobe: segurar a subida até a calma faz da rajada uma
volta só (systemd 255: 14 escritas, 14 partidas sem a espera e 1 com a espera). O
`UnidadeDeMentira` é esse `.path` com o `oneshot`, sobre escritas reais e a espera do produto.

MORDIDA: tirar a linha da unidade, a espera, o teto, a comparação do `garantir` ou a opção da
sentinela reprova. Faixa sintética da casa: os appid daqui não existem na Steam.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import sentinela_do_wrapper as sdw
from hefesto_dualsense4unix.integrations import vigia_do_jogo_novo as vigia
from tests.unit.test_as_configuracoes_chegam_ao_jogo_novo import NOVO, _Casa, _manifesto

RAIZ = Path(__file__).resolve().parents[2]
UNIDADE = RAIZ / "assets" / "hefesto-steam-input-guard.service"
SENTINELA = Path(sdw.__file__)
CALMA_S = 0.6
TETO_S = 5.0
PASSO_S = 0.02


class UnidadeDeMentira:
    """Um `.path` com um `oneshot`: o gatilho com a unidade subindo não faz outra partida."""

    def __init__(self, espera: Callable[[], object]) -> None:
        self.espera = espera
        self.voltas = 0
        self.fundidos = 0
        self._tranca = threading.Lock()
        self._subindo: threading.Thread | None = None

    def gatilho(self) -> None:
        with self._tranca:
            if self._subindo is not None:
                self.fundidos += 1
                return
            self._subindo = threading.Thread(target=self._partida, daemon=True)
            self._subindo.start()

    def _partida(self) -> None:
        self.espera()
        with self._tranca:
            self.voltas += 1
            self._subindo = None

    def esperar_o_fim(self) -> None:
        fio = self._subindo
        if fio is not None:
            fio.join(TETO_S * 2)
        assert self._subindo is None, "a unidade não terminou"


@pytest.fixture
def casa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Casa:
    c = _Casa(tmp_path)
    monkeypatch.setenv("HOME", str(c.home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(c.config))
    monkeypatch.setattr(vigia, "_recarregar_o_systemd", lambda: True)
    return c


def _esperar(casa: _Casa) -> bool:
    return vigia.esperar_a_calma(casa.home, calma_s=CALMA_S, teto_s=TETO_S, passo_s=PASSO_S)


def _regravar(arquivo: Path) -> None:
    arquivo.write_text(arquivo.read_text(encoding="utf-8"), encoding="utf-8")


def _rajada(unidade: UnidadeDeMentira, arquivo: Path, escritas: int) -> None:
    for _ in range(escritas):
        _regravar(arquivo)
        unidade.gatilho()
        time.sleep(CALMA_S / 5)
    unidade.esperar_o_fim()


def _outra_conta(casa: _Casa) -> Path:
    vdf = casa.steam / "userdata" / "999" / "config" / "localconfig.vdf"
    vdf.parent.mkdir(parents=True)
    vdf.write_text(casa.texto(), encoding="utf-8")
    return vdf


@pytest.fixture
def vdf_de_cada_conta(casa: _Casa, request: pytest.FixtureRequest) -> Path:
    return casa.vdf if request.param == "logada" else _outra_conta(casa)


@pytest.mark.parametrize("vdf_de_cada_conta", ["logada", "outra"], indirect=True)
def test_a_rajada_inteira_vira_uma_volta_depois_da_ultima_escrita(
    casa: _Casa, vdf_de_cada_conta: Path
) -> None:
    unidade = UnidadeDeMentira(lambda: _esperar(casa))
    _rajada(unidade, vdf_de_cada_conta, 14)
    assert unidade.voltas == 1
    assert unidade.fundidos == 13


def test_sem_a_espera_a_mesma_rajada_faz_uma_volta_por_escrita(casa: _Casa) -> None:
    """A régua do dublê: é ele que mostra a rajada medida quando a subida não segura nada."""
    unidade = UnidadeDeMentira(lambda: None)
    for _ in range(14):
        _regravar(casa.vdf)
        unidade.gatilho()
        unidade.esperar_o_fim()
    assert unidade.voltas == 14


def test_a_escrita_que_para_antes_da_calma_ainda_conta(casa: _Casa) -> None:
    """A volta sai DEPOIS da última escrita, e por isso enxerga a Steam já fechada."""
    _regravar(casa.vdf)
    comeco = time.monotonic()
    fio = threading.Thread(target=_regravar_depois, args=(casa.vdf, CALMA_S / 2))
    fio.start()
    assert _esperar(casa)
    fio.join()
    assert time.monotonic() - comeco >= CALMA_S * 1.4


def _regravar_depois(arquivo: Path, atraso: float) -> None:
    time.sleep(atraso)
    _regravar(arquivo)


def test_sem_escrita_recente_a_volta_nao_espera_nada(casa: _Casa) -> None:
    antigo = time.time() - 3600
    for caminho in vigia.caminhos_a_vigiar(casa.home):
        for item in [caminho, *(caminho.iterdir() if caminho.is_dir() else ())]:
            if item.exists():
                os.utime(item, (antigo, antigo))
    comeco = time.monotonic()
    assert vigia.esperar_a_calma(casa.home, calma_s=30.0, teto_s=30.0, passo_s=1.0)
    assert time.monotonic() - comeco < 1.0


def test_a_data_no_futuro_nao_segura_a_volta(casa: _Casa) -> None:
    """Um arquivo com o relógio de outra máquina não vira escrita de agora em toda volta."""
    antigo = time.time() - 3600
    for caminho in vigia.caminhos_a_vigiar(casa.home):
        for item in [caminho, *(caminho.iterdir() if caminho.is_dir() else ())]:
            if item.exists():
                os.utime(item, (antigo, antigo))
    futuro = time.time() + 3600
    os.utime(casa.vdf, (futuro, futuro))
    comeco = time.monotonic()
    assert vigia.esperar_a_calma(casa.home, calma_s=30.0, teto_s=30.0, passo_s=1.0)
    assert time.monotonic() - comeco < 1.0


def test_a_escrita_durante_a_varredura_nao_some_da_conta(
    casa: _Casa, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A régua da hora vem depois de olhar os arquivos: o que foi escrito enquanto se olhava é de
    agora, não do futuro."""
    antigo = time.time() - 3600
    for caminho in vigia.caminhos_a_vigiar(casa.home):
        for item in [caminho, *(caminho.iterdir() if caminho.is_dir() else ())]:
            if item.exists():
                os.utime(item, (antigo, antigo))
    instantes = vigia._instantes_de_escrita

    def escrevendo(caminho: Path) -> Iterator[float]:
        time.sleep(PASSO_S)
        _regravar(casa.vdf)
        return instantes(caminho)

    monkeypatch.setattr(vigia, "_instantes_de_escrita", escrevendo)
    assert vigia._ultima_mudanca(vigia.caminhos_a_vigiar(casa.home)) > antigo + 1800


def test_a_data_no_futuro_nao_esconde_a_escrita_de_agora(casa: _Casa) -> None:
    futuro = time.time() + 3600
    os.utime(_outra_conta(casa), (futuro, futuro))
    _regravar(casa.vdf)
    assert vigia._ultima_mudanca(vigia.caminhos_a_vigiar(casa.home)) > time.time() - 5


def test_a_escrita_sem_fim_nao_segura_a_volta_para_sempre(casa: _Casa) -> None:
    parar = threading.Event()

    def baixando() -> None:
        while not parar.wait(PASSO_S):
            _regravar(casa.vdf)

    respostas: list[bool] = []

    def segurando() -> None:
        respostas.append(vigia.esperar_a_calma(casa.home, calma_s=TETO_S, teto_s=0.3,
                                               passo_s=PASSO_S))

    fios = [threading.Thread(target=alvo, daemon=True) for alvo in (baixando, segurando)]
    for fio in fios:
        fio.start()
    fios[1].join(TETO_S)
    terminou = not fios[1].is_alive()
    parar.set()
    fios[0].join(TETO_S)
    assert terminou, "o teto não soltou a volta com a Steam escrevendo sem parar"
    assert respostas == [False]


def test_a_conta_e_o_vdf_tambem_seguram_a_volta(casa: _Casa) -> None:
    vdf = vigia.caminhos_a_vigiar(casa.home)[0]
    assert vdf.name == "localconfig.vdf"
    antigo = time.time() - 3600
    for caminho in vigia.caminhos_a_vigiar(casa.home):
        os.utime(caminho, (antigo, antigo))
        if caminho.is_dir():
            for item in caminho.iterdir():
                os.utime(item, (antigo, antigo))
    assert vigia._ultima_mudanca(vigia.caminhos_a_vigiar(casa.home)) <= antigo + 1
    vdf.write_text(vdf.read_text(encoding="utf-8"), encoding="utf-8")
    assert vigia._ultima_mudanca(vigia.caminhos_a_vigiar(casa.home)) > antigo + 1


def test_a_rajada_nao_grava_nem_recarrega_sem_mudanca(casa: _Casa) -> None:
    recargas: list[int] = []

    def recarregar() -> bool:
        recargas.append(1)
        return True

    assert vigia.garantir(casa.home, config_home=casa.config,
                          recarregar=recarregar) == vigia.ESCRITO
    caminhos = casa.unidades / "hefesto-steam-input-guard.path.d" / "caminhos.conf"
    antes = caminhos.stat().st_mtime_ns
    for _ in range(14):
        _regravar(casa.vdf)
        assert vigia.garantir(casa.home, config_home=casa.config,
                              recarregar=recarregar) == vigia.EM_DIA
    assert caminhos.stat().st_mtime_ns == antes
    assert recargas == [1]


def test_o_jogo_novo_em_qualquer_biblioteca_segue_entrando(casa: _Casa) -> None:
    vigia.garantir(casa.home, config_home=casa.config)
    unidade = UnidadeDeMentira(lambda: _esperar(casa))
    casa.instala_o_jogo_novo()
    unidade.gatilho()
    unidade.esperar_o_fim()
    assert unidade.voltas == 1
    assert vigia.jogos_novos_a_receber(casa.home, config_home=casa.config).count(NOVO) == 1


def test_biblioteca_nova_nao_entra_no_vigia(casa: _Casa) -> None:
    """O jogo da biblioteca nova chega pela volta da Steam que fecha, não por um vigia na pasta."""
    assert vigia.garantir(casa.home, config_home=casa.config) == vigia.ESCRITO
    nova = casa.home / "SSD" / "steamapps"
    nova.mkdir(parents=True)
    _manifesto(nova, "3333", "Outro Jogo")
    vdf = casa.steam / "steamapps" / "libraryfolders.vdf"
    vdf.write_text(vdf.read_text(encoding="utf-8").rstrip()[:-1]
                   + f'\t"2"\n\t{{\n\t\t"path"\t\t"{nova.parent}"\n\t}}\n}}\n', encoding="utf-8")
    assert vigia.garantir(casa.home, config_home=casa.config) == vigia.EM_DIA
    assert "steamapps" not in casa.dropin()
    assert "3333" in vigia.jogos_novos_a_receber(casa.home, config_home=casa.config)


def test_a_unidade_segura_a_subida_antes_de_todo_passo() -> None:
    linhas = UNIDADE.read_text(encoding="utf-8").splitlines()
    execucoes = [ln for ln in linhas if re.match(r"Exec[A-Za-z]*=", ln)]
    assert execucoes[0] == "ExecStartPre=-/usr/bin/env python3 __SENTINELA__ --esperar-a-calma"
    assert all(ln.startswith("ExecStart=") for ln in execucoes[1:])


def test_a_opcao_da_unidade_chega_ao_vigia_e_nao_escreve_nada(
    casa: _Casa, monkeypatch: pytest.MonkeyPatch
) -> None:
    chamadas: list[int] = []
    monkeypatch.setattr(sdw, "esperar_a_calma", lambda: chamadas.append(1))
    monkeypatch.setattr(sdw, "garantir_o_vigia", lambda **_k: pytest.fail("a espera não grava"))
    assert sdw.main(["--esperar-a-calma"]) == 0
    assert chamadas == [1]


def test_a_sentinela_roda_a_espera_como_a_unidade_roda(casa: _Casa, tmp_path: Path) -> None:
    """A unidade chama o arquivo solto, com o `python3` do sistema, sem o pacote no caminho."""
    antigo = time.time() - 3600
    for caminho in vigia.caminhos_a_vigiar(casa.home):
        os.utime(caminho, (antigo, antigo))
        if caminho.is_dir():
            for item in caminho.iterdir():
                os.utime(item, (antigo, antigo))
    ambiente = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    ambiente.update(HOME=str(casa.home), XDG_CONFIG_HOME=str(casa.config))
    saida = subprocess.run([sys.executable, str(SENTINELA), "--esperar-a-calma"],
                           capture_output=True, text=True, timeout=30, check=False, env=ambiente,
                           cwd=tmp_path)
    assert saida.returncode == 0, saida.stderr
