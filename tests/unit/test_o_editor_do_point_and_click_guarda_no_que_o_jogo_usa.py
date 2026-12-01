"""O editor do Point and click guarda no que o aparelho usa, fora do jogo.

O botão sem função chega ao seletor com o travessão no `.b2-atual` (o piloto escreve `—` onde o
Python manda vazio): o seletor o trata como vazio e, no editor de troca, abre na aba Controle (fora
dele, no Mouse). Fora do jogo (nenhum perfil, ou o Freestyle), o «Guardar» sobre um molde não cria
perfil nem grava (D-0112-O-MOLDE-FORA-DO-JOGO-NAO-VIRA-PERFIL, que revoga em parte a D-2811); o
perfil novo nasce só do «+ Novo perfil…», e o segundo «Guardar» não cria cópia. Com jogo ativo vale
a D-0112-O-POINT-AND-CLICK-DO-JOGO-MORA-NO-JOGO: `test_o_point_and_click_do_jogo_mora_no_jogo.py`.

MORDIDAS: devolver o `—` como texto no seletor (nas duas páginas) reprova os casos da aba; tirar a
recusa do molde em `mapa_guardar` reprova os oito casos do molde fora do jogo.
"""

from __future__ import annotations

from tests.conftest import exigir_gi_real

exigir_gi_real("o pacote do mapa do controle carrega o GTK")

import hashlib
import pathlib
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from hefesto_dualsense4unix.interface.pacotes import Contexto
from hefesto_dualsense4unix.interface.pacotes import a06_navegacao as a06
from hefesto_dualsense4unix.interface.pacotes import a13_mapa_do_controle as a13
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.schema import Profile
from hefesto_dualsense4unix.utils import maquina

RAIZ = pathlib.Path(__file__).resolve().parents[2]
MOCKUP = RAIZ / "mockup" / "mapa-do-controle.html"
PUBLICADA = (RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
             / "paginas" / "mapa-do-controle.html")  # (noqa-acento)
CHROME = pathlib.Path("/usr/bin/google-chrome")
JOGO = "Jogo de teste"
FORA = "Freestyle"
MOLDE = "point_and_click"
NOME_DO_NOVO = "Point and click"

QUAL_ABA = """(b) => {
  const botao = document.querySelector('.b2[data-b="' + b + '"]');
  botao.querySelector('.b2-atual').textContent = '—';
  botao.click();
  const aberta = document.querySelector('.seg2 button.on');
  return {aba: aberta ? aberta.dataset.aba : null,
          aberto: !document.querySelector('.sel2').hidden};
}"""


@pytest.fixture(scope="module")
def navegador() -> Any:
    if not CHROME.exists():
        pytest.skip("sem o Chrome do sistema")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(CHROME), args=["--no-sandbox"])
        yield nav
        nav.close()


@pytest.mark.parametrize("arquivo", [MOCKUP, PUBLICADA], ids=["mockup", "publicada"])
@pytest.mark.parametrize("botao", ["r2", "l2", "cross"])
def test_o_botao_vazio_do_editor_de_troca_abre_na_aba_controle(
        navegador: Any, arquivo: pathlib.Path, botao: str) -> None:
    pg = navegador.new_page(viewport={"width": 1212, "height": 809})
    try:
        pg.goto(arquivo.as_uri())
        lido = pg.evaluate(QUAL_ABA, botao)
    finally:
        pg.close()
    assert lido == {"aba": "controle", "aberto": True}, lido


@pytest.mark.parametrize("arquivo", [MOCKUP, PUBLICADA], ids=["mockup", "publicada"])
def test_o_botao_vazio_fora_do_editor_de_troca_abre_no_mouse(
        navegador: Any, arquivo: pathlib.Path) -> None:
    pg = navegador.new_page(viewport={"width": 1212, "height": 809})
    try:
        pg.goto(arquivo.as_uri())
        lido = pg.evaluate(QUAL_ABA, "tp_esq")
    finally:
        pg.close()
    assert lido == {"aba": "mouse", "aberto": True}, lido


@pytest.mark.parametrize("arquivo", [MOCKUP, PUBLICADA], ids=["mockup", "publicada"])
def test_o_botao_com_valor_continua_abrindo_na_aba_do_valor(
        navegador: Any, arquivo: pathlib.Path) -> None:
    """O travessão não vira vazio para quem tem valor: Botão esquerdo abre no Mouse."""
    pg = navegador.new_page(viewport={"width": 1212, "height": 809})
    try:
        pg.goto(arquivo.as_uri())
        lido = pg.evaluate("""() => {
          const botao = document.querySelector('.b2[data-b="cross"]');
          botao.querySelector('.b2-atual').textContent = 'acao:BTN_LEFT'; // noqa-acento
          botao.click();
          return document.querySelector('.seg2 button.on').dataset.aba;
        }""")
    finally:
        pg.close()
    assert lido == "mouse", lido


def test_a_pagina_publicada_e_o_mockup_dizem_o_mesmo_do_seletor() -> None:
    trecho = "const atual = lido === '—' ? '' : lido;"
    assert trecho in MOCKUP.read_text(encoding="utf-8")
    assert trecho in PUBLICADA.read_text(encoding="utf-8")


def _ctx(ativo: str = JOGO) -> Contexto:
    mesa = [{"pref": "p1", "uniq": "aa:bb:cc:00:00:01", "nome": "Cosmic Red", "via": "USB",
             "jogador": 1, "cor": "cosmic-red"}]
    return Contexto(
        state={"active_profile": ativo}, mesa=mesa,
        conectados=[{"uniq": "aa:bb:cc:00:00:01", "inputs": {"buttons": ["cross"]}}])


@pytest.fixture(autouse=True)
def _edicao_limpa() -> Any:
    a13._largar()
    yield
    a13._largar()


def _o_jogo() -> None:
    """O perfil de um jogo no lar de mentira, que fica fora quando nenhum jogo vale."""
    loader.save_profile(Profile.model_validate({
        "name": JOGO, "match": {"type": "manual"}, "button_actions": {"cross": "KEY_ENTER"}}))


def _no_computador(point_and_click: str) -> None:
    assert maquina.gravar_o_computador({"global": {"mouse": {"point_and_click": point_and_click}}})
    assert _o_computador() == point_and_click, "o computador de mentira não guardou a escolha"


def _o_computador() -> str | None:
    mouse = maquina.carregar_maquina().computador.global_.mouse
    return None if mouse is None else mouse.point_and_click


def _md5_do_jogo() -> str:
    caminho = loader._profile_path(loader.load_profile(JOGO))
    return hashlib.md5(caminho.read_bytes()).hexdigest()


def _a_ponte() -> Any:
    ponte = MagicMock()
    ponte.resultado.return_value = {"status": "ok"}
    return ponte


def _guarda_o_molde(ctx: Contexto, ponte: Any, edita: dict[str, str] | None = None) -> Any:
    a13.mapa_perfil(ctx, {"valor": f"molde:{MOLDE}"}, ponte)
    for botao, valor in (edita or {}).items():
        a13.mapa_botao(ctx, {"b": botao}, ponte)
        a13.mapa_escolher(ctx, {"v": f"{a13.ACAO}:{valor}"}, ponte)
    return a13.mapa_guardar(ctx, {}, ponte)


def _nomes_dos_perfis() -> list[str]:
    return sorted(p.name for p in loader.load_all_profiles())


@pytest.mark.parametrize("molde", [MOLDE, "visual_novel", "mouse", "mouse_e_teclado"])
@pytest.mark.parametrize("ativo", [FORA, ""], ids=["freestyle", "sem-perfil"])
def test_fora_do_jogo_o_guardar_do_molde_nao_cria_perfil_nem_grava(molde: str, ativo: str) -> None:
    """D-0112-O-MOLDE-FORA-DO-JOGO-NAO-VIRA-PERFIL: o Guardar do molde fora do jogo não cria perfil,
    não troca a escolha do computador e não toca o jogo; a edição fica na tela.

    MORDIDA: tirar a recusa do molde em `mapa_guardar` e nasce o «Point and click» solto.
    """
    _o_jogo()
    _no_computador(f"molde:{MOLDE}")
    antes, perfis = _md5_do_jogo(), _nomes_dos_perfis()
    ctx, ponte = _ctx(ativo), _a_ponte()
    a13.mapa_perfil(ctx, {"valor": f"molde:{molde}"}, ponte)
    a13.mapa_botao(ctx, {"b": "r2"}, ponte)
    a13.mapa_escolher(ctx, {"v": f"{a13.ACAO}:BTN_LEFT"}, ponte)
    with pytest.raises(RuntimeError, match="não vira perfil"):
        a13.mapa_guardar(ctx, {}, ponte)
    assert _nomes_dos_perfis() == perfis, "nasceu um perfil do molde"
    assert _o_computador() == f"molde:{MOLDE}"
    assert _md5_do_jogo() == antes
    assert a13._estado()["edicoes"], "a edição saiu da tela"
    assert not any(c.args and c.args[0] == a06.REPOR_O_POINT_AND_CLICK
                   for c in ponte.resultado.call_args_list)


def test_o_novo_perfil_nasce_so_do_novo_e_o_segundo_guardar_nao_cria_copia() -> None:
    """D-2811-O-GUARDAR-DO-MOLDE-ESCOLHIDO-LEVA-A-ESCOLHA-AO-PERFIL-NOVO, no que ficou: fora do
    jogo, «+ Novo perfil…» e Guardar criam o perfil; reaberto, o Guardar o edita sem cópia."""
    _o_jogo()
    _no_computador(f"molde:{MOLDE}")
    ctx, ponte = _ctx(FORA), _a_ponte()
    a13.mapa_perfil(ctx, {"valor": a13.NOVO}, ponte)
    a13.mapa_nome(ctx, {"valor": "Meu clique"}, ponte)
    a13.mapa_botao(ctx, {"b": "r2"}, ponte)
    a13.mapa_escolher(ctx, {"v": f"{a13.ACAO}:BTN_LEFT"}, ponte)
    a13.mapa_guardar(ctx, {}, ponte)
    assert "Meu clique" in _nomes_dos_perfis()
    assert _o_computador() == f"molde:{MOLDE}", "o perfil novo levou a escolha sozinho"
    a13.mapa_botao(ctx, {"b": "l2"}, ponte)
    a13.mapa_escolher(ctx, {"v": f"{a13.ACAO}:BTN_RIGHT"}, ponte)
    a13.mapa_guardar(ctx, {}, ponte)
    assert [n for n in _nomes_dos_perfis() if n.startswith("Meu clique")] == ["Meu clique"]
    acoes = loader.load_profile("Meu clique").button_actions or {}
    assert acoes["r2"] == "BTN_LEFT" and acoes["l2"] == "BTN_RIGHT"


def test_fora_do_jogo_o_point_and_click_aplica_a_tabela_do_perfil_escolhido() -> None:
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon

    loader.save_profile(Profile.model_validate({
        "name": NOME_DO_NOVO, "match": {"type": "manual"},
        "button_actions": {"r2": "BTN_LEFT", "l2": "BTN_RIGHT"}}))
    _no_computador(f"perfil:{NOME_DO_NOVO}")
    eu: Any = SimpleNamespace(_arranjo_lido_no_arme=None)
    eu._vista_do_point_and_click = lambda nome: Daemon._vista_do_point_and_click(eu, nome)
    tabelas = Daemon._tabelas_do_arranjo(eu, "point_and_click", None)
    assert tabelas is not None
    assert tabelas.button_actions["r2"] == "BTN_LEFT"
    assert tabelas.button_actions["l2"] == "BTN_RIGHT"


def test_fora_do_jogo_o_editor_abre_na_escolha_do_computador() -> None:
    loader.save_profile(Profile.model_validate({
        "name": NOME_DO_NOVO, "match": {"type": "manual"}, "button_actions": {"r2": "BTN_LEFT"}}))
    _no_computador("perfil:" + NOME_DO_NOVO)
    assert a13._chave_do_point_and_click(_ctx(FORA)) == f"perfil:{NOME_DO_NOVO}"
