"""As réguas do medidor do fio do pad (O-FIO-DO-PAD-TEM-UM-MEDIDOR-01).

Sem aparelho e sem serviço: eventos e fotos de ``/proc`` de mentira. Cada régua morde um erro
que já enganou uma medida (06/12/2026): o carimbo que dá a volta em u32, a deriva do relógio do
aparelho, o quadro depois do ``SYN_DROPPED`` com o carimbo velho, o cgroup estrangulado que não
se dizia, e a soma das trocas de contexto.
"""

from __future__ import annotations

import ast
import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

from hefesto_dualsense4unix.core.numeros_da_sony import HID_PHYS_DO_PAD, PREFIXO_DO_MAC_DO_PAD
from hefesto_dualsense4unix.integrations.pad_usb import SERIAL_PREFIXO

_INSTRUMENTO = Path(__file__).resolve().parents[2] / "scripts" / "ensaios" / "o_fio_do_pad.py"


def _carregar() -> ModuleType:
    spec = importlib.util.spec_from_file_location("o_fio_do_pad", _INSTRUMENTO)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["o_fio_do_pad"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


m = _carregar()


def _eventos(quadros: list[tuple[int, int]]) -> list[tuple[int, int, int, int]]:
    saida = []
    for t, carimbo in quadros:
        saida.append((t, m.EV_MSC, m.MSC_TIMESTAMP, carimbo))
        saida.append((t, m.EV_SYN, m.SYN_REPORT, 0))
    return saida


def test_o_carimbo_que_da_a_volta_em_u32_nao_inventa_atraso() -> None:
    inicio = (1 << 32) - 40_000
    lista = [(10_000_000 + i * 4000, (inicio + i * 4000) & 0xFFFFFFFF) for i in range(30)]
    assert m.desenrolar([0xFFFFFFF0, 0x10])[1] == 0x10 + (1 << 32)
    assert m.estatisticas(lista)["atraso_max_ms"] < 0.01


def test_a_deriva_do_relogio_do_aparelho_some_com_o_piso_por_janela() -> None:
    lista = []
    for i in range(15_000):
        t = i * 4000
        lista.append((5_000_000 + t, int(t * (1 - 50e-6)) & 0xFFFFFFFF))
    assert m.estatisticas(lista)["atraso_p99_ms"] < 0.2
    carimbos = m.desenrolar(c for _, c in lista)
    globais = sorted((t - c) / 1000 for (t, _), c in zip(lista, carimbos, strict=True))
    assert globais[int(len(globais) * 0.99)] - globais[0] > 2.0


def test_o_quadro_depois_do_syn_dropped_nao_entra_com_o_carimbo_velho() -> None:
    antes = _eventos([(1_000_000 + i * 4000, 500_000 + i * 4000) for i in range(10)])
    velho = 500_000 + 10 * 4000
    queda = [
        (1_040_000, m.EV_MSC, m.MSC_TIMESTAMP, velho),
        (1_040_000, m.EV_SYN, m.SYN_DROPPED, 0),
        (1_140_000, m.EV_MSC, m.MSC_TIMESTAMP, velho + 7_000),
        (1_140_000, m.EV_SYN, m.SYN_REPORT, 0),
    ]
    depois = _eventos([(1_144_000 + i * 4000, 644_000 + i * 4000) for i in range(10)])
    q = m.quadros(antes + queda + depois)
    assert q.descartados == 1
    assert len(q.lista) == 20
    assert q.sem_carimbo == 0, "o resto do quadro descartado não é quadro sem carimbo"
    assert m.estatisticas(q.lista)["atraso_max_ms"] < 0.01


def test_o_quadro_sem_carimbo_invalida_a_medida() -> None:
    sem_carimbo = (1_008_000, m.EV_SYN, m.SYN_REPORT, 0)
    eventos = [*_eventos([(1_000_000, 0), (1_004_000, 4000)]), sem_carimbo]
    r = m.medir({"/dev/input/event9": eventos}, {}, {})
    assert r["valida"] is False
    assert m.resumo(r)[0].startswith("MEDIDA INVÁLIDA")


def test_o_cgroup_estrangulado_poe_medida_invalida_na_primeira_linha() -> None:
    antes = {"/": "nr_throttled 0\n", "/limitado.slice": "nr_periods 100\nnr_throttled 5\n"}
    depois = {"/": "nr_throttled 0\n", "/limitado.slice": "nr_periods 200\nnr_throttled 90\n"}
    assert m.estrangulado(antes, depois) == {"/limitado.slice": 85}
    eventos = _eventos([(1_000_000 + i * 4000, i * 4000) for i in range(50)])
    r = m.medir({"/dev/input/event9": eventos}, antes, depois)
    linhas = m.resumo(r)
    assert linhas[0].startswith("MEDIDA INVÁLIDA") and "85" in linhas[0]
    limpo = m.resumo(m.medir({"/dev/input/event9": eventos}, antes, antes))
    assert limpo[0] == m.O_QUE_MEDE


def test_os_buracos_e_os_simultaneos() -> None:
    a = [(0, 0), (4000, 4000), (24_000, 24_000), (28_000, 28_000)]
    b = [(0, 0), (5000, 5000), (25_000, 25_000)]
    assert m.buracos(a) == [(4000, 20.0)]
    assert m.simultaneos({"a": m.buracos(a), "b": m.buracos(b)}) == [4000]
    assert m.simultaneos({"a": m.buracos(a), "b": []}) == []


def _foto(ticks: float, vol: float, invol: float, nome: str = "fio") -> dict[str, float | str]:
    return {"nome": nome, "ticks": ticks, "voluntarias": vol, "involuntarias": invol,
            "exec_ns": ticks * 1e7, "espera_ns": 0.0, "nice": 0.0}


def test_os_fios_somam_as_duas_trocas_e_aceitam_quem_nasce_e_quem_morre() -> None:
    antes = {"1": _foto(100, 1000, 100, "laco"), "2": _foto(5, 5, 5, "morreu")}
    depois = {"1": _foto(130, 1900, 400, "laco"), "3": _foto(10, 50, 0, "nasceu")}
    linhas = {x["nome"]: x for x in m.fios(antes, depois, 10.0, tiques_por_s=100)}
    assert linhas["laco"]["cpu_pct"] == 3.0
    assert linhas["laco"]["trocas_s"] == 120.0
    assert linhas["nasceu"]["cpu_pct"] == 1.0 and linhas["nasceu"]["nasceu_no_meio"] is True
    assert "morreu" not in linhas


def test_a_foto_dos_fios_le_o_proc_de_mentira(tmp_path: Path) -> None:
    tarefa = tmp_path / "77" / "task" / "78"
    tarefa.mkdir(parents=True)
    campos = ["S"] + ["0"] * 10 + ["30", "12"] + ["0"] * 3 + ["5"] + ["0"] * 20
    (tarefa / "stat").write_text(f"78 (hefesto motion) {' '.join(campos)}\n")
    (tarefa / "status").write_text("voluntary_ctxt_switches:\t40\nnonvoluntary_ctxt_switches:\t2\n")
    (tarefa / "schedstat").write_text("1000000 2000000 9\n")
    (tarefa / "children").write_text("90\n")
    filho = tmp_path / "90"
    filho.mkdir()
    (filho / "stat").write_text(f"90 (pw-cat) {' '.join(campos)}\n")
    (filho / "cmdline").write_bytes(b"/usr/bin/pw-cat\0--playback\0-\0")
    foto = m.foto_dos_fios(77, str(tmp_path))
    assert foto["78"]["nome"] == "hefesto motion"
    assert foto["78"]["ticks"] == 42 and foto["78"]["nice"] == 5
    assert foto["78"]["voluntarias"] == 40 and foto["78"]["espera_ns"] == 2_000_000
    assert foto["filho:90"]["nome"] == "pw-cat --playback -"


def test_as_marcas_do_pad_sao_as_do_produto(tmp_path: Path) -> None:
    assert m.MARCA_DO_PHYS == HID_PHYS_DO_PAD
    assert m.MARCA_DO_UNIQ == PREFIXO_DO_MAC_DO_PAD
    assert m.MARCA_DO_SERIAL == SERIAL_PREFIXO
    casos = (
        ("event3", "hefesto-vpad/0", "", "Motion Sensors"),
        ("event4", "", "02:fe:00:00:00:01", "DualSense Motion Sensors"),
        ("event5", "usb-0000:00:14.0-1/input0", "aa:bb:cc:00:00:01", "Motion Sensors"),
        ("event6", "hefesto-vpad/1", "", "DualSense Wireless Controller"),
    )
    for nome, phys, uniq, n in casos:
        dev = tmp_path / nome / "device"
        dev.mkdir(parents=True)
        (dev / "name").write_text(n + "\n")
        (dev / "phys").write_text(phys + "\n")
        (dev / "uniq").write_text(uniq + "\n")
    assert m.nos_do_pad(str(tmp_path)) == ["/dev/input/event3", "/dev/input/event4"]


def test_o_instrumento_so_le() -> None:
    fonte = _INSTRUMENTO.read_text(encoding="utf-8")
    proibidos = ("EVIOCGRAB", "/dev/hidraw", "/dev/uinput", "/dev/uhid", "O_WRONLY", "O_RDWR",
                 "ptrace", "os.kill")
    assert not [p for p in proibidos if p in fonte]
    for no in ast.walk(ast.parse(fonte)):
        if isinstance(no, ast.Call) and getattr(no.func, "id", "") == "open":
            segundo = no.args[1] if len(no.args) > 1 else None
            modo = segundo.value if isinstance(segundo, ast.Constant) else "r"
            assert re.fullmatch(r"rb?", modo), f"open em modo {modo!r}"
