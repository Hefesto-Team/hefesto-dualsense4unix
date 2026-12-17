import os
import re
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
_cache_do_xdg="${XDG_CACHE_HOME:-${HOME}/.cache}"
"""


def _bloco() -> str:
    texto = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    inicio = texto.index(COMECO)
    return texto[inicio:texto.index(FIM, inicio)] + "\nfi\n"


def _rodar(lar: Path, cache_do_xdg: Path | None = None) -> Path:
    ambiente = {"HOME": str(lar), "PATH": os.environ["PATH"]}
    if cache_do_xdg is not None:
        ambiente["XDG_CACHE_HOME"] = str(cache_do_xdg)
    subprocess.run(["bash", "-c", PRELUDIO + _bloco()], check=True, timeout=60, env=ambiente)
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


def test_o_cache_fora_do_lugar_de_costume_tambem_nao_vai_para_o_backup(tmp_path: Path) -> None:
    lar = _montar(tmp_path)
    outro = lar / "disco" / "cache"
    do_xdg = outro / "hefesto-dualsense4unix"
    (do_xdg / "pipewire-obra").mkdir(parents=True)
    (do_xdg / "pipewire-obra" / "main.o").write_bytes(b"x" * 65536)
    (do_xdg / "pipewire-backport").mkdir()
    (do_xdg / "pipewire-backport" / "VERSOES-ANTERIORES.txt").write_text("pipewire 1.0\n",
                                                                          encoding="utf-8")
    backup = _rodar(lar, cache_do_xdg=outro)
    guardados = sorted(str(p.relative_to(backup)) for p in backup.rglob("*") if p.is_file())
    assert guardados == [
        ".cache_hefesto-dualsense4unix/bluez-backport/VERSOES-ANTERIORES.txt",
        ".config_hefesto-dualsense4unix/perfil.json",
        "disco_cache_hefesto-dualsense4unix/pipewire-backport/VERSOES-ANTERIORES.txt",
    ]
    assert not do_xdg.exists()
    assert not (lar / ".cache" / "hefesto-dualsense4unix").exists()


INICIO_DO_ESTADO = 'for _estado in "${ESTADOS_DO_HEFESTO[@]}"; do\n    [[ -d "${_estado}" ]] || continue\n'
FIM_DO_ESTADO = '\nif [[ -d "${HOME}/.local/share/hefesto-dualsense4unix" ]]'


def test_o_catalogo_da_vitrine_sai_sem_ir_ao_backup(tmp_path: Path) -> None:
    texto = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    inicio = texto.index(INICIO_DO_ESTADO)
    bloco = texto[inicio:texto.index(FIM_DO_ESTADO, inicio)]
    lar = tmp_path / "lar"
    estado = lar / ".local" / "state" / "hefesto-dualsense4unix"
    (estado / "vitrine").mkdir(parents=True)
    (estado / "vitrine" / "vitrine.json").write_bytes(b"x" * 262144)
    (estado / "vitrine" / "vitrine.json.minisig").write_text("assinatura", encoding="utf-8")
    (estado / "sem-dono.json").write_text("{}", encoding="utf-8")
    backup_dir = lar / ".config" / "hefesto-dualsense4unix.backup-1"
    preludio = (PRELUDIO + f'backup_dir="{backup_dir}"\n'
                f'ESTADOS_DO_HEFESTO=("{estado}")\n')
    subprocess.run(["bash", "-c", preludio + bloco], check=True, timeout=60,
                   env={"HOME": str(lar), "PATH": os.environ["PATH"]})
    guardados = sorted(str(p.relative_to(backup_dir)) for p in backup_dir.rglob("*") if p.is_file())
    assert guardados == [".local_state_hefesto-dualsense4unix/sem-dono.json"]
    assert not (estado / "vitrine").exists()


DEPOIS_DO_DIARIO_DO_KERNEL = 'rm -f "${_kw}"\n        fi\n    done\nfi\n'
FIM_DO_QUE_O_INSTALL_ESCREVEU = 'rmdir "${ESTADO_DO_RADIO}" 2>/dev/null || true\n'
O_QUE_O_INSTALL_ESCREVE = ("install-pulou-root", "install-tempo-por-passo.tsv", "install-pip.log",
                           "install-escolhas")


def _desinstalar_o_estado(lar: Path, estado_do_xdg: Path) -> None:
    texto = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    inicio = texto.index(DEPOIS_DO_DIARIO_DO_KERNEL) + len(DEPOIS_DO_DIARIO_DO_KERNEL)
    bloco = texto[inicio:texto.index(FIM_DO_QUE_O_INSTALL_ESCREVEU, inicio)
                  + len(FIM_DO_QUE_O_INSTALL_ESCREVEU)]
    preludio = (f'ESTADO_DO_RADIO="{estado_do_xdg}"\n'
                f'ESTADOS_DO_HEFESTO=("{estado_do_xdg}" "{lar}/.local/state/hefesto-dualsense4unix")\n')
    subprocess.run(["bash", "-c", preludio + bloco], check=True, timeout=60,
                   env={"HOME": str(lar), "PATH": os.environ["PATH"]})


def test_o_estado_que_o_install_escreveu_sai_e_a_pasta_vazia_junto(tmp_path: Path) -> None:
    lar = tmp_path / "lar"
    estados = (tmp_path / "estado-do-xdg" / "hefesto-dualsense4unix",
               lar / ".local" / "state" / "hefesto-dualsense4unix")
    for estado in estados:
        estado.mkdir(parents=True)
        for nome in O_QUE_O_INSTALL_ESCREVE:
            (estado / nome).write_text("x\n", encoding="utf-8")
    _desinstalar_o_estado(lar, estados[0])
    assert [e for e in estados if e.exists()] == []


def test_o_dado_de_quem_usa_fica_na_pasta_de_estado(tmp_path: Path) -> None:
    lar = tmp_path / "lar"
    estado = lar / ".local" / "state" / "hefesto-dualsense4unix"
    estado.mkdir(parents=True)
    (estado / "install-tempo-por-passo.tsv").write_text("3\t[1/11] x\n", encoding="utf-8")
    (estado / "memoria_dos_jogos.json").write_text("{}", encoding="utf-8")
    _desinstalar_o_estado(lar, estado)
    assert sorted(p.name for p in estado.iterdir()) == ["memoria_dos_jogos.json"]


def test_todo_arquivo_que_o_install_escreve_no_estado_tem_quem_o_tire() -> None:
    install = (RAIZ / "install.sh").read_text(encoding="utf-8")
    uninstall = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    nomes = set(re.findall(
        r"(?:state\}?/hefesto-dualsense4unix|_ESTADO_DO_INSTALL\})/([A-Za-z0-9._-]+)", install))
    assert {"install-pulou-root", "install-tempo-por-passo.tsv"} <= nomes
    sem_dono = sorted(n for n in nomes if not n.startswith("install-") and n not in uninstall)
    assert sem_dono == []
    assert 'rm -f "${_estado}"/install-*' in uninstall
