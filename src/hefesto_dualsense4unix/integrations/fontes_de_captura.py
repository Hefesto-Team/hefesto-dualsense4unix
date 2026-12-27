from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

MARCADORES_DUALSENSE: tuple[str, ...] = (
    "wireless_controller",
    "wireless controller",
    "dualsense",
)

PREFIXO_SOURCE_PONTE_BT = "hefesto_dualsense_bt_"

PREFIXO_SOURCE_CANAL_DO_MIC = "hefesto_mic_"

PREFIXO_SOURCE_VOZ_FILTRADA = "hefesto_mic_voz_"

PREFIXO_SOURCE_DA_CONVERSA = "hefesto_mic_conversa_"

MIN_HEX_SUFIXO_BT = 6


@dataclass(frozen=True)
class CasamentoUSB:
    por_uniq: dict[str, str] = field(default_factory=dict)
    por_no: dict[str, str] = field(default_factory=dict)

    def casar(self, nomes: list[str], uniq: str) -> str | None:
        meu = self.por_uniq.get(uniq, "")
        if not meu:
            return None
        candidatos = sorted(n for n in nomes if self.por_no.get(n, "") == meu)
        return candidatos[0] if candidatos else None

    def veta(self, nome: str, uniq: str) -> bool:
        do_no = self.por_no.get(nome, "")
        if not do_no:
            return False
        return do_no != self.por_uniq.get(uniq, "")


def fontes_dualsense(saida_pactl: str) -> list[str]:
    out: list[str] = []
    for linha in saida_pactl.splitlines():
        partes = linha.split("\t")
        if len(partes) < 2:
            continue
        nome = partes[1].strip()
        alvo = nome.lower()
        if alvo.endswith(".monitor"):
            continue
        if (
            sufixo_da_voz_filtrada(nome)
            or sufixo_do_canal_do_mic(nome)
            or any(marca in alvo for marca in MARCADORES_DUALSENSE)
        ):
            out.append(nome)
    return out


def fontes_nativas(saida_pactl: str) -> list[str]:
    return sem_os_nos_nossos(fontes_dualsense(saida_pactl))


def sem_os_nos_nossos(fontes: list[str]) -> list[str]:
    nossos = (PREFIXO_SOURCE_PONTE_BT, PREFIXO_SOURCE_CANAL_DO_MIC)
    return [nome for nome in fontes if not nome.lower().startswith(nossos)]


def sinks_dualsense(saida_pactl: str) -> list[str]:
    out: list[str] = []
    for linha in saida_pactl.splitlines():
        partes = linha.split("\t")
        if len(partes) < 2:
            continue
        nome = partes[1].strip()
        alvo = nome.lower()
        if alvo.endswith(".monitor") or alvo.startswith("alsa_input."):
            continue
        if any(marca in alvo for marca in MARCADORES_DUALSENSE):
            out.append(nome)
    return out


def escolher_fonte(
    fontes: list[str],
    uniq: str,
    uniqs_com_audio: list[str],
    usb: CasamentoUSB | None = None,
) -> str | None:
    return _escolher(fontes, uniq, uniqs_com_audio, usb, _A_VOZ_ANTES)


def escolher_fonte_crua(
    fontes: list[str],
    uniq: str,
    uniqs_com_audio: list[str],
    usb: CasamentoUSB | None = None,
) -> str | None:
    return _escolher(fontes, uniq, uniqs_com_audio, usb, _O_CRU_ANTES)


def _escolher(
    fontes: list[str],
    uniq: str,
    uniqs_com_audio: list[str],
    usb: CasamentoUSB | None,
    ordem: tuple[Callable[[str], str], ...],
) -> str | None:
    alvo = so_hex(uniq)
    if alvo:
        for sufixo in ordem:
            for fonte in fontes:
                if identidade_e_do_controle(sufixo(fonte), uniq, forma_velha=False):
                    return fonte
        for fonte in fontes:
            if fonte.lower().startswith("bluez") and alvo in so_hex(fonte):
                return fonte
        for fonte in fontes:
            if identidade_e_do_controle(
                sufixo_da_ponte_bt(fonte), uniq, forma_velha=False
            ):
                return fonte
        for fonte in fontes:
            if identidade_e_do_controle(identidade_no_nome(fonte), uniq) and not (
                fonte.lower().startswith("bluez")
            ):
                return fonte
    sem_nome_alheio = [f for f in fontes if not e_de_outro_controle(f, uniq)]
    if usb is not None:
        casada = usb.casar(sem_nome_alheio, uniq)
        if casada is not None:
            return casada
    if len(fontes) == 1 and len(uniqs_com_audio) == 1 and uniqs_com_audio[0] == uniq:
        if usb is not None and usb.veta(fontes[0], uniq):
            return None
        if not sem_nome_alheio:
            return None
        return fontes[0]
    return None


def escolher_sink(
    sinks: list[str],
    uniq: str,
    uniqs_com_audio: list[str],
    usb: CasamentoUSB | None = None,
) -> str | None:
    return escolher_fonte(sinks, uniq, uniqs_com_audio, usb)


def marca_na_forma(texto: str) -> str:
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
        LETRAS_DA_MARCA_DO_APARELHO,
        PREFIXO_DA_MARCA_DO_APARELHO,
        TAMANHO_DA_MARCA_DO_APARELHO,
    )

    alta = texto.upper()
    if not alta.startswith(PREFIXO_DA_MARCA_DO_APARELHO):
        return ""
    letras = alta[len(PREFIXO_DA_MARCA_DO_APARELHO) :]
    if len(letras) != TAMANHO_DA_MARCA_DO_APARELHO or any(
        ch not in LETRAS_DA_MARCA_DO_APARELHO for ch in letras
    ):
        return ""
    return alta


def identidade_depois_do_prefixo(nome: str, prefixo: str) -> str:
    if not nome.lower().startswith(prefixo):
        return ""
    resto = nome[len(prefixo) :]
    marca = marca_na_forma(resto)
    if marca:
        return marca
    baixa = resto.lower()
    if len(baixa) < MIN_HEX_SUFIXO_BT or so_hex(baixa) != baixa:
        return ""
    return baixa


def sufixo_da_ponte_bt(fonte: str) -> str:
    return identidade_depois_do_prefixo(fonte, PREFIXO_SOURCE_PONTE_BT)


def sufixo_do_canal_do_mic(fonte: str) -> str:
    return identidade_depois_do_prefixo(fonte, PREFIXO_SOURCE_CANAL_DO_MIC)


def sufixo_da_voz_filtrada(fonte: str) -> str:
    return identidade_depois_do_prefixo(fonte, PREFIXO_SOURCE_VOZ_FILTRADA)


_A_VOZ_ANTES: tuple[Callable[[str], str], ...] = (sufixo_da_voz_filtrada, sufixo_do_canal_do_mic)

_O_CRU_ANTES: tuple[Callable[[str], str], ...] = (sufixo_do_canal_do_mic, sufixo_da_voz_filtrada)


def fonte_crua_da_voz(fonte: str) -> str:
    marca = sufixo_da_voz_filtrada(fonte)
    return f"{PREFIXO_SOURCE_CANAL_DO_MIC}{marca}" if marca else fonte


_OCTETOS_DE_UM_MAC = 6


def _mac_no_nome_bluez(fonte: str) -> str:
    baixa = fonte.lower()
    if not baixa.startswith("bluez"):
        return ""
    for pedaco in baixa.split("."):
        octetos = pedaco.replace(":", "_").split("_")
        if len(octetos) != _OCTETOS_DE_UM_MAC:
            continue
        if all(len(o) == 2 and so_hex(o) == o for o in octetos):
            return "".join(octetos)
    return ""


def identidade_no_nome(fonte: str) -> str:
    return (
        sufixo_da_voz_filtrada(fonte)
        or sufixo_do_canal_do_mic(fonte)
        or sufixo_da_ponte_bt(fonte)
        or _mac_no_nome_bluez(fonte)
    )


def identidade_e_do_controle(
    identidade: str, uniq: str, *, forma_velha: bool = True
) -> bool:
    if not identidade:
        return False
    if marca_na_forma(identidade):
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            marca_do_aparelho,
        )

        return marca_do_aparelho(uniq) == identidade
    if not forma_velha:
        return False
    alvo = so_hex(uniq)
    return bool(alvo) and alvo.endswith(identidade.lower())


def e_de_outro_controle(fonte: str, uniq: str) -> bool:
    identidade = identidade_no_nome(fonte)
    if not identidade:
        return False
    return not identidade_e_do_controle(identidade, uniq)


def so_hex(valor: str) -> str:
    return "".join(ch for ch in valor.lower() if ch in "0123456789abcdef")


__all__ = [
    "MARCADORES_DUALSENSE",
    "MIN_HEX_SUFIXO_BT",
    "PREFIXO_SOURCE_CANAL_DO_MIC",
    "PREFIXO_SOURCE_DA_CONVERSA",
    "PREFIXO_SOURCE_PONTE_BT",
    "PREFIXO_SOURCE_VOZ_FILTRADA",
    "CasamentoUSB",
    "e_de_outro_controle",
    "escolher_fonte",
    "escolher_fonte_crua",
    "escolher_sink",
    "fonte_crua_da_voz",
    "fontes_dualsense",
    "identidade_depois_do_prefixo",
    "identidade_e_do_controle",
    "identidade_no_nome",
    "marca_na_forma",
    "sem_os_nos_nossos",
    "sinks_dualsense",
    "so_hex",
    "sufixo_da_ponte_bt",
    "sufixo_da_voz_filtrada",
    "sufixo_do_canal_do_mic",
]
