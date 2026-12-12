from __future__ import annotations


from hefesto_dualsense4unix.integrations import ganho_do_microfone as gm


class TestOElementoNaoSeDigita:
    def test_o_nome_perde_as_aspas_e_guarda_o_indice(self) -> None:
        assert gm._nome_do_scontrol("'Headset',0") == "Headset,0"
        assert gm._nome_do_scontrol("'Mic Boost',1") == "Mic Boost,1"
        assert gm._nome_do_scontrol("Capture,0") == "Capture,0"

    def test_o_indice_nao_se_perde(self) -> None:
        assert gm._nome_do_scontrol("'Headset',2").endswith(",2")

    def test_o_parser_devolve_elemento_por_cento_e_db(self) -> None:
        texto = (
            "Simple mixer control 'Headset',0\n"
            "  Capabilities: cvolume cswitch\n"
            "  Capture channels: Mono\n"
            "  Mono: Capture 101 [100%] [48.00dB] [on]\n")
        assert gm.elemento_e_ganho_do_scontents(texto) == ("Headset,0", 100, 48.0)

    def test_sem_elemento_de_ganho_nao_se_chuta_zero(self) -> None:
        assert gm.elemento_e_ganho_do_scontents(
            "Simple mixer control 'PCM',0\n  Capabilities: pvolume\n") is None
        assert gm.elemento_e_ganho_do_scontents("") is None


class TestOGanhoViajaNoPerfil:
    def _perfil_vazio(self):
        from hefesto_dualsense4unix.profiles.schema import MatchManual, Profile

        return Profile(name="regua-do-ganho", match=MatchManual())

    def test_o_campo_existe_nos_dois_niveis(self):
        from hefesto_dualsense4unix.profiles.schema import (
            ControllerMicOverride,
            ProfileMicConfig,
        )

        assert "gain" in ProfileMicConfig.model_fields
        assert "gain" in ControllerMicOverride.model_fields

    def test_o_ganho_chega_ao_controllers_do_perfil(self):
        from hefesto_dualsense4unix.app.draft_config import DraftConfig

        prof = self._perfil_vazio()
        d = DraftConfig.from_profile(prof)
        uniq = "aa:bb:cc:00:00:01"
        d2 = d.with_controller_mic(
            uniq, d.effective_mic_for(uniq).model_copy(update={"gain": 62}))
        p2 = d2.to_profile(prof.name, priority=prof.priority)
        guardado = [v.mic.gain for v in (p2.controllers or {}).values()]
        assert guardado == [62], f"o ganho não chegou ao disco: {p2.controllers}"

    def test_o_salvar_nao_destroi_o_ganho(self):
        from hefesto_dualsense4unix.app.draft_config import DraftConfig

        prof = self._perfil_vazio()
        d = DraftConfig.from_profile(prof)
        uniq = "aa:bb:cc:00:00:01"
        p2 = d.with_controller_mic(
            uniq, d.effective_mic_for(uniq).model_copy(update={"gain": 62})
        ).to_profile(prof.name, priority=prof.priority)
        chave = next(iter(p2.controllers))
        d3 = DraftConfig.from_profile(p2)
        assert d3.effective_mic_for(chave).gain == 62, (
            "o ganho não chegou ao card — o override guarda e a tela não lê")
        p3 = d3.to_profile(prof.name, priority=p2.priority)
        assert p3.controllers[chave].mic.gain == 62, (
            "o Salvar destruiu o ganho que a aba tinha gravado")

    def test_a_ativacao_do_perfil_escreve_o_ganho_na_placa(self):
        from hefesto_dualsense4unix.profiles import manager as mgr

        escritos = []

        class _Falso:
            @staticmethod
            def definir(uniq, por_cento, na_mesa):
                escritos.append((uniq, por_cento, tuple(na_mesa)))
                return (por_cento, -3.0)

        from hefesto_dualsense4unix import integrations
        from hefesto_dualsense4unix.integrations import ganho_do_microfone

        antes = ganho_do_microfone.definir
        integrations.ganho_do_microfone.definir = _Falso.definir
        try:
            m = mgr.ProfileManager.__new__(mgr.ProfileManager)
            relatorio: dict[str, str] = {}
            secao = type("S", (), {"gain": 62})()
            estado = m._aplicar_ganho_do_mic(secao, "aa:bb:cc:00:00:01", relatorio)
            assert mgr.PEDIDOS_DO_GANHO.esperar(5.0)
        finally:
            integrations.ganho_do_microfone.definir = antes

        assert escritos == [("aa:bb:cc:00:00:01", 62, ("aa:bb:cc:00:00:01",))]
        assert estado == "pedido"
        assert relatorio["mic:ganho:aa:bb:cc:00:00:01"] == "pedido"

    def test_sem_uniq_nao_escreve_na_placa_de_ninguem(self):
        from hefesto_dualsense4unix.profiles import manager as mgr

        m = mgr.ProfileManager.__new__(mgr.ProfileManager)
        relatorio: dict[str, str] = {}
        secao = type("S", (), {"gain": 62})()
        assert m._aplicar_ganho_do_mic(secao, None, relatorio) == "sem_uniq"
        assert relatorio == {"mic:ganho": "sem_uniq"}

