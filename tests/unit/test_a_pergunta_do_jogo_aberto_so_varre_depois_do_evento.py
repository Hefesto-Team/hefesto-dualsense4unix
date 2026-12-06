"""«Há jogo aberto?» só varre os descritores do ``/proc`` depois do evento de um nó de pad.

Sprint A-VOLTA-DO-SOM-SO-DEPOIS-DO-EVENTO-01, item 1: a varredura dos pads virtuais se refaz só
quando o conjunto de nós muda, o ``inotify`` diz que alguém abriu ou fechou um deles, a anterior
estourou o orçamento ou um segurador guardado saiu (06/12/2026: 46 das 55 amostras do fio
``hefesto-som-sup`` estavam nessa varredura).

MORDIDAS: o ``_varrer`` direto no ``ha_jogo_aberto``; a memória sem o ``saiu``; guardar a
varredura que estourou o orçamento.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import quem_o_jogo_le as qjl

MEU_PID = 4242


class Mesa:
    """O ``/proc``, o ``/sys`` e o ``/dev`` de mentira, com nós de pad que o inotify vê."""

    def __init__(self, raiz: Path) -> None:
        self.raiz = raiz
        for parte in ("proc", "dev", "sys/class/hidraw", "sys/class/input", "run"):
            (raiz / parte).mkdir(parents=True, exist_ok=True)
        self.varreduras = 0

    def pad(self, n: int) -> Path:
        classe = self.raiz / "sys/class/hidraw" / f"hidraw{n}" / "device"
        classe.mkdir(parents=True)
        (classe / "uevent").write_text(f"HID_UNIQ=02:fe:00:00:00:0{n}\nHID_PHYS=hefesto-vpad-{n}\n")
        no = self.raiz / "dev" / f"hidraw{n}"
        no.write_bytes(b"")
        return no

    def tira_o_pad(self, n: int) -> None:
        shutil.rmtree(self.raiz / "sys/class/hidraw" / f"hidraw{n}")
        (self.raiz / "dev" / f"hidraw{n}").unlink()

    def processo(self, pid: int, comm: str, *nos: Path) -> None:
        pasta = self.raiz / "proc" / str(pid)
        (pasta / "fd").mkdir(parents=True)
        (pasta / "comm").write_text(comm + "\n")
        (pasta / "cmdline").write_bytes(f"/opt/{comm}/{comm}".encode() + b"\0")
        (pasta / "stat").write_text(f"{pid} ({comm}) S 1 {pid} {pid} 0\n")
        (pasta / "environ").write_bytes(b"")
        (pasta / "fd" / "0").symlink_to("/dev/null")
        for indice, no in enumerate(nos, start=3):
            (pasta / "fd" / str(indice)).symlink_to(no)
            with open(no, "rb"):
                pass

    def larga(self, pid: int, no: Path) -> None:
        for fd in (self.raiz / "proc" / str(pid) / "fd").iterdir():
            if fd.name != "0":
                fd.unlink()
        with open(no, "rb"):
            pass

    def pergunta(self) -> bool:
        return qjl.ha_jogo_aberto(meu_pid=MEU_PID)

    def pergunta_sem_memoria(self) -> bool:
        return qjl.ha_jogo_aberto(
            str(self.raiz / "proc"), str(self.raiz / "sys"), str(self.raiz / "dev"),
            meu_pid=MEU_PID,
        )


@pytest.fixture
def mesa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Mesa:
    mesa = Mesa(tmp_path)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.delenv("HEFESTO_RAIZ_PROC", raising=False)
    monkeypatch.setattr(qjl, "RAIZ_PROC", str(tmp_path / "proc"))
    monkeypatch.setattr(qjl, "RAIZ_SYS", str(tmp_path / "sys"))
    monkeypatch.setattr(qjl, "RAIZ_DEV", str(tmp_path / "dev"))
    monkeypatch.setattr(qjl, "RAIZ_RUNTIME", str(tmp_path / "run"))
    monkeypatch.setattr(qjl, "_MEMORIA", qjl._MemoriaDosPads())
    varrer = qjl._varrer

    def contando(*args: Any, **kwargs: Any) -> Any:
        mesa.varreduras += 1
        return varrer(*args, **kwargs)

    monkeypatch.setattr(qjl, "_varrer", contando)
    return mesa


def test_dez_perguntas_sem_evento_varrem_uma_vez_e_cada_evento_varre_de_novo(mesa: Mesa) -> None:
    no = mesa.pad(1)
    for _ in range(10):
        assert mesa.pergunta() is False
    assert mesa.varreduras == 1

    mesa.processo(9000, "forja", no)
    for _ in range(5):
        assert mesa.pergunta() is True
        assert mesa.pergunta_sem_memoria() is True
    assert mesa.varreduras == 2 + 5, "o IN_OPEN varre uma vez; a raiz explícita varre sempre"

    mesa.varreduras = 0
    outro = mesa.pad(2)
    for _ in range(5):
        assert mesa.pergunta() is True
    assert mesa.varreduras == 1, "o conjunto de nós mudou"

    mesa.larga(9000, no)
    for _ in range(5):
        assert mesa.pergunta() is False
        assert mesa.pergunta_sem_memoria() is False
    assert mesa.varreduras == 2 + 5, "o IN_CLOSE varre uma vez"

    mesa.varreduras = 0
    mesa.tira_o_pad(2)
    del outro
    for _ in range(3):
        assert mesa.pergunta() is False
    assert mesa.varreduras == 1


def test_o_segurador_que_sai_sem_fechar_o_no_varre_de_novo(mesa: Mesa) -> None:
    """O filho que herdou o descritor segura o nó quando o pai sai, e o nó não fecha."""
    no = mesa.pad(1)
    mesa.processo(9000, "forja", no)
    assert mesa.pergunta() is True
    mesa.processo(9001, "forja", no)
    mesa.pergunta()
    mesa.varreduras = 0
    shutil.rmtree(mesa.raiz / "proc" / "9000")
    for _ in range(5):
        assert mesa.pergunta() is True
    assert mesa.varreduras == 1
    shutil.rmtree(mesa.raiz / "proc" / "9001")
    for _ in range(5):
        assert mesa.pergunta() is False
    assert mesa.varreduras == 2


def test_a_varredura_que_estoura_o_orcamento_nao_se_guarda(
    mesa: Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa.pad(1)
    contando = qjl._varrer
    monkeypatch.setattr(qjl, "_varrer", lambda *a, **k: (contando(*a, **k)[0], False))
    for _ in range(3):
        assert mesa.pergunta() is True, "o «não sei» é jogo"
    assert mesa.varreduras == 3
    with pytest.raises(qjl.NaoSeiError):
        qjl.ha_jogo_aberto(meu_pid=MEU_PID, levanta_na_duvida=True)


def test_sem_inotify_varre_a_cada_pergunta(mesa: Mesa, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import quem_segura_o_pad as qsp

    surdo = qsp.VigiaDosNos(libc=SimpleNamespace(inotify_init1=lambda _f: -1))
    memoria = qjl._MemoriaDosPads()
    memoria._vigia = surdo
    monkeypatch.setattr(qjl, "_MEMORIA", memoria)
    no = mesa.pad(1)
    for _ in range(4):
        assert mesa.pergunta() is False
    mesa.processo(9000, "forja", no)
    assert mesa.pergunta() is True
    assert mesa.varreduras == 5


def test_a_resposta_e_a_mesma_do_caminho_sem_memoria_em_cada_passo(mesa: Mesa) -> None:
    no = mesa.pad(1)
    passos = [
        lambda: None,
        lambda: mesa.processo(9000, "forja", no),
        lambda: mesa.processo(9001, "cosmic-osk", no),
        lambda: mesa.larga(9000, no),
        lambda: shutil.rmtree(mesa.raiz / "proc" / "9001"),
        lambda: mesa.processo(9002, "wine64-preloader", no),
    ]
    for passo in passos:
        passo()
        assert mesa.pergunta() == mesa.pergunta_sem_memoria()
