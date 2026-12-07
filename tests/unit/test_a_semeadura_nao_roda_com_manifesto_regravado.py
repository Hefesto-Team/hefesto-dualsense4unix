"""A semeadura dos perfis de jogo roda quando um jogo entra ou sai, não a cada manifesto regravado.

A assinatura da Steam é o conjunto dos nomes `appmanifest_<N>.acf`, guardada pelo dono do evento
até uma das pastas lidas mudar (fundo-04, 06/12/2026: 21 semeaduras sem efeito em 2 h de jogo,
e as assinaturas calculadas duas vezes por segundo pelo `VigiaDoPadrao`).

MORDIDAS: a assinatura pelo mtime da pasta semeia a cada manifesto regravado; o filtro sem a conta
dos nomes recalcula a cada `rename`; a `PeloEvento` sem a ficha recalcula a cada pergunta; o 300 s
de volta no serviço confere a biblioteca a cada leitura dos perfis.
"""
from __future__ import annotations

import os
import time
import types
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import o_dono_do_evento as ode
from hefesto_dualsense4unix.integrations import censo_dos_lancadores, jogos_locais
from hefesto_dualsense4unix.profiles import jogo_desinstalado as jd
from hefesto_dualsense4unix.profiles import loader


class _Relogio:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora


def _manifesto(pasta: Path, appid: int) -> None:
    (pasta / f"appmanifest_{appid}.acf").write_text(f'"AppState"\n{{\n"appid" "{appid}"\n}}\n')


def _regravar(pasta: Path, appid: int) -> None:
    temporario = pasta / f"appmanifest_{appid}.acf.tmp"
    temporario.write_text(f'"AppState"\n{{\n"appid" "{appid}"\n"x" "{time.time_ns()}"\n}}\n')
    os.replace(temporario, pasta / f"appmanifest_{appid}.acf")


@pytest.fixture
def casa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[SimpleNamespace]:
    """Uma `steamapps` de mentira, o dono do evento armado em pastas de mentira e as contas."""
    steamapps = tmp_path / "Steam" / "steamapps"
    steamapps.mkdir(parents=True)
    _manifesto(steamapps, 9900010)
    lancadores = tmp_path / "heroic" / "store_cache"
    lancadores.mkdir(parents=True)
    contas = {"steam": 0, "lancadores": 0}
    real = jogos_locais.assinatura_da_biblioteca

    def da_steam(home: Path | None = None) -> Any:
        contas["steam"] += 1
        return real(home)

    def dos_lancadores(*_a: Any, **_k: Any) -> Any:
        contas["lancadores"] += 1
        return ((str(lancadores), lancadores.stat().st_mtime_ns, 0),)

    monkeypatch.setattr(jogos_locais, "pastas_steamapps", lambda home=None: [steamapps])
    monkeypatch.setattr(jogos_locais, "atalhos_das_contas", lambda home=None: [])
    monkeypatch.setattr(jogos_locais, "assinatura_da_biblioteca", da_steam)
    monkeypatch.setattr(jogos_locais, "assinatura_dos_atalhos", lambda pastas=None: ())
    monkeypatch.setattr(censo_dos_lancadores, "assinatura_das_bibliotecas", dos_lancadores)
    monkeypatch.setattr(loader, "lancadores_sem_perfil_por_jogo", frozenset)
    monkeypatch.setattr(jd, "_caminho_da_maquina", lambda: [str(tmp_path / "maquina.json")])
    (tmp_path / "entradas").mkdir()
    (tmp_path / "nos").mkdir()
    assert ode.armar(entradas=str(tmp_path / "entradas"), nos=str(tmp_path / "nos"))
    try:
        yield SimpleNamespace(steamapps=steamapps, contas=contas, tmp=tmp_path)
    finally:
        ode.desarmar()


@pytest.fixture
def semeadura(casa: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """O gatilho do serviço com o relógio na mão e a semeadura que conta."""
    relogio = _Relogio()
    falso = types.SimpleNamespace(
        **{n: getattr(time, n) for n in dir(time) if not n.startswith("_")})
    falso.monotonic = relogio
    monkeypatch.setattr(loader, "time", falso)
    monkeypatch.delenv(loader.SEED_SKIP_ENV_VAR, raising=False)
    monkeypatch.setattr(loader, "_ultima_varredura_de_jogos", None)
    monkeypatch.setattr(loader, "_assinatura_da_biblioteca_vista", None)
    monkeypatch.setattr(loader, "_mudanca_pendente", None)
    semeou: list[int] = []
    monkeypatch.setattr(loader, "semear_perfis_dos_jogos", lambda *a, **k: semeou.append(1))
    monkeypatch.setattr(loader, "reapontar_perfis_com_chave_de_executavel", lambda *a, **k: None)
    return SimpleNamespace(relogio=relogio, semeou=semeou)


def test_o_manifesto_regravado_nao_muda_a_assinatura(casa: SimpleNamespace) -> None:
    antes = jogos_locais.assinatura_da_biblioteca()
    for _ in range(10):
        _regravar(casa.steamapps, 9900010)
        assert jogos_locais.assinatura_da_biblioteca() == antes
    _manifesto(casa.steamapps, 9900020)
    assert jogos_locais.assinatura_da_biblioteca() != antes


def test_o_manifesto_regravado_nao_semeia_e_o_jogo_novo_semeia_uma_vez(
    casa: SimpleNamespace, semeadura: SimpleNamespace,
) -> None:
    loader._talvez_semear_jogos()
    assert semeadura.semeou == [1], "a subida do serviço não semeou"
    for _ in range(10):
        _regravar(casa.steamapps, 9900010)
        loader._talvez_semear_jogos()
        semeadura.relogio.agora += loader.SOSSEGO_DA_BIBLIOTECA_S + 1
        loader._talvez_semear_jogos()
    assert semeadura.semeou == [1], f"{len(semeadura.semeou) - 1} semeaduras sem jogo novo"
    _manifesto(casa.steamapps, 9900020)
    loader._talvez_semear_jogos()
    assert loader.prazo_da_semeadura() == semeadura.relogio.agora + loader.SOSSEGO_DA_BIBLIOTECA_S
    semeadura.relogio.agora += loader.SOSSEGO_DA_BIBLIOTECA_S - 1
    loader._talvez_semear_jogos()
    assert semeadura.semeou == [1], "semeou antes do sossego"
    semeadura.relogio.agora += 2
    loader._talvez_semear_jogos()
    assert semeadura.semeou == [1, 1]
    assert loader.prazo_da_semeadura() is None


def test_o_inotify_conta_so_o_manifesto_que_entra_ou_sai(casa: SimpleNamespace) -> None:
    acordou: list[int] = []
    soltar = jd.ao_mexer_na_biblioteca(lambda: acordou.append(1))
    try:
        jd.assinatura_das_bibliotecas()
        assert casa.contas["steam"] == 1
        temporario = casa.steamapps / "appmanifest_99.acf.tmp"
        temporario.write_text("x")
        temporario.unlink()
        for _ in range(5):
            _regravar(casa.steamapps, 9900010)
        jd.assinatura_das_bibliotecas()
        assert casa.contas["steam"] == 1, "o temporário ou o manifesto regravado recalculou"
        assert acordou == [], "o temporário ou o manifesto regravado acordou quem ouve"
        (casa.steamapps / "common").mkdir()
        jd.assinatura_das_bibliotecas()
        assert casa.contas["steam"] == 1, "a subpasta nova recalculou"
        _manifesto(casa.steamapps, 9900030)
        assinatura = jd.assinatura_das_bibliotecas()
        assert casa.contas["steam"] == 2
        assert acordou, "o jogo novo não acordou quem ouve"
        assert "appmanifest_9900030.acf" in assinatura[0][0][1]
        (casa.steamapps / "libraryfolders.vdf").write_text('"libraryfolders"\n{\n}\n')
        jd.assinatura_das_bibliotecas()
        assert casa.contas["steam"] == 3, "a lista das bibliotecas regravada não recalculou"
    finally:
        soltar()


def test_o_vigia_do_padrao_le_a_assinatura_guardada(
    casa: SimpleNamespace, monkeypatch: pytest.MonkeyPatch,
) -> None:
    manifesto = casa.steamapps / "appmanifest_9900040.acf"
    _manifesto(casa.steamapps, 9900040)
    monkeypatch.setattr(jd, "foto_do_catalogo", lambda: None)
    monkeypatch.setattr(jd, "fora_do_disco", lambda alvo, foto, janela: [] if manifesto.exists()
                        else alvo)
    vigia = jd.VigiaDoPadrao()
    perfis = [SimpleNamespace(name="jogo40")]
    decisoes = [vigia.decidir("jogo40", perfis) for _ in range(20)]
    assert decisoes == [False] * 20
    assert casa.contas == {"steam": 1, "lancadores": 1}, casa.contas
    manifesto.unlink()
    assert vigia.decidir("jogo40", perfis) is True, "a decisão não viu o jogo que saiu"
    assert casa.contas == {"steam": 2, "lancadores": 1}, casa.contas


def test_sem_o_dono_armado_cada_pergunta_calcula(casa: SimpleNamespace) -> None:
    ode.desarmar()
    try:
        vigia = jd.VigiaDoPadrao()
        for _ in range(20):
            vigia.decidir("jogo40", [])
        assert casa.contas == {"steam": 20, "lancadores": 20}
    finally:
        assert ode.armar(entradas=str(casa.tmp / "entradas"), nos=str(casa.tmp / "nos"))


def test_a_biblioteca_que_aparece_depois_muda_a_assinatura(
    casa: SimpleNamespace, monkeypatch: pytest.MonkeyPatch,
) -> None:
    disco = casa.tmp / "disco" / "SteamLibrary" / "steamapps"
    monkeypatch.setattr(jogos_locais, "pastas_steamapps", lambda home=None: [casa.steamapps, disco])
    antes = jd.assinatura_das_bibliotecas()
    jd.assinatura_das_bibliotecas()
    assert casa.contas["steam"] == 1
    disco.mkdir(parents=True)
    _manifesto(disco, 9900050)
    depois = jd.assinatura_das_bibliotecas()
    assert depois != antes
    _manifesto(disco, 9900060)
    assert jd.assinatura_das_bibliotecas() != depois, "a pasta nova não ficou sob o olhar"


def test_a_leitura_dos_perfis_no_servico_nao_confere_a_biblioteca(
    casa: SimpleNamespace, semeadura: SimpleNamespace, monkeypatch: pytest.MonkeyPatch,
) -> None:
    perfis = casa.tmp / "perfis"
    perfis.mkdir()
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: perfis)
    monkeypatch.setattr(loader, "_maybe_seed_presets", lambda: None)
    conferiu: list[int] = []

    def conferir() -> None:
        conferiu.append(1)
        loader._assinatura_da_biblioteca_vista = jd.assinatura_da_semeadura()

    monkeypatch.setattr(loader, "_semear_os_jogos_se_a_biblioteca_mudou", conferir)
    for _ in range(20):
        loader.perfis_para_consulta()
        semeadura.relogio.agora += loader.INTERVALO_MINIMO_DA_VARREDURA_S + 1
    assert conferiu == [1], f"{len(conferiu)} conferências em 20 leituras sem evento"
