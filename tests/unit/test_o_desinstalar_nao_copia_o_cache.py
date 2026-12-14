import os
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
COMECO = 'if [[ "${KEEP_CONFIG}" -eq 0 ]]; then\n    backup_dir='
FIM = '\nelse\n    log "configs preservadas'
PRELUDIO = """
log() { :; }
KEEP_CONFIG=0
LISTAS_GUARDADAS_DE=()
LISTAS_GUARDADAS_PARA=()
_cfg_do_xdg="${HOME}/.config"
_dados_do_xdg="${HOME}/.local/share"
_cache_do_xdg="${HOME}/.cache"
"""


def _bloco() -> str:
    texto = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    inicio = texto.index(COMECO)
    return texto[inicio:texto.index(FIM, inicio)] + "\nfi\n"


def _rodar(lar: Path) -> Path:
    subprocess.run(["bash", "-c", PRELUDIO + _bloco()], check=True, timeout=60,
                   env={"HOME": str(lar), "PATH": os.environ["PATH"]})
    backups = sorted((lar / ".config").glob("hefesto-dualsense4unix.backup-*"))
    assert len(backups) == 1
    return backups[0]


def _montar(tmp_path: Path) -> Path:
    lar = tmp_path / "lar"
    config = lar / ".config" / "hefesto-dualsense4unix"
    cache = lar / ".cache" / "hefesto-dualsense4unix"
    config.mkdir(parents=True)
    (config / "perfil.json").write_text("{}", encoding="utf-8")
    (cache / "proton").mkdir(parents=True)
    (cache / "proton" / "GE-Proton11-7-x86_64.tar.gz").write_bytes(b"x" * 65536)
    (cache / "bluez-obra" / "bluez-5.88").mkdir(parents=True)
    (cache / "bluez-obra" / "bluez-5.88" / "main.o").write_bytes(b"x" * 65536)
    (cache / "bluez-backport").mkdir()
    (cache / "bluez-backport" / "VERSOES-ANTERIORES.txt").write_text("bluez 5.72\n", encoding="utf-8")
    return lar


def test_o_backup_guarda_a_config_e_do_cache_so_o_manifesto(tmp_path: Path) -> None:
    lar = _montar(tmp_path)
    backup = _rodar(lar)
    guardados = sorted(str(p.relative_to(backup)) for p in backup.rglob("*") if p.is_file())
    assert guardados == [
        ".cache_hefesto-dualsense4unix/bluez-backport/VERSOES-ANTERIORES.txt",
        ".config_hefesto-dualsense4unix/perfil.json",
    ]


def test_o_cache_e_a_config_saem_do_lugar(tmp_path: Path) -> None:
    lar = _montar(tmp_path)
    _rodar(lar)
    assert not (lar / ".cache" / "hefesto-dualsense4unix").exists()
    assert not (lar / ".config" / "hefesto-dualsense4unix").exists()
