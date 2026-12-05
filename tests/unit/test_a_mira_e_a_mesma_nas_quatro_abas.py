"""A Mira da Calibrar é a mesma da aba Perfis (a Conexões saiu em 13/10/2026, a Navegação em 15/10).

A-MIRA-DA-CALIBRAR-E-A-MESMA-DAS-OUTRAS-ABAS-01 (29/09/2026: a Mira tinha de estar sincronizada
com as abas Conexões, Navegação e Perfis; a Navegação do todo não a diz mais).
Os quatro ajustes da Mira de cada controle têm UM dono (o `mira.set` e o `_merge_mira` do daemon)
e UM leitor
(`a11.resumo_da_mira`); a Calibrar é o único lugar de MUDAR, e a Perfis diz os números. O
giroscópio NÃO aparece na Conexões (decisão de 13/10, a aba A-ABA-CONEXOES-DO-TODO-01): o selo
`est-mira` saiu de lá e a régua do endereço o confere ausente.

A régua roda sobre o dono de verdade: o `IpcServer` real, o perfil num lar de mentira, e os
gestos da Calibrar chamando o `mira.set` do servidor. O esperado sai do que a régua MANDOU
(os rótulos, de `calibrar.py`), e nunca do que um pacote escreveu.

AS MORDIDAS (rodadas em 07/10/2026 e devolvidas):

* uma memória no `resumo_da_mira` que ignora o argumento → reprova quando o segundo número muda;
* um `definir_da_peca` por cima do mapa velho no lugar do `definir_por_peca` → a régua 6
  reprova (a peça do perfil A sobrevive à troca);
* o nome do perfil lido de `state["active_profile"]` cru → a régua 7 reprova.
"""
from __future__ import annotations

import asyncio
import re
import sys
from pathlib import Path
from typing import Any

import pytest


from hefesto_dualsense4unix.core import roteador_de_movimento as rot
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.interface import mesa_viva
from hefesto_dualsense4unix.interface.pacotes import (
    Contexto,
    a08_conexoes,
    a10_perfis,
    a11_calibrar_sensores,
    pacote_da_pagina,
    perfil,
)
from hefesto_dualsense4unix.profiles.loader import load_profile, save_profile
from hefesto_dualsense4unix.profiles.schema import (
    ControllerOverrides,
    MatchAny,
    Profile,
    ProfileMovimentoConfig,
)
from tests.unit.test_a_mira_por_movimento_na_tela import (  # noqa: F401
    _P1,
    _P2,
    _P3,
    _P4,
    _mira_set,
    _mesa_de_verdade,
    _hub,
    _registro_limpo,
    _servidor_com_perfil,
    perfis,
)

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

import calibrar

UNIQS = (_P1, _P2, _P3, _P4)
CHAVE = {u: u.replace(":", "") for u in UNIQS}
ORDEM_DO_DAEMON = (_P3, _P1, _P4, _P2)


class _PonteDoServidor:
    """A ponte da tela, ligada ao `mira.set` do servidor de verdade."""

    def __init__(self, servidor: IpcServer) -> None:
        self.servidor = servidor
        self.respostas: list[dict[str, Any]] = []

    def mira_set_detalhado(self, **kw: Any) -> dict[str, Any]:
        corpo = _mira_set(self.servidor, **kw)
        self.respostas.append(corpo)
        return corpo


def _estado(servidor: IpcServer, transportes: tuple[str, ...] = ("usb", "bt", "bt", "bt"),
            *, nativo: bool = False) -> dict[str, Any]:
    """O `state_full` dos quatro, com o bloco `mira` do `_merge_mira` do servidor."""
    entradas: list[dict[str, Any]] = []
    for uniq in ORDEM_DO_DAEMON:
        n = UNIQS.index(uniq) + 1
        entradas.append({"uniq": uniq, "connected": True, "player": n, "player_slot": n,
                         "transport": transportes[n - 1], "battery_pct": 90,
                         "is_primary": n == 1, "inputs": {}})
    servidor._merge_mira(entradas)
    return {"active_profile": servidor.store.active_profile, "native_mode": nativo,
            "controllers": entradas}


def _ctx(state: dict[str, Any]) -> Contexto:
    mesa = mesa_viva.mesa_do_estado(state, {})
    conectados = [c for c in state["controllers"] if c.get("connected")]
    return Contexto(state=state, mesa=mesa, conectados=conectados, estados={})


@pytest.fixture(autouse=True)
def _a_pagina_publicada_tem_a_mira(monkeypatch: pytest.MonkeyPatch) -> None:
    """A Calibrar publicada ainda não tem o bloco novo; o ensaio tem (o publicar é da costura)"""
    monkeypatch.setattr(a11_calibrar_sensores, "_TEM_A_MIRA", True)


def _gestos_para_o_p3(servidor: IpcServer, uniq: str = _P3, *, anda: tuple[int, int] = (8, 3),
                      tremor: int = 7, segurar: str = "l2",
                      inverter: tuple[str, ...] = ("lado",)) -> _PonteDoServidor:
    """Os gestos da Calibrar, chamados como o clique chama, sobre o `mira.set` real."""
    ponte = _PonteDoServidor(servidor)
    ctx = _ctx(_estado(servidor))
    a11_calibrar_sensores.mira_sensibilidade_h(ctx, {"uniq": uniq, "valor": str(anda[0])}, ponte)
    a11_calibrar_sensores.mira_sensibilidade_v(ctx, {"uniq": uniq, "valor": str(anda[1])}, ponte)
    a11_calibrar_sensores.mira_tremor(ctx, {"uniq": uniq, "valor": str(tremor)}, ponte)
    a11_calibrar_sensores.mira_segurar(ctx, {"uniq": uniq, "valor": segurar}, ponte)
    for lado in inverter:
        ctx = _ctx(_estado(servidor))
        a11_calibrar_sensores.mira_inverter(ctx, {"uniq": uniq, "inverter": lado}, ponte)
    return ponte


def _lado_a_lado(ctx: Contexto, uniq: str) -> dict[str, Any]:
    pref = next(m["pref"] for m in ctx.mesa if m["uniq"] == uniq)
    cal = (pacote_da_pagina(a11_calibrar_sensores.PAGINA, ctx) or {})["colunas"][pref]
    return {"calibrar": cal}


def _a_perfis(ctx: Contexto, uniq: str) -> str:
    """A dica da célula dos «comandos virtuais» deste controle na coluna Status da 10."""
    a10_perfis._ESCOLHIDO = ""  # type: ignore[attr-defined]
    fora = a10_perfis.pacote(ctx)
    largura = len(a10_perfis.SECOES_DA_COLUNA)
    linhas = list(zip(*[iter(fora["guarda.dica"])] * largura, strict=False))
    posicao = [m["uniq"] for m in ctx.mesa].index(uniq)
    return str(linhas[posicao][a10_perfis.SECOES_DA_COLUNA.index("movimento")])


def _inteiro(anda: tuple[int, int], tremor: int, segurar: str,
             lados: tuple[str, ...] = ()) -> str:
    eixos = ", ".join(f"{rotulo.lower()} {n}" for (_g, rotulo, _c, _d), n
                      in zip(calibrar.EIXOS_DA_MIRA, anda, strict=True))
    partes = [f"{calibrar.ROTULO_SENSIBILIDADE}: {eixos}",
              f"{calibrar.ROTULO_TREMOR}: {tremor} {calibrar.UNIDADE_DO_TREMOR}",
              f"{calibrar.ROTULO_SEGURAR}: {segurar}"]
    if lados:
        partes.append(f"{calibrar.ROTULO_INVERTER}: {', '.join(lados)}")
    return " • ".join(partes)


def _confere_as_quatro(ctx: Contexto, uniq: str, anda: tuple[int, int], tremor: int, segurar: str,
                       lados: tuple[str, ...] = (), gatilho: str | None = None,
                       ) -> None:
    lido = _lado_a_lado(ctx, uniq)
    cal = lido["calibrar"]
    assert (cal["mira-sensibilidade-h-num"], cal["mira-sensibilidade-v-num"]) == (
        str(anda[0]), str(anda[1])), cal
    assert cal["mira-tremor-num"] == str(tremor), cal
    assert cal["mira-segurar"] == (gatilho or calibrar.SEMPRE), cal
    inteiro = _inteiro(anda, tremor, segurar, lados)
    assert _a_perfis(ctx, uniq) == inteiro


@pytest.mark.parametrize("transportes", [("usb",) * 4, ("bt",) * 4, ("usb", "bt", "bt", "usb")])
def test_mudar_na_calibrar_e_ler_nas_outras_tres(
        perfis: Path, tmp_path: Path, transportes: tuple[str, ...]) -> None:  # noqa: F811
    """Réguas 1 e 3. Os quatro gestos para o P3: a Calibrar e a Perfis dizem 9, 7, L2 e o
    inverter, e os outros três ficam como estavam (a mira de nascença)."""
    servidor = _servidor_com_perfil(tmp_path)
    for uniq in UNIQS:
        _mira_set(servidor, uniq=uniq, ligada=True)
    _gestos_para_o_p3(servidor)
    ctx = _ctx(_estado(servidor, transportes))
    _confere_as_quatro(ctx, _P3, (8, 3), 7, "L2", ("esquerda e direita",), gatilho="l2")
    for outro in (_P1, _P2, _P4):
        _confere_as_quatro(ctx, outro, (calibrar.EIXO_DA_MIRA[2],) * 2, calibrar.TREMOR[2],
                           calibrar.ROTULO_SEMPRE)


def test_cada_um_dos_quatro_lugares_diz_o_proprio(perfis: Path, tmp_path: Path) -> None:  # noqa: F811
    """Réguas 1 e 3. O gesto feito uma vez em CADA lugar, com números diferentes: nenhum
    controle diz o do vizinho."""
    servidor = _servidor_com_perfil(tmp_path)
    por_lugar = {_P1: ((2, 9), 11), _P2: ((4, 0), 13), _P3: ((8, 3), 7), _P4: ((10, 1), 40)}
    for uniq, (anda, tremor) in por_lugar.items():
        _mira_set(servidor, uniq=uniq, ligada=True)
        _gestos_para_o_p3(servidor, uniq, anda=anda, tremor=tremor, segurar=calibrar.SEMPRE,
                          inverter=())
    ctx = _ctx(_estado(servidor))
    for uniq, (anda, tremor) in por_lugar.items():
        _confere_as_quatro(ctx, uniq, anda, tremor, calibrar.ROTULO_SEMPRE)


def test_mudar_de_novo_chega_no_tique_seguinte_sem_reabrir(perfis: Path, tmp_path: Path) -> None:  # noqa: F811
    """Régua 2. Um segundo `mira.set` e um segundo tique: a Calibrar e a Perfis dizem 3.
    MORDIDA: um `lru_cache` no `resumo_da_mira` guarda o primeiro número."""
    servidor = _servidor_com_perfil(tmp_path)
    _mira_set(servidor, uniq=_P3, ligada=True)
    _gestos_para_o_p3(servidor, inverter=())
    _confere_as_quatro(_ctx(_estado(servidor)), _P3, (8, 3), 7, "L2", gatilho="l2")
    _mira_set(servidor, uniq=_P3, sensibilidade_h=4)
    _confere_as_quatro(_ctx(_estado(servidor)), _P3, (4, 3), 7, "L2", gatilho="l2")


def test_o_chip_apagado_nao_afirma_a_mira_nas_outras_abas(perfis: Path, tmp_path: Path) -> None:  # noqa: F811
    """O número existe com o chip apagado (a Calibrar o mostra), e nenhuma outra aba afirma uma
    Mira que não anda: a Conexões e a Navegação não a dizem mais."""
    servidor = _servidor_com_perfil(tmp_path)
    _mira_set(servidor, uniq=_P3, ligada=False, sensibilidade_h=8)
    ctx = _ctx(_estado(servidor))
    lido = _lado_a_lado(ctx, _P3)
    assert lido["calibrar"]["mira-sensibilidade-h-num"] == "8"
    assert "est-mira" not in a08_conexoes.pacote(ctx)["colunas"][_P3]


def test_no_nativo_os_numeros_gravam_e_as_abas_dizem_o_chip_cinza(
        perfis: Path, tmp_path: Path) -> None:  # noqa: F811
    """Régua 4. No Nativo o `mira.set` grava os ajustes, e a Calibrar mostra os números."""

    servidor = _servidor_com_perfil(tmp_path)
    _mira_set(servidor, uniq=_P3, ligada=True)
    servidor.daemon._native_mode = True
    corpo = _mira_set(servidor, uniq=_P3, sensibilidade_v=8)
    assert corpo["gravado"] is True
    ctx = _ctx(_estado(servidor, nativo=True))
    lido = _lado_a_lado(ctx, _P3)
    assert lido["calibrar"]["mira-sensibilidade-v-num"] == "8"


def _enderecos(pagina: str) -> set[str]:
    doc = (RAIZ / "mockup" / pagina).read_text(encoding="utf-8")
    return set(re.findall(r'data-(?:campo|hef)="([^"]+)"', doc))


def test_o_endereco_existe_dos_dois_lados(perfis: Path, tmp_path: Path) -> None:  # noqa: F811
    """Régua 5. Todo endereço novo que um pacote emite existe no ensaio da página dele, e o
    inverso."""
    servidor = _servidor_com_perfil(tmp_path)
    _mira_set(servidor, uniq=_P3, ligada=True)
    ctx = _ctx(_estado(servidor))
    lido = _lado_a_lado(ctx, _P3)
    novos = {"calibrar-sensores.html": {"perfil", "mira-sensibilidade-h-num",
                                        "mira-sensibilidade-v-num", "mira-tremor-num"},
             "10-perfis.html": {"guarda.dica"}}
    for pagina, campos in novos.items():
        faltam = campos - _enderecos(pagina)
        assert not faltam, f"{pagina}: o pacote emite e a página não tem onde pintar: {faltam}"
    assert set(lido) == {"calibrar"}
    assert "est-mira" not in a08_conexoes.pacote(ctx)["colunas"][_P3]
    assert "est-mira" not in _enderecos("08-conexoes.html")


def _grava_perfil(nome: str, **anda_por_peca: tuple[int, int]) -> Profile:
    """Um perfil no disco com a Mira acesa nas peças pedidas, cada uma com o seu «anda»."""
    perfil_novo = Profile(
        name=nome, match=MatchAny(type="any"),
        controllers={CHAVE[u]: ControllerOverrides(movimento=ProfileMovimentoConfig(
            destino="analogico_direito", sensibilidade_h=n[0], sensibilidade_v=n[1]))
            for u, n in ((_P3, anda_por_peca.get("p3")),
                         (_P4, anda_por_peca.get("p4"))) if n is not None})
    save_profile(perfil_novo)
    return perfil_novo


def _troca_para(servidor: IpcServer, nome: str) -> None:
    corpo = asyncio.run(servidor._handlers["profile.switch"]({"name": nome}))
    assert corpo.get("status", "ok") == "ok", corpo


def test_trocar_de_perfil_troca_os_numeros_nas_quatro(perfis: Path, tmp_path: Path) -> None:  # noqa: F811
    """Régua 6. Dois perfis no disco: o A com o P3 em 8, e o B com o P3 em 4 e o P4 em 11. O
    `profile.switch` para o B, um tique, e as quatro abas dizem 4 e 11; de volta ao A, dizem 8 e
    o P4 volta ao que o A diz dele (nada: Mira apagada, número de nascença). MORDIDA: um
    `definir_da_peca` por cima do mapa velho no lugar do `definir_por_peca` — o P4 do perfil B
    sobrevive à volta ao A."""
    servidor = _servidor_com_perfil(tmp_path)
    _grava_perfil("Perfil A", p3=(8, 3))
    _grava_perfil("Perfil B", p3=(4, 6), p4=(10, 0))
    tremor, sempre = calibrar.TREMOR[2], calibrar.ROTULO_SEMPRE
    anda0 = (calibrar.EIXO_DA_MIRA[2],) * 2
    for nome, p3, p4 in (("Perfil B", (4, 6), (10, 0)), ("Perfil A", (8, 3), None),
                         ("Perfil B", (4, 6), (10, 0))):
        _troca_para(servidor, nome)
        ctx = _ctx(_estado(servidor))
        assert perfil.nome_do_ativo(ctx.state) == nome
        _confere_as_quatro(ctx, _P3, p3, tremor, sempre)
        _confere_as_quatro(ctx, _P4, p4 or anda0, tremor, sempre)


def test_o_nome_do_perfil_na_calibrar_e_o_perfil_que_gravou(
        perfis: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    """Régua 7. O nome que o chip da Calibrar pinta (`pacotes.topo`, o dono do «Perfil ativo») é o
    `perfil` que o `mira.set` devolveu, e o `load_profile` desse nome, lido do disco, tem o 9 no P3.
    Com o daemon calado sobre o perfil e o marcador em disco valendo, o nome é o do marcador.
    MORDIDA: o `topo` ler o `state["active_profile"]` cru pinta o travessão enquanto o `mira.set`
    grava no perfil do marcador."""
    from hefesto_dualsense4unix.interface import pacotes
    from hefesto_dualsense4unix.utils import session

    servidor = _servidor_com_perfil(tmp_path)
    ponte = _PonteDoServidor(servidor)
    ctx = _ctx(_estado(servidor))
    a11_calibrar_sensores.mira_sensibilidade_h(ctx, {"uniq": _P3, "valor": "7"}, ponte)
    gravou_em = ponte.respostas[-1]["perfil"]
    assert gravou_em == "Ensaio"
    assert pacotes.topo(ctx)["perfil"] == gravou_em
    assert load_profile(gravou_em).controllers[CHAVE[_P3]].movimento.sensibilidade_h == 7

    servidor.store.set_active_profile(None)
    monkeypatch.setattr(session, "resolve_boot_profile", lambda: "Ensaio")
    calado = _ctx(_estado(servidor))
    assert calado.state["active_profile"] is None
    a11_calibrar_sensores.mira_sensibilidade_h(calado, {"uniq": _P3, "valor": "9"}, ponte)
    gravou_em = ponte.respostas[-1]["perfil"]
    assert gravou_em == "Ensaio", "o marcador valia e o `mira.set` não gravou nele"
    assert pacotes.topo(calado)["perfil"] == gravou_em, (
        "o chip da Calibrar não diz o perfil em que a Mira acabou de gravar")
    assert load_profile(gravou_em).controllers[CHAVE[_P3]].movimento.sensibilidade_h == 9


def test_a_cena_dos_geradores_diz_o_mesmo_que_o_produto() -> None:
    """A cena (06, 08 e 10) escreve o bloco de nascença da Calibrar: o número vem de
    `calibrar.EIXO_DA_MIRA` e `calibrar.TREMOR`, e não digitado num gerador."""
    bloco = a11_calibrar_sensores.bloco_de_nascenca()
    assert bloco["sensibilidade_h"] == bloco["sensibilidade_v"] == calibrar.EIXO_DA_MIRA[2]
    assert bloco["zona_morta_graus_s"] == calibrar.TREMOR[2]
    assert a11_calibrar_sensores.resumo_da_mira({}) is None
    assert a11_calibrar_sensores.resumo_da_mira({"ligada": True}) is None
    assert rot.DESTINO_NENHUM
