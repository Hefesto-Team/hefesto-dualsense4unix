from __future__ import annotations

from tests.conftest import exigir_gi_real

exigir_gi_real("test_home_ponte_e_divergencia: importa código da janela GTK")

from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions import home_actions


_UM_CONTROLE: dict[str, Any] = {
    "index": 0,
    "connected": True,
    "transport": "usb",
    "is_primary": True,
}


def _estado(
    *,
    flavor: str = "dualsense",
    enabled: bool = True,
    jogo_aberto: bool = False,
    mesa: list[dict[str, Any]] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    estado: dict[str, Any] = {
        "gamepad_emulation": {"enabled": enabled, "flavor": flavor},
        "native_mode": False,
        "controllers": [dict(_UM_CONTROLE)] if mesa is None else mesa,
    }
    if jogo_aberto:
        estado["game_signal"] = {"authority": "game"}
    estado.update(extra)
    return estado


class TestTextoDaDivergencia:
    def test_com_jogo_aberto_diz_as_duas_mascaras_e_o_caminho(self) -> None:
        frase = home_actions.texto_da_divergencia(
            "xbox", "dualsense", jogo_aberto=True
        )

        assert frase is not None
        assert "você escolheu Xbox;" in frase
        assert "DualSense (botões PlayStation)" in frase
        assert "abrir de novo" in frase

    def test_sem_jogo_aberto_a_frase_e_outra(self) -> None:
        frase = home_actions.texto_da_divergencia(
            "xbox", "dualsense", jogo_aberto=False
        )

        assert frase is not None
        assert "não chegou ao aparelho" in frase

    def test_a_cor_vem_por_markup_e_nao_por_classe_de_css(self) -> None:
        frase = home_actions.texto_da_divergencia(
            "xbox", "dualsense", jogo_aberto=True
        )

        assert frase is not None
        assert '<span foreground="#ffb86c">' in frase

    def test_iguais_nao_e_divergencia(self) -> None:
        assert (
            home_actions.texto_da_divergencia("xbox", "xbox", jogo_aberto=True)
            is None
        )

    @pytest.mark.parametrize(
        ("escolhida", "no_aparelho"),
        [(None, "xbox"), ("xbox", None), ("", "xbox"), ("xbox", "")],
    )
    def test_meia_informacao_nunca_acusa(
        self, escolhida: object, no_aparelho: object
    ) -> None:
        assert (
            home_actions.texto_da_divergencia(
                escolhida, no_aparelho, jogo_aberto=True
            )
            is None
        )


class TestMascaraDoAparelho:
    def test_backend_uhid_significa_dualsense_vivo(self) -> None:
        estado = _estado(flavor="xbox")
        estado["gamepad_emulation"]["backend"] = "uhid"

        assert home_actions.mascara_viva(estado) == "dualsense"
        assert home_actions.mascara_do_aparelho(estado) == "dualsense"

    def test_backend_uinput_e_ambiguo_e_cai_no_flavor_do_payload(self) -> None:
        estado = _estado(flavor="xbox")
        estado["gamepad_emulation"]["backend"] = "uinput"

        assert home_actions.mascara_viva(estado) is None
        assert home_actions.mascara_do_aparelho(estado) == "xbox"

    def test_campo_explicito_do_daemon_vence(self) -> None:
        estado = _estado(flavor="xbox")
        estado["gamepad_emulation"]["flavor_vivo"] = "dualsense"

        assert home_actions.mascara_do_aparelho(estado) == "dualsense"
