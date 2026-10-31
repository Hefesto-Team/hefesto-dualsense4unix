"""O quadro "Modo" saiu da aba Perfis — e o que o perfil guarda ficou.

**ESTA RÉGUA INVERTEU EM 11/09/2026, por ordem de produto:**

    "em perfis ainda aparece modo. Isso deve aparecer só na aba jogar."

O QUE A RÉGUA COBRAVA ANTES, e cobrava certo: o gesto `a10_perfis.editor_modo`
nasceu em 06/09 (`PERFIL-MODO-01`) porque a linha 384 do CSV da paridade tinha o
veredito mais duro da aba — *"NÃO EXISTE — nem na página, nem no pacote"* —, e
esta régua provava que os quatro botões gravavam o que prometiam.

**A ORDEM DE PRODUTO REVOGA A EXIGÊNCIA, NÃO O DADO**, e essa distinção é o assunto
inteiro deste arquivo:

* o QUADRO sai da tela, o GESTO sai do pacote — nada na página o alcançava mais,
  e gesto sem clique é o "campo morto com nome de promessa";
* `Profile.mode` **fica**: no esquema, no disco e no `ativar`. Um perfil que já
  diz «Jogar pelo Hefesto» continua dizendo;
* quem EDITA passa a ser só a aba Jogar, e quem GRAVA o que quem usa escolhe lá é
  o daemon, depois do aparelho (`Daemon.gravar_o_modo_escolhido`, desde a
  O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01, 29/09/2026), pela regra do dono
  (`manager.secao_do_modo_com_o_caminho`), que nunca foi da aba 10.

**O RISCO REAL DE UMA RETIRADA DE TELA É O DADO MORRER JUNTO**, em silêncio: os
gestos que sobraram no editor gravam o perfil **INTEIRO**, e um deles que
reconstruísse o `Profile` sem a seção apagaria o modo escolhido na primeira vez que
quem usa renomeasse um perfil. Não haveria tela para mostrar isso — o campo é
invisível nesta aba agora. É o que a §2 mede, gesto por gesto.

**E O PERFIL NOVO PRECISAVA DE UMA DECISÃO**, porque a tela deixou de ter onde
perguntar: ele nasce **sem a seção** — «Não mexer no modo», o perfil sem opinião
—, que é o único valor que preserva o comportamento de antes do quadro. A §3
amarra essa decisão.

A IRMÃ DESTA RÉGUA é
`tests/unit/test_o_quadro_do_modo_nao_descreve_o_que_perde.py`, e a divisão é de
assunto: lá a TELA (as quatro marcas do quadro não estão nas duas páginas); aqui
o DADO.
"""
from __future__ import annotations

from typing import Any

import pytest


from hefesto_dualsense4unix.app.actions import perfis_web
from hefesto_dualsense4unix.interface import pacotes
from hefesto_dualsense4unix.interface.pacotes import Contexto, a10_perfis
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.manager import secao_do_modo_com_o_caminho
from hefesto_dualsense4unix.profiles.schema import (
    MatchAny,
    Profile,
    ProfileModeConfig,
)

PAGINA = "10-perfis.html"

MESA = [
    {"pref": "p1", "uniq": "aabbcc000001", "jogador": 1, "cor": "cosmic-red",
     "nome": "Cosmic Red", "via": "USB", "transporte": "usb", "alvo": True},
]


class PonteDeMentira:
    """Anota, e não fala com o daemon do usuário. Sabe RECUSAR (ver `falha`)."""

    def __init__(self, falha: bool = False) -> None:
        self.chamadas: list[str] = []
        self.falha = falha

    def profile_switch(self, nome: str) -> bool:
        self.chamadas.append(f"profile_switch:{nome}")
        return not self.falha

    def chamar(self, metodo: str, *a: Any, **kw: Any) -> Any:
        self.chamadas.append(f"chamar:{metodo}")
        return not self.falha

    def resultado(self, metodo: str, *a: Any, **kw: Any) -> Any:
        self.chamadas.append(f"resultado:{metodo}")
        if self.falha:
            raise RuntimeError("o dublê recusou")
        return {}


@pytest.fixture(autouse=True)
def _memoria_limpa(monkeypatch: pytest.MonkeyPatch) -> None:
    """Estado de MÓDULO herdado de outro teste não é prova de nada."""
    monkeypatch.setattr(a10_perfis, "_ESCOLHIDO", "", raising=False)
    monkeypatch.setattr(a10_perfis, "_PINTADO_PARA", "", raising=False)
    monkeypatch.setattr(a10_perfis, "_ULTIMO_TIQUE", 0.0, raising=False)
    monkeypatch.setattr(a10_perfis, "_DESFECHO", None, raising=False)
    monkeypatch.setattr(a10_perfis, "_CARONA_PENDENTE", "", raising=False)


@pytest.fixture
def disco(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Um perfil na "pasta". O que o gesto gravar fica AQUI, não em `~/.config`."""
    guardado: dict[str, Any] = {
        "perfil": Profile(name="Ficticio03", match=MatchAny(), priority=40),
        "salvos": [],
        "apagados": [],
    }

    def _load_all(*a: Any, **kw: Any) -> list[Profile]:
        return [guardado["perfil"]]

    def _load(nome: str, *a: Any, **kw: Any) -> Profile:
        if nome != guardado["perfil"].name:
            raise FileNotFoundError(nome)
        perfil: Profile = guardado["perfil"]
        return perfil.model_copy(deep=True)

    def _save(prof: Profile, *a: Any, **kw: Any) -> None:
        guardado["perfil"] = prof
        guardado["salvos"].append(prof)

    def _delete(nome: str, *a: Any, **kw: Any) -> None:
        guardado["apagados"].append(nome)

    monkeypatch.setattr(loader, "load_all_profiles", _load_all)
    monkeypatch.setattr(loader, "load_profile", _load)
    monkeypatch.setattr(loader, "save_profile", _save)
    monkeypatch.setattr(loader, "delete_profile", _delete)
    a10_perfis._ESCOLHIDO = "Ficticio03"
    return guardado


def _ctx() -> Contexto:
    return Contexto(state={"active_profile": None}, mesa=list(MESA),
                    conectados=list(MESA), estados={})


def test_a_aba_perfis_nao_tem_mais_gesto_de_modo() -> None:
    """Ordem, 11/09/2026 — e a queda se mede nos DOIS lugares."""
    assert not hasattr(a10_perfis, "editor_modo"), (
        "`a10_perfis.editor_modo` voltou — o quadro «Modo» saiu do editor de "
        "Perfis por decisão do produto em 11/09/2026, e um gesto que nenhum clique "
        "alcança é o campo morto com nome de promessa")
    inscritos = {nome for (pagina, nome) in pacotes.GESTOS if pagina == PAGINA}
    assert "editor.modo" not in inscritos, (
        f"`editor.modo` continua inscrito na tabela de gestos de {PAGINA} — o "
        f"piloto o ofereceria a um botão que a página não tem mais")
    assert len(inscritos) == a10_perfis.PISO_DA_ABA, (
        f"o piso da aba diz {a10_perfis.PISO_DA_ABA} e há {len(inscritos)} "
        f"gestos inscritos — o número é o que pega uma queda SEM dono, e uma "
        f"folga nele apaga exatamente isso")


def test_o_modo_nao_chega_a_pagina() -> None:
    """O dono do DADO (`perfis_web`) publica o `modo`; a tela deixou de ter onde pôr, e o pacote
    da aba já não o emite (15/10/2026: antes caía no vazio, declarado em `SEM_ENDERECO`)."""
    assert "editor.modo" not in a10_perfis.SEM_ENDERECO
    fora = a10_perfis.pacote(_ctx())
    assert "editor.modo" not in fora, "o pacote voltou a emitir `editor.modo` para o vazio"


def _renomear(ctx: Contexto, ponte: Any) -> None:
    a10_perfis.perfis_renomear(ctx, {"valor": "Ficticio07", "evento": "change"}, ponte)


def _estilo(ctx: Contexto, ponte: Any) -> None:
    a10_perfis.editor_estilo(ctx, {"valor": "FPS", "evento": "change"}, ponte)


def _jogo(ctx: Contexto, ponte: Any) -> None:
    a10_perfis.editor_jogo(ctx, {"valor": "9924912", "evento": "change"}, ponte)


@pytest.mark.parametrize("gesto,nome_do_gesto", [
    (_renomear, "perfis.renomear"),
    (_estilo, "editor.estilo"),
    (_jogo, "editor.jogo"),
])
def test_o_modo_do_disco_sobrevive_aos_gestos_que_ficaram(
    disco: dict[str, Any], gesto: Any, nome_do_gesto: str
) -> None:
    """O campo ficou INVISÍVEL nesta aba — e invisível é onde o dado morre calado."""
    disco["perfil"] = disco["perfil"].model_copy(update={
        "mode": ProfileModeConfig(kind="gamepad", gamepad_flavor="xbox")})
    gesto(_ctx(), PonteDeMentira())
    guardado = disco["perfil"]
    assert guardado.mode is not None, (
        f"`{nome_do_gesto}` apagou a seção `mode` do perfil — a tela não mostra "
        f"mais esse campo, então a perda seria silenciosa até o perfil entrar")
    assert guardado.mode.kind == "gamepad", (
        f"`{nome_do_gesto}` trocou o modo do perfil para "
        f"{guardado.mode.kind!r}")
    assert guardado.mode.gamepad_flavor == "xbox", (
        f"`{nome_do_gesto}` perdeu a máscara do modo jogo — é a cicatriz de "
        f"ESCOLHA-DO-USUARIO-VENCE-01/E1 pelo avesso")


def test_duplicar_leva_o_modo_junto(disco: dict[str, Any]) -> None:
    """"Copia o perfil inteiro" é literal, e o modo é parte do inteiro."""
    disco["perfil"] = disco["perfil"].model_copy(
        update={"mode": ProfileModeConfig(kind="native")})
    a10_perfis.duplicar(_ctx(), {}, PonteDeMentira())
    copia = disco["perfil"]
    assert copia.name != "Ficticio03", "a cópia não nasceu"
    assert copia.mode is not None and copia.mode.kind == "native", (
        "a cópia perdeu o modo do original — a dica da tela promete o perfil "
        "INTEIRO, e o modo é parte dele")


def test_o_pacote_continua_publicando_o_modo_como_id(disco: dict[str, Any]) -> None:
    """O dono do dado não mudou, e é ele quem a aba Jogar vai ler."""
    disco["perfil"] = disco["perfil"].model_copy(
        update={"mode": ProfileModeConfig(kind="gamepad")})
    editor = perfis_web._pacote_do_editor(disco["perfil"])
    assert editor["modo"] == "gamepad"
    sem_secao = Profile(name="x", match=MatchAny())
    assert perfis_web._pacote_do_editor(sem_secao)["modo"] == "none", (
        "perfil SEM a seção `mode` deixou de sair como «Não mexer no modo» — é "
        "o caso mais comum, e é o que a aba Jogar precisa ler para acender o "
        "estado certo")


def test_o_perfil_novo_nasce_sem_opiniao_de_modo(disco: dict[str, Any]) -> None:
    """Decisão desta sprint, 11/09/2026, registrada em `a10_perfis.novo`."""
    a10_perfis.novo(_ctx(), {}, PonteDeMentira())
    criado = disco["perfil"]
    assert criado.name != "Ficticio03", "o perfil novo não nasceu"
    assert criado.mode is None, (
        f"o perfil novo nasceu com modo {criado.mode!r} — sem o quadro na tela, "
        f"quem usa não teria como ver nem desfazer isso")


def test_a_regra_do_modo_ficou_no_dono_compartilhado() -> None:
    """`manager.secao_do_modo_com_o_caminho` é quem aplica, e nunca foi da aba 10.

    É o dono da seção `mode` que o daemon grava quando quem usa escolhe o modo
    (`Daemon.gravar_o_modo_escolhido`, O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01,
    29/09/2026). Até ali quem a aplicava pela janela era
    `interface/pacotes/perfil.secao_do_modo`, que saiu com o escritor da
    janela; as duas regras que a régua cobrava passam a ser cobradas do dono: a
    máscara não é do modo, e nada de máscara inventada
    (ESCOLHA-DO-USUARIO-VENCE-01/E1).

    AJUSTADA À REGRA DE PRODUTO — MODO-DE-CONEXAO-01, 13/09/2026 (na validação). ANTES
    a segunda asserção cobrava a poda: fora do modo jogo o `gamepad_flavor` era
    zerado. AGORA cobra que ele FICA — o item 2 da regra de produto na sprint: «A
    MÁSCARA vem por cima, independente do modo». Com o PS + R3 gravando a cada aperto, a volta
    pela Navegação apagava a máscara padrão do perfil em silêncio, medido.

    AJUSTADA À REGRA DE PRODUTO — O-GAMEPAD-SEM-MASCARA-TEM-UMA-REGRA-SO-01, 31/10/2026.
    ANTES a terceira asserção cobrava que a seção gamepad nascida do zero ficasse
    sem máscara. AGORA cobra o par do DualSense (D-3110-O-PERFIL-MORA-NO-DISCO-NO-
    FORMATO-DA-ABA-JOGAR: máscara vazia é dualsense em todo computador), e o
    «mantém a atual» passa a ser cobrado de uma seção que já tem máscara.

    MORDIDA: devolva a poda (`campos["gamepad_flavor"] = None` no ramo que não é
    gamepad de `manager.secao_do_modo_com_o_caminho`) e a primeira asserção
    reprova.
    """
    atual = ProfileModeConfig(kind="gamepad", gamepad_flavor="dualsense")
    virou = secao_do_modo_com_o_caminho(atual, kind="native")
    assert virou.kind == "native"
    assert virou.gamepad_flavor == "dualsense", (
        "o modo apagou a máscara padrão do perfil — a máscara não é do modo, e "
        "a volta do PS + R3 pela Navegação a perdia a cada ciclo")
    do_zero = secao_do_modo_com_o_caminho(None, kind="gamepad")
    assert (do_zero.caminho, do_zero.gamepad_flavor) == ("dualsense", "dualsense"), (
        "a seção gamepad sem par nasceu sem o par do DualSense — a regra é do dono "
        "(`par_da_secao_do_gamepad`), nunca a máscara da máquina")
    manteve = secao_do_modo_com_o_caminho(
        ProfileModeConfig(kind="gamepad", gamepad_flavor="xbox"), kind="gamepad")
    assert manteve.gamepad_flavor == "xbox", (
        "a regra inventou uma máscara — `None` quer dizer «mantém a atual»")
