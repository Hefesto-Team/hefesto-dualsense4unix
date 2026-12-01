"""O install grava o que o terminal diz: as regras sem senha, o reinício pendente e o que pulou.

Os casos do shell rodam a ``gravar_o_registro_da_instalacao`` de verdade, com o
``camada_de_maquina.sh`` da árvore e um lar de mentira; os do Python, o leitor e o montador. A
tela só lê o arquivo.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import registro_da_instalacao as rdi

RAIZ = Path(__file__).resolve().parents[2]
CAMADA = RAIZ / "scripts" / "lib" / "camada_de_maquina.sh"
INSTALL = RAIZ / "install.sh"
UNINSTALL = RAIZ / "uninstall.sh"
PONTE = "/etc/sudoers.d/49-hefesto-bt-ponte: mover controle entre adaptadores Bluetooth (grupo)"
PLACA = "/etc/sudoers.d/49-hefesto-placa: a placa de vídeo acordada enquanto um jogo vive"


@pytest.fixture
def estado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    pasta = tmp_path / "estado"
    monkeypatch.setenv("XDG_STATE_HOME", str(pasta))
    return pasta / rdi.APP


def _raiz_com(tmp_path: Path, *, cabo: bool, virtual: bool, boot: str = "boot-a") -> Path:
    raiz = tmp_path / "raiz"
    regras = raiz / "etc" / "udev" / "rules.d"
    regras.mkdir(parents=True)
    if cabo:
        (raiz / rdi.REGRA_DO_CABO).write_text("x")
    if virtual:
        (raiz / rdi.REGRA_DO_VIRTUAL).write_text("x")
    (raiz / rdi.BOOT_ID).parent.mkdir(parents=True)
    (raiz / rdi.BOOT_ID).write_text(boot + "\n")
    return raiz


def test_o_montador_le_as_regras_o_cabo_e_o_boot(tmp_path: Path) -> None:
    raiz = _raiz_com(tmp_path, cabo=True, virtual=False)
    r = rdi.montar([PONTE, "/etc/outra: nada"], ["a", "a", "b"], ["sudo recusado — x"],
                   "reiniciar", raiz=raiz, agora=5.0)
    assert r.regras == {"bt-ponte": rdi.GRAVADA, "placa": rdi.FORA, "atualizador": rdi.FORA}
    assert (r.cabo, r.virtual, r.boot, r.reinicio, r.grupo) == (True, False, "boot-a",
                                                               ["a", "b"], "reiniciar")
    assert r.pulados == ["sudo recusado — x"]


def test_a_regra_que_esta_instalacao_pulou_fica_como_a_anterior(tmp_path: Path) -> None:
    raiz = _raiz_com(tmp_path, cabo=True, virtual=True)
    antes = rdi.montar([PONTE, PLACA], [], [], "pronto", raiz=raiz)
    depois = rdi.montar([], [], ["sudo recusado — ponte pulada"], "pronto", anterior=antes,
                        raiz=raiz)
    assert depois.gravadas() == frozenset({"bt-ponte", "placa"})


def test_o_reinicio_pendente_some_quando_o_boot_muda(tmp_path: Path) -> None:
    r = rdi.montar([], ["o grupo hefesto (o acesso ao controle virtual)"], [], "reiniciar",
                   raiz=_raiz_com(tmp_path, cabo=True, virtual=True, boot="boot-a"))
    assert r.reinicio_pendente("boot-a") == ["o grupo hefesto (o acesso ao controle virtual)"]
    assert r.reinicio_pendente("boot-b") == []


def test_o_leitor_volta_o_que_gravou_e_recusa_o_torto(estado: Path, tmp_path: Path) -> None:
    r = rdi.montar([PLACA], ["x"], [], "fora", raiz=_raiz_com(tmp_path, cabo=False,
                                                                 virtual=True))
    rdi.gravar(r)
    assert rdi.ler() == r
    assert oct(estado.stat().st_mode & 0o777) == "0o700"
    (estado / rdi.ARQUIVO).write_text('{"regras": {"placa": "gravada", "rm -rf": "gravada"},'
                                      ' "grupo": "dono", "reinicio": [1, "ok"]}')
    torto = rdi.ler()
    assert torto is not None
    assert torto.gravadas() == frozenset({"placa"})
    assert (torto.grupo, torto.reinicio) == ("fora", ["ok"])
    (estado / rdi.ARQUIVO).write_text("[]")
    assert rdi.ler() is None


def _rodar_a_camada(estado: Path, corpo: str, extra: dict[str, str] | None = None) -> str:
    script = (f'ROOT_DIR="{RAIZ}"\nsource "{CAMADA}"\n'
              'grupo_pede_novo_login() { return 0; }\n' + corpo)
    ambiente = {**os.environ, "XDG_STATE_HOME": str(estado.parent), **(extra or {})}
    feito = subprocess.run(["bash", "-c", script], env=ambiente, capture_output=True,
                           text=True, timeout=60, check=False)
    assert feito.returncode == 0, feito.stderr
    return feito.stdout


def test_o_install_grava_o_registro_pelo_shell(estado: Path, tmp_path: Path) -> None:
    pulos = tmp_path / "install-pulou-root"
    pulos.write_text("sudo recusado — a placa acordada pulada\n")
    _rodar_a_camada(estado, f"""
_REGRAS_DO_SUDO_GRAVADAS=("{PONTE}")
_REINICIO_PENDENTE=("o driver do DualSense (hid-playstation)")
_PULOS_DE_ROOT="{pulos}"
_PULOS_COMECARAM=1
gravar_o_registro_da_instalacao
""")
    r = rdi.ler()
    assert r is not None
    assert r.gravadas() == frozenset({"bt-ponte"})
    assert r.reinicio == ["o driver do DualSense (hid-playstation)"]
    assert r.pulados == ["sudo recusado — a placa acordada pulada"]
    assert r.grupo == "reiniciar"


def test_o_ensaio_nao_grava_e_o_pulo_de_outra_volta_nao_entra(estado: Path,
                                                              tmp_path: Path) -> None:
    pulos = tmp_path / "install-pulou-root"
    pulos.write_text("sudo recusado — de outra volta\n")
    _rodar_a_camada(estado, "DRY_RUN=1\ngravar_o_registro_da_instalacao\n")
    assert not (estado / rdi.ARQUIVO).exists()
    _rodar_a_camada(estado, f'_PULOS_DE_ROOT="{pulos}"\n_PULOS_COMECARAM=0\n'
                            "gravar_o_registro_da_instalacao\n")
    r = rdi.ler()
    assert r is not None and r.pulados == []


def test_o_fecho_que_diz_o_reinicio_grava_o_registro(estado: Path) -> None:
    """As duas saídas do install (a do formato de pacote e a do nativo) dizem o reinício; quem diz
    grava, com o grupo que a mesma função anota."""
    assert INSTALL.read_text(encoding="utf-8").count("dizer_o_reinicio_pendente\n") == 2
    saida = _rodar_a_camada(estado, "dizer_o_reinicio_pendente\n")
    r = rdi.ler()
    assert r is not None and r.reinicio == ["o grupo hefesto (o acesso ao controle virtual)"]
    assert "o grupo hefesto" in saida


def test_o_desinstalar_apaga_o_registro_e_a_marca() -> None:
    texto = UNINSTALL.read_text(encoding="utf-8")
    nomes = f"{rdi.ARQUIVO} primeiros-passos.json"
    assert f"for _registro in {nomes}; do" in texto


def test_o_leitor_e_so_biblioteca_padrao() -> None:
    fonte = Path(rdi.__file__).read_text(encoding="utf-8")
    assert "hefesto_dualsense4unix" not in re.sub(r'"""[\s\S]*?"""', "", fonte)
    saida = subprocess.run(["python3", "-I", rdi.__file__, "ler"], capture_output=True, text=True,
                           timeout=60, check=False, env={**os.environ, "HOME": "/nonexistent",
                                                         "XDG_STATE_HOME": "/nonexistent"})
    assert saida.returncode == 0 and json.loads(saida.stdout) is None
