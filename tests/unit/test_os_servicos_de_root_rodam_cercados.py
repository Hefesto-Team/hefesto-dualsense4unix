"""D-2911-OS-SERVICOS-DE-ROOT-RODAM-CERCADOS: o serviço que roda como root tem a segunda barreira.

O watchdog do BlueZ, o snapshot dos bonds, o vigia do dongle Wi-Fi USB e a unit do modo
desempenho (a que o `scripts/desempenho.sh` grava) rodam como root lendo nomes que vêm do rádio ou
falando com o barramento: o disco fica só leitura, o processo perde as capacidades que o roteiro
não usa e as chamadas de sistema ficam nas de serviço. A régua mede com o `systemd-analyze` e
confere que cada caminho que o roteiro escreve continua dentro da cerca.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SYSTEMD = RAIZ / "assets" / "systemd"
DESEMPENHO = RAIZ / "scripts" / "desempenho.sh"
TETO = 5.0
CERCADAS = (
    "hefesto-bt-health-watchdog.service",
    "hefesto-bt-bonds-snapshot.service",
    "hefesto-wifi-usb-vigia.service",
)
DA_CERCA = (
    "ProtectSystem=strict",
    "ProtectKernelModules=yes",
    "ProtectKernelLogs=yes",
    "ProtectControlGroups=yes",
    "ProtectClock=yes",
    "ProtectHostname=yes",
    "RestrictNamespaces=yes",
    "SystemCallFilter=@system-service",
)
DO_BASICO = ("NoNewPrivileges=yes", "ProtectHome=yes", "PrivateTmp=yes")
NOTA = re.compile(r"Overall exposure level for \S+: ([0-9.]+)")
WPA_CLI_NO_TMP = re.compile(r"^(?!\s*#).*\bwpa_cli\b(?![^\n]*\s-s)", re.M)


def _diretivas(texto: str) -> list[str]:
    return [ln.strip() for ln in texto.splitlines() if ln.strip() and not ln.startswith(("#", "["))]


def _valor(texto: str, chave: str) -> list[str]:
    return [d.split("=", 1)[1] for d in _diretivas(texto) if d.startswith(f"{chave}=")]


def nota_offline(texto: str, tmp: Path, nome: str = "unidade.service") -> float | None:
    arquivo = tmp / nome
    arquivo.write_text(texto, encoding="utf-8")
    feito = subprocess.run(
        ["systemd-analyze", "security", "--offline=true", str(arquivo)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    achado = NOTA.search(feito.stdout)
    return float(achado.group(1)) if achado else None


def sem_a_cerca(texto: str) -> str:
    fora = set(DA_CERCA) | {"RestrictAddressFamilies", "CapabilityBoundingSet", "ReadWritePaths"}
    return "\n".join(
        ln for ln in texto.splitlines() if ln.split("=", 1)[0] not in fora and ln not in DA_CERCA
    )


def a_unit_do_desempenho(tmp: Path, gerenciador: str) -> str:
    """A unit que o `desempenho.sh` grava, num prefixo de mentira e com o gerenciador dublê."""
    bin_ = tmp / f"bin-{gerenciador}"
    bin_.mkdir()
    if gerenciador == "system76-power":
        (bin_ / "system76-power").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    else:
        (bin_ / "powerprofilesctl").write_text(
            "#!/bin/sh\n[ \"$1\" = list ] && printf '* performance:\\n'\nexit 0\n", encoding="utf-8"
        )
    for arquivo in bin_.iterdir():
        arquivo.chmod(0o755)
    raiz = tmp / f"raiz-{gerenciador}"
    raiz.mkdir()
    feito = subprocess.run(
        ["bash", str(DESEMPENHO), "aplicar", "perfil"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
        env={
            "PATH": "/usr/bin:/bin",
            "HEFESTO_DESEMPENHO_RAIZ": str(raiz),
            "HEFESTO_DESEMPENHO_BIN": str(bin_),
        },
    )
    unit = raiz / "etc" / "systemd" / "system" / "hefesto-desempenho.service"
    assert unit.is_file(), feito.stdout + feito.stderr
    return unit.read_text(encoding="utf-8")


def _unidades(tmp: Path) -> dict[str, str]:
    unidades = {n: (SYSTEMD / n).read_text(encoding="utf-8") for n in CERCADAS}
    for gerenciador in ("system76-power", "power-profiles-daemon"):
        unidades[f"hefesto-desempenho-{gerenciador}.service"] = a_unit_do_desempenho(
            tmp, gerenciador
        )
    return unidades


@pytest.fixture(scope="module")
def unidades(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    return _unidades(tmp_path_factory.mktemp("cercadas"))


def _roteiro(texto: str) -> str:
    """O texto do roteiro da casa que a unit roda (o último `ExecStart`), ou vazio."""
    for linha in reversed(_valor(texto, "ExecStart")):
        caminho = RAIZ / "scripts" / Path(linha.lstrip("-+@!:").split()[0]).name
        if caminho.is_file():
            return caminho.read_text(encoding="utf-8")
    return ""


def fala_com_o_wpa_supplicant(texto: str) -> bool:
    """O roteiro chama o `wpa_cli` sem `-s`: o socket de cliente dele mora no /tmp do sistema."""
    return bool(WPA_CLI_NO_TMP.search(_roteiro(texto)))


def tmp_que_cala_o_wpa(texto: str) -> list[str]:
    """O que impede o wpa_supplicant de responder ao `wpa_cli` de uma unit cercada."""
    if not fala_com_o_wpa_supplicant(texto):
        return []
    problemas = []
    if "PrivateTmp=yes" in _diretivas(texto):
        problemas.append("PrivateTmp=yes")
    if "/tmp" not in " ".join(_valor(texto, "ReadWritePaths")).split():
        problemas.append("/tmp fora dos ReadWritePaths")
    return problemas


def faltas(texto: str) -> list[str]:
    """O que a cerca de uma unit de root pede e a unit não traz."""
    diretivas = _diretivas(texto)
    chaves = {d.split("=", 1)[0] for d in diretivas}
    basico = [
        e for e in DO_BASICO if not (e == "PrivateTmp=yes" and fala_com_o_wpa_supplicant(texto))
    ]
    faltam = [e for e in (*DA_CERCA, *basico) if e not in diretivas]
    return faltam + [
        c for c in ("RestrictAddressFamilies", "CapabilityBoundingSet") if c not in chaves
    ]


def test_cada_unit_de_root_traz_a_cerca_inteira(unidades: dict[str, str]) -> None:
    """Prova da D-2911-OS-SERVICOS-DE-ROOT-RODAM-CERCADOS."""
    assert {nome: faltas(texto) for nome, texto in unidades.items()} == {
        nome: [] for nome in unidades
    }


def test_o_desempenho_nao_guarda_capacidade_nenhuma(unidades: dict[str, str]) -> None:
    for nome, texto in unidades.items():
        if "desempenho" in nome:
            assert _valor(texto, "CapabilityBoundingSet") == [""], nome
            assert _valor(texto, "RestrictAddressFamilies") == ["AF_UNIX"], nome


def test_o_watchdog_so_guarda_o_que_o_radio_pede(unidades: dict[str, str]) -> None:
    texto = unidades["hefesto-bt-health-watchdog.service"]
    caps = set(_valor(texto, "CapabilityBoundingSet")[0].split())
    assert {"CAP_NET_ADMIN", "CAP_NET_RAW"} <= caps
    assert not caps & {"CAP_SYS_ADMIN", "CAP_SYS_MODULE", "CAP_SYS_PTRACE", "CAP_SYS_RAWIO"}, caps
    assert "AF_BLUETOOTH" in _valor(texto, "RestrictAddressFamilies")[0].split()


def test_o_que_o_watchdog_escreve_cabe_nos_caminhos_da_cerca(unidades: dict[str, str]) -> None:
    texto = unidades["hefesto-bt-health-watchdog.service"]
    liberados = " ".join(_valor(texto, "ReadWritePaths")).split()
    roteiro = (RAIZ / "scripts" / "bt_health_watchdog.sh").read_text(encoding="utf-8")
    escritos = set(re.findall(r"^(?:STAMP_RESTART|STAMP_DIR)=(/\S+)", roteiro, re.M))
    escritos.add(re.search(r'DIARIO_DO_RADIO="(/[^"]+)"', roteiro).group(1))  # type: ignore[union-attr]
    escritos.add(re.search(r'TRAVA_DO_RADIO="(/[^"]+)"', roteiro).group(1))  # type: ignore[union-attr]
    ponte = (RAIZ / "scripts" / "bt_ponte_privilegiada.sh").read_text(encoding="utf-8")
    escritos.add(re.search(r"HEFESTO_PONTE_STAMPS:-(/[^}]+)\}", ponte).group(1))  # type: ignore[union-attr]
    assert len(escritos) >= 4, escritos
    for caminho in sorted(escritos):
        assert any(caminho == p or caminho.startswith(p.rstrip("/") + "/") for p in liberados), (
            f"{caminho} não cabe em {liberados}"
        )


def test_o_estado_do_vigia_mora_no_diretorio_de_execucao_que_a_unit_cria(
    unidades: dict[str, str],
) -> None:
    texto = unidades["hefesto-wifi-usb-vigia.service"]
    roteiro = (RAIZ / "scripts" / "wifi_usb.sh").read_text(encoding="utf-8")
    estado = re.search(r'ESTADO="\$\{HEFESTO_WIFI_ESTADO:-(/run/[^}]+)\}"', roteiro)
    assert estado, "o wifi_usb.sh mudou onde guarda o estado dos tiques"
    assert _valor(texto, "RuntimeDirectory") == [estado.group(1).removeprefix("/run/")]
    assert _valor(texto, "RuntimeDirectoryPreserve") == ["yes"], (
        "o estado conta as falhas de um tique para o outro: o diretório não pode sumir com a unit"
    )


def test_o_snapshot_escreve_so_onde_a_cerca_deixa(unidades: dict[str, str]) -> None:
    texto = unidades["hefesto-bt-bonds-snapshot.service"]
    assert _valor(texto, "ReadWritePaths") == ["/var/lib/hefesto-dualsense4unix"]
    roteiro = (RAIZ / "scripts" / "bt_bonds_snapshot.sh").read_text(encoding="utf-8")
    destino = re.search(r'DST_ROOT="\$\{HEFESTO_BT_SNAP_ROOT:-([^}]+)\}"', roteiro)
    assert destino and destino.group(1).startswith("/var/lib/hefesto-dualsense4unix/")


@pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="sem o systemd-analyze")
def test_nenhuma_unit_de_root_passa_do_teto_de_exposicao(
    unidades: dict[str, str], tmp_path: Path
) -> None:
    todas = dict(unidades)
    todas.update({p.name: p.read_text(encoding="utf-8") for p in SYSTEMD.glob("*.service")})
    notas = {nome: nota_offline(texto, tmp_path, nome) for nome, texto in sorted(todas.items())}
    if all(n is None for n in notas.values()):
        pytest.skip("o systemd-analyze desta máquina não mede unit em modo offline")
    assert None not in notas.values(), notas
    acima = {n: v for n, v in notas.items() if v is not None and v > TETO}
    assert not acima, acima


@pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="sem o systemd-analyze")
@pytest.mark.parametrize("nome", [*CERCADAS, "hefesto-desempenho-system76-power.service"])
def test_mordida_tirar_a_cerca_de_uma_unit_reprova(
    nome: str, unidades: dict[str, str], tmp_path: Path
) -> None:
    com = nota_offline(unidades[nome], tmp_path, "com.service")
    if com is None:
        pytest.skip("o systemd-analyze desta máquina não mede unit em modo offline")
    sem = nota_offline(sem_a_cerca(unidades[nome]), tmp_path, "sem.service")
    assert com <= TETO < (sem or 0), (nome, com, sem)


@pytest.mark.parametrize("nome", [*CERCADAS, "hefesto-desempenho-system76-power.service"])
@pytest.mark.parametrize("tirada", [*DA_CERCA, *DO_BASICO])
def test_mordida_a_regua_estatica_acusa_cada_diretiva_que_sai(
    nome: str, tirada: str, unidades: dict[str, str]
) -> None:
    if tirada not in _diretivas(unidades[nome]):
        assert tirada == "PrivateTmp=yes" and fala_com_o_wpa_supplicant(unidades[nome]), nome
        return
    sem = "\n".join(ln for ln in unidades[nome].splitlines() if ln != tirada)
    assert faltas(unidades[nome]) == []
    assert faltas(sem) == [tirada]


def test_quem_fala_com_o_wpa_supplicant_ve_o_tmp_de_todos(unidades: dict[str, str]) -> None:
    falam = [n for n in CERCADAS if fala_com_o_wpa_supplicant(unidades[n])]
    assert "hefesto-wifi-usb-vigia.service" in falam
    assert {n: tmp_que_cala_o_wpa(unidades[n]) for n in falam} == {n: [] for n in falam}


def test_mordida_o_vigia_com_tmp_privado_reprova(unidades: dict[str, str]) -> None:
    texto = unidades["hefesto-wifi-usb-vigia.service"]
    assert tmp_que_cala_o_wpa(texto + "\nPrivateTmp=yes\n") == ["PrivateTmp=yes"]
    sem_tmp = "\n".join(ln for ln in texto.splitlines() if ln != "ReadWritePaths=/tmp")
    assert tmp_que_cala_o_wpa(sem_tmp) == ["/tmp fora dos ReadWritePaths"]


def reinicia_a_porta_pelo_no(texto: str) -> bool:
    """O roteiro da unit abre o nó do aparelho em /dev/bus/usb para o USBDEVFS_RESET (0x5514)."""
    roteiro = _roteiro(texto)
    return "/bus/usb/" in roteiro and "0x5514" in roteiro


def nos_que_a_cerca_fecha(texto: str) -> list[str]:
    """O nó de /dev que o roteiro abre e a unit fecha: o ProtectClock implica `DeviceAllow`."""
    if "ProtectClock=yes" not in _diretivas(texto) or not reinicia_a_porta_pelo_no(texto):
        return []
    liberados = {v.split()[0] for v in _valor(texto, "DeviceAllow")}
    return [] if "char-usb_device" in liberados else ["char-usb_device"]


def test_o_reset_da_porta_do_vigia_alcanca_o_no_do_dongle(unidades: dict[str, str]) -> None:
    texto = unidades["hefesto-wifi-usb-vigia.service"]
    assert reinicia_a_porta_pelo_no(texto), "o wifi_usb.sh mudou o jeito de reiniciar a porta"
    assert {n: nos_que_a_cerca_fecha(unidades[n]) for n in CERCADAS} == {n: [] for n in CERCADAS}


def test_mordida_o_vigia_sem_o_no_usb_reprova(unidades: dict[str, str]) -> None:
    texto = unidades["hefesto-wifi-usb-vigia.service"]
    sem = "\n".join(ln for ln in texto.splitlines() if not ln.startswith("DeviceAllow="))
    assert nos_que_a_cerca_fecha(sem) == ["char-usb_device"]
