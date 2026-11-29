"""A-OPCAO-DA-EXTENSAO-VALE-POR-JOGO-01: toda opção de valor simples pode valer só num jogo.

O valor próprio mora em ``por-jogo.json`` ao lado do ``opcoes.json``; o padrão não se mexe. A
cópia que a extensão lê traz o valor do jogo em cena por cima e, fora dele ou sem valor próprio,
o padrão. O jogo é o do serviço (``jogo.identidade``), igual para P1 a P4, cabo e rádio: nenhuma
função da camada recebe controle.

Réguas:

1. a camada: ``ler`` com e sem jogo, ``guardar`` por jogo sem tocar o padrão, ``ao_padrao``, a
   recusa da chave, dos tipos que não valem por jogo e da chave de jogo torta;
2. a cópia da extensão segue o jogo em cena (``deixar_o_em_cena``) e o supervisor a refaz a cada
   ``jogo.identidade``;
3. a janela: o «Para» no topo, o selo e o ↺ só na opção com valor próprio, o gesto que escolhe o
   jogo, o que grava no jogo e o que volta ao padrão.

MORDIDAS (29/11/2026, md5 conferido): ``ler`` sem o ``do_jogo`` reprova as réguas 1 e 3; o
supervisor sem ``deixar_o_em_cena`` reprova a régua 2; o ``_guardar_a_opcao_da_modificacao`` sem o
``jogo`` grava no padrão e reprova a régua 3; a cópia com o ``por-jogo.json`` cru, sem passar
pelo ``do_jogo``, leva à extensão o valor fora da faixa e a chave, e reprova a régua 2.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import pathlib
import re
import types
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.mods import opcoes
from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, Lugares
from hefesto_dualsense4unix.mods.manifesto import Manifesto
from hefesto_dualsense4unix.mods.supervisor import Supervisor
from tests.unit.test_a_janela_da_extensao_age_e_gere_os_aparelhos import (  # noqa: F401
    _Ponte,
    janela,
)
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    ctx,
    lar,
)

UM, DOIS = "steam_app_1", "steam_app_2"
FORCA = {"id": "forca", "rotulo": "Força", "tipo": "deslizante", "minimo": 0,  # (noqa-acento)
         "maximo": 100, "passo": 1, "padrao": 33, "degraus": 20, "grupo": "Luz"}  # (noqa-acento)
AVISO = {"id": "avisar", "rotulo": "Avisar", "tipo": "ligado", "padrao": False,  # (noqa-acento)
         "grupo": "Luz"}
CHAVE = {"id": "ligada", "rotulo": "Ligada", "tipo": "ligado", "padrao": True}  # (noqa-acento)
JOGOS = {"id": "jogos", "rotulo": "Jogos", "tipo": "jogos", "padrao": []}  # (noqa-acento)
OPCOES = [FORCA, AVISO, CHAVE, JOGOS]


def _manifesto(**extra: Any) -> Manifesto:
    bruto = {"id": "forca-mod", "nome": "Força", "api": ">=2,<3", "licenca": "MIT",
             "versao": "1.0.0",  # (noqa-acento)
             "tipos": ["processo"], "chave": "ligada",
             "permissoes": ["publicar:acessorios.estado"],  # (noqa-acento)
             "processo": {"executar": ["python3", "x.py"]},
             "opcoes": OPCOES, **extra}  # (noqa-acento)
    return Manifesto.model_validate(bruto)


@pytest.fixture
def lugares(tmp_path: pathlib.Path) -> Lugares:
    return Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                   registro=tmp_path / "config" / "mods.json",
                   estado=tmp_path / "run" / "mods-estado.json")


def test_o_padrao_vale_fora_do_jogo_e_o_valor_do_jogo_vale_nele(lugares: Lugares) -> None:
    """Prova da D-2911-A-OPCAO-DA-EXTENSAO-VALE-POR-JOGO-NOS-TIPOS-SIMPLES."""
    m = _manifesto()
    opcoes.guardar(m, "forca", 50, lugares)
    opcoes.guardar(m, "forca", 80, lugares, jogo=UM)
    assert opcoes.ler(m, lugares)["forca"] == 50
    assert opcoes.ler(m, lugares, UM)["forca"] == 80
    assert opcoes.ler(m, lugares, DOIS)["forca"] == 50
    assert opcoes.ler(m, lugares, None)["forca"] == 50


def test_guardar_por_jogo_nao_toca_o_padrao_e_cada_jogo_tem_o_seu(lugares: Lugares) -> None:
    m = _manifesto()
    opcoes.guardar(m, "forca", 50, lugares)
    antes = opcoes.caminho("forca-mod", lugares).read_bytes()
    opcoes.guardar(m, "forca", 10, lugares, jogo=UM)
    opcoes.guardar(m, "forca", 90, lugares, jogo=DOIS)
    assert opcoes.caminho("forca-mod", lugares).read_bytes() == antes
    assert (opcoes.ler(m, lugares, UM)["forca"], opcoes.ler(m, lugares, DOIS)["forca"]) == (10, 90)
    assert opcoes.do_jogo(m, UM, lugares) == {"forca": 10}


def test_o_ao_padrao_tira_so_o_valor_do_jogo(lugares: Lugares) -> None:
    m = _manifesto()
    opcoes.guardar(m, "forca", 10, lugares, jogo=UM)
    opcoes.guardar(m, "avisar", True, lugares, jogo=UM)
    opcoes.guardar(m, "forca", 90, lugares, jogo=DOIS)
    opcoes.ao_padrao(m, "forca", UM, lugares)
    assert opcoes.do_jogo(m, UM, lugares) == {"avisar": True}
    assert opcoes.ler(m, lugares, UM)["forca"] == 33
    assert opcoes.ler(m, lugares, DOIS)["forca"] == 90
    opcoes.ao_padrao(m, "avisar", UM, lugares)
    assert UM not in json.loads(opcoes.caminho_por_jogo("forca-mod", lugares).read_text())


@pytest.mark.parametrize("opcao_id", ["ligada", "jogos", "inexistente"])
def test_a_chave_a_lista_de_jogos_e_a_opcao_que_nao_existe_nao_valem_por_jogo(
        lugares: Lugares, opcao_id: str) -> None:
    with pytest.raises(InstalacaoRecusadaError):
        opcoes.guardar(_manifesto(), opcao_id, True, lugares, jogo=UM)
    assert not opcoes.caminho_por_jogo("forca-mod", lugares).exists()


def test_a_chave_de_jogo_torta_e_o_valor_fora_da_faixa_sao_recusados(lugares: Lugares) -> None:
    m = _manifesto()
    with pytest.raises(InstalacaoRecusadaError):
        opcoes.guardar(m, "forca", 10, lugares, jogo="../x")
    with pytest.raises(InstalacaoRecusadaError):
        opcoes.guardar(m, "forca", 999, lugares, jogo=UM)
    assert opcoes.do_jogo(m, UM, lugares) == {}


def test_o_valor_do_jogo_editado_a_mao_que_o_manifesto_recusa_cai_no_padrao(
        lugares: Lugares) -> None:
    m = _manifesto()
    alvo = opcoes.caminho_por_jogo("forca-mod", lugares)
    alvo.parent.mkdir(parents=True)
    alvo.write_text(json.dumps({UM: {"forca": 999, "ligada": False}, "lixo": 3}))
    assert opcoes.ler(m, lugares, UM)["forca"] == 33
    assert opcoes.ler(m, lugares, UM)["ligada"] is True


def test_nenhuma_funcao_da_camada_recebe_controle() -> None:
    for nome in ("ler", "guardar", "ao_padrao", "do_jogo", "deixar_o_em_cena"):
        parametros = inspect.signature(getattr(opcoes, nome)).parameters
        assert not {p for p in parametros if "controle" in p or "uniq" in p or "jogador" in p}


def _copia(lugares: Lugares) -> dict[str, Any]:
    return dict(json.loads(opcoes.copia_da_extensao("forca-mod", lugares).read_text()))


def test_a_copia_da_extensao_segue_o_jogo_em_cena(lugares: Lugares) -> None:
    m = _manifesto()
    opcoes.guardar(m, "forca", 50, lugares)
    opcoes.guardar(m, "forca", 80, lugares, jogo=UM)
    opcoes.deixar_o_em_cena("forca-mod", lugares, UM, m)
    assert _copia(lugares)["forca"] == 80
    opcoes.deixar_o_em_cena("forca-mod", lugares, DOIS, m)
    assert _copia(lugares)["forca"] == 50
    opcoes.deixar_o_em_cena("forca-mod", lugares, None, m)
    assert _copia(lugares)["forca"] == 50
    assert opcoes.em_cena("forca-mod", lugares) == ""


def test_gravar_o_padrao_com_o_jogo_em_cena_nao_desfaz_o_valor_do_jogo(lugares: Lugares) -> None:
    m = _manifesto()
    opcoes.guardar(m, "forca", 80, lugares, jogo=UM)
    opcoes.deixar_o_em_cena("forca-mod", lugares, UM, m)
    opcoes.guardar(m, "avisar", True, lugares)
    copia = _copia(lugares)
    assert (copia["forca"], copia["avisar"]) == (80, True)


def test_o_valor_novo_do_jogo_em_cena_chega_a_copia_na_hora(lugares: Lugares) -> None:
    m = _manifesto()
    opcoes.guardar(m, "avisar", False, lugares)
    opcoes.deixar_o_em_cena("forca-mod", lugares, UM, m)
    opcoes.guardar(m, "forca", 70, lugares, jogo=UM)
    assert _copia(lugares)["forca"] == 70
    opcoes.ao_padrao(m, "forca", UM, lugares)
    assert _copia(lugares)["forca"] == 33


def test_a_copia_da_extensao_leva_so_o_valor_do_jogo_que_o_manifesto_aceita(
        lugares: Lugares) -> None:
    m = _manifesto()
    opcoes.guardar(m, "forca", 50, lugares)
    alvo = opcoes.caminho_por_jogo("forca-mod", lugares)
    alvo.write_text(json.dumps({UM: {"forca": 999, "ligada": False, "avisar": True}}))
    opcoes.deixar_o_em_cena("forca-mod", lugares, UM, m)
    copia = _copia(lugares)
    assert (copia["forca"], copia.get("ligada", True), copia.get("avisar")) == (50, True, True)
    opcoes.deixar_o_em_cena("forca-mod", lugares, UM)
    copia = _copia(lugares)
    assert (copia["forca"], copia.get("ligada", True), copia.get("avisar", False)) == (
        50, True, False)


def test_o_supervisor_refaz_a_copia_a_cada_jogo_que_entra_e_sai(lugares: Lugares) -> None:
    m = _manifesto()
    opcoes.guardar(m, "avisar", False, lugares)
    opcoes.guardar(m, "forca", 80, lugares, jogo=UM)
    barramento = EventBus()
    supervisor = object.__new__(Supervisor)
    supervisor.bus = barramento
    supervisor.lugares = lugares
    supervisor._vigiadas = {"forca-mod": types.SimpleNamespace(manifesto=m)}  # type: ignore[dict-item]

    async def corre() -> list[int]:
        fila = barramento.subscribe(EventTopic.JOGO_IDENTIDADE)
        tarefa = asyncio.create_task(supervisor._ouvir_o_jogo(fila))
        vistos = []
        for chave in (UM, DOIS, None):
            barramento.publish(EventTopic.JOGO_IDENTIDADE, {"chave": chave})
            for _ in range(50):
                await asyncio.sleep(0.02)
                if opcoes.em_cena("forca-mod", lugares) == (chave or ""):
                    break
            vistos.append(_copia(lugares)["forca"])
        tarefa.cancel()
        return vistos

    assert asyncio.run(corre()) == [80, 33, 33]


def test_o_para_e_o_selo_so_aparecem_com_o_que_o_desenho_mostra() -> None:
    para = exp.ParaDaJanela(((UM, "Jogo um"), (DOIS, "Jogo dois")), UM, UM)
    html = exp.para_html(para)
    assert '<option value="">Todo jogo</option>' in html
    assert f'<option value="{UM}" selected>Jogo um · aberto</option>' in html
    assert f'<option value="{DOIS}">Jogo dois</option>' in html
    assert 'data-gesto="opcao-por-jogo"' in html
    assert exp.para_html(None) == ""
    linha = exp._linha_da_opcao(exp.OpcaoDaJanela(
        "m", "forca", "Força", "deslizante", "60", do_jogo="Jogo um", no_padrao="7/20",
        degraus=20, maximo=100))
    assert 'class="lanc-selo comunidade"' in linha and ">Jogo um</span>" in linha
    assert 'data-gesto="opcao-ao-padrao" data-v="m:forca"' in linha and "↺" in linha
    sem = exp._linha_da_opcao(exp.OpcaoDaJanela("m", "forca", "Força", "deslizante", "60"))
    assert "lanc-selo" not in sem and "opcao-ao-padrao" not in sem


def _opcoes_da_extensao(extra: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"opcoes": [FORCA, AVISO, *(extra or [])]}  # (noqa-acento)


def _com_jogos(a07: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a07, "_jogos_com_perfil",
                        lambda: ((UM, "Jogo um"), (DOIS, "Jogo dois")))


def _carga(a07: Any, ctx: Any, ponte: _Ponte, **o: Any) -> str:  # noqa: F811
    return exp.janela_pintada(a07.opcao_por_jogo(ctx, o, ponte)["blocos"])


def _forca_no_disco(lar: Lugares, jogo: str | None = None) -> Any:  # noqa: F811
    m = opcoes_ler_manifesto(lar)
    return opcoes.ler(m, lar, jogo)["forca"]


def opcoes_ler_manifesto(lar: Lugares) -> Manifesto:  # noqa: F811
    from hefesto_dualsense4unix.mods.manifesto import ler_manifesto

    return ler_manifesto(lar.codigo / "toque", exigir_api=False)


def test_a_janela_escolhe_o_jogo_grava_nele_e_volta_ao_padrao(
        janela: Any, ctx: Any, lar: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    a07, instalar, abrir = janela
    _com_jogos(a07, monkeypatch)
    instalar(**_opcoes_da_extensao())
    ponte = _Ponte({"jogo": UM})
    html = exp.janela_pintada(abrir(ponte)["blocos"])
    assert 'data-gesto="opcao-por-jogo"' in html and "Jogo um · aberto" in html
    assert "opcao-ao-padrao" not in html and "lanc-selo" not in html

    html = _carga(a07, ctx, ponte, valor=UM)
    assert f'<option value="{UM}" selected>' in html

    a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:forca", "valor": "80", "evento": "change"}, ponte)
    assert _forca_no_disco(lar) == 33, "o padrão não se mexe"
    assert _forca_no_disco(lar, UM) == 80
    html = exp.janela_pintada(a07._a_pintura_agora(ctx)["blocos"])
    assert 'data-gesto="opcao-ao-padrao" data-v="toque:forca"' in html
    assert ">Jogo um</span>" in html

    a07.opcao_ao_padrao(ctx, {"v": "toque:forca"}, ponte)
    assert _forca_no_disco(lar, UM) == 33
    assert not re.search(r"opcao-ao-padrao", exp.janela_pintada(
        a07._a_pintura_agora(ctx)["blocos"]))


def test_com_todo_jogo_escolhido_a_janela_grava_no_padrao(
        janela: Any, ctx: Any, lar: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    a07, instalar, abrir = janela
    _com_jogos(a07, monkeypatch)
    instalar(**_opcoes_da_extensao())
    ponte = _Ponte({"jogo": UM})
    abrir(ponte)
    a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:forca", "valor": "60", "evento": "change"}, ponte)
    assert _forca_no_disco(lar) == 60
    assert not opcoes.caminho_por_jogo("toque", lar).exists()


def test_o_ao_padrao_sem_jogo_escolhido_recusa_dizendo(
        janela: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    a07, instalar, abrir = janela
    _com_jogos(a07, monkeypatch)
    instalar(**_opcoes_da_extensao())
    ponte = _Ponte({})
    abrir(ponte)
    with pytest.raises(RuntimeError, match="Escolha um jogo"):
        a07.opcao_ao_padrao(ctx, {"v": "toque:forca"}, ponte)


def test_o_jogo_sem_perfil_e_recusado_e_a_extensao_sem_opcao_por_jogo_nao_tem_para(
        janela: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    a07, instalar, abrir = janela
    _com_jogos(a07, monkeypatch)
    instalar(**_opcoes_da_extensao())
    ponte = _Ponte({})
    abrir(ponte)
    with pytest.raises(RuntimeError, match="não tem perfil"):
        a07.opcao_por_jogo(ctx, {"valor": "steam_app_99"}, ponte)
    lista = {"id": "ids", "rotulo": "Jogos", "tipo": "jogos", "padrao": []}  # (noqa-acento)
    instalar("sem", opcoes=[lista])  # (noqa-acento)
    html = exp.janela_pintada(abrir(ponte, "sem")["blocos"])
    assert "opcao-por-jogo" not in html


@pytest.mark.parametrize("escolhido,em_cena,vale", [
    ("", "", True), ("", UM, True), (UM, UM, True), (UM, DOIS, False), (UM, "", False),
    (DOIS, UM, False)])
def test_o_arrastar_so_chega_a_extensao_quando_vale_agora(
        janela: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
        escolhido: str, em_cena: str, vale: bool) -> None:
    a07, instalar, abrir = janela
    _com_jogos(a07, monkeypatch)
    instalar(**_opcoes_da_extensao())
    ponte = _Ponte({"jogo": em_cena} if em_cena else {})
    abrir(ponte)
    if escolhido:
        a07.opcao_por_jogo(ctx, {"valor": escolhido}, ponte)
    enviados: list[Any] = []
    monkeypatch.setattr(a07._OPCOES_VIVAS, "enviar", lambda *a: enviados.append(a))
    a07.arrastar_a_opcao_da_modificacao(
        ctx, {"v": "toque:forca", "valor": "70", "carimbo": 1.0}, ponte)
    assert bool(enviados) is vale


def test_o_arrastar_com_o_jogo_em_cena_que_tem_valor_proprio_nao_mexe_na_extensao(
        janela: Any, ctx: Any, lar: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    a07, instalar, abrir = janela
    _com_jogos(a07, monkeypatch)
    instalar(**_opcoes_da_extensao())
    ponte = _Ponte({"jogo": UM})
    abrir(ponte)
    a07.opcao_por_jogo(ctx, {"valor": UM}, ponte)
    a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:forca", "valor": "80", "evento": "change"}, ponte)
    a07.opcao_por_jogo(ctx, {"valor": ""}, ponte)
    enviados: list[Any] = []
    monkeypatch.setattr(a07._OPCOES_VIVAS, "enviar", lambda *a: enviados.append(a))
    a07.arrastar_a_opcao_da_modificacao(
        ctx, {"v": "toque:forca", "valor": "70", "carimbo": 2.0}, ponte)
    assert enviados == [], "o padrão que o jogo em cena não usa não vai à extensão"
