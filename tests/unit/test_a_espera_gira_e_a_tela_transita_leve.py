"""A espera gira em vez de falar, e as transições da casa só movem o que o compositor move.

O giratório SVG de `movimento_da_casa` substitui a frase da espera da primeira pintura (01/12/2026).
MORDIDAS (medidas): sem o `folha_do_movimento(...)` na folha, seis réguas reprovam; o giro em
catraca, a de C sem catraca; sem a janela do Modo imersão na lista, as da janela que nasce
aberta; o degrau sem o prefixo ou o roteiro sem a classe do movimento, a do WebKit dos quadros;
`color` num quadro, a do compositor; a chegada com `both` no lugar de `backwards`, a do Diagnóstico
da 08 (o véu preso no quadro, 1140x416 em vez da tela).
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import folha_da_casa as fc
from hefesto_dualsense4unix.interface import movimento_da_casa as mv

RAIZ = Path(__file__).resolve().parents[2]
PAGINAS = RAIZ / "src" / "hefesto_dualsense4unix" / "interface" / "paginas"  # (noqa-acento)

LEVES = {"opacity", "transform", "translate", "scale", "transform-origin"}

_KEYFRAMES = re.compile(r"@keyframes\s+([\w-]+)\s*\{((?:[^{}]*\{[^{}]*\})*)\s*\}")
_QUADRO = re.compile(r"\{([^{}]*)\}")


def _propriedades(corpo: str) -> set[str]:
    return {d.split(":", 1)[0].strip() for q in _QUADRO.findall(corpo)
            for d in q.split(";") if d.strip()}


def _dentro_do_movimento(folha: str) -> str:
    marca = "@media (prefers-reduced-motion:no-preference){"
    assert folha.count(marca) == 1, "o movimento tem de morar num bloco só, o de quem aceita"
    return folha[folha.index(marca) + len(marca):]


def test_a_folha_do_produto_traz_o_giratorio_sem_frase() -> None:
    folha = fc.FOLHA_DA_CASA
    assert fc.CLASSE_DA_ESPERA in fc.CLASSES_QUE_GIRAM
    assert mv.folha_do_movimento(mv.DIRECAO_DA_CASA, fc.CLASSES_QUE_GIRAM,
                                 fc.CLASSE_DA_ESPERA) in folha
    for classe in fc.CLASSES_QUE_GIRAM:
        regra = re.search(rf"\.{classe} body::after[^{{}}]*\{{([^{{}}]*)\}}", folha)
        assert regra, f"a espera `{classe}` perdeu o giratório"
        assert 'content:""' in regra.group(1), "o giratório não leva frase"
        assert "data:image/svg+xml," in regra.group(1)
    assert "Esperando o Hefesto" not in folha
    assert {fc.CLASSE_SEM_RESPOSTA, fc.CLASSE_DO_CARREGANDO} <= set(fc.CLASSES_QUE_GIRAM)


def test_o_giratorio_da_casa_e_o_analogico_sem_catraca() -> None:
    """Escolha de 01/12/2026: o giratório de C, o resto de A, e nada aos trancos."""
    casa = mv.DIRECOES[mv.DIRECAO_DA_CASA]
    assert casa.giro == mv.GIRO_DO_ANALOGICO
    assert (casa.chegada_de, casa.acende_de, casa.janela_de) == (
        mv.ANEL.chegada_de, mv.ANEL.acende_de, mv.ANEL.janela_de)
    gira = dict(_KEYFRAMES.findall(mv.folha_do_movimento(casa.chave, ("x",))))["hef-gira"]
    assert len(_QUADRO.findall(gira)) == 1, f"o giro anda aos trancos: {gira}"


def test_o_movimento_so_vive_na_janela_que_espera_a_pintura() -> None:
    """Fora do giratório, toda regra que se move pede a classe que o roteiro da espera põe."""
    from hefesto_dualsense4unix.interface import janela as pt

    assert f"classList.add('{mv.CLASSE_DO_MOVIMENTO}')" in pt.ROTEIRO_DA_ESPERA
    dentro = _dentro_do_movimento(fc.FOLHA_DA_CASA)
    dentro = re.sub(r"@keyframes\s+[\w-]+\s*\{(?:[^{}]*\{[^{}]*\})*\s*\}", "", dentro)
    for seletor in re.findall(r"([^{}]+)\{[^{}]*\}", dentro):
        for parte in re.split(r",(?![^()]*\))", seletor):
            if "body::after" in parte:
                continue
            assert parte.strip().startswith(f"html.{mv.CLASSE_DO_MOVIMENTO}"), parte


@pytest.mark.parametrize("chave", sorted(mv.DIRECOES))
def test_so_se_anima_o_que_o_compositor_move(chave: str) -> None:
    folha = mv.folha_do_movimento(chave, (fc.CLASSE_DA_ESPERA,))
    quadros = dict(_KEYFRAMES.findall(folha))
    assert {"hef-gira", "hef-chega", "hef-sublinha", "hef-acende", "hef-abre"} <= set(quadros)
    for nome, corpo in quadros.items():
        pesadas = _propriedades(corpo) - LEVES
        assert not pesadas, f"{chave}: @keyframes {nome} anima {pesadas}, que repinta"
    for lista in re.findall(r"transition:([^;}]*)", folha):
        props = {p.split()[0] for p in lista.split(",")}
        assert props <= {"opacity", "display"}, f"{chave}: transição de {props}"


@pytest.mark.parametrize("chave", sorted(mv.DIRECOES))
def test_o_movimento_e_curto_e_so_com_quem_aceita(chave: str) -> None:
    folha = mv.folha_do_movimento(chave, (fc.CLASSE_DA_ESPERA,))
    fora = folha[:folha.index("@media (prefers-reduced-motion:no-preference){")]
    assert "hef-gira" not in fora and "transition" not in fora, (
        "o que se move fora do bloco de quem aceita movimento roda com `reduce`")
    dentro = _dentro_do_movimento(folha)
    for nome, ms in re.findall(r"animation:(hef-(?!gira)[\w-]+) (\d+)ms", dentro):
        assert 120 <= int(ms) <= 250, f"{chave}: {nome} dura {ms} ms"
    for ms in re.findall(r"transition:opacity (\d+)ms", dentro):
        assert 120 <= int(ms) <= 250


def test_a_chegada_da_aba_da_casa_acaba_cedo() -> None:
    """Sem composição, cada quadro de qualquer animação da chegada repinta o miolo inteiro.

    Medido em 01/12/2026 (WebKit sem GPU, 30 chegadas em 01, 04 e 08): 380 ms de chegada custavam
    +127 ms de processador por aba; 250 ms, +89 ms.
    """
    casa = mv.DIRECOES[mv.DIRECAO_DA_CASA]
    fim = max(casa.chegada_ms + 4 * casa.degrau_ms, casa.sublinha_ms, casa.acende_ms)
    assert fim <= mv.JANELA_DA_CHEGADA_MS, f"a chegada da aba dura {fim} ms"
    assert casa.degrau_ms > 0, "os quadros chegam um depois do outro (escolha de 01/12/2026)"


def test_a_janela_que_nasce_aberta_nao_some() -> None:
    """Toda `.tela-nova` que uma página abre sem `:target` está fora da regra que a apaga."""
    abertas: set[str] = set()
    for pagina in sorted(PAGINAS.glob("*.html")):
        texto = pagina.read_text(encoding="utf-8")
        abertas |= set(re.findall(r"\.tela-nova#([\w-]+)\s*\{[^}]*display:\s*flex", texto))
    assert abertas, "a régua não achou a janela do Modo imersão e mede o lugar errado"
    assert abertas <= set(mv.JANELAS_SEMPRE_ABERTAS), abertas
    fechada = re.search(r"(\.tela-nova:not\(:target\)[^{]*)\{opacity:0", fc.FOLHA_DA_CASA)
    assert fechada, "a janela fechada perdeu a regra que a faz clarear ao sair"
    for janela in abertas:
        assert f":not(#{janela})" in fechada.group(1)


def _bombear(ate: Any, prazo: float) -> bool:
    from gi.repository import GLib

    contexto = GLib.MainContext.default()
    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        while contexto.pending():
            contexto.iteration(False)
        if ate():
            return True
        time.sleep(0.01)
    return bool(ate())


class _Aba:
    def __init__(self, nome: str, esperar: bool) -> None:
        from hefesto_dualsense4unix.interface import janela as ponte_da_tela
        from hefesto_dualsense4unix.interface import onde

        arquivo = onde.pagina(nome, publicado=True)
        titulo = re.search(r"<title>(.*?)</title>", arquivo.read_text(encoding="utf-8")).group(1)
        self.carregou = False
        self.janela = ponte_da_tela.JanelaDaAba(
            arquivo=arquivo, titulo_esperado=titulo, oculta=True,
            ao_carregar=self._carregou, esperar_a_pintura=esperar)
        assert _bombear(lambda: self.carregou, 20.0), "a página não carregou"

    def _carregou(self) -> None:
        self.carregou = True

    def ler(self, js: str) -> Any:
        caixa: dict[str, Any] = {}
        self.janela.ponte.perguntar(js, lambda v, e: caixa.update(v=v, e=e))
        assert _bombear(lambda: bool(caixa), 10.0), f"a página não respondeu: {js}"
        assert caixa["e"] is None, caixa["e"]
        return caixa["v"]

    def depois(self, segundos: float) -> None:
        _bombear(lambda: False, segundos)

    def ate(self, js: str, prazo: float = 5.0) -> bool:
        fim = time.monotonic() + prazo
        while time.monotonic() < fim:
            if self.ler(f"String(Boolean({js}))") == "true":
                return True
            _bombear(lambda: False, 0.02)
        return False


_GIRO = """JSON.stringify((() => { const s = getComputedStyle(document.body, '::after');
  return {content: s.content, fundo: s.backgroundImage.slice(0, 26), nome: s.animationName,
          opacidade: s.opacity}; })())"""


@pytest.fixture
def _webkit() -> None:
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        pytest.skip("sem servidor gráfico: não há WebView para medir")
    from tests.conftest import exigir_gi_real

    exigir_gi_real("o giratório no WebKit")


@pytest.mark.usefixtures("_webkit")
@pytest.mark.parametrize("animacoes", [True, False], ids=["com-movimento", "sem-movimento"])
def test_no_webkit_a_espera_gira_e_a_pintura_apaga(animacoes: bool) -> None:
    from gi.repository import Gtk

    from hefesto_dualsense4unix.interface import hefesto_vivo

    ajustes = Gtk.Settings.get_default()
    antes = ajustes.get_property("gtk-enable-animations")
    ajustes.set_property("gtk-enable-animations", animacoes)
    aba = _Aba("04-iluminacao.html", esperar=True)
    try:
        aba.depois((mv.ATRASO_DO_GIRO_MS + 400) / 1000)
        giro = json.loads(aba.ler(_GIRO))
        assert giro["content"] == '""', f"a espera fala em vez de girar: {giro}"
        assert giro["fundo"].startswith('url("data:image/svg+xml'), giro
        assert float(giro["opacidade"]) > 0.3, f"o giratório não apareceu: {giro}"
        esperado = "hef-gira" if animacoes else "hef-respira"
        assert esperado in giro["nome"], f"esperava {esperado}: {giro}"
        aba.ler(hefesto_vivo.BOOTSTRAP)
        aba.ler("String(window.__hef.pintar({}))")
        depois = json.loads(aba.ler(_GIRO))
        assert depois["content"] == "none", f"a pintura não apagou o giratório: {depois}"
    finally:
        aba.janela.janela.destroy()
        ajustes.set_property("gtk-enable-animations", antes)


_CHEGADA = """JSON.stringify([...document.querySelectorAll('.miolo>*')].slice(0, 2).map(e => {
  const s = getComputedStyle(e); return [s.animationName, s.animationDelay]; }))"""


@pytest.mark.usefixtures("_webkit")
def test_no_webkit_os_quadros_chegam_um_depois_do_outro() -> None:
    from gi.repository import Gtk

    from hefesto_dualsense4unix.interface import hefesto_vivo

    ajustes = Gtk.Settings.get_default()
    antes = ajustes.get_property("gtk-enable-animations")
    ajustes.set_property("gtk-enable-animations", True)
    aba = _Aba("01-jogar.html", esperar=True)
    try:
        aba.ler(hefesto_vivo.BOOTSTRAP)
        aba.ler("String(window.__hef.pintar({}))")
        chegada = json.loads(aba.ler(_CHEGADA))
        degrau = mv.DIRECOES[mv.DIRECAO_DA_CASA].degrau_ms / 1000
        assert [n for n, _ in chegada] == ["hef-chega"] * 2, chegada
        assert [float(d.rstrip("s")) for _, d in chegada] == [0, degrau], chegada
    finally:
        aba.janela.janela.destroy()
        ajustes.set_property("gtk-enable-animations", antes)


@pytest.mark.usefixtures("_webkit")
def test_a_janela_do_modo_imersao_continua_na_tela() -> None:
    aba = _Aba("janela-do-modo-imersao.html", esperar=False)
    try:
        aba.ler(f"document.documentElement.classList.add('{mv.CLASSE_DO_MOVIMENTO}')")
        aba.depois(0.4)
        caixa = json.loads(aba.ler(
            "JSON.stringify((() => { const t = document.getElementById('modificacao');"
            " const s = getComputedStyle(t); return {display: s.display, opacidade: s.opacity,"
            " toque: s.pointerEvents}; })())"))
        assert caixa == {"display": "flex", "opacidade": "1", "toque": "auto"}, caixa
    finally:
        aba.janela.janela.destroy()


_VEU = """JSON.stringify((() => {
  const r = document.getElementById('diagnostico').getBoundingClientRect();
  return [r.x, r.y, r.width, r.height, innerWidth, innerHeight].map(Math.round); })())"""


@pytest.mark.usefixtures("_webkit")
def test_no_webkit_a_janela_dentro_do_quadro_cobre_a_tela_depois_da_chegada() -> None:
    """O quadro que chegou não prende a `.tela-nova` fixa que mora nele (o Diagnóstico da 08)."""
    from gi.repository import Gtk

    from hefesto_dualsense4unix.interface import hefesto_vivo

    ajustes = Gtk.Settings.get_default()
    antes = ajustes.get_property("gtk-enable-animations")
    ajustes.set_property("gtk-enable-animations", True)
    aba = _Aba("08-conexoes.html", esperar=True)
    try:
        aba.ler(hefesto_vivo.BOOTSTRAP)
        aba.ler("String(window.__hef.pintar({}))")
        assert aba.ate("document.getAnimations().some(a => a.animationName === 'hef-chega')"), (
            "a chegada não começou: a régua mediria a tela parada")
        assert aba.ate("[...document.querySelectorAll('.miolo>*')].every(e =>"
                       " e.getAnimations().every(a => a.playState !== 'running'))"), (
            "a chegada não assentou")
        aba.ler("location.hash = '#diagnostico'")
        cobre = aba.ate(f"(([x, y, l, a, vl, va]) => !x && !y && l === vl && a === va)"
                        f"(JSON.parse({_VEU}))", prazo=3.0)
        assert cobre, f"o véu do Diagnóstico ficou preso no quadro: {aba.ler(_VEU)}"
    finally:
        aba.janela.janela.destroy()
        ajustes.set_property("gtk-enable-animations", antes)
