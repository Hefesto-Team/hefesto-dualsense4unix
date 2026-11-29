"""O diário da extensão se lê no menu ⋮.

Sprint O-DIARIO-DA-EXTENSAO-SE-LE-NO-MENU-01. Decisão D-2911-O-DIARIO-DA-EXTENSAO-SE-LE-NO-MENU.

Medido em 06/11/2026: só a última linha do diário aparecia, na dica da chave vermelha; a extensão
desligada às 23:44 não dizia quem nem quando, e o ``gestos-das-extensoes.log`` ninguém lia na
tela. A cura: «Diário» entre «Ver permissões» e «Remover», que abre uma janela com uma linha por
registro (a hora à esquerda, a mais nova em cima): a saída do processo da extensão e os gestos
que a tocaram, na máscara da casa. Genérico: nenhuma prova cita extensão de verdade.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- a máscara trocada pela identidade reprova
  ``test_o_endereco_de_cada_controle_sai_mascarado_na_mesa_mista``;
- o ramo ``diario`` tirado do ``mais_da_modificacao`` reprova
  ``test_o_clique_em_diario_abre_a_janela_com_o_que_a_extensao_registrou``;
- o ``("diario", ...)`` tirado do ``ACOES_DO_MENU`` reprova
  ``test_o_menu_ganha_o_diario_entre_as_permissoes_e_o_remover``;
- o ``reversed`` tirado do ``ler_o_diario_da_extensao`` reprova
  ``test_a_mais_nova_vem_primeiro_e_o_teto_corta_as_velhas``;
- o filtro de ``mod_id`` tirado do ``_a_frase_do_gesto`` reprova
  ``test_o_gesto_de_outra_extensao_nao_entra_no_diario``;
- o ``por`` tirado da linha do gesto (``anotar_o_gesto``) reprova
  ``test_o_diario_diz_quem_desligou_a_tela_a_linha_de_comando_ou_o_hefesto`` e
  ``test_o_gesto_de_ligar_e_desligar_aparece_em_frase``;
- a máscara da 07 sem a lista de conhecidos do dono (``a09_sistema.mascarar_com_o_que_a_tela_sabe``
  trocado por ``formas_do_endereco.mascarar(texto)``) reprova
  ``test_o_endereco_em_bytes_soltos_sai_mascarado_pelo_dono`` (29/11/2026).
"""
from __future__ import annotations

import re
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    _a07,
    _fonte,
    _instalar,
    _Ponte,
    ctx,
    lar,
)

_MESA = (("aa:bb:cc:dd:ee:01", "USB"), ("AA-BB-CC-DD-EE-02", "BT"),
         ("aa:bb:cc:dd:ee:03", "BT"), ("aa:bb:cc:dd:ee:04", "USB"))


def _escrever_o_diario(lugares: Any, mod_id: str, linhas: list[str]) -> None:
    from hefesto_dualsense4unix.mods.supervisor import DIARIO_DA_MODIFICACAO

    pasta = lugares.pasta_do_diario(mod_id)
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / DIARIO_DA_MODIFICACAO).write_text("\n".join(linhas) + "\n", encoding="utf-8")


def _folha(carga: dict[str, Any]) -> str:
    return carga["blocos"][f"#{exp.ID_DA_JANELA_DO_DIARIO}"]


def _linhas(folha: str) -> list[tuple[str, str]]:
    return re.findall(
        r'<div class="lc-linha"><span><code>([^<]*)</code></span>'
        r'<span class="lc-val">([^<]*)</span>', folha)


def test_o_menu_ganha_o_diario_entre_as_permissoes_e_o_remover() -> None:
    """D-2911-O-DIARIO-DA-EXTENSAO-SE-LE-NO-MENU."""
    html = exp.menu_html("toque")
    rotulos = re.findall(r">([^<]+)</(?:a|button)>", html)
    assert rotulos == ["Atualizar", "Ver permissões", "Diário", "Remover"]
    assert (f'<a class="btn mini" href="{exp.JANELA_DO_DIARIO}" '
            'data-gesto="mais-da-modificacao" data-v="toque:diario">Diário</a>') in html
    acoes = [a for a, _ in exp.ACOES_DO_MENU]
    assert acoes[1:4] == ["permissoes", "diario", "remover"]  # (noqa-acento)


def test_o_menu_do_configurar_e_o_do_lancador_de_fabrica_tambem_o_trazem() -> None:
    assert "Diário" in exp.menu_html("toque", fecha=True)
    assert 'data-onde="conf"' in exp.menu_html("toque", fecha=True).split("Diário")[0].split(
        "<a ")[-1]
    assert "Diário" in exp.menu_html("steam", apagado=True)


def test_a_janela_do_desenho_tem_a_forma_escolhida() -> None:
    """A opção A de 19/11/2026: a hora à esquerda, uma linha por registro, Fechar no rodapé."""
    janela = exp.janela_do_diario(exp.diario_miolo_html("Minha extensão", exp.DIARIO_DO_DESENHO))
    assert janela.startswith('<div class="tela-nova" id="diario">')
    assert f'id="{exp.ID_DA_JANELA_DO_DIARIO}"' in janela
    assert "Diário · Minha extensão" in janela
    assert len(_linhas(janela)) == 7 == len(exp.DIARIO_DO_DESENHO)
    assert janela.index("<code>05/11 23:44</code>") < janela.index('class="tn-rod"')
    assert janela.rstrip().endswith("</div>") and '<a class="btn" href="#">Fechar</a>' in janela
    assert '<div class="tela-nova" id="diario">' in exp.telas()


def test_o_clique_em_diario_abre_a_janela_com_o_que_a_extensao_registrou(
        lar, ctx, tmp_path) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path))
    _escrever_o_diario(lar, "toque", [
        "2026-11-05 21:02:10 Apresentou-se ao Hefesto",
        "2026-11-05 23:44:59 O processo parou: o Hefesto pediu"])
    carga = a07.mais_da_modificacao(ctx, {"v": "toque:diario"}, _Ponte())
    linhas = _linhas(_folha(carga))
    assert ("05/11 23:44", "O processo parou: o Hefesto pediu") in linhas
    assert ("05/11 21:02", "Apresentou-se ao Hefesto") in linhas
    assert "Diário · Toque" in _folha(carga)
    assert a07._MEXIDA.menu == "toque" and a07._MEXIDA.remover == "", "o menu segue como o desenho"


def test_o_gesto_de_ligar_e_desligar_aparece_em_frase(lar, ctx, tmp_path) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path))
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    textos = [t for _h, t in _linhas(_folha(a07.mais_da_modificacao(
        ctx, {"v": "toque:diario"}, _Ponte())))]
    assert textos[:3] == ["Desligada na chave da aba Experimental",
                          "Ligada na chave da aba Experimental", "Instalada"], textos
    assert not any("→" in t or "[gesto]" in t or "por=" in t for t in textos)


def test_o_diario_diz_quem_desligou_a_tela_a_linha_de_comando_ou_o_hefesto(lar) -> None:  # noqa: F811
    """O defeito medido em 06/11: a desligada não dizia quem. A chave da tela, o comando e o
    próprio Hefesto (a troca na atualização, o remover) se leem diferentes."""
    from hefesto_dualsense4unix.mods.instalador import anotar_o_gesto, ler_o_diario_da_extensao

    anotar_o_gesto(lar, "desligar", ["toque"], por="tela")
    anotar_o_gesto(lar, "ligar", ["toque"], por="comando")
    anotar_o_gesto(lar, "desligar", ["toque"])
    anotar_o_gesto(lar, "desligar", ["toque"], por="inventado")
    textos = [x.texto for x in ler_o_diario_da_extensao("toque", lugares=lar)]
    assert textos == ["Desligada", "Desligada", "Ligada pela linha de comando",
                      "Desligada na chave da aba Experimental"], textos


def test_o_gesto_de_outra_extensao_nao_entra_no_diario(lar, ctx, tmp_path) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path))
    _instalar(a07, ctx, _fonte(tmp_path, "luz", nome="Luz"))
    a07.ligar_modificacao(ctx, {"v": "luz"}, _Ponte())
    textos = [t for _h, t in _linhas(_folha(a07.mais_da_modificacao(
        ctx, {"v": "toque:diario"}, _Ponte())))]
    assert textos == ["Instalada"], textos


def test_o_endereco_de_cada_controle_sai_mascarado_na_mesa_mista(
        lar, ctx, tmp_path) -> None:  # noqa: F811
    """P1 a P4, cabo e rádio: o diário traz o que veio de cada controle, sem endereço de nenhum."""
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path))
    ctx.mesa[:] = [{"uniq": u, "via": via} for u, via in _MESA]
    _escrever_o_diario(lar, "toque", [
        f"2026-11-05 21:0{i}:00 Aparelho {i + 1} conectado por {via} {u}"
        for i, (u, via) in enumerate(_MESA)])
    folha = _folha(a07.mais_da_modificacao(ctx, {"v": "toque:diario"}, _Ponte()))
    textos = [t for _h, t in _linhas(folha)]
    assert len(textos) == 5, textos
    for uniq, _via in _MESA:
        assert uniq.lower().replace("-", ":") not in folha.lower().replace("-", ":"), uniq
    assert sum("00:00" in t.lower().replace("-", ":") for t in textos) == 4



def test_o_endereco_em_bytes_soltos_sai_mascarado_pelo_dono(
        lar, ctx, tmp_path) -> None:  # noqa: F811
    """Os bytes soltos por espaço o padrão não pega: só a lista de conhecidos do dono do serial."""
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path))
    ctx.mesa[:] = [{"uniq": u, "via": via} for u, via in _MESA]
    soltos = [" ".join(re.split("[:-]", u)) for u, _via in _MESA]
    _escrever_o_diario(lar, "toque", [
        f"2026-11-05 21:0{i}:00 Aparelho {i + 1} visto como {solto}"
        for i, solto in enumerate(soltos)])
    folha = _folha(a07.mais_da_modificacao(ctx, {"v": "toque:diario"}, _Ponte())).lower()
    for solto in soltos:
        assert solto.lower() not in folha, "a 07 mascarou sem a lista de conhecidos do dono"

def test_a_mais_nova_vem_primeiro_e_o_teto_corta_as_velhas(lar, tmp_path) -> None:  # noqa: F811
    from hefesto_dualsense4unix.mods.instalador import ler_o_diario_da_extensao

    _escrever_o_diario(lar, "toque", [
        f"2026-11-05 10:{m:02d}:00 linha {m}" for m in range(30)])
    lidas = ler_o_diario_da_extensao("toque", lugares=lar, linhas=5)
    assert [x.texto for x in lidas] == [f"linha {m}" for m in (29, 28, 27, 26, 25)]
    assert lidas[0].hora == "05/11 10:29"


def test_a_pilha_sem_hora_herda_a_da_linha_de_cima(lar) -> None:  # noqa: F811
    from hefesto_dualsense4unix.mods.instalador import ler_o_diario_da_extensao

    _escrever_o_diario(lar, "toque", [
        "2026-11-05 10:00:00 Traceback (most recent call last):", "  File \"x.py\", line 1"])
    assert [x.texto for x in ler_o_diario_da_extensao("toque", lugares=lar)] == [
        'File "x.py", line 1', "Traceback (most recent call last):"]


def test_sem_diario_a_janela_abre_vazia_e_nao_levanta(lar, ctx, tmp_path) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path))
    lar.diario_dos_gestos.unlink(missing_ok=True)
    folha = _folha(a07.mais_da_modificacao(ctx, {"v": "toque:diario"}, _Ponte()))
    assert "lc-linha" not in folha and "Diário · Toque" in folha


def test_diario_que_e_link_para_fora_nao_e_lido(lar, tmp_path) -> None:  # noqa: F811
    from hefesto_dualsense4unix.mods.instalador import ler_o_diario_da_extensao
    from hefesto_dualsense4unix.mods.supervisor import DIARIO_DA_MODIFICACAO

    alheio = tmp_path / "alheio.txt"
    alheio.write_text("2026-11-05 10:00:00 segredo\n", encoding="utf-8")
    pasta = lar.pasta_do_diario("toque")
    pasta.mkdir(parents=True)
    (pasta / DIARIO_DA_MODIFICACAO).symlink_to(alheio)
    assert ler_o_diario_da_extensao("toque", lugares=lar) == []


def test_id_que_nao_e_de_extensao_recusa(lar) -> None:  # noqa: F811
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        ler_o_diario_da_extensao,
    )

    with pytest.raises(InstalacaoRecusadaError):
        ler_o_diario_da_extensao("../fora", lugares=lar)
