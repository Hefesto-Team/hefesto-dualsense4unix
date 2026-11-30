"""A bateria do computador se reconhece pelo tipo, e não pelo nome.

(A-BATERIA-DO-COMPUTADOR-SE-RECONHECE-PELO-TIPO-01, decisão
D-1310-A-ENERGIA-USB-DE-DESKTOP-SO-SEM-BATERIA.)

As duas regras udev largas (todo host USB e todo Bluetooth USB) só valem em computador
sem bateria. Bateria do computador é uma fonte de ``power_supply`` com ``type=Battery`` e
``scope`` diferente de ``Device``, qualquer que seja o nome (``BATT``, ``BAT2``, ``CMB0``,
``macsmc-battery``). Cada regra pergunta isso na hora do evento, por ``PROGRAM``, em vez de
testar a existência de ``BAT0`` ou ``BAT1``. Tudo roda sobre um ``power_supply`` de mentira:
o ``/sys`` do programa da regra é trocado pelo de ``tmp_path``.
"""

from __future__ import annotations

import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations.bateria_do_computador import tem_bateria

RAIZ = Path(__file__).resolve().parents[2]
REGRA_DISPOSITIVOS = RAIZ / "assets" / "81-hefesto-usb-power.rules"
REGRA_HOSTS = RAIZ / "assets" / "81-hefesto-usb-host-power.rules"
LIB = RAIZ / "scripts" / "lib" / "camada_de_maquina.sh"
BASH = shutil.which("bash") or "/bin/bash"

Fonte = tuple[str | None, str | None]

COM_BATERIA: dict[str, dict[str, Fonte]] = {
    "BAT0": {"BAT0": ("Battery", "System")},
    "BAT1": {"BAT1": ("Battery", "System")},
    "BATT": {"BATT": ("Battery", "System")},
    "BAT2": {"BAT2": ("Battery", "System")},
    "CMB0": {"CMB0": ("Battery", "System")},
    "macsmc": {"macsmc-battery": ("Battery", "System")},
    "sem-scope": {"BATX": ("Battery", None)},
    "com-adaptador-e-controle": {
        "AC": ("Mains", None),
        "BATT": ("Battery", "System"),
        "ps-controller-battery-aa:bb:cc:00:00:ff": ("Battery", "Device"),
    },
}
SEM_BATERIA: dict[str, dict[str, Fonte]] = {
    "vazio": {},
    "so-controle": {"ps-controller-battery-aa:bb:cc:00:00:ff": ("Battery", "Device")},
    "so-tomada": {"AC": ("Mains", None)},
    "no-break": {"ups0": ("UPS", "System")},
    "mouse-sem-fio": {"hidpp_battery_0": ("Battery", "Device")},
}


def _sys_com(tmp_path: Path, fontes: dict[str, Fonte]) -> Path:
    sys_falso = tmp_path / "sys"
    base = sys_falso / "class" / "power_supply"
    base.mkdir(parents=True)
    for nome, (tipo, escopo) in fontes.items():
        (base / nome).mkdir()
        if tipo is not None:
            (base / nome / "type").write_text(tipo + "\n", encoding="utf-8")
        if escopo is not None:
            (base / nome / "scope").write_text(escopo + "\n", encoding="utf-8")
    return sys_falso


def _chaves(linha: str) -> list[str]:
    return [c.strip() for c in re.findall(r'(?:[^,"]|"[^"]*")+', linha) if c.strip()]


def _linhas(regra: Path) -> list[str]:
    return [
        ln.strip()
        for ln in regra.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.lstrip().startswith("#")
    ]


def _linha_larga(regra: Path) -> str:
    if regra == REGRA_HOSTS:
        (linha,) = _linhas(regra)
        return linha
    (linha,) = [ln for ln in _linhas(regra) if 'ATTR{bDeviceClass}=="e0"' in ln]
    return linha


def _aplica(linha: str, sys_falso: Path) -> bool:
    """A parte de bateria da linha deixa a escrita valer? (o resto casa por construção)"""
    for chave in _chaves(linha):
        m = re.fullmatch(r'(?P<k>[A-Z]+)(?:\{(?P<a>[^}]*)\})?(?P<op>==|!=|=)"(?P<v>[^"]*)"', chave)
        assert m is not None, f"chave que o casador não entende: {chave!r}"
        k, op, v = m["k"], m["op"], m["v"]
        if k == "TEST" and v.startswith("/sys/"):
            bate = (sys_falso / v[len("/sys/") :]).exists()
        elif k == "PROGRAM":
            programa = v.replace("$$", "$").replace("/sys/", f"{sys_falso}/")
            r = subprocess.run(
                shlex.split(programa), capture_output=True, text=True, timeout=30, check=False
            )
            bate = r.returncode == 0
        else:
            continue
        if (op == "==") != bate:
            return False
    return True


def _bash_diz_bateria(sys_falso: Path) -> bool:
    r = subprocess.run(
        [BASH, "-c", f'ROOT_DIR="{RAIZ}"; source "{LIB}"; _desempenho_tem_bateria'],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={
            "PATH": "/usr/bin:/bin",
            "HOME": str(sys_falso.parent),
            "HEFESTO_DESEMPENHO_SYS": str(sys_falso),
        },
    )
    return r.returncode == 0


REGRAS = [
    pytest.param(REGRA_HOSTS, id="host-pci"),
    pytest.param(REGRA_DISPOSITIVOS, id="bluetooth-e0"),
]


@pytest.mark.parametrize("regra", REGRAS)
@pytest.mark.parametrize("cenario", sorted(COM_BATERIA))
def test_computador_com_bateria_de_qualquer_nome_pula_a_linha_larga(
    tmp_path: Path, regra: Path, cenario: str
) -> None:
    sys_falso = _sys_com(tmp_path, COM_BATERIA[cenario])
    assert not _aplica(_linha_larga(regra), sys_falso), cenario


@pytest.mark.parametrize("regra", REGRAS)
@pytest.mark.parametrize("cenario", sorted(SEM_BATERIA))
def test_computador_sem_bateria_aplica_a_linha_larga(
    tmp_path: Path, regra: Path, cenario: str
) -> None:
    sys_falso = _sys_com(tmp_path, SEM_BATERIA[cenario])
    assert _aplica(_linha_larga(regra), sys_falso), cenario


@pytest.mark.parametrize("cenario", sorted(COM_BATERIA))
def test_as_linhas_por_fabricante_valem_com_bateria_de_qualquer_nome(
    tmp_path: Path, cenario: str
) -> None:
    sys_falso = _sys_com(tmp_path, COM_BATERIA[cenario])
    por_fabricante = [ln for ln in _linhas(REGRA_DISPOSITIVOS) if "ATTR{idVendor}" in ln]
    assert len(por_fabricante) == 4
    assert all(_aplica(ln, sys_falso) for ln in por_fabricante)


@pytest.mark.parametrize("regra", REGRAS)
def test_a_regra_nao_testa_o_nome_da_bateria(regra: Path) -> None:
    texto = "\n".join(_linhas(regra))
    assert "power_supply/BAT" not in texto
    assert "PROGRAM==" in _linha_larga(regra)


@pytest.mark.parametrize("cenario", sorted({**COM_BATERIA, **SEM_BATERIA}))
def test_os_quatro_detectores_dizem_a_mesma_coisa(tmp_path: Path, cenario: str) -> None:
    fontes = {**COM_BATERIA, **SEM_BATERIA}[cenario]
    esperado = cenario in COM_BATERIA
    sys_falso = _sys_com(tmp_path, fontes)
    pasta = sys_falso / "class" / "power_supply"
    assert tem_bateria(pasta) is esperado
    assert _bash_diz_bateria(sys_falso) is esperado
    assert (not _aplica(_linha_larga(REGRA_HOSTS), sys_falso)) is esperado
    assert (not _aplica(_linha_larga(REGRA_DISPOSITIVOS), sys_falso)) is esperado


def test_o_casador_morde_a_regra_que_volta_aos_dois_nomes(tmp_path: Path) -> None:
    """Com a guarda antiga (BAT0 e BAT1) o casador faz BATT virar desktop: a régua morde."""
    antiga = (
        'ACTION=="add|change", SUBSYSTEM=="pci", ATTR{class}=="0x0c03*", '
        'TEST!="/sys/class/power_supply/BAT0", TEST!="/sys/class/power_supply/BAT1", '
        'TEST=="power/control", ATTR{power/control}="on"'
    )
    sys_falso = _sys_com(tmp_path, COM_BATERIA["BATT"])
    assert _aplica(antiga, sys_falso)
    assert not _aplica(_linha_larga(REGRA_HOSTS), sys_falso)
