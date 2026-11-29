"""Os pacotes levam o perfil UCM do DualSense, e o aviso cita um comando que existe.

Só o `install.sh` gravava o perfil UCM do DualSense no cabo: o .deb, o Arch, o Fedora, o Nix e o
Flatpak não levavam o script nem os dois arquivos de `assets/ucm`, e o aviso do boot mandava rodar
um caminho do repositório que o pacote não tem. Agora cada construtor leva o script e os dois
arquivos para o `share`, o script os acha a partir dele, o ajudante de host o aplica junto com as
regras (e o desfaz na volta), e as frases de `system_warnings()` citam o caminho achado, o
ajudante do pacote ou o gesto de atualizar.

Prova D-2911-OS-PACOTES-LEVAM-O-PERFIL-UCM-DO-DUALSENSE.
"""

from __future__ import annotations

import re
import shlex
import shutil
from pathlib import Path

import pytest
import yaml

from hefesto_dualsense4unix.core import system_check as sc
from hefesto_dualsense4unix.utils import repo_files
from tests.unit.test_haptica_nativa_01_o_ucm_do_dualsense import (
    NOME_MEDIDO,
    PADRAO,
    _ganchos,
    _mesa,
)
from tests.unit.test_o_ajudante_de_host_do_flatpak_grava_e_desfaz_no_host import (
    MANIFESTO,
    _Cena,
)

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = "install_ucm_dualsense.sh"
CONFS = ("DualSense-gancho.conf", "DualSense-HiFi.conf")
CONSTRUTORES = {
    "deb": RAIZ / "scripts" / "build_deb.sh",
    "arch": RAIZ / "packaging" / "arch" / "PKGBUILD",
    "fedora": RAIZ / "packaging" / "fedora" / "hefesto-dualsense4unix.spec",
    "nix": RAIZ / "packaging" / "nix" / "package.nix",
}


def _leva_o_perfil(texto: str) -> bool:
    return SCRIPT in texto and all(conf in texto for conf in CONFS) and "ucm/" in texto


@pytest.mark.parametrize("formato", sorted(CONSTRUTORES))
def test_cada_construtor_leva_o_script_e_os_dois_arquivos(formato: str) -> None:
    """D-2911-OS-PACOTES-LEVAM-O-PERFIL-UCM-DO-DUALSENSE."""
    assert _leva_o_perfil(CONSTRUTORES[formato].read_text(encoding="utf-8")), formato


def test_o_rpm_lista_no_files_o_que_instala() -> None:
    texto = CONSTRUTORES["fedora"].read_text(encoding="utf-8")
    for nome in (f"scripts/{SCRIPT}", *(f"ucm/{c}" for c in CONFS)):
        assert f"%{{_datadir}}/%{{app_id}}/{nome}" in texto, nome


def test_o_flatpak_leva_o_script_e_os_dois_arquivos_para_o_share() -> None:
    manifesto = yaml.safe_load(MANIFESTO.read_text(encoding="utf-8"))
    destinos: set[str] = set()
    for modulo in manifesto["modules"]:
        for comando in modulo.get("build-commands", []):
            partes = shlex.split(comando)
            if partes[:1] != ["install"]:
                continue
            args = [p for p in partes[1:] if not p.startswith("-") or p == "-t"]
            if "-t" in args:
                i = args.index("-t")
                destinos.update(
                    f"{args[i + 1].rstrip('/')}/{Path(f).name}" for f in args[:i] + args[i + 2:])
            else:
                destinos.add(args[-1])
    share = "/app/share/hefesto-dualsense4unix"
    assert f"{share}/scripts/{SCRIPT}" in destinos
    for conf in CONFS:
        assert f"{share}/ucm/{conf}" in destinos, conf


def test_o_control_do_deb_nao_diz_que_so_o_install_grava_o_gancho() -> None:
    texto = (RAIZ / "packaging" / "debian" / "control").read_text(encoding="utf-8")
    assert "que o install.sh grava" not in texto
    assert "install-host-udev.sh" in texto


def test_o_construtor_sem_o_script_reprova() -> None:
    """Mordida: tirar o script do `build_deb.sh` reprova a mesma régua."""
    texto = CONSTRUTORES["deb"].read_text(encoding="utf-8")
    assert _leva_o_perfil(texto)
    assert not _leva_o_perfil(texto.replace(SCRIPT, "nada.sh"))


def _no_share(raiz: Path) -> Path:
    scripts = raiz / "share" / "hefesto-dualsense4unix" / "scripts"
    ucm = raiz / "share" / "hefesto-dualsense4unix" / "ucm"
    scripts.mkdir(parents=True)
    ucm.mkdir(parents=True)
    shutil.copy2(RAIZ / "scripts" / SCRIPT, scripts / SCRIPT)
    for conf in CONFS:
        shutil.copy2(RAIZ / "assets" / "ucm" / conf, ucm / conf)
    return scripts / SCRIPT


def test_o_script_do_share_acha_os_arquivos_do_share_sem_o_assets(tmp_path: Path) -> None:
    import subprocess

    sysfs, ucm = _mesa(tmp_path)
    roteiro = _no_share(tmp_path / "pacote")
    assert not (roteiro.parent.parent.parent.parent / "assets").exists()
    r = subprocess.run(
        ["bash", str(roteiro), "--raiz-ucm", str(ucm), "--sysfs", str(sysfs)],
        capture_output=True, text=True, timeout=30, check=False)
    assert r.returncode == 0, r.stdout + r.stderr
    assert PADRAO in _ganchos(ucm)
    verbo = ucm / "USB-Audio" / "Hefesto" / "DualSense-HiFi.conf"
    assert verbo.read_bytes() == (RAIZ / "assets" / "ucm" / "DualSense-HiFi.conf").read_bytes()


def test_o_ajudante_de_host_aplica_o_perfil_com_as_regras_e_o_desfaz(tmp_path: Path) -> None:
    sysfs, ucm = _mesa(tmp_path / "ucm-de-mentira")
    cena = _Cena(tmp_path)
    cmp_ = shutil.which("cmp")
    assert cmp_
    (cena.bin / "cmp").symlink_to(cmp_)
    env = dict(cena.env, HEFESTO_UCM_RAIZ=str(ucm), HEFESTO_UCM_SYSFS=str(sysfs))

    ida = cena.rodar(env=env)
    assert ida.returncode == 0, ida.stdout + ida.stderr
    assert "Perfil UCM do DualSense" in ida.stdout
    assert PADRAO in _ganchos(ucm)
    assert (ucm / "USB-Audio" / "Hefesto" / "DualSense-HiFi.conf").is_file()

    volta = cena.rodar("--remover", env=env)
    assert volta.returncode == 0, volta.stdout + volta.stderr
    assert PADRAO not in _ganchos(ucm)
    assert "Alheio de outra placa.conf" in _ganchos(ucm)
    assert not (ucm / "USB-Audio" / "Hefesto" / "DualSense-HiFi.conf").exists()


def _ligar_todos_os_avisos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sc, "_udev_hotplug_outdated", lambda: True)
    monkeypatch.setattr(sc, "_wireplumber_hijacks_mic", lambda: True)
    monkeypatch.setattr(sc, "_dualsense_mic_intended", lambda: False)
    monkeypatch.setattr(sc, "_dualsenses_no_cabo_sem_ucm", lambda: [NOME_MEDIDO])
    from hefesto_dualsense4unix.integrations import curas_da_casa

    monkeypatch.setattr(curas_da_casa, "linhas_de_aviso", lambda: [])


def _base(raiz: Path, *arquivos: str) -> tuple[Path, ...]:
    for relpath in arquivos:
        alvo = raiz / relpath
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text("#!/bin/sh\n", encoding="utf-8")
    return (raiz,)


RELATIVO = re.compile(r"(?<![/\w.-])scripts/[\w./-]+")
ABSOLUTO = re.compile(r"(/[\w./-]+\.sh)\b")


def _avisos(monkeypatch: pytest.MonkeyPatch, bases: tuple[Path, ...], flatpak: Path) -> list[str]:
    _ligar_todos_os_avisos(monkeypatch)
    monkeypatch.setattr(repo_files, "bases_de_instalacao", lambda: bases)
    monkeypatch.setattr(repo_files, "MARCA_DO_FLATPAK", flatpak)
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    avisos = sc.system_warnings()
    assert len(avisos) == 3, avisos
    return avisos


def test_no_clone_cada_frase_cita_o_caminho_achado_que_existe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bases = _base(
        tmp_path / "clone", "install.sh", "scripts/install_udev.sh", "scripts/doctor.sh",
        f"scripts/{SCRIPT}")
    avisos = _avisos(monkeypatch, bases, tmp_path / "sem-flatpak")
    for aviso in avisos:
        assert not RELATIVO.search(aviso), aviso
        caminhos = ABSOLUTO.findall(aviso)
        assert caminhos and all(Path(c).is_file() for c in caminhos), aviso
    assert str(bases[0] / f"scripts/{SCRIPT}") in avisos[2]


def test_no_pacote_a_frase_cita_o_ajudante_de_host_que_veio_nele(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bases = _base(tmp_path / "share", "scripts/install-host-udev.sh", "scripts/doctor.sh")
    avisos = _avisos(monkeypatch, bases, tmp_path / "sem-flatpak")
    ajudante = str(bases[0] / "scripts/install-host-udev.sh")
    assert ajudante in avisos[0] and ajudante in avisos[2]
    assert f"bash {bases[0] / 'scripts/doctor.sh'} --fix" in avisos[1]
    for aviso in avisos:
        assert not RELATIVO.search(aviso), aviso
        assert all(Path(c).is_file() for c in ABSOLUTO.findall(aviso)), aviso


def test_no_flatpak_a_frase_cita_o_comando_do_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    marca = tmp_path / "flatpak-info"
    marca.write_text("[Application]\n", encoding="utf-8")
    bases = _base(tmp_path / "app-share", "scripts/doctor.sh")
    avisos = _avisos(monkeypatch, bases, marca)
    comando = "flatpak info --show-location io.github.hefesto_team.hefesto_dualsense4unix"
    assert comando in avisos[0] and comando in avisos[2]
    assert "/app/" not in avisos[0] + avisos[2]


def test_sem_nada_a_frase_diz_o_gesto_de_atualizar_e_nao_um_caminho(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bases = (tmp_path / "vazio",)
    bases[0].mkdir()
    avisos = _avisos(monkeypatch, bases, tmp_path / "sem-flatpak")
    frase = repo_files.como_atualizar_esta_instalacao(False)
    assert frase in avisos[0] and frase in avisos[2]
    assert "hefesto-dualsense4unix doctor --fix" in avisos[1]
    for aviso in avisos:
        assert not RELATIVO.search(aviso), aviso
