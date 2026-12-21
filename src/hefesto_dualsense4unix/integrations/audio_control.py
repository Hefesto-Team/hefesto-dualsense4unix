from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from typing import Literal

from hefesto_dualsense4unix.core.formas_do_endereco import mascarar
from hefesto_dualsense4unix.integrations.fontes_de_captura import fonte_crua_da_voz
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

SUBPROCESS_TIMEOUT_SEC = 2.0
_MARCAS_DA_FONTE_DO_CONTROLE: tuple[str, ...] = ("dualsense",)

TETO_DO_NO_NASCER_S = 8.0
PASSO_DO_NO_NASCER_S = 0.25

_TRANCA_DO_VOLUME = threading.Lock()
_MUDOU_O_AVISO = threading.Condition(_TRANCA_DO_VOLUME)
_VOLUME_DO_CONTROLE: dict[str, int] = {}
_GERACAO_DO_AVISO: dict[str, int] = {}
_FIOS_DO_AVISO: list[threading.Thread] = []


def fonte_de_captura_do_controle() -> str | None:
    try:
        saida = _rodar_pelo_recuo(
            ["pactl", "list", "short", "sources"],
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SEC,
            check=False,
            env={**os.environ, "LC_ALL": "C"},
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        _avisar("audio_fonte_do_controle_falhou", exc)
        return None
    for linha in (saida or "").splitlines():
        partes = linha.split("\t")
        if len(partes) < 2:
            continue
        nome = partes[1].strip()
        alvo = nome.lower()
        if alvo.endswith(".monitor") or alvo.startswith("alsa_output."):
            continue
        if any(marca in alvo for marca in _MARCAS_DA_FONTE_DO_CONTROLE):
            return nome
    return None


def _texto_do_pactl(argv: list[str]) -> str | None:
    try:
        return _rodar_pelo_recuo(
            argv,
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SEC,
            check=False,
            env={**os.environ, "LC_ALL": "C"},
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        _avisar("audio_fonte_do_uniq_falhou", exc)
        return None


def fonte_de_captura_do_uniq(
    uniq: str, *, mesa: list[str] | None = None
) -> str | None:
    from hefesto_dualsense4unix.integrations import porta_do_som
    from hefesto_dualsense4unix.integrations.fontes_de_captura import (
        CasamentoUSB,
        escolher_fonte,
        fontes_dualsense,
    )
    from hefesto_dualsense4unix.integrations.usb_pai import (
        usb_pai_por_no,
        usb_pai_por_uniq,
    )

    if not uniq:
        return None
    curta = _texto_do_pactl(["pactl", "list", "sources", "short"])
    if curta is None:
        return None
    fontes = fontes_dualsense(curta)
    if not fontes:
        return None
    candidatos = list(mesa) if mesa is not None else []
    if mesa is not None and uniq not in candidatos:
        candidatos.append(uniq)
    usb: CasamentoUSB | None = None
    sysfs = porta_do_som.sysfs_por_no("sources", _texto_do_pactl)
    if sysfs is not None:
        censo = usb_pai_por_uniq(candidatos or [uniq])
        usb = CasamentoUSB(
            por_uniq={u: pai for u, pai in censo.items() if pai},
            por_no=usb_pai_por_no(sysfs),
        )
    return escolher_fonte(fontes, uniq, candidatos, usb)


_NO_QUE_NAO_EXISTE = "No such entity"


def definir_volume_da_captura(volume_pct: int, *, fonte: str | None) -> bool:
    alvo = fonte
    if not alvo:
        return False
    pct = max(0, min(100, int(volume_pct)))
    try:
        r = _rodar_pelo_recuo(
            ["pactl", "set-source-volume", alvo, f"{pct}%"],
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SEC,
            check=False,
            env={**os.environ, "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        _avisar("audio_volume_captura_falhou", exc, fonte=alvo)
        return False
    if r.returncode != 0:
        err = (r.stderr or "").strip()[:120]
        if _NO_QUE_NAO_EXISTE in err:
            logger.info("audio_volume_captura_sem_o_no", fonte=alvo)
            return False
        logger.warning("audio_volume_captura_recusado", fonte=alvo, rc=r.returncode, err=err)
        return False
    return True


def no_de_captura_listado(no: str) -> bool:
    return _no_listado(no)


def _chave_do_controle(uniq: str | None) -> str:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    texto = str(uniq or "")
    return (norm_mac(texto) if texto else None) or texto


def guardar_o_volume_do_controle(uniq: str | None, volume_pct: int) -> None:
    chave = _chave_do_controle(uniq)
    if not chave:
        return
    with _TRANCA_DO_VOLUME:
        _VOLUME_DO_CONTROLE[chave] = max(0, min(100, int(volume_pct)))


def volume_guardado_do_controle(uniq: str | None) -> int | None:
    with _TRANCA_DO_VOLUME:
        return _VOLUME_DO_CONTROLE.get(_chave_do_controle(uniq))


def esquecer_os_volumes_dos_controles() -> None:
    with _TRANCA_DO_VOLUME:
        _VOLUME_DO_CONTROLE.clear()
        _GERACAO_DO_AVISO.clear()
        _MUDOU_O_AVISO.notify_all()


def registrar_o_desfecho_do_volume(
    uniq: str | None,
    desfecho: Literal["aplicado", "sem_fonte", "recusado"],
    *,
    volume: int | None,
    origem: str,
    fonte: str | None = None,
) -> None:
    logger.info(
        "mic_volume_desfecho",
        controle=mascarar(str(uniq)) if uniq else "global",
        desfecho=desfecho,
        volume=volume,
        origem=origem,
        fonte=fonte,
    )


def avisar_no_de_pe(uniq: str | None, no: str) -> threading.Thread | None:
    chave = _chave_do_controle(uniq)
    if not chave or not no:
        return None
    with _TRANCA_DO_VOLUME:
        geracao = _GERACAO_DO_AVISO.get(chave, 0) + 1
        _GERACAO_DO_AVISO[chave] = geracao
        _MUDOU_O_AVISO.notify_all()
        _FIOS_DO_AVISO[:] = [f for f in _FIOS_DO_AVISO if f.is_alive()]
        fio = threading.Thread(
            target=_esperar_o_no,
            args=(chave, str(uniq), no, geracao),
            name="hefesto-volume-do-no",
            daemon=True,
        )
        _FIOS_DO_AVISO.append(fio)
    fio.start()
    return fio


def esperar_os_avisos(teto_s: float) -> bool:
    with _TRANCA_DO_VOLUME:
        fios = list(_FIOS_DO_AVISO)
    limite = time.monotonic() + teto_s
    for fio in fios:
        fio.join(max(0.0, limite - time.monotonic()))
    return not any(f.is_alive() for f in fios)


def _aviso_vigente(chave: str, geracao: int) -> bool:
    with _TRANCA_DO_VOLUME:
        return _GERACAO_DO_AVISO.get(chave) == geracao


def _no_listado(no: str) -> bool:
    curta = _texto_do_pactl(["pactl", "list", "sources", "short"])
    for linha in (curta or "").splitlines():
        partes = linha.split("\t")
        if len(partes) >= 2 and partes[1].strip() == no:
            return True
    return False


def _volume_do_nascimento(chave: str, no: str) -> tuple[int | None, str]:
    guardado = volume_guardado_do_controle(chave)
    if guardado is not None:
        return guardado, "pedido"
    crua = fonte_crua_da_voz(no)
    if crua == no:
        return None, ""
    return volume_da_captura(fonte=crua), "crua"


def _esperar_o_no(chave: str, uniq: str, no: str, geracao: int) -> None:
    ultimo: Literal["sem_fonte", "recusado"] = "sem_fonte"
    voltas = max(1, int(TETO_DO_NO_NASCER_S / max(PASSO_DO_NO_NASCER_S, 1e-3)))
    try:
        for volta in range(voltas):
            if not _aviso_vigente(chave, geracao):
                return
            if _no_listado(no):
                volume, de_onde = _volume_do_nascimento(chave, no)
                if not de_onde:
                    return
                if volume is not None and definir_volume_da_captura(volume, fonte=no):
                    pedido = volume_guardado_do_controle(chave)
                    if (pedido is not None and pedido != volume
                            and definir_volume_da_captura(pedido, fonte=no)):
                        volume, de_onde = pedido, "pedido"
                    if no != fonte_crua_da_voz(no):
                        logger.info(
                            "microfone_voz_volume_inicial", controle=mascarar(uniq),
                            fonte=no, volume=volume, de=de_onde,
                        )
                    if de_onde == "pedido":
                        registrar_o_desfecho_do_volume(
                            uniq, "aplicado", volume=volume, origem="no_de_pe", fonte=no
                        )
                    return
                if volume is not None:
                    ultimo = "recusado"
            if volta + 1 < voltas:
                with _MUDOU_O_AVISO:
                    _MUDOU_O_AVISO.wait_for(
                        lambda: _GERACAO_DO_AVISO.get(chave) != geracao, PASSO_DO_NO_NASCER_S
                    )
        if _aviso_vigente(chave, geracao):
            registrar_o_desfecho_do_volume(
                uniq, ultimo, volume=volume_guardado_do_controle(chave),
                origem="no_de_pe", fonte=no,
            )
    except Exception as exc:
        logger.warning("mic_volume_do_no_falhou", fonte=no, err=str(exc))


def volume_da_captura(*, fonte: str | None) -> int | None:
    alvo = fonte
    if not alvo:
        return None
    try:
        saida = _rodar_pelo_recuo(
            ["pactl", "get-source-volume", alvo],
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SEC,
            check=False,
            env={**os.environ, "LC_ALL": "C"},
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    achado = re.search(r"(\d+)%", saida or "")
    return int(achado.group(1)) if achado else None


class PactlEmRecuoError(subprocess.SubprocessError):
    ...


def _rodar_pelo_recuo(
    argv: list[str],
    *,
    timeout: float,
    env: dict[str, str],
    capture_output: bool = True,
    text: Literal[True] = True,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    if argv[:1] != ["pactl"]:
        return subprocess.run(
            argv, capture_output=capture_output, text=text, timeout=timeout,
            check=check, env=env,
        )
    from hefesto_dualsense4unix.integrations import retrato_do_som

    resposta = retrato_do_som.responder(argv)
    if isinstance(resposta, str):
        return subprocess.CompletedProcess(list(argv), 0, stdout=resposta, stderr="")
    if resposta is not None:
        raise PactlEmRecuoError(
            f"o retrato do servidor de som não sabe: {' '.join(argv[1:3])} não saiu"
        )
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import PACTL

    if PACTL.mudo():
        raise PactlEmRecuoError(
            f"pactl em recuo por {PACTL.espera_s:.0f} s: {' '.join(argv[1:3])} não saiu"
        )
    try:
        proc = subprocess.run(
            argv, capture_output=capture_output, text=text, timeout=timeout,
            check=check, env=env,
        )
    except subprocess.TimeoutExpired:
        PACTL.estourou()
        raise
    finally:
        retrato_do_som.escreveu(argv)
    if getattr(proc, "returncode", 0) == 0:
        PACTL.respondeu()
    return proc


def _avisar(evento: str, exc: BaseException, **campos: object) -> None:
    if isinstance(exc, PactlEmRecuoError):
        logger.debug(evento, err=str(exc), **campos)
    else:
        logger.warning(evento, err=str(exc), **campos)


__all__ = [
    "PASSO_DO_NO_NASCER_S",
    "SUBPROCESS_TIMEOUT_SEC",
    "TETO_DO_NO_NASCER_S",
    "PactlEmRecuoError",
    "avisar_no_de_pe",
    "definir_volume_da_captura",
    "esperar_os_avisos",
    "esquecer_os_volumes_dos_controles",
    "fonte_de_captura_do_controle",
    "fonte_de_captura_do_uniq",
    "guardar_o_volume_do_controle",
    "no_de_captura_listado",
    "registrar_o_desfecho_do_volume",
    "volume_da_captura",
    "volume_guardado_do_controle",
]
