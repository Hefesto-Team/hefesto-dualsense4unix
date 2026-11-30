"""O «Levar ao perfil» acha o perfil do jogo pelo dono e reaplica (30/11/2026).

A sprint O-LEVAR-AO-PERFIL-ACHA-O-PERFIL-DO-JOGO-PELO-DONO-E-REAPLICA-01. A troca de botões da
Steam vai ao perfil que ``perfil_do_appid`` elege (a ponte na frente, o que vale no empate, com o
serviço respondendo ou calado), e o gesto reaplica o perfil gravado quando ele é o ativo.

MORDIDAS: a regra do primeiro da lista reprova a ponte e o empate; o ``incumbente`` tirado do gesto
reprova o empate pelo gesto; a leitura crua do estado reprova o do serviço calado; tirar o
``perfil.reaplicar`` reprova a ordem das chamadas.
"""
from __future__ import annotations

import pathlib
import sys
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import layout_de_outro_programa as lop
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.schema import Profile
from hefesto_dualsense4unix.profiles.slug import slugify
from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

INTERFACE = pathlib.Path(__file__).resolve().parents[2] / "src/hefesto_dualsense4unix/interface"
APPID = "4242"
A_POR_B = {"cross": "circle", "circle": "cross"}


def _layout() -> Any:
    return lop.LayoutDeFora(lop.ORIGEM_STEAM, remapeamento=dict(A_POR_B))


def _do_jogo(nome: str, classes: list[str] | None = None, ponte: bool = False) -> Profile:
    dados: dict[str, Any] = {
        "name": nome, "version": 1, "priority": 10,
        "match": {"type": "criteria", "window_class": classes or [f"steam_app_{APPID}"]}}
    if ponte:
        dados["ponte"] = {"kind": "native"}
    return Profile.model_validate(dados)


def _bytes(nome: str) -> bytes:
    return (profiles_dir() / f"{slugify(nome)}.json").read_bytes()


class TestOPerfilDoJogoVemDoDono:
    def test_com_dois_perfis_o_da_ponte_confirmada_recebe_e_o_outro_fica_como_estava(self) -> None:
        loader.save_profile(_do_jogo("zz_a"), origem="régua")
        loader.save_profile(_do_jogo("zz_b", ponte=True), origem="régua")
        antes = _bytes("zz_a")
        assert lop.levar_ao_perfil_do_jogo(APPID, _layout(), "Jogo Um") == "zz_b"
        assert loader.load_profile("zz_b").remapeamento == A_POR_B
        assert _bytes("zz_a") == antes
        assert loader.load_profile("zz_a").remapeamento in (None, {})

    def test_perfil_de_dois_appids_acha_o_jogo_da_segunda_posicao_e_nao_cria_outro(self) -> None:
        loader.save_profile(_do_jogo("zz_dois", ["steam_app_1", f"steam_app_{APPID}"]),
                            origem="régua")
        antes = sorted(p.name for p in loader.load_all_profiles())
        assert lop.levar_ao_perfil_do_jogo(APPID, _layout(), "Jogo Um") == "zz_dois"
        assert sorted(p.name for p in loader.load_all_profiles()) == antes
        assert loader.load_profile("zz_dois").remapeamento == A_POR_B

    def test_o_appid_em_qualquer_forma_acha_o_mesmo_perfil(self) -> None:
        loader.save_profile(_do_jogo("zz_um", [f"steam_app_{APPID}"]), origem="régua")
        assert lop.levar_ao_perfil_do_jogo(f"steam_app_{APPID}", _layout()) == "zz_um"

    @pytest.mark.parametrize(("incumbente", "esperado"), [
        ("zz_a", "zz_a"), ("zz_b", "zz_b"), (None, "zz_a")])
    def test_no_empate_sem_ponte_vale_o_incumbente_e_sem_ele_o_primeiro_do_arquivo(
            self, incumbente: str | None, esperado: str) -> None:
        loader.save_profile(_do_jogo("zz_a"), origem="régua")
        loader.save_profile(_do_jogo("zz_b"), origem="régua")
        assert lop.levar_ao_perfil_do_jogo(APPID, _layout(), "", incumbente) == esperado
        outro = "zz_b" if esperado == "zz_a" else "zz_a"
        assert loader.load_profile(esperado).remapeamento == A_POR_B
        assert loader.load_profile(outro).remapeamento in (None, {})

    def test_sem_perfil_para_o_jogo_nasce_um_que_casa_so_com_ele(self) -> None:
        nome = lop.levar_ao_perfil_do_jogo("777", _layout(), "Jogo Novo")
        perfil = loader.load_profile(nome)
        assert perfil.match.window_class == ["steam_app_777"]  # type: ignore[union-attr]
        assert perfil.remapeamento == A_POR_B


@pytest.fixture
def janela(monkeypatch: pytest.MonkeyPatch) -> Any:
    sys.path.insert(0, str(INTERFACE))
    import pacotes
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07

    monkeypatch.setattr(a07.VIGIA, "_disparar", lambda: None)
    monkeypatch.setattr(a07, "_montar_os_impedimentos", lambda *_a, **_k: None)
    monkeypatch.setattr(a07, "_montar_a_conf", lambda *_a, **_k: None)
    monkeypatch.setattr(a07, "_a_pintura_agora", lambda ctx: {"blocos": {}})
    a07._MEXIDA.limpar()
    chamadas: list[tuple[str, ...]] = []
    ponte = SimpleNamespace(
        profile_reaplicar=lambda nome, **_k: chamadas.append(("profile_reaplicar", nome)),
        chamar=lambda metodo, *_a, **_k: chamadas.append(("chamar", metodo)))

    def contexto(ativo: str | None) -> Any:
        estado = {"active_profile": ativo} if ativo else {}
        return pacotes.Contexto(state=estado, mesa=[], conectados=[], estados={})

    def levar() -> None:
        a07._MEXIDA.layouts[APPID] = ("Jogo Um", _layout())

    yield SimpleNamespace(a07=a07, ponte=ponte, chamadas=chamadas, contexto=contexto, levar=levar)
    a07._MEXIDA.limpar()


def _gesto(janela: Any, ativo: str | None) -> None:
    janela.levar()
    janela.a07.layout_da_steam_no_perfil(
        janela.contexto(ativo), {"v": f"entrada:{APPID}"}, janela.ponte)


class TestOGestoReaplicaOPerfilQueGravou:
    def test_o_perfil_do_jogo_ativo_e_reaplicado_e_depois_o_lancamento_e_avisado(
            self, janela: Any) -> None:
        loader.save_profile(_do_jogo("Jogo Um"), origem="régua")
        _gesto(janela, "Jogo Um")
        assert loader.load_profile("Jogo Um").remapeamento == A_POR_B
        assert janela.chamadas == [("profile_reaplicar", "Jogo Um"),
                                   ("chamar", "launch_env.refresh")]

    def test_com_outro_perfil_ativo_so_o_lancamento_e_avisado(self, janela: Any) -> None:
        loader.save_profile(_do_jogo("Jogo Um"), origem="régua")
        loader.save_profile(
            Profile.model_validate({"name": "Outro", "version": 1, "match": {"type": "any"}}),
            origem="régua")
        _gesto(janela, "Outro")
        assert loader.load_profile("Jogo Um").remapeamento == A_POR_B
        assert janela.chamadas == [("chamar", "launch_env.refresh")]

    def test_o_perfil_que_nasce_agora_nao_e_o_ativo_e_so_o_lancamento_e_avisado(
            self, janela: Any) -> None:
        _gesto(janela, None)
        assert loader.load_profile("Jogo Um").remapeamento == A_POR_B
        assert janela.chamadas == [("chamar", "launch_env.refresh")]

    def test_com_o_servico_calado_o_empate_grava_e_reaplica_a_escolha_do_disco(
            self, janela: Any) -> None:
        from hefesto_dualsense4unix.utils.session import gravar_a_escolha

        loader.save_profile(_do_jogo("zz_a"), origem="régua")
        loader.save_profile(_do_jogo("zz_b"), origem="régua")
        gravar_a_escolha("zz_b")
        _gesto(janela, None)
        assert loader.load_profile("zz_b").remapeamento == A_POR_B
        assert loader.load_profile("zz_a").remapeamento in (None, {})
        assert janela.chamadas == [("profile_reaplicar", "zz_b"),
                                   ("chamar", "launch_env.refresh")]

    @pytest.mark.parametrize("ativo", ["zz_a", "zz_b"])
    def test_no_empate_o_gesto_grava_no_perfil_que_esta_valendo_e_o_reaplica(
            self, janela: Any, ativo: str) -> None:
        loader.save_profile(_do_jogo("zz_a"), origem="régua")
        loader.save_profile(_do_jogo("zz_b"), origem="régua")
        _gesto(janela, ativo)
        outro = "zz_b" if ativo == "zz_a" else "zz_a"
        assert loader.load_profile(ativo).remapeamento == A_POR_B
        assert loader.load_profile(outro).remapeamento in (None, {})
        assert janela.chamadas == [("profile_reaplicar", ativo),
                                   ("chamar", "launch_env.refresh")]

    def test_a_ponte_do_pacote_declara_o_reaplicar(self, janela: Any) -> None:
        assert "profile_reaplicar" in janela.a07.PONTE
