"""O-KIT-DA-EXTENSAO-LE-O-VALOR-DO-JOGO-EM-CENA-01: o ``ler_as_opcoes`` do kit lê o que vale agora.

O arquivo de ``HEFESTO_MOD_OPCOES`` é o ``opcoes-de-agora.json``, ao lado do ``opcoes.json`` da
pessoa: o padrão com o valor do jogo em cena por cima, refeito a cada ``jogo.identidade`` e a cada
gravação. O ``opcoes.json`` segue sendo só da janela. O ambiente é o que o ``_abrir`` do supervisor
monta de verdade, com o processo trocado por um dublê que só anota o ambiente.

MORDIDA (04/12/2026, md5 conferido): ``HEFESTO_MOD_OPCOES`` de volta ao ``opcoes.json`` da pessoa
faz o kit ler 5 com o jogo em cena, e a régua reprova.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.mods import opcoes
from hefesto_dualsense4unix.mods import supervisor as supervisor_mod
from hefesto_dualsense4unix.mods.instalador import Lugares
from hefesto_dualsense4unix.mods.manifesto import Manifesto
from tests.unit.test_o_diario_da_modificacao_tem_teto_enquanto_roda import (  # noqa: F401
    _supervisor,
    curto,
    lar,
)
from tests.unit.test_o_kit_de_quem_faz_extensao import kit

JOGO = "steam_app_10"
ID = "forca-kit"


def _manifesto() -> Manifesto:
    return Manifesto.model_validate({
        "id": ID, "nome": "Força", "api": ">=2,<3", "licenca": "MIT",
        "versao": "1.0.0",  # (noqa-acento)
        "tipos": ["processo"], "processo": {"executar": ["python3", "x.py"]},
        "opcoes": [  # (noqa-acento)
            {"id": "forca", "rotulo": "Força", "tipo": "deslizante",  # (noqa-acento)
             "minimo": 0, "maximo": 10, "passo": 1, "padrao": 5},  # (noqa-acento)
            {"id": "avisar", "rotulo": "Avisar", "tipo": "ligado",  # (noqa-acento)
             "padrao": False},  # (noqa-acento)
        ],
    })


class _Aberto(Exception):  # noqa: N818
    """O dublê do processo: o ambiente já foi anotado."""


def _ambiente_do_abrir(lar: Lugares, manifesto: Manifesto, jogo: str | None,  # noqa: F811
                       monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    anotado: dict[str, str] = {}

    async def processo(*_argv: Any, env: dict[str, str], **_resto: Any) -> Any:
        anotado.update(env)
        raise _Aberto

    monkeypatch.setattr(supervisor_mod.asyncio, "create_subprocess_exec", processo)

    async def abrir() -> None:
        supervisor = _supervisor(lar)
        if jogo is not None:
            supervisor.bus.publish(EventTopic.JOGO_IDENTIDADE, {"chave": jogo})
        vigiada = supervisor_mod._Vigiada(manifesto.id)
        await supervisor._abrir(vigiada, manifesto,
                                supervisor_mod.diario_da_extensao(lar, manifesto.id))

    with pytest.raises(_Aberto):
        asyncio.run(abrir())
    return anotado


def _forca_que_o_kit_le(ambiente: dict[str, str]) -> Any:
    return kit.ler_as_opcoes(kit.ambiente_do_hefesto(ambiente)).get("forca")


def test_o_kit_le_o_valor_do_jogo_em_cena_e_fora_dele_o_padrao(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    m = _manifesto()
    opcoes.guardar(m, "avisar", True, lar)
    opcoes.guardar(m, "forca", 8, lar, jogo=JOGO)

    ambiente = _ambiente_do_abrir(lar, m, JOGO, monkeypatch)
    assert Path(ambiente["HEFESTO_MOD_OPCOES"]) == opcoes.caminho_do_que_vale(ID, lar)
    assert _forca_que_o_kit_le(ambiente) == 8
    da_pessoa = json.loads(opcoes.caminho(ID, lar).read_text(encoding="utf-8"))
    assert da_pessoa["forca"] == 5, "o arquivo da janela ganhou o valor do jogo"

    opcoes.deixar_o_em_cena(ID, lar, None, m)
    assert _forca_que_o_kit_le(ambiente) == 5
    opcoes.deixar_o_em_cena(ID, lar, JOGO, m)
    assert _forca_que_o_kit_le(ambiente) == 8


def test_o_valor_novo_do_jogo_chega_ao_kit_na_hora_e_o_padrao_sem_jogo(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    m = _manifesto()
    opcoes.guardar(m, "avisar", True, lar)
    ambiente = _ambiente_do_abrir(lar, m, None, monkeypatch)
    assert _forca_que_o_kit_le(ambiente) == 5
    opcoes.guardar(m, "avisar", False, lar)
    assert kit.ler_as_opcoes(kit.ambiente_do_hefesto(ambiente))["avisar"] is False
    opcoes.deixar_o_em_cena(ID, lar, JOGO, m)
    opcoes.guardar(m, "forca", 9, lar, jogo=JOGO)
    assert _forca_que_o_kit_le(ambiente) == 9
    opcoes.ao_padrao(m, "forca", JOGO, lar)
    assert _forca_que_o_kit_le(ambiente) == 5
