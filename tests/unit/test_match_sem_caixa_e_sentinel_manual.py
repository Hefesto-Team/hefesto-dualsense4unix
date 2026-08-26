"""Débitos R-12: comparação sem caixa no matcher + sentinel `{"type": "manual"}`.

Dois débitos anotados em `docs/process/2026-07-24-RETOMADA-por-onde-comecar.md`
(§ "Débitos técnicos pequenos"), aqui fechados:

1. **Caixa.** O agente do R-12 tirou o `.lower()` que o editor simples aplicava
   no que a usuária digitava — o dado gravado passou a ser o que ela escreveu.
   Só que o outro lado (`MatchCriteria.matches`) comparava por igualdade EXATA
   com o dado cru do sistema, então `Cyberpunk2077.exe` no perfil contra o basename
   `cyberpunk2077.exe` de `/proc/PID/exe` continuava não casando. A cura
   completa é comparar sem diferenciar maiúsculas **sem** voltar a corromper o
   que está guardado — os dois lados são testados aqui.

2. **Sentinel manual.** "Este perfil só entra quando eu mandar" era escrito
   como um `MatchCriteria` de campos vazios — forma INDISTINGUÍVEL do acidente
   que deixou o preset `coop_local` de fábrica inalcançável por meses. Com
   `MatchManual`, intenção e acidente param de ter a mesma forma.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from hefesto_dualsense4unix.profiles.schema import (
    MatchAny,
    MatchCriteria,
    MatchManual,
    Profile,
    perfil_e_regra_de_jogo,
)
from hefesto_dualsense4unix.profiles.simple_match import (
    detect_simple_preset,
    simple_extra,
)

ASSETS_DIR = Path(__file__).parent.parent.parent / "assets" / "profiles_default"


# ---------------------------------------------------------------------------
# 1. Comparação sem caixa
# ---------------------------------------------------------------------------


class TestComparacaoSemCaixa:
    def test_process_name_casa_com_a_caixa_do_sistema(self) -> None:
        """O caso medido do R-12: perfil com a caixa do jogo, `/proc` idem."""
        m = MatchCriteria(process_name=["Cyberpunk2077.exe"])
        assert m.matches({"exe_basename": "cyberpunk2077.exe"}) is True
        assert m.matches({"exe_basename": "CYBERPUNK2077.EXE"}) is True

    def test_process_name_casa_com_a_caixa_que_ela_digitou(self) -> None:
        """E o inverso: ela digita minúsculo, o executável é CamelCase."""
        m = MatchCriteria(process_name=["cyberpunk2077.exe"])
        assert m.matches({"exe_basename": "Cyberpunk2077.exe"}) is True

    def test_window_class_ignora_caixa_nos_dois_sentidos(self) -> None:
        """`wm_class` muda de grafia entre toolkit/backend de detecção."""
        m = MatchCriteria(window_class=["Steam", "firefox"])
        assert m.matches({"wm_class": "steam"}) is True
        assert m.matches({"wm_class": "Firefox"}) is True
        assert m.matches({"wm_class": "chromium"}) is False

    def test_titulo_ignora_caixa(self) -> None:
        """Título de janela é texto de marketing — "FICTICIO07" acontece."""
        m = MatchCriteria(window_title_regex="ficticio07")
        assert m.matches({"wm_name": "Jogo Fictício 07"}) is True
        assert m.matches({"wm_name": "FICTICIO07"}) is True
        assert m.matches({"wm_name": "Doom Eternal"}) is False

    def test_titulo_permite_exigir_caixa_exata(self) -> None:
        """Saída para quem PRECISA de caixa: o grupo local `(?-i:...)`.

        Sem esta saída, `re.IGNORECASE` no matcher seria uma decisão sem
        recurso; com ela, o default é o que serve a 99% e o caso raro
        continua expressável no próprio campo.
        """
        m = MatchCriteria(window_title_regex="(?-i:Ficticio07)")
        assert m.matches({"wm_name": "Ficticio07"}) is True
        assert m.matches({"wm_name": "FICTICIO07"}) is False

    def test_and_entre_campos_continua_valendo(self) -> None:
        m = MatchCriteria(
            window_class=["steam_app_1599660"],
            process_name=["Ficticio07.exe"],
        )
        assert m.matches({"wm_class": "STEAM_APP_1599660"}) is False
        assert (
            m.matches(
                {"wm_class": "STEAM_APP_1599660", "exe_basename": "ficticio07.exe"}
            )
            is True
        )

    def test_janela_sem_dado_nao_casa(self) -> None:
        """Ausência de evidência não é igualdade — nem com entrada vazia."""
        m = MatchCriteria(window_class=["firefox"])
        assert m.matches({}) is False
        assert m.matches({"wm_class": None}) is False
        assert MatchCriteria(process_name=[""]).matches({}) is False

    def test_dado_guardado_nao_e_corrompido(self) -> None:
        """A metade que o R-12 já tinha entregue não pode voltar atrás.

        A cura é comparar sem caixa, NÃO normalizar o que está no disco: o
        campo tem de continuar mostrando na GUI o que a usuária escreveu.
        """
        m = MatchCriteria(
            window_class=["Steam"],
            process_name=["Cyberpunk2077.exe"],
            window_title_regex="Ficticio07",
        )
        assert m.window_class == ["Steam"]
        assert m.process_name == ["Cyberpunk2077.exe"]
        assert m.window_title_regex == "Ficticio07"
        assert json.loads(m.model_dump_json())["process_name"] == [
            "Cyberpunk2077.exe"
        ]

    def test_regra_de_jogo_usa_a_mesma_comparacao(self) -> None:
        """`perfil_e_regra_de_jogo` não pode divergir do matcher.

        Se o perfil casa pelo matcher mas não é reconhecido como regra do
        jogo, volta o buraco do R-01 por outra porta (o catch-all vence a
        regra própria do jogo).
        """
        profile = Profile(
            name="madjack",
            match=MatchCriteria(window_class=["Steam_App_2111190"]),
        )
        info = {"wm_class": "steam_app_2111190"}
        assert profile.matches(info) is True
        assert perfil_e_regra_de_jogo(profile, info) is True

    def test_regra_de_jogo_com_a_janela_em_caixa_alta(self) -> None:
        """O caso SIMÉTRICO — o que a suíte nunca cobria (UNIFICA-PREDICADO-01).

        O teste acima varia a caixa do PERFIL (o que a usuária digitou). Este
        varia a caixa da JANELA, que é o lado que ninguém controla: a
        ``wm_class`` chega do X/XWayland com a grafia que o toolkit escolheu e
        MUDA ENTRE BACKENDS de detecção — é o que `_casa_sem_caixa` documenta.

        E era exatamente aqui que `perfil_e_regra_de_jogo` se contradizia: o
        prefixo era testado com `startswith("steam_app_")` (SENSÍVEL) e a linha
        seguinte comparava sem caixa. Com a janela se anunciando
        ``STEAM_APP_2111190``, o perfil do jogo CASAVA pelo matcher e não era
        reconhecido como regra do jogo — o buraco do R-01 por outra porta, com
        o catch-all voltando a mandar na janela do jogo.
        """
        profile = Profile(
            name="madjack",
            match=MatchCriteria(window_class=["steam_app_2111190"]),
        )
        for wm_class in ("STEAM_APP_2111190", "Steam_App_2111190"):
            info = {"wm_class": wm_class}
            assert profile.matches(info) is True
            assert perfil_e_regra_de_jogo(profile, info) is True

    def test_editor_simples_reconhece_o_jogo_em_qualquer_caixa(self) -> None:
        """O terceiro lugar onde a mesma divergência aparecia (UNIFICA-PREDICADO-01).

        Um perfil salvo com ``Steam_App_2111190`` CASA com o jogo — o matcher
        compara sem caixa desde o R-12. Só que o editor simples reconhecia o
        preset "steam_game" com um predicado SENSÍVEL: o perfil de jogo abria
        no editor AVANÇADO, como se não fosse perfil de jogo da Steam, e o
        campo que pede o número da loja vinha vazio. A GUI mentia sobre um
        perfil que funciona.
        """
        for wc in ("Steam_App_2111190", "STEAM_APP_2111190", " steam_app_2111190 "):
            m = MatchCriteria(window_class=[wc])
            assert detect_simple_preset(m) == "steam_game"
            assert simple_extra(m) == "2111190"


# ---------------------------------------------------------------------------
# 2. Sentinel manual
# ---------------------------------------------------------------------------


class TestSentinelManual:
    def test_nunca_casa(self) -> None:
        m = MatchManual()
        assert m.matches({}) is False
        assert (
            m.matches(
                {
                    "wm_class": "steam_app_1599660",
                    "wm_name": "Ficticio07",
                    "exe_basename": "ficticio07",
                }
            )
            is False
        )

    def test_round_trip_pelo_json(self) -> None:
        p = Profile.model_validate(
            {"name": "coop", "match": {"type": "manual"}, "priority": 45}
        )
        assert isinstance(p.match, MatchManual)
        assert p.matches({"wm_class": "qualquer"}) is False
        assert json.loads(p.model_dump_json())["match"] == {"type": "manual"}

    def test_sentinel_nao_aceita_criterio_junto(self) -> None:
        """`extra="forbid"`: "manual com um alvo" é contradição, não perfil."""
        with pytest.raises(ValidationError):
            Profile.model_validate(
                {
                    "name": "x",
                    "match": {"type": "manual", "window_class": ["firefox"]},
                }
            )

    def test_nao_e_catch_all(self) -> None:
        """Manual é o OPOSTO de catch-all, e o predicado tem de dizer isso.

        `e_catch_all` responde "o perfil chegou por acidente?" — é o que
        segura a reversão de modo em `lifecycle._perfil_tem_opiniao`. Um
        perfil escolhido na mão tem autoridade; o catch-all não.
        """
        manual = Profile(name="coop", match=MatchManual())
        assert manual.e_catch_all is False
        assert Profile(name="fallback", match=MatchAny()).e_catch_all is True
        assert Profile(name="orfao", match=MatchCriteria()).e_catch_all is True

    def test_autoswitch_nunca_o_escolhe(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Mesmo sozinho no disco e com prioridade alta, ele não entra."""
        from hefesto_dualsense4unix.profiles import manager as manager_mod

        manual = Profile(name="coop", match=MatchManual(), priority=99)
        monkeypatch.setattr(manager_mod, "load_all_profiles", lambda: [manual])
        selecionado = manager_mod.ProfileManager(controller=None).select_for_window(
            {"wm_class": "steam_app_1599660", "wm_name": "Ficticio07"}
        )
        assert selecionado is None

    def test_editor_simples_nao_inventa_alvo_para_ele(self) -> None:
        """Sem preset detectado, o perfil manual abre no editor avançado."""
        assert detect_simple_preset(MatchManual()) is None
        assert simple_extra(MatchManual()) == ""

    def test_cli_descreve_sem_estourar(self) -> None:
        """`profile list` acessava `.window_class` — o sentinel não tem."""
        from hefesto_dualsense4unix.cli.cmd_profile import _describe_match

        texto = _describe_match(Profile(name="coop", match=MatchManual()))
        assert "manual" in texto


class TestRetrocompatibilidade:
    def test_presets_de_fabrica_continuam_validos(self) -> None:
        """A união ganhou um membro; nenhum perfil de disco pode ter regredido."""
        arquivos = sorted(ASSETS_DIR.glob("*.json"))
        assert arquivos, "presets de fábrica sumiram do repositório"
        for path in arquivos:
            data = json.loads(path.read_text(encoding="utf-8"))
            profile = Profile.model_validate(data)
            assert profile.match.type in ("any", "criteria")

    def test_nenhum_preset_de_fabrica_ficou_inalcancavel(self) -> None:
        """O defeito do R-12 era um preset que NUNCA casava — e ele volta calado.

        NOTA DATADA — 26/08/2026. Aqui estava
        `test_coop_local_de_fabrica_segue_alcancavel`, que abria
        `coop_local.json` e afirmava que o preset migrado no R-12 casava por
        título. O preset foi PODADO da fábrica nesta data (a pedido dela, e
        nenhum dos podados estava ativo no disco dela), então o alvo do teste
        não existe mais.

        O que a régua guardava, porém, não era o `coop_local`: era a família
        de defeito *"preset de fábrica que o autoswitch nunca escolhe"* — a
        que passou meses no disco sem ninguém notar. Por isso ela não some
        junto com o arquivo; ela passa a valer para a fábrica INTEIRA, que é
        mais do que ela media antes.  # noqa: acentuacao — verbo medir no imperfeito, não o substantivo
        """
        arquivos = sorted(ASSETS_DIR.glob("*.json"))
        assert arquivos, "presets de fábrica sumiram do repositório"
        for path in arquivos:
            profile = Profile.model_validate(
                json.loads(path.read_text(encoding="utf-8"))
            )
            match = profile.match
            if isinstance(match, MatchAny):
                continue  # catch-all casa com tudo, por definição
            assert isinstance(match, MatchCriteria)
            assert (
                match.window_class
                or match.window_title_regex
                or match.process_name
            ), (
                f"{path.name}: `criteria` com os três campos vazios — "
                "`matches()` devolve False sem condição alguma, e o autoswitch "
                "NUNCA escolhe este preset. Foi assim que o `coop_local` de "
                "fábrica passou meses inalcançável."
            )

    def test_json_v1_sem_o_tipo_novo_nao_mudou_de_significado(self) -> None:
        """`any` e `criteria` gravados antes desta mudança leem igual."""
        any_ = Profile.model_validate({"name": "f", "match": {"type": "any"}})
        crit = Profile.model_validate(
            {
                "name": "n",
                "match": {"type": "criteria", "window_class": ["firefox"]},
            }
        )
        assert isinstance(any_.match, MatchAny)
        assert isinstance(crit.match, MatchCriteria)
        assert crit.matches({"wm_class": "firefox"}) is True
