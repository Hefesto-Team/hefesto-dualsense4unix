#!/usr/bin/env python3
"""A RECUSA PISCA NO BOTÃO, E A FRASE NÃO CHEGA À TELA — FRASES-E-DICAS-01, 13/09/2026.

A palavra de produto está no índice da leva
(o registro «A-TERCEIRA-LISTA-DO-USUARIO-INDICE» de 13/09/2026, linha 19):
com a foto da aba Gatilhos e a caixa laranja *«Esse número é maior do que a
quantidade de controles ligados»*, o usuário mandou que esse tipo de frase parasse de
aparecer. A caixa era a recusa do gesto `player` da aba 04 — um número `.fora`
clicado com um controle só na mesa —, que o piloto pousava no cartão do P1 por
30 s. O §0 da sprint: frase de aviso não chega à tela em forma nenhuma (recado,
faixa, caixa, dica flutuante, `title`); a tela mostra estado e responde ao
clique pelo sinal do botão.

O QUE ESTA RÉGUA COBRA, no piloto do produto com a janela OCULTA e UM controle
na mesa dublê:

1. **a recusa não pousa recado nem frase**, COM coluna (`player` da 04, `volume-padrao`
   da 02) e SEM coluna (o cadeado da 01): zero `.hef-recado`, e a frase ausente
   do texto visível, de todo `data-hef-dica` e de todo `title`;
2. **o botão veste a recusa e a perde sozinho**: `hef-recusou` acende no pouso,
   sem `hef-deu-certo`, e apaga em `MS_DA_PISCADA`;
3. **a frase vai ao diário da janela**: `[gesto falhou] <página> · <gesto>: …`;
4. **o número fora diz só o número**: o `#hef-dica` do `.fora` diz «Player 2»;
5. **o clique que só arma não pisca**: um gesto que devolve `{"armou": True}`
   pousa sem `hef-deu-certo` e sem `hef-recusou`;
6. **a aba 05 não declara lugar de recado**, no ensaio e no publicado;
7. **o clique sem dono também pisca a recusa** (sem janela, no `Piloto._gesto`);
8. **a casa tomada da 04 diz de quem é, sem a regra colada** (sem janela);
9. **a recusa do «Na Steam» da 06** (A-ABA-NAVEGACAO-DO-TODO-01): o «Steam padrão» tem dono
   desde 29/11/2026 (O-STEAM-PADRAO-DA-NAVEGACAO-TEM-QUEM-O-APLIQUE-01) e grava; a recusa que
   sobra no botão é a do Hefesto que não responde, pelo gesto REAL, e segue as regras 1 a 3 —
   sem frase na tela, com a piscada no botão e a frase no diário.
10. **o «Copiar» que falha na 09** (O-COPIAR-QUE-FALHA-NA-09-PISCA-E-A-RAZAO-FICA-NO-DIARIO-01,
    25/10/2026): com a área de transferência recusando (o dublê da área diz `False`) e com o
    painel vazio, o `copiar-registro` REAL recusa, e a recusa segue as regras 1 a 3. A regra 1
    lê também o `data-dica`, que é a dica do botão nas dez abas.

11. **o «Steam padrão» da 06 tem dono** (O-STEAM-PADRAO-DA-NAVEGACAO-TEM-QUEM-O-APLIQUE-01,
    D-2911-O-STEAM-PADRAO-DEIXA-A-STEAM-NAVEGAR-SOZINHA, 29/11/2026): o gesto grava a escolha
    em vez de recusar, e no «Steam padrão» o Hefesto não entrega tecla (``agindo`` falso) em
    modo nenhum, de P1 a P4. Os dublês são o teclado virtual e a ponte; o dono do Big Picture,
    o gesto, o arquivo da escolha e o handler do IPC são os de verdade. MORDIDA: o ``raise``
    incondicional de volta no gesto, ou o ``agindo`` sem o ``entrega_a_tecla``, reprova.

O TEMPO É CONDIÇÃO, NÃO RELÓGIO — a lição da FLAKE-DO-PISCA, escrita em
`test_o_recado_de_sucesso_pousa_no_cartao`: a piscada é estado de PASSAGEM, e
quem a fotografa é um vigia (`MutationObserver`) no instante em que o botão
muda. A régua lê a TRILHA do botão, e cada marco espera pela condição dele, com
teto e com a frase do que não chegou.

AS MORDIDAS, medidas e coladas na entrega da sprint:

* devolva o piloto de antes da cura (`249af1f6`) → reprovam os casos 1, 2 e 5;
* troque o `'hef-recusou'` do `voltouDoVoo` por `''` → reprova o caso 2;
* tire o `so_armou` do pouso em `Piloto._gesto` → reprova o caso 5;
* devolva a frase à dica do `.fora` em `a04_iluminacao.um_botao_de_player` →
  reprovam os casos 1 (na 04) e 4;
* faça `Piloto._recusou_dizendo` pousar a frase na página quando a página for a 06
  → reprova o caso 1 na 06;
* faça `copiar_registro` engolir a falha da área (devolver sem levantar) → reprovam o
  desfecho e os casos 2 e 3 na 09 da área;
* faça `Piloto._recusou_dizendo` pôr a frase no `data-dica` do «Copiar» → reprova o caso
  1 nas duas recusas da 09 (com a leitura de antes, sem o `data-dica`, passava verde).
"""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

UNIQ_P1 = "aa:bb:cc:00:00:01"

ESTADO = {
    "active_profile": "regua",
    "gamepad_emulation": {"flavor": "dualsense"},
    "controllers": [{"uniq": UNIQ_P1, "connected": True, "transport": "bt",
                     "player": 1, "audio": {"mic_mudo": False}}],
}

PAGINA_01 = "01-jogar.html"
PAGINA_02 = PAGINA_01
PAGINA_04 = "04-iluminacao.html"
PAGINA_06 = "06-navegacao.html"
PAGINA_09 = "09-sistema.html"

BOTOES = {
    "04": (PAGINA_04, "player",
           '[data-controle="p1"] .players button.fora[data-player="2"]'),
    "02": (PAGINA_02, "volume-padrao", '[data-controle="p1"] [data-gesto="volume-padrao"]'),
    "01": (PAGINA_01, "cadeado", '[data-gesto="cadeado"]'),
    "06": (PAGINA_06, "na-steam", '[data-gesto="na-steam"][value="padrao"]'),
    "09": (PAGINA_09, "copiar-registro", '[data-gesto="copiar-registro"]'),
    "09v": (PAGINA_09, "copiar-registro", '[data-gesto="copiar-registro"]'),
}
CASOS = ("04", "02", "01", "06", "09", "09v")

RECUSA_DO_SOM = "o Hefesto não confirmou o volume do alto-falante"
RECUSA_DA_06 = "o Hefesto não respondeu — o Big Picture ficou como estava"
RECUSA_DA_AREA = "Não consegui usar a área de transferência."
RECUSA_DO_VAZIO = "O registro ainda está vazio — não há o que copiar."
NO_PAINEL = "linha 1 do registro\nlinha 2 do registro"

PASSO_MS = 50
TETO_S = 10.0
TETO_DA_PAGINA_S = 30.0
TETO_DO_ROTEIRO_S = 180.0

FOLGA_DA_PISCADA_MS = 1500

VIGIAR_E_CLICAR = r"""
(function(sel, marco, armar){
  const b = document.querySelector(sel);
  if(!b) return 'NAO ACHEI ' + sel;
  window.__reguaTrilhas = window.__reguaTrilhas || {};
  const trilha = window.__reguaTrilhas[marco] = [];
  let visto = null;
  function anotar(){
    const el = document.querySelector(sel);
    const assinatura = el
      ? el.className + '|' + (el.getAttribute('data-hef-voo') || '') : '';
    if(assinatura === visto) return;
    visto = assinatura;
    trilha.push({t: performance.now(), classes: el ? el.className : '',
                 voo: el ? (el.getAttribute('data-hef-voo') || '') : ''});
  }
  new MutationObserver(anotar).observe(document.documentElement,
    {subtree: true, childList: true, attributes: true});
  anotar();
  if(armar) armar();
  b.click();
  return 'cliquei';
})(%s, %s, %s)
"""

LER_A_TRILHA = r"""
(function(marco){
  const t = (window.__reguaTrilhas || {})[marco];
  return JSON.stringify({agora: performance.now(), trilha: t === undefined ? null : t});
})(%s)
"""

LER_A_TELA = r"""
(function(frase){
  const em = function(atr){
    return Array.prototype.filter.call(document.querySelectorAll('[' + atr + ']'),
      function(e){ return (e.getAttribute(atr) || '').indexOf(frase) >= 0; }).length;
  };
  const visivel = document.body ? (document.body.innerText || '') : '';
  return JSON.stringify({
    aba: location.pathname.split('/').pop(),
    recados: document.querySelectorAll('.hef-recado').length,
    visivel: visivel.indexOf(frase) >= 0,
    dica: em('data-hef-dica'),
    dica_do_botao: em('data-dica'),
    title: em('title'),
  });
})(%s)
"""

EXISTE = "JSON.stringify(document.querySelector(%s) ? 'sim' : null)"

PASSAR_O_MOUSE = r"""
(function(sel){
  const b = document.querySelector(sel);
  if(!b) return 'NAO ACHEI ' + sel;
  const r = b.getBoundingClientRect();
  b.dispatchEvent(new MouseEvent('mousemove', {bubbles: true,
    clientX: r.left + r.width / 2, clientY: r.top + r.height / 2}));
  return 'passei';
})(%s)
"""

LER_A_DICA = r"""
(function(){
  const d = document.getElementById('hef-dica');
  const aberta = !!(window.__hefDica && window.__hefDica.aberta());
  return JSON.stringify(aberta ? {texto: d ? (d.textContent || '').trim() : ''} : null);
})()
"""

FECHAR_A_DICA = (
    "document.dispatchEvent(new MouseEvent('mouseout', "
    "{bubbles: true, relatedTarget: null})); 'fechei'")


def _pousou(trilha: list[dict]) -> dict | None:
    """A foto em que o botão SAIU do voo depois de ter entrado nele."""
    voou = False
    for foto in trilha:
        if foto.get("voo"):
            voou = True
        elif voou:
            return foto
    return None


def _piscada(trilha: list[dict], classe: str) -> dict | None:
    """Quando `classe` acendeu e quando apagou, no relógio da página."""
    acendeu = None
    for foto in trilha:
        tem = classe in str(foto.get("classes") or "").split()
        if tem and acendeu is None:
            acendeu = foto["t"]
        elif not tem and acendeu is not None:
            return {"ms": round(foto["t"] - acendeu)}
    return None


def _a_recusa_assentou(leitura: dict) -> dict | None:
    """O pouso chegou — e, se o pouso acendeu a recusa, a recusa já apagou."""
    trilha = leitura.get("trilha")
    if not isinstance(trilha, list):
        return None
    pouso = _pousou(trilha)
    if pouso is None:
        return None
    if "hef-recusou" not in str(pouso.get("classes") or "").split():
        return {"pouso": pouso, "piscada": None, "trilha": trilha}
    piscada = _piscada(trilha, "hef-recusou")
    if piscada is None:
        return None
    return {"pouso": pouso, "piscada": piscada, "trilha": trilha}


@pytest.fixture(scope="module", autouse=True)
def _perfil_ativo_no_disco() -> None:
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles.schema import MatchManual, Profile
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    profiles_dir().mkdir(parents=True, exist_ok=True)
    if not (profiles_dir() / "regua.json").exists():
        loader.save_profile(Profile(name="regua", match=MatchManual()),
                            origem="regua")


@pytest.fixture(scope="module")
def medido() -> dict:
    """Abre o piloto DE VERDADE, oculto, e anda 04 → 01, marco a marco.

    O caso «02» é a seção Controles, que mora na Jogar desde 28/10/2026 (a 02
    saiu do produto): o 🎙 do p1 e o cadeado se clicam na mesma página.
    """
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")

    import argparse
    import time as _time

    import hefesto_vivo as hv
    import pacotes.a01_jogar as a01
    from hefesto_dualsense4unix.app.ipc_bridge import _MOTIVOS_NUMERO
    from hefesto_dualsense4unix.utils import area_de_transferencia as area

    armar: dict[str, str] = {}
    frases = {"04": _MOTIVOS_NUMERO["numero_fora_da_mesa"], "02": RECUSA_DO_SOM,
              "01": a01.CADEADO_RECUSA, "06": RECUSA_DA_06,
              "09": RECUSA_DA_AREA, "09v": RECUSA_DO_VAZIO}
    a09 = sys.modules[hv.pacotes.gesto_da_pagina(PAGINA_09, "copiar-registro").__module__]
    pediu_a_area: list[str] = []
    guardado_da_09 = (a09._faixa_lenta, hv.pacotes.PACOTES.get(PAGINA_09),
                      list(area._A_DA_MOLDURA))
    a09._faixa_lenta = lambda *a, **k: (None, None, None, "online_systemd", None)
    hv.pacotes.PACOTES[PAGINA_09] = lambda _ctx: {a09.REGISTRO: a09._no_painel(None)}

    chave_01 = (PAGINA_01, "cadeado")
    chave_02 = (PAGINA_02, "volume-padrao")
    guardado = (hv.mesa_viva.estado_do_daemon, hv.ponte.identity_number_set,
                hv.ponte.speaker_set)
    guardado_gestos = {k: hv.pacotes.GESTOS.get(k) for k in (chave_01, chave_02)}
    hv.mesa_viva.estado_do_daemon = lambda *a, **k: ESTADO  # type: ignore[assignment]
    hv.ponte.identity_number_set = (  # type: ignore[assignment]
        lambda uniq, n: (False, frases["04"]))
    hv.ponte.speaker_set = lambda *a, **k: False  # type: ignore[assignment]

    def cadeado_que_recusa(ctx, o, p):
        raise RuntimeError(frases["01"])

    def padrao_que_so_arma(ctx, o, p):
        return {"armou": True}

    hv.pacotes.GESTOS[chave_01] = cadeado_que_recusa
    resultado_de_antes = hv.ponte.resultado

    def daemon_que_cala(metodo: str, timeout: float | None = None, **params: object) -> None:
        raise RuntimeError(f"o daemon não respondeu a {metodo}")

    hv.ponte.resultado = daemon_que_cala  # type: ignore[assignment]

    args = argparse.Namespace(
        oculta=True, segundos=0.0, passear=False, parada=900, foto="",
        abre=PAGINA_04, prova_no_aparelho=False, entre=2500,
        espera=1200, incluir_perigosos=False, prova_clique="", sem_cor=True,
        prova_de_mockup=False, voltas_por_aba=8, teto_de_mockup=-1,
        sem_cravado=False, sem_selo=False,
    )
    piloto = hv.Piloto(args)
    area.receber(lambda texto: pediu_a_area.append(texto) or False)
    faltou: dict[str, str] = {}
    fora: dict[str, object] = {"faltou": faltou, "frases": frases,
                               "pediu_a_area": pediu_a_area}
    diario = io.StringIO()
    no_ar = {"sim": True}

    def js(valor: object) -> str:
        return json.dumps(valor)

    def esperar(marco: str, pergunta: str, achar, depois, o_que: str,
                teto_s: float = TETO_S) -> None:
        """UMA espera por condição: pergunta, e só segue quando `achar` achar."""
        comeco = _time.monotonic()

        def perguntar() -> bool:
            if no_ar["sim"]:
                piloto.ponte.perguntar(pergunta, respondeu)
            return False

        def respondeu(valor, erro) -> None:
            if not no_ar["sim"]:
                return
            leitura = None
            if erro is None and valor is not None:
                try:
                    leitura = json.loads(str(valor))
                except ValueError:
                    leitura = None
            achado = None if leitura is None else achar(leitura)
            gasto = _time.monotonic() - comeco
            if achado is not None:
                fora[marco] = achado
                depois()
            elif gasto >= teto_s:
                visto = f"ERRO {erro}" if erro is not None else repr(leitura)
                faltou[marco] = (f"{o_que} — não chegou em {teto_s:.0f} s; a "
                                 f"última leitura foi …{visto[-400:]}")
                depois()
            else:
                GLib.timeout_add(PASSO_MS, perguntar)

        perguntar()

    def abrir(pagina: str, seletor: str, depois) -> None:
        """Navega, e só segue com a página NOVA de pé e o botão na página."""
        piloto._ir(pagina)
        comeco = _time.monotonic()

        def de_pe() -> bool:
            if piloto.pagina == pagina and piloto.pronto:
                esperar(f"botao-{pagina}", EXISTE % js(seletor),
                        lambda v: v if v == "sim" else None, depois,
                        f"o botão {seletor} na {pagina}")
                return False
            if _time.monotonic() - comeco >= TETO_DA_PAGINA_S:
                faltou[f"pagina-{pagina}"] = f"a {pagina} não ficou de pé"
                depois()
                return False
            return True

        GLib.timeout_add(200, de_pe)

    def clicar_e_esperar_a_recusa(caso: str, depois) -> None:
        pagina, gesto, seletor = BOTOES[caso]
        piloto.ponte.perguntar(
            VIGIAR_E_CLICAR % (js(seletor), js(caso), armar.get(caso, "null")),
                               lambda v, e: fora.__setitem__(f"{caso}-clique", str(v)))

        def assentou() -> None:
            fora[f"{caso}-desfecho"] = list(
                piloto.desfechos.get(f"{pagina}:{gesto}", ()))
            esperar(f"{caso}-tela", LER_A_TELA % js(frases[caso]),
                    lambda leitura: leitura, depois,
                    f"a leitura da {pagina} depois da recusa")

        esperar(f"{caso}-recusa", LER_A_TRILHA % js(caso), _a_recusa_assentou,
                assentou, f"o botão da {pagina} pousar e a piscada apagar")

    def comecar() -> bool:
        if not piloto.tela.na_aba:
            return True
        abrir(PAGINA_04, BOTOES["04"][2], a_dica_da_04)
        return False

    def a_dica_da_04() -> None:
        piloto.ponte.perguntar(PASSAR_O_MOUSE % js(BOTOES["04"][2]),
                               lambda v, e: None)
        esperar("04-dica", LER_A_DICA, lambda leitura: leitura, recusa_da_04,
                "a dica do número fora abrir com o ponteiro em cima")

    def recusa_da_04() -> None:
        piloto.ponte.perguntar(FECHAR_A_DICA, lambda v, e: None)
        clicar_e_esperar_a_recusa(
            "04", lambda: abrir(PAGINA_02, BOTOES["02"][2], recusa_da_02))

    def recusa_da_02() -> None:
        clicar_e_esperar_a_recusa("02", o_clique_que_so_arma)

    def o_clique_que_so_arma() -> None:
        hv.pacotes.GESTOS[chave_02] = padrao_que_so_arma
        piloto.ponte.perguntar(
            VIGIAR_E_CLICAR % (js(BOTOES["02"][2]), js("02-armou"), "null"),
            lambda v, e: fora.__setitem__("02-armou-clique", str(v)))

        def pousou_e_passou_a_piscada(leitura: dict) -> dict | None:
            trilha = leitura.get("trilha")
            if not isinstance(trilha, list):
                return None
            pouso = _pousou(trilha)
            if pouso is None:
                return None
            if leitura["agora"] - pouso["t"] < hv.MS_DA_PISCADA + 300:
                return None
            return {"pouso": pouso, "trilha": trilha}

        def depois() -> None:
            fora["02-armou-desfecho"] = list(
                piloto.desfechos.get(f"{PAGINA_02}:volume-padrao", ()))
            recusa_da_01()

        esperar("02-armou", LER_A_TRILHA % js("02-armou"),
                pousou_e_passou_a_piscada, depois,
                "o botão do clique que só arma pousar, e o prazo da piscada passar")

    def recusa_da_01() -> None:
        clicar_e_esperar_a_recusa(
            "01", lambda: abrir(PAGINA_06, BOTOES["06"][2], recusa_da_06))

    def recusa_da_06() -> None:
        clicar_e_esperar_a_recusa(
            "06", lambda: abrir(PAGINA_09, BOTOES["09"][2], recusa_da_09))

    def recusa_da_09() -> None:
        a09._para_o_painel(NO_PAINEL)
        clicar_e_esperar_a_recusa("09", recusa_da_09_vazia)

    def recusa_da_09_vazia() -> None:
        a09._limpar_o_painel()
        clicar_e_esperar_a_recusa("09v", fim)

    def fim() -> None:
        fora["diario"] = diario.getvalue()
        Gtk.main_quit()

    GLib.timeout_add(300, comecar)
    guarda = GLib.timeout_add(int(TETO_DO_ROTEIRO_S * 1000), Gtk.main_quit)
    try:
        limite = _time.monotonic() + TETO_DO_ROTEIRO_S
        with contextlib.redirect_stderr(diario):
            while "diario" not in fora and _time.monotonic() < limite:
                Gtk.main()
    finally:
        no_ar["sim"] = False
        GLib.source_remove(guarda)
        piloto.pronto = False
        piloto.tela.janela.destroy()
        (hv.mesa_viva.estado_do_daemon, hv.ponte.identity_number_set,
         hv.ponte.speaker_set) = guardado
        hv.ponte.resultado = resultado_de_antes  # type: ignore[assignment]
        a09._faixa_lenta, pacote_da_09, area._A_DA_MOLDURA[:] = guardado_da_09
        a09._limpar_o_painel()
        if pacote_da_09 is None:
            hv.pacotes.PACOTES.pop(PAGINA_09, None)
        else:
            hv.pacotes.PACOTES[PAGINA_09] = pacote_da_09
        for k, velho in guardado_gestos.items():
            if velho is None:
                hv.pacotes.GESTOS.pop(k, None)
            else:
                hv.pacotes.GESTOS[k] = velho
    assert "diario" in fora, (
        f"o roteiro não chegou ao fim — o que voltou foi {sorted(fora)}, e o que "
        f"não chegou foi {faltou}")
    return fora


def _marco(medido: dict, marco: str) -> object:
    """A leitura de um marco — ou a reprova dizendo o que não chegou."""
    falta = medido["faltou"].get(marco)
    assert falta is None, f"o marco `{marco}` não chegou: {falta}"
    assert marco in medido, f"o roteiro não passou por `{marco}`: {sorted(medido)}"
    return medido[marco]


@pytest.mark.parametrize("caso", CASOS)
def test_o_botao_recusou_dizendo(medido: dict, caso: str) -> None:
    assert medido.get(f"{caso}-clique") == "cliquei", medido.get(f"{caso}-clique")
    desfecho = _marco(medido, f"{caso}-desfecho")
    assert isinstance(desfecho, list) and desfecho, desfecho
    classe, frase = desfecho
    assert classe == "recusou dizendo", (caso, desfecho)
    assert medido["frases"][caso] in frase, (caso, desfecho)


@pytest.mark.parametrize("caso", CASOS)
def test_a_recusa_nao_poe_frase_na_tela(medido: dict, caso: str) -> None:
    """A caixa da foto, e as outras três portas por onde a frase chegava."""
    tela = _marco(medido, f"{caso}-tela")
    assert isinstance(tela, dict), tela
    assert tela["aba"] == BOTOES[caso][0], tela
    assert tela["recados"] == 0, (
        f"{tela['aba']}: a recusa pousou {tela['recados']} recado(s) na tela — é a "
        f"caixa laranja que se decidiu parar de mostrar")
    assert not tela["visivel"], (
        f"{tela['aba']}: a frase da recusa está no texto visível da página")
    assert tela["dica"] == 0 and tela["dica_do_botao"] == 0 and tela["title"] == 0, (
        f"{tela['aba']}: a frase da recusa está em {tela['dica']} dica(s), "
        f"{tela['dica_do_botao']} `data-dica` e {tela['title']} `title` — a dica "
        f"flutuante é uma das formas que saem")


@pytest.mark.parametrize("caso", CASOS)
def test_o_botao_veste_a_recusa_e_a_perde_na_piscada(medido: dict, caso: str) -> None:
    import hefesto_vivo as hv

    recusa = _marco(medido, f"{caso}-recusa")
    assert isinstance(recusa, dict), recusa
    classes = str(recusa["pouso"]["classes"]).split()
    assert "hef-recusou" in classes, (
        f"{BOTOES[caso][0]}: o botão pousou sem a piscada de recusa ({classes}) — "
        f"sem frase na tela, é o sinal do botão que diz que o clique não valeu. "
        f"Trilha: {recusa['trilha']}")
    assert "hef-deu-certo" not in classes, (
        f"{BOTOES[caso][0]}: o botão que recusou piscou verde: {classes}")
    ms = int(hv.MS_DA_PISCADA)
    duracao = recusa["piscada"]["ms"]
    assert ms - 100 <= duracao <= ms + FOLGA_DA_PISCADA_MS, (
        f"{BOTOES[caso][0]}: a piscada de recusa durou {duracao} ms no relógio da "
        f"página, e o `MS_DA_PISCADA` é {ms} ms (folga de carga: "
        f"{FOLGA_DA_PISCADA_MS} ms)")


@pytest.mark.parametrize("caso", CASOS)
def test_a_frase_da_recusa_vai_ao_diario(medido: dict, caso: str) -> None:
    pagina, gesto, _seletor = BOTOES[caso]
    prefixo = f"[gesto falhou] {pagina} · {gesto}: "
    linhas = [linha for linha in str(medido["diario"]).splitlines()
              if linha.startswith(prefixo)]
    assert any(medido["frases"][caso] in linha for linha in linhas), (
        f"a frase da recusa de {pagina} · {gesto} não chegou ao diário — a frase saiu "
        f"da tela, e não pode sumir inteira. Linhas: {linhas!r}")


def test_o_copiar_da_09_pediu_a_area_so_com_o_painel_cheio(medido: dict) -> None:
    """A recusa da área é a da área: o painel cheio chegou à área, mascarado, e o vazio
    recusou antes de pedir."""
    assert medido["pediu_a_area"] == [NO_PAINEL], medido["pediu_a_area"]


def test_o_numero_fora_diz_so_o_numero(medido: dict) -> None:
    """O cinza `.fora` já diz que o número não cabe; a dica diz qual é."""
    dica = _marco(medido, "04-dica")
    assert isinstance(dica, dict), dica
    assert dica["texto"] == "Player 2", (
        f"a dica do número fora diz {dica['texto']!r} — a frase da recusa não "
        f"chega à tela nem como dica flutuante")


def test_o_clique_que_so_arma_nao_pisca(medido: dict) -> None:
    """Verde sobre um clique que não aplicou nada afirma o que não aconteceu."""
    assert medido.get("02-armou-clique") == "cliquei", medido.get("02-armou-clique")
    assert _marco(medido, "02-armou-desfecho") == ["aplicou", ""]
    armou = _marco(medido, "02-armou")
    assert isinstance(armou, dict), armou
    acesas = [foto for foto in armou["trilha"]
              if {"hef-deu-certo", "hef-recusou"} & set(str(foto["classes"]).split())]
    assert acesas == [], (
        f"o clique que só armou piscou: {acesas} — a carga trouxe `armou`, e o "
        f"pouso não pode afirmar nem que aplicou nem que recusou")


@pytest.mark.parametrize("publicado", [False, True], ids=["ensaio", "publicado"])
def test_a_aba_05_nao_declara_lugar_de_recado(publicado: bool) -> None:
    """A faixa `#vib-estado` era o terceiro lugar do recado; o recado saiu da tela."""
    import onde

    corpo = onde.pagina("05-vibracao.html", publicado=publicado).read_text(encoding="utf-8")
    assert 'class="vib-estado" id="vib-estado"' in corpo, (
        "a faixa de estado da 05 sumiu — sem a faixa a régua passaria sobre nada")
    assert "data-hef-recado" not in corpo, (
        "a 05 voltou a declarar lugar de recado — o piloto não põe frase na tela, "
        "e um endereço que ninguém lê é dado morto")


def test_a_folha_veste_a_recusa_sem_esconder_nada() -> None:
    """A classe mora na folha da casa, com a cor de aviso e sem ocupar espaço."""
    from hefesto_dualsense4unix.interface.folha_da_casa import (
        FOLHA_DA_CASA,
        seletores_escondidos,
    )

    partes = FOLHA_DA_CASA.split(".hef-recusou{", 1)
    assert len(partes) == 2, "a folha da casa perdeu a classe da piscada de recusa"
    regra = partes[1].split("}", 1)[0]
    assert "outline:" in regra and "var(--orange" in regra, regra
    assert regra.count("!important") >= 2, (
        f"a regra da recusa perdeu o `!important` — as páginas declaram "
        f"`border-color` e a folha de usuário perderia: {regra}")

    assert seletores_escondidos(FOLHA_DA_CASA) == (".nota", ".hef-sem-item"), (
        "a folha da casa mudou o que APAGA da tela. Se a regra nova é cura, "
        "escreva a razão aqui e acrescente o seletor; se a regra entrou de carona, "
        "a régua da palavra vai parar de contar texto que a pessoa não lê.")


class _PilotoQueAnota:
    """Um piloto que anota TUDO o que a recusa tentar fazer além do diário."""

    def __init__(self) -> None:
        self.feito: list[str] = []

    def __getattr__(self, nome: str):
        def anotar(*args: object, **kwargs: object) -> None:
            self.feito.append(nome)
        return anotar


def test_a_recusa_so_escreve_no_diario(capsys) -> None:
    """A MORDIDA sem janela: devolva o depósito e esta lista deixa de ser vazia."""
    pytest.importorskip("gi", reason="o piloto importa o GTK")
    import hefesto_vivo as hv

    anotador = _PilotoQueAnota()
    volta = hv.Piloto._recusou_dizendo(
        anotador, PAGINA_04, "player", "aabbcc000001", RuntimeError("frase de prova"))
    assert volta is False
    assert anotador.feito == [], (
        f"a recusa fez mais que o diário: {anotador.feito} — a frase voltaria à "
        f"tela por ali")
    assert (f"[gesto falhou] {PAGINA_04} · player: frase de prova"
            in capsys.readouterr().err)


def test_a_chave_do_clique_que_so_arma_e_armou() -> None:
    """O NOME é contrato com a SISTEMA-BOTOES-01, que escreve a chave na carga."""
    pytest.importorskip("gi", reason="o piloto importa o GTK")
    import hefesto_vivo as hv

    assert hv.CHAVE_DO_CLIQUE_QUE_SO_ARMOU == "armou"


class _PilotoDoCliqueSemDono:
    """O mínimo que `Piloto._gesto` lê num clique sem dono, com o pouso anotado."""

    def __init__(self) -> None:
        self.gestos: list[dict] = []
        self.recusados: list[str] = []
        self.desfechos: dict[str, tuple[str, str]] = {}
        self.pagina = PAGINA_04
        self.pousos: list[tuple[str, object]] = []

    def _pousou(self, voo: str, certo: object = None) -> bool:
        self.pousos.append((voo, certo))
        return False


def test_o_clique_sem_dono_pisca_a_recusa(capsys) -> None:
    """Ninguém atende o clique: o botão pousa com `False`, a piscada de recusa."""
    pytest.importorskip("gi", reason="o piloto importa o GTK")
    import hefesto_vivo as hv

    nome = "gesto-sem-dono-de-prova"
    falso = _PilotoDoCliqueSemDono()
    carga = {"gesto": nome, "voo": "7",
             "pagina": PAGINA_04}  # (noqa-acento)
    hv.Piloto._gesto(falso, carga)
    assert falso.desfechos == {f"{PAGINA_04}:{nome}": ("sem dono", "")}, falso.desfechos
    assert falso.pousos == [("7", False)], (
        f"o clique sem dono pousou {falso.pousos} — sem `False` o botão volta do "
        f"voo sem a piscada de recusa")
    assert f"[gesto sem dono] {PAGINA_04} · {nome}" in capsys.readouterr().out


def test_a_casa_tomada_diz_de_quem_e_sem_a_regra() -> None:
    """A dica do tom tomado da 04 é o nome do dono, e a regra colada saiu."""
    from hefesto_dualsense4unix.core.led_control import player_slot_color
    from hefesto_dualsense4unix.interface.pacotes import a04_iluminacao as a04

    html = a04.fileira_de_tons("eu", a04.as_casas_da_mesa([
        {"quem": "vizinho", "cor": player_slot_color(2), "nome": "P2 (DualSense)",
         "numero": 2, "plastico": "#1c1c1c"}]))
    casas = [linha for linha in html.splitlines() if "tomado" in linha]
    assert len(casas) == 1, html
    assert 'data-dica="P2 (DualSense)"' in casas[0], casas[0]
    assert "duas peças" not in html, casas[0]


PADRAO = "padrao"  # (noqa-acento)
MODOS_DO_CONTROLE = ("MODO_NATIVO", "MODO_STEAM_INPUT", "PONTE_DUALSENSE", "PONTE_XBOX",
                     "PONTE_MOUSE_TECLADO", "MODO_NINTENDO")
FONTES = ("P1", "P2", "P3", "P4")


class _PonteDoGesto:
    def __init__(self, calada: bool = False) -> None:
        self.calada = calada
        self.chamadas: list[tuple[str, dict[str, object]]] = []

    def resultado(self, metodo: str, **kw: object) -> dict[str, str]:
        if self.calada:
            raise RuntimeError(f"o daemon não respondeu a {metodo}")
        self.chamadas.append((metodo, kw))
        return {"status": "ok"}


def _gesto_na_steam(valor: str, ponte: _PonteDoGesto) -> None:
    from hefesto_dualsense4unix.interface import pacotes
    from hefesto_dualsense4unix.interface.pacotes import a06_navegacao as a06  # noqa: F401

    ctx = pacotes.Contexto(state={}, mesa=[], conectados=[], estados={})
    fn = pacotes.gesto_da_pagina("06-navegacao.html", "na-steam")
    assert fn is not None
    fn(ctx, {"valor": valor}, ponte)


def test_o_steam_padrao_grava_a_escolha_e_responde_sem_recusa() -> None:
    ponte = _PonteDoGesto()
    _gesto_na_steam(PADRAO, ponte)
    assert ponte.chamadas == [("navegacao.big_picture.set", {
        "ligado": True, "na_steam": PADRAO, "origin": "manual"})]


def test_o_big_picture_segue_como_hoje() -> None:
    ponte = _PonteDoGesto()
    _gesto_na_steam("big-picture", ponte)
    assert ponte.chamadas == [("navegacao.big_picture.set", {
        "ligado": True, "na_steam": "big-picture", "origin": "manual"})]


def test_o_hefesto_que_nao_responde_diz_que_o_big_picture_ficou_como_estava() -> None:
    with pytest.raises(RuntimeError, match="o Hefesto não respondeu"):
        _gesto_na_steam(PADRAO, _PonteDoGesto(calada=True))


def test_a_escolha_de_outro_nome_recusa_dizendo_as_duas() -> None:
    with pytest.raises(ValueError, match=r"big-picture.*" + PADRAO):
        _gesto_na_steam("talvez", _PonteDoGesto())


def test_a_tela_marca_o_que_o_daemon_guardou_e_sem_o_bloco_mostra_o_big_picture() -> None:
    from hefesto_dualsense4unix.interface.pacotes import a06_navegacao as a06

    def com(escolha: object) -> dict[str, object]:
        return {"navegacao": {"big_picture": {"ligado": True, "na_steam": escolha}}}

    assert a06.na_steam_de_agora(com(PADRAO)) == PADRAO
    assert a06.na_steam_de_agora(com("big-picture")) == "big-picture"
    assert a06.na_steam_de_agora(com(None)) == "big-picture"
    assert a06.na_steam_de_agora(com("outra")) == "big-picture"
    assert a06.na_steam_de_agora({}) == "big-picture"


def test_o_desenho_escolhido_traz_as_duas_dicas() -> None:
    import onde

    corpo = onde.pagina("06-navegacao.html", publicado=False).read_text(encoding="utf-8")
    assert 'value="big-picture" data-gesto="na-steam"' in corpo
    assert 'data-dica="A Steam abre no Big Picture"' in corpo
    assert 'data-dica="A Steam navega como está, sem o Big Picture"' in corpo


@pytest.mark.parametrize("fonte", FONTES)
@pytest.mark.parametrize("modo", MODOS_DO_CONTROLE)
def test_no_steam_padrao_o_hefesto_nao_entrega_tecla_de_controle_nenhum(
        modo: str, fonte: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Prova da D-2911-O-STEAM-PADRAO-DEIXA-A-STEAM-NAVEGAR-SOZINHA.

    P1 a P4, nos seis modos (cabo e rádio chegam aqui como a mesma fonte): no «Steam padrão» os
    botões ficam no pad e o teclado virtual nem abre; com o Big Picture, onde o controle é do
    Hefesto, a tecla sai (a régua que a mordida tira)."""
    from types import SimpleNamespace

    from hefesto_dualsense4unix.daemon.subsystems import big_picture as dono
    from hefesto_dualsense4unix.daemon.subsystems import hotkey

    monkeypatch.setattr(hotkey, "modo_vigente", lambda d: d.modo)
    daemon = SimpleNamespace(store=SimpleNamespace(window_detect_current_class="steam"),
                             modo=getattr(hotkey, modo))
    botoes = frozenset({"dpad_down", "cross", "square"})
    aberturas: list[int] = []

    class _Teclado:
        def start(self) -> bool:
            aberturas.append(1)
            return True

        def stop(self) -> None:
            pass

        def dispatch(self, apertados: frozenset[str]) -> None:
            pass

    sozinha = dono.BigPicture(ligado=True, na_steam=PADRAO, teclado=_Teclado)
    assert sozinha.rotear(daemon, fonte, botoes) == (botoes, frozenset())
    assert aberturas == [], "o teclado virtual abriu com a Steam navegando sozinha"
    bloco = sozinha.bloco(daemon)
    assert bloco["ligado"] is True and bloco["agindo"] is False
    assert bloco["na_steam"] == PADRAO

    big = dono.BigPicture(ligado=True, na_steam="big-picture", teclado=_Teclado)
    ficam, _ = big.rotear(daemon, fonte, botoes)
    hefesto_le = hotkey.quem_le_o_controle(daemon) == hotkey.LE_O_HEFESTO
    assert (ficam == frozenset({"square"})) is hefesto_le


def test_o_padrao_solta_a_tecla_que_o_big_picture_segurava(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from hefesto_dualsense4unix.daemon.subsystems import big_picture as dono
    from hefesto_dualsense4unix.daemon.subsystems import hotkey

    monkeypatch.setattr(hotkey, "modo_vigente", lambda d: hotkey.PONTE_DUALSENSE)
    daemon = SimpleNamespace(store=SimpleNamespace(window_detect_current_class="steam"))
    feitos: list[str] = []

    class _Teclado:
        def start(self) -> bool:
            return True

        def stop(self) -> None:
            feitos.append("parou")

        def dispatch(self, apertados: frozenset[str]) -> None:
            feitos.append(",".join(sorted(apertados)))

    bp = dono.BigPicture(ligado=True, teclado=_Teclado)
    bp.rotear(daemon, "P1", frozenset({"cross"}))
    assert feitos[-1] == "cross"
    bp.definir(True, PADRAO)
    assert feitos[-1] == "parou", "o padrão não fechou o teclado virtual"
    assert bp.agindo(daemon) is False


def test_a_escolha_se_guarda_e_o_pedido_sem_escolha_a_mantem() -> None:
    from hefesto_dualsense4unix.daemon.subsystems import big_picture as dono
    from hefesto_dualsense4unix.utils.session import load_big_picture, load_na_steam

    assert load_na_steam() == "big-picture", "sem arquivo, a escolha nasce no Big Picture"
    bp = dono.BigPicture(ligado=False)
    bp.definir(True, PADRAO)
    assert load_big_picture() is True and load_na_steam() == PADRAO
    assert dono.BigPicture.da_sessao().na_steam == PADRAO
    bp.definir(False)
    assert load_big_picture() is False and load_na_steam() == PADRAO, (
        "desligar o «Steam» esqueceu a escolha de «Na Steam»")
    bp.definir(True, "big-picture")
    assert load_na_steam() == "big-picture"
    with pytest.raises(ValueError):
        bp.definir(True, "outra")


def test_o_arquivo_de_antes_sem_a_escolha_segue_no_big_picture() -> None:
    from hefesto_dualsense4unix.utils import session

    flag = session.config_dir(ensure=True) / "big_picture.flag"
    flag.write_text('{"ligado": true}\n', encoding="utf-8")
    assert session.load_big_picture() is True
    assert session.load_na_steam() == "big-picture"
    flag.write_text('{"ligado": true, "na_steam": "lixo"}\n', encoding="utf-8")
    assert session.load_na_steam() == "big-picture"
    flag.write_text("não é json", encoding="utf-8")
    assert session.load_na_steam() == "big-picture"


def test_o_handler_do_ipc_aceita_a_escolha_e_recusa_outra() -> None:
    import asyncio

    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
    from hefesto_dualsense4unix.testing import FakeController

    handler = IpcHandlersMixin._handle_navegacao_big_picture_set

    class _Eu:
        daemon = Daemon(controller=FakeController(transport="bt"), config=DaemonConfig())

    ok = asyncio.run(handler(_Eu(), {"ligado": True, "na_steam": PADRAO}))  # type: ignore[arg-type]
    assert ok["big_picture"]["na_steam"] == PADRAO and ok["big_picture"]["agindo"] is False
    sem = asyncio.run(handler(_Eu(), {"ligado": False}))  # type: ignore[arg-type]
    assert sem["big_picture"]["na_steam"] == PADRAO, "o pedido sem a escolha a apagou"
    for ruim in ({"ligado": True, "na_steam": "outra"}, {"ligado": True, "na_steam": 3}):
        with pytest.raises(ValueError):
            asyncio.run(handler(_Eu(), ruim))  # type: ignore[arg-type]


@pytest.mark.parametrize("escolha", [PADRAO, "big-picture"])
def test_o_tique_da_06_acende_o_que_o_daemon_guardou(escolha: str) -> None:
    """O pacote da 06 marca no «Na Steam» o que o daemon devolveu no estado completo."""
    from hefesto_dualsense4unix.interface import pacotes
    from hefesto_dualsense4unix.interface.pacotes import a06_navegacao as a06

    st = {"navegacao": {"big_picture": {"ligado": True, "na_steam": escolha}}}
    ctx = pacotes.Contexto(state=st, mesa=[], conectados=[], estados={})
    assert a06.pacote(ctx)["mesa"]["na-steam"] == escolha
