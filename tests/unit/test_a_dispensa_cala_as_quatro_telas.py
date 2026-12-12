from __future__ import annotations


from hefesto_dualsense4unix.app.actions import home_actions as ha

COM_JOGO_SEM_WRAPPER = {
    "gamepad_emulation": {"wrapper_used": False},
    "window_detect_current_class": "steam_app_9921738",
}


def test_o_aviso_aparece_quando_o_usuario_nao_respondeu(monkeypatch):
    monkeypatch.setattr(ha, "o_usuario_ja_respondeu_sobre", lambda _a: False)
    assert ha.aviso_do_wrapper(COM_JOGO_SEM_WRAPPER) == ha.WRAPPER_MISSING_TEXT


def test_o_aviso_cala_quando_o_usuario_ja_respondeu(monkeypatch):
    monkeypatch.setattr(ha, "o_usuario_ja_respondeu_sobre", lambda _a: True)
    assert ha.aviso_do_wrapper(COM_JOGO_SEM_WRAPPER) is None, (
        "o jogo foi dispensado e a tela continuou acusando"
    )


def test_sem_jogo_aberto_nao_ha_o_que_calar():
    assert ha.aviso_do_wrapper({"gamepad_emulation": {"wrapper_used": True}}) is None
    assert ha.aviso_do_wrapper({}) is None
    assert ha.aviso_do_wrapper(None) is None


def test_a_pergunta_pura_continua_existindo_e_pura():
    assert ha.wrapper_banner_text(COM_JOGO_SEM_WRAPPER) == ha.WRAPPER_MISSING_TEXT


def test_o_appid_sai_da_janela_em_foco():
    assert ha.appid_do_jogo_em_foco(COM_JOGO_SEM_WRAPPER) == "9921738"
    assert ha.appid_do_jogo_em_foco({}) == ""
    assert ha.appid_do_jogo_em_foco(None) == ""


def test_falha_de_disco_mostra_o_aviso_em_vez_de_escondelo(monkeypatch):
    from hefesto_dualsense4unix.app.actions import launch_wrapper_dialog as lwd

    def explode() -> set[str]:
        raise OSError("disco fora do ar")

    monkeypatch.setattr(lwd, "load_dismissed_appids", explode)
    assert ha.o_usuario_ja_respondeu_sobre("9921738") is False, (
        "um erro de leitura escondeu o aviso — esconder por falha é pior que "
        "mostrar duas vezes"
    )


