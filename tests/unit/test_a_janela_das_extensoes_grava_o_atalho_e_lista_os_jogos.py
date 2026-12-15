from __future__ import annotations

import asyncio
import copy
import json
import pathlib
import re
import types
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.mods import opcoes
from hefesto_dualsense4unix.mods.manifesto import Manifesto
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    ctx,
    lar,
)
from tests.unit.test_a_janela_da_extensao_age_e_gere_os_aparelhos import (  # noqa: F401
    _Ponte,
    janela,
)
from tests.unit.apoio_a_coluna_agora_e_o_parar_tudo_vem_do_servico import (  # noqa: F401
    P1,
    P2,
    _porta_do_ao_vivo,
    _Relogio,
    curto,
)
from tests.unit.test_a_janela_das_extensoes_desenha_os_botoes_que_viram_acao import (
    EXTRA,
    OPCOES,
    _bruto,
)
from tests.unit.apoio_a_linha_sem_aparelho_fica_a_direita_do_parear import (  # noqa: F401
    no_webkit,
    pagina_fresca,
)

MOD = "toque"
ATALHO = {"id": "atalho", "rotulo": "Ligar e desligar com", "tipo": "atalho",
          "padrao": {"botoes": ["ps"], "gesto": "Aperto longo"},  # (noqa-acento)
          "gestos": ["Aperto longo", "Aperto curto"], "so_o_longo": ["ps"], "grupo": "Mão"}
JOGOS = {"id": "jogos", "rotulo": "Ligar sozinho nestes jogos", "tipo": "jogos",
         "padrao": [], "grupo": "Jogos", "so_os_marcados": True,  # (noqa-acento)
         "mostra": "conjunto"}
TODAS = [*copy.deepcopy(OPCOES), ATALHO, JOGOS]
MAIS = {**EXTRA, "abas": ["Mão", "Botões", "Jogos"]}
UM, DOIS, TRES, SEM_PERFIL = "steam_app_1", "steam_app_2", "steam_app_3", "steam_app_77"
CENSO = ((UM, "Padaria sem fim"), (DOIS, "Cartas ao mar"), (TRES, "Fazenda de bolso"),
         (SEM_PERFIL, "Mina de cristal"))


def _na_porta(curto: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
              marcar: bool) -> tuple[dict[str, Any], dict[str, Any], int]:
    from hefesto_dualsense4unix.daemon.subsystems import poll
    from hefesto_dualsense4unix.mods.porta import botoes_de_todo_controle_no_servico

    lidas: list[int] = []

    def de_cada_controle(_daemon: Any, _leitor: Any) -> dict[str, frozenset[str]]:
        lidas.append(1)
        return {P1: frozenset({"r2"}), P2: frozenset({"create", "r3_direcao"})}

    monkeypatch.setattr(poll, "botoes_de_cada_controle", de_cada_controle)
    relogio = _Relogio()

    async def corrida() -> tuple[dict[str, Any], dict[str, Any]]:
        porta = await _porta_do_ao_vivo(curto, relogio, set())
        try:
            servico = types.SimpleNamespace(
                _mods_supervisor=types.SimpleNamespace(porta=porta), controller=None)
            if marcar:
                porta.agora_de("exemplo")
            botoes_de_todo_controle_no_servico(servico, frozenset(), frozenset())
            lido = porta.ao_vivo_de("exemplo")
            relogio.t += 3.0
            botoes_de_todo_controle_no_servico(servico, frozenset(), frozenset())
            return lido, porta.ao_vivo_de("exemplo")
        finally:
            await porta.parar()

    lido, depois = asyncio.run(corrida())
    return lido, depois, len(lidas)


def test_com_a_janela_pedindo_o_agora_o_tique_le_os_botoes_de_cada_controle(
        curto: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lido, depois, lidas = _na_porta(curto, monkeypatch, marcar=True)
    assert [c.get("apertados") for c in lido["controles"]] == [["r2"], ["create"]]
    assert lidas == 1, "passado o prazo da janela, o tique não lê mais"
    assert [c.get("apertados") for c in depois["controles"]] == [None, None]
    assert P1 not in json.dumps(lido) and P2 not in json.dumps(lido)


def test_sem_janela_e_sem_assinante_o_tique_nao_le_os_botoes(
        curto: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lido, _depois, lidas = _na_porta(curto, monkeypatch, marcar=False)
    assert lidas == 0 and all("apertados" not in c for c in lido["controles"])


@pytest.mark.parametrize(("campo", "torto"), [
    ("padrao", {"botoes": ["r3_direcao"], "gesto": "Aperto longo"}),  # (noqa-acento)
    ("padrao", {"botoes": ["ps"], "gesto": "Aperto curto"}),  # (noqa-acento)
    ("padrao", {"botoes": ["cross"], "gesto": "Duplo"}),  # (noqa-acento)
    ("gestos", ["Aperto longo", "Duplo"]),
])
def test_o_atalho_torto_recusa_com_o_id(campo: str, torto: Any) -> None:
    from pydantic import ValidationError

    bruto = _bruto()
    bruto["opcoes"] = [*bruto["opcoes"], {**ATALHO, campo: torto}]  # (noqa-acento)
    with pytest.raises(ValidationError, match="atalho"):
        Manifesto.model_validate(bruto)
    assert Manifesto.model_validate({**_bruto(), "opcoes": TODAS})  # (noqa-acento)


def _abrir(janela: Any, estado: dict[str, Any] | None = None) -> tuple[Any, _Ponte]:
    a07, instalar, abrir = janela
    instalar(MOD, opcoes=copy.deepcopy(TODAS), **MAIS)
    ponte = _Ponte(estado or {})
    abrir(ponte)
    return a07, ponte


def _pintura(a07: Any, ctx: Any) -> str:
    return exp.janela_pintada(a07._a_pintura_agora(ctx)["blocos"])


def _no_disco(lar: Any, jogo: str | None = None) -> dict[str, Any]:
    from hefesto_dualsense4unix.mods.manifesto import ler_manifesto

    return opcoes.ler(ler_manifesto(lar.codigo / MOD, exigir_api=False), lar, jogo)


def _vivo(*apertados: list[str]) -> dict[str, Any]:
    return {"ao_vivo": {"controles": [{"jogador": n + 1, "cor": "", "apertados": a}
                                      for n, a in enumerate(apertados)], "escritas": []}}


def _linha_do_atalho(html: str) -> str:
    achado = re.search(r'<div class="ky-linha[^"]*" id="mod-op-atalho".*?</select>|'
                       r'<div class="ky-linha[^"]*" id="mod-op-atalho".*?</button>', html, re.S)
    assert achado, "sem a linha do atalho"
    return achado.group(0)


def test_o_atalho_grava_o_create_do_p2_e_recusa_o_que_a_grade_usa(
        janela: Any, ctx: Any, lar: Any) -> None:
    a07, ponte = _abrir(janela)
    linha = _linha_do_atalho(_pintura(a07, ctx))
    assert '<use href="#bt-ps"/>' in linha and "mj-fixo" in linha, "o PS só aceita o longo"
    a07.gravar_atalho_da_modificacao(ctx, {"v": "toque:atalho"}, ponte)
    assert exp.APERTE_UM_BOTAO in _linha_do_atalho(_pintura(a07, ctx))
    assert a07._o_atalho_no_tique(_vivo([], [])) is False, "nada desceu, segue esperando"
    assert a07._o_atalho_no_tique(_vivo([], ["create"])) is True
    assert _no_disco(lar)["atalho"] == {"botoes": ["create"], "gesto": "Aperto longo"}
    linha = _linha_do_atalho(_pintura(a07, ctx))
    assert '<use href="#bt-create"/>' in linha and "mj-fixo" not in linha
    assert "<option>Aperto curto</option>" in linha

    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:atalho:gesto", "valor": "Aperto curto",
                                           "evento": "change"}, ponte)
    assert _no_disco(lar)["atalho"] == {"botoes": ["create"], "gesto": "Aperto curto"}
    a07.gravar_atalho_da_modificacao(ctx, {"v": "toque:atalho"}, ponte)
    a07._o_atalho_no_tique(_vivo([], ["ps"]))
    assert _no_disco(lar)["atalho"] == {"botoes": ["ps"], "gesto": "Aperto longo"}, (
        "o PS só grava o longo")

    a07.gravar_atalho_da_modificacao(ctx, {"v": "toque:atalho"}, ponte)
    a07._o_atalho_no_tique(_vivo(["cross"]))
    assert _no_disco(lar)["atalho"]["botoes"] == ["ps"], "o xis tem ação na grade"
    assert "Botão esquerdo" in a07._MEXIDA.recusa_do_importar.get("atalho", "")

    a07.gravar_atalho_da_modificacao(ctx, {"v": "toque:atalho"}, ponte)
    a07.gravar_atalho_da_modificacao(ctx, {"v": "toque:atalho"}, ponte)
    assert exp.APERTE_UM_BOTAO not in _pintura(a07, ctx), "o clique de novo desiste"


def test_no_modo_nativo_a_linha_do_atalho_se_apaga_e_diz_por_que(
        janela: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    a07, ponte = _abrir(janela)
    monkeypatch.setattr(a07._MEXIDA, "modo", "nativo")
    a07._montar_a_janela_da_extensao(MOD)
    html = _pintura(a07, ctx)
    assert re.search(r'class="ky-linha mj-sem-efeito" id="mod-op-atalho"', html)
    assert "No Modo Nativo não há atalhos" in html
    a07.gravar_atalho_da_modificacao(ctx, {"v": "toque:atalho"}, ponte)
    assert exp.APERTE_UM_BOTAO not in _pintura(a07, ctx)


def test_o_modo_nativo_que_chega_com_a_janela_aberta_apaga_a_linha_no_tique(
        janela: Any, ctx: Any, lar: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    a07, ponte = _abrir(janela)
    monkeypatch.setattr(a07._MEXIDA, "modo", "dualsense")
    a07._montar_a_janela_da_extensao(MOD)
    a07._MEXIDA.modo = "nativo"
    a07._redesenhar_se_mudou(a07.REGISTRO.ler())
    assert re.search(r'class="ky-linha mj-sem-efeito" id="mod-op-atalho"', _pintura(a07, ctx)), (
        "o tique apaga a linha sem gesto")
    a07._MEXIDA.modo = "dualsense"
    a07._redesenhar_se_mudou(a07.REGISTRO.ler())
    assert "No Modo Nativo não há atalhos" not in _pintura(a07, ctx)

    a07.gravar_atalho_da_modificacao(ctx, {"v": "toque:atalho"}, ponte)
    assert exp.APERTE_UM_BOTAO in _pintura(a07, ctx)
    a07._MEXIDA.modo = "nativo"
    assert a07._o_atalho_no_tique(_vivo(["create"])) is True, "no Nativo, a espera desiste"
    assert _no_disco(lar)["atalho"]["botoes"] == ["ps"], "e nada se grava"
    a07._montar_a_janela_da_extensao(MOD)
    assert exp.APERTE_UM_BOTAO not in _pintura(a07, ctx)


def _com_jogos(a07: Any, monkeypatch: pytest.MonkeyPatch, n: int = 0) -> None:
    perfis = ((UM, "Padaria sem fim"), (DOIS, "Cartas ao mar"), (TRES, "Fazenda de bolso"))
    mais = tuple((f"steam_app_{100 + k}", f"Jogo {k:02d}") for k in range(n))
    monkeypatch.setattr(a07, "_jogos_com_perfil", lambda: perfis)
    monkeypatch.setattr(a07, "_jogos_do_censo", lambda: (*CENSO, *mais))


def test_a_lista_mostra_so_os_marcados_com_o_aberto_o_conjunto_e_a_busca(
        janela: Any, ctx: Any, lar: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    a07 = janela[0]
    _com_jogos(a07, monkeypatch)
    a07, ponte = _abrir(janela, {"jogo": UM})
    html = _pintura(a07, ctx)
    assert '<div class="mj-jogos"' not in html and 'placeholder="Procurar um jogo"' in html
    for jogo in (UM, DOIS, SEM_PERFIL):
        nome = dict(CENSO)[jogo]
        a07.acrescentar_jogo(ctx, {"v": "toque:jogos", "valor": nome, "evento": "change"}, ponte)
    assert _no_disco(lar)["jogos"] == [UM, DOIS, SEM_PERFIL]
    a07.opcao_por_jogo(ctx, {"valor": DOIS, "evento": "change"}, ponte)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:conjunto:Livre", "evento": "click",
                                           "tipo": "button"}, ponte)
    html = _pintura(a07, ctx)
    jogos = re.findall(r'<div class="mj-jogo[^"]*" id="mod-op-jogos-(steam_app_\d+)"', html)
    assert jogos == [UM, DOIS, SEM_PERFIL], "só os três marcados, e o sem perfil entra"
    assert re.search(rf'id="mod-op-jogos-{UM}".*?<span class="mj-aberto">'
                     rf'{exp.PALAVRA_DO_ABERTO}</span>', html, re.S)
    assert re.search(rf'data-v="toque:{DOIS}" value="{DOIS}"[^>]*>Livre</button>', html)
    assert re.search(rf'data-v="toque:{UM}" value="{UM}"[^>]*>Clicker</button>', html)
    a07.opcao_por_jogo(ctx, {"valor": SEM_PERFIL, "evento": "click", "tipo": "button"}, ponte)
    assert f'<option value="{SEM_PERFIL}" selected>' in _pintura(a07, ctx)
    a07.guardar_opcao_da_modificacao(ctx, {"v": f"toque:jogos:{DOIS}", "evento": "change"},
                                     ponte)
    assert _no_disco(lar)["jogos"] == [UM, SEM_PERFIL], "desmarcar tira o jogo"
    with pytest.raises(RuntimeError, match="não está nos lançadores"):
        a07.acrescentar_jogo(ctx, {"v": "toque:jogos", "valor": "Nenhum", "evento": "change"},
                             ponte)


_ABRIR = """(function(endereco, h, aba){
  location.hash = endereco;
  window.__hef.pintar({blocos: {'#mod-janela': h}});
  const j = document.getElementById('mod-janela');
  const rot = [...j.querySelectorAll('.mj-abas > label')].find(l => l.textContent === aba);
  if (!rot) return 'sem a aba ' + aba;
  rot.click();
  return 'ok';
})(%s, %s, %s)"""
_MEDIR = """(function(){
  const j = document.getElementById('mod-janela');
  const caixa = j.closest('.tn-cx') || j;
  const tela = j.querySelector('.mj-abas > input:checked + label + .mj-tela');
  const lista = j.querySelector('.mj-jogos');
  return JSON.stringify({altura: caixa.getBoundingClientRect().height,
    rola: caixa.scrollHeight > caixa.clientHeight + 1,
    rola_a_tela: tela.scrollHeight > tela.clientHeight + 1,
    jogos: j.querySelectorAll('.mj-jogo').length,
    lista_rola: lista ? lista.scrollHeight > lista.clientHeight + 1 : null});
})()"""


def test_no_webkit_trinta_jogos_cabem_sem_rolar_e_mais_rolam_por_dentro(
        janela: Any, ctx: Any, lar: Any, monkeypatch: pytest.MonkeyPatch,
        pagina_fresca: pathlib.Path) -> None:
    from hefesto_dualsense4unix.interface import hefesto_vivo
    from hefesto_dualsense4unix.mods.manifesto import ler_manifesto

    a07 = janela[0]
    _com_jogos(a07, monkeypatch, 40)
    a07, _ponte = _abrir(janela)
    manifesto = ler_manifesto(lar.codigo / MOD, exigir_api=False)
    casos = {}
    for n in (30, 40):
        opcoes.guardar(manifesto, "jogos", [f"steam_app_{100 + k}" for k in range(n)], lar)
        a07._MEXIDA.aba = "Jogos"
        a07._montar_a_janela_da_extensao(MOD)
        html = _pintura(a07, ctx)
        for w, h in ((1212, 809), (940, 809)):
            casos[f"{n}@{w}"] = (w, h, [
                ["js", hefesto_vivo.BOOTSTRAP],
                ["js", _ABRIR % (json.dumps("#modificacao"), json.dumps(html),  # (noqa-acento)
                                 json.dumps("Jogos"))],
                ["espera", 0.3], ["js", _MEDIR]])
    for caso, r in no_webkit(pagina_fresca, casos).items():
        assert r[1] == "ok", (caso, r[1])
        medida = json.loads(r[2])
        assert medida["altura"] <= 717 and not medida["rola"], (caso, medida)
        assert medida["rola_a_tela"] is False, (caso, medida)
        assert medida["jogos"] == int(caso.split("@")[0]), (caso, medida)
        assert medida["lista_rola"] is caso.startswith("40"), (caso, medida)


@pytest.mark.parametrize(("com_a_lista", "leituras"), [(True, 1), (False, 0)])
def test_a_montagem_le_os_jogos_dos_lancadores_uma_vez_e_so_com_a_lista(
        janela: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch,
        com_a_lista: bool, leituras: int) -> None:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    a07, instalar, abrir = janela
    opcoes_ = [{**o, "padrao": [UM, SEM_PERFIL]} if o["tipo"] == "jogos" else o  # (noqa-acento)
               for o in copy.deepcopy(TODAS) if com_a_lista or o["tipo"] != "jogos"]
    instalar(MOD, opcoes=opcoes_, **{**MAIS, "abas": ["Mão", "Botões"]})
    abrir(_Ponte({}))
    lidas: list[Any] = []
    monkeypatch.setattr(censo, "_ler_as_chaves_de_janela",
                        lambda onde: lidas.append(onde) or ([], True))
    a07._montar_a_janela_da_extensao(MOD)
    assert len(lidas) == leituras
