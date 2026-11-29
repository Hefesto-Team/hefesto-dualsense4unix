"""O preparo da extensão cria a pasta de dados em 0700, com o mesmo dono que o supervisor usa.

Cobre a D-2911-OS-DADOS-DA-EXTENSAO-NASCEM-FECHADOS: entre o preparo e a primeira subida a pasta
de dados não fica aberta a outros usuários da máquina. Lar de mentira, umask 0002.

MORDIDA: o ``mkdir`` cru no ``_preparar`` do instalador reprova os dois primeiros testes; o
``mkdir`` sem ``mode=0o700`` no ``gravar_na_caixa`` reprova o da opção gravada antes da subida.
"""
from __future__ import annotations

import os
import stat
from collections.abc import Iterator
from pathlib import Path

import pytest

from hefesto_dualsense4unix.mods import supervisor
from hefesto_dualsense4unix.mods.instalador import Lugares, instalar
from tests.unit import test_a_extensao_instalada_roda_o_preparo as _base

lar = _base.lar
_fonte, _ligar, _preparado = _base._fonte, _base._ligar, _base._preparado


@pytest.fixture
def umask_002() -> Iterator[None]:
    antes = os.umask(0o002)
    try:
        yield
    finally:
        os.umask(antes)


def _modo(pasta: Path) -> int:
    return stat.S_IMODE(pasta.stat().st_mode)


def test_o_preparo_deixa_a_pasta_de_dados_em_0700(
    lar: Lugares, tmp_path: Path, umask_002: None
) -> None:
    instalar(str(_fonte(tmp_path)), lugares=lar)
    _ligar(lar)
    assert _preparado(lar).is_file(), "o preparo precisa ter rodado"
    assert _modo(lar.dados / "exemplo") == 0o700


def test_o_preparo_fecha_a_pasta_que_ja_existia_aberta(
    lar: Lugares, tmp_path: Path, umask_002: None
) -> None:
    instalar(str(_fonte(tmp_path)), lugares=lar)
    aberta = lar.dados / "exemplo"
    aberta.mkdir(parents=True, exist_ok=True)
    aberta.chmod(0o775)
    _ligar(lar)
    assert _preparado(lar).is_file()
    assert _modo(aberta) == 0o700


def test_o_preparo_e_o_supervisor_criam_a_pasta_pelo_mesmo_dono(
    lar: Lugares, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chamadas: list[Path] = []
    original = supervisor.pasta_de_dados_fechada

    def espiao(dados: Path) -> None:
        chamadas.append(dados)
        original(dados)

    monkeypatch.setattr(supervisor, "pasta_de_dados_fechada", espiao)
    instalar(str(_fonte(tmp_path)), lugares=lar)
    _ligar(lar)
    assert chamadas == [lar.dados / "exemplo"]


def test_a_opcao_gravada_antes_da_primeira_subida_nao_abre_a_pasta_de_dados(
    lar: Lugares, tmp_path: Path, umask_002: None
) -> None:
    """A cópia das opções da extensão com processo também cria a pasta de dados."""
    from hefesto_dualsense4unix.mods import opcoes
    from hefesto_dualsense4unix.mods.instalador import manifesto_instalado

    opcao = {"id": "claro", "rotulo": "Claro", "tipo": "ligado", "padrao": False}  # (noqa-acento)
    instalar(str(_fonte(tmp_path, preparar=None, opcoes=[opcao])), lugares=lar)
    assert not (lar.dados / "exemplo").exists()
    opcoes.guardar(manifesto_instalado("exemplo", lugares=lar), "claro", True, lar)
    assert (lar.dados / "exemplo" / opcoes.NOME_DO_ARQUIVO).is_file()
    assert _modo(lar.dados / "exemplo") == 0o700
