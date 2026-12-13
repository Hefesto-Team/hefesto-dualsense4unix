from __future__ import annotations

import asyncio
import copy
import json
import os
import pathlib
import re
import types
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.interface import controle_vivo as cv
from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.mods.manifesto import (
    FRASE_DO_ESTADO_SEM_APARELHO,
    Manifesto,
    o_que_a_permissao_deixa,
)
from hefesto_dualsense4unix.mods.porta import Porta
from tests.unit.apelidos_de_mentira import ApelidosQueLembram
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    ctx,
    lar,
)
from tests.unit.apoio_a_coluna_agora_e_o_parar_tudo_vem_do_servico import _Extensao
from tests.unit.test_a_janela_da_extensao_age_e_gere_os_aparelhos import (  # noqa: F401
    _Ponte,
    janela,
)
from tests.unit.test_a_janela_da_extensao_tem_o_controle_vivo import (  # noqa: F401
    P1,
    P2,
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
ESTADO = "publicar:acessorios.estado"
CHEGA_A = {"id": "chega_a", "rotulo": "Chega a", "tipo": "deslizante", "minimo": 1,  # (noqa-acento)
           "maximo": 30, "passo": 1, "padrao": 12, "grupo": "Mão", "unidade": "/s"}  # (noqa-acento)
ALVO = {"id": "ao_vivo", "rotulo": "Ao vivo", "tipo": "alvo", "teto": "chega_a"}
GATILHO = {"id": "gatilho", "rotulo": "Gatilho", "tipo": "ligado", "padrao": True,  # (noqa-acento)
           "grupo": "Gatilho"}
BATIDA = {"id": "batida", "rotulo": "Batida", "tipo": "ligado", "padrao": True,  # (noqa-acento)
          "grupo": "Gatilho"}
CHAVE = {"id": "ligada", "rotulo": "Ligada", "tipo": "ligado", "padrao": True,  # (noqa-acento)
         "dica": "Liga o clique pelo controle"}
TODAS = [*[CHAVE if o["id"] == "ligada" else o for o in copy.deepcopy(OPCOES)],
         CHEGA_A, ALVO, GATILHO, BATIDA]
MAIS = {**EXTRA, "abas": ["Mão", "Botões", "Gatilho"], "agora_em": "coluna"}
LINHAS = [{"rotulo": "Cliques", "valor": "12 /s"}, {"rotulo": "Analógico", "valor": "Rolagem"}]


def _vivo(*apertados: list[str], calada: str = "") -> dict[str, Any]:
    ao = {"controles": [{"jogador": n + 1, "cor": "", "apertados": a}
                        for n, a in enumerate(apertados)], "escritas": []}
    return {"ligado": True, "linhas": LINHAS, "ao_vivo": {**ao, **({"calada": calada}
                                                                   if calada else {})}}


def test_o_manifesto_aceita_o_lugar_do_agora_e_o_alvo_e_recusa_o_torto() -> None:
    from pydantic import ValidationError

    bruto = {**_bruto(), "opcoes": TODAS, "agora_em": "coluna"}  # (noqa-acento)
    assert Manifesto.model_validate(bruto).opcao_do_alvo is not None
    for torto in ({**bruto, "agora_em": "lado"},
                  {**bruto, "opcoes": [*TODAS, {**ALVO, "id": "outro"}]},  # (noqa-acento)
                  {**bruto, "opcoes": [*TODAS[:-3], {**ALVO, "teto": "mao"}]},  # (noqa-acento)
                  {**bruto, "opcoes": [*TODAS[:-3], {**ALVO, "grupo": "Mão"}]}):  # (noqa-acento)
        with pytest.raises(ValidationError):
            Manifesto.model_validate(torto)


def _janela_do_desenho(agora_em: str | None, estado: dict[str, Any] | None = None) -> str:
    return exp.modificacao_miolo_html(
        "Toque", [exp.OpcaoDaJanela(mod=MOD, id="x", rotulo="X", tipo="ligado", valor=True)],
        mod=MOD, agora=("controle", "linhas"), estado=estado or _vivo([]), agora_em=agora_em)


def test_com_agora_em_coluna_a_janela_tem_a_coluna_com_o_controle_e_as_linhas() -> None:
    html = _janela_do_desenho("coluna")
    coluna = re.search(r'<div class="ja-agora" id="mod-agora">(.*?)</div>\s*<div class="ja-opcoes"',
                       html, re.S)
    assert coluna and 'class="cv-controle"' in coluna.group(1), "a coluna com o controle vivo"
    assert "12 /s" in coluna.group(1) and "ja-faixa-estado" not in html
    assert "ja-faixa-estado" in _janela_do_desenho(None), "sem o campo, a extensão segue na faixa"
    assert "ja-faixa-estado" in _janela_do_desenho("faixa")


def test_a_mao_esquerda_acende_so_o_l2_do_p2_e_esmaece_o_lado_direito() -> None:
    vivo = cv.vivo_de(_vivo(["r2"], ["l2"]), 1, (), "esquerda")
    lugar = cv.lugar_html(vivo)
    assert 'data-apertados="l2"' in lugar, "só o l2 do P2, o controle do desenho"
    outras = set(re.search(r'data-esmaecidas="([^"]*)"', lugar).group(1).split())
    assert {"r2", "r1", "cross", "triangle", "options", "stick_r"} <= outras
    assert not outras & {"l2", "l1", "dpad_up", "share", "stick_l", "ps", "touchpad"}
    assert 'data-apertados=""' in cv.lugar_html(cv.vivo_de(_vivo(["r2"], []), 1, (), "esquerda"))
    assert "data-mao" not in cv.lugar_html(cv.vivo_de(_vivo(["r2"], ["l2"]), 1)), (
        "sem a mão, o controle vivo segue como hoje")


async def _porta_que_cala(pasta: pathlib.Path, modos: dict[str, str]) -> Porta:
    async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
        return {"status": "ok"}

    fonte = types.SimpleNamespace(modo_de=lambda uniq: modos.get(uniq))
    porta = Porta(pasta / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: P1,
                  relogio=_Relogio(), arbitro=lambda: fonte,
                  controles=lambda: [{"uniq": P1, "jogador": 1, "cor": ""},
                                     {"uniq": P2, "jogador": 2, "cor": ""}],
                  apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha", "exemplo", os.getpid(), ["escrever:corpo", ESTADO])
    return porta


def test_a_recusa_pelo_modo_nativo_diz_o_modo_no_canto_ate_um_controle_falar(
        curto: pathlib.Path) -> None:
    modos = {P1: "nativo", P2: "nativo"}

    async def corrida() -> tuple[dict[str, Any], dict[str, Any]]:
        porta = await _porta_que_cala(curto, modos)
        ext = _Extensao(curto / "mods.sock")
        try:
            await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
            recusa = await asyncio.to_thread(ext.pedir, "corpo.ligar", {
                "uniq": P1, "ate_ms": 500, "som_no_corpo": 0.5})
            assert recusa["error"]["code"] == -32011, recusa
            calado = porta.ao_vivo_de("exemplo")
            modos[P2] = "dualsense"
            return calado, porta.ao_vivo_de("exemplo")
        finally:
            ext.fechar()
            await porta.parar()

    calado, falando = asyncio.run(corrida())
    assert calado["calada"] == "nativo" and "calada" not in falando
    assert P1 not in json.dumps(calado)
    estado = {"ligado": True, "linhas": LINHAS, "ao_vivo": calado}
    canto = exp.agora_html(("controle", "linhas"), estado, agora_em="coluna")
    assert '<span class="ja-srv est est-laranja"><i></i>Modo Nativo</span>' in canto
    assert "12 /s" not in canto, "calada, as linhas ficam com o traço"
    estado["ao_vivo"] = falando
    assert '<span class="ja-srv">Ligada</span>' in exp.agora_html(("controle", "linhas"), estado,
                                                                  agora_em="coluna")
    steam = exp.agora_html(("linhas",), {**estado, "ao_vivo": {"calada": "steam_input"}},
                           agora_em="coluna")
    assert ">Steam Input</span>" in steam


def test_a_aba_ligada_que_le_cego_fica_apagada_sem_a_faixa_ligar() -> None:
    gatilho = exp.OpcaoDaJanela(mod=MOD, id="gatilho", rotulo="Gatilho", tipo="ligado",
                                valor=True, grupo="Gatilho", desligada="Desligado")
    batida = exp.OpcaoDaJanela(mod=MOD, id="batida", rotulo="Batida", tipo="ligado",
                               valor=True, grupo="Gatilho")
    estado = {"ligado": True, "leituras": [{"opcao": "gatilho", "cego": True,  # (noqa-acento)
                                            "frase": "Sem gatilho adaptativo"}]}
    html = exp.modificacao_miolo_html("Toque", [gatilho, batida], mod=MOD, agora=("linhas",),
                                      estado=estado)
    bolinha = re.search(r'<i class="mj-bolinha([^"]*)"[^>]*data-dica="([^"]*)"', html)
    assert bolinha and bolinha.group(1) == " on sem-agir", html
    assert bolinha.group(2) == "Gatilho: Ligado, sem agir. Sem gatilho adaptativo"
    assert 'class="mj-da-chave apagada"' in html and "mj-aba-faixa" not in html
    html = exp.modificacao_miolo_html("Toque", [gatilho, batida], mod=MOD, agora=("linhas",),
                                      estado={"ligado": True})
    assert 'class="mj-bolinha on"' in html and 'class="mj-da-chave"' in html


def test_a_frase_do_estado_e_a_dica_da_chave_sao_as_da_extensao(
        lar: Any, ctx: Any, capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.cli import cmd_mod
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07
    from hefesto_dualsense4unix.mods import instalador, supervisor

    sem = Manifesto.model_validate({**_bruto(), "opcoes": TODAS})  # (noqa-acento)
    com = Manifesto.model_validate({**_bruto(), "opcoes": TODAS,  # (noqa-acento)
                                    "agora": ["conexoes"]})  # (noqa-acento)
    casa = o_que_a_permissao_deixa(ESTADO)
    assert casa != FRASE_DO_ESTADO_SEM_APARELHO
    assert o_que_a_permissao_deixa(ESTADO, sem) == FRASE_DO_ESTADO_SEM_APARELHO
    assert o_que_a_permissao_deixa(ESTADO, com) == casa
    assert supervisor.frase_do_pedido(ESTADO, sem) == FRASE_DO_ESTADO_SEM_APARELHO
    entrada = types.SimpleNamespace(id="toque", ligada=False, espera_o_sim=True, aceitas=[],
                                    aviso_aceito=None)
    a07._MEXIDA.frases.pop("toque", None)
    assert FRASE_DO_ESTADO_SEM_APARELHO in a07._frases_guardadas(sem, entrada)
    monkeypatch.setattr(instalador, "aceitos_de", lambda _e: [])
    assert FRASE_DO_ESTADO_SEM_APARELHO in instalador.o_que_a_atualizacao_espera(
        entrada, sem)  # type: ignore[arg-type]
    cmd_mod._mostrar_permissoes([ESTADO], sem)
    assert FRASE_DO_ESTADO_SEM_APARELHO in capsys.readouterr().out.replace("\n", " ")
    topo = exp.chave_da_extensao_html(MOD, True, "Liga o clique pelo controle")
    assert 'data-dica="Liga o clique pelo controle"' in topo
    assert 'aria-label="Liga o clique pelo controle"' in topo
    assert f'data-dica="{exp.DICA_DA_CHAVE_DESLIGADA}"' in exp.chave_da_extensao_html(MOD, False)


def _abrir(janela: Any, estado: dict[str, Any]) -> tuple[Any, _Ponte]:
    a07, instalar, abrir = janela
    instalar(MOD, opcoes=copy.deepcopy(TODAS), **MAIS)
    ponte = _Ponte(estado)
    abrir(ponte)
    return a07, ponte


def _pintura(a07: Any, ctx: Any) -> str:
    return exp.janela_pintada(a07._a_pintura_agora(ctx)["blocos"])


def test_a_janela_do_auto_clique_tem_a_coluna_a_mao_a_dica_e_a_faixa(
        janela: Any, ctx: Any) -> None:
    a07, _ponte = _abrir(janela, _vivo(["r2"], ["l2"]))
    html = _pintura(a07, ctx)
    assert '<div class="ja-agora" id="mod-agora">' in html
    assert 'data-mao="direita"' in html and 'data-apertados="r2"' in html
    assert 'data-dica="Liga o clique pelo controle"' in html
    faixa = re.search(r'<div class="mj-faixa mj-ao-vivo" data-alvo="ao_vivo" data-teto="12" '
                      r'data-topo="30">.*?</div>\s*</div>', html, re.S)
    assert faixa, "a faixa «Ao vivo» com o teto do «Chega a»"
    assert 'data-gesto="clicar-no-alvo" data-v="toque:ao_vivo"' in faixa.group(0)
    assert 'data-gesto="zerar-o-alvo" data-v="toque:ao_vivo"' in faixa.group(0)
    assert a07.clicar_no_alvo(ctx, {"v": "toque:ao_vivo"}, _ponte) is None
    assert a07.zerar_o_alvo(ctx, {"v": "toque:ao_vivo"}, _ponte) is None
    assert _ponte.chamadas == [], "o alvo é da tela: não pede nada ao serviço"


_ABRIR = """(function(endereco, h){
  location.hash = endereco;
  window.__hef.pintar({blocos: {'#mod-janela': h}});
  return document.querySelector('#mod-janela .mj-ao-vivo') ? 'ok' : 'sem a faixa';
})(%s, %s)"""
_REPINTAR = "(function(h){ window.__hef.pintar({blocos: {'#mod-janela': h}}); return 'ok'; })(%s)"
_CLICAR = """(function(n){
  const alvo = document.querySelector('#mod-janela .mj-av-alvo');
  for (let i = 0; i < n; i++) alvo.dispatchEvent(new MouseEvent('click', {bubbles: true}));
  for (let v = 1; v <= window.__hef.voo; v++) window.__hef.voltouDoVoo(v);
  return document.querySelector('#mod-janela .mj-av-conta').textContent;
})(%d)"""
_ZERAR = """(function(){
  document.querySelector('#mod-janela .mj-av-zerar').dispatchEvent(
    new MouseEvent('click', {bubbles: true}));
  return document.querySelector('#mod-janela .mj-av-conta').textContent;
})()"""
_LER = """(function(){
  const j = document.getElementById('mod-janela');
  const caixa = j.closest('.tn-cx') || j;
  const ys = (j.querySelector('.mj-av-curva').getAttribute('points') || '').split(' ')
    .filter(Boolean).map(p => parseFloat(p.split(',')[1]));
  const ds = j.querySelector('.cv-lugar svg');
  return JSON.stringify({conta: j.querySelector('.mj-av-conta').textContent,
    menor_y: ys.length ? Math.min.apply(null, ys) : null,
    teto_y: j.querySelector('.mj-av-linha-teto').getAttribute('y1'),
    altura: caixa.getBoundingClientRect().height,
    rola: caixa.scrollHeight > caixa.clientHeight + 1,
    apertado: ds ? [...ds.querySelectorAll('.cv-apertado')].map(g => g.id) : null,
    outro: ds ? ds.querySelector('#mp-l2').classList.contains('cv-outro-lado') : null});
})()"""


def test_no_webkit_o_alvo_conta_sobe_a_trilha_e_o_tique_nao_zera(
        janela: Any, ctx: Any, lar: Any, pagina_fresca: pathlib.Path) -> None:
    from hefesto_dualsense4unix.interface import hefesto_vivo
    from hefesto_dualsense4unix.mods import opcoes
    from hefesto_dualsense4unix.mods.manifesto import ler_manifesto

    a07, _ponte = _abrir(janela, _vivo(["r2"], ["l2"]))
    antes = _pintura(a07, ctx)
    opcoes.guardar(ler_manifesto(lar.codigo / MOD, exigir_api=False), "chega_a", 20, lar)
    a07._montar_a_janela_da_extensao(MOD)
    depois = _pintura(a07, ctx)
    assert 'data-teto="20"' in depois
    casos = {}
    for w, h in ((1212, 809), (940, 809)):
        casos[str(w)] = (w, h, [
            ["js", hefesto_vivo.BOOTSTRAP],
            ["js", _ABRIR % (json.dumps("#modificacao"), json.dumps(antes))],  # (noqa-acento)
            ["espera", 0.3], ["js", _LER], ["js", _CLICAR % 3], ["espera", 0.6], ["js", _LER],
            ["js", _REPINTAR % json.dumps(depois)], ["espera", 0.3], ["js", _LER],
            ["js", _ZERAR]])
    for caso, r in no_webkit(pagina_fresca, casos).items():
        assert r[1] == "ok", (caso, r[1])
        parado, contado, repintado = (json.loads(x) for x in (r[2], r[4], r[6]))
        assert parado["altura"] <= 717 and not parado["rola"], (caso, parado)
        assert parado["apertado"] == ["mp-r2"] and parado["outro"] is True, (caso, parado)
        assert r[3] == "3" and contado["conta"] == "3", (caso, r[3], contado)
        assert contado["menor_y"] is not None and contado["menor_y"] < 31, (
            caso, "a trilha sobe", contado)
        assert repintado["conta"] == "3", (caso, "o tique não zera a conta", repintado)
        assert float(repintado["teto_y"]) < float(parado["teto_y"]), (
            caso, "a linha segue o «Chega a»", parado, repintado)
        assert r[7] == "0", (caso, "o «Zerar» volta a 0", r[7])


def test_o_alvo_e_a_busca_dos_jogos_tem_classe_que_nenhuma_outra_peca_usa() -> None:
    fonte = pathlib.Path(exp.__file__).read_text(encoding="utf-8")
    faixa = exp.faixa_do_alvo_html(
        exp.OpcaoDaJanela(mod=MOD, id="ao_vivo", rotulo="Ao vivo", tipo="alvo", valor=None),
        None, False)
    lista = exp._jogos_marcados(exp.OpcaoDaJanela(
        mod=MOD, id="jogos", rotulo="Jogos", tipo="jogos", valor=[], so_os_marcados=True))
    alvo = re.search(r'class="([^"]+)" data-gesto="clicar-no-alvo"', faixa)
    busca = re.search(r'<input class="([^"]+)"[^>]*data-gesto="acrescentar-jogo"', lista)
    assert alvo and busca
    proprias = (set(alvo.group(1).split()) | set(busca.group(1).split())) - {"cj-busca"}
    for classe in sorted(proprias):
        vezes = len(re.findall(rf"(?<![\w-]){re.escape(classe)}(?![\w-])", fonte))
        assert vezes == 1, f"a classe {classe} aparece {vezes} vezes no desenho da janela"
        assert re.search(rf"#mod-janela \.{re.escape(classe)}\b", exp.CSS), classe
