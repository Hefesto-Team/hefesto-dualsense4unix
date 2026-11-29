"""D-2911-A-BATERIA-DO-CONTROLE-VIRTUAL-NAO-APARECE-NO-SISTEMA: o pad virtual não ganha bateria.

O UPower não tem propriedade que esconda um `power_supply`: o nó do pad virtual (endereço forjado
`02:fe:…`) só deixa de aparecer no painel de energia se o `hid-playstation` não o registrar. A
régua compila a função `ps_device_register_battery` de cada fonte guardado do DKMS com dublês do
kernel e a chama com endereços forjados e de outras faixas.
"""

from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from hefesto_dualsense4unix.daemon import battery_journal
from hefesto_dualsense4unix.integrations import uhid_gamepad

RAIZ = Path(__file__).resolve().parents[2]
PACOTE = RAIZ / "assets" / "dkms" / "hid-playstation"
POR_KERNEL = PACOTE / "fonte-por-kernel"
NOVO = "7.2.15-76070215"
ANTIGO = "7.2.6-76070206"
PATCH4 = "0004-HID-playstation-do-not-register-a-battery-for-a-virtual-p.patch"

DUBLES = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
typedef uint8_t u8;
struct power_supply { int x; };
struct power_supply_config { void *drv_data; };
struct power_supply_desc {
    int type; const void *properties; int num_properties; void *get_property; const char *name;
};
struct device { int d; };
struct hid_device { struct device dev; };
struct ps_device {
    struct hid_device *hdev; u8 mac_address[6];
    struct power_supply_desc battery_desc; struct power_supply *battery;
};
#define POWER_SUPPLY_TYPE_BATTERY 1
#define GFP_KERNEL 0
#define ENOMEM 12
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define IS_ERR(p) 0
#define PTR_ERR(p) 0
#define hid_err(...) ((void)0)
#define devm_kasprintf(dev, gfp, fmt, mac) "ps-controller-battery"
static int registrados;
static int ps_power_supply_props[1];
static int ps_battery_get_property(void) { return 0; }
static struct power_supply *devm_power_supply_register(
    struct device *d, struct power_supply_desc *desc, struct power_supply_config *cfg)
{
    static struct power_supply ps;
    registrados++;
    return &ps;
}
static int power_supply_powers(struct power_supply *ps, struct device *d) { return 0; }
"""

CASOS = r"""
int main(int argc, char **argv)
{
    struct hid_device h; struct ps_device dev = { .hdev = &h };
    for (int i = 1; i < argc; i++) {
        unsigned int o[6];
        sscanf(argv[i], "%x:%x:%x:%x:%x:%x", &o[0], &o[1], &o[2], &o[3], &o[4], &o[5]);
        for (int k = 0; k < 6; k++)
            dev.mac_address[5 - k] = (u8)o[k];
        dev.battery = NULL; registrados = 0;
        int rc = ps_device_register_battery(&dev);
        printf("%s rc=%d registrados=%d bateria=%d\n", argv[i], rc, registrados,
               dev.battery != NULL);
    }
    return 0;
}
"""

FORJADOS = ("02:fe:00:00:00:01", "02:fe:00:00:00:04", "02:fe:00:12:00:dd")
OUTRAS_FAIXAS = (
    "e8:47:3a:00:00:56",
    "02:00:1a:00:00:03",
    "01:fe:00:00:00:00",
    "aa:bb:cc:00:fe:02",
    "aa:bb:cc:00:00:ff",
)


def _montado_no_kernel_novo(tmp: Path) -> Path:
    """O `hid-playstation.c` que o gancho do DKMS põe no lugar para o 7.2.15 (a pasta que herda)."""
    destino = tmp / "montado"
    shutil.copytree(PACOTE, destino)
    spec = importlib.util.spec_from_file_location(
        "preparar_hid_playstation_bateria", destino / "preparar-o-fonte.py"
    )
    assert spec and spec.loader
    preparador = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(preparador)
    frase = preparador._do_cache(f"{NOVO}-generic", "hid-playstation", destino)
    assert frase and NOVO in frase, frase
    return destino / "hid-playstation.c"


def _fontes(tmp: Path) -> dict[str, Path]:
    return {
        "raiz": PACOTE / "hid-playstation.c",
        ANTIGO: POR_KERNEL / ANTIGO / "hid-playstation.c",
        NOVO: _montado_no_kernel_novo(tmp),
    }


def _funcao(texto: str) -> str:
    achado = re.search(
        r"^static int ps_device_register_battery\(struct ps_device \*dev\)\n\{.*?^\}\n",
        texto,
        re.M | re.S,
    )
    assert achado, "a função ps_device_register_battery não está no fonte"
    return achado.group(0)


def registrados_por_endereco(funcao: str, tmp: Path, enderecos: tuple[str, ...]) -> dict[str, int]:
    """Compila a função com os dublês do kernel e diz quantas baterias cada endereço registrou."""
    codigo = tmp / "bateria.c"
    codigo.write_text(DUBLES + funcao + CASOS, encoding="utf-8")
    binario = tmp / "bateria"
    feito = subprocess.run(
        ["gcc", "-O0", "-w", "-o", str(binario), str(codigo)],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert feito.returncode == 0, feito.stderr
    saida = subprocess.run(
        [str(binario), *enderecos], capture_output=True, text=True, check=True, timeout=30
    ).stdout
    return {
        m.group(1): int(m.group(2))
        for m in re.finditer(r"^(\S+) rc=0 registrados=(\d) bateria=\d$", saida, re.M)
    }


pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="sem o gcc")


@pytest.mark.parametrize("fonte", ["raiz", ANTIGO, NOVO])
def test_o_pad_virtual_nao_registra_bateria_e_o_controle_de_outra_faixa_registra(
    fonte: str, tmp_path: Path
) -> None:
    """Prova da D-2911-A-BATERIA-DO-CONTROLE-VIRTUAL-NAO-APARECE-NO-SISTEMA."""
    funcao = _funcao(_fontes(tmp_path)[fonte].read_text(encoding="utf-8"))
    registrados = registrados_por_endereco(funcao, tmp_path, FORJADOS + OUTRAS_FAIXAS)
    assert registrados == {**{e: 0 for e in FORJADOS}, **{e: 1 for e in OUTRAS_FAIXAS}}


def test_mordida_sem_a_guarda_o_pad_virtual_ganha_bateria(tmp_path: Path) -> None:
    guarda = "\tif (dev->mac_address[5] == 0x02 && dev->mac_address[4] == 0xfe)\n\t\treturn 0;\n"
    for fonte, caminho in _fontes(tmp_path).items():
        funcao = _funcao(caminho.read_text(encoding="utf-8"))
        assert guarda in funcao, fonte
        registrados = registrados_por_endereco(
            funcao.replace(guarda, ""), tmp_path, FORJADOS + OUTRAS_FAIXAS
        )
        assert set(registrados.values()) == {1}, (fonte, registrados)


def test_a_guarda_casa_o_prefixo_que_o_produto_forja() -> None:
    funcao = _funcao((PACOTE / "hid-playstation.c").read_text(encoding="utf-8"))
    octetos = re.search(
        r"mac_address\[5\] == (0x[0-9a-f]{2}) && dev->mac_address\[4\] == (0x[0-9a-f]{2})", funcao
    )
    assert octetos
    primeiro, segundo = (f"{int(o, 16):02x}" for o in octetos.groups())
    assert f"{primeiro}:{segundo}" == uhid_gamepad.VPAD_MAC_PREFIXO.lower()
    assert f"{primeiro}{segundo}" == battery_journal.PREFIXO_DO_VPAD


def test_o_0004_viaja_na_serie_da_raiz_e_na_do_7_2_6() -> None:
    assert (PACOTE / "patch" / PATCH4).is_file()
    assert (POR_KERNEL / ANTIGO / "patch" / PATCH4).is_file()
    linhas = (PACOTE / "patch" / "BASELINE").read_text(encoding="utf-8").splitlines()
    assert f"PATCH={PATCH4}" in linhas
    assert not (POR_KERNEL / NOVO / "patch").exists(), "o 7.2.15 herda a série do 7.2.6"
    assert not (POR_KERNEL / NOVO / "hid-playstation.c").exists(), "o 7.2.15 herda o fonte do 7.2.6"
