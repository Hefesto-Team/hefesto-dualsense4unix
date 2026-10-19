"""A aba Perfis parou de anunciar um perfil e agir sobre outro.

TRÊS DEFEITOS DE COMPORTAMENTO, reproduzidos em 02/09/2026 com **33 perfis** no
disco (o número dela) e dublê de ponte — nada foi ao daemon.

1. **O Remover anunciava um alvo e apagava outro.** O armamento sempre foi por
   perfil (``remover`` exige ``_ARMADO[0] == nome``), mas o RÓTULO olhava só o
   relógio. A sequência inteira, medida passo a passo, está na docstring de
   ``a10_perfis._rotulo_do_remover``: **um único passo difere**, e é aquele em
   que ela clica noutra linha — o botão continua prometendo apagar o Ficticio03
   enquanto o próximo clique arma o Ficticio07.

   **FATO ERRADO, SUBSTITUÍDO — 02/09/2026.** Este parágrafo dizia *"três
   cliques num botão que nunca deixou de dizer 'Ficticio03' apagam o Ficticio07"* e
   que o segundo clique armava *"calado"*. Medido: um tique depois do segundo
   clique — 500 ms — o rótulo **já diz "Ficticio07"**, ainda sem cura nenhuma.
   E o "calado" é o que menos se sustenta: desde que o piloto ganhou
   ``_recusou_dizendo`` (``hefesto_vivo.py:919``), todo ``RuntimeError`` de
   gesto vira TARJA na tela por 30 s — o clique que arma o Ficticio07 FALA. O
   defeito do passo 4 é real e é sério; o exagero em volta dele não era.

2. **O marcador ÓRFÃO virava o alvo dos gestos e matava o realce.**
   ``resolve_boot_profile`` declara na própria docstring que *"só resolve NOMES
   — não valida se o perfil carrega"*, e o que ele devolvia ia cru para o realce
   da lista e para "Voltar à de ontem". Com o marcador em "Perfil Que Ela
   Apagou", o gesto mirava um arquivo que não existe.

   **FATO ERRADO, SUBSTITUÍDO — 02/09/2026.** Este parágrafo dizia que o nome
   órfão virava *"nome na tela"*, no chip "Perfil ativo", e havia aqui uma régua
   chamada ``test_o_marcador_orfao_nao_vira_nome_no_chip`` que provava a cura
   lendo ``fora["ativo"]``. **``ativo`` não é o chip e não tem endereço em
   página nenhuma** — o chip é ``data-campo="perfil"``, do ``topo.html``, e quem
   o pinta é ``pacotes.topo()`` com o ``active_profile`` CRU. A cura desta aba
   nunca chegou a ele, e a régua ficava verde sem tocar o que ela vê. A dívida
   tem régua própria e o ``ativo`` deixou de ser emitido — ver
   ``test_a_aba_perfis_manda_para_um_endereco_que_existe.py``.

3. **Duas comparações para a mesma pergunta, na mesma tela.** O realce da lista
   é ``p.name == ativo`` (``perfis_web._linhas_da_lista``) e as guardas dos
   gestos são ``mesmo_slug`` (R-10). Com o marcador em ``ficticio07`` e o perfil
   chamado ``Ficticio07``: nenhuma das 33 linhas se acendia **e** o Ativar recusava
   dizendo que ele já valia.

A CURA DOS TRÊS ÚLTIMOS É UMA SÓ e tem UM dono: ``a10_perfis._valendo`` resolve
o nome contra os perfis do disco (``find_by_slug``) antes de entregá-lo a
qualquer um. O que sai de lá já É o ``p.name`` de uma linha — o ``==`` não pode
mais discordar do ``mesmo_slug``.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.pacotes`, que carrega o GTK")

from hefesto_dualsense4unix.interface import onde
from hefesto_dualsense4unix.interface.pacotes import Contexto, a10_perfis
from hefesto_dualsense4unix.profiles import loader

MESA = [
    {"pref": "p1", "uniq": "aabbcc000001", "jogador": 1, "cor": "cosmic-red",
     "nome": "Cosmic Red", "via": "USB", "transporte": "usb", "alvo": True,
     "mascara": "DualSense"},
]


class PonteDeMentira:
    """Anota o que foi pedido e nunca fala com o daemon vivo."""

    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple[Any, ...]]] = []

    def profile_switch(self, nome: str) -> bool:
        self.chamadas.append(("profile_switch", (nome,)))
        return True

    def profile_reaplicar(self, nome: str, *, prender: bool = False) -> dict[str, Any]:
        self.chamadas.append(("profile_reaplicar", (nome,)))
        return {"active_profile": nome}

    def chamar(self, metodo: str, *a: Any, **kw: Any) -> Any:
        self.chamadas.append((metodo, a))
        return True

    def resultado(self, metodo: str, *a: Any, **kw: Any) -> Any:
        """O clique na linha ativa o perfil (15/10/2026): a troca chega aqui."""
        if metodo == "profile.switch":
            self.chamadas.append(("profile_switch", (kw.get("name"),)))
        return {}


@pytest.fixture(autouse=True)
def _memoria_limpa(monkeypatch: pytest.MonkeyPatch) -> None:
    """``_ESCOLHIDO`` e ``_ARMADO`` são estado de MÓDULO. O segundo decide se o"""
    monkeypatch.setattr(a10_perfis, "_ESCOLHIDO", "", raising=False)
    monkeypatch.setattr(a10_perfis, "_ARMADO", None, raising=False)
    monkeypatch.setattr(a10_perfis, "_PINTADO_PARA", "", raising=False)
    monkeypatch.setattr(a10_perfis, "_ULTIMO_TIQUE", 0.0, raising=False)


def _perfis(*nomes: str) -> list[Any]:
    from hefesto_dualsense4unix.profiles.schema import MatchAny, Profile

    return [Profile(name=n, match=MatchAny(), priority=100 - i)
            for i, n in enumerate(nomes)]


def _o_disco_tem(monkeypatch: pytest.MonkeyPatch, *nomes: str) -> list[Any]:
    """A pasta de perfis, sem escrever no disco.

    SEM ISTO A PASTA É VAZIA, e isso não é detalhe: a ``conftest.py:1262`` põe
    ``HEFESTO_DUALSENSE4UNIX_SKIP_PRESET_SEED=1`` em TODO teste, então
    ``load_all_profiles()`` devolve ``[]`` na suíte inteira. Uma régua desta aba
    que não semeie mede o ramo da lista vazia.
    """
    todos = _perfis(*nomes)
    monkeypatch.setattr(loader, "load_all_profiles", lambda *a, **k: todos)
    return todos


def _o_marcador_diz(monkeypatch: pytest.MonkeyPatch, nome: str | None) -> None:
    """O marcador em disco, pela costura que ``perfil_que_esta_valendo`` usa"""
    from hefesto_dualsense4unix.app.actions import profiles_actions

    monkeypatch.setattr(profiles_actions, "perfil_que_ela_ativou", lambda: nome)


def _ctx() -> Contexto:
    """O daemon CALADO — ``active_profile: null`` é o estado da máquina do usuário."""
    return Contexto(state={"active_profile": None}, mesa=list(MESA),
                    conectados=list(MESA), estados={})


def _aberto_no_editor(fora: dict[str, Any]) -> list[str]:
    """O perfil que o editor mostra: a linha marcada como escolhida (a aba não tem mais o Nome)."""
    html = (fora.get("blocos") or {}).get(a10_perfis.SELETOR_DA_LISTA, "")
    return [x.split('data-hef-perfil="')[1].split('"')[0]
            for x in html.splitlines() if 'aria-selected="true"' in x]


def _realcadas(fora: dict[str, Any]) -> list[str]:
    html = (fora.get("blocos") or {}).get(a10_perfis.SELETOR_DA_LISTA, "")
    return [x.split('data-hef-perfil="')[1].split('"')[0]
            for x in html.splitlines() if 'class="ativo"' in x]


def test_o_rotulo_para_de_perguntar_quando_ela_troca_de_linha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Armado o Ficticio03, ela clica no Ficticio07: o botão volta a dizer "Remover"."""
    _o_disco_tem(monkeypatch, "Ficticio03", "Ficticio07")
    _o_marcador_diz(monkeypatch, None)
    ctx, ponte = _ctx(), PonteDeMentira()

    a10_perfis.pacote(ctx)
    a10_perfis.selecionar(ctx, {"texto": "Ficticio03"}, ponte)
    with pytest.raises(RuntimeError, match="Apagar “Ficticio03”"):
        a10_perfis.remover(ctx, {}, ponte)
    assert a10_perfis.pacote(ctx)["perfis.remover"] == (
        "Remover “Ficticio03”? Clique de novo"), "a pergunta não chegou ao rótulo"

    a10_perfis.selecionar(ctx, {"texto": "Ficticio07"}, ponte)
    assert a10_perfis.pacote(ctx)["perfis.remover"] == "Remover", (
        "o botão continua perguntando pelo perfil ARMADO enquanto o alvo já é "
        "outro — anuncia um e age sobre o outro")


def test_o_segundo_clique_so_apaga_o_perfil_que_o_rotulo_nomeou(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A guarda de comportamento por trás do rótulo: trocar de linha DESARMA."""
    _o_disco_tem(monkeypatch, "Ficticio03", "Ficticio07")
    _o_marcador_diz(monkeypatch, None)
    apagados: list[str] = []
    monkeypatch.setattr(loader, "delete_profile", lambda n: apagados.append(n))
    ctx, ponte = _ctx(), PonteDeMentira()

    a10_perfis.selecionar(ctx, {"texto": "Ficticio03"}, ponte)
    with pytest.raises(RuntimeError):
        a10_perfis.remover(ctx, {}, ponte)
    a10_perfis.selecionar(ctx, {"texto": "Ficticio07"}, ponte)
    with pytest.raises(RuntimeError, match="Apagar “Ficticio07”"):
        a10_perfis.remover(ctx, {}, ponte)
    assert apagados == [], "o clique na outra linha aproveitou a confirmação"

    a10_perfis.remover(ctx, {}, ponte)
    assert apagados == ["Ficticio07"]


def test_o_marcador_orfao_nao_acende_linha_nenhuma(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Perfil renomeado ou apagado por fora: nenhuma linha da lista se acende."""
    _o_disco_tem(monkeypatch, "Ficticio03", "Ficticio07")
    _o_marcador_diz(monkeypatch, "Perfil Que Ela Apagou")
    ctx = _ctx()
    assert a10_perfis._valendo(ctx) == "", (
        "o nome órfão saiu de `_valendo` — ele não casa com nenhum dos perfis "
        "do disco e não pode virar alvo de coisa nenhuma")
    assert _realcadas(a10_perfis.pacote(ctx)) == []


def test_o_marcador_orfao_nao_vira_alvo_de_gesto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A outra metade, e é a que a tentativa anterior deixou aberta: a TELA"""
    _o_disco_tem(monkeypatch, "Ficticio03", "Ficticio07")
    _o_marcador_diz(monkeypatch, "Perfil Que Ela Apagou")
    ctx = _ctx()
    # Desde O-EDITOR-DA-ABA-PERFIS-SO-GRAVA-NO-PERFIL-QUE-MOSTRA-01 (09/10/2026) o
    # alvo do gesto é o perfil que o editor PINTA (sem escolha, o primeiro da lista),
    # e não mais uma recusa: o órfão segue fora, e o gesto mira o que está na tela.
    alvo = a10_perfis._perfil_do_editor(ctx)
    assert alvo != "Perfil Que Ela Apagou", "o marcador órfão virou alvo de gesto"
    assert [alvo] == _aberto_no_editor(a10_perfis.pacote(ctx)), (
        f"o gesto mira {alvo!r} e o editor mostra outro perfil")


def test_o_marcador_que_existe_continua_valendo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O contrapeso: derrubar o órfão não pode derrubar o marcador BOM.

    Sem esta régua, ``_valendo`` devolvendo ``""`` sempre passaria nas duas de
    cima — e o realce, o chip e as três guardas do §P1 morreriam calados.
    """
    _o_disco_tem(monkeypatch, "Ficticio03", "Ficticio07")
    _o_marcador_diz(monkeypatch, "Ficticio07")
    ctx = _ctx()
    assert a10_perfis._valendo(ctx) == "Ficticio07"
    assert _realcadas(a10_perfis.pacote(ctx)) == ["Ficticio07"]


@pytest.mark.parametrize("marcador", ["Ficticio07", "ficticio07", "FICTICIO07"])
def test_o_realce_e_a_guarda_do_ativar_dao_o_mesmo_veredito(
    monkeypatch: pytest.MonkeyPatch, marcador: str,
) -> None:
    """O marcador em disco pode guardar ``ficticio07`` e a lista mostrar"""
    _o_disco_tem(monkeypatch, "Ficticio03", "Ficticio07")
    _o_marcador_diz(monkeypatch, marcador)
    ctx, ponte = _ctx(), PonteDeMentira()

    fora = a10_perfis.pacote(ctx)
    assert _realcadas(fora) == ["Ficticio07"], (
        f"marcador {marcador!r}: a lista não acendeu a linha do perfil que vale")
    assert a10_perfis._valendo(ctx) == "Ficticio07", (
        "o dono devolveu o nome DIGITADO, e não o da linha da lista")

    a10_perfis.selecionar(ctx, {"texto": "Ficticio07"}, ponte)
    with pytest.raises(RuntimeError, match="já é o perfil que está valendo"):
        a10_perfis.ativar(ctx, {}, ponte)
    assert ponte.chamadas == []


def test_lista_vazia_nao_desarma_a_guarda_do_perfil_que_vale(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lista vazia é AUSÊNCIA DE PROVA, não prova de órfão.

    Se ``_valendo`` rebaixasse o nome a ``""`` sempre que não achasse par, uma
    pasta ilegível — ou a suíte inteira, onde a ``conftest`` desliga a semeadura
    e ``load_all_profiles()`` devolve ``[]`` — desligaria o §P7: o Remover
    voltaria a apagar o perfil que está valendo.

    **ESTA RÉGUA NÃO MORDIA — corrigido em 02/09/2026, e o defeito era duplo.**
    Ela cravava ``_ESCOLHIDO = "meu_perfil"`` antes de chamar, e
    ``_perfil_do_editor`` é ``_ESCOLHIDO or _valendo(ctx)``: o ``or``
    curto-circuitava e ``_valendo`` **nem rodava**. Com a mordida declarada
    aplicada, o arquivo inteiro dava ``13 passed``. Sem o ``_ESCOLHIDO``, o
    caminho passa por ``_valendo`` e a mordida aparece: o nome vira ``""`` e o
    Remover recusa por FALTA DE ALVO ("escolha um perfil na lista primeiro") em
    vez de recusar por §P7 — a guarda de não apagar o que está valendo some, e
    some dizendo outra coisa, que é a pior forma de sumir.

    MORDIDA: tire o ``if not todos: return nome`` de ``_valendo`` e este teste
    reprova no ``_valendo``.

    NOTA DE 09/10/2026 (O-EDITOR-DA-ABA-PERFIS-SO-GRAVA-NO-PERFIL-QUE-MOSTRA-01): o
    alvo do editor passou a ser uma linha da lista de escolher. Com a lista vazia
    não há linha, e o Remover recusa por falta de alvo sem apagar nada; o §P7
    segue guardando o perfil que vale quando ele está na lista.
    """
    monkeypatch.setattr(loader, "load_all_profiles", lambda *a, **k: [])
    _o_marcador_diz(monkeypatch, "meu_perfil")
    ctx = _ctx()
    assert a10_perfis._valendo(ctx) == "meu_perfil", (
        "lista vazia rebaixou o nome que vale — ausência de prova virou prova "
        "de órfão, e as três guardas do §P1 se desligam juntas")
    ponte = PonteDeMentira()
    with pytest.raises(RuntimeError, match="escolha um perfil na lista primeiro"):
        a10_perfis.remover(ctx, {}, ponte)
    assert ponte.chamadas == []


# procura a SUBSTRING `ctx.state.get("active_profile")` no fonte. Ela mede
def test_o_editor_abre_no_perfil_que_o_disco_diz_estar_valendo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Daemon calado, marcador no disco, nenhuma linha clicada."""
    _o_disco_tem(monkeypatch, "Ficticio03", "Ficticio07")
    _o_marcador_diz(monkeypatch, "Ficticio07")
    assert a10_perfis._perfil_do_editor(_ctx()) == "Ficticio07"


def test_voltar_a_de_ontem_acha_o_perfil_e_manda_reaplicar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Os DOIS sítios de ``_valendo`` deste gesto, no mesmo clique."""
    restaurados: list[str] = []
    _o_disco_tem(monkeypatch, "Ficticio03", "Ficticio07")
    _o_marcador_diz(monkeypatch, "Ficticio07")
    def _restaurar(n: str) -> tuple[Path, Path]:
        restaurados.append(n)
        return Path(f"/perfis/{n}.json"), Path("2026-09-03T04-00-00.json")

    monkeypatch.setattr(loader, "restaurar_do_historico", _restaurar)
    ponte = PonteDeMentira()
    a10_perfis.voltar_a_de_ontem(_ctx(), {}, ponte)
    assert restaurados == ["Ficticio07"]
    assert ("profile_reaplicar", ("Ficticio07",)) in ponte.chamadas, (
        "o perfil restaurado é o que está valendo e o daemon não foi avisado")
    assert not any(nome == "profile_switch" for nome, _ in ponte.chamadas), (
        "o desfazer ativou o perfil À MÃO: ele viraria a escolha dela")
    assert ("launch_env.refresh", ()) in ponte.chamadas


def test_o_perfil_sem_estilo_mostra_o_travessao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Perfil sem estilo guardado: a tela não afirma nenhum (o travessão), e não o do anterior."""
    _o_disco_tem(monkeypatch, "Ficticio03")
    _o_marcador_diz(monkeypatch, "Ficticio03")
    fora = a10_perfis.pacote(_ctx())
    assert fora.get("editor.estilo") in (None, "", "—")
    assert "editor.estilo" not in a10_perfis.NAO_PINTAVEIS


def test_a_bancada_abre_o_estilo_de_jogo_no_travessao() -> None:
    """A primeira opção do ``<select>``: ``value=""``, texto ``—``, marcada e sem escolha."""
    html = onde.pagina("10-perfis.html").read_text(encoding="utf-8")
    trecho = html.split('data-hef="editor.estilo"', 1)[1].split("</select>", 1)[0]
    opcoes = re.findall(r"<option[^>]*>[^<]*</option>", trecho)
    assert opcoes[0] == '<option value="" disabled selected>—</option>', (
        f"a primeira opção do Estilo de Jogo é {opcoes[0]!r}")
    assert not [o for o in opcoes[1:] if "selected" in o], (
        "outra opção nasce marcada — o campo voltaria a afirmar um estilo")
