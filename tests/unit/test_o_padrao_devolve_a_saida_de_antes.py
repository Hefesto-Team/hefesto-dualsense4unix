"""O «Padrão» devolve a saída de antes; sem memória, a devolução é medida, não a primeira da lista.

Sequência medida em 02/12/2026: o HDMI era a saída padrão; «Canais sonoros apenas no DualSense» a
levou ao nó do controle; o HDMI sumiu e voltou e os controles saíram e voltaram; o «Padrão» deixou
a saída na S/PDIF sem nome, a primeira da lista. A devolução do serviço caía na primeira da lista e
a reposição gravava essa saída como a de antes. O servidor é o de mentira (lista curta, JSON com
porta e prioridade, saída padrão); a rota, o gesto e o subsistema são os reais.

MORDIDAS: a devolução que esquece a memória, ou a reposição que a grava, levam o «Padrão» à
S/PDIF; a devolução sem memória pela ordem da lista também.
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from hefesto_dualsense4unix.app import audio_saida
from hefesto_dualsense4unix.app.audio_saida import RotaDeSaida, saidas_de_volta
from hefesto_dualsense4unix.daemon.subsystems import alto_falante as af
from hefesto_dualsense4unix.integrations.alto_falante_bt import nome_do_sink

P = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")
SPDIF = "alsa_output.pci-0000_0b_00.4.iec958-stereo"
HDMI = "alsa_output.pci-0000_09_00.1.hdmi-stereo"
RADIO, CABO = "bt", "usb"

_PORTAS = {
    SPDIF: ("iec958-stereo-output", "availability unknown", 736),
    HDMI: ("hdmi-output-0", "available", 696),
}


class _Servidor:
    """A S/PDIF primeiro na lista e com a prioridade maior, como na máquina medida."""

    def __init__(self) -> None:
        self.padrao = HDMI
        self.sinks = [SPDIF, *(nome_do_sink(u) for u in P), HDMI]
        self.escritas: list[str] = []

    def _json(self) -> str:
        fora: list[dict[str, Any]] = []
        for i, nome in enumerate(self.sinks):
            porta, disponivel, prioridade = _PORTAS.get(nome, (None, "", 10))
            fora.append({
                "index": i, "name": nome, "state": "SUSPENDED",
                "properties": {"priority.session": str(prioridade)},
                "active_port": porta,
                "ports": [{"name": porta, "availability": disponivel}] if porta else [],
            })
        return json.dumps(fora)

    def __call__(self, argv: list[str]) -> str:
        if argv[:2] == ["pactl", "get-default-sink"]:
            return self.padrao + "\n"
        if argv[:4] == ["pactl", "list", "sinks", "short"]:
            return "".join(f"{i}\t{n}\tPipeWire\ts16le\tSUSPENDED\n"
                           for i, n in enumerate(self.sinks))
        if argv == ["pactl", "--format=json", "list", "sinks"]:
            return self._json()
        if argv[:2] == ["pactl", "set-default-sink"]:
            self.escritas.append(argv[2])
            if argv[2] in self.sinks:
                self.padrao = argv[2]
        return ""


class _Gerenciador:
    def __init__(self) -> None:
        self.nos: dict[str, Any] = {}

    def reconciliar(self, alvos: list[Any]) -> None:
        for controle in alvos:
            self.nos.setdefault(controle.uniq, object())


class _Mesa:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, transportes: tuple[str, ...],
                 memoria: str = "") -> None:
        self.servidor = _Servidor()
        self.memoria = memoria
        self.rota = RotaDeSaida(
            runner=self.servidor, ler_memoria=lambda: self.memoria,
            gravar_memoria=lambda sink: setattr(self, "memoria", sink))
        self.transportes = dict(zip(P, transportes, strict=True))
        self.na_lista: list[af.ControleNaLista] = []
        self.sub = af.AltoFalanteSubsystem(
            fonte_de_controles=lambda: self.na_lista, rota_de_saida=self.rota)
        self.gerenciador = _Gerenciador()
        for nome in ("_anotar_o_que_a_volta_viu", "_anotar_as_placas", "_anotar_o_pc_inteiro",
                     "_casar_as_pontes"):
            monkeypatch.setattr(self.sub, nome, lambda *_a: None)

    def lista(self, *fora: str) -> None:
        self.na_lista = [af.ControleNaLista(u, f"/dev/hidraw{i}", t)
                         for i, (u, t) in enumerate(self.transportes.items()) if u not in fora]
        self.sub._pontes = {c.uniq: object() for c in self.na_lista if c.transporte == RADIO}
        self.sub._nos_que_tocam = set(self.sub._pontes)

    def volta(self, vezes: int = 1) -> None:
        for _ in range(vezes):
            self.sub._reconciliar(self.gerenciador)

    def clicar(self, uniq: str, pc_inteiro: bool) -> audio_saida.DesfechoDaRota:
        if pc_inteiro:
            return audio_saida.mandar_o_som_do_pc(
                uniq, P, rota=self.rota, runner=self.servidor)
        return audio_saida.devolver_o_som_do_pc(
            de=uniq, uniqs_na_mesa=P, rota=self.rota, runner=self.servidor)


_MESAS = [(RADIO,) * 4, (CABO, RADIO, CABO, RADIO), (CABO,) * 4]


@pytest.mark.parametrize("transportes", _MESAS, ids=["radio", "misturada", "cabo"])
@pytest.mark.parametrize("dono", P, ids=["p1", "p2", "p3", "p4"])
def test_o_padrao_volta_ao_hdmi_depois_dos_controles_sairem_e_voltarem(
    monkeypatch: pytest.MonkeyPatch, transportes: tuple[str, ...], dono: str,
) -> None:
    """a sequência medida termina no HDMI."""
    mesa = _Mesa(monkeypatch, transportes)
    mesa.lista()
    mesa.volta()
    assert mesa.clicar(dono, pc_inteiro=True).ok
    assert mesa.servidor.padrao == nome_do_sink(dono) and mesa.memoria == HDMI

    mesa.servidor.sinks.remove(HDMI)
    mesa.lista(dono)
    mesa.volta(2)
    assert mesa.servidor.padrao == SPDIF, "o nó sem controle ficou com o som do PC"
    assert mesa.memoria == HDMI, "a devolução provisória apagou a saída de antes"

    mesa.servidor.sinks.append(HDMI)
    mesa.lista()
    mesa.volta()
    assert mesa.servidor.padrao == nome_do_sink(dono), "o controle voltou e o som não"
    assert mesa.memoria == HDMI, "a reposição gravou a saída provisória como a de antes"

    outros = [u for u in P if u != dono]
    mesa.lista(*outros)
    mesa.volta(3)
    mesa.lista()
    mesa.volta()
    assert mesa.servidor.padrao == nome_do_sink(dono)

    desfecho = mesa.clicar(dono, pc_inteiro=False)
    assert desfecho.ok, desfecho.motivo
    assert mesa.servidor.padrao == HDMI, (
        f"o «Padrão» deixou a saída em {mesa.servidor.padrao!r}, não na de antes")


@pytest.mark.parametrize("dono", P, ids=["p1", "p2", "p3", "p4"])
def test_sem_memoria_a_devolucao_vai_a_porta_ligada_e_nao_a_primeira_da_lista(
    monkeypatch: pytest.MonkeyPatch, dono: str,
) -> None:
    """sem memória, a porta ligada vence a lista."""
    mesa = _Mesa(monkeypatch, (RADIO,) * 4)
    mesa.servidor.padrao = nome_do_sink(dono)
    mesa.lista()
    mesa.volta()
    mesa.lista(dono)
    mesa.volta(2)
    assert mesa.servidor.padrao == HDMI, (
        f"a devolução foi a {mesa.servidor.padrao!r}, a primeira da lista")
    assert mesa.memoria == ""
    mesa.lista()
    mesa.volta()
    assert mesa.servidor.padrao == nome_do_sink(dono)
    assert mesa.memoria == "", "a reposição gravou a saída medida como a de antes"
    assert mesa.clicar(dono, pc_inteiro=False).ok
    assert mesa.servidor.padrao == HDMI, "o «Padrão» sem memória prendeu ou chutou a saída"


def test_a_medida_nunca_escolhe_a_porta_desligada_e_diz_o_criterio() -> None:
    """porta ligada, depois prioridade; desligada nunca."""
    servidor = _Servidor()
    curta = servidor(["pactl", "list", "sinks", "short"])
    no = nome_do_sink(P[0])
    medida = saidas_de_volta(curta, servidor._json(), no)
    assert medida == [(HDMI, "porta_disponivel"), (SPDIF, "prioridade")]
    desligado = servidor._json().replace('"available"', '"not available"')
    assert saidas_de_volta(curta, desligado, no) == [(SPDIF, "prioridade")]
    assert saidas_de_volta(curta, "", no) == [(SPDIF, "ordem_da_lista"), (HDMI, "ordem_da_lista")]
