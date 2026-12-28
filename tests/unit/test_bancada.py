from __future__ import annotations

import fcntl
import hashlib
import itertools
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time
import zlib
from dataclasses import replace
from itertools import pairwise
from multiprocessing import Pipe
from pathlib import Path
from time import monotonic, sleep
from types import SimpleNamespace
from typing import Any

import numpy as np
import packaging.markers
import pytest
from tests.conftest import exigir_gi_real

CASA_RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CASA_RAIZ / "scripts"))

from bancada import ar, casa, comparar, contrato, controle as ct, extra_ar, extra_m0m6 as extra, extra_m1, extra_m2, extra_m3 as m3, extra_m4m5 as m4m5, extra_proton as proton, gravador as gr, jogo, mapa, olhos, operar, pacotes, pedidos, pousado, rodar, som, tela
from bancada.contrato import Aparelho, CENARIOS, Cenario, Espera, Estimulo, Leitura, MAPA, Observador, Passo, Veredito, julgar, ler_cenario
from bancada.dentro_da_vm import retrato
from bancada.rodar import ABERTO, NAO_MEDIDO, PASSOU, REPROVOU
from bancada.som import TAXA, musica, tom
from bancada.tela import Fatos

from hefesto_dualsense4unix.app.ipc_bridge import teto_da_linha_de_comando
from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.daemon.lifecycle import TETO_DE_FIOS_EM_REPOUSO
from hefesto_dualsense4unix.integrations import alto_falante_bt as _som_bt, hidraw_broker_client, pad_usb
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import frame_opus_do_report
from hefesto_dualsense4unix.interface.frases_banidas import primeiro_trecho_banido as banida


def test_casa_a_maquina_morta_e_nao_medida(tmp_path: Path, monkeypatch: Any) -> None:
    pedidos: list = []
    morta = SimpleNamespace(returncode=124, stdout="a máquina não terminou")
    monkeypatch.setattr(rodar.subprocess, "run", lambda comando, **_: pedidos.append(comando) or morta)
    nomes = ("servico-reinicia", "instala-e-desinstala")
    relatos = rodar.rodar_na_vm([rodar.CENARIOS / f"{n}.json" for n in nomes], 2, tmp_path)
    assert [r["estado"] for r in relatos] == [NAO_MEDIDO] * 4
    assert "124" in relatos[0]["nota"]
    assert [("BANCADA_NUA=1" in p, sum(x.endswith(".json") for x in p)) for p in pedidos] == [
        (False, 1), (True, 1), (True, 1)]


def test_casa_os_cenarios_se_leem_e_a_cura_existe() -> None:
    for caminho in rodar.CENARIOS.glob("*.json"):
        cenario = ler_cenario(caminho)
        assert cenario.id == caminho.stem
        for passo in (i for i in cenario.roteiro if getattr(i, "faz", "") == "casa.arranca"):
            arquivo, de, _ = casa.a_cura(passo.valores)
            assert de in (CASA_RAIZ / arquivo).read_text()
    aqui = {n for n in rodar.MODULOS if (CASA_RAIZ / f"scripts/bancada/{n}.py").is_file()}
    assert not aqui & rodar.juntar().faltam.keys()
    assert pedidos.manifesto([])["modos_de_aba"]


def test_casa_so_mexe_na_vm_e_a_cura_volta(tmp_path: Path, monkeypatch: Any) -> None:
    feitos: list = []
    monkeypatch.setattr(casa, "do_servico", lambda *comando, **_: feitos.append(comando))
    with pytest.raises(RuntimeError, match="dentro da máquina virtual"):
        casa.Casa().fazer(Passo("servico.sobe"))
    assert feitos == []
    for guiao in ("casa.sh", "produto.sh"):
        linhas = (CASA_RAIZ / "scripts/bancada/dentro_da_vm" / guiao).read_text().splitlines()
        assert linhas[2].startswith("grep -q virtme /proc/cmdline || {") and linhas[2].endswith("exit 97; }")
    alvo = tmp_path / "a.py"
    alvo.write_text("cura()\ncura()\n")
    nos = [["Controle (Hefesto P1)"], []]
    for nome, valor in {"RAIZ": tmp_path, "LAR": tmp_path / "lar", "exigir_a_vm": lambda: None,
                        "rodar": lambda *_, **__: "", "nomes_dos_nos": lambda: nos.pop(0)}.items():
        monkeypatch.setattr(casa, nome, valor)
    regra, no_lar = tmp_path / casa.REGRAS_DO_SOM / "54.conf", tmp_path / "lar/.config/wireplumber/wireplumber.conf.d/54.conf"
    for copia in (regra, no_lar):
        copia.parent.mkdir(parents=True)
        copia.write_text("prioridade = 50")
    peca = casa.Casa()
    peca._montada = True
    peca.fazer(Passo("casa.arranca", valores={"arquivo": "a.py", "de": "cura()", "para": "pass"}))
    peca.fazer(Passo("casa.arranca", valores={"arquivo": f"{casa.REGRAS_DO_SOM}/54.conf", "de": " = 50", "para": ""}))
    assert (alvo.read_text(), no_lar.read_text()) == ("pass\ncura()\n", "prioridade")
    peca.desmontar()
    assert (alvo.read_text(), nos) == ("cura()\ncura()\n", [])
    assert regra.read_text() == no_lar.read_text() == "prioridade = 50"
    assert ("stop", *casa.DO_SOM) in feitos
    with pytest.raises(ValueError, match="fora da árvore"):
        casa.arrancar(tmp_path, {"arquivo": "../fora.py", "de": "a", "para": "b"})


def test_casa_o_comando_da_pessoa_leva_o_prazo_de_quem_pede(monkeypatch: Any) -> None:
    prazos: list = []
    monkeypatch.setattr(casa, "rodar", lambda *_, prazo_s, **__: prazos.append(prazo_s) or "")
    casa.da_pessoa("true")
    casa.da_pessoa("true", prazo_s=400)
    assert prazos == [casa.PRAZO_DO_COMANDO_S, 400]


def test_casa_o_retrato_ve_o_que_entrou_mudou_e_saiu(tmp_path: Path) -> None:
    for nome in ("fica", "sai"):
        (tmp_path / nome).write_text("a")
    antes = retrato.da_pasta(tmp_path, "/etc")
    (tmp_path / "sai").unlink()
    (tmp_path / "fica").chmod(0o600)
    (tmp_path / "entra").symlink_to("fica")
    (tmp_path / "group-").write_text("a")
    for ruido in ("containers", "cni"):
        assert retrato.mudou({}, {f"/home/bancada/{x}/{ruido}/a": "novo" for x in (".local/share", ".config")}, casa.RUIDO) == [
            f"+ /home/bancada/{dict(containers='.config', cni='.local/share')[ruido]}/{ruido}/a"]
    assert retrato.mudou(antes, retrato.da_pasta(tmp_path, "/etc"), casa.RUIDO) == [
        "+ /etc/entra", "~ /etc/fica", "- /etc/sai"]
    assert retrato.mudou({}, {"/usr/debaixo": "apagado"}, ()) == ["- /usr/debaixo"]


CASA_SETE = 'echo 7 > "$SAIDA/rc"'


def _casa_a_corrida(tmp_path: Path, vng: str, raiz: str = "", teto: str = "2") -> tuple[Path, Path, dict[str, Any]]:
    lar, bins, fora = (tmp_path / x for x in ("lar", "bin", "fora"))
    arvore = tmp_path / f"bloco{os.getpid()}"
    bloco = lar / f".cache/hefesto-bancada/{arvore.name}-{hashlib.sha256(str(arvore).encode()).hexdigest()[:8]}"
    for pasta in (arvore, bins, fora / "usr", bloco / "raiz"):
        pasta.mkdir(parents=True)
    confere = "" if raiz == "pacote" else '[ "$1" = -c ] && exit 0; '
    for qual, corpo in {
        "ssh": 'shift; cd "$HOME"; [ "$1" = "${1#bash}" ] && exec bash -c "$1"; exec $1', "rsync": "",
        "python3": '[ "$1" = "${1%fila.py}" ] || exec /usr/bin/python3 "$@"; [ "$3" = pip ] || { echo 3.12; exit; }; echo "$@" >> "$HOME/pip"; [ "$4" = install ] || mkdir -p "${11}"',
        "curl": 'echo outro > "$5"', "sha256sum": f'{confere}exec /usr/bin/sha256sum "$@"',
        "script": 'shift; exec bash -c "$1"',
        "vng": f'echo "$@" > "$HOME/pedido"; cd "$HOME"; SAIDA={bloco}.saida; {vng}',
    }.items():
        (bins / qual).write_text(f"#!/bin/bash\n{corpo}\n")
        (bins / qual).chmod(0o755)
    return lar, bloco, {
        "args": ["bash", str(CASA_RAIZ / "scripts/bancada/vm.sh"), str(arvore), "--", "true"], "text": True,
        "stdout": subprocess.PIPE, "stderr": subprocess.PIPE,
        "env": {"PATH": f"{bins}:/usr/bin:/bin", "HOME": str(lar), "BANCADA_TETO_S": teto, "BANCADA_VEZ_S": "0.2",
                "BANCADA_FILA_S": "1", "BANCADA_FILA": str(tmp_path / "fila.py"), "BANCADA_RAIZ": str(fora) if raiz in ("boa", "atalho") else ""}}


CASA_PRESA = 'setsid bash -c "echo \\$\\$ > pid; sleep 30; :" "$@" & sleep 30'


@pytest.mark.parametrize(("vng", "rc", "raiz"), [
    (CASA_PRESA, 124, ""), (CASA_SETE, 7, ""), (CASA_SETE, 7, "boa"), (CASA_SETE, 78, "atalho"), (CASA_SETE, 78, "bloco"),
    (CASA_SETE, 75, "vez"), (CASA_SETE, 75, "outra"), (CASA_SETE, 69, "pacote"),
    ('ln -s /etc/hostname "$SAIDA/saida.txt"; echo 0 > "$SAIDA/rc"', 0, "")])
def test_casa_a_maquina_so_escreve_na_saida_e_morre_no_teto(tmp_path: Path, vng: str, rc: int, raiz: str) -> None:
    lar, bloco, corrida = _casa_a_corrida(tmp_path, vng, raiz)
    if rc == 78:
        (bloco / ("arvore" if raiz == "bloco" else f"raiz/{tmp_path.parts[1]}")).symlink_to(tmp_path)
    trava = os.open({"vez": f"{bloco}.vez", "outra": f"{bloco.parent}/maquina.trava"}.get(raiz, f"{lar}/livre"), os.O_CREAT | os.O_RDWR)
    fcntl.flock(trava, fcntl.LOCK_EX)
    feito = subprocess.run(**corrida, check=False, timeout=20)
    os.close(trava)
    assert (feito.returncode, feito.stdout) == (rc, ""), feito.stderr
    rodou = rc in (0, 7, 124)
    assert (lar / "pedido").exists() is rodou
    assert bool(list(bloco.parent.glob("pacotes/*"))) is (raiz != "pacote")
    if rc == 124:
        assert not Path("/proc", (lar / "pid").read_text().strip()).exists()
    if rodou:
        pedido = (lar / "pedido").read_text()
        assert pedido.count("--rw") == 1
        assert f"--rwdir {bloco}.saida={bloco}.saida " in pedido
        assert (f"--root {bloco}/raiz --rodir {bloco}={bloco} " in pedido) is (raiz == "boa")


def test_casa_os_modulos_saem_da_arvore_e_se_constroem_uma_vez_por_fonte(tmp_path: Path) -> None:
    arvore, guarda, leva, bins = (tmp_path / x for x in ("arvore", "guarda", "leva", "bin"))
    conf = ('PACKAGE_NAME="{0}"\nPACKAGE_VERSION="1"\nBUILT_MODULE_NAME[0]="{0}"\nPRE_BUILD="{1} $kernelver"\n'
            'MAKE[0]="cp fonte.c ${{dkms_tree}}/${{PACKAGE_NAME}}/${{PACKAGE_VERSION}}/build/{0}.ko"\n')
    for modulo, antes in (("usb-f-hid", "echo"), ("hid-nintendo", "ls /nao/existe")):
        (fonte := arvore / "assets/dkms" / modulo).mkdir(parents=True)
        (fonte / "dkms.conf").write_text(conf.format(modulo, antes))
        (fonte / "fonte.c").write_text("um")
    bins.mkdir()
    (bins / "modinfo").write_text('#!/bin/sh\ncat "$3"\n')
    (bins / "modinfo").chmod(0o755)
    (velha := guarda / "usb-f-hid-velha").mkdir(parents=True)
    os.utime(velha, (1, 1))

    def lista() -> dict[str, list[str]]:
        subprocess.run(["bash", str(CASA_RAIZ / "scripts/bancada/modulos.sh"), str(arvore), str(guarda), str(leva)],
                       env={"PATH": f"{bins}:/usr/bin:/bin"}, check=True, timeout=20, stdin=subprocess.DEVNULL)
        return {x.split("\t")[0]: x.split("\t")[1:] for x in (leva / "lista.txt").read_text().splitlines()}

    primeira = lista()
    so_a_pedido, so_de_aparelho = "uhid", "rtw88_usb"
    assert {*primeira} == {*rodar.DA_CASA} == {x.name.replace("-", "_") for x in (CASA_RAIZ / "assets/dkms").iterdir()} - {so_a_pedido, so_de_aparelho}
    assert primeira["usb_f_hid"] == ["um", ""] and primeira["hid_playstation"] == ["", "a árvore não traz o módulo"]
    assert primeira["hid_nintendo"][0] == "" and "/nao/existe" in primeira["hid_nintendo"][1]
    (feito,) = guarda.iterdir()
    (feito / "usb-f-hid.ko").write_text("guardado")
    assert lista()["usb_f_hid"] == ["guardado", ""] and [x.name for x in leva.glob("*.ko")] == ["usb-f-hid.ko"]
    (arvore / "assets/dkms/usb-f-hid/fonte.c").write_text("dois")
    assert lista()["usb_f_hid"] == ["dois", ""] and len(list(guarda.iterdir())) == 2


def test_casa_o_modulo_da_arvore_entra_no_lugar_do_instalado(tmp_path: Path) -> None:
    lar, bloco, corrida = _casa_a_corrida(tmp_path, CASA_SETE)
    subprocess.run(**corrida, check=False, timeout=20)
    assert "a árvore não traz o módulo" in (bloco / "modulos/lista.txt").read_text()
    modelo = Path("/sys/class/dmi/id/product_name")
    assert (bloco.parent / f"{bloco.name}.saida" / rodar.NOTEBOOK).read_text() == (modelo.read_text() if modelo.is_file() else "")
    entrada = (bloco / "entrada.sh").read_text()
    poe, resto = entrada[entrada.index("{\n    DA_CASA"):].split("} >", 1)
    assert "bash /tmp/comando.sh" in resto and entrada.count("lar /home") == resto.count("lar /home") == 1
    instalados = tmp_path / "modules" / os.uname().release / "updates/dkms"
    instalados.mkdir(parents=True)
    for nome in ("usb_f_hid.ko.zst", "hid-nintendo.ko.zst"):
        (instalados / nome).write_text("instalado")
    (bloco / "modulos/usb_f_hid.ko").write_text("da árvore")
    (lar / "saida").mkdir()
    poe = poe.replace("/lib/modules", str(tmp_path / "modules")).replace("/tmp/saida", str(lar / "saida"))
    subprocess.run(["bash", "-c", f"depmod() {{ ls {instalados} > {lar}/depmod; }}\n{poe}}}"], check=True, timeout=10)
    assert {x.name: x.read_text() for x in instalados.iterdir()} == {
        "usb_f_hid.ko": "da árvore", "hid-nintendo.ko.zst": "instalado"}
    assert "usb_f_hid.ko\n" in (lar / "depmod").read_text() and (lar / "saida" / rodar.MODULOS_DA_ARVORE).is_file()


@pytest.mark.parametrize(("lista", "nua", "motivo"), [
    ("usb_f_hid\tAAA\t\nhid_nintendo\tCCC\t\n", "", ""),
    ("usb_f_hid\tBBB\t\n", "", "o usb_f_hid carregado (AAA) não é o da árvore (BBB)"),
    ("usb_f_hid\t\tnão se construiu\n", "", "o usb_f_hid carregado (AAA) não é o da árvore (não se construiu)"),
    ("hid_nintendo\tCCC\t\nusb_f", "", "o usb_f_hid carregado (AAA) não é o da árvore (a construção não o disse)"),
    (None, "", "a máquina virtual não recebeu os módulos da árvore"),
    ("usb_f_hid\tBBB\t\n", "1", "")])
def test_casa_o_modulo_carregado_que_nao_e_o_da_arvore_nao_mede(
        tmp_path: Path, monkeypatch: Any, capsys: Any, lista: str | None, nua: str, motivo: str) -> None:
    (tmp_path / "sys/usb_f_hid").mkdir(parents=True)
    (tmp_path / "sys/usb_f_hid/srcversion").write_text("AAA\n")
    if lista is not None:
        (tmp_path / rodar.MODULOS_DA_ARVORE).write_text(lista)
        (tmp_path / rodar.NOTEBOOK).write_text("Modelo (X)/15-52\n")
    for nome, valor in {"BANCADA_NA_VM": "1", "BANCADA_SAIDA": str(tmp_path), "BANCADA_NUA": nua}.items():
        monkeypatch.setenv(nome, valor)
    monkeypatch.setattr(rodar, "MODULOS_DO_KERNEL", tmp_path / "sys")
    olho = _ContratoOlho()
    olho.ler = lambda *_: [Leitura("jogo.botao", 1, "cross", 0.0)]
    relato = rodar.relatar(_contrato_cena(Espera("jogo.botao", 1, "cross"), nivel="kernel"), rodar.Pecas([], [olho]))
    assert (relato["estado"], relato["nota"]) == ((NAO_MEDIDO, motivo) if motivo else (PASSOU, ""))
    rodar.dizer(relato)
    onde = rodar.recibos_de([relato], {relato["cenario"]: "s"}, "c", "2026-12-26")[relato["cenario"]]["onde"]
    if lista is not None:
        assert "usb_f_hid AAA" in (dito := capsys.readouterr().out) and "Modelo X 15-52" in dito
        de_fora = "" if lista.startswith("usb_f_hid\tAAA") else rodar.DE_FORA
        assert onde == f"máquina virtual no Modelo X 15-52 (usb_f_hid AAA{de_fora})"


def test_casa_o_recibo_diz_quando_nenhum_modulo_da_casa_entrou() -> None:
    relatos = [_recibo_relato("novo", PASSOU, modulos={}, notebook="N 1"), _recibo_relato("velho", PASSOU),
               _recibo_relato("so-modulo", PASSOU, modulos={}), _recibo_relato("so-notebook", PASSOU, notebook="N 1"),
               _recibo_relato("daqui", PASSOU, nivel="simulado")]
    somas = {r["cenario"]: "s" for r in relatos}
    recibos = rodar.recibos_de(relatos, somas, "c", "2026-12-26")
    assert recibos["novo"]["onde"] == f"máquina virtual no N 1 ({rodar.SEM_MODULO})"
    assert contrato.sem_modulo_dito(recibos) == ["so-modulo", "so-notebook", "velho"]
    assert sorted(contrato.a_promover(recibos, {}, somas)) == sorted(mapa.corridas_de(recibos, somas)) == ["daqui", "novo"]


@pytest.mark.parametrize("chega", [True, False])
def test_casa_a_maquina_espera_a_vez_na_fila_dos_testes(tmp_path: Path, chega: bool) -> None:
    lar, _, corrida = _casa_a_corrida(tmp_path, CASA_SETE)
    (tmp_path / "fila.py").write_text(
        "import subprocess, sys\nopen('pediu', 'w').write(' '.join(sys.argv[1:8]))\n"
        f"sys.exit(subprocess.call(sys.argv[sys.argv.index('--') + 1:]) if {chega} else 75)")
    corrida["env"]["BANCADA_ONDE"] = "pc"
    with open(lar / ".cache/hefesto-bancada/maquina.trava", "w") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)
        feito = subprocess.run(**corrida, check=False, timeout=20)
    assert (feito.returncode, (lar / "pedido").exists()) == ((7, True) if chega else (75, False)), feito.stderr
    assert (lar / "pediu").read_text() == "segurar --tipo vm --nucleos 4 --mib 3072"


@pytest.mark.parametrize("falta", ["fila", "trava", "maquina.trava", ""])
def test_casa_quem_nao_teve_a_vez_nao_traz_a_saida_de_outra_corrida(tmp_path: Path, falta: str) -> None:
    lar, bloco, corrida = _casa_a_corrida(tmp_path, CASA_SETE)
    (tmp_path / "bin/rsync").write_text('#!/bin/bash\nexec /usr/bin/rsync "${@/#pc:/$HOME/}"\n')
    velha, trazido = Path(f"{bloco}.saida"), tmp_path / "trazido"
    velha.mkdir()
    (velha / "operar.json").write_text('{"veredito": "passou"}')
    corrida["env"] |= {"BANCADA_ONDE": "pc", "BANCADA_TRAZER": str(trazido), "BANCADA_SOZINHA": "1"}
    if falta == "fila":
        (tmp_path / "fila.py").write_text("import sys\nsys.exit(75 if '--sozinha' in sys.argv else 3)")
    with open(bloco / "trava" if falta == "trava" else lar / f".cache/hefesto-bancada/{falta or 'livre'}", "w") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)
        feito = subprocess.run(**corrida, check=False, timeout=20)
    assert feito.returncode == (75 if falta else 7), feito.stderr
    assert (trazido / "rc").exists() is not bool(falta)
    assert not (trazido / "operar.json").exists()


def test_casa_quem_pede_a_maquina_e_morre_a_leva_junto(tmp_path: Path) -> None:
    lar, _, corrida = _casa_a_corrida(tmp_path, CASA_PRESA, teto="25")
    pedido = subprocess.Popen(**corrida)
    casa.esperar(lambda: (lar / "pid").is_file() and (lar / "pid").read_text().strip() != "", 15, "a máquina de mentira")
    pedido.terminate()
    pedido.communicate(timeout=10)
    assert pedido.returncode == 143
    casa.esperar(lambda: not Path("/proc", (lar / "pid").read_text().strip()).exists(), 5, "a máquina sair com quem pediu")


def test_casa_a_versao_do_pacote_e_a_da_maquina_e_nao_a_de_quem_roda(monkeypatch):
    daqui = {**packaging.markers.default_environment(), "python_version": "3.10", "python_full_version": "3.10.0"}
    monkeypatch.setattr(packaging.markers, "default_environment", lambda: daqui)
    pedidos = 'numero==1 ; python_version < "3.12"\nnumero==2 ; python_version >= "3.12"\n'
    assert pacotes.fixados(pedidos) == {"numero": "2"}


def test_casa_nenhum_pacote_se_constroi_fora_da_maquina_e_todos_conferem(tmp_path: Path) -> None:
    lar, _, corrida = _casa_a_corrida(tmp_path, CASA_SETE)
    subprocess.run(**corrida, check=False, timeout=20)
    pedidos = (lar / "pip").read_text().splitlines()
    assert [p.split()[:4] for p in pedidos] == [["-I", "-m", "pip", "download"], ["-I", "-m", "pip", "install"]]
    assert all({"--only-binary=:all:", "--require-hashes", "--no-deps"} <= {*p.split()} for p in pedidos)
    travas, lista = (pacotes.fixados(x.read_text()) for x in (pacotes.TRAVAS, pacotes.LISTA))
    fonte = {n: v for n, v in travas.items() if n in pacotes.SO_EM_FONTE}
    assert {**lista, **travas} == {**lista, **fonte} and not lista.keys() & pacotes.SO_EM_FONTE
    maquina = (CASA_RAIZ / "scripts/bancada/vm.sh").read_text()
    assert len(fonte) == 2 and all(f"/{n}-{v}.tar.gz\"" in maquina for n, v in fonte.items())




class _ContratoMao:
    gestos = frozenset({"controle.botao"})

    def __init__(self, erro: str = "", no_chao: str = "") -> None:
        self.erro, self.no_chao, self.feitos = erro, no_chao, []

    def montar(self, _: Any) -> None:
        if self.no_chao:
            raise RuntimeError(self.no_chao)

    def fazer(self, passo: Passo) -> None:
        if self.erro:
            raise OSError(self.erro)
        self.feitos.append(passo.faz)

    def desmontar(self) -> None:
        self.feitos.append("desmontou")


class _ContratoOlho:
    canais = frozenset({"jogo.botao"})

    def __init__(self, *leituras: tuple) -> None:
        self.agora, self.leituras = 100.0, leituras

    def dormir(self, quanto: float) -> None:
        self.agora += quanto

    def ler(self, canal: str, em: int | None, desde: float) -> list[Leitura]:
        return [Leitura(canal, em, v, t) for t, v in self.leituras if desde <= t <= self.agora]

    def comecar(self, _: Any) -> None: ...

    def parar(self) -> None: ...

    def diario(self) -> str:
        return "ligou aa:bb:cc:dd:ee:01"


def _contrato_cena(*roteiro: Passo | Espera, nivel: str = "simulado", **mais: str) -> Cenario:
    return Cenario("teste", ("chave",), nivel, (Aparelho(1, "cabo"),), roteiro, **mais)


def _contrato_faz(cenario: Cenario, mao: _ContratoMao, *leituras: tuple) -> Veredito:
    olho = _ContratoOlho(*leituras)
    return rodar.Ensaio(cenario, rodar.Pecas([mao], [olho], {"tela": "não existe"}),
                        lambda: olho.agora, olho.dormir).rodar()[0]


CONTRATO_APERTA = Passo("controle.botao", 1)


def test_contrato_a_espera_para_quando_chega_e_a_ausencia_espera_tudo() -> None:
    cena = _contrato_cena(CONTRATO_APERTA, Espera("jogo.botao", igual="x"))
    chega, tarde = (_contrato_faz(cena, _ContratoMao(), (quando, "x")) for quando in (101.0, 103.0))
    assert chega.estado == PASSOU and chega.levou_s < 1.2
    assert (tarde.estado, tarde.porque) == (REPROVOU, "nada chegou no canal")
    cena = _contrato_cena(CONTRATO_APERTA, Espera("jogo.botao", igual="y", ausente=True))
    cego, vivo, veio = (_contrato_faz(cena, _ContratoMao(), *c) for c in ((), ((100.5, "x"),), ((101.5, "y"),)))
    assert (cego.estado, cego.porque) == (NAO_MEDIDO, "o canal nunca viu nada neste cenário")
    assert vivo.estado == PASSOU and vivo.levou_s >= 2.0
    assert veio.estado == REPROVOU


def test_contrato_a_ausencia_so_vale_no_lugar_que_o_olho_ja_viu() -> None:
    class SoOLugarUm(_ContratoOlho):
        def ler(self, canal: str, em: int | None, desde: float) -> list[Leitura]:
            return [Leitura(canal, 1, "x", desde)] if em in (None, 1) else []

    def juizos(*esperas: Espera) -> list[str]:
        olho = SoOLugarUm()
        return [j.estado for j in rodar.Ensaio(_contrato_cena(*esperas), rodar.Pecas([], [olho]), lambda: olho.agora, olho.dormir).rodar()]

    vi, nao_veio, em_nenhum = Espera("jogo.botao", 1), Espera("jogo.botao", 2, ausente=True), Espera("jogo.botao", igual="y", ausente=True)
    assert juizos(vi, nao_veio) == [PASSOU, NAO_MEDIDO]
    assert juizos(nao_veio, vi) == [NAO_MEDIDO, PASSOU]
    assert juizos(vi, em_nenhum) == [PASSOU, PASSOU]


@pytest.mark.parametrize(("roteiro", "mao", "motivo"), [
    ((CONTRATO_APERTA, Espera("jogo.botao")), _ContratoMao("caiu"), "OSError: caiu"),
    ((Espera("jogo.botao"),), _ContratoMao(no_chao="não nasceu"), "não nasceu"),
    ((Passo("tela.clica"), Espera("jogo.botao")), _ContratoMao(), "não carregou: tela"),
    ((CONTRATO_APERTA, Espera("tela.texto")), _ContratoMao(), "ninguém entende «tela.texto»"),
])
def test_contrato_o_que_nao_rodou_e_nao_medido(roteiro: tuple, mao: _ContratoMao, motivo: str) -> None:
    juizo = _contrato_faz(_contrato_cena(*roteiro), mao, (100.0, "texto"))
    assert (juizo.estado, mao.feitos[-1]) == (NAO_MEDIDO, "desmontou")
    assert motivo in juizo.porque


@pytest.mark.parametrize("nivel", ["kernel", "pousado", "humano"])
def test_contrato_o_nivel_que_nao_cabe_aqui_nem_monta(nivel: str, monkeypatch: Any) -> None:
    for nome in ("BANCADA_NA_VM", "BANCADA_POUSADO"):
        monkeypatch.delenv(nome, raising=False)
    mao = _ContratoMao()
    cena = _contrato_cena(CONTRATO_APERTA, Espera("jogo.botao"), nivel=nivel)
    assert (_contrato_faz(cena, mao, (100.0, "x")).estado, mao.feitos) == (NAO_MEDIDO, [])


@pytest.mark.parametrize(("alvo", "resto", "marca", "arranca", "estado"), [
    (REPROVOU, PASSOU, True, True, PASSOU), (PASSOU, PASSOU, True, True, REPROVOU),
    (REPROVOU, REPROVOU, True, True, REPROVOU), (NAO_MEDIDO, PASSOU, True, True, NAO_MEDIDO),
    (REPROVOU, PASSOU, True, False, ABERTO), (PASSOU, PASSOU, False, False, REPROVOU),
    (PASSOU, REPROVOU, False, False, ABERTO),
])
def test_contrato_o_defeito_aberto_acusa_quando_some(alvo: str, resto: str, marca: bool, arranca: bool, estado: str) -> None:
    juizos = [Veredito(Espera("resto"), resto), Veredito(Espera("alvo", morde=marca), alvo, porque="x")]
    cena = _contrato_cena(*[Passo("casa.arranca")] * arranca, juizos[0].espera, reproduz="O-DEFEITO-01")
    assert rodar.o_estado(cena, juizos)[0] == estado
    assert rodar.SAIDA[ABERTO] == 0


def test_contrato_o_veredito_que_muda_entre_as_vezes_reprova() -> None:
    fechado = rodar.fechar([{"cenario": "a", "estado": e} for e in (PASSOU, NAO_MEDIDO, PASSOU)])
    assert (fechado["estado"], fechado["instaveis"]) == (REPROVOU, ["a"])
    assert rodar.SAIDA[rodar.fechar([])["estado"]] == 3
    engasgo = {"cenario": "a", "estado": NAO_MEDIDO, "esperas": [{"porque": f"{rodar.ENGASGOU}: 40%"}]}
    for outros, estado in (([PASSOU], NAO_MEDIDO), ([PASSOU, REPROVOU], REPROVOU)):
        fechado = rodar.fechar([{"cenario": "a", "estado": e} for e in outros] + [engasgo])
        assert (fechado["estado"], fechado["instaveis"]) == (estado, ["a"] * (len(outros) - 1))


@pytest.mark.parametrize(("canal_sensivel", "roubado", "tranco", "ausente", "estado"), [
    (True, 40, 0, False, NAO_MEDIDO), (True, 5, 0, False, REPROVOU),
    (False, 40, 0, False, REPROVOU), (True, 40, 0, True, REPROVOU),
    (True, 0, 3, False, NAO_MEDIDO), (True, 0, 2, False, REPROVOU), (False, 0, 3, False, REPROVOU),
])
def test_contrato_o_engasgo_so_desculpa_a_reprova_de_quem_depende_do_tempo(
        canal_sensivel: bool, roubado: int, tranco: int, ausente: bool, estado: str) -> None:
    olho = _ContratoOlho((100.5, "ruim"), (101.8, "ruim"))
    olho.no_compasso = frozenset({"jogo.botao"} if canal_sensivel else ())
    cena = _contrato_cena(CONTRATO_APERTA, Espera("jogo.botao", igual="ruim" if ausente else "bom", ausente=ausente))
    juizo = rodar.Ensaio(cena, rodar.Pecas([_ContratoMao()], [olho]), lambda: olho.agora, olho.dormir,
                         lambda: [(int(olho.agora * roubado) + tranco * (olho.agora > 101),
                                   int(olho.agora * 100)), (0, int(olho.agora * 100))]).rodar()[0]
    assert juizo.estado == estado
    assert juizo.porque.startswith(rodar.ENGASGOU) == (estado == NAO_MEDIDO)
    assert ("% do processador" in juizo.porque) == (canal_sensivel and not ausente)


def test_contrato_so_o_cenario_que_engasgou_se_repete(monkeypatch: Any) -> None:
    def tentativas(*relatos: tuple[str, str]) -> tuple[str, int]:
        fila = iter(relatos)
        monkeypatch.setattr(rodar, "relatar", lambda *_: dict(zip(
            ("estado", "esperas"), (lambda e, p: (e, [{"porque": p}]))(*next(fila)), strict=True)))
        feito = rodar.sem_engasgo(_contrato_cena(CONTRATO_APERTA))
        return feito["estado"], feito["tentativas"]

    engasgo = (NAO_MEDIDO, f"{rodar.ENGASGOU}: 40%")
    assert tentativas(engasgo, (PASSOU, "")) == (PASSOU, 2)
    assert tentativas(engasgo, engasgo, engasgo) == (NAO_MEDIDO, 3)
    assert tentativas((REPROVOU, "outro valor")) == (REPROVOU, 1)
    assert tentativas((NAO_MEDIDO, "não montou")) == (NAO_MEDIDO, 1)


def test_contrato_so_a_falha_guarda_o_diario_e_mascarado(monkeypatch: Any) -> None:
    olho = _ContratoOlho()
    monkeypatch.setattr(olho, "ler", lambda canal, em, desde: [Leitura(canal, em, "x", 0.0)])
    boa, ruim = (rodar.mascarado(rodar.relatar(_contrato_cena(CONTRATO_APERTA, Espera("jogo.botao", igual=v, ate_s=0.0)),
                                               rodar.Pecas([_ContratoMao()], [olho]))) for v in "xy")
    assert "diario" not in json.loads(boa)
    assert json.loads(ruim)["diario"][0].startswith("ligou ")
    assert "dd:ee" not in ruim


@pytest.mark.parametrize(("mais", "motivo"), [
    ({"reprova": "x"}, "desconhecida em c.json: reprova"), ({"mesa": [{"lugar": 1, "cor": 2}]}, "na mesa: cor"),
    ({"roteiro": [{"canal": "x", "prazo": 1}]}, "no roteiro: prazo"),
    ({"roteiro": [{"canal": "x", "morde": True}]}, "«reproduz»"), ({"nivel": "humano"}, "«porque»"),
    ({"roteiro": [{"faz": "controle.perda", "por_s": 4}]}, "«controle.perda» não usa «por_s»"),
])
def test_contrato_o_cenario_com_chave_a_mais_ou_a_menos_e_recusado(
        tmp_path: Path, mais: dict, motivo: str) -> None:
    cru = {"id": "c", "prova": ["x"], "nivel": "simulado", "mesa": [], "roteiro": [{"canal": "x"}]}
    (tmp_path / "c.json").write_text(json.dumps(cru | mais))
    with pytest.raises(ValueError, match=motivo):
        ler_cenario(tmp_path / "c.json")


@pytest.mark.parametrize(("lidas", "estado", "na_faixa", "descendo"), [
    ((40, 90), "reprovou", "passou", "passou"), ((90, 40), "reprovou", "passou", "passou"),
    ((40, 50), "passou", "passou", "passou"), ((), "reprovou", "reprovou", "reprovou")])
def test_contrato_o_teto_vale_para_toda_leitura(lidas: tuple[int, ...], estado: str, na_faixa: str, descendo: str) -> None:
    visto = [Leitura("c", None, n, float(i)) for i, n in enumerate(lidas)]
    assert julgar(Espera("unidade.fios", maximo=54), visto).estado == estado
    assert julgar(Espera("unidade.fios", minimo=40, maximo=54), visto).estado == na_faixa
    assert julgar(Espera("motores.nivel", maximo=54), visto).estado == descendo


def test_contrato_o_teto_sozinho_no_canal_que_muda_e_recusado(tmp_path: Path) -> None:
    def le(nome: str = "c", **espera: Any) -> Any:
        (tmp_path / "c.json").write_text(json.dumps(
            {"id": nome, "prova": ["x"], "nivel": "simulado", "mesa": [], "roteiro": [espera]}), encoding="utf-8")
        return contrato.ler_cenario(tmp_path / "c.json").roteiro[0]

    with pytest.raises(ValueError, match="use «ausente» com o piso logo acima do teto"):
        le(canal="unidade.fios", maximo=54)
    assert le(canal="unidade.fios", minimo=55, ausente=True).ausente
    assert le(canal="unidade.fios", maximo=54, ate_s=0).maximo == 54
    assert le(canal="som.corte_ms", maximo=0).maximo == 0
    for nome, canal in contrato.TETOS_A_TROCAR:
        assert le(nome, canal=canal, maximo=0).canal == canal
        assert any(i.canal == canal and contrato.teto_sozinho(i) for i in contrato.ler_cenario(
            rodar.CENARIOS / f"{nome}.json").roteiro if isinstance(i, Espera))


@pytest.mark.parametrize("ausente", [False, True])
def test_contrato_o_tipo_que_nao_se_compara_reprova_dizendo_qual(ausente: bool) -> None:
    dito = julgar(Espera("som.nivel", minimo=3, ausente=ausente), [Leitura("som.nivel", 1, "alto", 0.0)])
    assert (dito.estado, dito.porque) == (REPROVOU, "o canal «som.nivel» trouxe str, que não se compara")
    with pytest.raises(ValueError, match="por quê"):
        Veredito(Espera("x"), NAO_MEDIDO)


def test_contrato_cada_nome_tem_um_dono_e_o_contrato_e_um_so(monkeypatch: Any) -> None:
    olho = SimpleNamespace(OBSERVADORES=(_ContratoOlho,))
    outro = SimpleNamespace(Passo=type("Passo", (), {"__module__": "scripts.bancada.contrato"}))
    for nome, modulo in (("x", olho), ("y", olho), ("z", outro)):
        monkeypatch.setitem(sys.modules, f"bancada.{nome}", modulo)
    assert "scripts.bancada.contrato" in rodar.juntar("xz").faltam["z"]
    with pytest.raises(ValueError, match=r"canal com dois donos: \['jogo.botao'\]"):
        rodar.juntar("xy")


CONTROLE_CORPOS = pytest.mark.parametrize("transporte", ["cabo", "radio"])
CONTROLE_MODELOS = pytest.mark.parametrize("modelo", ["dualsense", "edge", "dualshock4"])
CONTROLE_MAC = "02:fe:00:00:00:1e"
CONTROLE_AVESSO = bytes.fromhex(CONTROLE_MAC.replace(":", ""))[::-1]
CONTROLE_DS = ("dualsense", "radio")


def _controle_crc(cru, semente=rep.BT_INPUT_CRC_SEED):
    return int.from_bytes(cru[-4:], "little") == rep.bt_crc32(cru[:-4], seed=semente)


def _controle_m(botao, modelo=""):
    return ct.montar_miolo(modelo, ct.Estado(botoes={botao} - {""}), 1, 0)


@pytest.fixture
def controle_a():
    mesa = ct.ControlesVirtuais()

    def montar(*aparelhos):
        mesa.montar(Cenario("", (), "simulado", aparelhos or (Aparelho(1, "radio"),), ()))
        return mesa

    yield montar
    mesa.desmontar()


def _controle(mesa, faz, em=1, por_s=0.0, **valores):
    mesa.fazer(Passo(f"controle.{faz}", em, valores, por_s=por_s))
    sleep(0.02)


def _controle_q(mesa, por_s):
    desde = monotonic()
    sleep(por_s)
    return [q for t, q in tuple(mesa.controles[1].fio.quadros) if t >= desde]


def _controle_le(mesa, lugar=1):
    a, fio = mesa.controles[lugar].aparelho, mesa.controles[lugar].fio
    return ct.ler_miolo(a.modelo, gr.miolo_do_relatorio(a.modelo, a.transporte, fio.quadros[-1][1]))


@pytest.mark.parametrize(("botao", "byte", "valor"), [
    ("cross", 8, 0x28), ("dpad_left", 8, 6), ("mic_btn", 10, 4), ("traseira_direita", 10, 0x80)])
def test_controle_o_botao_sai_no_bit(botao, byte, valor):
    cabo, radio = (ct.envelopar("edge", t, _controle_m(botao, "edge"), 1) for t in ("cabo", "radio"))
    assert [cabo[0], len(cabo), cabo[byte]] == [1, 64, valor] and _controle_crc(radio)
    assert [radio[0], len(radio), radio[byte + 1]] == [0x31, 78, valor]


@CONTROLE_CORPOS
@CONTROLE_MODELOS
def test_controle_o_gesto_chega(controle_a, modelo, transporte):
    m = controle_a(Aparelho(1, transporte, modelo), Aparelho(2, "cabo"))
    _controle(m, "botao", 2, 0.05, botao="circle")
    assert {q[8] >> 4 for _, q in tuple(m.controles[2].fio.quadros)} == {0, 4} and not _controle_le(m, 2).botoes
    for faz, valores in (
        ("botao", {"botao": ["cross", "dpad_up"], "segura": 1}), ("eixo", {"lx": 3, "ry": 250}), ("gatilho", {"l2": 200}),
        ("toque", {"dedos": [[300, 200], [1500, 900]]}), ("giro", {"x": -5000}), ("aceleracao", {"z": 4000}),
        ("bateria", {"nivel": 3, "carga": "carregando"}), ("mudo", {}), ("fone", {"microfone": True})):
        _controle(m, faz, **valores)
    e = _controle_le(m)
    assert e.botoes == {"cross", "dpad_up", "l2_btn"} and e.dedos == [(300, 200), (1500, 900)]
    assert [e.eixos[n] for n in ("lx", "ry", "l2")] == [3, 250, 200] and (e.giro[0], e.aceleracao[2], e.nivel, e.carga) == (-5000, 4000, 3, "carregando")
    assert e.fone and e.microfone and e.mudo is (modelo != "dualshock4")
    _controle(m, "solta")
    assert not _controle_le(m).botoes


@CONTROLE_CORPOS
@CONTROLE_MODELOS
def test_controle_a_origem(modelo, transporte):
    corpo = ct.ler_corpo(modelo, transporte)
    publicas = ("captura real", "fonte pública")
    assert corpo.origem.startswith(publicas)
    for r in corpo.respostas.values():
        assert r.origem.startswith("suposta" if modelo == "edge" else publicas)
        vestida = r.vestida(CONTROLE_MAC)
        assert not r.crc or _controle_crc(vestida, rep.BT_FEATURE_CRC_SEED)
        assert r.endereco is None or vestida[1:7] == CONTROLE_AVESSO


def test_controle_e_fisico():
    for bus, onde in ((5, "/devices/virtual/misc/uhid/5"), (3, "/devices/platform/vhci_hcd.0/1-5")):
        assert not pad_usb.e_pad_nosso(onde, phys=ct.ADAPTADORES[0], uniq=ct.endereco_do_lugar(1), bus=bus, ler=lambda _: "")


def test_controle_so_na_vm(tmp_path, monkeypatch):
    linha = tmp_path / "x"
    linha.write_text("virtme")
    ct.exigir_a_vm(linha)
    linha.write_text("")
    monkeypatch.setattr(ct, "exigir_a_vm", lambda exigir=ct.exigir_a_vm: exigir(linha))
    monkeypatch.setattr(ct.subprocess, "run", None)
    for fio in (ct.FioUhid(), ct.FioGadget()):
        with pytest.raises(ct.ForaDaVmError):
            fio.ligar(None, "", 4, print, print)
    ordem, fio._porta = [], 4
    fio._largar = lambda: ordem.append("fecha")
    fio._soltar_a_porta = ordem.append
    fio.desligar()
    assert ordem == ["fecha", 4]


def test_controle_as_falhas(controle_a):
    m = controle_a()
    _controle(m, "buraco", ms=200)
    assert not _controle_q(m, 0.13) and _controle_q(m, 0.2)
    _controle(m, "silencio")
    assert not _controle_q(m, 0.1)
    _controle(m, "silencio", liga=False)
    _controle(m, "perda", perde=3, de_cada=4)
    assert {(b[8] - a[8]) % 256 for a, b in itertools.pairwise(_controle_q(m, 0.3))} == {4}
    _controle(m, "perda", perde=0, de_cada=1)
    _controle(m, "atraso", ms=200)
    _controle(m, "botao", botao="cross", segura=True)
    assert not any(q[9] & 0x20 for q in _controle_q(m, 0.1))
    sleep(0.2)
    assert _controle_le(m).botoes == {"cross"}
    _controle(m, "crc_ruim", quantos=5)
    assert sum(not _controle_crc(q) for q in _controle_q(m, 0.5)) == 5


def test_controle_volta_em_porta_que_o_produto_nao_ocupa(tmp_path, monkeypatch):
    estado = tmp_path / "status"
    fora = {3: "006", 7: "006"}
    estado.write_text("hub port sta spd dev sockfd local_busid\n" + "".join(
        f"hs  {p:04d} {fora.get(p, '004')} 000 00000000 000000 0-0\n" for p in range(ct.PORTAS)))
    ocupadas = ct.portas_ocupadas(estado)
    monkeypatch.setattr(ct, "portas_ocupadas", lambda: ocupadas)
    assert ocupadas == {3, 7}
    assert ct.outra_porta(4, {4, 5, 6}) == 1
    assert ct.outra_porta(4, {1, 4, 5, 6}) == 2
    with pytest.raises(RuntimeError):
        ct.outra_porta(4, {0, 1, 2, 4, 5, 6})


def test_controle_no_radio_nao_guarda_porta_do_cabo(controle_a):
    m = controle_a(Aparelho(1, "cabo"))
    _controle(m, "chega", 2, transporte="radio")
    _controle(m, "chega", 3, transporte="cabo")
    assert m.portas_do_cabo() == {m.controles[1].porta, m.controles[3].porta}


def test_controle_chega_sai_e_volta(controle_a):
    m = controle_a(Aparelho(1, "cabo"))
    _controle(m, "chega", 2, transporte="radio", modelo="edge")
    c = m.controles[1]
    porta = c.porta
    for como, outra, via in (({}, 0, "cabo"), ({"porta": "outra"}, 1, "cabo"), ({"transporte": "radio"}, 1, "radio")):
        _controle(m, "sai")
        assert not c.presente and m.controles[2].presente and ct.escritos()[-1].tipo == "saiu"
        _controle(m, "volta", **como)
        assert (c.porta != porta, c.fio.corpo.transporte) == (outra, via)
    _controle(m, "sai", None)
    _controle(m, "juntos", None, quais=[1, 2])
    assert abs(c.fio.quadros[0][0] - m.controles[2].fio.quadros[0][0]) < 0.1


def test_controle_que_sai_do_radio_nao_toma_a_porta_da_placa_do_computador(controle_a, monkeypatch):
    m = controle_a(Aparelho(1, "radio"))
    c = m.controles[1]
    minha = c.porta
    monkeypatch.setattr(ct, "portas_ocupadas", lambda: {minha})
    _controle(m, "sai")
    _controle(m, "volta", transporte="cabo")
    assert c.porta != minha and c.fio.corpo.transporte == "cabo"


def test_controle_que_volta_pelo_radio_nao_procura_porta(controle_a, monkeypatch):
    m = controle_a(Aparelho(1, "radio"), Aparelho(2, "radio"))
    monkeypatch.setattr(ct, "portas_ocupadas", lambda: set(range(8)))
    for faz, valores in (("volta", {}), ("volta", {"porta": "outra"}), ("juntos", {})):
        _controle(m, "sai", 1)
        _controle(m, "sai", 2)
        _controle(m, faz, 1, **valores)
        if faz == "volta":
            _controle(m, faz, 2, **valores)
        assert [m.controles[n].fio.corpo.transporte for n in (1, 2)] == ["radio", "radio"]


def test_controle_a_resposta_falha(controle_a):
    m = controle_a()
    responder = m.controles[1].fio.responder
    certa, _ = responder(5)
    for modo, quer in (("curta", (certa[:8], 0)), ("lenta", (certa, 1)), ("ausente", (None, 0)), ("muda", None),
                       ("trocada", (b"\x80" + certa[1:], 0)), ("certa", (certa, 0))):
        _controle(m, "resposta", id="05", modo=modo)
        assert responder(5) == quer
    escrever = m.controles[1].fio.escrever
    escrever("saida", b"a")
    desde = monotonic()
    escrever("feature", b"b")
    assert [(e.em, e.tipo, e.dados) for e in ct.escritos(desde)] == [(1, "feature", b"b")]


def test_controle_o_gravador_espera():
    botoes = [b for n, b in ((250, ""), (50, "circle"), (250, ""), (50, "cross"), (900, "")) for _ in range(n)]
    fonte = ((n / 250, _controle_m(b)) for n, b in enumerate(botoes))
    vistos = [ct.ler_miolo("", m).botoes for _, m in gr.gravar_pedido(gr.ROTEIRO[1], "", fonte).quadros]
    assert {"cross"} in vistos and {"circle"} not in vistos and not vistos[0] and not vistos[-1]


def test_controle_identidade(tmp_path):
    miolo, avesso = bytes(63), CONTROLE_AVESSO
    voz = bytearray(ct.envelopar("", "radio", miolo, 1))
    voz[1] |= 2
    assert gr.miolo_do_relatorio(*CONTROLE_DS, ct.assinar(voz, ct.SEMENTE_ENTRADA)) is None
    base = ct.ler_corpo(*CONTROLE_DS).respostas
    par = gr.forjar_resposta(9, b"\t" + avesso + b"\b%\0" + avesso + bytes(4), base[9])
    assert avesso not in par and gr.forjar_resposta(32, b" " * 64, base[32])[32:44] == bytes(12)
    fita = ct.Fita(*CONTROLE_DS, "x", b"x", {9: par}, {"x": ct.Trecho("x", ((0, miolo),))})
    gr.gravar_fita(tmp_path / "a", fita, {CONTROLE_MAC})
    assert ct.ler_fita(tmp_path / "a") == fita
    for vaza in (avesso, avesso[::-1]):
        with pytest.raises(ValueError, match="endereço"):
            gr.gravar_fita(tmp_path / "b", ct.replace(fita, respostas={9: vaza}), {CONTROLE_MAC})
    assert not (tmp_path / "b").exists()


def test_controle_o_gravador_so_le(tmp_path, monkeypatch):
    a = tmp_path / "hidraw9/device"
    a.mkdir(parents=True)
    no = a / "hidraw9"
    no.touch()
    (a / "report_descriptor").touch()
    (a / "uevent").write_text("HID_ID=5:54C:CE6\nHID_UNIQ=aa:bb:cc:00:00:1e\n")
    modos, abrir = [], os.open
    monkeypatch.setattr(gr.os, "open", lambda c, modo: modos.append(modo & os.O_ACCMODE) or abrir(c, modo))
    lido = gr.AparelhoDeVerdade(str(no), tmp_path)
    assert (lido.modelo, lido.transporte, modos) == (*CONTROLE_DS, [os.O_RDONLY])
    (a / "uevent").write_text(f"HID_ID=5:54C:CE6\nHID_UNIQ={CONTROLE_MAC}\n")
    with pytest.raises(ValueError, match="virtual do Hefesto"):
        gr.AparelhoDeVerdade(str(no), tmp_path)
    no.chmod(0)
    monkeypatch.setattr(hidraw_broker_client, "abrir_hidraw", lambda _no, escrita: SimpleNamespace(fd=[lido.fd, -1][escrita]))
    assert gr.abrir_para_ler(str(no)) == lido.fd
    lido.descritor = b""
    monkeypatch.setattr(gr, "pedidos_do_modelo", lambda *_: [])
    assert gr.rodar(lido, tmp_path / "x/y", dizer=str) == 0 and [*(tmp_path / "x/y").iterdir()]
    os.close(lido.fd)
    for veio in (41, 64):
        monkeypatch.setattr(gr.fcntl, "ioctl", lambda _, pedido, *__, veio=veio: min(veio, pedido >> 16 & 0x3FFF))
        assert len(gr.ler_resposta(0, 5)) == veio


def test_controle_a_gravacao_toca(controle_a, tmp_path, monkeypatch):
    m = controle_a()
    monkeypatch.setattr(ct, "GRAVACOES", tmp_path)
    gr.gravar_fita(tmp_path / "a", ct.Fita(*CONTROLE_DS, "x", b"", {}, {}), ())
    with pytest.raises(ValueError, match="gravação"):
        _controle(m, "chega", 2, gravacao="a")
    with pytest.raises(NotImplementedError):
        _controle(m, "pareia")
    desde = monotonic()
    m.controles[1].tocar(ct.Trecho("", tuple((i * 4000, _controle_m("square")) for i in range(50))), "")
    assert 0.18 < monotonic() - desde < 0.6
    todos = [q for _, q in m.controles[1].fio.quadros]
    seqs = [q[13:17][::-1] for q in todos]
    assert sum(q[9] & 0x10 > 0 for q in todos) == 50 and seqs == sorted({*seqs})


PAD = "I: Bus=0003\nN: Name=\"Controle (Hefesto P{jogador})\"\nS: Sysfs=/devices/virtual/input/input{nasceu}\nH: Handlers=event{evento} js{jogador} \n"


def test_bancada_extra_m0m6_a_ordem_dos_pads_se_le_do_nascimento() -> None:
    em_ordem = PAD.format(jogador=1, nasceu=9, evento=4) + "\n" + PAD.format(jogador=2, nasceu=12, evento=5)
    trocada = PAD.format(jogador=1, nasceu=12, evento=4) + "\n" + PAD.format(jogador=2, nasceu=9, evento=5)
    de_fora = PAD.format(jogador=3, nasceu=2, evento=30).replace("Hefesto", "Outro")
    assert extra.pads_por_nascimento(f"{em_ordem}\n{de_fora}", lambda _: "Outro") == [(9, 4, 1), (12, 5, 2)]
    pela_usb = extra.pads_por_nascimento(de_fora, {"event30": "Controle hefesto-pad-1"}.__getitem__)
    assert pela_usb == [(2, 30, 1)]
    assert not extra.pads_por_nascimento(em_ordem.replace(')"', ') Motion Sensors"'))
    assert extra.pads_na_ordem(em_ordem)
    assert not extra.pads_na_ordem(trocada)
    assert not extra.pads_na_ordem(PAD.format(jogador=2, nasceu=9, evento=4) + "\n" + PAD.format(jogador=1, nasceu=12, evento=5))
    assert not extra.pads_na_ordem(PAD.format(jogador=1, nasceu=9, evento=4) + "\n" + PAD.format(jogador=1, nasceu=12, evento=5))
    sem_numero = [texto.replace(" P1", "").replace(" P2", "") for texto in (em_ordem, trocada)]
    assert [extra.pads_na_ordem(texto) for texto in sem_numero] == [True, False]


def test_bancada_extra_m0m6_o_modo_vai_e_volta_e_conta_a_troca(monkeypatch: Any) -> None:
    pedidos: list = []
    trocada = PAD.format(jogador=1, nasceu=12, evento=4) + "\n" + PAD.format(jogador=2, nasceu=9, evento=5)
    monkeypatch.setattr(extra, "ASSENTA_S", 0)
    monkeypatch.setattr(extra, "PRAZO_DOS_PADS_S", 0)
    assert extra.ir_e_voltar(2, lambda p: pedidos.append(p.valores["modo"]), lambda: trocada) == (2, 2)
    assert pedidos == ["xbox", "dualsense"] * 2
    certos = {n: "\n".join(PAD.format(jogador=j, nasceu=j, evento=j) for j in range(1, n + 1)) for n in range(1, 6)}
    assert [extra.ir_e_voltar(1, lambda _p: None, lambda n=n: certos[n]) for n in certos] == [(0, 0), (0, 1), (0, 1), (0, 1), (0, 0)]
    vinham = iter([certos[4]] * 2)
    assert extra.ir_e_voltar(1, lambda _p: None, lambda: next(vinham, trocada)) == (0, 0)


def test_bancada_extra_m0m6_a_entrada_do_boot_so_vale_inteira(tmp_path: Path) -> None:
    (tmp_path / "a.conf").write_text("title a\noptions quiet usbcore.autosuspend=-1 usbcore.quirks=054c:0ce6:gn\n")
    (tmp_path / "b.conf").write_text("title b\noptions quiet usbcore.autosuspend=-1\n")
    entradas = extra.opcoes_das_entradas(tmp_path)
    assert len(entradas) == 2
    assert extra.com_os_parametros(entradas) == 1


def test_bancada_extra_m0m6_a_regra_que_cita_script_ausente_aparece() -> None:
    regras = {"70.rules": 'RUN+="/usr/lib/hefesto-dualsense4unix/a.sh %k"', "71.rules": 'MODE="0660"'}
    assert len(extra.sem_script(regras, lambda _alvo: False)) == 1
    assert extra.sem_script(regras, lambda _alvo: True) == []


def test_bancada_extra_m0m6_o_lancador_escrito_por_cima_se_conta() -> None:
    def evento(mascara: int, nome: str) -> bytes:
        cru = nome.encode().ljust(48, b"\0")
        return struct.pack("iIII", 1, mascara, 0, len(cru)) + cru

    nome = extra.LANCADOR.name
    laco = extra.ProgramaEmLaco()
    laco.somar(extra.eventos(evento(extra.TROCOU_DE_UMA_VEZ, nome) + evento(extra.MEXEU_NO_LUGAR, nome)
                             + evento(extra.MEXEU_NO_LUGAR, "vizinho")))
    assert (laco.trocas, laco.por_cima) == (1, 1)


def test_bancada_extra_m0m6_a_abertura_so_conta_com_a_janela_a_vista(monkeypatch: Any) -> None:
    vistas = [b"", b"4194311\n"]
    monkeypatch.setattr(extra, "JANELA_S", 0.0)
    monkeypatch.setattr(extra.subprocess, "run", lambda argv, **k: SimpleNamespace(
        stdout=vistas.pop(0) if argv[0] == "xdotool" else b""))
    laco = extra.ProgramaEmLaco()
    laco._abrir(2, 0.0)
    assert (laco.abertas, laco.na_tela, vistas) == (2, 1, [])


def test_bancada_extra_m0m6_a_cutucada_mexe_na_pasta_e_nao_deixa_nada(tmp_path: Path) -> None:
    pasta = tmp_path / "input"
    pasta.mkdir()
    os.utime(pasta, (1, 1))
    extra.cutucar(pasta)
    assert pasta.stat().st_mtime > 1
    assert list(pasta.iterdir()) == []


def test_bancada_extra_m0m6_a_mudanca_fora_do_letreiro_se_conta() -> None:
    faixa = {"x": 0, "y": 100, "w": 900, "h": 60}
    dentro, embaixo = {"x": 5, "y": 98, "w": 20, "h": 50}, {"x": 5, "y": 400, "w": 20, "h": 20}
    assert extra.fora_da_faixa([dentro], faixa) == 0
    assert extra.fora_da_faixa([dentro, embaixo], faixa) == 1


def test_bancada_extra_m0m6_a_foto_diz_quanto_o_letreiro_andou() -> None:
    faixa = {"x": 0, "y": 20, "w": 700, "h": 40}
    antes = np.zeros((80, 700, 3), np.uint8)
    antes[30:50, 200:460] = np.random.default_rng(7).integers(0, 255, (20, 260, 1))
    fora = antes.copy()
    fora[70:80] = 200
    assert extra.deslocou(antes, fora, faixa) == 0
    assert [extra.deslocou(antes, np.roll(antes, -s, axis=1), faixa) for s in (37, 300)] == [37, 300]


def test_bancada_extra_m0m6_so_o_exemplo_que_aparece_conta() -> None:
    ditos = ["confissao-conta = 'três coisas'", "p2·nome = 'Sala'", "p3·lista [html] = 'Um Dois'"]
    assert extra.os_a_vista(ditos, ["confissao-conta", "lista"]) == ditos[1:2]


def test_bancada_extra_m0m6_cada_chegada_que_virou_jogador_conta(monkeypatch: Any) -> None:
    for prazo in ("CHEGADA_S", "SAIDA_S", "ASSENTA_S"):
        monkeypatch.setattr(extra, prazo, 0.0)
    ligados: list[int] = []
    vez = iter(range(3))

    class Pro:
        def __init__(self) -> None:
            self.n = next(vez)

        def ligar(self) -> None:
            ligados.append(self.n)

        def desligar(self) -> None:
            ligados.clear()

    assert extra.chegar_e_sair(3, Pro, lambda: 1 + sum(n != 1 for n in ligados)) == 2


def test_bancada_extra_m0m6_so_a_acordada_do_proprio_fio_conta(tmp_path: Path) -> None:
    fio = tmp_path / "7/task/8"
    fio.mkdir(parents=True)
    (fio / "status").write_text("Name:\tx\nvoluntary_ctxt_switches:\t12\nnonvoluntary_ctxt_switches:\t900\n", encoding="utf-8")
    assert extra.acordadas("7", tmp_path) == {"8": 12}


def test_bancada_extra_m0m6_a_janela_so_entra_na_maquina_pela_vm(tmp_path: Path, monkeypatch: Any) -> None:
    mesa = (Aparelho(1, "cabo"),)
    comando, ambiente = extra.a_janela(Cenario("x", ("roteiro-3",), "simulado", mesa, ()), "letreiro", tmp_path)
    assert comando[:2] == ["bash", str(extra.tela.RODAR)]
    assert ambiente["BANCADA_MEDIDA"] == "letreiro"
    monkeypatch.setattr(extra.casa, "na_vm", lambda: False)
    with pytest.raises(RuntimeError, match="dentro da máquina virtual"):
        extra.a_janela(Cenario("x", ("roteiro-3",), "kernel", mesa, ()), "letreiro", tmp_path)
    with pytest.raises(LookupError, match="não tem a medida"):
        extra.medir_a_janela("outra", (["false"], {}), tmp_path)


def test_bancada_extra_m0m6_a_janela_que_nao_mediu_diz_por_que(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="a janela não mediu: sem tela"):
        extra.medir_a_janela("letreiro", (["sh", "-c", "echo sem tela"], {"PATH": "/usr/bin:/bin"}), tmp_path)
    (tmp_path / "leitura.json").write_text('{"andou_px": 31}')
    assert extra.medir_a_janela("letreiro", (["true"], {"PATH": "/usr/bin:/bin"}), tmp_path) == {"andou_px": 31}


def test_bancada_extra_m0m6_os_gestos_dos_cenarios_tem_dono() -> None:
    meus = frozenset().union(*(e().gestos for e in extra.ESTIMULOS))
    pedidos = {passo.faz for arquivo in (CASA_RAIZ / "scripts/bancada/cenarios").glob("passo-*.json")
               for passo in ler_cenario(arquivo).roteiro if isinstance(passo, Passo)}
    assert {"janela.mede", "pacote.instala", "boot.prepara", "programa.abre"} <= meus & pedidos


def test_bancada_proton_a_saida_tirada_e_a_do_lugar_e_o_caderno_pela_metade_se_le(
        tmp_path: Path, monkeypatch: Any) -> None:
    mesa = {n: SimpleNamespace(endereco=f"02:fe:00:00:00:0{n}") for n in (1, 2)}
    monkeypatch.setattr(proton, "MESA", SimpleNamespace(controles=lambda: mesa))
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import marca_do_aparelho

    nomes = {n: f"{proton.DO_PAD}_X_{proton.NOTA}{marca_do_aparelho(c.endereco)}-00" for n, c in mesa.items()}
    feitos: list = []

    def pactl(*pedido: str) -> str:
        feitos.append(pedido)
        return "\n".join(f"5{n}\tmodule-null-sink\tsink_name={x} rate=48000\t" for n, x in nomes.items())

    monkeypatch.setattr(proton, "pactl", pactl)
    proton.tirar_a_saida(2)
    assert feitos[1:] == [("unload-module", "52")]
    with pytest.raises(RuntimeError, match="a saída do controle 3 não está"):
        proton.tirar_a_saida(3)
    (tmp_path / "toque.txt").write_bytes(b'{"prova":"no"}\r\n{"prova":"toc')
    assert proton.lidas(tmp_path / "toque.txt") == [{"prova": "no"}]


M1_CENA = Cenario("x", (), "simulado", (), ())
M1_NO = "alsa_output.usb-Sony_Interactive_Entertainment_DualSense"


def _m1_valor(olho, canal, em=1, ha=5.0):
    lidas = olho.ler(canal, em, time.monotonic() - ha)
    return lidas[0].valor if lidas else None


def _m1_placa(monkeypatch, som, motores):
    x = np.repeat(np.array([[som, som, motores, motores]]), TAXA, axis=0)
    placa = SimpleNamespace(tocou=lambda desde: (desde, x))
    monkeypatch.setattr(extra_m1, "MESA", SimpleNamespace(placa=lambda em: placa if em == 1 else None))


@pytest.mark.parametrize(("som", "motores", "nivel", "fundo", "fio"), [
    (0, 16384, -3.0, 0, None), (3277, 32767, 3.0, 2 * TAXA, -17.0), (32767, 0, None, 0, 3.0)])
def test_extra_m1_separa_os_motores_do_som(monkeypatch, som, motores, nivel, fundo, fio):
    _m1_placa(monkeypatch, som, motores)
    olho = extra_m1.OuveOsMotores()
    for canal, quer in (("motores.nivel", nivel), ("fio.nivel", fio)):
        lido = _m1_valor(olho, canal)
        assert lido <= -100 if quer is None else lido == pytest.approx(quer, abs=0.1)
    assert _m1_valor(olho, "motores.fundo") == fundo
    assert _m1_valor(olho, "fio.fundo") == (2 * TAXA if som == 32767 else 0)
    assert _m1_valor(olho, "motores.nivel", ha=0.05) is None
    with pytest.raises(RuntimeError, match="não tem a placa"):
        _m1_valor(olho, "motores.fundo", em=2)


def test_extra_m1_conta_so_os_nos_da_haptica(monkeypatch):
    lista = f"1\thefesto_haptica_a\tx\n2\t{M1_NO}_1-00.x\tx\n3\thefesto_alto_falante\tx\n"
    monkeypatch.setattr(extra_m1, "pactl", lambda *a: lista)
    assert _m1_valor(extra_m1.OuveOsMotores(), "haptica.nos") == 1
    assert extra_m1.saidas_do_dualsense(lista) == [f"{M1_NO}_1-00.x"]


@pytest.mark.parametrize("hz", [440.0, 1000.0])
def test_extra_m1_o_salto_e_o_que_o_tom_nao_faz(hz):
    x = np.repeat(tom(hz, 1.0, -6.0)[:, None], 2, axis=1)
    assert extra_m1.saltos(x, hz) == 0
    furado = x.copy()
    furado[20000:] = np.roll(x, TAXA // int(hz) // 2, axis=0)[20000:]
    furado[30000, 1] += 0.4
    assert extra_m1.saltos(furado, hz) >= 2


@pytest.mark.parametrize("atraso", [-700, 0, 900])
def test_extra_m1_a_musica_que_sai_diferente_se_conta(atraso):
    tocada = np.repeat(musica(3.0, -1.0)[:, None], 2, axis=1)
    ouvida = np.pad(tocada, ((max(atraso, 0), 0), (0, 0)))[max(-atraso, 0):] * 0.9
    perdido = extra_m1.desvio(ouvida, tocada)
    assert perdido <= max(-atraso, 0)
    ouvida[60000:60100, 1] = 0.0
    assert extra_m1.desvio(ouvida, tocada) > perdido + 50


def test_extra_m1_o_tom_sem_saida_nao_vira_medida(monkeypatch):
    monkeypatch.setattr(extra_m1, "pactl", lambda *a: "")
    no = extra_m1.TomNoNo()
    no.montar(M1_CENA)
    assert _m1_valor(no, "no_do_som.fundo") is None
    with pytest.raises(RuntimeError, match="não tem saída de som"):
        no.fazer(Passo("no_do_som.toca", 1, {}))
    assert _m1_valor(no, "no_do_som.fundo") is None


def test_extra_m1_o_conector_tem_as_duas_metades_e_um_aparelho_por_vez(tmp_path):
    conector = extra_m1.Conector(tmp_path)
    conector.montar()
    portas = sorted(p.parent for p in tmp_path.glob("devices/pci*/*/*/*/*/connector"))
    assert [p.name for p in portas] == ["usb2-port1", "usb3-port2"]
    assert len({(p / "connector").resolve() for p in portas}) == 1
    de_casa = {p.name for p in conector.lista.iterdir()}
    for qual, no in (("controle", "3-2"), ("pendrive", "2-1"), ("controle", "3-2")):
        conector.ligar(qual)
        assert {p.name for p in conector.lista.iterdir()} - de_casa == {no, f"{no}:1.0"}
        assert [p.name for p in portas if (p / "state").read_text().strip() == "configured"] == [
            {"3-2": "usb3-port2", "2-1": "usb2-port1"}[no]]
    conector.tirar()
    conector.tirar()
    assert {p.name for p in conector.lista.iterdir()} == de_casa


def test_extra_m1_a_entrada_espera_o_tempo_que_se_pede(monkeypatch, tmp_path):
    esperas = []
    monkeypatch.setattr(extra_m1, "o_lar_da_janela", lambda: tmp_path)
    monkeypatch.setattr(extra_m1, "time", SimpleNamespace(sleep=esperas.append))
    gestos = extra_m1.Gestos()
    gestos.fazer(Passo("entrada_usb_c.liga", None, {"aparelho": "pendrive"}, por_s=3))
    gestos.fazer(Passo("entrada_usb_c.solta", None, {}, por_s=2))
    assert esperas == [3, 2]


@pytest.fixture
def m1_perfis(monkeypatch):
    disco = {"a.json.nome": "A", "a.json.mouse": "x", "b.json.nome": "B"}
    monkeypatch.setattr(extra_m1.JANELA, "pedir", lambda o: [(None, f"{k}={v}") for k, v in disco.items()])
    monkeypatch.setattr(extra_m1, "GESTOS", extra_m1.Gestos())
    return disco


def test_extra_m1_o_perfil_que_muda_nasce_ou_some_conta(m1_perfis):
    olho = extra_m1.OlhaOsPerfis()
    with pytest.raises(RuntimeError, match="nenhum perfil guardado"):
        _m1_valor(olho, "perfil.mudou")
    extra_m1.GESTOS.fazer(Passo("perfil.guarda", None, {}))
    assert _m1_valor(olho, "perfil.mudou") == 0
    del m1_perfis["a.json.mouse"]
    assert _m1_valor(olho, "perfil.mudou") == 1
    m1_perfis["c.json.nome"] = "C"
    del m1_perfis["b.json.nome"]
    assert _m1_valor(olho, "perfil.mudou") == 3


def test_extra_m1_sem_perfil_nao_ha_o_que_guardar(m1_perfis):
    m1_perfis.clear()
    with pytest.raises(RuntimeError, match="não há perfil"):
        extra_m1.GESTOS.fazer(Passo("perfil.guarda", None, {}))


def test_extra_m1_o_lancamento_so_nasce_na_maquina_virtual(monkeypatch):
    abertos = []
    monkeypatch.setattr(extra_m1.subprocess, "Popen", lambda *a, **k: abertos.append(a))
    with pytest.raises(RuntimeError, match="dentro da máquina virtual"):
        extra_m1.Gestos().fazer(Passo("lancamento.abre", None, {}))
    assert not abertos
    assert extra_m1.argv_do_lancamento()[-3:] == ["SteamLaunch", f"AppId={extra_m1.APPID}", "--"]


LUGAR_2 = ct.endereco_do_lugar(2)
SAIU = f"som_radio_ponte_saiu por_que=desceu quadros_de_som=6001 repostos=3 uniq={LUGAR_2}"


@pytest.fixture
def na_vm(tmp_path: Path, monkeypatch: Any) -> list[Any]:
    feitos: list[Any] = []
    monkeypatch.setattr(casa, "exigir_a_vm", lambda: None)
    monkeypatch.setattr(casa, "LAR", tmp_path)
    monkeypatch.setattr(casa, "rodar", lambda *comando, **_: feitos.append(comando) or '{"__CURSOR": "fim"}')
    return feitos


def test_m2_a_ponte_de_um_controle_nao_responde_pela_do_outro() -> None:
    assert extra_m2.da_ponte(SAIU, "repostos", LUGAR_2) == 3
    assert extra_m2.da_ponte(SAIU, "quadros_de_som", None) == 6001
    assert extra_m2.da_ponte(SAIU, "repostos", ct.endereco_do_lugar(1)) is None
    assert extra_m2.da_ponte("outra_linha repostos=3", "repostos", None) is None


def test_m2_a_conta_da_ponte_nao_se_julga_com_a_maquina_engasgada() -> None:
    assert extra_m2.DoServico.no_compasso == {"ponte.repostos", "ponte.quadros"} <= extra_m2.DoServico.canais


def test_m2_o_pousado_comeca_na_ultima_linha_do_diario(na_vm: list[Any], monkeypatch: Any) -> None:
    olho = extra_m2.DoServico()
    olho.comecar(Cenario("x", ("roteiro-20",), "pousado", (), ()))
    assert olho._casa._cursor == "fim"
    linhas = [(1.0, "som_radio_pausa_reposta quadros=2"), (2.0, "outra")]
    monkeypatch.setattr(olho._casa, "_andar", lambda: olho._casa._linhas.extend(linhas))
    assert [x.valor for x in olho.ler("ponte.pausas", None, 9.0)] == [1]


def test_m2_o_quadro_de_som_com_a_soma_errada_conta_como_recusado(monkeypatch: Any) -> None:
    escritos = {2: [(1.0, bytes([0x36]) + bytes(397))] * 3, 1: []}
    monkeypatch.setattr(som, "MESA", SimpleNamespace(escritos=lambda em, _: escritos[em]))
    olho = extra_m2.DoServico()
    assert [olho.ler("radio.som_recusado", em, 0.0)[0].valor for em in (2, 1)] == [3, 0]


def test_m2_o_fio_sem_dono_aparece_e_o_do_servico_nao(tmp_path: Path) -> None:
    for tid, nome in {41: "python", 42: "fio-de-ninguem", 43: "hefesto-laco_0"}.items():
        (tmp_path / "41" / "task" / str(tid)).mkdir(parents=True)
        (tmp_path / "41" / "task" / str(tid) / "comm").write_text(nome + "\n")
    fios = extra_m2.os_fios("41", tmp_path)
    ditos = extra_m2.orfaos(fios, "41")
    assert len(ditos) == 1 and "fio-de-ninguem" in ditos[0]
    fios = {n: "hefesto-laco_0" for n in range(TETO_DE_FIOS_EM_REPOUSO.para(2) + 1)}
    assert extra_m2.acima_do_teto(fios, "0", 2) and not extra_m2.acima_do_teto(fios, "0", 3)
    assert extra_m2.contados({1: "hefesto-laco_0", 2: "hefesto-laco_1", 3: "gmain"}) == "hefesto-laco_ 2, gmain 1"


def test_m2_a_escolha_do_computador_vai_ao_endereco_do_controle_na_mesa(na_vm: list[Any], tmp_path: Path,
                                                                           monkeypatch: Any) -> None:
    alvo = tmp_path / extra_m2.MAQUINA
    alvo.parent.mkdir(parents=True)
    alvo.write_text('{"outra": 1, "computador": {"migrado": true}}')
    passo = Passo("computador.grava", valores={"por_lugar": {"2": {"rumble": {"efeito_imersao": "batida"}}}})
    monkeypatch.setattr(ct, "na_mesa", lambda: SimpleNamespace(
        controles={2: SimpleNamespace(endereco="aa:bb:cc:00:00:22")}))
    extra_m2.DoPar().fazer(passo)
    assert json.loads(alvo.read_text()) == {"outra": 1, "computador": {
        "migrado": True, "controles": {"aabbcc000022": {"rumble": {"efeito_imersao": "batida"}}}}}
    monkeypatch.setattr(ct, "na_mesa", lambda: None)
    with pytest.raises(RuntimeError, match="nenhum controle na mesa"):
        extra_m2.DoPar().fazer(passo)


def test_m2_o_perfil_leva_a_escolha_ao_endereco_do_lugar(na_vm: list[Any], tmp_path: Path) -> None:
    (tmp_path / extra_m2.PERFIS).mkdir(parents=True)
    extra_m2.DoPar().fazer(Passo("perfil.grava", valores={"name": "Bancada", "por_lugar": {"2": {"leds": {}}}}))
    lido = json.loads((tmp_path / extra_m2.PERFIS / "bancada.json").read_text())
    assert lido.pop("match") == {"type": "any"}
    assert lido == {"name": "Bancada", "controllers": {LUGAR_2.replace(":", ""): {"leds": {}}}}
    assert na_vm and na_vm[0][0] == "chown"


def test_m2_a_voz_do_radio_se_cala_antes_do_cabo(na_vm: list[Any], monkeypatch: Any) -> None:
    calou = threading.Event()
    vozes = {2: SimpleNamespace(desligar=calou.set)}
    monkeypatch.setattr(som, "MESA", SimpleNamespace(vozes=vozes))
    extra_m2.DoPar().fazer(Passo("voz.sai_do_radio", em=2))
    assert calou.is_set() and not vozes
    with pytest.raises(ValueError, match="pede o lugar"):
        extra_m2.DoPar().fazer(Passo("voz.sai_do_radio"))


def test_m2_o_jogo_toca_no_no_da_haptica(na_vm: list[Any], monkeypatch: Any) -> None:
    tocados: list[Any] = []
    monkeypatch.setattr(som, "MESA", SimpleNamespace(toques=[]))
    monkeypatch.setattr(som, "nos", lambda _: ["alsa_output.usb", "hefesto_haptica_HEFESTOX"])
    monkeypatch.setattr(som, "Toque", lambda x, no, quem: tocados.append((x.shape[1], no, quem)))
    extra_m2.DoPar().fazer(Passo("haptica.do_jogo", em=1, valores={"s": 1}))
    assert tocados == [(4, "hefesto_haptica_HEFESTOX", "jogo")]
    assert som.MESA.toques[0][0] == 1


@pytest.mark.parametrize("gesto", ["tempo.passa", "haptica.do_jogo"])
def test_m2_a_duracao_pedida_e_esperada(gesto: str, na_vm: list[Any], monkeypatch: Any) -> None:
    dormidos: list[float] = []
    monkeypatch.setattr(extra_m2.time, "sleep", dormidos.append)
    monkeypatch.setattr(som, "MESA", SimpleNamespace(toques=[], no_da_saida=str))
    monkeypatch.setattr(som, "nos", lambda _: ["hefesto_haptica_HEFESTOX"])
    monkeypatch.setattr(som, "Toque", lambda *_: None)
    extra_m2.DoPar().fazer(Passo(gesto, em=1, valores={"s": 3, "ms": 80}, por_s=4.0))
    assert dormidos == [4.0]


M3_AZUL, M3_ROSA = (98, 165, 217), (232, 93, 154)
M3_PLASTICOS = {M3_AZUL: "Azul", M3_ROSA: "Rosa"}
M3_CENA = Cenario("m3", ("roteiro-32",), "kernel", (Aparelho(1, "cabo"), Aparelho(3, "radio")), ())


def _m3_olho(**luzes):
    lidas = [Leitura(canal, em, valor, quando) for canal, vistas in luzes.items() for em, valor, quando in vistas]
    return SimpleNamespace(controles={1, 2}, ler=lambda canal, _em, desde: [
        x for x in lidas if x.canal == canal and x.instante >= desde])


def test_m3_a_mesa_compara_com_a_guarda(monkeypatch):
    vistas = [(1, 1, 0.0), (2, 2, 0.0), (9, 4, 0.0)]
    olho = _m3_olho(**{"luz.jogador": vistas, "luz.barra": [(1, "#ff0000", 0.0), (2, "#00ff00", 0.0)]})
    monkeypatch.setattr(m3, "_olho", lambda: olho)
    monkeypatch.setattr(m3, "as_luzes_do_computador", dict)
    monkeypatch.setattr(m3, "_MEMORIA", m3.Memoria())
    da_mesa = m3.OlhoDaMesa()
    assert da_mesa.ler("mesa.numeros", None, 0.0)[0].valor == [1, 2]
    assert da_mesa.ler("mesa.cores", None, 0.0)[0].valor == 2
    with pytest.raises(RuntimeError, match=r"mesa\.guarda"):
        da_mesa.ler("mesa.mesmos_numeros", None, 0.0)
    m3.DonoDaMesa().fazer(Passo("mesa.guarda"))
    assert da_mesa.ler("mesa.mesmos_numeros", None, 0.0)[0].valor == []
    monkeypatch.setattr(m3, "_olho", lambda: 1 / 0)
    monkeypatch.setattr(m3, "as_luzes_do_computador", lambda: {"x": 1})
    pousado = m3.DonoDaMesa()
    pousado.montar(ct.replace(M3_CENA, nivel="pousado"))
    pousado.fazer(Passo("mesa.guarda"))
    assert (m3._MEMORIA.luzes, m3._MEMORIA.computador) == ({}, {"x": 1})
    monkeypatch.setattr(m3, "_olho", lambda: olho)
    m3.DonoDaMesa().fazer(Passo("mesa.guarda"))
    depois = time.monotonic() + 1
    olho.ler = _m3_olho(**{"luz.jogador": [(1, 1, depois), (2, 3, depois)]}).ler
    assert da_mesa.ler("mesa.mesmos_numeros", None, 0.0)[0].valor == [1]


def test_m3_o_computador_conta_so_o_fisico(tmp_path, monkeypatch):
    fichas = {"hidraw0": "DRIVER=playstation\nHID_UNIQ=aa:bb:cc:00:00:01", "hidraw1": "DRIVER=hid-generic\nHID_UNIQ=",
              "hidraw2": "DRIVER=playstation\nHID_UNIQ=02:fe:00:00:00:01"}
    for no, ficha in fichas.items():
        (tmp_path / no / "device").mkdir(parents=True)
        (tmp_path / no / "device" / "uevent").write_text(ficha)
    assert m3.os_fisicos(tmp_path) == {"hidraw0"}
    for pid, nome in (("10", "steam"), ("11", "python3"), ("12", "outro")):
        (tmp_path / "proc" / pid / "fd").mkdir(parents=True)
        (tmp_path / "proc" / pid / "comm").write_text(f"{nome}\n")
        (tmp_path / "proc" / pid / "cmdline").write_text("python3\0-m\0hefesto_dualsense4unix\0" * (pid == "11"))
        (tmp_path / "proc" / pid / "fd" / "3").symlink_to(f"/dev/hidraw{pid}")
    assert m3.nas_maos_de(m3.QUEM_JOGA, tmp_path / "proc") == {"hidraw10"}
    assert m3.nas_maos_de(m3.O_HEFESTO, tmp_path / "proc") == {"hidraw11"}
    monkeypatch.setattr(m3, "_MEMORIA", m3.Memoria())
    m3._MEMORIA.computador = {"a": (1, "0"), "b": (2, "0")}
    monkeypatch.setattr(m3, "as_luzes_do_computador", lambda: {"a": (1, "0"), "b": (2, "1")})
    assert m3.OlhoDoComputador().ler("computador.mesmas_luzes", None, 0.0)[0].valor == 1


def test_m3_a_tela_diz_a_cor_de_cada_peca():
    imagem = pytest.importorskip("PIL.Image")
    foto = imagem.new("RGB", (100, 60), (40, 42, 54))
    foto.paste(M3_AZUL, (10, 10, 30, 30))
    foto.paste(M3_ROSA, (50, 10, 70, 30))
    foto.paste(M3_ROSA, (10, 45, 30, 50))
    base = {"dono": "p1", "tipo": "clica", "y": 10, "w": 20, "h": 20, "texto": "", "ativa": False}
    pecas = [{**base, "gesto": "player", "x": 10}, {**base, "gesto": "player", "x": 50},
             {**base, "gesto": "escolher-na-fita", "x": 10}, {**base, "gesto": "player", "x": 10, "dono": "p2"}]
    assert m3.ler_a_tela("mesa.aros_na_cor", 1, foto, pecas, M3_PLASTICOS) == [["Azul", "Rosa"]]
    assert m3.ler_a_tela("mesa.fita_na_cor", 1, foto, pecas, M3_PLASTICOS) == ["Azul"]
    assert m3.ler_a_tela("mesa.aros_na_cor", 3, foto, pecas, M3_PLASTICOS) == [[]]
    assert m3.as_tintas(foto, (75, 0, 99, 40), M3_PLASTICOS) == [m3.SEM_COR]
    acesa = {"gesto": "modo-xbox", "texto": "Xbox", "ativa": True}
    assert m3.as_acesas([acesa, {**acesa, "ativa": False}, {**acesa, "gesto": ""}]) == ["modo-xbox: Xbox"]


def test_m3_o_receptor_se_descreve_inteiro():
    cru = m3.descritores_do_receptor()
    configuracao = cru[18:]
    assert (cru[0], cru[17], int.from_bytes(configuracao[2:4], "little")) == (18, 1, len(configuracao))
    faces, onde = [], 0
    while onde < len(configuracao):
        if configuracao[onde + 1] == 4:
            faces.append(tuple(configuracao[onde + 5:onde + 8]))
        onde += configuracao[onde]
    assert (onde, faces) == (len(configuracao), [(3, 1, 1), (3, 1, 2)])
    estado = "hub port sta\nhs  0000 004\nhs  0001 006\nhs  0002 004\nss  0008 004\n"
    assert m3.porta_livre(estado, "004") == 2


def test_m3_o_bluez_de_mentira_sabe_quem_esta_no_radio():
    dono = m3.DonoDoBluez()
    dono.comecar(M3_CENA)
    assert m3.DonoDoBluez.lugares == (3,)
    with pytest.raises(RuntimeError, match=r"radio\.sobe"):
        dono.ler("radio.chamada", None, 0.0)
    pytest.importorskip("gi")
    bluez = m3.o_bluez((1, 2))
    ligados = [f["Connected"] for faces in bluez.mesa.values() for f in faces.values() if "Paired" in f]
    assert ligados == [True, True]
    assert bluez.no_do_lugar(1).rsplit("/", 1)[0] != bluez.no_do_lugar(2).rsplit("/", 1)[0]


def test_m3_o_fisico_a_vista_volta_a_nascer_escondido(tmp_path, monkeypatch):
    pedidos = []
    monkeypatch.setattr(m3, "REGRAS", tmp_path / "regras")
    monkeypatch.setattr(m3.import_module("bancada.som"), "exigir_a_vm", lambda: pedidos.append("vm"))
    monkeypatch.setattr(m3.subprocess, "run", lambda pedido, **_: pedidos.append(pedido[-1]))
    dono = m3.OlhoDoComputador()
    dono.desmontar()
    assert pedidos == []
    dono.fazer(Passo("computador.fisico_nasce_a_vista"))
    regra = (tmp_path / "regras" / m3.A_VISTA).read_text().splitlines()
    assert len(regra) == 2 and all(li.endswith('MODE:="0666"') for li in regra)
    assert min(m3.A_VISTA, "73-hefesto-ps5-controller.rules") == m3.A_VISTA
    dono.desmontar()
    assert not list((tmp_path / "regras").iterdir()) and pedidos == ["vm", "--reload"] * 2


M4M5_MIRA = ("mira.atraso", "mira.andou.x")


def _m4m5_placar(*linhas):
    placar = m4m5.Placar()
    for linha in linhas:
        placar.do_medidor(dict(zip(("tipo", "nome", "jogador", "t", "valor"), linha, strict=False)))
    return placar


def _m4m5_no(raiz, no, texto):
    pasta = raiz / f"hidraw/hidraw{no}/device"
    pasta.mkdir(parents=True)
    (pasta / "uevent").write_text(texto)


def _m4m5_crus(carimbo, cabo):
    cru = bytearray(64 if cabo else 78)
    cru[0] = 0x01 if cabo else 0x31
    struct.pack_into("<I", cru, (1 if cabo else 2) + 27, carimbo * 3)
    return bytes(cru)


def test_m4m5_a_pausa_do_servico():
    assert [m4m5.pausa_do_servico_ms((10.0, 10.05), f) for f in ([], [(9.99, 10.034)], [(11.0, 11.5)])] == [50, 10, 50]
    parada = [[(10.0, 10.012)], [(9.0, 10.012)], [(11.0, 11.5)]]
    assert [m4m5.pausa_do_servico_ms((10.0, 10.05), [], m) for m in parada] == [40, 40, 50]


def test_m4m5_a_hora_da_chegada():
    assert [m4m5.quando_saiu(_m4m5_crus(700, c)) for c in (True, False)] == [700, 700]
    assert m4m5.quando_saiu(b"\x01" + b"\0" * 9) is None
    assert m4m5.horas_da_chegada([1000, 5000], 9.0) == [pytest.approx(8.996), 9.0]
    assert m4m5.horas_da_chegada([(1 << 32) // 3 - 1000, 3000], 9.0)[0] == pytest.approx(8.996)


def test_m4m5_o_silencio():
    d = []
    vigia = m4m5.Silencios(lambda tipo, **v: d.append((tipo, v.get("nome"), v.get("valor"))))
    for t in (1.0, 1.004, 1.05):
        vigia.chegou("pad1", t)
    vigia.contar(2.0)
    assert d == [("pausa", "pad1", 1.004), ("conta", "pad1", 3)]


def test_m4m5_o_silencio_do_jogo_segue_a_hora_e_nao_a_ordem_da_leitura():
    d = []
    vigia = m4m5.Silencios(lambda tipo, **v: d.append((tipo, v.get("valor"), v.get("t"))))
    vigia.juntar("jogo", 1.0)
    vigia.fechar_a_volta()
    for t in (1.088, *(1.0 + n * 0.004 for n in range(1, 22))):
        vigia.juntar("jogo", t)
    vigia.fechar_a_volta()
    assert d == []
    vigia.juntar("jogo", 1.12)
    vigia.fechar_a_volta()
    assert d == [("pausa", 1.088, 1.12)]


def test_m4m5_o_controle_que_volta_nao_para_a_leitura(monkeypatch):
    solta, entrou, procuras = threading.Event(), [], []

    def os_novos(medidor, conhecidos):
        procuras.append(conhecidos)
        solta.wait(5)
        yield "aparelho", "pad"

    monkeypatch.setattr(m4m5.olhos, "na_maquina_virtual", lambda: False)
    monkeypatch.setattr(m4m5, "entradas_fisicas", lambda: [])
    monkeypatch.setattr(m4m5.Medidor, "os_novos", os_novos)
    monkeypatch.setattr(m4m5.Medidor, "entrar", lambda medidor, *quem: entrou.append((*quem, threading.current_thread())))
    monkeypatch.setattr(m4m5.gc, "disable", lambda: None)
    monkeypatch.setattr(m4m5.gc, "freeze", lambda: None)
    medidor = m4m5.Medidor("partida")
    comecou = time.monotonic()
    medidor.revistar()
    medidor.revistar()
    assert time.monotonic() - comecou < 1 and entrou == [] and medidor.procurando
    solta.set()
    medidor.ler(medidor.sino)
    medidor.ler(medidor.sino)
    assert entrou == [("aparelho", "pad", threading.current_thread())]
    assert len(procuras) == 1 and not medidor.procurando and medidor.sino in medidor.fds()


def test_m4m5_a_troca_de_jogador():
    um = ("botao", "cross", 1, 1.0)
    bom = _m4m5_placar(um, ("botao", "circle", 2, 1.1), ("botao", "l1", 1, 1.2))
    assert bom.trocas() == 0 and bom.donos() == {1: 1, 2: 2}
    assert _m4m5_placar(um, ("botao", "l1", 2, 1.2)).trocas() == 1
    assert _m4m5_placar(um, ("botao", "circle", 1, 1.2)).trocas() == 1


def test_m4m5_o_aperto_perdido_e_o_preso():
    placar = _m4m5_placar(("botao", "cross", 1, 1.02), ("solto", "cross", 1, 1.1), ("botao", "l1", 1, 5.0))
    placar.mandados += [(1, "cross", 1.0), (1, "cross", 1.5), (1, "l1", 3.0)]
    assert placar.perdidos() == 2 and placar.ler("partida.presos", None) == 1
    assert placar.ler("partida.apertos", 1) == 2 and placar.ler("partida.apertos", 2) == 0
    assert placar.voltou(1, 4.0) and not placar.voltou(1, 6.0) and not placar.voltou(2, 4.0)


def test_m4m5_o_aperto_com_o_controle_fora_do_ar_nao_e_perda_do_servico():
    fora = ("pausa", "fis1", 0, 10.2, 10.0)
    volta = ("botao", "l1", 1, 11.0)
    placar = _m4m5_placar(fora, volta)
    placar.mandados += [(1, "cross", 9.9), (1, "cross", 10.1), (1, "cross", 10.7)]
    assert placar.perdidos() == 0
    placar.mandados += [(1, "cross", 9.7), (1, "cross", 11.2), (2, "circle", 10.1)]
    assert [(lugar, t) for lugar, _, t in placar.sumidos()] == [(1, 9.7), (1, 11.2), (2, 10.1)]
    muda = _m4m5_placar(fora)
    muda.mandados += [(1, "cross", 11.1), (1, "cross", 11.3)]
    assert muda.perdidos() == 1
    curta = _m4m5_placar(("pausa", "fis1", 0, 10.03, 10.0), volta)
    curta.mandados += [(1, "cross", 10.01)]
    assert curta.perdidos() == 1


def test_m4m5_o_fisico_apertado(monkeypatch):
    visto, medidor = [], object.__new__(m4m5.Medidor)
    monkeypatch.setattr(m4m5.jogo.LeitorEvdev, "_ja_apertado", lambda s, a, pad: visto.append(pad.nosso))
    for nosso in (True, False):
        medidor._ja_apertado(None, SimpleNamespace(nosso=nosso))
    assert visto == [True]


def test_m4m5_a_janela_medida():
    placar = _m4m5_placar(("botao", "cross", 1, 0.5), ("pausa", "pad1", 0, 1.5, 1.0), ("pausa", "pad1", 0, 12.03, 12.0),
        ("pausa", "fis1", 0, 12.02, 12.0), *(("conta", x, 0, t, 500) for x in ("pad1", "fis1") for t in (8, 11, 13)))
    placar.comecou = 10.0
    assert placar.ler("partida.quadros", 1) == placar.ler("partida.taxa", 1) == 250
    assert placar.ler("partida.pausa", 1) == 14 and placar.ler("partida.entrada", 1) == 20
    assert placar.ler("partida.pausas", 1) == 0 and placar.ler("partida.taxa", 2) is None
    with pytest.raises(RuntimeError, match="fis1"):
        _m4m5_placar(("recusa", "fis1", 0, 1.0)).ler("partida.pausa", None)


def test_m4m5_o_buraco_do_diario():
    linha = "{} pc entrada_buraco_minuto pior_ms={} janela_s=60"
    diario = "\n".join([linha.format(1000.5, 130.0), linha.format(1080.5, 181.5), "1 x"])
    assert m4m5.buracos_desde(diario, 1010.0) == [181.5] and m4m5.buracos_desde(diario, 900.0) == [130.0, 181.5]


def test_m4m5_as_entradas_fisicas(tmp_path):
    for no, nome, m in ((3, "DualSense", "3:0000054C:1"), (11, "Hefesto", "3:0000054C:1"), (10, "T", "3:00001234:1"),
                        (12, "DualSense", "5:0000054C:1")):
        uniq = m4m5.controle.endereco_do_lugar(4) if no == 12 else "02:fe:00:00:00:01"
        _m4m5_no(tmp_path, no, f"HID_ID={m}\nHID_NAME={nome}\nHID_UNIQ={uniq}\n")
    assert m4m5.entradas_fisicas(tmp_path / "hidraw") == [("/dev/hidraw3", "fis1"), ("/dev/hidraw12", "fis4")]


def test_m4m5_o_eixo_vivo():
    eixos = m4m5.EixosVivos(dict.fromkeys(("lx", "ly", "ry"), 128))
    visto = [(eixos["lx"], eixos["ry"]) for _ in range(700)]
    assert all(a[0] != b[0] for a, b in pairwise(visto))
    assert min(map(min, visto)) >= 27 and max(map(max, visto)) <= 229 and eixos["ly"] == 128


def test_m4m5_as_quatro_rodadas(tmp_path, monkeypatch):
    folha = {"anulada": False, "tabela": [{"medida": "a", "veredito": "acima"}, {"medida": "b", "veredito": "x"}]}
    falsa = SimpleNamespace(FASE_PADRAO="m", ACIMA="acima", MARCA_DO_PEDIDO="pede", comparar=lambda *a: folha,
        _a_rodada=Path, _fases=lambda p: [("x", 1, 5), ("pede x", 5, 9)],
        _a_serie=lambda p, f: (SimpleNamespace(quadros=[(2, 16), (25 if p.name == "um" else 11, 16), (30, 16)]), ""))
    monkeypatch.setattr(m4m5, "ferramenta_dos_quadros", lambda: falsa)
    q = m4m5.Quadros()
    q.fazer(Passo("quadros.compara", valores=dict.fromkeys(("A1", "B1", "B2", "A2"), "x")))
    q.fazer(Passo("quadros.abre", valores={"jogos": [["um", "dois"]]}))
    assert {x.canal[8:15]: x.valor for x in q.lidas} == {"valida": True, "acima": 1, "espera": 6, "segunda": 0.3}


def test_m4m5_o_ouvido():
    ouve = object.__new__(m4m5.OuvidoDoLado)
    vars(ouve).update(cortes_ms=0, blocos=0, mudos=0, nivel=-120)
    tom = np.repeat(np.sin(np.arange(48000) * 0.06)[:, None] / 2, 2, axis=1)
    ouve.julgar(tom)
    assert (ouve.blocos, ouve.cortes_ms, ouve.mudos) == (1, 0, 0) and ouve.nivel > -10
    ouve.julgar(tom * 0)
    tom[20000:24800] = 0
    ouve.julgar(tom)
    assert ouve.cortes_ms >= 90 and ouve.mudos == 1


def test_m4m5_o_que_fica_e_a_mediana_da_saida(monkeypatch):
    olho = SimpleNamespace(controles={2: SimpleNamespace(sente={"luz.barra": "#0", "luz.jogador": 2})},
                 ler=lambda c, em, t: [SimpleNamespace(valor=9, instante=t + t / 100)])
    monkeypatch.setattr(m4m5.olhos, "_controle", lambda: olho)
    vigia = m4m5.OlhoDaPartida()
    vigia.comecar(None)
    for t in (1.0, 2.0, 2.0, 9.0):
        vigia.ler("saida.atraso", 2, t)
    assert vigia.ler("saida.mediana", 2, 0.0)[0].valor == 20 and not vigia.ler("saida.mediana", 1, 0.0)
    assert [vigia.ler(c, 2, 0.0)[0].valor for c in ("fica.luz", "fica.jogador")] == ["#0", 2]
    assert not vigia.ler("fica.luz", 1, 0.0) and "pausas" in vigia.diario()
    monkeypatch.setattr(m4m5.olhos, "_jogo", lambda: SimpleNamespace(ler=lambda c, em, t: [m4m5.Leitura(c, em, 3, t)] * 2))
    assert vigia.no_compasso >= {*M4M5_MIRA} and [vigia.ler(c, 1, 0.0)[0].valor for c in M4M5_MIRA] == [3, 6]


def test_m4m5_os_pads_se_acham_pelo_nome(tmp_path):
    for no, nome in ((0, "DualSense"), (1, "DualSense (Hefesto P1)"), (2, "DualSense (Hefesto P2)")):
        _m4m5_no(tmp_path, no, f"HID_NAME={nome}\n")
    assert m4m5.pads_do_jogo(tmp_path) == {"1", "2"}


def test_m4m5_o_pousado_monta_so_o_que_o_roteiro_usa(monkeypatch):
    monkeypatch.setenv("BANCADA_POUSADO", "1")
    monkeypatch.setenv("BANCADA_NA_VM", "1")
    montou: list = []

    def peca(nome, **campos):
        return SimpleNamespace(montar=lambda _: montou.append(nome), desmontar=lambda: None, **campos)

    pecas = SimpleNamespace(observadores=[peca("olho", canais={"a"}), peca("outro", canais={"b"})],
                            estimulos=[peca("mao", gestos={"x"}), peca("virtuais", gestos={"y"})])
    for nivel, montadas in (("pousado", ["olho", "mao"]), ("kernel", ["olho", "outro", "mao", "virtuais"])):
        montou.clear()
        rodar.Ensaio(Cenario("c", ("k",), nivel, (), (Passo("x"), Espera("a"))), pecas)._montar([])
        assert montou == montadas


def test_m4m5_o_som_pousado_sai_e_se_ouve_em_cada_controle(monkeypatch):
    placas, nossas = [f"alsa_output.DualSense-{n}" for n in (1, 2)], ["hefesto_som_2", "hefesto_som_1"]
    todas = [*placas, *nossas]
    monkeypatch.setattr(m4m5.som, "nos", lambda _: ["alsa_output.pc", *todas])
    assert m4m5.saidas_dos_controles() == sorted(nossas)
    todas[:] = placas
    assert m4m5.saidas_dos_controles() == placas
    tocou: list = []
    monkeypatch.setattr(m4m5, "ToqueEmVolta", lambda x, alvo, s: tocou.append((len(x) // som.TAXA, alvo)) or SimpleNamespace(parar=lambda: None))
    monkeypatch.setattr(m4m5, "OuvidoDoLado", lambda fonte: SimpleNamespace(
        blocos=1, nivel=fonte, filho=SimpleNamespace(terminate=lambda: None, wait=lambda timeout: None)))
    monkeypatch.setattr(m4m5.time, "sleep", lambda _: None)
    monkeypatch.setattr(m4m5.OuvePousado, "ouvidos", {})
    monkeypatch.setattr(m4m5.OuvePousado, "toques", [])
    ouve = m4m5.OuvePousado()
    ouve.fazer(Passo("pousado.som.toca", valores={"sinal": "tom"}, por_s=3600))
    assert tocou == [(m4m5.TRECHO_DO_SOM_S, p) for p in placas]
    assert [(x.em, x.valor) for x in ouve.ler("pousado.som.nivel", 2, 0.0)] == [(2, f"{placas[1]}.monitor")]
    ouve.desmontar()
    assert (ouve.ouvidos, ouve.toques) == ({}, [])


def test_m4m5_o_trecho_se_repete_ate_o_fim(tmp_path, monkeypatch):
    monkeypatch.setattr(m4m5.som, "argv_do_toque", lambda *_: ["sh", "-c", f"head -c 40 > {tmp_path}/saiu"])
    trecho = som.np.full((4, 2), 0.5)
    toque = m4m5.ToqueEmVolta(trecho, "x", 5)
    toque.filho.wait(5)
    toque.parar()
    assert (tmp_path / "saiu").read_bytes() == (som.em_16_bits(trecho).tobytes() * 3)[:40]


def test_m4m5_a_steam_de_mentira(tmp_path, monkeypatch):
    steam, vdf = m4m5.SteamDeMentira(tmp_path), tmp_path / m4m5.O_VDF
    steam.escrever(7)
    antes = steam.ler("steam.entrega", None, 0.0)
    vdf.write_text(vdf.read_text().replace('"0"', '"2"'))
    (tmp_path / "a.json").write_text('[{"gesto": "x", "ativa": true}, {"gesto": "y", "ativa": false}]')
    monkeypatch.setattr(m4m5.tela.JANELA, "pedir", lambda pedido: {"foto": f"{tmp_path}/a.png"})
    lidas = (*antes, *steam.ler("steam.entrega", None, 0.0), *steam.ler("tela.aceso", None, 0.0))
    assert [x.valor for x in lidas] == ["0", "2", "x"] and (tmp_path / m4m5.O_ULTIMO_JOGO).read_text() == "appid=9912345\nepoch=7\n"


MAPA_CRUZ = mapa.Coisa("botao.cross", "entrada", "x.py", ("cabo", "radio"), ("dualsense", "xbox"))
MAPA_TUDO = mapa.Pecas(frozenset({"controle.botao", "servico.modo"}), frozenset({"jogo.botao", "ipc.modo"}))
MAPA_XBOX = (Passo("servico.modo", None, {"modo": "xbox"}), Espera("ipc.modo", None, "xbox"))
MAPA_MESA = (Aparelho(1), Aparelho(2, "radio"))


@pytest.fixture(scope="module")
def mapa_coisas() -> list[mapa.Coisa]:
    return mapa.fonte()


def _mapa_aperta(em: int | None = 1, botao: str = "cross") -> Passo:
    return Passo("controle.botao", em, {"botao": botao})


def _mapa_cenario(*roteiro: Passo | Espera, nivel: str = "kernel", prova: tuple[str, ...] = ("botao.cross",)) -> Cenario:
    return Cenario("um", prova, nivel, MAPA_MESA, roteiro)


def _mapa_provados(*roteiro: Passo | Espera, **mais: str) -> set[tuple[str, str]]:
    regra = mapa.regra_de(MAPA_CRUZ)
    assert regra is not None
    return mapa.pares_provados(MAPA_CRUZ, regra, _mapa_cenario(*roteiro, **mais))


def test_mapa_o_da_arvore_e_o_da_fonte(mapa_coisas: list[mapa.Coisa]) -> None:
    assert mapa.conferir(mapa_coisas) == []


def test_mapa_cada_lista_do_produto_chega_ao_mapa(mapa_coisas: list[mapa.Coisa]) -> None:
    from hefesto_dualsense4unix.core.evdev_reader import BOTOES_DO_EDGE, BOTOES_DO_LEITOR
    from hefesto_dualsense4unix.core.modos import MODOS
    from hefesto_dualsense4unix.core.trigger_effects import PRESET_FACTORIES
    from hefesto_dualsense4unix.mods.porta import METODOS_DA_PORTA

    chaves = {c.chave for c in mapa_coisas}
    pedidas = {*(f"botao.{b}" for b in (*BOTOES_DO_LEITOR.values(), *BOTOES_DO_EDGE.values())),
               *(f"modo.{m.chave}" for m in MODOS), *(f"efeito.gatilho.{g}" for g in PRESET_FACTORIES),
               *(f"porta.{m}" for m in METODOS_DA_PORTA), "ipc.daemon.state_full", "tela.05-vibracao.parar",
               "tela.todas.menu-desligar", "bandeja.sair", "cli.daemon.start", "maquina.suspende"}
    assert pedidas <= chaves
    assert {c.classe for c in mapa_coisas} == set(mapa.ORDEM)


def test_mapa_o_que_nasce_sem_regra_ou_some_da_fonte_reprova() -> None:
    nova = mapa.Coisa("coisa.nova", "entrada", "x.py")
    linhas, descoberto, sem_corrida = mapa.montar([MAPA_CRUZ, nova], [], MAPA_TUDO)
    assert descoberto == sem_corrida == 5
    assert [r.split(":")[0] for r in mapa.ruins_das_linhas(linhas)] == ["coisa.nova"]
    velho = mapa.em_csv(linhas)
    assert mapa.ruins_do_arquivo(linhas, velho) == []
    assert "botao.cross: está no mapa e saiu da fonte" in mapa.ruins_do_arquivo(linhas[1:], velho)
    assert "coisa.nova: está na fonte e não no mapa" in mapa.ruins_do_arquivo(linhas, mapa.em_csv(linhas[:1]))


def test_mapa_o_evento_sem_a_ancora_para_o_gerador(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mapa, "EVENTOS_DA_MAQUINA", (("x", "core/events.py", "trecho que nunca existiu"),))
    with pytest.raises(SystemExit, match="perdeu a âncora"):
        list(mapa._da_maquina())


def test_mapa_a_catraca_so_desce() -> None:
    assert mapa.ruins_da_catraca(10, 10) == []
    assert "o teto é 10" in mapa.ruins_da_catraca(11, 10)[0]
    assert "baixe" in mapa.ruins_da_catraca(9, 10)[0]
    assert mapa.ruins_das_corridas(10, 10) == []
    assert "o teto é 10" in mapa.ruins_das_corridas(11, 10)[0]
    assert "baixe" in mapa.ruins_das_corridas(9, 10)[0]


@pytest.mark.parametrize("estado, soma, falta, sem_corrida", [
    ("", "", "sem corrida em dualsense cabo", 4), ("reprovou", "hoje", "sem corrida em dualsense cabo", 4),
    ("passou", "ontem", "a corrida é de outro conteúdo em dualsense cabo", 4), ("passou", "hoje", "", 3)])
def test_mapa_so_a_corrida_que_passou_com_o_conteudo_de_hoje_conta(
        estado: str, soma: str, falta: str, sem_corrida: int) -> None:
    um = _mapa_cenario(_mapa_aperta(), Espera("jogo.botao", 1, "cross"))
    corridas = mapa.corridas_de({"um": {"estado": estado, "soma": soma, "onde": "simulado"}} if estado else {}, {"um": "hoje"})
    linhas, descoberto, sem = mapa.montar([MAPA_CRUZ], [um], MAPA_TUDO, corridas)
    assert (descoberto, sem) == (3, sem_corrida)
    assert linhas[0]["falta"].split("; ")[1:] == ([falta] if falta else [])


def test_mapa_o_recibo_sem_cenario_reprova_e_sai_no_gerar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    recibo = {**dict.fromkeys(contrato.COLUNAS_DO_RECIBO, "x"), "cenario": "sumido"}
    assert "gerar" in mapa.ruins_dos_recibos(["sumido", "um"], ["um"])[0]
    for nome, vale in (("RECIBOS", tmp_path / "r.csv"), ("MAPA", tmp_path / "m.csv")):
        monkeypatch.setattr(mapa, nome, vale)
    contrato.gravar_recibos({"sumido": recibo}, tmp_path / "r.csv")
    assert contrato.ler_recibos(tmp_path / "r.csv") == {"sumido": recibo}
    monkeypatch.setattr(mapa, "fonte", lambda: [MAPA_CRUZ])
    assert mapa.main(["gerar"]) == 0 and contrato.ler_recibos(tmp_path / "r.csv") == {}


def _recibo_relato(nome: str, estado: str, **mais: Any) -> dict[str, Any]:
    return {"cenario": nome, "nivel": "kernel", "estado": estado, "esperas": [{"visto": [], "porque": ""}], **mais}


def test_mapa_a_volta_comum_guarda_o_recibo_fora_da_arvore(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    cru = {"id": "um", "prova": ["roteiro-1"], "nivel": "simulado", "mesa": [], "roteiro": [{"canal": "x", "igual": 1}]}
    (arvore := tmp_path / "arvore").mkdir()
    (arvore / "um.json").write_text(json.dumps(cru), encoding="utf-8")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "estado"))
    for onde, nome, vale in ((rodar, "CENARIOS", arvore), (rodar, "RECIBOS", arvore / "r.csv"), (mapa, "fonte", list),
                             (mapa, "RECIBOS", arvore / "r.csv"), (mapa, "conferir", lambda _: []),
                             (mapa, "somas_dos_cenarios", lambda: contrato.somas_dos_cenarios(arvore))):
        monkeypatch.setattr(onde, nome, vale)
    git = {"rev-parse": "0b41257745120b4125774512", "status": " M scripts/x.py"}
    monkeypatch.setattr(rodar, "_git", lambda *pede: SimpleNamespace(
        stdout=git[pede[0]][:int(pede[1][8:]) if pede[0] == "rev-parse" else None], returncode=0))
    monkeypatch.setattr(rodar, "rodar_aqui", lambda *_: [_recibo_relato("um", PASSOU, nivel="simulado")])
    for sem in (git, {"rev-parse": "", "status": ""}):
        git |= sem
        assert rodar.main(["um"]) == 0 and "sem recibo" in capsys.readouterr().out
        assert not contrato.recibos_das_voltas().exists()
        with pytest.raises(SystemExit, match="sem commit"):
            rodar.main(["--gravar-recibo", "um"])
    git["rev-parse"] = "0b41257745120b4125774512"
    assert rodar.main(["um"]) == 0
    assert [x.name for x in arvore.iterdir()] == ["um.json"]
    hoje = contrato.ler_recibos(contrato.recibos_das_voltas())["um"]
    assert (hoje["soma"], hoje["commit"], hoje["estado"], hoje["onde"]) == (
        contrato.soma_do_cenario(json.dumps(cru, indent=2)), "0b41257745", "passou", "simulado")
    assert len(hoje["soma"]) == 10
    assert mapa.main(["conferir"]) == 0 and "1 recibos" in (dito := capsys.readouterr().out) and "--gravar-recibo" in dito
    velho = {"dois": {**hoje, "cenario": "dois"}}
    sujo = {"um": {**hoje, "commit": "0b41257745-mudado"}}
    assert contrato.a_promover(sujo, {}, {"um": hoje["soma"]}) == {}
    contrato.gravar_recibos({"um": hoje, **velho}, contrato.recibos_das_voltas())
    assert rodar.main(["--gravar-recibo"]) == 0
    assert contrato.ler_recibos(arvore / "r.csv") == {"um": hoje}
    assert mapa.main(["conferir"]) == 0 and "--gravar-recibo" not in capsys.readouterr().out
    (arvore / "r.csv").unlink()
    assert rodar.main(["--gravar-recibo", "um"]) == 0 and contrato.ler_recibos(arvore / "r.csv") == {"um": hoje}
    assert hoje["soma"] != contrato.soma_do_cenario(json.dumps({**cru, "mesa": [{"lugar": 1}]}))
    rodar.guardar_recibos({"um": {**hoje, "data": "2026-01-01", "estado": "reprovou"}}, arvore / "r.csv")
    assert contrato.ler_recibos(arvore / "r.csv")["um"] == hoje
    assert mapa.main(["conferir"]) == 0 and "módulo ditos" not in capsys.readouterr().out
    contrato.gravar_recibos({"um": {**hoje, "onde": contrato.NA_MAQUINA}}, arvore / "r.csv")
    assert mapa.main(["conferir"]) == 0 and "1 recibos sem o notebook e o módulo ditos" in capsys.readouterr().out


def test_mapa_o_que_nao_rodou_nao_vira_recibo() -> None:
    engasgo = [{"visto": [1], "porque": rodar.ENGASGOU}]
    relatos = [_recibo_relato("a", NAO_MEDIDO), _recibo_relato("b", PASSOU), _recibo_relato("b", NAO_MEDIDO, esperas=engasgo),
               _recibo_relato("c", PASSOU), _recibo_relato("c", REPROVOU), _recibo_relato("de_fora", PASSOU),
               _recibo_relato("d", NAO_MEDIDO, esperas=[{"visto": [1], "porque": "não viu"}])]
    recibos = rodar.recibos_de(relatos, dict.fromkeys("abcd", "s"), "abc", "2026-12-25")
    assert {n: (r["estado"], r["onde"]) for n, r in recibos.items()} == {
        "b": ("passou", "máquina virtual"), "c": ("reprovou", "máquina virtual"), "d": ("não medido", "máquina virtual")}


def test_mapa_a_corrida_guardada_vira_recibo_do_conteudo_do_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos: list[tuple[str, ...]] = []

    def git(*pede: str) -> SimpleNamespace:
        pedidos.append(pede)
        return SimpleNamespace(stdout='{"id": "um"}' if "um.json" in pede[-1] else "", returncode=0)

    monkeypatch.setattr(rodar, "_git", git)
    monkeypatch.setattr(rodar, "RECIBOS", tmp_path / "r.csv")
    saida = tmp_path / "s.json"
    saida.write_text(json.dumps({"relatos": [_recibo_relato("um", PASSOU), _recibo_relato("dois", PASSOU)]}), encoding="utf-8")
    os.utime(saida, (1766577600, 1766577600))
    assert rodar.main(["--recibos-de", "abc", str(saida)]) == 0
    recibos = contrato.ler_recibos(tmp_path / "r.csv")
    assert [(r["soma"], r["data"]) for r in recibos.values()] == [(contrato.soma_do_cenario('{"id": "um"}'), "2025-12-24")]
    assert ("show", "abc:scripts/bancada/cenarios/um.json") in pedidos


def test_mapa_o_coberto_se_conta_por_modo_transporte_e_lugar() -> None:
    ve = Espera("jogo.botao", 1, "cross")
    assert _mapa_provados(_mapa_aperta(), ve) == {("dualsense", "cabo")}
    assert _mapa_provados(_mapa_aperta(2), replace(ve, em=2)) == {("dualsense", "radio")}
    assert _mapa_provados(*MAPA_XBOX, _mapa_aperta(), ve) == {("xbox", "cabo")}
    assert _mapa_provados(MAPA_XBOX[0], _mapa_aperta(), ve) == set()
    assert _mapa_provados(_mapa_aperta(), *MAPA_XBOX, ve) == set()
    assert _mapa_provados(_mapa_aperta(None), replace(ve, em=None)) == set()
    assert _mapa_provados(_mapa_aperta(1), _mapa_aperta(2), replace(ve, em=None)) == {("dualsense", "radio")}


@pytest.mark.parametrize("roteiro", [
    (Espera("jogo.botao", 1, "cross"), _mapa_aperta()),
    (_mapa_aperta(botao="circle"), Espera("jogo.botao", 1, "cross")),
    (_mapa_aperta(), _mapa_aperta(botao="circle"), Espera("jogo.botao", 1, "circle")),
    (_mapa_aperta(), Espera("luz.barra", 1, "cross")),
    (_mapa_aperta(), Espera("jogo.botao", 1)),
    (_mapa_aperta(), Espera("jogo.botao", 1, "cross", ausente=True)),
    (_mapa_aperta(), Espera("jogo.botao", 2, "cross")),
], ids=["antes", "outro-botao", "outro-depois", "outro-olho", "sem-valor", "ausente", "outro-lugar"])
def test_mapa_citar_a_chave_sem_prova_la_reprova(roteiro: tuple[Passo | Espera, ...]) -> None:
    assert _mapa_provados(*roteiro) == set()
    assert "e não a prova" in mapa.ruins_dos_cenarios([MAPA_CRUZ], [_mapa_cenario(*roteiro)])[0]


def test_mapa_o_cenario_cita_chave_do_mapa_e_o_de_cura_arrancada_nao_cobre() -> None:
    bom = (_mapa_aperta(), Espera("jogo.botao", 1, "cross"))
    diz = mapa.ruins_dos_cenarios([MAPA_CRUZ], [_mapa_cenario(*bom, prova=("botao.cross", "UMA-SPRINT-01"))])
    assert diz == []
    assert "não está no mapa" in mapa.ruins_dos_cenarios([MAPA_CRUZ], [_mapa_cenario(*bom, prova=("botao.nenhum",))])[0]
    assert "nenhuma chave" in mapa.ruins_dos_cenarios([MAPA_CRUZ], [_mapa_cenario(*bom, prova=("UMA-SPRINT-01",))])[0]
    assert mapa.ruins_dos_cenarios([MAPA_CRUZ], [_mapa_cenario(*bom, prova=("roteiro-3",))]) == []
    arrancado = _mapa_cenario(Passo("casa.arranca"), *bom)
    assert mapa.ruins_dos_cenarios([MAPA_CRUZ], [arrancado]) == []
    assert _mapa_provados(Passo("casa.arranca"), *bom) == _mapa_provados(*bom, nivel="simulado") == set()


def test_mapa_o_defeito_aberto_nao_cobre_e_o_nome_que_ninguem_tem_reprova() -> None:
    bom = (_mapa_aperta(), Espera("jogo.botao", 1, "cross", morde=True))
    aberto = replace(_mapa_cenario(*bom), reproduz="UMA-SPRINT-01")
    assert _mapa_provados(*bom) == set() and mapa.ruins_dos_cenarios([MAPA_CRUZ], [aberto]) == []
    falta = mapa.ruins_das_pecas([_mapa_cenario(Passo("servico.pula"), Espera("servico.modo", None, "x"))], MAPA_TUDO)
    assert falta == ["um: nenhuma peça faz servico.pula", "um: nenhuma peça vê servico.modo"]
    assert mapa.ruins_das_pecas([_mapa_cenario(Passo("mao.liga"), nivel="humano")], MAPA_TUDO) == []


def test_mapa_a_falta_diz_a_peca_a_combinacao_e_o_suposto() -> None:
    um = _mapa_cenario(_mapa_aperta(), Espera("jogo.botao", 1, "cross"))
    linhas, descoberto, _ = mapa.montar([MAPA_CRUZ], [um], MAPA_TUDO, {"um": mapa.VALE})
    assert (descoberto, linhas[0]["cenarios"]) == (3, "um")
    assert linhas[0]["falta"] == "sem cenário em dualsense radio e xbox cabo e xbox radio"
    assert "nenhuma peça faz" in mapa.montar([MAPA_CRUZ], [um], mapa.Pecas())[0][0]["falta"]
    edge = replace(MAPA_CRUZ, chave="botao.fn_direito")
    dito = replace(um, prova=(edge.chave,), roteiro=(_mapa_aperta(botao="fn_direito"), Espera("jogo.botao", 1, "x")))
    assert mapa.montar([edge], [dito], MAPA_TUDO)[1] == 4
    assert "a resposta do aparelho é suposta" in mapa.montar([edge], [], MAPA_TUDO)[0][0]["falta"]


def test_mapa_as_pecas_saem_dos_modulos_vizinhos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "dublada.py").write_text(
        "class E:\n    gestos = frozenset({'a.faz'})\n\n\nclass O:\n    canais = frozenset({'a.ve'})\n\n\n"
        "ESTIMULOS = (E,)\nOBSERVADORES: tuple = (O,)\n", encoding="utf-8")
    (tmp_path / "outra.py").write_text("raise RuntimeError\n", encoding="utf-8")
    monkeypatch.setattr("bancada.__path__", [str(tmp_path)])
    assert mapa.pecas(tmp_path) == mapa.Pecas(frozenset({"a.faz"}), frozenset({"a.ve"}))


def test_mapa_o_proximo_da_um_esqueleto_que_preenchido_cobre(mapa_coisas: list[mapa.Coisa], tmp_path: Path) -> None:
    coisa, regra, faltam, _ = mapa.proximos(mapa_coisas, [], MAPA_TUDO)[0]
    assert coisa.chave == "botao.cross"
    vazio = tmp_path / "botao-cross.json"
    vazio.write_text(json.dumps(mapa.esqueleto(coisa, regra, faltam)), encoding="utf-8")
    assert mapa.ler_cenarios(tmp_path)[1] == [f"botao-cross.json: ainda tem {mapa.PREENCHER}"]
    vazio.write_text(vazio.read_text(encoding="utf-8").replace(mapa.PREENCHER, "cross"), encoding="utf-8")
    cheio = ler_cenario(vazio)
    assert mapa.pares_provados(coisa, regra, cheio) == faltam == mapa.pares_de(coisa)
    assert mapa.ruins_dos_cenarios(mapa_coisas, [cheio]) == []
    assert mapa.proximos(mapa_coisas, [cheio], MAPA_TUDO)[0][0].chave != "botao.cross"


def test_mapa_o_esqueleto_espera_o_servico_e_os_pads(mapa_coisas: list[mapa.Coisa]) -> None:
    coisa, regra, faltam, _ = mapa.proximos(mapa_coisas, [], MAPA_TUDO)[0]
    roteiro = mapa.esqueleto(coisa, regra, faltam)["roteiro"]
    assert [i.get("faz", i.get("canal")) for i in roteiro[:5]] == [
        "servico.sobe", "unidade.controles", "jogo.abre", "jogo.le", "controle.botao"]
    assert (roteiro[1]["igual"], roteiro[3]["minimo"]) == (2, 2)


def test_mapa_todo_esqueleto_cobre_o_que_promete(mapa_coisas: list[mapa.Coisa], tmp_path: Path) -> None:
    um = tmp_path / "um.json"
    for coisa in mapa_coisas:
        regra = mapa.regra_de(coisa)
        assert regra is not None, coisa.chave
        if regra.nivel == "humano":
            continue
        um.write_text(json.dumps(mapa.esqueleto(coisa, regra, mapa.pares_de(coisa))), encoding="utf-8")
        assert mapa.pares_provados(coisa, regra, ler_cenario(um)) == mapa.pares_de(coisa)


def test_mapa_os_passos_tem_nivel_medida_e_o_porque() -> None:
    texto = mapa.PASSOS.read_text(encoding="utf-8")
    chaves = [linha.split(",")[0] for linha in MAPA.read_text(encoding="utf-8").splitlines()[1:]]
    assert mapa.ruins_dos_passos(texto, chaves) == []
    linhas = texto.splitlines()
    assert len(linhas) == 74
    assert "passos: a numeração pulou" in mapa.ruins_dos_passos("\n".join(linhas[:5] + linhas[6:]), chaves)
    cru = "2,M0,1,mão,humano,botao.nenhum,,,"
    diz = " ".join(mapa.ruins_dos_passos("\n".join([*linhas[:2], cru]), chaves))
    assert all(x in diz for x in ("sem a medida", "sem dizer o que e por quê", "botao.nenhum, que não está"))


OLHOS_CENA = Cenario("x", (), "simulado", (), ())
OLHOS_P3 = "DualSense Wireless Controller (Hefesto P3)"
OLHOS_LUZ = jogo.do_common(cor=(1, 2, 3))


def _olhos_crc(semente, corpo):
    return corpo + struct.pack("<I", zlib.crc32(bytes([semente]) + corpo) & 0xFFFFFFFF)


OLHOS_VIAS = {"cabo": lambda c: bytes(rep.build_usb_report(c)), "radio": lambda c: bytes(rep.build_bt_report(c, seq=3)),
              "radio-do-sdl": lambda c: _olhos_crc(0xA2, (b"\x31\x02" + c).ljust(74, b"\0"))}


def _olhos_e(em, instante, tipo, dados=b""):
    return SimpleNamespace(**locals())


def _olhos_abre(olho):
    olho.comecar(OLHOS_CENA)
    return olho


def _olhos_um(olho, canal, em=None):
    ls = olho.ler(canal, em, 0.0)
    return ls[-1].valor if ls else None


@pytest.mark.parametrize("via", OLHOS_VIAS)
def test_olhos_leem_o_que_volta_ao_controle(via):
    c = bytearray(jogo.do_common(vibra=(200, 80), cor=(18, 52, 86), gatilho=("direito", jogo.bloco_do_efeito("Weapon", [2, 5, 200]))))
    c[1] |= rep.VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE | rep.VALID_FLAG1_PLAYER_INDICATOR_CONTROL_ENABLE
    c[8], c[43] = 2, sum(1 << i for i, acesa in enumerate(olhos.player_led_pattern(2)) if acesa)
    bom = OLHOS_VIAS[via](bytes(c))
    ruim = bom[:9] if via == "cabo" else bom[:-1] + b"\0"
    fila = []
    olho = _olhos_abre(olhos.OlhoDoControle(lambda desde: [e for e in fila if e.instante >= desde]))
    agora = time.monotonic()
    for em, dados in ((3, ruim), (2, bom)):
        fila.append(_olhos_e(em, agora + em, "saida", dados))
        assert (_olhos_um(olho, "luz.barra", em) is None) == (em == 3)
    assert [_olhos_um(olho, x, 2) for x in (
        "vibracao", "vibracao.fraca", "luz.barra", "luz.jogador", "luz.mudo", "gatilho", "saida.recusada")] == [
        200, 80, "#123456", 2, "piscando", "direito arma", None]
    fila += [_olhos_e(2, agora + 4, "saiu"), _olhos_e(2, agora + 5, "saida", OLHOS_VIAS[via](OLHOS_LUZ))]
    assert _olhos_um(olho, "saida.recusada", 3) and len(olho.ler("vibracao", 2, 0.0)) == 1


def test_olhos_a_luz_solta_no_radio_nao_fica_com_a_cor_de_antes():
    olho, solta = _olhos_abre(olhos.OlhoDoControle(lambda desde: [])), bytearray(rep.COMMON_LEN)
    solta[1] = rep.VALID_FLAG1_RELEASE_LEDS
    for via, fica in (("cabo", "#010203"), ("radio", "solta")):
        for c in (OLHOS_LUZ, bytes(solta)):
            olho.recebeu(1, OLHOS_VIAS[via](c), 1.0)
        assert (_olhos_um(olho, "luz.barra"), olho.controles[1].sente["luz.barra"]) == (fica, fica)
    assert olho.controles[1].sente["luz.jogador"] == 0


def test_olhos_leem_a_licenca_e_a_haptica():
    olho, sem = _olhos_abre(olhos.OlhoDoControle(lambda desde: [])), bytearray(rep.COMMON_LEN)
    sem[3] = 90
    olho.recebeu(1, bytes(rep.build_usb_report(sem)), 1.0)
    assert (_olhos_um(olho, "vibracao"), _olhos_um(olho, "vibracao.sem_licenca")) == (None, 90)
    agora = time.monotonic()
    motor = [jogo.do_common(vibra=x) for x in ((9, 7), (0, 0))]
    for ha, dados, parada in ((9, motor[0], 0), (6, OLHOS_LUZ, 6), (3, OLHOS_LUZ, 6), (2, motor[1], 6)):
        olho.recebeu(1, bytes(rep.build_usb_report(dados)), agora - ha)
        assert parada <= (_olhos_um(olho, "vibracao.parada") or 0) <= parada + 1
    assert [x.valor for x in olho.ler("vibracao", 1, 0.0)] == [9, 0, 0]
    corpo = bytes([0x36, 0x10, 0x80 | olhos.BLOCO_HAPTICA, 64]) + bytes([40, 246]) * 32
    olho.recebeu(1, _olhos_crc(0xA2, corpo.ljust(394, b"\0")), 2.0)
    assert [_olhos_um(olho, f"haptica{x}") for x in ("", ".esquerda", ".direita")] == [40, 40, 10]


def test_olhos_acusam_troca_preso_dobro_e_atraso():
    olho = _olhos_abre(olhos.OlhoDoJogo())

    def diz(tipo, t, jogador, no):
        olho.do_jogo(locals() | {"nome": "cross"})

    diz("botao", 10.012, 2, "b")
    assert not julgar(Espera("jogo.botao", 1, igual="cross"), olho.ler("jogo.botao", 1, 0.0)).passou
    assert [_olhos_um(olho, x) for x in ("jogo.jogador", "jogo.preso", "jogo.dobro")] == [2, 1, None]
    assert olho.ler("jogo.atraso", None, 10.0)[0].valor == 12.0
    diz("solto", 10.5, 2, "b")
    diz("botao", 11.0, 1, "a")
    diz("botao", 11.004, 3, "c")
    assert (_olhos_um(olho, "jogo.preso", 2), _olhos_um(olho, "jogo.dobro", 3)) == (0, "cross")


def _olhos_entrada(via="cabo", *, botoes=8, lx=128, giro=0, z=8192, efeito=0, dedo=0x80, bateria=0):
    c = bytearray(63)
    c[:4], c[7], c[32], c[36], c[47], c[52] = bytes([lx, 128, 128, 128]), botoes, dedo, 0x80, efeito, bateria
    struct.pack_into("<6h", c, 15, giro, 0, 0, 0, 0, z)
    return b"\x01" + bytes(c) if via == "cabo" else _olhos_crc(0xA1, b"\x31\x01" + bytes(c) + bytes(9))


@pytest.mark.parametrize("via", ["cabo", "radio"])
def test_olhos_o_jogo_le_o_pad_pelo_hidraw(via):
    ditas = []
    leitor = jogo.LeitorHidraw(lambda tipo, jogador, nome="", valor=None, **_: ditas.append((jogador, tipo, nome or valor)))
    le, vem = os.pipe()
    leitor._no_do_fd[le] = "a"
    jogo.obedecer(leitor, {"faz": "vibra", "em": 3})
    leitor.abrir_pad("a", OLHOS_P3)
    for como in ({"botoes": 0x28, "lx": 255, "giro": 16384, "dedo": 1, "bateria": 7}, {}):
        os.write(vem, _olhos_entrada(via, **como))
        leitor.ler(le)
    os.close(vem)
    leitor.ler(le)
    dados = struct.pack("<B11h", 5, *(0,) * 3, *(8000, -8000) * 3, 500, 500)
    assert [jogo.giro_da_calibracao(x)[0] for x in (dados, b"")] == [0.0625, 2000 / 32767]
    assert ditas.pop(0)[:2] == (3, "recusa") and ditas == [(3, *x) for x in (
        ("controle", "dualsense"), ("botao", "cross"), ("eixo", "lx"), ("giro", 1000.0), ("toque", 1), ("bateria", 75),
        ("solto", "cross"), ("eixo", "lx"), ("giro", 0.0), ("toque", 0), ("bateria", 5), ("controle", "saiu"))]


def test_olhos_o_jogo_numera_pelo_lugar_do_pad():
    ditas = []
    leitor = jogo.LeitorEvdev(lambda tipo, nome="", **_: ditas.append((tipo, nome)) if tipo == "botao" else None)
    fisico = leitor.abrir_pad("a", "DualSense Wireless Controller")
    nosso = leitor.abrir_pad("b", OLHOS_P3.replace("P3", "P1"))
    assert (nosso.jogador, fisico.jogador) == (1, 2)
    for pad, marca in ((nosso, jogo.SONY), (fisico, jogo.MICROSOFT)):
        leitor._do_pad(SimpleNamespace(path=pad.no, info=SimpleNamespace(vendor=marca)), pad, SimpleNamespace(type=1, code=0x133, value=1), 1.0)
    assert ditas == [("botao", "triangle"), ("botao", "square")]


def test_olhos_o_posto_na_lista_do_jogo_nao_e_o_numero_do_nome(monkeypatch):
    olho = _olhos_abre(olhos.OlhoDoJogo())
    leitor = jogo.LeitorEvdev(lambda tipo, **resto: olho.do_jogo({"tipo": tipo, "t": 1.0, **resto}))
    nomes = {"event10": OLHOS_P3.replace("P3", "P1"), "event2": OLHOS_P3.replace("P3", "P2"), "event3": "Controle de fora"}
    monkeypatch.setattr(jogo, "nome_do_no", lambda no: nomes[no])
    monkeypatch.setattr(jogo.fcntl, "ioctl", lambda *_: 0)
    monkeypatch.setattr(leitor, "_evdev", SimpleNamespace(list_devices=lambda: list(nomes), InputDevice=lambda no: SimpleNamespace(
        path=no, name=nomes[no], fd=int(no[5:]), capabilities=lambda **_: {1: [0x130], 3: [0]})))
    monkeypatch.setattr(leitor, "_ja_apertado", lambda *_: None)
    monkeypatch.setattr(leitor, "fds", list)
    monkeypatch.setattr(leitor, "fechar", lambda: None)
    monkeypatch.setattr(jogo.Path, "write_text", lambda *_, **__: 0)
    le, escreve = os.pipe()
    os.close(escreve)
    assert jogo.jogar(leitor, le) == 0
    os.close(le)
    assert [(x.em, x.valor) for x in olho.ler("jogo.ordem", None, 0.0)] == [(1, 2), (2, 1), (3, None)]
    assert [x.valor for x in olho.ler("jogo.ordem", 2, 0.0)] == [1]
    olho.do_jogo({"tipo": "morreu", "t": 2.0, "valor": 0})
    assert not olho.ler("jogo.ordem", None, 0.0)


def test_olhos_o_jogo_diz_de_novo_o_pad_trocado_no_mesmo_numero(monkeypatch):
    ditas, (le, escreve), voltas = [], os.pipe(), iter((True, False, True))
    leitor = jogo.Leitor(lambda tipo, *_, **resto: ditas.append(resto["valor"]) if tipo == "le" else None)
    leitor.fds, leitor.bater, leitor.fechar = list, lambda: None, lambda: None

    def revistar():
        if (trocou := next(voltas, None)) is None:
            monkeypatch.setattr(jogo, "REVISTA_S", 60.0)
            os.close(escreve)
        for no in ("a", "b") if trocou else ():
            leitor.pads.pop(no, None)
            leitor.abrir_pad(no, OLHOS_P3)

    leitor.revistar = revistar
    monkeypatch.setattr(jogo, "REVISTA_S", 0.0)
    monkeypatch.setattr(jogo.Path, "write_text", lambda *_, **__: 0)
    assert jogo.jogar(leitor, le) == 0
    os.close(le)
    assert ditas == [2, 2]


OLHOS_NETO = """
import sys
print('{"tipo": "le", "t": 1, "valor": 2}', flush=True)
for linha in sys.stdin: sys.exit(3 if "fecha_mal" in linha else 0)
"""


@pytest.mark.parametrize(("fim", "codigo"), [("jogo.some", -9), ("jogo.fecha", 0), ("jogo.fecha_mal", 3)])
def test_olhos_o_jogo_acaba(fim, codigo):
    olho = _olhos_abre(olhos.OlhoDoJogo())
    peca = jogo.JogoDeMentira((sys.executable, "-c", OLHOS_NETO), olho.do_jogo)
    peca.montar(OLHOS_CENA)
    peca.fazer(Passo("jogo.abre"))
    assert _olhos_um(olho, "jogo.le") == 2
    peca.fazer(Passo(fim))
    peca.desmontar()
    assert (_olhos_um(olho, "jogo.morreu"), jogo.APPID) == (codigo, "9912345")


def test_olhos_leem_o_estado_do_servico(monkeypatch):
    resta = [{"rumble_ff": {"per_vpad": [{"player": 2, "motion_streaming": True}]},
              "gamepad_emulation": {"enabled": True, "flavor": "xbox", "caminho": "xbox"}, "controllers": [
        {"connected": True, "player": 1, "transport": "usb", "uniq": "aabbcc000001"},
        {"connected": False, "player": 3, "transport": "bt", "uniq": "aabbcc000003"}]}]
    monkeypatch.setattr(olhos, "lugares_da_mesa", lambda: {"aabbcc000001": 1, "aabbcc000003": 3})
    monkeypatch.setattr(olhos, "INTERVALO_DO_SERVICO_S", 0.01)
    monkeypatch.setattr(olhos, "perguntar_ao_servico", lambda onde, entradas, saude: (
        resta.pop() if resta and not (entradas or saude) else json.loads("calado")))
    olho = _olhos_abre(olhos.OlhoDoIpc("x"))
    fim = time.monotonic() + 5.0
    while _olhos_um(olho, "ipc.estado") != "calado" and time.monotonic() < fim:
        time.sleep(0.01)
    olho.parar()
    assert [x.valor for x in olho.ler("ipc.estado", None, 0.0)][:2] == ["vivo", "calado"]
    assert [_olhos_um(olho, f"ipc.{x}", n) for x, n in (("controles", None), ("modo", None), ("transporte", 1), ("transporte", 3), ("movimento", 2))] == [
        1, "xbox", "cabo", None, True]


def test_olhos_o_jogador_do_estado_e_do_aparelho_e_nao_do_numero(monkeypatch):
    mesa = SimpleNamespace(controles={n: SimpleNamespace(endereco=ct.endereco_do_lugar(n)) for n in (1, 2)})
    monkeypatch.setattr(ct, "na_mesa", lambda: mesa)

    def lidas(*numeros):
        liga = [{"connected": True, "player": n, "transport": "usb", "battery_pct": 10 * n, "uniq": ct.endereco_do_lugar(lugar).replace(":", "")}
                for lugar, n in enumerate(numeros, 1)]
        return [Leitura(*x, 0.0) for x in olhos.do_estado({"controllers": liga}, olhos.lugares_da_mesa())]

    def julga(lidos):
        return julgar(Espera("ipc.jogador", 2, 2), [x for x in lidos if (x.canal, x.em) == ("ipc.jogador", 2)]).estado

    assert (julga(lidas(1, 2)), julga(lidas(2, 1))) == (PASSOU, REPROVOU)
    assert [(x.em, x.valor) for x in lidas(2, 1) if x.canal == "ipc.bateria"] == [(1, 20), (2, 10)]
    assert [x.valor for x in lidas(1, 2, 3) if x.canal == "ipc.sem_lugar"] == [f"{ct.endereco_do_lugar(3).replace(':', '')} é o jogador 3"]


def test_olhos_fora_da_vm_nada_abrem(monkeypatch):
    monkeypatch.setattr(olhos, "na_maquina_virtual", lambda: False)
    monkeypatch.setattr(jogo, "abrir_leitor", lambda jeito: pytest.fail("abriu"))
    monkeypatch.setattr(sys, "argv", ["jogo.py"])
    with pytest.raises(RuntimeError):
        _olhos_abre(olhos.OlhoDoIpc())
    assert jogo.main() == 97


def _olhos_pousar(via="cabo", treme=(0, 0), arma=99.0, hz=250.0, mexe=False, buraco=99.0):
    olho = pousado.OlhoPousado()
    olho.pousadas[1] = pousado.Pousada(pousado.comum.CABO if via == "cabo" else pousado.comum.RADIO)
    for i in range(int(8 * hz)):
        t = i / hz
        ruido = (900 if treme[0] <= t < treme[1] or (mexe and 1.0 < t < 1.3) else 8) * (1 if i % 2 else -1)
        if not buraco <= t < buraco + 0.2:
            olho.recebeu(1, _olhos_entrada(via, z=8192 + ruido, efeito=0x02 if t >= arma else 0), 100.0 + t)
    return olho


@pytest.mark.parametrize("via", ["cabo", "radio"])
def test_olhos_o_pousado_julga_o_que_mede(via):
    sim, nao, vazio, cabo = pousado.APROVADO, pousado.REPROVADO, pousado.NAO_MEDIDO, via == "cabo"
    for mede, veredito, como in (
            ("vibracao", sim, {"treme": (3, 5)}), ("vibracao", nao, {}), ("vibracao", nao, {"treme": (3, 9)}),
            ("vibracao", vazio, {"treme": (3, 5), "mexe": True}), ("gatilho", sim, {"arma": 3}), ("gatilho", nao, {}),
            ("gatilho", vazio, {"arma": 0}), ("taxa", sim, {}), ("taxa", nao, {"hz": 200 if cabo else 30}),
            ("taxa", nao if cabo else sim, {"buraco": 4})):
        assert pousado.MEDIDAS[mede][0](_olhos_pousar(via, **como), 1)[0] == veredito, (mede, como)


def test_olhos_o_pousado_so_abre_para_ler():
    def abre(_, *, escrita):
        raise OSError(str(escrita))

    olho = pousado.OlhoPousado()
    olho.abrir([SimpleNamespace(caminho_hidraw="", hidraw="", transporte=pousado.comum.CABO, mac="aa:bb:cc:00:00:01", e_vpad=False)], abre)
    olho.parar()
    assert olho.erros == {1: "False"}
    for em in (None, 1, 2):
        with pytest.raises(RuntimeError):
            olho.ler("entrada.taxa", em, 0.0)


PEDIDOS_XBOX = (Passo("servico.modo", None, {"modo": "xbox"}), Espera("ipc.modo", None, "xbox"))


@pytest.fixture
def pedidos_casa() -> Any:
    return pytest.importorskip("bancada.casa", reason="a peça casa chega na costura da bancada")


@pytest.fixture
def pedidos_respostas() -> pedidos.OlhosDosPedidos:
    olhos = pedidos.OlhosDosPedidos()
    olhos.comecar(Cenario("um", (), "kernel", (), ()))
    return olhos


def _pedidos_provam(chave: str, *roteiro: Passo | Espera) -> set[tuple[str, str]]:
    coisa = mapa.Coisa(chave, chave.split(".")[0], "x.py")
    regra = mapa.regra_de(coisa)
    assert regra is not None
    return mapa.pares_provados(coisa, regra, Cenario("um", (chave,), "kernel", (Aparelho(1),), roteiro))


def test_pedidos_o_modo_se_prova_trocando_e_a_janela_pela_varredura_inteira() -> None:
    assert _pedidos_provam("modo.xbox", *PEDIDOS_XBOX) == {("", "")}
    assert _pedidos_provam("modo.xbox", *PEDIDOS_XBOX, Passo("servico.modo", None, {"modo": "nintendo"})) == {("", "")}
    fica = (Passo("servico.modo", None, {"modo": "dualsense"}), Espera("ipc.modo", None, "dualsense"))
    assert _pedidos_provam("modo.dualsense", *fica) == _pedidos_provam("modo.nintendo", *PEDIDOS_XBOX) == set()
    rato = (Passo("servico.modo", None, {"modo": "mouse_teclado"}), Espera("ipc.modo", None, "mouse_teclado"))
    assert _pedidos_provam("modo.navegacao", *rato) == {("", "")}
    fim = Espera("tela.reprova", None, "nada a reprovar")
    assert _pedidos_provam("tela.05-vibracao.parar", Passo("tela.tudo"), fim) == {("", "")}
    assert _pedidos_provam("tela.05-vibracao.parar", fim, Passo("tela.tudo")) == set()
    assert _pedidos_provam("tela.05-vibracao.parar", Passo("tela.tudo"), Espera("tela.pecas", None, None, 1)) == set()


def test_pedidos_a_resposta_suposta_do_aparelho_nao_cobre(monkeypatch: pytest.MonkeyPatch) -> None:
    coisa = mapa.Coisa("modo.xbox", "modo", "x.py")
    regra = mapa.regra_de(coisa)
    assert regra is not None
    um = Cenario("um", (coisa.chave,), "kernel", (Aparelho(1),), PEDIDOS_XBOX)
    for origem, sobra in ((regra.origem, 0), (mapa.SUPOSTA, 1)):
        monkeypatch.setattr(mapa, "regra_de", lambda _, origem=origem: replace(regra, origem=origem))
        assert mapa.montar([coisa], [um], mapa.Pecas(frozenset(), frozenset()))[1] == sobra


def test_pedidos_a_recusa_o_silencio_e_o_campo_que_falta_nao_viram_resposta() -> None:
    corpo = {"result": {"controles": [{"transporte": "usb"}, {"transporte": "bt"}]}}
    assert pedidos.da_resposta(corpo, "") == "respondeu"
    assert pedidos.da_resposta(corpo, "controles.1.transporte") == "bt"
    assert pedidos.da_resposta(corpo, "controles.2.transporte") == "não achou"
    assert pedidos.da_resposta({"error": {"code": -32010, "message": "x"}}, "") == "recusou -32010"
    assert pedidos.da_resposta({}, "") == "não respondeu"
    assert (pedidos.do_texto(3, "erro", ""), pedidos.do_texto(0, "a\nP2: BT", r"P2: (\w+)")) == ("saiu 3", "BT")
    assert pedidos.do_texto(0, "a", "b") == "não achou"


def test_pedidos_o_modo_segue_o_plano_da_tela_e_para_na_recusa(monkeypatch: pytest.MonkeyPatch) -> None:
    feitos: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(pedidos, "pedir_ao_servico", lambda m, p: feitos.append((m, p)) or {"result": {}})
    for modo in ("xbox", "mouse_teclado"):
        pedidos.Pedidos().fazer(Passo("servico.modo", None, {"modo": modo}))
    assert [m for m, _ in feitos] == ["gamepad.emulation.set", "gamepad.emulation.set", "desktop.arranjo.apply"]
    assert (feitos[0][1]["caminho"], feitos[0][1]["enabled"], feitos[1][1]["enabled"]) == ("xbox", True, False)
    with pytest.raises(NotImplementedError, match="Steam"):
        pedidos.plano_do_modo("steam")
    monkeypatch.setattr(pedidos, "pedir_ao_servico", lambda m, p: {"error": {"code": -1, "message": "não"}})
    with pytest.raises(RuntimeError, match="parou em gamepad"):
        pedidos.Pedidos().fazer(Passo("servico.modo", None, {"modo": "xbox"}))


def test_pedidos_a_resposta_e_do_controle_pedido_e_so_vale_depois_do_passo(
        monkeypatch: pytest.MonkeyPatch, pedidos_respostas: Any) -> None:
    lugares = SimpleNamespace(endereco_na_mesa=lambda n: f"aa:bb:cc:00:00:0{n}")
    monkeypatch.setitem(sys.modules, "bancada.controle", lugares)
    monkeypatch.setattr(pedidos, "pedir_ao_servico", lambda m, p: {"result": p})
    pedidos.Pedidos().fazer(Passo("ipc.pede", 2, {"metodo": "led.set", "params": {"rgb": [1, 2, 3]}, "le": "uniq"}))
    lido = pedidos_respostas.ler("ipc.resposta", 2, 0.0)
    assert [x.valor for x in lido] == ["aa:bb:cc:00:00:02"]
    assert pedidos_respostas.ler("ipc.resposta", 1, 0.0) == pedidos_respostas.ler("porta.resposta", 2, 0.0) == []
    assert pedidos_respostas.ler("ipc.resposta", 2, lido[0].instante + 0.001) == []
    pedidos_respostas.comecar(Cenario("dois", (), "kernel", (), ()))
    assert pedidos_respostas.ler("ipc.resposta", 2, 0.0) == []


def test_pedidos_a_linha_de_comando_guarda_a_saida_e_o_codigo(
        monkeypatch: pytest.MonkeyPatch, pedidos_casa: Any, pedidos_respostas: Any) -> None:
    ditos: list[tuple[str, ...]] = []
    prazos: list[float] = []
    monkeypatch.setattr(pedidos_casa, "da_pessoa", lambda *c, prazo_s, **_: (ditos.append(c), prazos.append(prazo_s))[2:] or "alvo\nsaiu 2\n")
    pedidos.Pedidos().fazer(Passo("cli.roda", None, {"comando": "controller.list", "mais": [1]}))
    assert ditos[0][-4:] == ("hefesto-dualsense4unix", "controller", "list", "1")
    pedidos.Pedidos().fazer(Passo("cli.roda", None, {"comando": "doctor", "corta_s": 6}, 400))
    assert ditos[1][-4:] == ("--preserve-status", "6", "hefesto-dualsense4unix", "doctor")
    assert prazos == [pedidos.PRAZO_DA_LINHA_S, 400]
    assert [x.valor for x in pedidos_respostas.ler("cli.saida", None, 0.0)] == ["saiu 2"] * 2


def _pedidos_porta_de_mentira(caminho: Path, ouvido: list[dict[str, Any]]) -> socket.socket:
    ouvinte = socket.socket(socket.AF_UNIX)
    ouvinte.bind(str(caminho))
    ouvinte.listen(1)

    def servir() -> None:
        con, _ = ouvinte.accept()
        with con, con.makefile("rwb") as linhas:
            for linha in linhas:
                ouvido.append(json.loads(linha))
                aviso = {"jsonrpc": "2.0", "method": "evento", "params": {}}
                resposta = {"jsonrpc": "2.0", "id": ouvido[-1]["id"], "result": {"fez": ouvido[-1]["method"]}}
                linhas.write(f"{json.dumps(aviso)}\n{json.dumps(resposta)}\n".encode())
                linhas.flush()

    threading.Thread(target=servir, daemon=True).start()
    return ouvinte


def test_pedidos_o_rele_fala_com_a_porta_e_o_manifesto_e_aceito(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pedidos_casa: Any) -> None:
    from hefesto_dualsense4unix.mods.manifesto import permissao_valida

    assert max(18, *map(teto_da_linha_de_comando, ("mic.canal.set", "rumble.set"))) < pedidos.PRAZO_DO_PEDIDO_S
    monkeypatch.setattr(pedidos, "PRAZO_DO_PEDIDO_S", 5.0)
    assert all(permissao_valida(p) for p in pedidos.permissoes_do_produto())
    ouvido: list[dict[str, Any]] = []
    ouvinte = _pedidos_porta_de_mentira(tmp_path / "s", ouvido)
    (tmp_path / "mod.py").write_text(pedidos.MOD, encoding="utf-8")
    filho = subprocess.Popen([sys.executable, str(tmp_path / "mod.py")], env={
        **os.environ, "HEFESTO_MOD_SOCKET": str(tmp_path / "s"), "HEFESTO_MOD_FICHA": "f", "HEFESTO_MOD_DADOS": str(tmp_path)})
    try:
        rele = pedidos.Rele(tmp_path)
        pedidos_casa.esperar(rele._ola().is_file, 10, "a abertura")
        rele.ligado = True
        assert rele.pedir("mod.ola", {})["result"] == {"fez": "mod.ola"}
        assert rele.pedir("luz.set", {"uniq": "x"})["result"] == {"fez": "luz.set"}
        assert rele.pedir("leds.set", {})["result"] == {"fez": "leds.set"}
    finally:
        filho.kill()
        filho.wait()
        ouvinte.close()
    assert [(p["method"], p["params"]) for p in ouvido] == [
        ("mod.ola", {"ficha": "f"}), ("luz.set", {"uniq": "x"}), ("leds.set", {})]
    monkeypatch.setattr(pedidos, "PRAZO_DO_PEDIDO_S", 0.1)
    assert rele.pedir("luz.set", {}) == {}
    with pytest.raises(NotImplementedError, match="descritor"):
        rele.pedir("aparelho.abrir", {})


def test_pedidos_so_mexe_no_sistema_dentro_da_maquina_virtual(pedidos_casa: Any) -> None:
    um = Cenario("um", (), "kernel", (), PEDIDOS_XBOX)
    with pytest.raises(RuntimeError, match="máquina virtual"):
        pedidos.Pedidos().montar(um)
    pedidos.Pedidos().montar(Cenario("um", (), "kernel", (), ()))


def test_tela_o_perfil_se_le():
    assert tela.o_perfil_em_linhas({"a.json": {"leds": {"cor": [1, 2]}, "x": {}}}, "") == ["a.json.leds.cor=[1, 2]", "a.json.x={}"]
    pedido = tela.o_que_medir({"paginas": "03-gat"})
    assert (pedido["paginas"], pedido["perigosos"]) == (["03-gatilhos.html"], False)
    assert len(tela.o_que_medir({})["paginas"]) >= 12


def test_tela_a_foto_que_sumiu_reprova(tmp_path, capsys):
    for nome, fotos in (("a", {"01": "x.png"}), ("b", {})):
        (tmp_path / nome).write_text(json.dumps({"fotos": fotos}), encoding="utf-8")
    assert tela.main(["comparar", str(tmp_path / "a"), str(tmp_path / "b")]) == 1
    assert json.loads(capsys.readouterr().out)["so_antes"] == ["01"]


def test_tela_o_relato_reprova():
    peca = {"pagina": "a.html", "caminho": ["Perfis"], "texto": "Jogo", "disparou": ["g"], "classe": tela.RESPONDEU}
    limpo = {"reprovam": [], "quebras": [], "violacoes": {}, "prova": ["aba.a", "tela.a.g", "bandeja.perfis", "x.y"],
             "lista": [peca, {**peca, "pagina": "bandeja"}]}
    surdo = {**limpo, "lista": [{**x, "classe": tela.NAO_MEDIDO} for x in limpo["lista"]]}
    assert [tela.o_que_reprova(r) for r in ({}, limpo, {**limpo, "violacoes": {"a": ["b"]}})] == [[], [tela.NADA_A_REPROVAR], ["a: b"]]
    assert [f.split()[3] for f in tela.o_que_reprova(surdo)] == limpo["prova"][:3]


def test_tela_o_gesto_seguinte_apaga_a_resposta_velha():
    servida = object.__new__(tela.Servida)
    servida.ultima, servida.relato = tela.Peca("a", "b", "", "", ""), {"contas": {}}
    with pytest.raises(KeyError):
        next(servida.atender({"faz": "tela.aba"}))
    assert (servida.ultima, servida.relato) == (None, {})


@pytest.mark.parametrize(("tapada", "volta", "dito"), [(0, "salvar", ""), (1, "salvar", ""), (2, "salvar", "não se clicou"), (0, "outro", "não voltou")])
def test_tela_o_salvar_so_conta_quando_se_clica_e_volta(monkeypatch, tapada, volta, dito):
    monkeypatch.setattr(tela, "PRAZO_DO_SALVAR_S", 1)
    tampas, casa = [None] * tapada, SimpleNamespace(os_perfis=dict, desfechos=[], no_ar=set(), abrir=lambda _: iter(()))
    corrida, resposta = tela.CasaDoPiloto.salvar_sem_escolher(casa, "a.html"), None
    with pytest.raises(StopIteration) as fim:
        while True:
            que, pedido = corrida.send(resposta)
            resposta = None
            if que == "espera":
                continue
            if pedido.startswith("window.__bancada.inventario"):
                resposta = [{"id": "s", "gesto": "salvar", "desligada": False}]
            elif pedido.startswith("window.__bancada.descobrir"):
                resposta = True
            elif pedido.startswith("window.__bancada.agir"):
                resposta = {"fez": not tampas, "porque": "coberta por x"}
                if tampas:
                    tampas.pop()
                else:
                    casa.desfechos.append((volta, "aplicado", ""))
    assert [dito in m for m in fim.value.value] == [True] * bool(dito)


def test_tela_a_escolha_que_so_fica_na_pagina_nao_responde(tmp_path):
    html = """<select id=fiel data-gesto=x onchange="v=value;setTimeout(()=>this.value=v,60)"><option>um<option>dois</select>
<select id=surda data-gesto=x><option>um<option>dois</select>"""

    def volta(casa):
        ditos, classes = [], {}
        casa.fatos = lambda: tela.Fatos(pagina="x", desfechos=(("x", "aplicou", ""),) * (ditos.append(1) or len(ditos)))
        mao = tela.Explorador(casa, teto_ms=300, quieto_ms=30, olhar_ms=30, dizer=len)
        yield from casa.abrir("x")
        for crua in (yield from mao._inventario()):
            peca = tela.Peca("x", crua["id"], crua["tipo"], crua["gesto"], "")
            yield from mao.agir(peca, crua)
            classes[crua["id"].split("|")[-1].split("#")[0]] = (peca.classe, peca.onde)
        return classes

    assert _tela_pagina(tmp_path, html, volta)[0] == {"fiel": (tela.RESPONDEU, [tela.VOLTOU_DO_DONO]), "surda": (tela.SO_DISSE, [])}


SOM_NA_VM = Cenario("x", (), "kernel", (Aparelho(1), Aparelho(2, "radio")), (Passo("som.toca"),))


def _som_pcm(sinal: str, **v: Any) -> np.ndarray:
    return som.em_16_bits(som.sinal(sinal, **v))


@pytest.fixture
def som_mesa(monkeypatch: pytest.MonkeyPatch) -> som.Mesa:
    nova = som.Mesa()
    monkeypatch.setattr(som, "MESA", nova)
    monkeypatch.setattr(som.time, "sleep", lambda _s: None)
    return nova


def _som_fita(x: np.ndarray, canais: int) -> som.Fita:
    fita, cheio = som.Fita(canais), np.zeros((len(x), canais), "<i2")
    cheio[:, :x.shape[1]] = x
    fita.anotar(cheio.tobytes(), 100.0 + len(x) / som.TAXA)
    return fita


def _som_placa(x: np.ndarray) -> Any:
    return SimpleNamespace(tocou=_som_fita(x, 4).trecho, porta=0)


def _som_toque(em: int, sinal: str, tocando: bool = False, **v: Any) -> tuple[Any, ...]:
    return (em, {"sinal": sinal, **v}, som.sinal(sinal, **v),
            SimpleNamespace(comeco=100.0, acabou=float("inf") if tocando else 0.0,
                      tocando=lambda: tocando))


def _som_le(canal: str, em: int | None = 1) -> list[Any]:
    (ouve := som.Ouve()).comecar(SOM_NA_VM)
    return [x.valor for x in ouve.ler(canal, em, 0.0)]


@pytest.mark.parametrize("nome", ["tom", "varredura", "musica", "voz", "estereo", "surround", "quatro"])
def test_som_inteiro_mede_limpo_e_cada_estrago_aparece(nome: str) -> None:
    x = _som_pcm(nome)
    b = som.medir(x, referencia=x)
    assert b["fundo"] == b["estalo"] == b["corte_ms"] == som.estalos(x[1000:]) == 0
    y = x // 2
    y[[20000, 40000, 60000]] += 3500
    assert som.estalos(y) == 3
    assert som.fundo_de_escala(np.clip(x.astype(int) * 30, -32767, 32767).astype("<i2")) > 1000


def test_som_curto_nao_diz_que_nao_houve_estalo(monkeypatch: pytest.MonkeyPatch) -> None:
    longo = np.tile(som.tom(s=1.0)[:, None], 2)
    longo[24000] = 1.0
    curto = longo[22080:25920].copy()
    curto[1000:1200] = 0
    mudo = np.zeros_like(longo)
    um_lado = np.c_[som.tom(s=1.0), mudo[:, 1]]
    um_lado[24000:24010, 1] = 0.01
    assert [som.medir(x).get("estalo") for x in (longo, curto, mudo, mudo[:100], um_lado)] == [1, None, 0, None, None]
    assert som.estalos(np.c_[longo[:, 0], um_lado[:, 1]]) == 1
    monkeypatch.setattr(som, "MESA", SimpleNamespace(toques=[_som_toque(1, "tom")], saida=lambda *_: (0.0, curto, mudo)))
    with pytest.raises(ValueError, match="som de menos de 85 ms"):
        _som_le("som.estalo")


def test_som_que_corta_e_frequencia_que_falta_aparecem() -> None:
    tom = _som_pcm("tom")
    x = tom.copy()
    x[30000:30480] = 0
    assert 8 <= som.cortes_ms(x, referencia=tom) <= 10
    assert [som.cortes_ms(tom[n:], referencia=tom) // 30 for n in (480, 1776, 24000)] == [0, 1, 16]
    todo = som.varredura()
    f = np.fft.rfft(todo)
    f[np.fft.rfftfreq(len(todo), 1 / som.TAXA) > 5000] = 0
    assert min(som.bandas_que_faltam(todo, np.fft.irfft(f, len(todo)))) > 5000


def test_som_se_segue_com_o_relogio_do_radio_diferente() -> None:
    voz = som.voz()
    chegou = np.r_[np.zeros(4800), som.reamostrar(voz, 48000, 48010) * 0.5]
    atraso, ganho, parecido = som.seguir(voz, chegou)
    assert atraso == pytest.approx(4800, abs=48)
    assert ganho == pytest.approx(0.5, abs=0.05)
    assert parecido > 0.9


def _som_escritos(x: np.ndarray, h: bytes) -> list[tuple[float, bytes]]:
    pcm, combinado = som.em_16_bits(x), _som_bt.RelatorioCombinado()
    with _som_bt.CodificadorOpus() as codec:
        return [(100.0 + i / 45000, combinado.relatorio_do_quadro(
            quadro_de_som=codec.codificar(pcm[i:i+480].tobytes()), haptico=h))
            for i in range(0, len(pcm) - 479, 480)]


def test_som_do_radio_sai_dos_relatorios_do_produto(som_mesa: Any, monkeypatch: Any) -> None:
    escritos = _som_escritos(som.sinal("estereo"), bytes((64, 0)) * 32)
    lido = som.SomDoRadio(escritos)
    assert (lido.crc_errado, lido.perdidos, lido.quadros) == (0, 0, 200)
    assert som.tons_por_canal(lido.som, som.TONS["estereo"], som.TAXA) == [440.0, 880.0]
    assert lido.haptica[:, 0].min() > 0.4
    assert not lido.haptica[:, 1].any()
    assert som.SomDoRadio(escritos[:50] + escritos[52:]).perdidos == 2
    assert som.SomDoRadio([(t, c[:-1] + bytes((c[-1] ^ 1,))) for t, c in escritos[:4]]).crc_errado == 4
    som_mesa.toques = [_som_toque(2, "varredura", s=2.0)]
    no_ar = som.reamostrar(som.sinal("varredura", s=2.0), 48000, 45000)
    monkeypatch.setattr(som_mesa, "placa", lambda _lugar: None)
    monkeypatch.setattr(som_mesa, "escritos", lambda *_a: _som_escritos(no_ar, bytes(64)))
    assert _som_le("som.semelhanca", 2)[0] > 0.97
    assert _som_le("som.falta_hz", 2) == [0]
    assert _som_le("som.nivel", 2)[0] == pytest.approx(-6, abs=0.5)
    voz = som.relatorio_do_microfone(b"\x7f" * 60, 17)
    assert (len(voz), voz[1]) == (78, 0x12)
    assert frame_opus_do_report(voz) == (b"\x7f" * 60).ljust(71, b"\0")


@pytest.mark.parametrize(("nome", "dono"), [
    ("alsa_output.usb-Sony_DualSense_Wireless_Controller-00.x", "controle"), ("hefesto_som_APARELHO", "controle"),
    ("alsa_output.pci-0000_00_1f.3.analog-stereo", "computador"), ("auto_null", "nenhum"),
    ("alsa_output.usb-Bancada_Outra_Saida_do_Computador-00.x", "outra")])
def test_som_diz_de_quem_e_a_saida_e_a_fonte_padrao(nome: str, dono: str, monkeypatch: Any) -> None:
    monkeypatch.setattr(som, "pactl", lambda *_a: nome + "\n")
    assert _som_le("som.saida_padrao", None) == _som_le("som.fonte_padrao", None) == [dono]


def test_som_so_se_le_quando_acaba_e_o_silencio_e_leitura(som_mesa: som.Mesa) -> None:
    assert isinstance(som.ESTIMULOS[0](), Estimulo) and isinstance(som.OBSERVADORES[0](), Observador)
    for sinal, nivel in (("tom", -6.0), ("silencio", -120.0)):
        som_mesa.placas[1] = _som_placa(_som_pcm(sinal))
        for tocando, lido in ((True, []), (False, [nivel])):
            som_mesa.toques = [_som_toque(1, sinal, tocando=tocando)]
            assert _som_le("som.nivel") == lido


def test_som_trocado_de_canal_e_som_do_vizinho_aparecem(som_mesa: som.Mesa) -> None:
    som_mesa.toques = [_som_toque(1, "quatro")]
    for ordem, tons in (([0, 1], [440.0, 880.0]), ([1, 0], [880.0, 440.0])):
        som_mesa.placas[1] = _som_placa(_som_pcm("quatro")[:, [*ordem, 2, 3]])
        assert _som_le("som.canais") == [[*tons, 160.0, 240.0]]
    assert _som_le("haptica.nivel")[0] > -7
    som_mesa.toques = [_som_toque(1, "tom", hz=500.0), _som_toque(2, "tom", hz=700.0)]
    meu, vizinho = _som_pcm("tom", hz=500.0), _som_pcm("tom", hz=700.0)
    som_mesa.placas = {1: _som_placa(meu), 2: _som_placa(vizinho)}
    assert _som_le("som.vazamento_db")[0] < -90
    som_mesa.placas[1] = _som_placa(meu + vizinho // 100)
    assert -48 < _som_le("som.vazamento_db")[0] < -44


def test_som_da_voz_diz_a_fonte_e_o_que_vazou(som_mesa: Any, monkeypatch: Any) -> None:
    monkeypatch.setattr(som_mesa, "donos", lambda _tipo: {"pc": 0, "um": 1})
    monkeypatch.setattr(som_mesa, "no", lambda *_a: "um")
    monkeypatch.setattr(som.time, "monotonic", lambda: 200.0)
    mudo = np.zeros_like(voz := som.sinal("voz"))

    def _fala(x: np.ndarray, pc: np.ndarray, um: np.ndarray) -> None:
        som_mesa.fala = (1, x, 100.0, [SimpleNamespace(fonte=n, fita=_som_fita(som.em_16_bits(y), 2))
                                       for n, y in (("pc", pc), ("um", um))], "canal")

    _fala(voz, mudo, np.r_[mudo[:4800], voz])
    assert _som_le("microfone.fonte") == [[1]]
    assert _som_le("microfone.atraso_ms")[0] == pytest.approx(100, abs=5)
    assert _som_le("microfone.no_pc") == [-120.0]
    _fala(voz, mudo, voz * np.random.default_rng(1).choice([-1, 1], voz.shape) / 4)
    assert _som_le("microfone.nivel")[0] == pytest.approx(-12, abs=1)
    _fala(voz, voz / 10, voz)
    assert _som_le("microfone.fonte") == [[0, 1]]
    assert _som_le("microfone.no_pc")[0] == pytest.approx(-20, abs=0.5)
    _fala(mudo, mudo, mudo)
    assert _som_le("microfone.sobra_ms") == [0]
    _fala(mudo, mudo, np.r_[som.sinal("tom", s=0.3), mudo])
    assert _som_le("microfone.sobra_ms")[0] == pytest.approx(300, abs=5)


def test_som_do_computador_so_perde_a_porta_para_o_controle_de_cabo(som_mesa: som.Mesa, monkeypatch: Any) -> None:
    ligadas: list[int] = []
    monkeypatch.setattr(som, "exigir_a_vm", lambda: None)
    monkeypatch.setattr(som.subprocess, "run", lambda *_a, **_k: None)
    monkeypatch.setattr(som, "PlacaUsb", lambda **_k: SimpleNamespace(ligar=ligadas.append))
    monkeypatch.setattr(som, "VozDoRadio", lambda _m: SimpleNamespace())
    monkeypatch.setattr(som.Toca, "_esperar_os_nos", lambda *_a: None)
    for via, esperadas in (("radio", [7, 6]), ("cabo", [])):
        ligadas.clear()
        mesa = {n: SimpleNamespace(porta=p, aparelho=Aparelho(n, via), _mandar=None) for n, p in ((3, 6), (4, 7))}
        monkeypatch.setattr(som_mesa, "controles", lambda m=mesa: m)
        monkeypatch.setattr(som_mesa, "placa", lambda n, v=via: v == "cabo")
        som.Toca().montar(SOM_NA_VM)
        assert ligadas == esperadas


@pytest.mark.parametrize("ep", [0, 1, 4])
def test_som_o_pedido_cancelado_nunca_recebe_o_dado_depois_do_cancelamento(ep: int, monkeypatch: Any) -> None:
    devolver: list[Any] = []
    servidor = som.ServidorUsb(b"", ("a", "b"), (1, 2), lambda _n, volta: devolver.append(volta), lambda *_a: None)
    respondendo, original = threading.Event(), servidor._responder

    def devagar(*a: Any) -> None:
        respondendo.set()
        threading.Event().wait(0.1)
        original(*a)

    monkeypatch.setattr(servidor, "_responder", devagar)
    if ep == 0:
        servidor._feature(5, 9, 4)
        alvo = lambda: devolver[0]((b"abcd", 0.0))  # noqa: E731
    elif ep == 4:
        servidor._entrada(5)
        alvo = lambda: servidor._entrada(quadro=b"abcd")  # noqa: E731
    else:
        servidor._pedidos[5] = (1, b"abcd", [(0, 4, 0, 0)])
        servidor._fila.append((0.0, 5, 1))
        servidor.viva, alvo = True, servidor._entregar
    fio = threading.Thread(target=alvo, daemon=True)
    fio.start()
    assert respondendo.wait(2.0)
    servidor._deles.sendall(struct.pack(">6I24x", 2, 6, 0, 0, 0, 5))
    servidor._um_pedido()
    servidor.viva = False
    fio.join(2.0)
    comandos, cru = [], servidor._deles.recv(4096)
    while cru:
        comando, seq = struct.unpack(">2I", cru[:8])
        comandos.append((comando, seq))
        cru = cru[48 + (len(cru) - 96 if comando == 3 else 0):]
    servidor.desligar()
    assert comandos == [(3, 5), (4, 6)]


def test_som_fora_da_maquina_virtual_nada_se_liga(monkeypatch: Any) -> None:
    monkeypatch.setattr(som, "na_vm", lambda: False)
    for nome in ("run", "Popen"):
        monkeypatch.setattr(subprocess, nome, lambda *_a, **_k: pytest.fail("rodou um programa"))
    for ligar in (lambda: som.PlacaUsb().ligar(1), lambda: som.Toca().montar(SOM_NA_VM),
                  lambda: som.FioDaPlaca().ligar(None, "", 1, lambda _n: None, lambda *_a: None),
                  lambda: som.Toca().fazer(Passo("som.reinicia")), lambda: som.ServidorUsb(
                      b"", som.NOMES_DO_CONTROLE, som.ID_DO_CONTROLE, print, print).ligar(1)):
        with pytest.raises(SystemExit) as saida:
            ligar()
        assert saida.value.code == 97


def test_som_pousado_nao_abre_o_microfone_sem_pedir(monkeypatch: Any) -> None:
    pedidos, abertas = set[str](), list[str]()
    nomes = {"sinks": ["alsa_output.usb-DualSense.x", "alsa_output.pci.y"],
             "sources": ["alsa_output.usb-DualSense.x.monitor", "alsa_input.usb-DualSense.z"]}

    def _pactl(*argv: str) -> str:
        pedidos.add(argv[0])
        return "".join(f"1\t{n}\tPipeWire\n" for n in (nomes[argv[1]] if argv[0] == "list" else ()))

    def _captura(fonte: str, canais: int) -> Any:
        abertas.append(fonte)
        return SimpleNamespace(fonte=fonte, fita=_som_fita(np.zeros((480, canais)), canais), parar=lambda: None)

    monkeypatch.setattr(som, "pactl", _pactl)
    monkeypatch.setattr(som, "Captura", _captura)
    assert len(som.pousado(0.0, False)["nos"]) == 1
    assert abertas == ["alsa_output.usb-DualSense.x.monitor"]
    assert pedidos == {"list", "get-default-sink", "get-default-source"}


def test_som_nos_cenarios_so_usa_o_que_a_peca_tem() -> None:
    meus = [c for c in CENARIOS.glob("*.json") if c.stem.split("-")[0] in ("som", "voz", "microfone")]
    assert len(meus) >= 19
    for caminho in meus:
        cenario = ler_cenario(caminho)
        assert (cenario.id, cenario.nivel) == (caminho.stem, "kernel")
        for item in cenario.roteiro:
            assert (item.faz in {*som.Toca.gestos, "controle.sai", "controle.volta"} if isinstance(item, Passo)
                    else item.canal in som.Ouve.canais)


def test_som_o_que_se_escreve_no_controle_de_cabo_chega_com_o_tipo_e_os_bytes() -> None:
    aqui, la = Pipe()
    servidor = object.__new__(som.ServidorUsb)
    servidor._ouvir = lambda *recado: la.send(("saida", *recado))
    servidor._responder = lambda *_a: None
    pedido = struct.pack(">10I8x", 1, 7, 0, 0, 3, 0, 3, 0, 0, 0)
    fila = [pedido, b"\x02ab"]
    servidor._ler = lambda _n: fila.pop(0)
    servidor._um_pedido()
    for valor, dados in ((0x0202, b"\x02cd"), (0x0308, b"\x08ef")):
        servidor._controle(struct.pack("<BBHHH", 0x21, 9, valor, 3, len(dados)), dados)
    la.close()
    ouvidos = list[tuple[str, bytes]]()
    placa = som.PlacaUsb(ouvir=lambda tipo, dados: ouvidos.append((tipo, dados)))
    placa._linha = aqui
    placa._escutar()
    assert ouvidos == [("saida", b"\x02ab"), ("saida", b"\x02cd"), ("feature", b"\x08ef")]


def test_som_a_mesa_sem_o_som_do_computador_guarda_o_do_controle(monkeypatch):
    fora: list[int] = []
    placas = {n: SimpleNamespace(desligar=lambda n=n: fora.append(n)) for n in (0, 1, 9)}
    monkeypatch.setattr(som, "MESA", SimpleNamespace(placas=placas, controles=lambda: {1: None}))
    monkeypatch.setattr(som, "exigir_a_vm", lambda: None)
    som.Toca().fazer(Passo("mesa.sem_som_do_computador"))
    assert (fora, list(placas)) == ([0, 9], [1])


TELA_BOA = """<style>[hidden]{display:none} .baixo{position:absolute;left:0;top:300px;width:90px;height:60px}</style>
<p id=p>parado</p><script>const diz=()=>p.textContent=Math.random()</script>
<button id=zera onclick="p.textContent='parado'">a<button id=vivo onclick=diz()>a<button id=morto>a<button id=nunca disabled>a
<button id=acorda onclick=dorme.disabled=false>a<button id=dorme disabled onclick=diz()>a
<button id=abre onclick=j.hidden=!j.hidden>a</button>
<div id=j class=popup hidden><button id=dentro onclick=diz()>a<button id=calado>a</button></div>
<details id=d><summary id=mais>a</summary><button id=fundo onclick=diz();d.open=0>a<button id=raso onclick=diz();d.open=0>a</button></details>
<select id=lista onchange=diz()><option>um<option>dois</select><select id=surda><option>só</select>
<input id=barra type=range max=100 value=10 onchange=diz()><input id=nome type=text oninput=diz()>
<input id=campo type=range><input id=eco type=range data-gesto=x oninput=diz()><input id=marca type=checkbox data-gesto=y>
<button class=baixo id=debaixo onclick=diz()>a</button><div class=baixo></div>
<button class=baixo style=left:200px id=tapado onclick=diz()>a</button><div class=baixo style=left:200px;width:200px id=tampa><i title=Fechar onclick=tampa.remove()>x</i></div>"""
TELA_QUE_MUDA = """<button id=vivo data-gesto=apagar>a<p id=p>a</p><button id=liga name=k onclick=luz.disabled=false;p.append(1)>a
<button id=apaga name=k onclick=luz.disabled=true>a<button id=luz onclick=p.append(2)>a</button>
<button id=dobra onclick="s.hidden=e.a=e.a?'':1">a</button><div id=s><button id=dobrado onclick=p.append(3)>a</button></div>
<div data-dica="Duplo clique" ondblclick=p.append(4)>a<b id=duplo data-gesto=x style=pointer-events:none>a</b></div><script>e=sessionStorage;s.hidden=e.a</script>"""
TELA_RUIM = """<div style="height:3000px"></div>
<div id=mod-janela><i class=cv-aceso>y</i></div><p class="btn vermelho" style="color:rgb(230,30,30)">x</p><p>A mesa</p>
<div data-controle="p1" style="--plastico:#3366cc;--border-forte:#888888;border:1px solid rgb(9, 9, 9)">
<i class=cv-aceso>x</i></div>"""


class TelaFalsa:
    def __init__(self, view, uri):
        self.view, self.uri, self.conferidas = view, uri, []

    def abrir(self, _):
        self.view.load_uri(self.uri)
        yield "espera", 60
        while self.view.is_loading():
            yield "espera", 20

    def conferir(self, pagina, por):
        self.conferidas.append((pagina, por))
        yield "espera", 1

    def perigo(self, _, gesto):
        return gesto == "apagar"

    def fatos(self):
        return Fatos(pagina="x")

    def gestos_desde(self, _):
        return []


def _tela_pagina(tmp_path, html, volta):
    exigir_gi_real("usa o WebKit")
    import gi

    gi.require_versions({"Gtk": "3.0", "WebKit2": "4.1"})
    from gi.repository import GLib, Gtk, WebKit2

    (tmp_path / "p.html").write_text('<meta charset="utf-8">' + html, encoding="utf-8")
    view, w = WebKit2.WebView(), Gtk.OffscreenWindow()
    w.set_default_size(800, 500)
    w.add(view)
    w.show_all()
    casa, fim = TelaFalsa(view, (tmp_path / "p.html").as_uri()), []

    def pede(js, dizer):
        view.evaluate_javascript(js, -1, None, None, None, lambda v, r: dizer(v.evaluate_javascript_finish(r).to_string(), None))

    def sai(valor, erro):
        fim.extend((valor, erro))
        Gtk.main_quit()

    a = tela.Laco(pede, GLib.timeout_add, sai)
    GLib.idle_add(lambda: a.rodar(volta(casa)))
    g = GLib.timeout_add(60_000, Gtk.main_quit)
    Gtk.main()
    GLib.source_remove(g)
    w.destroy()
    assert fim and fim[1] is None, fim
    return fim[0], casa


def _tela_ir(tmp_path, html):
    pecas, casa = _tela_pagina(tmp_path, html, lambda c: tela.Explorador(
        c, teto_ms=300, quieto_ms=30, olhar_ms=30, dizer=len).pagina("x"))
    return {p.id.split("|")[-1].split("#")[0]: p for p in pecas}, casa


def test_tela_o_robo_acusa_a_peca_muda(tmp_path):
    pecas, casa = _tela_ir(tmp_path, TELA_BOA)
    assert {n for n, p in pecas.items() if p.classe == tela.RESPONDEU} == {
        "vivo", "acorda", "dorme", "abre", "dentro", "lista", "barra", "nome", "zera", "tapado", "x", "mais", "fundo", "raso"}
    assert "só depois" in pecas["zera"].porque
    assert {n for n, p in pecas.items() if p.classe == tela.SEM_RESPOSTA} == {"morto", "calado", "eco", "marca"}
    assert {n: p.porque.split(" por ")[0] for n, p in pecas.items() if p.classe == tela.NAO_MEDIDO} == {
        "debaixo": "coberta", "nunca": "desligada", "surda": "sem outra opção", "campo": tela.CAMPO_SEM_GESTO}
    assert [p.split("#")[0].split("|")[-1] for p in pecas["dentro"].caminho] == ["abre"]
    assert len(tela.resumo(pecas.values())["reprovam"]) == 4
    assert [por.split("|")[-1].split("#")[0] for _, por in casa.conferidas] == ["", "abre"]


def test_tela_a_dica_da_casa_da_nome_a_peca_e_fecha_a_camada(tmp_path):
    def volta(casa):
        mao = tela.Explorador(casa, dizer=len)
        lidas = yield from mao._abrir("x", ())
        yield "js", tela.chamar("descobrir", lidas[0]["id"])
        return [p["texto"] for p in lidas], (yield "js", "document.querySelectorAll('div').length")

    assert _tela_pagina(tmp_path, """<button data-dica=Casa> </button><button data-dica=x data-hef-dica=Movida></button><button title=Nativa></button>
<div style=position:fixed;inset:0><i data-dica=Fechar onclick=this.parentNode.remove()>x</i></div>""", volta)[0] == (
        ["Casa", "Movida", "Nativa", "x"], 0)


def test_tela_o_perigoso_fica_para_a_virtual(tmp_path):
    pecas, _ = _tela_ir(tmp_path, TELA_QUE_MUDA)
    assert pecas["vivo"].porque == tela.SO_NA_VIRTUAL
    assert {pecas[n].classe for n in ("luz", "dobra", "dobrado", "duplo")} == {tela.RESPONDEU}


def test_tela_cada_invariante_reprova(tmp_path):
    def ler(casa):
        yield from casa.abrir("")
        yield "js", tela.MAOS
        return (yield "js", tela.chamar("invariantes")), (yield "js", tela.chamar("textos"))

    (lido, textos), _ = _tela_pagina(tmp_path, TELA_RUIM, ler)
    fora = tela.julgar_invariantes(lido, textos, ["p1·bateria = '83%'"], banida)
    assert [f.split(":")[0].split(" «")[0] for f in fora] == [
        "rolagem vertical", "vermelho", "palavra proibida", "dado de exemplo", "peça acesa sem aperto", "borda fora da cor do plástico"], fora
    lido["bordas"][0]["borda"] = "rgb(51, 102, 204)"
    assert tela.julgar_invariantes({**lido, "rolagem": 0, "vermelhos": []}, [], [], banida, frozenset({"p1"})) == []
    for alto, sobra in (("calc(100vh - 30px)", False), ("120vh", True)):
        presa = f"<body style='overflow:hidden;padding-bottom:9vh'><p style='margin:0;height:{alto}'>Abc</p></body>"
        assert (_tela_pagina(tmp_path, presa, ler)[0][0]["rolagem"] > 1) is sobra


def test_tela_a_janela_que_nao_responde_no_teto_sai_com_os_filhos(tmp_path, monkeypatch):
    assert tela.TETO_DA_JANELA_S == 300.0
    monkeypatch.setattr(tela, "PACIENCIA_S", (0.2, 0.2, 5))
    fala, ouve = tela.socket.socketpair()
    janela, relato = tela.Janela(), tmp_path / "filho"
    janela._pasta, janela._fio, janela._linha = str(tmp_path / "p"), fala, fala.makefile("r", encoding="utf-8")
    presa = f"trap '' TERM; sleep 60 & echo $! > {relato}; wait; sleep 60"
    processo = janela.processo = tela.subprocess.Popen(["bash", "-c", presa], start_new_session=True)
    while not (relato.is_file() and relato.read_text().strip()):
        tela.time.sleep(0.02)
    with pytest.raises(RuntimeError, match="não respondeu em 0 s"):
        janela.pedir({"faz": "tela.aba"}, 0.1)
    assert (processo.returncode, janela.processo, ouve.recv(99).count(b"\n")) == (-tela.signal.SIGKILL, None, 2)
    filho = tela.Path("/proc", relato.read_text().strip(), "stat")
    assert not filho.is_file() or filho.read_text().split()[2] == "Z"


@pytest.mark.parametrize(("depois", "mudou", "ativa", "classe"), [
    (Fatos(pedidos=("trigger.set",)), [], False, tela.RESPONDEU),
    (Fatos(pedidos=("daemon.state_full", "mods.agora", "led.get")), [], False, tela.SEM_RESPOSTA),
    (Fatos(programas=("ps x",)), [], False, tela.SEM_RESPOSTA),
    (Fatos(arquivos={"a.json": "1"}), [], False, tela.RESPONDEU),
    (Fatos(desfechos=(("g", "aplicou", ""),)), [], False, tela.SO_DISSE),
    (Fatos(desfechos=(("g", "sem dono", ""),)), ["button"], False, tela.SEM_DONO),
    (Fatos(desfechos=(("g", tela.RECUSOU, "porque não"),)), [], False, tela.RECUSOU),
    (Fatos(em_voo=1), [], False, tela.NAO_MEDIDO),
    (Fatos(), [], True, tela.JA_ESTAVA),
])
def test_tela_a_classe_da_resposta(depois, mudou, ativa, classe):
    assert tela.classificar(Fatos(), depois, mudou, ativa)[0] == classe


def test_tela_o_ruido_nao_e_resposta():
    antes, depois = Fatos(("led.set",), arquivos={"l": "2"}), Fatos(("led.set",) * 2, arquivos={"l": "3"})
    assert tela.classificar(antes, depois, [], False, Fatos(arquivos={"l": "1"}))[0] == tela.SEM_RESPOSTA


def test_tela_o_salvar_que_muda_aparece():
    antes = {"a.json": {"leds": {"cor": 1}, "modificado_em": "x"}}
    assert tela.diferencas(antes, {"a.json": {"leds": {"cor": 1, "novo": 2}, "modificado_em": "y"}}) == []
    assert tela.diferencas(antes, {"a.json": {"leds": {"cor": 2}}})[0] == "a.json.leds.cor: 1 virou 2"


def test_tela_a_foto_diz_onde_mudou(tmp_path):
    exigir_gi_real("lê a foto")
    from gi.repository import GdkPixbuf

    def foto(nome, pinta):
        c = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 101, 64)
        c.fill(0x202020FF)
        if pinta:
            c.new_subpixbuf(64, 32, 16, 8).fill(0xE0E0E0FF)
        c.savev(str(tmp_path / nome), "png", [], [])
        return tmp_path / nome

    a, b = foto("a.png", False), foto("b.png", True)
    pecas = [{"id": i, "x": x, "y": x / 2, "w": 20, "h": 12} for i, x in (("a", 60), ("b", 0))]
    assert tela.comparar_fotos(a, a)["igual"]
    lido = tela.comparar_fotos(a, b, pecas)
    assert lido["onde"] == [{"x": 64, "y": 32, "w": 16, "h": 8, "pecas": ["a"]}]


def test_tela_o_perigo_sai_do_que_o_gesto_grava():
    from hefesto_dualsense4unix.interface import pacotes

    casa = object.__new__(tela.CasaDoPiloto)
    casa.pacotes = pacotes
    maus = {n for p, n in pacotes.GESTOS if casa.perigo(p, n)}
    assert {"reiniciar", "remover", "confirmar-esquecer"} <= maus and not maus & {"aplicar", "salvar", "player"}


def test_tela_segue_o_contrato():
    mesa = [contrato.Aparelho(*a) for a in ((1, "cabo"), (2, "radio"), (3, "radio", "externo"))]
    assert tela.a_mesa_em_fichas(mesa) == "p1-usb,p2-bt,ext-bt,cores"
    mao, olho = tela.ESTIMULOS[0](), tela.OBSERVADORES[0]()
    assert isinstance(mao, contrato.Estimulo) and isinstance(olho, contrato.Observador)
    assert {n.split(".")[0] for n in (*mao.gestos, *olho.canais)} == {"tela", "bandeja", "perfil"}


def test_tela_so_num_lar_de_mentira(monkeypatch, tmp_path):
    monkeypatch.setenv("LAR_DE_MENTIRA", "/outro")
    with pytest.raises(SystemExit, match="lar de mentira"):
        tela.Robo("x", tmp_path / "x.json")


AR_CORPO = ct.ler_corpo("dualsense", "radio")
AR_MAC = "02:fe:00:00:00:0a"
AR_VE = {"canal": "vibracao", "em": 1, "minimo": 1, "ate_s": 0.1}
AR_MESA = {"mesa": [{"lugar": 1, "transporte": "radio"}, {"lugar": 3, "transporte": "radio", "modelo": "edge"}]}


def _ar_no(**muda):
    no_ar = ar.ControleNoAr(SimpleNamespace(voltas=SimpleNamespace(call_later=lambda _s, f, *a: f(*a)), fazer=lambda t: t), Path(), 1)
    vars(no_ar).update(muda)
    return no_ar


def _ar_escrita(luz=1):
    saida = bytearray(78)
    saida[0:5], saida[6], saida[46] = b"\x31\x00\x10\x03\x10", 200, luz
    return ct.assinar(saida, 0xA2)


def test_ar_o_registro_leva_o_corpo():
    crus = json.loads(ar.SDP.read_text(encoding="utf-8"))["registros"]
    assert [ar.juntar(ar.partir(bytes.fromhex(r))).hex() for r in crus] == crus
    hid, pnp = ar.registros_do(edge := ct.ler_corpo("edge", "radio"))
    assert edge.descritor in hid[ar.DESCRITOR] and edge.nome.encode() in hid[ar.NOME]
    assert pnp[ar.PRODUTO].hex() == "090df2" and hid[ar.PRODUTO].hex() == "0808"
    assert ar.origem_do_corpo(AR_CORPO) == "captura real" and ar.origem_do_corpo(edge) == "suposta"


def test_ar_o_sdp_lido_byte_a_byte(tmp_path):
    no_ar = _ar_no(endereco=AR_MAC, corpo=AR_CORPO)
    guardado = tmp_path / "a" / "cache" / AR_MAC.upper()
    guardado.parent.mkdir(parents=True)
    linhas = "".join(f"0x{i:08X}={ar.juntar(r).hex()}\n" for i, r in enumerate(ar.registros_do(AR_CORPO)))
    for byte, dito in (("05", "igual"), ("04", "0x0206")):
        guardado.write_text("[ServiceRecords]\n" + linhas.replace("05010905", "050109" + byte), encoding="utf-8")
        assert no_ar.o_sdp_lido(tmp_path) == dito


def test_ar_so_roda_com_o_travado(tmp_path):
    travas = tmp_path / "travas"
    certo = ar.hashlib.sha256(b"certo").hexdigest()
    travas.write_text("".join(f"# {n} 5.88 sha256:{certo}\n" for n in ar.PROGRAMAS) + "py-ee==1.2 --hash\n", encoding="utf-8")
    assert "bumble" in ar.o_que_falta(tmp_path, travas)
    (tmp_path / "python/bumble").mkdir(parents=True)
    (tmp_path / "bin").mkdir()
    (tmp_path / "python/py_ee-1.1.dist-info").mkdir()
    assert "py-ee 1.2" in ar.o_que_falta(tmp_path, travas)
    (tmp_path / "python/py_ee-1.2.dist-info").mkdir()
    for nome in ar.PROGRAMAS:
        assert f"falta o .radio/bin/{nome}" in ar.o_que_falta(tmp_path, travas)
        (tmp_path / "bin" / nome).write_bytes(b"certo")
    assert ar.o_que_falta(tmp_path, travas) == ""
    (tmp_path / "bin/btvirt").write_bytes(b"outro")
    assert "não é o do" in ar.o_que_falta(tmp_path, travas)


def test_ar_o_controle_responde_e_ouve():
    class Aparelho:
        l2cap_ctrl_channel = l2cap_intr_channel = connection = 1

        def __init__(self):
            self.foi = []

        def send_control_data(self, tipo, dados):
            self.foi.append((tipo, bytes(dados)))

        def send_handshake_message(self, q):
            self.foi.append(q)

        def on_device_disconnection(self, _):
            self.connection = None

    marcas = SimpleNamespace(Handshake=SimpleNamespace(ERR_INVALID_REPORT_ID="nao", SUCCESSFUL="sim"))
    ouvido = []
    no_ar = _ar_no(responder={9: (b"\x09r", 0.0), 5: (None, 0.0)}.get, ouvir=lambda *o: ouvido.append(o))
    corpo = no_ar.hid = ar.o_corpo_no_hid(SimpleNamespace(Device=Aparelho, Message=marcas), no_ar)()
    for pdu in (b"\x43\x09", b"\x43\x05"):
        corpo.handle_get_report(pdu)
    corpo.handle_set_report(b"\x53\x08x")
    corpo.on_intr_pdu(b"\xa2\x31y")
    corpo.on_intr_pdu(b"\xa1\x31z")
    assert corpo.foi == [(3, b"\x09r"), "nao", "sim"]
    assert ouvido == [("feature", b"\x08x"), ("saida", b"\x31y")] and no_ar.ligado
    corpo.on_device_disconnection(0)
    assert not no_ar.ligado and corpo.l2cap_ctrl_channel is None


@pytest.mark.parametrize(("quem", "vinculado", "gesto"), [
    ("controle", "hci1", "pareia"), ("controle", "hci0", "chama"), ("computador", "hci0", "Connect")])
def test_ar_so_pareia_onde_nao_ha_vinculo(monkeypatch, quem, vinculado, gesto):
    feitos = []
    monkeypatch.setattr(ar, "_bluez", lambda: SimpleNamespace(
        propriedade=lambda *_: AR_MAC, conectar=lambda _c: feitos.append("Connect") or SimpleNamespace(feita=True)))
    ar.FioDoAr(_ar_no(
        quem=quem, vinculado_em={vinculado}, hid=SimpleNamespace(connection=1, l2cap_intr_channel=1),
        _parear=lambda: feitos.append("pareia"), _aparecer=lambda *_: None,
        _chamar_o_computador=lambda _h: feitos.append("chama"))).ligar(AR_CORPO, "", 0, None, None)
    assert feitos == [gesto]


def test_ar_so_a_recusa_se_engole(monkeypatch):
    feito, nao = SimpleNamespace(feita=True), SimpleNamespace(feita=False, erro="nao", mensagem="")
    pecas = {"filtrar_a_busca": feito, "comecar_busca": feito, "parear": nao}
    no_ar = _ar_no(endereco=AR_MAC, _aparecer=lambda *_: None)
    bluez = SimpleNamespace(caminhos=lambda: [no_ar.caminho], parar_busca=lambda _: None,
               **{n: lambda *_, n=n: pecas[n] for n in pecas})
    monkeypatch.setattr(ar, "_bluez", lambda: bluez)
    monkeypatch.setattr(ct, "na_mesa", lambda: SimpleNamespace(_ligar=lambda _: no_ar.chegar()))
    gestos, um = extra_ar.GestosDoAr(SimpleNamespace()), SimpleNamespace(presente=False)
    gestos._ligar(um, False)
    pecas["comecar_busca"] = nao
    with pytest.raises(RuntimeError, match="a busca"):
        gestos._ligar(um, False)
    monkeypatch.setattr(no_ar, "chegar", lambda: ar.esperar(lambda: 0, 0, "o nó"))
    with pytest.raises(TimeoutError):
        gestos._ligar(um, False)
    um.presente = True
    gestos._ligar(um, False)


def test_ar_o_eter_desce_com_o_controle_quebrado(monkeypatch, tmp_path):
    mortos = []
    eter = ar.Eter()
    eter._pasta, eter._laco = tmp_path / "ar", SimpleNamespace(fazer=lambda _: 1 / 0, fechar=lambda: None)
    eter.no_ar[1] = SimpleNamespace(morrer=lambda: None)
    eter._processos = [SimpleNamespace(args=["x"], poll=lambda: None, wait=lambda timeout: None, terminate=lambda: mortos.append(1))]
    monkeypatch.setattr(eter, "_calar_o_bluetoothd", lambda: None)
    with pytest.raises(ZeroDivisionError):
        eter.descer()
    assert mortos == [1] and not eter.de_pe


def test_ar_quem_volta_se_le_de_novo(monkeypatch):
    class Leitor:
        def __init__(self, _lugar, _no, _origem, fio):
            self.fio = fio

        def parar(self):
            return {"trechos": {"roteiro": self.fio}}

    um = SimpleNamespace(presente=True, fio="a")
    monkeypatch.setattr(ct, "na_mesa", lambda: SimpleNamespace(controles={1: um}, no_do=lambda _: "no"))
    monkeypatch.setattr(operar, "Leitor", Leitor)
    retrato = operar.Retrato("ar")
    for um.fio in "aab":
        retrato.acompanhar()
    assert operar.a_fita(retrato.leitores[1]) == {"trechos": {"roteiro": "a", "volta 1": "b"}}


def test_ar_o_controle_no_seu_lugar(monkeypatch):
    mesa = ct.ControlesVirtuais()
    mesa.montar(Cenario("", (), "simulado", (), ()))
    for gesto in ("chegar", "sair"):
        monkeypatch.setattr(ar.ControleNoAr, gesto, lambda _: None)
    nos = {}
    gestos = extra_ar.GestosDoAr(SimpleNamespace(no_ar=nos, de_pe=True,
                                    nascer=lambda n, _c: nos.setdefault(n, _ar_no(endereco=AR_MAC))))
    try:
        gestos.fazer(Passo("ar.pareia", 2, {"adaptador": 1}))
        assert mesa.controles[2].endereco == AR_MAC and nos[2].adaptador == "hci1"
        nos[2].ouvir("saida", b"1")
        assert [(e.em, e.dados) for e in mesa.escritos()] == [(2, b"1")]
        assert pedidos.com_o_lugar({}, 2) == {"uniq": AR_MAC}
        assert ct.endereco_na_mesa(3) == ct.endereco_do_lugar(3)
        gestos.fazer(Passo("ar.troca_de_adaptador", 2))
        assert nos[2].adaptador == "hci0" and mesa.controles[2].presente
    finally:
        mesa.desmontar()


def test_ar_a_mesa_chega_pelo_ar():
    sobe, um, tres, _ = operar.ler_o_roteiro({**AR_MESA, "roteiro": [AR_VE]}, "ar").roteiro
    assert (sobe.faz, um.em, tres.em, tres.valores) == ("ar.sobe", 1, 3, {"adaptador": 1, "modelo": "edge"})
    meu = [{"faz": "ar.sobe"}, {"faz": "ar.pareia", "em": 1, "valores": {"adaptador": 1}}, {"faz": "ar.sai", "em": 1}, AR_VE]
    feitos = operar.ler_o_roteiro({**AR_MESA, "roteiro": meu}, "ar").roteiro
    assert [(p.faz, p.em) for p in feitos[:-1]] == [
        ("ar.sobe", None), ("ar.pareia", 3), ("ar.pareia", 1), ("ar.sai", 1)]


@pytest.mark.parametrize("onde", (CENARIOS.parent / "roteiros").glob("*.json"), ids=lambda onde: onde.stem)
def test_ar_o_roteiro_pronto_tem_quem_o_faca(onde):
    lido = operar.ler_o_roteiro(json.loads(onde.read_text()), "ar")
    assert not operar.sem_dono(lido, rodar.juntar())


def test_ar_o_comando_quebrado_nao_reprova(monkeypatch, tmp_path, capfd):
    monkeypatch.setattr(operar, "pedir", lambda *_: 1 / 0)
    assert operar.main(["--roteiro", "x", "--saida", str(tmp_path)]) == 76
    assert "ZeroDivisionError" in json.loads(capfd.readouterr().out)["porque"]


@pytest.mark.parametrize(("rc", "fio", "gesto", "veredito"), [
    (0, "simulado", "controle.solta", "passou"), (1, "simulado", "controle.solta", "reprovou"),
    (2, "simulado", "x", "roteiro_invalido"), (76, "ar", "controle.solta", "nao_medido")])
def test_ar_a_saida_e_so_json(monkeypatch, tmp_path, capfd, rc, fio, gesto, veredito):
    pedir = operar.pedir
    monkeypatch.setattr(ar, "o_que_falta", lambda: "falta")
    monkeypatch.setattr(operar, "pedir", lambda *p: (os.system("echo x"), pedir(*p))[1])
    if not rc:
        monkeypatch.setattr(ct.ControlesVirtuais, "escritos", lambda *_: [
            ct.Escrito(1, operar.time.monotonic(), t, _ar_escrita()) for t in ("saida", "feature")])
    pedido = tmp_path / "r.json"
    pedido.write_text(json.dumps({**AR_MESA, "roteiro": [{"faz": gesto}, AR_VE]}), encoding="utf-8")
    assert operar.main(["--roteiro", str(pedido), "--fio", fio, "--saida", str(tmp_path / "s")]) == rc
    dito = json.loads(capfd.readouterr().out)
    assert dito["veredito"] == veredito
    assert [e["crc"] for e in dito["escritos"]] == ([] if rc else ["certo", "errado"])


def _ar_lado(ly=128, crc="certo", luz=1, dobra=b"", descritor=AR_CORPO.descritor):
    estados = [ct.Estado(), ct.Estado(botoes={"cross"}, eixos={**ct.Estado().eixos, "ly": ly})]
    return comparar.Lado(
        "", "dualsense", "radio", descritor, {n: dobra + r.vestida(AR_MAC) for n, r in AR_CORPO.respostas.items()},
        [[(i * 4000, ct.montar_miolo("dualsense", estados[i > 5], i, i)) for i in range(12)]],
        [{"em": 1, "aos_s": 0.1, "tipo": "saida", "hex": _ar_escrita(luz).hex(), "crc": crc}])


def test_ar_comparar_reprova_o_resto():
    a, igual = _ar_lado(), _ar_lado()
    igual.respostas[9] = AR_CORPO.respostas[9].vestida("02:fe:00:00:00:0b")
    igual.trechos[0] = [(q + 9, m[:6] + b"\x07" + m[7:]) for q, m in igual.trechos[0]]
    da_unidade = {5: range(1, 36), 32: (*range(1, 20), *range(22, 32), 44, 45, *range(48, 60))}
    for n, onde in da_unidade.items():
        igual.respostas[n] = bytes(b ^ (i in onde) for i, b in enumerate(igual.respostas[n]))
        for i in {*range(len(igual.respostas[n]) - 4)} - {*onde, *(range(32, 44) if n == 32 else ())}:
            torta = bytes(b ^ (j == i) for j, b in enumerate(a.respostas[n]))
            assert comparar.do_corpo(a, comparar.Lado("", "", "radio", a.descritor, {**a.respostas, n: torta}))
    certo = comparar.comparar(a, igual)
    assert certo["veredito"] == "passou" and certo["normalizado"] == comparar.NORMAS
    for muda, parte in (({"dobra": b"\x05"}, "corpo"), ({"descritor": b"\x06"}, "corpo"), ({"ly": 0}, "entrada"),
                        ({"crc": "errado"}, "escritos"), ({"luz": 2}, "escritos")):
        visto = comparar.comparar(a, _ar_lado(**muda))
        assert visto["veredito"] == "reprovou" and [*visto["diferencas"]] == [parte]


def test_controle_solta_o_aparelho_antes_da_porta(tmp_path):
    vhci, ordem = tmp_path / "vhci_hcd.0", []
    vhci.mkdir()

    def soltar(aparelhos):
        ordem.append((aparelhos, (vhci / "detach").exists()))

    fio = ct.FioGadget()
    fio._ops = SimpleNamespace(
        raizes=SimpleNamespace(plataforma=str(tmp_path)), porta_livre=lambda porta: porta,
        _aparelhos_da_porta=lambda porta: [f"3-{porta + 1}"], _soltar_do_host=soltar)
    fio._soltar_a_porta(4)
    assert ordem == [(["3-5"], False)]
    assert (vhci / "detach").read_text() == "4"


def _relatorio(fio: str, flags0: int, motor: int, flag2: int = 0) -> bytes:
    comum = bytearray(rep.COMMON_LEN)
    comum[0], comum[2], comum[3], comum[38] = flags0, motor, motor, flag2
    return bytes(rep.build_usb_report(comum) if fio == "cabo" else rep.build_bt_report(comum, seq=1))


@pytest.mark.parametrize("fio", ["cabo", "radio"])
def test_corpo_o_motor_so_obedece_aos_bytes_na_chave_de_modo_medida_no_aparelho(fio: str) -> None:
    from bancada import corpo

    medido_em_2812 = [
        (0x00, 200, 0, False), (0x03, 200, 0, True), (0x00, 200, 0, False), (0x03, 200, 0, True),
        (0x00, 200, 0x04, False), (0x03, 0, 0, False), (0x01, 200, 0, False), (0x03, 0, 0, False),
        (0x02, 200, 0, False), (0x03, 0, 0, False), (0x00, 200, 0x04, False), (0x03, 0, 0, False),
        (0x02, 200, 0x04, True), (0x03, 0, 0, False), (0x01, 200, 0x04, False), (0x03, 0, 0, False),
        (0xFE, 200, 0, False), (0xFE, 0, 0, False), (0xFE, 200, 0x04, True), (0xFC, 200, 0, False),
    ]
    c = corpo.Corpo()
    for passo, (flags0, motor, flag2, vibrou) in enumerate(medido_em_2812):
        sentido = c.escrito(float(passo), _relatorio(fio, flags0, motor, flag2))
        assert sentido is not None and sentido.vibra is vibrou, (fio, passo)
        assert c.vibrou_entre(passo + 0.1, passo + 0.9) is vibrou
    assert c.escrito(99.0, b"") is None and c.escrito(99.0, b"\x05\x00") is None


def test_corpo_com_o_som_nos_motores_o_pedido_sem_os_bits_so_vibra_se_o_som_chegar() -> None:
    from bancada import corpo

    sem_a_cura = corpo.sentir([(0.0, _relatorio("cabo", 0xFC, 90))])
    assert sem_a_cura.vibrou_entre(0.0, 6.0) is False
    com_a_cura = corpo.sentir([(0.0, _relatorio("cabo", 0xFC, 90))])
    com_a_cura.som_dos_motores(0.1, 0.35, 0.35)
    assert com_a_cura.vibrou_entre(0.0, 6.0) and com_a_cura.historia[-1].modo == corpo.PELO_SOM
    assert com_a_cura.escrito(0.2, _relatorio("cabo", 0xFE, 0, 0x04)).vibra is False


def test_corpo_o_som_acima_do_fundo_de_escala_corta() -> None:
    from bancada import corpo

    c = corpo.Corpo()
    assert c.som_dos_motores(0.0, 0.9, 0.9).cortou is False
    forte = c.som_dos_motores(0.1, 1.89, 1.89)
    assert forte.cortou and forte.motor_direito == forte.motor_esquerdo == 1.0

