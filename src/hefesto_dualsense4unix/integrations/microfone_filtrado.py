from __future__ import annotations

import atexit
import contextlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from hefesto_dualsense4unix.integrations import audio_control
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
    PRIORIDADE_SESSAO_DA_PONTE,
    SEM_MEMORIA,
)
from hefesto_dualsense4unix.integrations.filho_de_som import lancar_filho
from hefesto_dualsense4unix.integrations.fontes_de_captura import (
    PREFIXO_SOURCE_VOZ_FILTRADA,
    sufixo_do_canal_do_mic,
)
from hefesto_dualsense4unix.integrations.porta_do_som import (
    Fluxo,
    Leitor,
    NoDeSom,
    baixar_o_que_nasceu_acima_de_cem,
)
from hefesto_dualsense4unix.integrations.vestido_de_dualsense import sem_o_nome_da_sony
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "AJUSTES_DO_FILTRO",
    "BIBLIOTECA_DO_FILTRO",
    "FORMATO_DA_REFERENCIA",
    "PAPEL_DO_FILTRO",
    "PRIORIDADE_DA_VOZ",
    "abrir",
    "conf_do_filtro",
    "de_pe",
    "descricao_da_voz",
    "descricao_do_canal",
    "entrada_do_filtro",
    "entrada_ligada",
    "escoadouro_da_voz",
    "escoar",
    "fechar",
    "fechar_todos",
    "nome_da_voz",
    "voz_de",
    "voz_no_ar",
]

BIBLIOTECA_DO_FILTRO = "aec/libspa-aec-webrtc"

AJUSTES_DO_FILTRO: tuple[tuple[str, str], ...] = (
    ("webrtc.noise_suppression", "true"),
    ("webrtc.high_pass_filter", "true"),
    ("webrtc.extended_filter", "true"),
    ("webrtc.delay_agnostic", "true"),
    ("webrtc.gain_control", "false"),
)

PRIORIDADE_DA_VOZ = PRIORIDADE_SESSAO_DA_PONTE + 1

PAPEL_DO_FILTRO = "voz-filtrada"

FORMATO_DA_REFERENCIA = "stream.dont-remix = true audio.position = [ FL FR ]"

SUFIXO_DA_DESCRICAO = " (voz limpa)"

SEM_NOME_DADO = "Microfone do Controle"

PREFIXO_DO_CRU = "Sem filtro: "

_ESPERA_PELO_FIM_S = 2.0

_CARENCIA_DO_LINK_S = 3.0

_TETO_DA_ESPERA_S = 300.0

_NASCE_EM_S = 1.0

_ESCOA_EM_S = 3.0

_ESCOA = f"timeout --foreground {_ESCOA_EM_S:g} parec \"$@\" | head -c 9600 > /dev/null"


def nome_da_voz(canal: str) -> str:
    marca = sufixo_do_canal_do_mic(canal)
    return f"{PREFIXO_SOURCE_VOZ_FILTRADA}{marca}" if marca else ""


def entrada_do_filtro(canal: str) -> str:
    marca = sufixo_do_canal_do_mic(canal)
    return f"hefesto-voz-entrada-{marca}" if marca else ""


def escoadouro_da_voz(canal: str) -> str:
    marca = sufixo_do_canal_do_mic(canal)
    return f"hefesto-voz-escoa-{marca}" if marca else ""


def descricao_da_voz(descricao: str) -> str:
    base = descricao.strip() or SEM_NOME_DADO
    limpa = sem_o_nome_da_sony(base)
    return f"{base}{SUFIXO_DA_DESCRICAO}" if limpa.startswith(SEM_NOME_DADO) else limpa


def descricao_do_canal(canal: str, descricao: str) -> str:
    if not nome_da_voz(canal):
        return descricao
    de_quem = sem_o_nome_da_sony(descricao).removeprefix("Microfone ").removeprefix("do ")
    return f"{PREFIXO_DO_CRU}{de_quem}"


def conf_do_filtro(
    canal: str, descricao: str, *, prioridade: int = PRIORIDADE_DA_VOZ
) -> str:
    voz = nome_da_voz(canal)
    if not voz:
        return ""
    marca = sufixo_do_canal_do_mic(canal)
    q = json.dumps
    ajustes = " ".join(f"{chave} = {valor}" for chave, valor in AJUSTES_DO_FILTRO)
    papel = " ".join((f"hefesto.papel = {q(PAPEL_DO_FILTRO)}", *SEM_MEMORIA))
    entrada = (
        f"node.name = {q(entrada_do_filtro(canal))} target.object = {q(canal)} "
        f"node.passive = true node.dont-fallback = true {papel}"
    )
    saida = (
        f"node.name = {q(voz)} node.description = {q(descricao_da_voz(descricao))} "
        f"media.class = Audio/Source priority.session = {int(prioridade)}"
    )
    referencia = (
        f"node.name = {q('hefesto-voz-referencia-' + marca)} node.passive = true "
        f"{FORMATO_DA_REFERENCIA} {papel}"
    )
    return "\n".join([
        "context.properties = { log.level = 0 }",
        "context.spa-libs = {",
        "    audio.convert.* = audioconvert/libspa-audioconvert",
        "    support.* = support/libspa-support",
        "}",
        "context.modules = [",
        "    { name = libpipewire-module-rt args = { } flags = [ ifexists nofail ] }",
        "    { name = libpipewire-module-protocol-native }",
        "    { name = libpipewire-module-client-node }",
        "    { name = libpipewire-module-adapter }",
        "    { name = libpipewire-module-echo-cancel",
        "        args = {",
        f"            library.name = {BIBLIOTECA_DO_FILTRO}",
        "            monitor.mode = true",
        "            audio.channels = 1",
        "            audio.position = [ MONO ]",
        f"            aec.args = {{ {ajustes} }}",
        f"            capture.props = {{ {entrada} }}",
        f"            source.props = {{ {saida} }}",
        f"            sink.props = {{ {referencia} }}",
        "        }",
        "    }",
        "]",
        "",
    ])


@dataclass
class _Filtro:
    canal: str
    voz: str
    descricao: str
    conf: str
    proc: Any
    visto: bool = False
    quedas: int = 0
    nasceu: float = field(default_factory=time.monotonic)
    escoa: Any = None

    def vivo(self) -> bool:
        try:
            return self.proc.poll() is None
        except Exception:
            return False

    def escoando(self) -> bool:
        return self.escoa is not None and self.escoa.poll() is None


_DE_PE: dict[str, _Filtro] = {}
_QUEDAS_SEGUIDAS: dict[str, int] = {}
_TRANCA = threading.Lock()


def _lancar_processo(argv: list[str]) -> Any:
    return lancar_filho(
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _pasta_dos_confs() -> str:
    return os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()


def _escrever_o_conf(texto: str) -> str:
    fd, caminho = tempfile.mkstemp(prefix="hefesto-voz-", suffix=".conf", dir=_pasta_dos_confs())
    with os.fdopen(fd, "w", encoding="utf-8") as arquivo:
        arquivo.write(texto)
    return caminho


def _encerrar(*procs: Any) -> None:
    vivos = [proc for proc in procs if proc is not None and proc.poll() is None]
    for proc in vivos:
        proc.terminate()
    for proc in vivos:
        try:
            proc.wait(timeout=_ESPERA_PELO_FIM_S)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def _derrubar(filtro: _Filtro) -> None:
    _encerrar(filtro.escoa, filtro.proc)
    with contextlib.suppress(OSError):
        os.unlink(filtro.conf)


def abrir(
    uniq: str,
    canal: str,
    descricao: str,
    *,
    lancar: Callable[[list[str]], Any] | None = None,
) -> str:
    voz = nome_da_voz(canal)
    if not uniq or not voz:
        return ""
    with _TRANCA:
        ja = _DE_PE.get(uniq)
        if ja is not None and ja.vivo() and ja.canal == canal and ja.descricao == descricao:
            return voz
    fechar(uniq)
    if lancar is None and shutil.which("pipewire") is None:
        logger.info("microfone_filtrado_sem_pipewire", voz=voz)
        return ""
    try:
        caminho = _escrever_o_conf(conf_do_filtro(canal, descricao))
    except OSError:
        logger.warning("microfone_filtrado_sem_conf", exc_info=True)
        return ""
    try:
        proc = (lancar or _lancar_processo)(["pipewire", "-c", caminho])
    except (OSError, ValueError, subprocess.SubprocessError):
        logger.warning("microfone_filtrado_nao_lancou", exc_info=True)
        with contextlib.suppress(OSError):
            os.unlink(caminho)
        return ""
    with _TRANCA:
        _DE_PE[uniq] = _Filtro(
            canal, voz, descricao, caminho, proc, quedas=_QUEDAS_SEGUIDAS.get(uniq, 0)
        )
    logger.info("microfone_filtrado_de_pe", voz=voz)
    audio_control.avisar_no_de_pe(uniq, voz)
    return voz


def fechar(uniq: str, *, de_vez: bool = False) -> bool:
    with _TRANCA:
        filtro = _DE_PE.pop(uniq, None)
        if de_vez:
            _QUEDAS_SEGUIDAS.pop(uniq, None)
    if filtro is None:
        return False
    _derrubar(filtro)
    logger.info("microfone_filtrado_fechado", voz=filtro.voz)
    return True


def argv_do_escoadouro(canal: str) -> list[str]:
    nome = escoadouro_da_voz(canal)
    propriedades = (f"node.name={nome}", f"hefesto.papel={PAPEL_DO_FILTRO}", *SEM_MEMORIA)
    return ["timeout", f"{_ESCOA_EM_S:g}", "sh", "-c", _ESCOA, nome,
            f"--device={nome_da_voz(canal)}", "--raw", "--rate=48000",
            "--channels=1", "--latency-msec=20", f"--client-name={nome}",
            *(f"--property={p}" for p in propriedades)]


def escoar(canal: str, *, lancar: Callable[[list[str]], Any] | None = None) -> bool:
    from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

    with _TRANCA:
        filtro = next((f for f in _DE_PE.values() if f.canal == canal), None)
    if filtro is None or time.monotonic() - filtro.nasceu < _NASCE_EM_S or not filtro.vivo():
        return False
    if filtro.escoando():
        return False
    RETRATO.vem_um_ouvinte_nosso(_ESCOA_EM_S)
    try:
        escoa = filtro.escoa = (lancar or _lancar_processo)(argv_do_escoadouro(canal))
    except (OSError, ValueError, subprocess.SubprocessError):
        logger.warning("microfone_filtrado_nao_escoou", exc_info=True)
        return False
    with _TRANCA:
        de_pe_ainda = any(f is filtro for f in _DE_PE.values())
    if not de_pe_ainda:
        _encerrar(escoa)
    return de_pe_ainda


def voz_de(uniq: str) -> str:
    with _TRANCA:
        filtro = _DE_PE.get(uniq)
    return filtro.voz if filtro is not None and filtro.vivo() else ""


def entrada_ligada(canal: str, fluxos: Sequence[Fluxo], nos: Sequence[NoDeSom]) -> bool | None:
    entrada = entrada_do_filtro(canal)
    cru = next((str(no.indice) for no in nos if no.nome == canal), None)
    fluxo = next((f for f in fluxos if f.propriedades.get("node.name") == entrada), None)
    if not entrada or cru is None or fluxo is None:
        return None
    return fluxo.alvo == cru


def _rodar_pactl(argv: list[str]) -> str | None:
    from hefesto_dualsense4unix.integrations.alto_falante_bt import rodar_pactl

    return rodar_pactl(argv)


def _entrada_ligada_no_servidor(canal: str) -> bool | None:
    from hefesto_dualsense4unix.integrations.alto_falante_bt import rodar_pactl
    from hefesto_dualsense4unix.integrations.porta_do_som import ler_fluxos, ler_nos

    fluxos = ler_fluxos("source-outputs", rodar_pactl)
    nos = ler_nos("sources", rodar_pactl) if fluxos is not None else None
    if fluxos is None or nos is None:
        return None
    return entrada_ligada(canal, fluxos, nos)


def voz_no_ar(
    uniq: str,
    no_ar_no_servidor: Callable[[str], bool | None],
    ligada: Callable[[str], bool | None] | None = None,
    ler: Leitor | None = None,
) -> bool | None:
    with _TRANCA:
        filtro = _DE_PE.get(uniq)
    if filtro is None:
        return None
    filtro.escoando()
    if not filtro.vivo():
        return _caiu(uniq, filtro, de_saida=filtro.visto)
    na_lista = no_ar_no_servidor(filtro.voz)
    if na_lista is None:
        return None
    if na_lista:
        if not filtro.visto:
            baixar_o_que_nasceu_acima_de_cem("sources", filtro.voz, ler or _rodar_pactl)
        filtro.visto = True
        if not _passou_da_carencia(filtro):
            return True
        if (ligada or _entrada_ligada_no_servidor)(filtro.canal) is not False:
            with _TRANCA:
                filtro.quedas = 0
                _QUEDAS_SEGUIDAS.pop(uniq, None)
            return True
        return _caiu(uniq, filtro, recado="microfone_filtrado_entrada_sem_o_cru")
    if filtro.visto:
        return _caiu(uniq, filtro, de_saida=True)
    return _caiu(uniq, filtro, recado="microfone_filtrado_voz_nunca_apareceu")


def _carencia(quedas: int) -> float:
    return min(_CARENCIA_DO_LINK_S * (1 << min(quedas, 16)), _TETO_DA_ESPERA_S)


def _passou_da_carencia(filtro: _Filtro, *, de_saida: bool = False) -> bool:
    espera = 0.0 if de_saida else _carencia(filtro.quedas)
    return time.monotonic() - filtro.nasceu >= espera


def _caiu(uniq: str, filtro: _Filtro, *, de_saida: bool = False, recado: str = "") -> bool | None:
    if not _passou_da_carencia(filtro, de_saida=de_saida):
        return None
    if recado:
        logger.warning(recado, voz=filtro.voz, canal=filtro.canal, quedas=filtro.quedas)
    with _TRANCA:
        _QUEDAS_SEGUIDAS[uniq] = filtro.quedas + 1
    return False


def de_pe() -> dict[str, str]:
    with _TRANCA:
        filtros = dict(_DE_PE)
    return {uniq: f.voz for uniq, f in filtros.items() if f.vivo()}


def fechar_todos() -> int:
    with _TRANCA:
        _QUEDAS_SEGUIDAS.clear()
    return sum(1 for uniq in list(_DE_PE) if fechar(uniq))


atexit.register(fechar_todos)
