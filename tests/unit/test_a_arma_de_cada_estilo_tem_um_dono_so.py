"""A-ARMA-DE-CADA-ESTILO-TEM-UM-DONO-SO-01: o gatilho de cada lado de um estilo tem um dono só.

A regra que dá o modo e os números do gatilho de cada lado morava em dois lugares: o que o perfil
aplica (``a10_perfis._gatilho_do_lado``) e o que o ritmo do tiro escreve
(``tato_vivo.arma_do_estilo``). Os dois dão hoje os mesmos bytes, mas nada impedia que um mudasse
e o outro não. O dono é ``estilos_de_jogo.numeros_do_lado``; os dois perguntam a ele.

AS MORDIDAS (executadas, uma a uma, com o md5 conferido na volta):

* a cópia local de volta em ``_gatilho_do_lado`` → ``test_nenhum_numero_fica_copiado_fora_do_dono``;
* a cópia local de volta em ``arma_do_estilo`` → o mesmo teste;
* um número do dono mudado no ``arma_do_estilo`` só → ``test_mudar_um_numero_do_dono_muda_os_dois``.
"""

from __future__ import annotations

import ast
import inspect
import textwrap
from collections.abc import Callable
from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions import trigger_specs as specs
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.interface.pacotes import a10_perfis
from hefesto_dualsense4unix.profiles import estilos_de_jogo as ej
from hefesto_dualsense4unix.profiles.estilos_de_jogo import ESTILOS, POR_CHAVE

LADOS = (("l2", tv.LADO_ESQUERDO), ("r2", tv.LADO_DIREITO))
COM_GATILHO = [e.chave for e in ESTILOS if e.gatilho]
_ACAO = "acao"  # (noqa-acento)
COPIAS_PROIBIDAS = {"ajustes_do_gatilho", "ajustes_da_imersao", "POR_CHAVE_DE_IMERSAO"}


def _do_perfil(chave: str, lado: str) -> tuple[str, list[Any]]:
    dele = POR_CHAVE[chave]
    config = a10_perfis._gatilho_do_lado(specs, dele, getattr(dele, lado))
    return config.mode, list(config.params)


def _do_ritmo(chave: str, lado: str) -> tuple[str, list[Any]]:
    modo, numeros = tv.arma_do_estilo(chave, dict(LADOS)[lado])  # type: ignore[misc]
    spec = specs.get_spec(modo)
    assert spec is not None, modo
    return modo, list(specs.preset_to_positional_params(spec, numeros))


def test_ha_estilo_com_gatilho_para_a_tabela_andar() -> None:
    assert len(COM_GATILHO) >= 3, COM_GATILHO


@pytest.mark.parametrize("lado", [nome for nome, _ in LADOS])
@pytest.mark.parametrize("chave", COM_GATILHO)
def test_o_perfil_aplicado_e_a_arma_do_ritmo_dao_o_mesmo_gatilho(chave: str, lado: str) -> None:
    """Todo estilo de fábrica, os dois lados: o modo e os parâmetros que o perfil grava são os
    que o ritmo escreve."""
    assert _do_perfil(chave, lado) == _do_ritmo(chave, lado)


def test_os_bytes_de_fabrica_do_fps_da_acao_e_do_terror_nao_mudam() -> None:
    """O R2 dos três estilos de rajada, byte a byte, como estavam antes da unificação."""
    esperado = {
        "fps": "26fc03c0b66d1b00002800",
        _ACAO: "2504010500000000000000",
        "terror": "2588000600000000000000",
    }
    for chave, hexa in esperado.items():
        modo, numeros = tv.arma_do_estilo(chave, tv.LADO_DIREITO)  # type: ignore[misc]
        assert tv._bloco_cru(modo, numeros).hex() == hexa[:22], chave


def _corpo(rotina: Callable[..., object]) -> ast.AST:
    return ast.parse(textwrap.dedent(inspect.getsource(rotina)))


def _nomes(arvore: ast.AST) -> set[str]:
    achados: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Name):
            achados.add(no.id)
        elif isinstance(no, ast.Attribute):
            achados.add(no.attr)
        elif isinstance(no, ast.alias):
            achados.add(no.name)
    return achados


@pytest.mark.parametrize("rotina", [a10_perfis._gatilho_do_lado, tv.arma_do_estilo])
def test_nenhum_numero_fica_copiado_fora_do_dono(rotina: Callable[..., object]) -> None:
    """Os dois lados perguntam ao dono e não leem a receita nem a imersão."""
    nomes = _nomes(_corpo(rotina))
    assert "numeros_do_lado" in nomes, f"{rotina.__name__} não pergunta ao dono"
    copiados = nomes & COPIAS_PROIBIDAS
    assert not copiados, f"{rotina.__name__} guarda uma cópia da regra: {sorted(copiados)}"


def _com_um_numero_a_mais(
    original: Callable[[Any, Any], dict[str, int]],
) -> Callable[[Any, Any], dict[str, int]]:
    def mudado(estilo: Any, lado: Any) -> dict[str, int]:
        numeros = dict(original(estilo, lado))
        if numeros:
            chave = sorted(numeros)[0]
            numeros[chave] = numeros[chave] - 1 if numeros[chave] > 1 else numeros[chave] + 1
        return numeros

    return mudado


def test_mudar_um_numero_do_dono_muda_os_dois(monkeypatch: pytest.MonkeyPatch) -> None:
    """O fps de R2 tem números de receita: mexer no dono mexe no perfil e no ritmo, e os dois
    seguem iguais."""
    antes = _do_perfil("fps", "r2")
    assert _do_ritmo("fps", "r2") == antes
    monkeypatch.setattr(ej, "numeros_do_lado", _com_um_numero_a_mais(ej.numeros_do_lado))
    depois_perfil, depois_ritmo = _do_perfil("fps", "r2"), _do_ritmo("fps", "r2")
    assert depois_perfil != antes, "o perfil não segue o dono"
    assert depois_ritmo != antes, "o ritmo não segue o dono"
    assert depois_perfil == depois_ritmo

