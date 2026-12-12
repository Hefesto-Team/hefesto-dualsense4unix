from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from hefesto_dualsense4unix.core import formas_do_endereco as _formas
from hefesto_dualsense4unix.integrations import bluez_dbus, conexao_zumbi
from hefesto_dualsense4unix.integrations.bluez_dbus import RADIO_DE_VERDADE_NA_SUITE
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

QUEM = "reconectar"

ESTADO_DESCONECTOU = "desconectou"
ESTADO_JA_ESTAVA_FORA = "ja_estava_fora"
ESTADO_SEM_ALVO = "sem_alvo"
ESTADO_NAO_DEU = "nao_deu"
ESTADO_VOLTOU = "voltou"
ESTADO_SO_O_PS = "so_o_ps"
ESTADO_JA_NO_AR = "ja_no_ar"

FRASE_DESCONECTOU = "Desconectei o controle. Aperte PS nele para ele voltar."
FRASE_JA_ESTAVA_FORA = (
    "Este controle já não estava conectado. Aperte PS nele para ele voltar."
)
FRASE_SEM_ALVO = (
    "Não achei este controle no Bluetooth do sistema. Se ele está no cabo, este "
    "gesto não se aplica."
)
FRASE_VOLTOU = "Este controle voltou pelo rádio."
FRASE_SO_O_PS = (
    "Derrubei o elo morto deste controle — o rádio dizia que ele estava aqui "
    "e o sistema não o via. Aperte PS nele para ele voltar."
)
FRASE_NAO_DEU = (
    "Não consegui falar com o Bluetooth do sistema, então não sei se o controle "
    "caiu. Ele continua pareado."
)
FRASE_JA_NO_AR = "Este controle já está conectado."
FRASE_SEM_O_KERNEL = (
    "Não consegui ver se o sistema enxerga este controle, então ele ficou como estava."
)

Executar = Callable[[Sequence[str]], "str | None"]


@dataclass(frozen=True)
class Resultado:
    estado: str
    porque: str
    endereco: str = ""

    @property
    def caiu(self) -> bool:
        return self.estado in (ESTADO_DESCONECTOU, ESTADO_JA_ESTAVA_FORA)


def mascarar(mac: str) -> str:
    return _formas.mascarar_endereco(mac) or _formas.mascarar(mac)


def _normalizar(mac: str) -> str | None:
    limpo = mac.replace(":", "").replace("-", "").strip().lower()
    if len(limpo) != 12 or any(c not in "0123456789abcdef" for c in limpo):
        return None
    return "_".join(limpo[i : i + 2] for i in range(0, 12, 2)).upper()


def _leitor(executar: Executar | None) -> bluez_dbus.LeitorDoBluez:
    return bluez_dbus.dono() if executar is None else bluez_dbus.pelo_executor(executar)


def _candidatos(leitor: bluez_dbus.LeitorDoBluez, mac: str) -> tuple[str, ...]:
    alvo = _normalizar(mac)
    if alvo is None:
        return ()
    return leitor.caminhos_para_conectar(alvo.replace("_", ":").lower()) or ()


def _caminho(leitor: bluez_dbus.LeitorDoBluez, mac: str) -> str | None:
    candidatos = _candidatos(leitor, mac)
    return candidatos[0] if candidatos else None


def _conectado(leitor: bluez_dbus.LeitorDoBluez, caminho: str) -> bool | None:
    return bluez_dbus.como_booleano(
        leitor.propriedade(caminho, bluez_dbus.APARELHO, "Connected")
    )


def caminho_do_controle(mac: str, *, executar: Executar | None = None) -> str | None:
    return _caminho(_leitor(executar), mac)


def esta_conectado(mac: str, *, executar: Executar | None = None) -> bool | None:
    leitor = _leitor(executar)
    caminho = _caminho(leitor, mac)
    return None if caminho is None else _conectado(leitor, caminho)


def tem_hid_no_kernel(mac: str) -> bool | None:
    com_hid = conexao_zumbi.quem_tem_hid()
    if com_hid is None:
        return None
    alvo = _normalizar(mac)
    limpo = conexao_zumbi.mac_limpo(alvo.replace("_", ":")) if alvo else None
    return limpo is not None and limpo in com_hid


def desconectar(mac: str, *, executar: Executar | None = None) -> Resultado:
    mascara = mascarar(mac)
    caminho = caminho_do_controle(mac, executar=executar)
    if caminho is None:
        logger.info("reconexao_sem_alvo_no_bluez", endereco=mascara)
        return Resultado(ESTADO_SEM_ALVO, FRASE_SEM_ALVO, mascara)

    leitor = _leitor(executar)
    if esta_conectado(mac, executar=executar) is False:
        logger.info("reconexao_ja_estava_fora", endereco=mascara)
        return Resultado(ESTADO_JA_ESTAVA_FORA, FRASE_JA_ESTAVA_FORA, mascara)

    if not leitor.desconectar(caminho, quem=QUEM).feita:
        logger.warning("reconexao_disconnect_nao_deu", endereco=mascara)
        return Resultado(ESTADO_NAO_DEU, FRASE_NAO_DEU, mascara)
    logger.info("reconexao_disconnect_pedido", endereco=mascara)
    return Resultado(ESTADO_DESCONECTOU, FRASE_DESCONECTOU, mascara)


def _modalias_dos_dualsense() -> tuple[str, ...]:
    from hefesto_dualsense4unix.broker.hidraw_broker import PHYS_PRODUCTS, PHYS_VENDOR

    return tuple(f"v{PHYS_VENDOR:04X}p{pid:04X}" for pid in sorted(PHYS_PRODUCTS))


def _juntar_o_conectado(
    antes: bool | None, novo: bool | None
) -> bool | None:
    if antes is True or novo is True:
        return True
    return None if antes is None or novo is None else False


def dualsenses_do_radio(
    *, executar: Executar | None = None
) -> list[tuple[str, bool | None]]:
    leitor = _leitor(executar)
    achados: dict[str, bool | None] = {}
    for caminho in leitor.caminhos() or ():
        mac = bluez_dbus.endereco_do_aparelho(caminho)
        if mac is None:
            continue
        modalias = leitor.propriedade(caminho, bluez_dbus.APARELHO, "Modalias")
        if not isinstance(modalias, str) or not any(
            par.upper() in modalias.upper() for par in _modalias_dos_dualsense()
        ):
            continue
        conectado = _conectado(leitor, caminho)
        achados[mac] = _juntar_o_conectado(achados.get(mac, False), conectado)
    return list(achados.items())


def _conectou(leitor: bluez_dbus.LeitorDoBluez, caminho: str) -> bool:
    escrita = leitor.conectar(caminho, quem=QUEM)
    return escrita.feita or (
        bluez_dbus.motivo_do_connect(escrita) == bluez_dbus.MOTIVO_JA_CONECTADO)


def reconectar(mac: str, *, executar: Executar | None = None) -> Resultado:
    from hefesto_dualsense4unix.integrations.diario_do_radio import TravaOcupadaError

    mascara = mascarar(mac)
    leitor = _leitor(executar)
    candidatos = _candidatos(leitor, mac)
    if not candidatos:
        logger.info("reconexao_sem_alvo_no_bluez", endereco=mascara)
        return Resultado(ESTADO_SEM_ALVO, FRASE_SEM_ALVO, mascara)

    try:
        with bluez_dbus.na_trava(QUEM):
            com_hid = tem_hid_no_kernel(mac)
            if com_hid:
                logger.info("reconexao_elo_vivo_preservado", endereco=mascara)
                return Resultado(ESTADO_JA_NO_AR, FRASE_JA_NO_AR, mascara)
            if esta_conectado(mac, executar=executar) is not False:
                if com_hid is None:
                    logger.info("reconexao_sem_o_kernel_elo_preservado", endereco=mascara)
                    return Resultado(ESTADO_NAO_DEU, FRASE_SEM_O_KERNEL, mascara)
                if not leitor.desconectar(candidatos[0], quem=QUEM).feita:
                    logger.warning("reconexao_disconnect_nao_deu", endereco=mascara)
                    return Resultado(ESTADO_NAO_DEU, FRASE_NAO_DEU, mascara)
                logger.info("reconexao_elo_morto_derrubado", endereco=mascara)
            voltou = any(_conectou(leitor, candidato) for candidato in candidatos)
    except TravaOcupadaError:
        logger.warning("reconexao_trava_ocupada", endereco=mascara)
        return Resultado(ESTADO_NAO_DEU, FRASE_NAO_DEU, mascara)
    if not voltou:
        logger.info("reconexao_connect_recusado", endereco=mascara)
        return Resultado(ESTADO_SO_O_PS, FRASE_SO_O_PS, mascara)
    logger.info("reconexao_voltou_pelo_radio", endereco=mascara)
    return Resultado(ESTADO_VOLTOU, FRASE_VOLTOU, mascara)


__all__ = [
    "ESTADO_DESCONECTOU",
    "ESTADO_JA_ESTAVA_FORA",
    "ESTADO_JA_NO_AR",
    "ESTADO_NAO_DEU",
    "ESTADO_SEM_ALVO",
    "ESTADO_SO_O_PS",
    "ESTADO_VOLTOU",
    "FRASE_DESCONECTOU",
    "FRASE_JA_ESTAVA_FORA",
    "FRASE_JA_NO_AR",
    "FRASE_NAO_DEU",
    "FRASE_SEM_ALVO",
    "FRASE_SEM_O_KERNEL",
    "QUEM",
    "RADIO_DE_VERDADE_NA_SUITE",
    "Resultado",
    "caminho_do_controle",
    "desconectar",
    "dualsenses_do_radio",
    "esta_conectado",
    "mascarar",
    "tem_hid_no_kernel",
]
