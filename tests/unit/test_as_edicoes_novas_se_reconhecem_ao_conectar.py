"""As edições de 2025 e 2026 se reconhecem ao conectar, e o código sem nome não quebra.

``Z5``, ``Z7`` e ``Z8`` saíam «DualSense» sem cor, e ``ZC`` saía com o nome de outro controle.
De P1 a P4, no cabo e no rádio, com o DualSense e o Edge juntos, o nome é o da edição (escrito
AQUI, não lido do CSV) e o desenho tem a regra do modelo. O código que ninguém nomeou (``ZJ``)
dá o nome do modelo e nenhuma página cai; o DualShock 4, que não guarda cor, se diz pelo
modelo no contorno neutro. As fontes estão no cabeçalho de ``docs/data/cores-do-dualsense.csv``.
"""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"

for _caminho in (str(RAIZ / "src"), str(INTERFACE)):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)

from hefesto_dualsense4unix.app.actions import external_controllers as ec
from hefesto_dualsense4unix.integrations import cor_do_plastico as cp
from hefesto_dualsense4unix.interface import controle_vivo, pacotes
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes
from tests.unit.test_o_controle_nunca_visto_tem_nome_e_cor import (
    NAO_SEI,
    Aparelhos,
    _estado,
    _mesa,
    _mesa_com,
    _strings,
)

AS_EDICOES_NOVAS = {
    "Z5": ("Monster Hunter Wilds Limited Edition", "monster-hunter-wilds"),
    "Z7": ("Ghost of Yōtei Gold Limited Edition", "ghost-of-yotei-gold"),
    "Z8": ("Ghost of Yōtei Black Limited Edition", "ghost-of-yotei-black"),
    "ZC": ("Astro Bot Joyful Limited Edition", "astro-bot-joyful"),
}

SEM_NOME_AINDA = "ZJ"


@pytest.mark.parametrize("posicao", [1, 2, 3, 4], ids=lambda p: f"P{p}")
@pytest.mark.parametrize("transporte", ["usb", "bt"])
@pytest.mark.parametrize("modelo", ["ds", "edge"])
@pytest.mark.parametrize("de_fabrica", sorted(AS_EDICOES_NOVAS))
def test_a_edicao_nova_tem_o_nome_e_o_desenho_do_modelo(
    de_fabrica: str, modelo: str, transporte: str, posicao: int
) -> None:
    nome, ident = AS_EDICOES_NOVAS[de_fabrica]
    aparelhos = _mesa_com(modelo, de_fabrica, transporte, posicao)
    mesa = _mesa(aparelhos)
    assert [m["jogador"] for m in mesa] == [1, 2, 3, 4]
    item = mesa[posicao - 1]
    assert (item["nome"], item["cor"]) == (nome, ident), (
        f"{de_fabrica} ({modelo}, {transporte}, P{posicao}): a tela disse {item['nome']!r}")
    entrada = next(c for c in _estado(aparelhos.controles)["controllers"]
                   if c["uniq"] == item["uniq"])
    assert pacotes.identidade_de(entrada, mesa) == nome
    assert controle_vivo.colorway_do_nome(nome) == ident, (
        f"o desenho não tem a regra de {ident}: o controle sairia sem cor")
    vizinhos = [m for m in mesa if m is not item]
    assert [m["cor"] for m in vizinhos] == ["cosmic-red", "starlight-blue", "galactic-purple"]


def test_o_zc_e_o_astro_bot_joyful_e_nao_o_ghost_of_yotei() -> None:
    """O fato substituído: os dois seriais publicados com ``ZC`` são do Astro Bot Joyful."""
    cor = cp.cor_do_codigo("ZC")
    assert cor is not None and cor.nome == "Astro Bot Joyful Limited Edition"
    assert "yotei" not in cor.id
    assert {cp.cor_do_codigo(c).nome for c in ("Z7", "Z8")} == {  # type: ignore[union-attr]
        "Ghost of Yōtei Gold Limited Edition", "Ghost of Yōtei Black Limited Edition"}


def test_a_declaracao_do_ghost_de_antes_vira_o_gold() -> None:
    """Quem declarou à mão o nome que o mapa dava ao ``ZC`` não perde a cor declarada."""
    for gravado in ("Ghost of Yōtei Limited Edition", "ghost of yotei limited edition"):
        achada = cp.cor_do_nome(gravado)
        assert achada is not None and achada.codigo == "Z7", (gravado, achada)


_MESA_DO_SEM_NOME = [("aa:bb:cc:00:00:01", "usb", "ds", SEM_NOME_AINDA),
                     ("aa:bb:cc:00:00:02", "bt", "edge", SEM_NOME_AINDA),
                     ("aa:bb:cc:00:00:03", "bt", "ds", "Z5"),
                     ("aa:bb:cc:00:00:04", "usb", "edge", "Z8")]


def test_a_edicao_sem_nome_da_o_nome_do_modelo_e_nada_cai() -> None:
    assert cp.cor_do_codigo(SEM_NOME_AINDA) is None
    aparelhos = Aparelhos(_MESA_DO_SEM_NOME)
    mesa = _mesa(aparelhos)
    assert [(m["nome"], m["cor"]) for m in mesa] == [
        ("DualSense", ""), ("DualSense Edge", ""),
        AS_EDICOES_NOVAS["Z5"], AS_EDICOES_NOVAS["Z8"]]
    estado = _estado(_MESA_DO_SEM_NOME)
    ctx = pacotes.Contexto(state=estado, mesa=mesa, conectados=estado["controllers"])
    para_pref = {str(m["uniq"]): m["pref"] for m in mesa}
    nomes = {m["nome"] for m in mesa}
    alcancados: set[str] = set()
    for pagina in sorted(pacotes.PACOTES):
        carga = pacotes.normalizar(pacotes.pacote_da_pagina(pagina, ctx) or {}, para_pref)
        carga["mesa"].update(pacotes.topo(ctx))
        com_nao_sei = [t[:120] for t in _strings(carga) if NAO_SEI in t]
        assert not com_nao_sei, f"{pagina} escreveu «{NAO_SEI}»: {com_nao_sei[:3]}"
        alcancados |= {n for n in nomes if n in json.dumps(carga, ensure_ascii=False)}
    assert alcancados == nomes, f"nomes que nenhuma página escreveu: {nomes - alcancados}"


@pytest.mark.parametrize("bus", ["usb", "bluetooth"])
@pytest.mark.parametrize("pid", sorted(ec.PIDS_DUALSHOCK_4))
def test_o_dualshock_4_se_diz_pelo_modelo_no_desenho_neutro(pid: str, bus: str) -> None:
    ds4 = {"name": "Wireless Controller", "vid": "054c", "pid": pid, "bus": bus,
           "uniq": "aa:bb:cc:00:00:41", "driver": "playstation"}
    assert ec.friendly_type(ds4) == "DualShock 4"
    assert ec.brand_of(ds4) == ec.MARCA_SONY
    assert ec.ganha_controle_virtual(ds4)
    assert a08_conexoes.simbolo_do_externo(ds4) == a08_conexoes.SIMBOLO_GENERICO
    assert 'title="DualShock 4"' in a08_conexoes.desenho_do_externo(ds4)
    assert a08_conexoes.a_declaracao_do_externo(ds4)["cor"] == ""
    assert cp.alvo_do_controle(
        "aa:bb:cc:00:00:41", listar=lambda _r: ["hidraw0"],
        ler=lambda _c: f"HID_ID={'0003' if bus == 'usb' else '0005'}:0000054C:0000{pid.upper()}"
        "\nHID_UNIQ=aa:bb:cc:00:00:41\n") is None, "o DS4 não recebe o pedido da cor"


def test_o_clone_em_modo_ds4_continua_pela_marca_do_endereco(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O nome do modelo vem depois do OUI: o 8BitDo que repete ``054c:05c4`` não vira DS4."""
    monkeypatch.setitem(ec._BRAND_BY_OUI, "02fe01", ec.MARCA_8BITDO)
    clone = {"name": "Wireless Controller", "vid": "054c", "pid": "05c4",
             "bus": "bluetooth", "uniq": "02:fe:01:00:00:07"}
    assert ec.friendly_type(clone) == ec.MARCA_8BITDO



@pytest.mark.parametrize("bus", ["usb", "bluetooth"])
def test_o_dualshock_4_ao_lado_do_dualsense_e_do_edge_sem_nome(
    bus: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O modelo sem cor e o código sem nome na mesma mesa: cada um com o nome do seu modelo."""
    from hefesto_dualsense4unix.interface import mesa_viva
    from hefesto_dualsense4unix.utils.maquina import MaquinaConfig

    monkeypatch.setattr(mesa_viva, "_declaracao_do_disco", lambda: MaquinaConfig())
    juntos = [("aa:bb:cc:00:00:01", "usb", "ds", "Z7"),
              ("aa:bb:cc:00:00:02", "bt", "edge", SEM_NOME_AINDA)]
    mesa = _mesa(Aparelhos(juntos))
    assert [(m["nome"], m["cor"]) for m in mesa] == [
        AS_EDICOES_NOVAS["Z7"], ("DualSense Edge", "")]
    ds4 = {"name": "Wireless Controller", "vid": "054c", "pid": "09cc", "bus": bus,
           "uniq": "aa:bb:cc:00:00:43", "driver": "playstation", "player_slot": 3}
    estado = _estado(juntos)
    ctx = pacotes.Contexto(state=estado, mesa=mesa, conectados=estado["controllers"],
                           externos=[ds4])
    para_pref = {str(m["uniq"]): m["pref"] for m in mesa}
    carga = pacotes.normalizar(
        pacotes.pacote_da_pagina("08-conexoes.html", ctx) or {}, para_pref)
    texto = json.dumps(carga, ensure_ascii=False)
    assert 'title=\\"DualShock 4\\"' in texto, "a linha do DS4 não diz o modelo"
    for nome in ("DualSense Edge", AS_EDICOES_NOVAS["Z7"][0]):
        assert nome in texto, f"{nome} sumiu da Conexões com o DS4 na mesa"
    assert not [t for t in _strings(carga) if NAO_SEI in t]
