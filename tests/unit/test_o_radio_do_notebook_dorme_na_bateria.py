"""O RADIO DO NOTEBOOK DORME NA BATERIA.

Decisão: D-2911-O-RADIO-DO-NOTEBOOK-DORME-NA-BATERIA (estende a
D-1310-A-ENERGIA-USB-DE-DESKTOP-SO-SEM-BATERIA ao ``enable_autosuspend`` do btusb, a validar).

O passo 3d do ``install.sh`` gravava o modprobe.d do btusb e zerava ``enable_autosuspend`` em toda
máquina, enquanto a regra 81 já deixava o adaptador do notebook com o kernel. Com bateria o passo
não grava, tira o arquivo que um install antigo pôs (só se for idêntico ao do produto) e devolve o
parâmetro a ``Y``; o doctor e o exame não cobram o que o install pula. O ``/sys`` e o ``/etc``
são de mentira, e o trecho do install roda de verdade.
"""

from __future__ import annotations

import gzip
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import exame_da_mesa as exame

RAIZ = Path(__file__).resolve().parents[2]
INSTALL = (RAIZ / "install.sh").read_text(encoding="utf-8")
CAMADA = (RAIZ / "scripts" / "lib" / "camada_de_maquina.sh").read_text(encoding="utf-8")
DOCTOR = RAIZ / "scripts" / "doctor.sh"
CONF = RAIZ / "assets" / "modprobe.d" / "hefesto-btusb-no-autosuspend.conf"
BASH = shutil.which("bash") or "/bin/bash"


def _funcao(texto: str, nome: str) -> str:
    achado = re.search(rf"^{nome}\(\) \{{\n.*?^\}}\n", texto, re.M | re.S)
    assert achado, nome
    return achado.group(0)


def _o_passo() -> str:
    inicio = INSTALL.index('    step "3d" "Bluetooth no máximo (btusb sem autosuspend')
    fim = INSTALL.index('    step "3d" "Bluetooth no máximo — PULADO (sem sudo', inicio)
    corpo = INSTALL[inicio:fim]
    return corpo[: corpo.rindex("else\n")]


class Maquina:
    def __init__(self, tmp: Path, *, bateria: bool, autosuspend_do_kernel: bool = True) -> None:
        self.tmp = tmp
        self.config_do_kernel = tmp / "boot" / "config"
        self.config_do_kernel.parent.mkdir(parents=True)
        self.config_do_kernel.write_text(
            "CONFIG_BT_HCIBTUSB_AUTOSUSPEND=y\n"
            if autosuspend_do_kernel
            else "# CONFIG_BT_HCIBTUSB_AUTOSUSPEND is not set\n",
            encoding="utf-8",
        )
        self.sys = tmp / "sys"
        (self.sys / "class" / "power_supply").mkdir(parents=True)
        if bateria:
            bat = self.sys / "class" / "power_supply" / "BAT0"
            bat.mkdir()
            (bat / "type").write_text("Battery\n", encoding="utf-8")
            (bat / "scope").write_text("System\n", encoding="utf-8")
        self.modprobe = tmp / "etc" / "modprobe.d"
        self.modprobe.mkdir(parents=True)
        self.conf = self.modprobe / "hefesto-btusb-no-autosuspend.conf"
        self.param = tmp / "btusb" / "parameters" / "enable_autosuspend"
        self.param.parent.mkdir(parents=True)
        self.param.write_text("N\n", encoding="utf-8")
        self.raiz = tmp / "raiz"
        (self.raiz / "assets" / "modprobe.d").mkdir(parents=True)
        shutil.copy(CONF, self.raiz / "assets" / "modprobe.d" / CONF.name)
        (self.raiz / "scripts").mkdir()
        (self.raiz / "scripts" / "bluez_config.sh").write_text("exit 0\n", encoding="utf-8")

    def rodar(self, *, ensaio: bool = False) -> subprocess.CompletedProcess[str]:
        passo = _o_passo()
        passo = passo.replace("/etc/modprobe.d/", f"{self.modprobe}/")
        passo = passo.replace("/sys/module/btusb/parameters/enable_autosuspend", str(self.param))
        roteiro = (
            "set -euo pipefail\n"
            f"ROOT_DIR={self.raiz}\n"
            f"export HEFESTO_DESEMPENHO_SYS={self.sys}\n"
            f"export HEFESTO_KERNEL_CONFIG={self.config_do_kernel}\n"
            "step() { :; }\n"
            "warn() { printf 'aviso: %s\\n' \"$*\"; }\n"
            '_faria_root() { echo "FARIA_ROOT $*"; }\n'
            'sudo() { if [[ "${1:-}" == -n ]]; then shift; fi; "$@"; }\n'
            f"{_funcao(CAMADA, '_desempenho_tem_bateria')}\n"
            f"{_funcao(CAMADA, 'opcao_do_modprobe')}\n"
            f"{_funcao(CAMADA, 'config_do_kernel_rodando')}\n"
            f"{_funcao(CAMADA, 'padrao_do_kernel_btusb_autosuspend')}\n"
            f"DRY_RUN={1 if ensaio else 0}\n"
            "if true; then\n"
            f"{passo}\n"
            "fi\n"
            "echo SEGUIU\n"
        )
        return subprocess.run(
            [BASH, "-c", roteiro],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
            env={"PATH": "/usr/bin:/bin", "HOME": str(self.tmp)},
        )

    def valor(self) -> str:
        return self.param.read_text(encoding="utf-8").strip()


class TestOInstall:
    def test_sem_bateria_grava_o_conf_e_zera_o_parametro(self, tmp_path: Path) -> None:
        m = Maquina(tmp_path, bateria=False)
        m.param.write_text("Y\n", encoding="utf-8")

        feito = m.rodar()

        assert feito.returncode == 0, feito.stderr + feito.stdout
        assert m.conf.read_text(encoding="utf-8") == CONF.read_text(encoding="utf-8")
        assert m.valor() == "0"
        assert "SEGUIU" in feito.stdout

    def test_com_bateria_nao_grava_o_conf_nem_zera_o_parametro(self, tmp_path: Path) -> None:
        """D-2911-O-RADIO-DO-NOTEBOOK-DORME-NA-BATERIA."""
        m = Maquina(tmp_path, bateria=True)
        m.param.write_text("Y\n", encoding="utf-8")

        feito = m.rodar()

        assert feito.returncode == 0, feito.stderr + feito.stdout
        assert not m.conf.exists(), "o conf do btusb entrou num computador com bateria"
        assert m.valor() == "Y"
        assert "pulado — este computador tem bateria" in feito.stdout

    def test_com_bateria_tira_o_conf_que_um_install_antigo_pos_e_devolve_o_parametro(
        self, tmp_path: Path
    ) -> None:
        m = Maquina(tmp_path, bateria=True)
        shutil.copy(CONF, m.conf)

        feito = m.rodar()

        assert feito.returncode == 0, feito.stderr + feito.stdout
        assert not m.conf.exists()
        assert m.valor() == "Y"
        assert "tirei o modprobe.d do btusb" in feito.stdout

    def test_com_bateria_o_parametro_volta_ao_que_o_kernel_declara(self, tmp_path: Path) -> None:
        m = Maquina(tmp_path, bateria=True, autosuspend_do_kernel=False)
        shutil.copy(CONF, m.conf)
        m.param.write_text("0\n", encoding="utf-8")

        feito = m.rodar()

        assert feito.returncode == 0, feito.stderr + feito.stdout
        assert not m.conf.exists()
        assert m.valor() == "N"

    def test_sem_config_do_kernel_o_install_diz_que_o_parametro_fica(self, tmp_path: Path) -> None:
        """MORDIDA: devolva o ``&& ... || true`` mudo e o install cala o que não leu."""
        m = Maquina(tmp_path, bateria=True)
        shutil.copy(CONF, m.conf)
        m.config_do_kernel.unlink()

        feito = m.rodar()

        assert feito.returncode == 0, feito.stderr + feito.stdout
        assert m.valor() == "N"
        assert "não li a configuração do kernel" in feito.stdout
        assert "/proc/config.gz" in feito.stdout

    def test_com_a_config_do_kernel_o_install_nao_reclama(self, tmp_path: Path) -> None:
        m = Maquina(tmp_path, bateria=True)
        shutil.copy(CONF, m.conf)

        feito = m.rodar()

        assert "não li a configuração do kernel" not in feito.stdout

    def test_conf_que_nao_e_o_do_produto_fica(self, tmp_path: Path) -> None:
        m = Maquina(tmp_path, bateria=True)
        m.conf.write_text("options btusb enable_autosuspend=0 reset=1\n", encoding="utf-8")

        feito = m.rodar()

        assert feito.returncode == 0, feito.stderr + feito.stdout
        assert "reset=1" in m.conf.read_text(encoding="utf-8")
        assert m.valor() == "N"

    @pytest.mark.parametrize(("bateria", "grava"), [(True, False), (False, True)])
    def test_o_ensaio_diz_o_que_faria_pela_bateria(
        self, tmp_path: Path, bateria: bool, grava: bool
    ) -> None:
        m = Maquina(tmp_path, bateria=bateria)

        feito = m.rodar(ensaio=True)

        assert feito.returncode == 0, feito.stderr
        diz_gravar = "FARIA_ROOT gravar" in feito.stdout and "zerar" in feito.stdout
        assert diz_gravar is grava, feito.stdout
        assert ("não gravar" in feito.stdout) is (not grava), feito.stdout
        assert not m.conf.exists()



def _o_padrao_do_kernel(candidatos: str, tmp: Path) -> subprocess.CompletedProcess[str]:
    roteiro = (
        f"{_funcao(CAMADA, 'config_do_kernel_rodando')}\n"
        f"{_funcao(CAMADA, 'padrao_do_kernel_btusb_autosuspend')}\n"
        "padrao_do_kernel_btusb_autosuspend\n"
    )
    return subprocess.run(
        [BASH, "-c", roteiro],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp), "HEFESTO_KERNEL_CONFIG": candidatos},
    )


class TestAConfigDoKernelEmTodaDistro:
    """O Arch não traz ``/boot/config-*``: a config do kernel rodando vem do ``/proc/config.gz``."""

    @pytest.mark.parametrize(("linha", "esperado"), [
        ("CONFIG_BT_HCIBTUSB_AUTOSUSPEND=y", "Y"),
        ("# CONFIG_BT_HCIBTUSB_AUTOSUSPEND is not set", "N"),
    ])
    def test_sem_boot_config_le_o_proc_config_gz(
        self, tmp_path: Path, linha: str, esperado: str
    ) -> None:
        gz = tmp_path / "proc" / "config.gz"
        gz.parent.mkdir()
        gz.write_bytes(gzip.compress(f"CONFIG_BT=m\n{linha}\n".encode()))

        feito = _o_padrao_do_kernel(f"{tmp_path / 'boot' / 'nao-ha'}:{gz}", tmp_path)

        assert (feito.returncode, feito.stdout) == (0, esperado), feito.stderr

    def test_o_primeiro_que_existe_vence(self, tmp_path: Path) -> None:
        boot = tmp_path / "config"
        boot.write_text("# CONFIG_BT_HCIBTUSB_AUTOSUSPEND is not set\n", encoding="utf-8")
        gz = tmp_path / "config.gz"
        gz.write_bytes(gzip.compress(b"CONFIG_BT_HCIBTUSB_AUTOSUSPEND=y\n"))

        feito = _o_padrao_do_kernel(f"{boot}:{gz}", tmp_path)

        assert (feito.returncode, feito.stdout) == (0, "N"), feito.stderr

    def test_sem_config_nenhuma_nao_inventa_valor(self, tmp_path: Path) -> None:
        feito = _o_padrao_do_kernel(f"{tmp_path / 'a'}:{tmp_path / 'b.gz'}", tmp_path)

        assert (feito.returncode, feito.stdout) == (1, "")

    def test_a_lista_de_fabrica_cobre_debian_fedora_e_arch(self) -> None:
        corpo = _funcao(CAMADA, "config_do_kernel_rodando")

        for caminho in ('"/boot/config-${k}"', '"/lib/modules/${k}/config"', "/proc/config.gz"):
            assert caminho in corpo, caminho


def _sys_com_bateria(tmp: Path) -> Path:
    bat = tmp / "class" / "power_supply" / "BAT0"
    bat.mkdir(parents=True)
    (bat / "type").write_text("Battery\n", encoding="utf-8")
    (bat / "scope").write_text("System\n", encoding="utf-8")
    return tmp


class TestODoctorEOExame:
    def _doctor(self, sysfs: Path, parametro: Path, conf: Path) -> str:
        r = subprocess.run(
            [BASH, "-c", f'source "{DOCTOR}"; QUIET=0; check_btusb_autosuspend'],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
            env={
                "PATH": "/usr/bin:/bin",
                "HOME": str(sysfs),
                "HEFESTO_DOCTOR_SYS": str(sysfs),
                "HEFESTO_DOCTOR_BTUSB_PARAM": str(parametro),
                "HEFESTO_DOCTOR_BTUSB_CONF": str(conf),
            },
        )
        return r.stdout + r.stderr

    def test_com_bateria_o_doctor_nao_cobra_o_conf(self, tmp_path: Path) -> None:
        sysfs = _sys_com_bateria(tmp_path / "sys")
        parametro = tmp_path / "enable_autosuspend"
        parametro.write_text("Y\n", encoding="utf-8")

        saida = self._doctor(sysfs, parametro, tmp_path / "sem-conf")

        assert "[WARN]" not in saida and "de propósito: o computador tem bateria" in saida, saida

    def test_sem_bateria_o_doctor_continua_cobrando(self, tmp_path: Path) -> None:
        sysfs = tmp_path / "sys"
        (sysfs / "class" / "power_supply").mkdir(parents=True)
        parametro = tmp_path / "enable_autosuspend"
        parametro.write_text("Y\n", encoding="utf-8")

        saida = self._doctor(sysfs, parametro, tmp_path / "sem-conf")

        assert "[WARN]" in saida and "btusb com autosuspend LIGADO" in saida, saida

    def test_o_exame_com_bateria_fica_certo_sem_mandar_instalar(self, tmp_path: Path) -> None:
        sysfs = _sys_com_bateria(tmp_path / "sys")
        parametro = tmp_path / "enable_autosuspend"
        parametro.write_text("Y\n", encoding="utf-8")

        item = exame.energia_do_radio(
            parametro=parametro,
            conf=tmp_path / "sem-conf",
            bluetooth=tmp_path / "sem-bluetooth",
            fontes_de_energia=sysfs / "class" / "power_supply",
        )

        assert (item.estado, item.cura) == (exame.ESTADO_CERTO, None)

    def test_o_exame_sem_bateria_continua_em_atencao(self, tmp_path: Path) -> None:
        parametro = tmp_path / "enable_autosuspend"
        parametro.write_text("Y\n", encoding="utf-8")

        item = exame.energia_do_radio(
            parametro=parametro,
            conf=tmp_path / "sem-conf",
            bluetooth=tmp_path / "sem-bluetooth",
            fontes_de_energia=tmp_path / "sem-fontes",
        )

        assert item.estado == exame.ESTADO_ATENCAO
