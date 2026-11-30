"""O-NOME-DE-QUEM-JOGA-SE-GRAVA-NO-CONTROLE-DO-CABO-E-SEM-BLUETOOTH-01 (30/11/2026).

O nome do jogador mora no `maquina.json`, por endereço, e vale no cabo e sem Bluetooth; o `Alias`
do BlueZ é o espelho (escrito junto quando o BlueZ conhece o aparelho) e a herança. Prova da
D-3011-O-NOME-DE-QUEM-JOGA-MORA-NO-MAQUINA-JSON, que mantém a D-0810-O-NOME-DO-JOGADOR-TEM-UM-DONO.
MORDIDAS: `nomes_dos_donos` só com o BlueZ reprova o do cabo e o do `maquina.json` primeiro; a
escrita só no `Alias` (com a recusa do BlueZ) no `dono_renomear` reprova o do cabo; sem o `if` do
controle no `aparelho_renomear`, reprova o da lista do rádio; o apagar que esquece antes do
espelho reprova o da recusa do BlueZ.
"""
from __future__ import annotations

import time
import types
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.interface.pacotes import (
    Contexto,
    a08_conexoes,
    em_fundo,
    nome_do_jogador,
)
from hefesto_dualsense4unix.utils import maquina

CABO = "aa:bb:cc:00:00:01"
RADIO = "aa:bb:cc:00:00:02"
SINTETIZADO = "02:fe:cc:00:00:09"


@pytest.fixture(autouse=True)
def _lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    assert str(maquina.caminho_da_maquina()).startswith(str(tmp_path))
    monkeypatch.setattr(nome_do_jogador, "_DA_MAQUINA", None)
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(em_fundo, "_FUNDO_EM_VOO", set())
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", True)
    monkeypatch.setattr(a08_conexoes, "_DECLARACAO", None)
    monkeypatch.setattr(a08_conexoes, "_SELO_DA_DECLARACAO", None)


def _sem_bluetooth() -> None:
    """O computador sem adaptador, ou com o BlueZ parado: a leitura do fundo não traz nada."""
    em_fundo._FUNDO["bluez"] = (time.monotonic() + 1e6, None)


def _bluez_com(aliases: dict[str, str]) -> None:
    aparelhos = tuple(
        types.SimpleNamespace(nome=nome, endereco=uniq.upper(), conectado=True,
                              icone="input-gaming", classe=None, modalias="")
        for uniq, nome in aliases.items())
    em_fundo._FUNDO["bluez"] = (time.monotonic() + 1e6, ((), aparelhos))


def _o_bluez_nao_conhece(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    """O `_alias_do_aparelho` de verdade recusa assim quando o BlueZ não tem o endereço."""
    chamadas: list[tuple[str, str]] = []

    def recusa(endereco: str, nome: str) -> Any:
        chamadas.append((endereco, nome))
        raise RuntimeError("o Bluetooth do sistema não achou este aparelho agora")

    monkeypatch.setattr(a08_conexoes, "_alias_do_aparelho", recusa)
    return chamadas


def _o_bluez_conhece(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    chamadas: list[tuple[str, str]] = []

    def escreve(endereco: str, nome: str) -> Any:
        chamadas.append((endereco, nome))
        return types.SimpleNamespace(feita=True)

    monkeypatch.setattr(a08_conexoes, "_alias_do_aparelho", escreve)
    return chamadas


def _ctx() -> Contexto:
    return Contexto(state={}, mesa=[], conectados=[], estados={})


def _renomear(uniq: str, valor: str) -> None:
    a08_conexoes.dono_renomear(_ctx(), {"uniq": uniq, "valor": valor}, None)


def _guardados() -> dict[str, str]:
    return maquina.nomes_dos_controles(maquina.carregar_maquina())


def test_o_controle_do_cabo_sem_bluetooth_recebe_nome(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prova da D-3011-O-NOME-DE-QUEM-JOGA-MORA-NO-MAQUINA-JSON: sem BlueZ, o nome vale."""
    _sem_bluetooth()
    _o_bluez_nao_conhece(monkeypatch)

    _renomear(CABO, "lia")

    assert _guardados() == {"aabbcc000001": "Lia"}
    assert nome_do_jogador.nomes_dos_donos() == {nome_do_jogador.mac(CABO): "Lia"}


def test_o_bluez_que_nao_conhece_o_aparelho_nao_recusa_o_nome(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """O gesto não devolve mais a frase de Bluetooth para o controle que está no cabo."""
    _bluez_com({})
    chamadas = _o_bluez_nao_conhece(monkeypatch)

    _renomear(CABO, "Lia")

    assert chamadas == [(CABO.upper(), "Lia")]
    assert _guardados() == {"aabbcc000001": "Lia"}


def test_com_o_aparelho_no_bluez_o_alias_e_escrito_tambem(
        monkeypatch: pytest.MonkeyPatch) -> None:
    _bluez_com({RADIO: "DualSense Wireless Controller"})
    chamadas = _o_bluez_conhece(monkeypatch)

    _renomear(RADIO, "ana")

    assert chamadas == [(RADIO.upper(), "Ana")]
    assert _guardados() == {"aabbcc000002": "Ana"}


def test_o_nome_so_no_alias_continua_lido_sem_nada_no_maquina_json() -> None:
    """A herança: o que existia só no BlueZ vale, sem migração que apague."""
    _bluez_com({RADIO: "sala"})

    assert _guardados() == {}
    assert nome_do_jogador.nomes_dos_donos() == {nome_do_jogador.mac(RADIO): "Sala"}


def test_o_maquina_json_vale_mais_que_o_alias() -> None:
    assert maquina.gravar_o_nome_do_controle(RADIO, "Ana")
    _bluez_com({RADIO: "Antigo"})

    assert nome_do_jogador.nomes_dos_donos() == {nome_do_jogador.mac(RADIO): "Ana"}


def test_apagar_o_nome_esquece_no_maquina_json_e_devolve_o_alias_de_fabrica(
        monkeypatch: pytest.MonkeyPatch) -> None:
    assert maquina.gravar_o_nome_do_controle(CABO, "Lia")
    _sem_bluetooth()
    chamadas = _o_bluez_conhece(monkeypatch)

    _renomear(CABO, "")

    assert _guardados() == {}
    assert chamadas == [(CABO.upper(), "")]
    assert nome_do_jogador.nomes_dos_donos() == {}


def test_apagar_com_o_bluez_que_conhece_e_recusa_guarda_o_nome_e_diz_a_recusa(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """O `Alias` herdado voltaria a ser o nome: o gesto recusa e nada muda no `maquina.json`."""
    assert maquina.gravar_o_nome_do_controle(RADIO, "Ana")
    _bluez_com({RADIO: "Ana"})
    chamadas: list[tuple[str, str]] = []

    def recusa(endereco: str, nome: str) -> Any:
        chamadas.append((endereco, nome))
        return types.SimpleNamespace(feita=False)

    monkeypatch.setattr(a08_conexoes, "_alias_do_aparelho", recusa)

    with pytest.raises(RuntimeError, match="não gravou o nome novo"):
        _renomear(RADIO, "")

    assert chamadas == [(RADIO.upper(), "")]
    assert _guardados() == {"aabbcc000002": "Ana"}


def test_apagar_sem_bluetooth_esquece_no_maquina_json(monkeypatch: pytest.MonkeyPatch) -> None:
    assert maquina.gravar_o_nome_do_controle(CABO, "Lia")
    _sem_bluetooth()
    _o_bluez_nao_conhece(monkeypatch)

    _renomear(CABO, "")

    assert _guardados() == {}
    assert nome_do_jogador.nomes_dos_donos() == {}


def test_os_quatro_controles_misturados_tem_cada_um_o_seu_nome(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """P1 a P4, cabo e rádio na mesma mesa: dar nome a um não mexe no dos outros."""
    p1, p2, p3, p4 = (f"aa:bb:cc:00:00:1{n}" for n in range(1, 5))
    _bluez_com({p2: "Bia", p3: "Antigo"})
    assert maquina.gravar_o_nome_do_controle(p3, "Caio")
    chamadas = _o_bluez_conhece(monkeypatch)

    _renomear(p1, "ana")
    _renomear(p4, "Duda")

    assert chamadas == [(p1.upper(), "Ana"), (p4.upper(), "Duda")]
    assert nome_do_jogador.nomes_dos_donos() == {
        nome_do_jogador.mac(p1): "Ana", nome_do_jogador.mac(p2): "Bia",
        nome_do_jogador.mac(p3): "Caio", nome_do_jogador.mac(p4): "Duda"}
    assert _guardados() == {"aabbcc000011": "Ana", "aabbcc000013": "Caio", "aabbcc000014": "Duda"}


def test_o_mesmo_nome_nao_grava_de_novo(monkeypatch: pytest.MonkeyPatch) -> None:
    _sem_bluetooth()
    chamadas = _o_bluez_nao_conhece(monkeypatch)
    _renomear(CABO, "Lia")
    _renomear(CABO, "Lia")
    assert chamadas == [(CABO.upper(), "Lia")]


def test_o_endereco_sintetizado_recusa_com_a_frase_do_nome(
        monkeypatch: pytest.MonkeyPatch) -> None:
    _sem_bluetooth()
    _o_bluez_nao_conhece(monkeypatch)
    with pytest.raises(RuntimeError, match="o nome não foi gravado"):
        _renomear(SINTETIZADO, "Lia")
    assert _guardados() == {}


def test_o_nome_do_controle_na_lista_do_radio_tambem_grava_no_maquina_json(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """O `aparelho-renomear` do controle não deixa o nome velho do `maquina.json` à frente."""
    _bluez_com({RADIO: "Velho"})
    assert maquina.gravar_o_nome_do_controle(RADIO, "Velho")
    chamadas = _o_bluez_conhece(monkeypatch)
    monkeypatch.setattr(a08_conexoes, "_CENA_NA_TELA", {"aparelhos": [
        {"id": RADIO, "tipo": "controle", "nome": "Velho"}]})

    a08_conexoes.aparelho_renomear(_ctx(), {"alvo": RADIO, "valor": "novo"}, None)

    assert chamadas == [(RADIO.upper(), "Novo")]
    assert _guardados() == {"aabbcc000002": "Novo"}


def test_a_lista_do_radio_diz_o_nome_do_maquina_json_para_quem_o_bluez_nao_nomeia() -> None:
    """As listas da Conexões leem por `nomes_dos_aparelhos`: o controle sem Alias tem o nome."""
    assert maquina.gravar_o_nome_do_controle(CABO, "Lia")
    aparelho = types.SimpleNamespace(nome="DualSense Wireless Controller", endereco=CABO.upper(),
                                     conectado=True, icone="input-gaming", classe=None,
                                     modalias="")

    assert nome_do_jogador.nomes_dos_aparelhos((aparelho,)) == {nome_do_jogador.mac(CABO): "Lia"}


def test_o_leitor_do_maquina_json_relê_quando_o_arquivo_muda() -> None:
    assert maquina.gravar_o_nome_do_controle(CABO, "Lia")
    assert nome_do_jogador.nomes_da_maquina() == {nome_do_jogador.mac(CABO): "Lia"}
    assert maquina.gravar_o_nome_do_controle(CABO, "Bia")
    assert nome_do_jogador.nomes_da_maquina() == {nome_do_jogador.mac(CABO): "Bia"}


def test_o_controle_desligado_do_adaptador_diz_o_nome_do_maquina_json() -> None:
    """A lista «desligados» da Conexões: o nome que só mora no `maquina.json` chega à linha."""
    assert maquina.gravar_o_nome_do_controle(RADIO, "Lia")
    aparelho = types.SimpleNamespace(
        nome="DualSense Wireless Controller", endereco=RADIO.upper(), conectado=False,
        pareado=True, adaptador="/org/bluez/hci0", icone="input-gaming", classe=None,
        modalias="")

    linhas = a08_conexoes._os_desligados((aparelho,), {"/org/bluez/hci0": "lugar-1"}, [])

    assert [(linha["tipo"], linha["nome"]) for linha in linhas] == [("controle", "Lia")]
