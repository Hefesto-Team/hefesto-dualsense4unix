"""A página que falta recusa só a página, e não a extensão (29/11/2026).

A sprint A-PAGINA-QUE-FALTA-RECUSA-SO-A-PAGINA-E-NAO-A-EXTENSAO-01, decisão
D-2911-A-PAGINA-QUE-FALTA-RECUSA-SO-A-PAGINA (a validar pelo usuário):

1. o arquivo da página declarada ausente da pasta instalada não recusa mais o manifesto: a
   extensão fica na lista, ligável, com as opções e o resto, e a janela mostra só a frase da
   recusa no lugar da página (o link que sai da pasta e o arquivo que não é UTF-8 seguem
   recusando o manifesto: não são «falta»);
2. a aba da página e o grupo de opções de mesmo nome vivem em espaços separados: um rádio
   marcado só, e o rádio da página se chama ``#página``, nunca pelo texto do rótulo.

Vale para o serviço e a janela, em qualquer controle, cabo ou rádio.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas, md5 conferido):

- o ``contextlib.suppress`` tirado do ``ler_manifesto`` (a recusa do manifesto inteiro volta)
  reprova ``test_a_extensao_com_a_pagina_faltando_fica_na_lista_e_liga`` e
  ``test_o_manifesto_so_perdoa_a_falta_e_nao_o_link_nem_o_utf8``;
- o ``checked`` voltando a nascer do texto (``nome == aberta``) na aba da página reprova
  ``test_a_pagina_com_o_rotulo_de_um_grupo_marca_um_radio_so``.
"""
# ruff: noqa: F811
# ruff: noqa: F811
from __future__ import annotations

import json
import pathlib
import re
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.mods import manifesto as mf
from tests.unit.test_a_coluna_agora_e_o_parar_tudo_vem_do_servico import curto  # noqa: F401
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    _a07,
    _fonte,
    _instalar,
    ctx,
    lar,
)

PAGINA = {"arquivo": "estudio/pagina.html", "rotulo": "Estúdio", "altura_max": 240}
HTML = "<!doctype html><p>estúdio</p>"


def _com_a_pagina(tmp_path: pathlib.Path, **pagina: Any) -> pathlib.Path:
    pasta = _fonte(tmp_path, extra={"pagina": {**PAGINA, **pagina}})  # (noqa-acento)
    (pasta / "estudio").mkdir(exist_ok=True)
    (pasta / "estudio" / "pagina.html").write_text(HTML, encoding="utf-8")
    return pasta


def test_a_extensao_com_a_pagina_faltando_fica_na_lista_e_liga(lar, ctx, tmp_path) -> None:
    """D-2911-A-PAGINA-QUE-FALTA-RECUSA-SO-A-PAGINA: o arquivo some depois de instalada; a
    extensão segue na lista, a chave liga, e a janela diz só a recusa da página."""
    a07 = _a07()
    _instalar(a07, ctx, _com_a_pagina(tmp_path))
    (lar.codigo / "toque" / "estudio" / "pagina.html").unlink()
    a07.REGISTRO.esquecer()
    manifesto = mf.ler_manifesto(lar.codigo / "toque", exigir_api=False)
    assert manifesto.pagina is not None and manifesto.pagina.rotulo == "Estúdio"
    lista = a07._a_pintura_agora(ctx)["blocos"][".ext-lista"]
    assert 'data-modificacao="toque"' in lista
    assert a07.ligar_modificacao(ctx, {"v": "toque"}, None)["recado"] == "Toque ligada."
    pagina = a07._pagina_da_janela(manifesto, "toque")
    assert pagina is not None and pagina.html == ""
    assert pagina.recusa == (
        "A página da extensão (estudio/pagina.html) não está na pasta do código.")
    html = exp.pagina_html("toque", pagina)
    assert "mj-pagina-recusa" in html and pagina.recusa in html and "<iframe" not in html


def test_o_manifesto_so_perdoa_a_falta_e_nao_o_link_nem_o_utf8(tmp_path: pathlib.Path) -> None:
    """D-2911-A-PAGINA-QUE-FALTA-RECUSA-SO-A-PAGINA: a falta é da página; fora da pasta e o que
    não é HTML em UTF-8 seguem recusando o manifesto, como antes."""
    pasta = _com_a_pagina(tmp_path)
    arquivo = pasta / "estudio" / "pagina.html"
    arquivo.unlink()
    m = mf.ler_manifesto(pasta)
    assert m.pagina is not None
    with pytest.raises(mf.PaginaQueFaltaError, match="não está na pasta"):
        mf.texto_da_pagina(pasta, m.pagina)
    fora = tmp_path / "fora.html"
    fora.write_text("<p>fora</p>", encoding="utf-8")
    arquivo.symlink_to(fora)
    with pytest.raises(mf.ManifestoRecusadoError, match="fora da pasta"):
        mf.ler_manifesto(pasta)
    arquivo.unlink()
    arquivo.write_bytes(b"\xff\xfe<p>")
    with pytest.raises(mf.ManifestoRecusadoError, match="UTF-8"):
        mf.ler_manifesto(pasta)


def _radios(html: str) -> list[tuple[str, bool, str]]:
    achados = re.findall(
        r'<input type="radio" name="mj-aba"([^>]*?)id="mj-aba-(\d+)"([^>]*)>', html)
    return [(n, "checked" in resto, re.findall(r'data-v="([^"]*)"', antes)[0] if antes else "")
            for antes, n, resto in achados]


@pytest.mark.parametrize("aba", ["", "Geral", exp.ABA_DA_PAGINA])
@pytest.mark.parametrize("com_pecas", [False, True], ids=["so-opcoes", "com-acoes"])
def test_a_pagina_com_o_rotulo_de_um_grupo_marca_um_radio_so(aba: str, com_pecas: bool) -> None:
    """D-2911-A-PAGINA-QUE-FALTA-RECUSA-SO-A-PAGINA: a página «Geral» ao lado do grupo «Geral»,
    nos dois desenhos da janela e com qualquer aba aberta: um rádio marcado, ids distintos, e o
    rádio da página não se chama pelo texto."""
    pagina = exp.PaginaDaJanela(HTML, "Geral", 240)
    extra: dict[str, Any] = (
        {"acoes": exp.ACOES_DO_DESENHO} if com_pecas else {})  # (noqa-acento)
    html = exp.modificacao_miolo_html(
        "Minha extensão", exp.OPCOES_DO_DESENHO_C, mod="exemplo", agora=exp.AGORA_DO_DESENHO,
        estado=exp.ESTADO_DO_DESENHO, pagina=pagina, aba=aba, **extra)
    radios = _radios(html)
    assert len({n for n, _, _ in radios}) == len(radios) >= 2
    marcados = [n for n, marcado, _ in radios if marcado]
    assert len(marcados) == 1, (aba, radios)
    ultimo = radios[-1]
    assert ultimo[2] == f"exemplo:{exp.ABA_DA_PAGINA}"
    assert (ultimo[1]) is (aba == exp.ABA_DA_PAGINA)
    if aba == "Geral":
        assert [v for _, m, v in radios if m] == ["exemplo:Geral"]


def test_a_pagina_com_rotulo_diferente_abre_pelo_nome_antigo_e_pelo_novo() -> None:
    """D-2911-A-PAGINA-QUE-FALTA-RECUSA-SO-A-PAGINA: o estado de antes (o rótulo guardado como
    aba) segue abrindo a página, e o rádio novo manda ``#página``."""
    pagina = exp.PaginaDaJanela(HTML, "Estúdio", 240)
    for aba in ("Estúdio", exp.ABA_DA_PAGINA):
        html = exp.modificacao_miolo_html(
            "Minha extensão", exp.OPCOES_DO_DESENHO_C, mod="exemplo", agora=exp.AGORA_DO_DESENHO,
            estado=exp.ESTADO_DO_DESENHO, pagina=pagina, aba=aba)
        radios = _radios(html)
        assert [m for _, m, _ in radios].count(True) == 1 and radios[-1][1] is True


def test_a_ida_e_a_volta_da_pagina_se_provam_pela_porta_de_verdade(
        lar, ctx, curto) -> None:
    """D-2911-A-PAGINA-QUE-FALTA-RECUSA-SO-A-PAGINA: o gesto da página, o ``mods.mensagem`` do
    serviço e a porta com um socket de verdade, sem o dublê que só devolvia o corpo pronto: a
    extensão recebe a mensagem e responde com ``extensao.resposta``, e o campo da janela traz
    a resposta da extensão."""
    import asyncio
    import functools
    from types import SimpleNamespace

    from hefesto_dualsense4unix.core.events import EventBus
    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
    from hefesto_dualsense4unix.mods import porta as pt
    from tests.unit.test_a_coluna_agora_e_o_parar_tudo_vem_do_servico import _entrar, _porta

    pasta = lar.codigo / "acessorios"
    (pasta / "estudio").mkdir(parents=True)
    (pasta / "estudio" / "pagina.html").write_text(HTML, encoding="utf-8")
    (pasta / "hefesto-mod.json").write_text(json.dumps({
        "id": "acessorios", "nome": "Acessórios", "versao": "0.1",  # (noqa-acento)
        "api": ">=1,<3", "licenca": "MIT",  # (noqa-acento)
        "tipos": ["tema"], "tema": {}, "pagina": PAGINA}),  # (noqa-acento)
        encoding="utf-8")
    a07 = _a07()

    async def corrida() -> dict[str, Any]:
        porta = await _porta(curto, EventBus())
        cliente = await _entrar(curto, "ficha-a", {"ligado": True})
        laco = asyncio.get_running_loop()
        servico: Any = SimpleNamespace(
            daemon=SimpleNamespace(_mods_supervisor=SimpleNamespace(lugares=lar, porta=porta)),
            _mod_do_pedido=IpcHandlersMixin._mod_do_pedido)
        servico._manifesto_da_janela = functools.partial(
            IpcHandlersMixin._manifesto_da_janela, servico)

        class Ponte:
            def resultado(self, metodo: str, timeout: float | None = None, **params: Any) -> Any:
                assert metodo == "mods.mensagem"
                return asyncio.run_coroutine_threadsafe(
                    IpcHandlersMixin._handle_mods_mensagem(servico, params), laco).result(10)

        valor = json.dumps({"n": 3, "dados": {"oi": 1}})
        gesto = asyncio.ensure_future(asyncio.to_thread(
            a07.mensagem_da_pagina_da_modificacao, ctx,
            {"v": "acessorios", "valor": valor}, Ponte()))
        try:
            evento = await asyncio.to_thread(cliente.esperar_evento, 2.0)
            assert evento is not None and evento["params"]["dados"]["dados"] == {"oi": 1}
            await asyncio.to_thread(cliente.pedir, "extensao.resposta", {
                "para": evento["params"]["dados"]["id"], "dados": {"eco": "oi"}})
            return await asyncio.wait_for(gesto, 10)
        finally:
            cliente.fechar()
            await porta.parar()

    from hefesto_dualsense4unix.interface import desenho_da_experimental as exp

    volta = asyncio.run(corrida())
    assert pt.EVENTO_DA_MENSAGEM
    assert json.loads(volta["mesa"][exp.CAMPO_DA_RESPOSTA]) == {
        "n": 3, "ok": True, "dados": {"eco": "oi"}}
