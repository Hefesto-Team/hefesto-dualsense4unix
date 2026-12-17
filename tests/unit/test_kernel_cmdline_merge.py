from __future__ import annotations

from hefesto_dualsense4unix.integrations import kernel_cmdline as kc

CMDLINE_AURORA = (
    "initrd=\\EFI\\Pop_OS\\initrd.img root=UUID=7c6a1403 ro "
    "systemd.show_status=false loglevel=0 mitigations=off nvidia-drm.modeset=1 "
    "quiet usbcore.autosuspend=-1 acpi_enforce_resources=lax splash "
    "pcie_aspm=off nvidia-drm.fbdev=1 usbcore.quirks=054c:0ce6:gn"
)

TOKEN_VELHO = "usbcore.quirks=054c:0ce6:gn,054c:0df2:gn"

CMDLINE_VIRGEM = "quiet splash loglevel=0"


def _by_param(actions: list[kc.CmdlineAction]) -> dict[str, kc.CmdlineAction]:
    return {a.param: a for a in actions}


class TestMaquinaVirgem:
    def test_adiciona_so_o_autosuspend(self) -> None:
        plano = _by_param(kc.plan_cmdline(CMDLINE_VIRGEM))
        auto = plano[kc.AUTOSUSPEND_PARAM]
        assert auto.op == kc.OP_ADD
        assert auto.token == "usbcore.autosuspend=-1"
        assert auto.owner == kc.OWNER_HEFESTO
        assert kc.QUIRKS_PARAM not in plano

    def test_simulacao_nao_cria_usbcore_quirks(self) -> None:
        tokens = kc.parse_cmdline(CMDLINE_VIRGEM)
        final = kc.apply_plan(tokens, kc.plan_tokens(tokens))
        assert kc.tokens_for_param(final, kc.QUIRKS_PARAM) == []
        assert "usbcore.autosuspend=-1" in final


class TestAuroraJaProve:
    def test_autosuspend_de_terceiro_fica(self) -> None:
        auto = _by_param(kc.plan_cmdline(CMDLINE_AURORA))[kc.AUTOSUSPEND_PARAM]
        assert auto.op == kc.OP_NONE
        assert auto.owner == kc.OWNER_TERCEIRO
        assert auto.remove_tokens == ()


class TestOQuirkVelhoSai:
    def test_o_token_so_nosso_sai_inteiro(self) -> None:
        for cmdline in (CMDLINE_AURORA, f"quiet {TOKEN_VELHO}"):
            tira, poe = kc.plano_do_quirk(kc.parse_cmdline(cmdline))
            assert len(tira) == 1 and tira[0].startswith("usbcore.quirks="), cmdline
            assert poe == [], cmdline

    def test_o_terceiro_fica_no_mesmo_token(self) -> None:
        tokens = ["usbcore.quirks=0bda:8153:k,054c:0ce6:gn,054c:0df2:gn"]
        assert kc.plano_do_quirk(tokens) == (tokens, ["usbcore.quirks=0bda:8153:k"])

    def test_dois_tokens_cada_um_perde_o_nosso(self) -> None:
        tokens = ["usbcore.quirks=0bda:8153:k,054c:0ce6:gn", "usbcore.quirks=054c:0df2:gn"]
        assert kc.plano_do_quirk(tokens) == (tokens, ["usbcore.quirks=0bda:8153:k"])

    def test_sem_nada_nosso_nao_toca(self) -> None:
        for tokens in ([], ["usbcore.quirks=0bda:8153:k"], ["usbcore.quirks=054c:0ce6:g"]):
            assert kc.plano_do_quirk(tokens) == ([], []), tokens

    def test_o_plano_nunca_reintroduz_banidos(self) -> None:
        for cmdline in (CMDLINE_VIRGEM, CMDLINE_AURORA, "usbcore.quirks=054c:0ce6:k"):
            assert kc.forbidden_reintroductions(kc.plan_cmdline(cmdline)) == []
        poe = kc.CmdlineAction(kc.QUIRKS_PARAM, kc.OP_ADD, "usbcore.quirks=054c:0ce6:gn")
        assert kc.forbidden_reintroductions([poe])


class TestAutosuspendDivergente:
    def test_valor_diferente_e_substituido(self) -> None:
        plano = _by_param(kc.plan_cmdline("quiet usbcore.autosuspend=2"))
        auto = plano[kc.AUTOSUSPEND_PARAM]
        assert auto.op == kc.OP_REPLACE
        assert auto.remove_tokens == ("usbcore.autosuspend=2",)
        assert auto.token == "usbcore.autosuspend=-1"
        assert auto.owner == kc.OWNER_HEFESTO


class TestUninstallStrip:
    def test_strip_de_token_compartilhado_preserva_terceiro(self) -> None:
        token = "usbcore.quirks=0bda:8153:k,054c:0ce6:gn,054c:0df2:gn"
        restante, mudou = kc.strip_quirks_token(token)
        assert mudou
        assert restante == "usbcore.quirks=0bda:8153:k"

    def test_strip_de_token_so_nosso_deleta_inteiro(self) -> None:
        for token in ("usbcore.quirks=054c:0ce6:gn", TOKEN_VELHO):
            restante, mudou = kc.strip_quirks_token(token)
            assert mudou, token
            assert restante is None, token

    def test_strip_nao_toca_entrada_alterada_por_terceiro(self) -> None:
        restante, mudou = kc.strip_quirks_token("usbcore.quirks=054c:0ce6:xyz")
        assert not mudou
        assert restante == "usbcore.quirks=054c:0ce6:xyz"


class TestRegistroDeDono:
    def test_chaves_do_estado_local(self) -> None:
        registro = {f"cmdline.{a.param}": a.owner for a in kc.plan_cmdline(CMDLINE_VIRGEM)}
        assert registro == {"cmdline.usbcore.autosuspend": "hefesto"}
