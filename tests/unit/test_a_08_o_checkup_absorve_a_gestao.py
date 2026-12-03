"""O CHECK-UP ABSORVE A GESTÃO — A-08-O-CHECKUP-ABSORVE-A-GESTAO-01, 25/09/2026."""
from __future__ import annotations

import pathlib
import re
import sys
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

ENSAIO = RAIZ / "mockup/08-conexoes.html"
PUBLICADA = RAIZ / "src/hefesto_dualsense4unix/interface/paginas/08-conexoes.html"

UNIQS = [f"aa:bb:cc:00:00:0{n}" for n in range(1, 5)]


def _pac() -> Any:
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    return a08_conexoes


class _Controle:
    def __init__(self, microfone: bool | None = None, economia: bool | None = None) -> None:
        self.microfone = microfone
        self.economia = economia


class _Orcamento:
    def __init__(self, teto: str | None) -> None:
        self.teto = teto


class _Declaracao:
    """Dublê da `MaquinaConfig`: só os campos que a linha lê, com a MESMA forma."""

    def __init__(self, controles: dict[str, _Controle] | None = None,
                 teto: str | None = None) -> None:
        self.controles = controles or {}
        self.orcamento = _Orcamento(teto)


def _hex(uniq: str) -> str:
    return uniq.replace(":", "")


def _mesa(vias: list[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    mesa, conectados = [], []
    for n, via in enumerate(vias, start=1):
        u = UNIQS[n - 1]
        mesa.append({"pref": f"p{n}", "uniq": u, "jogador": n, "cor": "", "nome": "DualSense",
                     "via": via.upper(), "transporte": via, "mascara": "Xbox 360"})
        conectados.append({"uniq": u, "transport": via, "connected": True,
                           "battery_pct": 50 + n, "hz_movimento": 480})
    return mesa, conectados


@pytest.mark.parametrize("vias", [["usb"], ["bt"], ["usb", "bt"], ["bt", "usb", "bt", "usb"]])
def test_cada_controle_recebe_o_cartao_de_duas_linhas(vias: list[str]) -> None:
    """Os selos, o dono e o número saem para cada controle; as linhas do cartão e o apoio, não.

    Desde 01/12/2026 o microfone e o «Visto como» moram no Diagnóstico (`itens_do_cartao`).
    MORDIDA: tire o `numero` da coluna do `pacote()` → reprova.
    """
    pac = _pac()
    mesa, conectados = _mesa(vias)
    for c in conectados:
        c["speaker"] = {"volume": 100, "muted": False}
    from hefesto_dualsense4unix.interface.pacotes import Contexto

    ctx = Contexto(state={"controllers": conectados, "native_mode": False,
                          "pontes_confirmadas": {u: True for u in UNIQS}},
                   mesa=mesa, conectados=conectados, estados={})
    original = pac._declaracao
    pac._declaracao = lambda recarregar=False: _Declaracao()  # type: ignore[assignment]
    try:
        saida = pac.pacote(ctx)
    finally:
        pac._declaracao = original  # type: ignore[assignment]
    assert len(saida["colunas"]) == len(vias)
    for n, u in enumerate(UNIQS[: len(vias)], start=1):
        col = saida["colunas"][u]
        for campo in ("nome", "dono", "numero"):
            assert campo in col, f"o controle {n} ({vias[n - 1]}) não recebeu `{campo}`"
        for campo in ("est-mic", "est-som", "est-modo", "est-visto", "apoio-opcoes",
                      "numero-dica"):
            assert campo not in col, f"a linha `{campo}` voltou ao cartão do controle {n}"
        assert col["numero"] == f"P{n}", col["numero"]
        assert f'aria-label="Bateria: {50 + n}%"' in col["nome"], (
            "o selo da bateria diz a carga por extenso na dica")
        assert col["dono"] == "DualSense", "sem nome nem cor, o campo do dono diz o modelo"


def test_o_mic_desligado_por_escolha_tambem_e_certo() -> None:
    """Pedido: *Mic ✓ (também com o mic desligado, se foi escolha)*."""
    pac = _pac()
    u = UNIQS[0]
    dec = _Declaracao({_hex(u): _Controle(microfone=False)})
    mic = pac.itens_do_cartao({"uniq": u, "transport": "bt"}, {}, {}, dec)[0]
    assert mic.texto == pac.MIC_DESLIGADO and mic.estado == pac.CERTO_NO_DIAGNOSTICO


def test_o_mic_pelo_radio_sem_ponte_nao_e_certo() -> None:
    """Pelo rádio, sem ponte confirmada e sem voz medida, o mic não chega."""
    pac = _pac()
    u = UNIQS[1]
    mic = pac.itens_do_cartao({"uniq": u, "transport": "bt"}, {}, {}, _Declaracao())[0]
    assert mic.texto == pac.MIC_SEM_PONTE and mic.estado == pac.AVISO
    no_cabo = pac.itens_do_cartao({"uniq": u, "transport": "usb"}, {}, {}, _Declaracao())[0]
    assert no_cabo.texto == pac.MIC_CHEGA and no_cabo.estado == pac.CERTO_NO_DIAGNOSTICO
    mudo = pac.itens_do_cartao({"uniq": u, "transport": "usb", "audio": {"mic_mudo": True}},
                               {}, {}, _Declaracao())[0]
    assert mudo.texto == pac.MIC_MUDO and mudo.estado == pac.A_CONFERIR


def test_conexao_e_bateria_sairam_do_cartao() -> None:
    """26/09/2026, pedido para remover as linhas de conexão estável."""
    pac = _pac()
    c = {"uniq": UNIQS[0], "transport": "bt", "battery_pct": 40, "hz_movimento": 20}
    assert [i.titulo for i in pac.itens_do_cartao(c, {}, {}, _Declaracao())] == [
        pac.TITULO_DO_MICROFONE, pac.TITULO_DO_VISTO]
    selos = pac.selos_do_cartao(c, {}, {}, _Declaracao())
    assert 'aria-label="Bateria: 40%"' in selos and "40%<" not in selos and "•" not in selos


@pytest.mark.parametrize("via", ["USB", "BT"])
def test_o_cartao_troca_a_via_e_a_carga_por_icones_e_diz_tudo_na_dica(via: str) -> None:
    """MORDIDA: tire o selo da via de `selos_do_cartao` → o ícone e a dica da via somem."""
    pac = _pac()
    c = {"uniq": UNIQS[0], "transport": via.lower(), "battery_pct": 100}
    selos = pac.selos_do_cartao(c, {}, {}, _Declaracao())
    assert f'<span class="gc-selo on" role="img" aria-label="Pelo {via}"' in selos
    assert pac.ICONES_DO_SELO[via] in selos and pac.ICONES_DO_SELO["bateria"] in selos
    assert '<span class="gc-selo on" role="img" aria-label="Bateria: 100%"' in selos
    assert f"{via}</" not in selos and "•" not in selos and "100%<" not in selos
    sem_carga = pac.selos_do_cartao({**c, "battery_pct": None}, {}, {}, _Declaracao())
    assert '<span class="gc-selo" role="img" aria-label="Bateria: sem leitura"' in sem_carga


def test_o_modo_de_conexao_e_o_chip_aceso_da_jogar(monkeypatch: pytest.MonkeyPatch) -> None:
    """*«Modo de conexão (DualSense)»*: o nome do chip que a aba Jogar acende.

    MORDIDA: devolva o ``MODO_PELO_HEFESTO`` fixo em `modo_da_fileira` → reprova.
    """
    pac = _pac()
    from hefesto_dualsense4unix.interface.pacotes import a01_jogar

    c = {"uniq": UNIQS[0], "transport": "usb"}

    def modo(st: dict[str, Any]) -> str:
        return pac.itens_do_cartao(c, {}, st, _Declaracao())[1].texto

    assert pac.MODO_NATIVO in modo({"native_mode": True})
    monkeypatch.setattr(a01_jogar, "_estado_da_tela",
                        lambda st: {"modo-aceso": "xbox", "steam-input-aceso": ""})
    assert "Modo de conexão: Xbox" in modo({"native_mode": False})
    monkeypatch.setattr(a01_jogar, "_estado_da_tela",
                        lambda st: {"modo-aceso": "", "steam-input-aceso": "steam"})
    assert "Modo de conexão: Steam Input" in modo({"native_mode": False})
    monkeypatch.setattr(a01_jogar, "_estado_da_tela",
                        lambda st: {"modo-aceso": "dualsense", "steam-input-aceso": ""})
    assert "Modo de conexão: Sony DualSense" in modo({"native_mode": False})
    assert "Modo de conexão: Navegação" in pac.itens_do_cartao(
        c, {}, {"native_mode": False}, _Declaracao(), "Navegação")[1].texto


def test_o_dono_mostra_o_nome_ou_p_n() -> None:
    from hefesto_dualsense4unix.interface.pacotes import nome_do_jogador
    pac = _pac()
    u = UNIQS[0]
    assert pac.dono_na_linha({nome_do_jogador.mac(u): "Sala"}, u, 1) == "Sala"
    assert pac.dono_na_linha({}, u, 3) == "P3"


@pytest.mark.parametrize("digitado, gravado", [("Ana", "Ana"), ("", ""), ("P2", ""), (" p 2 ", "")])
def test_escrever_o_dono_grava_no_alias_e_apagar_volta_ao_p_n(
        digitado: str, gravado: str, monkeypatch: pytest.MonkeyPatch,
        tmp_path: pathlib.Path) -> None:
    """MORDIDA: tire o `_SO_O_NUMERO` → «P2» vira nome gravado e reprova."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    from hefesto_dualsense4unix.interface.pacotes import nome_do_jogador
    pac = _pac()
    chamadas: list[tuple[str, str]] = []

    class _Escrita:
        feita = True

    monkeypatch.setattr(pac, "_alias_do_aparelho",
                        lambda e, n: (chamadas.append((e, n)), _Escrita())[1])
    monkeypatch.setattr(nome_do_jogador, "nomes_dos_donos",
                        lambda: {nome_do_jogador.mac(UNIQS[1]): "Antigo"})
    pac.dono_renomear(None, {"uniq": UNIQS[1], "valor": digitado}, None)
    assert chamadas == [(UNIQS[1].upper(), gravado)]


def test_a_tela_do_mapear_pinta_a_foto_do_dono() -> None:
    pac = _pac()
    parado = pac.campos_do_mapear({"estado": "parado", "portas": []})
    assert parado["mapear-diz"] == pac.MAPEAR_DIZ["parado"]
    porta = {"rotulo": "Entrada 3", "usb": "2.0", "hub": "", "storm": 2,
             "lugar_no_gabinete": "Frente do gabinete"}
    na_porta = pac.campos_do_mapear({"estado": "porta", "porta": porta, "feitas": 0,
                                     "portas": [{"numero": "3", "nome": ""}]})
    assert "Entrada 3" in na_porta["mapear-porta"] and "USB 2.0" in na_porta["mapear-porta"]
    assert "2 quedas" in na_porta["mapear-porta"]
    assert na_porta["mapear-conta"] == "1 entrada mapeada."


def test_salvar_a_porta_chama_o_dono_com_a_face() -> None:
    """MORDIDA: mande `lugar=porta["lugar"]` em vez da face do formulário → reprova."""
    pac = _pac()
    visto: dict[str, Any] = {}

    class _Mapa:
        def gravar(self, **kw: Any) -> None:
            visto.update(kw)

    original, reler = pac._o_mapa, pac._reler_a_declaracao
    pac._o_mapa = lambda: _Mapa()  # type: ignore[assignment]
    pac._reler_a_declaracao = lambda: None  # type: ignore[assignment]
    try:
        pac.mapear_gravar(None, {"forma": {"nome": "Frente de cima",
                                           "lugar": "Frente do gabinete"}}, None)
    finally:
        pac._o_mapa, pac._reler_a_declaracao = original, reler  # type: ignore[assignment]
    assert visto == {"nome": "Frente de cima", "lugar": "Frente do gabinete"}


@pytest.mark.parametrize("arquivo", [ENSAIO, PUBLICADA])
def test_a_gestao_mora_dentro_do_check_up(arquivo: pathlib.Path) -> None:
    """MORDIDA: devolva o quadro «Gestão de controles» ao `MIOLO` → reprova."""
    html = arquivo.read_text(encoding="utf-8")
    titulos = re.findall(
        r'<label class="quadro-titulo" for="([\w-]+)"(?: data-dica="[^"]*")?>Gestão de controles<',
        html)
    assert titulos == ["cx8-2"], titulos
    assert ">Check-up<" not in html, "o nome velho da seção voltou"
    checkup = html[html.index('id="cx8-2"'):html.index('id="rd-secao"')]
    assert 'class="gc"' in checkup and 'class="ferramentas"' in checkup
    for campo in ("dono", "mapear-diz", "mapear-porta", "mapear-conta"):
        assert f'data-campo="{campo}"' in html, f"a página não tem onde pintar `{campo}`"
    for campo in ("est-conexao", "est-bateria"):
        assert f'data-campo="{campo}"' not in html, f"`{campo}` voltou ao cartão"
    for gesto in ("dono-renomear",
                  "mapear-comecar", "mapear-gravar", "mapear-parar", "usar-como-botoes"):
        assert f'data-gesto="{gesto}"' in html, f"o gesto `{gesto}` não tem botão"
    assert 'data-gesto="examinar-portas"' not in html, "o «Examinar entradas» voltou à fileira"
    assert "apoio" not in html.lower() and ">Apoia<" not in html, "o apoio voltou à tela"
    if arquivo == ENSAIO or "data-dica-id" in html:
        for saiu in ("perfil-do-controle", "economia-do-controle", "est-mira"):
            assert f'data-gesto="{saiu}"' not in html and f'data-campo="{saiu}"' not in html
        assert (html.count('data-campo="perfil"')
                == html.count('class="pa-nome" data-campo="perfil"'))
        assert 'class="gc-perfil"' not in html
    for saiu in ("economia-do-controle", "checkup-atualizar"):
        assert f'data-gesto="{saiu}"' not in html, f"o gesto `{saiu}` voltou"


@pytest.mark.parametrize("arquivo", [ENSAIO, PUBLICADA])
def test_o_mapear_e_um_botao_so_e_os_que_repetiam_sairam(arquivo: pathlib.Path) -> None:
    html = arquivo.read_text(encoding="utf-8")
    ancoras = re.findall(r'<a [^>]*href="#(mapear-[\w-]+)"', html)
    assert ancoras.count("mapear-portas") == 1
    assert "mapear-entrada-a-entrada" not in ancoras and "mapear-entradas" not in ancoras
    gc = html[html.index('class="gc"'):html.index('id="rd-secao"')]
    assert "Microfone e botões" not in gc and "Limite da vibração" not in gc


@pytest.mark.parametrize("arquivo", [ENSAIO, PUBLICADA])
def test_um_cartao_por_lugar_e_nada_abre_nem_fecha(arquivo: pathlib.Path) -> None:
    """MORDIDA: devolva as setas do acordeão à `linha_do_controle` → reprova."""
    html = arquivo.read_text(encoding="utf-8")
    gc = html[html.index('<div class="gc">'):html.index('id="rd-secao"')]
    lugares = re.findall(r'<div class="gc-item gc-(p\d)[^"]*" data-controle="(p\d)"', gc)
    assert [a for a, _b in lugares] == ["p1", "p2", "p3", "p4"], lugares
    assert "gc-seta" not in html, "a seta do acordeão voltou: o cartão não abre nem fecha"
    assert ".gc{display:grid;grid-template-columns:repeat(4,minmax(0,1fr))" in html


def test_a_entrada_da_vez_sai_em_pares_e_a_lista_e_das_numeradas() -> None:
    """MORDIDA: tire a entrada sem nome da lista → reprova."""
    pac = _pac()
    porta = {"rotulo": "Entrada 3", "usb": "3.0", "hub": "", "storm": 0}
    fatos = pac.html_da_porta_medida(porta)
    assert fatos.startswith('<dl class="mp-fatos">')
    assert "<dt>Velocidade</dt><dd>USB 3.0</dd>" in fatos
    assert "<dt>Quedas</dt><dd>Nenhuma em 7 dias</dd>" in fatos
    assert "Onde fica" not in fatos, "o que não foi medido não entra"
    lista = pac.html_das_entradas_mapeadas([
        {"nome": "Frente de cima", "numero": "1", "lugar_no_gabinete": "Frente"},
        {"nome": "", "numero": "2", "rotulo": "Entrada 2", "lugar_no_gabinete": ""},
    ])
    assert "<b>Frente de cima</b><span>Entrada 1 · Frente</span>" in lista, lista
    assert "<li><b>Entrada 2</b><span></span></li>" in lista, lista
    assert pac.html_das_entradas_mapeadas([]) == '<li class="vazio">Nenhuma ainda.</li>'
    campos = pac.campos_do_mapear({"estado": "esperando", "portas": []})
    assert campos["mapear-estado"] == "esperando"


@pytest.mark.parametrize("arquivo", [ENSAIO, PUBLICADA])
def test_o_mapear_tem_onde_pintar_a_lista_e_o_passo(arquivo: pathlib.Path) -> None:
    html = arquivo.read_text(encoding="utf-8")
    for campo in ("mapear-lista", "mapear-estado"):
        assert f'data-campo="{campo}"' in html, f"a página não tem onde pintar `{campo}`"


def test_o_cartao_da_ordem_diz_o_que_e_e_o_que_mover() -> None:
    """MORDIDA: tire o `destino` do `dica_da_ordem` → o de→para some e reprova."""
    pac = _pac()
    from hefesto_dualsense4unix.integrations.ordens_da_mesa import (
        R3_DONGLE_ATRAS_DE_HUB,
        Identidade,
        Linha,
        Ordem,
    )

    frase = Linha(texto="Tudo que passa pelo hub divide o caminho.", selo="")
    ordem = Ordem(
        chave=R3_DONGLE_ATRAS_DE_HUB,
        acao="Mova o adaptador Bluetooth para a Entrada 9",
        o_que_eu_vi=frase, por_que_importa=frase, ganho_esperado=frase,
        alvo=Identidade(caminho="3-1"), destino="9")
    antes = pac._ORDENS_NA_TELA
    try:
        pac._ORDENS_NA_TELA = (ordem,)
        card = pac._html_das_dicas()
    finally:
        pac._ORDENS_NA_TELA = antes
    assert "Bluetooth atrás de hub" in card, "o cartão não diz o que é"
    assert 'class="cd-pic"' in card and "→" in card, "o cartão não diz para onde mover"
    assert "Ver no mapa" in card and 'href="mapa-das-portas.html"' in card


def test_entrar_na_aba_refaz_o_exame_e_rele_os_controles(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prova da D-2609-O-ATUALIZAR-ENTRA-NO-EXAMINAR: o «Examinar entradas» saiu da fileira da
    Conexões em 02/12/2026, e o que o botão relia se relê a cada entrada na aba.
    MORDIDA: sem o `_EXAME_PEDIDO = False` do `_a_aba_abriu`, entrar na aba não refaz o exame;
    sem o `_EXAME_NO_AR` no fio, a entrada com um exame em curso corre outro junto."""
    import threading

    from hefesto_dualsense4unix.interface import pacotes
    from hefesto_dualsense4unix.interface.pacotes import em_fundo
    pac = _pac()
    corridas: list[bool] = []
    entrou, segunda, solta = threading.Event(), threading.Event(), threading.Event()

    def exame() -> None:
        corridas.append(True)
        (segunda if len(corridas) > 1 else entrou).set()
        solta.wait(5)

    monkeypatch.setattr(pac, "_correr_o_exame_completo", exame)
    monkeypatch.setattr(pac, "_EXAME_PEDIDO", True)
    monkeypatch.setattr(pac, "_LOGICA", object())
    antes = em_fundo._GERACAO.get("bluez", 0)
    assert pacotes.gesto_da_pagina("08-conexoes.html", "examinar-portas") is None
    pac._pedir_o_exame_de_entrada()
    assert not entrou.wait(0.2), "o exame correu de novo sem a aba abrir"
    pacotes.a_aba_abriu("08-conexoes.html")
    assert pac._LOGICA is None, "o rascunho do mapa das portas não foi relido"
    assert em_fundo._GERACAO.get("bluez", 0) == antes + 1, "os nomes no BlueZ não foram relidos"
    pac._pedir_o_exame_de_entrada()
    pac._pedir_o_exame_de_entrada()
    assert entrou.wait(2), "entrar na aba não refez o exame"
    pacotes.a_aba_abriu("08-conexoes.html")
    pac._pedir_o_exame_de_entrada()
    assert not segunda.wait(0.3), "a entrada com um exame no ar correu outro junto"
    solta.set()
    assert segunda.wait(2), "a segunda entrada na aba não refez o exame"
    for fio in threading.enumerate():
        if fio.name == "hefesto-exame-de-entrada":
            fio.join(timeout=5)
    assert corridas == [True, True]
