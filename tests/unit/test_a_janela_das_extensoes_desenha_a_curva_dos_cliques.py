from __future__ import annotations

import copy
import json
import pathlib
import re
from typing import Any

import pytest
from pydantic import ValidationError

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
from tests.unit.test_a_janela_das_extensoes_desenha_os_botoes_que_viram_acao import (
    _ABRIR,
    VISTAS,
)
from tests.unit.apoio_a_linha_sem_aparelho_fica_a_direita_do_parear import (  # noqa: F401
    no_webkit,
    pagina_fresca,
)
from tests.unit.apoio_a_opcao_da_extensao_tem_dica_e_unidade import (
    ARRANJO,
    AUTO,
    DA_JANELA,
    PAR,
    _faixa,
)

RITMOS = {"Suave": {"cps_inicio": 2, "cps_teto": 8, "tempo_ate_o_teto": 5, "curso_ate_o_teto": 7},
          "Médio": {"cps_inicio": 4, "cps_teto": 15, "tempo_ate_o_teto": 3,
                    "curso_ate_o_teto": 5},
          "Rápido": {"cps_inicio": 10, "cps_teto": 30, "tempo_ate_o_teto": 1,
                     "curso_ate_o_teto": 4}}
CURVA = {"id": "ritmo", "rotulo": "Ritmo", "tipo": "curva", "grupo": "Auto-clique",
         "eixo": "acelera", "inicio": "cps_inicio", "teto": "cps_teto",
         "tempo": "tempo_ate_o_teto", "curso": "curso_ate_o_teto", "conjuntos": RITMOS}
CURSO = _faixa("curso_ate_o_teto", "Curso", (1, 10, 1, 5), degraus=10,
               aparece_com={"acelera": "Pela força"})


def _opcoes() -> list[dict[str, Any]]:
    lista = copy.deepcopy(PAR)
    lista[3]["aparece_com"] = {"acelera": "Pelo tempo"}
    return [*copy.deepcopy(DA_JANELA), lista[0], copy.deepcopy(CURVA), *lista[1:],
            copy.deepcopy(CURSO)]


def _manifesto(lista: list[dict[str, Any]] | None = None) -> Manifesto:
    return Manifesto.model_validate({
        "id": AUTO, "nome": "Auto-clique", "versao": "1.0.0", "api": ">=2,<3",  # (noqa-acento)
        "licenca": "MIT", "tipos": ["processo"], "processo": {"executar": ["python3", "x.py"]},
        "permissoes": ["publicar:acessorios.estado"],  # (noqa-acento)
        "opcoes": lista if lista is not None else _opcoes(), **ARRANJO})  # (noqa-acento)


def test_a_curva_do_rascunho_passa_com_os_ritmos() -> None:
    curva = next(o for o in _manifesto().opcoes if o.id == "ritmo")
    assert list(curva.ritmos) == ["Suave", "Médio", "Rápido"]
    assert curva.ritmos["Médio"]["cps_teto"] == 15


def _torta(como: str) -> list[dict[str, Any]]:
    lista = _opcoes()
    curva = next(o for o in lista if o["id"] == "ritmo")
    if como == "fora-da-faixa":
        curva["conjuntos"]["Rápido"]["cps_teto"] = 40
    elif como == "teto-escolha":
        curva["teto"] = "acelera"
    elif como == "cruza":
        curva["conjuntos"]["Suave"]["cps_inicio"] = 9
    elif como == "sem-o-par":
        for o in lista:
            o.pop("nunca_acima_de", None)
            o.pop("nunca_abaixo_de", None)
    elif como == "eixo":
        curva["eixo"] = "cps_inicio"
    return lista


@pytest.mark.parametrize(("como", "frase"), [
    ("fora-da-faixa", "fora da faixa"), ("teto-escolha", "'acelera' não é um deslizante"),
    ("cruza", "cruza o par"), ("sem-o-par", "não são um par"), ("eixo", "não é uma escolha")])
def test_a_curva_torta_recusa_com_o_id(como: str, frase: str) -> None:
    with pytest.raises(ValidationError, match="ritmo") as recusa:
        _manifesto(_torta(como))
    assert frase in str(recusa.value), str(recusa.value)


def _abrir(janela: Any, estado: dict[str, Any] | None = None) -> tuple[Any, _Ponte, str]:
    a07, instalar, abrir = janela
    instalar(mod_id=AUTO, opcoes=_opcoes(), **ARRANJO)
    a07._MEXIDA.limpar()
    a07._MEXIDA.aba = "Auto-clique"
    ponte = _Ponte(estado or {})
    return a07, ponte, exp.janela_pintada(abrir(ponte, mod_id=AUTO)["blocos"])


def _pintura(a07: Any, ctx: Any) -> str:
    return exp.janela_pintada(a07._a_pintura_agora(ctx)["blocos"])


def _pega(html: str, papel: str) -> tuple[float, float]:
    achado = re.search(rf'class="mj-pega" data-papel="{papel}"[^>]*style="left:([\d.]+)%;'
                       r'top:([\d.]+)%"', html)
    assert achado, f"sem a pega {papel}"
    return float(achado.group(1)), float(achado.group(2))


def _aceso(html: str) -> list[str]:
    return re.findall(rf'class="on" aria-pressed="true" data-gesto="{exp.GESTO_DA_OPCAO}" '
                      rf'data-v="{AUTO}:ritmo:([^"]+)"', html)


def test_o_desenho_poe_as_pegas_nos_valores_e_substitui_os_deslizantes(
        janela: Any, ctx: Any) -> None:
    a07, ponte, html = _abrir(janela)
    assert _pega(html, "inicio") == (0, round(100 - 4 / 30 * 100, 2))
    assert _pega(html, "teto") == (30, 50)
    assert ">15 /s · 3 s</span>" in html and ">4 /s</span>" in html
    for movido in ("cps_inicio", "cps_teto", "tempo_ate_o_teto"):
        assert f'id="mod-op-{movido}"' not in html, movido
        assert f'data-v="{AUTO}:{movido}" aria-label' in html, "a pega grava pelo deslizante"
    assert re.findall(r'class="mj-pega" data-papel="\w+" ([^ ]+) ', html) == [
        'aria-hidden="true"'] * 2, "o leitor de tela acha só as entradas que o teclado mexe"
    assert 'id="mod-op-acelera"' in html, "o eixo segue como linha"
    assert ">Tempo</span>" in html and ">2,5 s</span>" in html
    assert _aceso(html) == ["Médio"]
    a07.guardar_opcao_da_modificacao(ctx, {"v": f"{AUTO}:acelera", "valor": "Pela força",
                                           "evento": "change"}, ponte)
    forca = _pintura(a07, ctx)
    assert ">Força do gatilho</span>" in forca
    assert all(f">{m}</span>" in forca for m in ("Solto", "Meio", "Fundo"))
    assert _pega(forca, "inicio")[0] == 10 and _pega(forca, "teto")[0] == 50
    assert ">15 /s · 5/10</span>" in forca


def test_o_alto_do_desenho_e_o_maximo_que_o_estado_publica(janela: Any) -> None:
    _a07, _ponte, html = _abrir(janela, {"maximos": {"cps_teto": 20}})
    assert re.search(r'<div class="mj-cv-ty">.*?<span style="bottom:100.00%">20</span>', html)
    assert _pega(html, "teto") == (30, 25)
    assert 'data-papel="teto" min="1" max="20"' in html


def test_o_ritmo_grava_os_numeros_dele_e_o_chip_aceso_segue_os_valores(
        janela: Any, ctx: Any, lar: Any) -> None:
    from hefesto_dualsense4unix.mods.manifesto import ler_manifesto

    a07, ponte, _html = _abrir(janela)
    m = ler_manifesto(lar.codigo / AUTO, exigir_api=False)
    a07.guardar_opcao_da_modificacao(ctx, {"v": f"{AUTO}:ritmo:Rápido", "evento": "click",
                                           "tipo": "button"}, ponte)
    agora = opcoes.ler(m, lar)
    assert [agora[k] for k in RITMOS["Rápido"]] == [10, 30, 1, 4]
    assert _aceso(_pintura(a07, ctx)) == ["Rápido"]
    a07.guardar_opcao_da_modificacao(ctx, {"v": f"{AUTO}:ritmo:Suave", "evento": "click",
                                           "tipo": "button"}, ponte)
    agora = opcoes.ler(m, lar)
    assert [agora[k] for k in RITMOS["Suave"]] == [2, 8, 5, 7], "o par não mexe no ritmo"
    a07.guardar_opcao_da_modificacao(ctx, {"v": f"{AUTO}:ritmo:Médio", "evento": "click",
                                           "tipo": "button"}, ponte)
    assert _aceso(_pintura(a07, ctx)) == ["Médio"]
    for v, valor in ((f"{AUTO}:cps_teto", "20"), (f"{AUTO}:tempo_ate_o_teto", "4")):
        a07.guardar_opcao_da_modificacao(ctx, {"v": v, "valor": valor, "evento": "change"}, ponte)
    assert _aceso(_pintura(a07, ctx)) == [], "depois do arrasto nenhum ritmo fica aceso"


_ARRASTAR = """(function(){
  window.__mudou = [];
  addEventListener('change', e => { const d = e.target.dataset || {};
    if (d.papel) window.__mudou.push([d.gesto, d.v, e.target.value]); }, true);
  const j = document.getElementById('mod-janela');
  const p = j.querySelector('.mj-pega[data-papel="teto"]');
  const anel = papel => getComputedStyle(j.querySelector('.mj-pega[data-papel="' + papel + '"]'),
    '::before').boxShadow !== 'none';
  const foco = ['inicio', 'x'].map(papel => {
    j.querySelector('.mj-cv-in[data-papel="' + papel + '"]').focus();
    const lido = [anel('inicio'), anel('teto')];
    document.activeElement.blur();
    return lido; });
  const caixa = j.querySelector('.mj-cv-plot').getBoundingClientRect();
  const r = p.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  const ev = (t, cx, cy) => p.dispatchEvent(new PointerEvent(t, {bubbles: true, cancelable: true,
    pointerId: 1, clientX: cx, clientY: cy, isPrimary: true}));
  ev('pointerdown', x, y);
  ev('pointermove', caixa.left + caixa.width * 0.6, caixa.top + caixa.height * (1 - 24 / 30));
  ev('pointerup', caixa.left + caixa.width * 0.6, caixa.top + caixa.height * (1 - 24 / 30));
  const tela = j.querySelector('.mj-abas > input:checked + label + .mj-tela');
  const cx = j.closest('.tn-cx') || j;
  return JSON.stringify({foco: foco, mudou: window.__mudou, acesos: j.querySelectorAll(
      '.mj-curva-sec .mj-chips button.on').length,
    numero: j.querySelector('.mj-cv-num[data-papel="teto"]').textContent,
    altura: cx.getBoundingClientRect().height, rola: cx.scrollHeight > cx.clientHeight + 1,
    rola_a_tela: tela ? tela.scrollHeight > tela.clientHeight + 1 : null});
})()"""


def test_no_webkit_arrastar_a_pega_do_teto_grava_o_teto_e_o_tempo_sem_rolar(
        janela: Any, ctx: Any, pagina_fresca: pathlib.Path) -> None:
    from hefesto_dualsense4unix.interface import hefesto_vivo

    _a07, _ponte, html = _abrir(janela)
    casos = {f"{w}": (w, h, [
        ["js", hefesto_vivo.BOOTSTRAP],
        ["js", _ABRIR % (json.dumps("#modificacao"), json.dumps(html),  # (noqa-acento)
                         json.dumps("Auto-clique"))],
        ["espera", 0.5], ["js", _ARRASTAR]]) for w, h in VISTAS}
    lidos = no_webkit(pagina_fresca, casos)
    print(json.dumps(lidos, ensure_ascii=False))
    for caso, r in lidos.items():
        assert r[1] == "ok", (caso, r[1])
        medida = json.loads(r[2])
        assert medida["mudou"] == [[exp.GESTO_DA_OPCAO, f"{AUTO}:cps_teto", "24"],
                                   [exp.GESTO_DA_OPCAO, f"{AUTO}:tempo_ate_o_teto", "6"]], medida
        assert medida["acesos"] == 0 and medida["numero"] == "24 /s · 6 s", medida
        assert medida["foco"] == [[True, False], [False, True]], "o foco do teclado acende a pega"
        assert medida["altura"] <= 717 and not medida["rola"], (caso, medida)
        assert medida["rola_a_tela"] is False, (caso, medida)
