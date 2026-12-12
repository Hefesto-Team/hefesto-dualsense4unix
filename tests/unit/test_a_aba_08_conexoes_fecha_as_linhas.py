#!/usr/bin/env python3

from __future__ import annotations

import dataclasses
import re

import pytest


@pytest.fixture()
def pacote():
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    return a08_conexoes


@pytest.fixture()
def cena():
    from hefesto_dualsense4unix.integrations.exame_da_mesa import Item
    from hefesto_dualsense4unix.integrations.ordens_da_mesa import (
        DERIVADO_DA_CONTA,
        MEDIDO_AQUI,
        Linha,
        Ordem,
    )

    def ordem(chave: str) -> Ordem:
        return Ordem(
            chave=chave,
            acao=f"Mova o adaptador de {chave}",
            o_que_eu_vi=Linha(texto="dois rádios na mesma raiz", selo=MEDIDO_AQUI),
            por_que_importa=Linha(texto="USB 3.0 faz ruído em 2,4 GHz",
                                  selo=DERIVADO_DA_CONTA),
            ganho_esperado=Linha(texto="menos engasgo no rádio",
                                 selo=DERIVADO_DA_CONTA),
            arranjo="3-1|3-2",
        )

    from hefesto_dualsense4unix.integrations.exame_da_mesa import (
        ESTADO_ATENCAO,
        ESTADO_CERTO,
        ESTADO_NAO_SEI,
    )

    return [
        Item(chave="uma", rotulo="A", estado=ESTADO_ATENCAO, porque="vi isto",
             cura="mova o cabo", ordem=ordem("uma")),
        Item(chave="outra", rotulo="B", estado=ESTADO_ATENCAO, porque="vi aquilo",
             cura="tire o hub", ordem=ordem("outra")),
        Item(chave="conf-1", rotulo="C", estado=ESTADO_ATENCAO,
             porque="a economia de energia está ligada",
             cura="desligue a economia de energia"),
        Item(chave="conf-2", rotulo="D", estado=ESTADO_CERTO,
             porque="as entradas dão 500 mA", cura="não precisa fazer nada"),
        Item(chave="conf-3", rotulo="E", estado=ESTADO_NAO_SEI,
             porque="não consegui olhar", cura=None),
    ]


def _coluna(pacote, cena) -> str:
    pacote._ORDENS_NA_TELA = tuple(i.ordem for i in cena)
    return pacote._html_das_dicas(cena, None)


def _com_destino(cena, destino: str):  # type: ignore[no-untyped-def]
    return [dataclasses.replace(i, ordem=dataclasses.replace(i.ordem, destino=destino))
            if i.ordem is not None else i for i in cena]


def test_a_coluna_nao_traz_procedencia_nem_ganho(pacote, cena) -> None:
    from hefesto_dualsense4unix.integrations.exame_da_mesa import ESTADO_CERTO
    from hefesto_dualsense4unix.integrations.ordens_da_mesa import (
        MEDIDO_AQUI,
        TEXTO_DO_SELO,
    )

    curas = [i.cura for i in cena
             if i.ordem is None and i.cura and i.estado != ESTADO_CERTO]
    ordens = [i.ordem for i in cena if i.ordem is not None]
    derivados = {linha.selo for o in ordens for linha in o.linhas} - {MEDIDO_AQUI}
    assert curas and ordens and derivados, (
        "a cena precisa ter cura, ordem e frase derivada, senão não mede nada")
    for destino in ("", "Entrada 9"):
        coluna = _coluna(pacote, _com_destino(cena, destino))
        assert 'class="ordem cura"' not in coluna and 'class="proc"' not in coluna
        assert all(c in coluna for c in curas), coluna
        proibidas = [*(TEXTO_DO_SELO[s] for s in derivados),
                     *(o.ganho_esperado.texto for o in ordens)]
        for frase in proibidas:
            assert frase not in coluna, (
                f"{frase!r} voltou à coluna da direita (destino {destino!r})")


def test_toda_ordem_aberta_tem_a_sua_linha(pacote, cena) -> None:
    abertas = [i.ordem.acao for i in cena if i.ordem is not None]
    for destino in ("", "Entrada 9"):
        coluna = _coluna(pacote, _com_destino(cena, destino))
        assert all(acao in coluna for acao in abertas), coluna
        assert 'class="mais"' not in coluna


def test_o_mais_n_cala_quando_tudo_cabe(pacote, cena) -> None:
    tres = [i for i in cena if i.estado != "certo"][:3]
    assert "mais-dicas" not in _coluna(pacote, tres)


def test_os_quatro_que_mais_pesam_aparecem_e_o_resto_espera_sem_mais_n(pacote, cena) -> None:
    nao_certos = [i for i in cena if i.estado != "certo"]
    assert len(nao_certos) == 4, "a cena precisa de quatro achados para medir a fileira"
    mais = [dataclasses.replace(i, chave=f"{i.chave}-2") for i in nao_certos]
    coluna = _coluna(pacote, [*nao_certos, *mais])
    assert coluna.count('<section class="cartao-dica') == 4
    assert "mais-dicas" not in coluna and "mais 4" not in coluna


def test_a_coluna_sem_a_lista_continua_sendo_so_o_card(pacote) -> None:
    pacote._ORDENS_NA_TELA = ()
    assert "cd-cura" not in pacote._html_das_dicas()


def _a_dica_do_mapa(html: str) -> str:
    inicio = html.index('id="mapear-entradas"')
    achado = re.search(r'<span class="tn-tit" data-dica="([^"]*)"', html[inicio:])
    if not achado:
        achado = re.search(r'<span class="dica"[^>]*>(.*?)</span></span>', html[inicio:], re.S)
    assert achado, "a janela «Mapear entradas» perdeu a dica — o teste não mede mais nada"
    return achado.group(1)


def test_o_rodape_do_mapa_nao_manda_apertar_o_aplicar() -> None:
    from hefesto_dualsense4unix.interface import onde

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    assert _a_dica_do_mapa(html), "a dica do Mapa saiu — o teste não mede mais nada"
    assert "clicar em Aplicar" not in html


def test_a_frase_do_clique_e_dica_e_nao_corpo_da_tela() -> None:
    from hefesto_dualsense4unix.interface.logica_do_mapa import EXPLICACAO
    from hefesto_dualsense4unix.interface import aba08, onde

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    assert _a_dica_do_mapa(html) == aba08.DICA_DO_MAPEAR, "a dica do título é a do desenho do todo"
    assert 'class="tn-frase mm-aplicar"' not in html
    assert f'<div class="tn-frase">{EXPLICACAO}</div>' not in html


def test_o_rodape_do_mapa_vem_do_dono() -> None:
    import pathlib

    from hefesto_dualsense4unix.interface.logica_do_mapa import GRAVA_NO_CLIQUE
    from hefesto_dualsense4unix.interface import aba08, onde

    for publicado in (False, True):
        pagina = onde.pagina("08-conexoes.html", publicado=publicado)
        html = pagina.read_text(encoding="utf-8")
        if publicado and 'class="tn-frase mm-aplicar"' in html:
            continue
        assert _a_dica_do_mapa(html)

    fonte = pathlib.Path(aba08.__file__).read_text(encoding="utf-8")
    assert GRAVA_NO_CLIQUE not in fonte, (
        "`aba08.py` voltou a DIGITAR a frase do clique — a frase tem dono, e o "
        "gerador a lê por `MAPA[\"GRAVA_NO_CLIQUE\"]`")
    assert aba08.MAPA["GRAVA_NO_CLIQUE"] == GRAVA_NO_CLIQUE, (
        "o `MAPA` do gerador deixou de carregar a frase — sem a frase no conjunto "
        "do `_constantes`, renomear no produto some da tela em silêncio")


def test_o_exame_nao_manda_procurar_um_botao_que_nao_existe() -> None:
    from hefesto_dualsense4unix.interface import aba08, onde

    def citam(html: str) -> list[str]:
        dicas = re.findall(r'title="([^"]*)"', html)
        dicas += re.findall(r'data-campo="achado-explica"[^>]*>(.*?)</span>', html)
        assert dicas, "a régua não achou dica nenhuma — seletor cego é ERRO, não silêncio"
        return [d for d in dicas if aba08.VER_IGNORADAS in d]

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    assert not citam(html), (
        f"{len(citam(html))} dica(s) ainda mandam procurar um botão que não existe")
    mordida = html.replace('title="', f'title="{aba08.VER_IGNORADAS} ', 1)
    assert citam(mordida), (
        "a dica que cita o botão passou pela régua: a régua não lê o que a tela mostra")


def test_a_frase_nova_diz_o_que_o_produto_faz() -> None:
    from hefesto_dualsense4unix.interface import onde
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    assert html.count(a08_conexoes.VOLTA_QUANDO) >= 2
    assert "A linha fica apagada aqui" not in html


def test_o_campo_do_nome_do_adaptador_tem_gesto(pacote) -> None:
    from hefesto_dualsense4unix.interface.pacotes import GESTOS

    assert ("08-conexoes.html", pacote.GESTO_DO_APELIDO) in GESTOS
    cartao = pacote.html_do_lugar(
        {"id": "E8473A000009", "lugar": "pci-0000:00:14.0-usb-0:1.2", "nome": "",
         "entrada": "Entrada 1.2"}, {"lugares": [], "aparelhos": []})
    campo = re.search(r'<input class="lugar-nome[^"]*"[^>]*>', cartao)
    assert campo, cartao[:300]
    assert f'data-gesto="{pacote.GESTO_DO_APELIDO}"' in campo.group(0)
    assert 'data-alvo="E8473A000009"' in campo.group(0)


def test_renomear_recusa_dizendo_sem_o_alvo(pacote) -> None:
    from hefesto_dualsense4unix.interface.pacotes import GESTOS

    gesto = GESTOS[("08-conexoes.html", pacote.GESTO_DO_APELIDO)]
    with pytest.raises(ValueError):
        gesto(None, {"texto": "Sala"}, None)


def test_renomear_nao_escreve_quando_o_nome_nao_mudou(pacote, monkeypatch) -> None:
    from hefesto_dualsense4unix.interface.pacotes import GESTOS

    chamou: list[tuple[str, str]] = []

    class _Feito:
        gravou = True

    def _escreveu(endereco: str, nome: str) -> _Feito:
        chamou.append((endereco, nome))
        return _Feito()

    monkeypatch.setattr(pacote, "_CENA_NA_TELA", {"lugares": [
        {"id": "E8473A000009", "lugar": "pci-0000:00:14.0-usb-0:1.2", "nome": "Sala"}]})
    monkeypatch.setattr(pacote, "_gravar_o_nome", _escreveu)
    gesto = GESTOS[("08-conexoes.html", pacote.GESTO_DO_APELIDO)]
    assert gesto(None, {"alvo": "E8473A000009", "valor": "Outro", "evento": "click"},
                 None) == {"armou": True}
    gesto(None, {"alvo": "E8473A000009", "valor": "Sala", "evento": "change"}, None)
    assert chamou == []
    gesto(None, {"alvo": "E8473A000009", "valor": "Sala do fundo", "evento": "change"}, None)
    assert chamou == [("E8473A000009", "Sala do fundo")]


def test_o_escritor_do_nome_chama_o_dono_com_a_assinatura_dele(
    pacote, monkeypatch
) -> None:
    from hefesto_dualsense4unix.integrations import entrada_a_entrada

    visto: dict[str, object] = {}

    def _falso(endereco, nome, **kw):
        visto.update(endereco=endereco, nome=nome, **kw)
        return entrada_a_entrada.NomeDado(endereco, nome, True, "")

    monkeypatch.setattr(entrada_a_entrada, "dar_nome_ao_adaptador", _falso)
    monkeypatch.setattr(pacote, "_reler_a_declaracao", lambda: None)
    feito = pacote._gravar_o_nome("E8:47:3A:00:00:09", "Sala do fundo")
    assert feito.gravou
    assert visto == {"endereco": "E8:47:3A:00:00:09", "nome": "Sala do fundo"}


@pytest.fixture()
def mesa(pacote):
    antes = (pacote._conferencias, pacote._EXTRAS, dict(pacote._DISPENSADAS),
             pacote._ORDENS_NA_TELA)

    def por(itens, dispensadas=None):
        pacote._conferencias = lambda: []
        pacote._EXTRAS = tuple(itens)
        pacote._DISPENSADAS = dict(dispensadas or {})
        pacote._ORDENS_NA_TELA = tuple(getattr(i, "ordem", None) for i in itens)

    yield por
    (pacote._conferencias, pacote._EXTRAS,
     pacote._DISPENSADAS, pacote._ORDENS_NA_TELA) = antes


def _dispensa_a_primeira(cena) -> dict[str, str]:
    ordem = next(i.ordem for i in cena if i.ordem is not None)
    return {ordem.chave: ordem.arranjo}


def test_a_ordem_calada_continua_na_tira(pacote, cena, mesa) -> None:
    mesa(cena, _dispensa_a_primeira(cena))
    tira = pacote._itens_da_tela()
    assert len(tira) == len(cena), (
        f"a tira perdeu itens: {[i.chave for i in tira]} — a ordem calada "
        "sumiu, que é a porta de mão única que a 08-Q5 fecha")
    caladas = [i.chave for i in tira if pacote._ordem_calada(i.ordem)]
    assert caladas == [next(i.chave for i in cena if i.ordem is not None)], (
        f"a marca da linha calada não caiu na linha certa: {caladas}")


def test_a_ordem_calada_com_arranjo_vazio_nao_cala(pacote, cena, mesa) -> None:
    import dataclasses

    item = next(i for i in cena if i.ordem is not None)
    sem_assinatura = dataclasses.replace(item.ordem, arranjo="")
    mesa([dataclasses.replace(item, ordem=sem_assinatura)],
         {sem_assinatura.chave: ""})
    tira = pacote._itens_da_tela()
    assert len(tira) == 1
    assert not pacote._ordem_calada(tira[0].ordem), (
        "uma ordem VIVA sem assinatura de arranjo nasceu calada — o vazio "
        "guardado pelo desfazer casou com o vazio do padrão")


def test_a_ordem_que_voltou_deixa_de_estar_calada(pacote, cena, mesa) -> None:
    dispensada = _dispensa_a_primeira(cena)
    mesa(cena, dispensada)
    antes = [pacote._ordem_calada(i.ordem) for i in pacote._itens_da_tela()]
    assert antes.count(True) == 1, f"a cena não calou uma linha só: {antes}"

    pacote._DISPENSADAS[next(iter(dispensada))] = ""
    depois = [pacote._ordem_calada(i.ordem) for i in pacote._itens_da_tela()]
    assert len(depois) == len(antes), "a tira mudou de tamanho no desfazer"
    assert not any(depois), (
        f"a linha continuou marcada como calada depois do desfazer: {depois}")


def test_o_desenho_esmaece_a_dica_calada_e_o_botao_de_voltar_responde(pacote, cena, mesa) -> None:
    from hefesto_dualsense4unix.interface import onde

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    assert re.search(r"\.cartao-dica\.calada[^{]*\{[^}]*opacity", html), (
        "a folha não ESMAECE a dica calada — ficaria igual à que fala")
    assert not re.search(r"\.cartao-dica\.calada[^{]*\{[^}]*display:none", html), (
        "a dica calada SOME em vez de esmaecer — a decisão diz que a dica "
        "*continua no lugar*, e uma dica que some é a tela que esconde")
    mesa(cena, _dispensa_a_primeira(cena))
    coluna = _coluna(pacote, cena)
    calada = re.search(r'<section class="cartao-dica [^"]*calada.*?</section>', coluna, re.S)
    assert calada, "a ordem calada saiu da tela em vez de ficar apagada"
    assert 'data-gesto="ignorar"' in calada.group(0) and ">Mostrar</button>" in calada.group(0)
    assert f'title="{pacote.DICA_DO_DESFAZER}"' in calada.group(0)


def test_a_dica_do_ignorar_vem_do_produto() -> None:
    from hefesto_dualsense4unix.interface import onde
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as p

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    botoes = re.findall(r'<button class="cd-x"[^>]*>', html)
    assert botoes, "a régua não achou o X de nenhum cartão — seletor cego é ERRO"
    for b in botoes:
        assert 'data-gesto="ignorar"' in b, b
        assert f'data-dica="{p.DICA_DO_IGNORAR}"' in b, (
            f"a dica de partida não é a do dono: {b}")
    assert "sai desta lista" not in html, (
        "a frase que a 08-Q5 tornou falsa sobreviveu em algum lugar da tela — "
        "fato errado se SUBSTITUI, e sai de TODOS os lugares")


def test_o_mesmo_gesto_desfaz(pacote, cena, mesa) -> None:
    from hefesto_dualsense4unix.interface.pacotes import GESTOS

    mesa(cena, {})
    gravado: list[dict] = []

    class _Ponte:
        def machine_declare(self, carga):
            gravado.append(carga["mesa"]["ordens_dispensadas"])
            return (True, "")

    gesto = GESTOS[("08-conexoes.html", "ignorar")]
    posicao = next(i for i, item in enumerate(cena) if item.ordem is not None)
    ordem = cena[posicao].ordem

    antes_reler = pacote._reler_a_declaracao
    pacote._reler_a_declaracao = lambda: None
    try:
        gesto(None, {"v": str(posicao)}, _Ponte())
        assert pacote._ordem_calada(cena[posicao].ordem), "o primeiro clique não calou"
        assert gravado[-1][ordem.chave]["arranjo"] == ordem.arranjo
        assert gravado[-1][ordem.chave]["quando"], (
            "a dispensa foi gravada sem data — `quando` é o que diz quando a dispensa "
            "decidiu")

        gesto(None, {"v": str(posicao)}, _Ponte())
        assert not pacote._ordem_calada(cena[posicao].ordem), (
            "o segundo clique não desfez — o ⊘ continua sendo porta de mão única")
        assert gravado[-1][ordem.chave] == {"quando": "", "arranjo": ""}, (
            f"o desfazer não escreveu os dois vazios: {gravado[-1]}")
    finally:
        pacote._reler_a_declaracao = antes_reler


def test_o_desfazer_passa_no_esquema_do_disco() -> None:
    from hefesto_dualsense4unix.utils.maquina import MesaDeclarada

    mesa = MesaDeclarada.model_validate(
        {"ordens_dispensadas": {"dongle_atras_de_hub": {"quando": "", "arranjo": ""}}})
    assert mesa.ordens_dispensadas["dongle_atras_de_hub"].arranjo == ""


def test_a_recusa_do_disco_nao_cala_a_linha(pacote, cena, mesa) -> None:
    from hefesto_dualsense4unix.interface.pacotes import GESTOS

    mesa(cena, {})

    class _PonteQueRecusa:
        def machine_declare(self, carga):
            return (False, "não consegui gravar agora")

    gesto = GESTOS[("08-conexoes.html", "ignorar")]
    posicao = next(i for i, item in enumerate(cena) if item.ordem is not None)
    with pytest.raises(RuntimeError):
        gesto(None, {"v": str(posicao)}, _PonteQueRecusa())
    assert not pacote._ordem_calada(cena[posicao].ordem), (
        "a linha calou com o disco tendo RECUSADO — a tela num estado que o "
        "disco não tem, e a linha volta sozinha no tique seguinte")


def test_o_ignorar_numa_conferencia_continua_recusando_dizendo(pacote, cena, mesa) -> None:
    from hefesto_dualsense4unix.interface.pacotes import GESTOS

    mesa(cena, {})
    posicao = next(i for i, item in enumerate(cena) if item.ordem is None)
    with pytest.raises(RuntimeError):
        GESTOS[("08-conexoes.html", "ignorar")](None, {"v": str(posicao)}, None)


def test_o_veredito_continua_cego_para_a_calada(pacote, cena, mesa) -> None:
    mesa(cena, {})
    falando = pacote._veredito_do_exame(pacote._itens_da_tela())
    mesa(cena, _dispensa_a_primeira(cena))
    calada = pacote._veredito_do_exame(pacote._itens_da_tela())
    assert falando and calada, "o veredito veio vazio — o teste não mede nada"
    assert falando != calada, (
        "calar uma ordem não mudou o veredito do topo — o ⊘ deixou de fazer "
        "alguma coisa visível, que é a definição de botão morto")


def _ctx_de_alvo(pacote, indice, quantos=2):
    from hefesto_dualsense4unix.interface import mesa_viva
    from hefesto_dualsense4unix.interface.pacotes import Contexto

    controles = [
        {"uniq": f"aa:bb:cc:00:00:{n:02x}", "connected": True, "index": n,
         "transport": "usb", "player_slot": quantos - n}
        for n in range(quantos)
    ]
    estado = {"controllers": controles, "output_target_index": indice}
    mesa = mesa_viva.mesa_do_estado(estado, {})
    return Contexto(state=estado, mesa=mesa, conectados=controles), mesa


def test_o_alvo_de_saida_e_lido_de_volta_do_daemon(pacote) -> None:
    ctx, mesa = _ctx_de_alvo(pacote, indice=0)
    esperado = next(m["pref"] for m in mesa
                    if m["uniq"] == ctx.state["controllers"][0]["uniq"])
    assert pacote._pref_do_alvo(ctx) == esperado, (
        f"o alvo `index: 0` virou {pacote._pref_do_alvo(ctx)!r} e o produto põe "
        f"aquele controle em {esperado!r} — as duas ordens foram confundidas")
    marcado = pacote._alvo_de_saida(ctx)
    lugares = [pacote.TODOS_NA_TELA, *sorted(pacote.TODOS_OS_LUGARES)]
    assert len(marcado) == len(lugares), marcado
    acesos = [onde for onde, v in zip(lugares, marcado, strict=True) if v == "sim"]
    assert acesos == [esperado], marcado


def test_o_alvo_todos_marca_o_primeiro_radio(pacote) -> None:
    ctx, _ = _ctx_de_alvo(pacote, indice=None)
    marcado = pacote._alvo_de_saida(ctx)
    assert marcado[0] == "sim", marcado
    assert not any(marcado[1:]), marcado


def test_um_alvo_que_o_estado_nao_traduz_nao_marca_nada(pacote) -> None:
    ctx, _ = _ctx_de_alvo(pacote, indice=97)
    assert pacote._pref_do_alvo(ctx) == ""
    assert not any(pacote._alvo_de_saida(ctx)), pacote._alvo_de_saida(ctx)


def test_a_lista_do_alvo_vai_em_todo_tique_inclusive_vazia(pacote) -> None:
    ctx, _ = _ctx_de_alvo(pacote, indice=0)
    ctx.state.pop("output_target_index")
    assert pacote._alvo_de_saida(ctx) == ["", "", "", "", ""]
    carga = pacote.pacote(ctx)
    assert "alvo-aberto" in carga, (
        "o pacote deixou de emitir `alvo-aberto` quando não há alvo — a tela "
        "fica com a marca do tique anterior, apontando o controle de antes")
    assert not any(carga["alvo-aberto"]), carga["alvo-aberto"]


def test_o_desenho_tem_um_endereco_por_radio_do_acordeao() -> None:
    from hefesto_dualsense4unix.interface import onde
    from hefesto_dualsense4unix.interface.pacotes import TODOS_OS_LUGARES

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    quantos = html.count('data-campo="alvo-aberto" data-hef-alvo="marcado"')
    assert quantos == len(TODOS_OS_LUGARES) + 1, (
        f"são {quantos} rádios com endereço e a mesa tem "
        f"{len(TODOS_OS_LUGARES)} lugares mais o 'todos'")
    assert html.count('data-hef-alvo="marcado" checked') <= 1, (
        "o desenho afirma dois alvos de saída ao mesmo tempo")


def test_o_aviso_do_controle_nao_adotado_vem_do_dono(pacote) -> None:
    from hefesto_dualsense4unix.app.actions.status_actions import (
        texto_de_controle_nao_adotado,
    )

    st = {"controles_sem_driver": {"quantidade": 2, "ids": ["x", "y"]}}
    assert pacote._frase_do_sem_driver(st) == texto_de_controle_nao_adotado(st)
    assert pacote._frase_do_sem_driver(st).strip(), "o dono não disse nada"


def test_sem_controle_orfao_a_linha_do_aviso_some(pacote) -> None:
    nada = str(pacote._monta().NADA_A_DIZER)
    assert pacote._frase_do_sem_driver({}) == nada
    assert pacote._frase_do_sem_driver(
        {"controles_sem_driver": {"quantidade": 0, "ids": []}}) == nada


def test_o_aviso_do_radio_fragil_nomeia_os_controles(pacote) -> None:
    from hefesto_dualsense4unix.app.actions.home_actions import (
        NATIVE_BT_FRAGIL_TEXT,
        texto_native_bt_fragil,
    )

    st = {"native_bt_fragil": True, "native_bt_fragil_controles": [2, 3]}
    assert pacote._frase_do_radio_fragil(st) == texto_native_bt_fragil([2, 3])
    assert "2" in pacote._frase_do_radio_fragil(st)
    sem_nomes = {"native_bt_fragil": True, "native_bt_fragil_controles": []}
    assert pacote._frase_do_radio_fragil(sem_nomes) == NATIVE_BT_FRAGIL_TEXT


def test_sem_radio_fragil_a_linha_some(pacote) -> None:
    nada = str(pacote._monta().NADA_A_DIZER)
    assert pacote._frase_do_radio_fragil({}) == nada
    assert pacote._frase_do_radio_fragil({"native_bt_fragil": False}) == nada


def test_as_ressalvas_tem_endereco_na_pagina() -> None:
    from hefesto_dualsense4unix.interface import onde

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    for campo in ("sem-driver", "radio-fragil"):
        achado = re.search(rf'<div class="ressalva" data-campo="{campo}"[^>]*>', html)
        assert achado, f"o desenho não tem onde dizer o `{campo}`"
        assert 'data-hef-alvo="html"' in achado.group(0), achado.group(0)
    for saiu in ("hub-em-comum", "gabinete-contagens"):
        assert f'data-campo="{saiu}"' not in html, (
            f"`{saiu}` voltou à página sem dono no pacote")
