from __future__ import annotations

import fnmatch
import os
import re
import stat
import subprocess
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


ADAPTADOR_FRAGIL = ADAPTADOR_A.upper()
APARELHO_LE = "02:FE:00:00:00:01"


def _radio_le(tmp: Path, *, usb: str = "33FA:0010", le: str = "on", con: list[str]) -> dict[str, str]:
    pasta = tmp / "fakes"
    pasta.mkdir()
    (tmp / "bt").mkdir()
    (tmp / "sys" / "hci0" / "device").mkdir(parents=True)
    vid, pid = usb.split(":")
    (tmp / "sys" / "hci0" / "device" / "modalias").write_text(f"usb:v{vid}p{pid}d0100dcE0\n", encoding="utf-8")
    (tmp / "le").write_text(f"{le}\n", encoding="utf-8")
    (tmp / "con").write_text("".join(f"{linha}\n" for linha in con), encoding="utf-8")
    controle = f"/org/bluez/hci0/dev_{CONTROLE_1.upper().replace(':', '_')}"
    corpos = {
        "id": "echo 0",
        "hciconfig": 'echo "Link policy: RSWITCH HOLD SNIFF PARK"',
        "hcitool": "exit 0",
        "busctl": f"""
case "$1" in
  status) exit 0 ;;
  tree) printf '%s\\n' /org/bluez/hci0 '{controle}' ;;
  get-property) [[ "$3 $5" == "{controle} Class" ]] && echo "u 9480" ;;
esac""",
        "btmgmt": f"""
[[ "$1" == --index ]] && shift 2
case "$1" in
  info)
    ajuste=""; [[ "$(cat '{tmp}/le')" == on ]] && ajuste="le "
    printf 'hci0:\\tPrimary controller\\n\\taddr {ADAPTADOR_FRAGIL} version 13 manufacturer 93\\n'
    printf '\\tcurrent settings: powered bondable ssp br/edr %ssecure-conn\\n' "$ajuste" ;;
  con) cat '{tmp}/con' ;;
  le) printf 'le %s\\n' "$2" >> '{tmp}/pedidos'; printf '%s\\n' "$2" > '{tmp}/le' ;;
esac""",
        "systemd-run": """
while [[ "$1" == --* ]]; do
    [[ "$1" == --setenv=* ]] && export "${1#--setenv=}"
    shift
done
unset DEVPATH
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
        "HEFESTO_BT_LOG_DEST": str(tmp / "diario"),
    }


def _borda(tmp: Path, ambiente: dict[str, str], *args: str, con: list[str] | None = None) -> None:
    if con is not None:
        (tmp / "con").write_text("".join(f"{linha}\n" for linha in con), encoding="utf-8")
    subprocess.run(
        ["bash", str(RAIZ / "scripts" / "bt_active_mode.sh"), *args],
        env=ambiente, check=True, timeout=30,
    )


def _marcas(tmp: Path) -> list[str]:
    pasta = tmp / "marcas"
    return sorted(p.name for p in pasta.iterdir() if not p.name.startswith(".")) if pasta.exists() else []


CONTROLE_NO_RADIO = f"{CONTROLE_1.upper()} type BR/EDR"


def test_o_controle_no_adaptador_que_trava_na_busca_le_desliga_o_le_e_o_ultimo_que_sai_o_devolve(
    tmp_path: Path,
) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    na_borda = {**ambiente, "DEVPATH": "/devices/virtual/misc/uhid/0005:054C:0CE6.0006"}
    _borda(tmp_path, na_borda, "--so-le", "add", CONTROLE_1)
    assert _pedidos(tmp_path) == ["le off"]
    assert _marcas(tmp_path) == [ADAPTADOR_FRAGIL.replace(":", "")]
    _borda(tmp_path, ambiente, "--quiet")
    assert _pedidos(tmp_path) == ["le off"]
    _borda(tmp_path, na_borda, "--so-le", "remove", CONTROLE_1)
    assert _pedidos(tmp_path) == ["le off", "le on"]
    assert _marcas(tmp_path) == []


def test_o_le_desligado_pelo_hefesto_volta_no_desinstalar(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1)
    _borda(tmp_path, ambiente, "--devolver-le")
    assert _pedidos(tmp_path) == ["le off", "le on"]
    assert not (tmp_path / "marcas").exists()


@pytest.mark.parametrize(
    ("usb", "le", "con", "no_diario"),
    [
        ("0BDA:8771", "on", [CONTROLE_NO_RADIO], ""),
        ("33FA:0010", "on", [CONTROLE_NO_RADIO, f"{APARELHO_LE} type LE Random"], "aparelho LE ligado"),
        ("33FA:0010", "off", [CONTROLE_NO_RADIO], ""),
        ("33FA:0010", "on", [f"{CLONE} type BR/EDR"], ""),
    ],
    ids=["fora-da-lista", "com-aparelho-le", "le-desligado-por-quem-usa", "sem-controle"],
)
def test_o_le_fica_como_esta_quando_nao_e_o_hefesto_que_o_desligaria(
    tmp_path: Path, usb: str, le: str, con: list[str], no_diario: str
) -> None:
    ambiente = _radio_le(tmp_path, usb=usb, le=le, con=con)
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1)
    _borda(tmp_path, ambiente, "--so-le", "remove", CONTROLE_1, con=[])
    assert _pedidos(tmp_path) == []
    assert _marcas(tmp_path) == []
    diario = tmp_path / "diario"
    assert no_diario in (diario.read_text(encoding="utf-8") if diario.exists() else "")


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
            partes = texto.split()
            partes[0] = str(RAIZ / "scripts" / Path(partes[0]).name)
            return ["bash", *partes]
    return None


def test_a_regra_do_udev_concilia_o_le_quando_um_controle_entra_ou_sai_pelo_radio(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    for acao, pedidos in (("add", ["le off"]), ("remove", ["le off", "le on"])):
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
