"""OS-DADOS-DA-PAREADO-NASCEM-FECHADOS-01 (D-2911-OS-DADOS-DA-EXTENSAO-NASCEM-FECHADOS).

O supervisor cria a pasta de dados de toda extensão em 0700, mesmo com umask 002, e acerta a que
já existe 0775. O filho é de verdade (o supervisor abre o processo), num lar de mentira.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- o ``mkdir`` sem modo e sem o ``chmod`` (o supervisor de antes) reprova os testes de abertura;
- o ``chmod`` tirado reprova ``test_a_pasta_que_ja_existia_aberta_sai_fechada_na_subida``.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import stat
import textwrap
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.mods import supervisor as sup
from hefesto_dualsense4unix.mods.instalador import Lugares, instalar
from tests.unit import test_as_modificacoes_rodam_fora_do_daemon as _base

curto, lar = _base.curto, _base.lar
_ate, _supervisor, _ligar_vendo = _base._ate, _base._supervisor, _base._ligar_vendo

_FILHO = textwrap.dedent('''
    import os, time
    with open(os.path.join(os.environ["HEFESTO_MOD_DADOS"], "relato"), "w") as f:
        f.write("vivo")
    while True:
        time.sleep(1)
''')


@pytest.fixture
def umask_002() -> Iterator[None]:
    antes = os.umask(0o002)
    try:
        yield
    finally:
        os.umask(antes)


def _instalar(base: Path, lar: Lugares) -> None:
    pasta = base / "fonte-exemplo"
    pasta.mkdir()
    (pasta / "hefesto-mod.json").write_text(json.dumps(_base._manifesto()), encoding="utf-8")
    (pasta / "mod.py").write_text(_FILHO, encoding="utf-8")
    instalar(str(pasta), lugares=lar)
    _ligar_vendo("exemplo", lar)


def _subir_e_ver(lar: Lugares) -> int:
    supervisor = _supervisor(lar, procurar_bwrap=False)
    visto: dict[str, Any] = {}

    async def andar() -> None:
        await supervisor.iniciar()
        try:
            await _ate(lambda: (lar.dados / "exemplo" / "relato").exists())
            visto["modo"] = stat.S_IMODE((lar.dados / "exemplo").stat().st_mode)
        finally:
            await supervisor.parar()

    asyncio.run(andar())
    return int(visto["modo"])


def test_a_pasta_nasce_fechada_com_umask_002(curto: Path, lar: Lugares, umask_002: None) -> None:
    """D-2911-OS-DADOS-DA-EXTENSAO-NASCEM-FECHADOS."""
    _instalar(curto, lar)
    shutil.rmtree(lar.dados / "exemplo", ignore_errors=True)
    assert not (lar.dados / "exemplo").exists()

    assert _subir_e_ver(lar) == 0o700


def test_a_pasta_que_ja_existia_aberta_sai_fechada_na_subida(
    curto: Path, lar: Lugares, umask_002: None
) -> None:
    _instalar(curto, lar)
    (lar.dados / "exemplo").mkdir(parents=True, exist_ok=True)
    (lar.dados / "exemplo").chmod(0o775)
    assert stat.S_IMODE((lar.dados / "exemplo").stat().st_mode) == 0o775

    assert _subir_e_ver(lar) == 0o700


def test_a_pasta_ja_fechada_segue_fechada_e_o_supervisor_nao_mexe_no_conteudo(
    curto: Path, lar: Lugares, umask_002: None
) -> None:
    _instalar(curto, lar)
    (lar.dados / "exemplo").mkdir(parents=True, exist_ok=True)
    (lar.dados / "exemplo").chmod(0o700)
    guardado = lar.dados / "exemplo" / "guardado.json"
    guardado.write_text("{}", encoding="utf-8")
    guardado.chmod(0o640)

    assert _subir_e_ver(lar) == 0o700
    assert stat.S_IMODE(guardado.stat().st_mode) == 0o640


def test_a_pasta_de_dados_fechada_acerta_so_a_pasta(tmp_path: Path, umask_002: None) -> None:
    pasta = tmp_path / "pai" / "dados"

    sup.pasta_de_dados_fechada(pasta)

    assert stat.S_IMODE(pasta.stat().st_mode) == 0o700
    sup.pasta_de_dados_fechada(pasta)
    assert stat.S_IMODE(pasta.stat().st_mode) == 0o700
