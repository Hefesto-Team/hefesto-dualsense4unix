from __future__ import annotations

import contextlib
import errno
import fcntl
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
from dataclasses import asdict, replace
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import packaging.markers
import pytest
from tests.conftest import exigir_gi_real

CASA_RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CASA_RAIZ / "scripts"))

from bancada import ar, casa, contrato, controle as ct, extra_ar, extra_m0m6 as extra, extra_m1, extra_m2, extra_m3 as m3, extra_m4m5 as m4m5, extra_proton as proton, mapa, operar, pacotes, pecas, pedidos, rodar, som, tela, tripode
from bancada.contrato import Aparelho, CENARIOS, Cenario, Espera, Leitura, Passo, Veredito, julgar, ler_cenario
from bancada.dentro_da_vm import retrato
from bancada.rodar import ABERTO, NAO_MEDIDO, PASSOU, REPROVOU
from bancada.som import TAXA, musica, tom
from bancada.tela import Fatos

from hefesto_dualsense4unix.app.ipc_bridge import teto_da_linha_de_comando
from hefesto_dualsense4unix.daemon.lifecycle import TETO_DE_FIOS_EM_REPOUSO
from hefesto_dualsense4unix.interface.frases_banidas import primeiro_trecho_banido as banida
from hefesto_dualsense4unix.utils import repetidor


def test_casa_a_maquina_morta_e_nao_medida(tmp_path: Path, monkeypatch: Any) -> None:
    pedidos: list = []
    morta = SimpleNamespace(returncode=124, stdout="a máquina não terminou")
    monkeypatch.setattr(rodar.subprocess, "run", lambda comando, **_: pedidos.append(comando) or morta)
    nomes = ("servico-reinicia", "instala-e-desinstala", "passo-61-pacote-e-controle-no-radio")
    relatos = rodar.rodar_na_vm([rodar.CENARIOS / f"{n}.json" for n in nomes], 2, tmp_path)
    assert [r["estado"] for r in relatos] == [NAO_MEDIDO] * 6
    assert "124" in relatos[0]["nota"]
    assert [("BANCADA_NUA=1" in p, sum(x.endswith(".json") for x in p)) for p in pedidos] == [
        (False, 1), (True, 1), (True, 1), (False, 1), (False, 1)]
    monkeypatch.setattr(rodar, "lados_de", lambda cenario: {"depois": cenario, "antes": cenario})
    relatos = rodar.rodar_na_vm([rodar.CENARIOS / f"{nomes[0]}.json"], 1, tmp_path)
    assert [(r["lado"], r["estado"]) for r in relatos] == [("depois", NAO_MEDIDO), ("antes", NAO_MEDIDO)]


def test_casa_os_cenarios_se_leem_e_a_cura_existe() -> None:
    for caminho in rodar.CENARIOS.glob("*.json"):
        cenario = ler_cenario(caminho)
        assert cenario.id == caminho.stem
        for passo in (i for lado in contrato.lados_de(cenario).values() for i in lado.roteiro
                      if getattr(i, "faz", "") == "casa.arranca"):
            arquivo, de, _ = casa.a_cura(passo.valores)
            assert de in (CASA_RAIZ / arquivo).read_text()
    assert not rodar.juntar().faltam
    assert pedidos.manifesto([])["modos_de_aba"]


def test_o_cenario_sem_a_cura_nao_pede_ausencia_onde_so_a_espera_marcada_le() -> None:
    cegas = []
    for caminho in CENARIOS.glob("*.json"):
        lado = contrato.lados_de(ler_cenario(caminho)).get(contrato.ANTES)
        esperas = [i for i in lado.roteiro if isinstance(i, Espera)] if lado else []
        for e in (e for e in esperas if e.ausente and not e.morde):
            outras = [o for o in esperas if o is not e and o.canal == e.canal and (None in (e.em, o.em) or o.em == e.em)]
            if any(o.morde for o in outras) and not any(o.morde == o.ausente for o in outras):
                cegas.append((caminho.stem, e.canal, e.em))
    assert not cegas


def test_casa_so_mexe_na_vm_e_a_cura_volta(tmp_path: Path, monkeypatch: Any) -> None:
    feitos: list = []
    monkeypatch.setattr(casa, "do_servico", lambda *comando, **_: feitos.append(comando))
    with pytest.raises(RuntimeError, match="dentro da máquina virtual"):
        casa.Casa().fazer(Passo("servico.sobe"))
    assert feitos == []
    for guiao in ("casa.sh", "produto.sh"):
        linhas = (CASA_RAIZ / "scripts/bancada/dentro_da_vm" / guiao).read_text().splitlines()
        assert linhas[2].startswith("grep -q virtme /proc/cmdline || {") and linhas[2].endswith("exit 97; }")
    alvo, lar, som = tmp_path / "a.py", tmp_path / "lar", tmp_path / casa.REGRAS_DO_SOM
    alvo.write_text("cura()\ncura()\n")
    nos = [["Controle (Hefesto P1)"], []]
    for nome, valor in {"RAIZ": tmp_path, "LAR": lar, "exigir_a_vm": lambda: None,
                        "rodar": lambda *_, **__: "", "nomes_dos_nos": lambda: nos.pop(0)}.items():
        monkeypatch.setattr(casa, nome, valor)
    (tmp_path / "scripts").mkdir()
    shutil.copy(CASA_RAIZ / casa.INSTALADOR_DO_SOM, tmp_path / casa.INSTALADOR_DO_SOM)
    monkeypatch.setenv("HEFESTO_WIREPLUMBER_SISTEMA", str(tmp_path / "sem-wireplumber"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "outro"))
    roteiro = "hefesto-quem-ve-o-que.lua"
    regras = {f"{n}.conf": f".config/wireplumber/wireplumber.conf.d/{n}.conf" for n in (
        "51-hefesto-dualsense-no-default-source", "54-hefesto-dualsense-alto-falante-nunca-dorme", "55-hefesto-quem-ve-o-que")}
    regras[roteiro] = f".local/share/wireplumber/scripts/{roteiro}"
    fora = "53-hefesto-dualsense-disable-output.conf"
    for copia in (som / fora, *(som / n for n in regras),
                  *(lar / n for n in regras.values())):
        copia.parent.mkdir(parents=True, exist_ok=True)
        copia.write_text("prioridade = 50")
    peca = casa.Casa()
    peca._montada = True
    peca.fazer(Passo("casa.arranca", valores={"arquivo": "a.py", "de": "cura()", "para": "pass"}))
    for nome in (fora, *regras):
        peca.fazer(Passo("casa.arranca", valores={"arquivo": f"{casa.REGRAS_DO_SOM}/{nome}", "de": " = 50", "para": ""}))
    assert alvo.read_text() == "pass\ncura()\n"
    assert {n: (lar / onde).read_text() for n, onde in regras.items()} == dict.fromkeys(regras, "prioridade")
    assert sum(x.is_file() for x in lar.rglob("*")) == len(regras) and not (tmp_path / "outro").exists()
    (sai := lar / ".config/autostart/a").parent.mkdir()
    sai.write_text("")
    peca.desmontar()
    assert (alvo.read_text(), nos) == ("cura()\ncura()\n", [])
    assert {x.read_text() for pasta in ("assets", "lar") for x in (tmp_path / pasta).rglob("*") if x.is_file()} == {"prioridade = 50"}
    assert ("stop", *casa.DO_SOM) in feitos
    with pytest.raises(ValueError, match="fora da árvore"):
        casa.arrancar(tmp_path, {"arquivo": "../fora.py", "de": "a", "para": "b"})
    (tmp_path / casa.INSTALADOR_DO_SOM).write_text(f"#!/bin/bash\n_wp_forma() {{ :; }}\ntouch {tmp_path}/rodou\n")
    with pytest.raises(ValueError, match="substring"):
        casa.arrancar(tmp_path, {"arquivo": f"{casa.REGRAS_DO_SOM}/{roteiro}", "de": " = 50", "para": ""})
    assert (som / roteiro).read_text() == "prioridade = 50" and not (tmp_path / "rodou").exists()


def test_casa_o_boot_de_toda_maquina_nao_traz_o_mapa_que_o_depmod_nao_le(tmp_path: Path) -> None:
    casa_sh = (CASA_RAIZ / "scripts/bancada/dentro_da_vm/casa.sh").read_text()
    trecho = casa_sh[casa_sh.index('if [ "${BANCADA_NUA:-}" = 1 ]'):casa_sh.index('echo "$QUEM:x')]
    (do_pc := tmp_path / "pc").mkdir()
    for nome in ("config-k", "System.map-k"):
        (do_pc / nome).write_text("a")
    trecho = trecho.replace("/tmp/boot", f"{tmp_path}/novo").replace(" /boot", f" {do_pc}")
    feito = subprocess.run(["bash", "-euc", f"uname() {{ echo k; }}\nmount() {{ echo $*; }}\n{trecho}"], text=True,
                           env={"PATH": "/usr/bin:/bin"}, capture_output=True, check=True, timeout=10)
    assert feito.stdout == f"--bind {tmp_path}/novo {do_pc}\n"
    assert [x.name for x in (tmp_path / "novo").iterdir()] == ["config-k"]


def test_casa_o_pacote_que_nao_poe_o_modulo_da_arvore_falha_com_o_que_o_dpkg_disse(tmp_path: Path, monkeypatch: Any) -> None:
    (tmp_path / contrato.MODULOS_DA_ARVORE).write_text("hid_nintendo\tBBB\t\nusb_f_hid\tAAA\t\n")
    monkeypatch.setenv("BANCADA_SAIDA", str(tmp_path))
    monkeypatch.setattr(extra, "OBRA", tmp_path / "obra")
    monkeypatch.setattr(extra, "NO_CAMINHO", ())
    monkeypatch.setattr(extra.shutil, "copytree", lambda *_, **__: (tmp_path / "obra").mkdir())
    monkeypatch.setattr(extra.subprocess, "run", lambda *_, **__: SimpleNamespace(returncode=0))
    monkeypatch.setattr(extra.Path, "mkdir", lambda *_, **__: None)
    monkeypatch.setattr(casa, "do_servico", lambda *_, **__: "")
    for soma in ("AAA", "CCC", ""):
        monkeypatch.setattr(casa, "rodar", lambda *c, soma=soma, **_: {
            "modinfo": f"{soma}\n", "sh": "depmod...(bad exit status: 1)"}.get(c[0], ""))
        with contextlib.nullcontext() if soma == "AAA" else pytest.raises(RuntimeError, match=r"o da árvore é AAA: .*bad exit"):
            extra.PacoteDebian().instalar()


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


@pytest.mark.parametrize("trava", [False, True])
def test_a_maquina_nua_tira_o_produto_herdado_antes_do_retrato_de_partida(
        tmp_path: Path, monkeypatch: Any, capsys: Any, trava: bool) -> None:
    disco, arvore, rodar_mesmo = tmp_path / "disco", tmp_path / "arvore", casa.rodar
    (lista := arvore / casa.LISTA_DO_PRODUTO).parent.mkdir(parents=True)
    do_produto = [disco / x for x in ("conf.d/a b.conf", "dispatcher.d/90", "so-do-install", "vazia")]
    lista.write_text("ROOT_PELO_RECIBO=(" + " ".join(f"'{x}'" for x in do_produto) + ")")
    for nome in ("conf.d/a b.conf", "dispatcher.d/90", "do-pc"):
        (disco / nome).parent.mkdir(parents=True, exist_ok=True)
        (disco / nome).write_text("a")
    do_produto.pop().mkdir()

    def o_par(gesto: str, *_: Any) -> str:
        for x in do_produto:
            x.write_text("b") if gesto == "maquina.instala" else x.unlink(missing_ok=True)
        return ""

    for nome, valor in {"RAIZ": arvore, "exigir_a_vm": lambda: None, "o_par": o_par, "retrato": lambda _: retrato.da_pasta(disco, ""),
                        "rodar": lambda *c, **k: "active" if (trava and c[0] == "rm") or c[0] not in ("rm", "bash") else rodar_mesmo(*c, **k)}.items():
        monkeypatch.setattr(casa, nome, valor)
    for nome in ("antes", "mudou", "guardou", "dito"):
        monkeypatch.setattr(casa.Disco, nome, type(getattr(casa.Disco, nome))())
    for nome, valor in {"BANCADA_NA_VM": "1", "BANCADA_SAIDA": str(tmp_path), "BANCADA_NUA": "1"}.items():
        monkeypatch.setenv(nome, valor)
    conta = [Espera("maquina.arquivos", igual=n, ate_s=0) for n in (3, 0)]
    cena = _contrato_cena(Passo("maquina.instala"), conta[0], Passo("maquina.desinstala"), conta[1], nivel="kernel")
    olho = casa.OlhoDaCasa()
    for nome in ("comecar", "diario"):
        monkeypatch.setattr(olho, nome, lambda *_: "")
    relato = rodar.relatar(cena, rodar.Pecas([casa.Casa()], [olho]))
    rodar.dizer(relato)
    if trava:
        assert relato["estado"] == NAO_MEDIDO and str(do_produto[0]) in relato["esperas"][0]["porque"]
        return
    assert (relato["estado"], [e["visto"][-1]["valor"] for e in relato["esperas"]]) == (PASSOU, [3, 0])
    assert relato["herdados"] == "2" and "herdados   2 " in capsys.readouterr().out
    assert (disco / "do-pc").is_file()


CASA_SETE = 'echo 7 > "$SAIDA/rc"'


def _casa_a_corrida(tmp_path: Path, vng: str, raiz: str = "", teto: str = "2") -> tuple[Path, Path, dict[str, Any]]:
    lar, bins, fora = (tmp_path / x for x in ("lar", "bin", "fora"))
    arvore = tmp_path / f"bloco{os.getpid()}"
    bloco = lar / f".cache/hefesto-bancada/{arvore.name}-{hashlib.sha256(str(arvore).encode()).hexdigest()[:8]}"
    for pasta in (arvore, bins, fora / "usr", bloco / "raiz"):
        pasta.mkdir(parents=True)
    confere = "" if raiz == "pacote" else '[ "$1" = -c ] && exit 0; '
    for qual, corpo in {
        "ssh": 'while [ "$1" = -o ]; do shift 2; done; shift; cd "$HOME"; [ "$1" = "${1#bash}" ] && exec bash -c "$1"; exec $1', "rsync": "",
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
    assert ("outra corrida desta pasta" in feito.stderr) is (raiz == "vez")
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
    assert (bloco.parent / f"{bloco.name}.saida" / rodar.KERNEL).read_text() == f"{os.uname().release}\n"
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
        (tmp_path / rodar.KERNEL).write_text("7.2.15-1+x\n")
    for nome, valor in {"BANCADA_NA_VM": "1", "BANCADA_SAIDA": str(tmp_path), "BANCADA_NUA": nua}.items():
        monkeypatch.setenv(nome, valor)
    monkeypatch.setattr(rodar, "MODULOS_DO_KERNEL", tmp_path / "sys")
    olho = _ContratoOlho()
    olho.ler = lambda *_: [Leitura("jogo.botao", 1, "cross", 0.0)]
    relato = rodar.relatar(_contrato_cena(Espera("jogo.botao", 1, "cross"), nivel="kernel"), rodar.Pecas([], [olho]))
    assert (relato["estado"], relato["nota"]) == ((NAO_MEDIDO, motivo) if motivo else (PASSOU, ""))
    rodar.dizer(relato)
    somas = {relato["cenario"]: "s"}
    (recibo,) = rodar.recibos_de([relato], somas, _ReciboProduto(), "2026-12-26")
    onde, deste = recibo["onde"], replace(_contrato_cena(), mesa=(Aparelho(1, "cabo"),))
    conferido = {**recibo, "lado": contrato.APARELHO, "estado": "passou", "voltas": "3", "produto": contrato.soma_do_modelo(), "firmware": "1", "kernel": "7.2.15-1+x"}
    recibos = {(relato["cenario"], lado): dito for lado, dito in (("depois", recibo), (contrato.APARELHO, conferido))}
    assert recibo["kernel"] == ("" if lista is None else "7.2.15-1+x")
    assert [fiel for fiel, _ in mapa.conferencias_de(recibos, somas, [deste]).values()] == [lista is not None]
    if lista is not None:
        assert "usb_f_hid AAA" in (dito := capsys.readouterr().out) and "Modelo X 15-52" in dito
        de_fora = "" if lista.startswith("usb_f_hid\tAAA") else rodar.DE_FORA
        assert onde == f"máquina virtual no Modelo X 15-52 (usb_f_hid AAA{de_fora})"


def test_casa_o_recibo_diz_quando_nenhum_modulo_da_casa_entrou(tmp_path: Path) -> None:
    relatos = [_recibo_relato("novo", PASSOU, modulos={}, notebook="N 1"), _recibo_relato("velho", PASSOU),
               _recibo_relato("so-modulo", PASSOU, modulos={}), _recibo_relato("so-notebook", PASSOU, notebook="N 1"),
               _recibo_relato("daqui", PASSOU, nivel="simulado")]
    somas = {r["cenario"]: "s" for r in relatos}
    recibos = contrato.guardar_recibos(rodar.recibos_de(relatos * 3, somas, _ReciboProduto(), "2026-12-26"), tmp_path / "r")
    assert recibos["novo", "depois"]["onde"] == f"máquina virtual no N 1 ({rodar.SEM_MODULO})"
    assert [nome for nome, _ in contrato.sem_modulo_dito(recibos)] == ["so-modulo", "so-notebook", "velho"]
    assert sorted(nome for nome, _ in contrato.a_promover(recibos, {}, somas, _ReciboProduto())) == ["daqui", "novo"]
    assert sorted(mapa.corridas_de(recibos, somas)) == ["daqui", "novo"]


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


@pytest.mark.parametrize(("morta", "rc", "diz"), [
    ("flock", 75, "pc não respondeu ao pedido da vez; nada rodou"), ("bash -s", 255, "é de outra corrida; não veio"),
    ("grep -qsx", 7, "a saída não veio de pc")])
def test_casa_a_conexao_morta_com_o_notebook_nao_prende_a_corrida(tmp_path: Path, morta: str, rc: int, diz: str) -> None:
    lar, _, corrida = _casa_a_corrida(tmp_path, CASA_SETE)
    duble, guarda = tmp_path / "bin/ssh", "BatchMode=yes ConnectTimeout=10 ServerAliveInterval=15 ServerAliveCountMax=4"
    (tmp_path / "bin/rsync").write_text('#!/bin/bash\n$RSYNC_RSH pc true\n')
    duble.write_text(f"""#!/bin/bash
echo "$*" >> "$HOME/ssh"
intervalo=$(grep -oP 'ServerAliveInterval=\\K\\d+' <<<"$*") vezes=$(grep -oP 'ServerAliveCountMax=\\K\\d+' <<<"$*")
case "$*" in *"{morta}"*) sleep "$((${{intervalo:-900}} * ${{vezes:-1}} / 60))"; exit 255 ;; esac
{duble.read_text()}""")
    corrida["env"] |= {"BANCADA_ONDE": "pc", "BANCADA_TRAZER": str(tmp_path / "trazido")}
    feito = subprocess.run(**corrida, check=False, timeout=12)
    chamadas = (lar / "ssh").read_text().splitlines()
    assert feito.returncode == rc and any(morta in x for x in chamadas), feito.stderr
    assert feito.stderr.strip().endswith(diz)
    assert [x for x in chamadas if not x.replace("-o ", "").startswith(f"{guarda} pc ")] == []


@pytest.mark.parametrize(("onde", "jogo"), [("aqui", "0"), ("", "1")])
def test_casa_sem_notebook_a_maquina_sobe_no_proprio_pc(tmp_path: Path, onde: str, jogo: str) -> None:
    lar, bloco, corrida = _casa_a_corrida(tmp_path, f"stty -echo && env > ambiente && taskset -cp $$ > presa && {CASA_SETE}")
    (tmp_path / "bin/script").unlink()
    (tmp_path / "bin/ssh").write_text('#!/bin/bash\necho "$@" >> "$HOME/ssh"\nexit 255\n')
    (tmp_path / "bin/rsync").write_text('#!/bin/bash\nexec /usr/bin/rsync "$@"\n')
    (Path(corrida["args"][2]) / "fonte").write_text("a árvore")
    (tmp_path / "fila.py").write_text(
        "import subprocess, sys\nsys.exit(213 if sys.argv[1] == 'escolher' else subprocess.call(sys.argv[sys.argv.index('--') + 1:]))")
    nucleo = str(max(os.sched_getaffinity(0)))
    (tmp_path / "quatro-nucleos.sh").write_text(f'NUCLEOS_COM_JOGO="${{NUCLEOS_COM_JOGO:-{nucleo}}}"\nexit 9\n')
    corrida["env"] |= {"BANCADA_ONDE": onde, "JOGO_ABERTO": jogo, "BANCADA_TRAZER": str(tmp_path / "trazido"), "PYTHONPATH": "de-quem-pede"}
    feito = subprocess.run(**corrida, check=False, timeout=20)
    assert feito.returncode == 7 and not (lar / "ssh").exists(), feito.stderr
    assert (bloco / "arvore/fonte").read_text() == "a árvore"
    assert (tmp_path / "trazido/rc").read_text() == "7\n"
    assert ((lar / "presa").read_text().split()[-1] == nucleo) is (jogo == "1")
    assert "de-quem-pede" not in (lar / "ambiente").read_text()
    (tmp_path / "quatro-nucleos.sh").write_text("NUCLEOS_COM_JOGO=nenhum\n")
    feito = subprocess.run(**corrida, check=False, timeout=20)
    assert (feito.returncode, "presa aos núcleos" in feito.stderr) == ((75, True) if jogo == "1" else (7, False)), feito.stderr


def test_casa_a_maquina_do_proprio_pc_sai_quando_quem_pediu_some(tmp_path: Path) -> None:
    lar, _, corrida = _casa_a_corrida(tmp_path, 'echo $$ > pid; exec sleep 30', teto="25")
    adota = ("import ctypes, os, subprocess, sys\nctypes.CDLL(None).prctl(36, 1)\n"
             "print(subprocess.Popen(sys.argv[1:], stdout=2).pid, flush=True)\nwhile True: os.wait()")
    corrida["args"] = [sys.executable, "-c", adota, *corrida["args"]]
    with subprocess.Popen(**corrida) as familia:
        pedido = int(familia.stdout.readline())
        casa.esperar(lambda: (lar / "pid").is_file() and (lar / "pid").read_text().strip() != "", 15, "a máquina de mentira")
        os.kill(pedido, 9)
        assert "ChildProcessError" in familia.communicate(timeout=10)[1]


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




def test_casa_a_espera_separa_o_controle_e_o_campo_no_diario_e_no_registro(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def linha(s: float, texto: str) -> str:
        return json.dumps({"__CURSOR": str(s), "__MONOTONIC_TIMESTAMP": str(int(s * 1e6)), "MESSAGE": texto})

    def borda(mono: float, estimulo: str, em: int | None, **valores: str) -> str:
        return json.dumps({"v": 1, "tipo": "borda", "mono": mono, "estimulo": estimulo, "em": em, "valores": valores,
                           "origem": "fora"}) + "\n"

    hora, um, dois = "2026-12-28T10:00:00 [info     ] ", *map(ct.endereco_do_lugar, (1, 2))
    diario = [linha(5, f"{hora}controller_connected transport=usb uniq={dois}"),
              linha(11, f"{hora}controller_connected transport=usb uniq={um}"),
              linha(12, f"{hora}controller_connected transport=bt uniq={dois.upper()} vezes=2"), linha(13, "Traceback solto")]
    registro = tmp_path / "estimulos.jsonl"
    registro.with_name("estimulos.jsonl.1").write_text(borda(5, "controle.sai", 2) + borda(11, "controle.sai", 1))
    registro.write_text(json.dumps({"tipo": "foto", "mono": 11}) + "\n" + borda(12, "controle.volta", 2, transporte="radio")
                        + borda(12, "controle.volta", 1, transporte="cabo") + borda(13, "controle.sai", None) + '{"tipo": "bo')
    monkeypatch.setattr(casa, "exigir_a_vm", lambda: None)
    monkeypatch.setattr(casa, "rodar", lambda *pede, **_: "\n".join(diario) if "--after-cursor" not in pede else "")
    monkeypatch.setattr(casa, "REGISTRO", registro)
    olho, agora = casa.OlhoDaCasa(), [10.0]
    ensaio = rodar.Ensaio(_contrato_cena(), rodar.Pecas([], [olho]), lambda: agora[0],
                          lambda quanto: agora.__setitem__(0, agora[0] + quanto), lambda: [])

    def estado(canal: str, em: int | None, igual: str, **campos: Any) -> str:
        return ensaio._esperar(Espera(canal, em, igual, ate_s=0.1, campos=campos), 10.0).estado

    for canal, volta, fio, do_um, do_dois in (("unidade.diario", "controller_connected", "transport", "usb", "bt"),
                                              ("servico.estimulo", "controle.volta", "transporte", "cabo", "radio")):
        assert estado(canal, 1, volta, **{fio: do_um}) == estado(canal, 2, volta, **{fio: do_dois}) == PASSOU
        assert estado(canal, 1, volta, **{fio: do_dois}) == estado(canal, 2, volta, **{fio: do_um}) == REPROVOU
        assert estado(canal, None, volta, **{fio: do_um}) == estado(canal, None, volta, **{fio: do_dois}) == PASSOU
        assert estado(canal, 3, volta) == estado(canal, None, volta, nada=1) == REPROVOU
    assert estado("unidade.diario", 2, "controller_connected", vezes=2) == estado("unidade.nivel", 2, "info") == PASSOU
    assert estado("servico.estimulo", 1, "controle.sai", origem="fora") == PASSOU == estado("servico.estimulo", None, "controle.sai")
    assert estado("servico.estimulo", 2, "controle.sai") == REPROVOU
    assert [x.valor for x in olho.ler("unidade.diario", None, 0.0)] == ["controller_connected"] * 3
    olho.parar()
    assert olho._lidas == []
    dita = asdict(Espera("servico.estimulo", 2, "controle.volta", campos={"transporte": "radio"}))
    assert rodar.a_condicao(dita) == "servico.estimulo (controle 2) = 'controle.volta' transporte='radio'"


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
        def ler(self, canal, em, desde):
            return [Leitura(canal, 1, "x", desde, {"fio": "usb"})] if em in (None, 1) else []

    def juizos(*esperas):
        olho = SoOLugarUm()
        return [j.estado for j in rodar.Ensaio(_contrato_cena(*esperas), rodar.Pecas([], [olho]), lambda: olho.agora, olho.dormir).rodar()]

    vi, nao_veio, em_nenhum = Espera("jogo.botao", 1), Espera("jogo.botao", 2, ausente=True), Espera("jogo.botao", igual="y", ausente=True)
    assert juizos(vi, nao_veio) == [PASSOU, NAO_MEDIDO]
    assert _contrato_faz(_contrato_cena(nao_veio), _ContratoMao()).porque.endswith("no lugar 2")
    assert juizos(nao_veio, vi) == [NAO_MEDIDO, PASSOU]
    assert juizos(vi, em_nenhum) == [PASSOU, PASSOU]
    for quem in (1, None):
        assert juizos(*(Espera("jogo.botao", quem, ausente=True, campos={c: "bt"}) for c in ("fio", "foi"))) == [PASSOU, NAO_MEDIDO]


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
    (REPROVOU, PASSOU, True, True, rodar.MORDEU), (PASSOU, PASSOU, True, True, rodar.NAO_REPRODUZ),
    (PASSOU, REPROVOU, False, True, rodar.MORDEU), (PASSOU, REPROVOU, True, True, REPROVOU),
    (REPROVOU, REPROVOU, True, True, REPROVOU), (NAO_MEDIDO, PASSOU, True, True, NAO_MEDIDO),
    (REPROVOU, PASSOU, True, False, ABERTO), (PASSOU, PASSOU, False, False, REPROVOU),
    (PASSOU, REPROVOU, False, False, ABERTO),
])
def test_contrato_o_defeito_aberto_acusa_quando_some(alvo: str, resto: str, marca: bool, arranca: bool, estado: str) -> None:
    juizos = [Veredito(Espera("resto"), resto), Veredito(Espera("alvo", morde=marca), alvo, porque="x")]
    cena = _contrato_cena(*[Passo("casa.arranca")] * arranca, juizos[0].espera, reproduz="O-DEFEITO-01")
    (lado,) = contrato.lados_de(cena)
    assert lado == ("antes" if arranca else "depois")
    assert rodar.o_estado(cena, juizos, lado)[0] == estado
    assert rodar.PIOR[-1] == REPROVOU and set(rodar.PIOR) == rodar.SAIDA.keys() == rodar.DITO.keys()
    assert (rodar.SAIDA[ABERTO], rodar.SAIDA[rodar.MORDEU], rodar.SAIDA[rodar.NAO_REPRODUZ]) == (0, 0, 1)


CONTRATO_GUARDA = {"ficha": "f", "o_que": "a cura do som"}


@pytest.fixture
def contrato_ficha(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(contrato, "RAIZ", tmp_path)
    (ficha := tmp_path / contrato.FICHAS / "f.json").parent.mkdir(parents=True)
    ficha.write_text(json.dumps({"mordidas": [{"o_que": "a cura do som", "arquivo": "src/x.py", "de": "a", "para": "b"}]}))


def _contrato_guarda(tmp_path: Path, *esperas: dict[str, Any], **mais: Any) -> Path:
    cru = {"id": "c", "prova": ["x"], "nivel": "simulado", "mesa": [], "guarda": [CONTRATO_GUARDA],
           "roteiro": [{"faz": "controle.botao", "em": 1}, *esperas]}
    (tmp_path / "c.json").write_text(json.dumps(cru | mais), encoding="utf-8")
    return tmp_path / "c.json"


@pytest.mark.parametrize(("marcada", "outra", "antes", "nota"), [
    ("sem a cura", "x", "mordeu", "a cura do som, em «jogo.botao»"), ("x", "x", "nao_reproduz", "passou em tudo"),
    ("sem a cura", "sem a cura", "reprovou", "fora da espera"), (None, "x", "nao_medido", "não se mediu")])
def test_contrato_a_guarda_roda_os_dois_lados_do_mesmo_roteiro(
        tmp_path: Path, monkeypatch: Any, contrato_ficha: None, marcada: str | None, outra: str, antes: str, nota: str) -> None:
    maos: list[_ContratoMao] = []

    class Olho(_ContratoOlho):
        canais = frozenset({"jogo.botao", "jogo.eixo", "unidade.vidas"})

        def ler(self, canal: str, em: int | None, desde: float) -> list[Leitura]:
            if canal == "unidade.vidas":
                return [Leitura(canal, em, 2, 0.0)]
            sem_a_cura = {"jogo.botao": marcada, "jogo.eixo": outra}[canal] if "casa.arranca" in maos[-1].feitos else "x"
            if sem_a_cura is None:
                raise OSError("o olho caiu")
            return [Leitura(canal, em, sem_a_cura, 0.0)]

    def juntar() -> Any:
        maos.append(_ContratoMao())
        return rodar.Pecas(maos[-1:], [Olho()])

    monkeypatch.setattr(_ContratoMao, "gestos", frozenset({"controle.botao", "casa.arranca", "servico.reinicia", "tempo.passa"}))
    monkeypatch.setattr(rodar, "juntar", juntar)
    caminho = _contrato_guarda(tmp_path, {"canal": "jogo.botao", "igual": "x", "ate_s": 0, "morde": True},
                               {"canal": "jogo.eixo", "igual": "x", "ate_s": 0})
    relatos = rodar.rodar_aqui([caminho], 2, tmp_path / "r.jsonl")
    assert [(r["lado"], r["estado"]) for r in relatos] == [("depois", PASSOU)] * 2 + [("antes", antes)] * 2
    assert nota in relatos[-1]["nota"]
    assert {(c["lado"], c["voltas"]) for c in rodar.fechar(relatos)["corridas"]} == {("depois", 2), ("antes", 2)}
    assert maos[-1].feitos == ["casa.arranca", "servico.reinicia", "tempo.passa", *maos[0].feitos]


def test_contrato_a_receita_do_lado_de_antes(tmp_path: Path, contrato_ficha: None) -> None:
    def antes(cura: str, *roteiro: Passo) -> list[str]:
        cena = _contrato_cena(*roteiro, Espera("x"))
        lado = contrato.sem_as_curas(cena, [{"arquivo": cura, "de": "a", "para": "b"}] * 2)
        assert lado.roteiro[len(lado.roteiro) - len(cena.roteiro):] == cena.roteiro
        return [i.faz if isinstance(i, Passo) else i.canal for i in lado.roteiro[:-len(cena.roteiro)]]

    reinicia = ["casa.arranca", "casa.arranca", "servico.reinicia", "unidade.vidas"]
    assert antes("src/x.py") == [*reinicia, "tempo.passa"]
    for regra in ("54.conf", "quem-ve.lua"):
        assert antes(f"{contrato.REGRAS_DO_SOM}/{regra}") == [*reinicia, "som.reinicia", "tempo.passa"]
    assert antes("src/x.py", Passo("servico.sobe")) == ["casa.arranca", "casa.arranca"]
    so_um = _contrato_guarda(tmp_path, {"canal": "x", "ate_s": 5, "morde": True})
    cena = ler_cenario(so_um)
    assert rodar.o_teto_s([cena], 1) > rodar.o_teto_s([replace(cena, guarda=())] * 2, 1)


def test_contrato_o_cenario_antigo_que_arranca_a_cura_corre_so_o_lado_de_antes() -> None:
    lados = {a.stem: [*contrato.lados_de(cena)] for a in rodar.CENARIOS.glob("*.json")
             if contrato.arranca_a_cura(cena := ler_cenario(a))}
    assert [nome for nome, corre in lados.items() if corre != ["antes"]] == ["passo-12-subir-a-forca-nao-corta"]
    assert lados["passo-12-subir-a-forca-nao-corta"] == ["depois"] and len(lados) > 1


def test_contrato_o_veredito_que_muda_entre_as_vezes_reprova() -> None:
    fechado = rodar.fechar([{"cenario": "a", "estado": e} for e in (PASSOU, NAO_MEDIDO, PASSOU)])
    assert (fechado["estado"], fechado["instaveis"]) == (REPROVOU, [("a", "depois")])
    assert rodar.SAIDA[rodar.fechar([])["estado"]] == 3
    engasgo = {"cenario": "a", "estado": NAO_MEDIDO, "esperas": [{"porque": f"{rodar.ENGASGOU}: 40%"}]}
    for outros, estado in (([PASSOU], NAO_MEDIDO), ([PASSOU, REPROVOU], REPROVOU)):
        fechado = rodar.fechar([{"cenario": "a", "estado": e} for e in outros] + [engasgo])
        assert (fechado["estado"], fechado["instaveis"]) == (estado, [("a", "depois")] * (len(outros) - 1))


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
        feito = rodar.sem_engasgo(_contrato_cena(CONTRATO_APERTA), "depois")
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
    ({"guarda": [{"ficha": "nao-ha", "o_que": "x"}]}, "mordida que não existe"),
    ({"guarda": [{"ficha": "f", "o_que": "não há"}]}, "mordida que não existe"),
    ({"guarda": [{"ficha": "f"}]}, "«ficha» e «o_que»"), ({"guarda": [CONTRATO_GUARDA]}, "pede «morde»"),
    ({"guarda": [CONTRATO_GUARDA], "reproduz": "X-01"}, "não anda com «reproduz»"),
    ({"guarda": [CONTRATO_GUARDA], "roteiro": [{"faz": "casa.arranca"}, {"canal": "x"}]}, "nem com «casa.arranca»"),
    ({"guarda": [CONTRATO_GUARDA], "roteiro": [{"faz": "maquina.instala"}, {"canal": "x", "morde": True}]}, "não anda com o install"),
    ({"guarda": [CONTRATO_GUARDA], "roteiro": [{"faz": "pacote.instala"}, {"canal": "x", "morde": True}]}, "não anda com o install"),
])
def test_contrato_o_cenario_com_chave_a_mais_ou_a_menos_e_recusado(
        tmp_path: Path, contrato_ficha: None, mais: dict, motivo: str) -> None:
    cru = {"id": "c", "prova": ["x"], "nivel": "simulado", "mesa": [], "roteiro": [{"canal": "x"}]}
    (tmp_path / "c.json").write_text(json.dumps(cru | mais))
    with pytest.raises(ValueError, match=motivo):
        ler_cenario(tmp_path / "c.json")


@pytest.mark.parametrize(("espera", "motivo"), [
    ({"canal": "ipc.modo", "campos": {"a": 1}}, "«ipc.modo» não devolve «campos»"),
    ({"canal": "unidade.diario", "campos": {}}, "ao menos um campo"), ({"canal": "servico.estimulo", "campos": "a"}, "ao menos um campo")])
def test_contrato_os_campos_so_se_pedem_ao_canal_que_os_devolve(tmp_path: Path, espera: dict[str, Any], motivo: str) -> None:
    def le(espera: dict[str, Any]) -> Any:
        (tmp_path / "c.json").write_text(json.dumps({"id": "c", "prova": ["x"], "nivel": "simulado", "mesa": [], "roteiro": [espera]}))
        return ler_cenario(tmp_path / "c.json").roteiro[0]

    with pytest.raises(ValueError, match=motivo):
        le(espera)
    assert all(le({"canal": canal, "campos": {"a": 1}}).campos == {"a": 1} for canal in contrato.COM_CAMPOS)
    assert casa.OlhoDaCasa.canais >= contrato.COM_CAMPOS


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


def test_contrato_a_peca_se_acha_pela_pasta_no_corredor_e_no_mapa(tmp_path: Path, monkeypatch: Any) -> None:
    hoje, no_mapa = rodar.juntar(), mapa.pecas()
    assert pecas.as_pecas()[0] == "casa" and pecas.as_pecas()[-1].startswith("extra_")
    assert {g for x in hoje.estimulos for g in x.gestos} == no_mapa.gestos >= {"servico.sobe", "ar.sobe", "controle.botao"}
    assert {c for x in hoje.observadores for c in x.canais} == no_mapa.canais
    (tmp_path / "fingida.py").write_text("class E:\n    gestos = canais = frozenset({'a.faz'})\n\n\nESTIMULOS = (E,)\n"
                                         "OBSERVADORES: tuple = (E,)\n", encoding="utf-8")
    (tmp_path / "outra.py").write_text("from x import ESTIMULOS\nraise RuntimeError\n", encoding="utf-8")
    monkeypatch.setattr("bancada.__path__", [str(tmp_path)])
    monkeypatch.setattr(pecas, "PASTA", tmp_path)
    achadas = rodar.juntar()
    monkeypatch.delitem(sys.modules, "bancada.fingida")
    assert [x.gestos for x in achadas.estimulos] == [x.canais for x in achadas.observadores] == [mapa.pecas(tmp_path).gestos]
    assert not achadas.faltam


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
    monkeypatch.setattr(extra.casa, "na_vm", lambda: True)
    monkeypatch.setenv("HEFESTO_PY", "/outro")
    comando, ambiente = extra.a_janela(Cenario("x", ("roteiro-3",), "simulado", mesa, ()), "letreiro", tmp_path)
    assert ambiente["__EGL_VENDOR_LIBRARY_FILENAMES"] == extra.tela.EGL_DO_MESA
    assert comando[:2] == ["bash", str(extra.tela.RODAR)]
    assert (ambiente["BANCADA_MEDIDA"], ambiente["HEFESTO_PY"]) == ("letreiro", sys.executable)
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


def test_bancada_proton_a_muda_e_a_que_nao_toca_com_qualquer_nome(tmp_path: Path, monkeypatch: Any) -> None:
    sonda = (CASA_RAIZ / "assets/sonda-proton/toque.c").read_text(encoding="utf-8")
    assert "DualSense" not in sonda and "Alto-falante" not in sonda
    caderno = tmp_path / "toque-1.txt"
    saidas = [("Alto-falante", -1, "00000000", 9), ("Pad", 1, "00000000", 9), ("Pad", 1, "00000000", 0),
              ("Outra", -1, "8889000f", 0)]
    linhas = [{"prova": "saida", "nome": n, "controle": c} for n, c, _e, _a in saidas]
    linhas += [{"prova": "toque", "id": n, "erro": e, "andou": a} for n, _c, e, a in saidas]
    linhas.append({"prova": "toque", "id": "", "erro": "80004002", "andou": 0})
    assert proton.as_do_controle(linhas) == 2
    monkeypatch.setattr(proton, "rodar", lambda *_a, **_k: "")
    for fim, mudas in (((), []), (({"prova": "fim"},), [2])):
        proton.LIDO.clear()
        caderno.write_text("".join(json.dumps(x) + "\n" for x in (*linhas, *fim)), encoding="utf-8")
        toca = proton.TocaPeloProton()
        toca._saida, toca._caderno = tmp_path, caderno
        toca._filho = SimpleNamespace(poll=lambda: 0, wait=lambda _s: 0)
        toca._fechar()
        assert [x.valor for x in proton.OuveOProton().ler("proton.mudas", None, 0.0)] == mudas
        assert proton.LIDO["proton.sem_erro", None][0] == 2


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


def _m2_no(lugar: int) -> str:
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import marca_do_aparelho

    return f"alsa_output.x_HEFESTO{marca_do_aparelho(ct.endereco_na_mesa(lugar))}-00.HiFi__Speaker__sink"


def test_m2_o_jogo_toca_no_no_da_haptica(na_vm: list[Any], monkeypatch: Any) -> None:
    tocados: list[Any] = []
    monkeypatch.setattr(som, "MESA", SimpleNamespace(toques=[]))
    monkeypatch.setattr(som, "nos", lambda _: ["alsa_output.usb", _m2_no(1), _m2_no(2)])
    monkeypatch.setattr(som, "Toque", lambda x, no, quem: tocados.append(
        ([abs(m).max(axis=0).round(2).tolist() for m in np.split(x, 2)], no, quem)))
    for lugar in (2, 1):
        extra_m2.DoPar().fazer(Passo("haptica.do_jogo", em=lugar, valores={"s": 2, "db": -1, "motores_s": 1}))
    assert tocados == [([[0.89] * 4, [0.89, 0.89, 0.0, 0.0]], _m2_no(lugar), "jogo") for lugar in (2, 1)]
    assert [toque[0] for toque in som.MESA.toques] == [2, 1]
    with pytest.raises(RuntimeError, match="não tem nó de háptica"):
        extra_m2.DoPar().fazer(Passo("haptica.do_jogo", em=3, valores={"s": 1}))


@pytest.mark.parametrize("gesto", ["tempo.passa", "haptica.do_jogo"])
def test_m2_a_duracao_pedida_e_esperada(gesto: str, na_vm: list[Any], monkeypatch: Any) -> None:
    dormidos: list[float] = []
    monkeypatch.setattr(extra_m2.time, "sleep", dormidos.append)
    monkeypatch.setattr(som, "MESA", SimpleNamespace(toques=[], no_da_saida=str))
    monkeypatch.setattr(som, "nos", lambda _: [_m2_no(1)])
    monkeypatch.setattr(som, "Toque", lambda *_: None)
    extra_m2.DoPar().fazer(Passo(gesto, em=1, valores={"s": 3}, por_s=4.0))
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


def test_m4m5_a_conta_dos_pads_segue_quando_um_no_some_no_meio(tmp_path, monkeypatch):
    for no in (1, 2, 3):
        _m4m5_no(tmp_path, no, "HID_NAME=DualSense\n")
        (tmp_path / f"hidraw/hidraw{no}/serial").write_text(f"hefesto-pad-{no}\n")
    assert m4m5.pads_do_jogo(tmp_path) == {"1", "2", "3"}
    ler, erro = Path.read_text, errno.ENODEV

    def some(caminho: Path, *a: Any, **k: Any) -> str:
        if caminho.match("hidraw2/serial"):
            raise OSError(erro, os.strerror(erro))
        return ler(caminho, *a, **k)

    monkeypatch.setattr(Path, "read_text", some)
    for erro in (errno.ENODEV, errno.ENOENT):
        assert m4m5.pads_do_jogo(tmp_path) == {"1", "3"}, erro
    erro = errno.EACCES
    with pytest.raises(PermissionError):
        m4m5.pads_do_jogo(tmp_path)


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


def _recibo_relato(nome: str, estado: str, **mais: Any) -> dict[str, Any]:
    return {"cenario": nome, "nivel": "kernel", "estado": estado, "esperas": [{"visto": [], "porque": ""}], **mais}


class _ReciboProduto(contrato.Produto):
    commit = "c"

    def __init__(self, **ditos: str) -> None:
        super().__init__()
        self.ditos = ditos

    def __call__(self, cenario: str, lado: str) -> str:
        return self.ditos.get(lado, "p")


RECIBO_CENARIO = "scripts/bancada/cenarios/um.json"
RECIBO_FICHA = "tests/mordidas/f.json"


def _recibo_guarda(raiz: Path, nome: str, texto: str, mensagem: str = "x") -> None:
    (raiz / nome).parent.mkdir(parents=True, exist_ok=True)
    (raiz / nome).write_text(texto, encoding="utf-8")
    contrato.git("add", nome)
    contrato.git("-c", "user.name=x", "-c", "user.email=x", "-c", "core.hooksPath=/dev/null", "commit", "-qm", mensagem)


@pytest.fixture
def recibo_arvore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (raiz := tmp_path / "arvore").mkdir()
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "estado"))
    monkeypatch.setattr(contrato, "RAIZ", raiz)
    for onde, nome, vale in ((rodar, "CENARIOS", (raiz / RECIBO_CENARIO).parent), (rodar, "RECIBOS", raiz / "r.csv")):
        monkeypatch.setattr(onde, nome, vale)
    contrato.git("init", "-q")
    arranca = {"faz": "casa.arranca", "valores": {"ficha": "f", "o_que": "a cura"}}
    cru = {"id": "um", "prova": ["roteiro-1"], "nivel": "simulado", "mesa": [], "roteiro": [arranca, {"canal": "x", "igual": 1}]}
    _recibo_guarda(raiz, RECIBO_CENARIO, json.dumps(cru))
    _recibo_guarda(raiz, RECIBO_FICHA, json.dumps({"mordidas": [{"o_que": "a cura", "arquivo": "src/x.py", "de": "1", "para": "2"}]}))
    _recibo_guarda(raiz, "src/x.py", "1")
    return raiz


def test_mapa_a_volta_comum_guarda_o_recibo_fora_da_arvore(
        recibo_arvore: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    for nome, vale in (("fonte", list), ("RECIBOS", recibo_arvore / "r.csv"), ("conferir", lambda _: ([], 0, 0)),
                       ("somas_dos_cenarios", lambda: contrato.somas_dos_cenarios(rodar.CENARIOS))):
        monkeypatch.setattr(mapa, nome, vale)
    monkeypatch.setattr(rodar, "rodar_aqui", lambda _, vezes, *__: [_recibo_relato("um", PASSOU, nivel="simulado")] * vezes)
    pede, das_voltas = ["um", "--vezes", "3"], contrato.recibos_das_voltas()

    def sem_recibo() -> None:
        assert rodar.main(pede) == 0 and "sem recibo" in capsys.readouterr().out and not das_voltas.exists()
        with pytest.raises(SystemExit, match="sem commit"):
            rodar.main(["--gravar-recibo", *pede])

    for nome in ("src/x.py", RECIBO_FICHA, "y.sh"):
        antes = (recibo_arvore / nome).read_text() if (recibo_arvore / nome).exists() else None
        (recibo_arvore / nome).write_text("mudou")
        sem_recibo()
        (recibo_arvore / nome).unlink() if antes is None else (recibo_arvore / nome).write_text(antes)
    with monkeypatch.context() as fora:
        fora.setattr(contrato, "RAIZ", recibo_arvore.parent)
        sem_recibo()
    assert rodar.main(pede) == 0 and not (recibo_arvore / "r.csv").exists()
    hoje = contrato.ler_recibos(das_voltas)["um", "depois"]
    assert (hoje["soma"], hoje["commit"], hoje["estado"], hoje["voltas"], hoje["onde"]) == (
        contrato.soma_do_cenario((recibo_arvore / RECIBO_CENARIO).read_text()), contrato.git("rev-parse", "HEAD")[:10],
        "passou", "3", "simulado")
    assert len(hoje["soma"]) == len(hoje["produto"]) == 10
    assert mapa.main(["conferir"]) == 0 and "1 recibos" in (dito := capsys.readouterr().out) and "--gravar-recibo" in dito
    assert rodar.main(["--gravar-recibo"]) == 0
    assert contrato.ler_recibos(recibo_arvore / "r.csv") == {("um", "depois"): hoje}
    assert mapa.main(["conferir"]) == 0 and "--gravar-recibo" not in capsys.readouterr().out
    (recibo_arvore / "r.csv").unlink()
    with pytest.raises(SystemExit):
        rodar.main(["--gravar-recibo", "um"])
    assert rodar.main(["--gravar-recibo", *pede]) == 0
    assert contrato.ler_recibos(recibo_arvore / "r.csv") == {("um", "depois"): hoje}
    assert mapa.main(["conferir"]) == 0 and "módulo ditos" not in capsys.readouterr().out
    contrato.gravar_recibos({("um", "depois"): {**hoje, "onde": contrato.NA_MAQUINA}}, recibo_arvore / "r.csv")
    assert mapa.main(["conferir"]) == 0 and "1 recibos sem o notebook e o módulo ditos" in capsys.readouterr().out


def test_mapa_so_o_recibo_verde_do_produto_de_hoje_vai_a_arvore() -> None:
    verde = dict(zip(contrato.COLUNAS_DO_RECIBO, ("um", "s", "depois", "p", "passou", "3", "2026-12-28", "simulado", "c", "", ""),
                     strict=True))
    mordeu = {**verde, "lado": "antes", "estado": "mordeu", "produto": "p e a mordida"}
    hoje, sem_produto = _ReciboProduto(antes="p e a mordida"), _ReciboProduto(depois="")

    def vai(volta: dict[str, str], arvore: dict[tuple[str, str], dict[str, str]] | None = None) -> bool:
        chave = (volta["cenario"], volta["lado"])
        return chave in contrato.a_promover({chave: volta}, arvore or {}, {"um": "s"}, hoje)

    assert vai(verde) and vai(mordeu) and vai(verde, {("um", "antes"): {**mordeu, "data": "2027-01-01"}})
    for muda in ({"soma": "outra"}, {"produto": "outro"}, {"voltas": "2"}, {"voltas": ""}, {"estado": "mordeu"},
                 {"estado": "reprovou"}, {"commit": "c-mudado"}, {"onde": contrato.NA_MAQUINA}):
        assert not vai({**verde, **muda}), muda
    assert not vai({**mordeu, "estado": "passou"}) and not vai({**mordeu, "produto": "p"})
    assert not vai(verde, {("um", "depois"): {**verde, "data": "2027-01-01"}}) and not vai(verde, {("um", "depois"): verde})
    assert not contrato.a_promover({("um", "depois"): {**verde, "produto": ""}}, {}, {"um": "s"}, sem_produto)


def test_mapa_os_lados_do_mesmo_cenario_convivem_no_arquivo(tmp_path: Path) -> None:
    arquivo = tmp_path / "r.csv"
    arquivo.write_text("cenario,soma,commit,estado,data,onde\num,velha,c,passou,2026-12-26,simulado\n", encoding="utf-8")
    assert contrato.ler_recibos(arquivo)["um", "depois"]["voltas"] == ""
    depois = {"cenario": "um", "soma": "s", "lado": "depois", "produto": "p", "estado": "passou", "voltas": 3,
              "data": "2026-12-28", "onde": "simulado", "commit": "c"}
    antes = {**depois, "lado": "antes", "estado": "mordeu"}
    for novos in ([depois], [antes], [{**depois, "data": "2026-01-01", "estado": "reprovou"}]):
        contrato.guardar_recibos(novos, arquivo)
    lidos = contrato.ler_recibos(arquivo)
    assert {c: (r["estado"], r["voltas"], r["kernel"]) for c, r in lidos.items()} == {
        ("um", "depois"): ("passou", "3", ""), ("um", "antes"): ("mordeu", "3", "")}
    for ruim, erro in (({**depois, "lado": "outro"}, ValueError), ({c: v for c, v in depois.items() if c != "voltas"}, KeyError)):
        with pytest.raises(erro):
            contrato.guardar_recibos([ruim], arquivo)


def test_mapa_o_produto_e_o_que_a_maquina_recebe_e_decide_o_resultado(recibo_arvore: Path) -> None:
    def somas() -> tuple[str, str]:
        produto = contrato.Produto()
        return produto("um", "depois"), produto("um", "antes")

    antes = somas()
    assert all(antes) and antes[0] != antes[1]
    for nome in ("scripts/bancada/mapa.py", "scripts/bancada/roteiros/a.json", "docs/a.md", "tests/a.py"):
        _recibo_guarda(recibo_arvore, nome, "TETO = 1")
        assert somas() == antes, nome
    _recibo_guarda(recibo_arvore, RECIBO_FICHA, json.dumps(
        {"mordidas": [{"o_que": "a cura", "arquivo": "src/x.py", "de": "1", "para": "3"}]}))
    mordida = somas()
    assert mordida[0] == antes[0] and mordida[1] != antes[1]
    for nome in ("src/x.py", "assets/a.conf", "scripts/bancada/rodar.py", "install.sh"):
        velha = somas()
        _recibo_guarda(recibo_arvore, nome, "mudou")
        assert all(a != b for a, b in zip(somas(), velha, strict=True)), nome
    cru = json.loads((recibo_arvore / RECIBO_CENARIO).read_text())
    velha = somas()
    _recibo_guarda(recibo_arvore, RECIBO_CENARIO, json.dumps({**cru, "guarda": [{"ficha": "f", "o_que": "outra"}]}))
    assert somas()[0] == velha[0] and somas()[1] == ""
    _recibo_guarda(recibo_arvore, RECIBO_CENARIO, json.dumps({**cru, "roteiro": [], "guarda": [{"ficha": "f", "o_que": "a cura"}]}))
    assert somas() == velha
    _recibo_guarda(recibo_arvore, RECIBO_FICHA, '{"mordidas": []}')
    assert somas()[0] and somas()[1] == ""


def test_mapa_o_que_nao_rodou_nao_vira_recibo() -> None:
    engasgo = [{"visto": [1], "porque": rodar.ENGASGOU}]
    relatos = [_recibo_relato("a", NAO_MEDIDO), _recibo_relato("b", PASSOU), _recibo_relato("b", NAO_MEDIDO, esperas=engasgo),
               _recibo_relato("c", PASSOU), _recibo_relato("c", REPROVOU), _recibo_relato("de_fora", PASSOU),
               _recibo_relato("c", PASSOU, lado="antes"),
               _recibo_relato("d", NAO_MEDIDO, esperas=[{"visto": [1], "porque": "não viu"}])]
    recibos = rodar.recibos_de(relatos, dict.fromkeys("abcd", "s"), _ReciboProduto(), "2026-12-25")
    assert {r["onde"] for r in recibos} == {"máquina virtual"}
    assert {(r["cenario"], r["lado"]): (r["estado"], r["voltas"]) for r in recibos} == {
        ("b", "depois"): ("passou", 1), ("c", "depois"): ("reprovou", 2), ("c", "antes"): ("passou", 1),
        ("d", "depois"): ("não medido", 1)}


def test_mapa_a_corrida_guardada_vira_recibo_do_conteudo_do_commit(recibo_arvore: Path) -> None:
    ponto, texto = contrato.git("rev-parse", "HEAD").strip(), (recibo_arvore / RECIBO_CENARIO).read_text()
    produto = contrato.Produto()("um", "depois")
    _recibo_guarda(recibo_arvore, RECIBO_CENARIO, json.dumps({**json.loads(texto), "nivel": "kernel"}))
    _recibo_guarda(recibo_arvore, "src/x.py", "2")
    saida = recibo_arvore / "s.json"
    saida.write_text(json.dumps({"relatos": [_recibo_relato("um", PASSOU), _recibo_relato("dois", PASSOU)]}), encoding="utf-8")
    os.utime(saida, (1766577600, 1766577600))
    assert rodar.main(["--recibos-de", ponto, str(saida)]) == 0 and not rodar.RECIBOS.exists()
    recibos = contrato.ler_recibos(contrato.recibos_das_voltas())
    assert {c: (r["soma"], r["produto"], r["commit"], r["data"]) for c, r in recibos.items()} == {
        ("um", "depois"): (contrato.soma_do_cenario(texto), produto, ponto[:10], "2025-12-24")}


@pytest.fixture
def tripode_arvore(recibo_arvore: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(contrato, "MAPA", recibo_arvore / "mapa.csv")
    pacote = "src/hefesto_dualsense4unix/interface"
    aba, espera = f"{pacote}/aba10.py", {"canal": "unidade.diario", "igual": "x_saiu"}

    def cenario(nome: str, nivel: str = "kernel", roteiro: tuple[Any, ...] = (), **mais: Any) -> None:
        cru = {"id": nome, "prova": ["r"], "nivel": nivel, "mesa": [], "roteiro": [*roteiro, {"canal": "x", "igual": 1}], **mais}
        _recibo_guarda(recibo_arvore, f"scripts/bancada/cenarios/{nome}.json", json.dumps(cru))

    cenario("dois", roteiro=({"canal": "x", "igual": 1, "morde": True},), guarda=[{"ficha": "f", "o_que": "a cura"}])
    cenario("escrito", roteiro=({"faz": "casa.arranca", "valores": {"arquivo": "assets/y.conf", "de": "1", "para": "2"}},),
            reproduz="F")
    cenario("diario", roteiro=(espera,))
    cenario("da-tela")
    cenario("so-da-mao", nivel="humano", porque="a mão")
    _recibo_guarda(recibo_arvore, "mapa.csv", f"onde,cenarios\n{aba} src/z.py,da-tela so-da-mao\n")
    for nome, texto in ((aba, ""), (f"{pacote}/pacotes/a10_perfis.py", "from .. import nome\n"), (f"{pacote}/nome.py", ""),
                        ("src/hefesto_dualsense4unix/raiz.py", ""), ("assets/y.conf", "1"), ("src/z.py", "")):
        _recibo_guarda(recibo_arvore, nome, texto)
    return recibo_arvore


def _tripode(capsys: pytest.CaptureFixture[str], *pede: str) -> tuple[int, dict[str, Any]]:
    capsys.readouterr()
    rc = tripode.main(pede)
    return rc, json.loads(capsys.readouterr().out)


def test_tripode_o_alcance_sai_do_que_o_cenario_traz_escrito(
        tripode_arvore: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def depois_de(nome: str, texto: str) -> tuple[dict[str, tuple[bool, dict[str, list[str]]]], dict[str, Any]]:
        _recibo_guarda(tripode_arvore, nome, texto)
        rc, dito = _tripode(capsys, "alcance", "--mudou", "HEAD~1")
        assert rc == 0 and dito["mudados"] == [nome]
        return {c["cenario"]: (c["trava"], c["camadas"]) for c in dito["cenarios"]}, dito

    chamados, dito = depois_de("src/x.py", "1 e mais")
    assert chamados == {"um": (True, {"arranca": ["src/x.py"]}), "dois": (True, {"guarda": ["src/x.py"]})}
    assert {c["cenario"]: c["lados"] for c in dito["cenarios"]} == {"um": ["depois"], "dois": ["depois", "antes"]}
    assert depois_de("assets/y.conf", "1 e mais")[0] == {"escrito": (True, {"arranca": ["assets/y.conf"]})}
    chamados, dito = depois_de("src/z.py", 'log.info("x_saiu")')
    assert chamados == {"diario": (False, {"evento": ["src/z.py"]}), "da-tela": (False, {"mapa": ["src/z.py"]})}
    assert [(c["cenario"], c["trava"]) for c in dito["so_gente"]] == [("so-da-mao", False)] and dito["sem_cenario"] == []
    da_tela = "scripts/bancada/cenarios/da-tela.json"
    chamados, dito = depois_de(da_tela, (tripode_arvore / da_tela).read_text() + "\n")
    assert chamados == {"da-tela": (True, {"mudou": [da_tela]})} and dito["sem_cenario"] == []
    chamados, dito = depois_de("install.sh", "1")
    assert chamados == {} and dito["sem_cenario"] == ["install.sh"]
    assert depois_de("docs/a.md", "1")[1]["sem_cenario"] == []


def test_tripode_a_camada_do_mapa_diz_a_tela_que_importa_o_modulo(
        tripode_arvore: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pacote = tripode_arvore / "src/hefesto_dualsense4unix/interface"
    perfis = "src/hefesto_dualsense4unix/interface/pacotes/a10_perfis.py"
    (pacote / "nome.py").write_text("import hefesto_dualsense4unix.raiz as r\n")
    (tripode_arvore / "src/hefesto_dualsense4unix/raiz.py").write_text("1")
    rc, dito = _tripode(capsys, "alcance", "--mudou", "HEAD")
    assert rc == 0 and dito["cenarios"] == [] and dito["sem_cenario"] == dito["mudados"] == [*dito["importado_por"]]
    assert [*dito["importado_por"].values()] == [
        [{"onde": perfis, "saltos": saltos, "cenarios": ["da-tela", "so-da-mao"]}] for saltos in (1, 2)]
    (pacote / "pacotes/a10_perfis.py").write_text("from .. import nome\nA = 1\n")
    dito = _tripode(capsys, "alcance", "--mudou", "HEAD")[1]
    assert [(c["cenario"], c["trava"], c["camadas"]) for c in dito["cenarios"]] == [("da-tela", False, {"mapa": [perfis]})]
    rc, dito = _tripode(capsys, "alcance", "--mudou", "nada")
    assert rc == 2 and "nada" in dito["erro"]


def test_tripode_o_cenario_alcancado_pede_o_recibo_verde_do_produto_de_hoje(
        tripode_arvore: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (pasta := tmp_path / "recibos").mkdir()
    pede = ("conferir", "--base", "HEAD~1", "--recibos", str(pasta))

    def recibo(nome: str, lado: str, **mais: Any) -> dict[str, Any]:
        produto = contrato.Produto()
        return {"cenario": nome, "lado": lado, "soma": contrato.soma_do_cenario(produto.cenario(nome)), "commit": produto.commit,
                "produto": produto(nome, lado), "estado": contrato.VERDE[lado], "voltas": 3, "data": "2026-12-29",
                "onde": "máquina virtual no PC (sem módulo)", **mais}

    def pares(lista: list[dict[str, str]]) -> list[tuple[str, str]]:
        return [(x["cenario"], x["lado"]) for x in lista]

    def com(*recibos: dict[str, Any], arquivo: Path = pasta / "a.csv") -> tuple[int, dict[str, Any]]:
        arquivo.unlink(missing_ok=True)
        contrato.guardar_recibos(recibos, arquivo)
        return _tripode(capsys, *pede)

    _recibo_guarda(tripode_arvore, "assets/y.conf", "1 e mais")
    antigo = recibo("escrito", "antes")
    assert tripode.main(pede) == 1
    fora = capsys.readouterr()
    assert fora.err == "SEM RECIBO: escrito antes (nenhum recibo); rode: python3 scripts/bancada/rodar.py escrito --vezes 3\n"
    assert pares(json.loads(fora.out)["sem_recibo"]) == [("escrito", "antes")]
    rc, dito = com(antigo)
    assert rc == 0 and pares(dito["verdes"]) == [("escrito", "antes")] and dito["sem_recibo"] == []
    for ruim in ({"produto": "outro"}, {"soma": "outra"}, {"voltas": 2}, {"estado": "passou"}, {"estado": "não reproduz"}):
        rc, dito = com({**antigo, **ruim})
        assert rc == 1 and pares(dito["sem_recibo"]) == [("escrito", "antes")] and dito["verdes"] == [], ruim
    rc, dito = com({**antigo, "estado": "não medido"})
    assert rc == 76 and pares(dito["nao_medido"]) == [("escrito", "antes")] and "2026-12-29" in dito["nao_medido"][0]["porque"]
    assert com({**antigo, "estado": "reprovou"}, arquivo=contrato.recibos_das_voltas())[0] == 1
    assert com(antigo)[0] == 1 and com(antigo, arquivo=contrato.recibos_das_voltas())[0] == 0
    (pasta / "a.csv").unlink()
    assert _tripode(capsys, *pede[:3])[0] == 0

    _recibo_guarda(tripode_arvore, "src/x.py", "1 e mais")
    um, depois, antes = recibo("um", "depois"), recibo("dois", "depois"), recibo("dois", "antes")
    assert com(um, depois, antes)[0] == 0
    rc, dito = com(um, depois)
    assert rc == 1 and pares(dito["sem_recibo"]) == [("dois", "antes")] and pares(dito["verdes"]) == [("dois", "depois"), ("um", "depois")]
    rc, dito = com({**um, "estado": "não medido"}, depois)
    assert rc == 1 and pares(dito["nao_medido"]) == [("um", "depois")]

    aberto = json.loads((tripode_arvore / RECIBO_CENARIO).read_text())
    aberto = {**aberto, "reproduz": "A-FICHA-01", "roteiro": [{"canal": "x", "igual": 1}]}
    _recibo_guarda(tripode_arvore, RECIBO_CENARIO, json.dumps(aberto))
    rc, dito = com(recibo("um", "depois", estado="defeito aberto"))
    assert rc == 1 and dito["verdes"] == dito["sem_recibo"] == []
    assert dito["defeito_aberto"] == [{"cenario": "um", "lado": "depois", "reproduz": "A-FICHA-01"}]
    _recibo_guarda(tripode_arvore, "src/z.py", "x = 'x_saiu'")
    assert _tripode(capsys, *pede)[0] == 0
    (tripode_arvore / "src/x.py").write_text("sem commit")
    for ruim_pede, porque in ((pede, "sem commit"), ((*pede[:-1], str(tmp_path / "nada")), "não existe")):
        rc, dito = _tripode(capsys, *ruim_pede)
        assert rc == 2 and porque in dito["erro"]


def test_tripode_o_recibo_so_vence_quando_muda_o_que_o_cenario_alcanca(
        tripode_arvore: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(contrato, "SEM_TELA", contrato.SEM_TELA | {"x"})
    comeco, pacote = contrato.git("rev-list", "--max-parents=0", "HEAD").strip(), "src/hefesto_dualsense4unix/interface"
    aba, da_bancada = f"{pacote}/aba10.py", f"{pacote}/pacotes/a10_perfis.py"
    cru = json.loads((tripode_arvore / "scripts/bancada/cenarios/da-tela.json").read_text())
    abre_a_tela = json.dumps({**cru, "id": "abre", "roteiro": [{"faz": "tela.aba", "valores": {"pagina": "01"}}, *cru["roteiro"]]})
    for nome, texto in (("scripts/bancada/cenarios/abre.json", abre_a_tela), (aba, "A = 'x_saiu'\n"),
                        ("scripts/bancada/pedidos.py", "from hefesto_dualsense4unix.interface.pacotes import a10_perfis\n")):
        _recibo_guarda(tripode_arvore, nome, texto)
    do_x, pasta = contrato.git("rev-parse", "HEAD").strip(), tmp_path / "recibos"
    dela, abre, diario, um = ((nome, "depois") for nome in ("da-tela", "abre", "diario", "um"))
    dois, sem_a_cura, escrito = ("dois", "depois"), ("dois", "antes"), ("escrito", "antes")
    da_pagina, todos = {dela, abre, diario}, {dela, abre, diario, um, dois, sem_a_cura, escrito}
    ficha = json.dumps({"mordidas": [{"o_que": "a cura", "arquivo": "src/x.py", "de": "1", "para": "3"}]})

    def recibo(chave: tuple[str, str], **mais: Any) -> dict[str, str]:
        produto = contrato.Produto()
        return {"cenario": chave[0], "lado": chave[1], "soma": contrato.soma_do_cenario(produto.cenario(chave[0])),
                "commit": produto.commit, "produto": produto(*chave), "estado": contrato.VERDE[chave[1]], "voltas": "3",
                "data": "2026-12-29", "onde": "simulado", "kernel": "", "firmware": "", **mais}

    def volta_ao_x(**arquivos: str) -> None:
        contrato.git("reset", "-q", "--hard", do_x)
        for nome, texto in arquivos.items():
            _recibo_guarda(tripode_arvore, nome, texto)

    def pedidos(*recibos: dict[str, str]) -> dict[tuple[str, str], str]:
        shutil.rmtree(pasta, ignore_errors=True)
        contrato.guardar_recibos(recibos, pasta / "a.csv")
        rc, dito = _tripode(capsys, "conferir", "--base", comeco, "--recibos", str(pasta))
        assert rc == int(bool(dito["sem_recibo"])) and len(dito["verdes"]) + len(dito["sem_recibo"]) == len(todos)
        return {(x["cenario"], x["lado"]): x["porque"] for x in dito["sem_recibo"]}

    velhos = {chave: recibo(chave) for chave in todos}
    for arquivos, vencem, porque in (
            ({"docs/a.md": "1"}, set(), ""),
            ({aba: "A = 'x_saiu'\nB = 1\n"}, da_pagina, f"mudou {aba}, que o cenário alcança"),
            ({aba: ""}, da_pagina, f"mudou {aba}, que o cenário alcança"),
            ({RECIBO_FICHA: ficha}, {sem_a_cura}, "mudou a mordida"),
            ({da_bancada: "A = 1\n"}, todos, f"mudou {da_bancada}, que "),
            ({f"{pacote}/aba12.py": ""}, todos, "pode alcançar qualquer cenário"),
            ({"src/z.py": "A = 1\n"}, todos, "mudou src/z.py, que "),
            ({"src/x.py": "1 e mais"}, todos, "mudou src/x.py, que "),
            ({aba: "", "assets/y.conf": "1 e mais"}, todos, "desde "),
            ({"install.sh": "1"}, todos, "mudou install.sh, que pode alcançar qualquer cenário")):
        volta_ao_x(**arquivos)
        ditos = pedidos(*velhos.values())
        assert ditos.keys() == vencem and all(porque in d for d in ditos.values()), (arquivos, ditos)

    volta_ao_x(**{"assets/y.conf": "1 e mais"})
    do_lado = recibo(um)
    volta_ao_x(**{aba: ""})
    assert "não está na história" in pedidos(do_lado)[um]
    for mentira in ({"produto": "outro"}, {"commit": ""}, {"commit": "HEAD"}, {"commit": do_x[:10] + "-mudado"}):
        assert um in pedidos({**velhos[um], **mentira}), mentira
    assert "deu «reprovou»" in pedidos({**velhos[um], "estado": "reprovou"})[um]

    produto, somas = contrato.Produto(), {"um": velhos[um]["soma"]}
    hoje, passado = {um: recibo(um)}, {um: velhos[um]}
    outro_dia = {um: {**velhos[um], "data": "2026-12-30"}}
    assert contrato.a_promover(passado, {}, somas, produto) == passado
    assert contrato.a_promover(passado, {um: do_lado}, somas, produto) == passado
    assert contrato.a_promover(outro_dia, hoje, somas, produto) == contrato.a_promover(outro_dia, passado, somas, produto) == {}
    assert contrato.a_promover(hoje, passado, somas, produto) == hoje

    das_voltas = contrato.recibos_das_voltas()
    contrato.guardar_recibos([{**velhos[um], "estado": "reprovou"}], das_voltas)
    assert um in pedidos(velhos[um]) and um not in pedidos(hoje[um])
    _recibo_guarda(tripode_arvore, aba, "B = 2\n")
    assert um not in pedidos(hoje[um])
    contrato.gravar_recibos({um: {**hoje[um], "estado": "reprovou"}}, das_voltas)
    assert um in pedidos(velhos[um]) and um in pedidos(hoje[um])


def test_tripode_o_rodar_aceita_cenario_e_roteiro_e_devolve_uma_linha_por_passo(
        recibo_arvore: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]) -> None:
    class Mao(_ContratoMao):
        gestos = frozenset({"controle.botao", "casa.arranca"})

        def fazer(self, passo: Passo) -> None:
            subprocess.run(["echo", "por baixo"], check=True)
            super().fazer(passo)

    def pecas_que(erro: str = "", valor: str = "x") -> None:
        def juntar() -> Any:
            (olho := _ContratoOlho((1e12, valor))).agora = 1e13
            return rodar.Pecas([Mao(erro)], [olho])
        monkeypatch.setattr(rodar, "juntar", juntar)

    aperta, chega = {"faz": "controle.botao", "em": 1}, {"canal": "jogo.botao", "em": 1, "igual": "x", "ate_s": 0}
    solto = {"mesa": [{"lugar": 1}], "roteiro": [aperta, chega]}
    cenario = {**solto, "id": "um", "prova": ["r"], "nivel": "simulado"}
    arranca = {"faz": "casa.arranca", "valores": {"ficha": "f", "o_que": "a cura"}}
    guardados = {"um": cenario, "aberto": {**cenario, "id": "aberto", "reproduz": "A-FICHA-01"},
                 "arranca": {**cenario, "id": "arranca", "reproduz": "A-FICHA-01", "roteiro": [arranca, chega]}}
    for nome, cru in guardados.items():
        (rodar.CENARIOS / f"{nome}.json").write_text(json.dumps(cru))
    (rodar.CENARIOS.parent / "roteiros").mkdir()
    (rodar.CENARIOS.parent / "roteiros/solto.json").write_text(json.dumps(solto))
    chegou = "jogo.botao (controle 1) = 'x'"
    for (erro, valor), rc_dito, veredito, feito in ((("", "x"), 0, PASSOU, "feito"), (("", "y"), 1, REPROVOU, "feito"),
                                                    (("não sai", "x"), 76, NAO_MEDIDO, "nao_feito")):
        pecas_que(erro, valor)
        for nome in ("um", "solto"):
            rc, dito = _tripode(capfd, "rodar", nome, "--vezes", "2")
            assert (rc, dito["veredito"], [(c["lado"], len(c["voltas"])) for c in dito["corridas"]]) == (
                rc_dito, veredito, [("depois", 2)]), nome
            linhas = [(x.get("faz") or x["espera"], x["estado"]) for x in dito["corridas"][0]["voltas"][1]["passos"]]
            assert linhas == [("controle.botao", feito), (chegou, veredito)]
    pecas_que(valor="y")
    rc, dito = _tripode(capfd, "rodar", "aberto", "arranca")
    assert rc == 0 and [(c["cenario"], c["lado"], c["estado"]) for c in dito["corridas"]] == [
        ("aberto", "depois", ABERTO), ("arranca", "antes", "mordeu")]
    assert "A-FICHA-01" in dito["corridas"][0]["voltas"][0]["nota"]
    assert _tripode(capfd, "rodar", "aberto", "--estrito")[0] == 1 and _tripode(capfd, "rodar", "arranca", "--estrito")[0] == 0
    (torto := rodar.CENARIOS / "torto.json").write_text(json.dumps({**solto, "roteiro": [{"faz": "x"}, chega]}))
    (rodar.CENARIOS / "sem-nivel.json").write_text(json.dumps({"id": "sem-nivel"}))
    (copia := recibo_arvore / "copia.json").write_text(json.dumps(cenario))
    for pede, porque in ((["nada"], "nem cenário nem roteiro"), ([str(torto)], "ninguém entende x"), (["um", "--vezes", "0"], "começa em 1"),
                         (["sem-nivel"], "não se lê"), (["um", str(copia)], "mesmo id: um")):
        rc, dito = _tripode(capfd, "rodar", *pede)
        assert rc == 2 and porque in dito["erro"]

    pecas_que()
    guarda = recibo_arvore / "guarda"
    assert _tripode(capfd, "rodar", "solto", "--saida", str(guarda))[0] == 0
    (feito,) = guarda.glob("*/operar.json")
    assert json.loads(feito.read_text())["veredito"] == PASSOU
    monkeypatch.setattr(operar, "RAIZ", recibo_arvore / "sem-maquina-virtual")
    rc, dito = _tripode(capfd, "rodar", "solto", "--fio", "cabo", "--saida", str(guarda))
    assert (rc, dito["veredito"]) == (76, NAO_MEDIDO), "o resultado da corrida de antes não responde pela de agora"

    def quebra(*_: Any, **__: Any) -> Any:
        raise OSError("quebrou no meio")
    monkeypatch.setattr(rodar, "relatar", quebra)
    monkeypatch.setattr(operar, "operar", quebra)
    for nome in ("um", "solto"):
        rc, dito = _tripode(capfd, "rodar", nome)
        assert rc == 76 and "quebrou no meio" in json.dumps(dito), nome


def test_tripode_o_listar_devolve_o_mapa_e_o_vocabulario_inteiro(
        recibo_arvore: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]) -> None:
    rc, dito = _tripode(capfd, "listar")
    assert rc == 0 and mapa.em_csv(dito["mapa"]) == contrato.MAPA.read_text(encoding="utf-8")
    assert sum(dito["estados"].values()) == len(dito["mapa"]) and {"estado", "pares", "conferida"} <= dito["mapa"][0].keys()

    linha = dict.fromkeys(mapa.COLUNAS, "") | {"estimulo": "controle.botao", "olho": "jogo"}
    (cru := recibo_arvore / "mapa.csv").write_text(mapa.em_csv([linha]))
    monkeypatch.setattr(contrato, "MAPA", cru)
    usa = {"id": "um", "prova": ["r"], "nivel": "simulado", "mesa": [],
           "roteiro": [{"faz": "controle.crc_ruim", "em": 1}, {"canal": "jogo.botao", "igual": 1}]}
    (recibo_arvore / RECIBO_CENARIO).write_text(json.dumps(usa))
    rc, dito = _tripode(capfd, "listar", "--vocabulario")
    assert rc == 0 and [x["peca"] for x in dito["pecas"]] == pecas.as_pecas()
    todas = rodar.juntar()
    for tipo, donos in (("gestos", [x.gestos for x in todas.estimulos]), ("canais", [x.canais for x in todas.observadores])):
        assert sorted(x["nome"] for p in dito["pecas"] for x in p[tipo]) == sorted({n for nomes in donos for n in nomes})
    gestos, canais = ({x["nome"]: x for p in dito["pecas"] for x in p[tipo]} for tipo in ("gestos", "canais"))
    assert gestos["controle.botao"] == {"nome": "controle.botao", "chaves": 1, "cenarios": 0, "marcas": ["nunca usado"]}
    assert gestos["controle.crc_ruim"] == {"nome": "controle.crc_ruim", "chaves": 0, "cenarios": 1, "marcas": ["sem chave"]}
    assert gestos["controle.perda"]["marcas"] == ["sem chave", "nunca usado"] and canais["jogo.botao"]["marcas"] == []

    monkeypatch.setattr(pecas, "as_pecas", lambda: ["nao_existe"])
    rc, dito = _tripode(capfd, "listar", "--vocabulario")
    assert rc == 76 and "nao_existe" in dito["faltam"]
    cru.unlink()
    for pede in ((), ("--vocabulario",)):
        rc, dito = _tripode(capfd, "listar", *pede)
        assert rc == 2 and "o mapa não se lê" in dito["erro"]


def test_tripode_o_inventario_aponta_so_a_chave_que_nenhum_cenario_nem_teste_cita(
        recibo_arvore: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def linha(chave: str, estado: str = "Falta", cenarios: str = "") -> dict[str, str]:
        return dict.fromkeys(mapa.COLUNAS, "") | {"chave": chave, "estado": estado, "cenarios": cenarios, "onde": "src/x.py"}

    (cru := recibo_arvore / "mapa.csv").write_text(mapa.em_csv([
        linha("a.orfa"), linha("a.com-cenario", cenarios="um"), linha("a.com_teste"), linha("a.pronta", "Pronto"),
        linha("a.so_no_arquivo"), linha("a.com_teste.parte")]))
    monkeypatch.setattr(contrato, "MAPA", cru)
    _recibo_guarda(recibo_arvore, "tests/unit/test_a.py", "abre('x/a.so_no_arquivo.json')\n# prova a.com_teste.\n")
    _recibo_guarda(recibo_arvore, "tests/unit/dados.py", "'a.orfa'")
    rc, dito = _tripode(capsys, "inventario")
    assert rc == 0 and dito["em_falta"] == 5
    assert dito["orfas"] == [{"chave": c, "classe": "", "onde": "src/x.py"}
                             for c in ("a.orfa", "a.so_no_arquivo", "a.com_teste.parte")]
    cru.unlink()
    rc, dito = _tripode(capsys, "inventario")
    assert rc == 2 and "o mapa não se lê" in dito["erro"]


def test_tripode_o_que_so_le_carrega_sem_o_pacote_do_produto(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shutil.copytree(CASA_RAIZ / "scripts/bancada", tmp_path / "scripts/bancada", ignore=shutil.ignore_patterns("cenarios", "__pycache__"))
    monkeypatch.setattr(contrato, "RAIZ", tmp_path)
    contrato.git("init", "-q")
    contrato.git("add", ".")
    _recibo_guarda(tmp_path, "um.txt", "um")
    for pede in (("alcance", "--mudou"), ("conferir", "--base")):
        feito = subprocess.run([sys.executable, "-ISB", str(tmp_path / "scripts/bancada/tripode.py"), *pede, "HEAD"],
                               capture_output=True, text=True, check=False)
        assert feito.returncode == 0 and json.loads(feito.stdout)["mudados"] == [], feito.stderr


def test_tripode_o_repetir_devolve_o_roteiro_do_pacote_e_recusa_o_que_nenhuma_peca_faz(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    registro, diario = tmp_path / "estimulos.jsonl", tmp_path / "servico.log"

    def anotar(*bordas: tuple[float, str, int | None, dict[str, str]]) -> None:
        linhas = [{"v": 1, "tipo": "borda", "n": n, "quando": f"2026-12-28T10:00:{s:06.3f}+00:00", "estimulo": faz, "em": em,
                   "valores": valores, "origem": "fora"} for n, (s, faz, em, valores) in enumerate(bordas)]
        registro.write_text("".join(json.dumps(x) + "\n" for x in linhas))

    def pedir(*mais: str) -> tuple[int, dict[str, Any]]:
        return _tripode(capsys, "repetir", "--registro", str(registro), "--ate", "2026-12-28T10:00:30+00:00", *mais)

    fio = {"transporte": "radio"}
    diario.write_text("2026-12-28T10:00:05 [info     ] luz_apagou\n")
    anotar((0, "servico.sobe", None, {}), (4, "controle.volta", 1, fio), (9, "controle.volta", 1, fio),
           (12, "controle.sai", None, {}), (12, "controle.sai", 1, {}), (12.1, "controle.volta", 1, fio),
           (20, "som.saida_some", None, {"tipo": "hdmi"}), (20.5, "som.saida_volta", None, {"tipo": "hdmi"}))
    do_pacote = repetidor.repetir(registro, datetime.fromisoformat("2026-12-28T10:00:30+00:00"), diario)
    rc, dito = pedir("--diario", str(diario))
    assert rc == 0 and dito["roteiro"] == do_pacote.roteiro and dito["candidatas"] == do_pacote.candidatas != []
    assert dito["avisos"] == [*do_pacote.avisos, "passos mais próximos que a espera do serviço (0.5 s), rode várias voltas: "
                              "controle.sai 1 e controle.volta 1 (0.1 s)", "na bancada, a saída hdmi vira outra placa USB"]
    mudas: list[tuple[bool, str]] = []
    monkeypatch.setattr(som, "exigir_a_vm", lambda: None)
    monkeypatch.setattr(som.Toca, "_mudar_a_saida", lambda _, *pede: mudas.append(pede))
    do_som = [Passo(**x) for x in dito["roteiro"]["roteiro"] if x["faz"].startswith("som.")]
    for passo in (*do_som, Passo("som.saida_some", valores={"tipo": "computador"}), Passo("som.saida_some")):
        som.Toca().fazer(passo)
    assert mudas == [(False, "outra"), (True, "outra"), (False, "computador"), (False, None)]
    esperados: list[list[int]] = []
    todos = tuple(Passo(**x) for x in dito["roteiro"]["roteiro"])
    with monkeypatch.context() as preso:
        preso.setattr(som, "MESA", SimpleNamespace(placas={0: None, 9: None}, controles=dict, lugares=lambda: [0, 1, 9]))
        preso.setattr(som, "DO_COMPUTADOR", {})
        preso.setattr(som.subprocess, "run", lambda *_a, **_k: None)
        preso.setattr(som.Toca, "_esperar_os_nos", lambda _, quais: esperados.append(quais))
        for roteiro in (todos, [x for x in todos if x.faz != "servico.sobe"]):
            som.Toca().montar(Cenario("x", (), "kernel", (), roteiro))
    assert esperados == [[0, 9], [0, 1, 9]]
    anotar((0, "servico.sobe", None, {}), (4, "controle.sai", 2, {}), (4, "controle.sai", 3, {}), (6, "jogo.abre", None, {}))
    assert pedir()[1]["avisos"][-1].endswith("voltas: controle.sai 2 e controle.sai 3 (0 s)")

    monkeypatch.setattr(repetidor, "ESTIMULOS", repetidor.ESTIMULOS | {"controle.voa"})
    anotar((0, "servico.sobe", None, {}), (4, "controle.voa", 1, {}))
    rc, dito = pedir()
    assert rc == 2 and dito == {"erro": "estímulo que nenhuma peça da bancada faz: controle.voa"}
    for ruim, porque in ((("--ate", "ontem"), "ontem"), (("--registro", "nada"), "nada"), (("--diario", "nada"), "nada"),
                         (("--ate", "2025-01-01"), "não tem a mesa")):
        rc, dito = pedir(*ruim)
        assert rc == 2 and porque in dito["erro"]


PEDIDOS_XBOX = (Passo("servico.modo", None, {"modo": "xbox"}), Espera("ipc.modo", None, "xbox"))


@pytest.fixture
def pedidos_casa() -> Any:
    return pytest.importorskip("bancada.casa", reason="a peça casa chega na costura da bancada")


@pytest.fixture
def pedidos_respostas() -> pedidos.OlhosDosPedidos:
    olhos = pedidos.OlhosDosPedidos()
    olhos.comecar(Cenario("um", (), "kernel", (), ()))
    return olhos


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
<b translate=no><i>disconnected</i></b><div data-controle="p1" style="--plastico:#3366cc;--border-forte:#888888;border:1px solid rgb(9, 9, 9)">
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


def test_tela_o_voltar_ao_padrao_se_mede_com_a_edicao_de_outro_caminho(tmp_path):
    dentro = "".join(f"<button data-gesto=g{n} onclick=p.append(1)>a</button>" for n in range(5))
    pecas, _ = _tela_ir(tmp_path, f"""<p id=p></p><button id=face onclick="m.remove();f.hidden=0">a</button><div id=f hidden>{dentro}</div>
<div id=m><button id=abre onclick="q.hidden=0">a</button><p id=q hidden><button data-gesto=edita onclick="t.textContent='b'">a</button></p>
<p id=t>a</p><button id=volta onclick="t.textContent='a'">Padrão</button></div>""")
    assert (pecas["volta"].classe, pecas["volta"].porque[:9]) == (tela.RESPONDEU, "só depois"), pecas["volta"]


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


def test_casa_o_que_a_linha_de_comando_escreve_mora_no_que_a_casa_zera_entre_as_voltas():
    zeradas = tuple(f"{casa.LAR / pasta}/" for pasta in casa.DO_LAR)
    fora = [(arquivo.stem, dito) for arquivo in rodar.CENARIOS.glob("*.json")
            for item in json.loads(arquivo.read_text(encoding="utf-8"))["roteiro"] if item.get("faz") == "cli.roda"
            for dito in item["valores"].get("mais", ()) if str(dito).startswith("/") and not str(dito).startswith(zeradas)]
    assert not fora


def test_tela_o_lar_de_mentira_inteiro_le_o_sys_do_lar(monkeypatch, tmp_path):
    from hefesto_dualsense4unix.utils import maquina

    chamadas = []

    def abre(comando, *, env, **_):
        chamadas.append((comando, env))
        raise OSError("parou aqui")
    (tmp_path / "rodar.sh").touch()
    monkeypatch.setattr(tela, "RODAR", tmp_path / "rodar.sh")
    monkeypatch.setattr(tela.tempfile, "mkdtemp", lambda **_: str(tmp_path))
    monkeypatch.setattr(tela.subprocess, "Popen", abre)
    monkeypatch.setenv("HEFESTO_PY", "/outro")
    with pytest.raises(OSError, match="parou aqui"):
        tela.Janela().abrir(Cenario("x", (), "simulado", (Aparelho(1, "cabo"),), ()))
    ((comando, ambiente),) = chamadas
    assert ambiente["HEFESTO_PY"] == sys.executable
    monkeypatch.setenv(maquina.RAIZ_DO_SYS_ENV, ambiente[maquina.RAIZ_DO_SYS_ENV])
    (tmp_path / "tela" / f"lar-{comando[-1]}" / "sys/bus/pci/devices/0000:00:14.0").mkdir(parents=True)
    assert maquina.placa_daqui() is None and maquina.familias_dos_controladores_usb() == {}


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
