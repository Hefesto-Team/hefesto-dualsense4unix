"""Uma régua por item da A-CONEXOES-LIMPA-O-MAPA-UNICO-E-O-RADIO-LEVA-OS-QUATRO-COM-TUDO-01.

MORDIDAS: aba fora de `monta.ABAS_SEM_A_FITA` (a2); outro tamanho no `.marca-nome` (a3_a4);
`box-shadow` no `pulso-pede` (a5); `_lembrar_a_aba` com o `_trocando` ligado (a1); coluna fora da
ordem em `COLUNAS_DA_LINHA` (b5); `gc-apoio` no cartão (b1); `teto_de_pontes` fixo (c2); `None` em
`SINAIS_TENTADOS` (c3); `<select id="perfil">` no `mapa.py` (d2_d3); `classes="ds"` sem `ds-svg`
(d4); `desenho_do_aparelho` devolvendo o tipo (e1); `html_dos_achados` sem grupos (e2);
`rd-bluetooth` fora do sprite (e3); `.painel-trilho` sem `overflow:hidden` (e4); o `alvo` mandando
sempre o `index` do cartão (g2).
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.integrations import cor_do_plastico, receptor_sem_fio
from hefesto_dualsense4unix.integrations import radio_da_mesa as rm
from hefesto_dualsense4unix.interface import movimento_da_casa
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from hefesto_dualsense4unix.interface.pacotes import a13_mapa_do_controle as a13

monta = importlib.import_module("hefesto_dualsense4unix.interface.monta")

RAIZ = Path(__file__).resolve().parents[2]
MOCKUP = RAIZ / "mockup"
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
ABAS = sorted(MOCKUP.glob("[01][0-9]-*.html"))


def _html(nome: str) -> str:
    return (MOCKUP / nome).read_text(encoding="utf-8")


def _ensaio() -> object:
    caminho = RAIZ / "scripts" / "ensaios" / "a_ponte_em_fatias_no_ar.py"
    spec = importlib.util.spec_from_file_location("a_ponte_em_fatias_no_ar_0212", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def test_a2_a_barra_de_selecionar_saiu_de_todas_as_abas() -> None:
    """Prova da D-0212-A-BARRA-SELECIONAR-SAI-DE-TODAS-AS-ABAS."""
    assert len(ABAS) == 10
    assert {a for _, a in monta.ABAS} <= monta.ABAS_SEM_A_FITA
    for pagina in ABAS:
        texto = pagina.read_text(encoding="utf-8")
        corpo = texto.split("</head>", 1)[-1]
        assert not re.search(r'class="fita[ "]', corpo), pagina.name
        assert "Selecionar:" not in corpo, pagina.name
        assert 'class="perfil-ativo' in corpo, pagina.name


def test_a3_a4_o_nome_cresce_e_o_painel_vai_de_borda_a_borda() -> None:
    """Prova da D-0212-O-TOPO-CRESCE-E-A-JANELA-VAI-DE-BORDA-A-BORDA."""
    topo = (INTERFACE / "topo.html").read_text(encoding="utf-8")
    assert re.search(r"\.marca-nome\{[^}]*font-size:28px", topo)
    assert re.search(r"\.logo svg\{[^}]*width:66px;height:66px", topo)
    assert "--recuo-do-corpo:0px" in topo
    janela = re.search(r"\n  \.janela\{([^}]*)\}", topo)
    assert janela is not None
    regra = janela.group(1)
    assert "width:100%" in regra and "max-width:100%" in regra
    for sobra in ("border:", "border-radius", "box-shadow"):
        assert sobra not in regra, sobra


def test_a5_o_pulso_anima_so_transform_e_opacity() -> None:
    texto = _html("08-conexoes.html")
    quadros = re.search(r"@keyframes pulso-pede\{(.*?\})\s*\}", texto, re.S)
    assert quadros is not None
    assert "box-shadow" not in quadros.group(1)
    assert "transform" in quadros.group(1) and "opacity" in quadros.group(1)
    regra = re.search(r"\.cd-pulso,\.radio \.ar-pulso\{([^}]*)\}", texto)
    assert regra is not None and "animation" not in regra.group(1)
    antes = texto[: texto.index("@keyframes pulso-pede")]
    assert antes.rstrip().endswith("infinite}")
    assert "prefers-reduced-motion:no-preference" in antes[-400:]


def test_a5_as_secoes_deslizam_e_as_barras_respiram_pelo_hz_medido() -> None:
    folha = movimento_da_casa.folha_do_movimento()
    assert "hef-desliza" in folha
    assert f"@keyframes hef-desliza{{from{{{movimento_da_casa.DE_ONDE_A_SECAO_DESLIZA}}}}}" in folha
    assert folha.index("hef-desliza") > folha.index("prefers-reduced-motion:no-preference")
    for propriedade in re.findall(r"([a-z-]+):", movimento_da_casa.DE_ONDE_A_SECAO_DESLIZA):
        assert propriedade in ("opacity", "transform")
    assert [a08.nivel_do_respiro(hz) for hz in (None, 0, 0.5, 30, 60, 124, 125, 249, 250, 800)] == [
        0, 0, 0, 1, 2, 2, 3, 3, 4, 4]
    assert a08.nivel_do_respiro(True) == 0
    texto = _html("08-conexoes.html")
    for nivel in range(1, 5):
        assert f'.radio .ar-linha[data-respira="{nivel}"]{{--respira:' in texto


def test_a1_a_janela_lembra_cada_aba_so_na_memoria_do_processo() -> None:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")
    from hefesto_dualsense4unix.interface import hefesto_vivo

    piloto = SimpleNamespace(_trocando=False, pagina="08-conexoes.html")
    visto = {"secoes": {"cx8-2": False, "cx8-3": True}, "rolagem": {"#miolo": 312, "x": "nada"},
             "foco": "#rd-conectar"}
    hefesto_vivo.Piloto._lembrar_a_aba(piloto, "08-conexoes.html", visto)
    assert piloto._memoria_das_abas == {"08-conexoes.html": {
        "secoes": {"cx8-2": False, "cx8-3": True}, "rolagem": {"#miolo": 312.0},
        "foco": "#rd-conectar"}}
    hefesto_vivo.Piloto._lembrar_a_aba(piloto, "09-sistema.html", {"secoes": {"a": True}})
    assert list(piloto._memoria_das_abas) == ["08-conexoes.html"]
    piloto._trocando = True
    hefesto_vivo.Piloto._lembrar_a_aba(piloto, "08-conexoes.html", {"secoes": {"cx8-2": True}})
    assert piloto._memoria_das_abas["08-conexoes.html"]["secoes"]["cx8-2"] is False
    rodados: list[str] = []
    piloto.ponte = SimpleNamespace(rodar=rodados.append)
    piloto._trocando = False
    hefesto_vivo.Piloto._repor_a_aba(piloto)
    assert len(rodados) == 1
    assert json.dumps(piloto._memoria_das_abas["08-conexoes.html"]) in rodados[0]
    script = hefesto_vivo.MEMORIA_DA_ABA
    assert ".quadro > input.abre" in script
    for proibido in ("localStorage", "sessionStorage", "indexedDB", "cookie"):
        assert proibido not in script


def test_b5_a_linha_tem_as_cinco_colunas_fixas_na_ordem() -> None:
    """Prova da D-0212-A-LINHA-DO-CONTROLE-TEM-CINCO-COLUNAS-FIXAS."""
    assert [rotulo for _, rotulo, _ in a08.COLUNAS_DA_LINHA] == [
        "Entrada", "Giroscópio", "Mic", "Som", "Vibração"]
    texto = _html("08-conexoes.html")
    linhas = re.findall(r'<div class="linha[^"]*"[^>]*>.*?<button class="menu-da-linha"', texto,
                        re.S)
    com_colunas = [ln for ln in linhas if 'class="coluna ' in ln]
    assert len(com_colunas) >= 4
    for linha in com_colunas:
        assert re.findall(r'class="coluna (entrada|giro|mic|som|vibra)', linha) == [
            "entrada", "giro", "mic", "som", "vibra"]
    assert "Pelo BT, som ou vibração, um por vez" not in texto
    assert 'class="conta-da-vaga' not in texto


def test_b2_b4_a_sala_sem_rotulo_sem_procurar_e_sem_receptor_usb_no_adaptador() -> None:
    texto = _html("08-conexoes.html")
    corpo = texto.split("</head>", 1)[-1]
    assert "Dispositivos conectados" not in corpo
    assert "Examinar entradas" not in corpo
    assert 'data-campo="radio-um-so"' in corpo
    sala = corpo[corpo.index('data-campo="radio-sala"'):]
    sala = sala[: sala.index("</section>")] if "</section>" in sala else sala
    assert "Receptor 2,4G" not in sala
    assert a08.GLIFO_SEM_NOME == "ajuda"
    assert a08.pergunta_de_esquecer({"nome": "Branco", "tipo": "controle"}) == "Esquecer Branco?"


def test_b1_o_cartao_nao_leva_o_apoia_e_a_fileira_ocupa_a_largura() -> None:
    selos = a08.html_dos_selos([("USB", True, "Pelo USB"), ("bateria", False, "Bateria")])
    assert len(re.findall(r'class="gc-selo( on)?"', selos)) == 2
    assert selos.count('class="gc-selo on"') == 1
    texto = _html("08-conexoes.html")
    corpo = texto.split("</head>", 1)[-1]
    assert "gc-apoio" not in texto and 'data-campo="apoio-opcoes"' not in corpo
    cartoes = re.findall(r'<span class="gc-selos">(.*?)</span></span>', corpo, re.S)
    assert cartoes and all(c.count('class="gc-selo') == 5 for c in cartoes)
    assert "apoio" not in corpo.lower() and ">Apoia<" not in corpo
    pe = re.search(r'<div class="gc-pe">(.*?)</div>', corpo, re.S)
    assert pe is not None and pe.group(1).index('class="gc-dono"') < pe.group(1).index("gc-diag")
    assert ".gc-pe{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr)" in texto
    assert ".ferramentas{display:grid;grid-auto-flow:column;" in texto
    assert "grid-auto-flow:column;grid-auto-columns:minmax(0,1fr)" in texto
    fileira = re.search(r'<div class="ferramentas">(.*?)</div>', corpo, re.S)
    assert fileira is not None
    assert 'href="#acionador"' in fileira.group(1)
    assert 'data-gesto="usar-como-botoes"' in fileira.group(1)
    rotulos = [r.strip() for r in re.findall(r"</svg>([^<]+)</a>", fileira.group(1))]
    assert rotulos == ["Mapear entradas", a08.USAR_COMO_BOTOES, "Mapa do controle",
                       "Mapa das conexões"]


def test_b1_o_usar_como_botoes_abre_no_aparelho_de_entrada(
        monkeypatch: pytest.MonkeyPatch) -> None:
    um = {"id": "046d:c31c", "tipo": a08.TIPO_ENTRADA, "nome": "Pedal"}
    outro = {"id": "0c45:7403", "tipo": a08.TIPO_ENTRADA, "nome": "Teclado de um botão"}
    sem = a08.botao_do_usar_como({"aparelhos": []})
    assert 'class="btn usar-como apagado"' in sem and 'aria-disabled="true"' in sem
    assert f'title="{a08.DICA_SEM_ACIONADOR}"' in sem and a08.SEM_ACIONADOR in sem
    com = a08.botao_do_usar_como({"aparelhos": [um]})
    assert 'class="btn usar-como"' in com and 'aria-disabled="false"' in com
    assert f'title="{a08.DICA_DO_USAR_COMO}"' in com
    assert 'href="#acionador"' in com and 'data-gesto="usar-como-botoes"' in com
    assert a08.opcoes_de_acionador({"aparelhos": [um]}, None) == ""
    assert a08.opcoes_de_acionador({"aparelhos": [um, outro]}, None).count("<option") == 2
    monkeypatch.setattr(a08, "_CENA_NA_TELA", {"aparelhos": []})
    monkeypatch.setattr(a08, "_RASCUNHO", None)
    with pytest.raises(RuntimeError, match=a08.SEM_ACIONADOR):
        a08.usar_como_botoes(None, {}, None)
    assert a08.campos_do_acionador({"aparelhos": []})["acionador-nenhum"] == "sim"


APAGA_O_USAR_COMO = r"""
(function(){
  const b = document.querySelector('.ferramentas .btn.usar-como');
  b.classList.add('apagado'); b.setAttribute('aria-disabled', 'true');
  return 'ok';
})()
"""
MEDE_O_USAR_COMO = r"""
(function(){
  const b = document.querySelector('.ferramentas .btn.usar-como'), q = b.getBoundingClientRect();
  const sob = document.elementFromPoint(q.left + q.width / 2, q.top + q.height / 2);
  const espera = window.setTimeout;
  window.setTimeout = function(f){ f(); return 1; };
  const passa = (el) => { const r = el.getBoundingClientRect();
    el.dispatchEvent(new MouseEvent('mousemove', {bubbles: true, clientX: r.left + 2,
                                                  clientY: r.top + 2}));
    return window.__hefDica.texto(); };
  const fora = {sob_o_mouse: b.contains(sob), cursor: getComputedStyle(b).cursor, dica: passa(b)};
  b.click();
  fora.apagado_abre = location.hash;
  passa(document.querySelector('.tn-tit, h1, body'));
  b.classList.remove('apagado'); b.setAttribute('aria-disabled', 'false');
  fora.dica_aceso = passa(b);
  window.setTimeout = espera;
  b.click();
  fora.aceso_abre = location.hash;
  return JSON.stringify(fora);
})()
"""


def test_b1_o_usar_como_apagado_mostra_a_dica_e_nao_abre_a_janela() -> None:
    """Apagado, o botão segue sob o mouse, a dica da casa diz por que está apagado e o que o
    acende já no PRIMEIRO pairar, e o clique não abre a janela; aceso, a dica diz o que faz, e
    abre. A régua lê a bolha da dica da casa (`DICA_DA_CASA`), e não o `title`, que a bolha colhe ao
    nascer (O-PRIMEIRO-PAIRAR-DO-BOTAO-APAGADO-DIZ-POR-QUE-01, 04/12/2026).
    MORDIDA: `pointer-events:none` no `.ferramentas .btn.apagado` tira o botão de sob o mouse;
    sem o `preventDefault` do `aria-disabled`, o apagado abre a janela; sem o par
    `data-dica-aceso`/`data-dica-apagado` no `textoDe` da dica da casa, o botão apagado na hora
    mostra a dica de aceso (md5 conferido)."""
    from hefesto_dualsense4unix.interface.hefesto_vivo import DICA_DA_CASA
    from tests.unit.test_a_secao_cabe_o_painel_aberto import _no_webkit

    f = _no_webkit(MOCKUP / "08-conexoes.html", 0, prepara=DICA_DA_CASA + ";" + APAGA_O_USAR_COMO,
                   mede=MEDE_O_USAR_COMO)
    assert f["sob_o_mouse"] is True and f["cursor"] == "help", f
    assert (f["dica"], f["dica_aceso"]) == (a08.DICA_SEM_ACIONADOR, a08.DICA_DO_USAR_COMO), f
    assert (f["apagado_abre"], f["aceso_abre"]) == ("", "#acionador"), f


def test_b6_cada_linha_diz_quem_tira_os_seus_canais() -> None:
    """Prova da D-0212-OS-CULPADOS-SE-ACENDEM-SOB-O-MOUSE-E-O-DESCOBRIR-A-FAIXA-E-UM-FLUXO."""
    perdido = SimpleNamespace(estado=a08.faixas_do_ar.PERDIDO)
    linha = SimpleNamespace(celulas=[
        SimpleNamespace(estado=perdido.estado, dono="w1"),
        SimpleNamespace(estado=perdido.estado, dono="w1"),
        SimpleNamespace(estado=perdido.estado, dono=a08.faixas_do_ar.RUIDO),
        SimpleNamespace(estado="livre", dono=""),
    ])
    falas = a08.quem_tira_canais(linha, {"w1": "Wi-Fi"}, {"w1": "2,4 GHz · canal 6"})
    assert falas["w1"] == "Wi-Fi canal 6 tira 2 canais"
    assert falas[a08.faixas_do_ar.RUIDO].endswith("tira 1 canal")
    texto = _html("08-conexoes.html")
    assert "data-tira=" in texto and 'class="p" data-dono=' in texto
    assert "function osCulpados(" in texto
    assert a08.tipo_na_legenda("gamepad") == "controle"
    assert a08.tipo_na_legenda("fone") == a08.tipo_na_legenda("caixa") == a08.TIPO_ACESSORIO
    assert a08.tipo_na_legenda("mouse") == "mouse" and a08.tipo_na_legenda("webcam") == ""
    assert 'data-legenda="' in texto and "l.getAttribute('data-legenda')" in texto
    assert ".radio .ar-legenda button{display:none;" in texto
    assert ".radio .ar-legenda button.a-vista{display:flex}" in texto


PAIRA_NO_CANAL_NO_ICONE_E_NA_LINHA = r"""
(function(){
  const espera = window.setTimeout;
  window.setTimeout = function(f){ f(); return 1; };
  const r = document.getElementById('cx8-3'); if (r) r.checked = true;
  document.getElementById('rd-secao').open = true;
  const ve = (el) => { if (!el) return false; el.getAnimations().forEach(a => a.finish());
    const c = getComputedStyle(el), q = el.getBoundingClientRect();
    return c.display !== 'none' && c.visibility !== 'hidden' && +c.opacity > 0 && q.width > 0; };
  const paira = (el) => { const q = el.getBoundingClientRect();
    for (const tipo of ['mouseover', 'mousemove'])
      el.dispatchEvent(new MouseEvent(tipo, {bubbles: true, clientX: q.left + 1,
                                             clientY: q.top + 1}));
    return {dica: window.__hefDica.texto(),
            balao: ve(document.querySelector('.radio .ar-balao'))}; };
  const linha = document.querySelector('.radio .ar-linha[data-tira]');
  const fora = {canal: paira(linha.querySelector('.ar-faixa i.p')),
                icone: paira(linha.querySelector('.ar-rot [data-hef-dica], .ar-rot')),
                linha: paira(linha)};
  window.setTimeout = espera;
  return JSON.stringify(fora);
})()
"""


PUBLICADA = INTERFACE / "paginas"  # (noqa-acento)


@pytest.mark.parametrize("pasta", [MOCKUP, PUBLICADA], ids=["desenho", "publicada"])
def test_b6_a_dica_do_canal_e_o_balao_de_quem_tira_nao_abrem_juntos(pasta: Path) -> None:
    """No canal perdido, a dica da casa (o trecho e a origem do voto de 04/12) abre e o balão
    «… tira N canais» se esconde enquanto a dica está aberta; nenhuma dica da seção abre junto com o
    balão, e na linha sem dica o balão segue aceso. Antes, os dois abriam juntos e a dica cobria o
    balão (05/12/2026, segunda conferência do conexoes-0412; decisão por delegação, a validar).
    Prova da D-0512-A-DICA-E-O-BALAO-NUNCA-ABREM-JUNTOS, no desenho e na página publicada.
    MORDIDA (05/12/2026, md5 conferido): sem a linha `.pistas:has([aria-describedby~="hef-dica"])
    .ar-balao` no mockup 08 ou na página publicada, o balão segue visível sob a dica → reprova."""
    from hefesto_dualsense4unix.interface.hefesto_vivo import DICA_DA_CASA
    from tests.unit.test_a_secao_cabe_o_painel_aberto import _no_webkit

    f = _no_webkit(pasta / "08-conexoes.html", 0, prepara=DICA_DA_CASA,
                   mede=PAIRA_NO_CANAL_NO_ICONE_E_NA_LINHA)
    assert "perdido para" in f["canal"]["dica"] and "(canais " in f["canal"]["dica"], f
    assert f["icone"]["dica"] and f["linha"]["dica"] == "", f
    assert [f[k]["balao"] for k in ("canal", "icone", "linha")] == [False, False, True], f


def test_b7_o_descobrir_a_faixa_e_um_fluxo_de_passos() -> None:
    """Prova da D-0212-OS-CULPADOS-SE-ACENDEM-SOB-O-MOUSE-E-O-DESCOBRIR-A-FAIXA-E-UM-FLUXO."""
    passos = [chave for chave, _ in receptor_sem_fio.TRILHA_DOS_PASSOS]
    assert passos == [receptor_sem_fio.PASSO_TIRE, receptor_sem_fio.PASSO_MEDINDO_SEM,
                      receptor_sem_fio.PASSO_PONHA, receptor_sem_fio.PASSO_MEDINDO_COM]
    assert set(receptor_sem_fio.FALA_DO_PASSO) == {*passos, receptor_sem_fio.PASSO_ACHOU,
                                                   receptor_sem_fio.PASSO_NADA}
    janela = a08.html_da_descoberta(
        dict.fromkeys(("descoberta-passo", "descoberta-quem", "descoberta-alvo",
                       "descoberta-fim"), ""), "none")
    assert janela.count('class="df-passo"') == 4
    assert 'data-campo="descoberta-passo"' in janela and 'data-gesto="receptor-cancelar"' in janela
    pagina = _html("08-conexoes.html")
    assert '> .df-cx[data-passo]:not([data-passo=""])' in pagina
    assert '> .df-cx:not([data-passo=""])' not in pagina, "sem o atributo a janela nasce aberta"
    achada = a08.faixa_achada((18, 31), "mouse")
    assert achada.count('class="b"') == 13 and "Canais 18 a 30" in achada
    a08._DESCOBERTA.iniciar("046d:c52b", 0.0)
    try:
        assert a08.campos_da_descoberta({})["descoberta-passo"] == receptor_sem_fio.PASSO_TIRE
        a08.receptor_cancelar(None, {}, None)
        assert a08.campos_da_descoberta({})["descoberta-passo"] == ""
    finally:
        a08._DESCOBERTA.cancelar()


def test_c2_as_constantes_medidas_tem_nome_e_o_teto_fixo_saiu() -> None:
    """Prova da D-0212-O-TETO-DE-PONTES-SAI-DA-CONTA-MEDIDA."""
    assert not hasattr(rm, "N_MAX_PONTES")
    assert rm.PONTES_POR_ADAPTADOR_MEDIDO == 4
    assert rm.CUSTO_DA_PONTE_FATIAS_S == 165
    assert rm.ENTRADA_SATURADA_FATIAS_S == 1419
    assert rm.HZ_MINIMO_DE_ENTRADA_COM_PONTE == 110
    assert "02/12/2026" in rm.MEDIDA_DAS_PONTES and "fatias-quarta.jsonl" in rm.MEDIDA_DAS_PONTES
    assert a08.PONTES_POR_ADAPTADOR == rm.PONTES_POR_ADAPTADOR_MEDIDO


@pytest.mark.parametrize(("controles", "teto"),
                         [(1, 4), (2, 4), (3, 4), (4, 4), (5, 3), (6, 1), (7, 0)])
def test_c2_o_teto_sai_da_conta(controles: int, teto: int) -> None:
    """Prova da D-0212-O-TETO-DE-PONTES-SAI-DA-CONTA-MEDIDA."""
    assert rm.teto_de_pontes(controles) == teto
    assert rm.n_max_do_adaptador(controles) == teto
    assert rm.cabe_no_adaptador(rm.ENTRADA_SATURADA_FATIAS_S, controles=controles,
                                pontes=teto) is True
    assert rm.cabe_no_adaptador(rm.ENTRADA_SATURADA_FATIAS_S, controles=controles,
                                pontes=teto + 1) is False


@pytest.mark.parametrize(("pontes", "medido_hz"),
                         [(0, 177.4), (1, 149.4), (2, 137.3), (3, 114.3), (4, 114.8)])
def test_c2_a_conta_com_a_divisao_igual_acompanha_a_medida(pontes: int, medido_hz: float) -> None:
    previsto = rm.hz_de_entrada_com_pontes(4, pontes)
    assert previsto == pytest.approx(medido_hz, abs=8.0)
    assert previsto >= rm.HZ_MINIMO_DE_ENTRADA_COM_PONTE
    parte = rm.parte_de_cada_ponte(4, pontes)
    assert 0.5 <= parte <= 1.0
    if pontes == 4:
        assert parte == pytest.approx(0.817, abs=0.01)
        assert previsto == pytest.approx(rm.HZ_MINIMO_DE_ENTRADA_COM_PONTE)


def test_c3_o_auto_nunca_tenta_o_silencio_e_a_saida_parada_invalida_a_janela() -> None:
    ensaio = _ensaio()
    assert None not in ensaio.SINAIS_TENTADOS
    assert all(isinstance(nivel, float) for nivel in ensaio.SINAIS_TENTADOS)
    assert ensaio.SAIDA_MINIMA_POR_PONTE == rm.HZ_DA_PONTE / 2
    assert ensaio.motivo_da_saida_parada(0, 44.0, 44.0) == ""
    assert ensaio.motivo_da_saida_parada(2, None, 44.0) == ""
    assert ensaio.motivo_da_saida_parada(3, 292.6, 44.2) == ""
    parada = ensaio.motivo_da_saida_parada(2, 45.3, 44.2)
    assert "sem escrever" in parada and "2 ponte" in parada
    assert ensaio.motivo_da_saida_parada(1, 60.0, None) == ""
    assert ensaio.motivo_da_saida_parada(4, 100.0, None) != ""


def test_d2_d3_o_cabecalho_do_mapa_diz_onde_guarda_e_deixa_escolher_o_modelo() -> None:
    """Prova da D-0212-O-MAPA-DO-CONTROLE-E-UMA-TELA-SO."""
    texto = _html("mapa-do-controle.html")
    corpo = texto.split("</head>", 1)[-1]
    for saiu in ('<select id="perfil"', 'id="nome"', 'data-campo="usar-em"',
                 'data-campo="etiqueta"', "mapa-nome", "mapa-usar-em"):
        assert saiu not in corpo, saiu
    assert '<input type="hidden" id="perfil" data-gesto="mapa-perfil"' in corpo, (
        "a porta segue a âncora sem caixa na tela")
    assert 'data-campo="guarda-em"' in corpo
    modelos = re.search(r'<select id="modelo"[^>]*>(.*?)</select>', corpo, re.S)
    assert modelos is not None
    valores = re.findall(r'<option value="([^"]+)"', modelos.group(1))
    tabela = cor_do_plastico.ler_a_tabela()
    assert sorted(valores) == sorted(cor.id for cor in tabela.values())
    assert len(valores) == len(set(valores)) == len(tabela)
    for modelo in valores:
        assert f'svg[data-colorway="{modelo}"]' in texto, modelo
    assert "modelo.addEventListener('change'" in texto
    for gesto in ("mapa-nome", "mapa-usar-em"):
        assert (a13.PAGINA, gesto) not in a13.GESTOS
    assert (a13.PAGINA, "mapa-perfil") in a13.GESTOS


def test_d2_o_guardar_diz_o_jogo_o_freestyle_ou_o_computador(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc

    ctx = SimpleNamespace(state={})
    monkeypatch.setattr(a13, "_nome_do_ativo", lambda _ctx: "")
    assert a13.guarda_em(ctx) == a13.GUARDA_NO_COMPUTADOR == "Computador"
    monkeypatch.setattr(a13, "_nome_do_ativo", lambda _ctx: "Elden Ring")
    monkeypatch.setattr(opc, "e_o_freestyle", lambda nome: False)
    assert a13.guarda_em(ctx) == "Elden Ring"
    monkeypatch.setattr(opc, "e_o_freestyle", lambda nome: True)
    assert a13.guarda_em(ctx) == a13.GUARDA_NO_FREESTYLE == "Freestyle"


def test_d4_o_desenho_do_mapa_e_o_dos_cartoes_da_gestao() -> None:
    mapa = _html("mapa-do-controle.html")
    assert re.search(r'<svg data-colorway="[^"]+" class="ds ds-svg"', mapa)
    for velha in ("peca cheia", 'class="sobre ', ".ds .peca.cheia"):
        assert velha not in mapa, velha
    regras = monta.css_do_desenho_em_contorno(".mc .ds")
    assert monta.CSS_DA_BARRA_DE_LUZ in regras
    for regra in re.findall(r"\.ds-svg[^{]*\{[^}]*\}", regras):
        assert regra in mapa, regra
    gestao = _html("08-conexoes.html")
    assert f".gc-item {monta.CSS_DA_BARRA_DE_LUZ}" in gestao
    fonte = (INTERFACE / "mapa.py").read_text(encoding="utf-8")
    assert fonte.count("monta.svg(") == 1
    assert "teclas_cheias(x)" not in fonte.split("def controle(pecas):", 1)[1].split("\ndef ", 1)[0]


@pytest.mark.parametrize(("tipo", "classe", "aparencia", "nome", "desenho"), [
    ("outro", 0x000104, None, "", "computador"),
    ("caixa", 0x04043C, None, "", "tv"),
    ("caixa", 0x000414, None, "", "caixa"),
    ("outro", 0x00090C, None, "", "balanca"),
    ("outro", 0x000910, None, "", "saude"),
    ("outro", None, 0x0C80, "", "balanca"),
    ("outro", None, 0x0340, "", "saude"),
    ("outro", None, 0x0140, "", "tv"),
    ("outro", None, 0x0080, "", "computador"),
    ("outro", None, 0x07C0, "", "luz"),
    ("outro", None, 0x0941, "", "fone"),
    ("outro", None, None, "Band 9 Active", "pulseira"),
    ("relogio", 0x000704, None, "Band 9 Active", "pulseira"),
    ("outro", None, None, "Scale S400", "balanca"),
    ("outro", None, None, "Smart TV", "tv"),
    ("outro", None, None, "Bandeira", "outro"),
    ("outro", None, None, "", "outro"),
    ("teclado", 0x000104, 0x0C80, "Scale TV", "teclado"),
    ("controle", None, None, "Band", "controle"),
])
def test_e1_o_desenho_do_achado_sai_da_classe_da_aparencia_e_da_palavra_do_nome(
        tipo: str, classe: int | None, aparencia: int | None, nome: str, desenho: str) -> None:
    """Prova da D-0212-CADA-ACHADO-DO-PAREAR-TEM-O-DESENHO-DO-TIPO."""
    assert a08.desenho_do_aparelho(tipo, classe, aparencia, nome) == desenho


def _achado(n: int, nome: str, tipo: str, forca: int | None, desenho: str = "") -> dict:
    return {"id": f"X{n}", "nome": nome, "tipo": tipo, "desenho": desenho or tipo,
            "forca": forca, "conhecido": n == 0}


def test_e2_os_achados_vem_em_grupos_com_o_desenho_o_tipo_dito_e_o_sinal_em_barras() -> None:
    """Prova da D-0212-A-JANELA-DE-PAREAR-E-UMA-LISTA-EM-GRUPOS-ENCOSTADA-NA-BORDA."""
    perto = [_achado(0, "DualSense", "controle", -50),
             _achado(1, "Balança", "outro", -78, "balanca"),
             _achado(2, "Fone", "fone", -60), _achado(3, "Teclado", "teclado", -70),
             _achado(4, a08.SEM_NOME, "outro", -90), _achado(5, "Sala", "caixa", None, "tv")]
    html = a08.html_dos_achados(perto)

    assert re.findall(r'<div class="grupo" data-grupo="(\w+)" data-alvo="grupo-\1">'
                      r'<span class="grupo-rot">([^<]+)<i>(\d+)</i>', html) == [
        ("controles", "Controles", "1"), ("som", "Som", "2"), ("entrada", "Entrada", "1"),
        ("outros", "Outros aparelhos", "2")]
    linhas = re.findall(r'<div class="achado" data-alvo="(X\d)".*?</button></div>', html)
    assert linhas == ["X0", "X2", "X5", "X3", "X1", "X4"]
    por_id = {m.group(1): m.group(0) for m in re.finditer(
        r'<div class="achado" data-alvo="(X\d)".*?</button></div>', html)}
    glifo = {k: re.search(r'href="#rd-([\w-]+)"', v).group(1) for k, v in por_id.items()}
    assert glifo == {"X0": "ds", "X1": "balanca", "X2": "fone", "X3": "teclado",
                     "X4": a08.GLIFO_SEM_TIPO, "X5": "tv"}
    dito = {k: (re.search(r'<span class="tipo">([^<]+)</span>', v) or [None, ""])[1]
            for k, v in por_id.items()}
    assert dito == {"X0": "Controle", "X1": "", "X2": "", "X3": "", "X4": a08.SEM_TIPO, "X5": "TV"}
    barras = {k: next(iter(re.findall(r'title="Sinal: (-?\d+) dBm" data-barras="(\d)"', v)), ())
              for k, v in por_id.items()}
    assert barras["X0"] == ("-50", "4") and barras["X2"] == ("-60", "3")
    assert barras["X3"] == ("-70", "2") and barras["X1"] == ("-78", "2")
    assert barras["X4"] == ("-90", "1") and barras["X5"] == ()
    assert 'class="sinal"' not in por_id["X5"]
    assert "dBm" not in re.sub(r"<[^>]+>", "", html), "o número do sinal mora na dica"
    assert 'data-gesto="conectar-aparelho" data-alvo="X0"' in por_id["X0"]
    assert 'data-gesto="parear-aparelho" data-alvo="X1"' in por_id["X1"]
    so_um = a08.html_dos_achados([perto[1]])
    assert so_um.count('class="grupo"') == 1 and 'data-grupo="outros"' in so_um
    assert a08.html_dos_achados([]) == ""


def test_e3_todo_desenho_do_parear_esta_no_sprite_e_o_desenho_mostra_os_grupos() -> None:
    """Prova da D-0212-CADA-ACHADO-DO-PAREAR-TEM-O-DESENHO-DO-TIPO."""
    gestao = _html("08-conexoes.html")
    glifos = {g for g, _ in a08.DESENHOS_DO_PAREAR.values()} | {a08.GLIFO_SEM_TIPO, "ds"} | {
        a08.GLIFO_DO_TIPO[t] for t in ("fone", "caixa", "teclado", "mouse", "celular", "relogio",
                                       a08.TIPO_ACESSORIO)}
    assert len(glifos) == 15, "os quinze desenhos aprovados em 02/12/2026"
    for g in sorted(glifos):
        assert gestao.count(f'<symbol id="rd-{g}"') == 1, g
    molde = re.search(r'<template class="painel-molde" data-painel="conectar".*?</template>',
                      gestao, re.S).group(0)
    assert re.findall(r'<div class="grupo" data-grupo="(\w+)"', molde) == [
        g for g, _, _ in a08.GRUPOS_DO_PAREAR]
    assert 'href="#rd-ajuda"' not in molde, "achado com «?» no lugar do desenho"


ABRE_O_CONECTAR = r"""
(function(){
  const r = document.getElementById('cx8-3');
  r.checked = true; r.dispatchEvent(new Event('change', {bubbles: true}));
  const t = document.createElement('style');
  t.textContent = '.radio .painel, .radio .veu{transition:none !important}';
  document.head.appendChild(t);
  document.getElementById('rd-b-conectar').click();
  return 'ok';
})()
"""
MEDE_O_CONECTAR = r"""
(function(){
  const p = document.getElementById('rd-painel'), m = document.querySelector('.miolo');
  const s = document.getElementById('rd-secao').getBoundingClientRect();
  const q = p.getBoundingClientRect(), v = document.getElementById('rd-veu-painel');
  const cab = p.querySelector('.painel-cab');
  const fora = {
    aberto: p.classList.contains('aberto'),
    da_borda: Math.round(p.offsetParent.getBoundingClientRect().right - q.right),
    largura: Math.round(q.width),
    no_miolo: q.bottom <= m.getBoundingClientRect().bottom + 1 && q.top >= s.top - 1,
    veu: getComputedStyle(v).opacity, veu_come_o_clique: getComputedStyle(v).pointerEvents,
    cabecalho: getComputedStyle(cab).position,
    de_lado_aberto: m.scrollWidth - m.clientWidth,
  };
  document.getElementById('rd-fechar').click();
  fora.veu_fechado = getComputedStyle(v).opacity;
  fora.fora_da_vista = getComputedStyle(p).transform !== 'none';
  fora.de_lado_fechado = m.scrollWidth - m.clientWidth;
  return JSON.stringify(fora);
})()
"""
O_TRILHO_CORTA = ".radio .painel-trilho{position:absolute;inset:0;overflow:hidden;"
MENOS_MOVIMENTO = ('@media (prefers-reduced-motion:reduce){\n'
                   '    .radio .painel[data-tipo="conectar"]{transform:none;transition:none}')


def _o_conectar_no_webkit(pagina: Path) -> dict:
    from tests.unit.test_a_secao_cabe_o_painel_aberto import _no_webkit

    return _no_webkit(pagina, 0, prepara=ABRE_O_CONECTAR, mede=MEDE_O_CONECTAR)


def test_e4_o_parear_encosta_na_borda_escurece_o_fundo_e_desliza_sem_rolar_de_lado(
        tmp_path: Path) -> None:
    """Prova da D-0212-A-JANELA-DE-PAREAR-E-UMA-LISTA-EM-GRUPOS-ENCOSTADA-NA-BORDA."""
    gestao = _html("08-conexoes.html")
    assert gestao.count(MENOS_MOVIMENTO) == 1, "o deslize ignora a preferência de menos movimento"
    f = _o_conectar_no_webkit(MOCKUP / "08-conexoes.html")
    assert (f["aberto"], f["da_borda"], f["no_miolo"]) == (True, 0, True), f
    assert (f["veu"], f["veu_fechado"], f["veu_come_o_clique"]) == ("1", "0", "none"), f
    assert f["cabecalho"] == "sticky" and f["fora_da_vista"] is True, f
    assert (f["de_lado_aberto"], f["de_lado_fechado"]) == (0, 0), f"a aba rola de lado: {f}"

    assert gestao.count(O_TRILHO_CORTA) == 1
    cega = tmp_path / "08-sem-o-trilho.html"
    cega.write_text(gestao.replace(O_TRILHO_CORTA, O_TRILHO_CORTA.replace("overflow:hidden;", "")),
                    encoding="utf-8")
    assert _o_conectar_no_webkit(cega)["de_lado_fechado"] > 0, "a régua do trilho não morde"


class _ServicoQueGuardaOAlvo:
    """A ponte e o que o serviço guarda: `controller.target.set` muda o `output_target_index`."""

    def __init__(self, modo: str) -> None:
        self.alvo: int | None = None
        self.modo = modo
        self.pedidos: list[int | None] = []
        self.controles = [
            {"uniq": f"aa:bb:cc:00:00:{n:02x}", "connected": True, "index": n,
             "transport": "usb" if n % 2 else "bt", "player_slot": 4 - n}
            for n in range(3)]

    def chamar_detalhado(self, metodo: str, **params: object) -> tuple[bool, str | None]:
        assert metodo == "controller.target.set", metodo
        self.pedidos.append(params["index"])  # type: ignore[arg-type]
        self.alvo = params["index"]  # type: ignore[assignment]
        return True, None

    def contexto(self) -> object:
        from hefesto_dualsense4unix.interface import mesa_viva
        from hefesto_dualsense4unix.interface.pacotes import Contexto

        estado = {"controllers": self.controles, "output_target_index": self.alvo,
                  "emulation": {"mode": self.modo}}
        return Contexto(state=estado, mesa=mesa_viva.mesa_do_estado(estado, {}),
                        conectados=self.controles)

    def clicar(self, posicao: int) -> str:
        a08.alvo(self.contexto(), {"uniq": self.controles[posicao]["uniq"]}, self)
        return a08._pref_do_alvo(self.contexto())


@pytest.mark.parametrize("modo", [m.no_servico for m in modos.MODOS])
@pytest.mark.parametrize("posicao", [0, 1, 2])
def test_g2_o_segundo_clique_no_so_este_devolve_a_todos(modo: str, posicao: int) -> None:
    """Prova da D-0312-O-SEGUNDO-CLIQUE-NO-SO-ESTE-DEVOLVE-A-TODOS."""
    servico = _ServicoQueGuardaOAlvo(modo)
    outro = (posicao + 1) % 3

    so_este = servico.clicar(posicao)
    assert servico.alvo == posicao and so_este not in ("", a08.TODOS_NA_TELA)
    assert a08._alvo_de_saida(servico.contexto()).count("sim") == 1

    assert servico.clicar(posicao) == a08.TODOS_NA_TELA
    assert servico.alvo is None
    assert a08._alvo_de_saida(servico.contexto())[0] == "sim"

    servico.clicar(posicao)
    assert servico.clicar(outro) not in ("", a08.TODOS_NA_TELA, so_este)
    assert servico.alvo == outro, "trocar de cartão não é devolver a todos"
    assert servico.clicar(outro) == a08.TODOS_NA_TELA
    assert servico.pedidos == [posicao, None, posicao, outro, None]


def test_g2_a_dica_do_cartao_diz_a_volta() -> None:
    gestao = _html("08-conexoes.html")
    assert gestao.count("Outro clique volta a todos.") >= 2
    assert 'data-pref="todos"' not in gestao.split("</head>", 1)[-1]
