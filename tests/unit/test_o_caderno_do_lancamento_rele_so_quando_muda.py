"""O caderno do lançamento relê o disco só quando ele muda (D-2909-O-REPOUSO-ESPERA-O-EVENTO).

O-CADERNO-DO-LANCAMENTO-RELE-O-DISCO-SO-QUANDO-ELE-MUDA-01. Dono do evento de verdade (``inotify``)
sobre pastas temporárias, relógio falso na rede de 60 s. MORDIDAS: sem a guarda do
``_a_folha_de_agora``, as dez voltas; sem o ``IN_CLOSE_WRITE`` da ``MASCARA_DA_PASTA``, o caso
``no_lugar``; sem o prefixo do dono, o arquivo alheio; sem o ``return`` das pastas em ``_subir``, o
sino dos dispositivos; sem a janela do arme na guarda, a janela; com o decodificador da allowlist
engolindo o ilegível, ``test_a_allowlist_ilegivel_nao_se_guarda``.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import o_dono_do_evento as ode
from hefesto_dualsense4unix.daemon import launch_env as le

APPID = 4040404


@pytest.fixture()
def casa(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[SimpleNamespace]:
    """As três pastas da folha num lar de mentira, o dono armado e as leituras contadas."""
    assert ode.dono_armado() is None, "outro teste deixou o dono do evento armado"
    base, perfis, config = tmp_path / "launch_env", tmp_path / "perfis", tmp_path / "config"
    for pasta in (base, perfis, config, tmp_path / "entradas", tmp_path / "nos"):
        pasta.mkdir()
    for numero in range(3):
        (perfis / f"p{numero}.json").write_text("{}", encoding="utf-8")
    allowlist = config / "steam_input_apps.txt"
    allowlist.write_text(f"{APPID}\n", encoding="utf-8")
    monkeypatch.setattr(le, "launch_env_dir", lambda ensure=False: base)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.utils.xdg_paths.profiles_dir", lambda *a, **k: perfis)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.steam_launch_options.steam_input_allowlist_path",
        lambda: allowlist)
    lidas = {"selo": 0, "texto": 0}
    selo = le.selo_dos_perfis
    texto = Path.read_text

    def contar_o_selo() -> Any:
        lidas["selo"] += 1
        return selo()

    def contar_o_texto(self: Path, *a: Any, **k: Any) -> str:
        if str(self).startswith(str(tmp_path)):
            lidas["texto"] += 1
        return texto(self, *a, **k)

    monkeypatch.setattr(le, "selo_dos_perfis", contar_o_selo)
    monkeypatch.setattr(Path, "read_text", contar_o_texto)
    assert ode.armar(entradas=str(tmp_path / "entradas"), nos=str(tmp_path / "nos"))
    try:
        yield SimpleNamespace(
            base=base, perfis=perfis, config=config, allowlist=allowlist, lidas=lidas,
            entradas=tmp_path / "entradas", tmp=tmp_path)
    finally:
        ode.desarmar()


class _Relogio:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora


def _caderno(relogio: Callable[[], float]) -> le.CadernoDoLancamento:
    """O caderno sem o fio: a prova chama a volta, uma por vez, sem corrida com a thread."""
    caderno = object.__new__(le.CadernoDoLancamento)
    caderno._relogio = relogio
    caderno._ficha = None
    caderno._lida_em = float("-inf")
    caderno._daemon = None
    caderno._folha = None
    return caderno


def _voltas(caderno: le.CadernoDoLancamento, quantas: int) -> list[le.FolhaDoLancamento]:
    folhas: list[le.FolhaDoLancamento] = []
    for _ in range(quantas):
        folhas.append(caderno._a_folha_de_agora(caderno._folha))
        caderno._folha = folhas[-1]
    return folhas


def _gravar_por_rename(destino: Path, texto: str) -> None:
    temporario = destino.with_name(destino.name + ".tmp")
    temporario.write_text(texto, encoding="utf-8")
    os.replace(temporario, destino)


def test_dez_voltas_sem_mudanca_leem_o_disco_uma_vez(casa: SimpleNamespace) -> None:
    caderno = _caderno(_Relogio())
    _voltas(caderno, 1)
    primeira = dict(casa.lidas)
    folhas = _voltas(caderno, 9)
    assert primeira["selo"] == 1 and primeira["texto"] >= 1
    assert casa.lidas == primeira, "voltas sem mudança tocaram o disco"
    assert len({id(f) for f in folhas}) == 1, "a folha de antes não se manteve"


@pytest.mark.parametrize(
    "o_que", ["por_rename", "no_lugar", "novo", "apagado", "last_run", "allowlist"])
def test_o_que_muda_no_disco_releia(casa: SimpleNamespace, o_que: str) -> None:
    caderno = _caderno(_Relogio())
    antes = _voltas(caderno, 3)[-1]
    lidas = casa.lidas["selo"]
    if o_que == "por_rename":
        _gravar_por_rename(casa.perfis / "p0.json", '{"a": 1}')
    elif o_que == "no_lugar":
        with open(casa.perfis / "p1.json", "w", encoding="utf-8") as arquivo:
            arquivo.write('{"b": 2}')
    elif o_que == "novo":
        (casa.perfis / "p9.json").write_text("{}", encoding="utf-8")
    elif o_que == "apagado":
        (casa.perfis / "p2.json").unlink()
    elif o_que == "last_run":
        _gravar_por_rename(
            casa.base / "last_run", f"appid={APPID}\nepoch={int(time.time()) - 600}\npid=1\n")
    else:
        _gravar_por_rename(casa.allowlist, f"{APPID}\n{APPID + 1}\n")
    depois = _voltas(caderno, 1)[-1]
    assert casa.lidas["selo"] == lidas + 1, f"a volta seguinte não releu: {o_que}"
    assert depois != antes
    if o_que == "last_run":
        assert depois.marker is not None and depois.marker[0] == APPID
    if o_que == "allowlist":
        assert depois.allowlist == frozenset({APPID, APPID + 1})
    assert _voltas(caderno, 3)[-1] is depois
    assert casa.lidas["selo"] == lidas + 1, "mudou uma vez e releu mais de uma"


def test_arquivo_alheio_na_pasta_da_allowlist_nao_acorda(casa: SimpleNamespace) -> None:
    caderno = _caderno(_Relogio())
    _voltas(caderno, 2)
    lidas = casa.lidas["selo"]
    (casa.config / "daemon.toml").write_text("a = 1", encoding="utf-8")
    _gravar_por_rename(casa.config / "outro.json", "{}")
    _voltas(caderno, 3)
    assert casa.lidas["selo"] == lidas, "um arquivo que não é a allowlist acordou a folha"


def test_a_rede_de_60_s_rele_a_folha_sem_evento(casa: SimpleNamespace) -> None:
    relogio = _Relogio()
    caderno = _caderno(relogio)
    _voltas(caderno, 1)
    lidas = casa.lidas["selo"]
    relogio.agora += le.REDE_DA_FOLHA_S - 1.0
    _voltas(caderno, 2)
    assert casa.lidas["selo"] == lidas
    relogio.agora += 2.0
    _voltas(caderno, 1)
    assert casa.lidas["selo"] == lidas + 1
    _voltas(caderno, 3)
    assert casa.lidas["selo"] == lidas + 1


def test_sem_o_dono_armado_a_folha_se_relê_toda_volta(casa: SimpleNamespace) -> None:
    ode.desarmar()
    caderno = _caderno(_Relogio())
    _voltas(caderno, 5)
    assert casa.lidas["selo"] == 5


def test_na_janela_do_arme_a_folha_se_relê_toda_volta(
    casa: SimpleNamespace, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(le, "_load_profiles", lambda leitor: [])
    monkeypatch.setattr(
        le, "_ler_o_arme", lambda d, marker, *a, **k: SimpleNamespace(marker=marker))
    _gravar_por_rename(casa.base / "last_run", f"appid={APPID}\nepoch={int(time.time())}\npid=1\n")
    caderno = _caderno(_Relogio())
    _voltas(caderno, 4)
    assert casa.lidas["selo"] == 4, "dentro da janela do arme a folha deixou de se reler"


def test_pasta_que_ainda_nao_existe_se_le_ate_nascer_e_depois_se_olha(
    casa: SimpleNamespace,
) -> None:
    shutil.rmtree(casa.base)
    caderno = _caderno(_Relogio())
    _voltas(caderno, 4)
    assert casa.lidas["selo"] == 1, "a pasta ausente fez a folha girar no disco"
    casa.base.mkdir()
    _voltas(caderno, 1)
    assert casa.lidas["selo"] == 2, "a pasta que nasceu não releu a folha"
    _voltas(caderno, 3)
    assert casa.lidas["selo"] == 2
    _gravar_por_rename(casa.base / "last_run", f"appid={APPID}\nepoch={int(time.time()) - 600}\n")
    assert _voltas(caderno, 1)[-1].marker is not None
    assert casa.lidas["selo"] == 3


def test_a_pasta_da_folha_nao_toca_o_sino_dos_dispositivos(casa: SimpleNamespace) -> None:
    dono = ode.dono_armado()
    assert dono is not None
    toques: list[int] = []
    soltar = dono.ouvir(lambda: toques.append(1))
    try:
        caderno = _caderno(_Relogio())
        _voltas(caderno, 1)
        _gravar_por_rename(casa.perfis / "p0.json", '{"a": 1}')
        _gravar_por_rename(casa.base / "last_exit", "epoch=1\n")
        dono.drenar()
        assert toques == [], "a gravação de um perfil tocou o sino das aberturas"
        (casa.entradas / "event9").write_text("", encoding="utf-8")
        dono.drenar()
        assert toques, "o ouvinte do dono deixou de ouvir os dispositivos"
    finally:
        soltar()


def test_o_fio_do_caderno_so_chama_o_laco_quando_a_folha_muda(casa: SimpleNamespace) -> None:
    async def corpo() -> tuple[int, int, int]:
        chamadas: list[int] = []
        caderno = le.CadernoDoLancamento(
            asyncio.get_running_loop(), lambda: chamadas.append(1), 0.02)
        await _ate(lambda: caderno.folha() is not None)
        await asyncio.sleep(0.4)
        quieto = casa.lidas["selo"]
        antes = len(chamadas)
        _gravar_por_rename(
            casa.base / "last_run", f"appid={APPID}\nepoch={int(time.time()) - 600}\n")
        await _ate(lambda: len(chamadas) > antes)
        return quieto, antes, len(chamadas)

    quieto, antes, depois = asyncio.run(corpo())
    assert quieto <= 2, f"o fio leu o disco {quieto} vezes em 0,4 s sem mudança"
    assert depois == antes + 1, "a folha nova não voltou ao laço uma vez só"


@pytest.mark.skipif(os.geteuid() == 0, reason="o root lê o arquivo sem permissão")
def test_a_allowlist_ilegivel_nao_se_guarda(casa: SimpleNamespace) -> None:
    antigo = time.time() - 600
    os.utime(casa.allowlist, (antigo, antigo))
    casa.allowlist.chmod(0)
    try:
        cega = le.steam_input_appids()
    finally:
        casa.allowlist.chmod(0o644)
    assert cega == set()
    assert le.steam_input_appids() == {APPID}, "a allowlist ilegível ficou guardada como vazia"


async def _ate(pronto: Callable[[], bool], prazo_s: float = 5.0) -> bool:
    fim = time.monotonic() + prazo_s
    while not pronto():
        if time.monotonic() > fim:
            return False
        await asyncio.sleep(0.005)
    return True
