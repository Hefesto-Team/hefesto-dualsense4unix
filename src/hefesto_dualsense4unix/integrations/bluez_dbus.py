"""bluez_dbus.py — o D-Bus do BlueZ com UM dono."""

from __future__ import annotations

import atexit
import contextlib
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from hefesto_dualsense4unix.utils.lugar import lugar_de
from hefesto_dualsense4unix.utils.texto_do_sysfs import LidoForaDoLaco

SERVICO = "org.bluez"
ADAPTADOR = "org.bluez.Adapter1"
APARELHO = "org.bluez.Device1"
GERENTE_DE_AGENTES = "org.bluez.AgentManager1"
AGENTE = "org.bluez.Agent1"
PROPRIEDADES = "org.freedesktop.DBus.Properties"
OBJETOS = "org.freedesktop.DBus.ObjectManager"
BARRAMENTO_DBUS = "org.freedesktop.DBus"
RAIZ_DO_BLUEZ = "/org/bluez"
CAMINHO_DO_BARRAMENTO = "/org/freedesktop/DBus"
ACORDAR = "StartServiceByName"

FILTRO_DO_BLUEZ: tuple[str, ...] = (
    "--filter", f"--see={SERVICO}",
    *(f"--call={SERVICO}={regra}" for regra in (
        f"{OBJETOS}.GetManagedObjects",
        f"{PROPRIEDADES}.Get",
        f"{PROPRIEDADES}.GetAll",
        "org.freedesktop.DBus.Introspectable.Introspect",
        f"{ADAPTADOR}.SetDiscoveryFilter",
        f"{ADAPTADOR}.StartDiscovery",
        f"{ADAPTADOR}.StopDiscovery",
        f"{APARELHO}.Connect",
        f"{APARELHO}.Disconnect",
        "org.bluez.GattCharacteristic1.ReadValue",
        "org.bluez.GattCharacteristic1.WriteValue",
        "org.bluez.GattCharacteristic1.StartNotify",
        "org.bluez.GattCharacteristic1.StopNotify",
        "org.bluez.GattCharacteristic1.AcquireNotify",
        "org.bluez.GattCharacteristic1.AcquireWrite",
        "org.bluez.GattDescriptor1.ReadValue",
        "org.bluez.GattDescriptor1.WriteValue",
    )),
    f"--broadcast={SERVICO}=@{RAIZ_DO_BLUEZ}/*",
    f"--broadcast={SERVICO}={OBJETOS}.*@/",
)

FERRAMENTA = "busctl"

ERRO_REJEITADO = "org.bluez.Error.Rejected"
ERRO_CANCELADO = "org.bluez.Error.Canceled"
ERRO_JA_EXISTE = "org.bluez.Error.AlreadyExists"

_PAIR_SEM_RESPOSTA = frozenset({
    "",
    "org.freedesktop.DBus.Error.NoReply",
    "org.freedesktop.DBus.Error.Timeout",
    "org.freedesktop.DBus.Error.TimedOut",
})

RECUSA_DA_SUITE = "hefesto.RecusaDaSuite"
SEM_BARRAMENTO = "hefesto.SemBarramento"
SEM_AGENTE = "hefesto.SemAgente"
TRAVA_OCUPADA = "hefesto.TravaOcupada"

QUEM_PADRAO = "hefesto"

ESCREVEU_NO_BLUEZ = "escreveu no BlueZ"

_METODOS_DO_DIARIO = frozenset(
    {"Connect", "Disconnect", "Pair", "RemoveDevice", "StartDiscovery", "StopDiscovery", ACORDAR}
)

METODOS_SEM_TRAVA = frozenset({"StopDiscovery"})

AVISO_DESLIGOU = "desligou"
AVISO_SAIU_PAREADO = "saiu_pareado"
Ouvinte = Callable[[str, Mapping[str, Any]], None]

RAZAO_TIMEOUT = "org.bluez.Reason.Timeout"
RAZAO_DAQUI = "org.bluez.Reason.Local"
RAZAO_DO_CONTROLE = "org.bluez.Reason.Remote"
RAZAO_SUSPENSAO = "org.bluez.Reason.Suspend"

SAIDA_OUTRO_APARELHO = "foi_para_outro_aparelho"
SAIDA_CAIU = "caiu"
SAIDA_O_CONTROLE_ENCERROU = "o_controle_encerrou"
SAIDA_DAQUI = "desligado_daqui"
SAIDA_SEM_RAZAO = "sem_razao"

FRASE_OUTRO_APARELHO = "O controle foi para outro aparelho"

BOTOES_DA_VAGA = frozenset({"cross", "circle", "square", "triangle"})
SEGURADO_DA_VAGA_S = 2.0
JANELA_DA_VAGA_S = 3.0
TIQUE_LIDO_VALE_ATE_S = 1.0
MEXIA_ATE_CAIR_S = 30.0

ESPERA_DO_BUSCTL_S = 5.0
ESPERA_PARA_ACORDAR_S = 10.0

ESPERA_DO_CONNECT_S = 12.0

MOTIVO_DORMINDO = "dormindo"
MOTIVO_ADAPTADOR = "adaptador"
MOTIVO_CHAVE_VELHA = "chave_velha"
MOTIVO_JA_CONECTADO = "ja_conectado"
MOTIVO_NOUTRO_HOST = "noutro_host"

_TEXTOS_DE_JA_CONECTADO = ("alreadyconnected", "already connected", "already-connected")
_TEXTOS_DE_CHAVE_VELHA = ("authentication", "key-missing", "key missing")
_TEXTOS_DE_NOUTRO_HOST = ("connection-refused", "connection refused", "refused")
_TEXTOS_DE_DORMINDO = (
    "page-timeout", "page timeout", "host is down", "host-down", "create-socket", "timed out",
    "timeout", "noreply",
)

ESPERA_DO_PAIR_S = 45.0

ESPERA_DA_FOTO_S = 3.0

TENTAR_O_GIO_DE_NOVO_S = 60.0

REFOTOGRAFAR_S = 5.0

_CAMINHO_DE_ADAPTADOR = re.compile(r"^/org/bluez/(hci[0-9]+)$")
_CAMINHO_DE_APARELHO = re.compile(
    r"^(/org/bluez/hci[0-9]+)/dev_([0-9A-Fa-f]{2}(?:_[0-9A-Fa-f]{2}){5})$"
)
_MINIMO_POR_PERGUNTA = 0.02


RADIO_DE_VERDADE_NA_SUITE = "HEFESTO_RADIO_DE_VERDADE"


def a_suite_esta_rodando() -> bool:
    """A suíte está no ar? Então nada daqui escreve no BlueZ da máquina, nem o lê.

    Guarda a BORDA: toda escrita passa por :meth:`LeitorDoBluez.chamar` ou
    :meth:`LeitorDoBluez.escrever_propriedade`, e as duas perguntam aqui. A porta de fuga
    ``HEFESTO_RADIO_DE_VERDADE=1`` é do teste que a pede: só o fio principal, o do próprio
    teste, a vê aberta; o fio que outro teste deixou vivo segue recusado.
    """
    na_suite = bool(os.environ.get("PYTEST_CURRENT_TEST")) or "pytest" in sys.modules
    if os.environ.get(RADIO_DE_VERDADE_NA_SUITE) == "1" and (
        not na_suite or threading.current_thread() is threading.main_thread()
    ):
        return False
    return na_suite


def _registrar(evento: str, *, nivel: str = "info", **campos: Any) -> None:
    """Uma linha no log do processo. Nunca levanta."""
    try:
        from hefesto_dualsense4unix.utils.logging_config import get_logger

        getattr(get_logger(__name__), nivel)(evento, **campos)
    except Exception:
        return


def _mac(valor: object) -> str | None:
    """Endereço limpo, minúsculo e com dois-pontos — ou ``None``."""
    from hefesto_dualsense4unix.integrations.conexao_zumbi import mac_limpo

    return mac_limpo(valor if isinstance(valor, str) else None)


def endereco_do_aparelho(caminho: str) -> str | None:
    """O endereço de um aparelho pelo caminho: ``…/dev_AA_BB_…`` → ``aa:bb:…``."""
    forma = _CAMINHO_DE_APARELHO.match(caminho)
    return _mac(forma.group(2).replace("_", ":")) if forma else None


def hci_do_adaptador(caminho: str) -> str | None:
    """O ``hciN`` de um caminho de ADAPTADOR (``…/hci0`` → ``hci0``); ``None`` se não for um."""
    achado = _CAMINHO_DE_ADAPTADOR.fullmatch(caminho)
    return achado.group(1) if achado else None


def hci_do_aparelho(caminho: str) -> str | None:
    """O ``hciN`` de um caminho de APARELHO (``…/hci0/dev_…`` → ``hci0``); ``None`` se não é."""
    forma = _CAMINHO_DE_APARELHO.fullmatch(caminho)
    return hci_do_adaptador(forma.group(1)) if forma else None


def _hci_de(caminho: str) -> str:
    return hci_do_adaptador(caminho) or ""


@dataclass(frozen=True)
class Escrita:
    """O que aconteceu com UMA escrita no BlueZ. Imutável, nunca uma exceção."""

    feita: bool
    erro: str = ""
    mensagem: str = ""
    resposta: Any = None

    @property
    def nem_tentou(self) -> bool:
        """O dono recusou antes de falar com o BlueZ — não houve tentativa."""
        return self.erro in (RECUSA_DA_SUITE, SEM_BARRAMENTO, SEM_AGENTE, TRAVA_OCUPADA)


def motivo_do_connect(escrita: Escrita) -> str:
    """Por que o ``Connect`` não deu, pelo nome do erro e pelo texto do BlueZ. ``""`` se deu.

    ``org.bluez.Error.Failed`` é o nome de quase tudo: o texto é que separa o controle desligado
    (``br-connection-create-socket``, medido em 02/10/2026) da chave que não vale, e do controle
    acordado que recusa por estar ligado noutro host (``Connection refused``, medido em 04/12/2026).
    O resto é do adaptador: quem chama tenta o próximo candidato.
    """
    if escrita.feita:
        return ""
    texto = f"{escrita.erro} {escrita.mensagem}".casefold()
    for textos, motivo in (
        (_TEXTOS_DE_JA_CONECTADO, MOTIVO_JA_CONECTADO),
        (_TEXTOS_DE_CHAVE_VELHA, MOTIVO_CHAVE_VELHA),
        (_TEXTOS_DE_NOUTRO_HOST, MOTIVO_NOUTRO_HOST),
        (_TEXTOS_DE_DORMINDO, MOTIVO_DORMINDO),
    ):
        if any(sinal in texto for sinal in textos):
            return motivo
    return MOTIVO_ADAPTADOR


class RecusaNoBarramento(Exception):  # noqa: N818
    """Levantada por quem atende um objeto exportado: vira erro D-Bus na resposta."""

    def __init__(self, nome: str, mensagem: str = "") -> None:
        super().__init__(mensagem or nome)
        self.nome = nome
        self.mensagem = mensagem or nome


_POR_FIO = threading.local()


@contextlib.contextmanager
def _pela_borda() -> Iterator[None]:
    """Marca o fio como DENTRO da borda enquanto a escrita roda."""
    anterior = getattr(_POR_FIO, "na_borda", False)
    _POR_FIO.na_borda = True
    try:
        yield
    finally:
        _POR_FIO.na_borda = anterior


@contextlib.contextmanager
def na_trava(quem: str = QUEM_PADRAO, *, prazo_s: float | None = None) -> Iterator[float]:
    """Segura a trava comum do rádio enquanto o bloco roda. Entrega quanto esperou."""
    if getattr(_POR_FIO, "dentro", 0):
        _POR_FIO.dentro += 1
        try:
            yield 0.0
        finally:
            _POR_FIO.dentro -= 1
        return
    from hefesto_dualsense4unix.integrations import diario_do_radio

    prazo = diario_do_radio.PRAZO_DA_TRAVA_S if prazo_s is None else prazo_s
    with contextlib.ExitStack() as pilha:
        try:
            espera = pilha.enter_context(diario_do_radio.trava_do_radio(quem, prazo_s=prazo))
        except OSError as problema:
            _registrar("bluez_escrita_sem_trava", nivel="warning", motivo=str(problema)[:200])
            espera = 0.0
        _POR_FIO.dentro = 1
        try:
            yield espera
        finally:
            _POR_FIO.dentro = 0


def a_trava_esta_tomada() -> bool:
    """A trava comum do rádio está na mão de alguém AGORA — deste fio, de outro"""
    if getattr(_POR_FIO, "dentro", 0):
        return True
    from hefesto_dualsense4unix.integrations import diario_do_radio

    try:
        fd = os.open(diario_do_radio.caminho_da_trava(),
                     os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        return False
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    finally:
        os.close(fd)


def _o_desfecho(metodo: str, escrita: Escrita) -> dict[str, Any]:
    """A escrita no diário: o nome do erro, o texto do BlueZ e, no ``Connect``, o motivo."""
    desfecho: dict[str, Any] = {"feita": escrita.feita, "erro": escrita.erro or None}
    if escrita.mensagem:
        desfecho["mensagem"] = escrita.mensagem
    if metodo == "Connect" and not escrita.feita:
        desfecho["motivo"] = motivo_do_connect(escrita)
    return desfecho


def _no_diario(quem: str, metodo: str, caminho: str, escrita: Escrita) -> None:
    """A linha da borda no diário comum. Nunca levanta: a escrita já aconteceu."""
    if metodo not in _METODOS_DO_DIARIO:
        return
    try:
        from hefesto_dualsense4unix.integrations import diario_do_radio

        diario_do_radio.registrar(
            quem,
            ESCREVEU_NO_BLUEZ,
            metodo,
            depois=_o_desfecho(metodo, escrita),
            chamada=metodo,
            hci=_hci_de(caminho) or _hci_de(caminho.rsplit("/dev_", 1)[0]) or None,
            controle=endereco_do_aparelho(caminho),
        )
    except Exception:
        _registrar("bluez_diario_nao_gravou", nivel="warning")


_INTEIROS_DO_DBUS = frozenset("ynqiuxth")


def desembrulhar(bruto: str | None) -> Any | None:
    """O valor de uma resposta do ``busctl``: JSON na frente, texto atrás."""
    if bruto is None:
        return None
    texto = bruto.strip()
    if not texto:
        return None
    try:
        dado = json.loads(texto)
    except ValueError:
        pass
    else:
        if isinstance(dado, dict) and "data" in dado:
            return dado["data"]
        return dado
    tipo, _, resto = texto.partition(" ")
    resto = resto.strip()
    if tipo == "b":
        return resto == "true" if resto in ("true", "false") else None
    if tipo in ("s", "o", "g"):
        if len(resto) >= 2 and resto.startswith('"') and resto.endswith('"'):
            return resto[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        return resto
    if len(tipo) == 1 and tipo in _INTEIROS_DO_DBUS:
        try:
            return int(resto)
        except ValueError:
            return None
    return resto.strip('"') if resto else texto


def como_booleano(valor: object) -> bool | None:
    """``True``/``False`` para o que o BlueZ disse, ``None`` para "não sei"."""
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, int):
        return bool(valor) if valor in (0, 1) else None
    if isinstance(valor, str):
        texto = valor.strip().strip('"').lower()
        if texto in ("true", "yes", "1"):
            return True
        if texto in ("false", "no", "0"):
            return False
    return None


_LEITURAS_DO_BUSCTL = frozenset({"tree", "get-property", "introspect"})

_PATH_DO_SISTEMA = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

Executar = Callable[[Sequence[str]], "str | None"]


def _e_o_do_sistema(achado: str) -> bool:
    """Este ``busctl`` é o do sistema, e não um de mentira posto no ``PATH``?"""
    do_sistema = shutil.which(FERRAMENTA, path=_PATH_DO_SISTEMA)
    if do_sistema is None:
        return False
    return os.path.realpath(achado) == os.path.realpath(do_sistema)


def _o_bluez_tem_dono(espera: float, ambiente: Mapping[str, str]) -> bool:
    """``busctl status`` não ativa nada. É a pergunta que vem antes dos verbos do ``busctl`` que
    ignoram ``--auto-start=no``: a opção só vale em ``call`` e ``emit``."""
    try:
        saida = subprocess.run(
            [FERRAMENTA, "status", SERVICO],
            capture_output=True,
            timeout=max(_MINIMO_POR_PERGUNTA, espera),
            check=False,
            env=ambiente,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return saida.returncode == 0


def busctl(argumentos: Sequence[str], *, espera: float = ESPERA_DO_BUSCTL_S) -> str | None:
    """Roda um ``busctl`` de usuário no barramento de sistema. ``None`` = não deu, e sem o
    ``org.bluez`` de pé nada aqui o ativa."""
    verbo = argumentos[0] if argumentos else ""
    if verbo not in _LEITURAS_DO_BUSCTL and not getattr(_POR_FIO, "na_borda", False):
        _registrar("bluez_escrita_fora_da_borda", nivel="warning", verbo=verbo)
        return None
    achado = shutil.which(FERRAMENTA)
    if achado is None:
        return None
    if a_suite_esta_rodando() and (verbo not in _LEITURAS_DO_BUSCTL or _e_o_do_sistema(achado)):
        return None
    modo = ["--json=short"] if verbo == "get-property" else []
    ambiente = dict(os.environ)
    ambiente["LC_ALL"] = "C"
    prazo = time.monotonic() + max(_MINIMO_POR_PERGUNTA, espera)
    if verbo == "call":
        modo.append("--auto-start=no")
    elif SERVICO in argumentos[1:2] and not _o_bluez_tem_dono(espera, ambiente):
        return None
    try:
        saida = subprocess.run(
            [FERRAMENTA, *argumentos, *modo],
            capture_output=True,
            text=True,
            timeout=max(_MINIMO_POR_PERGUNTA, prazo - time.monotonic()),
            check=False,
            env=ambiente,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return saida.stdout if saida.returncode == 0 else None


def enderecos_pelo_kernel(leitor: Any = None) -> dict[str, str] | None:
    """``{hciN: endereço}`` direto do kernel, sem ``bluetoothd`` e sem texto."""
    if leitor is None and a_suite_esta_rodando():
        return None
    try:
        if leitor is None:
            from hefesto_dualsense4unix.integrations.ar_do_adaptador import LeitorDoKernel

            leitor = LeitorDoKernel()
        numeros = leitor.adaptadores()
        if numeros is None:
            return None
        achados: dict[str, str] = {}
        for numero in numeros:
            leitura = leitor.ler(numero)
            if leitura is None or leitura.endereco == "00:00:00:00:00:00":
                continue
            achados[f"hci{int(numero)}"] = leitura.endereco
        return achados
    except Exception:
        return None


def lugares_dos_adaptadores() -> dict[str, str]:
    """``{hciN: lugar}`` pelo sysfs, pelo dono do sysfs (``mesa_de_radio``)."""
    if a_suite_esta_rodando():
        return {}
    try:
        from hefesto_dualsense4unix.integrations.mesa_de_radio import adaptadores_bluetooth

        return {
            a.interface: lugar_de(a.controlador_pci, a.devpath)
            for a in adaptadores_bluetooth()
        }
    except Exception:
        return {}


@dataclass(frozen=True)
class MudancaDeLugar:
    """Um dongle que mudou desde a última vez que o dono olhou (D3)."""

    tipo: str
    lugar: str
    endereco: str
    lugar_antigo: str = ""
    endereco_antigo: str = ""

    @property
    def frase(self) -> str:
        """O fato, curto, para o diário — é de lá que a tela o lê."""
        if self.tipo == "trocado":
            return "O adaptador desta porta foi trocado."
        return "Este adaptador mudou de porta."


MUDOU_DE_LUGAR = "adaptador mudou de lugar"


def perceber_as_mudancas(
    antes: Mapping[str, str], agora: Mapping[str, str]
) -> tuple[MudancaDeLugar, ...]:
    """As mudanças entre duas leituras ``{lugar: endereço}``. Função pura."""
    onde_estava = {endereco: lugar for lugar, endereco in antes.items()}
    achadas: list[MudancaDeLugar] = []
    for lugar, endereco in sorted(agora.items()):
        if antes.get(lugar) == endereco:
            continue
        anterior = onde_estava.get(endereco)
        if anterior is not None and anterior != lugar:
            achadas.append(
                MudancaDeLugar("mudou_de_porta", lugar, endereco, lugar_antigo=anterior)
            )
        elif lugar in antes:
            achadas.append(
                MudancaDeLugar("trocado", lugar, endereco, endereco_antigo=antes[lugar])
            )
    return tuple(achadas)


def _memoria_dos_lugares() -> Path:
    from hefesto_dualsense4unix.utils.xdg_paths import state_dir

    return state_dir() / "lugares-dos-adaptadores.json"


def _guardar_e_comparar(
    arquivo: Path, agora: Mapping[str, str]
) -> tuple[MudancaDeLugar, ...]:
    """Lê a memória, compara e grava a de agora — sob ``flock``, porque o"""
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(arquivo, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        bruto = os.read(fd, 1 << 20).decode("utf-8", "replace")
        try:
            lido = json.loads(bruto) if bruto.strip() else {}
        except ValueError:
            lido = {}
        antes = (
            {str(k): str(v) for k, v in lido.items()} if isinstance(lido, dict) else {}
        )
        mudancas = perceber_as_mudancas(antes, agora)
        guardado = dict(antes)
        for mudanca in mudancas:
            if mudanca.lugar_antigo and guardado.get(mudanca.lugar_antigo) == mudanca.endereco:
                del guardado[mudanca.lugar_antigo]
        guardado.update(agora)
        texto = json.dumps(guardado, ensure_ascii=False, indent=1, sort_keys=True)
        os.lseek(fd, 0, os.SEEK_SET)
        os.ftruncate(fd, 0)
        os.write(fd, texto.encode("utf-8"))
        return mudancas
    finally:
        os.close(fd)


@dataclass(frozen=True)
class AdaptadorDoBluez:
    """Um adaptador. ``caminho`` e ``hci`` caducam entre boots: nunca guarde."""

    caminho: str
    hci: str
    endereco: str
    alias: str = ""
    nome: str = ""
    ligado: bool | None = None
    varrendo: bool | None = None
    lugar: str = ""


@dataclass(frozen=True)
class AparelhoDoBluez:
    """Um aparelho que o BlueZ conhece, num adaptador (``adaptador`` é o caminho)."""

    caminho: str
    adaptador: str
    endereco: str
    nome: str = ""
    conectado: bool | None = None
    pareado: bool | None = None
    vinculado: bool | None = None
    confiavel: bool | None = None
    rssi: int | None = None
    classe: int | None = None
    modalias: str = ""
    icone: str = ""
    aparencia: int | None = None
    uuids: tuple[str, ...] = ()


def _inteiro(valor: object) -> int | None:
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else None


_FORMA_DO_UUID = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def _uuids(valor: object) -> tuple[str, ...]:
    """Os ``UUIDs`` do aparelho, venha a lista do D-Bus ou o texto do ``busctl`` (``as 2 "…"``)."""
    if isinstance(valor, (list, tuple)):
        achados = [str(v) for v in valor if isinstance(v, str)]
    elif isinstance(valor, str):
        achados = _FORMA_DO_UUID.findall(valor)
    else:
        return ()
    return tuple(dict.fromkeys(u.lower() for u in achados if _FORMA_DO_UUID.fullmatch(u)))


class LeitorDoBluez:
    """O que todo leitor e escritor do BlueZ responde, pelo caminho que tiver."""

    toca_o_sistema: bool = False

    atende_o_proprio_pareamento: bool = False


    def pode_perguntar(self) -> bool:
        raise NotImplementedError

    def caminhos(self, *, espera: float | None = None) -> tuple[str, ...] | None:
        raise NotImplementedError

    def responde(self, *, espera: float | None = None) -> bool:
        """O ``org.bluez`` responde: a árvore traz a raiz dele ou um filho, nunca um ``in``."""
        caminhos = self.caminhos(espera=espera)
        if caminhos is None:
            return False
        return any(
            caminho == RAIZ_DO_BLUEZ or caminho.startswith(RAIZ_DO_BLUEZ + "/")
            for caminho in caminhos
        )

    def propriedade(
        self, caminho: str, interface: str, nome: str, *, espera: float | None = None
    ) -> Any | None:
        raise NotImplementedError

    def _chamar(
        self,
        caminho: str,
        interface: str,
        metodo: str,
        assinatura: str,
        argumentos: Sequence[Any],
        espera: float,
    ) -> Escrita:
        raise NotImplementedError

    def _escrever(
        self, caminho: str, interface: str, nome: str, assinatura: str, valor: Any, espera: float
    ) -> Escrita:
        raise NotImplementedError

    def _enderecos_do_kernel(self) -> Mapping[str, str] | None:
        return None

    def _lugares(self) -> Mapping[str, str]:
        return {}

    def dono_do_bluez(self) -> str:
        """O nome único do ``bluetoothd`` de agora; ``""`` quando não se sabe."""
        return ""


    def _recusa(self) -> Escrita | None:
        if self.toca_o_sistema and a_suite_esta_rodando():
            _registrar("bluez_escrita_recusada_pela_suite", nivel="warning")
            return Escrita(False, RECUSA_DA_SUITE, "a suíte está no ar e este é o BlueZ de verdade")
        return None

    def _na_borda(
        self, quem: str, metodo: str, caminho: str, fazer: Callable[[], Escrita]
    ) -> Escrita:
        """Guarda da suíte, trava e diário — nesta ordem, para toda escrita."""
        recusa = self._recusa()
        if recusa is not None:
            return recusa
        if metodo in METODOS_SEM_TRAVA:
            with _pela_borda():
                escrita = fazer()
        else:
            from hefesto_dualsense4unix.integrations.diario_do_radio import TravaOcupadaError

            try:
                with na_trava(quem), _pela_borda():
                    escrita = fazer()
            except TravaOcupadaError as ocupada:
                return Escrita(False, TRAVA_OCUPADA, str(ocupada))
        _no_diario(quem, metodo, caminho, escrita)
        return escrita

    def chamar(
        self,
        caminho: str,
        interface: str,
        metodo: str,
        assinatura: str = "",
        argumentos: Sequence[Any] = (),
        *,
        espera: float = ESPERA_DO_BUSCTL_S,
        quem: str = QUEM_PADRAO,
    ) -> Escrita:
        """Chama um método do BlueZ — pela borda."""
        return self._na_borda(
            quem,
            metodo,
            caminho,
            lambda: self._chamar(caminho, interface, metodo, assinatura, argumentos, espera),
        )

    def escrever_propriedade(
        self,
        caminho: str,
        interface: str,
        nome: str,
        assinatura: str,
        valor: Any,
        *,
        espera: float = ESPERA_DO_BUSCTL_S,
        quem: str = QUEM_PADRAO,
    ) -> Escrita:
        """Grava uma propriedade do BlueZ — pela mesma borda de :meth:`chamar`."""
        return self._na_borda(
            quem,
            nome,
            caminho,
            lambda: self._escrever(caminho, interface, nome, assinatura, valor, espera),
        )


    def acordar(
        self, *, espera: float = ESPERA_PARA_ACORDAR_S, quem: str = QUEM_PADRAO
    ) -> Escrita:
        """Sobe o ``org.bluez`` parado: a única mensagem nossa que ativa, e só o gesto de quem usa
        a pede. Toda pergunta sai sem ativar (:func:`busctl`, ``NO_AUTO_START``)."""
        return self._na_borda(quem, ACORDAR, RAIZ_DO_BLUEZ, lambda: self._pedir_a_ativacao(espera))

    def _pedir_a_ativacao(self, espera: float) -> Escrita:
        raise NotImplementedError

    def endereco_do_adaptador(
        self,
        caminho: str,
        *,
        espera: float | None = None,
        kernel: Mapping[str, str] | None = None,
    ) -> str | None:
        """O endereço deste adaptador: o do kernel quando dá, o do D-Bus quando não."""
        do_kernel = self._enderecos_do_kernel() if kernel is None else kernel
        hci = _hci_de(caminho)
        if do_kernel and hci in do_kernel:
            return do_kernel[hci]
        return _mac(self.propriedade(caminho, ADAPTADOR, "Address", espera=espera))

    def adaptadores(self) -> tuple[AdaptadorDoBluez, ...] | None:
        """Os adaptadores, em ordem de caminho. ``None`` = não deu para perguntar."""
        caminhos = self.caminhos()
        if caminhos is None:
            return None
        kernel = self._enderecos_do_kernel() or {}
        lugares = self._lugares()
        achados: list[AdaptadorDoBluez] = []
        for caminho in caminhos:
            hci = _hci_de(caminho)
            if not hci:
                continue
            endereco = self.endereco_do_adaptador(caminho, kernel=kernel)
            if endereco is None:
                continue
            achados.append(
                AdaptadorDoBluez(
                    caminho=caminho,
                    hci=hci,
                    endereco=endereco,
                    alias=str(self.propriedade(caminho, ADAPTADOR, "Alias") or ""),
                    nome=str(self.propriedade(caminho, ADAPTADOR, "Name") or ""),
                    ligado=como_booleano(self.propriedade(caminho, ADAPTADOR, "Powered")),
                    varrendo=como_booleano(self.propriedade(caminho, ADAPTADOR, "Discovering")),
                    lugar=lugares.get(hci, ""),
                )
            )
        return tuple(achados)

    def aparelhos(self, *, adaptador: str | None = None) -> tuple[AparelhoDoBluez, ...] | None:
        """Os aparelhos — de todos os adaptadores, ou só do CAMINHO ``adaptador``."""
        caminhos = self.caminhos()
        if caminhos is None:
            return None
        achados: list[AparelhoDoBluez] = []
        for caminho in caminhos:
            forma = _CAMINHO_DE_APARELHO.match(caminho)
            if forma is None or (adaptador is not None and forma.group(1) != adaptador):
                continue
            endereco = endereco_do_aparelho(caminho)
            if endereco is None:
                continue
            achados.append(
                AparelhoDoBluez(
                    caminho=caminho,
                    adaptador=forma.group(1),
                    endereco=endereco,
                    nome=str(self.propriedade(caminho, APARELHO, "Alias") or ""),
                    conectado=como_booleano(self.propriedade(caminho, APARELHO, "Connected")),
                    pareado=como_booleano(self.propriedade(caminho, APARELHO, "Paired")),
                    vinculado=como_booleano(self.propriedade(caminho, APARELHO, "Bonded")),
                    confiavel=como_booleano(self.propriedade(caminho, APARELHO, "Trusted")),
                    rssi=_inteiro(self.propriedade(caminho, APARELHO, "RSSI")),
                    classe=_inteiro(self.propriedade(caminho, APARELHO, "Class")),
                    modalias=str(self.propriedade(caminho, APARELHO, "Modalias") or ""),
                    icone=str(self.propriedade(caminho, APARELHO, "Icon") or ""),
                    aparencia=_inteiro(self.propriedade(caminho, APARELHO, "Appearance")),
                    uuids=_uuids(self.propriedade(caminho, APARELHO, "UUIDs")),
                )
            )
        return tuple(achados)

    def caminho_do_adaptador(self, endereco: str) -> str | None:
        """O ``/org/bluez/hciN`` de AGORA deste endereço. Resolvido, nunca guardado."""
        alvo = _mac(endereco)
        if alvo is None:
            return None
        kernel = self._enderecos_do_kernel() or {}
        for caminho in self.caminhos() or ():
            if _hci_de(caminho) and self.endereco_do_adaptador(caminho, kernel=kernel) == alvo:
                return caminho
        return None

    def caminhos_do_aparelho(self, endereco: str) -> tuple[str, ...] | None:
        """Todos os objetos deste aparelho — um por adaptador que o conhece."""
        alvo = _mac(endereco)
        caminhos = self.caminhos()
        if alvo is None or caminhos is None:
            return None
        return tuple(
            caminho for caminho in caminhos
            if _CAMINHO_DE_APARELHO.match(caminho) and endereco_do_aparelho(caminho) == alvo
        )

    def caminho_do_aparelho(self, endereco: str, *, adaptador: str | None = None) -> str | None:
        """O caminho deste aparelho — em QUALQUER adaptador, ou no de endereço ``adaptador``."""
        alvo = _mac(endereco)
        if alvo is None:
            return None
        caminhos = self.caminhos()
        if caminhos is None:
            return None
        pai = self.caminho_do_adaptador(adaptador) if adaptador is not None else None
        if adaptador is not None and pai is None:
            return None
        for caminho in caminhos:
            forma = _CAMINHO_DE_APARELHO.match(caminho)
            if forma is None or endereco_do_aparelho(caminho) != alvo:
                continue
            if pai is None or forma.group(1) == pai:
                return caminho
        return None


    def caminhos_para_conectar(
        self, endereco: str, *, primeiro: str = ""
    ) -> tuple[str, ...] | None:
        """Onde chamar este aparelho, na ordem de tentar: o único lugar que escolhe.

        Só onde o aparelho está ``Paired`` e ``Bonded``, em adaptador ligado, e o nó conectado,
        que é o elo a derrubar, mesmo sem vínculo. Ele vem primeiro, depois o adaptador
        ``primeiro``, em que o aparelho esteve no ar por último, e os outros pelo endereço do
        adaptador: o ``hciN`` inverte entre boots. Quem não responde a ``Paired`` fica: não é a
        recusa do BlueZ. ``None`` = não deu para perguntar.
        """
        nos = self.caminhos_do_aparelho(endereco)
        if nos is None:
            return None
        adaptadores = {a.caminho: a for a in self.adaptadores() or ()}
        frente = _mac(primeiro)

        def conectado(no: str) -> bool:
            return como_booleano(self.propriedade(no, APARELHO, "Connected")) is True

        def serve(no: str) -> bool:
            pai = adaptadores.get(no.rsplit("/", 1)[0])
            return conectado(no) or ((pai is None or pai.ligado is not False) and all(
                como_booleano(self.propriedade(no, APARELHO, nome)) is not False
                for nome in ("Paired", "Bonded")))

        def ordem(no: str) -> tuple[bool, bool, str, str]:
            pai = adaptadores.get(no.rsplit("/", 1)[0])
            onde = (_mac(pai.endereco) or "") if pai is not None else ""
            return (not conectado(no), not (frente and onde == frente), onde, no)

        return tuple(sorted(filter(serve, nos), key=ordem))

    def escrever_alias(
        self, caminho_do_adaptador: str, texto: str, *, quem: str = QUEM_PADRAO
    ) -> Escrita:
        """O ``Alias`` do adaptador. Sem privilégio: medido como usuário comum em 22/08."""
        return self.escrever_propriedade(
            caminho_do_adaptador, ADAPTADOR, "Alias", "s", texto, quem=quem
        )

    def conectar(
        self, caminho: str, *, espera: float = ESPERA_DO_CONNECT_S, quem: str = QUEM_PADRAO
    ) -> Escrita:
        """``Connect`` — chama o aparelho, e ele pode estar dormindo."""
        return self.chamar(caminho, APARELHO, "Connect", espera=espera, quem=quem)

    def desconectar(self, caminho: str, *, quem: str = QUEM_PADRAO) -> Escrita:
        """``Disconnect`` — derruba a conexão; o bond fica."""
        return self.chamar(caminho, APARELHO, "Disconnect", quem=quem)

    def remover_aparelho(self, caminho_do_aparelho: str, *, quem: str = QUEM_PADRAO) -> Escrita:
        """``RemoveDevice`` no adaptador pai — esquece o bond NESTE adaptador só."""
        forma = _CAMINHO_DE_APARELHO.match(caminho_do_aparelho)
        if forma is None:
            return Escrita(False, SEM_BARRAMENTO, "isto não é caminho de aparelho")
        return self.chamar(
            forma.group(1), ADAPTADOR, "RemoveDevice", "o", (caminho_do_aparelho,), quem=quem
        )

    def confiar(self, caminho: str, sim: bool = True, *, quem: str = QUEM_PADRAO) -> Escrita:
        """``Trusted`` — o aparelho reconecta sem pedir licença ao agente."""
        return self.escrever_propriedade(caminho, APARELHO, "Trusted", "b", bool(sim), quem=quem)

    def parear(
        self, caminho: str, *, espera: float = ESPERA_DO_PAIR_S, quem: str = QUEM_PADRAO
    ) -> Escrita:
        """``Pair`` e, se deu, ``Trusted`` — os dois na mesma trava."""
        from hefesto_dualsense4unix.integrations.diario_do_radio import TravaOcupadaError

        recusa = self._recusa()
        if recusa is not None:
            return recusa
        try:
            with na_trava(quem):
                return self._pair_e_trusted(caminho, espera, quem)
        except TravaOcupadaError as ocupada:
            return Escrita(False, TRAVA_OCUPADA, str(ocupada))

    def _vinculado(self, caminho: str) -> bool:
        """O nó diz ``Paired`` e ``Bonded`` verdadeiros, os dois."""
        return all(
            como_booleano(self.propriedade(caminho, APARELHO, nome)) is True
            for nome in ("Paired", "Bonded")
        )

    def _pair_e_trusted(self, caminho: str, espera: float, quem: str) -> Escrita:
        """``Pair`` e ``Trusted``, na trava; o ``Pair`` mudo se confere pelo bond que ele fez."""
        ja_vinculado = self._vinculado(caminho)
        escrita = self.chamar(caminho, APARELHO, "Pair", espera=espera, quem=quem)
        if (not escrita.feita and not escrita.nem_tentou
                and escrita.erro in _PAIR_SEM_RESPOSTA
                and not ja_vinculado and self._vinculado(caminho)):
            _registrar("bluez_pair_sem_resposta_com_bond", nivel="warning",
                       erro=escrita.erro or None, hci=hci_do_aparelho(caminho) or "")
            escrita = Escrita(True, mensagem="o Pair não respondeu, e o bond está feito")
        if escrita.feita:
            self.confiar(caminho, quem=quem)
        return escrita

    def comecar_busca(self, caminho_do_adaptador: str, *, quem: str = QUEM_PADRAO) -> Escrita:
        """``StartDiscovery`` — só vale numa conexão que fica: a busca é POR CLIENTE."""
        return Escrita(False, SEM_BARRAMENTO, "a busca só vale numa conexão que fica")

    def parar_busca(self, caminho_do_adaptador: str, *, quem: str = QUEM_PADRAO) -> Escrita:
        """``StopDiscovery`` do NOSSO cliente — a busca alheia não se para de fora."""
        return Escrita(False, SEM_BARRAMENTO, "a busca só vale numa conexão que fica")


    def conferir_os_lugares(self, *, memoria: Path | None = None) -> tuple[MudancaDeLugar, ...]:
        """Compara o lugar de cada adaptador com o da última vez, e guarda o de agora."""
        adaptadores = self.adaptadores()
        agora = {a.lugar: a.endereco for a in adaptadores or () if a.lugar}
        if not agora:
            return ()
        try:
            mudancas = _guardar_e_comparar(
                memoria if memoria is not None else _memoria_dos_lugares(), agora
            )
        except OSError:
            _registrar("bluez_lugares_sem_memoria", nivel="warning")
            return ()
        for mudanca in mudancas:
            try:
                from hefesto_dualsense4unix.integrations import diario_do_radio

                diario_do_radio.registrar(
                    QUEM_PADRAO,
                    MUDOU_DE_LUGAR,
                    mudanca.tipo,
                    antes={"lugar": mudanca.lugar_antigo or None,
                           "endereco": mudanca.endereco_antigo or None},
                    depois={"lugar": mudanca.lugar, "endereco": mudanca.endereco},
                    adaptador=mudanca.endereco,
                    porta=mudanca.lugar,
                    frase=mudanca.frase,
                )
            except Exception:
                _registrar("bluez_lugar_sem_diario", nivel="warning")
        return mudancas


ESCRITAS = (
    "chamar",
    "escrever_propriedade",
    "escrever_alias",
    "conectar",
    "desconectar",
    "remover_aparelho",
    "confiar",
    "parear",
    "comecar_busca",
    "parar_busca",
    "acordar",
)
LEITURAS = (
    "pode_perguntar",
    "caminhos",
    "responde",
    "propriedade",
    "endereco_do_adaptador",
    "adaptadores",
    "aparelhos",
    "caminho_do_adaptador",
    "caminho_do_aparelho",
    "caminhos_do_aparelho",
    "caminhos_para_conectar",
    "conferir_os_lugares",
    "dono_do_bluez",
    "entrada",
    "como_saiu",
)
CICLO = ("ligar", "fechar", "ouvir")


def _texto_do_busctl(valor: Any) -> str:
    if isinstance(valor, bool):
        return "true" if valor else "false"
    return str(valor)


class PeloBusctl(LeitorDoBluez):
    """O BlueZ por ``busctl``, uma pergunta por subprocesso."""

    def __init__(self, executar: Executar | None = None) -> None:
        self._executar = executar
        self.toca_o_sistema = executar is None

    def _rodar(self, argumentos: Sequence[str], espera: float | None) -> str | None:
        if self._executar is not None:
            return self._executar(argumentos)
        return busctl(argumentos, espera=ESPERA_DO_BUSCTL_S if espera is None else espera)

    def pode_perguntar(self) -> bool:
        return self._executar is not None or shutil.which(FERRAMENTA) is not None

    def caminhos(self, *, espera: float | None = None) -> tuple[str, ...] | None:
        bruto = self._rodar(["tree", SERVICO, "--list"], espera)
        if bruto is None:
            return None
        return tuple(linha.strip() for linha in bruto.splitlines() if linha.strip())

    def propriedade(
        self, caminho: str, interface: str, nome: str, *, espera: float | None = None
    ) -> Any | None:
        bruto = self._rodar(["get-property", SERVICO, caminho, interface, nome], espera)
        return desembrulhar(bruto)

    def _chamar(
        self,
        caminho: str,
        interface: str,
        metodo: str,
        assinatura: str,
        argumentos: Sequence[Any],
        espera: float,
    ) -> Escrita:
        linha = ["call", SERVICO, caminho, interface, metodo]
        if assinatura:
            linha += [assinatura, *(_texto_do_busctl(a) for a in argumentos)]
        bruto = self._rodar(linha, espera)
        if bruto is None:
            return Escrita(False, mensagem="o busctl não confirmou")
        return Escrita(True, resposta=bruto)

    def _escrever(
        self, caminho: str, interface: str, nome: str, assinatura: str, valor: Any, espera: float
    ) -> Escrita:
        bruto = self._rodar(
            ["set-property", SERVICO, caminho, interface, nome, assinatura,
             _texto_do_busctl(valor)],
            espera,
        )
        if bruto is None:
            return Escrita(False, mensagem="o busctl não confirmou")
        return Escrita(True, resposta=bruto)

    def _pedir_a_ativacao(self, espera: float) -> Escrita:
        bruto = self._rodar(
            ["call", BARRAMENTO_DBUS, CAMINHO_DO_BARRAMENTO, BARRAMENTO_DBUS, ACORDAR, "su",
             SERVICO, "0"],
            espera,
        )
        if bruto is None:
            return Escrita(False, mensagem="o busctl não confirmou")
        return Escrita(True, resposta=bruto)

    def _enderecos_do_kernel(self) -> Mapping[str, str] | None:
        return enderecos_pelo_kernel() if self._executar is None else None

    def _lugares(self) -> Mapping[str, str]:
        return lugares_dos_adaptadores() if self._executar is None else {}


def pelo_executor(executar: Executar) -> PeloBusctl:
    """Um leitor sobre um executor no formato ``busctl`` — o dublê da suíte."""
    return PeloBusctl(executar)


def pela_linha_de_comando(executor: Callable[[Sequence[str]], str]) -> PeloBusctl:
    """Um leitor sobre um executor de LINHA INTEIRA (o de ``conexao_zumbi``)."""

    def rodar(argumentos: Sequence[str]) -> str | None:
        return executor([FERRAMENTA, *argumentos]) or None

    return PeloBusctl(rodar)


@dataclass(frozen=True)
class Sinal:
    """Um sinal do barramento, já traduzido para Python."""

    tipo: str
    caminho: str = ""
    interface: str = ""
    propriedades: Mapping[str, Mapping[str, Any]] | None = None
    mudadas: Mapping[str, Any] | None = None
    invalidadas: tuple[str, ...] = ()
    interfaces_que_sairam: tuple[str, ...] = ()
    dono_novo: str = ""
    razao: str = ""


class Barramento(Protocol):
    """A costura entre o dono e um barramento. O de verdade é :class:`BarramentoGio`."""

    e_do_sistema: bool

    def vivo(self) -> bool: ...

    def nome_unico(self) -> str: ...

    def dono_do_nome(self, nome: str) -> str: ...

    def objetos(self, *, espera: float) -> dict[str, dict[str, dict[str, Any]]] | None: ...

    def assinar(self, ao_sinal: Callable[[Sinal], None]) -> bool: ...

    def chamar(
        self,
        destino: str,
        caminho: str,
        interface: str,
        metodo: str,
        assinatura: str,
        argumentos: Sequence[Any],
        *,
        espera: float,
    ) -> Escrita: ...

    def escrever(
        self, caminho: str, interface: str, nome: str, assinatura: str, valor: Any, *, espera: float
    ) -> Escrita: ...

    def exportar(
        self, caminho: str, xml: str, tratador: Callable[[str, str, tuple[Any, ...]], Any]
    ) -> bool: ...

    def retirar(self, caminho: str) -> None: ...

    def fechar(self) -> None: ...


class BarramentoGio:
    """O barramento de verdade, por uma conexão PRÓPRIA e um fio PRÓPRIO."""

    def __init__(self, endereco: str | None = None) -> None:
        self.e_do_sistema = endereco is None
        self._endereco = endereco
        self._gio: Any = None
        self._glib: Any = None
        self._contexto: Any = None
        self._laco: Any = None
        self._conexao: Any = None
        self._fio: threading.Thread | None = None
        self._pronto = threading.Event()
        self._cancelar: Any = None
        self._assinaturas: list[int] = []
        self._exportados: dict[str, int] = {}
        self.erro = ""

    def abrir(self, *, espera: float = 2.0) -> bool:
        """Liga o fio e a conexão. ``False`` quando não deu, com :attr:`erro`."""
        if self.e_do_sistema and a_suite_esta_rodando():
            self.erro = "a suíte não abre o barramento de sistema"
            return False
        try:
            from gi.repository import Gio, GLib
        except Exception as problema:
            self.erro = f"sem Gio: {problema}"
            return False
        self._gio, self._glib = Gio, GLib
        self._contexto = GLib.MainContext.new()
        self._laco = GLib.MainLoop.new(self._contexto, False)
        self._cancelar = Gio.Cancellable.new()
        self._fio = threading.Thread(target=self._viver, name="hefesto-bluez", daemon=True)
        self._fio.start()
        if not self._pronto.wait(espera):
            self._cancelar.cancel()
            self.erro = "o barramento não respondeu a tempo"
            return False
        return self._conexao is not None

    def _viver(self) -> None:
        gio = self._gio
        self._contexto.push_thread_default()
        try:
            endereco = self._endereco or gio.dbus_address_get_for_bus_sync(
                gio.BusType.SYSTEM, self._cancelar
            )
            conexao = gio.DBusConnection.new_for_address_sync(
                endereco,
                gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
                | gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
                None,
                self._cancelar,
            )
            conexao.set_exit_on_close(False)
            if self._cancelar.is_cancelled():
                with contextlib.suppress(Exception):
                    conexao.close_sync(None)
                raise RuntimeError("o barramento respondeu depois do prazo")
            self._conexao = conexao
        except Exception as problema:
            self.erro = str(problema)
            self._pronto.set()
            self._contexto.pop_thread_default()
            return
        self._pronto.set()
        try:
            self._laco.run()
        finally:
            self._contexto.pop_thread_default()

    def _no_fio(self, tarefa: Callable[[], Any], *, espera: float = 5.0) -> Any:
        """Roda a ``tarefa`` no fio do barramento e devolve o resultado (``None`` no prazo)."""
        if threading.current_thread() is self._fio:
            return tarefa()
        caixa: dict[str, Any] = {}
        feito = threading.Event()

        def rodar(*_dados: Any) -> bool:
            try:
                caixa["valor"] = tarefa()
            except Exception as problema:
                caixa["erro"] = problema
            feito.set()
            return False

        fonte = self._glib.idle_source_new()
        fonte.set_callback(rodar)
        fonte.attach(self._contexto)
        if not feito.wait(espera):
            return None
        return caixa.get("valor")

    def vivo(self) -> bool:
        conexao = self._conexao
        return (
            conexao is not None
            and not conexao.is_closed()
            and self._fio is not None
            and self._fio.is_alive()
        )

    def nome_unico(self) -> str:
        return str(self._conexao.get_unique_name() or "") if self._conexao is not None else ""

    def dono_do_nome(self, nome: str) -> str:
        escrita = self.chamar(
            BARRAMENTO_DBUS,
            "/org/freedesktop/DBus",
            BARRAMENTO_DBUS,
            "GetNameOwner",
            "s",
            (nome,),
            espera=ESPERA_DO_BUSCTL_S,
        )
        if not escrita.feita or not escrita.resposta:
            return ""
        return str(escrita.resposta[0])

    def objetos(self, *, espera: float) -> dict[str, dict[str, dict[str, Any]]] | None:
        escrita = self.chamar(SERVICO, "/", OBJETOS, "GetManagedObjects", "", (), espera=espera)
        if not escrita.feita or not escrita.resposta:
            return None
        return {
            str(caminho): {str(i): dict(p) for i, p in interfaces.items()}
            for caminho, interfaces in escrita.resposta[0].items()
        }

    def assinar(self, ao_sinal: Callable[[Sinal], None]) -> bool:
        gio = self._gio

        def chegou(
            _conexao: Any,
            _remetente: str,
            caminho: str,
            _interface: str,
            nome: str,
            parametros: Any,
            *_dados: Any,
        ) -> None:
            try:
                valores = parametros.unpack()
                if nome == "InterfacesAdded":
                    ao_sinal(Sinal("entrou", caminho=valores[0], propriedades=valores[1]))
                elif nome == "InterfacesRemoved":
                    saiu = tuple(valores[1])
                    ao_sinal(Sinal("saiu", caminho=valores[0], interfaces_que_sairam=saiu))
                elif nome == "PropertiesChanged":
                    ao_sinal(
                        Sinal(
                            "mudou",
                            caminho=caminho,
                            interface=valores[0],
                            mudadas=valores[1],
                            invalidadas=tuple(valores[2]),
                        )
                    )
                elif nome == "NameOwnerChanged" and valores[0] == SERVICO:
                    ao_sinal(Sinal("dono", dono_novo=valores[2]))
                elif nome == "Disconnected":
                    ao_sinal(Sinal("desconectou", caminho=caminho, razao=str(valores[0])))
            except Exception:
                _registrar("bluez_sinal_nao_entendido", nivel="warning")

        def assinar_no_fio() -> bool:
            conexao = self._conexao
            nenhum = gio.DBusSignalFlags.NONE
            self._assinaturas = [
                *(
                    conexao.signal_subscribe(SERVICO, OBJETOS, sinal, None, None, nenhum, chegou)
                    for sinal in ("InterfacesAdded", "InterfacesRemoved")
                ),
                conexao.signal_subscribe(
                    SERVICO,
                    PROPRIEDADES,
                    "PropertiesChanged",
                    None,
                    SERVICO,
                    gio.DBusSignalFlags.MATCH_ARG0_NAMESPACE,
                    chegou,
                ),
                conexao.signal_subscribe(
                    BARRAMENTO_DBUS,
                    BARRAMENTO_DBUS,
                    "NameOwnerChanged",
                    "/org/freedesktop/DBus",
                    SERVICO,
                    nenhum,
                    chegou,
                ),
                conexao.signal_subscribe(
                    SERVICO, APARELHO, "Disconnected", None, None, nenhum, chegou
                ),
            ]
            return True

        return bool(self._no_fio(assinar_no_fio))

    def chamar(
        self,
        destino: str,
        caminho: str,
        interface: str,
        metodo: str,
        assinatura: str,
        argumentos: Sequence[Any],
        *,
        espera: float,
    ) -> Escrita:
        conexao = self._conexao
        if conexao is None:
            return Escrita(False, SEM_BARRAMENTO, self.erro)
        glib, gio = self._glib, self._gio
        parametros = glib.Variant(f"({assinatura})", tuple(argumentos)) if assinatura else None
        try:
            resposta = conexao.call_sync(
                destino,
                caminho,
                interface,
                metodo,
                parametros,
                None,
                gio.DBusCallFlags.NO_AUTO_START,
                int(max(_MINIMO_POR_PERGUNTA, espera) * 1000),
                None,
            )
        except glib.Error as problema:
            return Escrita(False, gio.DBusError.get_remote_error(problema) or "", problema.message)
        except Exception as problema:
            return Escrita(False, SEM_BARRAMENTO, str(problema))
        return Escrita(True, resposta=resposta.unpack() if resposta is not None else ())

    def escrever(
        self, caminho: str, interface: str, nome: str, assinatura: str, valor: Any, *, espera: float
    ) -> Escrita:
        """``Properties.Set`` no ``org.bluez``, com o valor já no tipo do D-Bus."""
        if self._conexao is None:
            return Escrita(False, SEM_BARRAMENTO, self.erro)
        variante = self._glib.Variant(assinatura, valor)
        return self.chamar(
            SERVICO, caminho, PROPRIEDADES, "Set", "ssv", (interface, nome, variante), espera=espera
        )

    def exportar(
        self, caminho: str, xml: str, tratador: Callable[[str, str, tuple[Any, ...]], Any]
    ) -> bool:
        gio, glib = self._gio, self._glib
        if self._conexao is None or caminho in self._exportados:
            return caminho in self._exportados
        info = gio.DBusNodeInfo.new_for_xml(xml).interfaces[0]

        def atender(
            _conexao: Any,
            remetente: str,
            _caminho: str,
            _interface: str,
            metodo: str,
            parametros: Any,
            invocacao: Any,
        ) -> None:
            try:
                resultado = tratador(remetente, metodo, tuple(parametros.unpack()))
            except RecusaNoBarramento as recusa:
                invocacao.return_dbus_error(recusa.nome, recusa.mensagem)
                return
            except Exception:
                invocacao.return_dbus_error(ERRO_REJEITADO, "o agente não conseguiu atender")
                return
            saidas = info.lookup_method(metodo).out_args or []
            assinatura = "".join(argumento.signature for argumento in saidas)
            if assinatura:
                invocacao.return_value(glib.Variant(f"({assinatura})", tuple(resultado)))
            else:
                invocacao.return_value(None)

        def registrar_no_fio() -> int:
            return int(self._conexao.register_object(caminho, info, atender, None, None))

        numero = self._no_fio(registrar_no_fio)
        if not numero:
            return False
        self._exportados[caminho] = numero
        return True

    def retirar(self, caminho: str) -> None:
        numero = self._exportados.pop(caminho, 0)
        if numero and self._conexao is not None:
            self._no_fio(lambda: self._conexao.unregister_object(numero))

    def fechar(self) -> None:
        conexao = self._conexao
        if conexao is None:
            return

        def fechar_no_fio() -> bool:
            for numero in self._assinaturas:
                conexao.signal_unsubscribe(numero)
            self._assinaturas = []
            for numero in self._exportados.values():
                conexao.unregister_object(numero)
            self._exportados = {}
            with contextlib.suppress(Exception):
                conexao.close_sync(None)
            self._laco.quit()
            return True

        self._no_fio(fechar_no_fio)
        if self._fio is not None and self._fio is not threading.current_thread():
            self._fio.join(timeout=2.0)


class VigiaDaVaga:
    """O gesto da troca de vaga, por controle: o PS e UM botão de face segurados.

    Também guarda, por controle, o PS segurado (desde quando) e o último tique LIDO de
    verdade: a mão vazia por falta de leitor e o controle fora do mapa de mãos não
    encerram o PS nem renovam a hora do último tique lido. `ps_segurado` responde, na
    saída, por quanto tempo o PS estava segurado até esse tique; sem tique lido nos
    últimos `TIQUE_LIDO_VALE_ATE_S` (medido: 98 a 123 ms entre o último tique lido e o
    sinal do BlueZ nas quatro saídas com o PS de 21/11/2026), responde `None`.
    """

    def __init__(self, relogio: Callable[[], float] = time.monotonic) -> None:
        self._relogio = relogio
        self._tranca = threading.Lock()
        self._desde: dict[str, tuple[str, float]] = {}
        self._valeu_em: dict[str, float] = {}
        self._ps_desde: dict[str, float] = {}
        self._lido_em: dict[str, float] = {}
        self._botoes_vistos: dict[str, frozenset[object]] = {}
        self._mexeu_em: dict[str, float] = {}

    @staticmethod
    def _botao_da_vaga(botoes: object) -> str | None:
        apertados = frozenset(botoes) if isinstance(botoes, (set, frozenset, list, tuple)) else ()
        faces = BOTOES_DA_VAGA.intersection(apertados)
        return next(iter(faces)) if "ps" in apertados and len(faces) == 1 else None

    def observar(
        self, maos: Mapping[str | None, object], lidos: Collection[str | None] | None = None
    ) -> None:
        """Os botões deste tique, ``{endereço: botões}`` (os atalhos do PS os leem).

        `lidos`: quem teve a mão lida de verdade neste tique; ``None`` = todos os do mapa.
        """
        agora = self._relogio()
        lidas = None if lidos is None else {
            q.strip().lower() for q in lidos if isinstance(q, str) and q}
        with self._tranca:
            for quem, botoes in maos.items():
                if not isinstance(quem, str) or not quem:
                    continue
                endereco = quem.strip().lower()
                if lidas is None or endereco in lidas:
                    self._ler_o_ps(endereco, botoes, agora)
                botao = self._botao_da_vaga(botoes)
                if botao is None:
                    self._desde.pop(endereco, None)
                    continue
                antes = self._desde.get(endereco)
                if antes is None or antes[0] != botao:
                    self._desde[endereco] = (botao, agora)
                elif agora - antes[1] >= SEGURADO_DA_VAGA_S:
                    self._valeu_em[endereco] = agora

    def _ler_o_ps(self, endereco: str, botoes: object, agora: float) -> None:
        """Um tique lido deste controle: o PS segurado desde quando, ou solto. Com a tranca."""
        self._lido_em[endereco] = agora
        apertados: frozenset[object] = (
            frozenset(botoes) if isinstance(botoes, (set, frozenset, list, tuple)) else frozenset()
        )
        if apertados != self._botoes_vistos.get(endereco, frozenset()):
            self._botoes_vistos[endereco] = apertados
            self._mexeu_em[endereco] = agora
        if "ps" in apertados:
            self._ps_desde.setdefault(endereco, agora)
        else:
            self._ps_desde.pop(endereco, None)

    def ps_segurado(self, endereco: str) -> float | None:
        """Segundos do PS segurado até o último tique lido; ``None`` se ele não vale. Se gasta."""
        agora = self._relogio()
        with self._tranca:
            lido_em = self._lido_em.pop(endereco, None)
            desde = self._ps_desde.pop(endereco, None)
        if lido_em is None or agora - lido_em > TIQUE_LIDO_VALE_ATE_S:
            return None
        return 0.0 if desde is None else max(0.0, lido_em - desde)

    def mexia(self, endereco: str, *, ate_s: float = MEXIA_ATE_CAIR_S) -> bool:
        """O controle estava em uso quando saiu: botão mexido há menos de ``ate_s`` e o PS solto.

        Sem tique lido há menos de `TIQUE_LIDO_VALE_ATE_S`, ou com o PS segurado no último tique
        (o desligar na mão), responde ``False``. Esquece o controle: a pergunta é da saída.
        """
        agora = self._relogio()
        with self._tranca:
            lido_em = self._lido_em.get(endereco)
            segurava_o_ps = endereco in self._ps_desde
            mexeu_em = self._mexeu_em.pop(endereco, None)
            self._botoes_vistos.pop(endereco, None)
        if lido_em is None or agora - lido_em > TIQUE_LIDO_VALE_ATE_S or segurava_o_ps:
            return False
        return mexeu_em is not None and agora - mexeu_em <= ate_s

    def tomar(self, endereco: str) -> bool:
        """O gesto valeu há pouco neste controle? Pergunta de uma vez só: ele se gasta."""
        agora = self._relogio()
        with self._tranca:
            self._desde.pop(endereco, None)
            valeu_em = self._valeu_em.pop(endereco, None)
        return valeu_em is not None and agora - valeu_em <= JANELA_DA_VAGA_S


_VAGA = VigiaDaVaga()


def observar_o_gesto_da_vaga(
    maos: Mapping[str | None, object], lidos: Collection[str | None] | None = None
) -> None:
    """O laço entrega a cada tique os botões de cada controle e quem foi lido. Nunca levanta."""
    try:
        _VAGA.observar(maos, lidos)
    except Exception:
        _registrar("bluez_vaga_nao_entendida", nivel="warning")


def a_saida(razao: str, *, gesto_da_vaga: bool) -> str:
    """Como o controle saiu, pela razão do BlueZ e pelo gesto segurado antes."""
    if razao in (RAZAO_DAQUI, RAZAO_SUSPENSAO):
        return SAIDA_DAQUI
    if gesto_da_vaga:
        return SAIDA_OUTRO_APARELHO
    if razao == RAZAO_TIMEOUT:
        return SAIDA_CAIU
    if razao == RAZAO_DO_CONTROLE:
        return SAIDA_O_CONTROLE_ENCERROU
    return SAIDA_SEM_RAZAO


class DonoVivo(LeitorDoBluez):
    """O dono de verdade: a foto do ``ObjectManager``, mantida pelos sinais."""

    atende_o_proprio_pareamento = True

    def __init__(
        self,
        barramento: Barramento,
        *,
        kernel: Callable[[], Mapping[str, str] | None] | None = None,
        lugares: Callable[[], Mapping[str, str]] | None = None,
        vaga: VigiaDaVaga | None = None,
    ) -> None:
        self._barramento = barramento
        self._vaga = vaga or _VAGA
        self._razoes: dict[str, str] = {}
        self._saidas: dict[str, str] = {}
        self._viu_a_razao = False
        self.toca_o_sistema = bool(getattr(barramento, "e_do_sistema", False))
        self._kernel = kernel
        self._lugares_de = lugares
        self._enderecos_lidos = LidoForaDoLaco(self._ler_os_enderecos, None)
        self._lugares_lidos = LidoForaDoLaco(self._ler_os_lugares, {})
        self._tranca = threading.Lock()
        self._tranca_da_foto = threading.Lock()
        self._objetos: dict[str, dict[str, dict[str, Any]]] = {}
        self._fila: list[Sinal] | None = None
        self._bluez_de_pe = False
        self._dono_do_bluez = ""
        self._ultima_foto: float | None = None
        self._agente: Any = None
        self._tranca_do_agente = threading.Lock()
        self._ouvintes: list[Ouvinte] = []
        self._entradas: dict[str, int] = {}
        self.mudancas = 0


    def ligar(self) -> bool:
        """Assina os sinais e tira a primeira foto. ``False`` se o barramento não deu."""
        if not self._barramento.vivo():
            return False
        if not self._barramento.assinar(self._ao_sinal):
            return False
        self._fotografar()
        if self.toca_o_sistema:
            self._em_segundo_plano(self.conferir_os_lugares)
        else:
            self._em_segundo_plano(self._ler_o_kernel)
        return True

    def fechar(self) -> None:
        """Desregistra o agente próprio e fecha a conexão. Idempotente."""
        with self._tranca_do_agente:
            agente, self._agente = self._agente, None
        if agente is not None:
            agente.desregistrar()
        self._barramento.fechar()

    @staticmethod
    def _em_segundo_plano(tarefa: Callable[[], Any]) -> None:
        """Trabalho que o fio do barramento não pode fazer: ele entrega os sinais."""

        def rodar() -> None:
            try:
                tarefa()
            except Exception:
                _registrar("bluez_trabalho_de_fundo_falhou", nivel="warning")

        threading.Thread(target=rodar, name="hefesto-bluez-fundo", daemon=True).start()

    def _fotografar(self) -> None:
        with self._tranca_da_foto:
            with self._tranca:
                self._fila = []
                self._ultima_foto = time.monotonic()
            foto = self._barramento.objetos(espera=ESPERA_DA_FOTO_S)
            dono = self._barramento.dono_do_nome(SERVICO)
            avisos: list[tuple[str, dict[str, Any]]] = []
            with self._tranca:
                self._objetos = foto or {}
                self._bluez_de_pe = foto is not None
                self.mudancas += 1
                if dono:
                    self._dono_do_bluez = dono
                fila, self._fila = self._fila or [], None
                for sinal in fila:
                    avisos.extend(self._aplicar(sinal))
            self._avisar(avisos)

    def _ao_sinal(self, sinal: Sinal) -> None:
        if sinal.tipo == "dono":
            if sinal.dono_novo:
                with self._tranca:
                    self._dono_do_bluez = sinal.dono_novo
                _registrar("bluez_voltou_ao_barramento")
                self._em_segundo_plano(self._fotografar)
                return
            with self._tranca:
                self._objetos = {}
                self._bluez_de_pe = False
                self._dono_do_bluez = ""
                self.mudancas += 1
            with self._tranca_do_agente:
                if self._agente is not None:
                    self._agente.invalidar()
            _registrar("bluez_saiu_do_barramento", nivel="warning")
            return
        with self._tranca:
            if self._fila is not None:
                self._fila.append(sinal)
                return
            avisos = self._aplicar(sinal)
        self._avisar(avisos)
        adaptador_novo = sinal.tipo == "entrou" and ADAPTADOR in (sinal.propriedades or {})
        if self.toca_o_sistema and adaptador_novo:
            self._em_segundo_plano(self.conferir_os_lugares)

    def _aplicar(self, sinal: Sinal) -> list[tuple[str, dict[str, Any]]]:
        """Um sinal na foto. Chamado com :attr:`_tranca` na mão. Devolve os"""
        self.mudancas += 1
        avisos: list[tuple[str, dict[str, Any]]] = []
        if sinal.tipo == "entrou":
            objeto = self._objetos.setdefault(sinal.caminho, {})
            for interface, propriedades in (sinal.propriedades or {}).items():
                objeto[interface] = dict(propriedades)
            if APARELHO in (sinal.propriedades or {}):
                self._entradas[sinal.caminho] = self._entradas.get(sinal.caminho, 0) + 1
        elif sinal.tipo == "desconectou":
            self._razoes[sinal.caminho] = sinal.razao
            self._viu_a_razao = True
        elif sinal.tipo == "saiu":
            self._razoes.pop(sinal.caminho, None)
            restante = self._objetos.get(sinal.caminho)
            if restante is not None:
                antes = dict(restante.get(APARELHO) or {})
                for interface in sinal.interfaces_que_sairam:
                    restante.pop(interface, None)
                if not restante:
                    del self._objetos[sinal.caminho]
                if APARELHO in sinal.interfaces_que_sairam and como_booleano(
                        antes.get("Paired")) is True:
                    avisos.append((AVISO_SAIU_PAREADO, {
                        **self._de_quem(sinal.caminho), "dono": self._dono_do_bluez}))
        elif sinal.tipo == "mudou":
            objeto = self._objetos.setdefault(sinal.caminho, {})
            propriedades = objeto.setdefault(sinal.interface, {})
            estava = como_booleano(propriedades.get("Connected"))
            propriedades.update(sinal.mudadas or {})
            for nome in sinal.invalidadas:
                propriedades.pop(nome, None)
            agora = como_booleano(propriedades.get("Connected"))
            if (sinal.interface == APARELHO and estava is True and agora is False
                    and como_booleano(propriedades.get("Paired")) is True):
                avisos.append((AVISO_DESLIGOU, self._como_saiu(sinal.caminho)))
            elif sinal.interface == APARELHO and estava is not True and agora is True:
                self._razoes.pop(sinal.caminho, None)
                self._saidas.pop(endereco_do_aparelho(sinal.caminho) or "", None)
        return avisos

    def _como_saiu(self, caminho: str) -> dict[str, Any]:
        """O aviso da queda, com a razão do BlueZ e o gesto da vaga. Com a tranca na mão."""
        quem = self._de_quem(caminho)
        razao = self._razoes.pop(caminho, "")
        saida = a_saida(razao, gesto_da_vaga=self._vaga.tomar(quem["aparelho"]))
        self._saidas[quem["aparelho"]] = saida
        entrega_a_razao = self._viu_a_razao or bool(razao)
        mexia = self._vaga.mexia(quem["aparelho"])
        segurado = self._vaga.ps_segurado(quem["aparelho"])
        _registrar(
            "bluez_controle_saiu",
            saida=saida,
            razao=razao,
            entrega_a_razao=entrega_a_razao,
            mexia=mexia,
            hci=hci_do_aparelho(caminho) or "",
            uniq=quem["aparelho"],
            adaptador=_mac(quem["adaptador"]) or "",
            **({"ps_segurado": "nao_lido"} if segurado is None
               else {"ps_segurado_s": round(segurado, 1)}),
        )
        indicios = {"entrega_a_razao": entrega_a_razao, "mexia": mexia}
        if saida == SAIDA_OUTRO_APARELHO:
            return {**quem, "razao": razao, "saida": saida, "frase": FRASE_OUTRO_APARELHO,
                    **indicios}
        return {**quem, "razao": razao, "saida": saida, **indicios}

    def como_saiu(self, endereco: str) -> str | None:
        """Como este controle saiu (``SAIDA_*``); ``None`` se ele voltou ou não saiu."""
        with self._tranca:
            return self._saidas.get(endereco.strip().lower())

    def _de_quem(self, caminho: str) -> dict[str, Any]:
        """O aparelho e o adaptador de um caminho, pela foto. Com a tranca na mão."""
        pai = caminho.rsplit("/", 1)[0]
        endereco = self._objetos.get(pai, {}).get(ADAPTADOR, {}).get("Address")
        return {"caminho": caminho, "aparelho": endereco_do_aparelho(caminho) or "",
                "adaptador": str(endereco or "")}

    def _avisar(self, avisos: Sequence[tuple[str, dict[str, Any]]]) -> None:
        """Entrega os avisos a quem ouve, FORA da tranca. A remoção que chegou"""
        if not avisos:
            return
        with self._tranca:
            ouvintes = list(self._ouvintes)
        if not ouvintes:
            return
        for aviso, dados in avisos:
            if aviso == AVISO_SAIU_PAREADO:
                dados = {**dados, "pela_trava": a_trava_esta_tomada()}
            for ouvinte in ouvintes:
                try:
                    ouvinte(aviso, dados)
                except Exception:
                    _registrar("bluez_ouvinte_levantou", nivel="warning", aviso=aviso)

    def ouvir(self, ouvinte: Ouvinte) -> None:
        """Assina os avisos deste dono. Idempotente pelo ouvinte."""
        with self._tranca:
            if ouvinte not in self._ouvintes:
                self._ouvintes.append(ouvinte)

    def entrada(self, caminho: str) -> int:
        """Quantas vezes o objeto em ``caminho`` entrou desde a foto (0: estava"""
        with self._tranca:
            return self._entradas.get(caminho, 0)


    def pode_perguntar(self) -> bool:
        return self._barramento.vivo()

    def caminhos(self, *, espera: float | None = None) -> tuple[str, ...] | None:
        """A árvore da foto; ``None`` = não sei."""
        with self._tranca:
            if self._bluez_de_pe:
                return tuple(sorted(self._objetos))
            agora = time.monotonic()
            vencida = self._ultima_foto is None or agora - self._ultima_foto >= REFOTOGRAFAR_S
            if vencida:
                self._ultima_foto = agora
        if vencida:
            self._em_segundo_plano(self._refotografar_se_o_bluez_esta_la)
        return None

    def _refotografar_se_o_bluez_esta_la(self) -> None:
        """A foto de novo — só se o ``org.bluez`` tem dono AGORA."""
        if self._barramento.dono_do_nome(SERVICO):
            self._fotografar()

    def propriedade(
        self, caminho: str, interface: str, nome: str, *, espera: float | None = None
    ) -> Any | None:
        with self._tranca:
            return self._objetos.get(caminho, {}).get(interface, {}).get(nome)

    def dono_do_bluez(self) -> str:
        """O nome único do ``bluetoothd`` de agora — o único que pode chamar o agente."""
        with self._tranca:
            return self._dono_do_bluez

    def _enderecos_do_kernel(self) -> Mapping[str, str] | None:
        lido: Mapping[str, str] | None = self._enderecos_lidos.valor(self._selo_dos_adaptadores())
        return lido

    def _lugares(self) -> Mapping[str, str]:
        lido: Mapping[str, str] = self._lugares_lidos.valor(self._selo_dos_adaptadores())
        return lido

    def _selo_dos_adaptadores(self) -> tuple[str, ...]:
        with self._tranca:
            return tuple(sorted(c for c, ifs in self._objetos.items() if ADAPTADOR in ifs))

    def _ler_o_kernel(self) -> None:
        selo = self._selo_dos_adaptadores()
        self._enderecos_lidos.ler_agora(selo)
        self._lugares_lidos.ler_agora(selo)

    def _ler_os_enderecos(self) -> Mapping[str, str] | None:
        if self._kernel is not None:
            return self._kernel()
        return enderecos_pelo_kernel() if self.toca_o_sistema else None

    def _ler_os_lugares(self) -> Mapping[str, str]:
        if self._lugares_de is not None:
            return self._lugares_de()
        return lugares_dos_adaptadores() if self.toca_o_sistema else {}


    def _chamar(
        self,
        caminho: str,
        interface: str,
        metodo: str,
        assinatura: str,
        argumentos: Sequence[Any],
        espera: float,
    ) -> Escrita:
        return self._barramento.chamar(
            SERVICO, caminho, interface, metodo, assinatura, argumentos, espera=espera
        )

    def _escrever(
        self, caminho: str, interface: str, nome: str, assinatura: str, valor: Any, espera: float
    ) -> Escrita:
        return self._barramento.escrever(caminho, interface, nome, assinatura, valor, espera=espera)

    def _pedir_a_ativacao(self, espera: float) -> Escrita:
        return self._barramento.chamar(
            BARRAMENTO_DBUS, CAMINHO_DO_BARRAMENTO, BARRAMENTO_DBUS, ACORDAR, "su", (SERVICO, 0),
            espera=espera,
        )

    def comecar_busca(self, caminho_do_adaptador: str, *, quem: str = QUEM_PADRAO) -> Escrita:
        """``StartDiscovery`` pela NOSSA conexão — a busca vive enquanto a conexão viver."""
        return self.chamar(caminho_do_adaptador, ADAPTADOR, "StartDiscovery", quem=quem)

    def parar_busca(self, caminho_do_adaptador: str, *, quem: str = QUEM_PADRAO) -> Escrita:
        """``StopDiscovery`` — só a busca que NÓS abrimos; a alheia recusa por si."""
        return self.chamar(caminho_do_adaptador, ADAPTADOR, "StopDiscovery", quem=quem)

    def parear(
        self, caminho: str, *, espera: float = ESPERA_DO_PAIR_S, quem: str = QUEM_PADRAO
    ) -> Escrita:
        """``Pair`` atendido pelo NOSSO agente (R5), e ``Trusted`` se deu."""
        from hefesto_dualsense4unix.integrations.diario_do_radio import TravaOcupadaError

        recusa = self._recusa()
        if recusa is not None:
            return recusa
        agente = self._agente_pronto()
        if agente is None:
            _registrar("bluez_parear_pelo_piso", nivel="warning")
            return super().parear(caminho, espera=espera, quem=quem)
        try:
            with na_trava(quem), agente.esperando(caminho):
                return self._pair_e_trusted(caminho, espera, quem)
        except TravaOcupadaError as ocupada:
            return Escrita(False, TRAVA_OCUPADA, str(ocupada))

    def _agente_pronto(self) -> Any:
        from hefesto_dualsense4unix.integrations.agente_de_pareamento import AgenteDePareamento

        with self._tranca_do_agente:
            if self._agente is None:
                self._agente = AgenteDePareamento(self._barramento, self.dono_do_bluez)
            return self._agente if self._agente.registrar() else None


_DONO: LeitorDoBluez | None = None
_GIO_FALHOU_EM: float | None = None
_TRANCA_DO_DONO = threading.Lock()


def _ligar_o_dono_do_sistema() -> DonoVivo | None:
    barramento = BarramentoGio()
    if not barramento.abrir():
        _registrar("bluez_sem_gio", motivo=barramento.erro[:200])
        return None
    vivo = DonoVivo(barramento)
    if not vivo.ligar():
        barramento.fechar()
        return None
    atexit.register(vivo.fechar)
    _registrar("bluez_dono_vivo", nome=barramento.nome_unico())
    return vivo


def mudancas_do_dono() -> int | None:
    """Quantas vezes a foto do dono vivo mudou (sinal aplicado, foto nova); None sem dono vivo.
    Não liga o dono: quem pergunta a cada tique não espera o barramento."""
    return getattr(_DONO, "mudancas", None)


def e_o_dono_de_verdade(leitor: LeitorDoBluez | None) -> bool:
    """O dono é o vivo do barramento de sistema real (não um dublê de teste)."""
    barramento = getattr(leitor, "_barramento", None)
    return isinstance(barramento, BarramentoGio) and barramento.e_do_sistema


def dono() -> LeitorDoBluez:
    """O dono do BlueZ deste processo: o vivo quando o Gio alcança, o ``busctl`` quando não."""
    global _DONO, _GIO_FALHOU_EM
    with _TRANCA_DO_DONO:
        atual = _DONO
        sob_a_suite = a_suite_esta_rodando()
        if (atual is not None and atual.pode_perguntar()
                and not (sob_a_suite and e_o_dono_de_verdade(atual))):
            return atual
        if sob_a_suite:
            return PeloBusctl()
        agora = time.monotonic()
        if _GIO_FALHOU_EM is None or agora - _GIO_FALHOU_EM >= TENTAR_O_GIO_DE_NOVO_S:
            vivo = _ligar_o_dono_do_sistema()
            if vivo is not None:
                _DONO = vivo
                _GIO_FALHOU_EM = None
                return vivo
            _GIO_FALHOU_EM = agora
        return PeloBusctl()


__all__ = [
    "ADAPTADOR",
    "AGENTE",
    "APARELHO",
    "BOTOES_DA_VAGA",
    "CICLO",
    "ERRO_CANCELADO",
    "ERRO_JA_EXISTE",
    "ERRO_REJEITADO",
    "ESCREVEU_NO_BLUEZ",
    "ESCRITAS",
    "ESPERA_DO_BUSCTL_S",
    "ESPERA_DO_CONNECT_S",
    "ESPERA_DO_PAIR_S",
    "FERRAMENTA",
    "FILTRO_DO_BLUEZ",
    "FRASE_OUTRO_APARELHO",
    "GERENTE_DE_AGENTES",
    "JANELA_DA_VAGA_S",
    "LEITURAS",
    "METODOS_SEM_TRAVA",
    "MUDOU_DE_LUGAR",
    "QUEM_PADRAO",
    "RADIO_DE_VERDADE_NA_SUITE",
    "RAIZ_DO_BLUEZ",
    "RAZAO_DAQUI",
    "RAZAO_DO_CONTROLE",
    "RAZAO_SUSPENSAO",
    "RAZAO_TIMEOUT",
    "RECUSA_DA_SUITE",
    "SAIDA_CAIU",
    "SAIDA_DAQUI",
    "SAIDA_OUTRO_APARELHO",
    "SAIDA_O_CONTROLE_ENCERROU",
    "SAIDA_SEM_RAZAO",
    "SEGURADO_DA_VAGA_S",
    "SEM_AGENTE",
    "SEM_BARRAMENTO",
    "SERVICO",
    "TIQUE_LIDO_VALE_ATE_S",
    "TRAVA_OCUPADA",
    "AdaptadorDoBluez",
    "AparelhoDoBluez",
    "Barramento",
    "BarramentoGio",
    "DonoVivo",
    "Escrita",
    "LeitorDoBluez",
    "MudancaDeLugar",
    "PeloBusctl",
    "RecusaNoBarramento",
    "Sinal",
    "VigiaDaVaga",
    "a_saida",
    "a_suite_esta_rodando",
    "busctl",
    "como_booleano",
    "desembrulhar",
    "dono",
    "e_o_dono_de_verdade",
    "endereco_do_aparelho",
    "enderecos_pelo_kernel",
    "hci_do_aparelho",
    "lugar_de",
    "lugares_dos_adaptadores",
    "na_trava",
    "observar_o_gesto_da_vaga",
    "pela_linha_de_comando",
    "pelo_executor",
    "perceber_as_mudancas",
]
