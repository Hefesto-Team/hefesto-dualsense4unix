"""D-0212-O-APOIO-SAI-DO-PRODUTO: o apoio saiu do serviço, e cada controle é sempre um jogador.

O `maquina.json` de antes traz `controles[chave].apoia`: o campo entra sem quebrar a leitura, não
vale nada e sai do disco na gravação seguinte, e o resto do controle (o nome) fica. Todo DualSense
ligado ganha número e controle no jogo, em toda máscara e ordem de ligar, saindo e voltando; a
entrada de um não soma à do outro; a mesa do estado completo não diz `apoiado_por`; e o serviço,
o pacote da 08 e as páginas não têm gesto nem nome do apoio.
MORDIDA: com o `coop.py`, o `gamepad.py` e o `maquina.py` de 0ff79909c reprovam a mesa, a soma,
os nomes e a gravação; sem o `_sem_os_campos_que_sairam`, a leitura perde o nome do controle.
"""
from __future__ import annotations

import asyncio
import itertools
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.evdev_reader import EvdevSnapshot
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.interface import onde, pacotes
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from hefesto_dualsense4unix.utils import maquina
from tests.unit.test_subsystem_coop import (
    MAC_P1,
    MAC_P2,
    MAC_P3,
    MAC_P4,
    _FakeVpad,
    _make_daemon,
    _set_evdevs,
    patched,  # noqa: F401
)

RAIZ = Path(__file__).resolve().parents[2]
CAMINHOS = {
    MAC_P1: "/dev/input/event5",
    MAC_P2: "/dev/input/event7",
    MAC_P3: "/dev/input/event9",
    MAC_P4: "/dev/input/event11",
}
MASCARAS = ["dualsense", "xbox", "nintendo"]
ORDENS = list(itertools.permutations(CAMINHOS))
DE_ANTES = {"controles": {MAC_P3: {"nome": "Azul", "apoia": MAC_P1}, MAC_P4: {"apoia": MAC_P2}}}


def _o_arquivo_de_antes(tmp_path: Path) -> Path:
    arquivo = maquina.caminho_da_maquina()
    assert tmp_path in arquivo.parents, "o maquina.json escapou do tmp"
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(
        json.dumps({maquina.VERSION_FIELD: maquina.MAQUINA_SCHEMA_VERSION, **DE_ANTES}),
        encoding="utf-8",
    )
    return arquivo


def _manager(primario: str, mascara: str = "dualsense") -> CoopManager:
    daemon = _make_daemon(primary_uniq=primario, primary_path=CAMINHOS[primario])
    daemon.config.gamepad_flavor = mascara
    daemon._maquina = maquina.MaquinaConfig.model_validate(DE_ANTES)
    return CoopManager(daemon)


def _mesa(monkeypatch: pytest.MonkeyPatch, *macs: str) -> None:
    _set_evdevs(monkeypatch, {m: CAMINHOS[m] for m in macs})


def test_o_arquivo_de_antes_se_le_e_o_campo_nao_vale(tmp_path: Path) -> None:
    _o_arquivo_de_antes(tmp_path)
    lida = maquina.carregar_maquina()
    assert lida.controles[MAC_P3].nome == "Azul", "o campo antigo levou o controle inteiro"
    assert MAC_P4 in lida.controles
    assert "apoia" not in maquina.ControleDeclarado.model_fields
    assert "apoia" not in json.dumps(lida.model_dump(mode="json"))


@pytest.mark.parametrize("declarado", [
    {"controles": {MAC_P3: {"nome": "Verde"}}},
    {"controles": {MAC_P2: {"apoia": MAC_P1, "nome": "Novo"}}},
])
def test_a_gravacao_seguinte_tira_o_campo_do_disco(
    tmp_path: Path, declarado: dict[str, Any],
) -> None:
    """Prova da D-0212-O-APOIO-SAI-DO-PRODUTO: o campo antigo não se regrava."""
    arquivo = _o_arquivo_de_antes(tmp_path)

    class _Servidor(IpcHandlersMixin):
        daemon: Any = SimpleNamespace(_maquina=maquina.MaquinaConfig(), _native_mode=False)

    resposta = asyncio.run(_Servidor()._handle_machine_declare({"maquina": declarado}))
    assert resposta == {"ok": True}, "o campo antigo fez a gravação descartar os controles"
    assert "apoia" not in json.dumps(_Servidor.daemon._maquina.model_dump(mode="json"))
    gravado = json.loads(arquivo.read_text(encoding="utf-8"))["controles"]
    assert "apoia" not in json.dumps(gravado), gravado
    (chave, campos), = declarado["controles"].items()
    assert gravado[chave]["nome"] == campos["nome"]
    assert gravado[MAC_P3]["nome"] in ("Azul", "Verde")


@pytest.mark.parametrize("mascara", MASCARAS)
@pytest.mark.parametrize("ordem", ORDENS)
def test_todo_controle_ligado_e_um_jogador(
    ordem: tuple[str, ...], mascara: str, patched: None,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prova da D-0212-O-APOIO-SAI-DO-PRODUTO, que revoga a
    D-2911-UM-SEGUNDO-CONTROLE-APOIA-O-MESMO-JOGADOR."""
    _mesa(monkeypatch, *ordem)
    mgr = _manager(ordem[0], mascara)
    mgr.sync()
    mgr.sync()
    assert set(mgr._players) == set(ordem[1:])
    assert all(j.vpad is not None and j.vpad.started for j in mgr._players.values())
    assert [v.flavor for v in _FakeVpad.created] == [mascara] * 3
    assert mgr.player_count() == 4
    itens = mgr.mesa()
    assert {i["uniq"] for i in itens} == set(ordem)
    assert sorted(i["player"] for i in itens) == [1, 2, 3, 4]
    assert not [i for i in itens if "apoiado_por" in i]


@pytest.mark.parametrize("mascara", MASCARAS)
def test_o_controle_que_sai_e_volta_segue_jogador(
    mascara: str, patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    mgr = _manager(MAC_P1, mascara)
    for presentes in ((MAC_P1, MAC_P3), (MAC_P1,), (MAC_P1, MAC_P3)):
        _mesa(monkeypatch, *presentes)
        mgr.sync()
        assert set(mgr._players) == set(presentes[1:])
    assert mgr._players[MAC_P3].vpad is not None


def test_a_entrada_de_um_nao_soma_a_do_outro(
    patched: None, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    _mesa(monkeypatch, MAC_P1, MAC_P2, MAC_P4)
    mgr = _manager(MAC_P1)
    mgr.sync()
    leituras = {
        MAC_P2: EvdevSnapshot(l2_raw=30, r2_raw=0, lx=140, ly=20, rx=128, ry=128,
                              buttons_pressed=frozenset({"cross"})),
        MAC_P4: EvdevSnapshot(l2_raw=0, r2_raw=200, lx=250, ly=60, rx=0, ry=128,
                              buttons_pressed=frozenset({"circle"})),
    }
    for mac, leitura in leituras.items():
        mgr._players[mac].reader.snap = leitura
    mgr.forward_all()
    for mac, leitura in leituras.items():
        pad = mgr._players[mac].vpad
        assert pad.buttons[-1] == leitura.buttons_pressed
        assert (pad.analog[-1]["lx"], pad.analog[-1]["l2"], pad.analog[-1]["r2"]) == (
            leitura.lx, leitura.l2_raw, leitura.r2_raw)


def test_nem_o_servico_nem_a_tela_tem_nome_ou_gesto_do_apoio() -> None:
    for dono in (CoopManager, gp, maquina, a08):
        nomes = [n for n in dir(dono) if "apoi" in n.lower()]
        assert not nomes, f"{getattr(dono, '__name__', dono)} ainda tem {nomes}"
    assert not [g for g in pacotes.GESTOS if "apoi" in g[1]]
    servico = RAIZ / "src/hefesto_dualsense4unix/daemon"
    for arquivo in ("ipc_server.py", "ipc_handlers.py", "state_full.py"):
        caminho = next(servico.rglob(arquivo), None)
        if caminho is not None:
            assert "apoi" not in caminho.read_text(encoding="utf-8").lower(), arquivo
    for publicado in (False, True):
        pagina = onde.pagina("08-conexoes.html", publicado=publicado).read_text(encoding="utf-8")
        assert "apoi" not in pagina.lower(), "o apoio voltou à página da 08"
