from __future__ import annotations

import contextlib
import fcntl
import itertools
import math
import os
import re
import select
import shutil
import subprocess
import threading
import time
from array import array
from collections import deque
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from hefesto_dualsense4unix.integrations import (
    classe_do_rumble,
    envelope_da_haptica,
    pad_usb,
    porta_do_som,
)
from hefesto_dualsense4unix.integrations.alto_falante_bt import (
    CANAIS_DA_HAPTICA,
    o_servidor_e_o_pipewire,
    rodar_pactl,
    serial_do_no,
    subir_sem_salto,
    volumes_do_sink,
)
from hefesto_dualsense4unix.integrations.ciclo_do_servidor import CicloDoServidor
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
    LETRAS_DA_MARCA_DO_APARELHO,
    PREFIXO_DA_MARCA_DO_APARELHO,
    SEM_MEMORIA,
    TAMANHO_DA_MARCA_DO_APARELHO,
    campo_do_controle,
    marca_do_aparelho,
)
from hefesto_dualsense4unix.integrations.filho_de_som import (
    derrubar_leitor_de_pipe,
    lancar_filho,
    lancar_leitor,
)
from hefesto_dualsense4unix.integrations.haptica_bt import TAXA_DE_ENTRADA, TETO_DA_MISTURA
from hefesto_dualsense4unix.integrations.vestido_de_dualsense import (
    PID_DUALSENSE,
    VID_SONY,
    campos_da_identidade,
    campos_do_nome,
    rotulo_da_peca,
    sem_o_nome_da_sony,
)
from hefesto_dualsense4unix.profiles import formas_de_haptica as formas
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


TAXA_DO_ENDPOINT = TAXA_DE_ENTRADA

MOLDE_DO_NOME = (
    "alsa_output.usb-Sony_Interactive_Entertainment_"
    "DualSense_Wireless_Controller_HEFESTO{marca}-00.HiFi__Speaker__sink"
)
MARCA_DO_NOME = "HEFESTO"

MOLDE_DO_NOME_SEM_PORTA = "hefesto_haptica_HEFESTO{marca}"

MARCA_DO_ENSAIO = "hefesto.origem=ensaio"

AGULHAS = (
    "alsa_output.usb-Sony_Interactive_Entertainment_",
    "Wireless_Controller",
    "Speaker__sink",
)
MAX_NOME = 127

PRIORIDADE_DA_SESSAO = 0

CHAVE_DA_VEZ = "api.alsa.card"

PRIORIDADE_DO_RELOGIO = 3000

MOTORES_CHEIOS = 100
VOLUME_CHEIO = 65536

VOLUME_DOS_MOTORES = f"{MOTORES_CHEIOS}%"

DEGRAUS_DO_SILENCIO = ("66%", "33%", "0%")

PASSO_DO_SILENCIO_S = 0.02

PASSO_DO_FLUXO_S = 0.25

PASSOS_ATE_O_FLUXO_FIRMAR = 24

NOME_DA_HAPTICA_DO_CONTROLE = "Motores"

_MODULO_NULL_SINK = "module-null-sink"

_ROTULO_NO_ARGUMENTO = re.compile(r"device\.description='([^']*)'")


@dataclass(frozen=True)
class Ancora:
    syspath: str
    declarado: str
    nome: str = ""
    produto: str = ""


SEM_PORTA = Ancora(syspath="", declarado="")

_TRAVA_DO_CABO = threading.Lock()
_HID_DO_CABO: dict[str, tuple[str, str]] = {}
_HIDRAWS_VISTOS: list[tuple[object, ...] | None] = [None]


def hid_do_cabo(uniq: str) -> tuple[str, str]:
    from hefesto_dualsense4unix.integrations import usb_pai

    chave = "".join(ch for ch in str(uniq or "").lower() if ch in "0123456789abcdef")
    raiz = usb_pai.RAIZ_HIDRAW
    if not chave:
        return "", ""
    try:
        hidraws = (raiz, *sorted((no, _quem_e_o_hidraw(raiz, no)) for no in os.listdir(raiz)))
    except OSError:
        return "", ""
    with _TRAVA_DO_CABO:
        if _HIDRAWS_VISTOS[0] != hidraws:
            _HIDRAWS_VISTOS[0] = hidraws
            _HID_DO_CABO.clear()
        achado = _HID_DO_CABO.get(chave)
    if achado is None:
        achado = usb_pai.hid_usb_do_cabo(chave, raiz=raiz)
        with _TRAVA_DO_CABO:
            if _HIDRAWS_VISTOS[0] == hidraws:
                _HID_DO_CABO[chave] = achado
    return achado


def _quem_e_o_hidraw(raiz: str, no: str) -> str:
    try:
        return os.readlink(os.path.join(raiz, no, "device"))
    except OSError:
        return ""


def ancora_do_cabo(uniq: str) -> Ancora | None:
    interface, produto = hid_do_cabo(uniq)
    if not interface:
        return None
    return Ancora(syspath=os.path.dirname(interface), declarado=interface, produto=produto)


def escolher_a_ancora(
    uniq: str, interface: str | None, espera: bool = False, *, nativo: bool = False
) -> tuple[Ancora | None, bool]:
    if nativo and (cabo := ancora_do_cabo(uniq)) is not None:
        return cabo, False
    do_pad = ancora_da_interface(interface)
    if do_pad is not None or espera:
        return do_pad, espera
    return ancora_do_cabo(uniq), False


def ancora_propria(uniq: str, *, nativo: bool = False) -> Ancora | None:
    interface = pad_usb.interface_do_aparelho(str(uniq or ""))
    return escolher_a_ancora(uniq, interface, nativo=nativo)[0]


def ancora_da_interface(interface: str | None) -> Ancora | None:
    if not interface:
        return None
    return Ancora(syspath=os.path.dirname(interface), declarado=interface)


def e_sem_porta(ancora: object) -> bool:
    return isinstance(ancora, Ancora) and not ancora.declarado


def interfaces_dele(uniq: str) -> set[str]:
    cabo = ancora_do_cabo(uniq)
    return {
        i for i in (pad_usb.interface_do_aparelho(str(uniq or "")), cabo and cabo.declarado) if i
    }


def a_porta_e_dele(uniq: str, ancora: Ancora) -> bool:
    return bool(ancora.declarado) and ancora.declarado in interfaces_dele(uniq)


def na_ordem_dos_assentos(
    marcas: Iterable[str], assento: Callable[[str], int | None]
) -> list[str]:

    def chave(marca: str) -> tuple[int, int, str]:
        valor = assento(marca)
        if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
            return (1, 0, marca)
        return (0, valor, marca)

    return sorted({str(m) for m in marcas}, key=chave)


def campo_da_vez(rotulo: str) -> tuple[str, ...]:
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import numero_do_rotulo

    numero = numero_do_rotulo(rotulo)
    return () if numero is None else (f"{CHAVE_DA_VEZ}={numero - 1}",)


def nome_da_marca(marca: str) -> str:
    if not isinstance(marca, str) or not marca.startswith(PREFIXO_DA_MARCA_DO_APARELHO):
        return ""
    letras = marca[len(PREFIXO_DA_MARCA_DO_APARELHO) :]
    if len(letras) != TAMANHO_DA_MARCA_DO_APARELHO or any(
        ch not in LETRAS_DA_MARCA_DO_APARELHO for ch in letras
    ):
        return ""
    nome = MOLDE_DO_NOME.format(marca=marca)
    return nome if len(nome) <= MAX_NOME else ""


def nome_sem_porta(marca: str) -> str:
    if not nome_da_marca(marca):
        return ""
    return MOLDE_DO_NOME_SEM_PORTA.format(marca=marca)


def nome_do_endpoint(uniq: str) -> str:
    return nome_da_marca(marca_do_aparelho(uniq))


def descricao_da_haptica(uniq: str) -> str:
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
        numero_do_assento,
    )

    dono = str(uniq or "")
    return rotulo_da_peca(
        NOME_DA_HAPTICA_DO_CONTROLE, dono, numero_do_assento(dono), com_a_sony=True
    )


def campos_do_destino(nome: str) -> tuple[str, ...]:
    return (f"api.alsa.split.name={nome}", f"api.alsa.path=pipewire:NODE={nome}") if nome else ()


def propriedades_do_endpoint(uniq: str, ancora: Ancora, rotulo: str | None = None) -> str:
    rotulo = descricao_da_haptica(uniq) if rotulo is None else rotulo
    campos = (
        *campos_da_identidade(ancora.declarado, ancora.produto),
        *(() if e_sem_porta(ancora) else (
            *campos_do_nome(), *campo_da_vez(rotulo), *campos_do_destino(nome_do_endpoint(uniq)))),
        f"device.description='{rotulo}'",
        f"priority.session={PRIORIDADE_DA_SESSAO}",
        f"priority.driver={PRIORIDADE_DO_RELOGIO}",
        "device.icon_name=audio-speakers",
        *campo_do_controle(uniq),
        *SEM_MEMORIA,
    )
    return 'sink_properties="' + " ".join(campos) + '"'


def endpoints_de_pe(
    runner: Callable[[list[str]], str | None] | None = None,
) -> dict[str, list[tuple[str, str]]]:
    return endpoints_de_pe_ou_nada(runner) or {}


def endpoints_de_pe_ou_nada(
    runner: Callable[[list[str]], str | None] | None = None,
) -> dict[str, list[tuple[str, str]]] | None:
    chamar = runner or rodar_pactl
    saida = chamar(["pactl", "list", "short", "modules"])
    if saida is None or not any(
        linha.split("\t")[0].strip().isdigit() and "\t" in linha for linha in saida.splitlines()
    ):
        return None
    de_pe: dict[str, list[tuple[str, str]]] = {}
    for module_id, nome, caminho, _rotulo in _modulos_desta_casa(saida):
        de_pe.setdefault(nome, []).append((module_id, caminho))
    return de_pe


def _modulos_desta_casa(saida: str) -> list[tuple[str, str, str, str]]:
    achados: list[tuple[str, str, str, str]] = []
    for linha in saida.splitlines():
        if _MODULO_NULL_SINK not in linha or MARCA_DO_NOME not in linha:
            continue
        if MARCA_DO_ENSAIO in linha:
            continue
        partes = linha.split("\t")
        if len(partes) < 3 or not partes[0].strip().isdigit():
            continue
        argv = partes[2]
        nome = ""
        caminho = ""
        for pedaco in argv.split():
            if pedaco.startswith("sink_name="):
                nome = pedaco[len("sink_name=") :]
            elif pedaco.startswith("sysfs.path="):
                caminho = pedaco[len("sysfs.path=") :]
        if not nome:
            continue
        rotulo = _ROTULO_NO_ARGUMENTO.search(argv)
        achados.append((partes[0].strip(), nome, caminho, rotulo.group(1) if rotulo else ""))
    return achados


def rotulo_no_ar(
    module_id: str, runner: Callable[[list[str]], str | None] | None = None
) -> str:
    chamar = runner or rodar_pactl
    saida = chamar(["pactl", "list", "short", "modules"]) or ""
    for achado_id, _nome, _caminho, rotulo in _modulos_desta_casa(saida):
        if achado_id == str(module_id):
            return rotulo
    return ""


def nasceu_como_hoje(
    module_id: str, nome: str, runner: Callable[[list[str]], str | None] | None = None
) -> bool:
    chamar = runner or rodar_pactl
    de_hoje = (f"priority.driver={PRIORIDADE_DO_RELOGIO}", *(
        campos_do_destino(nome) if nome.startswith(AGULHAS[0]) else ()))
    for linha in (chamar(["pactl", "list", "short", "modules"]) or "").splitlines():
        partes = linha.split("\t")
        if len(partes) >= 3 and partes[0].strip() == str(module_id):
            return all(campo in partes[2] for campo in de_hoje)
    return True


def a_ancora_pode_ser_dele(uniq: str, caminho: str, outros: Iterable[str] = ()) -> bool:
    proprias = interfaces_dele(uniq)
    if proprias:
        return caminho in proprias
    return pad_usb.sob_o_vhci(caminho) and all(
        caminho not in interfaces_dele(outro) for outro in outros
    )


def varrer_endpoints_orfaos(
    vivos: Iterable[str],
    runner: Callable[[list[str]], str | None] | None = None,
    *,
    de_pe: Mapping[str, Sequence[tuple[str, str]]] | None = None,
    sem_porta: Iterable[str] = (),
    na_mesa: Mapping[str, str] | None = None,
) -> list[str]:
    chamar = runner or rodar_pactl
    esperados = (
        {nome_da_marca(marca) for marca in vivos} | {nome_sem_porta(m) for m in sem_porta}
    ) - {""}
    donos = {nome_da_marca(m): u for m, u in (na_mesa or {}).items()}
    caidos: list[str] = []
    servidor = endpoints_de_pe(chamar) if de_pe is None else de_pe
    for nome, instancias in servidor.items():
        if nome in esperados:
            continue
        for module_id, caminho in instancias:
            if nome in donos and a_ancora_pode_ser_dele(
                donos[nome], caminho, [u for u in donos.values() if u != donos[nome]]
            ):
                continue
            chamar(["pactl", "unload-module", module_id])
            caidos.append(module_id)
    if caidos:
        logger.info("haptica_endpoints_orfaos_derrubados", quantos=len(caidos))
    return caidos


class EndpointDeHaptica:
    marca: str = ""
    uniq: str = ""
    rotulo: str = ""

    def __init__(
        self,
        *,
        uniq: str,
        ancora: Ancora,
        runner: Callable[[list[str]], str | None] | None = None,
        canais: int = CANAIS_DA_HAPTICA,
        taxa_hz: int = TAXA_DO_ENDPOINT,
    ) -> None:
        self.uniq = str(uniq)
        self.marca = marca_do_aparelho(self.uniq)
        self.ancora = ancora
        self.nome = (
            nome_sem_porta(self.marca) if e_sem_porta(ancora) else nome_da_marca(self.marca)
        )
        self.canais = canais
        self.taxa_hz = taxa_hz
        self.runner = runner or rodar_pactl
        self._module_id: str | None = None
        self.rotulo = ""
        self.fluxos_calados: dict[int, bool] = {}

    @property
    def module_id(self) -> str | None:
        return self._module_id

    @property
    def monitor(self) -> str:
        return f"{self.nome}.monitor" if self.nome else ""

    def no_ar(
        self, de_pe: Mapping[str, Sequence[tuple[str, str]]] | None = None
    ) -> bool | None:
        if self._module_id is None:
            return False
        servidor = endpoints_de_pe_ou_nada(self.runner) if de_pe is None else de_pe
        if servidor is None:
            return None
        return any(m == self._module_id for m, _caminho in servidor.get(self.nome, ()))

    def iniciar(self) -> bool:
        if self._module_id is not None:
            if self.no_ar() is not False:
                return True
            logger.warning(
                "haptica_endpoint_sumiu_por_fora", controle=self.marca, module_id=self._module_id
            )
            self._module_id = None
            self.rotulo = ""
        if not self.nome:
            logger.info("haptica_endpoint_sem_identidade")
            return False
        if not e_sem_porta(self.ancora) and not a_porta_e_dele(self.uniq, self.ancora):
            logger.warning(
                "haptica_endpoint_recusa_porta_alheia",
                controle=self.marca,
                ancora=self.ancora.syspath,
            )
            return False
        instancias = endpoints_de_pe(self.runner).get(self.nome, [])
        iguais = [
            m
            for m, caminho in instancias
            if caminho == self.ancora.declarado and (
                nasceu_como_hoje(m, self.nome, self.runner) or self._fluxos_do_no() != {})
        ]
        if iguais:
            self._module_id = iguais[0]
            for sobrando in [m for m, _ in instancias if m != iguais[0]]:
                self.runner(["pactl", "unload-module", sobrando])
            self.rotulo = rotulo_no_ar(iguais[0], self.runner)
            logger.info(
                "haptica_endpoint_adotado",
                controle=self.marca,
                sink=self.nome,
                derrubados=len(instancias) - 1,
            )
            return True
        for velho, _caminho in instancias:
            self.runner(["pactl", "unload-module", velho])
        if instancias:
            logger.info(
                "haptica_endpoint_de_ancora_velha_derrubado",
                controle=self.marca,
                quantos=len(instancias),
            )
        if not self._carregar(self.rotulo_de_agora()):
            logger.warning("haptica_endpoint_nao_subiu", controle=self.marca)
            return False
        logger.info(
            "haptica_endpoint_publicado",
            controle=self.marca,
            sink=self.nome,
            ancora=self.ancora.syspath,
        )
        fluxos = self._fluxos_que_so_querem_este_no()
        for indice in fluxos:
            self.runner(["pactl", "move-sink-input", str(indice), self.nome])
        self._firmar_os_fluxos(fluxos)
        return True

    def _carregar(self, rotulo: str) -> bool:
        saida = self.runner(
            [
                "pactl",
                "load-module",
                _MODULO_NULL_SINK,
                f"sink_name={self.nome}",
                "format=float32le",
                f"rate={self.taxa_hz}",
                f"channels={self.canais}",
                "channel_map=front-left,front-right,rear-left,rear-right",
                propriedades_do_endpoint(self.uniq, self.ancora, rotulo),
            ]
        )
        linhas = [ln.strip() for ln in (saida or "").splitlines() if ln.strip()]
        if not linhas or not linhas[-1].isdigit():
            return False
        self._module_id = linhas[-1]
        self.rotulo = rotulo
        self._ligar_os_motores()
        return True


    def rotulo_de_agora(self) -> str:
        rotulo = descricao_da_haptica(self.uniq)
        return sem_o_nome_da_sony(rotulo) if e_sem_porta(self.ancora) else rotulo

    def rotulo_envelheceu(self) -> bool:
        return bool(self._rotulo_novo())

    def _rotulo_novo(self) -> str:
        if self._module_id is None or not self.rotulo:
            return ""
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            rotulo_envelheceu,
        )

        try:
            de_agora = self.rotulo_de_agora()
            return de_agora if rotulo_envelheceu(self.rotulo, de_agora) else ""
        except Exception:  # pragma: no cover
            logger.debug("haptica_rotulo_de_agora_ilegivel", controle=self.marca, exc_info=True)
            return ""

    def renovar_o_rotulo(self, *, devolver: bool = True) -> bool:
        self.fluxos_calados = {}
        module_id = self._module_id
        de_agora = self._rotulo_novo()
        if module_id is None or not de_agora:
            return False
        velho = self.rotulo
        calados = self._calar()
        self.runner(["pactl", "unload-module", module_id])
        self._module_id = None
        if self._carregar(de_agora):
            logger.info(
                "haptica_rotulo_renovado", controle=self.marca, no_ar=velho, de_agora=de_agora
            )
            self._entregar(calados, devolver)
            return True
        logger.warning("haptica_rotulo_novo_nao_subiu", controle=self.marca, de_agora=de_agora)
        if self._carregar(velho):
            logger.info("haptica_endpoint_voltou_com_o_rotulo_velho", controle=self.marca)
            self._entregar(calados, devolver)
        else:
            self.rotulo = ""
            logger.warning("haptica_endpoint_sumiu_ao_renovar", controle=self.marca)
        return False

    def _fluxos_do_no(self) -> dict[int, bool] | None:
        sinks = self.runner(["pactl", "list", "short", "sinks"])
        if sinks is None:
            return None
        indice = next(
            (c[0].strip() for c in (ln.split("\t") for ln in sinks.splitlines())
             if len(c) > 1 and c[1] == self.nome),
            None,
        )
        if indice is None:
            return {}
        fluxos = porta_do_som.ler_fluxos("sink-inputs", self.runner)
        if fluxos is None:
            return None
        return {f.indice: bool(f.mudo) for f in fluxos if f.alvo == indice}

    def _fluxos_que_so_querem_este_no(self) -> list[int]:
        return [
            f.indice
            for f in porta_do_som.ler_fluxos("sink-inputs", self.runner) or ()
            if f.propriedades.get("target.object") == self.nome
            and f.propriedades.get("node.dont-reconnect") != "true"
        ]

    def _calar(self) -> dict[int, bool]:
        for degrau in DEGRAUS_DO_SILENCIO:
            self.runner(["pactl", "set-sink-volume", self.nome, degrau])
            time.sleep(PASSO_DO_SILENCIO_S)
        fluxos = self._fluxos_do_no() or {}
        calados: dict[int, bool] = {i: mudo for i, mudo in fluxos.items() if not mudo}
        for indice in calados:
            self.runner(["pactl", "set-sink-input-mute", str(indice), "1"])
        restantes = self._fluxos_do_no()
        if restantes is not None and all(restantes.values()):
            self.runner(["pactl", "set-sink-volume", self.nome, *[VOLUME_DOS_MOTORES] * 4])
            time.sleep(PASSO_DO_SILENCIO_S)
        logger.info("haptica_calou_antes_de_renascer", controle=self.marca, fluxos=len(calados))
        return calados

    def _entregar(self, calados: Mapping[int, bool], devolver: bool) -> None:
        if devolver:
            self.receber_os_fluxos(calados)
        else:
            self.fluxos_calados = dict(calados)

    def receber_os_fluxos(self, calados: Mapping[int, bool]) -> None:
        perdidos = []
        for indice in sorted(calados):
            movido = self.runner(["pactl", "move-sink-input", str(indice), self.nome])
            if movido is None:
                perdidos.append(indice)
                continue
            self.runner(["pactl", "set-sink-input-mute", str(indice), "0"])
        if calados:
            logger.info(
                "haptica_fluxos_voltaram", controle=self.marca, fluxos=len(calados) - len(perdidos))
        if perdidos:
            logger.warning("haptica_fluxo_sumiu_ao_renascer", controle=self.marca, fluxos=perdidos)
        self._firmar_os_fluxos(calados.keys() - set(perdidos))

    def _firmar_os_fluxos(self, indices: Iterable[int]) -> None:
        if de_quem := frozenset(indices):
            threading.Thread(
                target=self._segurar_os_fluxos, args=(self._module_id, de_quem),
                name="hefesto-haptica-fluxos", daemon=True,
            ).start()

    def _segurar_os_fluxos(self, module_id: str | None, indices: frozenset[int]) -> None:
        for passo in range(PASSOS_ATE_O_FLUXO_FIRMAR):
            time.sleep(PASSO_DO_FLUXO_S)
            if self._module_id != module_id:
                return
            aqui = self._fluxos_do_no()
            vivos = {f.indice for f in porta_do_som.ler_fluxos("sink-inputs", self.runner) or ()}
            if aqui is None:
                continue
            for indice in sorted((indices & vivos) - aqui.keys()):
                movido = self.runner(["pactl", "move-sink-input", str(indice), self.nome])
                logger.info("haptica_fluxo_trazido_de_novo", controle=self.marca, fluxo=indice,
                            passo=passo + 1, aceito=movido is not None)

    def _ligar_os_motores(self) -> None:
        try:
            eram = volumes_do_sink(self.nome, self.runner) or [0] * 4
            subir_sem_salto(self.nome, eram[:4], MOTORES_CHEIOS, self.runner)
        except Exception as exc:  # pragma: no cover
            logger.warning("haptica_motores_sem_volume", controle=self.marca, err=str(exc))
            return
        logger.info("haptica_motores_ligados", controle=self.marca, volume=VOLUME_DOS_MOTORES)

    def parar(self) -> None:
        if self._module_id is None:
            return
        for indice in self._fluxos_que_so_querem_este_no():
            self.runner(["pactl", "kill-sink-input", str(indice)])
        self.runner(["pactl", "unload-module", self._module_id])
        logger.info("haptica_endpoint_derrubado", controle=self.marca, sink=self.nome)
        self._module_id = None

    def __enter__(self) -> EndpointDeHaptica:
        self.iniciar()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.parar()


FREQUENCIA_DO_FORTE_HZ = 60
FREQUENCIA_DO_FRACO_HZ = 160

QUADROS_POR_BLOCO = 480

QUADROS_DO_CICLO = 2400

FOLGA_DO_TOCADOR_S = 3.0

LATENCIA_DO_TOCADOR_MS = 20

RECUSA_DO_TOCADOR_S = 60.0

RECUO_INICIAL_DO_TOCADOR_S = 1.0

VIVO_QUE_ZERA_O_RECUO_S = 10.0

PRAZO_DO_NO_RENOVADO_S = 3.0

REPOSICAO_MAXIMA_S = 0.5

SAIDAS_SEM_RECUSA = frozenset({"silencio", "trocou_de_endpoint", "parado", "no_renovado"})

SAIDAS_QUE_ZERAM_O_RECUO = frozenset({"silencio", "trocou_de_endpoint"})

PRAZO_DA_ESCRITA_S = 1.0

CANO_DO_TOCADOR = 4096

LEITURAS_ATE_A_VIA = 4

ESPERAS_DA_CONFERENCIA_S: tuple[float, ...] = (0.3, 0.7, 1.0)

MARCA_DO_TOCADOR = "hefesto-haptica-do-rumble-"

_TAXA = TAXA_DO_ENDPOINT
_BYTES_POR_QUADRO = 4 * CANAIS_DA_HAPTICA


def _seno(frequencia: int) -> array[float]:
    return array(
        "f",
        (math.sin(2.0 * math.pi * frequencia * i / _TAXA) for i in range(QUADROS_DO_CICLO)),
    )


_SENO_DO_FORTE = np.array(_seno(FREQUENCIA_DO_FORTE_HZ), dtype=np.float64)
_SENO_DO_FRACO = np.array(_seno(FREQUENCIA_DO_FRACO_HZ), dtype=np.float64)
_BLOCO_MUDO = bytes(QUADROS_POR_BLOCO * _BYTES_POR_QUADRO)
_FLOAT32_LE = np.dtype("<f4")

JOELHO_DA_MISTURA = 0.85
ATAQUE_DO_LIMITADOR_QUADROS = 48
SOLTURA_DO_LIMITADOR_S = 0.08
LEITURA_DO_GANHO_S = 0.5


class LimitadorSuave:
    def __init__(self, canais: int = CANAIS_DA_HAPTICA, taxa: int = _TAXA) -> None:
        self._ganho = np.ones(canais, dtype=np.float64)
        self._taxa = int(taxa)

    @property
    def ganho(self) -> np.ndarray:
        return self._ganho.copy()

    def passar(self, quadros: np.ndarray, tetos: np.ndarray) -> np.ndarray:
        n = len(quadros)
        joelho = tetos * JOELHO_DA_MISTURA
        pico = np.abs(quadros).max(axis=0) if n else np.zeros_like(tetos)
        if not n or (bool((self._ganho == 1.0).all()) and bool((pico <= joelho).all())):
            return quadros
        alvo = np.where(pico > tetos, tetos / np.maximum(pico, 1e-12), 1.0)
        antes = self._ganho
        descendo = alvo < antes
        subida = 1.0 - math.exp(-n / (self._taxa * SOLTURA_DO_LIMITADOR_S))
        fim = np.where(descendo, alvo, antes + (alvo - antes) * subida)
        fim = np.where(fim > 1.0 - 1e-4, 1.0, fim)
        passos = np.where(descendo, min(n, ATAQUE_DO_LIMITADOR_QUADROS), n)
        andado = np.minimum((np.arange(1, n + 1, dtype=np.float64)[:, None]) / passos, 1.0)
        z = quadros * (antes + (fim - antes) * andado)
        self._ganho = fim
        absoluto = np.abs(z)
        folga = tetos - joelho
        sobre = absoluto > joelho
        if not bool(sobre.any()):
            return z
        dobrado = joelho + folga * np.tanh((absoluto - joelho) / folga)
        return np.copysign(np.where(sobre, dobrado, absoluto), z)


def ganho_do_perfil(dono: str) -> float:
    from hefesto_dualsense4unix.daemon.ganho_da_haptica import GANHO

    return float(GANHO.fator(dono or None))


def ganho_nosso_do_perfil(dono: str) -> float:
    from hefesto_dualsense4unix.daemon.ganho_da_haptica import GANHO

    return float(GANHO.fator_nosso(dono or None))


def versao_do_ganho() -> int:
    from hefesto_dualsense4unix.daemon.ganho_da_haptica import GANHO

    return int(GANHO.versao)


def juntar_o_nosso(bloco: bytes, nosso: bytes, desconto: float) -> bytes:
    rumble = np.frombuffer(bloco, dtype=_FLOAT32_LE).astype(np.float64)
    extra = np.frombuffer(nosso, dtype=_FLOAT32_LE).astype(np.float64)
    return (rumble + extra * float(desconto)).astype(_FLOAT32_LE).tobytes()


def rotulo_do_tocador(marca: str) -> str:
    return f"{MARCA_DO_TOCADOR}{str(marca).lower()}"


def _amplitude(nivel: int) -> float:
    return max(0, min(255, int(nivel))) / 255.0


def bloco_da_haptica(
    fraco: int,
    forte: int,
    *,
    fase: int = 0,
    antes: tuple[int, int] | None = None,
) -> bytes:
    fraco0, forte0 = antes if antes is not None else (fraco, forte)
    a0, a1 = _amplitude(forte0), _amplitude(forte)
    b0, b1 = _amplitude(fraco0), _amplitude(fraco)
    if not (a0 or a1 or b0 or b1):
        return _BLOCO_MUDO
    indices, rampa_a, rampa_b = _rampas(fase, a0, a1, b0, b1)
    return _quadros_de(rampa_a * _SENO_DO_FORTE[indices], rampa_b * _SENO_DO_FRACO[indices])


def _rampas(
    fase: int, a0: float, a1: float, b0: float, b1: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    n = QUADROS_POR_BLOCO
    passos = np.arange(n, dtype=np.float64)
    indices = (int(fase) % QUADROS_DO_CICLO + np.arange(n)) % QUADROS_DO_CICLO
    return indices, a0 + (a1 - a0) / n * passos, b0 + (b1 - b0) / n * passos


def _quadros_de(forte: np.ndarray, fraco: np.ndarray) -> bytes:
    quadros = np.zeros((len(forte), CANAIS_DA_HAPTICA), dtype=_FLOAT32_LE)
    quadros[:, 2] = forte
    quadros[:, 3] = fraco
    return quadros.tobytes()


def _rms(valores: np.ndarray) -> float:
    if not len(valores):
        return 0.0
    return math.sqrt(sum((valores * valores).tolist()) / len(valores))


def _canal_que_nao_perde(timbre: np.ndarray, seno: np.ndarray) -> np.ndarray:
    alvo, tem = _rms(seno), _rms(timbre)
    if tem >= alvo:
        return timbre
    if tem <= 0.0:
        return seno
    ganho = alvo / tem
    for _ in range(_SUBIDAS_DO_TIMBRE):
        subido = np.clip(timbre * ganho, -1.0, 1.0)
        if _rms(subido) >= alvo:
            return subido
        ganho *= 1.5
    return seno


_SUBIDAS_DO_TIMBRE = 8


def bloco_com_timbre(
    fraco: int,
    forte: int,
    timbre: str | None,
    *,
    fase: int = 0,
    antes: tuple[int, int] | None = None,
) -> bytes:
    if timbre is None:
        return bloco_da_haptica(fraco, forte, fase=fase, antes=antes)
    fraco0, forte0 = antes if antes is not None else (fraco, forte)
    a0, a1 = _amplitude(forte0), _amplitude(forte)
    b0, b1 = _amplitude(fraco0), _amplitude(fraco)
    if not (a0 or a1 or b0 or b1):
        return _BLOCO_MUDO
    indices, rampa_a, rampa_b = _rampas(fase, a0, a1, b0, b1)
    do_forte, do_fraco = (
        np.asarray(c, dtype=np.float64)[indices]
        for c in formas.ciclos_do_timbre(timbre, QUADROS_DO_CICLO, _TAXA)
    )
    return _quadros_de(
        _canal_que_nao_perde(rampa_a * do_forte, rampa_a * _SENO_DO_FORTE[indices]),
        _canal_que_nao_perde(rampa_b * do_fraco, rampa_b * _SENO_DO_FRACO[indices]),
    )


FREQUENCIA_DO_TOQUE_HZ = formas.FORMAS[formas.TOQUE].componentes[0][0]
QUADROS_DO_CORPO_NA_FILA = _TAXA // 10
TIQUES_DO_TATO_POR_S = 60
ALVO_DO_CORPO_NA_FILA = 2 * _TAXA // TIQUES_DO_TATO_POR_S
VALIDADE_DOS_LADOS_S = 1.0
CANAIS_DO_LADO: dict[str, tuple[int, ...]] = {
    "esquerdo": (2,),
    "direito": (3,),
    "centro": (2, 3),
}


def forma_do_toque(
    energia: float, duracao_ms: int, forma: str = formas.TOQUE
) -> array[float]:
    return formas.amostras(forma, energia, duracao_ms, _TAXA)


def misturar_o_toque(
    bloco: bytes, toque: array[float] | np.ndarray, inicio: int, canais: tuple[int, ...]
) -> bytes:
    quadros = np.frombuffer(bloco, dtype=_FLOAT32_LE).reshape(-1, CANAIS_DA_HAPTICA)
    k = max(0, min(len(quadros), len(toque) - inicio))
    if not k:
        return bloco
    trecho = np.asarray(toque[inicio:inicio + k], dtype=np.float64)
    soma = quadros.copy()
    for canal in canais:
        soma[:k, canal] = quadros[:k, canal].astype(np.float64) + trecho
    return soma.tobytes()


def somar_os_corpos(
    bloco: bytes, corpos: Sequence[tuple[array[float], tuple[int, ...]]]
) -> bytes:
    quadros = np.frombuffer(bloco, dtype=_FLOAT32_LE).reshape(-1, CANAIS_DA_HAPTICA)
    soma = quadros.astype(np.float64)
    for trecho, canais in corpos:
        k = min(len(quadros), len(trecho))
        valores = np.asarray(trecho[:k], dtype=np.float64)
        for canal in canais:
            soma[:k, canal] += valores
    return soma.astype(_FLOAT32_LE).tobytes()


def somar_os_lados(
    bloco: bytes, lados: tuple[int, int], antes: tuple[int, int], fase: int
) -> bytes:
    camada = np.frombuffer(
        bloco_da_haptica(lados[1], lados[0], fase=fase, antes=antes[::-1]), dtype=_FLOAT32_LE
    ).reshape(-1, CANAIS_DA_HAPTICA)
    for canal in (*CANAIS_DO_LADO["esquerdo"], *CANAIS_DO_LADO["direito"]):
        bloco = misturar_o_toque(bloco, camada[:, canal], 0, (canal,))
    return bloco


def argv_do_tocador(
    sink: str,
    rotulo: str,
    runner: Callable[[list[str]], str | None] | None = None,
    *,
    achar: Callable[[str], str | None] = shutil.which,
) -> list[str]:
    if not sink or not rotulo:
        return []
    recuo_proibido = (
        "node.dont-fallback=true",
        "node.dont-reconnect=true",
        *SEM_MEMORIA,
    )
    if achar("pw-cat") is not None:
        serial = serial_do_no(sink) if o_servidor_e_o_pipewire(runner) else None
        if serial is not None:
            raw = ("--raw",) if porta_do_som.aceita_raw_no_pipewire("pw-cat", achar) else ()
            return [
                "pw-cat", "--playback", *raw,
                f"--target={serial}",
                f"--rate={_TAXA}", f"--channels={CANAIS_DA_HAPTICA}", "--format=f32",
                "--channel-map=FL,FR,RL,RR", f"--latency={LATENCIA_DO_TOCADOR_MS}ms",
                "--volume=1.0",
                "-P", " ".join((f"node.name={rotulo}", f"media.name={rotulo}", *recuo_proibido)),
                "-",
            ]
    if achar("pacat") is not None:
        return [
            "pacat", "--playback", "--raw", f"--device={sink}",
            f"--rate={_TAXA}", f"--channels={CANAIS_DA_HAPTICA}", "--format=float32le",
            "--channel-map=front-left,front-right,rear-left,rear-right",
            f"--latency-msec={LATENCIA_DO_TOCADOR_MS}", "--volume=65536",
            f"--client-name={rotulo}", f"--stream-name={rotulo}",
            f"--property=node.name={rotulo}",
            *(f"--property={p}" for p in recuo_proibido),
        ]
    return []


def conferir_o_destino_do_tocador(
    rotulo: str, ler_o_grafo: Callable[[], str | None] | None = None
) -> str | None:
    if not rotulo:
        return None
    objetos = porta_do_som.lista_do_json((ler_o_grafo or porta_do_som.ler_o_grafo)())
    if objetos is None:
        return None
    nomes: dict[int, str] = {}
    meus: set[int] = set()
    for o in objetos:
        if not isinstance(o, dict) or o.get("type") != "PipeWire:Interface:Node":
            continue
        ident = o.get("id")
        props = (o.get("info") or {}).get("props") or {}
        if not isinstance(ident, int):
            continue
        nome = str(props.get("node.name") or "")
        nomes[ident] = nome
        if nome == rotulo:
            meus.add(ident)
    if not meus:
        return None
    for o in objetos:
        if not isinstance(o, dict) or o.get("type") != "PipeWire:Interface:Link":
            continue
        info = o.get("info") or {}
        if info.get("output-node-id") in meus:
            destino = info.get("input-node-id")
            if isinstance(destino, int):
                return nomes.get(destino) or None
    return None


_CANAIS_DO_FORMATO = re.compile(r"\b(\d+)ch\b")


def canais_do_fluxo(fluxo: Any) -> int | None:
    achado = _CANAIS_DO_FORMATO.search(str(getattr(fluxo, "formato", "") or ""))
    propriedades = getattr(fluxo, "propriedades", {}) or {}
    bruto = achado.group(1) if achado else str(propriedades.get("audio.channels", "")).strip()
    return int(bruto) if bruto.isdigit() else None


_MOTORES_REABERTOS: set[int] = set()


def reabrir_os_motores(fluxo: Any, chamar: Callable[[list[str]], str | None]) -> bool:
    canais = [c.bruto for c in fluxo.canais]
    if (len(canais) < CANAIS_DA_HAPTICA or any(canais[2:4]) or not any(canais[:2])
            or fluxo.indice in _MOTORES_REABERTOS):
        return False
    canais[2:4] = [VOLUME_CHEIO] * 2
    if chamar(["pactl", "set-sink-input-volume", str(fluxo.indice), *map(str, canais)]) is None:
        return False
    _MOTORES_REABERTOS.add(fluxo.indice)
    logger.info("haptica_do_jogo_reaberta", fluxo=fluxo.indice)
    return True


ROTULO_DA_ESCUTA = "hefesto-ouvido-dos-motores"
TAXA_DA_ESCUTA = 8_000
LATENCIA_DA_ESCUTA_MS = 50
PISO_DOS_MOTORES_NO_PCM = 128


def argv_da_escuta(indice: int, achar: Callable[[str], str | None] = shutil.which) -> list[str]:
    if achar("parec") is None:
        return []
    return [
        "parec", f"--monitor-stream={indice}", "--raw", "--format=s16le",
        f"--rate={TAXA_DA_ESCUTA}", f"--channels={CANAIS_DA_HAPTICA}",
        "--channel-map=aux0,aux1,aux2,aux3",
        f"--latency-msec={LATENCIA_DA_ESCUTA_MS}", f"--client-name={ROTULO_DA_ESCUTA}",
        f"--property=node.name={ROTULO_DA_ESCUTA}",
    ]


def toca_os_motores(pcm: bytes) -> bool:
    quadro = 2 * CANAIS_DA_HAPTICA
    amostras = memoryview(pcm)[:len(pcm) - len(pcm) % quadro].cast("h")
    return any(
        max(canal, default=0) >= PISO_DOS_MOTORES_NO_PCM
        or min(canal, default=0) <= -PISO_DOS_MOTORES_NO_PCM
        for canal in (amostras[2::4].tolist(), amostras[3::4].tolist())
    )


def pico_dos_motores(pcm: bytes) -> float:
    quadro = 2 * CANAIS_DA_HAPTICA
    amostras = memoryview(pcm)[:len(pcm) - len(pcm) % quadro].cast("h")
    motores = amostras[2::4].tolist() + amostras[3::4].tolist()
    return min(1.0, max(map(abs, motores), default=0) / 32768.0)


class EscutaDosMotores:
    def __init__(
        self,
        montar_argv: Callable[[int], list[str]] = argv_da_escuta,
        abrir: Callable[[list[str]], Any] = lancar_leitor,
        derrubar: Callable[..., Any] = derrubar_leitor_de_pipe,
        ao_pico: Callable[[str, float], object] | None = None,
    ) -> None:
        self._montar_argv = montar_argv
        self._abrir = abrir
        self._derrubar = derrubar
        self._ao_pico = ao_pico
        self._trava = threading.Lock()
        self._fluxos: Mapping[str, frozenset[int]] = {}
        self._tocaram: frozenset[int] = frozenset()
        self._abertos: dict[int, tuple[Any, threading.Thread]] = {}

    def tocou(self, marca: str) -> bool:
        fluxos = self._fluxos.get(marca)
        return fluxos is None or not fluxos.isdisjoint(self._tocaram)

    def casar(self, fluxos: Mapping[str, frozenset[int]]) -> None:
        vivos = frozenset().union(*fluxos.values())
        with self._trava:
            self._fluxos = dict(fluxos)
            self._tocaram &= vivos
            sobram = [self._abertos.pop(i) for i in list(self._abertos) if i not in vivos]
            faltam = vivos - self._tocaram - set(self._abertos)
        for proc, fio in sobram:
            self._derrubar(proc, leitor=fio)
        for indice in sorted(faltam):
            self._escutar(indice)

    def parar(self) -> None:
        self.casar({})

    def _escutar(self, indice: int) -> None:
        argv = self._montar_argv(indice)
        try:
            proc = self._abrir(argv) if argv else None
        except OSError:
            proc = None
        if proc is None:
            with self._trava:
                self._tocaram |= {indice}
            logger.info("haptica_do_jogo_tocou", fluxo=indice, porque="sem_escuta")
            return
        fio = threading.Thread(
            target=self._ler, args=(indice, proc),
            name="hefesto-ouvido-dos-motores", daemon=True,
        )
        with self._trava:
            self._abertos[indice] = (proc, fio)
        fio.start()

    def _ler(self, indice: int, proc: Any) -> None:
        porque = self._ouvir_ate_tocar(proc.stdout)
        segue = porque == "sinal" and self._ao_pico is not None
        with self._trava:
            if indice not in self._abertos:
                return
            if not segue:
                self._abertos.pop(indice)
            if porque:
                self._tocaram |= {indice}
        if porque:
            logger.info("haptica_do_jogo_tocou", fluxo=indice, porque=porque)
        if segue:
            self._dizer_os_picos(indice, proc.stdout)
            with self._trava:
                if self._abertos.pop(indice, None) is None:
                    return
        self._derrubar(proc)

    def _dizer_os_picos(self, indice: int, saida: Any) -> None:
        bloco = TAXA_DA_ESCUTA // 50 * 2 * CANAIS_DA_HAPTICA
        with contextlib.suppress(OSError, ValueError):
            while pcm := saida.read(bloco):
                marca = next((m for m, f in self._fluxos.items() if indice in f), None)
                if marca is not None and self._ao_pico is not None:
                    with contextlib.suppress(Exception):
                        self._ao_pico(marca, pico_dos_motores(pcm))

    @staticmethod
    def _ouvir_ate_tocar(saida: Any) -> str:
        leu = False
        while True:
            try:
                pcm = saida.read(TAXA_DA_ESCUTA // 50 * 2 * CANAIS_DA_HAPTICA)
            except (OSError, ValueError):
                pcm = b""
            if not pcm:
                return "" if leu else "sem_escuta"
            leu = True
            if toca_os_motores(pcm):
                return "sinal"


def fluxos_nos_endpoints(
    nomes: Iterable[str],
    runner: Callable[[list[str]], str | None] | None = None,
    ao_achar: Callable[[str, int], object] | None = None,
) -> tuple[frozenset[str], frozenset[str], frozenset[str]] | None:
    alvos = {n for n in nomes if n}
    if not alvos:
        return frozenset(), frozenset(), frozenset()
    chamar = runner or rodar_pactl
    sinks = chamar(["pactl", "list", "short", "sinks"])
    if sinks is None:
        return None
    por_indice: dict[str, str] = {}
    for linha in sinks.splitlines():
        campos = linha.split("\t")
        if len(campos) > 1 and campos[1] in alvos:
            por_indice[campos[0].strip()] = campos[1]
    if not por_indice:
        return frozenset(), frozenset(), frozenset()
    fluxos = porta_do_som.ler_fluxos("sink-inputs", chamar)
    if fluxos is None:
        return None
    _MOTORES_REABERTOS.intersection_update(f.indice for f in fluxos)
    nossos: set[str] = set()
    com_outro: set[str] = set()
    com_haptica: set[str] = set()
    for fluxo in fluxos:
        cliente = fluxo.cliente
        nosso = any(
            MARCA_DO_TOCADOR in fluxo.propriedades.get(chave, "")
            for chave in ("node.name", "media.name")
        )
        alvo = por_indice.get(fluxo.alvo)
        if alvo is None:
            continue
        sem_cliente = cliente in ("", "n/a", "-")
        if nosso:
            if not sem_cliente:
                nossos.add(cliente)
        elif not sem_cliente:
            com_outro.add(alvo)
            if (canais_do_fluxo(fluxo) or 0) >= CANAIS_DA_HAPTICA:
                com_haptica.add(alvo)
                if ao_achar is not None:
                    ao_achar(alvo, fluxo.indice)
                reabrir_os_motores(fluxo, chamar)
    return frozenset(nossos), frozenset(com_outro), frozenset(com_haptica)


def escrever_o_bloco(
    fd: int,
    dados: bytes,
    fim: threading.Event,
    relogio: Callable[[], float],
    *,
    continuar_no_cheio: bool,
) -> str:
    vista = memoryview(dados)
    espera = select.poll()
    espera.register(fd, select.POLLOUT)
    parado_desde: float | None = None

    def falhou() -> str:
        return "parado" if fim.is_set() else "parou_de_ler"

    while vista and not fim.is_set():
        try:
            prontos = espera.poll(100)
        except (OSError, ValueError):
            return falhou()
        if any(ev & (select.POLLERR | select.POLLHUP | select.POLLNVAL) for _, ev in prontos):
            return falhou()
        if not prontos:
            agora = relogio()
            parado_desde = agora if parado_desde is None else parado_desde
            if agora - parado_desde >= PRAZO_DA_ESCRITA_S:
                return falhou()
            continue
        parado_desde = None
        try:
            escritos = os.write(fd, vista)
        except BlockingIOError:
            if continuar_no_cheio:
                continue
            escritos = 0
        except OSError:
            return falhou()
        vista = vista[escritos:]
    return "" if not vista else falhou()


class RecuoDoTocador:
    def __init__(self, relogio: Callable[[], float]) -> None:
        self._relogio = relogio
        self.ate = float("-inf")
        self.motivo = ""
        self._seguidas = 0

    @property
    def vale(self) -> bool:
        return self._relogio() < self.ate

    def recusar(self, motivo: str, *, fixo: bool = False) -> float:
        agora = self._relogio()
        if fixo:
            espera = RECUSA_DO_TOCADOR_S
        else:
            espera = min(RECUO_INICIAL_DO_TOCADOR_S * 2 ** self._seguidas, RECUSA_DO_TOCADOR_S)
        if self.ate - agora >= espera:
            return self.ate - agora
        if not fixo:
            self._seguidas += 1
        self.ate = agora + espera
        self.motivo = str(motivo)
        return espera

    def zerar(self) -> None:
        self._seguidas = 0


def motivo_da_saida(
    motivo: str, *, parado: bool, renovado: bool, vivo_s: float | None, recuo: RecuoDoTocador
) -> str:
    if parado:
        return "parado"
    if renovado and motivo not in SAIDAS_SEM_RECUSA:
        motivo = "no_renovado"
    if motivo in SAIDAS_QUE_ZERAM_O_RECUO or (
        vivo_s is not None and vivo_s >= VIVO_QUE_ZERA_O_RECUO_S
    ):
        recuo.zerar()
    return motivo


class CaminhoAteAVia:
    def __init__(self) -> None:
        self._trava = threading.Lock()
        self._cano = 0
        self._escritos = 0
        self._blocos: deque[tuple[int, float, float]] = deque()

    def abrir(self, fd: int) -> None:
        with self._trava:
            self._cano = fcntl.fcntl(fd, fcntl.F_GETPIPE_SZ) // _BYTES_POR_QUADRO
            self._escritos = 0
            self._blocos.clear()

    @property
    def cano(self) -> int:
        return self._cano * _BYTES_POR_QUADRO

    def cresceu(self, fd: int) -> None:
        with self._trava:
            self._cano = fcntl.fcntl(fd, fcntl.F_GETPIPE_SZ) // _BYTES_POR_QUADRO

    def fechar(self) -> None:
        with self._trava:
            self._blocos.clear()

    def entra(self, quadros: int, fator: float) -> None:
        with self._trava:
            self._blocos.append((self._escritos + quadros, fator, 0.0))

    def entrou(self, espera_s: float) -> None:
        with self._trava:
            if not self._blocos:
                return
            self._escritos, fator, _espera = self._blocos[-1]
            self._blocos[-1] = (self._escritos, fator, espera_s * _TAXA)
            saiu = self._escritos - self._tamanho()
            while self._blocos[0][0] <= saiu:
                self._blocos.popleft()

    def _tamanho(self) -> float:
        return self._cano + LEITURAS_ATE_A_VIA * max(espera for *_bloco, espera in self._blocos)

    def fator(self) -> float:
        with self._trava:
            return min((fator for _fim, fator, _espera in self._blocos), default=math.inf)


class TocadorDoRumble:
    def __init__(
        self,
        marca: str,
        *,
        ao_mudar: Callable[[], object] | None = None,
        argv_de: Callable[[str, str], list[str]] | None = None,
        lancar: Callable[..., Any] | None = None,
        conferir: Callable[[str], str | None] | None = None,
        folga_s: float = FOLGA_DO_TOCADOR_S,
        relogio: Callable[[], float] = time.monotonic,
        ganho_da_via: Callable[[str], float] | None = None,
        ganho_nosso: Callable[[str], float] | None = None,
        ganho_no_fluxo: Callable[[], float | None] | None = None,
        versao: Callable[[], int] = versao_do_ganho,
    ) -> None:
        self.marca = str(marca)
        self.rotulo = rotulo_do_tocador(self.marca)
        self._ao_mudar = ao_mudar
        self._argv_de = argv_de or argv_do_tocador
        self._lancar: Callable[..., Any] = lancar or lancar_filho
        self._conferir = conferir or conferir_o_destino_do_tocador
        self._folga_s = float(folga_s)
        self._relogio = relogio
        self._trava = threading.Lock()
        self._nivel: tuple[int, int] = (0, 0)
        self._sink = ""
        self._dono = ""
        self._proc: Any = None
        self._vivo = False
        self._vivo_desde: float | None = None
        self._recuo = RecuoDoTocador(relogio)
        self._renasce_ate = float("-inf")
        self._acordar = threading.Event()
        self._fim = threading.Event()
        self._fio: threading.Thread | None = None
        self._memoria: dict[tuple[int, int, int, str | None], bytes] = {}
        self._linha = classe_do_rumble.LinhaDoTempo()
        self._vestido: tuple[str | None, str | None] = (None, None)
        self._onda: str | None = None
        self._toque: tuple[array[float], tuple[int, ...]] | None = None
        self._toque_pos = 0
        self._toque_longo = False
        self._toque_em_laco = False
        self._corpos: dict[tuple[str, str], array[float]] = {}
        self._lados: tuple[int, int] = (0, 0)
        self._lados_antes: tuple[int, int] = (0, 0)
        self._lados_valem_ate = 0.0
        self._pedidos: list[tuple[float, tuple[int, int], tuple[int, int]]] = []
        self._partida_reposta = False
        self._limitador = LimitadorSuave()
        self._ganho_da_via = ganho_da_via or ganho_do_perfil
        self._ganho_nosso = ganho_nosso or (
            ganho_nosso_do_perfil if ganho_da_via is None else self._ganho_da_via
        )
        self._ganho_no_fluxo = ganho_no_fluxo
        self._versao = versao
        self._caminho = CaminhoAteAVia()
        self._ciclo = CicloDoServidor(_TAXA * _BYTES_POR_QUADRO)
        self._falhou_em = float("-inf")
        self._escreve_desde = math.inf
        self._fator_do_bloco = 1.0
        self._a_via_espera: float | None = None
        self._ganho_lido: tuple[float, str, float, int] = (-LEITURA_DO_GANHO_S, "", 1.0, -1)
        self._desconto_lido: tuple[float, str, float, int] = (-LEITURA_DO_GANHO_S, "", 1.0, -1)


    @property
    def nivel(self) -> tuple[int, int]:
        return self._nivel

    @property
    def dono(self) -> str:
        return self._dono

    @property
    def sink(self) -> str:
        return self._sink

    @property
    def vivo(self) -> bool:
        proc = self._proc
        return bool(self._vivo and proc is not None and proc.poll() is None)

    @property
    def recusado(self) -> bool:
        return self._recuo.vale

    @property
    def motivo_da_recusa(self) -> str:
        return self._recuo.motivo if self._recuo.vale else ""

    def o_no_vai_renascer(self) -> None:
        self._renasce_ate = self._relogio() + PRAZO_DO_NO_RENOVADO_S
        self._acordar.set()


    def levar(
        self,
        fraco: int,
        forte: int,
        *,
        sink: str,
        dono: str,
        estilo: str | None = None,
        forma: str | None = None,
        onda: str | None = None,
    ) -> None:
        par = (max(0, min(255, int(fraco))), max(0, min(255, int(forte))))
        with self._trava:
            if str(dono or "") != self._dono:
                self._linha = classe_do_rumble.LinhaDoTempo()
            self._linha.anotar(self._relogio(), par[0], par[1], onda)
            self._vestido, self._onda = (estilo, forma), onda
            self._nivel = par
            self._sink = str(sink or "")
            self._dono = str(dono or "")
            self._carimbar_o_pedido()
            if any(par) and not self._fim.is_set() and (
                self._fio is None or not self._fio.is_alive()
            ):
                self._fio = threading.Thread(
                    target=self._correr, name=f"hefesto-{self.rotulo}", daemon=True
                )
                self._fio.start()
        self._acordar.set()

    def calar(self) -> None:
        with self._trava:
            self._nivel = (0, 0)
            self._linha.anotar(self._relogio(), 0, 0)
            self._carimbar_o_pedido()
        self._acordar.set()

    def tocar_o_toque(
        self,
        energia: float,
        lado: str,
        duracao_ms: int,
        *,
        sink: str,
        dono: str,
        forma: str = formas.TOQUE,
    ) -> None:
        with self._trava:
            if self._toque is not None and self._toque_longo:
                return
        amostras = forma_do_toque(energia, duracao_ms, forma)
        canais = CANAIS_DO_LADO.get(lado, CANAIS_DO_LADO["centro"])
        with self._trava:
            if self._toque is not None and self._toque_longo:
                return
            self._toque = (amostras, canais)
            self._toque_pos = 0
            self._toque_longo = forma in formas.FORMAS_LONGAS
            self._sink = str(sink or "")
            self._dono = str(dono or self._dono)
            self._garantir_o_fio()
        self._acordar.set()

    def tocar_em_laco(
        self, amostras: array[float], lado: str, *, sink: str, dono: str, forma: str
    ) -> None:
        if not len(amostras):
            return
        canais = CANAIS_DO_LADO.get(lado, CANAIS_DO_LADO["centro"])
        with self._trava:
            self._toque = (amostras, canais)
            self._toque_pos = 0
            self._toque_longo = True
            self._toque_em_laco = True
            self._sink = str(sink or "")
            self._dono = str(dono or self._dono)
            self._garantir_o_fio()
        self._acordar.set()

    def soltar_o_laco(self) -> None:
        with self._trava:
            if self._toque_em_laco:
                self._toque = None
                self._toque_longo = False
                self._toque_em_laco = False
        self._acordar.set()

    @property
    def tocando_em_laco(self) -> bool:
        return self._toque_em_laco

    def levar_o_corpo(
        self, amostras: array[float], lado: str, *, sink: str, dono: str, fonte: str = ""
    ) -> None:
        if not len(amostras):
            return
        chave = (str(fonte), lado if lado in CANAIS_DO_LADO else "centro")
        with self._trava:
            teto = QUADROS_DO_CORPO_NA_FILA if chave in self._corpos else ALVO_DO_CORPO_NA_FILA
            fila = self._corpos.setdefault(chave, array("f"))
            fila.extend(amostras)
            sobra = len(fila) - teto
            if sobra > 0:
                del fila[:sobra]
            self._sink = str(sink or "")
            self._dono = str(dono or self._dono)
            self._garantir_o_fio()
        self._acordar.set()

    def levar_os_lados(self, esquerdo: int, direito: int, *, sink: str, dono: str) -> None:
        par = (max(0, min(255, int(esquerdo))), max(0, min(255, int(direito))))
        with self._trava:
            self._lados = par
            self._lados_valem_ate = self._relogio() + VALIDADE_DOS_LADOS_S
            self._carimbar_o_pedido()
            if any(par):
                self._sink = str(sink or "")
                self._dono = str(dono or self._dono)
                self._garantir_o_fio()
        self._acordar.set()

    def _carimbar_o_pedido(self) -> None:
        if self._vivo or self._partida_reposta:
            return
        agora = self._relogio()
        lados = self._lados if agora < self._lados_valem_ate else (0, 0)
        if not self._pedidos and not (any(self._nivel) or any(lados)):
            return
        if self._pedidos and self._pedidos[-1][1:] == (self._nivel, lados):
            return
        corte = agora - REPOSICAO_MAXIMA_S
        self._pedidos = [p for p in self._pedidos if p[0] >= corte]
        self._pedidos.append((agora, self._nivel, lados))

    def _garantir_o_fio(self) -> None:
        if not self._fim.is_set() and (self._fio is None or not self._fio.is_alive()):
            self._fio = threading.Thread(
                target=self._correr, name=f"hefesto-{self.rotulo}", daemon=True
            )
            self._fio.start()

    @property
    def tocando_o_toque(self) -> bool:
        return self._toque is not None

    @property
    def tocando_o_corpo(self) -> bool:
        return any(self._corpos.values())

    @property
    def lados(self) -> tuple[int, int]:
        return self._lados if self._relogio() < self._lados_valem_ate else (0, 0)

    def proximo_bloco(
        self, nivel: tuple[int, int], antes: tuple[int, int], fase: int
    ) -> bytes:
        with self._trava:
            toque, inicio = self._toque, self._toque_pos
            if toque is not None:
                self._toque_pos = inicio + QUADROS_POR_BLOCO
                if self._toque_pos >= len(toque[0]):
                    if self._toque_em_laco:
                        self._toque_pos = 0
                    else:
                        self._toque = None
                        self._toque_longo = False
            corpos = []
            for (fonte, lado), fila in list(self._corpos.items()):
                corpos.append((fila[:QUADROS_POR_BLOCO], CANAIS_DO_LADO[lado]))
                del fila[:QUADROS_POR_BLOCO]
                if not fila:
                    del self._corpos[(fonte, lado)]
            lados, lados_antes = self.lados, self._lados_antes
            self._lados_antes = lados
        bloco = self._bloco(nivel, antes, fase)
        desconto = self.desconto_do_nosso()
        soma = bloco if desconto == 1.0 else _BLOCO_MUDO
        if any(lados) or any(lados_antes):
            soma = somar_os_lados(soma, lados, lados_antes, fase)
        if corpos:
            soma = somar_os_corpos(soma, corpos)
        if toque is not None:
            soma = misturar_o_toque(soma, toque[0], inicio, toque[1])
        if desconto != 1.0:
            soma = bloco if soma is _BLOCO_MUDO else juntar_o_nosso(bloco, soma, desconto)
        return self._fechar_o_bloco(soma)

    def _fechar_o_bloco(self, bloco: bytes) -> bytes:
        bloco = self._limitar(bloco)
        self._anotar_o_que_vai_ao_no(bloco)
        return bloco

    def bloco_da_reposicao(
        self,
        nivel: tuple[int, int],
        lados: tuple[int, int],
        antes: tuple[int, int],
        lados_antes: tuple[int, int],
        fase: int,
    ) -> bytes:
        bloco = self._bloco(nivel, antes, fase)
        if any(lados) or any(lados_antes):
            desconto = self.desconto_do_nosso()
            if desconto == 1.0:
                bloco = somar_os_lados(bloco, lados, lados_antes, fase)
            else:
                nosso = somar_os_lados(_BLOCO_MUDO, lados, lados_antes, fase)
                bloco = juntar_o_nosso(bloco, nosso, desconto)
        return self._fechar_o_bloco(bloco)

    def _repor_o_que_foi_pedido(
        self, fd: int, fase: int, antes: tuple[int, int]
    ) -> tuple[str, int, tuple[int, int]]:
        teto = round(REPOSICAO_MAXIMA_S * _TAXA / QUADROS_POR_BLOCO)
        origem: float | None = None
        feitos = 0
        while True:
            with self._trava:
                corte = self._relogio() - REPOSICAO_MAXIMA_S
                pedidos = [p for p in self._pedidos[:-1] if p[0] >= corte] + self._pedidos[-1:]
                if len(pedidos) < 2 or feitos >= teto:
                    self._pedidos = []
                    self._partida_reposta = True
                    return "", fase, antes
                self._pedidos = pedidos[-1:]
                lados_antes = self._lados_antes
            if origem is None:
                origem = pedidos[0][0]
            for (_inicio, nivel, lados), (fim, _n, _l) in itertools.pairwise(pedidos):
                alvo = min(teto, round((fim - origem) * _TAXA / QUADROS_POR_BLOCO))
                while feitos < alvo:
                    bloco = self.bloco_da_reposicao(nivel, lados, antes, lados_antes, fase)
                    saida = self._escrever(fd, bloco)
                    if saida:
                        return saida, fase, antes
                    feitos += 1
                    antes, lados_antes = nivel, lados
                    fase = (fase + QUADROS_POR_BLOCO) % QUADROS_DO_CICLO
            with self._trava:
                self._lados_antes = lados_antes

    def _anotar_o_que_vai_ao_no(self, bloco: bytes) -> None:
        try:
            quadros = np.frombuffer(bloco, dtype=_FLOAT32_LE).reshape(-1, CANAIS_DA_HAPTICA)
            esquerdo = float(np.mean(np.square(quadros[:, 2], dtype=np.float64)))
            direito = float(np.mean(np.square(quadros[:, 3], dtype=np.float64)))
            envelope_da_haptica.anotar_o_proprio(self._dono, esquerdo, direito, self._relogio())
        except Exception as exc:
            logger.debug("haptica_fina_sem_anotar_o_proprio", controle=self.marca, err=str(exc))

    def _limitar(self, bloco: bytes) -> bytes:
        quadros = np.frombuffer(bloco, dtype=_FLOAT32_LE).reshape(-1, CANAIS_DA_HAPTICA)
        em_64 = quadros.astype(np.float64)
        saida = self._limitador.passar(em_64, self.tetos_da_mistura())
        if saida is em_64:
            return bloco
        return saida.astype(_FLOAT32_LE).tobytes()

    def tetos_da_mistura(self) -> np.ndarray:
        agora, dono, fator, vista = self._ganho_lido
        versao = self._versao_de_agora()
        if self._dono != dono or vista != versao or self._relogio() - agora >= LEITURA_DO_GANHO_S:
            try:
                fator = float(self._ganho_da_via(self._dono))
            except Exception:
                fator = fator if dono == self._dono else 1.0
            if not math.isfinite(fator) or fator < 1.0:
                fator = 1.0
            self._ganho_lido = (self._relogio(), self._dono, fator, versao)
        fator = max(fator, self._o_que_a_via_aplica())
        self._fator_do_bloco = fator
        return np.array(
            [TETO_DA_MISTURA, TETO_DA_MISTURA, TETO_DA_MISTURA / fator, TETO_DA_MISTURA / fator]
        )

    def _versao_de_agora(self) -> int:
        try:
            return int(self._versao())
        except Exception:
            return -1

    def _o_que_a_via_aplica(self) -> float:
        if self._ganho_no_fluxo is None:
            return 0.0
        try:
            no_fluxo = self._ganho_no_fluxo()
        except Exception:
            return 0.0
        if no_fluxo is None or not math.isfinite(no_fluxo):
            return 0.0
        return float(no_fluxo)

    def ate_onde_a_via_sobe(self, pedido: float) -> float:
        self._a_via_espera = pedido
        aguenta = self._caminho.fator()
        if aguenta >= pedido:
            self._a_via_espera = None
        return aguenta

    def _dizer_que_a_via_sobe(self) -> None:
        espera = self._a_via_espera
        if espera is not None and self._caminho.fator() >= espera:
            self._a_via_espera = None
            self._avisar()

    def desconto_do_nosso(self) -> float:
        agora, dono, desconto, vista = self._desconto_lido
        versao = self._versao_de_agora()
        if self._dono == dono and vista == versao and self._relogio() - agora < LEITURA_DO_GANHO_S:
            return desconto
        try:
            via = float(self._ganho_da_via(self._dono))
            nosso = float(self._ganho_nosso(self._dono))
            desconto = nosso / via if via > 0.0 else 1.0
        except Exception:
            desconto = 1.0
        if not math.isfinite(desconto) or desconto <= 0.0 or desconto >= 1.0:
            desconto = 1.0
        self._desconto_lido = (self._relogio(), self._dono, desconto, versao)
        return desconto

    def parar(self) -> None:
        self._fim.set()
        self._acordar.set()
        self._matar(self._proc)
        fio = self._fio
        if fio is not None and fio is not threading.current_thread():
            fio.join(timeout=2.0)

    def _avisar(self) -> None:
        aviso = self._ao_mudar
        if aviso is None:
            return
        try:
            aviso()
        except Exception as exc:
            logger.debug("haptica_fina_aviso_falhou", controle=self.marca, err=str(exc))

    def _recusar(self, motivo: str, *, fixo: bool = False) -> None:
        with self._trava:
            espera = self._recuo.recusar(motivo, fixo=fixo)
            self._corpos.clear()
        logger.info(
            "haptica_fina_recusada", controle=self.marca, motivo=motivo, espera_s=espera)

    def _correr(self) -> None:
        while not self._fim.is_set():
            self._acordar.wait(timeout=1.0)
            self._acordar.clear()
            if self._fim.is_set():
                return
            with self._trava:
                nivel, sink, toque = self._nivel, self._sink, self._toque
                corpo = any(self._corpos.values()) or any(self.lados)
            if (not any(nivel) and toque is None and not corpo) or not sink or self.recusado:
                continue
            self._tocar(sink)

    def _tocar(self, sink: str) -> None:
        argv = self._argv_de(sink, self.rotulo)
        if not argv:
            self._recusar("sem_tocador", fixo=True)
            return
        try:
            proc = self._lancar(
                argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            logger.debug("haptica_fina_nao_subiu", controle=self.marca, err=str(exc))
            self._recusar("nao_subiu")
            return
        self._proc = proc
        motivo = "silencio"
        try:
            fd = proc.stdin.fileno()
            with contextlib.suppress(OSError):
                fcntl.fcntl(fd, getattr(fcntl, "F_SETPIPE_SZ", 1031), CANO_DO_TOCADOR)
            os.set_blocking(fd, False)
            self._caminho.abrir(fd)
            self._ciclo = CicloDoServidor(_TAXA * _BYTES_POR_QUADRO)
            motivo = self._escrever_enquanto_toca(proc, fd, sink, os.path.basename(argv[0]))
        except Exception as exc:
            logger.debug("haptica_fina_falhou", controle=self.marca, err=str(exc))
            motivo = "falhou"
        finally:
            estava_vivo = self._vivo
            desde, self._vivo_desde = self._vivo_desde, None
            self._vivo = False
            with self._trava:
                self._pedidos, self._partida_reposta = [], False
            self._matar(proc)
            self._proc = None
            self._caminho.fechar()
            motivo = motivo_da_saida(
                motivo, parado=self._fim.is_set(),
                renovado=self._relogio() < self._renasce_ate,
                vivo_s=None if desde is None else self._relogio() - desde, recuo=self._recuo)
            if motivo not in SAIDAS_SEM_RECUSA:
                self._recusar(motivo)
            logger.info("haptica_fina_saiu", controle=self.marca, motivo=motivo)
            if estava_vivo:
                self._avisar()

    def _escrever_enquanto_toca(self, proc: Any, fd: int, sink: str, binario: str) -> str:
        fase = 0
        antes = (0, 0)
        silencio_desde: float | None = None
        fim_da_reposicao, fase, antes = self._repor_o_que_foi_pedido(fd, fase, antes)
        if fim_da_reposicao:
            return fim_da_reposicao
        while not self._fim.is_set():
            with self._trava:
                nivel, sink_agora = self._nivel, self._sink
            if sink_agora != sink:
                return "trocou_de_endpoint"
            if proc.poll() is not None:
                return "morreu"
            agora = self._relogio()
            if any(nivel) or self._toque is not None or self.tocando_o_corpo or any(self.lados):
                silencio_desde = None
            elif silencio_desde is None:
                silencio_desde = agora
            elif agora - silencio_desde >= self._folga_s:
                return "silencio"
            fim = self._escrever(fd, self.proximo_bloco(nivel, antes, fase))
            if fim:
                return fim
            if not self._vivo:
                self._vivo = True
                self._vivo_desde = self._relogio()
                logger.info("haptica_fina_de_pe", controle=self.marca, tocador=binario)
                threading.Thread(
                    target=self._conferir_o_destino, args=(proc, sink), daemon=True,
                    name=f"hefesto-{self.rotulo}-conferencia",
                ).start()
                self._avisar()
            antes = nivel
            fase = (fase + QUADROS_POR_BLOCO) % QUADROS_DO_CICLO
        return "parado"

    def timbre_de_agora(self, nivel: tuple[int, int] | None = None) -> str | None:
        with self._trava:
            par = self._nivel if nivel is None else nivel
            classe = self._linha.classe(self._relogio(), par[0], par[1], self._onda)
            estilo, forma = self._vestido
            onda = self._onda
        return formas.timbre_do_rumble(estilo, forma, classe, onda)

    def _bloco(self, nivel: tuple[int, int], antes: tuple[int, int], fase: int) -> bytes:
        timbre = self.timbre_de_agora(nivel)
        if nivel != antes:
            self._memoria = {}
            return bloco_com_timbre(nivel[0], nivel[1], timbre, fase=fase, antes=antes)
        chave = (nivel[0], nivel[1], fase, timbre)
        bloco = self._memoria.get(chave)
        if bloco is None:
            bloco = bloco_com_timbre(nivel[0], nivel[1], timbre, fase=fase)
            self._memoria[chave] = bloco
        return bloco

    def _escrever(self, fd: int, dados: bytes) -> str:
        self._caminho.entra(len(dados) // _BYTES_POR_QUADRO, self._fator_do_bloco)
        comecou = self._relogio()
        self._escreve_desde = comecou
        falha = escrever_o_bloco(fd, dados, self._fim, self._relogio, continuar_no_cheio=True)
        self._escreve_desde = math.inf
        if not falha:
            self._caminho.entrou(self._relogio() - comecou)
            self._dizer_que_a_via_sobe()
            self._dar_folga_ao_cano(fd, comecou)
        return falha

    @property
    def o_som_falhou_em(self) -> float:
        agora = self._relogio()
        presa = agora - self._escreve_desde > self._ciclo.perde_em_s
        return agora if presa else self._falhou_em

    def _dar_folga_ao_cano(self, fd: int, comecou: float) -> None:
        agora = self._relogio()
        cano = self._ciclo.cano_que_falta(agora, agora - comecou, self._caminho.cano)
        if not cano:
            return
        with contextlib.suppress(OSError):
            fcntl.fcntl(fd, getattr(fcntl, "F_SETPIPE_SZ", 1031), cano)
            self._caminho.cresceu(fd)
            self._falhou_em = agora
            logger.info("haptica_fina_cano_cresceu", controle=self.marca, cano=self._caminho.cano)

    def _conferir_o_destino(self, proc: Any, sink: str) -> None:
        for espera in ESPERAS_DA_CONFERENCIA_S:
            if self._fim.wait(espera) or proc.poll() is not None:
                return
            try:
                destino = self._conferir(self.rotulo)
            except Exception as exc:
                logger.debug("haptica_fina_conferencia_falhou", controle=self.marca, err=str(exc))
                destino = None
            if destino is None:
                continue
            if destino == sink:
                return
            logger.warning("haptica_fina_ligada_a_outro_no", controle=self.marca)
            self._recusar("ligada_a_outro_no", fixo=True)
            self._matar(proc)
            return
        logger.debug("haptica_fina_nao_conferida", controle=self.marca)

    @staticmethod
    def _matar(proc: Any) -> None:
        if proc is None:
            return
        with contextlib.suppress(Exception):
            proc.stdin.close()
        with contextlib.suppress(Exception):
            proc.kill()
        with contextlib.suppress(Exception):
            proc.wait(timeout=2)


__all__ = [
    "AGULHAS",
    "CANAIS_DO_LADO",
    "CHAVE_DA_VEZ",
    "FOLGA_DO_TOCADOR_S",
    "FREQUENCIA_DO_FORTE_HZ",
    "FREQUENCIA_DO_FRACO_HZ",
    "MARCA_DO_ENSAIO",
    "MARCA_DO_TOCADOR",
    "MOLDE_DO_NOME",
    "MOLDE_DO_NOME_SEM_PORTA",
    "NOME_DA_HAPTICA_DO_CONTROLE",
    "PID_DUALSENSE",
    "PRIORIDADE_DO_RELOGIO",
    "QUADROS_POR_BLOCO",
    "RECUSA_DO_TOCADOR_S",
    "REPOSICAO_MAXIMA_S",
    "SEM_PORTA",
    "VID_SONY",
    "Ancora",
    "EndpointDeHaptica",
    "LimitadorSuave",
    "RecuoDoTocador",
    "TocadorDoRumble",
    "a_porta_e_dele",
    "ancora_da_interface",
    "ancora_do_cabo",
    "ancora_propria",
    "argv_do_tocador",
    "bloco_com_timbre",
    "bloco_da_haptica",
    "campo_da_vez",
    "canais_do_fluxo",
    "conferir_o_destino_do_tocador",
    "descricao_da_haptica",
    "e_sem_porta",
    "endpoints_de_pe",
    "escolher_a_ancora",
    "escrever_o_bloco",
    "fluxos_nos_endpoints",
    "forma_do_toque",
    "ganho_do_perfil",
    "hid_do_cabo",
    "interfaces_dele",
    "marca_do_aparelho",
    "misturar_o_toque",
    "motivo_da_saida",
    "na_ordem_dos_assentos",
    "nasceu_como_hoje",
    "nome_da_marca",
    "nome_do_endpoint",
    "nome_sem_porta",
    "propriedades_do_endpoint",
    "rotulo_do_tocador",
    "rotulo_no_ar",
    "somar_os_lados",
    "varrer_endpoints_orfaos",
]
