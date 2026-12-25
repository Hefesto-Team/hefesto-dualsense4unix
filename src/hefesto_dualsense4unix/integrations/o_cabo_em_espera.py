from __future__ import annotations

import os
import re
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.core import formas_do_endereco as _formas
from hefesto_dualsense4unix.core.numeros_da_sony import (
    PID_DUALSENSE_EDGE_TEXTO,
    PID_DUALSENSE_TEXTO,
    VID_SONY_TEXTO,
)
from hefesto_dualsense4unix.integrations import pad_usb
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

RAIZ_DO_BARRAMENTO_HID = "/sys/bus/hid/devices"

NOME_DA_REGRA = "85-hefesto-o-cabo-assume.rules"
REGRAS_QUE_RELIGAM: tuple[str, ...] = (
    f"/etc/udev/rules.d/{NOME_DA_REGRA}",
    f"/usr/lib/udev/rules.d/{NOME_DA_REGRA}",
    f"/lib/udev/rules.d/{NOME_DA_REGRA}",
)

_FORMA_DO_CABO = re.compile(
    rf"^0003:{VID_SONY_TEXTO.upper()}:({PID_DUALSENSE_TEXTO.upper()}|{PID_DUALSENSE_EDGE_TEXTO.upper()})"
    r"\.[0-9A-F]{4,}$"
)

_RE_HID_UNIQ = re.compile(r"^HID_UNIQ=(.*)$", re.MULTILINE)

CARGA_DE_FORA = frozenset({"carregando", "cheio", "fora_de_faixa", "erro"})

CARGA_PELO_NUCLEO = {"Charging": "carregando", "Full": "cheio", "Discharging": "descarregando"}

FIM_DO_DIARIO_DO_NUCLEO_BYTES = 16384

ESPERA_PARA_SER_ORFAO_S = 5.0

JANELA_DO_PAR_PELA_CARGA_S = 60.0

TETO_POR_CONTROLE_S = 120.0

ESPERA_DEPOIS_DA_RECUSA_S = 5.0
RECUSAS_ANTES_DE_DESISTIR = 5

REOLHAR_QUEM_ESPERA_S = 30.0
REOLHAR_O_MODO_NATIVO_S = 5.0

MOTIVO_MODO_NATIVO = "o Modo Nativo segura o controle no rádio"
MOTIVO_SEM_A_REGRA = "falta a regra que religa o cabo"
MOTIVO_SEM_GEMEO = "o gêmeo deste cabo não é um controle do rádio na mesa"
MOTIVO_JA_DERRUBADO = "o rádio deste controle já foi derrubado há pouco"
MOTIVO_SEM_ENDERECO = "o driver não leu endereço deste cabo: não há gêmeo no rádio"
MOTIVO_O_RADIO_NAO_SOLTOU = "o BlueZ não soltou o rádio deste controle"

_PORQUE_DA_TELA: dict[str, str] = {
    MOTIVO_MODO_NATIVO: "modo_nativo",
    MOTIVO_SEM_A_REGRA: "sem_a_regra",
    MOTIVO_SEM_GEMEO: "sem_gemeo",
    MOTIVO_JA_DERRUBADO: "ja_derrubado",
    MOTIVO_SEM_ENDERECO: "sem_endereco",
    MOTIVO_O_RADIO_NAO_SOLTOU: "o_radio_nao_soltou",
}

QUEM = "o-cabo-assume"


@dataclass(frozen=True)
class CaboEmEspera:
    instancia: str
    uniq: str | None = None


@dataclass(frozen=True)
class FalhaDeEnumeracao:
    quando: float
    porta: str = ""


@dataclass(frozen=True)
class Decisao:
    par: str | None = None
    fonte: str = ""
    motivo: str = ""
    desistir: bool = False


def mac_de_12(valor: object) -> str | None:
    if not isinstance(valor, str):
        return None
    hexa = re.sub(r"[^0-9a-fA-F]", "", valor).lower()
    return hexa if len(hexa) == 12 else None


def mac_com_dois_pontos(uniq: str) -> str:
    return ":".join(uniq[i : i + 2] for i in range(0, 12, 2))


def mascarar(uniq: str | None) -> str | None:
    if not uniq:
        return None
    mascarado = _formas.mascarar_endereco(uniq)
    if mascarado is None:
        return _formas.mascarar(uniq)
    return mascarado.replace(":", "")


def cabos_em_espera(raiz: str | os.PathLike[str] | None = None) -> list[CaboEmEspera]:
    base = Path(RAIZ_DO_BARRAMENTO_HID if raiz is None else raiz)
    try:
        nomes = sorted(os.listdir(base))
    except OSError:
        return []
    achados: list[CaboEmEspera] = []
    for nome in nomes:
        if not _FORMA_DO_CABO.match(nome):
            continue
        caminho = base / nome
        if (caminho / "driver").exists():
            continue
        real = os.path.realpath(caminho)
        if "/devices/virtual/" in real or pad_usb.e_pad_nosso(real):
            continue
        achados.append(CaboEmEspera(instancia=nome, uniq=_uniq_do_hid(caminho)))
    return achados


def _uniq_do_hid(caminho: Path) -> str | None:
    try:
        texto = (caminho / "uevent").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    achou = _RE_HID_UNIQ.search(texto)
    return achou.group(1).strip() if achou else ""


def falhas_de_enumeracao(
    agora: float, *, relogio: Callable[[], float] = time.time
) -> list[FalhaDeEnumeracao]:
    from hefesto_dualsense4unix.integrations import diario_do_usb
    from hefesto_dualsense4unix.integrations import exame_da_mesa as exame

    log = exame.log_do_kernel_watch()
    if log is None:
        return []
    try:
        with open(log, "rb") as arquivo:
            cortado = max(0, arquivo.seek(0, os.SEEK_END) - FIM_DO_DIARIO_DO_NUCLEO_BYTES)
            arquivo.seek(cortado)
            linhas = arquivo.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return []
    if cortado:
        del linhas[:1]
    hoje = relogio()
    falhas: list[FalhaDeEnumeracao] = []
    for linha in linhas:
        carimbo, tag, mensagem = linha.partition(f" {exame.TAG_DO_STORM} ")
        if not tag:
            continue
        lido = diario_do_usb.carimbo_do_kernel(carimbo)
        if lido is None:
            continue
        idade = hoje - lido
        if abs(idade) > 2 * JANELA_DO_PAR_PELA_CARGA_S:
            continue
        porta = exame.porta_do_evento(mensagem)
        if porta and exame.aparelho_da_porta(porta, raiz_usb=exame.RAIZ_USB).presente:
            continue
        falhas.append(FalhaDeEnumeracao(quando=agora - idade, porta=porta))
    return falhas


def impedimentos_da_troca(regras: Iterable[str] | None = None) -> list[str]:
    alvos = REGRAS_QUE_RELIGAM if regras is None else regras
    if any(Path(regra).exists() for regra in alvos):
        return []
    from hefesto_dualsense4unix.utils.repo_files import como_atualizar_esta_instalacao

    return [
        f"a regra que religa o cabo ({NOME_DA_REGRA}) não está instalada — sem a regra "
        f"o controle ficaria sem rádio e sem cabo; {como_atualizar_esta_instalacao()}"
    ]


def derrubar_o_radio(uniq: str, leitor: Any = None) -> tuple[bool, str]:
    if leitor is None:
        from hefesto_dualsense4unix.integrations import bluez_dbus

        leitor = bluez_dbus.dono()
    try:
        aparelhos = leitor.aparelhos()
    except Exception as erro:
        return False, f"o BlueZ não respondeu: {erro}"
    if aparelhos is None:
        return False, "não deu para perguntar ao BlueZ"
    endereco = mac_com_dois_pontos(uniq)
    ligados = [a for a in aparelhos if a.endereco == endereco and a.conectado]
    if not ligados:
        return False, "o BlueZ não tem este controle conectado"
    motivos: list[str] = []
    feito = False
    for aparelho in ligados:
        try:
            escrita = leitor.desconectar(aparelho.caminho, quem=QUEM)
        except Exception as erro:
            motivos.append(str(erro))
            continue
        if escrita.feita:
            feito = True
        else:
            motivos.append(escrita.mensagem or escrita.erro or "o BlueZ recusou")
    return feito, "; ".join(motivos)


@dataclass
class VigiaDoCabo:
    visto_em: dict[str, float] = field(default_factory=dict)
    resolvidos: set[str] = field(default_factory=set)
    carga_de_fora_desde: dict[str, float | None] = field(default_factory=dict)
    derrubado_em: dict[str, float] = field(default_factory=dict)
    avisados: set[str] = field(default_factory=set)
    ultima_olhada: float | None = None
    recusas: dict[str, int] = field(default_factory=dict)
    tentar_de_novo_em: dict[str, float] = field(default_factory=dict)
    motivos: dict[str, str] = field(default_factory=dict)
    reolhar_em: dict[str, float] = field(default_factory=dict)
    _cargas_vistas: dict[str, str | None] = field(default_factory=dict)

    def observar_a_carga(self, no_radio: Mapping[str, str | None], agora: float) -> None:
        for uniq, estado in no_radio.items():
            de_fora = estado in CARGA_DE_FORA
            if not de_fora:
                self.carga_de_fora_desde.pop(uniq, None)
            elif uniq not in self.carga_de_fora_desde:
                anterior = self._cargas_vistas.get(uniq, "nunca visto")
                self.carga_de_fora_desde[uniq] = agora if anterior == "descarregando" else None
            self._cargas_vistas[uniq] = estado
        for uniq in [u for u in self._cargas_vistas if u not in no_radio]:
            self._cargas_vistas.pop(uniq, None)
            self.carga_de_fora_desde.pop(uniq, None)

    def carregou_ha_pouco(self, agora: float) -> bool:
        return any(
            desde is not None and agora - desde <= JANELA_DO_PAR_PELA_CARGA_S
            for desde in self.carga_de_fora_desde.values()
        )

    def quem_carrega_sem_subir(
        self,
        falhas: Iterable[FalhaDeEnumeracao],
        no_radio: Mapping[str, str | None],
        agora: float,
    ) -> list[tuple[str, FalhaDeEnumeracao]]:
        vistas = list(falhas)
        achados: list[tuple[str, FalhaDeEnumeracao]] = []
        portas: set[str] = set()
        for uniq, desde in self.carga_de_fora_desde.items():
            if desde is None or uniq not in no_radio:
                continue
            if agora - self.derrubado_em.get(uniq, float("-inf")) < TETO_POR_CONTROLE_S:
                continue
            perto = [f for f in vistas if abs(f.quando - desde) <= JANELA_DO_PAR_PELA_CARGA_S]
            if perto:
                portas.update(falha.porta for falha in perto)
                _, i = min((abs(falha.quando - desde), i) for i, falha in enumerate(perto))
                achados.append((uniq, perto[i]))
        if len(achados) > len(portas):
            return []
        for uniq, _falha in achados:
            self.carga_de_fora_desde[uniq] = None
        return achados

    def observar_os_cabos(self, cabos: Iterable[CaboEmEspera], agora: float) -> list[CaboEmEspera]:
        vivos = {cabo.instancia: cabo for cabo in cabos}
        self.ultima_olhada = agora
        for instancia in [i for i in self.visto_em if i not in vivos]:
            self.visto_em.pop(instancia, None)
            self.resolvidos.discard(instancia)
            self.recusas.pop(instancia, None)
            self.tentar_de_novo_em.pop(instancia, None)
            self.motivos.pop(instancia, None)
            self.reolhar_em.pop(instancia, None)
        pendentes: list[CaboEmEspera] = []
        for instancia, cabo in vivos.items():
            self.visto_em.setdefault(instancia, agora)
            if instancia in self.resolvidos:
                continue
            if agora < self.tentar_de_novo_em.get(instancia, float("-inf")):
                continue
            pendentes.append(cabo)
        return pendentes

    def quer_olhar_de_novo(self, agora: float) -> bool:
        desde = self.ultima_olhada
        if desde is None:
            return False
        return any(
            instancia not in self.resolvidos
            and desde < visto + ESPERA_PARA_SER_ORFAO_S <= agora
            for instancia, visto in self.visto_em.items()
        ) or any(
            instancia not in self.resolvidos and desde < quando <= agora
            for prazos in (self.tentar_de_novo_em, self.reolhar_em)
            for instancia, quando in prazos.items()
        )

    def decidir(
        self,
        cabo: CaboEmEspera,
        *,
        no_radio: Mapping[str, str | None],
        agora: float,
    ) -> Decisao:
        maduro = agora - self.visto_em.get(cabo.instancia, agora) >= ESPERA_PARA_SER_ORFAO_S
        if cabo.uniq is not None:
            endereco = mac_de_12(cabo.uniq)
            if endereco is None:
                if not maduro:
                    return Decisao(motivo="a probe do cabo ainda pode estar correndo")
                return Decisao(motivo=MOTIVO_SEM_ENDERECO, desistir=True)
            if endereco not in no_radio:
                return Decisao(motivo=MOTIVO_SEM_GEMEO, desistir=True)
            return self._com_teto(Decisao(par=endereco, fonte="hid_uniq_do_cabo"), agora)
        if not maduro:
            return Decisao(motivo="sem o endereço do cabo, ele espera ficar órfão")
        visto = self.visto_em.get(cabo.instancia, agora)
        candidatos = [
            uniq
            for uniq, desde in self.carga_de_fora_desde.items()
            if uniq in no_radio
            and desde is not None
            and abs(desde - visto) <= JANELA_DO_PAR_PELA_CARGA_S
        ]
        if len(candidatos) != 1:
            return Decisao(
                motivo=(
                    "sem o endereço do cabo, e a borda da carga aponta "
                    f"{len(candidatos)} controles no rádio"
                ),
                desistir=True,
            )
        return self._com_teto(Decisao(par=candidatos[0], fonte="borda_da_carga"), agora)

    def _com_teto(self, decisao: Decisao, agora: float) -> Decisao:
        par = decisao.par
        ultima = self.derrubado_em.get(par, float("-inf")) if par is not None else None
        if ultima is not None and agora - ultima < TETO_POR_CONTROLE_S:
            return Decisao(motivo=MOTIVO_JA_DERRUBADO, desistir=True)
        return decisao

    def resolver(self, instancia: str) -> None:
        self.resolvidos.add(instancia)
        self.motivos.pop(instancia, None)
        self.reolhar_em.pop(instancia, None)

    def adiar(self, instancia: str, motivo: str, agora: float) -> None:
        self.motivos[instancia] = motivo
        espera = (
            REOLHAR_O_MODO_NATIVO_S if motivo == MOTIVO_MODO_NATIVO else REOLHAR_QUEM_ESPERA_S
        )
        self.reolhar_em[instancia] = agora + espera

    def recusado(self, instancia: str, agora: float) -> bool:
        vezes = self.recusas.get(instancia, 0) + 1
        self.recusas[instancia] = vezes
        if vezes >= RECUSAS_ANTES_DE_DESISTIR:
            self.resolvidos.add(instancia)
            self.tentar_de_novo_em.pop(instancia, None)
            self.motivos[instancia] = MOTIVO_O_RADIO_NAO_SOLTOU
            return False
        self.resolvidos.discard(instancia)
        self.tentar_de_novo_em[instancia] = agora + ESPERA_DEPOIS_DA_RECUSA_S
        return True

    def esperando(self) -> dict[str, str]:
        return dict(self.motivos)

    def para_a_tela(self) -> list[dict[str, str]]:
        return [
            {"instancia": instancia, "motivo": _PORQUE_DA_TELA.get(motivo, "")}
            for instancia, motivo in sorted(self.motivos.items())
        ]

    def derrubou(self, uniq: str, agora: float) -> None:
        self.derrubado_em[uniq] = agora

    def observar_quem_esta_no_cabo(self, no_cabo: Iterable[str]) -> None:
        for uniq in no_cabo:
            self.derrubado_em.pop(uniq, None)

    def primeira_vez(self, frase: str) -> bool:
        if frase in self.avisados:
            return False
        self.avisados.add(frase)
        return True


__all__ = [
    "CARGA_DE_FORA",
    "CARGA_PELO_NUCLEO",
    "ESPERA_DEPOIS_DA_RECUSA_S",
    "ESPERA_PARA_SER_ORFAO_S",
    "JANELA_DO_PAR_PELA_CARGA_S",
    "MOTIVO_JA_DERRUBADO",
    "MOTIVO_MODO_NATIVO",
    "MOTIVO_O_RADIO_NAO_SOLTOU",
    "MOTIVO_SEM_A_REGRA",
    "MOTIVO_SEM_ENDERECO",
    "MOTIVO_SEM_GEMEO",
    "NOME_DA_REGRA",
    "RAIZ_DO_BARRAMENTO_HID",
    "RECUSAS_ANTES_DE_DESISTIR",
    "REGRAS_QUE_RELIGAM",
    "REOLHAR_O_MODO_NATIVO_S",
    "REOLHAR_QUEM_ESPERA_S",
    "TETO_POR_CONTROLE_S",
    "CaboEmEspera",
    "Decisao",
    "FalhaDeEnumeracao",
    "VigiaDoCabo",
    "cabos_em_espera",
    "derrubar_o_radio",
    "falhas_de_enumeracao",
    "impedimentos_da_troca",
    "mac_com_dois_pontos",
    "mac_de_12",
    "mascarar",
]
