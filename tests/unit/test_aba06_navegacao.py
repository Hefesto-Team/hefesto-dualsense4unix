from __future__ import annotations

import pathlib
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

from hefesto_dualsense4unix.app.actions.mouse_actions import (
    BLOQUEIO_DO_MOUSE_EM_PORTUGUES,
    frase_da_recusa_do_mouse,
)
from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.integrations.uinput_mouse import (
    DEFAULT_MOUSE_SPEED,
    MOUSE_SPEED_MAX,
    MOUSE_SPEED_MIN,
    SCROLL_SPEED_MIN,
)

TRANSPORTES = ("usb", "bt")
JOGADORES = (1, 2, 3, 4)
MODOS = (modos.NO_SERVICO_DUALSENSE, modos.NO_SERVICO_XBOX, modos.NO_SERVICO_NAVEGACAO)


class _Ponte:
    def __init__(self, corpo: dict | None = None, muda: bool = False) -> None:
        self.corpo = corpo if corpo is not None else {"status": "ok"}
        self.muda = muda
        self.chamadas: list[tuple[str, dict]] = []

    def resultado(self, metodo: str, **params: object) -> dict:
        self.chamadas.append((metodo, dict(params)))
        if self.muda:
            raise RuntimeError(f"o daemon não respondeu a {metodo}")
        return dict(self.corpo)


def _ctx(transporte: str = "usb", jogador: int = 1, modo: str = modos.NO_SERVICO_DUALSENSE,
         **mouse: object):
    from pacotes import Contexto

    uniq = f"aa:bb:cc:00:00:0{jogador}"
    controle = {"uniq": uniq, "player": jogador, "connected": True, "transport": transporte,
                "battery_pct": 90, "is_primary": jogador == 1, "inputs": {}, "audio": {},
                "speaker": {}}
    mesa = [{"pref": f"p{jogador}", "jogador": jogador, "uniq": uniq, "nome": "Régua",
             "via": "USB" if transporte == "usb" else "Bluetooth", "cor": "cosmic-red",
             "mascara": "DualSense"}]
    emulacao = ({"enabled": False} if modo == modos.NO_SERVICO_NAVEGACAO
                else {"enabled": True, "flavor": modo})
    estado: dict = {"active_profile": "regua", "controllers": [controle], "mode": "desktop",
                    "gamepad_emulation": emulacao}
    if mouse:
        estado["mouse_emulation"] = dict(mouse)
    return Contexto(state=estado, mesa=mesa, conectados=[controle])


@pytest.fixture
def mod():
    from pacotes import a06_navegacao

    return a06_navegacao


@pytest.mark.parametrize("transporte", TRANSPORTES)
@pytest.mark.parametrize("jogador", JOGADORES)
@pytest.mark.parametrize("bloqueio", sorted(BLOQUEIO_DO_MOUSE_EM_PORTUGUES))
def test_a_velocidade_recusada_diz_por_que(mod, bloqueio: str, jogador: int, transporte: str) -> None:
    ponte = _Ponte({"status": "failed", "bloqueio": bloqueio})
    with pytest.raises(RuntimeError) as caiu:
        mod.vel_cursor(_ctx(transporte, jogador, speed=6), {"gesto": "vel-cursor", "valor": "7"}, ponte)
    assert str(caiu.value) == frase_da_recusa_do_mouse({"bloqueio": bloqueio})


def test_a_recusa_sem_motivo_nao_vira_queda_de_linha(mod) -> None:
    ponte = _Ponte({"status": "failed"})
    with pytest.raises(RuntimeError) as caiu:
        mod.vel_cursor(_ctx(speed=6), {"gesto": "vel-cursor", "valor": "7"}, ponte)
    assert str(caiu.value) == frase_da_recusa_do_mouse({})


def test_sem_resposta_continua_sendo_sem_resposta(mod) -> None:
    with pytest.raises(RuntimeError, match="não respondeu"):
        mod.vel_cursor(_ctx(speed=6), {"gesto": "vel-cursor", "valor": "7"}, _Ponte(muda=True))


@pytest.mark.parametrize("transporte", TRANSPORTES)
@pytest.mark.parametrize("jogador", JOGADORES)
@pytest.mark.parametrize("modo", MODOS)
def test_o_ok_manda_a_velocidade_pedida_sem_reclamar(mod, modo: str, jogador: int, transporte: str) -> None:
    ponte = _Ponte({"status": "ok", "enabled": True})
    mod.vel_cursor(_ctx(transporte, jogador, modo, speed=6), {"gesto": "vel-cursor", "valor": "7"}, ponte)
    assert ponte.chamadas == [("mouse.emulation.set", {"speed": 7, "origin": "manual"})]


def test_o_teclado_recusado_diz_o_estado_que_o_daemon_devolveu(mod) -> None:
    ponte = _Ponte({"status": "failed", "enabled": False,
                    "keyboard_emulation": {"enabled": True, "bloqueio": "modo_jogo"}})
    with pytest.raises(RuntimeError) as caiu:
        mod.teclado(_ctx(), {"valor": mod.TECLADO_DESATIVADO}, ponte)
    assert "modo jogo" in str(caiu.value)


def test_o_teclado_recusado_sem_bloco_nao_culpa_o_hefesto_de_estar_morto(mod) -> None:
    ponte = _Ponte({"status": "failed"})
    with pytest.raises(RuntimeError) as caiu:
        mod.teclado(_ctx(), {"valor": mod.TECLADO_DESATIVADO}, ponte)
    assert "pode estar desligado" not in str(caiu.value)
    assert "não disse por quê" in str(caiu.value)


def test_a_barra_sem_numero_reprova_e_nao_manda_nada(mod) -> None:
    ponte = _Ponte()
    with pytest.raises(RuntimeError, match="ficou como estava"):
        mod.vel_cursor(_ctx(speed=6), {"gesto": "vel-cursor"}, ponte)
    with pytest.raises(RuntimeError, match="Arraste o cursor da barra"):
        mod.vel_cursor(_ctx(speed=6), {"gesto": "vel-cursor"}, ponte)
    assert ponte.chamadas == []


def test_dois_arrastes_mandam_os_dois_numeros(mod) -> None:
    ctx, ponte = _ctx(speed=DEFAULT_MOUSE_SPEED), _Ponte()
    for numero in (9, 4, 11):
        mod.vel_cursor(ctx, {"gesto": "vel-cursor", "valor": str(numero)}, ponte)
    assert [p["speed"] for _m, p in ponte.chamadas] == [9, 4, 11]


def test_a_barra_manda_o_numero_dela_e_nao_o_do_tique(mod) -> None:
    ponte = _Ponte()
    mod.vel_cursor(_ctx(speed=3), {"gesto": "vel-cursor", "valor": "10"}, ponte)
    assert ponte.chamadas[0][1]["speed"] == 10


def test_a_barra_apara_o_cursor_na_faixa_do_produto(mod) -> None:
    ponte = _Ponte()
    mod.vel_cursor(_ctx(), {"gesto": "vel-cursor", "valor": str(MOUSE_SPEED_MAX + 5)}, ponte)
    mod.vel_cursor(_ctx(), {"gesto": "vel-cursor", "valor": str(MOUSE_SPEED_MIN - 5)}, ponte)
    assert [p["speed"] for _m, p in ponte.chamadas] == [MOUSE_SPEED_MAX, MOUSE_SPEED_MIN]


def test_a_rolagem_apara_na_faixa_do_produto(mod) -> None:
    ponte = _Ponte()
    mod.vel_rolagem(_ctx(), {"gesto": "vel-rolagem", "valor": str(SCROLL_SPEED_MIN - 3)}, ponte)
    assert ponte.chamadas[0][1]["scroll_speed"] == SCROLL_SPEED_MIN


def test_o_clique_do_touchpad_mostra_so_o_ponto_da_sua_posicao() -> None:
    import re

    from hefesto_dualsense4unix.interface import onde
    from hefesto_dualsense4unix.interface.desenho_da_experimental import sprite_dos_botoes
    from hefesto_dualsense4unix.utils.repo_files import encontrar_glifo

    arquivo = encontrar_glifo("touchpad.svg")
    assert arquivo is not None
    xs = sorted(float(x) for x in re.findall(r'<circle[^>]*\scx="([\d.]+)"', arquivo.read_text(encoding="utf-8")))
    assert len(xs) == 3, "o touchpad.svg não tem mais os três pontos dos cliques"
    motores = ("touchpad_left_press", "touchpad_middle_press", "touchpad_right_press")
    no_mapa = ("tp_esq", "tp_meio", "tp_dir")
    for i, x in enumerate(xs):
        for pagina, ancora, depois in (("06-navegacao.html", f'data-gesto="linha-de-botao" data-linha="{motores[i]}"', False),
                                       ("mapa-do-controle.html", f'data-b="{no_mapa[i]}"', True)):
            doc = onde.pagina(pagina, publicado=True).read_text(encoding="utf-8")
            em = doc.find(ancora)
            assert em > 0, f"{pagina} perdeu a linha {ancora}"
            comeco = doc.find("<svg", em) if depois else doc.rfind("<svg", 0, em)
            svg = doc[comeco:doc.find("</svg>", comeco)]
            pontos = [float(c) for c in re.findall(r'<circle[^>]*\scx="([\d.]+)"', svg)]
            assert pontos == [x], f"{pagina}: {ancora} mostra os pontos {pontos}, e só o {x} é dele"
        sprite = sprite_dos_botoes()
        simbolo = sprite.split(f'id="bt-{motores[i]}"', 1)[1].split("</symbol>", 1)[0]
        pontos = [float(c) for c in re.findall(r'<circle[^>]*\scx="([\d.]+)"', simbolo)]
        assert pontos == [x] and "<rect" not in simbolo, (
            f"a Experimental desenha {motores[i]} com os pontos {pontos}, e só o {x} é dele")


PECAS_DO_EDGE = {"traseira_esquerda": "troca:cross", "fn_esquerdo": "troca:circle",
                 "traseira_direita": "acao:KEY_SPACE", "fn_direito": "acao:BTN_LEFT"}


@pytest.fixture
def mapa():
    from pacotes import a13_mapa_do_controle as a13

    a13._largar()
    yield a13
    a13._largar()


def _mesa_com_um_edge(dono: int, escolhido: int, apertados: tuple[str, ...] = ()):
    from pacotes import Contexto

    vias = ("usb", "bt", "bt", "usb")
    controles = [{"uniq": f"aa:bb:cc:00:00:0{n}", "player": n, "connected": True,
                  "transport": vias[n - 1], "is_primary": n == 1, "edge": n == dono,
                  "inputs": {"buttons": list(apertados)}, "audio": {}, "speaker": {}}
                 for n in JOGADORES]
    mesa = [{"pref": f"p{n}", "jogador": n, "uniq": c["uniq"], "nome": "Régua",
             "via": "USB" if vias[n - 1] == "usb" else "BT", "cor": "white",
             "mascara": "DualSense", "alvo": n == escolhido}
            for n, c in zip(JOGADORES, controles, strict=True)]
    return Contexto(state={"active_profile": "Jogo", "controllers": controles}, mesa=mesa,
                    conectados=controles)


def _escolher_o_controle(a13, monkeypatch, ctx, n: int) -> None:
    monkeypatch.setattr(a13, "_escolhidos", lambda c: (f"p{n}", [c.mesa[n - 1]]))


@pytest.mark.parametrize("dono", JOGADORES)
def test_as_pecas_do_edge_entram_e_saem_com_o_controle_escolhido(mapa, monkeypatch, dono: int) -> None:
    for escolhido in (*JOGADORES, dono):
        ctx = _mesa_com_um_edge(dono, escolhido, ("fn_direito",) if escolhido == dono else ())
        _escolher_o_controle(mapa, monkeypatch, ctx, escolhido)
        linhas = mapa.pacote(ctx)["mesa"]
        assert linhas["mapa-edge"] == ("sim" if escolhido == dono else ""), (dono, escolhido)
        assert [linhas[f"val-{b}"] for b in PECAS_DO_EDGE] == [mapa.SEM_MUDANCA] * 4
        assert "pisca" in linhas["estado-fn_direito"].split() or escolhido != dono
        assert "pisca" not in linhas["estado-fn_esquerdo"].split()
    monkeypatch.setattr(mapa, "_e_o_jogo", lambda *_a: True)
    linhas = mapa.pacote(ctx)["mesa"]
    assert all("muda" in linhas[f"estado-{b}"].split() for b in PECAS_DO_EDGE), (
        "no computador a peça do Edge perdeu o contorno das outras linhas")


def test_as_linhas_do_edge_fecham_as_colunas_e_nascem_escondidas(mapa) -> None:
    import re

    from hefesto_dualsense4unix.core.evdev_reader import BOTOES_DO_EDGE
    from hefesto_dualsense4unix.core.nomes_dos_botoes import PECAS_DO_EDGE as NOMES
    from hefesto_dualsense4unix.core.remapeamento_de_botao import REMAPEAVEIS
    from hefesto_dualsense4unix.interface import onde

    assert set(NOMES) == set(BOTOES_DO_EDGE.values()) == set(PECAS_DO_EDGE)
    assert set(NOMES).isdisjoint(REMAPEAVEIS)
    doc = onde.pagina("mapa-do-controle.html", publicado=True).read_text(encoding="utf-8")
    ordem = re.findall(r'<button class="b2 [^"]*" data-b="(\w+)"', doc)
    assert ordem[ordem.index("create"):][:3] == ["create", "traseira_esquerda", "fn_esquerdo"]
    assert ordem[ordem.index("options"):][:3] == ["options", "traseira_direita", "fn_direito"]
    do_edge = re.findall(r'<button class="b2 [^"]* do-edge" data-b="(\w+)".*?</button>', doc, re.S)
    assert set(do_edge) == set(PECAS_DO_EDGE)
    assert '.mc-mapa:not([data-edge="sim"]) .do-edge{display:none}' in doc
    assert 'data-hef-atributo="data-edge" data-edge=""' in doc
    assert "attributeFilter: ['data-edge']" in doc, "a janela da escolha fica aberta sem a linha"


def test_guardar_padrao_e_cancelar_valem_para_as_pecas_do_edge(mapa, monkeypatch) -> None:
    from unittest.mock import MagicMock

    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles.schema import Profile

    loader.save_profile(Profile.model_validate({"name": "Jogo", "match": {"type": "manual"}}))
    ctx, ponte = _mesa_com_um_edge(2, 2), MagicMock()
    ponte.resultado.return_value = {"status": "ok"}

    def abrir(tela, n: int) -> None:
        mapa._largar()
        _escolher_o_controle(mapa, monkeypatch, tela, n)
        mapa.pacote(tela)

    def escolher() -> None:
        for b, v in PECAS_DO_EDGE.items():
            mapa.mapa_botao(ctx, {"b": b}, ponte)
            mapa.mapa_escolher(ctx, {"v": v}, ponte)

    def a_vista() -> list[str]:
        return [mapa.pacote(ctx)["mesa"][f"val-{b}"] for b in PECAS_DO_EDGE]

    abrir(ctx, 2)
    escolher()
    assert mapa.SEM_MUDANCA not in a_vista()
    mapa.mapa_cancelar(ctx, {}, ponte)
    abrir(ctx, 2)
    assert a_vista() == [mapa.SEM_MUDANCA] * 4
    escolher()
    mapa.mapa_guardar(ctx, {}, ponte)
    guardado = loader.load_profile("Jogo")
    trocas = {**(guardado.remapeamento or {}), **(guardado.button_actions or {})}
    for secao in (guardado.controllers or {}).values():
        trocas |= {**(getattr(secao, "remapeamento", None) or {})}
    assert trocas == {b: v.split(":")[1] for b, v in PECAS_DO_EDGE.items()}

    sem = _mesa_com_um_edge(2, 1)
    abrir(sem, 1)
    mapa.mapa_padrao(sem, {}, ponte)
    with pytest.raises(RuntimeError, match="não havia o que guardar"):
        mapa.mapa_guardar(sem, {}, ponte)
    assert loader.load_profile("Jogo").button_actions == guardado.button_actions

    abrir(ctx, 2)
    mapa.mapa_padrao(ctx, {}, ponte)
    mapa.mapa_guardar(ctx, {}, ponte)
    assert not loader.load_profile("Jogo").button_actions
    assert a_vista() == [mapa.SEM_MUDANCA] * 4


def test_a_saida_do_edge_larga_a_escolha_e_a_gravacao_da_peca(mapa, monkeypatch) -> None:
    from unittest.mock import MagicMock

    solto: list[str] = []
    monkeypatch.setattr(mapa.fios, "soltar", lambda nome, _f: solto.append(nome))
    ctx, ponte = _mesa_com_um_edge(2, 2), MagicMock()
    ponte.resultado.return_value = {"status": "ok", "gravando": True, "passos": []}
    _escolher_o_controle(mapa, monkeypatch, ctx, 2)
    mapa.pacote(ctx)
    mapa.mapa_botao(ctx, {"b": "fn_esquerdo"}, ponte)
    mapa.mapa_sequencia_gravar(ctx, {}, ponte)
    estado = mapa._estado()
    assert (estado["botao"], estado["gravando"]) == ("fn_esquerdo", "fn_esquerdo")
    ctx.conectados[1]["edge"] = False
    mapa.pacote(ctx)
    assert (estado["botao"], estado["gravando"]) == (None, None)
    assert "fn_esquerdo" not in {**estado["edicoes"], **estado["seq"]}
    assert solto == ["a13-parar-de-ouvir"], "o serviço seguiu gravando por uma linha que saiu"


def test_a_peca_do_edge_dispara_a_sequencia_e_nunca_e_destino() -> None:
    from types import SimpleNamespace

    from hefesto_dualsense4unix.core import ativacao_de_botao as ab
    from hefesto_dualsense4unix.core import remapeamento_de_botao as remap
    from hefesto_dualsense4unix.profiles.schema import ProfileAtivacaoConfig

    for peca in PECAS_DO_EDGE:
        store = SimpleNamespace()
        ab.definir_ativo(store, ab.montar(ProfileAtivacaoConfig.model_validate(
            {"sequencia": {peca: {"passos": [{"botao": "cross", "ms": 0}]}}})))
        saida = ab.traduzir(store, "aabbcc000001", frozenset({peca}), 0, 0, 10.0)[0]
        assert "cross" in saida and peca not in saida
        with pytest.raises(remap.RemapeamentoRecusadoError):
            remap.resolver({"cross": peca})
        assert remap.resolver_da_peca({peca: peca}) == {peca: peca}, "a peça não cancela a troca"


def test_o_estado_do_servico_diz_a_peca_do_edge_na_mao_sem_colher_o_aperto(tmp_path) -> None:
    from types import SimpleNamespace

    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.daemon.state_store import StateStore

    pedidos: list[tuple[str, bool]] = []

    def ler(uniq: str, *, colher: bool = True) -> frozenset[str]:
        pedidos.append((uniq, colher))
        return frozenset({"traseira_direita"})

    uniqs = {n: f"aa:bb:cc:00:00:0{n}" for n in JOGADORES}
    servidor = IpcServer(controller=SimpleNamespace(botoes_do_edge=ler), store=StateStore(),
                         profile_manager=None, socket_path=tmp_path / "nao-abre.sock")
    servidor._coop_live_snapshots = lambda: dict.fromkeys(uniqs.values())
    servidor._inputs_from_snapshot = lambda _s: {"buttons": ["cross"], "lx": 9}
    servidor._merge_sensores = lambda *_a, **_k: None
    for dono in JOGADORES:
        pedidos.clear()
        controles = [{"uniq": u, "connected": True, "edge": n == dono} for n, u in uniqs.items()]
        servidor._enrich_controllers_per_controller(controles, None)
        assert [c["inputs"] for c in controles] == [
            {"buttons": ["cross", *(["traseira_direita"] if n == dono else [])], "lx": 9}
            for n in JOGADORES]
        assert pedidos == [(uniqs[dono], False)]


LISTAS_COM_ACAO = ("linha-de-botao", "acao-do-gesto", "teclado")


def _listas_da_navegacao() -> list[tuple[dict[str, str], list[tuple[str | None, str]]]]:
    import html
    import re

    from hefesto_dualsense4unix.interface import onde

    def dados(tag: str) -> dict[str, str]:
        return dict(re.findall(r'([\w-]+)="([^"]*)"', tag))

    doc = onde.pagina("06-navegacao.html", publicado=True).read_text(encoding="utf-8")
    return [(dados(lista), [(dados(opcao).get("value"), html.unescape(texto)) for opcao, texto
                            in re.findall(r"<option\b([^>]*)>([^<]*)</option>", miolo)])
            for lista, miolo in re.findall(r"<select\b([^>]*)>(.*?)</select>", doc, re.S)]


def test_nenhuma_opcao_da_navegacao_sai_sem_identificador(mod) -> None:
    import re

    listas = _listas_da_navegacao()
    assert {d.get("data-gesto") for d, _ops in listas} >= set(LISTAS_COM_ACAO)
    sem = [(d.get("data-gesto") or d.get("data-linha"), texto)
           for d, ops in listas for valor, texto in ops if not valor]
    assert not sem, f"{len(sem)} opções da Navegação saem sem `value`: {sem[:5]}"
    repetidos = [(d.get("data-linha") or d.get("data-gesto"), valor)
                 for d, ops in listas for valor in sorted({v for v, _t in ops if v})
                 if [v for v, _t in ops].count(valor) > 1]
    assert not repetidos, f"a mesma lista traz duas opções com o mesmo `value`: {repetidos[:5]}"
    pintadas = "".join(mod._blocos_dos_gestos().values())
    assert pintadas.count("<option") >= 12
    assert not re.findall(r"<option\b(?![^>]*\bvalue=)[^>]*>[^<]*", pintadas)


def test_a_escolha_grava_a_mesma_acao_com_a_tela_em_outra_lingua(mod, monkeypatch) -> None:
    import aba06
    from hefesto_dualsense4unix.core import acoes_de_botao as acoes
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag
    from pacotes import Contexto

    do_botao = {r: t for t, (_g, r) in acoes.ACOES.items()}
    do_gesto = {r: t for t, (_g, r) in ag.ACOES.items()}
    de_antes = {"teclado": {r: v for v, r in aba06.OPCOES_TECLADO.items()},
                "acao-do-gesto": do_gesto, "linha-de-botao": do_botao}
    gravados: list[str] = []

    class _Ouvido:
        def resultado(self, _metodo: str, **_params: object) -> dict:
            return {"status": "ok"}

        def machine_declare(self, dados: dict) -> bool:
            gravados.extend(d.get("tecla") or d["faz"] for d in dados["gestos"].values())
            return True

        def escolher_arquivo(self, *_a: object, **_k: object) -> None:
            gravados.append(ag.SCRIPT)

    def _no_perfil(_ctx, **campos: bool) -> str:
        estado = (campos["teclado_emulado"], campos["teclado_so_no_jogo"], campos["teclado_sempre"])
        gravados.extend(v for v, e in mod._ESCOLHA.items() if e == estado)
        return ""

    monkeypatch.setattr(mod, "_gravar_a_linha", lambda _c, _p, _botao, token: gravados.append(token))
    monkeypatch.setattr(mod, "_guardar_no_perfil", _no_perfil)
    monkeypatch.setattr(mod, "_avisar_se_sem_saida_de_emergencia", lambda: None)
    clicadas = 0
    for dados, opcoes in _listas_da_navegacao():
        gesto = dados.get("data-gesto")
        if gesto not in LISTAS_COM_ACAO:
            continue
        linha = dados.get("data-linha") or ""
        antes = {**do_botao, **do_gesto} if linha == "ps" else de_antes[gesto]
        for valor, texto in opcoes:
            falso = f"§{texto}§"[::-1]
            gravados.clear()
            getattr(mod, gesto.replace("-", "_"))(
                Contexto(state={}),
                {"gesto": gesto, "linha": linha, "campo": dados.get("data-campo") or "",
                 "valor": falso if valor is None else valor, "rotulo": falso}, _Ouvido())
            assert antes[texto] in gravados, (gesto, linha, texto, gravados)
            clicadas += 1
    assert clicadas == sum(len(ops) for d, ops in _listas_da_navegacao()
                           if d.get("data-gesto") in LISTAS_COM_ACAO) > 700


def test_o_perfil_gravado_antes_abre_nas_mesmas_acoes(mod) -> None:
    import json

    from hefesto_dualsense4unix.core import acoes_de_botao as acoes
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag
    from hefesto_dualsense4unix.utils import maquina as mq
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir
    from pacotes import Contexto

    profiles_dir().mkdir(parents=True, exist_ok=True)
    (profiles_dir() / "antigo.json").write_text(json.dumps({
        "name": "antigo", "match": {"type": "any"}, "teclado_emulado": True, "teclado_sempre": True,
        "button_actions": {"cross": "KEY_E", "circle": "__STEAM__", "l1": "KEY_LEFTALT+KEY_TAB",
                           "ps": "KEY_ESC"}}), encoding="utf-8")
    assert mq.gravar_maquina({"gestos": {"ps": {"faz": "nada", "tecla": "KEY_F11"}, "ps_l3": {"faz": "abrir_o_hefesto"},
                                         "ps_cima": {"faz": "perfil_anterior"}}})
    mod._A_MAQUINA = None
    pintado = mod.pacote(Contexto(state={"active_profile": "antigo", "keyboard_emulation":
                                         {"enabled": True}}))["mesa"]
    mod._A_MAQUINA = None
    esperado = {"acao-cross": "E", "acao-circle": acoes.rotulo("__STEAM__"),
                "acao-l1": "Alt + Tab", "acao-ps": "F11", "acao-square": acoes.rotulo(
                    acoes.padrao()["square"]), "faz-ps_l3": ag.rotulo("abrir_o_hefesto"),
                "faz-ps_cima": ag.rotulo("perfil_anterior"), "teclado-estado": "Sempre"}
    listas = {d.get("data-campo"): dict(ops) for d, ops in _listas_da_navegacao()}
    visto = {campo: listas[campo].get(pintado[campo]) for campo in esperado}
    assert visto == esperado


def test_a_linha_do_ps_mostra_e_grava_o_mesmo_em_todo_perfil(mod) -> None:
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles.schema import Profile
    from hefesto_dualsense4unix.utils import maquina as mq
    from pacotes import Contexto
    from pacotes import a13_mapa_do_controle as mapa

    class _Ponte:
        machine_declare = staticmethod(lambda dados: mq.gravar_maquina(dados))

    for nome, tecla in (("um", "KEY_F1"), ("dois", "KEY_F2"), ("tres", None)):
        loader.save_profile(Profile(name=nome, match={"type": "manual"}, button_actions={
            "cross": "KEY_E", **({"ps": tecla} if tecla else {})}))
    antes = {n: loader.arquivo_do_perfil(n).read_bytes() for n in ("um", "dois", "tres")}

    def pintado() -> set[str]:
        mod._A_MAQUINA = None
        return {mod.pacote(Contexto(state={"active_profile": n} if n else {}))["mesa"]["acao-ps"]
                for n in (*antes, "")}

    assert pintado() == {ag.ABRIR_O_HEFESTO}
    for onde, valor in (("um", "KEY_F11"), ("dois", ag.MODO_SEGUINTE), ("tres", "KEY_ESC"),
                        ("", ag.NADA)):
        mod._a_linha_do_ps(Contexto(state={"active_profile": onde}), _Ponte(), valor)
        assert pintado() == {valor}, onde
        assert mapa._o_ps() == ((mapa.ACAO, valor) if valor.startswith("KEY_") else None)
    assert {n: loader.arquivo_do_perfil(n).read_bytes() for n in antes} == antes


def test_a_tecla_do_ps_fora_da_lista_ganha_a_propria_opcao(mod) -> None:
    from hefesto_dualsense4unix.utils import maquina as mq
    from pacotes import Contexto

    def bloco() -> str | None:
        mod._A_MAQUINA = None
        return mod.pacote(Contexto(state={}))["blocos"].get('[data-bloco="atalho-ps"]')

    assert bloco() is None
    assert mq.gravar_maquina({"gestos": {"ps": {"faz": "nada", "tecla": "KEY_LEFTALT+KEY_F4"}}})
    assert 'value="KEY_LEFTALT+KEY_F4"' in str(bloco())


O_PS_FALA = r"""(function(){
  const s = q => document.querySelector(q);
  window.__pedidos = window.__pedidos || [];
  if (!window.__ouvindo) {
    window.__ouvindo = true;
    document.addEventListener('change', e => window.__pedidos.push([e.target.dataset.gesto, e.target.dataset.linha, e.target.value]));
  }
  const tecla = k => document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: k, bubbles: true, cancelable: true}));
  FAZ
  const secoes = [...document.querySelectorAll('.l2 .sec')];
  return JSON.stringify({campo: s('#ps2').innerText.replace(/\s+/g, ' ').trim(),
    aberto: s('#ps2').getAttribute('aria-expanded'), dica: s('#ps2').dataset.dica || '',
    abertas: secoes.filter(x => x.querySelector('.rol').getClientRects().length).map(x => x.firstChild.innerText.replace(/\s+/g, ' ').trim()),
    desligados: [...document.querySelectorAll('.l2 .cab[aria-disabled="true"]')].map(c => c.id),
    segurar: secoes.length ? [...secoes[1].querySelectorAll('.op')].map(b => b.value) : [],
    script: secoes.length ? secoes[1].querySelector('.op[value="script"]').textContent : '',
    foco: document.activeElement.id || document.activeElement.value || '',
    apaga: ['ps', 'cross'].map(l => getComputedStyle([...s('tr[data-linha="' + l + '"]').querySelectorAll('td > *')].pop()).opacity),
    rola: document.scrollingElement.scrollHeight - innerHeight, pedidos: window.__pedidos});
})()"""


@pytest.mark.parametrize("vista", [(1212, 809), (606, 404)])
def test_a_lista_do_ps_tem_tocar_e_segurar_e_abrir_uma_fecha_a_outra(vista: tuple[int, int]) -> None:
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag
    from hefesto_dualsense4unix.interface import hefesto_vivo, onde
    from tests.unit.apoio_a_conexoes_cabe_na_tela import _no_webkit

    segurar = "document.querySelectorAll('.l2 .cab')[1].click();"
    passos = [O_PS_FALA.replace("FAZ", faz) for faz in (
        "", "s('#ps2').click();", segurar,
        "s('.l2 .sec.ab .op[value=\"suspender_mouse_e_teclado\"]').click();",
        "s('select[data-linha=\"ps_segurado\"] [value=\"script\"]').textContent = 'luz.sh'; s('#ps2').dispatchEvent(new Event('change', {bubbles: true}));",
        "tecla('Escape');", "tecla('ArrowDown');", "tecla('Home');", "tecla('End'); tecla('a');",
        "tecla('Escape'); s('.nav2').dataset.quem = 'nenhum';", "")]
    ler = hefesto_vivo.NAV_INSTALAR + hefesto_vivo.NAV_LER
    lidos = _no_webkit(onde.PUBLICADO / "06-navegacao.html", vista, [*passos[:3], ler, *passos[3:]])
    fechado, tocar, segurado, controle, escolhido, nome, esc, teclado, inicio, letra, _sai, sem_uso = lidos
    porque = "D-3012-O-PS-SEGURADO-E-GESTO-DA-TABELA-E-NASCE-EM-ABRIR-O-HEFESTO"
    assert fechado["campo"] == "Abrir o Hefesto Segurar Abrir o Hefesto" and fechado["abertas"] == [], porque
    assert [tocar["abertas"], segurado["abertas"]] == [["Tocar Abrir o Hefesto ▾"], ["Segurar Abrir o Hefesto ▾"]]
    so_o_aberto = "D-0101-O-CABECALHO-DA-SECAO-ABERTA-DA-LISTA-DO-PS-SE-DIZ-DESLIGADO"
    assert [tocar["desligados"], segurado["desligados"]] == [["ps2-tocar"], ["ps2-segurar"]], so_o_aberto
    assert segurado["segurar"] == list(ag.ACOES), "Segurar traz as ações dos outros gestos"
    assert [controle["popup"], len(controle["caixas"])] == [True, 2 + len(ag.ACOES)], "o controle sai da lista"
    assert escolhido["pedidos"] == [["acao-do-gesto", ag.GESTO_DE_SEGURAR, ag.SUSPENDER]]
    assert escolhido["campo"] == "Abrir o Hefesto Segurar Suspender mouse e teclado"
    assert [escolhido["script"][:8], nome["script"]] == ["Escolher", "luz.sh"]
    assert [esc["aberto"], esc["foco"], teclado["aberto"]] == ["false", "ps2", "true"]
    assert [inicio["foco"], letra["foco"][:6]] == ["ps2-tocar", "abrir_"]
    assert ("Suspender mouse e teclado" in escolhido["dica"]) is (vista[0] < 1000), "o texto cortado sumiu"
    assert sem_uso["apaga"] == ["1", "0.35"], "o quadro sem Uso geral apagou a linha do PS"
    assert max(x["rola"] for x in lidos if "rola" in x) <= max(0, fechado["rola"])
