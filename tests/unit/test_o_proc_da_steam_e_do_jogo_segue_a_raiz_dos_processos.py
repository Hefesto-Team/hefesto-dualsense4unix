from __future__ import annotations

import builtins
import io
import os
import shutil
import signal
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import quem_o_jogo_le as qjl
from hefesto_dualsense4unix.integrations import quem_segura_o_pad as qsp
from hefesto_dualsense4unix.integrations import steam_launch_options as slo

PID_STEAM = "4100"
PID_JOGO = "4200"
PID_FILHO = "4300"


def _processo(raiz: Path, pid: str, *, comm: str, cmdline: str = "", environ: str = "",
              pai: int = 1) -> None:
    pasta = raiz / pid
    pasta.mkdir(parents=True)
    (pasta / "comm").write_text(comm + "\n", encoding="utf-8")
    (pasta / "cmdline").write_bytes(cmdline.replace(" ", "\0").encode() + b"\0")
    (pasta / "environ").write_bytes(environ.replace(" ", "\0").encode() + b"\0")
    (pasta / "status").write_text(f"Uid:\t{os.getuid()}\t{os.getuid()}\n", encoding="utf-8")
    (pasta / "stat").write_text(f"{pid} ({comm}) S {pai} 0 0 0\n", encoding="utf-8")


@pytest.fixture
def raiz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    pasta = tmp_path / "proc"
    pasta.mkdir()
    monkeypatch.setenv("HEFESTO_RAIZ_PROC", str(pasta))
    monkeypatch.setattr(qjl, "RAIZ_PROC", None)
    slo.invalidar_varredura_de_proc()
    return pasta


def _com_a_steam(raiz: Path) -> None:
    _processo(
        raiz, PID_STEAM, comm="steam",
        cmdline="/home/x/.steam/ubuntu12_32/steam -silent",
        environ=f"HOME={os.environ['HOME']}",
    )


def _com_o_jogo(raiz: Path) -> None:
    _processo(
        raiz, PID_JOGO, comm="game",
        cmdline="/x/reaper SteamLaunch AppId=4242 -- /x/game",
        environ="STEAM_COMPAT_DATA_PATH=/compat/4242",
    )


def test_a_steam_da_raiz_de_mentira_e_a_que_as_perguntas_veem(raiz: Path) -> None:
    assert slo.processos_da_steam() == []
    assert slo.steam_de_pe() is False
    _com_a_steam(raiz)

    achados = slo.processos_da_steam()
    assert [(x.pid, x.papel) for x in achados] == [(int(PID_STEAM), "cliente")]
    assert slo.steam_de_pe() is True
    assert slo.steam_running() is True
    assert [x.pid for x in slo.steam_deste_lar()] == [int(PID_STEAM)]
    assert slo.e_deste_lar(int(PID_STEAM)) is True


def test_o_fechar_da_steam_sinaliza_a_steam_da_raiz(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _com_a_steam(raiz)
    monkeypatch.setattr(shutil, "which", lambda *_a, **_k: None)
    tiros: list[tuple[int, int]] = []

    fechou = slo.stop_steam(dormir=lambda _s: None, sinalizar=lambda p, s: tiros.append((p, s)))

    assert fechou is False
    assert tiros == [(int(PID_STEAM), signal.SIGTERM), (int(PID_STEAM), signal.SIGKILL)]


def _espiar_o_proc_da_maquina(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    lidos: list[str] = []

    def anotando(original: Callable[..., Any]) -> Callable[..., Any]:
        def espiado(caminho: Any = ".", *args: Any, **kwargs: Any) -> Any:
            if isinstance(caminho, (str, os.PathLike)):
                texto = os.fspath(caminho)
                if isinstance(texto, str) and (texto == "/proc" or texto.startswith("/proc/")):
                    lidos.append(texto)
            return original(caminho, *args, **kwargs)

        return espiado

    monkeypatch.setattr(os, "listdir", anotando(os.listdir))
    monkeypatch.setattr(os, "scandir", anotando(os.scandir))
    monkeypatch.setattr(io, "open", anotando(io.open))
    monkeypatch.setattr(builtins, "open", anotando(builtins.open))
    return lidos


def test_a_raiz_vazia_nao_ve_a_steam_nem_o_jogo_de_quem_roda(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lidos = _espiar_o_proc_da_maquina(monkeypatch)

    assert slo.processos_da_steam() == []
    assert slo.steam_de_pe() is False
    assert slo.steam_deste_lar() == []
    assert slo.e_deste_lar(os.getpid()) is False
    assert slo.appids_de_jogo_vivos() == set()
    assert slo.stop_steam(dormir=lambda _s: None, sinalizar=lambda _p, _s: None) is True
    assert qjl.pids_de_jogo() == set()
    assert qjl.descendentes([1]) == []
    assert qjl.seguradores({1: str(raiz / "event0")}) == []
    assert qjl.por_que_conta(
        "jogo", "jogo", pid=os.getpid(), meu_pid=0, compositores=set
    ) == (True, "aplicativo aberto que lê o controle")
    assert qjl.ha_jogo_aberto(raiz_sys=str(raiz), raiz_dev=str(raiz)) is False
    assert lidos == [], sorted(set(lidos))


def test_o_jogo_da_raiz_de_mentira_e_o_que_a_pergunta_ve(raiz: Path) -> None:
    _com_o_jogo(raiz)

    assert slo.appids_de_jogo_vivos() == {4242}
    assert qjl.pids_de_jogo() == {int(PID_JOGO)}
    assert qjl.ha_jogo_aberto(raiz_sys=str(raiz), raiz_dev=str(raiz)) is True


def test_os_descendentes_se_contam_pela_raiz_de_mentira(raiz: Path) -> None:
    _com_o_jogo(raiz)
    _processo(raiz, PID_FILHO, comm="filho", pai=int(PID_JOGO))

    assert qjl.descendentes([int(PID_JOGO)]) == [int(PID_FILHO)]


def test_a_raiz_dada_a_mao_vale_mais_que_a_do_ambiente(raiz: Path, tmp_path: Path) -> None:
    _com_a_steam(raiz)
    outra = tmp_path / "outra"
    outra.mkdir()

    assert slo.steam_de_pe(outra) is False
    assert slo.processos_da_steam(outra) == []
    assert qjl.pids_de_jogo(outra) == set()
    assert slo.steam_de_pe() is True


def test_a_pergunta_do_jogo_aberto_nao_le_de_novo_o_ambiente_de_quem_ja_leu(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(qjl, "_LIDOS_POR_PROGRAMA", {})
    for n in range(40):
        _processo(raiz, str(5000 + n), comm="bash", environ=" ".join(f"V{i}=x" for i in range(30)))
        (raiz / str(5000 + n) / "exe").symlink_to("/usr/bin/bash")
    _com_o_jogo(raiz)
    lidos: list[str] = []
    bruto = qjl._bruto

    def contar(caminho: str) -> bytes:
        if caminho.endswith("environ"):
            lidos.append(caminho)
        return bruto(caminho)

    monkeypatch.setattr(qjl, "_bruto", contar)
    assert qjl.ha_jogo_aberto(raiz_sys=str(raiz), raiz_dev=str(raiz)) is True
    assert len(lidos) >= 41
    lidos.clear()
    assert qjl.ha_jogo_aberto(raiz_sys=str(raiz), raiz_dev=str(raiz)) is True
    assert qjl.pids_de_jogo() == {int(PID_JOGO)}
    assert all(f"/{PID_JOGO}/" in c for c in lidos), sorted(set(lidos))
    shutil.rmtree(raiz / PID_JOGO)
    (raiz / "5001" / "exe").unlink()
    (raiz / "5001" / "exe").symlink_to("/x/game")
    (raiz / "5001" / "environ").write_bytes(b"SteamGameId=4242\0")
    lidos.clear()
    assert qjl.pids_de_jogo() == set()
    assert qjl.ha_jogo_aberto(raiz_sys=str(raiz), raiz_dev=str(raiz)) is True
    assert [c for c in lidos if "/5001/" not in c] == []


def test_com_o_jogo_assinado_a_pergunta_nao_varre_os_descritores_de_todos(
    raiz: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(qjl, "_LIDOS_POR_PROGRAMA", {})
    hid = tmp_path / "sys/class/hidraw/hidraw7/device"
    hid.mkdir(parents=True)
    (hid / "uevent").write_text("HID_PHYS=hefesto-vpad-1\nHID_UNIQ=02:fe:00:00:00:01\n")
    (tmp_path / "dev").mkdir()
    (tmp_path / "dev/hidraw7").write_bytes(b"")
    _processo(raiz, "5000", comm="retroarch", cmdline="/usr/bin/retroarch -L snes9x")
    (raiz / "5000/cgroup").write_text("0::/user.slice/app.slice/app-r-1.scope\n")
    (raiz / "5000/fd").mkdir()
    (raiz / "5000/fd/3").symlink_to(tmp_path / "dev/hidraw7")
    varridas: list[str] = []
    varrer = qjl._varrer

    def contar(alvos: dict[int, str], raiz_proc: str, todos: bool) -> Any:
        varridas.append(raiz_proc)
        return varrer(alvos, raiz_proc, todos)

    monkeypatch.setattr(qjl, "_varrer", contar)
    raizes = {"raiz_proc": str(raiz), "raiz_sys": str(tmp_path / "sys"),
              "raiz_dev": str(tmp_path / "dev")}
    assert qjl.ha_jogo_aberto(**raizes) is True
    assert varridas == [str(raiz)]
    _com_o_jogo(raiz)
    varridas.clear()
    assert qjl.ha_jogo_aberto(**raizes) is True
    assert varridas == []


def _com_descritor(raiz: Path, pid: str, alvo: Path, *, comm: str = "bash") -> None:
    _processo(raiz, pid, comm=comm)
    (raiz / pid / "fd").mkdir()
    (raiz / pid / "fd" / "3").symlink_to(alvo)


def _relogio_de_um_segundo_por_leitura(monkeypatch: pytest.MonkeyPatch) -> None:
    agora = [0.0]

    def relogio() -> float:
        agora[0] += 1.0
        return agora[0]

    monkeypatch.setattr(qjl, "time", SimpleNamespace(monotonic=relogio))
    monkeypatch.setattr(qjl, "ORCAMENTO_DA_VARREDURA_S", 2.5)


def test_a_varredura_que_estoura_o_prazo_diz_onde_parou_e_retoma_dali(
    raiz: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no = tmp_path / "hidraw9"
    no.write_text("", encoding="utf-8")
    for pid in ("10", "20", "30", "40"):
        _com_descritor(raiz, pid, no)
    alvos = {no.stat().st_ino: str(no)}
    _relogio_de_um_segundo_por_leitura(monkeypatch)
    parou: list[int] = []
    primeira, inteira = qjl._varrer(alvos, str(raiz), True, 0, parou)
    assert ([s.pid for s in primeira], inteira, parou) == ([10, 20], False, [30])
    segunda, inteira = qjl._varrer(alvos, str(raiz), True, parou[0], [])
    assert ([s.pid for s in segunda], inteira) == ([30, 40], True)


class _VigiaQuieto:
    def mexeram(self, alvos: dict[int, str]) -> bool:
        return False


def test_quem_segura_os_pads_completa_a_resposta_na_pergunta_seguinte(
    raiz: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no = tmp_path / "hidraw9"
    no.write_text("", encoding="utf-8")
    outro = tmp_path / "arquivo"
    outro.write_text("", encoding="utf-8")
    for pid in ("10", "20", "30"):
        _com_descritor(raiz, pid, outro)
    _com_descritor(raiz, "40", no, comm="jogo.exe")
    pads = {"p1": SimpleNamespace(mac="02:fe:00:00:00:01", name="pad")}
    opcoes = {
        "raiz_proc": str(raiz),
        "resolver": lambda uniq, **_k: {"hidraw": str(no), "hidraw_ino": no.stat().st_ino},
        "raiz_dev": str(tmp_path),
        "meu_pid": 1,
    }
    _relogio_de_um_segundo_por_leitura(monkeypatch)
    ditos: list[dict[str, int]] = []
    monkeypatch.setattr(qsp, "_diz_quem_aprovou",
                        lambda achados, *_a: ditos.append({d: s.pid for d, s in achados.items()}))
    quem = qsp.QuemSeguraOsPads(vigia=_VigiaQuieto())
    assert quem(pads, **opcoes) == {}
    assert ditos == []
    resposta = quem(pads, **opcoes)
    assert {dono: s.pid for dono, s in resposta.items()} == {"p1": 40}
    assert quem(pads, **opcoes) == resposta
    assert ditos == [{"p1": 40}]


def test_a_memoria_dos_pads_soma_os_pedacos_e_so_fecha_no_ultimo(
    raiz: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no = tmp_path / "hidraw9"
    no.write_text("", encoding="utf-8")
    for pid in ("10", "20", "30", "40"):
        _com_descritor(raiz, pid, no)
    alvos = {no.stat().st_ino: str(no)}
    _relogio_de_um_segundo_por_leitura(monkeypatch)
    memoria = qjl._MemoriaDosPads()
    monkeypatch.setattr(memoria, "_mexeram", lambda _alvos: False)
    achados, inteira = memoria.varrer(alvos, str(raiz))
    assert ([s.pid for s in achados], inteira) == ([10, 20], False)
    achados, inteira = memoria.varrer(alvos, str(raiz))
    assert ([s.pid for s in achados], inteira) == ([10, 20, 30, 40], True)
    assert memoria.varrer(alvos, str(raiz)) == (achados, True)
