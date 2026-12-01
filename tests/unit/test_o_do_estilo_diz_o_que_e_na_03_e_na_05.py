"""Cada «Do estilo» diz o que é, e a prévia dele toca no gatilho.

Na 03, a opção do «Efeito do gatilho» diz o efeito que o estilo dá àquele gatilho; na 05, a do
«Efeito háptico» diz a forma, e a do «Padrão dos motores», o padrão e o gatilho em que ele cai.
Escolher «Do estilo» nos motores, e o «Testar» com ele, pedem `rumble.padrao.provar`. Tudo só vale
quando a página publicada tem o endereço do texto: até publicar, a tela segue com o «Do estilo»
seco e o gesto de antes.
"""
from __future__ import annotations

from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.subsystems import padroes_de_vibracao as padroes
from hefesto_dualsense4unix.interface import pacotes
from hefesto_dualsense4unix.interface.pacotes import a03_gatilhos as a03
from hefesto_dualsense4unix.interface.pacotes import a05_vibracao as a05
from tests.unit.test_escolher_na_vibracao_ja_toca import AZUL, BRANCO, _ctx, _Ponte

PUBLICADA_05 = frozenset({a05.CAMPO_DO_DO_ESTILO_IMERSAO, a05.CAMPO_DO_DO_ESTILO_HAPTICO})


def _perfil(estilo: str) -> dict[str, Any]:
    gatilhos = {"modo": "automatico"}  # (noqa-acento)
    return {"estilo": estilo, "triggers": gatilhos, "controllers": {}}


@pytest.fixture(autouse=True)
def _sem_espera(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(a05, "_segurar", lambda _s: None)
    a05.parar_o_teste()
    a05.parar_o_teste_da_haptica()
    yield
    a05.parar_o_teste()
    a05.parar_o_teste_da_haptica()


def _publicada(monkeypatch: pytest.MonkeyPatch, diz: bool) -> None:
    monkeypatch.setattr(a05, "_ENDERECOS_DA_PAGINA", PUBLICADA_05 if diz else frozenset())


@pytest.mark.parametrize(("estilo", "motores", "haptico"), [
    ("fps", "Do estilo · Coice no L2", "Do estilo · Toque"),
    ("acao", "Do estilo · Tranco no L2", "Do estilo · Impacto"),  # (noqa-acento)
    ("esportes", "Do estilo · Tranco no L2 e R2", "Do estilo · Impacto"),
    ("furtivo", "Do estilo · Onda no L2", "Do estilo · Estalo"),
    ("luta", "Do estilo · Pancada do lado", "Do estilo · Impacto"),
    ("corrida", "Do estilo · nenhum", "Do estilo · Som no corpo"),
])
def test_a_05_diz_o_padrao_onde_cai_e_a_forma_em_cada_coluna(
    estilo: str, motores: str, haptico: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """MORDIDA: tirar o ``_o_do_estilo_da_coluna`` do ``pacote`` e a coluna não leva o texto."""
    _publicada(monkeypatch, True)
    monkeypatch.setattr(a05, "_perfil_ativo", lambda _ctx: _perfil(estilo))
    carga = a05.pacote(_ctx())
    for uniq in (AZUL, BRANCO):
        coluna = carga["colunas"][uniq]
        assert coluna[a05.CAMPO_DO_DO_ESTILO_IMERSAO] == motores
        assert coluna[a05.CAMPO_DO_DO_ESTILO_HAPTICO] == haptico
        assert coluna[a05.CAMPO_DO_EFEITO_IMERSAO] == padroes.DO_ESTILO
        assert coluna[a05.CAMPO_DA_DICA_DA_IMERSAO] != padroes.DICAS[padroes.DO_ESTILO]
    assert carga[pacotes.LUGAR_VAZIO][a05.CAMPO_DO_DO_ESTILO_IMERSAO] == motores


def test_a_05_sem_publicar_segue_com_o_do_estilo_seco(monkeypatch: pytest.MonkeyPatch) -> None:
    _publicada(monkeypatch, False)
    monkeypatch.setattr(a05, "_perfil_ativo", lambda _ctx: _perfil("acao"))  # (noqa-acento)
    carga = a05.pacote(_ctx())
    coluna = carga["colunas"][AZUL]
    assert a05.CAMPO_DO_DO_ESTILO_IMERSAO not in coluna
    assert coluna[a05.CAMPO_DA_DICA_DA_IMERSAO] == padroes.DICAS[padroes.DO_ESTILO]


@pytest.mark.parametrize("diz", [True, False], ids=["publicada", "antes-de-publicar"])
def test_escolher_o_do_estilo_e_o_testar_pedem_a_previa_no_gatilho(
    diz: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """MORDIDA: tirar o ``_provar_o_do_estilo`` do ``efeito_imersao`` e do ``testar`` e nenhum
    pedido de prova sai; o «Testar» volta à vibração sustentada nos motores."""
    _publicada(monkeypatch, diz)
    monkeypatch.setattr(a05, "_perfil_ativo", lambda _ctx: _perfil("souls"))
    ponte = _Ponte()
    escolher = pacotes.gesto_da_pagina("05-vibracao.html", a05.GESTO_DO_EFEITO_IMERSAO)
    assert escolher is not None
    escolher(_ctx(), {"uniq": BRANCO, "valor": padroes.DO_ESTILO}, ponte)
    testar = pacotes.gesto_da_pagina("05-vibracao.html", "testar")
    assert testar is not None
    testar(_ctx(), {"uniq": AZUL}, ponte)
    provas = [a for a, _k in ponte.de("rumble_padrao_provar")]
    if diz:
        assert provas == [(BRANCO,), (AZUL,)]
        assert not ponte.de("rumble_set_checked"), "a prévia do estilo foi aos motores"
    else:
        assert not provas
        assert ponte.de("rumble_set_checked"), "o «Testar» de antes deixou de vibrar"


@pytest.mark.parametrize("diz", [True, False], ids=["publicada", "antes-de-publicar"])
def test_a_03_diz_o_efeito_do_estilo_em_cada_gatilho(
    diz: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A lista do gatilho traz «Do estilo · <efeito>» e o endereço dele só com a página publicada.

    MORDIDA: tirar o ``_a_pagina_diz_o_estilo()`` do ``_blocos_da_coluna`` e a lista segue seca.
    """
    enderecos = frozenset({f"{a03.CAMPO_DO_DO_ESTILO}-e", f"{a03.CAMPO_DO_DO_ESTILO}-d"})
    monkeypatch.setattr(a03, "_ENDERECOS", enderecos if diz else frozenset())
    blocos = a03._blocos_da_coluna("p1", {"e": {}, "d": {}}, estilo="acao")  # (noqa-acento)
    esquerdo = blocos['[data-controle="p1"] select.g2-imersao[data-lado="e"]']
    direito = blocos['[data-controle="p1"] select.g2-imersao[data-lado="d"]']
    if diz:
        assert ('<option value="do_estilo" data-campo="imersao-do-estilo-e" '
                'data-hef-alvo="texto">Do estilo · Peso leve</option>') in esquerdo
        assert ">Do estilo · Golpe forte</option>" in direito
    else:
        assert '<option value="do_estilo">Do estilo</option>' in esquerdo
        assert '<option value="do_estilo">Do estilo</option>' in direito
