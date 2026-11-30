"""O gesto de qualquer aba pergunta o perfil ativo ao DONO, não ao daemon cru.

A QUEIXA, 19/09/2026: na aba Vibração, os botões Máximo, Economia e Balanceado travaram. O diário
dizia «[gesto falhou] 05-vibracao.html · forca: não há perfil ativo agora», com **FICTICIO03** no chip
«Perfil ativo» da mesma tela e o estado completo do daemon com ``active_profile: None`` (medido pelo
IPC vivo). A tira do topo lia `perfil.nome_do_ativo` (daemon + escolha em disco: FICTICIO03); a guarda
do gesto lia `ctx.state["active_profile"]` CRU (None). O daemon responde ``None`` em toda sessão por
desenho: FICTICIO03 é perfil escopado a janela de jogo e o `RESTORE-ESCOPO-01` o recusa no boot
(`daemon/state_store.PERFIL-ADIADO-POR-JANELA-01`). Não é falha do daemon: é a pergunta errada.

É a terceira metade da mesma cura (`PERFIL-MODO-01`, 06/09, ensinou `perfil.ativo()`; a ONDA D, a
tira): as guardas levantavam ANTES de chegar a qualquer uma, catorze leituras cruas em sete abas. A
regra da casa: *a cura cobre TODOS os chamadores*; foi o que faltou três vezes com esta linha.

O QUE ESTA RÉGUA PROVA (A-GUARDA-DO-GESTO-SE-PROVA-COM-O-PERFIL-ONDE-O-PRODUTO-O-LE-01, 30/11/2026):
o perfil nasce onde o produto o lê (`save_profile` em `profiles_dir()`), a escolha entra pelo
escritor único (`session.gravar_a_escolha`) e o daemon fica calado. Nenhum dublê toma o lugar do
dono nem da pasta. O gesto de cada aba que grava no perfil RODA, sem `try/except`: o arquivo traz a
escolha e o padrão do computador fica como estava. Vibração e brilho rodam com P1 no cabo e P4 no
rádio, cada um só na sua chave; a navegação guarda no perfil inteiro. A varredura é por AST e
ignora docstring.

ONDE A RÉGUA MORDE (a rodar em 30/11/2026): a leitura crua do nome no lugar do dono, em
`a05_vibracao._gravar_a_forca`, no gesto `brilho` da `a04_iluminacao` ou em
`a06_navegacao._guardar_no_perfil`, reprova o teste da aba (o nome sai vazio, o gesto grava no
padrão do computador e o arquivo do perfil não ganha a escolha); uma linha
`nome = ctx.state.get("active_profile") or ""` numa aba reprova a varredura.
"""

from __future__ import annotations

import ast
import pathlib
import sys
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
for _p in (str(RAIZ / "src"), str(RAIZ / "src" / "hefesto_dualsense4unix" / "interface")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

ABAS = [
    ("05-vibracao.html", "intensidade"),
    ("04-iluminacao.html", "brilho"),
    ("06-navegacao.html", "vel-cursor"),
]

DAEMON_CALADO: dict[str, Any] = {"active_profile": None}

PERFIL = "Régua Do Gesto"

P1 = "aa:bb:cc:00:00:01"
P4 = "aa:bb:cc:00:00:04"
CHAVE_P1 = "aabbcc000001"
CHAVE_P4 = "aabbcc000004"

COR = [40, 80, 180]


class PonteDeMentira:
    """Guarda o que foi pedido ao daemon, na ordem. NUNCA fala com o de verdade."""

    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def __getattr__(self, nome: str) -> Any:
        if nome.startswith("__"):
            raise AttributeError(nome)

        def registrar(*args: Any, **kwargs: Any) -> Any:
            self.chamadas.append((nome, args, kwargs))
            if nome == "led_set_detalhado":
                return {"aplicado_em": [kwargs.get("uniq")], "guardado_em": []}
            if nome == "resultado":
                return {"status": "ok"}
            if nome == "profile_reaplicar":
                return {"active_profile": args[0] if args else ""}
            return True

        return registrar

    def metodos(self) -> list[str]:
        return [c[0] for c in self.chamadas]


@pytest.fixture
def pac() -> Any:
    import pacotes

    return pacotes


@pytest.fixture
def perfil_no_disco() -> str:
    """Um perfil que existe onde o produto o lê, com o daemon calado sobre ele.

    É o estado da máquina do usuário: a escolha em `session.json` diz o nome, o
    `daemon.state_full` diz `None`. O arquivo nasce pelo `save_profile`, em `profiles_dir()`, e a
    escolha pelo escritor único, `session.gravar_a_escolha`.
    """
    from hefesto_dualsense4unix.profiles.loader import save_profile
    from hefesto_dualsense4unix.profiles.schema import Profile
    from hefesto_dualsense4unix.utils.session import gravar_a_escolha

    save_profile(Profile.model_validate({
        "name": PERFIL, "version": 1, "match": {"type": "any"},
        "rumble": {"policy": "balanceado"},
        "leds": {"lightbar": COR, "lightbar_brightness": 1.0},
        "mouse": {"enabled": True, "speed": 3, "scroll_speed": 1}}), origem="régua")
    gravar_a_escolha(PERFIL)
    return PERFIL


def _o_computador() -> dict[str, Any]:
    from hefesto_dualsense4unix.utils.maquina import carregar_maquina

    return carregar_maquina().computador.model_dump(mode="json")


def _no_disco() -> Any:
    from hefesto_dualsense4unix.profiles.loader import load_profile

    return load_profile(PERFIL)


def _desenhada(pac: Any, uniq: str, jogador: int, transporte: str) -> dict[str, Any]:
    return {"uniq": uniq, "index": jogador - 1, "transport": transporte, "connected": True,
            "player": jogador, "player_slot": jogador, "is_primary": jogador == 1,
            "lightbar_rgb": [0, 0, 255], "lightbar_on": True, "lightbar_source": "sysfs"}


def _ctx(pac: Any, **estado: Any) -> Any:
    """A mesa mista: P1 no cabo e P4 no rádio, com o daemon calado sobre o perfil."""
    mesa = [
        {"pref": "p1", "uniq": P1, "jogador": 1, "cor": "white", "nome": "White",
         "via": "USB", "transporte": "usb"},
        {"pref": "p4", "uniq": P4, "jogador": 4, "cor": "white", "nome": "White",
         "via": "BT", "transporte": "bt"}]
    conectados = [_desenhada(pac, P1, 1, "usb"), _desenhada(pac, P4, 4, "bt")]
    return pac.Contexto(state={**DAEMON_CALADO, **estado}, mesa=mesa,
                        conectados=conectados, estados={})


@pytest.mark.parametrize(("desenho", "gesto"), ABAS)
def test_cada_par_da_regua_esta_no_registro_de_gesto(
        pac: Any, desenho: str, gesto: str) -> None:
    """A régua não nomeia um gesto que a aba não tem."""
    from pacotes import a04_iluminacao, a05_vibracao, a06_navegacao  # noqa: F401

    assert pac.gesto_da_pagina(desenho, gesto) is not None, (
        f"{desenho}:{gesto} não está no registro de `@gesto`")


def test_o_dono_responde_o_que_o_daemon_calou(perfil_no_disco: str) -> None:
    """O piso: com o daemon calado, quem responde é a escolha em disco, e o loader a lê."""
    import pacotes.perfil as _perfil

    assert _perfil.nome_do_ativo(DAEMON_CALADO) == PERFIL
    assert _perfil.ativo(DAEMON_CALADO["active_profile"]).get("name") == PERFIL
    assert _no_disco().name == PERFIL


def test_a_vibracao_guarda_a_forca_de_cada_controle_no_perfil_do_disco(
        pac: Any, perfil_no_disco: str) -> None:
    """P1 no cabo e P4 no rádio: a força de cada um vai à chave dele, no arquivo do perfil.

    Sem exceção engolida: o gesto roda inteiro. Com a leitura crua o nome sai vazio e a força
    iria ao padrão do computador; o arquivo do perfil não ganharia a chave do controle.
    """
    from pacotes import a05_vibracao  # noqa: F401

    gesto = pac.gesto_da_pagina("05-vibracao.html", "intensidade")
    computador = _o_computador()
    ponte = PonteDeMentira()
    ctx = _ctx(pac, rumble_policy="balanceado")

    gesto(ctx, {"uniq": P1, "valor": "30"}, ponte)
    assert sorted(_no_disco().controllers or {}) == [CHAVE_P1]

    gesto(ctx, {"uniq": P4, "valor": "120"}, ponte)
    controles = _no_disco().controllers or {}
    assert sorted(controles) == [CHAVE_P1, CHAVE_P4]
    assert controles[CHAVE_P1].rumble.policy == "custom"
    assert controles[CHAVE_P1].rumble.custom_mult == pytest.approx(0.3)
    assert controles[CHAVE_P4].rumble.policy == "custom"
    assert controles[CHAVE_P4].rumble.custom_mult == pytest.approx(1.2)
    assert _no_disco().rumble.policy == "balanceado"
    assert _o_computador() == computador
    assert ponte.metodos().count("profile_reaplicar") == 2
    assert all(c[1] == (PERFIL,) for c in ponte.chamadas if c[0] == "profile_reaplicar")


def test_o_brilho_guarda_o_de_cada_controle_no_perfil_do_disco(
        pac: Any, perfil_no_disco: str) -> None:
    """P1 no cabo e P4 no rádio: o brilho de cada trilho vai à chave dele, no arquivo do perfil."""
    from pacotes import a04_iluminacao  # noqa: F401

    gesto = pac.gesto_da_pagina("04-iluminacao.html", "brilho")
    computador = _o_computador()
    ponte = PonteDeMentira()
    ctx = _ctx(pac)

    gesto(ctx, {"uniq": P1, "valor": "70", "tipo": "input", "evento": "change"}, ponte)
    assert sorted(_no_disco().controllers or {}) == [CHAVE_P1]

    gesto(ctx, {"uniq": P4, "valor": "25", "tipo": "input", "evento": "change"}, ponte)
    controles = _no_disco().controllers or {}
    assert sorted(controles) == [CHAVE_P1, CHAVE_P4]
    assert controles[CHAVE_P1].leds.lightbar_brightness == pytest.approx(0.7)
    assert controles[CHAVE_P4].leds.lightbar_brightness == pytest.approx(0.25)
    assert _no_disco().leds.lightbar_brightness == pytest.approx(1.0)
    assert _o_computador() == computador
    assert ponte.metodos().count("led_set_detalhado") == 2


def test_a_velocidade_do_cursor_vai_ao_perfil_do_disco(
        pac: Any, perfil_no_disco: str) -> None:
    """A navegação guarda no perfil inteiro, sem chave de controle, com a mesa mista presente."""
    from pacotes import a06_navegacao  # noqa: F401

    gesto = pac.gesto_da_pagina("06-navegacao.html", "vel-cursor")
    computador = _o_computador()
    ponte = PonteDeMentira()
    ctx = _ctx(pac, mouse_emulation={"enabled": True, "speed": 3, "scroll_speed": 1},
               keyboard_emulation={"enabled": True})

    assert gesto(ctx, {"valor": "9"}, ponte) is None
    mouse = _no_disco().mouse
    assert mouse is not None
    assert (mouse.speed, mouse.scroll_speed, mouse.enabled) == (9, 1, True)
    assert not (_no_disco().controllers or {})
    assert _o_computador() == computador
    assert "profile_switch" not in ponte.metodos()


FUNCOES_DO_PERFIL = frozenset({"ativo", "ativo_que_vale", "nome_do_ativo"})
MODULOS_DO_PERFIL = frozenset({"perfil", "_perfil"})
FUNCOES_QUE_PERGUNTAM = frozenset({"_o_point_and_click_de_hoje", "_moldes_a_vista"})


def _e_leitura_do_estado(no: ast.AST) -> bool:
    """`<qualquer>.get("active_profile"...)` ou `<qualquer>["active_profile"]` lido."""
    if isinstance(no, ast.Call):
        return (isinstance(no.func, ast.Attribute) and no.func.attr == "get"
                and bool(no.args) and isinstance(no.args[0], ast.Constant)
                and no.args[0].value == "active_profile")
    if isinstance(no, ast.Subscript):
        return (isinstance(no.slice, ast.Constant) and no.slice.value == "active_profile"
                and not isinstance(no.ctx, ast.Store))
    return False


def _pergunta_ao_dono(func: ast.expr) -> bool:
    if isinstance(func, ast.Name):
        return func.id in FUNCOES_QUE_PERGUNTAM
    if isinstance(func, ast.Attribute):
        if func.attr in FUNCOES_QUE_PERGUNTAM:
            return True
        return (func.attr in FUNCOES_DO_PERFIL and isinstance(func.value, ast.Name)
                and func.value.id in MODULOS_DO_PERFIL)
    return False


def _varrer(fonte: str) -> tuple[list[int], int]:
    """As linhas com a leitura CRUA do `active_profile` e quantas vão direto ao dono.

    Lê a árvore do código, então docstring e comentário nunca contam. A leitura que é o argumento
    direto de quem pergunta ao dono (`perfil.ativo`, `perfil.ativo_que_vale`,
    `perfil.nome_do_ativo`, `_o_point_and_click_de_hoje`, `_moldes_a_vista`) é legítima: o dono
    resolve o daemon calado pela escolha em disco.
    """
    arvore = ast.parse(fonte)
    pais = {filho: pai for pai in ast.walk(arvore) for filho in ast.iter_child_nodes(pai)}
    cruas: list[int] = []
    ao_dono = 0
    for no in ast.walk(arvore):
        if not _e_leitura_do_estado(no):
            continue
        pai = pais.get(no)
        if isinstance(pai, ast.Call) and no in pai.args and _pergunta_ao_dono(pai.func):
            ao_dono += 1
        else:
            cruas.append(getattr(no, "lineno", 0))
    return sorted(cruas), ao_dono


@pytest.mark.parametrize(("fonte", "cruas", "ao_dono"), [
    ('nome = ctx.state.get("active_profile") or ""\n', [1], 0),
    ('nome = str(ctx.state.get("active_profile") or "").strip()\n', [1], 0),
    ('nome = ctx.state["active_profile"]\n', [1], 0),
    ('nome = estado.get("active_profile", "")\n', [1], 0),
    ('p = perfil.ativo(ctx.state.get("active_profile"))\n', [], 1),
    ('p = _perfil.ativo_que_vale(st.get("active_profile"))\n', [], 1),
    ('n = perfil.nome_do_ativo(ctx.state)\n', [], 0),
    ('e = _o_point_and_click_de_hoje(ctx.state.get("active_profile"))\n', [], 1),
    ('e = a06._o_point_and_click_de_hoje(ctx.state.get("active_profile"))\n', [], 1),
    ('p = outro.ativo(ctx.state.get("active_profile"))\n', [1], 0),
    ('p = perfil.ativo(1, ctx.state.get("active_profile"))\n', [], 1),
    ('ctx.state["active_profile"] = "x"\n', [], 0),
    ('"""\nnome = ctx.state.get("active_profile") or ""\n"""\n', [], 0),
    ('# nome = ctx.state.get("active_profile") or ""\n', [], 0),
])
def test_a_varredura_distingue_a_leitura_crua_da_que_vai_ao_dono(
        fonte: str, cruas: list[int], ao_dono: int) -> None:
    """A mordida da varredura: a linha crua reprova, a que pergunta ao dono e a docstring não."""
    assert _varrer(fonte) == (cruas, ao_dono)


def test_nenhuma_guarda_de_gesto_le_o_cru() -> None:
    """A varredura que impede a volta por um caminho novo, em toda aba que grava no perfil.

    Olha os pacotes das abas (`aNN_*.py`): o `atualizacoes.py` é a faixa de atualização do
    sistema e não é aba nem guarda de gesto.
    """
    pasta = RAIZ / "src" / "hefesto_dualsense4unix" / "interface" / "pacotes"
    abas = sorted(pasta.glob("a[0-9][0-9]_*.py"))
    assert len(abas) >= 10, f"a varredura achou {len(abas)} pacotes de aba"
    presos: list[str] = []
    ao_dono = 0
    for arquivo in abas:
        cruas, perguntadas = _varrer(arquivo.read_text(encoding="utf-8"))
        presos += [f"{arquivo.name}:{n}" for n in cruas]
        ao_dono += perguntadas
    assert ao_dono >= 6, f"só {ao_dono} leituras legítimas à vista: a varredura cegou"
    assert not presos, (
        "guarda de gesto lendo o `active_profile` CRU do daemon — a guarda vai "
        "recusar o clique com um perfil valendo no disco. Use "
        "`perfil.nome_do_ativo(ctx.state)`: " + ", ".join(presos))
