from __future__ import annotations

import fnmatch
import os
import re
import shutil
import stat
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.core import atraso_da_entrada as ae
from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core import buraco_da_entrada as be
from hefesto_dualsense4unix.daemon.subsystems import governador_do_radio as gov
from tests.unit.test_o_governador_do_radio import (
    ADAPTADOR_A,
    CONTROLE_1,
    CONTROLE_2,
    _Diario,
    _Relogio,
)
from tests.unit.test_entrada_a_entrada_02_as_telas_aprovadas import ADAPTADORES, Ensaio

RAIZ = Path(__file__).resolve().parents[2]
CLONE = "E4:17:D8:00:00:01"


class _Leitor:
    def __init__(self, transporte: Any) -> None:
        self.conType = transporte
        self._pinned_path = b"/dev/hidraw-teste"


def _calar(monkeypatch: pytest.MonkeyPatch, transporte: Any, segundos: float) -> float | None:
    atrasos = ae.AtrasosDaEntrada()
    agora = [100.0]
    monkeypatch.setattr(be, "ATRASOS", atrasos)
    monkeypatch.setattr(be, "uniq_do_hidraw", lambda _caminho: CONTROLE_1)
    monkeypatch.setattr(bp.time, "monotonic", lambda: agora[0])
    leitor = _Leitor(transporte)
    be._o_buraco_da_volta(leitor, [])
    agora[0] += segundos
    be._o_buraco_da_volta(leitor, [])
    return atrasos.ultimo(CONTROLE_1)


def test_o_atraso_pelo_radio_se_sabe_enquanto_o_controle_ainda_esta_calado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _calar(monkeypatch, bp.ConnectionType.BT, 0.06) == pytest.approx(100.06)
    assert _calar(monkeypatch, bp.ConnectionType.BT, 0.02) is None
    assert _calar(monkeypatch, bp.ConnectionType.USB, 0.06) is None


class _Mesa:
    def __init__(self) -> None:
        self.relogio, self.registro = _Relogio(), _Diario()
        self.atrasos = ae.AtrasosDaEntrada()
        self.governador = gov.GovernadorDoRadio(
            n_max=2,
            adaptador_de=lambda _uniq: ADAPTADOR_A,
            registrar=self.registro,
            relogio=self.relogio,
            ultimo_atraso=self.atrasos.ultimo,
        )
        self.vagas = {u: self.pedir(u) for u in (CONTROLE_1, CONTROLE_2)}

    def pedir(self, uniq: str) -> Any:
        vaga = self.governador.pedir_vaga(uniq, "som")
        assert isinstance(vaga, gov.Vaga)
        vaga.subiu("som")
        return vaga

    def passar(self, segundos: float) -> None:
        self.relogio.agora += segundos
        self.governador.tique()


def test_o_controle_que_atrasa_cala_a_propria_ponte_e_volta_quando_a_entrada_fica_em_dia() -> None:
    mesa = _Mesa()
    mesa.passar(0.25)
    assert not any(v.cedendo for v in mesa.vagas.values())

    mesa.atrasos.anotar(CONTROLE_1, mesa.relogio.agora)
    mesa.passar(0.25)
    mesa.passar(0.25)
    assert mesa.vagas[CONTROLE_1].cedendo is True
    assert mesa.vagas[CONTROLE_2].cedendo is False, "o vizinho em dia calou junto"
    assert mesa.vagas[CONTROLE_1]._cedendo_pela_fila is False

    mesa.passar(gov.ENTRADA_EM_DIA_SOLTA_A_PAUSA_S)
    assert mesa.vagas[CONTROLE_1].cedendo is False
    for borda in (gov.PAUSADA_PELA_ENTRADA, gov.VOLTOU_DA_ENTRADA):
        assert [e["controle"] for e in mesa.registro.de(borda)] == [CONTROLE_1]


def test_a_ponte_que_sobe_com_a_entrada_atrasada_nasce_calada() -> None:
    mesa = _Mesa()
    mesa.vagas[CONTROLE_1].soltar("sem som")
    mesa.atrasos.anotar(CONTROLE_1, mesa.relogio.agora)
    assert mesa.pedir(CONTROLE_1).cedendo is True


def _fakes(tmp: Path, modalias: str, mac: str) -> dict[str, str]:
    pasta = tmp / "fakes"
    pasta.mkdir()
    (tmp / "bt").mkdir()
    (tmp / "sys" / "hci0").mkdir(parents=True)
    no = f"/org/bluez/hci0/dev_{mac.replace(':', '_')}"
    corpos = {
        "id": "echo 0",
        "hciconfig": 'echo "Link policy: RSWITCH HOLD SNIFF PARK"',
        "hcitool": f"""
if [[ $# -eq 2 ]]; then echo "Link policy settings: $(cat '{tmp}/politica')"; exit 0; fi
printf '%s\\n' "$*" >> '{tmp}/pedidos'; printf '%s\\n' "$3" > '{tmp}/politica'""",
        "busctl": f"""
case "$1 $5" in
  "tree "*) printf '%s\\n' /org/bluez/hci0 '{no}' ;;
  *" Connected") echo "b true" ;;
  *" Modalias") echo 's "{modalias}"' ;;
  *" Alias") echo 's "Controle da sala"' ;;
esac""",
    }
    for nome, corpo in corpos.items():
        alvo = pasta / nome
        alvo.write_text(f"#!/usr/bin/env bash\n{corpo}\n", encoding="utf-8")
        alvo.chmod(alvo.stat().st_mode | stat.S_IXUSR)
    (tmp / "politica").write_text("RSWITCH HOLD SNIFF PARK\n", encoding="utf-8")
    return {
        **os.environ,
        "PATH": f"{pasta}:{os.environ['PATH']}",
        "HEFESTO_SYS_BLUETOOTH": str(tmp / "sys"),
        "HEFESTO_BT_LIB": str(tmp / "bt"),
        "HEFESTO_BT_LOG_DEST": "none",
    }


def _pedidos(tmp: Path) -> list[str]:
    arquivo = tmp / "pedidos"
    return arquivo.read_text(encoding="utf-8").splitlines() if arquivo.exists() else []


@pytest.mark.parametrize("modalias", ["usb:v054Cp0CE6d0100", "usb:v054Cp0DF2d0100"])
def test_o_vigia_tira_o_dualsense_da_economia_uma_vez_so(tmp_path: Path, modalias: str) -> None:
    ambiente = _fakes(tmp_path, modalias, CONTROLE_1.upper())
    for _ in range(2):
        subprocess.run(
            ["bash", str(RAIZ / "scripts" / "bt_active_mode.sh"), "--quiet"],
            env=ambiente, check=True, timeout=30,
        )
    assert _pedidos(tmp_path) == [f"lp {CONTROLE_1.upper()} RSWITCH"]


def test_o_vigia_deixa_a_economia_de_quem_precisa_dela(tmp_path: Path) -> None:
    ambiente = _fakes(tmp_path, "usb:v057Ep2009d0100", CLONE)
    subprocess.run(
        ["bash", str(RAIZ / "scripts" / "bt_active_mode.sh"), "--quiet"],
        env=ambiente, check=True, timeout=30,
    )
    assert _pedidos(tmp_path) == []


@pytest.mark.parametrize(
    ("mac", "hid_id", "pede"),
    [
        (CONTROLE_1.upper(), "0005:0000054C:00000CE6", True),
        (CONTROLE_1.upper(), "0005:0000054C:00000DF2", True),
        (CONTROLE_1.upper(), "0005:0000054C:000009CC", False),
        (CLONE, "0005:0000057E:00002009", False),
    ],
)
def test_na_conexao_so_o_dualsense_sai_da_economia(
    tmp_path: Path, mac: str, hid_id: str, pede: bool
) -> None:
    ambiente = {**_fakes(tmp_path, "", mac), "HID_ID": hid_id, "HID_NAME": "Controle da sala"}
    subprocess.run(
        ["bash", str(RAIZ / "scripts" / "bt_nosniff_now.sh"), mac],
        env=ambiente, check=True, timeout=30,
    )
    assert _pedidos(tmp_path) == ([f"lp {mac} RSWITCH"] if pede else [])


def test_a_regra_do_udev_pede_fora_da_cerca_que_barra_o_bluetooth(tmp_path: Path) -> None:
    mac = CONTROLE_1.upper()
    ambiente = {
        **_fakes(tmp_path, "", mac),
        "HID_ID": "0005:0000054C:00000CE6",
        "HID_NAME": "Controle da sala",
        "DEVPATH": "/devices/virtual/misc/uhid/0005:054C:0CE6.0006",
        "NA_CERCA": "1",
    }
    pasta = Path(ambiente["PATH"].split(":")[0])
    hcitool = pasta / "hcitool"
    hcitool.write_text(
        hcitool.read_text(encoding="utf-8").replace(
            "\n", '\n[[ -n "${NA_CERCA:-}" ]] && { echo "Not connected." >&2; exit 1; }\n', 1
        ),
        encoding="utf-8",
    )
    gerente = pasta / "systemd-run"
    gerente.write_text(
        """#!/usr/bin/env bash
unset NA_CERCA HID_ID HID_NAME DEVPATH
while [[ "$1" == --* ]]; do
    [[ "$1" == --setenv=* ]] && export "${1#--setenv=}"
    shift
done
exec "$@"
""",
        encoding="utf-8",
    )
    gerente.chmod(0o755)
    subprocess.run(
        ["bash", str(RAIZ / "scripts" / "bt_nosniff_now.sh"), mac],
        env=ambiente, check=True, timeout=30,
    )
    assert _pedidos(tmp_path) == [f"lp {mac} RSWITCH"]


BARROT, REALTEK = "33FA:0010", "0BDA:8771"
APARELHO_LE = "02:FE:00:00:00:01"
GAMEPAD = 0x002508


def _endereco(indice: int) -> str:
    return f"{ADAPTADOR_A.upper()[:-2]}{0xA1 + indice:02X}"


def _radio_le(
    tmp: Path,
    *,
    usb: str = BARROT,
    le: str = "on",
    con: list[str],
    outros: tuple[tuple[str, list[str]], ...] = (),
    classes: dict[str, int] | None = None,
) -> dict[str, str]:
    pasta = tmp / "fakes"
    pasta.mkdir()
    (tmp / "bt").mkdir()
    (tmp / "classe").mkdir()
    (tmp / "uid").write_text("0\n", encoding="utf-8")
    for indice, (usb_do_hci, le_do_hci, con_do_hci) in enumerate(
        [(usb, le, con), *((u, "on", c) for u, c in outros)]
    ):
        porta = f"1-{4 + indice}"
        interface = tmp / "usb" / porta / f"{porta}:1.0"
        interface.mkdir(parents=True)
        (tmp / "sys" / f"hci{indice}").mkdir(parents=True)
        (tmp / "sys" / f"hci{indice}" / "device").symlink_to(interface)
        vid, pid = usb_do_hci.split(":")
        (tmp / "sys" / f"hci{indice}" / "device" / "modalias").write_text(
            f"usb:v{vid}p{pid}d0100dcE0\n", encoding="utf-8")
        (tmp / f"le-{indice}").write_text(f"{le_do_hci}\n", encoding="utf-8")
        (tmp / f"con-{indice}").write_text("".join(f"{linha}\n" for linha in con_do_hci), encoding="utf-8")
        (tmp / f"addr-{indice}").write_text(f"{_endereco(indice)}\n", encoding="utf-8")
    for mac, classe in ({CONTROLE_1.upper(): GAMEPAD, CONTROLE_2.upper(): GAMEPAD} if classes is None
                        else classes).items():
        (tmp / "classe" / mac).write_text(f"{classe}\n", encoding="utf-8")
    corpos = {
        "id": f"cat '{tmp}/uid'",
        "hciconfig": 'echo "Link policy: RSWITCH HOLD SNIFF PARK"',
        "hcitool": "exit 0",
        "journalctl": f"""
[[ -e '{tmp}/sem-journal' ]] && exit 1
if [[ " $* " == *" short-unix "* ]]; then cat '{tmp}/kernel' 2>/dev/null
else sed -E 's/^[0-9.]+ [^ ]+ kernel: //' '{tmp}/kernel' 2>/dev/null; fi
exit 0""",
        "dmesg": f"""
[[ -e '{tmp}/sem-journal' ]] || exit 0
LC_ALL=C awk -v subida="$(cut -d' ' -f1 /proc/uptime)" -v agora="$(date +%s.%N)" '
  $1 ~ /^[0-9.]+$/ {{ t = $1; sub(/^[^ ]+ [^ ]+ kernel: /, ""); printf "[%12.6f] %s\\n", subida - (agora - t), $0 }}
' '{tmp}/kernel' 2>/dev/null""",
        "busctl": f"""
case "$1" in
  status) exit 0 ;;
  tree) printf '/org/bluez/%s\\n' $(ls '{tmp}/sys') ;;
  get-property)
    f='{tmp}/bluez-addr-'"${{3##*/hci}}"
    [[ "$5" == Address && -f "$f" ]] && {{ printf '{{"type":"s","data":"%s"}}\\n' "$(cat "$f")"; exit 0; }}
    [[ "$5" == Class && "$3" =~ ^/org/bluez/hci[0-9]+/dev_ ]] || exit 0
    m="${{3##*/dev_}}"; f='{tmp}/classe/'"${{m//_/:}}"
    [[ -f "$f" ]] && echo "u $(cat "$f")" ;;
esac""",
        "btmgmt": f"""
i=0; [[ "$1" == --index ]] && {{ i="$2"; shift 2; }}
[[ -f '{tmp}/addr-'$i ]] || exit 1
case "$1" in
  info)
    ajuste=""; [[ "$(cat '{tmp}/le-'$i)" == on ]] && ajuste="le "
    end="$(cat '{tmp}/addr-'$i)"; n="$(cat '{tmp}/sem-addr-'$i 2>/dev/null || echo 0)"
    [[ "$n" -gt 0 ]] && {{ echo $((n - 1)) > '{tmp}/sem-addr-'$i; end=00:00:00:00:00:00; }}
    printf 'hci%s:\\tPrimary controller\\n\\taddr %s version 13 manufacturer 93\\n' "$i" "$end"
    printf '\\tcurrent settings: powered bondable ssp br/edr %ssecure-conn\\n' "$ajuste" ;;
  con) cat '{tmp}/con-'$i ;;
  le) printf 'hci%s le %s\\n' "$i" "$2" >> '{tmp}/pedidos'; printf '%s\\n' "$2" > '{tmp}/le-'$i ;;
esac""",
        "systemd-run": """
while [[ "$1" == --* ]]; do
    [[ "$1" == --setenv=* ]] && export "${1#--setenv=}"
    shift
done
unset DEVPATH HID_ID HID_NAME HID_PHYS HID_UNIQ
exec "$@"
""",
    }
    for nome, corpo in corpos.items():
        alvo = pasta / nome
        alvo.write_text(f"#!/usr/bin/env bash\n{corpo}\n", encoding="utf-8")
        alvo.chmod(alvo.stat().st_mode | stat.S_IXUSR)
    return {
        **os.environ,
        "PATH": f"{pasta}:{os.environ['PATH']}",
        "HEFESTO_SYS_BLUETOOTH": str(tmp / "sys"),
        "HEFESTO_BT_LIB": str(tmp / "bt"),
        "HEFESTO_LE_MARCAS": str(tmp / "marcas"),
        "HEFESTO_LE_APRENDIDOS": str(tmp / "aprendidos.tsv"),
        "HEFESTO_LE_SAIDAS": str(tmp / "saidas.tsv"),
        "HEFESTO_BT_LOG_DEST": str(tmp / "diario"),
    }


def _borda(tmp: Path, ambiente: dict[str, str], *args: str, con: list[str] | None = None) -> None:
    if con is not None:
        (tmp / "con-0").write_text("".join(f"{linha}\n" for linha in con), encoding="utf-8")
    subprocess.run(
        ["bash", str(RAIZ / "scripts" / "bt_active_mode.sh"), *args],
        env=ambiente, check=True, timeout=30,
    )


def _marcas(tmp: Path) -> list[str]:
    pasta = tmp / "marcas"
    return sorted(p.name for p in pasta.iterdir() if not p.name.startswith(".")) if pasta.exists() else []


CONTROLE_NO_RADIO = f"{CONTROLE_1.upper()} type BR/EDR"
OUTRO_CONTROLE_NO_RADIO = f"{CONTROLE_2.upper()} type BR/EDR"
MARCA_DO_FRAGIL = _endereco(0).replace(":", "")


def test_o_controle_no_adaptador_que_trava_na_busca_le_desliga_o_le_e_o_ultimo_que_sai_o_devolve(
    tmp_path: Path,
) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    na_borda = {**ambiente, "DEVPATH": "/devices/virtual/misc/uhid/0005:054C:0CE6.0006"}
    _borda(tmp_path, na_borda, "--so-le", "add", CONTROLE_1)
    assert _pedidos(tmp_path) == ["hci0 le off"]
    assert _marcas(tmp_path) == [MARCA_DO_FRAGIL]
    _borda(tmp_path, ambiente, "--quiet")
    assert _pedidos(tmp_path) == ["hci0 le off"]
    _borda(tmp_path, na_borda, "--so-le", "remove", CONTROLE_1)
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    assert _marcas(tmp_path) == []


def test_a_vigia_sozinha_desliga_e_devolve_o_le_quando_a_borda_se_perdeu(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    _borda(tmp_path, ambiente, "--quiet")
    assert _pedidos(tmp_path) == ["hci0 le off"]
    assert _marcas(tmp_path) == [MARCA_DO_FRAGIL]
    _borda(tmp_path, ambiente, "--quiet", con=[])
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    assert _marcas(tmp_path) == []


def test_so_o_adaptador_da_lista_perde_o_le_e_so_quando_o_ultimo_controle_sai(tmp_path: Path) -> None:
    ambiente = _radio_le(
        tmp_path, con=[CONTROLE_NO_RADIO, OUTRO_CONTROLE_NO_RADIO],
        outros=((REALTEK, [f"{CLONE} type BR/EDR"]),),
        classes={CONTROLE_1.upper(): GAMEPAD, CONTROLE_2.upper(): GAMEPAD, CLONE: GAMEPAD},
    )
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1)
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_2)
    _borda(tmp_path, ambiente, "--quiet")
    assert _pedidos(tmp_path) == ["hci0 le off"]
    _borda(tmp_path, ambiente, "--so-le", "remove", CONTROLE_1)
    assert _pedidos(tmp_path) == ["hci0 le off"]
    _borda(tmp_path, ambiente, "--so-le", "remove", CONTROLE_2, con=[OUTRO_CONTROLE_NO_RADIO])
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    assert _marcas(tmp_path) == []


def test_o_le_desligado_pelo_hefesto_volta_no_desinstalar(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1)
    _borda(tmp_path, ambiente, "--devolver-le")
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    assert not (tmp_path / "marcas").exists()


INICIO_DA_DEVOLUCAO = "    if [[ -f /usr/local/lib/hefesto-dualsense4unix/bt_active_mode.sh ]]; then\n"
FIM_DA_DEVOLUCAO = "/usr/local/lib/hefesto-dualsense4unix/bt_rebind_orphans.sh 2>/dev/null || true\n"


def test_o_desinstalar_devolve_o_le_antes_de_tirar_o_script(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    lib, varlib = tmp_path / "lib", tmp_path / "varlib"
    lib.mkdir()
    (lib / "bt_active_mode.sh").write_bytes((RAIZ / "scripts" / "bt_active_mode.sh").read_bytes())
    ambiente["HEFESTO_LE_MARCAS"] = str(varlib / "le-desligado")
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1)
    assert (varlib / "le-desligado" / MARCA_DO_FRAGIL).exists()
    texto = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    inicio = texto.index(INICIO_DA_DEVOLUCAO)
    bloco = texto[inicio:texto.index(FIM_DA_DEVOLUCAO, inicio) + len(FIM_DA_DEVOLUCAO)]
    bloco = bloco.replace("/usr/local/lib/hefesto-dualsense4unix", str(lib)).replace(
        "/var/lib/hefesto-dualsense4unix", str(varlib))
    for _ in range(2):
        (varlib / "trava-na-busca-le.tsv").write_text("33fa:0010\tsemente\n", encoding="utf-8")
        subprocess.run(["bash", "-c", 'sudo() { "$@"; }\n' + bloco], env=ambiente, check=True, timeout=30)
        assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
        assert not (varlib / "le-desligado").exists()
        assert not (varlib / "trava-na-busca-le.tsv").exists()
        assert not (lib / "bt_active_mode.sh").exists()
        (varlib / "le-desligado").mkdir(parents=True)
        (varlib / "le-desligado" / MARCA_DO_FRAGIL).touch()


@pytest.mark.parametrize(
    ("usb", "le", "con", "no_diario"),
    [
        (REALTEK, "on", [CONTROLE_NO_RADIO], ""),
        (BARROT, "on", [CONTROLE_NO_RADIO, f"{APARELHO_LE} type LE Random"], "aparelho LE ligado"),
        (BARROT, "off", [CONTROLE_NO_RADIO], ""),
        (BARROT, "on", [f"{CLONE} type BR/EDR"], ""),
    ],
    ids=["fora-da-lista", "com-aparelho-le", "le-desligado-por-quem-usa", "sem-controle"],
)
def test_o_le_fica_como_esta_quando_nao_e_o_hefesto_que_o_desligaria(
    tmp_path: Path, usb: str, le: str, con: list[str], no_diario: str
) -> None:
    ambiente = _radio_le(tmp_path, usb=usb, le=le, con=con)
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1)
    _borda(tmp_path, ambiente, "--quiet")
    _borda(tmp_path, ambiente, "--so-le", "remove", CONTROLE_1, con=[])
    assert _pedidos(tmp_path) == []
    assert _marcas(tmp_path) == []
    diario = tmp_path / "diario"
    texto = diario.read_text(encoding="utf-8") if diario.exists() else ""
    assert no_diario in texto
    assert texto.count("NÃO desliguei") == (1 if no_diario else 0)


@pytest.mark.parametrize("onde", ["bluez", "pareamento"])
@pytest.mark.parametrize("classe", ["0x002508", "0x002504", "0x240404", "0x002540", "0x002580", "0x0025C8"])
def test_o_root_conta_como_controle_a_mesma_classe_que_o_esquecer(
    tmp_path: Path, onde: str, classe: str
) -> None:
    from hefesto_dualsense4unix.utils.memoria_dos_controles import e_controle_pelo_info

    info = f"[General]\nClass={classe}\n"
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO],
                         classes={CONTROLE_1.upper(): int(classe, 16)} if onde == "bluez" else {})
    if onde == "pareamento":
        pasta = tmp_path / "bt" / _endereco(0) / CONTROLE_1.upper()
        pasta.mkdir(parents=True)
        (pasta / "info").write_text(info, encoding="utf-8")
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1)
    assert _pedidos(tmp_path) == (["hci0 le off"] if e_controle_pelo_info(info) else [])


INICIO_DO_DOCTOR = '    local _linha_le _ativo=""\n'
FIM_DO_DOCTOR = "    local _hci _lp _alias"


def test_o_doctor_mostra_o_le_do_adaptador_da_lista_sem_pedir_root(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO], outros=((REALTEK, []),))
    (tmp_path / "uid").write_text("1000\n", encoding="utf-8")
    texto = (RAIZ / "scripts" / "doctor.sh").read_text(encoding="utf-8")
    inicio = texto.index(INICIO_DO_DOCTOR)
    trecho = texto[inicio:texto.index(FIM_DO_DOCTOR, inicio)].replace(
        "/usr/local/lib/hefesto-dualsense4unix", str(tmp_path / "nada"))
    roteiro = f"info() {{ printf 'INFO %s\\n' \"$*\"; }}\nROOT_DIR='{RAIZ}'\nf() {{\n{trecho}}}\nf\n"

    def linhas() -> list[str]:
        saida = subprocess.run(["bash", "-c", roteiro], env=ambiente, check=True, timeout=30,
                               capture_output=True, text=True).stdout
        return saida.splitlines()

    lista = (f"INFO adaptadores que travam na busca LE: 33fa:0010 (semente); desaprender: sudo bash "
             f"{RAIZ / 'scripts' / 'bt_active_mode.sh'} --desaprender-le <vendor:product>")
    assert linhas() == [lista, "INFO hci0 tem o firmware que trava na busca LE: LE ligado (sai quando um controle entra nele)"]
    (tmp_path / "le-0").write_text("off\n", encoding="utf-8")
    assert linhas() == [lista,
        "INFO hci0 tem o firmware que trava na busca LE: LE desligado (a busca LE de outro programa não o derruba)"]
    (tmp_path / "aprendidos.tsv").write_text("33fa:0010\tsemente\n0bda:8771\taprendido em 2026-12-15\n",
                                             encoding="utf-8")
    assert linhas()[0].startswith(
        "INFO adaptadores que travam na busca LE: 33fa:0010 (semente), 0bda:8771 (aprendido em 2026-12-15);")
    assert linhas()[2] == "INFO hci1 tem o firmware que trava na busca LE: LE ligado (sai quando um controle entra nele)"
    (tmp_path / "aprendidos.tsv").chmod(0)
    assert linhas() == [
        "INFO adaptadores que travam na busca LE: a lista não se leu sem root; veja com: sudo bash "
        f"{RAIZ / 'scripts' / 'bt_active_mode.sh'} --estado-le"]
    (tmp_path / "aprendidos.tsv").unlink()
    assert _pedidos(tmp_path) == []
    shutil.rmtree(tmp_path / "sys")
    for addr in tmp_path.glob("addr-*"):
        addr.unlink()
    assert linhas() == []
    assert not (tmp_path / "diario").exists()


def _a_regra_roda(evento: dict[str, str]) -> list[str] | None:
    regra = (RAIZ / "assets" / "82-nintendo-pro-nosniff.rules").read_text(encoding="utf-8")
    for linha in regra.splitlines():
        if "RUN+=" not in linha or "GOTO" in linha:
            continue
        chaves = [c for c in re.findall(r'(\w+(?:\{\w+\})?)(==|!=)"([^"]*)"', linha) if c[0] != "TEST"]
        casa = all(
            any(fnmatch.fnmatchcase(evento.get(chave, ""), alt) for alt in valor.split("|")) == (op == "==")
            for chave, op, valor in chaves
        )
        if chaves and casa:
            comando = re.search(r'RUN\+="([^"]*)"', linha)
            assert comando is not None
            texto = re.sub(r"\$env\{(\w+)\}", lambda m: evento.get(f"ENV{{{m.group(1)}}}", ""), comando.group(1))
            texto = texto.replace("$kernel", evento.get("KERNEL", ""))
            partes = texto.split()
            partes[0] = str(RAIZ / "scripts" / Path(partes[0]).name)
            return ["bash", *partes]
    return None


def test_a_regra_do_udev_concilia_o_le_quando_um_controle_entra_ou_sai_pelo_radio(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    for acao, pedidos in (("add", ["hci0 le off"]), ("remove", ["hci0 le off", "hci0 le on"])):
        evento = {
            "ACTION": acao,
            "SUBSYSTEM": "hid",
            "ENV{ACTION}": acao,
            "ENV{HID_ID}": "0005:0000054C:00000CE6",
            "ENV{HID_UNIQ}": CONTROLE_1,
        }
        comando = _a_regra_roda(evento)
        assert comando is not None
        subprocess.run(comando, env=ambiente, check=True, timeout=30)
        assert _pedidos(tmp_path) == pedidos
    pelo_cabo = {"ACTION": "add", "SUBSYSTEM": "hid", "ENV{HID_ID}": "0003:0000054C:00000CE6", "ENV{HID_UNIQ}": CONTROLE_1}
    assert _a_regra_roda(pelo_cabo) is None


TRAVOU = "Bluetooth: hci0: command 0x2041 tx timeout"
SEM_CODIGO = "Bluetooth: hci0: command tx timeout"
SAIU_DO_USB = "usb 1-4: USB disconnect, device number 26"
VOLTOU_AO_USB = "usb 1-4: new full-speed USB device number 27 using xhci_hcd"
ACHOU_NO_USB = "usb 1-4: New USB device found, idVendor=33fa, idProduct=0010"
DIARIO_DAS_0918 = ((0.0, TRAVOU), (2.0, SAIU_DO_USB), (2.4, VOLTOU_AO_USB), (2.9, ACHOU_NO_USB))
DIARIO_DAS_1123 = ((0.0, SEM_CODIGO), (2.0, SAIU_DO_USB), (2.4, VOLTOU_AO_USB), (2.9, ACHOU_NO_USB))
DIARIO_DAS_1221 = ((2.0, SAIU_DO_USB), (2.3, VOLTOU_AO_USB), (3.0, ACHOU_NO_USB))


def _hidp(porta: str = "1-4") -> str:
    return (f"/devices/pci0000:00/0000:00:14.0/usb1/{porta}/{porta}:1.0/bluetooth/hci0/hci0:3585/"
            "0005:054C:0CE6.0007")


def _no_kernel(tmp: Path, diario: tuple[tuple[float | None, str], ...]) -> None:
    base = time.time() - 15
    (tmp / "kernel").write_text("".join(
        f"{texto}\n" if quando is None else f"{base + quando:.6f} maquina kernel: {texto}\n"
        for quando, texto in diario), encoding="utf-8")


def _controle_saiu(tmp: Path, ambiente: dict[str, str], porta: str = "1-4", mac: str = CONTROLE_1) -> None:
    _borda(tmp, {**ambiente, "DEVPATH": _hidp(porta)}, "--so-le", "remove", mac)


def _aprendidos(tmp: Path) -> list[str]:
    arquivo = tmp / "aprendidos.tsv"
    if not arquivo.exists():
        return []
    return [" ".join([linha.split("\t")[0], linha.split("\t")[1].split()[0]])
            for linha in arquivo.read_text(encoding="utf-8").splitlines()]


APRENDI = "aprendi: o adaptador USB 33fa:0010 (hci0)"
SOZINHO = "aprendi: o adaptador USB 33fa:0010 (hci0) se reiniciou sozinho na porta 1-4 em {} s com um controle clássico nele, {}"
SEM_CONTROLE = "não aprendi, a porta 1-4 se reiniciou sozinha em 0.3 s sem controle clássico no adaptador"


@pytest.mark.parametrize(
    ("kernel", "saiu", "decisao"),
    [
        (DIARIO_DAS_0918, ("1-4", CONTROLE_1), SOZINHO.format("0.4", "depois do timeout da busca LE")),
        (DIARIO_DAS_1123, ("1-4", CONTROLE_1), SOZINHO.format("0.4", "depois do timeout da busca LE")),
        (DIARIO_DAS_1221, ("1-4", CONTROLE_1), SOZINHO.format("0.3", "sem timeout de comando no diário")),
        (((0.0, "Bluetooth: hci0: Opcode 0x200C failed: -110"), (2.0, SAIU_DO_USB), (2.5, VOLTOU_AO_USB)),
         ("1-4", CONTROLE_1), SOZINHO.format("0.5", "depois do timeout da busca LE")),
        (((0.0, "Bluetooth: hci1: command 0x2041 tx timeout"), *DIARIO_DAS_1221), ("1-4", CONTROLE_1),
         SOZINHO.format("0.3", "sem timeout de comando no diário")),
        (DIARIO_DAS_1221, None, SEM_CONTROLE),
        (DIARIO_DAS_1221, ("1-5", CONTROLE_1), SEM_CONTROLE),
        (DIARIO_DAS_1221, ("1-4", CLONE), SEM_CONTROLE),
        (((0.0, SAIU_DO_USB), (10.0, VOLTOU_AO_USB)), ("1-4", CONTROLE_1),
         "não aprendi, a porta 1-4 saiu do USB e voltou em 10.0 s: foi tirada e posta, não se reiniciou sozinha"),
        (((0.0, "Bluetooth: hci0: command 0x0c1a tx timeout"), (2.0, SAIU_DO_USB), (2.4, VOLTOU_AO_USB)),
         ("1-4", CONTROLE_1), "não aprendi, o timeout foi de outro comando, não da busca LE"),
        (((0.0, TRAVOU), (1.0, "Bluetooth: hci0: command 0x0c1a tx timeout"), *DIARIO_DAS_1221[:2]),
         ("1-4", CONTROLE_1), SOZINHO.format("0.3", "depois do timeout da busca LE")),
        (((0.0, TRAVOU), (2.0, "usb 1-4.2: USB disconnect, device number 7"),
          (2.4, "usb 1-4.2: new full-speed USB device number 8 using xhci_hcd")), ("1-4", CONTROLE_1),
         "não aprendi, a porta 1-4 não saiu do USB nos últimos 60 s"),
        (((None, SAIU_DO_USB), (None, VOLTOU_AO_USB)), ("1-4", CONTROLE_1),
         "não aprendi, o diário do kernel veio sem a hora"),
        ((), ("1-4", CONTROLE_1), "não aprendi, a porta 1-4 não saiu do USB nos últimos 60 s"),
    ],
    ids=["diario-das-0918", "diario-das-1123", "diario-das-1221", "outro-opcode-da-busca", "timeout-de-outro-hci",
         "sem-controle", "controle-de-outra-porta", "saiu-o-que-nao-e-controle", "tirado-com-a-mao",
         "outro-comando", "busca-e-outro-comando", "outra-porta", "sem-hora", "sem-sintoma"],
)
def test_o_adaptador_que_se_reinicia_sozinho_com_um_controle_nele_se_aprende(
    tmp_path: Path, kernel: tuple[tuple[float | None, str], ...], saiu: tuple[str, str] | None, decisao: str
) -> None:
    aprende = decisao.startswith(APRENDI)
    ambiente = _radio_le(tmp_path, usb=BARROT, con=[CONTROLE_NO_RADIO])
    tmp_path.chmod(0o755)
    (tmp_path / "aprendidos.tsv").write_text("33fa:0010\tdesaprendido em 2026-12-15\n", encoding="utf-8")
    if saiu is not None:
        _controle_saiu(tmp_path, ambiente, *saiu)
    _no_kernel(tmp_path, kernel)
    _borda(tmp_path, ambiente, "--so-le", "nasceu", "hci0")
    assert _aprendidos(tmp_path) == (["33fa:0010 aprendido"] if aprende else ["33fa:0010 desaprendido"])
    assert stat.S_IMODE(tmp_path.stat().st_mode) == 0o755
    if aprende:
        assert stat.S_IMODE((tmp_path / "aprendidos.tsv").stat().st_mode) == 0o644
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1)
    assert _pedidos(tmp_path) == (["hci0 le off"] if aprende else [])
    if aprende:
        _borda(tmp_path, ambiente, "--so-le", "nasceu", "hci0")
        assert _aprendidos(tmp_path) == ["33fa:0010 aprendido"]
    decisoes = [linha.split(": ", 1)[1] for linha in (tmp_path / "diario").read_text(encoding="utf-8").splitlines()
                if APRENDI in linha or "nasceu hci0" in linha]
    assert decisao in decisoes[0], decisoes[0]
    assert decisoes[1:] == (["nasceu hci0 (USB 33fa:0010): já está na lista dos que travam na busca LE"] if aprende
                            else [])


def test_sem_o_journal_o_dmesg_da_a_hora_do_reinicio(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, usb=BARROT, con=[CONTROLE_NO_RADIO])
    (tmp_path / "aprendidos.tsv").write_text("33fa:0010\tdesaprendido em 2026-12-15\n", encoding="utf-8")
    (tmp_path / "sem-journal").touch()
    _controle_saiu(tmp_path, ambiente)
    _no_kernel(tmp_path, ((-90.0, "Bluetooth: hci0: command 0x0c1a tx timeout"), *DIARIO_DAS_1221))
    _borda(tmp_path, ambiente, "--so-le", "nasceu", "hci0")
    assert _aprendidos(tmp_path) == ["33fa:0010 aprendido"]
    assert SOZINHO.format("0.3", "sem timeout de comando no diário") in (tmp_path / "diario").read_text(encoding="utf-8")


def test_a_saida_do_controle_tem_prazo_e_some_quando_o_le_se_devolve(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, usb=REALTEK, con=[CONTROLE_NO_RADIO])
    velha = time.time() - 600
    (tmp_path / "saidas.tsv").write_text(f"{velha:.6f}\t1-4\n", encoding="utf-8")
    _no_kernel(tmp_path, DIARIO_DAS_1221)
    _borda(tmp_path, ambiente, "--so-le", "nasceu", "hci0")
    assert _aprendidos(tmp_path) == []
    _controle_saiu(tmp_path, ambiente)
    linhas = (tmp_path / "saidas.tsv").read_text(encoding="utf-8").splitlines()
    assert [linha.split("\t")[1] for linha in linhas] == ["1-4"]
    assert float(linhas[0].split("\t")[0]) > velha
    _borda(tmp_path, ambiente, "--devolver-le")
    assert not (tmp_path / "saidas.tsv").exists()
    _controle_saiu(tmp_path, ambiente)
    assert (tmp_path / "saidas.tsv").exists()
    shutil.rmtree(tmp_path / "sys")
    for addr in tmp_path.glob("addr-*"):
        addr.unlink()
    _borda(tmp_path, ambiente, "--devolver-le")
    assert not (tmp_path / "saidas.tsv").exists()


@pytest.mark.parametrize(("usb", "id_usb"), [(REALTEK, "0bda:8771"), (BARROT, "33fa:0010")],
                         ids=["aprendido", "semente"])
def test_desaprender_devolve_o_le_apaga_a_marca_e_o_adaptador_fica_intocado(
    tmp_path: Path, usb: str, id_usb: str
) -> None:
    ambiente = _radio_le(tmp_path, usb=usb, con=[CONTROLE_NO_RADIO])
    (tmp_path / "aprendidos.tsv").write_text("33fa:0010\tsemente\n0bda:8771\taprendido em 2026-12-15\n",
                                             encoding="utf-8")
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1)
    assert _pedidos(tmp_path) == ["hci0 le off"]
    assert _marcas(tmp_path) == [MARCA_DO_FRAGIL]
    _borda(tmp_path, ambiente, "--desaprender-le", id_usb.upper())
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    assert _marcas(tmp_path) == []
    assert _aprendidos(tmp_path) == {"0bda:8771": ["0bda:8771 desaprendido"],
                                     "33fa:0010": ["0bda:8771 aprendido", "33fa:0010 desaprendido"]}[id_usb]
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1)
    _borda(tmp_path, ambiente, "--quiet")
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    diario = (tmp_path / "diario").read_text(encoding="utf-8")
    assert f"desaprendi o adaptador USB {id_usb}" in diario
    assert "LE de hci0 devolvido: o adaptador saiu da lista" in diario


def test_a_semente_chega_a_quem_ja_tem_a_lista_e_o_desaprendido_volta_pelo_sintoma(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, usb=BARROT, con=[CONTROLE_NO_RADIO])
    (tmp_path / "aprendidos.tsv").write_text("0bda:8771\taprendido em 2026-12-15\n", encoding="utf-8")
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1)
    assert _pedidos(tmp_path) == ["hci0 le off"]
    _borda(tmp_path, ambiente, "--desaprender-le", "tudo")
    assert _aprendidos(tmp_path) == ["33fa:0010 desaprendido", "0bda:8771 desaprendido"]
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1)
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    _controle_saiu(tmp_path, ambiente)
    _no_kernel(tmp_path, DIARIO_DAS_0918)
    _borda(tmp_path, ambiente, "--so-le", "nasceu", "hci0")
    assert _aprendidos(tmp_path) == ["0bda:8771 desaprendido", "33fa:0010 aprendido"]
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on", "hci0 le off"]


def test_a_regra_do_udev_olha_o_sintoma_quando_o_adaptador_nasce(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, usb=REALTEK, con=[CONTROLE_NO_RADIO])
    saiu = {"ACTION": "remove", "SUBSYSTEM": "hid", "ENV{ACTION}": "remove",
            "ENV{HID_ID}": "0005:0000054C:00000CE6", "ENV{HID_UNIQ}": CONTROLE_1}
    comando = _a_regra_roda(saiu)
    assert comando is not None
    subprocess.run(comando, env={**ambiente, "DEVPATH": _hidp()}, check=True, timeout=30)
    _no_kernel(tmp_path, DIARIO_DAS_1221)
    nasceu = {"ACTION": "add", "SUBSYSTEM": "bluetooth", "ENV{DEVTYPE}": "host", "KERNEL": "hci0"}
    comando = _a_regra_roda(nasceu)
    assert comando is not None and comando[-2:] == ["nasceu", "hci0"]
    subprocess.run(comando, env={**ambiente, "DEVPATH": "/devices/x/bluetooth/hci0"}, check=True, timeout=30)
    assert _aprendidos(tmp_path) == ["0bda:8771 aprendido"]
    assert _a_regra_roda({**nasceu, "ENV{DEVTYPE}": "link", "KERNEL": "hci0:256"}) is None
    assert _a_regra_roda({**nasceu, "ACTION": "remove"}) is None


def _bond(tmp: Path, adaptador: str, mac: str, linha: str) -> None:
    pasta = tmp / "bt" / adaptador / mac.upper()
    pasta.mkdir(parents=True)
    (pasta / "info").write_text(f"[General]\nName=Wireless Controller\n{linha}\n", encoding="utf-8")


UHID = "/devices/virtual/misc/uhid/0005:054C:0CE6.00D7"
DIARIO_DAS_1442 = ((0.0, "Bluetooth: hci0: command 0x2041 tx timeout"),
                   (1.0, "usb 1-4: USB disconnect, device number 27"),
                   (1.4, "usb 1-4: new full-speed USB device number 28 using xhci_hcd"))


@pytest.mark.parametrize(
    ("fisico", "pelo_ambiente", "bonds", "aprende"),
    [
        (_endereco(0).lower(), False, {CONTROLE_1: "Class=0x002508"}, True),
        ("", True, {CONTROLE_1: "Class=0x002508"}, True),
        ("", False, {CONTROLE_1: "Class=0x002508"}, True),
        ("", False, {}, False),
        (_endereco(1).lower(), False, {CONTROLE_1: "Class=0x002508"}, False),
        (_endereco(0).lower(), False, {CONTROLE_1: "Appearance=0x03c4"}, False),
        (_endereco(0).lower(), False, {CONTROLE_1: "Class=0x002540"}, False),
    ],
    ids=["dualsense-pelo-uhid", "endereco-so-no-ambiente", "sem-endereco-pelo-bond", "sem-endereco-nem-bond",
         "saiu-de-outro-adaptador", "controle-le-pelo-uhid", "teclado-pelo-uhid"],
)
def test_a_saida_do_controle_pelo_uhid_se_anota_pelo_endereco_do_adaptador(
    tmp_path: Path, fisico: str, pelo_ambiente: bool, bonds: dict[str, str], aprende: bool
) -> None:
    ambiente = _radio_le(tmp_path, usb=BARROT, con=[], outros=((REALTEK, []),), classes={})
    (tmp_path / "aprendidos.tsv").write_text("33fa:0010\tdesaprendido em 2026-12-15\n", encoding="utf-8")
    for adaptador in ([_endereco(0), _endereco(1)] if fisico or pelo_ambiente else [_endereco(0)]):
        for mac, linha in bonds.items():
            _bond(tmp_path, adaptador, mac, linha)
    saiu = {"ACTION": "remove", "SUBSYSTEM": "hid", "ENV{ACTION}": "remove",
            "ENV{HID_ID}": "0005:0000054C:00000CE6", "ENV{HID_UNIQ}": CONTROLE_1.lower(),
            "ENV{HID_PHYS}": "" if pelo_ambiente else fisico}
    comando = _a_regra_roda(saiu)
    assert comando is not None
    na_borda = {**ambiente, "DEVPATH": UHID}
    if pelo_ambiente:
        na_borda["HID_PHYS"] = _endereco(0).lower()
    subprocess.run(comando, env=na_borda, check=True, timeout=30)
    _no_kernel(tmp_path, DIARIO_DAS_1442)
    _borda(tmp_path, ambiente, "--so-le", "nasceu", "hci0")
    assert _aprendidos(tmp_path) == (["33fa:0010 aprendido"] if aprende else ["33fa:0010 desaprendido"])
    diario = (tmp_path / "diario").read_text(encoding="utf-8")
    if aprende:
        assert SOZINHO.format("0.4", "depois do timeout da busca LE") in diario
    else:
        assert "se reiniciou sozinha em 0.4 s sem controle clássico no adaptador" in diario


@pytest.mark.parametrize(("sem_endereco", "pelo_bluez"), [(3, False), (99, True)],
                         ids=["o-btmgmt-ainda-sem-endereco", "so-o-bluez-sabe-o-endereco"])
def test_o_adaptador_que_renasce_espera_o_proprio_endereco(tmp_path: Path, sem_endereco: int, pelo_bluez: bool) -> None:
    ambiente = _radio_le(tmp_path, usb=BARROT, con=[], outros=((REALTEK, []),), classes={})
    (tmp_path / "aprendidos.tsv").write_text("33fa:0010\tdesaprendido em 2026-12-15\n", encoding="utf-8")
    for adaptador in (_endereco(0), _endereco(1)):
        _bond(tmp_path, adaptador, CONTROLE_1, "Class=0x002508")
    _borda(tmp_path, ambiente, "--so-le", "remove", CONTROLE_1, _endereco(0).lower())
    (tmp_path / "sem-addr-0").write_text(f"{sem_endereco}\n", encoding="utf-8")
    if pelo_bluez:
        (tmp_path / "bluez-addr-0").write_text(f"{_endereco(0)}\n", encoding="utf-8")
    _no_kernel(tmp_path, DIARIO_DAS_1442)
    _borda(tmp_path, ambiente, "--so-le", "nasceu", "hci0")
    assert _aprendidos(tmp_path) == ["33fa:0010 aprendido"]


def test_a_saida_do_controle_nao_cresce_sem_teto(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO], classes={})
    _bond(tmp_path, _endereco(0), CONTROLE_1, "Class=0x002508")
    agora = time.time()
    (tmp_path / "saidas.tsv").write_text(
        "".join(f"{agora - 1:.6f}\t-\t{_endereco(1)}\n" for _ in range(200)), encoding="utf-8")
    _borda(tmp_path, ambiente, "--so-le", "remove", CONTROLE_1, _endereco(0).lower())
    linhas = (tmp_path / "saidas.tsv").read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 64
    assert linhas[-1].split("\t")[1:] == ["-", _endereco(0)]


INICIO_DA_REMOCAO = "        cmd+=\"if [ -f '${LIB_DEST}/bt_active_mode.sh' ]; then \"\n"
FIM_DA_REMOCAO = "        done\n"


def test_a_remocao_das_regras_devolve_o_le_e_apaga_o_que_se_aprendeu(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    lib, varlib = tmp_path / "lib", tmp_path / "varlib"
    lib.mkdir()
    (lib / "bt_active_mode.sh").write_bytes((RAIZ / "scripts" / "bt_active_mode.sh").read_bytes())
    ambiente["HEFESTO_LE_MARCAS"] = str(varlib / "le-desligado")
    ambiente["HEFESTO_LE_APRENDIDOS"] = str(varlib / "trava-na-busca-le.tsv")
    (varlib).mkdir()
    (varlib / "trava-na-busca-le.tsv").write_text("33fa:0010\tsemente\n", encoding="utf-8")
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1)
    assert (varlib / "le-desligado" / MARCA_DO_FRAGIL).exists()
    texto = (RAIZ / "scripts" / "install-host-udev.sh").read_text(encoding="utf-8")
    inicio = texto.index(INICIO_DA_REMOCAO)
    trecho = texto[inicio:texto.index(FIM_DA_REMOCAO, inicio) + len(FIM_DA_REMOCAO)]
    roteiro = (f"LIB_DEST='{lib}'\nBONDS_DEST='{varlib}'\nARQUIVOS_DA_LIB=(bt_active_mode.sh)\ncmd=''\n"
               f"{trecho}eval \"$cmd\"\n")
    subprocess.run(["bash", "-c", roteiro], env=ambiente, check=True, timeout=30)
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    assert not (varlib / "le-desligado").exists()
    assert not (varlib / "trava-na-busca-le.tsv").exists()
    assert not (lib / "bt_active_mode.sh").exists()


def _apelido_pelo_script(tmp: Path, estado: Path) -> Path:
    banca = Ensaio(tmp / "banca", alias={"hci0": "Sala", "hci1": "Quarto"}, adaptadores={"hci1": "Quarto"})
    bond = banca.lib / ADAPTADORES["hci1"] / "AA:BB:CC:00:00:53"
    bond.mkdir(parents=True)
    (bond / "info").write_text("[General]\nName=Pro Controller\n", encoding="utf-8")
    assert banca.rodar(HEFESTO_BT_APELIDOS=str(estado / "apelidos.tsv")).returncode == 0
    return estado / "apelidos.tsv"


def _core_pattern_pela_captura(tmp: Path, estado: Path) -> Path:
    raiz = estado.parents[2]
    coredump = raiz / "usr" / "lib" / "systemd" / "systemd-coredump"
    coredump.parent.mkdir(parents=True, exist_ok=True)
    coredump.write_text("#!/usr/bin/env bash\n", encoding="utf-8")
    coredump.chmod(0o755)
    (raiz / "proc" / "sys" / "kernel").mkdir(parents=True, exist_ok=True)
    (raiz / "proc" / "sys" / "kernel" / "core_pattern").write_text("core\n", encoding="utf-8")
    fakes = tmp / "fakes-da-captura"
    fakes.mkdir(parents=True)
    for nome in ("sysctl", "systemctl", "systemd-run"):
        (fakes / nome).write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        (fakes / nome).chmod(0o755)
    ambiente = {k: v for k, v in os.environ.items() if not k.startswith("SUDO_")}
    subprocess.run(
        ["bash", str(RAIZ / "scripts" / "bt_crash_capture.sh"), "--on"],
        env={**ambiente, "PATH": f"{fakes}:{os.environ['PATH']}", "HEFESTO_CAPTURA_RAIZ": str(raiz)},
        check=True, timeout=30, capture_output=True,
    )
    return estado / "core-pattern.anterior"


@pytest.mark.parametrize("escrever", [_apelido_pelo_script, _core_pattern_pela_captura],
                         ids=["apelidos", "core-pattern"])
def test_a_pasta_de_estado_do_root_nao_perde_o_modo(tmp_path: Path, escrever: Any) -> None:
    estado = tmp_path / "raiz" / "var" / "lib" / "hefesto-dualsense4unix"
    estado.mkdir(parents=True)
    estado.chmod(0o755)
    arquivo = escrever(tmp_path, estado)
    assert stat.S_IMODE(estado.stat().st_mode) == 0o755
    assert stat.S_IMODE(arquivo.stat().st_mode) == 0o600
    shutil.rmtree(estado)
    escrever(tmp_path / "de-novo", estado)
    assert stat.S_IMODE(estado.stat().st_mode) == 0o755


PASTA_DO_ESTADO = "/var/lib/hefesto-dualsense4unix"
_MODO_NO_ALVO = re.compile(
    r"(?:install\s[^|;&]*?-m\s*|mkdir\s[^|;&]*?-m\s*|chmod\s+)0?([0-7]{3})\s+([^|;&]+)")


def _roteiros_versionados() -> list[Path]:
    return [RAIZ / "install.sh", RAIZ / "uninstall.sh", *sorted((RAIZ / "scripts").rglob("*.sh"))]


def _mexe_no_modo_da_pasta_do_estado(linha: str, nomes_da_pasta: set[str]) -> bool:
    for modo, alvo in _MODO_NO_ALVO.findall(linha):
        if modo == "755":
            continue
        primeiro = alvo.split()[0].strip("\"'")
        variavel = re.fullmatch(r"\$\{?(\w+)\}?", primeiro)
        if primeiro.rstrip("/") == PASTA_DO_ESTADO or (variavel and variavel.group(1) in nomes_da_pasta):
            return True
        if ("%/*}" in primeiro or "$(dirname" in alvo) and "[[ -d" not in linha:
            return True
    return False


def test_nenhum_roteiro_fecha_o_modo_da_pasta_de_estado_do_root() -> None:
    textos = {caminho: caminho.read_text(encoding="utf-8") for caminho in _roteiros_versionados()}
    nomes_da_pasta = {
        nome for texto in textos.values()
        for nome in re.findall(rf"(\w+)=[\"']?(?:\$\{{\w+:-)?{re.escape(PASTA_DO_ESTADO)}\}}?[\"']?\s*$",
                               texto, re.MULTILINE)
    }
    assert {"LEGIVEL", "BONDS_DEST"} <= nomes_da_pasta
    achados = [
        f"{caminho.relative_to(RAIZ)}:{numero}: {linha.strip()}"
        for caminho, texto in textos.items()
        for numero, linha in enumerate(texto.splitlines(), 1)
        if _mexe_no_modo_da_pasta_do_estado(linha, nomes_da_pasta)
    ]
    assert achados == []
    for linha in ('install -d -m 700 "${APELIDOS%/*}" 2>/dev/null || true',
                  f"install -d -m 0700 {PASTA_DO_ESTADO}", 'chmod 700 "${LEGIVEL}"'):
        assert _mexe_no_modo_da_pasta_do_estado(linha, nomes_da_pasta), linha


def _faltam_pelo_doctor(regra: str, *pastas: Path) -> str:
    feito = subprocess.run(
        ["bash", "-c", 'regra="$1"; shift; pastas=("$@"); set --; source "$DOCTOR_SH"; '
         '_roteiros_que_faltam_a_regra "$regra" "${pastas[@]}"', "doctor", regra, *map(str, pastas)],
        capture_output=True, text=True, timeout=60, check=False,
        env={"PATH": "/usr/bin:/bin", "DOCTOR_SH": str(RAIZ / "scripts" / "doctor.sh"), "HOME": str(pastas[0])},
    )
    assert feito.returncode == 0, feito.stderr
    return feito.stdout.strip()


def _regra_do_radio_em(pasta: Path, roteiros: Path, regra: str = "82-nintendo-pro-nosniff.rules") -> None:
    feito = subprocess.run(["bash", str(RAIZ / "scripts" / "regra_do_pacote.sh"),
                            str(RAIZ / "assets" / regra), str(pasta), str(roteiros)],
                           capture_output=True, text=True, timeout=30, check=False)
    assert feito.returncode == 0, feito.stderr


@pytest.mark.parametrize(("regra", "nomes"), [
    ("82-nintendo-pro-nosniff.rules", {"bt_active_mode.sh", "bt_nosniff_now.sh"}),
    ("83-hefesto-bond-snapshot.rules", {"bt_bonds_snapshot.sh"}),
], ids=["82", "83"])
def test_o_doctor_le_o_alvo_da_regra_do_radio_que_vence(tmp_path: Path, regra: str, nomes: set[str]) -> None:
    etc, pacote, roteiros, outros = (tmp_path / n for n in ("etc", "pacote", "roteiros", "outros"))
    for pasta in (etc, pacote, roteiros, outros):
        pasta.mkdir()
    _regra_do_radio_em(pacote, roteiros, regra)
    assert set(_faltam_pelo_doctor(regra, etc, pacote).split()) == {str(roteiros / n) for n in nomes}
    for nome in nomes:
        (roteiros / nome).write_text("#!/bin/sh\n", encoding="utf-8")
    assert _faltam_pelo_doctor(regra, etc, pacote) == ""
    _regra_do_radio_em(etc, outros, regra)
    assert set(_faltam_pelo_doctor(regra, etc, pacote).split()) == {str(outros / n) for n in nomes}
    assert _faltam_pelo_doctor(regra, tmp_path / "vazia") == ""


PATH_SEGURO = "/usr/sbin:/usr/bin:/sbin:/bin"


def _abertura_do_root(texto: str) -> str | None:
    achado = re.match(r'#!/bin/bash\n(if \[\[ "\$\{EUID\}" -eq 0 \]\]; then\n.*?\nfi\n)', texto, re.DOTALL)
    return achado.group(1) if achado and PATH_SEGURO in achado.group(1) else None


def _no_root_de_mentira(abertura: str, ambiente: dict[str, str]) -> list[str]:
    feito = subprocess.run(["unshare", "-r", "bash", "-c", abertura + 'command -v ferramenta || echo nada\necho "$PATH"'],
                           env=ambiente, capture_output=True, text=True, timeout=30, check=False)
    if feito.returncode != 0 and "unshare" in feito.stderr:
        pytest.skip(f"sem espaço de usuário para o root de mentira: {feito.stderr.strip()}")
    assert feito.returncode == 0, feito.stderr
    return feito.stdout.splitlines()


def test_todo_roteiro_root_acha_o_binario_do_pacote_sem_abrir_o_path_de_quem_chama(tmp_path: Path) -> None:
    textos = {p.name: p.read_text(encoding="utf-8") for p in sorted((RAIZ / "scripts").glob("*.sh"))}
    fixa = re.compile(rf'^\s*(export\s+)?PATH=["\']?(\$\{{_do_pacote\}})?{re.escape(PATH_SEGURO)}', re.MULTILINE)
    com_o_path = {nome for nome, texto in textos.items() if fixa.search(texto)} - {"wifi_usb.sh"}
    aberturas = {nome: _abertura_do_root(textos[nome]) for nome in com_o_path}
    assert {"bt_active_mode.sh", "bt_nosniff_now.sh", "bt_bonds_snapshot.sh", "hefesto_acionador_raiz.sh"} <= set(aberturas)
    assert None not in aberturas.values(), aberturas
    assert len(set(aberturas.values())) == 1, aberturas
    abertura = aberturas["bt_active_mode.sh"]
    assert abertura is not None
    pacote, chamador, partilhada = tmp_path / "pacote", tmp_path / "chamador", tmp_path / "partilhada"
    for pasta in (pacote, chamador, partilhada):
        pasta.mkdir()
        (pasta / "ferramenta").write_text("#!/bin/sh\n", encoding="utf-8")
        (pasta / "ferramenta").chmod(0o755)
    partilhada.chmod(0o1777)
    base = {"PATH": f"{chamador}:/usr/bin:/bin", "SUDO_USER": "alguem", "HOME": str(tmp_path)}
    achado, caminho = _no_root_de_mentira(abertura, {**base, "HEFESTO_PATH_DO_PACOTE": f"relativo:{pacote}:/nada"})
    assert achado == str(pacote / "ferramenta")
    assert caminho == f"{pacote}:{PATH_SEGURO}"
    for recusada in ("/", str(partilhada)):
        achado, caminho = _no_root_de_mentira(abertura, {**base, "HEFESTO_PATH_DO_PACOTE": recusada})
        assert (achado, caminho) == ("nada", PATH_SEGURO), recusada
    achado, caminho = _no_root_de_mentira(abertura, base)
    assert (achado, caminho) == ("nada", PATH_SEGURO)
