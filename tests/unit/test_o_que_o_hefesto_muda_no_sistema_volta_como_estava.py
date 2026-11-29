"""O QUE O HEFESTO MUDA NO SISTEMA VOLTA COMO ESTAVA.

Decisão: D-2911-O-QUE-O-HEFESTO-MUDA-NO-SISTEMA-VOLTA-COMO-ESTAVA.

Três lugares trocavam um valor sem guardar o de antes: o ``core_pattern`` da captura
forense, o ``usbcore.autosuspend`` do cmdline e o prefixo ``Nintendo`` no apelido do
adaptador. Tudo em raiz de mentira: sem sysctl, sem carregador de boot e sem BlueZ de verdade.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

from hefesto_dualsense4unix.integrations import kernel_cmdline as kc
from tests.unit.test_o_prefixo_vai_no_adaptador_que_hospeda_nintendo import (
    ADAPTADORES,
    HOSPEDEIRO_DO_PRO,
    Ensaio,
)

RAIZ = Path(__file__).resolve().parents[2]
CAPTURA = RAIZ / "scripts" / "bt_crash_capture.sh"
ATIVO = RAIZ / "scripts" / "bt_active_mode.sh"
INSTALL = RAIZ / "install.sh"
UNINSTALL = RAIZ / "uninstall.sh"

APPORT = "|/usr/share/apport/apport -p%p -s%s -c%c -d%d -P%P -u%u -g%g -F%F -- %E"


def _executavel(caminho: Path, corpo: str) -> Path:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text("#!/usr/bin/env bash\n" + corpo, encoding="utf-8")
    caminho.chmod(caminho.stat().st_mode | stat.S_IEXEC)
    return caminho


class RaizDaCaptura:
    def __init__(self, tmp: Path, *, com_coredump: bool = True, pattern: str = APPORT) -> None:
        self.raiz = tmp / "raiz"
        self.proc = self.raiz / "proc/sys/kernel/core_pattern"
        self.proc.parent.mkdir(parents=True)
        self.proc.write_text(pattern + "\n", encoding="utf-8")
        if com_coredump:
            _executavel(self.raiz / "usr/lib/systemd/systemd-coredump", "exit 0\n")
        self.guardado = self.raiz / "var/lib/hefesto-dualsense4unix/core-pattern.anterior"
        self.conf = self.raiz / "etc/sysctl.d/99-hefesto-bt-coredump.conf"
        pasta_minima = tmp / "pasta_minima"
        pasta_minima.mkdir()
        for nome in ("bash", "cat", "head", "install", "rm", "mkdir", "sed", "dirname", "readlink"):
            achado = shutil.which(nome)
            assert achado, nome
            (pasta_minima / nome).symlink_to(achado)
        _executavel(
            pasta_minima / "sysctl",
            'conf="$HEFESTO_CAPTURA_RAIZ/etc/sysctl.d/99-hefesto-bt-coredump.conf"\n'
            'if [[ "$1" == "--system" && -f "$conf" ]]; then\n'
            "  sed -n 's/^kernel.core_pattern=//p' "
            '"$conf" '
            '> "$HEFESTO_CAPTURA_RAIZ/proc/sys/kernel/core_pattern"\n'
            "fi\nexit 0\n",
        )
        _executavel(pasta_minima / "systemctl", "exit 0\n")
        self.pasta_minima = pasta_minima

    def rodar(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = {
            "PATH": str(self.pasta_minima),
            "HOME": str(self.raiz),
            "HEFESTO_CAPTURA_RAIZ": str(self.raiz),
        }
        return subprocess.run(
            ["/usr/bin/bash", str(CAPTURA), *args],
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
            check=False,
        )

    def core_pattern(self) -> str:
        return self.proc.read_text(encoding="utf-8").strip()


class TestOCorePatternVoltaAoDeAntes:
    def test_ligar_e_desligar_deixa_o_valor_de_antes(self, tmp_path: Path) -> None:
        """D-2911-O-QUE-O-HEFESTO-MUDA-NO-SISTEMA-VOLTA-COMO-ESTAVA."""
        b = RaizDaCaptura(tmp_path)

        ligou = b.rodar("--on")
        assert ligou.returncode == 0, ligou.stderr
        assert b.core_pattern().startswith("|/usr/lib/systemd/systemd-coredump"), b.core_pattern()
        assert b.guardado.read_text(encoding="utf-8").strip() == APPORT

        desligou = b.rodar("--off")
        assert desligou.returncode == 0, desligou.stderr
        assert b.core_pattern() == APPORT, "o --off não devolveu o core_pattern de antes"
        assert not b.guardado.exists()
        assert "devolvido ao de antes" in desligou.stdout

    def test_ligar_duas_vezes_nao_guarda_o_valor_do_proprio_script(self, tmp_path: Path) -> None:
        b = RaizDaCaptura(tmp_path)
        assert b.rodar("--on").returncode == 0
        assert b.rodar("--on").returncode == 0
        assert b.guardado.read_text(encoding="utf-8").strip() == APPORT
        assert b.rodar("--off").returncode == 0
        assert b.core_pattern() == APPORT

    def test_sem_o_binario_o_on_recusa_e_nao_escreve_nada(self, tmp_path: Path) -> None:
        b = RaizDaCaptura(tmp_path, com_coredump=False)

        proc = b.rodar("--on")

        assert proc.returncode != 0
        assert "systemd-coredump" in proc.stderr
        assert not b.conf.exists()
        assert not b.guardado.exists()
        assert b.core_pattern() == APPORT

    def test_valor_que_outra_pessoa_pos_depois_nao_e_pisado(self, tmp_path: Path) -> None:
        b = RaizDaCaptura(tmp_path)
        assert b.rodar("--on").returncode == 0
        b.proc.write_text("core\n", encoding="utf-8")

        desligou = b.rodar("--off")

        assert desligou.returncode == 0, desligou.stderr
        assert b.core_pattern() == "core"
        assert "AVISO" in desligou.stderr

    def test_o_uninstall_chama_o_off_do_script_e_nao_so_o_sysctl(self) -> None:
        texto = UNINSTALL.read_text(encoding="utf-8")
        bloco = texto[texto.index("99-hefesto-bt-coredump.conf") :]
        bloco = bloco[
            : bloco.index("sudo rm -f /usr/local/lib/hefesto-dualsense4unix/bt_bonds_restore.sh")
        ]
        assert "bt_crash_capture.sh --off" in bloco
        assert "core-pattern.anterior" in bloco


GRUB = 'GRUB_DEFAULT=0\nGRUB_CMDLINE_LINUX_DEFAULT="quiet splash usbcore.autosuspend=2"\n'


def _lugares(tmp: Path, texto: str) -> kc.Lugares:
    grub = tmp / "grub"
    grub.write_text(texto, encoding="utf-8")
    return kc.Lugares(
        kernelstub=tmp / "sem-kernelstub",
        grub=grub,
        kernel_cmdline=tmp / "sem-cmdline",
        raiz=tmp,
    )


def _sem_comandos(_comando: list[str]) -> int:
    return 0


def _sem_ferramentas(_nome: str) -> None:
    return None


class TestOAutosuspendDaPessoaVolta:
    def test_install_e_uninstall_devolvem_o_dois_da_pessoa(self, tmp_path: Path) -> None:
        lugares = _lugares(tmp_path, GRUB)
        entrada = list(kc.ler_o_carregador(lugares, _sem_ferramentas).tokens)
        assert "usbcore.autosuspend=2" in entrada

        plano = kc.plan_tokens(entrada)
        acao = next(a for a in plano if a.param == kc.AUTOSUSPEND_PARAM)
        assert acao.op == kc.OP_REPLACE and acao.remove_tokens == ("usbcore.autosuspend=2",)
        tira = [t for a in plano for t in a.remove_tokens]
        poe = [a.token for a in plano if a.op in (kc.OP_ADD, kc.OP_REPLACE)]
        carregador = kc.ler_o_carregador(lugares, _sem_ferramentas)
        kc.escrever(carregador, tira, poe, lugares, _sem_ferramentas, _sem_comandos)

        instalado = list(kc.ler_o_carregador(lugares, _sem_ferramentas).tokens)
        assert kc.AUTOSUSPEND_TOKEN in instalado and "usbcore.autosuspend=2" not in instalado

        passos = kc.plano_de_devolucao(
            instalado, kc.OWNER_HEFESTO, kc.OWNER_HEFESTO, acao.remove_tokens
        )
        carregador = kc.ler_o_carregador(lugares, _sem_ferramentas)
        kc.escrever(
            carregador,
            [t for op, t in passos if op == "del"],
            [t for op, t in passos if op == "add"],
            lugares,
            _sem_ferramentas,
            _sem_comandos,
        )

        final = list(kc.ler_o_carregador(lugares, _sem_ferramentas).tokens)
        assert sorted(final) == sorted(entrada), (final, entrada)

    def test_sem_o_registro_do_anterior_o_uninstall_so_tira(self) -> None:
        passos = kc.plano_de_devolucao(["quiet", kc.AUTOSUSPEND_TOKEN], kc.OWNER_HEFESTO, "", ())
        assert passos == [("del", kc.AUTOSUSPEND_TOKEN)]

    def test_dono_terceiro_nao_e_tocado_nem_devolve(self) -> None:
        passos = kc.plano_de_devolucao(
            [kc.AUTOSUSPEND_TOKEN], kc.OWNER_TERCEIRO, "", ("usbcore.autosuspend=2",)
        )
        assert passos == []

    def test_token_de_outro_parametro_no_registro_nao_entra(self) -> None:
        passos = kc.plano_de_devolucao(
            [kc.AUTOSUSPEND_TOKEN], kc.OWNER_HEFESTO, "", ("threadirqs", "usbcore.autosuspend=2")
        )
        assert passos == [("del", kc.AUTOSUSPEND_TOKEN), ("add", "usbcore.autosuspend=2")]

    def test_o_quirk_sai_como_antes(self) -> None:
        passos = kc.plano_de_devolucao(
            ["usbcore.quirks=054c:0ce6:gn,1234:5678:u"], "", kc.OWNER_COMPARTILHADO, ()
        )
        assert passos == [
            ("del", "usbcore.quirks=054c:0ce6:gn,1234:5678:u"),
            ("add", "usbcore.quirks=1234:5678:u"),
        ]

    def test_o_install_grava_o_anterior_e_o_uninstall_o_passa_ao_plano(self) -> None:
        install = INSTALL.read_text(encoding="utf-8")
        assert "cmdline.${_param}.anterior" in install
        uninstall = UNINSTALL.read_text(encoding="utf-8")
        assert "cmdline\\.usbcore\\.autosuspend\\.anterior=" in uninstall
        assert "plano_de_devolucao" in uninstall


def _rodar_o_ativo(banca: Ensaio, apelidos: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(ATIVO), "--quiet"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env={
            "PATH": ":".join([str(banca.fakes), "/usr/bin", "/bin"]),
            "HOME": str(banca.tmp),
            "LANG": os.environ.get("LANG", "pt_BR.UTF-8"),
            "HEFESTO_SYS_BLUETOOTH": str(banca.sys_bt),
            "HEFESTO_BT_LIB": str(banca.lib),
            "HEFESTO_BT_LOG_DEST": str(banca.log),
            "HEFESTO_BT_APELIDOS": str(apelidos),
        },
    )


def _a(tmp: Path, nome: str, **kw: object) -> Ensaio:
    pasta = tmp / nome
    pasta.mkdir()
    return Ensaio(pasta, **kw)  # type: ignore[arg-type]


class TestOPrefixoNintendoVolta:
    def test_o_apelido_volta_quando_o_adaptador_deixa_de_hospedar(self, tmp_path: Path) -> None:
        apelidos = tmp_path / "apelidos.tsv"
        com_pro = _a(tmp_path, "com")
        assert _rodar_o_ativo(com_pro, apelidos).returncode == 0
        assert com_pro.aliases_escritos() == {HOSPEDEIRO_DO_PRO: "Nintendo Sofá"}

        alias = {"hci0": "Sala", "hci1": "Nintendo Sofá", "hci2": "Quarto"}
        sem_pro = _a(tmp_path, "sem", alias=alias, com_pro=False)
        assert _rodar_o_ativo(sem_pro, apelidos).returncode == 0

        assert sem_pro.aliases_escritos() == {HOSPEDEIRO_DO_PRO: "Sofá"}, (
            "o prefixo ficou depois que o aparelho Nintendo saiu"
        )
        assert not apelidos.exists() or HOSPEDEIRO_DO_PRO not in apelidos.read_text(
            encoding="utf-8"
        )
        de_novo = _a(tmp_path, "depois", alias={**alias, "hci1": "Sofá"}, com_pro=False)
        assert _rodar_o_ativo(de_novo, apelidos).returncode == 0
        assert de_novo.aliases_escritos() == {}

    def test_o_nintendo_que_a_pessoa_escreveu_fica(self, tmp_path: Path) -> None:
        apelidos = tmp_path / "apelidos.tsv"
        alias = {"hci0": "Sala", "hci1": "Nintendo Sofá", "hci2": "Quarto"}
        com_pro = _a(tmp_path, "com", alias=alias)
        assert _rodar_o_ativo(com_pro, apelidos).returncode == 0
        assert com_pro.aliases_escritos() == {}

        sem_pro = _a(tmp_path, "sem", alias=alias, com_pro=False)
        assert _rodar_o_ativo(sem_pro, apelidos).returncode == 0
        assert sem_pro.aliases_escritos() == {}, "tirou uma palavra que a pessoa escreveu"

    def test_apelido_trocado_depois_do_prefixo_nao_e_pisado(self, tmp_path: Path) -> None:
        apelidos = tmp_path / "apelidos.tsv"
        assert _rodar_o_ativo(_a(tmp_path, "com"), apelidos).returncode == 0

        alias = {"hci0": "Sala", "hci1": "Meu Sofá", "hci2": "Quarto"}
        sem_pro = _a(tmp_path, "sem", alias=alias, com_pro=False)
        assert _rodar_o_ativo(sem_pro, apelidos).returncode == 0

        assert sem_pro.aliases_escritos() == {}
        assert ADAPTADORES["hci1"].lower().replace(":", "") not in apelidos.read_text(
            encoding="utf-8"
        )

    def test_o_prefixo_sobre_apelido_ja_prefixado_por_nos_guarda_o_primeiro_antes(
        self, tmp_path: Path
    ) -> None:
        apelidos = tmp_path / "apelidos.tsv"
        assert _rodar_o_ativo(_a(tmp_path, "um"), apelidos).returncode == 0
        primeiro = apelidos.read_text(encoding="utf-8")
        assert "\tSofá\tNintendo Sofá" in primeiro
        assert (
            _rodar_o_ativo(
                _a(
                    tmp_path,
                    "dois",
                    alias={"hci0": "Sala", "hci1": "Nintendo Sofá", "hci2": "Quarto"},
                ),
                apelidos,
            ).returncode
            == 0
        )
        assert apelidos.read_text(encoding="utf-8") == primeiro
