"""Quem segura o hidraw se sabe pelo ``inotify`` do nó, não varrendo o ``/proc`` no relógio.

QUEM-SEGURA-O-HIDRAW-SE-SABE-PELO-INOTIFY-01. Medido em 06/12/2026: cada varredura de todo
``/proc/*/fd`` custa 300 a 700 ms; a vigia varria a cada 0,5 s com o nó aberto ao usuário (todo
PC sem o broker), a sentinela a cada volta da reconexão, e o ``controller.list`` da janela a cada
pedido (100 a 1.723 ms). Os três fregueses perguntam ao ``VigiaDosNos``, um cada.

MORDIDAS: o ``INTERVALO_DA_SONDA_SEM_INOTIFY_S`` de volta a 0,5; o ``abertos_sem_dono`` de volta
ao ``vigilante``; o portão do ``vigia`` tirado da sentinela; a ``MemoriaDaSteam`` varrendo a cada
pergunta; e o ``vigia_dos_nos`` devolvendo uma instância só.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import escritor_cru as ec
from hefesto_dualsense4unix.daemon import connection as cn
from hefesto_dualsense4unix.integrations.quem_segura_o_pad import VigiaDosNos

NO = "/dev/hidraw71"
NO_2 = "/dev/hidraw72"
STEAM = 4242


class _Mesa:
    def __init__(self) -> None:
        self.donos: dict[str, list[int]] = {}
        self.abertos: set[str] = {NO, NO_2}
        self.sondas: list[list[str]] = []
        self.evento = False

    def sonda(self, nos: Any) -> dict[str, list[int]]:
        self.sondas.append(sorted(nos))
        return {n: list(p) for n, p in self.donos.items() if n in set(nos) and p}

    def mexeram(self, _alvos: dict[int, str]) -> bool:
        mexeu, self.evento = self.evento, False
        return mexeu

    def abrir(self, no: str, pid: int) -> None:
        self.donos.setdefault(no, []).append(pid)
        self.evento = True


def _firma(no: str) -> tuple[int, int]:
    return (int(no.rsplit("hidraw", 1)[-1]), 0)


def _vigia(mesa: _Mesa, *, com_inotify: bool = True) -> ec.VigiaDoSequestro:
    return ec.VigiaDoSequestro(
        sonda=mesa.sonda, alcancavel=lambda n: n in mesa.abertos, vivo=lambda _p: True,
        firma=_firma, vigia=mesa if com_inotify else None,
    )


def _passos(vigia: ec.VigiaDoSequestro, n: int, passo_s: float, desde: float = 0.0) -> None:
    for i in range(n):
        agora = desde + i * passo_s
        vigia.passo([NO], agora, sondar=vigia.quer_sondar([NO], agora))


def test_o_no_aberto_sem_dono_varre_uma_vez_e_depois_so_no_evento() -> None:
    """O PC sem o broker: o nó ``rw`` sem dono não deixa a vigia vigilante nem varrendo."""
    mesa = _Mesa()
    vigia = _vigia(mesa)
    _passos(vigia, 10, 0.5)
    assert len(mesa.sondas) == 1
    assert vigia.vigilante is False
    mesa.abrir(NO, STEAM)
    _passos(vigia, 1, 0.5, desde=5.0)
    assert len(mesa.sondas) == 2
    assert vigia.vigilante is True
    assert vigia.sequestrados == {NO: (STEAM,)}


def test_sem_inotify_o_relogio_e_a_rede_de_5_s() -> None:
    mesa = _Mesa()
    vigia = _vigia(mesa, com_inotify=False)
    _passos(vigia, 20, 0.5)
    assert len(mesa.sondas) == 2, mesa.sondas
    assert vigia.vigilante is False


def _sentinela(mesa: _Mesa, **ajustes: Any) -> ec.SentinelaDeEscritorCru:
    return ec.SentinelaDeEscritorCru(sonda=mesa.sonda, vigia=mesa, firma=_firma, **ajustes)


def test_a_volta_da_reconexao_pergunta_ao_vigia_antes_de_varrer() -> None:
    mesa = _Mesa()
    sentinela = _sentinela(mesa)
    for i in range(10):
        sentinela.sondar([NO], float(i), forcar=True)
    assert len(mesa.sondas) == 1
    mesa.abrir(NO, STEAM)
    veredito, novos = sentinela.sondar([NO], 11.0, forcar=True)
    assert len(mesa.sondas) == 2 and novos == (NO,) and veredito.segurado(NO)
    sentinela.sondar([NO, NO_2], 12.0, forcar=True)
    assert len(mesa.sondas) == 3, "o nó novo na mesa não varreu"


def test_o_evento_dentro_da_validade_espera_e_nao_se_perde() -> None:
    mesa = _Mesa()
    sentinela = _sentinela(mesa, validade_s=5.0)
    sentinela.sondar([NO], 0.0)
    mesa.abrir(NO, STEAM)
    sentinela.sondar([NO], 1.0)
    assert len(mesa.sondas) == 1
    _veredito, novos = sentinela.sondar([NO], 6.0)
    assert len(mesa.sondas) == 2 and novos == (NO,)


def test_a_varredura_que_estourou_o_orcamento_nao_vira_foto_guardada() -> None:
    mesa = _Mesa()

    def truncada(nos: Any) -> dict[str, list[int]]:
        ec.CONTAGEM["truncadas"] += 1
        return mesa.sonda(nos)

    sentinela = ec.SentinelaDeEscritorCru(sonda=truncada, vigia=mesa, firma=_firma)
    sentinela.sondar([NO], 0.0, forcar=True)
    sentinela.sondar([NO], 1.0, forcar=True)
    assert len(mesa.sondas) == 2


class _MesaDaSteam:
    def __init__(self) -> None:
        self.nos = [NO]
        self.pids = [STEAM]
        self.varreduras = 0
        self.inteira = True
        self.evento = False

    def mexeram(self, _alvos: dict[int, str]) -> bool:
        mexeu, self.evento = self.evento, False
        return mexeu

    def varrer(self, pids: Any, _agora: float) -> tuple[dict[str, list[int]], bool]:
        self.varreduras += 1
        return {NO: list(pids)}, self.inteira

    def memoria(self) -> ec.MemoriaDaSteam:
        return ec.MemoriaDaSteam(
            self, ficha=lambda: (1, 1, 1, 1), nos=lambda: list(self.nos),
            pids=lambda **_k: list(self.pids), varrer=self.varrer, firma=_firma,
        )


def test_a_memoria_da_steam_varre_so_depois_do_evento() -> None:
    mesa = _MesaDaSteam()
    memoria = mesa.memoria()
    for _ in range(10):
        assert memoria() == {NO: [STEAM]}
    assert mesa.varreduras == 1
    mesa.evento = True
    memoria()
    assert mesa.varreduras == 2
    mesa.pids = [STEAM, STEAM + 1]
    memoria()
    memoria()
    assert mesa.varreduras == 3
    mesa.inteira = False
    mesa.evento = True
    memoria()
    memoria()
    assert mesa.varreduras == 5, "a varredura que estourou o orçamento virou resposta guardada"


@pytest.mark.parametrize("vazio", ["nos", "pids"])
def test_sem_hidraw_ou_sem_steam_nada_se_varre(vazio: str) -> None:
    mesa = _MesaDaSteam()
    setattr(mesa, vazio, [])
    memoria = mesa.memoria()
    for _ in range(5):
        assert memoria() == {}
    assert mesa.varreduras == 0


def test_o_controller_list_le_a_memoria(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaDaSteam()
    monkeypatch.setattr(ec, "_MEMORIA_DA_STEAM", mesa.memoria())
    for _ in range(5):
        assert ec.holders_de_hidraw() == {NO: [STEAM]}
        assert ec.holders_de_hidraw([NO_2]) == {}
    assert mesa.varreduras == 1


def test_cada_fregues_tem_o_seu_vigia(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cn._ode, "dono_armado", lambda: None)
    assert cn.vigia_dos_nos() is None
    monkeypatch.setattr(cn._ode, "dono_armado", lambda: SimpleNamespace())
    um, outro = cn.vigia_dos_nos(), cn.vigia_dos_nos()
    assert isinstance(um, VigiaDosNos) and um is not outro
    daemon = SimpleNamespace(_sentinela_de_escritor_cru=None, _vigia_do_sequestro=None)
    assert cn.sentinela_de_escritor_cru_de(daemon)._vigia is not None
    assert cn.vigia_do_sequestro_de(daemon)._vigia is not None


class _LibcSemInotify:
    def inotify_init1(self, _flags: int) -> int:
        return -1


def test_sem_inotify_para_o_vigia_o_fregues_fica_no_relogio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O teto de instâncias do ``inotify`` estourado: o vigia cego diria «mexeu» a cada pergunta
    e a vigia varreria a cada fatia; sem vigia, vale a rede de 5 s."""
    from hefesto_dualsense4unix.integrations import quem_segura_o_pad as qsp

    monkeypatch.setattr(cn._ode, "dono_armado", lambda: SimpleNamespace())
    monkeypatch.setattr(qsp, "VigiaDosNos", lambda: VigiaDosNos(libc=_LibcSemInotify()))
    assert cn.vigia_dos_nos() is None
    daemon = SimpleNamespace(_sentinela_de_escritor_cru=None, _vigia_do_sequestro=None)
    assert cn.vigia_do_sequestro_de(daemon)._vigia is None


def test_as_contas_das_varreduras_vao_ao_store(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.daemon.state_store import StateStore
    from hefesto_dualsense4unix.integrations import uhid_gamepad as ug

    monkeypatch.setitem(ec.CONTAGEM, "varreduras", 7)
    monkeypatch.setitem(ec.CONTAGEM, "varreduras_da_steam", 3)
    monkeypatch.setitem(ug.CONTAGEM, "queda_lenta", 2)
    daemon = SimpleNamespace(store=StateStore())
    for _ in range(2):
        cn._publicar_as_varreduras(daemon)
    contas = {c: daemon.store.counter(c) for c in (
        "escritor_cru.varreduras", "escritor_cru.varreduras_da_steam", "pad_usb.queda_lenta")}
    assert contas == {
        "escritor_cru.varreduras": 7, "escritor_cru.varreduras_da_steam": 3,
        "pad_usb.queda_lenta": 2,
    }


def test_um_open_de_verdade_chega_aos_tres_fregueses(tmp_path: Path) -> None:
    """``inotify`` real num arquivo: um ``open`` só, e cada freguês varre uma vez a mais."""
    no = tmp_path / "hidraw9"
    no.write_bytes(b"")
    caminho = str(no)
    contas = {"sentinela": 0, "vigia": 0, "memoria": 0}

    def sonda(quem: str) -> Any:
        def contar(_nos: Any) -> dict[str, list[int]]:
            contas[quem] += 1
            return {}
        return contar

    def varrer(_pids: Any, _agora: float) -> tuple[dict[str, list[int]], bool]:
        contas["memoria"] += 1
        return {}, True

    sentinela = ec.SentinelaDeEscritorCru(sonda=sonda("sentinela"), vigia=VigiaDosNos())
    vigia = ec.VigiaDoSequestro(sonda=sonda("vigia"), vigia=VigiaDosNos())
    memoria = ec.MemoriaDaSteam(
        VigiaDosNos(), ficha=lambda: (1,), nos=lambda: [caminho], pids=lambda **_k: [STEAM],
        varrer=varrer,
    )

    def rodada(agora: float) -> None:
        sentinela.sondar([caminho], agora, forcar=True)
        vigia.passo([caminho], agora, sondar=vigia.quer_sondar([caminho], agora))
        memoria()

    for i in range(3):
        rodada(float(i))
    assert contas == {"sentinela": 1, "vigia": 1, "memoria": 1}
    with open(no, "rb"):
        pass
    for i in range(3, 6):
        rodada(float(i))
    assert contas == {"sentinela": 2, "vigia": 2, "memoria": 2}
