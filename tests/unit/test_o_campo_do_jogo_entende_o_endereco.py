"""JOGO-QUE-SE-DIZ-01 — o campo "Nome do jogo:" entende o endereço da loja."""
from __future__ import annotations

import pytest

from hefesto_dualsense4unix.profiles.simple_match import (
    MSG_STEAM_APPID_INVALIDO,
    from_simple_choice,
    normalize_appid,
)
from hefesto_dualsense4unix.profiles.schema import MatchCriteria
from hefesto_dualsense4unix.profiles.steam_app import (
    parece_endereco,
    steam_appid_de_texto,
)

APPID = 9917022

FORMAS_QUE_VIRAM_APPID: list[tuple[str, str]] = [
    (
        "endereço da loja com o nome do jogo no caminho",
        "https://store.steampowered.com/app/9917022/Ficticio14/",
    ),
    (
        "endereço da loja sem barra no fim",
        "https://store.steampowered.com/app/9917022",
    ),
    (
        "endereço colado sem esquema, com o `snr=` que a Steam gruda",
        "store.steampowered.com/app/9917022/?snr=1_7_7_230_150_1",
    ),
    ("o protocolo `steam://` dos atalhos", "steam://rungameid/9917022"),
    ("o número cru, que sempre valeu", "9917022"),
    ("a wm_class colada de um journal, que sempre valeu", "steam_app_9917022"),
    ("espaço em volta do que se colou", "  https://store.steampowered.com/app/9917022  "),
    ("a página de aviso de idade, que é a que a loja abre em jogo com classificaÃ§Ã£o etÃ¡ria",
     "https://store.steampowered.com/agecheck/app/9917022/"),
]

FORMAS_QUE_NAO_VIRAM_NADA: list[tuple[str, str]] = [
    ("link de outra loja", "https://www.gog.com/game/ficticio14"),
    ("link da Steam que não é da página do jogo (perfil)",
     "https://steamcommunity.com/id/alguem/"),
    ("link da Steam que não é da página do jogo (workshop)",
     "https://steamcommunity.com/sharedfiles/filedetails/?id=9917022"),
    ("página da loja que não é de jogo (pacote)",
     "https://store.steampowered.com/bundle/9917022/"),
    ("um \"id\" com letra não é appid", "https://store.steampowered.com/app/ficticio14/"),
    ("host que só PARECE o da loja",
     "https://store.steampowered.com.exemplo.invalido/app/9917022"),
    ("texto qualquer", "Ficticio14"),
    ("nome de programa, que é o outro significado do campo", "eldenring"),
    ("vazio", ""),
    ("só espaço", "   "),
]


class TestOQueViraNumero:
    @pytest.mark.parametrize(
        "texto", [t for _motivo, t in FORMAS_QUE_VIRAM_APPID], ids=[
            m for m, _t in FORMAS_QUE_VIRAM_APPID
        ]
    )
    def test_a_forma_vira_o_appid(self, texto: str) -> None:
        assert steam_appid_de_texto(texto) == APPID

    def test_com_barra_no_fim_e_sem_barra_dao_o_mesmo(self) -> None:
        """`/app/9917022/` e `/app/9917022` são o mesmo jogo — pedido."""
        com = steam_appid_de_texto("https://store.steampowered.com/app/9917022/")
        sem = steam_appid_de_texto("https://store.steampowered.com/app/9917022")
        assert com == sem == APPID

    def test_o_snr_nao_entra_no_numero(self) -> None:
        """O `?snr=1_7_7_230_150_1` tem dígitos e NENHUM deles é do appid."""
        assert (
            steam_appid_de_texto(
                "store.steampowered.com/app/9917022/?snr=1_7_7_230_150_1"
            )
            == APPID
        )


class TestOQueNaoViraNumero:
    @pytest.mark.parametrize(
        "texto", [t for _motivo, t in FORMAS_QUE_NAO_VIRAM_NADA], ids=[
            m for m, _t in FORMAS_QUE_NAO_VIRAM_NADA
        ]
    )
    def test_a_forma_nao_vira_appid_nenhum(self, texto: str) -> None:
        assert steam_appid_de_texto(texto) is None


class TestOCaminhoDoSalvar:
    """A janela pode nem ter reescrito o campo — o Salvar tem de aceitar igual."""

    def test_normalize_appid_aceita_o_endereco(self) -> None:
        assert normalize_appid(
            "https://store.steampowered.com/app/9917022/Ficticio14/"
        ) == "9917022"

    def test_from_simple_choice_grava_a_regra_do_jogo_a_partir_do_endereco(self) -> None:
        regra = from_simple_choice(
            choice="steam_game",
            custom_name="store.steampowered.com/app/9917022/?snr=1_7_7_230_150_1",
        )
        assert isinstance(regra, MatchCriteria)
        assert regra.window_class == ["steam_app_9917022"]

    def test_endereco_de_outra_loja_e_recusado_com_frase_de_gente(self) -> None:
        with pytest.raises(ValueError) as erro:
            from_simple_choice(
                choice="steam_game",
                custom_name="https://www.gog.com/game/ficticio14",
            )
        assert str(erro.value) == MSG_STEAM_APPID_INVALIDO


class TestQuandoAJanelaReclama:
    """`parece_endereco` é o gatilho da frase "não reconheci" — e é estreito."""

    @pytest.mark.parametrize(
        "colado",
        [
            "https://www.gog.com/game/ficticio14",
            "https://steamcommunity.com/id/alguem/",
            "store.steampowered.com/bundle/9917022/",
        ],
    )
    def test_endereco_colado_merece_a_frase(self, colado: str) -> None:
        assert parece_endereco(colado)

    @pytest.mark.parametrize("digitando", ["S", "Sea", "Sea of St", "eldenring", ""])
    def test_nome_sendo_digitado_nao_merece_alerta_nenhum(self, digitando: str) -> None:
        """Alerta piscando a cada tecla é pior que silêncio."""
        assert not parece_endereco(digitando)
