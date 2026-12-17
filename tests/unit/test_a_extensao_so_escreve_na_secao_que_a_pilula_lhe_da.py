from __future__ import annotations

import asyncio
import os
import re
import tempfile
from collections.abc import Callable
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon.ipc_handlers import CAMADA_DA_EXTENSAO
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.daemon.subsystems import vibracao_do_jogo as vj
from hefesto_dualsense4unix.mods import porta as porta_mod
from hefesto_dualsense4unix.mods.porta import CODE_NAO_ESCREVEU, Porta
from hefesto_dualsense4unix.profiles.schema import (
    MODO_AUTOMATICO,
    MODO_PERSONALIZADO,
    MatchAny,
    Profile,
)
from tests.unit.apelidos_de_mentira import ApelidosQueLembram
from tests.unit.test_toda_escrita_de_extensao_passa_pelo_teto_do_tato_vivo import _Cliente

MOD = "imersao"
DELA = tv.PREFIXO_DA_EXTENSAO + MOD
OUTRA = tv.PREFIXO_DA_EXTENSAO + "outra"
NO_CABO = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02")
NO_RADIO = ("aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")
P1, P2, P3, P4 = NO_CABO + NO_RADIO
PERFIL = "Jogo"
PULSO = {"golpes": [[0, 80, 60, 1.0], [180, 80, 60, 0.7]], "repete": True}
PERMISSOES = [
    "escrever:luz", "escrever:vibracao", "escrever:gatilho", "escrever:haptica", "escrever:som",
    "escrever:leds", "escrever:corpo", "escrever:alto_falante", "escrever:mira",
    "escrever:luz_do_mic", "pedir:luz.pulso",
]

ESCREVEM: dict[str, tuple[str, dict[str, Any]]] = {
    "gatilho.set": ("gatilho", {"lado": "direito", "modo": "Feedback", "params": [0, 6]}),
    "luz.set": ("luz", {"rgb": [255, 0, 0], "ate_ms": 2000}),
    "luz.pulso": ("luz.pulso", {"cor": [255, 0, 0]}),
    "leds.set": ("leds", {"mascara": 1, "ate_ms": 100}),
    "luz_do_mic.set": ("luz_do_mic", {"aceso": True, "ate_ms": 100}),
    "vibracao.set": ("vibracao", {"fraco": 10, "forte": 200}),
    "haptica.tocar": ("haptica", {"lado": "direito", "id": "pulso", "forca": 1.0}),
    "som.tocar": ("som", {"som": "bip", "volume": 0.8}),
    "corpo.ligar": ("corpo", {"ate_ms": 1000, "som_no_corpo": 0.5}),
    "alto_falante.ligar": ("alto_falante", {"ate_ms": 1000, "fonte": "tudo"}),
    "mira.peso": ("mira", {"ganho": 0.5, "ate_ms": 500}),
    "mira.ligada": ("mira", {"ligada": False}),
    "vibracao.escala": ("mira", {"escala": 0.5}),
}
SOLTAM: dict[str, dict[str, Any]] = {
    "leds.set": {"mascara": 0, "ate_ms": 100},
    "luz_do_mic.set": {"aceso": None},
    "som.tocar": {"som": "bip", "volume": 0.0},
    "vibracao.set": {"fraco": 0, "forte": 0},
    "haptica.tocar": {"lado": "direito", "id": "pulso", "forca": 0.0},
}
PELO_MODO_DITO = frozenset({"mira.peso", "mira.ligada", "vibracao.escala"})
NAO_ESCREVEM = frozenset({
    "mod.ola", "eventos.assinar", "eventos.desassinar", "eventos.publicar", "tela.ver",
    "tela.parar", "acessorios.estado", "lancador.jogos", "lancador.abrir", "chave.ligar",
    "controles.lista", "arte.controle", "aparelho.abrir", "extensao.resposta",
    "memoria.varrer", "memoria.refinar", "haptica.registrar", "som.registrar",
    "acessivel.ligar",
})


def _perfil(modo: str, gatilhos_por_controle: dict[str, str] | None = None) -> Profile:
    controles = {u: {"triggers": {"modo": m}} for u, m in (gatilhos_por_controle or {}).items()}
    return Profile.model_validate({
        "name": PERFIL, "match": MatchAny(), "controles_modo": modo, "triggers": {"modo": modo},
        "leds": {"modo": modo}, "rumble": {"modo": modo}, "controllers": controles or None})


class _Mesa:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.escritas: list[tuple[str, dict[str, Any]]] = []
        self.tocou: list[tuple[str, str]] = []
        self.bus = EventBus()
        self.porta: Porta | None = None
        self.daemon = SimpleNamespace(
            bus=self.bus, store=SimpleNamespace(active_profile=PERFIL),
            _mods_supervisor=SimpleNamespace(porta=SimpleNamespace(vivas=self._vivas)))
        self.fonte = tv.FonteDeFora(
            tv.Teto(), modo_de=lambda _u: tv.MODO_DUALSENSE,
            secao_cala=partial(tv.a_secao_cala_a_extensao, daemon=self.daemon),
            tocar_haptica=lambda u, _a, _lado: self._tocar(u, "haptica"),
            motores=lambda u, _f, _g: self._tocar(u, "motores"),
            tocar_som=lambda u, _r: self._tocar(u, "som"),
            relogio=lambda: 0.0)
        monkeypatch.setattr(tv, "_VISTA_LIDA", None)
        monkeypatch.setattr(tv, "_MODO_DA_ABA_DITO", {})
        monkeypatch.setattr(tv, "controles_do_daemon",
                            lambda _d: [SimpleNamespace(uniq=u) for u in (P1, P2, P3, P4)])
        monkeypatch.setattr(vj, "_jogador_de", lambda _d, u: (P1, P2, P3, P4).index(u) + 1)

    def _vivas(self) -> frozenset[str]:
        return (self.porta.vivas() if self.porta is not None else frozenset()) | {"outra"}

    def _tocar(self, uniq: str, onde: str) -> bool:
        self.tocou.append((uniq, onde))
        return True

    def ler(self, perfil: Profile) -> None:
        tv._VISTA_LIDA = (PERFIL, perfil)
        tv.publicar_o_modo_da_aba(self.daemon, self._vivas())

    def recebeu(self, uniq: str) -> bool:
        return (any(p.get("uniq") == uniq for _m, p in self.escritas)
                or any(u == uniq for u, _o in self.tocou)
                or self.fonte.corpo.de(uniq) is not None
                or norm_mac(uniq) in self.fonte.alto_falante.valendo())


Roteiro = Callable[[Callable[..., Any], Porta], Any]


def _pela_porta(mesa: _Mesa, roteiro: Roteiro) -> Any:
    async def corrida() -> Any:
        with tempfile.TemporaryDirectory(prefix="pp") as pasta:
            caminho = Path(pasta) / "mods.sock"

            async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
                mesa.escritas.append((metodo, pedido))
                return {"status": "ok"}

            def pulsador(uniq: str, pedido: dict[str, Any]) -> dict[str, Any]:
                mesa.escritas.append(("luz.pulso", {"uniq": uniq, **pedido}))
                return {"aplicado": True}

            porta = Porta(caminho, mesa.bus, escritor=escritor,
                          o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: P1,
                          pulsador=pulsador, arbitro=lambda: mesa.fonte,
                          apelidos=ApelidosQueLembram())
            mesa.porta = porta
            await porta.iniciar()
            porta.registrar("ficha", MOD, os.getpid(), PERMISSOES)
            cliente = _Cliente(caminho)
            try:
                await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})

                async def pedir(metodo: str, params: dict[str, Any]) -> dict[str, Any]:
                    return await asyncio.to_thread(cliente.pedir, metodo, params)

                await pedir("haptica.registrar", {"id": "pulso", **PULSO})
                await pedir("som.registrar", {"id": "bip", **PULSO})
                return await roteiro(pedir, porta)
            finally:
                cliente.fechar()
                await porta.parar()

    return asyncio.run(corrida())


def _um(mesa: _Mesa, perfil: Profile, metodo: str) -> tuple[dict[str, Any], bool]:
    async def roteiro(pedir: Callable[..., Any], _porta: Porta) -> tuple[dict[str, Any], bool]:
        mesa.ler(perfil)
        resposta: dict[str, Any] = await pedir(metodo, {"uniq": P1, **ESCREVEM[metodo][1]})
        return resposta, mesa.recebeu(P1)

    feito: tuple[dict[str, Any], bool] = _pela_porta(mesa, roteiro)
    return feito


def test_todo_metodo_que_escreve_no_controle_tem_secao_e_metodo_novo_sem_ela_reprova() -> None:
    fonte = Path(porta_mod.__file__).read_text(encoding="utf-8")
    ditos = set(re.findall(r'metodo [=!]= "([a-z_.]+)"', fonte))
    for tupla in re.findall(r"metodo in \(([^)]*)\)", fonte):
        ditos |= set(re.findall(r'"([a-z_.]+)"', tupla))
    ditos |= set(porta_mod._ESCRITAS) | set(porta_mod._DE_FORA) | set(porta_mod._DA_MEMORIA)
    assert ditos == set(ESCREVEM) | NAO_ESCREVEM, (
        "método novo na porta: diga em ESCREVEM a seção que o cala, ou em NAO_ESCREVEM")
    canais = {c for c, _s, _t in porta_mod._ESCRITAS.values()} | set(porta_mod._DE_FORA.values())
    canais |= {c for c, _p in ESCREVEM.values()}
    assert canais <= set(tv.SECAO_DO_CANAL), canais - set(tv.SECAO_DO_CANAL)
    assert set(tv.SECAO_DO_CANAL.values()) <= set(tv.SECOES_DO_MODO)
    assert tv.SECAO_DO_CANAL["leds"] == "luz" and tv.SECAO_DO_CANAL["som"] == "controles"


@pytest.mark.parametrize("pilula", [MODO_AUTOMATICO, MODO_PERSONALIZADO, OUTRA])
@pytest.mark.parametrize("metodo", sorted(ESCREVEM))
def test_com_a_pilula_que_nao_e_dela_a_extensao_nao_escreve(
        monkeypatch: pytest.MonkeyPatch, metodo: str, pilula: str) -> None:
    mesa = _Mesa(monkeypatch)
    resposta, recebeu = _um(mesa, _perfil(pilula), metodo)
    assert resposta.get("error", {}).get("code") == CODE_NAO_ESCREVEU, resposta
    assert "modo da extensão" in resposta["error"]["message"]
    assert not recebeu, (mesa.escritas, mesa.tocou)
    if metodo not in PELO_MODO_DITO:
        canal = ESCREVEM[metodo][0]
        assert resposta["error"]["data"] == {
            "canal": canal, "secao": tv.SECAO_DO_CANAL[canal], "modo": pilula}


@pytest.mark.parametrize("pilula", [MODO_AUTOMATICO, MODO_PERSONALIZADO, OUTRA])
@pytest.mark.parametrize("metodo", sorted(SOLTAM))
def test_com_a_pilula_que_nao_e_dela_nem_o_pedido_de_soltar_chega_ao_controle(
        monkeypatch: pytest.MonkeyPatch, metodo: str, pilula: str) -> None:
    mesa = _Mesa(monkeypatch)

    async def roteiro(pedir: Callable[..., Any], _porta: Porta) -> dict[str, Any]:
        mesa.ler(_perfil(pilula))
        resposta: dict[str, Any] = await pedir(metodo, {"uniq": P1, **SOLTAM[metodo]})
        return resposta

    resposta = _pela_porta(mesa, roteiro)
    assert resposta.get("error", {}).get("code") == CODE_NAO_ESCREVEU, resposta
    assert not mesa.escritas and not mesa.tocou, (mesa.escritas, mesa.tocou)


@pytest.mark.parametrize("metodo", sorted(set(ESCREVEM) - PELO_MODO_DITO))
def test_com_a_pilula_dela_o_mesmo_pedido_passa(
        monkeypatch: pytest.MonkeyPatch, metodo: str) -> None:
    mesa = _Mesa(monkeypatch)
    resposta, recebeu = _um(mesa, _perfil(DELA), metodo)
    assert "result" in resposta, resposta
    assert recebeu, metodo


def test_sem_vista_lida_a_extensao_se_cala() -> None:
    daemon = SimpleNamespace(store=SimpleNamespace(active_profile=PERFIL))
    assert tv.a_secao_cala_a_extensao(DELA, "luz", P1, daemon=daemon)
    assert not tv.a_secao_cala_a_extensao(tv.ORIGEM_DO_JOGO, "luz", P1, daemon=daemon)
    with pytest.raises(KeyError):
        tv.a_secao_cala_a_extensao(DELA, "canal_novo", P1, daemon=daemon)


def test_quatro_controles_no_cabo_e_no_radio_so_o_p2_com_gatilhos_dela_recebe(
        monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _Mesa(monkeypatch)
    perfil = _perfil(MODO_AUTOMATICO, {P2: DELA})

    async def roteiro(pedir: Callable[..., Any], _porta: Porta) -> dict[str, Any]:
        mesa.ler(perfil)
        params = ESCREVEM["gatilho.set"][1]
        return {u: await pedir("gatilho.set", {"uniq": u, **params}) for u in (P1, P2, P3, P4)}

    respostas = _pela_porta(mesa, roteiro)
    assert {u for u, r in respostas.items() if "result" in r} == {P2}
    assert {p["uniq"] for _m, p in mesa.escritas} == {P2}
    assert tv.modos_da_aba_ditos()[1]["secoes"]["gatilhos"] == DELA


def test_a_pilula_que_sai_do_modo_dela_solta_o_corpo_e_devolve_a_luz(
        monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _Mesa(monkeypatch)

    async def roteiro(pedir: Callable[..., Any], porta: Porta) -> tuple[Any, ...]:
        mesa.ler(_perfil(DELA))
        corpo = await pedir("corpo.ligar", {"uniq": P1, **ESCREVEM["corpo.ligar"][1]})
        luz = await pedir("luz.set", {"uniq": P1, **ESCREVEM["luz.set"][1]})
        antes = mesa.fonte.corpo.de(P1)
        mesa.escritas.clear()
        mesa.ler(_perfil(MODO_AUTOMATICO))
        porta._soltar_fora_do_modo(tv.modos_da_aba_ditos()[0])
        mesa.fonte.andar(0.0)
        await asyncio.sleep(0.05)
        return corpo, luz, antes, mesa.fonte.corpo.de(P1)

    corpo, luz, antes, depois = _pela_porta(mesa, roteiro)
    assert "result" in corpo and "result" in luz
    assert antes is not None and depois is None
    assert ("led.set", {"uniq": P1, "camada": CAMADA_DA_EXTENSAO, "soltar": True}) in mesa.escritas, (
        mesa.escritas)


def _releitura_do_tato_vivo(mesa: _Mesa, monkeypatch: pytest.MonkeyPatch) -> None:
    for nome in ("receita_ativa", "escolhas_ativas", "escolhas_de_imersao_ativas",
                 "vibracao_do_gatilho_ativa", "armas_do_gatilho_ativas"):
        monkeypatch.setattr(tv, nome, lambda _d: SimpleNamespace(momentos_da_imersao=False))
    monkeypatch.setattr(tv, "a_resposta_chegou", lambda _d, _p: False)
    passo = SimpleNamespace(
        daemon=mesa.daemon, motor=SimpleNamespace(de_fora=mesa.fonte), _lida_em=float("-inf"),
        _vivas=frozenset(), _nome_lido=PERFIL)
    tv.Passo.receita_de_agora(passo, 0.0)  # type: ignore[arg-type]


@pytest.mark.parametrize(("depois", "para"), [(MODO_AUTOMATICO, True), (DELA, False)])
def test_a_releitura_do_tato_vivo_para_o_pulso_e_solta_o_corpo_de_quem_perdeu_a_pilula(
        monkeypatch: pytest.MonkeyPatch, depois: str, para: bool) -> None:
    mesa = _Mesa(monkeypatch)

    async def roteiro(pedir: Callable[..., Any], _porta: Porta) -> tuple[Any, ...]:
        mesa.ler(_perfil(DELA))
        pulso = await pedir("luz.pulso", {"uniq": P1, **ESCREVEM["luz.pulso"][1]})
        corpo = await pedir("corpo.ligar", {"uniq": P2, **ESCREVEM["corpo.ligar"][1]})
        mesa.escritas.clear()
        tv._VISTA_LIDA = (PERFIL, _perfil(depois))
        _releitura_do_tato_vivo(mesa, monkeypatch)
        return pulso, corpo, mesa.fonte.corpo.de(P2)

    pulso, corpo, corpo_depois = _pela_porta(mesa, roteiro)
    assert "result" in pulso and "result" in corpo
    assert (("luz.pulso", {"uniq": P1, "parar": True}) in mesa.escritas) is para, mesa.escritas
    assert (corpo_depois is None) is para
    assert tv.modos_da_aba_ditos()[0]["secoes"]["luz"] == depois
