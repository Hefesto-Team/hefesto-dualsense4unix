from __future__ import annotations

import contextlib
import importlib.util
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

_WRONG_HOTPLUG_PATTERN = 'SYSTEMD_USER_WANTS}="hefesto-gui-hotplug.service"'
_UDEV_RULES = (
    "/etc/udev/rules.d/73-ps5-controller-hotplug.rules",
    "/etc/udev/rules.d/74-ps5-controller-hotplug-bt.rules",
)

_PROC_CARDS = "/proc/asound/cards"
_RAIZ_UCM = "/usr/share/alsa/ucm2"
_NOME_DO_DUALSENSE = "Sony Interactive Entertainment DualSense"
_AJUDANTE = "install-host-udev.sh"
_APP_ID_DO_FLATPAK = "io.github.hefesto_team.hefesto_dualsense4unix"


def _ajudante_de_host_do_pacote() -> str | None:
    from hefesto_dualsense4unix.utils import repo_files

    if repo_files.MARCA_DO_FLATPAK.is_file() or os.environ.get("FLATPAK_ID"):
        app_id = os.environ.get("FLATPAK_ID") or _APP_ID_DO_FLATPAK
        return f'"$(flatpak info --show-location {app_id})/files/bin/{_AJUDANTE}"'
    achado = repo_files.encontrar_arquivo_do_repo(f"scripts/{_AJUDANTE}")
    return str(achado) if achado is not None else None


def _conselho_do_host(relpath: str, como_root: bool, reserva: str | None = None) -> str:
    from hefesto_dualsense4unix.utils import repo_files

    prefixo = "rode: sudo bash " if como_root else "rode: bash "
    if repo_files.esta_instalacao_e_um_checkout():
        achado = repo_files.encontrar_arquivo_do_repo(relpath)
        if achado is not None:
            return f"{prefixo}{achado}"
    pacote = _ajudante_de_host_do_pacote()
    if pacote is not None:
        return f"rode: sudo bash {pacote}"
    return reserva or repo_files.como_atualizar_esta_instalacao()


def _udev_hotplug_outdated() -> bool:
    for rule in _UDEV_RULES:
        try:
            text = Path(rule).read_text(encoding="utf-8")
        except OSError:
            continue
        if _WRONG_HOTPLUG_PATTERN in text:
            return True
    return False


_CHAVE_DA_FONTE_CONFIGURADA = "default.configured.audio.source"


def fonte_configurada_do_wireplumber() -> str | None:
    return escolha_configurada_do_wireplumber(_CHAVE_DA_FONTE_CONFIGURADA)


def escolha_configurada_do_wireplumber(chave_pedida: str) -> str | None:
    estado = Path.home() / ".local/state/wireplumber/default-nodes"
    try:
        linhas = estado.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    for linha in linhas:
        chave, igual, valor = linha.partition("=")
        if igual and chave.strip().lower() == chave_pedida:
            return valor.strip() or None
    return None


def _wireplumber_hijacks_mic() -> bool:
    fonte = fonte_configurada_do_wireplumber()
    return fonte is not None and "dualsense" in fonte.lower()


def _dir_dos_dropins() -> Path:
    from hefesto_dualsense4unix.utils.xdg_paths import (
        wireplumber_forma,
        wireplumber_pasta_da_forma,
    )

    return wireplumber_pasta_da_forma(wireplumber_forma(), Path.home() / ".config")


def _marca_do_gesto_do_mic() -> Path:
    estado = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local/state")
    return Path(estado) / "hefesto-dualsense4unix" / "mic-do-dualsense-pedido.conf"


def _dualsense_mic_intended() -> bool:
    from hefesto_dualsense4unix.utils.xdg_paths import wireplumber_nome_do_dropin

    conf = _dir_dos_dropins()
    if (conf / wireplumber_nome_do_dropin("52-hefesto-dualsense-disable-source.conf")).exists():
        return False
    if os.environ.get(
        "HEFESTO_DUALSENSE4UNIX_DUALSENSE_MIC_INTENDED", ""
    ).strip().lower() in ("1", "true", "yes"):
        return True
    if (conf / wireplumber_nome_do_dropin("51-hefesto-dualsense-no-default-source.conf")).exists():
        return False
    return _marca_do_gesto_do_mic().exists()


def _dualsenses_no_cabo_sem_ucm() -> list[str]:
    raiz = Path(_RAIZ_UCM)
    if not (raiz / "ucm.conf").is_file():
        return []
    try:
        linhas = Path(_PROC_CARDS).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    sem = []
    for linha in linhas:
        nome = linha.strip()
        if not nome.startswith(_NOME_DO_DUALSENSE):
            continue
        if not (raiz / "conf.d" / "USB-Audio" / f"{nome}.conf").is_file():
            sem.append(nome)
    return sem


def _conselho_do_doctor() -> str:
    from hefesto_dualsense4unix.utils import repo_files

    achado = repo_files.encontrar_arquivo_do_repo("scripts/doctor.sh")
    if achado is not None:
        return f"rode: bash {achado} --fix"
    return "rode: hefesto-dualsense4unix doctor --fix"


def system_warnings() -> list[str]:
    warnings: list[str] = []
    try:
        if _udev_hotplug_outdated():
            warnings.append(
                "regras udev de hotplug desatualizadas (nome de unit antigo) — "
                + _conselho_do_host("scripts/install_udev.sh", True)
            )
        if not _dualsense_mic_intended() and _wireplumber_hijacks_mic():
            warnings.append(
                "WirePlumber fixou o DualSense como microfone padrão — "
                + _conselho_do_doctor()
            )
        if _dualsenses_no_cabo_sem_ucm():
            warnings.append(
                "DualSense no cabo sem o perfil UCM — a vibração dos jogos da "
                "Sony não chega pelo cabo; "
                + _conselho_do_host("scripts/install_ucm_dualsense.sh", False)
            )
        from hefesto_dualsense4unix.integrations import curas_da_casa

        warnings.extend(curas_da_casa.linhas_de_aviso())
    except Exception:
        return warnings
    return warnings


LINHA_EMULACAO_SEM_MODULO = "emulação de mouse e teclado: módulo uinput ausente nesta instalação"


def emulacao_sem_modulo() -> str | None:
    try:
        presente = importlib.util.find_spec("uinput") is not None
    except (ImportError, ValueError):
        presente = False
    return None if presente else LINHA_EMULACAO_SEM_MODULO


LINHA_LE_A_ENTRADA = (
    "o Hefesto lê o teclado e o pedal declarados em «Pedal e botões USB», na aba Conexões"
)
LINHA_SEM_ACIONADOR_DECLARADO = (
    "nenhum teclado ou pedal declarado em «Pedal e botões USB», na aba Conexões"
)
LINHA_ACIONADOR_FORA = "o teclado ou o pedal declarado não está ligado nesta máquina"
LINHA_ACIONADOR_RECUSADO = (
    "o sistema não deixa ler este aparelho, nem pelo serviço do Hefesto: confira as linhas do "
    "hefesto-hidraw-broker no começo deste diagnóstico")


def permissao_de_ler_a_entrada(
    *,
    raiz: str | None = None,
    abrir: Callable[[str], Any] | None = None,
    declarados: Any = None,
) -> tuple[str, str]:
    from hefesto_dualsense4unix.utils import maquina

    if declarados is None:
        declarados = maquina.carregar_maquina().acionadores
    chaves = {c for c, v in (declarados or {}).items() if isinstance(c, str) and v}
    if not chaves:
        return ("[INFO]", LINHA_SEM_ACIONADOR_DECLARADO)
    base = Path(maquina.RAIZ_DAS_ENTRADAS if raiz is None else raiz)
    abrir = abrir or maquina.abrir_o_aparelho_de_entrada
    ligados = [a for a in maquina.aparelhos_de_entrada(base) if a.chave in chaves]
    leu = False
    for aparelho in ligados:
        try:
            dispositivo = abrir(aparelho.evento)
        except OSError as erro:
            if isinstance(erro, PermissionError):
                nome = aparelho.nome or aparelho.evento
                return ("[WARN]", f"«{nome}»: {LINHA_ACIONADOR_RECUSADO}")
        else:
            with contextlib.suppress(OSError):
                dispositivo.close()
            leu = True
    return ("[ OK ]", LINHA_LE_A_ENTRADA) if leu else ("[INFO]", LINHA_ACIONADOR_FORA)


def contrato_do_pad_em_usb(
    *, raiz_modulos: str = "/sys/module", lib_modules: str | None = None
) -> list[str]:
    try:
        from hefesto_dualsense4unix.integrations import pad_usb

        return pad_usb.contrato_que_falta(raiz_modulos=raiz_modulos, lib_modules=lib_modules)
    except Exception:
        return ["?"]


def vagas_do_pad_em_usb(*, raiz_modulos: str = "/sys/module") -> tuple[int | None, int]:
    try:
        import os

        from hefesto_dualsense4unix.integrations import pad_usb

        caminho = os.path.join(raiz_modulos, "usbip_vudc", "parameters", "num")
        return pad_usb.vagas_do_vudc(caminho), pad_usb.MAX_PADS_USB
    except Exception:
        return None, 0


__all__ = [
    "contrato_do_pad_em_usb",
    "emulacao_sem_modulo",
    "fonte_configurada_do_wireplumber",
    "permissao_de_ler_a_entrada",
    "system_warnings",
    "vagas_do_pad_em_usb",
]


TENTATIVAS_DO_AVISO_DAS_CURAS = 6
ESPERA_DO_AVISO_DAS_CURAS_S = 10.0


def avisar_da_infra_no_boot(dormir: Callable[[float], Any] | None = None) -> None:
    import time

    from hefesto_dualsense4unix.integrations import curas_da_casa
    from hefesto_dualsense4unix.utils.logging_config import get_logger

    logger = get_logger(__name__)
    for detail in [*system_warnings(), emulacao_sem_modulo()]:
        if detail is not None:
            logger.warning("system_check_warning", detail=detail)
    espera = dormir or time.sleep
    for tentativa in range(TENTATIVAS_DO_AVISO_DAS_CURAS):
        if curas_da_casa.avisar_uma_vez_por_kernel() is not False:
            return
        if tentativa + 1 < TENTATIVAS_DO_AVISO_DAS_CURAS:
            espera(ESPERA_DO_AVISO_DAS_CURAS_S)
