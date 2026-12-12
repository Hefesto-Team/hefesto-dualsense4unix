from __future__ import annotations

from tests.conftest import exigir_gi_real

exigir_gi_real("test_o_perfil_do_jogo_que_nao_entrou: importa código da janela GTK")

from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.profiles.porque_nao_entrou import (
    campos_reprovados,
    frase_do_perfil_que_nao_entrou,
    perfis_que_nao_entraram,
)
from hefesto_dualsense4unix.profiles.schema import (
    MatchAny,
    MatchCriteria,
    MatchManual,
    Profile,
)

JANELA_DO_FICTICIO03: dict[str, Any] = {
    "wm_class": "steam_app_9967153",
    "wm_name": "FICTICIO03",
    "exe_basename": "wine64-preloader",
}


def _perfil(nome: str, **criterio: Any) -> Profile:
    return Profile(name=nome, match=MatchCriteria(**criterio))


def test_o_perfil_do_ficticio03_aparece_com_o_campo_que_reprovou() -> None:
    ficticio03 = _perfil(
        "Ficticio03",
        window_class=["steam_app_9967153"],
        process_name=["FICTICIO03.exe"],
    )
    achados = perfis_que_nao_entraram(JANELA_DO_FICTICIO03, [ficticio03])

    assert len(achados) == 1
    achado = achados[0]
    assert achado.nome == "Ficticio03"
    assert achado.e_regra_deste_jogo is True
    assert [r.campo for r in achado.reprovados] == ["process_name"]
    assert achado.reprovados[0].exigido == ["FICTICIO03.exe"]
    assert achado.reprovados[0].observado == "wine64-preloader"


def test_a_frase_diz_o_exigido_e_o_observado_lado_a_lado() -> None:
    achado = perfis_que_nao_entraram(
        JANELA_DO_FICTICIO03,
        [
            _perfil(
                "Ficticio03",
                window_class=["steam_app_9967153"],
                process_name=["FICTICIO03.exe"],
            )
        ],
    )[0]
    frase = frase_do_perfil_que_nao_entrou(achado)

    assert 'O seu perfil "Ficticio03" é deste jogo, mas não entrou' in frase
    assert "nome do processo" in frase, "o rótulo tem de ser o do editor"
    assert '"FICTICIO03.exe"' in frase, "o exigido"
    assert '"wine64-preloader"' in frase, "o observado"
    for proibido in ("apague", "remova", "errado", "incorreto", "Proton", "wine"):
        assert proibido.lower() not in frase.lower().replace("wine64-preloader", "")


def test_sem_o_process_name_o_perfil_entra_e_o_aviso_some() -> None:
    entra = _perfil("Ficticio03", window_class=["steam_app_9967153"])
    assert entra.matches(dict(JANELA_DO_FICTICIO03)) is True
    assert perfis_que_nao_entraram(JANELA_DO_FICTICIO03, [entra]) == []


def test_perfil_generico_que_nao_casou_nao_e_regra_deste_jogo() -> None:
    fps = _perfil("FPS", process_name=["cs2", "Cyberpunk2077.exe"])
    achados = perfis_que_nao_entraram(JANELA_DO_FICTICIO03, [fps])

    assert len(achados) == 1
    assert achados[0].e_regra_deste_jogo is False
    frase = frase_do_perfil_que_nao_entrou(achados[0])
    assert frase.startswith('O perfil "FPS" não entrou')
    assert "é deste jogo" not in frase


def test_catch_all_e_manual_ficam_de_fora() -> None:
    catch_all = Profile(name="fallback", match=MatchAny())
    so_manual = Profile(name="coop_local", match=MatchManual())
    vazio = _perfil("vazio")

    achados = perfis_que_nao_entraram(
        JANELA_DO_FICTICIO03, [catch_all, so_manual, vazio]
    )
    assert achados == []


def test_fora_de_janela_de_jogo_nada_e_regra_deste_jogo() -> None:
    janela_de_desktop = {
        "wm_class": "firefox",
        "wm_name": "Aurora",
        "exe_basename": "firefox",
    }
    ficticio03 = _perfil(
        "Ficticio03",
        window_class=["steam_app_9967153"],
        process_name=["FICTICIO03.exe"],
    )
    achados = perfis_que_nao_entraram(janela_de_desktop, [ficticio03])
    assert len(achados) == 1
    assert achados[0].e_regra_deste_jogo is False


@pytest.mark.parametrize(
    ("criterio", "campo", "rotulo"),
    [
        ({"window_class": ["steam_app_999"]}, "window_class", "classe da janela"),
        ({"window_title_regex": "ZELDA"}, "window_title_regex", "título da janela"),
        ({"process_name": ["FICTICIO03.exe"]}, "process_name", "nome do processo"),
    ],
)
def test_cada_campo_reprova_com_o_rotulo_do_editor(
    criterio: dict[str, Any], campo: str, rotulo: str
) -> None:
    reprovados = campos_reprovados(
        MatchCriteria(**criterio), dict(JANELA_DO_FICTICIO03)
    )
    assert [r.campo for r in reprovados] == [campo]
    assert reprovados[0].rotulo == rotulo


def test_campo_que_casa_nao_entra_na_lista_de_reprovados() -> None:
    match = MatchCriteria(
        window_class=["steam_app_9967153"],
        process_name=["FICTICIO03.exe"],
    )
    reprovados = campos_reprovados(match, dict(JANELA_DO_FICTICIO03))
    assert [r.campo for r in reprovados] == ["process_name"]


def test_a_caixa_do_r12_continua_valendo_no_diagnostico() -> None:
    janela = {"wm_class": "steam_app_1", "wm_name": "", "exe_basename": "Ficticio07.exe"}
    assert campos_reprovados(MatchCriteria(process_name=["ficticio07.exe"]), janela) == []


def test_sem_dado_no_campo_a_frase_diz_isso_em_vez_de_aspas_vazias() -> None:
    janela = {"wm_class": "steam_app_9967153", "wm_name": "", "exe_basename": ""}
    achado = perfis_que_nao_entraram(
        janela,
        [
            _perfil(
                "Ficticio03",
                window_class=["steam_app_9967153"],
                process_name=["FICTICIO03.exe"],
            )
        ],
    )[0]
    frase = frase_do_perfil_que_nao_entrou(achado)
    assert "não vê nome do processo nesta janela" in frase
    assert '""' not in frase


def test_varios_valores_exigidos_saem_com_ou() -> None:
    achado = perfis_que_nao_entraram(
        JANELA_DO_FICTICIO03,
        [
            _perfil(
                "Ação",
                window_class=["steam_app_9967153"],
                process_name=["NieR.exe", "Sifu.exe", "HiFiRush.exe"],
            )
        ],
    )[0]
    frase = frase_do_perfil_que_nao_entrou(achado)
    assert '"NieR.exe", "Sifu.exe" ou "HiFiRush.exe"' in frase


class _StoreDublado:
    def __init__(self, classe: str, exe: str = "wine64-preloader") -> None:
        self.window_detect_current_class = classe
        self.window_detect_current_name = ""
        self.window_detect_current_exe = exe


class _Handlers(IpcHandlersMixin):
    def __init__(self, store: Any) -> None:
        self.store = store


@pytest.fixture
def _disco(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> list[int]:
    leituras: list[int] = []
    ficticio03 = _perfil(
        "Ficticio03",
        window_class=["steam_app_9967153"],
        process_name=["FICTICIO03.exe"],
    )

    generico = _perfil("FPS", process_name=["cs2", "Cyberpunk2077.exe"])

    def _load() -> list[Profile]:
        leituras.append(1)
        return [ficticio03, generico]

    monkeypatch.setattr(
        "hefesto_dualsense4unix.profiles.loader.load_all_profiles", _load
    )
    return leituras


async def _lido(handlers: _Handlers) -> list[dict[str, str]]:
    handlers._perfil_que_nao_entrou()
    corrida = handlers._perfil_mudo_lido._corrida
    if corrida is not None:
        await corrida
    return handlers._perfil_que_nao_entrou()


async def test_o_daemon_manda_a_frase_pronta_do_perfil_deste_jogo(
    _disco: list[int],
) -> None:
    handlers = _Handlers(_StoreDublado("steam_app_9967153"))
    achados = await _lido(handlers)

    assert [a["nome"] for a in achados] == ["Ficticio03"]
    assert "FICTICIO03.exe" in achados[0]["frase"]
    assert "wine64-preloader" in achados[0]["frase"]


def test_fora_de_jogo_nao_toca_no_disco(_disco: list[int]) -> None:
    handlers = _Handlers(_StoreDublado("firefox", exe="firefox"))
    assert handlers._perfil_que_nao_entrou() == []
    assert _disco == [], "leu o disco fora de janela de jogo"


async def test_o_cache_evita_reler_o_disco_a_cada_tique(_disco: list[int]) -> None:
    handlers = _Handlers(_StoreDublado("steam_app_9967153"))
    for _ in range(10):
        await _lido(handlers)
    assert len(_disco) == 1


async def test_mudar_de_janela_invalida_o_cache(_disco: list[int]) -> None:
    store = _StoreDublado("steam_app_9967153")
    handlers = _Handlers(store)
    await _lido(handlers)
    store.window_detect_current_exe = "FICTICIO03.exe"
    achados = await _lido(handlers)

    assert len(_disco) == 2, "a mudança de executável tinha de recalcular"
    assert achados == [], "com o exe casando, o perfil entra e não há aviso"
