"""O nome de cada botão tem UM dono: a coluna `nome` de `pecas-do-dualsense.csv` (01/12/2026).

O seletor da Navegação, a recusa do Guardar, o Mapa e a importação de layout pedem o nome a
`core/nomes_dos_botoes`; a mesma peça tinha de três a quatro nomes entre eles.
"""

from __future__ import annotations


def test_cada_superficie_de_botao_le_o_dono() -> None:
    from hefesto_dualsense4unix.app.actions.input_actions import humanize_button
    from hefesto_dualsense4unix.core import nomes_dos_botoes as dono
    from hefesto_dualsense4unix.integrations.layout_de_outro_programa import NOMES
    from hefesto_dualsense4unix.interface.pacotes import a06_navegacao as a06
    from hefesto_dualsense4unix.interface.pacotes import a13_mapa_do_controle as a13

    assert dono.pecas(), "a instalação não trouxe o CSV das peças"
    assert humanize_button("cross") == dono.nome_da_peca("cross") == "Cruz"
    assert humanize_button("create") == dono.nome_da_peca("share")
    assert humanize_button("dpad_up") == dono.nome_da_peca("dpad_up")
    assert NOMES["dpad_up"] == dono.nome_da_peca("dpad_up")
    assert NOMES["create"] == dono.nome_da_peca("share")
    nomes = {dono.nome(b) for b in ("cross", "l3", "l3_direcao", "create")}
    assert set(a06.ROTULOS_DA_TROCA) >= nomes
    for botao in a13.BOTOES_DA_PAGINA:
        if botao.motor in dono.PECA_DO_BOTAO and botao.b in dono.PECA_DO_BOTAO:
            assert botao.nome == dono.na_linha(botao.b)
    for destino, rotulo, _peca in a13.OPCOES_DE_CONTROLE:
        assert rotulo == dono.na_grade(destino)


def test_o_mesmo_botao_tem_o_mesmo_nome_em_todo_lugar() -> None:
    from hefesto_dualsense4unix.app.actions.input_actions import humanize_button
    from hefesto_dualsense4unix.integrations.layout_de_outro_programa import NOMES
    from hefesto_dualsense4unix.interface.pacotes import a06_navegacao as a06

    for botao in (
        "cross",
        "circle",
        "triangle",
        "square",
        "dpad_up",
        "dpad_down",
        "dpad_left",
        "dpad_right",
        "l1",
        "r1",
        "l2",
        "r2",
        "l3",
        "r3",
        "options",
        "create",
    ):
        nome = humanize_button(botao)
        assert NOMES[botao] == nome
        assert a06.ROTULOS_DA_TROCA.get(nome) == botao, (botao, nome)
