from __future__ import annotations

import atexit
import contextlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from hefesto_dualsense4unix.integrations import audio_control
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
    PRIORIDADE_SESSAO_DA_PONTE,
    SEM_MEMORIA,
)
from hefesto_dualsense4unix.integrations.filho_de_som import lancar_filho
from hefesto_dualsense4unix.integrations.fontes_de_captura import (
    PREFIXO_SOURCE_DA_CONVERSA,
    PREFIXO_SOURCE_VOZ_FILTRADA,
    sufixo_do_canal_do_mic,
)
from hefesto_dualsense4unix.integrations.porta_do_som import (
    Fluxo,
    Leitor,
    NoDeSom,
    baixar_o_que_nasceu_acima_de_cem,
)
from hefesto_dualsense4unix.integrations.vestido_de_dualsense import (
    CONTROLE,
    SEPARADOR,
    dono_do_rotulo,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "AJUSTES_DO_FILTRO",
    "BIBLIOTECA_DO_FILTRO",
    "CHAVE_DA_CONVERSA",
    "CLASSE_SEM_LISTA",
    "FORMATO_DA_REFERENCIA",
    "PAPEL_DO_FILTRO",
    "PRIORIDADE_DA_VOZ",
    "ROTULO_DA_VOZ",
    "ROTULO_DO_CRU",
    "TETO_NO_MENU_DO_JOGO",
    "abrir",
    "conf_do_filtro",
    "conversa_de",
    "conversa_do_fluxo",
    "cuidar_das_conversas",
    "de_pe",
    "descricao_da_voz",
    "descricao_do_canal",
    "entrada_da_conversa",
    "entrada_do_filtro",
    "entrada_ligada",
    "escoadouro_da_voz",
    "escoar",
    "fechar",
    "fechar_todos",
    "nome_da_conversa",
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

PRIORIDADE_DA_CONVERSA = 1

CHAVE_DA_CONVERSA = "hefesto.conversa"

PAPEL_DO_FILTRO = "voz-filtrada"

FORMATO_DA_REFERENCIA = "stream.dont-remix = true audio.position = [ FL FR ]"

LATENCIA_DO_FILTRO = "1024/48000"

ROTULO_DA_VOZ = "Voz Limpa"

ROTULO_DO_CRU = "Sem filtro"

TETO_NO_MENU_DO_JOGO = 28

_ESPERA_PELO_FIM_S = 2.0

_CARENCIA_DO_LINK_S = 3.0

_TETO_DA_ESPERA_S = 300.0

_REMARCA_EM_S = 30.0

CLASSE_SEM_LISTA = "Audio/Source/Internal"

_NASCE_MUDO = "node.param.Props = { mute = true }"

_TENTATIVAS = 10

_ENTRE_TENTATIVAS_S = 0.1

_NASCE_EM_S = 1.0

_ESCOA_EM_S = 3.0

_MUDO_LIDO = re.compile(r"Props:mute \([^\n]*\n\s*Bool (true|false)")

_ESCOA = f"timeout --foreground {_ESCOA_EM_S:g} parec \"$@\" | head -c 9600 > /dev/null"


def nome_da_voz(canal: str) -> str:
    marca = sufixo_do_canal_do_mic(canal)
    return f"{PREFIXO_SOURCE_VOZ_FILTRADA}{marca}" if marca else ""


def entrada_do_filtro(canal: str) -> str:
    marca = sufixo_do_canal_do_mic(canal)
    return f"hefesto-voz-entrada-{marca}" if marca else ""


def nome_da_conversa(canal: str) -> str:
    marca = sufixo_do_canal_do_mic(canal)
    return f"{PREFIXO_SOURCE_DA_CONVERSA}{marca}" if marca else ""


def entrada_da_conversa(canal: str) -> str:
    marca = sufixo_do_canal_do_mic(canal)
    return f"hefesto-conversa-entrada-{marca}" if marca else ""


def escoadouro_da_voz(canal: str) -> str:
    marca = sufixo_do_canal_do_mic(canal)
    return f"hefesto-voz-escoa-{marca}" if marca else ""


def _da_peca(peca: str, descricao: str) -> str:
    dono = dono_do_rotulo(descricao) or CONTROLE
    cabe = TETO_NO_MENU_DO_JOGO - len(peca) - len(SEPARADOR)
    nome, _espaco, numero = dono.rpartition(" ")
    if len(dono) > cabe and nome and numero.isdigit():
        dono = f"{nome[: max(1, cabe - len(numero) - 1)].rstrip()} {numero}"
    return f"{peca}{SEPARADOR}{dono}"


def descricao_da_voz(descricao: str) -> str:
    return _da_peca(ROTULO_DA_VOZ, descricao)


def descricao_do_canal(canal: str, descricao: str) -> str:
    if not nome_da_voz(canal):
        return descricao
    return _da_peca(ROTULO_DO_CRU, descricao)


def conf_do_filtro(
    canal: str,
    descricao: str,
    *,
    prioridade: int = PRIORIDADE_DA_VOZ,
    da_conversa: bool = False,
    com_cancelador: bool = False,
) -> str:
    voz = nome_da_conversa(canal) if da_conversa else nome_da_voz(canal)
    if not voz:
        return ""
    marca = sufixo_do_canal_do_mic(canal)
    nome_da_entrada = entrada_da_conversa(canal) if da_conversa else entrada_do_filtro(canal)
    referencia_de = "conversa" if da_conversa else "voz"
    solta = "" if da_conversa or com_cancelador else "node.autoconnect = false "
    q = json.dumps
    ajustes = " ".join(f"{chave} = {valor}" for chave, valor in AJUSTES_DO_FILTRO)
    papel = " ".join((f"hefesto.papel = {q(PAPEL_DO_FILTRO)}", *SEM_MEMORIA))
    entrada = (
        f"node.name = {q(nome_da_entrada)} target.object = {q(canal)} "
        f"node.passive = true node.dont-fallback = true {papel}"
    )
    saida = (
        f"node.name = {q(voz)} node.description = {q(descricao_da_voz(descricao))} "
        f"media.class = {CLASSE_SEM_LISTA if da_conversa else 'Audio/Source'} "
        f"priority.session = {int(prioridade)}"
    )
    if da_conversa:
        saida = " ".join((saida, _NASCE_MUDO, *SEM_MEMORIA))
    referencia = (
        f"node.name = {q(f'hefesto-{referencia_de}-referencia-{marca}')} node.passive = true "
        f"{solta}{FORMATO_DA_REFERENCIA} {papel}"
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
        f"            node.latency = {LATENCIA_DO_FILTRO}",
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
class _Conversa:
    conf: str
    proc: Any
    volume: list[int] | None = None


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
    com_cancelador: bool = False
    perguntas: int = 0
    perguntou: float = field(default_factory=time.monotonic)
    conversa: _Conversa | None = None
    lancou: float = float("-inf")
    lancamentos: int = 0
    marcados: dict[str, float] = field(default_factory=dict)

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
_VEZ_DAS_CONVERSAS = threading.Lock()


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
    _fechar_a_conversa(filtro)
    _encerrar(filtro.escoa, filtro.proc)
    with contextlib.suppress(OSError):
        os.unlink(filtro.conf)


def _erguer(conf: str, lancar: Callable[[list[str]], Any] | None) -> tuple[str, Any] | None:
    try:
        caminho = _escrever_o_conf(conf)
    except OSError:
        logger.warning("microfone_filtrado_sem_conf", exc_info=True)
        return None
    try:
        return caminho, (lancar or _lancar_processo)(["pipewire", "-c", caminho])
    except (OSError, ValueError, subprocess.SubprocessError):
        logger.warning("microfone_filtrado_nao_lancou", exc_info=True)
        with contextlib.suppress(OSError):
            os.unlink(caminho)
        return None


def _metadado(*argv: str) -> str:
    from hefesto_dualsense4unix.integrations import eleicao_de_microfone

    rc, saida = eleicao_de_microfone._rodar(["pw-metadata", "-n", "default", *argv])
    return saida if rc == 0 else ""


def _abrir_o_no(nome: str, porcentos: Sequence[int]) -> bool:
    from hefesto_dualsense4unix.integrations import eleicao_de_microfone

    volumes = " ".join(f"{(min(v, 100) / 100) ** 3:.6f}" for v in porcentos)
    aberto = f"{{ mute = false channelVolumes = [ {volumes} ] }}"
    if eleicao_de_microfone._rodar(["pw-cli", "set-param", nome, "Props", aberto])[0] != 0:
        return False
    rc, lido = eleicao_de_microfone._rodar(["pw-cli", "enum-params", nome, "Props"])
    return rc == 0 and _MUDO_LIDO.findall(lido)[:1] == ["false"]


def _a_regra_desvia() -> bool:
    return f"key:'{CHAVE_DA_CONVERSA}' value:'1'" in _metadado("0", CHAVE_DA_CONVERSA)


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
    com_cancelador = not _a_regra_desvia()
    erguido = _erguer(conf_do_filtro(canal, descricao, com_cancelador=com_cancelador), lancar)
    if erguido is None:
        return ""
    with _TRANCA:
        _DE_PE[uniq] = _Filtro(
            canal, voz, descricao, *erguido, quedas=_QUEDAS_SEGUIDAS.get(uniq, 0),
            com_cancelador=com_cancelador,
        )
    logger.info("microfone_filtrado_de_pe", voz=voz, com_cancelador=com_cancelador)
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


def _fechar_a_conversa(filtro: _Filtro) -> bool:
    with _TRANCA:
        conversa, filtro.conversa = filtro.conversa, None
        marcados, filtro.marcados = filtro.marcados, {}
    if conversa is None:
        return False
    _encerrar(conversa.proc)
    for fluxo in marcados:
        _metadado("-d", fluxo, CHAVE_DA_CONVERSA)
    with contextlib.suppress(OSError):
        os.unlink(conversa.conf)
    logger.info("microfone_da_conversa_fechado", voz=filtro.voz)
    return True


def _abrir_a_conversa(
    filtro: _Filtro, fluxos: Sequence[str], lancar: Callable[[list[str]], Any] | None
) -> None:
    if filtro.conversa is not None and filtro.conversa.proc.poll() is None:
        return
    _fechar_a_conversa(filtro)
    if time.monotonic() - filtro.lancou < _carencia(filtro.lancamentos - 1):
        return
    filtro.lancou = time.monotonic()
    filtro.lancamentos += 1
    conf = conf_do_filtro(
        filtro.canal, filtro.descricao, prioridade=PRIORIDADE_DA_CONVERSA, da_conversa=True)
    erguido = _erguer(conf, lancar)
    if erguido is None:
        return
    with _TRANCA:
        filtro.conversa = _Conversa(*erguido)
        filtro.marcados = dict.fromkeys(fluxos, float("-inf"))
        de_pe_ainda = any(f is filtro for f in _DE_PE.values())
    if not de_pe_ainda:
        _fechar_a_conversa(filtro)
        return
    logger.info("microfone_da_conversa_de_pe", voz=filtro.voz)


def _voz_aberta(filtro: _Filtro, ler: Leitor) -> NoDeSom | None:
    from hefesto_dualsense4unix.integrations.porta_do_som import ler_nos

    for volta in range(_TENTATIVAS):
        if volta:
            time.sleep(_ENTRE_TENTATIVAS_S)
        for no in ler_nos("sources", ler) or ():
            if no.nome == filtro.voz and no.mudo is not None:
                filtro.lancamentos = 0 if no.mudo else filtro.lancamentos
                return None if no.mudo else no
    return None


def _abrir_o_som(filtro: _Filtro, conversa: _Conversa, voz: NoDeSom) -> bool:
    for volta in range(_TENTATIVAS):
        if volta:
            time.sleep(_ENTRE_TENTATIVAS_S)
        if _abrir_o_no(nome_da_conversa(filtro.canal), voz.porcentos):
            conversa.volume = voz.porcentos
            return True
    return False


def _seguir_a_voz(
    filtro: _Filtro,
    na_voz: Sequence[str],
    na_dela: Sequence[str],
    ler: Leitor,
    lancar: Callable[[list[str]], Any] | None,
) -> None:
    voz = _voz_aberta(filtro, ler)
    if voz is None:
        _fechar_a_conversa(filtro)
        return
    _abrir_a_conversa(filtro, (*na_voz, *na_dela), lancar)
    conversa = filtro.conversa
    if conversa is None:
        return
    if conversa.volume != voz.porcentos and not (
        _abrir_o_som(filtro, conversa, voz) and _voz_aberta(filtro, ler)
    ):
        logger.warning("microfone_da_conversa_nao_abriu", voz=filtro.voz)
        _fechar_a_conversa(filtro)
        return
    with _TRANCA:
        filtro.marcados = {
            f: quando for f, quando in filtro.marcados.items() if f in (*na_voz, *na_dela)}
    _marcar(filtro, na_voz)


def _marcar(filtro: _Filtro, fluxos: Sequence[str]) -> None:
    agora = time.monotonic()
    for fluxo in fluxos:
        if agora - filtro.marcados.get(fluxo, float("-inf")) >= _REMARCA_EM_S:
            filtro.marcados[fluxo] = agora
            _metadado(fluxo, CHAVE_DA_CONVERSA, "1")


def _a_regra_chegou(uniq: str, filtro: _Filtro) -> None:
    from hefesto_dualsense4unix.integrations import quem_ouve_o_microfone

    if time.monotonic() - filtro.perguntou < _carencia(filtro.perguntas):
        return
    filtro.perguntou = time.monotonic()
    filtro.perguntas += 1
    if _a_regra_desvia() and quem_ouve_o_microfone.ninguem_ouve(filtro.voz):
        fechar(uniq)
        abrir(uniq, filtro.canal, filtro.descricao)


def cuidar_das_conversas(
    *,
    gravando: Callable[[], Mapping[str, Sequence[str]] | None] | None = None,
    ler: Leitor | None = None,
    lancar: Callable[[list[str]], Any] | None = None,
) -> None:
    from hefesto_dualsense4unix.integrations import quem_ouve_o_microfone

    with _VEZ_DAS_CONVERSAS:
        with _TRANCA:
            filtros = {uniq: f for uniq, f in _DE_PE.items() if f.vivo()}
        for uniq, filtro in filtros.items():
            if filtro.com_cancelador:
                _a_regra_chegou(uniq, filtro)
        soltos = [f for f in filtros.values() if not f.com_cancelador]
        gravam = (gravando or quem_ouve_o_microfone.conversas_por_fonte)() if soltos else None
        leitor = ler or _rodar_pactl
        if gravam is None:
            for filtro in soltos:
                if filtro.conversa is not None and _voz_aberta(filtro, leitor) is None:
                    _fechar_a_conversa(filtro)
            return
        for filtro in soltos:
            na_voz = gravam.get(filtro.voz, ())
            na_dela = gravam.get(nome_da_conversa(filtro.canal), ())
            if na_voz or na_dela:
                _seguir_a_voz(filtro, na_voz, na_dela, leitor, lancar)
            else:
                _fechar_a_conversa(filtro)
                filtro.lancamentos = 0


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


def conversa_de(uniq: str) -> str:
    with _TRANCA:
        filtro = _DE_PE.get(uniq)
        conversa = filtro.conversa if filtro is not None else None
    if filtro is None or conversa is None or conversa.proc.poll() is not None:
        return ""
    return nome_da_conversa(filtro.canal)


def conversa_do_fluxo(fluxo: str) -> str:
    with _TRANCA:
        return next((nome_da_conversa(f.canal) for f in _DE_PE.values()
                     if f.conversa is not None and fluxo in f.marcados), "")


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
    if quedas < 0:
        return 0.0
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
