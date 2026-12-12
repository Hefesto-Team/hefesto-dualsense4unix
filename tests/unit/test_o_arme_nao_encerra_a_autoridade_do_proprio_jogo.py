from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
import structlog.testing

from hefesto_dualsense4unix.core.controller import Transport
from hefesto_dualsense4unix.daemon import launch_env as le
from hefesto_dualsense4unix.daemon import lifecycle as lc
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems.game_signal import (
    DECISAO_ARME_DO_PROPRIO_JOGO,
    GameSignal,
    appid_da_autoridade,
    classify,
    o_arme_do_proprio_jogo,
)
from tests.unit.apoio_o_jogo_seguinte_veste_a_propria_roupa import (  # noqa: F401
    COMUM,
    EDGE,
    EPOCH_A,
    EPOCH_B,
    JOGO_A,
    JOGO_B,
    _arme,
    _hermetico,
    _linhas,
    _Mesa,
    _perfil,
    _processo,
    _Relogio,
    _roupa_do_jogo_novo,
)

DECISAO = "D-2310-O-ARME-NAO-ENCERRA-A-AUTORIDADE-DO-PROPRIO-JOGO"
assert DECISAO == DECISAO_ARME_DO_PROPRIO_JOGO


def _o_tique_ve_o_jogo(mesa: _Mesa, tmp_path: Path, appid: int, *, por: str) -> None:
    if por == "o_processo":
        _processo(tmp_path, 5151, appid)
        mesa.varredura = {"appid_de_jogo_vivo": appid}
    else:
        mesa.varredura = {
            "marker": (appid, EPOCH_B), "marker_pid": 4242, "marker_pid_alive": True,
            "now": float(EPOCH_B) + 1,
        }
    assert mesa.tique() == "game", "premissa: o tique pôs o jogo na autoridade"


@pytest.mark.parametrize("por", ["o_processo", "o_marcador"])
def test_o_arme_do_jogo_que_o_tique_ja_viu_mantem_a_autoridade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, por: str,
) -> None:
    _roupa_do_jogo_novo(monkeypatch, EDGE)
    mesa = _Mesa(monkeypatch, "bt", 0)
    _o_tique_ve_o_jogo(mesa, tmp_path, JOGO_A, por=por)
    mesa.lancar(tmp_path, JOGO_A, EPOCH_B)

    with structlog.testing.capture_logs() as diario:
        resultado = _arme(mesa, tmp_path)

    assert resultado is not None and resultado["appid"] == JOGO_A
    assert _linhas(diario, "game_signal_transition") == []
    assert _linhas(diario, "launch_arm_autoridade_mantida_mesmo_jogo") != []
    assert mesa.d.display_authority == "game"


@pytest.mark.parametrize("transporte", ["usb", "bt"])
def test_o_arme_do_proprio_jogo_veste_a_roupa_com_a_autoridade_dele(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, transporte: Transport,
) -> None:
    _roupa_do_jogo_novo(monkeypatch, COMUM)
    mesa = _Mesa(monkeypatch, transporte, 0)
    assert mesa.roupas() == {"p1": EDGE}, "premissa: o pad de antes é o Edge"
    _o_tique_ve_o_jogo(mesa, tmp_path, JOGO_A, por="o_marcador")
    mesa.lancar(tmp_path, JOGO_A, EPOCH_B)

    with structlog.testing.capture_logs() as diario:
        _arme(mesa, tmp_path)

    assert mesa.roupas() == {"p1": COMUM}, mesa.roupas()
    assert mesa.d.roupa_do_pad == COMUM
    assert _linhas(diario, "vpad_recriacao_bloqueada_por_jogo") == []
    passagem = _linhas(diario, "pad_recriado_com_o_jogo_aberto")
    assert passagem and passagem[0]["decisao"] == DECISAO, passagem
    assert _linhas(diario, "game_signal_transition") == []
    assert mesa.d.display_authority == "game"
    assert mesa.d._pad_travado_pelo_lancamento == (JOGO_A, EPOCH_B), "a trava nasce depois"


@pytest.mark.parametrize("transporte", ["usb", "bt"])
def test_o_caminho_do_perfil_do_proprio_jogo_nao_e_adiado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, transporte: Transport,
) -> None:
    _roupa_do_jogo_novo(monkeypatch, EDGE)
    perfil = _perfil(JOGO_A, flavor="xbox", caminho="xbox")
    monkeypatch.setattr(le, "_steam_profiles", lambda _d: [(JOGO_A, perfil)])
    mesa = _Mesa(monkeypatch, transporte, 0)
    _o_tique_ve_o_jogo(mesa, tmp_path, JOGO_A, por="o_marcador")
    mesa.lancar(tmp_path, JOGO_A, EPOCH_B)
    assert mesa.d._gamepad_device.flavor == "dualsense"

    with structlog.testing.capture_logs() as diario:
        resultado = _arme(mesa, tmp_path)

    assert resultado is not None and resultado["appid"] == JOGO_A
    assert _linhas(diario, "profile_mode_mascara_adiada_jogo_aberto") == []
    assert _linhas(diario, "game_signal_transition") == []
    assert mesa.d._gamepad_device.flavor == "xbox", "o caminho Xbox do perfil não foi vestido"


@pytest.mark.parametrize("transporte", ["usb", "bt"])
@pytest.mark.parametrize("secundarios", [1, 2, 3], ids=["2j", "3j", "4j"])
def test_o_arme_do_proprio_jogo_veste_a_roupa_nos_quatro_controles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, transporte: Transport, secundarios: int,
) -> None:
    _roupa_do_jogo_novo(monkeypatch, COMUM)
    mesa = _Mesa(monkeypatch, transporte, secundarios)
    _o_tique_ve_o_jogo(mesa, tmp_path, JOGO_A, por="o_marcador")
    mesa.lancar(tmp_path, JOGO_A, EPOCH_B)

    _arme(mesa, tmp_path)

    assert len(mesa.roupas()) == 1 + secundarios
    assert set(mesa.roupas().values()) == {COMUM}, mesa.roupas()


def test_o_arme_de_outro_jogo_segue_encerrando(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _roupa_do_jogo_novo(monkeypatch, EDGE)
    mesa = _Mesa(monkeypatch, "usb", 0)
    mesa.abrir_o_jogo(JOGO_A, EPOCH_A, COMUM)
    assert appid_da_autoridade(mesa.d) == JOGO_A, "premissa: a autoridade sabe de quem é"
    mesa.fechar_o_jogo(10.0)
    mesa.lancar(tmp_path, JOGO_B, EPOCH_B)

    with structlog.testing.capture_logs() as diario:
        _arme(mesa, tmp_path)

    assert [
        (x["de"], x["para"], x["evidencia"]) for x in _linhas(diario, "game_signal_transition")
    ] == [("game", "daemon", "daemon_outro_lancamento")]
    assert mesa.roupas() == {"p1": EDGE}


@pytest.mark.parametrize("a_autoridade_e_do", ["jogo_a", "jogo_b"])
def test_a_autoridade_de_outro_jogo_vivo_segue_recusando_a_roupa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, a_autoridade_e_do: str,
) -> None:
    _roupa_do_jogo_novo(monkeypatch, EDGE)
    mesa = _Mesa(monkeypatch, "usb", 0)
    mesa.abrir_o_jogo(JOGO_A, EPOCH_A, COMUM)
    _processo(tmp_path, 3131, JOGO_A)
    mesa.varredura = {"appid_de_jogo_vivo": JOGO_A if a_autoridade_e_do == "jogo_a" else JOGO_B}
    assert mesa.tique() == "game"
    mesa.lancar(tmp_path, JOGO_B, EPOCH_B)

    with structlog.testing.capture_logs() as diario:
        _arme(mesa, tmp_path)

    assert mesa.d.display_authority == "game"
    assert _linhas(diario, "game_signal_transition") == []
    assert _linhas(diario, "pad_recriado_com_o_jogo_aberto") == []
    assert mesa.d.roupa_do_pad == EDGE, "o pedido fica pendente"
    assert mesa.roupas() == {"p1": COMUM}, "o pad do jogo vivo não é recriado"


def test_a_passagem_vale_so_para_o_appid_da_autoridade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _Mesa(monkeypatch, "usb", 0)
    mesa.abrir_o_jogo(JOGO_A, EPOCH_A, COMUM)
    mesa.d._pad_travado_pelo_lancamento = None

    def juiz() -> bool:
        return bool(
            gp._recriacao_bloqueada_por_jogo(mesa.d, origin="profile", motivo="regua")
        )

    assert juiz() is True, "premissa: sem o arme, a autoridade de A recusa"
    with o_arme_do_proprio_jogo(JOGO_B):
        assert juiz() is True
    with o_arme_do_proprio_jogo(JOGO_A):
        assert juiz() is False
    assert juiz() is True, "a passagem acaba com o arme"
    with o_arme_do_proprio_jogo(None):
        assert juiz() is True


def test_a_soltura_do_pad_nao_ganha_a_passagem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _roupa_do_jogo_novo(monkeypatch, COMUM)
    mesa = _Mesa(monkeypatch, "usb", 0)
    _o_tique_ve_o_jogo(mesa, tmp_path, JOGO_A, por="o_marcador")
    mesa.lancar(tmp_path, JOGO_A, EPOCH_B)
    _arme(mesa, tmp_path)
    assert mesa.roupas() == {"p1": COMUM}

    lc._soltar_o_pad_do_lancamento(mesa.d, "regua")

    assert mesa.roupas() == {"p1": COMUM}, "o Edge só volta quando a autoridade sai de game"


def test_a_casca_guarda_o_appid_da_evidencia() -> None:
    relogio = _Relogio()
    sinal = GameSignal(time_fn=relogio)
    assert sinal.appid is None
    sinal.evaluate("game", session_open=True, appid=JOGO_A)
    assert sinal.appid == JOGO_A
    sinal.evaluate("game", session_open=True, appid=None)
    assert sinal.appid == JOGO_A, "a evidência só de janela não apaga o appid"
    sinal.evaluate("game", session_open=True, appid=JOGO_B)
    assert sinal.appid == JOGO_B, "outro appid com a autoridade em game atualiza"
    sinal.evaluate("daemon", session_open=True)
    assert sinal.authority == "game" and sinal.appid == JOGO_B, "a histerese segura o jogo"
    assert sinal.encerrar("regua") is True
    assert sinal.appid is None
    sinal.evaluate("game", session_open=True, appid=None)
    assert sinal.appid is None, "a volta a game só por janela não traz o appid de antes"
    sinal.evaluate("game", session_open=True, appid=JOGO_A)
    sinal.mark_degraded("regua")
    assert sinal.appid is None


def test_o_tique_do_daemon_passa_o_appid_da_evidencia_a_casca(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _Mesa(monkeypatch, "usb", 0)
    mesa.varredura = {"appid_de_jogo_vivo": JOGO_A}
    leitura = mesa._ler()

    async def _varredura(_funcao: Any) -> dict[str, Any]:
        return leitura

    monkeypatch.setattr(mesa.d, "_run_blocking", _varredura)
    asyncio.run(mesa.d._sync_game_signal())

    assert mesa.d.display_authority == "game"
    assert appid_da_autoridade(mesa.d) == JOGO_A == lc._o_appid_da_evidencia(leitura)
    assert classify(**leitura) == "game"

    mesa.varredura = {}
    leitura = mesa._ler()
    asyncio.run(mesa.d._sync_game_signal())
    assert appid_da_autoridade(mesa.d) == JOGO_A, "a histerese segura o jogo e o appid"


def test_o_daemon_sem_o_sinal_nao_tem_autoridade_de_ninguem() -> None:
    from types import SimpleNamespace

    assert appid_da_autoridade(SimpleNamespace(_game_signal=None)) is None
    assert appid_da_autoridade(SimpleNamespace()) is None


def test_a_tarefa_nascida_no_arme_nao_herda_a_passagem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import contextvars

    _roupa_do_jogo_novo(monkeypatch, COMUM)
    mesa = _Mesa(monkeypatch, "usb", 0)
    _o_tique_ve_o_jogo(mesa, tmp_path, JOGO_A, por="o_marcador")
    mesa.lancar(tmp_path, JOGO_A, EPOCH_B)
    contextos: list[contextvars.Context] = []
    original = gp.vestir_a_roupa

    def _vestir(daemon: Any, roupa: object) -> list[str]:
        contextos.append(contextvars.copy_context())
        vestem: list[str] = original(daemon, roupa)
        return vestem

    monkeypatch.setattr(gp, "vestir_a_roupa", _vestir)
    _arme(mesa, tmp_path)
    assert contextos and mesa.roupas() == {"p1": COMUM}, "premissa: o arme vestiu a roupa"

    bloqueada = contextos[0].run(
        gp._recriacao_bloqueada_por_jogo, mesa.d, origin="profile", motivo="regua"
    )

    assert bloqueada is True
