from __future__ import annotations

import json
import os
import pathlib
import sys
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.interface.desenho_da_experimental import janela_pintada
from hefesto_dualsense4unix.mods import instalador, meu_css, opcoes, tema
from hefesto_dualsense4unix.mods.manifesto import Manifesto

TEMA_CLARO = (":root{--app-bg:#eef0f5;--panel:#ffffff;--elevated:#f5f6fa;--fg:#1c1e29;"
              "--texto-suave:#383c4c;--texto-mudo:#545a70;--comment:#4a5486;"
              "--fundo-da-pagina:#dde1ea;--green:#1d7a3c;--cyan:#006d85;--purple:#6a3dc2;"
              "--orange:#a35200;--pink:#ad2f6c;--red:#c01f2e;--yellow:#7a6400}")
OPCAO_DO_CSS = {"id": "meu_css", "rotulo": "Usar o meu CSS", "tipo": "css",
                "padrao": False}
BASE = {"id": "tema-x", "nome": "Tema X", "api": ">=2,<3", "licenca": "MIT",
        "versao": "1.0.0",
        "tipos": ["tema"], "tema": {"arquivo": "tema.css"},
        "permissoes": ["tema"],
        "opcoes": [OPCAO_DO_CSS]}


def _lugares(raiz: Path) -> instalador.Lugares:
    return instalador.Lugares(codigo=raiz / "codigo",
                              dados=raiz / "dados",
                              registro=raiz / "mods.json", estado=raiz / "estado.json")


def _instalada(lg: instalador.Lugares, mod_id: str = "tema-x", *, com_opcao: bool = True,
               ligada: bool = True, permissoes: tuple[str, ...] = ("tema",),
               ligada_em: str = "2026-10-22T10:00:00") -> None:
    pasta = lg.codigo / mod_id
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "tema.css").write_text(TEMA_CLARO, encoding="utf-8")
    manifesto = {**BASE, "id": mod_id, "nome": f"Tema {mod_id}",
                 "opcoes": [OPCAO_DO_CSS] if com_opcao else []}
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    registro = instalador.ler_registro(lg.registro)
    registro[mod_id] = instalador.Entrada(
        id=mod_id, nome=f"Tema {mod_id}", versao="1.0.0", origem="local", endereco=str(pasta),
        permissoes_aceitas=list(permissoes), ligada=ligada, ligada_em=ligada_em)
    instalador.gravar_registro(lg.registro, registro)


def _escrever(lg: instalador.Lugares, texto: str, mod_id: str = "tema-x") -> Path:
    alvo = meu_css.caminho(mod_id, lg)
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text(texto, encoding="utf-8")
    return alvo


def _ligar_a_opcao(lg: instalador.Lugares, valor: bool = True, mod_id: str = "tema-x") -> None:
    opcoes.guardar(instalador.manifesto_instalado(mod_id, lugares=lg), "meu_css", valor, lg)


@pytest.fixture
def lg(tmp_path: Path) -> instalador.Lugares:
    return _lugares(tmp_path)


def test_toda_declaracao_ganha_o_important_para_vencer_a_pagina() -> None:
    assert meu_css.aplicar(".a{color:red}") == ".a{color:red !important;}"
    assert meu_css.aplicar(".a{color:red !important;margin:0}") == (
        ".a{color:red !important;margin:0 !important;}")
    assert meu_css.aplicar("@media (min-width:600px){.a{width:10px}}") == (
        "@media (min-width:600px){.a{width:10px !important;}}")
    assert meu_css.aplicar(".a{color:red;&:hover{color:blue}}") == (
        ".a{color:red !important;&:hover{color:blue !important;}}")


def test_os_quadros_da_animacao_ficam_sem_important() -> None:
    saida = meu_css.aplicar("@keyframes gira{from{opacity:0}to{opacity:1}}.a{animation:gira 1s}")
    assert "@keyframes gira{from{opacity:0;}to{opacity:1;}}" in saida
    assert ".a{animation:gira 1s !important;}" in saida


def test_vazio_e_so_comentario_sao_folha_vazia_e_nao_recusa() -> None:
    assert meu_css.aplicar("") == ""
    assert meu_css.aplicar("/* só um comentário */\n\n") == ""
    assert meu_css.aplicar(meu_css.EXEMPLO) == "", "o exemplo comentado precisa nascer inerte"


def test_a_cadeia_com_chave_e_ponto_e_virgula_nao_quebra_a_regra() -> None:
    assert meu_css.aplicar('.a::after{content:"a;b}"}') == '.a::after{content:"a;b}" !important;}'


@pytest.mark.parametrize("texto, linha, trecho, curta", [
    ("\n\n.a{background:url(x.png)}", 3, "url()", "Linha 3: url()"),
    (".a{color:red}\n@import 'x.css';", 2, "@import", "Linha 2: @import"),
    (".a{content:'\\41'}", 1, "barra invertida", "Linha 1: barra invertida"),
    (".a{content:'<'}", 1, "«<»", "Linha 1: «<»"),
    (".a{width:expression(1)}", 1, "expression()", "Linha 1: expression()"),
    (".a{background:image-set(x 1x)}", 1, "função de imagem", "Linha 1: imagem"),
    ('.a{content:"/*";background:url(//x)}', 1, "url()", "Linha 1: url()"),
    ("\n.a{color:red", 2, "chave que nunca fecha", "Linha 2: chave sem fechar"),
    (".a{color:red}\n}", 2, "chave que fecha sem ter aberto", "Linha 2: chave a mais"),
    (".a{b}", 1, "não é uma declaração", "Linha 1: não é declaração"),
    ("{color:red}", 1, "chave sem seletor", "Linha 1: sem seletor"),
    ("@font-face{font-family:x}", 1, "@font-face", "Linha 1: @font-face"),
    ("@charset 'utf-8';", 1, "fora de uma regra", "Linha 1: fora de regra"),
])
def test_o_que_busca_ou_escapa_nao_se_aplica_e_diz_a_linha(texto: str, linha: int, trecho: str,
                                                           curta: str) -> None:
    with pytest.raises(meu_css.CssRecusadoError) as achado:
        meu_css.aplicar(texto)
    frase = achado.value.frase
    assert frase.startswith("O seu CSS não foi aplicado: a linha "), frase
    assert f"a linha {linha} " in frase and trecho in frase, frase
    assert achado.value.curta == curta, achado.value.curta
    assert len(curta) < len(frase), "a curta precisa ser mais curta que a frase do log"


def test_o_comentario_nao_esconde_nem_acusa() -> None:
    assert meu_css.aplicar("/* url(x) e @import */ .a{color:red}") == ".a{color:red !important;}"
    with pytest.raises(meu_css.CssRecusadoError, match="linha 3"):
        meu_css.aplicar("/* a\nb */\n.a{background:url(x)}")


def test_passar_de_16_kb_recusa_sem_ler() -> None:
    grande = ".a{color:red}\n" * 1200
    assert len(grande.encode()) > meu_css.TAMANHO_MAXIMO
    with pytest.raises(meu_css.CssRecusadoError, match="16 KB") as achado:
        meu_css.aplicar(grande)
    assert achado.value.curta == "Passa de 16 KB"


def test_garantir_cria_o_exemplo_uma_vez_e_nunca_reescreve(lg: instalador.Lugares) -> None:
    alvo = meu_css.garantir("tema-x", lg)
    assert alvo == lg.da_pessoa / "tema-x" / "meu.css"
    assert alvo.read_text(encoding="utf-8") == meu_css.EXEMPLO
    alvo.write_text(".a{color:red}", encoding="utf-8")
    assert meu_css.garantir("tema-x", lg).read_text(encoding="utf-8") == ".a{color:red}"


def test_ler_diz_a_folha_ou_a_recusa_e_nunca_escreve(lg: instalador.Lugares) -> None:
    assert meu_css.ler("tema-x", lg) == meu_css.FolhaDeQuemUsa()
    assert not (lg.da_pessoa / "tema-x").exists(), "ler criou a pasta"
    _escrever(lg, ".a{color:red}")
    assert meu_css.ler("tema-x", lg).folha == ".a{color:red !important;}"
    _escrever(lg, "\n.a{background:url(x)}")
    ruim = meu_css.ler("tema-x", lg)
    assert ruim.folha == "" and "linha 2" in ruim.recusa
    assert ruim.recusa_curta == "Linha 2: url()"
    _escrever(lg, "x" * (meu_css.TAMANHO_MAXIMO + 1))
    grande = meu_css.ler("tema-x", lg)
    assert "16 KB" in grande.recusa and grande.recusa_curta == "Passa de 16 KB"


def test_ler_nao_abre_o_que_nao_e_arquivo_comum(lg: instalador.Lugares) -> None:
    alvo = meu_css.caminho("tema-x", lg)
    alvo.parent.mkdir(parents=True)
    os.mkfifo(alvo)
    fila = meu_css.ler("tema-x", lg)
    assert "arquivo comum" in fila.recusa and fila.recusa_curta == "Não é arquivo comum"


def test_ler_diz_quando_nao_e_utf8(lg: instalador.Lugares) -> None:
    alvo = _escrever(lg, "")
    alvo.write_bytes(b"\xff\xfe.a{color:red}")
    ilegivel = meu_css.ler("tema-x", lg)
    assert "não pôde ser lido" in ilegivel.recusa and ilegivel.recusa_curta == "Não abriu"


def test_a_opcao_css_so_cabe_em_tema_e_so_uma() -> None:
    assert Manifesto.model_validate(BASE).opcao_do_css is not None
    sem_tema = {**BASE, "tipos": ["processo"], "tema": {}, "permissoes": [],
                "processo": {"executar": ["python3", "m.py"]}}
    with pytest.raises(ValueError, match="css"):
        Manifesto.model_validate(sem_tema)
    duas = {**BASE, "opcoes": [OPCAO_DO_CSS,
                               {**OPCAO_DO_CSS, "id": "outro"}]}
    with pytest.raises(ValueError, match="css"):
        Manifesto.model_validate(duas)


def test_a_opcao_css_nasce_desligada_e_so_aceita_ligado_ou_desligado(
        lg: instalador.Lugares) -> None:
    _instalada(lg)
    manifesto = instalador.manifesto_instalado("tema-x", lugares=lg)
    assert opcoes.ler(manifesto, lg)["meu_css"] is False
    with pytest.raises(instalador.InstalacaoRecusadaError, match="ligado ou desligado"):
        opcoes.guardar(manifesto, "meu_css", "talvez", lg)


def test_a_opcao_desligada_tira_o_css_e_ligada_o_poe(lg: instalador.Lugares) -> None:
    _instalada(lg)
    _escrever(lg, ".quadro{border-radius:2px}")
    assert tema.tema_da_casa(lg).css == "", "o CSS valeu com a opção desligada"
    _ligar_a_opcao(lg)
    casa = tema.tema_da_casa(lg)
    assert casa.css == ".quadro{border-radius:2px !important;}" and casa.css_de == "tema-x"
    assert casa.folha and casa.recusa_do_css == ""
    _ligar_a_opcao(lg, False)
    assert tema.tema_da_casa(lg).css == ""


def test_desligar_a_extensao_tira_o_css_na_hora(lg: instalador.Lugares) -> None:
    _instalada(lg)
    _escrever(lg, ".a{color:red}")
    _ligar_a_opcao(lg)
    assert tema.tema_da_casa(lg).css
    instalador.desligar("tema-x", lugares=lg)
    assert tema.tema_da_casa(lg).css == ""


def test_sem_a_permissao_tema_nao_ha_css(lg: instalador.Lugares) -> None:
    _instalada(lg, permissoes=())
    _escrever(lg, ".a{color:red}")
    _ligar_a_opcao(lg)
    assert tema.tema_da_casa(lg).css == ""


def test_o_css_ruim_nao_se_aplica_e_a_aba_diz_a_linha(lg: instalador.Lugares) -> None:
    _instalada(lg)
    _escrever(lg, ".a{color:red}\n.b{background:url(x)}")
    _ligar_a_opcao(lg)
    casa = tema.tema_da_casa(lg)
    assert casa.css == "" and casa.folha, "a recusa derrubou o tema ou aplicou o ruim"
    assert casa.recusa_do_css.startswith("«Tema tema-x»: O seu CSS não foi aplicado: a linha 2")
    manifesto = instalador.manifesto_instalado("tema-x", lugares=lg)
    dele = tema.css_da_extensao(manifesto, lg)
    assert "a linha 2" in dele.recusa and dele.recusa_curta == "Linha 2: url()"


def test_a_ligada_por_ultimo_vence_o_css(lg: instalador.Lugares) -> None:
    _instalada(lg, "tema-a", ligada_em="2026-10-22T09:00:00")
    _instalada(lg, "tema-b", ligada_em="2026-10-22T11:00:00")
    for mod_id, cor in (("tema-a", "red"), ("tema-b", "blue")):
        _escrever(lg, f".a{{color:{cor}}}", mod_id)
        _ligar_a_opcao(lg, mod_id=mod_id)
    assert tema.tema_da_casa(lg).css == ".a{color:blue !important;}"


def test_o_vigia_olha_o_meu_css_so_de_quem_aceita(lg: instalador.Lugares) -> None:
    _instalada(lg, "com-css")
    _instalada(lg, "sem-css", com_opcao=False)
    arquivos = tema.arquivos_de_opcoes_dos_temas(lg)
    assert meu_css.caminho("com-css", lg) in arquivos
    assert meu_css.caminho("sem-css", lg) not in arquivos
    assert opcoes.caminho("sem-css", lg) in arquivos


def test_o_meu_css_sobrevive_a_instalar_de_novo(lg: instalador.Lugares, tmp_path: Path) -> None:
    pasta = tmp_path / "fonte" / "tema-y"
    pasta.mkdir(parents=True)
    (pasta / "tema.css").write_text(TEMA_CLARO, encoding="utf-8")
    manifesto = {**BASE, "id": "tema-y", "nome": "Tema Y"}
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    instalador.instalar(str(pasta), lugares=lg)
    meu = _escrever(lg, ".a{color:red}", "tema-y")
    manifesto["versao"] = "1.0.1"
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    instalador.instalar(str(pasta), lugares=lg)
    assert meu.read_text(encoding="utf-8") == ".a{color:red}", "a atualização apagou o meu.css"


INTERFACE = (pathlib.Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
             / "interface")


def _a07() -> Any:
    sys.path.insert(0, str(INTERFACE))
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores

    return a07_lancadores


class _Ponte:
    escolher_arquivo = None


@pytest.fixture
def lar(lg: instalador.Lugares, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(instalador.Lugares, "do_xdg", classmethod(lambda cls: lg))
    a07 = _a07()
    monkeypatch.setattr(a07.VIGIA, "_disparar", lambda: None)
    a07.REGISTRO.esquecer()
    a07._MEXIDA.limpar()
    a07._ESCOLHA.limpar()
    yield lg
    a07.REGISTRO.esquecer()
    a07._MEXIDA.limpar()
    a07._ESCOLHA.limpar()


@pytest.fixture
def ctx() -> Any:
    sys.path.insert(0, str(INTERFACE))
    import pacotes

    return pacotes.Contexto(state={}, mesa=[], conectados=[], estados={})


def test_a_janela_traz_o_botao_a_chave_e_a_nota_da_recusa(lar: Any, ctx: Any) -> None:
    a07 = _a07()
    _instalada(lar)
    janela = a07.configurar_modificacao(ctx, {"v": "tema-x"}, _Ponte())["blocos"]["#mod-janela"]
    assert "Usar o meu CSS" in janela and ">Editar</button>" in janela
    assert 'data-gesto="editar-o-css-da-modificacao" data-v="tema-x:meu_css"' in janela
    assert "ky-recusa" not in janela
    _escrever(lar, "\n.a{background:url(x)}")
    _ligar_a_opcao(lar)
    a07.REGISTRO.esquecer()
    outra = a07.configurar_modificacao(ctx, {"v": "tema-x"}, _Ponte())["blocos"]["#mod-janela"]
    assert '<span class="ky-recusa">Linha 2: url()</span>' in outra
    assert "não foi aplicado" not in outra and "nada busca" not in outra, "a frase longa voltou"


def test_a_recusa_e_curta_e_laranja_na_tela_e_longa_so_no_log(
        lar: Any, ctx: Any, capsys: pytest.CaptureFixture[str]) -> None:
    from hefesto_dualsense4unix.interface import janela as janela_gtk

    _instalada(lar)
    _escrever(lar, "\n.a{background:url(x)}")
    _ligar_a_opcao(lar)
    assert janela_gtk.css_de_quem_usa() == ""
    erro = capsys.readouterr().err
    assert "[tema] «Tema tema-x»: O seu CSS não foi aplicado: a linha 2 usa url()" in erro
    css = (INTERFACE / "experimental" / "experimental.css").read_text(encoding="utf-8")
    assert ".ky-rot > span.ky-recusa { color:var(--orange) }" in css


def test_a_janela_aberta_segue_o_meu_css_salvo(lar: Any, ctx: Any) -> None:
    a07 = _a07()
    _instalada(lar)
    _ligar_a_opcao(lar)
    _escrever(lar, "\n.a{background:url(x)}")
    janela = a07.configurar_modificacao(ctx, {"v": "tema-x"}, _Ponte())["blocos"]["#mod-janela"]
    assert "Linha 2: url()" in janela
    _escrever(lar, ".a{color:red}")
    a07.REGISTRO.esquecer()
    assert "ky-recusa" not in janela_pintada(a07._a_pintura_agora(ctx)["blocos"])
    _escrever(lar, ".a{color:red}\n\n\n.b{background:url(x)}")
    a07.REGISTRO.esquecer()
    pintada = janela_pintada(a07._a_pintura_agora(ctx)["blocos"])
    assert "Linha 4: url()" in pintada and "não foi aplicado" not in pintada


def test_o_botao_cria_o_arquivo_com_o_exemplo_e_pede_o_editor(
        lar: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    a07 = _a07()
    _instalada(lar)
    abertos: list[Path] = []
    monkeypatch.setattr(a07, "_abrir_no_editor", abertos.append)
    a07.editar_o_css_da_modificacao(ctx, {"v": "tema-x:meu_css"}, _Ponte())
    alvo = meu_css.caminho("tema-x", lar)
    assert abertos == [alvo] and alvo.read_text(encoding="utf-8") == meu_css.EXEMPLO


def test_o_botao_recusa_extensao_sem_a_opcao_e_nao_cria_nada(
        lar: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    a07 = _a07()
    _instalada(lar, com_opcao=False)
    monkeypatch.setattr(a07, "_abrir_no_editor", lambda alvo: pytest.fail("abriu o editor"))
    with pytest.raises(RuntimeError, match="não aceita o CSS"):
        a07.editar_o_css_da_modificacao(ctx, {"v": "tema-x:meu_css"}, _Ponte())
    assert not meu_css.caminho("tema-x", lar).exists()


def test_a_chave_do_css_liga_e_desliga_na_hora(lar: Any, ctx: Any) -> None:
    a07 = _a07()
    _instalada(lar)
    a07.configurar_modificacao(ctx, {"v": "tema-x"}, _Ponte())
    a07.guardar_opcao_da_modificacao(ctx, {"v": "tema-x:meu_css", "evento": "click"}, _Ponte())
    manifesto = instalador.manifesto_instalado("tema-x", lugares=lar)
    assert opcoes.ler(manifesto, lar)["meu_css"] is True


