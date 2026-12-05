"""O pedido do carregador de mod chega ao ambiente do jogo só com a chave «Memória».

Sprint O-CARREGADOR-DE-MOD-SO-COM-A-CHAVE-MEMORIA-02, decisão
D-0512-O-CARREGADOR-SE-DECLARA-NO-MANIFESTO-E-O-HEFESTO-O-GRAVA: a extensão declara o
``carregador`` no manifesto, da lista fechada; o Hefesto o grava ao lado da chave do jogo quando a
liga pela janela da extensão; o ``ambientes_dos_jogos`` entrega o override só com a chave ligada.
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

import pytest
from pydantic import ValidationError

from hefesto_dualsense4unix.integrations import prontuario_dos_jogos
from hefesto_dualsense4unix.integrations import receitas_de_ambiente as receitas
from hefesto_dualsense4unix.integrations.leitor_do_estado import (
    ChavesDaMemoria,
    arquivo_das_chaves,
)
from hefesto_dualsense4unix.mods.manifesto import Manifesto
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    _a07,
    _fonte,
    _instalar,
    ctx,
    lar,
)
from tests.unit.test_a_janela_da_extensao_age_e_gere_os_aparelhos import _manifesto, _Ponte
from tests.unit.test_a_janela_da_extensao_mostra_o_que_o_modo_imersao_pede import (
    CHAVE,
    ESTADO,
    JOGO,
    MEMORIA,
)

_OVERRIDE = receitas.CARREGADORES_DE_MOD["ue4ss"]


def test_o_manifesto_aceita_so_o_carregador_da_lista() -> None:
    assert Manifesto.model_validate(_manifesto(carregador="ue4ss")).carregador == "ue4ss"
    assert Manifesto.model_validate(_manifesto()).carregador is None
    with pytest.raises(ValidationError, match="carregador fora da lista"):
        Manifesto.model_validate(_manifesto(carregador="dinput8"))


def test_so_a_chave_ligada_guarda_o_carregador(tmp_path: pathlib.Path) -> None:
    chaves = ChavesDaMemoria(tmp_path / "memoria_dos_jogos.json")
    chaves.gravar(JOGO, True, carregador="ue4ss")
    chaves.gravar("steam_app_2", False, carregador="ue4ss")
    assert chaves.carregadores() == {JOGO: "ue4ss"}
    chaves.gravar(JOGO, False)
    assert chaves.carregadores() == {}


@pytest.fixture
def casa(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> pathlib.Path:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(receitas, "carregar_tabela", lambda caminho=None: ())
    monkeypatch.setattr(prontuario_dos_jogos, "jogos_instalados",
                        lambda home=None: [("9900001", "Jogo", None), ("2", "Outro", None)])
    return tmp_path


def test_o_override_so_chega_ao_ambiente_com_a_chave_ligada(casa: pathlib.Path) -> None:
    """D-0512-O-CARREGADOR-SE-DECLARA-NO-MANIFESTO-E-O-HEFESTO-O-GRAVA. Mordida: tire o
    ``carregador`` do ``ambientes_dos_jogos`` e o override não chega."""
    chaves = ChavesDaMemoria(arquivo_das_chaves())
    assert receitas.ambientes_dos_jogos() == {}
    chaves.gravar(JOGO, True, carregador="ue4ss")
    assert receitas.ambientes_dos_jogos() == {"9900001": {"WINEDLLOVERRIDES": _OVERRIDE}}
    chaves.gravar(JOGO, False, carregador="ue4ss")
    assert receitas.ambientes_dos_jogos() == {}


def test_o_carregador_gravado_com_a_chave_desligada_nao_chega(casa: pathlib.Path) -> None:
    """O registro que traz o carregador ao lado da chave desligada (escrito à mão ou por outra
    versão) não leva o override ao jogo. Mordida: sem o ``ligada`` no ``carregadores``, o
    override chega."""
    arquivo = arquivo_das_chaves()
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(json.dumps({JOGO: {"ligada": False, "anticheat": "",
                                          "carregador": "ue4ss"}}), encoding="utf-8")
    assert ChavesDaMemoria(arquivo).carregadores() == {}
    assert receitas.ambientes_dos_jogos() == {}


def test_o_override_se_soma_ao_da_receita() -> None:
    env = receitas.ambiente_do_jogo(None, (), carregador="ue4ss", chave_ligada=True)
    assert env == {"WINEDLLOVERRIDES": _OVERRIDE}
    assert receitas.ambiente_do_jogo(None, (), carregador="ue4ss", chave_ligada=False) == {}


@pytest.fixture
def janela(lar: Any, ctx: Any, tmp_path: pathlib.Path,  # noqa: F811
           monkeypatch: pytest.MonkeyPatch) -> Any:
    a07 = _a07()
    a07._MEXIDA.limpar()
    monkeypatch.setattr(a07, "_AGORA", a07._Agora())
    monkeypatch.setattr(a07, "_VIVA", a07._Viva())
    monkeypatch.setattr(a07, "_anticheat_de", lambda jogo: "")
    _instalar(a07, ctx, _fonte(tmp_path, permissoes=(ESTADO, MEMORIA), opcoes=[CHAVE],
                               extra={"carregador": "ue4ss"}))
    yield a07
    a07._MEXIDA.limpar()


def test_a_chave_ligada_pela_janela_grava_o_carregador_da_extensao(
    janela: Any, ctx: Any  # noqa: F811
) -> None:
    """Mordida: sem o ``carregador`` no ``_gravar_a_memoria_do_jogo``, nada se grava."""
    ponte = _Ponte({"ligado": True, "jogo": JOGO})
    janela.configurar_modificacao(ctx, {"v": "toque"}, ponte)
    janela.memoria_do_jogo_da_modificacao(ctx, {"v": "toque"}, ponte)
    gravado = json.loads(arquivo_das_chaves().read_text(encoding="utf-8"))
    assert gravado[JOGO] == {"ligada": True, "anticheat": "", "carregador": "ue4ss"}
    janela.memoria_do_jogo_da_modificacao(ctx, {"v": "toque"}, ponte)
    assert ChavesDaMemoria(arquivo_das_chaves()).carregadores() == {}
