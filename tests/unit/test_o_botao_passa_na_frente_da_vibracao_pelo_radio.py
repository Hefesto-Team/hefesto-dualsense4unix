from __future__ import annotations

import os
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
