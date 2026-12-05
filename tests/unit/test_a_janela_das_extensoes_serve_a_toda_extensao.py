"""A janela das extensões tem alvo de clique, contraste e dica que servem a toda extensão.

D-0312-A-DICA-DA-CHAVE-DA-EXTENSAO-NAO-FALA-DE-APARELHO (por delegação, a validar). Antes: a
bolinha da aba tinha 18 por 24 px, o forte apagado dava 2,47:1 e as dicas falavam de aparelhos.
MORDIDAS: ``width:18px`` de volta na ``.mj-bolinha`` reprova a largura e o ponto a 11 px; a regra
``#mod-janela .btn.mj-acao.forte.apagado`` arrancada reprova o contraste; cada frase de antes
devolvida reprova o próprio caso.
"""

from __future__ import annotations

import json
import pathlib
import re
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    ctx,
    lar,
)
from tests.unit.test_a_janela_da_extensao_age_e_gere_os_aparelhos import (  # noqa: F401
    VIVO,
    janela,
)
from tests.unit.test_a_linha_sem_aparelho_fica_a_direita_do_parear import (  # noqa: F401
    montada,
    no_webkit,
    pagina_fresca,
)
from tests.unit.test_a_lista_da_janela_configurar_nao_pula_ao_clicar_um_efeito import (
    ENDERECO,
)

VISTAS = ((1212, 809), (1918, 840))
PISO_DO_DESTAQUE = 3.0

_OP, _AC = exp.OpcaoDaJanela, exp.AcaoDaJanela
OPCOES = (
    _OP("x", "cliques", "Cliques", "ligado", True, grupo="Cliques"),
    _OP("x", "cps", "Cliques por segundo", "deslizante", 10, grupo="Cliques", minimo=1, maximo=20),
    _OP("x", "som", "Som", "ligado", False, grupo="Som"),
    _OP("x", "volume", "Volume", "deslizante", 40, grupo="Som", maximo=100),
)
ACOES = (_AC("testar", "Testar"), _AC("atualizar", "Atualizar"))


def sem_aparelho(**campos: Any) -> str:
    """A janela de uma extensão sem aparelho, com a forma do Auto-clique: chave, ações, «Agora»."""
    return exp.modificacao_miolo_html("Auto", OPCOES, mod="x", agora=("linhas",), estado={},
                                      acoes=ACOES, **campos)


def _frases(html: str) -> list[str]:
    texto = re.sub(r"<[^>]+>", " ", html)
    atributos = re.findall(r'(?:data-dica|aria-label)="([^"]*)"', html)
    return [texto, *atributos]


@pytest.mark.parametrize("campos", [{"chave": True}, {"chave": False}, {"parar_tudo": True}],
                         ids=["ligada", "desligada", "parar-tudo"])
def test_a_janela_sem_aparelho_nao_fala_de_aparelho(campos: dict[str, Any]) -> None:
    """D-0312-A-DICA-DA-CHAVE-DA-EXTENSAO-NAO-FALA-DE-APARELHO: a chave do topo e o «Parar tudo»
    sem aparelho."""
    html = sem_aparelho(**campos)
    assert "ja-chave" in html or "ja-parar" in html, "o topo não tem a chave nem o «Parar tudo»"
    falam = [f for f in _frases(html) if "aparelho" in f.lower()]
    assert falam == [], falam


@pytest.mark.parametrize("ligada", [True, False])
def test_a_chave_da_janela_de_tema_nao_fala_de_aparelho(ligada: bool) -> None:
    """D-0312-A-DICA-DA-CHAVE-DA-EXTENSAO-NAO-FALA-DE-APARELHO: a janela de tema lê a mesma
    chave do topo (``chave_da_extensao_html``)."""
    html = exp.chave_da_extensao_html("tema", ligada)
    assert [f for f in _frases(html) if "aparelho" in f.lower()] == [], html


def test_a_frase_da_permissao_do_estado_so_fala_de_aparelho_se_houver() -> None:
    """D-0312-A-DICA-DA-CHAVE-DA-EXTENSAO-NAO-FALA-DE-APARELHO: a permissão do estado fala de
    aparelho só «se houver»."""
    from hefesto_dualsense4unix.mods.manifesto import o_que_a_permissao_deixa

    frase = o_que_a_permissao_deixa("publicar:acessorios.estado")
    assert "aparelho" in frase, frase
    assert frase.index("se houver") < frase.index("aparelho"), frase


_ABRIR = """(function(endereco, h){
  if (!document.getElementById('mod-janela')) return 'a página não tem a janela #mod-janela';
  location.hash = endereco;
  window.__hef.pintar({blocos: {'#mod-janela': h}});
  return 'ok';
})(%s, %s)"""

_LER = r"""(function(){
  const j = document.getElementById('mod-janela');
  const rgba = s => { const m = s.match(/[\d.]+/g).map(Number);
    return [m[0], m[1], m[2], m.length > 3 ? m[3] : 1]; };
  const sobre = (c, f) => [0, 1, 2].map(i => c[i] * c[3] + f[i] * (1 - c[3]));
  const canal = x => { x /= 255;
    return x <= .03928 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4); };
  const lum = c => { const v = c.map(canal);
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
  const razao = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
    return (x + .05) / (y + .05); };
  const fundo = e => { for (let p = e.parentElement; p; p = p.parentElement) {
      const c = rgba(getComputedStyle(p).backgroundColor); if (c[3] >= 1) return c.slice(0, 3); }
    return [255, 255, 255]; };
  const contraste = b => {
    const cs = getComputedStyle(b), f = fundo(b), op = parseFloat(cs.opacity);
    const caixa = sobre(rgba(cs.backgroundColor), f), letra = sobre(rgba(cs.color), caixa);
    const mistura = c => c.map((x, i) => x * op + f[i] * (1 - op));
    return razao(mistura(letra), mistura(caixa)); };
  const visivel = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const bolinhas = [...j.querySelectorAll('.mj-bolinha')].filter(visivel).map(b => {
    const r = b.getBoundingClientRect(), p = getComputedStyle(b, '::before');
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2, rot = b.closest('label');
    const acerta = dx => { const e = document.elementFromPoint(cx + dx, cy);
      return !!e && (e === b || b.contains(e)); };
    const antes = rot ? rot.getBoundingClientRect().width : null;
    const velha = b.getAttribute('style');
    b.setAttribute('style', 'width:18px;margin:0');
    const largura_de_antes = rot ? rot.getBoundingClientRect().width : null;
    const r18 = b.getBoundingClientRect();
    if (velha === null) b.removeAttribute('style'); else b.setAttribute('style', velha);
    return {w: r.width, h: r.height, pw: parseFloat(p.width), ph: parseFloat(p.height),
      esquerda: acerta(-11), direita: acerta(11), rotulo: antes, rotulo_de_antes: largura_de_antes,
      centro: cx, centro_de_antes: r18.left + r18.width / 2};
  });
  const fileira = [...j.querySelectorAll('.btn.mj-acao')]
    .filter(b => visivel(b) && b.textContent.trim())
    .map(b => { const r = b.getBoundingClientRect();
      return {texto: b.textContent.trim(), forte: b.classList.contains('forte'),
        apagado: b.classList.contains('apagado'), contraste: contraste(b),
        w: r.width, h: r.height}; });
  return JSON.stringify({bolinhas: bolinhas, btns: fileira});
})()"""


def _medir(pagina: pathlib.Path, janelas: dict[str, str]) -> dict[str, dict[str, Any]]:
    from hefesto_dualsense4unix.interface import hefesto_vivo

    casos = {f"{nome}-{w}x{h}": (w, h, [
        ["js", hefesto_vivo.BOOTSTRAP], ["js", _ABRIR % (json.dumps(ENDERECO), json.dumps(html))],
        ["espera", 0.3], ["js", _LER]]) for nome, html in janelas.items() for w, h in VISTAS}
    lidos = no_webkit(pagina, casos)
    print(json.dumps(lidos, ensure_ascii=False))
    medidas = {}
    for caso, (_boot, abriu, lido) in lidos.items():
        assert abriu == "ok", (caso, abriu)
        medidas[caso] = json.loads(lido)
    return medidas


def test_no_webkit_a_bolinha_tem_alvo_de_24_px_e_o_rotulo_nao_cresce(
        janela: Any, pagina_fresca: pathlib.Path) -> None:  # noqa: F811
    medidas = _medir(pagina_fresca, {"sem-aparelho": sem_aparelho(chave=True),
                                     "com-aparelhos": montada(janela, VIVO)})
    for caso, lido in medidas.items():
        assert lido["bolinhas"], (caso, "nenhuma bolinha visível")
        for b in lido["bolinhas"]:
            assert min(b["w"], b["h"]) >= 24, (caso, "o alvo da bolinha é menor que 24 px", b)
            assert b["pw"] == b["ph"] == 8, (caso, "o ponto não é de 8 px", b)
            assert b["esquerda"] and b["direita"], (caso, "o clique a 11 px do centro cai fora", b)
            if b["rotulo"] is not None:
                assert abs(b["rotulo"] - b["rotulo_de_antes"]) < 0.5, (caso, "o rótulo mudou", b)
                assert abs(b["centro"] - b["centro_de_antes"]) < 0.5, (caso, "o ponto andou", b)


def test_no_webkit_o_forte_apagado_se_le_como_todo_apagado(
        pagina_fresca: pathlib.Path) -> None:  # noqa: F811
    medidas = _medir(pagina_fresca, {"ligada": sem_aparelho(chave=True),
                                     "desligada": sem_aparelho(chave=False)})
    for w, h in VISTAS:
        acesos = {a["texto"]: a for a in medidas[f"ligada-{w}x{h}"]["btns"]}
        apagados = {a["texto"]: a for a in medidas[f"desligada-{w}x{h}"]["btns"]}
        assert any(a["forte"] for a in apagados.values()), apagados
        for texto, apagado in apagados.items():
            aceso = acesos[texto]
            assert apagado["apagado"] and not aceso["apagado"], (texto, apagado, aceso)
            assert apagado["contraste"] >= PISO_DO_DESTAQUE, (w, texto, apagado["contraste"])
            assert apagado["contraste"] < aceso["contraste"], (w, texto, apagado, aceso)
            caixas = ((apagado["w"], apagado["h"]), (aceso["w"], aceso["h"]))
            assert caixas[0] == caixas[1], (w, texto, "a caixa pulou", caixas)
