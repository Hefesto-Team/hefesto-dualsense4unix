"""O editor do Point and click guarda no que o jogo usa.

O botão sem função chega ao seletor com o travessão no `.b2-atual` (o piloto escreve `—` onde o
Python manda vazio): o seletor o trata como vazio e, no editor de troca, abre na aba Controle (fora
dele, no Mouse). O «Guardar» sobre o molde que o «Perfil jogo - navegação» escolheu grava o perfil
novo E passa a escolha para `perfil:<nome>` no lugar de onde a escolha veio (o perfil ativo, se a
escolha mora nele; senão o computador); o editor reaberto edita esse perfil e o segundo «Guardar»
não cria cópia. O jogo no arranjo Point and click aplica a tabela do perfil escolhido.

D-2811-O-GUARDAR-DO-MOLDE-ESCOLHIDO-LEVA-A-ESCOLHA-AO-PERFIL-NOVO (por delegação, a validar), sobre
a D-2010-O-POINT-AND-CLICK-APLICA-O-PERFIL-ESCOLHIDO: o que o editor guarda é o que o jogo usa.

MORDIDAS: devolver o `—` como texto no seletor (nas duas páginas) reprova os casos da aba; tirar a
troca da escolha em `mapa_guardar` reprova os casos do Guardar, o do segundo Guardar e o da tabela
do jogo; gravar sempre no perfil ativo (sem `no_computador`) reprova o caso da escolha do
computador; ler a escolha sem o perfil ativo em `_o_point_and_click_de_hoje` do mapa reprova o
caso da escolha do perfil do jogo; gravar a escolha do computador pelo cartão do mouse (com a
seção nascendo do estado vivo) reprova o caso das velocidades do jogo.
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


def _o_jogo(point_and_click: str | None = None) -> None:
    """O perfil do jogo no lar de mentira, com ou sem a escolha do Point and click dentro dele."""
    corpo: dict[str, Any] = {"name": JOGO, "match": {"type": "manual"},
                             "button_actions": {"cross": "KEY_ENTER"}}
    if point_and_click:
        corpo["mouse"] = {"enabled": True, "speed": 8, "scroll_speed": 1,
                          "point_and_click": point_and_click}
    loader.save_profile(Profile.model_validate(corpo))


def _no_computador(point_and_click: str) -> None:
    assert maquina.gravar_o_computador({"global": {"mouse": {"point_and_click": point_and_click}}})
    assert _o_computador() == point_and_click, "o computador de mentira não guardou a escolha"


def _o_computador() -> str | None:
    mouse = maquina.carregar_maquina().computador.global_.mouse
    return None if mouse is None else mouse.point_and_click


def _do_jogo() -> str | None:
    mouse = loader.load_profile(JOGO).mouse
    return mouse.point_and_click if mouse else None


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


def test_guardar_o_molde_da_escolha_do_computador_leva_a_escolha_ao_computador() -> None:
    _o_jogo()
    _no_computador(f"molde:{MOLDE}")
    antes = _md5_do_jogo()
    ctx, ponte = _ctx(), _a_ponte()
    _guarda_o_molde(ctx, ponte, {"r2": "BTN_LEFT", "l2": "BTN_RIGHT"})
    assert _o_computador() == f"perfil:{NOME_DO_NOVO}"
    assert _md5_do_jogo() == antes, "a escolha do computador não vai para dentro do jogo"
    assert a06._o_point_and_click_de_hoje(JOGO) == f"perfil:{NOME_DO_NOVO}"
    acoes = loader.load_profile(NOME_DO_NOVO).button_actions or {}
    assert acoes["r2"] == "BTN_LEFT" and acoes["l2"] == "BTN_RIGHT"
    assert any(c.args and c.args[0] == a06.REPOR_O_POINT_AND_CLICK
               for c in ponte.resultado.call_args_list), "o serviço não foi avisado"


def test_a_escolha_do_padrao_vai_ao_computador_sem_as_velocidades_do_jogo() -> None:
    """Computador sem escolha (o padrão vale) e o jogo com velocidades próprias: o computador
    recebe só a escolha, e não as velocidades que o jogo ativo deixou no estado vivo."""
    loader.save_profile(Profile.model_validate({
        "name": JOGO, "match": {"type": "manual"},
        "mouse": {"enabled": True, "speed": 11, "scroll_speed": 4}}))
    antes = _md5_do_jogo()
    ctx = _ctx()
    ctx.state["mouse_emulation"] = {"enabled": True, "speed": 11, "scroll_speed": 4}
    _guarda_o_molde(ctx, _a_ponte(), {"r2": "BTN_LEFT"})
    mouse = maquina.carregar_maquina().computador.global_.mouse
    assert mouse is not None and mouse.point_and_click == f"perfil:{NOME_DO_NOVO}"
    assert (mouse.speed, mouse.scroll_speed) == (None, None), mouse
    assert _md5_do_jogo() == antes
    assert a06._o_point_and_click_de_hoje(JOGO) == f"perfil:{NOME_DO_NOVO}"


def test_guardar_o_molde_da_escolha_do_perfil_do_jogo_leva_a_escolha_ao_jogo() -> None:
    _o_jogo(f"molde:{MOLDE}")
    _no_computador("molde:mouse")
    ctx = _ctx()
    _guarda_o_molde(ctx, _a_ponte(), {"r2": "BTN_LEFT"})
    assert _do_jogo() == f"perfil:{NOME_DO_NOVO}"
    assert _o_computador() == "molde:mouse", "a escolha do computador fica como estava"
    assert a06._o_point_and_click_de_hoje(JOGO) == f"perfil:{NOME_DO_NOVO}"


def test_reabrir_o_editor_edita_o_perfil_e_o_segundo_guardar_nao_cria_copia() -> None:
    """D-2811-O-GUARDAR-DO-MOLDE-ESCOLHIDO-LEVA-A-ESCOLHA-AO-PERFIL-NOVO."""
    _o_jogo(f"molde:{MOLDE}")
    ctx, ponte = _ctx(), _a_ponte()
    _guarda_o_molde(ctx, ponte, {"r2": "BTN_LEFT"})
    a13._largar()
    assert a13._chave_do_point_and_click(ctx) == f"perfil:{NOME_DO_NOVO}", (
        "o editor reaberto tem de abrir no perfil que o jogo usa")
    a13.mapa_perfil(ctx, {"valor": a13._chave_do_point_and_click(ctx)}, ponte)
    a13.mapa_botao(ctx, {"b": "l2"}, ponte)
    a13.mapa_escolher(ctx, {"v": f"{a13.ACAO}:BTN_RIGHT"}, ponte)
    a13.mapa_guardar(ctx, {}, ponte)
    assert [n for n in _nomes_dos_perfis() if n.startswith(NOME_DO_NOVO)] == [NOME_DO_NOVO]
    acoes = loader.load_profile(NOME_DO_NOVO).button_actions or {}
    assert acoes["r2"] == "BTN_LEFT" and acoes["l2"] == "BTN_RIGHT"
    assert _do_jogo() == f"perfil:{NOME_DO_NOVO}"


def test_guardar_outro_molde_nao_mexe_na_escolha() -> None:
    _o_jogo(f"molde:{MOLDE}")
    ctx = _ctx()
    a13.mapa_perfil(ctx, {"valor": "molde:mouse"}, _a_ponte())
    a13.mapa_botao(ctx, {"b": "r2"}, _a_ponte())
    a13.mapa_escolher(ctx, {"v": f"{a13.ACAO}:BTN_LEFT"}, _a_ponte())
    a13.mapa_guardar(ctx, {}, _a_ponte())
    assert _do_jogo() == f"molde:{MOLDE}"
    assert _o_computador() is None


def test_o_jogo_no_point_and_click_aplica_a_tabela_do_perfil_que_o_editor_guardou() -> None:
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon

    _o_jogo(f"molde:{MOLDE}")
    ctx = _ctx()
    _guarda_o_molde(ctx, _a_ponte(), {"r2": "BTN_LEFT", "l2": "BTN_RIGHT"})
    eu: Any = SimpleNamespace(_arranjo_lido_no_arme=None)
    eu._vista_do_point_and_click = lambda nome: Daemon._vista_do_point_and_click(eu, nome)
    tabelas = Daemon._tabelas_do_arranjo(eu, "point_and_click", loader.load_profile(JOGO))
    assert tabelas is not None
    assert tabelas.button_actions["r2"] == "BTN_LEFT"
    assert tabelas.button_actions["l2"] == "BTN_RIGHT"
    assert tabelas.name == JOGO, "o resto segue o perfil do jogo"


def test_a_escolha_do_perfil_do_jogo_e_a_que_o_editor_abre() -> None:
    """A âncora lê a escolha com o perfil ativo, como a aba Navegação: sem ele o editor abria
    a do computador mesmo com o jogo guardando a sua."""
    _o_jogo("perfil:" + NOME_DO_NOVO)
    loader.save_profile(Profile.model_validate({
        "name": NOME_DO_NOVO, "match": {"type": "manual"}, "button_actions": {"r2": "BTN_LEFT"}}))
    _no_computador("molde:mouse")
    assert a13._chave_do_point_and_click(_ctx()) == f"perfil:{NOME_DO_NOVO}"
