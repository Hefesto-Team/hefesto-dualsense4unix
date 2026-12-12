from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from hefesto_dualsense4unix.daemon import launch_env
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.integrations import ponte_escada, ponte_tentativa
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.manager import ligar_o_freestyle
from hefesto_dualsense4unix.profiles.schema import (
    MatchAny,
    MatchCriteria,
    PonteConfirmada,
    Profile,
    ProfileModeConfig,
)
from hefesto_dualsense4unix.profiles.slug import slugify
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import nomes_gravados
from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

APPID = 9924691
JANELA = f"steam_app_{APPID}"
JOGO = "Jogo da Régua do Carimbo"
FREESTYLE = loader.NOME_DO_PADRAO
CARIMBO_DE_ANTES = "2026-10-01T19:00:00-03:00"


@pytest.fixture
def jogo_vivo(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    borda: dict[str, object] = {"appid": APPID, "allowlist": set()}
    monkeypatch.setattr(
        launch_env, "launch_session_appid", lambda **_kw: borda["appid"]
    )
    monkeypatch.setattr(launch_env, "_jogo_na_autoridade", lambda _d: True)
    monkeypatch.setattr(
        launch_env, "steam_input_appids", lambda *_a, **_kw: set(borda["allowlist"])  # type: ignore[call-overload]
    )
    return borda


def _daemon() -> Daemon:
    return Daemon(controller=FakeController(transport="bt"), config=DaemonConfig())


def _perfil_do_jogo_carimbado_por_silencio() -> None:
    loader.save_profile(
        Profile(
            name=JOGO,
            match=MatchCriteria(window_class=[JANELA]),
            mode=ProfileModeConfig(kind="gamepad", caminho="dualsense"),
            ponte=PonteConfirmada(
                kind="gamepad",
                gamepad_flavor="dualsense",
                confirmada_por="silencio",
                confirmada_em=CARIMBO_DE_ANTES,
            ),
        ),
        origem="régua",
    )


def _arquivo(nome: str) -> Path:
    return profiles_dir() / f"{slugify(nome)}.json"


def _sha(nome: str) -> str:
    return hashlib.sha256(_arquivo(nome).read_bytes()).hexdigest()


def _versoes(nome: str) -> int:
    return len(loader.listar_historico(nome))


def _no_disco(nome: str) -> Profile:
    return loader.load_profile(nome)


def _divergencia(nome: str) -> tuple[str, str, str] | None:
    perfil = _no_disco(nome)
    return ponte_escada.divergencia_com_o_carimbo(
        perfil, ponte_escada.ponte_do_carimbo(perfil.ponte), na_allowlist=False
    )


def _escolher_xbox(d: Daemon, *, porta: str = "ipc") -> str | None:
    return d.gravar_o_modo_escolhido("gamepad", caminho="xbox", porta=porta)  # type: ignore[arg-type]


def test_a_escolha_carimba(jogo_vivo: dict[str, object]) -> None:
    _perfil_do_jogo_carimbado_por_silencio()
    d = _daemon()
    d.store.set_active_profile(JOGO)

    assert _escolher_xbox(d) == JOGO

    perfil = _no_disco(JOGO)
    assert perfil.mode is not None and perfil.mode.caminho == "xbox"
    assert perfil.ponte is not None
    par = (perfil.ponte.gamepad_flavor, perfil.ponte.confirmada_por)
    assert par == ("xbox", "escolha_do_usuario"), (
        f"a escolha de quem usa trocou o modo e o carimbo seguiu {par!r}: o aviso das 19h17")
    assert perfil.ponte.kind == "gamepad" and perfil.ponte.steam_input is False
    assert _divergencia(JOGO) is None, f"o perfil diverge do carimbo: {_divergencia(JOGO)}"


def test_o_steam_input_vivo_vai_no_carimbo(jogo_vivo: dict[str, object]) -> None:
    jogo_vivo["allowlist"] = {APPID}
    _perfil_do_jogo_carimbado_por_silencio()
    d = _daemon()
    d.store.set_active_profile(JOGO)

    _escolher_xbox(d)

    perfil = _no_disco(JOGO)
    assert perfil.ponte is not None and perfil.ponte.steam_input is True
    assert ponte_escada.divergencia_com_o_carimbo(
        perfil, ponte_escada.ponte_do_carimbo(perfil.ponte), na_allowlist=True
    ) is None


def test_fora_de_jogo_sem_carimbo(jogo_vivo: dict[str, object]) -> None:
    _perfil_do_jogo_carimbado_por_silencio()
    loader.save_profile(
        Profile(
            name=FREESTYLE,
            match=MatchAny(),
            mode=ProfileModeConfig(kind="gamepad", caminho="dualsense"),
        ),
        origem="régua",
    )
    d = _daemon()
    ligar_o_freestyle(d.store, True)
    d.store.set_active_profile(FREESTYLE)
    do_jogo_antes = _sha(JOGO)

    assert _escolher_xbox(d) == FREESTYLE

    assert _sha(JOGO) == do_jogo_antes, "a escolha no Freestyle mexeu no perfil do jogo"
    freestyle = _no_disco(FREESTYLE)
    assert freestyle.mode is not None and freestyle.mode.caminho == "xbox"
    assert freestyle.ponte is None, "o Freestyle ganhou um carimbo de jogo"

    ligar_o_freestyle(d.store, False)
    d.store.set_active_profile(JOGO)
    jogo_vivo["appid"] = None
    _escolher_xbox(d)
    perfil = _no_disco(JOGO)
    assert perfil.mode is not None and perfil.mode.caminho == "xbox"
    assert perfil.ponte is not None and perfil.ponte.confirmada_por == "silencio", (
        "sem jogo vivo a escolha carimbou o perfil do jogo")


def test_uma_gravacao(jogo_vivo: dict[str, object]) -> None:
    _perfil_do_jogo_carimbado_por_silencio()
    d = _daemon()
    d.store.set_active_profile(JOGO)
    versoes = _versoes(JOGO)

    _escolher_xbox(d)
    assert _versoes(JOGO) == versoes + 1, (
        f"uma escolha deixou {_versoes(JOGO) - versoes} versões no `.historico`")

    _escolher_xbox(d)
    assert _versoes(JOGO) == versoes + 1, "a escolha repetida gravou de novo"


def test_a_escolha_repetida_conserta_o_carimbo_divergente(
    jogo_vivo: dict[str, object],
) -> None:
    _perfil_do_jogo_carimbado_por_silencio()
    perfil = _no_disco(JOGO)
    loader.save_profile(
        perfil.model_copy(
            update={"mode": ProfileModeConfig(kind="gamepad", caminho="xbox")}
        ),
        origem="régua",
    )
    assert _divergencia(JOGO) == ("caminho", "xbox", "dualsense"), "premissa"
    d = _daemon()
    d.store.set_active_profile(JOGO)

    _escolher_xbox(d)

    assert _divergencia(JOGO) is None
    assert _no_disco(JOGO).ponte.confirmada_por == "escolha_do_usuario"  # type: ignore[union-attr]


def test_o_controle_tambem(jogo_vivo: dict[str, object]) -> None:
    _perfil_do_jogo_carimbado_por_silencio()
    d = _daemon()
    d.store.set_active_profile(JOGO)

    _escolher_xbox(d, porta="controle")

    perfil = _no_disco(JOGO)
    assert perfil.ponte is not None
    assert (perfil.ponte.gamepad_flavor, perfil.ponte.confirmada_por) == (
        "xbox", "escolha_do_usuario")


def test_todo_modo_leva_o_kind(jogo_vivo: dict[str, object]) -> None:
    _perfil_do_jogo_carimbado_por_silencio()
    d = _daemon()
    d.store.set_active_profile(JOGO)

    d.gravar_o_modo_escolhido("desktop", porta="ipc")

    perfil = _no_disco(JOGO)
    assert perfil.ponte is not None
    assert (perfil.ponte.kind, perfil.ponte.gamepad_flavor, perfil.ponte.confirmada_por) == (
        "desktop", None, "escolha_do_usuario")
    assert _divergencia(JOGO) is None


@pytest.mark.parametrize("gestos", [0, 1], ids=["silencio", "gesto"])
def test_a_escada_nao_desfaz_a_escolha(
    jogo_vivo: dict[str, object], gestos: int
) -> None:
    _perfil_do_jogo_carimbado_por_silencio()
    d = _daemon()
    d.store.set_active_profile(JOGO)
    _escolher_xbox(d, porta="controle")
    versoes = _versoes(JOGO)
    ponte_tentativa._guardar_o_gesto(
        d,
        ponte_tentativa.GestoDoUsuario(
            appid=APPID,
            ponte=ponte_escada.Ponte(ponte_escada.KIND_GAMEPAD, "xbox"),
            ultimo_gesto=0.0,
            gestos=gestos,
        ),
    )

    launch_env.tique_da_escada(d, agora=ponte_escada.SILENCIO_CONFIRMA_SEC + 1.0)

    assert ponte_tentativa.gesto_em_curso(d) is None, "premissa: o tique colheu o gesto"
    perfil = _no_disco(JOGO)
    assert perfil.ponte is not None
    assert (perfil.ponte.gamepad_flavor, perfil.ponte.confirmada_por) == (
        "xbox", "escolha_do_usuario"), (
        f"a escada regravou a escolha de quem usa como {perfil.ponte.confirmada_por!r}")
    assert _versoes(JOGO) == versoes, "a escada gravou uma versão sem nada a mudar"


def test_a_escada_ainda_carimba_onde_a_escolha_nao_carimbou(
    jogo_vivo: dict[str, object],
) -> None:
    _perfil_do_jogo_carimbado_por_silencio()
    d = _daemon()
    ponte_tentativa._guardar_o_gesto(
        d,
        ponte_tentativa.GestoDoUsuario(
            appid=APPID,
            ponte=ponte_escada.Ponte(ponte_escada.KIND_GAMEPAD, "xbox"),
            ultimo_gesto=0.0,
            gestos=1,
        ),
    )

    launch_env.tique_da_escada(d, agora=ponte_escada.SILENCIO_CONFIRMA_SEC + 1.0)

    perfil = _no_disco(JOGO)
    assert perfil.ponte is not None
    assert (perfil.ponte.gamepad_flavor, perfil.ponte.confirmada_por) == ("xbox", "gesto")


def test_o_carimbo_gravado_com_o_nome_antigo_se_le_e_se_regrava() -> None:
    _perfil_do_jogo_carimbado_por_silencio()
    arquivo = _arquivo(JOGO)
    gravado = json.loads(arquivo.read_text(encoding="utf-8"))
    gravado["ponte"]["confirmada_por"] = nomes_gravados.CARIMBO_DA_ESCOLHA_ANTIGO
    arquivo.write_text(json.dumps(gravado, ensure_ascii=False), encoding="utf-8")

    assert _no_disco(JOGO).ponte.confirmada_por == "escolha_do_usuario"  # type: ignore[union-attr]
    assert loader.o_carimbo_da_escolha_ganha_o_nome_novo() == [arquivo.name]

    no_disco = arquivo.read_text(encoding="utf-8")
    assert nomes_gravados.CARIMBO_DA_ESCOLHA_ANTIGO not in no_disco
    ponte = json.loads(no_disco)["ponte"]
    assert ponte == {**gravado["ponte"], "confirmada_por": "escolha_do_usuario"}
    assert ponte["confirmada_em"] == CARIMBO_DE_ANTES
    assert loader.o_carimbo_da_escolha_ganha_o_nome_novo() == []


def test_a_primeira_carga_dos_perfis_regrava_o_carimbo_antigo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _perfil_do_jogo_carimbado_por_silencio()
    arquivo = _arquivo(JOGO)
    gravado = json.loads(arquivo.read_text(encoding="utf-8"))
    gravado["ponte"]["confirmada_por"] = nomes_gravados.CARIMBO_DA_ESCOLHA_ANTIGO
    arquivo.write_text(json.dumps(gravado, ensure_ascii=False), encoding="utf-8")
    monkeypatch.delenv(loader.SEED_SKIP_ENV_VAR, raising=False)
    monkeypatch.setattr(loader, "_seed_attempted", False)
    monkeypatch.setattr(loader, "seed_default_presets", lambda *_a, **_kw: [])
    monkeypatch.setattr(loader, "_talvez_semear_jogos", lambda: None)

    loader._maybe_seed_presets()

    no_disco = json.loads(arquivo.read_text(encoding="utf-8"))
    assert no_disco["ponte"]["confirmada_por"] == "escolha_do_usuario"
