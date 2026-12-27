from __future__ import annotations

import asyncio
import json
import os
import re
import runpy
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.subsystems import padroes_de_vibracao as padroes
from hefesto_dualsense4unix.interface import aba05, pacotes, tokens_do_topo
from hefesto_dualsense4unix.interface.pacotes import a05_vibracao as a05
from hefesto_dualsense4unix.interface.pacotes.camada import CAMADA
from hefesto_dualsense4unix.mods import tema as temas
from hefesto_dualsense4unix.profiles import formas_de_haptica as formas
from hefesto_dualsense4unix.profiles import loader as loader_module
from hefesto_dualsense4unix.profiles.loader import save_profile
from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_que_vale
from hefesto_dualsense4unix.profiles.schema import (
    ControllerOverrides,
    ControllerRumbleOverride,
    MatchAny,
    Profile,
    RumbleConfig,
)
from hefesto_dualsense4unix.utils import xdg_paths
from hefesto_dualsense4unix.utils.maquina import gravar_o_computador
from tests.unit import apoio_o_mapa_das_conexoes_cabe_na_aba as vizinha
from tests.unit.apoio_cada_motor_tem_o_seu_multiplicador import _Handlers
from tests.unit.test_aba01_jogar import CLARO
from tests.unit.test_aba02_controles import SEM_NAVEGADOR, navegador_das_telas

PAGINA = "05-vibracao.html"
TRANSPORTES = ("usb", "bt")
JOGADORES = (1, 2, 3, 4)
GESTOS = {"efeito_haptico": "efeito-haptico", "efeito_imersao": "efeito-imersao"}
LISTAS = {
    "efeito-haptico": (formas.ESCOLHAS, aba05._ROTULOS_DO_HAPTICO, formas.DICAS),
    "efeito-imersao": (padroes.ESCOLHAS, aba05._ROTULOS_DA_IMERSAO, padroes.DICAS),
}
P1, P2, P3, P4 = (f"aa:bb:cc:00:00:0{i}" for i in JOGADORES)
NA_VIBRACAO = (P1, P2)
NA_HAPTICA = (P3, P4)
CHAVE_P1 = "aabbcc000001"
DEMORA_S = 0.25
TETO_DO_TIQUE_MS = 20.0

em_todo_controle = pytest.mark.parametrize(
    ("transporte", "jogador"), [(t, j) for t in TRANSPORTES for j in JOGADORES])
nas_duas_listas = pytest.mark.parametrize("campo", sorted(GESTOS))


def _uniq(jogador: int) -> str:
    return f"aabbcc00000{jogador}"


def _ctx(ativo: str = "", transporte: str = "usb", jogador: int = 1) -> pacotes.Contexto:
    uniq = _uniq(jogador)
    controle: dict[str, Any] = {
        "uniq": uniq, "connected": True, "player": jogador, "transport": transporte}
    state: dict[str, Any] = {
        "controllers": [controle], "rumble_policy": "max", "active_profile": ativo}
    item = {"uniq": uniq, "pref": f"p{jogador}", "jogador": jogador, "nome": "Prova", "cor": "",
            "transporte": transporte, "via": "cabo" if transporte == "usb" else "radio",
            "alvo": True, "mascara": "dualsense"}
    return pacotes.Contexto(state=state, mesa=[item], conectados=[controle],
                            estados={}, externos=[])


def _coluna(ctx: pacotes.Contexto, jogador: int) -> dict[str, Any]:
    return a05.pacote(ctx)["colunas"][_uniq(jogador)]


def _gesto(nome: str) -> Any:
    acao = pacotes.gesto_da_pagina(PAGINA, nome)
    assert acao is not None, f"o gesto {nome!r} não tem dono nesta página"
    return acao


class _PonteQueGrava:
    def __init__(self, handlers: _Handlers) -> None:
        self.h = handlers
        self.pedidos: list[dict[str, Any]] = []
        self.chamadas: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def rumble_motores_set(self, **k: Any) -> tuple[bool, dict[str, Any]]:
        self.pedidos.append(k)
        return True, asyncio.run(self.h._handle_rumble_motores_set(dict(k)))

    def __getattr__(self, nome: str) -> Any:
        def registrar(*a: Any, **k: Any) -> Any:
            self.chamadas.append((nome, a, k))
            com_corpo = nome.endswith("_checked") or nome == "haptica_testar"
            return (True, None) if com_corpo else True
        return registrar


def _ponte(jogador: int = 1, ativo: str | None = "Ensaio") -> _PonteQueGrava:
    return _PonteQueGrava(_Handlers(ativo=ativo, primario=_uniq(jogador) if ativo else None))


@pytest.fixture
def perfis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _dir(ensure: bool = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(loader_module, "profiles_dir", _dir)
    monkeypatch.setattr(xdg_paths, "profiles_dir", _dir)
    return alvo


def _guardar(jogador: int = 1, modo: str | None = None, estilo: str | None = None,
             **rumble: Any) -> None:
    controles = ({_uniq(jogador): ControllerOverrides(rumble=ControllerRumbleOverride(**rumble))}
                 if rumble else None)
    save_profile(Profile(name="Ensaio", match=MatchAny(), controllers=controles, estilo=estilo,
                         rumble=RumbleConfig(modo=modo)))


def _rumble_do_disco(jogador: int = 1) -> ControllerRumbleOverride | None:
    dele = (o_que_vale(loader_module.load_profile("Ensaio")).controllers or {}).get(_uniq(jogador))
    return dele.rumble if dele is not None else None


def _bloco(html: str, pref: str) -> str:
    inicio = html.index(f'data-controle="{pref}"')
    seguinte = html.find('data-controle="p', inicio + 10)
    return html[inicio: seguinte if seguinte > 0 else len(html)]


class TestAsLinhas:
    def test_em_cada_coluna_as_listas_ficam_ao_lado_de_quem_governam(self) -> None:
        html = "".join(aba05._coluna(c) for c in aba05.MESA)
        for c in aba05.MESA:
            bloco = _bloco(html, c["pref"])
            ordem = [bloco.index(m) for m in (
                'data-campo="haptica-fora"', 'data-campo="haptico-escolha"',
                'data-campo="motor-e-pedido"', 'data-campo="motor-d-pedido"',
                'data-campo="imersao-escolha"', 'class="acoes-col"')]
            assert ordem == sorted(ordem), f"{c['pref']}: as faixas saíram da ordem {ordem}"

    @pytest.mark.parametrize("gesto", sorted(LISTAS))
    def test_cada_opcao_tem_uma_frase_de_uma_linha(self, gesto: str) -> None:
        escolhas, _rotulos, dicas = LISTAS[gesto]
        assert set(dicas) == set(escolhas)
        for chave in escolhas:
            assert 0 < len(dicas[chave]) <= 36, (chave, dicas[chave])

    def test_o_lugar_vazio_esconde_a_lista_e_a_frase(self) -> None:
        assert '.vib .ctrl[data-conectado="nao"] .efeito-lista > *' in aba05.CSS

    def test_o_gesto_e_o_campo_tem_nomes_distintos(self) -> None:
        campos = {a05.CAMPO_DO_EFEITO_HAPTICO, a05.CAMPO_DO_EFEITO_IMERSAO,
                  a05.CAMPO_DA_DICA_DO_HAPTICO, a05.CAMPO_DA_DICA_DA_IMERSAO}
        assert campos.isdisjoint({a05.GESTO_DO_EFEITO_HAPTICO, a05.GESTO_DO_EFEITO_IMERSAO})
        assert len(campos) == 4

    def test_os_dois_gestos_estao_classificados_para_cabo_e_radio(self) -> None:
        for gesto in GESTOS.values():
            assert (PAGINA, gesto) in CAMADA


class TestAPintura:
    @em_todo_controle
    def test_sem_escolha_vale_o_traco_e_nunca_do_estilo(
            self, transporte: str, jogador: int) -> None:
        coluna = _coluna(_ctx("", transporte, jogador), jogador)
        assert coluna["haptico-escolha"] == "sem_efeito"
        assert coluna["imersao-escolha"] == "sem_efeito"
        assert coluna["haptico-dica"] == formas.DICAS["sem_efeito"]
        assert coluna["imersao-dica"] == padroes.DICAS["sem_efeito"]

    @em_todo_controle
    def test_a_escolha_do_perfil_chega_a_lista_do_controle(
            self, perfis: Path, transporte: str, jogador: int) -> None:
        _guardar(jogador, efeito_haptico="guarda", efeito_imersao="pancada_do_lado")
        coluna = _coluna(_ctx("Ensaio", transporte, jogador), jogador)
        assert coluna["haptico-escolha"] == "guarda"
        assert coluna["haptico-dica"] == formas.DICAS["guarda"]
        assert coluna["imersao-escolha"] == "pancada_do_lado"
        assert coluna["imersao-dica"] == padroes.DICAS["pancada_do_lado"]

    @em_todo_controle
    @pytest.mark.parametrize(("estilo", "mostra"), [(None, "sem_efeito"), ("souls", "do_estilo")])
    def test_no_automatico_a_lista_mostra_o_que_toca_e_nao_a_escolha_guardada(
            self, perfis: Path, estilo: str | None, mostra: str, transporte: str, jogador: int,
    ) -> None:
        _guardar(jogador, "automatico", estilo, efeito_haptico="guarda", efeito_imersao="coice")
        coluna = _coluna(_ctx("Ensaio", transporte, jogador), jogador)
        assert (coluna["haptico-escolha"], coluna["imersao-escolha"]) == (mostra, mostra)
        rumble = _rumble_do_disco(jogador)
        assert rumble is not None and rumble.efeito_imersao == "coice"

    @em_todo_controle
    @pytest.mark.parametrize(("estilo", "mostra"), [(None, "sem_efeito"), ("souls", "do_estilo")])
    def test_a_lista_nao_mostra_no_jogo_o_efeito_guardado_no_computador(
            self, perfis: Path, estilo: str | None, mostra: str, transporte: str, jogador: int,
    ) -> None:
        assert gravar_o_computador({"controles": {_uniq(jogador): {"rumble": {
            "efeito_haptico": "guarda", "efeito_imersao": "coice", "motor_forte_pct": 50}}}})
        _guardar(estilo=estilo)
        ctx = _ctx("Ensaio", transporte, jogador)
        coluna = _coluna(ctx, jogador)
        assert (coluna["haptico-escolha"], coluna["imersao-escolha"]) == (mostra, mostra)
        rumble = _rumble_do_disco(jogador)
        assert rumble is not None and rumble.motor_forte_pct == 50
        _gesto("efeito-imersao")(ctx, {"uniq": _uniq(jogador), "valor": "onda"}, _ponte(jogador))
        coluna = _coluna(ctx, jogador)
        assert (coluna["haptico-escolha"], coluna["imersao-escolha"]) == (mostra, "onda")

    @pytest.mark.parametrize("jogador", JOGADORES)
    def test_valor_que_a_lista_nao_conhece_volta_ao_traco_e_o_do_estilo_fica(
            self, jogador: int) -> None:
        uniq = _uniq(jogador)
        escolha = a05._escolha_da_lista(
            {uniq: {"rumble": {"efeito_haptico": "xpto"}}}, uniq, "efeito_haptico",
            formas.ESCOLHAS, None)
        assert escolha == "sem_efeito"
        assert a05._escolha_da_lista(
            {uniq: {}}, uniq, "efeito_imersao", padroes.ESCOLHAS, None) == "sem_efeito"
        guardado = {uniq: {"rumble": {"efeito_haptico": "do_estilo"}}}
        assert a05._escolha_da_lista(
            guardado, uniq, "efeito_haptico", formas.ESCOLHAS, None) == "do_estilo"


class TestOGesto:
    @em_todo_controle
    @pytest.mark.parametrize(("campo", "valor"), [
        ("efeito_haptico", "estalo"), ("efeito_haptico", "sem_efeito"),
        ("efeito_imersao", "coice"), ("efeito_imersao", "sem_efeito")])
    def test_escolher_grava_o_campo_no_perfil_da_peca(
            self, perfis: Path, campo: str, valor: str, transporte: str, jogador: int) -> None:
        _guardar()
        ponte = _ponte(jogador)
        _gesto(GESTOS[campo])(_ctx("Ensaio", transporte, jogador),
                              {"uniq": _uniq(jogador), "valor": valor}, ponte)
        assert ponte.pedidos == [{campo: valor, "uniq": _uniq(jogador)}]
        rumble = _rumble_do_disco(jogador)
        assert rumble is not None and getattr(rumble, campo) == valor

    @em_todo_controle
    @nas_duas_listas
    def test_do_estilo_fica_guardado_e_nao_vira_sem_efeito(
            self, perfis: Path, campo: str, transporte: str, jogador: int) -> None:
        _guardar(jogador, **{campo: "sem_efeito"}, motor_forte_pct=50)
        _gesto(GESTOS[campo])(_ctx("Ensaio", transporte, jogador),
                              {"uniq": _uniq(jogador), "valor": "do_estilo"}, _ponte(jogador))
        rumble = _rumble_do_disco(jogador)
        assert rumble is not None, "trocar a escolha levou a barra junto"
        assert getattr(rumble, campo) == "do_estilo" and rumble.motor_forte_pct == 50

    @em_todo_controle
    @nas_duas_listas
    def test_escolher_de_novo_no_automatico_leva_a_secao_ao_personalizado(
            self, perfis: Path, campo: str, transporte: str, jogador: int) -> None:
        _guardar(jogador, "automatico", **{campo: "sem_efeito"})
        ctx, ponte = _ctx("Ensaio", transporte, jogador), _ponte(jogador)
        for valor, modo in (("sem_efeito", "automatico"), ("estalo", "personalizado")):
            valor = "coice" if (campo, valor) == ("efeito_imersao", "estalo") else valor
            _gesto(GESTOS[campo])(ctx, {"uniq": _uniq(jogador), "valor": valor}, ponte)
            assert o_que_vale(loader_module.load_profile("Ensaio")).rumble.modo == modo
            assert _coluna(ctx, jogador)[
                {"efeito_haptico": "haptico-escolha"}.get(campo, "imersao-escolha")] == valor

    @em_todo_controle
    def test_uma_lista_nao_mexe_na_outra_nem_nas_barras(
            self, perfis: Path, transporte: str, jogador: int) -> None:
        _guardar(jogador, efeito_haptico="aparo", haptica=75)
        _gesto("efeito-imersao")(_ctx("Ensaio", transporte, jogador),
                                 {"uniq": _uniq(jogador), "valor": "onda"}, _ponte(jogador))
        rumble = _rumble_do_disco(jogador)
        assert rumble is not None
        assert (rumble.efeito_haptico, rumble.efeito_imersao, rumble.haptica) == (
            "aparo", "onda", 75)

    @em_todo_controle
    @nas_duas_listas
    def test_valor_fora_da_lista_e_recusado_sem_pedir_ao_daemon(
            self, perfis: Path, campo: str, transporte: str, jogador: int) -> None:
        _guardar()
        ponte = _ponte(jogador)
        with pytest.raises(RuntimeError, match="Escolha uma das opções"):
            _gesto(GESTOS[campo])(_ctx("Ensaio", transporte, jogador),
                                  {"uniq": _uniq(jogador), "valor": "estrondo"}, ponte)
        assert ponte.pedidos == []
        assert _rumble_do_disco(jogador) is None

    @nas_duas_listas
    @pytest.mark.parametrize("jogador", JOGADORES)
    def test_o_daemon_recusa_a_chave_que_nao_existe_listando_as_que_existem(
            self, perfis: Path, campo: str, jogador: int) -> None:
        _guardar()
        h = _Handlers(ativo="Ensaio", primario=_uniq(jogador))
        with pytest.raises(ValueError, match=campo):
            asyncio.run(h._handle_rumble_motores_set({"uniq": _uniq(jogador), campo: "estrondo"}))
        assert _rumble_do_disco(jogador) is None

    @nas_duas_listas
    def test_sem_controle_no_clique_recusa_dizendo(self, campo: str) -> None:
        with pytest.raises(RuntimeError, match="coluna do controle"):
            _gesto(GESTOS[campo])(_ctx(), {"valor": "toque"}, _ponte(ativo=None))

    @em_todo_controle
    @nas_duas_listas
    def test_a_recusa_do_daemon_chega_dizendo(
            self, campo: str, transporte: str, jogador: int) -> None:
        class _P:
            def rumble_motores_set(self, **k: Any) -> tuple[bool, dict[str, str]]:
                return True, {"status": "sem_perfil", "motivo": "Ative um perfil e repita"}

        with pytest.raises(RuntimeError, match="Ative um perfil"):
            _gesto(GESTOS[campo])(_ctx("", transporte, jogador),
                                  {"uniq": _uniq(jogador), "valor": "sem_efeito"}, _P())


class TestOTestar:
    @pytest.fixture(autouse=True)
    def _sem_espera(self, monkeypatch: pytest.MonkeyPatch) -> Any:
        monkeypatch.setattr(a05, "_segurar", lambda _s: None)
        a05.parar_o_teste()
        yield
        a05.parar_o_teste()

    @em_todo_controle
    def test_com_um_padrao_escolhido_o_testar_toca_o_padrao(
            self, perfis: Path, transporte: str, jogador: int) -> None:
        uniq = _uniq(jogador)
        _guardar(jogador, efeito_imersao="onda")
        ponte = _ponte(jogador)
        ctx = _ctx("Ensaio", transporte, jogador)
        onda = padroes.PADROES["onda"]
        _gesto("testar")(ctx, {"uniq": uniq}, ponte)

        def sets() -> list[tuple[Any, ...]]:
            return [c[1] for c in list(ponte.chamadas) if c[0] == "rumble_set_checked"]

        prazo = time.monotonic() + 5.0
        while len(sets()) < len(onda) and time.monotonic() < prazo:
            time.sleep(0.05)
        assert sets()[:len(onda)] == [(d, e) for _ms, e, d in onda], (
            f"o Testar não tocou a Onda do perfil: {sets()}")
        assert uniq in a05.em_teste(), "o padrão fica no ar até o «Parar»"
        _gesto("parar")(ctx, {"uniq": uniq}, ponte)
        assert uniq not in a05.em_teste()

    @em_todo_controle
    @pytest.mark.parametrize("escolha", ["sem_efeito", None])
    def test_sem_padrao_escolhido_o_testar_segue_sustentado(
            self, perfis: Path, escolha: str | None, transporte: str, jogador: int) -> None:
        if escolha:
            _guardar(jogador, efeito_imersao=escolha)
        else:
            _guardar()
        ponte = _ponte(jogador)
        _gesto("testar")(_ctx("Ensaio", transporte, jogador), {"uniq": _uniq(jogador)}, ponte)
        sets = [c for c in ponte.chamadas if c[0] == "rumble_set_checked"]
        assert len(sets) == 1, "o sustentado é UM pedido, que fica até o Parar"
        assert _uniq(jogador) in a05.em_teste()

    @em_todo_controle
    def test_o_testar_do_do_estilo_toca_a_previa_e_nao_os_motores(
            self, perfis: Path, transporte: str, jogador: int) -> None:
        _guardar(jogador, efeito_imersao="do_estilo")
        ponte = _ponte(jogador)
        _gesto("testar")(_ctx("Ensaio", transporte, jogador), {"uniq": _uniq(jogador)}, ponte)
        assert [c[1] for c in ponte.chamadas if c[0] == "rumble_padrao_provar"] == [
            (_uniq(jogador),)]
        assert not [c for c in ponte.chamadas if c[0] == "rumble_set_checked"]


class PonteDormente:
    def __init__(self) -> None:
        self.trava = threading.Lock()
        self.batidas: list[tuple[str, str]] = []
        self.recusa = ""

    def rumble_set_checked(self, weak: int, strong: int, uniq: str | None = None
                           ) -> tuple[bool, str | None]:
        time.sleep(DEMORA_S)
        with self.trava:
            self.batidas.append(("rumble_set", str(uniq)))
        if self.recusa:
            return False, self.recusa
        return True, None

    def haptica_testar(self, uniq: str, ligado: bool) -> tuple[bool, dict[str, Any] | None]:
        time.sleep(DEMORA_S)
        with self.trava:
            self.batidas.append(("haptica_testar", uniq))
        if self.recusa:
            return True, {"status": "recusado", "motivo": self.recusa}
        return True, {"status": "ok"}

    def quantas(self, uniq: str) -> int:
        with self.trava:
            return sum(1 for _, u in self.batidas if u == uniq)


class PonteDasBarras(PonteDormente):
    def __init__(self) -> None:
        super().__init__()
        self.pares: list[tuple[str, int, int]] = []

    def rumble_set_checked(self, weak: int, strong: int, uniq: str | None = None
                           ) -> tuple[bool, str | None]:
        resposta = super().rumble_set_checked(weak, strong, uniq=uniq)
        with self.trava:
            self.pares.append((str(uniq), weak, strong))
        return resposta

    def rumble_motores_set(self, *, forte_pct: int | None = None,
                           fraco_pct: int | None = None, haptica_pct: int | None = None,
                           uniq: str | None = None) -> tuple[bool, dict[str, Any] | None]:
        time.sleep(DEMORA_S)
        return True, {"status": "ok"}


def _os_quatro() -> pacotes.Contexto:
    todos = NA_VIBRACAO + NA_HAPTICA
    mesa = [{"uniq": u, "pref": f"p{i}", "jogador": i, "nome": "Prova", "cor": "",
             "transporte": "usb" if i % 2 else "bt", "via": "cabo" if i % 2 else "radio",
             "alvo": True, "mascara": "dualsense"}
            for i, u in enumerate(todos, start=1)]
    conectados = [{"uniq": u, "connected": True, "player": i,
                   "transport": "usb" if i % 2 else "bt"}
                  for i, u in enumerate(todos, start=1)]
    return pacotes.Contexto(
        state={"controllers": conectados, "rumble_motor_pct_padrao": 100},
        mesa=mesa, conectados=conectados, estados={}, externos=[])


def _esperar_as_filas(teto_s: float = 5.0) -> None:
    fim = time.monotonic() + teto_s
    while time.monotonic() < fim:
        vivos = [t for t in threading.enumerate() if t.name.startswith("coração")]
        if not vivos:
            return
        for t in vivos:
            t.join(max(0.0, fim - time.monotonic()))
    raise AssertionError("os batimentos não saíram das filas em 5 s")


def _bater_por(segundos: float, ctx: pacotes.Contexto, p: Any) -> list[float]:
    custos: list[float] = []
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        t0 = time.perf_counter()
        pacotes.bater_os_coracoes(ctx, p)
        custos.append((time.perf_counter() - t0) * 1000)
        time.sleep(0.1)
    return custos


class TestOsCoracoes:
    @pytest.fixture(autouse=True)
    def _quatro_em_teste(self) -> Any:
        a05.parar_o_teste()
        a05.parar_o_teste_da_haptica()
        a05._EM_TESTE.update(NA_VIBRACAO)
        a05._EM_TESTE_DA_HAPTICA.update(NA_HAPTICA)
        yield
        _esperar_as_filas()
        a05.parar_o_teste()
        a05.parar_o_teste_da_haptica()

    def test_cada_controle_recebe_um_batimento_por_segundo(self) -> None:
        p = PonteDormente()
        custos = _bater_por(3.0, _os_quatro(), p)
        _esperar_as_filas()
        for uniq in NA_VIBRACAO + NA_HAPTICA:
            assert 3 <= p.quantas(uniq) <= 4, (
                f"{uniq} recebeu {p.quantas(uniq)} batimento(s) em 3 s")
        assert max(custos) < 10 * TETO_DO_TIQUE_MS, (
            f"um tique gastou {max(custos):.0f} ms com os batimentos fora dele")

    def test_o_batimento_pendente_nao_se_empilha(self) -> None:
        p = PonteDormente()
        ctx = _os_quatro()
        pacotes.bater_os_coracoes(ctx, p)
        a05._BATEU_EM.clear()
        a05._BATEU_A_HAPTICA_EM.clear()
        pacotes.bater_os_coracoes(ctx, p)
        _esperar_as_filas()
        for uniq in NA_VIBRACAO + NA_HAPTICA:
            assert p.quantas(uniq) == 1, (
                f"{uniq} recebeu {p.quantas(uniq)} batimentos: o pendente se empilhou")

    @pytest.mark.parametrize("uniq", NA_VIBRACAO)
    def test_o_batimento_que_chega_depois_do_parar_nao_religa(self, uniq: str) -> None:
        p = PonteDormente()
        ctx = _os_quatro()
        parado = threading.Event()

        def parar() -> None:
            a05.parar_o_teste(uniq)
            parado.set()

        segura = threading.Event()
        pacotes.na_fila([pacotes.fila_do_controle(uniq)], segura.wait, nome="gesto prova")
        pacotes.na_fila([pacotes.fila_do_controle(uniq)], parar, nome="gesto prova")
        pacotes.bater_os_coracoes(ctx, p)
        segura.set()
        assert parado.wait(5)
        _esperar_as_filas()
        assert p.quantas(uniq) == 0, (
            "o batimento que esperava atrás do «Parar» mandou o par mesmo assim")

    def test_a_recusa_vai_ao_diario_uma_vez_por_episodio(
            self, capsys: pytest.CaptureFixture[str]) -> None:
        p = PonteDormente()
        ctx = _os_quatro()
        p.recusa = "recusado pela prova"
        _bater_por(2.2, ctx, p)
        _esperar_as_filas()
        p.recusa = ""
        _bater_por(1.1, ctx, p)
        _esperar_as_filas()
        p.recusa = "recusado pela prova"
        _bater_por(1.1, ctx, p)
        _esperar_as_filas()
        diario = capsys.readouterr().err.splitlines()
        for uniq in NA_VIBRACAO + NA_HAPTICA:
            linhas = [x for x in diario if uniq in x and "recusado pela prova" in x]
            assert len(linhas) == 2, (
                f"{uniq}: {len(linhas)} linha(s) de recusa no diário, esperava uma por "
                f"episódio (duas): {linhas}")

    def test_o_batimento_atras_do_arraste_nao_reenvia_o_par_velho(self) -> None:
        p = PonteDasBarras()
        ctx = _os_quatro()
        ctx.state.update({"rumble_policy": "max",
                          "rumble_motores": {CHAVE_P1: {"forte_pct": 100, "fraco_pct": 100}}})
        acao = _gesto("motor")
        o = {"uniq": P1, "lado": "e", "valor": "0"}
        erros: list[BaseException] = []

        def arrastar() -> None:
            try:
                acao(ctx, o, p)
            except BaseException as erro:
                erros.append(erro)

        fio = pacotes.despachar(PAGINA, "motor", o, arrastar)
        time.sleep(0.05)
        pacotes.bater_os_coracoes(ctx, p)
        fio.join(5)
        _esperar_as_filas()
        assert erros == [], f"o gesto da barra levantou: {erros!r}"
        do_p1 = [(w, s) for u, w, s in p.pares if u == P1]
        assert do_p1, "nem o arraste mandou o par do P1"
        assert do_p1[-1][1] == 0, (
            f"o último par do P1 foi {do_p1[-1]} (os pares: {do_p1}): o batimento lido "
            "antes do arraste chegou depois dele e religou o motor que a barra calou")


CHROME = navegador_das_telas()
TOLERANCIA_DA_ALTURA_PX = 4


def test_a_regua_da_altura_acha_o_navegador_de_outro_nome(tmp_path, monkeypatch) -> None:
    chromium = tmp_path / "chromium"
    chromium.touch(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    assert runpy.run_path(__file__)["CHROME"] == chromium


@pytest.mark.skipif(not CHROME.exists(), reason=SEM_NAVEGADOR)
def test_o_controle_tem_a_altura_do_da_iluminacao_e_o_nome_fica_sem_a_linha_modelo() -> None:
    from playwright.sync_api import sync_playwright

    from hefesto_dualsense4unix.interface import onde

    medir = """(grade) => {
      const g = document.querySelector(grade);
      const des = [...g.querySelectorAll('.ctrl > .moldura svg')].map(e => e.getBoundingClientRect().height);
      const nomes = [...g.querySelectorAll('.ctrl .nome-do-controle')].map(e => e.innerText.trim());
      const rotulos = [...g.querySelectorAll('.rotulos .sec-rot')].map(e => e.innerText.trim());
      const prova = document.createElement('div');
      prova.style.border = '1px solid var(--linha)';
      g.appendChild(prova);
      const neutra = getComputedStyle(prova).borderTopColor;
      prova.remove();
      const bordas = [...g.querySelectorAll('.ctrl:not([data-conectado="nao"]) .nome-do-controle')].map(e => {
        const s = getComputedStyle(e);
        return {cor: s.borderTopColor, largura: s.borderTopWidth, estilo: s.borderTopStyle};
      });
      const tingidas = [...g.querySelectorAll('.nome-do-controle')].filter(e => e.hasAttribute('style') || e.hasAttribute('data-campo')).length;
      return {des, nomes, rotulos, neutra, bordas, tingidas};
    }"""
    medidas = {}
    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(CHROME), args=["--no-sandbox"])
        for pagina, grade in (("04-iluminacao.html", ".luz-grade"), (PAGINA, ".vib")):
            pg = nav.new_page(viewport={"width": 1600, "height": 900})
            pg.goto(onde.pagina(pagina, publicado=True).as_uri())
            medidas[pagina] = pg.evaluate(medir, grade)
            pg.close()
        nav.close()
    luz, vib = medidas["04-iluminacao.html"], medidas[PAGINA]
    for m in (luz, vib):
        assert "Modelo" not in m["rotulos"], f"a linha «Modelo» voltou: {m['rotulos']}"
        assert len(m["des"]) == 4 and len(m["nomes"]) == 4, m
        assert m["nomes"][0].startswith("P1") and m["nomes"][1].startswith("P2"), m["nomes"]
    assert vib["nomes"] == luz["nomes"], "o nome do controle não é o mesmo nas duas abas irmãs"
    for pagina, m in medidas.items():
        assert len(m["bordas"]) >= 2, f"{pagina} sem a faixa do nome dos controles ligados: {m}"
        assert not m["tingidas"], f"a faixa do nome em {pagina} voltou a receber o `--plastico` que nada nela lê"
        for borda in m["bordas"]:
            assert (borda["cor"], borda["largura"], borda["estilo"]) == (m["neutra"], "1px", "solid"), (
                f"a faixa do nome em {pagina} deixou a borda neutra das caixas: {borda} (neutra {m['neutra']})")
    for a, b in zip(vib["des"], luz["des"], strict=True):
        assert abs(a - b) <= TOLERANCIA_DA_ALTURA_PX, (
            f"o controle da Vibração tem {a:.0f} px e o da Iluminação {b:.0f} px")


CADA_COR_DIZ_UMA_COISA = "CADA-COR-DA-TELA-DIZ-UMA-COISA-SO-01"
COM_RODAPE = ("01-jogar.html", "03-gatilhos.html", "04-iluminacao.html", PAGINA, "06-navegacao.html",
              "07-lancadores.html", "08-conexoes.html", "09-sistema.html", "10-perfis.html")
LER_AS_CORES = r"""(function(folha){
  const tema = document.createElement('style'); tema.textContent = folha; document.head.append(tema);
  const parado = document.createElement('style'); parado.textContent = '*{transition:none!important}'; document.head.append(parado);
  const regras = [...document.styleSheets].flatMap(f => [...f.cssRules]).filter(r => r.selectorText);
  const cor = v => { const i = document.createElement('i'); i.style.color = v; document.body.append(i);
    const c = getComputedStyle(i).color; i.remove(); return c; };
  const rotulos = regras.filter(r => r.style.color.includes('--rot-campo'))
    .flatMap(r => [...document.querySelectorAll(r.selectorText)]).map(e => getComputedStyle(e).color);
  const botao = c => { const b = document.querySelector('.rodape ' + c), s = getComputedStyle(b);
    const passar = regras.filter(r => r.selectorText.includes(':hover') && b.matches(r.selectorText.replaceAll(':hover', '')));
    return {letra: s.color, fundo: s.backgroundColor, borda: s.borderTopColor, passar: passar.map(r => r.style.background)}; };
  const lido = {rotulos: [...new Set(rotulos)], quantos: rotulos.length, aplicar: botao('.r-aplicar'), importar: botao('.r-importar'),
    exportar: botao('.r-exportar'), suave: cor('var(--texto-suave)'), verde: cor('var(--green)')};
  tema.remove(); parado.remove();
  return JSON.stringify(lido);
})"""


@pytest.mark.parametrize("pagina", COM_RODAPE)
def test_o_verde_e_do_aplicar_o_rotulo_e_suave_e_o_importar_e_o_par_do_exportar(pagina: str) -> None:
    topo = tokens_do_topo.TOPO.read_text(encoding="utf-8")
    claro = temas.validar(CLARO, casa=temas.tokens_do_root(topo), apelidos=temas.apelidos_do_root(topo)).folha
    lidos = vizinha._no_webkit(pagina, (1212, 809), [f"{LER_AS_CORES}({json.dumps(f)})" for f in ("", claro)])
    assert lidos[0]["verde"] != lidos[1]["verde"], f"o tema claro não entrou em {pagina}: {lidos}"
    for lido in lidos:
        assert lido["aplicar"]["fundo"] == lido["verde"], (CADA_COR_DIZ_UMA_COISA, lido)
        assert lido["quantos"], f"{pagina} sem rótulo de campo: a régua mediria o vazio"
        assert set(lido["rotulos"]) <= {lido["suave"]}, (CADA_COR_DIZ_UMA_COISA, lido)
        assert lido["suave"] != lido["aplicar"]["fundo"], (CADA_COR_DIZ_UMA_COISA, lido)
        assert lido["importar"]["passar"], f"{pagina}: o Importar não responde ao mouse"
        assert lido["importar"] == lido["exportar"], (CADA_COR_DIZ_UMA_COISA, lido)


ROTULO_NO_VERDE = re.compile(r"\.[\w-]*(?:rot|cab|grupo)\s*\{+[^{}]*[^-]color:\s*var\(--green\)")


def test_nenhum_rotulo_da_tela_escreve_o_verde_no_lugar_do_papel_dele() -> None:
    pasta = tokens_do_topo.TOPO.parent
    folhas = [p for p in pasta.rglob("*") if p.suffix in {".py", ".css", ".html"} and "paginas" not in p.parts]
    textos = {str(p.relative_to(pasta)): p.read_text(encoding="utf-8") for p in folhas}
    assert sum("var(--rot-campo)" in t for t in textos.values()) > 8, "a régua não achou os rótulos da tela"
    verdes = [f"{nome}: {achado}" for nome, t in textos.items() for achado in ROTULO_NO_VERDE.findall(t)]
    assert verdes == [], (CADA_COR_DIZ_UMA_COISA, verdes)


PRIMEIRA_VISITA = """
import subprocess, sys, urllib.request
def fora(*_a, **_k):
    raise FileNotFoundError("a prova não chama programa nem rede")
subprocess.Popen.__init__ = urllib.request.urlopen = fora
from hefesto_dualsense4unix.interface import hefesto_vivo as hv
hv._importar_no_fio_das_abas()
from hefesto_dualsense4unix.interface import pacotes
hv._aquecer_as_abas()
c = {"uniq": "aa:bb:cc:00:00:01", "connected": True, "player": 1, "transport": "usb"}
item = {"uniq": c["uniq"], "pref": "p1", "jogador": 1, "nome": "Prova", "cor": "",
        "transporte": "usb", "via": "cabo", "alvo": True, "mascara": "dualsense"}
st = {"controllers": [c], "rumble_policy": "max", "active_profile": ""}
antes = set(sys.modules)
for pagina in sorted(pacotes.PACOTES):
    pacotes.pacote_da_pagina(pagina, pacotes.Contexto(
        state=st, mesa=[item], conectados=[c], estados={}, externos=[]))
print("SOBRA", sorted(n for n in set(sys.modules) - antes if n.startswith("hefesto_dualsense4unix")))
"""


def test_a_primeira_visita_a_uma_aba_nao_importa_nada_no_fio_do_pacote(tmp_path, monkeypatch):
    from hefesto_dualsense4unix.interface import hefesto_vivo as hv

    saida = subprocess.run([sys.executable, "-c", PRIMEIRA_VISITA], capture_output=True, text=True,
                           timeout=120, check=False, env={**os.environ, "HOME": str(tmp_path)})
    assert "SOBRA []" in saida.stdout, saida.stdout[-2000:] + saida.stderr[-2000:]

    soltos = []
    monkeypatch.setattr(pacotes.fios, "soltar", lambda _nome, alvo, *_a: soltos.append(alvo))
    piloto = SimpleNamespace(_abertura={"piloto": 0.0}, _relogio=lambda: 1.0)
    hv.Piloto._contar_a_abertura(piloto)
    assert soltos == [hv._aquecer_as_abas]
