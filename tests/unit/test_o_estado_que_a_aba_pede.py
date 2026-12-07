"""O estado que a aba pede — O-ESTADO-QUE-A-ABA-PEDE-01.

Medido em 06/12/2026, antes da cura: com a janela aberta em qualquer aba, o `daemon.state_full`
levava as entradas dos quatro controles e perguntava a taxa do movimento de cada um, e as duas
perguntas renovavam a demanda do `SensorHub` (dois leitores de movimento vivos a ~1,4 % de CPU
cada); os contadores mudavam toda resposta; as pontes confirmadas copiavam os perfis a cada 5 s.
A cura: o pedido `{entradas, saude, contadores}` (padrão `true`), a janela pede o que a aba
mostra, a resposta igual não anda a geração e as pontes leem os perfis de consulta.
"""
from __future__ import annotations

import pathlib
import re
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import ipc_handlers as ih
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.testing import FakeController

RAIZ = pathlib.Path(__file__).resolve().parents[2]
PACOTES = RAIZ / "src/hefesto_dualsense4unix/interface/pacotes"

DEMANDA = frozenset({"leitura", "entradas", "hz_do_movimento", "velocidade_do_movimento",
                     "angulo_do_movimento", "aceleracao_do_movimento", "amostra_do_dsu",
                     "toque_da_peca"})

P1 = "aa:bb:cc:00:00:01"
P2 = "02:fe:00:00:00:02"


class _HubQueConta:
    """O `SensorHub` de mentira: anota toda pergunta, e as que renovam demanda contam."""

    def __init__(self) -> None:
        self.chamadas: list[str] = []

    def __getattr__(self, nome: str) -> Any:
        if nome.startswith("_"):
            raise AttributeError(nome)

        def perguntar(*_a: Any, **_k: Any) -> Any:
            self.chamadas.append(nome)
            return {"gyro": {"x": 0, "y": 0, "z": 0}} if nome == "leitura" else None

        return perguntar

    def demanda(self) -> list[str]:
        return [n for n in self.chamadas if n in DEMANDA]


class _Handlers(IpcHandlersMixin):
    def __init__(self, daemon: Any) -> None:
        self.daemon = daemon
        self.store = daemon.store
        self.controller = daemon.controller


def _handlers() -> tuple[_Handlers, _HubQueConta, list[str]]:
    controller = FakeController(transport="usb")
    controller.describe_controllers = lambda: [  # type: ignore[attr-defined]
        {"uniq": P1, "connected": True, "transport": "bt", "is_primary": False, "index": 0},
        {"uniq": P2, "connected": True, "transport": "usb", "is_primary": False, "index": 1},
    ]
    daemon = Daemon(controller=controller)
    outros: list[str] = []
    daemon._alto_falante_subsystem = SimpleNamespace(  # type: ignore[attr-defined]
        haptica_no_ar=lambda _u: outros.append("haptica_no_ar") or True,
        pontes_de_pe=lambda: {})
    daemon._bt_mic_subsystem = SimpleNamespace(  # type: ignore[attr-defined]
        hz_de_voz=lambda _u: outros.append("hz_de_voz") or 50.0)
    h = _Handlers(daemon)
    hub = _HubQueConta()
    h._sensor_hub = hub
    h._monitor_de_receptores = SimpleNamespace(
        publicar=lambda: outros.append("receptores") or {"usb:1:2": {}})
    return h, hub, outros


@pytest.mark.asyncio
async def test_sem_entradas_e_sem_saude_o_hub_nao_ganha_demanda() -> None:
    h, hub, outros = _handlers()
    estado = await h._handle_daemon_state_full(
        {"entradas": False, "saude": False, "contadores": False})
    assert hub.demanda() == [], f"o hub ganhou demanda sem entradas nem saúde: {hub.demanda()}"
    assert outros == [], f"a saúde foi perguntada sem `saude`: {outros}"
    assert "counters" not in estado and "radio_receptores" not in estado
    for c in estado["controllers"]:
        assert "inputs" not in c
        assert c["hz_movimento"] is None and c["hz_voz"] is None and c["haptica_no_ar"] is False

    h, hub, _ = _handlers()
    await h._handle_daemon_state_full({"entradas": False})
    assert "hz_do_movimento" in hub.demanda(), (
        "sem `saude: false`, a taxa do movimento segue registrando demanda: só cortar as "
        "entradas não desliga os leitores")
    assert not {"leitura", "entradas"} & set(hub.demanda())


@pytest.mark.asyncio
async def test_o_padrao_do_state_full_segue_igual() -> None:
    """Sem parâmetros (a CLI, o doctor, a bandeja): o estado inteiro, como antes."""
    h, hub, outros = _handlers()
    estado = await h._handle_daemon_state_full({})
    assert "counters" in estado and estado["radio_receptores"] == {"usb:1:2": {}}
    assert {"entradas", "hz_do_movimento"} <= set(hub.demanda())
    assert {"haptica_no_ar", "hz_de_voz", "receptores"} <= set(outros)
    por_uniq = {c["uniq"]: c for c in estado["controllers"]}
    assert por_uniq[P1]["hz_voz"] == 50.0 and por_uniq[P1]["haptica_no_ar"] is True
    assert all("inputs" in c for c in estado["controllers"])


@pytest.mark.asyncio
async def test_o_pedido_que_nao_e_booleano_e_recusado() -> None:
    h, _, _ = _handlers()
    with pytest.raises(ValueError, match="entradas"):
        await h._handle_daemon_state_full({"entradas": "sim"})


def test_as_pontes_confirmadas_nao_copiam_os_perfis(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles import manager as pm
    from hefesto_dualsense4unix.profiles.schema import Profile

    copias: list[str] = []
    original = Profile.model_copy

    def contar(self: Any, *a: Any, **k: Any) -> Any:
        copias.append(self.name)
        return original(self, *a, **k)

    perfis = [SimpleNamespace(name="a"), SimpleNamespace(name="b")]
    recebidos: list[Any] = []
    monkeypatch.setattr(Profile, "model_copy", contar)
    monkeypatch.setattr(loader, "perfis_para_consulta", lambda: perfis)
    monkeypatch.setattr(loader, "load_all_profiles", lambda: pytest.fail("copiou os perfis"))
    monkeypatch.setattr(pm, "pontes_confirmadas",
                        lambda profiles=None: recebidos.append(profiles) or {"7": {"a": 1}})
    assert ih._pontes_confirmadas_seguro() == {"7": {"a": 1}}
    assert recebidos == [perfis], "as pontes não receberam os perfis de consulta"
    assert copias == []


def _paginas_que_leem(padrao: str) -> set[str]:
    paginas = set()
    for arquivo in PACOTES.glob("*.py"):
        texto = arquivo.read_text(encoding="utf-8")
        if not re.search(padrao, texto):
            continue
        achada = re.search(r'@registrar\("([^"]+)"\)', texto) or re.search(
            r'^PAGINA\s*=\s*"([^"]+)"', texto, re.M)
        if achada:
            paginas.add(achada.group(1))
    return paginas


def test_a_aba_pede_o_que_mostra() -> None:
    """Uma fonte só: a aba que lê a saúde pede a saúde, a que lê as entradas pede as entradas."""
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")
    from hefesto_dualsense4unix.interface import hefesto_vivo as hv

    assert hv.o_pedido_da_aba("04-iluminacao.html", False) == {
        "entradas": False, "saude": False, "contadores": False}
    assert hv.o_pedido_da_aba("01-jogar.html", True)["entradas"] is True
    assert hv.o_pedido_da_aba("01-jogar.html", True)["saude"] is False
    assert hv.o_pedido_da_aba("05-vibracao.html", False)["saude"] is True
    assert hv.o_pedido_da_aba("08-conexoes.html", True) == {
        "entradas": True, "saude": True, "contadores": False}
    assert hv.o_pedido_da_aba("04-iluminacao.html", True)["entradas"] is True, (
        "a Navegação Interna andando a janela lê o analógico e o dedo de qualquer aba")
    saude = _paginas_que_leem(r"hz_movimento|hz_voz|haptica_no_ar|radio_receptores")
    assert saude == set(hv.ABAS_COM_A_SAUDE)
    entradas = _paginas_que_leem(
        r'get\("inputs"\)|\["inputs"\]|a02_controles\.pacote\(|estado_do_card\(')
    assert entradas <= set(hv.ABAS_COM_AS_ENTRADAS), entradas - set(hv.ABAS_COM_AS_ENTRADAS)


def test_resposta_igual_nao_anda_a_geracao() -> None:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")
    from hefesto_dualsense4unix.interface import hefesto_vivo as hv

    respostas = [{"a": 1}] * 10 + [{"a": 2}]
    leitor = hv.LeitorDoEstado(lambda: dict(respostas.pop(0)), declarar_foco=lambda _a: None)
    for _ in range(10):
        leitor._uma_leitura()
    assert leitor.ultimo()[2] == 1, "dez respostas iguais andaram a geração mais de uma vez"
    leitor.retomar()
    leitor._uma_leitura()
    assert leitor.ultimo()[2] == 2, "a resposta nova não andou a geração"
    leitor._estado = {"a": 2}
    leitor.definir_pedido({"saude": True})
    respostas.append({"a": 2})
    leitor._uma_leitura()
    assert leitor.ultimo()[2] == 3, "o pedido novo não esqueceu a resposta guardada"
    assert leitor.pedido() == {"saude": True}


def test_o_visto_ha_s_que_envelhece_nao_anda_a_geracao() -> None:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")
    from hefesto_dualsense4unix.interface import hefesto_vivo as hv

    def resposta(idade: float, par: list[int]) -> dict[str, Any]:
        pad = {"uniq": "aa:bb:cc:00:00:01", "visto_ha_s": {"rumble": idade},
               "rumble_no_fisico": par}
        return {"rumble_ff": {"vpads": 1, "per_vpad": [pad]}}

    respostas = [resposta(i / 10, [0, 0]) for i in range(10)] + [resposta(1.0, [9, 9])]
    leitor = hv.LeitorDoEstado(lambda: respostas.pop(0), declarar_foco=lambda _a: None)
    for _ in range(10):
        leitor._uma_leitura()
    assert leitor.ultimo()[2] == 1, "o visto_ha_s que só envelhece andou a geração"
    assert leitor.ultimo()[0]["rumble_ff"]["per_vpad"][0]["visto_ha_s"] == {"rumble": 0.9}
    leitor._uma_leitura()
    assert leitor.ultimo()[2] == 2, "o que a janela lê mudou e a geração não andou"


def test_o_tique_anda_pelo_evento_e_o_relogio_e_so_a_rede(monkeypatch: pytest.MonkeyPatch) -> None:
    """Parte D: cada geração nova avisa uma vez, a carga pronta pede o tique, e o relógio é o do
    tique lento (5 s de mesa parada: 5 tiques, e não 50); os instrumentos que contam tiques seguem
    a cada `TIQUE_MS`. MORDIDAS: o relógio em `TIQUE_MS`; o aviso só na primeira resposta; a carga
    pronta que só pinta com a pintura esquecida; a aba viva que pede a carga sem estado novo."""
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")
    import argparse

    from hefesto_dualsense4unix.interface import hefesto_vivo as hv

    sem_conta = argparse.Namespace(prova_clique="", prova_no_aparelho=False,
                                   prova_de_mockup=False, conta_mutacoes=0, conta_tamanho=0)
    piloto = object.__new__(hv.Piloto)
    piloto.args, piloto.pronto, piloto._tique_armado = sem_conta, True, False
    agendados: list[int] = []
    piloto._agendar_o_tique = lambda ms, _fn: agendados.append(ms)
    hv._armar_o_tique(piloto)
    assert [5000 // ms for ms in agendados] == [5], f"o relógio do tique a cada {agendados} ms"
    piloto.args = argparse.Namespace(**{**vars(sem_conta), "conta_mutacoes": 3})
    assert hv.ms_do_relogio_do_tique(piloto) == hv.TIQUE_MS

    avisos: list[int] = []
    respostas = [{"a": 1}] * 10 + [{"a": 2}]
    leitor = hv.LeitorDoEstado(lambda: respostas.pop(0), declarar_foco=lambda _a: None,
                               avisar=lambda: avisos.append(1))
    for _ in range(11):
        leitor._ler_e_avisar()
    assert len(avisos) == 2, f"{len(avisos)} aviso(s) para duas gerações"

    pedidos: list[int] = []
    monkeypatch.setattr(hv, "_pedir_o_tique", lambda *_a, **_k: pedidos.append(1))
    piloto._pintada = {}
    hv.Piloto._a_carga_ficou_pronta(piloto)
    assert pedidos == [1], "a carga pronta esperou o relógio para pintar"
    piloto._carga_pedida_em = hv._agora(piloto)
    assert not hv.a_carga_e_devida(piloto, False), (
        "sem estado novo a carga se pede de novo: a carga pronta pede o tique, e o tique a carga")
    assert hv.a_carga_e_devida(piloto, True)
