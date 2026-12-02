"""Uma régua por item da A-CONEXOES-LIMPA-O-MAPA-UNICO-E-O-RADIO-LEVA-OS-QUATRO-COM-TUDO-01.

MORDIDAS: uma aba fora de `monta.ABAS_SEM_A_FITA` (a2); outro tamanho no `.marca-nome` (a3_a4); o
`box-shadow` de volta ao `pulso-pede` (a5); `_lembrar_a_aba` guardando com o `_trocando` ligado
(a1); uma coluna fora da ordem em `COLUNAS_DA_LINHA` (b5); «Ninguém» na primeira opção de
`opcoes_do_apoio` (b1); `teto_de_pontes` devolvendo o teto fixo (c2); `None` em `SINAIS_TENTADOS`
(c3); o `<select id="perfil">` de volta ao `mapa.py` (d2_d3); `classes="ds"` sem `ds-svg` no
`mapa.controle` (d4).
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from hefesto_dualsense4unix.integrations import cor_do_plastico, receptor_sem_fio
from hefesto_dualsense4unix.integrations import radio_da_mesa as rm
from hefesto_dualsense4unix.interface import hefesto_vivo, monta, movimento_da_casa
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from hefesto_dualsense4unix.interface.pacotes import a13_mapa_do_controle as a13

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
    assert not any(f'aria-label="{a08.NAO_APOIA}"' in c for c in cartoes)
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
    com = a08.botao_do_usar_como({"aparelhos": [um]})
    assert 'class="btn usar-como"' in com and 'aria-disabled="false"' in com
    assert 'href="#acionador"' in com and 'data-gesto="usar-como-botoes"' in com
    assert a08.opcoes_de_acionador({"aparelhos": [um]}, None) == ""
    assert a08.opcoes_de_acionador({"aparelhos": [um, outro]}, None).count("<option") == 2
    monkeypatch.setattr(a08, "_CENA_NA_TELA", {"aparelhos": []})
    monkeypatch.setattr(a08, "_RASCUNHO", None)
    with pytest.raises(RuntimeError, match=a08.SEM_ACIONADOR):
        a08.usar_como_botoes(None, {}, None)
    assert a08.campos_do_acionador({"aparelhos": []})["acionador-nenhum"] == "sim"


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
