from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from hefesto_dualsense4unix.integrations.ar_do_adaptador import TIPO_ACL, LeitorDoKernel
from hefesto_dualsense4unix.integrations.usb_pai import RAIZ_HIDRAW
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.repo_files import (
    como_atualizar_esta_instalacao,
    conselho_de_quem_recusou_o_sudo,
)

logger = get_logger(__name__)

SEGUNDOS_PARA_ZUMBI = 20.0

SEGUNDOS_PARA_MUDO = 60.0

JANELA_DO_TETO_S = 600.0

RAIZ_ADAPTADORES = "/sys/class/bluetooth"

PONTE_INSTALADA = "/usr/local/lib/hefesto-dualsense4unix/bt_ponte_privilegiada.sh"

PASTA_DA_REGRA = "/etc/sudoers.d"

_FORMA_MAC = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")

_FORMA_HCI = re.compile(r"^hci[0-9]+$")

def mac_limpo(valor: str | None) -> str | None:
    if not valor:
        return None
    texto = str(valor).strip().lower()
    return texto if _FORMA_MAC.match(texto) else None


_ENDERECOS_DO_VERBO: dict[str, int] = {
    "bonds": 1,
    "renomear": 1,
    "descobrir": 1,
    "esquecer": 2,
    "parear": 2,
    "desconectar": 2,
}


@dataclass(frozen=True)
class PedidoAPonte:
    argv: tuple[str, ...]
    entrada: str
    sonda: tuple[str, ...]


def pedido_a_ponte(
    verbo: str,
    *enderecos: str,
    segundos: int | None = None,
    nome: str | None = None,
    caminho: str = PONTE_INSTALADA,
) -> PedidoAPonte:
    esperados = _ENDERECOS_DO_VERBO.get(verbo)
    if esperados is None:
        raise ValueError(f"a ponte não tem o verbo {verbo!r} com dado pelo stdin")
    limpos = [mac_limpo(endereco) for endereco in enderecos]
    if any(limpo is None for limpo in limpos):
        raise ValueError("o endereço não tem forma de endereço")
    if limpos and len(limpos) != esperados:
        raise ValueError(f"o verbo {verbo} lê {esperados} endereço(s), e vieram {len(limpos)}")
    if (segundos is not None) != (verbo == "descobrir"):
        raise ValueError("só o descobrir leva os segundos, e ele sempre os leva")
    if nome is not None and verbo != "renomear":
        raise ValueError("só o renomear leva o nome novo")
    linha: tuple[str, ...] = (caminho, verbo)
    if segundos is not None:
        linha = (*linha, str(int(segundos)))
    dados = [str(limpo) for limpo in limpos]
    if nome is not None:
        dados.append(nome)
    return PedidoAPonte(
        argv=("sudo", "-n", "--", *linha),
        entrada="".join(f"{dado}\n" for dado in dados),
        sonda=("sudo", "-n", "-l", "--", *linha),
    )


@dataclass(frozen=True)
class LinkDeRadio:
    hci: str
    adaptador: str
    controle: str


@dataclass(frozen=True)
class Veredito:
    suspeitos: tuple[LinkDeRadio, ...] = ()
    zumbis: tuple[LinkDeRadio, ...] = ()
    derrubados: tuple[LinkDeRadio, ...] = ()
    segurados_pelo_teto: tuple[LinkDeRadio, ...] = ()
    impedimentos: tuple[str, ...] = ()
    diario: tuple[str, ...] = ()

    @property
    def agiu(self) -> bool:
        return bool(self.derrubados)


def adaptadores_na_mesa(
    raiz: str | os.PathLike[str] = RAIZ_ADAPTADORES,
    *,
    leitor: LeitorDoKernel | None = None,
) -> dict[str, str]:
    achados: dict[str, str] = {}
    try:
        entradas = sorted(Path(raiz).iterdir())
    except OSError:
        entradas = []
    for entrada in entradas:
        nome = entrada.name
        if not _FORMA_HCI.match(nome):
            continue
        try:
            bruto = (entrada / "address").read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        endereco = mac_limpo(bruto)
        if endereco is not None:
            achados[nome] = endereco
    if achados:
        return achados
    kernel = leitor if leitor is not None else LeitorDoKernel()
    for numero in kernel.adaptadores() or ():
        leitura = kernel.ler(numero)
        if leitura is None or not leitura.ligado:
            continue
        endereco = mac_limpo(leitura.endereco)
        if endereco is not None:
            achados[f"hci{numero}"] = endereco
    return achados


def links_de_pe(
    adaptadores: Mapping[str, str],
    *,
    leitor: LeitorDoKernel | None = None,
) -> tuple[list[LinkDeRadio], list[str]]:
    if not adaptadores:
        return [], ["nenhum adaptador de Bluetooth na mesa"]
    kernel = leitor if leitor is not None else LeitorDoKernel()
    encontrados: list[LinkDeRadio] = []
    impedimentos: list[str] = []
    for hci, endereco_do_adaptador in sorted(adaptadores.items()):
        enlaces = kernel.conexoes(int(hci[3:]))
        if enlaces is None:
            impedimentos.append(f"o kernel não listou as conexões de rádio de {hci}")
            continue
        for enlace in enlaces:
            controle = mac_limpo(enlace.endereco)
            if enlace.tipo != TIPO_ACL or controle is None:
                continue
            encontrados.append(
                LinkDeRadio(hci=hci, adaptador=endereco_do_adaptador, controle=controle)
            )
    return encontrados, impedimentos


def uniqs_com_hid(raiz: str | os.PathLike[str] = RAIZ_HIDRAW) -> set[str]:
    return quem_tem_hid(raiz) or set()


def quem_tem_hid(raiz: str | os.PathLike[str] | None = None) -> set[str] | None:
    achados: set[str] = set()
    try:
        entradas = sorted(Path(RAIZ_HIDRAW if raiz is None else raiz).iterdir())
    except OSError:
        return None
    for entrada in entradas:
        try:
            texto = (entrada / "device" / "uevent").read_text(
                encoding="utf-8", errors="ignore"
            )
        except OSError:
            continue
        for linha in texto.splitlines():
            if not linha.startswith("HID_UNIQ="):
                continue
            endereco = mac_limpo(linha.partition("=")[2])
            if endereco is not None:
                achados.add(endereco)
    return achados


def enderecos_que_o_bluez_conhece(*, executor: object = None) -> set[tuple[str, str]]:
    from hefesto_dualsense4unix.integrations import bluez_dbus

    leitor = (
        bluez_dbus.pela_linha_de_comando(executor)
        if callable(executor)
        else bluez_dbus.dono()
    )
    achados: set[tuple[str, str]] = set()
    for caminho in leitor.caminhos() or ():
        hci = bluez_dbus.hci_do_aparelho(caminho)
        endereco = bluez_dbus.endereco_do_aparelho(caminho)
        if hci is not None and endereco is not None:
            achados.add((hci, endereco))
    return achados


def zumbis(
    links: Iterable[LinkDeRadio],
    uniqs_hid: Iterable[str],
    conhecidos_do_bluez: Iterable[tuple[str, str]],
) -> list[LinkDeRadio]:
    conhecidos = {(hci, endereco) for hci, endereco in conhecidos_do_bluez}
    if not conhecidos:
        return []
    com_hid = set(uniqs_hid)
    achados: list[LinkDeRadio] = []
    for link in links:
        if link.controle in com_hid:
            continue
        if (link.hci, link.controle) in conhecidos:
            continue
        achados.append(link)
    return achados


@dataclass
class PontePrivilegiada:
    caminho: str = PONTE_INSTALADA
    executor: object = None
    pasta_da_regra: str = PASTA_DA_REGRA

    def impedimentos(self) -> list[str]:
        return self.impedimentos_do_pedido(pedido_a_ponte("desconectar", caminho=self.caminho))

    def firma(self) -> tuple[int, int, int, int]:
        return _firma_do_caminho(self.caminho) + _firma_do_caminho(self.pasta_da_regra)

    def impedimentos_do_pedido(self, *pedidos: PedidoAPonte) -> list[str]:
        if self.executor is not None:
            return []
        motivos: list[str] = []
        if not Path(self.caminho).exists():
            motivos.append(
                "a ponte privilegiada não está instalada "
                f"({self.caminho}) — "
                + conselho_de_quem_recusou_o_sudo(
                    como_atualizar_esta_instalacao(),
                    "o controle não muda de adaptador sozinho"
                )
            )
        if shutil.which("sudo") is None:
            motivos.append("o 'sudo' não está nesta máquina")
        elif not all(self._sudo_sem_senha(pedido) for pedido in pedidos):
            motivos.append(
                "o sudo sem senha para a ponte não está no lugar "
                "(/etc/sudoers.d/49-hefesto-bt-ponte) — "
                + conselho_de_quem_recusou_o_sudo(
                    como_atualizar_esta_instalacao(),
                    "o controle não muda de adaptador sozinho"
                )
            )
        return motivos

    def _sudo_sem_senha(self, pedido: PedidoAPonte) -> bool:
        try:
            resultado = subprocess.run(
                list(pedido.sonda),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        return resultado.returncode == 0

    def desconectar(self, link: LinkDeRadio) -> tuple[bool, str]:
        try:
            pedido = pedido_a_ponte(
                "desconectar", link.adaptador, link.controle, caminho=self.caminho
            )
        except ValueError as erro:
            return False, str(erro)
        correr = self.executor
        if callable(correr):
            return correr(pedido)  # type: ignore[no-any-return]
        try:
            resultado = subprocess.run(
                list(pedido.argv),
                input=pedido.entrada,
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as erro:
            return False, f"a ponte não respondeu: {erro}"
        if resultado.returncode == 0:
            return True, ""
        return False, (resultado.stderr or "").strip() or f"a ponte saiu com {resultado.returncode}"


def _firma_do_caminho(caminho: str) -> tuple[int, int]:
    try:
        estado = os.stat(caminho)
    except OSError as erro:
        return 0, erro.errno or 0
    return estado.st_ino, estado.st_ctime_ns


@dataclass
class VigiaDeZumbis:
    ponte: PontePrivilegiada = field(default_factory=PontePrivilegiada)
    segundos_para_zumbi: float = SEGUNDOS_PARA_ZUMBI
    janela_do_teto_s: float = JANELA_DO_TETO_S
    segundos_para_mudo: float = SEGUNDOS_PARA_MUDO
    _desde: dict[tuple[str, str], float] = field(default_factory=dict, init=False)
    _ultima_derrubada: dict[str, float] = field(default_factory=dict, init=False)
    _maduros_perguntados: set[tuple[str, str]] = field(default_factory=set, init=False)
    _firma_perguntada: object = field(default=None, init=False)
    _impedimentos_da_ponte: list[str] = field(default_factory=list, init=False)

    def _impedimentos_lidos(self, maduros: Sequence[LinkDeRadio]) -> list[str]:
        chaves = {(link.hci, link.controle) for link in maduros}
        ler_firma = getattr(self.ponte, "firma", None)
        firma = ler_firma() if callable(ler_firma) else None
        if not chaves <= self._maduros_perguntados or firma != self._firma_perguntada:
            self._impedimentos_da_ponte = list(self.ponte.impedimentos())
            self._firma_perguntada = firma
        self._maduros_perguntados = chaves
        return list(self._impedimentos_da_ponte)

    def observar(
        self,
        agora: float,
        links: Sequence[LinkDeRadio],
        uniqs_hid: Iterable[str],
        conhecidos_do_bluez: Iterable[tuple[str, str]],
        *,
        impedimentos: Sequence[str] = (),
    ) -> Veredito:
        suspeitos = zumbis(links, uniqs_hid, conhecidos_do_bluez)
        chaves_agora = {(link.hci, link.controle) for link in suspeitos}
        for chave in list(self._desde):
            if chave not in chaves_agora:
                del self._desde[chave]
        maduros: list[LinkDeRadio] = []
        for link in suspeitos:
            chave = (link.hci, link.controle)
            comeco = self._desde.setdefault(chave, agora)
            if agora - comeco >= self.segundos_para_zumbi:
                maduros.append(link)

        linhas: list[str] = []
        todos_impedimentos = list(impedimentos)
        if maduros:
            todos_impedimentos.extend(self._impedimentos_lidos(maduros))
        else:
            self._maduros_perguntados = set()
        if maduros and todos_impedimentos:
            for link in maduros:
                linhas.append(
                    f"o controle {link.controle} conectou em {link.hci} e não virou "
                    "controle, e eu NÃO posso curar sozinho: "
                    + "; ".join(todos_impedimentos)
                )
            return Veredito(
                suspeitos=tuple(suspeitos),
                zumbis=tuple(maduros),
                impedimentos=tuple(todos_impedimentos),
                diario=tuple(linhas),
            )

        derrubados: list[LinkDeRadio] = []
        segurados: list[LinkDeRadio] = []
        for link in maduros:
            ultima = self._ultima_derrubada.get(link.controle)
            if ultima is not None and agora - ultima < self.janela_do_teto_s:
                segurados.append(link)
                linhas.append(
                    f"o controle {link.controle} voltou a conectar em {link.hci} sem "
                    "virar controle, e eu já tentei derrubar o link há pouco — não "
                    "insisto, para não alimentar um laço de reconexão. O gesto que "
                    "resta é repareá-lo neste adaptador."
                )
                continue
            agiu, motivo = self.ponte.desconectar(link)
            if agiu:
                self._ultima_derrubada[link.controle] = agora
                self._desde.pop((link.hci, link.controle), None)
                self._maduros_perguntados.discard((link.hci, link.controle))
                derrubados.append(link)
                linhas.append(
                    f"o controle {link.controle} conectou em {link.hci} e não virou "
                    "controle (sem hidraw e sem registro no BlueZ); derrubei o link "
                    "para ele procurar de novo o adaptador onde o pareamento está."
                )
            else:
                linhas.append(
                    f"o controle {link.controle} conectou em {link.hci} e não virou "
                    f"controle, e a tentativa de derrubar o link falhou: {motivo}"
                )
        return Veredito(
            suspeitos=tuple(suspeitos),
            zumbis=tuple(maduros),
            derrubados=tuple(derrubados),
            segurados_pelo_teto=tuple(segurados),
            impedimentos=tuple(impedimentos),
            diario=tuple(linhas),
        )

    def soltar_os_mudos(
        self, agora: float, links: Iterable[LinkDeRadio], mudos: Mapping[str, float]
    ) -> list[str]:
        calados = {
            uniq: segundos
            for uniq, segundos in mudos.items()
            if segundos >= self.segundos_para_mudo
        }
        linhas: list[str] = []
        for link in links:
            segundos = calados.get(link.controle.replace(":", ""))
            ultima = self._ultima_derrubada.get(link.controle)
            if segundos is None or (
                ultima is not None and agora - ultima < self.janela_do_teto_s
            ):
                continue
            agiu, motivo = self.ponte.desconectar(link)
            self._ultima_derrubada[link.controle] = agora
            linhas.append(
                f"o controle {link.controle} ficou {segundos:.0f} s sem mandar nada em "
                f"{link.hci}, com a ligação de pé; "
                + (
                    "derrubei a ligação, e o botão PS conecta de novo."
                    if agiu
                    else f"a tentativa de derrubar a ligação falhou: {motivo}"
                )
            )
        return linhas


def olhar_a_mesa(
    *,
    raiz_adaptadores: str | os.PathLike[str] = RAIZ_ADAPTADORES,
    raiz_hidraw: str | os.PathLike[str] = RAIZ_HIDRAW,
    executor: object = None,
    leitor: LeitorDoKernel | None = None,
) -> tuple[list[LinkDeRadio], set[str], set[tuple[str, str]], list[str]]:
    kernel = leitor if leitor is not None else LeitorDoKernel()
    adaptadores = adaptadores_na_mesa(raiz_adaptadores, leitor=kernel)
    links, impedimentos = links_de_pe(adaptadores, leitor=kernel)
    com_hid = uniqs_com_hid(raiz_hidraw)
    conhecidos = enderecos_que_o_bluez_conhece(executor=executor)
    if not conhecidos and not impedimentos:
        impedimentos = [
            "não consegui perguntar ao BlueZ quais aparelhos ele conhece "
            "(barramento do sistema/bluetoothd) — sem essa leitura eu não acuso "
            "ninguém"
        ]
    return links, com_hid, conhecidos, impedimentos


__all__ = [
    "JANELA_DO_TETO_S",
    "PONTE_INSTALADA",
    "RAIZ_ADAPTADORES",
    "RAIZ_HIDRAW",
    "SEGUNDOS_PARA_MUDO",
    "SEGUNDOS_PARA_ZUMBI",
    "LinkDeRadio",
    "PedidoAPonte",
    "PontePrivilegiada",
    "Veredito",
    "VigiaDeZumbis",
    "adaptadores_na_mesa",
    "enderecos_que_o_bluez_conhece",
    "links_de_pe",
    "mac_limpo",
    "olhar_a_mesa",
    "pedido_a_ponte",
    "quem_tem_hid",
    "uniqs_com_hid",
    "zumbis",
]
