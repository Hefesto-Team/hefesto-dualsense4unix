#!/usr/bin/env python3

from __future__ import annotations

import argparse
import array
import errno
import fcntl
import os
import selectors
import sys
import time
import zlib
from dataclasses import dataclass, field

_AQUI = os.path.dirname(os.path.abspath(__file__))
if _AQUI not in sys.path:
    sys.path.insert(0, _AQUI)

from comum import (
    RADIO,
    Aparelho,
    PortaFechadaError,
    abrir_no_hidraw,
    cabecalho_do_instrumento,
    censo_da_mesa,
    descobrir_aparelhos,
    diagnostico_de_acesso,
    fisicos,
    ler_texto,
    resumo,
    tabela,
    tamanhos_do_descritor,
)

from hefesto_dualsense4unix.core.formas_do_endereco import (
    CARACTERES_PUBLICOS_DO_SERIAL,
)
from hefesto_dualsense4unix.core.formas_do_endereco import mascarar as _mascarar_pelo_dono


FEATURE_COMANDO = 0x80
FEATURE_RESPOSTA = 0x81

FEATURE_FIRMWARE = 0x20

BASE_DO_SERIAL = 1
NUM_DO_SERIAL = 19

TAMANHO_DO_SERIAL = 17

FATIA_DA_COR = slice(4, 6)

MARCA_DE_RESPOSTA_BOA = 2

FAMILIA_DO_FIRMWARE = range(0xF0, 0xF8)

PARES_QUE_DESTROEM = {
    (1, 1): "RESETA o controle",
    (3, 2): "destrava a NVS para escrita",
    (12, 1): "GRAVA calibração de stick na memória não-volátil",
}

_TABELA_DAS_CORES = os.path.join(
    os.path.dirname(os.path.dirname(_AQUI)), "docs", "data", "cores-do-dualsense.csv"
)


def _ler_as_cores(caminho: str = _TABELA_DAS_CORES) -> dict[str, str]:
    import csv

    try:
        with open(caminho, encoding="utf-8") as arquivo:
            linhas = [ln for ln in arquivo if ln.strip() and not ln.startswith("#")]
    except OSError:
        return {}
    fora: dict[str, str] = {}
    for linha in csv.DictReader(linhas):
        codigo = (linha.get("codigo_da_cor") or "").strip().upper()
        if codigo:
            fora.setdefault(codigo, (linha.get("nome") or "").strip())
    return fora


CORES = _ler_as_cores()

SEMENTE_FEATURE_BT = 0xA3

SEMENTE_SET_FEATURE_BT = 0x53

SEMENTES = {
    "set-feature": SEMENTE_SET_FEATURE_BT,
    "feature": SEMENTE_FEATURE_BT,
    "output": 0xA2,
    "input": 0xA1,
}


def conferir_a_semente() -> str:
    try:
        from hefesto_dualsense4unix.core.ds_output_report import BT_FEATURE_CRC_SEED
    except ImportError as erro:
        return f"NÃO CONFERIDA — o pacote não é importável ({erro})"
    if BT_FEATURE_CRC_SEED != SEMENTE_FEATURE_BT:
        raise SystemExit(
            f"ERRO: a semente daqui (0x{SEMENTE_FEATURE_BT:02x}) diverge da do "
            f"pacote (0x{BT_FEATURE_CRC_SEED:02x}). Uma das duas está velha, e "
            "medir com a errada produz alarme convincente e falso."
        )
    return (
        f"0x{SEMENTE_FEATURE_BT:02x}, IGUAL à de "
        "core/ds_output_report.py::BT_FEATURE_CRC_SEED"
    )

_IOC_ESCRITA_E_LEITURA = 3
_IOC_TIPO_HID = ord("H")
_IOC_NR_GETFEATURE = 0x07
_IOC_NR_SETFEATURE = 0x06

SEGUNDOS_DE_ESPERA = 1.0

REPORTS_QUE_PROVAM_VIDA = 3


def _hidiocgfeature(tamanho: int) -> int:
    return (
        (_IOC_ESCRITA_E_LEITURA << 30)
        | (tamanho << 16)
        | (_IOC_TIPO_HID << 8)
        | _IOC_NR_GETFEATURE
    )


def _hidiocsfeature(tamanho: int) -> int:
    return (
        (_IOC_ESCRITA_E_LEITURA << 30)
        | (tamanho << 16)
        | (_IOC_TIPO_HID << 8)
        | _IOC_NR_SETFEATURE
    )


class PayloadRecusadoError(Exception):
    ...


def montar_payload(tamanho: int) -> bytearray:
    buffer = bytearray(tamanho)
    buffer[0] = FEATURE_COMANDO
    buffer[1] = BASE_DO_SERIAL
    buffer[2] = NUM_DO_SERIAL
    return buffer


def conferir_payload(buffer: bytes | bytearray) -> None:
    if len(buffer) < 3:
        raise PayloadRecusadoError(f"payload curto demais: {len(buffer)} bytes")
    if buffer[0] != FEATURE_COMANDO:
        raise PayloadRecusadoError(
            f"byte 0 e 0x{buffer[0]:02x}, tinha de ser 0x{FEATURE_COMANDO:02x}"
        )
    if buffer[1] != BASE_DO_SERIAL:
        raise PayloadRecusadoError(
            f"byte 1 (base) é {buffer[1]}, tinha de ser {BASE_DO_SERIAL}"
        )
    if buffer[2] != NUM_DO_SERIAL:
        raise PayloadRecusadoError(
            f"byte 2 (num) é {buffer[2]}, tinha de ser {NUM_DO_SERIAL}"
        )
    if (buffer[1], buffer[2]) in PARES_QUE_DESTROEM:
        raise PayloadRecusadoError(
            f"o par ({buffer[1]}, {buffer[2]}) "
            f"{PARES_QUE_DESTROEM[(buffer[1], buffer[2])]}"
        )
    sujos = [i for i, b in enumerate(buffer[3:], start=3) if b]
    if sujos:
        raise PayloadRecusadoError(
            f"bytes que tinham de estar zerados vieram sujos: {sujos[:8]}"
        )


def recusar_familia_do_firmware(report_id: int) -> None:
    if report_id in FAMILIA_DO_FIRMWARE:
        raise PayloadRecusadoError(
            f"0x{report_id:02x} está na família do FIRMWARE (0xf0-0xf7). "
            "A decisão D-32 é explícita: ler, nunca escrever."
        )


def sem_o_serial(dados: bytes | bytearray) -> bytes:
    saida = bytearray(dados)
    inicio = 4 + CARACTERES_PUBLICOS_DO_SERIAL
    fim = 4 + TAMANHO_DO_SERIAL
    if len(saida) >= fim and saida[0] == FEATURE_RESPOSTA:
        saida[inicio:fim] = b"#" * (fim - inicio)
    return bytes(saida)


def em_hexadecimal(dados: bytes | bytearray, *, por_linha: int = 16) -> str:
    linhas = []
    for inicio in range(0, len(dados), por_linha):
        pedaco = dados[inicio : inicio + por_linha]
        linhas.append(f"    {inicio:04x}  " + " ".join(f"{b:02x}" for b in pedaco))
    return "\n".join(linhas)


def mascarar(mac: str) -> str:
    return _mascarar_pelo_dono(mac)


def mascarar_serial(serial: str) -> str:
    mascarado = _mascarar_pelo_dono(serial, conhecidos=[serial])
    if mascarado == serial and len(serial) > CARACTERES_PUBLICOS_DO_SERIAL:
        return "#" * len(serial)
    return mascarado


@dataclass
class Resposta:
    report_id: int
    dados: bytes = b""
    erro: str = ""
    segundos: float = 0.0

    @property
    def ok(self) -> bool:
        return bool(self.dados) and not self.erro


@dataclass
class Prova:
    firmware: bytes = b""
    hardware_version: str = ""
    reports_lidos: int = 0
    ids_vistos: dict[int, int] = field(default_factory=dict)
    lightbar: str = ""
    erro: str = ""

    @property
    def vivo(self) -> bool:
        return bool(self.firmware) and self.reports_lidos > 0


def estado_da_lightbar(aparelho: Aparelho) -> str:
    raiz = os.path.join(aparelho.dir_device, "leds")
    if not os.path.isdir(raiz):
        return "sem nó de led no sysfs"
    for entrada in sorted(os.listdir(raiz)):
        if not entrada.endswith(":rgb:indicator"):
            continue
        dono = os.path.join(raiz, entrada)
        brilho = ler_texto(os.path.join(dono, "brightness")).strip()
        cores = ler_texto(os.path.join(dono, "multi_intensity")).strip()
        return f"{entrada}: brightness={brilho or '?'} multi_intensity=[{cores or '?'}]"
    return "sem indicador rgb"


def pedir_feature(fd: int, report_id: int, tamanho: int, *, tentativas: int = 4) -> Resposta:
    resposta = Resposta(report_id)
    inicio = time.monotonic()
    for _ in range(tentativas):
        buffer = array.array("B", [0] * tamanho)
        buffer[0] = report_id
        try:
            escritos = fcntl.ioctl(fd, _hidiocgfeature(tamanho), buffer, True)
        except OSError as erro:
            if erro.errno == errno.EPIPE:
                resposta.erro = "não implementado (EPIPE)"
                break
            if erro.errno in (errno.ENODEV, errno.ENOENT):
                resposta.erro = "o controle DESCONECTOU (ENODEV)"
                break
            resposta.erro = f"ioctl: {erro.strerror or erro}"
            continue
        if escritos <= 0:
            resposta.erro = f"ioctl devolveu {escritos}"
            continue
        recebido = bytes(buffer[:escritos])
        if recebido[0] != report_id:
            resposta.erro = f"veio id 0x{recebido[0]:02x} no lugar de 0x{report_id:02x}"
            continue
        resposta.dados = recebido
        resposta.erro = ""
        break
    resposta.segundos = time.monotonic() - inicio
    return resposta


def mandar_o_comando(
    fd: int,
    payload: bytearray,
    *,
    bytes_de_crc: int = 0,
    semente: int = SEMENTE_FEATURE_BT,
) -> str:
    recusar_familia_do_firmware(payload[0])
    if bytes_de_crc:
        miolo = payload[: len(payload) - bytes_de_crc]
        conferir_payload(miolo)
        esperado = zlib.crc32(bytes([semente]) + bytes(miolo)) & 0xFFFFFFFF
        veio = int.from_bytes(payload[len(payload) - bytes_de_crc :], "little")
        if veio != esperado:
            raise PayloadRecusadoError(
                f"o CRC do envelope não confere: veio 0x{veio:08x}, "
                f"recalculado 0x{esperado:08x}"
            )
    else:
        conferir_payload(payload)
    try:
        escritos = fcntl.ioctl(fd, _hidiocsfeature(len(payload)), payload, True)
    except OSError as erro:
        return f"ioctl SET_FEATURE: {erro.strerror or erro} (errno {erro.errno})"
    if escritos < 0:
        return f"ioctl SET_FEATURE devolveu {escritos}"
    return ""


def provar_que_vive(fd: int, aparelho: Aparelho, tamanho_do_firmware: int) -> Prova:
    prova = Prova()
    resposta = pedir_feature(fd, FEATURE_FIRMWARE, tamanho_do_firmware)
    if resposta.ok:
        prova.firmware = resposta.dados
    else:
        prova.erro = f"feature 0x20: {resposta.erro}"

    prova.hardware_version = ler_texto(
        os.path.join(aparelho.dir_device, "hardware_version")
    ).strip()
    prova.lightbar = estado_da_lightbar(aparelho)

    limite = time.monotonic() + SEGUNDOS_DE_ESPERA
    with selectors.DefaultSelector() as espera:
        espera.register(fd, selectors.EVENT_READ)
        while time.monotonic() < limite and prova.reports_lidos < REPORTS_QUE_PROVAM_VIDA:
            if not espera.select(max(0.0, limite - time.monotonic())):
                break
            try:
                bruto = os.read(fd, 256)
            except BlockingIOError:
                continue
            except OSError as erro:
                prova.erro = (prova.erro + " | " if prova.erro else "") + f"read: {erro}"
                break
            if not bruto:
                continue
            prova.reports_lidos += 1
            prova.ids_vistos[bruto[0]] = prova.ids_vistos.get(bruto[0], 0) + 1
    return prova


@dataclass
class Serial:
    bruto: bytes = b""
    texto: str = ""
    codigo_da_cor: str = ""
    nome_da_cor: str = ""
    erro: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.texto) and not self.erro


def decodificar(dados: bytes) -> Serial:
    serial = Serial(bruto=dados)
    if len(dados) < 4 + TAMANHO_DO_SERIAL:
        serial.erro = f"resposta curta: {len(dados)} bytes"
        return serial
    if dados[1] != BASE_DO_SERIAL or dados[2] != NUM_DO_SERIAL:
        serial.erro = (
            f"eco errado: base={dados[1]} num={dados[2]}, "
            f"esperava {BASE_DO_SERIAL}/{NUM_DO_SERIAL}"
        )
        return serial
    if dados[3] != MARCA_DE_RESPOSTA_BOA:
        serial.erro = f"buf[3]={dados[3]}, esperava {MARCA_DE_RESPOSTA_BOA}"
        return serial
    cru = dados[4 : 4 + TAMANHO_DO_SERIAL]
    serial.texto = cru.decode("ascii", errors="replace")
    codigo = serial.texto[FATIA_DA_COR]
    serial.codigo_da_cor = codigo
    serial.nome_da_cor = CORES.get(codigo, "")
    if not serial.nome_da_cor:
        serial.nome_da_cor = f"DESCONHECIDA (código {codigo!r})"
    return serial


def envelope_de_radio(
    payload: bytes | bytearray, semente: int = SEMENTE_FEATURE_BT
) -> bytearray:
    nome = next((n for n, v in SEMENTES.items() if v == semente), "?")
    if semente == SEMENTE_FEATURE_BT:
        print(f"    semente do CRC ... {conferir_a_semente()}")
    else:
        print(
            f"    semente do CRC ... 0x{semente:02x} ({nome}) — "
            "NÃO é a de 23/08; ver SEMENTE_SET_FEATURE_BT"
        )
    envelope = bytearray(payload)
    crc = zlib.crc32(
        bytes([semente]) + bytes(envelope[: len(envelope) - 4])
    ) & 0xFFFFFFFF
    envelope[len(envelope) - 4 :] = crc.to_bytes(4, "little")
    return envelope


@dataclass
class Medida:
    aparelho: Aparelho
    porta: str = ""
    motivo_da_porta: str = ""
    payload: bytes = b""
    escreveu: bool = False
    erro_da_escrita: str = ""
    antes: Prova = field(default_factory=Prova)
    depois: Prova = field(default_factory=Prova)
    resposta: Resposta = field(default_factory=lambda: Resposta(FEATURE_RESPOSTA))
    serial: Serial = field(default_factory=Serial)

    @property
    def continua_sao(self) -> bool:
        if not self.antes.vivo or not self.depois.vivo:
            return False
        if self.antes.firmware != self.depois.firmware:
            return False
        return self.antes.hardware_version == self.depois.hardware_version


def escolher_alvo(alvos: list[Aparelho], pedido: str, *, exigir_mac: str = "") -> Aparelho:
    nome = pedido.strip().removeprefix("/dev/")
    for aparelho in alvos:
        if aparelho.hidraw != nome:
            continue
        esperado = exigir_mac.strip().lower()
        if esperado and aparelho.mac.lower() != esperado:
            raise SystemExit(
                f"ERRO: {nome} NÃO é o controle que você pediu.\n"
                f"  HID_UNIQ exigido .. {mascarar(esperado)}\n"
                f"  HID_UNIQ do nó .... {mascarar(aparelho.mac)}\n"
                "Os nós renumeram; o MAC não. NADA foi ao aparelho."
            )
        return aparelho
    disponiveis = ", ".join(a.hidraw for a in alvos) or "nenhum"
    raise SystemExit(
        f"ERRO: não encontrei '{pedido}' entre os DualSense fisicos.\n"
        f"Na mesa agora: {disponiveis}.\n"
        "Rode com --listar para ver a mesa com transporte e MAC mascarado."
    )


def medir(
    aparelho: Aparelho,
    *,
    escrever: bool,
    radio_a_serio: bool,
    com_crc: bool,
    semente: int = SEMENTE_FEATURE_BT,
) -> Medida:
    medida = Medida(aparelho=aparelho)
    tamanhos = tamanhos_do_descritor(aparelho.dir_device)["feature"]
    tamanho_comando = tamanhos.get(FEATURE_COMANDO, 64)
    tamanho_resposta = tamanhos.get(FEATURE_RESPOSTA, 64)
    tamanho_firmware = tamanhos.get(FEATURE_FIRMWARE, 64)

    leva_crc = aparelho.transporte == RADIO and com_crc
    payload = montar_payload(tamanho_comando)
    if leva_crc:
        payload = envelope_de_radio(payload, semente)
    medida.payload = bytes(payload)

    print()
    print(f"  ALVO ............. {aparelho.hidraw} ({aparelho.transporte})")
    print(f"  MAC (mascarado) .. {mascarar(aparelho.mac)}")
    print(f"  tamanho do 0x{FEATURE_COMANDO:02x} .. {tamanho_comando} bytes (do descritor)")
    print(f"  tamanho do 0x{FEATURE_RESPOSTA:02x} .. {tamanho_resposta} bytes (do descritor)")
    print()
    print("  O PAYLOAD QUE VAI (ou iria) NO FIO, em hexadecimal:")
    print(em_hexadecimal(payload))
    print()
    print(f"    byte 0 = 0x{payload[0]:02x}   report id (SET_FEATURE de fábrica)")
    print(f"    byte 1 = {payload[1]:<6} base  — tinha de ser {BASE_DO_SERIAL}")
    print(f"    byte 2 = {payload[2]:<6} num   — tinha de ser {NUM_DO_SERIAL}")
    if leva_crc:
        print(
            f"    últimos 4 = CRC-32 semente 0x{SEMENTE_FEATURE_BT:02x} "
            "(envelope BT, DESENHO)"
        )

    comando = payload[: len(payload) - 4] if leva_crc else payload
    try:
        conferir_payload(comando)
        recusar_familia_do_firmware(payload[0])
    except PayloadRecusadoError as erro:
        medida.erro_da_escrita = f"PAYLOAD RECUSADO: {erro}"
        print(f"\n  >> {medida.erro_da_escrita} — NADA foi ao aparelho.")
        return medida
    print("    conferido byte a byte: É LEITURA PURA (base 1, num 19).")

    if aparelho.transporte == RADIO and not radio_a_serio:
        medida.erro_da_escrita = (
            "alvo de RÁDIO sem --radio-a-serio: o envelope BT é DESENHO, "
            "não medida, e não se estreia caminho novo por omissao"
        )
        print(f"\n  >> RECUSADO: {medida.erro_da_escrita}.")
        return medida

    try:
        no = abrir_no_hidraw(aparelho.caminho_hidraw, escrita=True)
    except PortaFechadaError as erro:
        medida.erro_da_escrita = f"{diagnostico_de_acesso(aparelho.caminho_hidraw)} | {erro}"
        print(f"\n  >> PORTA FECHADA: {medida.erro_da_escrita}")
        return medida
    medida.porta = no.porta
    medida.motivo_da_porta = no.motivo

    try:
        print(f"\n  porta usada ...... {no.porta} — {no.motivo}")
        print("\n  [1/3] PROVA DE VIDA, ANTES de escrever")
        medida.antes = provar_que_vive(no.fd, aparelho, tamanho_firmware)
        _imprimir_prova(medida.antes)
        if not medida.antes.vivo:
            print("  >> O controle não respondeu ANTES da escrita. PARANDO aqui:")
            print("  >> escrever num aparelho que ja não responde e cegueira, não ensaio.")
            medida.erro_da_escrita = "o controle não provou vida ANTES"
            return medida

        if not escrever:
            print("\n  [2/3] RODADA SECA — nada foi ao fio.")
            print("        Para valer, repita com --escrever.")
            return medida

        print(f"\n  [2/3] ESCREVENDO SET_FEATURE 0x{FEATURE_COMANDO:02x} ...")
        falha = mandar_o_comando(
            no.fd,
            bytearray(payload),
            bytes_de_crc=4 if leva_crc else 0,
            semente=semente,
        )
        if falha:
            medida.erro_da_escrita = falha
            print(f"        FALHOU: {falha}")
        else:
            medida.escreveu = True
            print("        aceito pelo aparelho (o ioctl voltou sem erro).")
            medida.resposta = pedir_feature(no.fd, FEATURE_RESPOSTA, tamanho_resposta)
            if medida.resposta.ok:
                print(
                    f"        resposta 0x{FEATURE_RESPOSTA:02x}, "
                    f"{len(medida.resposta.dados)} bytes:"
                )
                print(em_hexadecimal(sem_o_serial(medida.resposta.dados)[:32]))
                print("        (os '#' são o número de série da unidade, mascarado)")
                medida.serial = decodificar(medida.resposta.dados)
            else:
                print(f"        o 0x{FEATURE_RESPOSTA:02x} não voltou: {medida.resposta.erro}")

        print("\n  [3/3] PROVA DE VIDA, DEPOIS de escrever")
        medida.depois = provar_que_vive(no.fd, aparelho, tamanho_firmware)
        _imprimir_prova(medida.depois)
    finally:
        no.fechar()
    return medida


def _imprimir_prova(prova: Prova) -> None:
    digital = prova.firmware[:8].hex(" ") if prova.firmware else "NÃO VEIO"
    ids = ", ".join(f"0x{i:02x}x{n}" for i, n in sorted(prova.ids_vistos.items())) or "nenhum"
    print(f"        feature 0x20 (8 primeiros) . {digital}")
    print(f"        hardware_version ........... {prova.hardware_version or '?'}")
    print(f"        reports de entrada lidos ... {prova.reports_lidos} ({ids})")
    print(f"        lightbar (sysfs, só leitura) {prova.lightbar or '?'}")
    if prova.erro:
        print(f"        erro ....................... {prova.erro}")


def imprimir_veredito(medida: Medida) -> None:
    print()
    print("-" * 78)
    if medida.serial.ok:
        print(f"  SERIAL ........... {medida.serial.texto}")
        print(f"  código da cor .... {medida.serial.codigo_da_cor}")
        print(f"  COR DO PLÁSTICO .. {medida.serial.nome_da_cor}")
    elif medida.serial.erro:
        print(f"  SERIAL ........... NÃO SAIU: {medida.serial.erro}")
    elif not medida.escreveu:
        print("  SERIAL ........... não pedido (rodada seca ou recusada)")

    if medida.antes.vivo and medida.depois.vivo:
        igual = "IGUAL" if medida.antes.firmware == medida.depois.firmware else "MUDOU"
        print(
            f"  CONTINUA SÃO? .... {'SIM' if medida.continua_sao else 'NÃO'} "
            f"— firmware 0x20 {igual}, "
            f"{medida.depois.reports_lidos} reports depois da escrita"
        )
    elif medida.escreveu:
        print("  CONTINUA SÃO? .... NÃO PROVADO — o controle não respondeu depois")
    print("-" * 78)


def nos_de_evdev(aparelho: Aparelho) -> list[str]:
    raiz = os.path.join(aparelho.dir_device, "input")
    achados: list[str] = []
    if not os.path.isdir(raiz):
        return achados
    for entrada in sorted(os.listdir(raiz)):
        if not entrada.startswith("input"):
            continue
        for sub in sorted(os.listdir(os.path.join(raiz, entrada))):
            if sub.startswith("event"):
                achados.append(f"/dev/input/{sub}")
    return achados


def listar(alvos: list[Aparelho], *, sem_mascara: bool) -> None:
    linhas = []
    for aparelho in alvos:
        hw = ler_texto(os.path.join(aparelho.dir_device, "hardware_version")).strip()
        linhas.append(
            [
                aparelho.hidraw,
                aparelho.transporte,
                aparelho.mac if sem_mascara else mascarar(aparelho.mac),
                hw or "?",
                diagnostico_de_acesso(aparelho.caminho_hidraw),
            ]
        )
    print(tabela(["no", "transporte", "MAC", "hardware_version", "acesso pelo fs"], linhas))


class Transcrito:
    def __init__(self, saida: object) -> None:
        self.saida = saida
        self.pedacos: list[str] = []
        self.seriais: list[str] = []

    def write(self, texto: str) -> int:
        self.pedacos.append(texto)
        return self.saida.write(texto)  # type: ignore[attr-defined,no-any-return]

    def flush(self) -> None:
        self.saida.flush()  # type: ignore[attr-defined]

    def gravar(self, caminho: str) -> None:
        texto = "".join(self.pedacos)
        for serial in self.seriais:
            texto = texto.replace(serial, mascarar_serial(serial))
        os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
        with open(caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write(texto)
            arquivo.write(
                "\n\nMASCARAS APLICADAS NESTE ARQUIVO (a tela mostrou o valor inteiro):\n"
                "  MAC ..... octetos 4 e 5 zerados (máscara da casa)\n"
                f"  serial .. so os {CARACTERES_PUBLICOS_DO_SERIAL} primeiros "
                "caracteres; os demais viram '#', em texto E em hexadecimal.\n"
                "            Os caracteres 5 e 6 — a COR, que e o objeto do ensaio — "
                "estao entre os preservados.\n"
            )


def main() -> int:
    analisador = argparse.ArgumentParser(
        description="Le do APARELHO a cor do plástico dele (serial de fábrica).",
        epilog=(
            "SECO por omissao. Sem --escrever, nada sai no fio: o instrumento "
            "mostra o comando exato e para."
        ),
    )
    analisador.add_argument("--listar", action="store_true", help="mostra a mesa e sai")
    analisador.add_argument("--alvo", default="", help="UM no: hidraw4, hidraw5, ...")
    analisador.add_argument(
        "--escrever",
        action="store_true",
        help="manda o SET_FEATURE de verdade (sem isto, a rodada e seca)",
    )
    analisador.add_argument(
        "--radio-a-serio",
        action="store_true",
        help="autoriza alvo de RÁDIO, cujo envelope BT é DESENHO, e não medida",
    )
    analisador.add_argument(
        "--sem-crc",
        action="store_true",
        help="no radio, manda SEM o CRC-32 no fim (a segunda tentativa, não a primeira)",
    )
    analisador.add_argument(
        "--semente",
        choices=sorted(SEMENTES),
        default="feature",
        help=(
            "qual semente de CRC-32 assina o comando no radio. "
            "'feature' (0xA3) e a de 23/08, que o aparelho recusou; "
            "'set-feature' (0x53) e a do sentido de ESCRITA, por tentar"
        ),
    )
    analisador.add_argument(
        "--sem-mascara",
        action="store_true",
        help="mostra o MAC inteiro na TELA (arquivo nenhum sai sem máscara)",
    )
    analisador.add_argument(
        "--exigir-mac",
        default="",
        help="só escreve se o HID_UNIQ do nó for este (o nó renumera; o MAC não)",
    )
    analisador.add_argument(
        "--bruto",
        default="",
        help="grava a saída desta execução, ja mascarada, neste caminho",
    )
    argumentos = analisador.parse_args()

    transcrito = Transcrito(sys.stdout)
    if argumentos.bruto:
        sys.stdout = transcrito  # type: ignore[assignment]
    try:
        codigo = _corpo(argumentos, transcrito)
    finally:
        sys.stdout = transcrito.saida  # type: ignore[assignment]
        if argumentos.bruto:
            transcrito.gravar(argumentos.bruto)
            print(f"\nsaida bruta gravada em {argumentos.bruto}")
    return codigo


def _corpo(argumentos: argparse.Namespace, transcrito: Transcrito) -> int:
    aparelhos = descobrir_aparelhos()
    alvos = fisicos(aparelhos)
    escolhido = [a for a in alvos if a.hidraw == argumentos.alvo.strip().removeprefix("/dev/")]

    print(
        cabecalho_do_instrumento(
            "cor_do_plastico.py",
            "de que cor é o plástico deste controle, perguntado a ELE?",
            bibliotecas=["fcntl", "array", "selectors", "zlib"],
            escreve_no_aparelho=argumentos.escrever,
            daemon_precisa_parar=False,
            nos_evdev=nos_de_evdev(escolhido[0]) if escolhido else None,
        )
    )
    if escolhido:
        print(
            "  (o grab acima é informativo: este instrumento fala hidraw por "
            "ioctl,\n   não evdev, e o EVIOCGRAB do co-op não afeta o que ele mede.)"
        )
    print(f"\n{censo_da_mesa(aparelhos)}\n")
    listar(alvos, sem_mascara=argumentos.sem_mascara)

    if argumentos.listar:
        print(resumo("so listei a mesa. Escolha UM alvo com --alvo hidrawN."))
        return 0
    if not argumentos.alvo:
        print(
            resumo(
                "nenhum alvo. UM por execução, obrigatoriamente: --alvo hidrawN. "
                "Não existe modo 'todos', e isso e trava, não esquecimento."
            )
        )
        return 2

    aparelho = escolher_alvo(alvos, argumentos.alvo, exigir_mac=argumentos.exigir_mac)
    if argumentos.escrever:
        print()
        print("  " + "!" * 74)
        print("  !! ESCRITA AUTORIZADA nesta execução. A família 0x80 e a de FABRICA:")
        for (base, num), o_que in sorted(PARES_QUE_DESTROEM.items()):
            print(f"  !!   [{base},{num}] {o_que}")
        print(f"  !! O nosso e [{BASE_DO_SERIAL},{NUM_DO_SERIAL}], e a trava confere byte a byte.")
        print("  " + "!" * 74)

    medida = medir(
        aparelho,
        escrever=argumentos.escrever,
        radio_a_serio=argumentos.radio_a_serio,
        com_crc=not argumentos.sem_crc,
        semente=SEMENTES[argumentos.semente],
    )
    if medida.serial.texto:
        transcrito.seriais.append(medida.serial.texto)
    imprimir_veredito(medida)

    if medida.serial.ok and medida.continua_sao:
        print(
            resumo(
                f"{aparelho.hidraw} ({aparelho.transporte}) é "
                f"{medida.serial.nome_da_cor}, lido do próprio aparelho, "
                "e continua respondendo depois da escrita."
            )
        )
        return 0
    if not argumentos.escrever:
        print(resumo("rodada SECA: o payload está na tela, o fio ficou calado."))
        return 0
    print(
        resumo(
            f"a cor NÃO saiu de {aparelho.hidraw}. "
            f"escrita: {medida.erro_da_escrita or 'aceita'}; "
            f"resposta: {medida.resposta.erro or 'ok'}; "
            f"serial: {medida.serial.erro or 'ok'}. "
            "PARE e leia antes de tentar variação."
        )
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
