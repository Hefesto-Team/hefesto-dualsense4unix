"""A PRIMEIRA RÉGUA DE TELA: a seção Controles da página Jogar, dirigida por dentro.

Dirige a página publicada com o `BOOTSTRAP` do `hefesto_vivo` e a carga do tique de produção
(`hefesto_vivo._a_carga_na_hora`) sobre o estado de dois controles. Guarda o extremo do
analógico (nunca o centro), a simetria dos dois extremos, os botões e o gesto do som, a pintura
que depende dos endereços e o instrumento que não mente. O piloto antigo da 02 se aposentou em
29/11/2026 (O-PILOTO-ANTIGO-DOS-CONTROLES-SE-APOSENTA-01).
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import sys
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("RÉGUA-DE-TELA-01 — a seção Controles dirigida por dentro")

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "scripts"))

if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
    pytest.skip(
        "RÉGUA-DE-TELA-01: sem servidor gráfico. `Gtk.OffscreenWindow` ainda "
        "precisa de um GDK display — sem ele não há WebView para dirigir.",
        allow_module_level=True,
    )

try:
    import regua_de_tela
except (ImportError, ValueError) as _erro:  # pragma: no cover
    pytest.skip(
        f"RÉGUA-DE-TELA-01: o instrumento não importou ({_erro}). Falta "
        "gir1.2-webkit2-4.1?",
        allow_module_level=True,
    )

try:
    from hefesto_dualsense4unix.interface import hefesto_vivo, onde
    from hefesto_dualsense4unix.interface.pacotes import Contexto
    from hefesto_dualsense4unix.interface.pacotes import a02_controles as a02
except Exception as _erro:
    raise AssertionError(
        "RÉGUA-DE-TELA-01: o piloto das dez abas ou o pacote da 02 quebrou ao ser importado — "
        f"{type(_erro).__name__}: {_erro}. Isto não é ambiente sem WebKit: é código desta casa, "
        "e vira vermelho de propósito."
    ) from _erro

NOME_DA_PAGINA = "01-jogar.html"
PAGINA = onde.pagina(NOME_DA_PAGINA, publicado=True)

UNIQ = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02")

CENTRO, MINIMO, MAXIMO = 128, 0, 255

DESLOCAMENTO_NO_FIM = 48.0
FOLGA = 0.6


def _entrada(
    indice: int,
    *,
    lx: int = CENTRO,
    ly: int = CENTRO,
    rx: int = CENTRO,
    ry: int = CENTRO,
    transporte: str = "usb",
) -> dict[str, Any]:
    """Um controle do `state_full`, com só o que a seção Controles lê."""
    return {
        "index": indice,
        "connected": True,
        "transport": transporte,
        "is_primary": indice == 0,
        "uniq": UNIQ[indice],
        "battery_pct": 85 - indice * 10,
        "player": indice + 1,
        "player_slot": indice + 1,
        "lightbar_rgb": [255, 0, 0] if indice == 0 else [0, 0, 255],
        "lightbar_on": True,
        "inputs": {
            "lx": lx,
            "ly": ly,
            "rx": rx,
            "ry": ry,
            "l2_raw": 0,
            "r2_raw": 0,
            "buttons": [],
            "gyro": {"x": 0.0, "y": 0.0, "z": 0.0},
            "touchpad": {"touching": False, "x": 0, "y": 0, "width": 1920, "height": 1080},
        },
        "audio": {
            "fone_plugado": False,
            "mic_externo": False,
            "mic_mudo": False,
            "mic_mudo_desejado": None,
        },
        "speaker": {"volume": 101, "muted": False},
    }


def _estado(**kwargs: Any) -> dict[str, Any]:
    """Um `daemon.state_full` com DOIS controles — o primeiro é o que se mexe."""
    return {
        "active_profile": "Régua de Tela",
        "gamepad_emulation": {"flavor": "dualsense"},
        "controllers": [_entrada(0, **kwargs), _entrada(1)],
    }


class Cabeca:
    """O lado Python do piloto das dez abas, sem a janela: a carga de produção na página."""

    def __init__(self, tela: Any) -> None:
        self.tela = tela

    def carga(self, state: dict[str, Any]) -> dict[str, Any]:
        """A carga que o tique de produção montaria para este `state`, na página Jogar."""
        conectados = [c for c in state["controllers"] if c.get("connected", True)]
        mesa = hefesto_vivo.mesa_viva.mesa_do_estado(state, {})
        para_pref = {str(c.get("uniq") or ""): c["pref"] for c in mesa}
        ctx = Contexto(state=state, mesa=mesa, conectados=conectados, estados={}, externos=[])
        carga = hefesto_vivo._a_carga_na_hora(NOME_DA_PAGINA, ctx, para_pref)
        assert carga is not None, "o pacote da página Jogar não montou carga para o state de teste"
        return carga

    def pintar(self, state: dict[str, Any]) -> int:
        """Entrega a carga à página e devolve quantos valores o usuário escreveu."""
        carga = self.carga(state)
        escritos = self.tela.executar(
            f"window.__hef.pintar({json.dumps(carga, ensure_ascii=False, default=str)})")
        self.tela.avancar(0.05)
        return int(str(escritos))


def _cartao(indice: int = 0) -> str:
    return f'.ctl[data-controle="p{indice + 1}"]'


def _desvio_do_ponto(tela: Any, lado: str, indice: int = 0) -> float:
    """Quantos pixels o ponto está à direita do centro do círculo."""
    circulo = tela.medir(f'{_cartao(indice)} .stick[data-stick="{lado}"]')
    ponto = tela.medir(f'{_cartao(indice)} .stick[data-stick="{lado}"] .p')
    return ponto.centro[0] - circulo.centro[0]


def _desvio_vertical(tela: Any, lado: str, indice: int = 0) -> float:
    circulo = tela.medir(f'{_cartao(indice)} .stick[data-stick="{lado}"]')
    ponto = tela.medir(f'{_cartao(indice)} .stick[data-stick="{lado}"] .p')
    return ponto.centro[1] - circulo.centro[1]


@pytest.fixture(scope="module", autouse=True)
def _a_camada_1_do_som_parada():
    """O pacote da 02 não conversa com o PipeWire desta máquina durante a régua."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(a02, "_CAMADA_1", {})
        mp.setattr(a02, "_CAMADA_1_EM_VOO", [True])
        mp.setattr(a02, "_CAMADA_1_QUANDO", [0.0])
        yield


@pytest.fixture(scope="module")
def ensaio(_a_camada_1_do_som_parada):
    """A página publicada aberta e o BOOTSTRAP do piloto instalado — uma vez para o módulo."""
    with regua_de_tela.Tela(PAGINA, titulo_esperado="Hefesto") as tela:
        tela.executar(hefesto_vivo.BOOTSTRAP)
        yield tela, Cabeca(tela)


@pytest.fixture()
def mesa(ensaio):
    """Cada teste começa com a mesa no centro e os recados limpos."""
    tela, cabeca = ensaio
    cabeca.pintar(_estado())
    tela.limpar_recados()
    return tela, cabeca


def test_o_extremo_do_analogico_nao_e_o_centro(mesa):
    """Cru 0 nos dois eixos: a tela tem de mostrar 0 e desenhar no canto."""
    tela, cabeca = mesa
    cabeca.pintar(_estado(lx=MINIMO, ly=MINIMO))

    texto = "".join(tela.ler(f'{_cartao()} [data-campo="xy-l"]').split())
    esperado = "".join(re.sub(r"<br>", "", a02.texto_do_xy(MINIMO, MINIMO)).split())
    assert texto == esperado, f"a tela não escreveu o zero: {texto!r} (esperava {esperado!r})"

    dx = _desvio_do_ponto(tela, "l")
    dy = _desvio_vertical(tela, "l")
    assert dx < -40, (
        f"cru 0 desenhou o ponto a {dx:+.2f} px do centro — o extremo apareceu "
        "como centro. É o `or 128` de volta (mesa_viva._eixo_do_analogico)."
    )
    assert dy < -40, f"cru 0 no eixo Y desenhou a {dy:+.2f} px do centro"


def test_o_analogico_no_centro_fica_no_centro(mesa):
    """A outra metade da mesma régua: 128 tem de ficar no meio, e fica."""
    tela, cabeca = mesa
    cabeca.pintar(_estado(lx=CENTRO, ly=CENTRO))
    assert abs(_desvio_do_ponto(tela, "l")) < 1.0
    assert abs(_desvio_vertical(tela, "l")) < 1.0


def test_os_dois_extremos_do_analogico_sao_simetricos(mesa):
    """Cru 0 e cru 255 têm de dar o MESMO deslocamento, com sinais trocados."""
    tela, cabeca = mesa
    cabeca.pintar(_estado(lx=MINIMO, ly=CENTRO, rx=MAXIMO, ry=CENTRO))

    esquerda = _desvio_do_ponto(tela, "l")
    direita = _desvio_do_ponto(tela, "r")

    assert abs(abs(esquerda) - abs(direita)) < FOLGA, (
        f"os extremos ficaram ASSIMÉTRICOS: cru 0 deu {esquerda:+.2f} px e cru "
        f"255 deu {direita:+.2f} px. São DOIS defeitos possíveis, e o número "
        "separa: -43,5/+52,5 é o ponto posicionado pelo canto (falta o "
        "`transform:translate(-50%,-50%)` do `.stick .p`); ~0/+48 é o cru 0 "
        "chegando como 128 (o `or 128` de `mesa_viva._eixo_do_analogico`)."
    )
    assert abs(esquerda + DESLOCAMENTO_NO_FIM) < FOLGA, (
        f"cru 0 deu {esquerda:+.2f} px, e o medido em 29/08 é "
        f"-{DESLOCAMENTO_NO_FIM:g} px"
    )
    assert abs(direita - DESLOCAMENTO_NO_FIM) < FOLGA, (
        f"cru 255 deu {direita:+.2f} px, e o medido em 29/08 é "
        f"+{DESLOCAMENTO_NO_FIM:g} px"
    )


def test_o_ponto_vaza_o_mesmo_tanto_nos_dois_extremos(mesa):
    """A consequência visível da assimetria, dita como aparece na tela."""
    tela, cabeca = mesa
    cabeca.pintar(_estado(lx=MINIMO, ly=CENTRO, rx=MAXIMO, ry=CENTRO))

    esq_circulo = tela.medir(f'{_cartao()} .stick[data-stick="l"]')
    esq_ponto = tela.medir(f'{_cartao()} .stick[data-stick="l"] .p')
    dir_circulo = tela.medir(f'{_cartao()} .stick[data-stick="r"]')
    dir_ponto = tela.medir(f'{_cartao()} .stick[data-stick="r"] .p')

    sobra_esquerda = esq_circulo.x - esq_ponto.x
    sobra_direita = (dir_ponto.x + dir_ponto.largura) - (
        dir_circulo.x + dir_circulo.largura
    )
    assert abs(sobra_esquerda - sobra_direita) < FOLGA, (
        f"no cru 0 o ponto sobra {sobra_esquerda:.2f} px para fora e no cru 255 "
        f"sobra {sobra_direita:.2f} px. As duas pontas têm de sobrar igual. "
        "-2/+7 é o ponto posicionado pelo canto (falta o "
        "`transform:translate(-50%,-50%)`); uma sobra muito negativa de um lado "
        "é o cru 0 chegando como 128 (o `or 128`), e aí o ponto nem saiu do meio."
    )
    assert 0 < sobra_esquerda < 4, (
        f"a sobra virou {sobra_esquerda:.2f} px; o medido em 29/08 é 2,5 px "
        "(metade dos 9 px do ponto, menos os 2 px da borda do círculo)"
    )


def test_os_botoes_de_som_existem_na_tela(mesa):
    """Antes de perguntar se respondem, perguntar se estão lá."""
    tela, _ = mesa
    for botao, quem in (('[data-gesto="mic-retorno"]', "🎙"),
                        ('[data-gesto="volume-padrao"]', "Padrão")):
        assert tela.existe(f'{_cartao()} {botao}'), (
            f"o botão {quem} ({botao}) sumiu do cartão. Sem ele a régua "
            "não teria como reprovar quem o quebrasse."
        )


def test_o_gesto_do_som_tem_dono_declarado(mesa):
    """Todo gesto que chega ao Python tem de saber QUEM o atenderia."""
    tela, _cabeca = mesa
    tela.clicar(f'{_cartao()} button[data-gesto="rota"][data-rota="jogo"]')
    tela.avancar(0.4)
    recados = tela.recados("rota")
    assert recados, "o clique no botão do som não chegou à ponte: o botão está morto"
    dono = hefesto_vivo.pacotes.gesto_da_pagina(NOME_DA_PAGINA, recados[0].gesto)
    assert dono is not None, (
        f"o gesto {recados[0].gesto!r} chegou à ponte sem dono no registro da página Jogar"
    )
    assert dono.__module__.endswith("a02_controles"), dono.__module__


def test_com_a_ponte_a_tela_mostra_a_mesa_e_nao_a_cena_fixa(mesa):
    """A metade positiva da mordida — sem a positiva, a negativa não prova nada."""
    tela, _ = mesa
    for indice in (0, 1):
        esperado = a02.texto_da_bateria(85 - indice * 10)
        assert tela.ler(f'{_cartao(indice)} [data-campo="bateria"]') == esperado, (
            "a ponte pintou e a bateria do cartão continuou a do desenho: o dado não veio "
            "do Python."
        )
    assert tela.contar('.ctl:not(.off)[data-controle="p1"], '
                       '.ctl:not(.off)[data-controle="p2"]') == 2
    assert tela.existe(".ctl.off")


def test_sem_a_ponte_a_tela_fica_na_cena_fixa_do_mockup():
    """A MORDIDA: uma página aberta e nunca tocada tem de ser o desenho.

    Quatro cartões e o chip do perfil sem nome são a cena literal do desenho aprovado. Se esta
    tela mostrasse a máquina de teste, o dado não estaria vindo da ponte — estaria vindo de algum
    lugar que ninguém declarou.

    O CHIP NASCE COM O QUE O PINTOR ESCREVE SEM PERFIL ATIVO — 13/09/2026
    (VAO-DO-ESQUELETO-01). Até então o desenho trazia o nome de um perfil de
    exemplo, e ele ficava na tela do usuário sempre que a pintura não chegava. A
    régua pergunta o valor ao dono (`pacotes.topo`) em vez de digitá-lo.
    """
    class _SemPerfil:
        def __init__(self) -> None:
            self.state: dict[str, Any] = {"active_profile": ""}
            self.mesa: list[dict[str, Any]] = []

    with regua_de_tela.Tela(PAGINA, titulo_esperado="Hefesto") as tela:
        assert tela.contar(".ctl") == 4, (
            "sem ponte a página tinha de mostrar os quatro lugares do desenho"
        )
        assert tela.ler(".pa-nome") == hefesto_vivo.pacotes.topo(_SemPerfil())["perfil"]
        assert tela.executar("typeof window.__hef") == "undefined", (
            "sem ponte a página já tinha o piloto instalado: houve pintura fora da ponte"
        )
        assert tela.recados() == [], (
            f"sem ponte a página mandou recado sozinha: {tela.recados()}"
        )


def _escritos_na_primeira_pintura(*, sem_os_enderecos: bool) -> int:
    """Abre a página do zero, tira (ou não) os `data-*` e conta o que a PRIMEIRA pintura escreve."""
    with regua_de_tela.Tela(PAGINA, titulo_esperado="Hefesto") as tela:
        tela.executar(hefesto_vivo.BOOTSTRAP)
        if sem_os_enderecos:
            tela.executar(
                "(function(){for(const e of document.querySelectorAll("
                "'[data-campo],[data-papel],[data-hef]'))"
                "{for(const a of ['campo','papel','hef']) delete e.dataset[a];}"
                "return 'ok';})()"
            )
        return Cabeca(tela).pintar(_estado())


def test_arrancar_os_enderecos_faz_a_pintura_desabar():
    """A MORDIDA DO ENDEREÇO: sem os `data-*` a conta da pintura tem de cair.

    O número de corte (a metade) é conservador: a medida de 29/08 no piloto antigo era 121 → 17
    (14%). Medir no piloto de produção em 30/11 e apertar, no mesmo commit, para o que se achar.
    """
    inteiro = _escritos_na_primeira_pintura(sem_os_enderecos=False)
    assert inteiro > 60, f"a pintura inteira escreveu só {inteiro} valores"
    depois = _escritos_na_primeira_pintura(sem_os_enderecos=True)
    assert depois <= inteiro * 0.5, (
        f"arranquei os endereços e a pintura ainda escreveu {depois} de "
        f"{inteiro} valores ({depois / inteiro:.0%}). Ou os `data-*` não estavam sendo usados, "
        "ou as escritas do bootstrap voltaram a contar cego (`return 1` sem elemento, "
        "em vez do `return 0`)."
    )
    print(f"[mordida] pintura {inteiro} → {depois} valores com os data-* fora")


def test_o_seletor_que_nao_casa_e_erro_e_nao_silencio(mesa):
    """A régua da régua. Se o instrumento mentir, tudo acima é enfeite."""
    tela, _ = mesa
    inexistente = '.ctl [data-gesto="botao-que-nunca-existiu"]'
    assert tela.contar(inexistente) == 0
    assert not tela.existe(inexistente)
    for chamada in (
        lambda: tela.ler(inexistente),
        lambda: tela.medir(inexistente),
        lambda: tela.travado(inexistente),
        lambda: tela.clicar(inexistente),
    ):
        with pytest.raises(regua_de_tela.SemElemento) as caiu:
            chamada()
        assert "casou 0 elemento" in str(caiu.value)


def test_a_espera_que_nao_acontece_reprova(mesa):
    """`esperar_ate` devolvendo `False` viraria verde esquecido. Ele levanta."""
    tela, _ = mesa
    with pytest.raises(regua_de_tela.Impaciencia):
        tela.esperar_ate("false", prazo=0.3, motivo="o que nunca acontece")


def test_o_instrumento_declara_o_que_nao_faz():
    """Um instrumento que promete demais é pior que um limitado e honesto."""
    limites = regua_de_tela.O_QUE_ELE_NAO_FAZ
    assert len(limites) >= 5
    junto = " ".join(limites)
    for palavra in ("hover", "pixels", "GTK", "gráfico", "gitignore"):
        assert palavra in junto, f"o instrumento não declara o limite de {palavra}"


def test_a_ponte_leva_json_nos_dois_sentidos(mesa):
    """O recado é JSON — e um recado ilegível não pode virar `None` calado."""
    tela, _ = mesa
    tela.clicar(f'{_cartao()} button[data-gesto="rota"][data-rota="jogo"]')
    tela.avancar(0.4)
    recados = tela.recados("rota")
    assert recados, "o clique no botão do som não chegou à ponte"
    assert isinstance(recados[0].objeto, dict), recados[0].bruto
    assert json.loads(recados[0].bruto) == recados[0].objeto
    assert recados[0].aos > 0, "o recado chegou sem hora"
