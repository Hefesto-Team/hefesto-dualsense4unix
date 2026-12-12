from __future__ import annotations




from hefesto_dualsense4unix.app.actions import ambiente_na_tela
from hefesto_dualsense4unix.interface import sistema as aba_sistema


PALAVRA = "Hefesto"


class TestOQueFicaComOHefesto:
    def test_quem_enxerga_a_janela_e_o_programa(self) -> None:
        vendo = ambiente_na_tela.descrever_display_grafico(
            {"window_detect_backend": "cosmic", "window_detect_seeing": True}
        )
        assert PALAVRA in vendo, (
            f"{vendo!r} — quem enxerga qual programa está na frente é o "
            "HEFESTO, não uma unidade do systemd. Esta é a metade do censo que "
            "NÃO muda (a mesma que o gerador do desenho preservou em 'o "
            "Hefesto criou N gamepads virtuais')."
        )

    def test_a_dica_sem_fonte_do_ambiente_fala_do_programa(self) -> None:
        dica = aba_sistema.linha_do_ambiente(None).dica
        assert PALAVRA in dica, (
            f"{dica!r} — 'por qual caminho o Hefesto enxerga a janela' é o "
            "MECANISMO do programa. O rótulo desta linha ('Como ele enxerga a "
            "janela') não diz 'serviço', e por isso a palavra fica."
        )


