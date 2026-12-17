from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import diario_do_radio as diario
from hefesto_dualsense4unix.integrations import storm_doctor

RAIZ = Path(__file__).resolve().parents[2]
VIGIA = RAIZ / "scripts" / "storm_watch.sh"
PONTE = RAIZ / "scripts" / "bt_ponte_privilegiada.sh"
FORMA_DO_TIMEOUT = "command( 0x[0-9a-f]+)? tx timeout"

LINHAS_REAIS: dict[str, tuple[str, str]] = {
    "1": (
        "2026-09-21T16:26:28-03:00 maquina kernel: usb 3-4.3: "
        "device not accepting address 9, error -71",
        "[USB-71]",
    ),
    "2A": (
        "2026-09-22T14:58:40-03:00 maquina bluetoothd[910954]: "
        "profiles/input/device.c:hidp_send_message() BT socket write error: "
        "Resource temporarily unavailable (11)",
        "[BT-SOCKET]",
    ),
    "2B": (
        "2026-09-22T16:46:32-03:00 maquina kernel: playstation "
        "0005:054C:0CE6.000C: Output queue is full",
        "[FILA-CHEIA]",
    ),
    "2-link": (
        "2026-08-15T22:20:42-03:00 maquina kernel: Bluetooth: hci0: link tx timeout",
        "[ENLACE-PARADO]",
    ),
    "2-kill": (
        "2026-08-15T22:20:42-03:00 maquina kernel: Bluetooth: hci0: "
        "killing stalled connection aa:bb:cc:00:00:01",
        "[ENLACE-PARADO]",
    ),
    "3": (
        "2026-09-13T01:13:45-03:00 maquina kernel: Bluetooth: hci0: "
        "command 0xfc61 tx timeout",
        "[BT-TRAVADO]",
    ),
    "3-sem-codigo": (
        "2026-09-13T01:13:45-03:00 maquina kernel: Bluetooth: hci0: command tx timeout",
        "[BT-TRAVADO]",
    ),
    "3-reg16": (
        "2026-09-13T01:13:45-03:00 maquina kernel: Bluetooth: hci0: RTL: RTL: "
        "Read reg16 failed (-110)",
        "[BT-TRAVADO]",
    ),
    "3-devcoredump": (
        "2026-09-13T01:13:45-03:00 maquina kernel: Bluetooth: hci0: RTL: "
        "Failed to generate devcoredump",
        "[BT-TRAVADO]",
    ),
    "4": (
        "2026-09-22T14:07:19-03:00 maquina kernel: playstation "
        "0005:054C:0CE6.0006: DualSense input CRC's check failed",
        "[CRC]",
    ),
}


def _classificar(texto: str, **env_extra: str) -> str:
    env = {**os.environ, **env_extra}
    resultado = subprocess.run(
        ["bash", str(VIGIA), "--classify"],
        input=texto,
        capture_output=True,
        text=True,
        check=False,
        env=env,
        timeout=30,
    )
    assert resultado.returncode == 0, resultado.stderr
    return resultado.stdout


@pytest.mark.parametrize("familia", sorted(LINHAS_REAIS))
def test_a_linha_real_recebe_a_tag_da_familia(familia: str) -> None:
    linha, tag = LINHAS_REAIS[familia]
    saida = _classificar(linha + "\n")
    assert saida.split()[1] == tag, f"família {familia}: {saida!r}"


def _rajada(segundos: int, por_segundo: int, dispositivo: str = "0005:054C:0CE6.000C") -> str:
    linhas = []
    for s in range(segundos):
        minuto, segundo = divmod(32 + s, 60)
        ts = f"2026-09-22T16:{46 + minuto:02d}:{segundo:02d}-03:00"
        linhas.extend(
            f"{ts} maquina kernel: playstation {dispositivo}: Output queue is full"
            for _ in range(por_segundo)
        )
    return "\n".join(linhas) + "\n"


def _somar(saida: str) -> int:
    total = 0
    for linha in saida.splitlines():
        casou = re.search(r" (?:repetiu|segue) \+(\d+) ", linha)
        total += int(casou.group(1)) if casou else 1
    return total


def test_o_2b_de_22_09_vira_uma_borda_e_resumos(tmp_path: Path) -> None:
    saida = _classificar(_rajada(81, 100))
    linhas = saida.splitlines()
    assert len(linhas) <= 4, f"{len(linhas)} linhas para uma rajada só"
    assert linhas[0] == (
        "2026-09-22T16:46:32-03:00 [FILA-CHEIA] playstation 0005:054C:0CE6.000C: "
        "Output queue is full"
    )
    assert any(" segue +" in linha for linha in linhas)
    assert " repetiu +" in linhas[-1]
    assert _somar(saida) == 8100, "a borda e os resumos têm de somar o que o kernel disse"


def test_dois_controles_sao_duas_bordas() -> None:
    texto = _rajada(3, 10) + _rajada(3, 10, "0005:054C:0CE6.000D")
    saida = _classificar(texto)
    bordas = [
        linha for linha in saida.splitlines()
        if " repetiu " not in linha and " segue " not in linha
    ]
    assert len(bordas) == 2, saida


def test_a_rajada_acaba_quando_o_kernel_para_de_repetir() -> None:
    texto = (
        _rajada(2, 5)
        + "2026-09-22T16:50:00-03:00 maquina kernel: playstation "
        "0005:054C:0CE6.000C: Output queue is full\n"
    )
    saida = _classificar(texto).splitlines()
    assert saida[1].startswith("2026-09-22T16:46:33-03:00 [FILA-CHEIA] repetiu +9 ")
    assert saida[2].startswith("2026-09-22T16:50:00-03:00 [FILA-CHEIA] playstation")


def test_o_minus_71_continua_linha_a_linha() -> None:
    linha = LINHAS_REAIS["1"][0]
    saida = _classificar(f"{linha}\n{linha}\n")
    assert saida.count("[USB-71] usb 3-4.3") == 2


def test_a_primeira_volta_do_boot_rele_o_arranque(tmp_path: Path) -> None:
    marca = tmp_path / "kernel-watch.boot"

    def desde(boot: str) -> list[str]:
        resultado = subprocess.run(
            ["bash", str(VIGIA), "--test-desde", str(marca), boot],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        return resultado.stdout.split()

    assert desde("boot-a") == ["-b", "--lines=all"]
    assert desde("boot-a") == ["-n0"], "a unit re-tentou no mesmo boot: não relê"
    assert desde("boot-b") == ["-b", "--lines=all"], "boot novo relê de novo"


def _kernel_log_de_mentira() -> str:
    entrada = "".join(linha + "\n" for linha, _tag in LINHAS_REAIS.values())
    entrada += _rajada(81, 100)
    return _classificar(entrada)


def test_o_storm_doctor_separa_as_quatro_familias() -> None:
    historico = storm_doctor.classificar_o_historico(_kernel_log_de_mentira().splitlines())
    assert set(historico) == {"1", "2", "2A", "2B", "3", "4"}
    assert historico["2B"].ocorrencias == 8101
    assert historico["2B"].rajadas == 1
    assert historico["3"].rajadas == 1
    assert historico["3"].ocorrencias == 4
    assert historico["2A"].nome == "rádio afogado"
    assert historico["1"].primeira.startswith("2026-09-21")


def test_cada_queda_acha_as_pontes_de_pe_no_diario(tmp_path: Path) -> None:
    eventos = storm_doctor.ler_eventos_do_radio(_kernel_log_de_mentira().splitlines())
    [queda] = storm_doctor.quedas(eventos)
    alvo = tmp_path / "radio-diario.jsonl"
    for n in range(1, 5):
        diario.registrar(
            "governador", diario.PONTE_SUBIU, "alguém tocou som",
            caminho=alvo, agora=queda.carimbo - 30 + n,
            controle=f"aa:bb:cc:00:00:0{n}", adaptador="AA:BB:CC:00:00:CE", tipo="som",
        )
    entradas = diario.ler(caminhos=[alvo])
    assert diario.pontes_de_pe(entradas, queda.carimbo) == {
        "AA:BB:CC:00:00:CE": {(f"aa:bb:cc:00:00:0{n}", "som") for n in range(1, 5)}
    }
    assert diario.pontes_de_pe([], queda.carimbo) == {}


BANNER_DE_20_07 = (
    "# 2026-07-20 14:03:11 kernel-watch iniciado (padrões: USB-71 JOYCON BT-HCI "
    "XHCI + contadores hci; preventivos ficam silenciosos até a 1ª ocorrência)"
)
BANNER_DAS_FAMILIAS = (
    "# 2026-09-23 03:00:00 kernel-watch iniciado (padrões: USB-71 JOYCON JOYCON-PROBE "
    "FILA-CHEIA BT-SOCKET ENLACE-PARADO BT-TRAVADO CRC BT-HCI XHCI + contadores hci; "
    "preventivos ficam silenciosos até a 1ª ocorrência; rajada vira borda + resumo)"
)


def test_nao_olhei_nao_e_zero() -> None:
    laco = "2026-09-13T01:14:00-03:00 [BT-HCI] Bluetooth: hci0: command 0xfc61 tx timeout"
    antes = storm_doctor.classificar_o_historico([BANNER_DE_20_07, laco])
    assert set(antes) == {"1", "2", "3"}, "a fila cheia, o EAGAIN e o CRC não eram medidos"
    assert antes["3"].medida_desde == "2026-07-20T14:03:11"
    assert (antes["1"].rajadas, antes["1"].medida_desde) == (0, "2026-07-20T14:03:11")

    depois = storm_doctor.classificar_o_historico([BANNER_DE_20_07, laco, BANNER_DAS_FAMILIAS])
    assert set(depois) == {"1", "2", "2A", "2B", "3", "4"}
    assert (depois["2B"].rajadas, depois["2B"].medida_desde) == (0, "2026-09-23T03:00:00")
    assert depois["3"].rajadas == 1


def test_a_queda_e_a_borda_e_nao_o_resumo() -> None:
    linha = LINHAS_REAIS["2A"][0]
    seguinte = linha.replace("14:58:40", "14:58:41")
    eventos = storm_doctor.ler_eventos_do_radio(
        _classificar(f"{linha}\n{linha}\n{seguinte}\n").splitlines()
    )
    assert [e.borda for e in eventos] == [True, False], eventos
    assert sum(e.ocorrencias for e in eventos) == 3
    assert len(storm_doctor.quedas(eventos)) == 1


def test_o_log_de_antes_das_familias_tambem_conta(tmp_path: Path) -> None:
    velho = []
    for s in range(0, 30, 3):
        ts = f"2026-09-13T01:14:{s:02d}-03:00"
        velho += [
            f"{ts} [BT-HCI] Bluetooth: hci0: command 0xfc61 tx timeout",
            f"{ts} [BT-HCI] Bluetooth: hci0: RTL: RTL: Read reg16 failed (-110)",
            f"{ts} [BT-HCI] Bluetooth: hci0: RTL: Failed to generate devcoredump",
        ]
    velho += [
        "2026-09-13T18:29:13-03:00 [BT-HCI] Bluetooth: hci0: command 0xfc61 tx timeout",
        "2026-08-15T22:20:42-03:00 [BT-HCI] Bluetooth: hci0: link tx timeout",
        "2026-08-01T10:00:00-03:00 [BT-HCI] Bluetooth: hci0: Opcode 0x080f failed: -22",
        "2026-12-15T11:23:40-03:00 [BT-HCI] Bluetooth: hci0: command tx timeout",
    ]
    historico = storm_doctor.classificar_o_historico(velho)
    assert historico["3"].ocorrencias == 32
    assert historico["3"].rajadas == 3, "o laço contínuo é UMA rajada; 18:29 e a linha sem código são outras"
    assert historico["2"].rajadas == 1
    assert set(historico) == {"2", "3"}, "o Opcode failed não é de família nenhuma"


def test_nenhum_leitor_do_timeout_exige_o_codigo_e_todos_usam_a_mesma_forma() -> None:
    fora: list[str] = []
    for arquivo in [*sorted((RAIZ / "scripts").rglob("*")), *sorted((RAIZ / "src").rglob("*.py"))]:
        if not arquivo.is_file():
            continue
        try:
            texto = arquivo.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for numero, linha in enumerate(texto.splitlines(), 1):
            resto = linha.replace(FORMA_DO_TIMEOUT, "").replace("«command tx timeout»", "")
            resto = resto.replace('command( (" opcodes "))? tx timeout', "")
            if re.search(r"command\S*\s*\S*\s*tx timeout", resto):
                fora.append(f"{arquivo.relative_to(RAIZ)}:{numero}")
    assert fora == []


@pytest.mark.parametrize("linha", ["command 0x2041 tx timeout", "command tx timeout"],
                         ids=["com-codigo", "sem-codigo"])
def test_a_ponte_conta_o_timeout_do_laco_com_e_sem_codigo(linha: str, tmp_path: Path) -> None:
    hci = tmp_path / "sys" / "bus" / "usb" / "devices" / "3-4" / "3-4:1.0" / "bluetooth" / "hci0"
    hci.mkdir(parents=True)
    (tmp_path / "sys" / "class" / "bluetooth").mkdir(parents=True)
    (tmp_path / "sys" / "class" / "bluetooth" / "hci0").symlink_to(hci)
    agora = int(time.time())
    diario_do_kernel = tmp_path / "kernel.log"
    diario_do_kernel.write_text("".join(
        f"{agora - 5 + n}.000000 maquina kernel: Bluetooth: hci0: {linha}\n" for n in range(5)
    ) + f"{agora}.000000 maquina kernel: Bluetooth: hci1: command tx timeout\n", encoding="utf-8")
    ambiente = {k: v for k, v in os.environ.items() if k not in {"SUDO_UID", "SUDO_USER"}}
    ambiente.update(HEFESTO_SYSFS_RAIZ=str(tmp_path / "sys"), HEFESTO_BT_JOURNAL=str(diario_do_kernel),
                    HEFESTO_PONTE_STAMPS=str(tmp_path / "estampas"), HEFESTO_BT_LIB=str(tmp_path / "lib"),
                    HEFESTO_RADIO_DIARIO_ROOT=str(tmp_path / "radio.jsonl"))
    feito = subprocess.run(["bash", str(PONTE), "--dry-run", "reiniciar-travado"], capture_output=True,
                           text=True, env=ambiente, timeout=30, check=False)
    assert feito.returncode == 0, feito.stderr
    assert feito.stdout.strip() == "[dry-run] reiniciaria a porta 3-4 (hci0, 5 timeouts): authorized 0 -> 1"
