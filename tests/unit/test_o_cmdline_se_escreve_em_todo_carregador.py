from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import kernel_cmdline as kc

RAIZ = Path(__file__).resolve().parents[2]
INSTALL = RAIZ / "install.sh"
QUIRK = "usbcore.quirks=0bda:8153:k"
GRUB_UBUNTU = (
    "GRUB_DEFAULT=0\n"
    "GRUB_TIMEOUT=5\n"
    'GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"\n'
    'GRUB_CMDLINE_LINUX=""\n'
)
GRUB_FEDORA = (
    "GRUB_TIMEOUT=5\n"
    'GRUB_DISTRIBUTOR="$(sed \'s, release .*$,,g\' /etc/system-release)"\n'
    'GRUB_CMDLINE_LINUX="rhgb quiet"\n'
    "GRUB_ENABLE_BLSCFG=true\n"
)
KERNEL_CMDLINE = "root=UUID=0000-forjado rw quiet\n"


class _Maquina:
    def __init__(self, raiz: Path, comandos: tuple[str, ...]) -> None:
        self.raiz = raiz
        self.lugares = kc.Lugares.da_raiz(raiz)
        self.comandos = {nome: f"/usr/sbin/{nome}" for nome in comandos}
        self.rodou: list[list[str]] = []

    def which(self, nome: str) -> str | None:
        return self.comandos.get(nome)

    def rodar(self, comando: list[str]) -> int:
        self.rodou.append(comando)
        if comando[0].endswith("/kernelstub"):
            conf = self.lugares.kernelstub
            data = json.loads(conf.read_text(encoding="utf-8"))
            opcoes = data["user"]["kernel_options"]
            if comando[1] == "--delete-options":
                opcoes[:] = [o for o in opcoes if o != comando[2]]
            else:
                opcoes.append(comando[2])
            conf.write_text(json.dumps(data), encoding="utf-8")
        return 0

    def ler(self) -> kc.Carregador:
        return kc.ler_o_carregador(self.lugares, self.which)

    def escrever(self, tira: list[str], poe: list[str]) -> kc.Escrita:
        return kc.escrever(self.ler(), tira, poe, self.lugares, self.which, self.rodar)


def _escrito(caminho: Path, texto: str) -> Path:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(texto, encoding="utf-8")
    return caminho


def _ubuntu(tmp_path: Path) -> tuple[_Maquina, Path]:
    maquina = _Maquina(tmp_path, ("update-grub",))
    return maquina, _escrito(maquina.lugares.grub, GRUB_UBUNTU)


def _fedora_bls(tmp_path: Path) -> tuple[_Maquina, Path]:
    maquina = _Maquina(tmp_path, ("grubby", "grub2-mkconfig"))
    (tmp_path / "boot/loader/entries").mkdir(parents=True)
    _escrito(tmp_path / "boot/grub2/grub.cfg", "")
    return maquina, _escrito(maquina.lugares.grub, GRUB_FEDORA)


def _fedora_sem_bls(tmp_path: Path) -> tuple[_Maquina, Path]:
    maquina = _Maquina(tmp_path, ("grub2-mkconfig",))
    _escrito(tmp_path / "boot/grub2/grub.cfg", "")
    return maquina, _escrito(maquina.lugares.grub, GRUB_FEDORA)


def _systemd_boot(tmp_path: Path) -> tuple[_Maquina, Path]:
    maquina = _Maquina(tmp_path, ("kernel-install",))
    for versao in ("6.9.1-forjado", "6.10.0-forjado"):
        _escrito(tmp_path / "usr/lib/modules" / versao / "vmlinuz", "")
    return maquina, _escrito(maquina.lugares.kernel_cmdline, KERNEL_CMDLINE)


def _pop(tmp_path: Path) -> tuple[_Maquina, Path]:
    maquina = _Maquina(tmp_path, ("kernelstub",))
    conf = {"user": {"kernel_options": ["quiet", "splash", "loglevel=0"]}}
    return maquina, _escrito(maquina.lugares.kernelstub, json.dumps(conf))


ARVORES = {
    "ubuntu-grub": (_ubuntu, kc.BACKEND_GRUB),
    "fedora-grubby": (_fedora_bls, kc.BACKEND_GRUB),
    "fedora-grub2-mkconfig": (_fedora_sem_bls, kc.BACKEND_GRUB),
    "systemd-boot": (_systemd_boot, kc.BACKEND_SYSTEMD_BOOT),
    "pop-kernelstub": (_pop, kc.BACKEND_KERNELSTUB),
}


def _plano(tokens: tuple[str, ...]) -> tuple[list[str], list[str]]:
    tira: list[str] = []
    poe: list[str] = []
    for acao in kc.plan_tokens(tokens):
        if acao.op in (kc.OP_ADD, kc.OP_REPLACE):
            tira.extend(acao.remove_tokens)
            poe.append(acao.token)
    return tira, poe


def _conteudo(arquivo: Path) -> object:
    texto = arquivo.read_text(encoding="utf-8")
    return json.loads(texto) if arquivo.name == "configuration" else texto


@pytest.mark.parametrize("arvore", sorted(ARVORES))
def test_o_plano_escrito_e_revertido_deixa_o_arquivo_como_estava(
    tmp_path: Path, arvore: str,
) -> None:
    montar, backend = ARVORES[arvore]
    maquina, arquivo = montar(tmp_path)
    antes = _conteudo(arquivo)
    carregador = maquina.ler()
    assert carregador.backend == backend, carregador

    tira, poe = _plano(carregador.tokens)
    assert poe == [kc.AUTOSUSPEND_TOKEN], poe
    escrita = maquina.escrever(tira, poe)
    assert escrita.falhas == () and escrita.avisos == (), escrita
    depois = maquina.ler()
    assert kc.AUTOSUSPEND_TOKEN in depois.tokens, depois
    assert _plano(depois.tokens) == ([], []), "a segunda volta do plano tem de ser no-op"

    maquina.escrever(poe, tira)
    if arvore.startswith("fedora"):
        antes = f'{antes}GRUB_CMDLINE_LINUX_DEFAULT=""\n'
    assert _conteudo(arquivo) == antes, f"{arvore}: o revertido não voltou ao que estava"


def test_o_grub_do_ubuntu_regenera_pelo_update_grub_e_so_mexe_na_linha_dele(
    tmp_path: Path,
) -> None:
    maquina, arquivo = _ubuntu(tmp_path)
    maquina.escrever([], [QUIRK])
    assert maquina.rodou == [["/usr/sbin/update-grub"]]
    linhas = arquivo.read_text(encoding="utf-8").splitlines()
    assert linhas[2] == f'GRUB_CMDLINE_LINUX_DEFAULT="quiet splash {QUIRK}"', linhas
    assert [linhas[0], linhas[1], linhas[3]] == ["GRUB_DEFAULT=0", "GRUB_TIMEOUT=5",
                                                 'GRUB_CMDLINE_LINUX=""']


def test_o_fedora_com_bls_regenera_pelo_grubby_em_todo_kernel(tmp_path: Path) -> None:
    maquina, arquivo = _fedora_bls(tmp_path)
    maquina.escrever([], [QUIRK])
    assert maquina.rodou == [["/usr/sbin/grubby", "--update-kernel=ALL", f"--args={QUIRK}"]]
    assert f'GRUB_CMDLINE_LINUX_DEFAULT="{QUIRK}"' in arquivo.read_text(encoding="utf-8")
    maquina.rodou.clear()
    maquina.escrever([QUIRK], [])
    assert maquina.rodou == [["/usr/sbin/grubby", "--update-kernel=ALL",
                              f"--remove-args={QUIRK}"]]


def test_o_fedora_sem_grubby_regenera_o_grub_cfg_que_existe(tmp_path: Path) -> None:
    maquina, _ = _fedora_sem_bls(tmp_path)
    maquina.escrever([], [QUIRK])
    assert maquina.rodou == [["/usr/sbin/grub2-mkconfig", "-o",
                              str(tmp_path / "boot/grub2/grub.cfg")]]


def test_o_systemd_boot_leva_o_cmdline_a_cada_kernel_pelo_kernel_install(
    tmp_path: Path,
) -> None:
    maquina, arquivo = _systemd_boot(tmp_path)
    maquina.escrever([], [QUIRK])
    assert arquivo.read_text(encoding="utf-8") == f"root=UUID=0000-forjado rw quiet {QUIRK}\n"
    modulos = tmp_path / "usr/lib/modules"
    assert maquina.rodou == [
        ["/usr/sbin/kernel-install", "add", v, str(modulos / v / "vmlinuz")]
        for v in ("6.10.0-forjado", "6.9.1-forjado")
    ]


def test_o_kernelstub_escreve_pelos_proprios_comandos(tmp_path: Path) -> None:
    maquina, _ = _pop(tmp_path)
    velho = "usbcore.quirks=054c:0ce6:gn,054c:0df2:gn"
    maquina.escrever([], [velho])
    maquina.rodou.clear()
    maquina.escrever([velho], [QUIRK])
    assert maquina.rodou == [["/usr/sbin/kernelstub", "--delete-options", velho],
                             ["/usr/sbin/kernelstub", "--add-options", QUIRK]]


def test_o_kernelstub_vem_antes_do_grub_e_sem_nenhum_e_none(tmp_path: Path) -> None:
    maquina, _ = _pop(tmp_path)
    _escrito(maquina.lugares.grub, GRUB_UBUNTU)
    assert maquina.ler().backend == kc.BACKEND_KERNELSTUB
    assert [c.backend for c in kc.carregadores_presentes(maquina.lugares, maquina.which)] == [
        kc.BACKEND_KERNELSTUB, kc.BACKEND_GRUB]
    vazia = _Maquina(tmp_path / "vazia", ("kernelstub", "update-grub"))
    assert vazia.ler() == kc.Carregador(kc.BACKEND_NENHUM)
    with pytest.raises(ValueError, match="desconhecido"):
        kc.escrever(vazia.ler(), [], [QUIRK], vazia.lugares, vazia.which, vazia.rodar)


def test_sem_comando_de_regenerar_o_grub_avisa_em_vez_de_calar(tmp_path: Path) -> None:
    maquina = _Maquina(tmp_path, ())
    _escrito(maquina.lugares.grub, GRUB_UBUNTU)
    escrita = maquina.escrever([], [QUIRK])
    assert maquina.rodou == []
    assert escrita.avisos and "regenere o grub.cfg" in escrita.avisos[0], escrita


def test_a_linha_de_comando_escreve_no_carregador_que_o_plano_pediu(tmp_path: Path) -> None:
    grub = _escrito(tmp_path / "etc/default/grub", GRUB_UBUNTU)
    argumentos = ["--raiz", str(tmp_path), "--grub-conf", str(grub),
                  "--kernelstub-conf", str(tmp_path / "nao-ha"),
                  "--kernel-cmdline", str(tmp_path / "nao-ha")]
    assert kc.main(["escrever", "--backend", kc.BACKEND_SYSTEMD_BOOT, "--poe", QUIRK,
                    *argumentos]) == 2
    assert QUIRK not in grub.read_text(encoding="utf-8")


def _heredoc_do_passo_3e() -> str:
    texto = INSTALL.read_text(encoding="utf-8")
    m = re.search(r"_cmdline_plan=\"\$\(python3 - [^\n]*<<'PYEOF'\n(?P<py>.*?)\nPYEOF\n",
                  texto, re.S)
    assert m is not None, "o python do passo 3e saiu do install.sh"
    return m["py"]


@pytest.mark.parametrize(("arvore", "backend"), [
    ("ubuntu-grub", "grub"), ("systemd-boot", "systemd-boot"), ("pop-kernelstub", "kernelstub"),
])
def test_o_passo_3e_le_cada_carregador_pelo_dono(
    tmp_path: Path, arvore: str, backend: str,
) -> None:
    montar, _ = ARVORES[arvore]
    maquina, _ = montar(tmp_path)
    codigo = _heredoc_do_passo_3e()
    for caminho, falso in (("/etc/kernelstub/configuration", maquina.lugares.kernelstub),
                           ("/etc/default/grub", maquina.lugares.grub),
                           ("/etc/kernel/cmdline", maquina.lugares.kernel_cmdline)):
        assert f'"{caminho}"' in codigo, caminho
        codigo = codigo.replace(f'"{caminho}"', f'"{falso}"')
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    if backend == "kernelstub":
        (bin_dir / "kernelstub").write_text("#!/bin/sh\n", encoding="utf-8")
        (bin_dir / "kernelstub").chmod(0o755)
    r = subprocess.run([sys.executable, "-", str(RAIZ), "0"], input=codigo,
                       capture_output=True, text=True, timeout=60, check=True,
                       env={"PATH": str(bin_dir)})
    assert f"backend={backend}" in r.stdout.splitlines(), r.stdout
    planos = [ln.split("\t") for ln in r.stdout.splitlines() if ln.startswith("plan\t")]
    assert {p[1]: p[3] for p in planos} == {kc.AUTOSUSPEND_PARAM: kc.AUTOSUSPEND_TOKEN}, planos


def test_o_kernelstub_quebrado_nao_cai_no_grub(tmp_path: Path) -> None:
    maquina = _Maquina(tmp_path, ("kernelstub", "update-grub"))
    _escrito(maquina.lugares.kernelstub, "{ quebrado")
    grub = _escrito(maquina.lugares.grub, GRUB_UBUNTU)
    with pytest.raises(ValueError):
        maquina.ler()
    with pytest.raises(ValueError):
        kc.carregadores_presentes(maquina.lugares, maquina.which)
    assert grub.read_text(encoding="utf-8") == GRUB_UBUNTU


ENTRADA_DO_ARCH = "title Arch Linux\nlinux /vmlinuz-linux\noptions root=UUID=0000-forjado rw\n"


def test_o_systemd_boot_sem_etc_kernel_cmdline_diz_a_entrada_exata(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    nada = str(tmp_path / "nao-ha")
    for nome in ("arch.conf", "arch-fallback.conf"):
        _escrito(tmp_path / "boot/loader/entries" / nome, ENTRADA_DO_ARCH)
    onde = ("na linha options de /boot/loader/entries/arch-fallback.conf, "
            "/boot/loader/entries/arch.conf (systemd-boot)")
    codigo = _heredoc_do_passo_3e()
    for caminho in ("/etc/kernelstub/configuration", "/etc/default/grub", "/etc/kernel/cmdline"):
        codigo = codigo.replace(f'"{caminho}"', f'"{nada}"')
    assert 'raiz=Path("/")' in codigo
    codigo = codigo.replace('raiz=Path("/")', f'raiz=Path("{tmp_path}")')
    plano = subprocess.run([sys.executable, "-", str(RAIZ), "0"], input=codigo,
                           capture_output=True, text=True, timeout=60, check=True,
                           env={"PATH": ""}).stdout
    aviso = next(linha.strip() for linha in INSTALL.read_text(encoding="utf-8").splitlines()
                 if "carregador de boot desconhecido" in linha and "warn " in linha)
    dito = subprocess.run(
        [shutil.which("bash") or "/bin/bash", "-c", 'warn() { printf "%s\\n" "$*"; }\n' + aviso],
        capture_output=True, text=True, timeout=60, check=True,
        env={"PATH": "/usr/bin:/bin", "_cmdline_plan": plano,
             "_param": kc.AUTOSUSPEND_PARAM, "_token": kc.AUTOSUSPEND_TOKEN},
    ).stdout
    assert f"ponha à mão {onde}: {kc.AUTOSUSPEND_TOKEN}" in dito, dito + plano
    _escrito(tmp_path / "proc/cmdline", "root=UUID=0000-forjado usbcore.quirks=054c:0ce6:gn\n")
    argumentos = ["--raiz", str(tmp_path), "--grub-conf", nada, "--kernelstub-conf", nada,
                  "--kernel-cmdline", nada, "--sysfs", nada]
    assert kc.main(["quirk-remover", *argumentos]) == 0
    assert kc.main(["ler", *argumentos]) == 0
    saida = capsys.readouterr().out
    assert f"tire à mão {onde}: " in saida and f"manual={onde}" in saida, saida
    vazia = kc.Lugares.da_raiz(tmp_path / "vazia")
    assert "na linha options de <ESP>/loader/entries/<entrada>.conf" in kc.onde_por_a_mao(vazia)
    trancada = tmp_path / "trancada/boot/efi/loader/entries"
    _escrito(trancada / "pop.conf", ENTRADA_DO_ARCH)
    trancada.chmod(0)
    try:
        sem_leitura = kc.onde_por_a_mao(kc.Lugares.da_raiz(tmp_path / "trancada"))
    finally:
        trancada.chmod(0o755)
    assert "<ESP>/loader/entries/<entrada>.conf" in sem_leitura, sem_leitura
