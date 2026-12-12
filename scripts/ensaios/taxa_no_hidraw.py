#!/usr/bin/env python3

from __future__ import annotations

import argparse
import contextlib
import csv
import fcntl
import itertools
import json
import os
import selectors
import sys
import time
import zlib
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from comum import (
    CABO,
    RADIO,
    VPAD,
    Aparelho,
    PortaFechadaError,
    abrir_no_hidraw,
    cabecalho_do_instrumento,
    censo_da_mesa,
    descobrir_aparelhos,
    ler_texto,
    resumo,
    tabela,
)
from hefesto_dualsense4unix.core.formas_do_endereco import mascarar

try:
    from hefesto_dualsense4unix.core.ds_output_report import (
        BT_INPUT_CRC_SEED,
        BT_REPORT_ID,
    )

    _CRC_IMPORTAVEL = ""
except ImportError as _erro:  # pragma: no cover
    BT_INPUT_CRC_SEED = 0xA1
    BT_REPORT_ID = 0x31
    _CRC_IMPORTAVEL = str(_erro)

TAMANHO_DO_BUFFER = 1024

SEM_TRAILER_CABO = "sem trailer (no cabo os 4 últimos bytes são payload)"
SEM_TRAILER_VPAD = "sem trailer (o vpad não é transporte)"


LIMITE_DO_VAO_MS = 33.0

_CORPO_POR_ID = {0x01: 1, BT_REPORT_ID: 2}
_CARIMBO_NO_CORPO = 27


def mascarar_mac(mac: str) -> str:
    return mascarar(mac, (mac,)) if mac else mac


def carimbo_do_sensor(dados: bytes) -> int | None:
    if not dados:
        return None
    inicio = _CORPO_POR_ID.get(dados[0])
    if inicio is None or len(dados) < inicio + _CARIMBO_NO_CORPO + 4:
        return None
    base = inicio + _CARIMBO_NO_CORPO
    return int.from_bytes(dados[base : base + 4], "little")


def apelido_mascarado(aparelho: Aparelho) -> str:
    if aparelho.e_vpad:
        return f"vpad {aparelho.rotulo}"
    if aparelho.mac:
        return mascarar_mac(aparelho.mac)
    return aparelho.hidraw


def evdev_principal(aparelho: Aparelho) -> str:
    raiz = os.path.join(aparelho.dir_device, "input")
    if not os.path.isdir(raiz):
        return ""
    for entrada in sorted(os.listdir(raiz)):
        if not entrada.startswith("input"):
            continue
        dir_input = os.path.join(raiz, entrada)
        nome = ler_texto(os.path.join(dir_input, "name")).strip()
        if "Motion" in nome or "Touchpad" in nome or "Headset" in nome:
            continue
        for sub in sorted(os.listdir(dir_input)):
            if sub.startswith("event"):
                return f"/dev/input/{sub}"
    return ""


class Medida:
    def __init__(self, aparelho: Aparelho) -> None:
        self.aparelho = aparelho
        self.fd = -1
        self.porta = ""
        self.motivo = ""
        self.erro = ""
        self.relatorios = 0
        self.bytes_min = 0
        self.bytes_max = 0
        self.ids: dict[int, int] = {}
        self.crc_confere = 0
        self.crc_difere = 0
        self.crc_sem_trailer = 0
        self.segundos = 0.0
        self.chegadas: list[tuple[int, int | None]] = []

    @property
    def hz(self) -> float:
        return self.relatorios / self.segundos if self.segundos > 0 else 0.0

    @property
    def e_radio(self) -> bool:
        return self.aparelho.transporte == RADIO

    def registrar(self, dados: bytes, *, conferir_crc: bool, agora_ns: int | None = None) -> None:
        self.relatorios += 1
        self.chegadas.append(
            (time.monotonic_ns() if agora_ns is None else agora_ns, carimbo_do_sensor(dados))
        )
        tamanho = len(dados)
        if self.bytes_min == 0 or tamanho < self.bytes_min:
            self.bytes_min = tamanho
        if tamanho > self.bytes_max:
            self.bytes_max = tamanho
        if dados:
            self.ids[dados[0]] = self.ids.get(dados[0], 0) + 1
        if conferir_crc and self.e_radio:
            self._conferir_crc(dados)

    def _conferir_crc(self, dados: bytes) -> None:
        if len(dados) < 5 or dados[0] != BT_REPORT_ID:
            self.crc_sem_trailer += 1
            return
        esperado = int.from_bytes(dados[-4:], "little")
        semente = zlib.crc32(bytes([BT_INPUT_CRC_SEED]))
        calculado = zlib.crc32(dados[:-4], semente) & 0xFFFFFFFF
        if esperado == calculado:
            self.crc_confere += 1
        else:
            self.crc_difere += 1

    def veredito_crc(self, conferir: bool) -> str:
        if not conferir:
            return "-"
        if self.aparelho.e_vpad:
            return SEM_TRAILER_VPAD
        if not self.e_radio:
            return SEM_TRAILER_CABO
        if self.crc_confere == 0 and self.crc_difere == 0:
            return "nenhum quadro com trailer"
        texto = f"{self.crc_confere} conferem / {self.crc_difere} DIFEREM"
        if self.crc_sem_trailer:
            texto += f" (+{self.crc_sem_trailer} sem trailer)"
        return texto

    def texto_dos_ids(self) -> str:
        if not self.ids:
            return "-"
        return " ".join(f"0x{i:02x}x{n}" for i, n in sorted(self.ids.items()))


def vaos(chegadas: list[tuple[int, int | None]], limite_ms: float) -> list[tuple[int, int]]:
    limite_ns = int(limite_ms * 1_000_000)
    horas = [h for h, _ in chegadas]
    return [(a, b) for a, b in itertools.pairwise(horas) if b - a > limite_ns]


def casar_pelo_carimbo(
    pads: list[Medida], fisicos: list[Medida], *, piso: int = 10
) -> dict[int, tuple[int, int]]:
    carimbos_f = [{c for _, c in f.chegadas if c} for f in fisicos]
    pares: dict[int, tuple[int, int]] = {}
    for i, pad in enumerate(pads):
        meus = {c for _, c in pad.chegadas if c}
        notas = sorted(
            ((len(meus & cf), j) for j, cf in enumerate(carimbos_f)), reverse=True
        )
        if not notas or notas[0][0] < piso:
            continue
        if len(notas) > 1 and notas[1][0] == notas[0][0]:
            continue
        pares[i] = (notas[0][1], notas[0][0])
    return pares


def vaos_novos(
    pad: Medida, fisico: Medida, limite_ms: float = LIMITE_DO_VAO_MS
) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    do_fisico = vaos(fisico.chegadas, limite_ms)
    novos, herdados = [], []
    for a, b in vaos(pad.chegadas, limite_ms):
        if any(max(a, fa) < min(b, fb) for fa, fb in do_fisico):
            herdados.append((a, b))
        else:
            novos.append((a, b))
    return novos, herdados


def pares_json(medidas: list[Medida], limite_ms: float = LIMITE_DO_VAO_MS) -> tuple[list[dict[str, object]], list[str]]:
    pads = [m for m in medidas if m.aparelho.e_vpad and m.chegadas]
    fisicos = [m for m in medidas if not m.aparelho.e_vpad and m.chegadas]
    casados = casar_pelo_carimbo(pads, fisicos)
    saida: list[dict[str, object]] = []
    for i, (j, comuns) in sorted(casados.items()):
        pad, fisico = pads[i], fisicos[j]
        novos, herdados = vaos_novos(pad, fisico, limite_ms)
        saida.append({
            "vpad": pad.aparelho.rotulo,
            "controle": apelido_mascarado(fisico.aparelho),
            "transporte": fisico.aparelho.transporte,
            "carimbos_em_comum": comuns,
            "hz_pad": round(pad.hz, 1),
            "hz_controle": round(fisico.hz, 1),
            "intervalos_novos": len(novos),
            "maior_novo_ms": round(max(((b - a) / 1e6 for a, b in novos), default=0.0), 1),
            "intervalos_herdados": len(herdados),
        })
    sem_par = [pad.aparelho.rotulo for i, pad in enumerate(pads) if i not in casados]
    return saida, sem_par


def escolher_nos(argumentos: argparse.Namespace) -> tuple[list[Aparelho], list[str]]:
    aparelhos = descobrir_aparelhos()
    if not argumentos.no:
        escolhidos = [
            a
            for a in aparelhos
            if not (argumentos.so_fisicos and a.e_vpad)
            and not (argumentos.so_vpads and not a.e_vpad)
        ]
        return escolhidos, []

    por_caminho = {a.caminho_hidraw: a for a in aparelhos}
    escolhidos = []
    recusas = []
    for pedido in argumentos.no:
        caminho = os.path.realpath(pedido) if os.path.exists(pedido) else pedido
        alvo = por_caminho.get(caminho) or por_caminho.get(pedido)
        if alvo is None:
            recusas.append(f"{pedido}: não é um DualSense nem um vpad do Hefesto no sysfs de agora")
            continue
        escolhidos.append(alvo)
    return escolhidos, recusas


def abrir(medidas: list[Medida]) -> None:
    for medida in medidas:
        try:
            no = abrir_no_hidraw(medida.aparelho.caminho_hidraw, escrita=False)
        except PortaFechadaError as erro:
            medida.erro = str(erro)
            medida.porta = "FECHADA"
            medida.motivo = str(erro)
            continue
        medida.fd = no.fd
        medida.porta = no.porta
        medida.motivo = no.motivo


def _drenar(
    seletor: selectors.BaseSelector, medida: Medida, *, contar: bool, conferir_crc: bool
) -> None:
    while True:
        try:
            dados = os.read(medida.fd, TAMANHO_DO_BUFFER)
        except BlockingIOError:
            return
        except OSError as erro:
            medida.erro = f"leitura falhou: {erro.strerror or erro}"
            with contextlib.suppress(KeyError, ValueError):
                seletor.unregister(medida.fd)
            return
        if not dados:
            return
        if contar:
            medida.registrar(dados, conferir_crc=conferir_crc, agora_ns=time.monotonic_ns())


def medir(
    medidas: list[Medida], segundos: float, *, conferir_crc: bool
) -> tuple[str, str, float]:
    seletor = selectors.DefaultSelector()
    abertos = [m for m in medidas if m.fd >= 0]
    for medida in abertos:
        flags = fcntl.fcntl(medida.fd, fcntl.F_GETFL)
        fcntl.fcntl(medida.fd, fcntl.F_SETFL, flags | os.O_NONBLOCK)
        seletor.register(medida.fd, selectors.EVENT_READ, medida)

    for medida in abertos:
        _drenar(seletor, medida, contar=False, conferir_crc=False)

    t0 = datetime.now()
    inicio = time.monotonic()
    fim = inicio + segundos
    while True:
        restante = fim - time.monotonic()
        if restante <= 0:
            break
        for chave, _ in seletor.select(min(restante, 0.2)):
            _drenar(seletor, chave.data, contar=True, conferir_crc=conferir_crc)
    decorrido = time.monotonic() - inicio
    t1 = datetime.now()

    for medida in abertos:
        medida.segundos = decorrido
    seletor.close()
    return (
        t0.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
        t1.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
        decorrido,
    )


def linhas_da_tabela(medidas: list[Medida], conferir_crc: bool) -> list[list[str]]:
    linhas = []
    for medida in medidas:
        if medida.erro and medida.fd < 0:
            valor = "NÃO ABRIU"
            hz = "-"
        else:
            valor = str(medida.relatorios)
            hz = f"{medida.hz:.1f}"
        linhas.append(
            [
                apelido_mascarado(medida.aparelho),
                medida.aparelho.transporte,
                medida.aparelho.hidraw,
                medida.porta or "-",
                valor,
                hz,
                f"{medida.bytes_min}..{medida.bytes_max}" if medida.bytes_max else "-",
                medida.texto_dos_ids(),
                medida.veredito_crc(conferir_crc),
            ]
        )
    return linhas


def escrever_csv(
    caminho: str, medidas: list[Medida], t0: str, t1: str, conferir_crc: bool
) -> None:
    with open(caminho, "w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.writer(arquivo, lineterminator="\n")
        escritor.writerow(
            [
                "no",
                "aparelho",
                "transporte",
                "porta",
                "motivo_da_porta",
                "relatorios",
                "segundos",
                "hz",
                "bytes_min",
                "bytes_max",
                "report_ids",
                "crc_confere",
                "crc_difere",
                "crc_sem_trailer",
                "crc_veredito",
                "t0_parede",
                "t1_parede",
                "erro",
            ]
        )
        for medida in medidas:
            escritor.writerow(
                [
                    medida.aparelho.hidraw,
                    apelido_mascarado(medida.aparelho),
                    medida.aparelho.transporte,
                    medida.porta,
                    medida.motivo,
                    medida.relatorios,
                    f"{medida.segundos:.3f}",
                    f"{medida.hz:.2f}",
                    medida.bytes_min,
                    medida.bytes_max,
                    medida.texto_dos_ids(),
                    medida.crc_confere,
                    medida.crc_difere,
                    medida.crc_sem_trailer,
                    medida.veredito_crc(conferir_crc),
                    t0,
                    t1,
                    medida.erro,
                ]
            )


def _avisar_taxa_identica(medidas: list[Medida]) -> list[str]:
    avisos = []
    vivas = [m for m in medidas if m.relatorios]
    for i, uma in enumerate(vivas):
        for outra in vivas[i + 1 :]:
            if uma.relatorios != outra.relatorios:
                continue
            avisos.append(
                f"{apelido_mascarado(uma.aparelho)} ({uma.aparelho.hidraw}) e "
                f"{apelido_mascarado(outra.aparelho)} ({outra.aparelho.hidraw}) contaram "
                f"o MESMO número de relatórios ({uma.relatorios}) — confira se não é o "
                "mesmo nó lido duas vezes. Apelidos e nós distintos acima = o empate é "
                "do produto, não do instrumento."
            )
    return avisos


def main() -> int:
    analisador = argparse.ArgumentParser(
        description="Taxa de relatórios no hidraw dos físicos e dos vpads, na mesma janela.",
    )
    analisador.add_argument("--segundos", type=float, default=20.0, help="janela (padrão 20 s)")
    analisador.add_argument("--csv", default="", help="arquivo CSV de saída")
    analisador.add_argument(
        "--verificar-crc",
        action="store_true",
        help="confere o CRC-32 de entrada (semente 0xA1) nos nós de rádio",
    )
    analisador.add_argument(
        "--no",
        action="append",
        default=[],
        metavar="CAMINHO",
        help="mede SÓ estes nós, na ordem dada (a mordida do instrumento)",
    )
    analisador.add_argument("--so-fisicos", action="store_true", help="ignorar os vpads")
    analisador.add_argument("--so-vpads", action="store_true", help="ignorar os físicos")
    analisador.add_argument(
        "--json", action="store_true", help="só a forma que o o_basico.py lê, sem as tabelas"
    )
    argumentos = analisador.parse_args()
    if argumentos.json:
        return main_json(argumentos)

    aparelhos = descobrir_aparelhos()
    escolhidos, recusas = escolher_nos(argumentos)

    print(
        cabecalho_do_instrumento(
            "taxa_no_hidraw.py",
            "quantos relatórios por segundo cada nó entrega, todos na mesma janela?",
            bibliotecas=["os", "selectors", "time", "zlib", "fcntl"],
            escreve_no_aparelho=False,
            daemon_precisa_parar=False,
            nos_evdev=[e for e in (evdev_principal(a) for a in escolhidos) if e],
        )
    )
    print(
        "  régua ............ 1 relatório = 1 read() que retornou no hidraw "
        "(o quadro do TRANSPORTE),\n"
        "                     NÃO um SYN_REPORT do evdev — as duas contas medem "
        "coisas diferentes."
    )
    print(
        "  o grab acima ..... é do EVDEV, e NÃO alcança o hidraw: cada open() de "
        "hidraw tem\n"
        "                     fila própria no kernel. Por isso aqui não sai zero "
        "onde o\n"
        "                     taxa_de_entrada.py sai MUDO."
    )
    if argumentos.verificar_crc:
        origem = (
            "hefesto_dualsense4unix.core.ds_output_report"
            if not _CRC_IMPORTAVEL
            else f"embutido (o pacote não importou: {_CRC_IMPORTAVEL})"
        )
        print(
            f"  CRC .............. semente 0x{BT_INPUT_CRC_SEED:02X} sobre o "
            f"relatório 0x{BT_REPORT_ID:02X}, de {origem}.\n"
            "                     Só o RÁDIO carrega trailer; no cabo os quatro "
            "últimos bytes são\n"
            "                     payload, e a coluna diz `sem trailer`, nunca "
            "`0 falhas`."
        )
    print("=" * 78)

    print(f"\n  {censo_da_mesa(aparelhos)}")

    for recusa in recusas:
        print(f"  RECUSADO: {recusa}")

    if not escolhidos:
        print(resumo("nenhum nó selecionado — nada medido."))
        return 1

    medidas = [Medida(a) for a in escolhidos]
    abrir(medidas)

    abertos = [m for m in medidas if m.fd >= 0]
    if not abertos:
        print(resumo("nenhum nó abriu — nem pelo broker, nem por open(). Nada medido."))
        for medida in medidas:
            print(f"    - {medida.aparelho.hidraw}: {medida.erro}")
        return 2

    print(f"\n  medindo {len(abertos)} nó(s) por {argumentos.segundos:.0f} s, numa janela só.")
    print("  >> NÃO é preciso mexer em nada: o DualSense parado na mesa já transmite.")

    t0, t1, decorrido = medir(medidas, argumentos.segundos, conferir_crc=argumentos.verificar_crc)

    print(f"\n  T0 (hora de parede) .. {t0}")
    print(f"  T1 (hora de parede) .. {t1}")
    print(f"  janela ............... {decorrido:.3f} s de relógio monotônico\n")

    cabecalho = [
        "aparelho",
        "transporte",
        "nó",
        "porta",
        "relatórios",
        "Hz",
        "bytes",
        "report ids",
        "CRC de entrada",
    ]
    fisicas = [m for m in medidas if not m.aparelho.e_vpad]
    virtuais = [m for m in medidas if m.aparelho.e_vpad]

    if fisicas:
        print("  OS CONTROLES FÍSICOS — o que o APARELHO entrega no fio\n")
        print(tabela(cabecalho, linhas_da_tabela(fisicas, argumentos.verificar_crc)))
    if virtuais:
        print("\n  OS VPADS — a saída do produto, e o controle negativo desta janela\n")
        print(tabela(cabecalho, linhas_da_tabela(virtuais, argumentos.verificar_crc)))

    falhas = [m for m in medidas if m.erro]
    if falhas:
        print("\n  NÓS COM FALHA (barulhenta de propósito):")
        for medida in falhas:
            print(f"    - {medida.aparelho.hidraw}: {medida.erro}")

    for aviso in _avisar_taxa_identica(medidas):
        print(f"\n  ATENÇÃO (controle negativo): {aviso}")

    depois = {a.hidraw: a.mac for a in descobrir_aparelhos()}
    mudou = [
        m.aparelho.hidraw
        for m in medidas
        if depois.get(m.aparelho.hidraw, m.aparelho.mac) != m.aparelho.mac
    ]
    if mudou:
        print(
            "\n  ATENÇÃO: a ligação hidraw->aparelho MUDOU durante a janela em "
            + ", ".join(mudou)
            + ". Não conclua nada sobre esses nós; rode o quem_e_quem.py de novo."
        )

    if argumentos.verificar_crc:
        conferidos = sum(m.crc_confere for m in medidas)
        divergentes = sum(m.crc_difere for m in medidas)
        if conferidos == 0:
            print(
                "\n  CONTROLE POSITIVO REPROVADO: nenhum quadro teve CRC conferido "
                "em lugar nenhum.\n"
                "  CRC que nunca confere é instrumento quebrado, não aparelho "
                "corrompido — NÃO\n"
                "  escreva nada sobre corrupção a partir desta rodada."
            )
        else:
            print(
                f"\n  CONTROLE POSITIVO: {conferidos} quadros com CRC conferido — "
                "o instrumento sabe conferir.\n"
                f"  Falhas de CRC no rádio: {divergentes}."
            )

    if argumentos.csv:
        escrever_csv(argumentos.csv, medidas, t0, t1, argumentos.verificar_crc)
        print(f"\n  CSV escrito em {argumentos.csv}")

    for medida in medidas:
        if medida.fd >= 0:
            with contextlib.suppress(OSError):
                os.close(medida.fd)

    por_transporte: dict[str, list[float]] = {}
    for medida in medidas:
        if medida.relatorios and medida.aparelho.transporte in (CABO, RADIO):
            por_transporte.setdefault(medida.aparelho.transporte, []).append(medida.hz)
    virtuais_vivas = [m.hz for m in medidas if m.aparelho.transporte == VPAD and m.relatorios]

    if len(por_transporte) >= 2:
        pedacos = [
            f"{t}: {sum(v) / len(v):.1f} Hz (n={len(v)})" for t, v in sorted(por_transporte.items())
        ]
        veredito = "cada braço entregou — " + "; ".join(pedacos)
        if virtuais_vivas:
            veredito += f"; vpads: {sum(virtuais_vivas) / len(virtuais_vivas):.1f} Hz"
        veredito += ". Régua: relatório de hidraw, não SYN_REPORT."
    elif por_transporte:
        transporte, valores = next(iter(por_transporte.items()))
        veredito = (
            f"relatórios medidos SÓ no {transporte} ({sum(valores) / len(valores):.1f} Hz). "
            "Nada foi comparado entre transportes."
        )
    else:
        veredito = (
            "nenhum relatório contado em nó nenhum — o réu provável é a porta, não o aparelho."
        )
    print(resumo(veredito))
    return 0


def main_json(argumentos: argparse.Namespace) -> int:
    escolhidos, recusas = escolher_nos(argumentos)
    conhecidos = [a.mac for a in escolhidos if a.mac]
    medidas = [Medida(a) for a in escolhidos]
    abrir(medidas)
    abertos = [m for m in medidas if m.fd >= 0]
    decorrido = 0.0
    if abertos:
        _t0, _t1, decorrido = medir(medidas, argumentos.segundos, conferir_crc=False)
    for medida in medidas:
        if medida.fd >= 0:
            with contextlib.suppress(OSError):
                os.close(medida.fd)
    pares, sem_par = pares_json(medidas)
    depois = {a.hidraw: a.mac for a in descobrir_aparelhos()}
    mudou = [
        m.aparelho.hidraw
        for m in medidas
        if depois.get(m.aparelho.hidraw, m.aparelho.mac) != m.aparelho.mac
    ]
    if not abertos:
        veredito = "nenhum nó abriu — nada medido"
    elif mudou:
        veredito = "a ligação hidraw->aparelho mudou no meio da janela — não conclua nada"
    else:
        novos = sum(int(str(p["intervalos_novos"])) for p in pares)
        veredito = f"{len(pares)} par(es) casado(s) pelo carimbo do sensor; {novos} vão(s) novo(s) no pad"
    dado = {
        "veredito": veredito,
        "alvos_inicio": [apelido_mascarado(m.aparelho) for m in medidas],
        "alvos_fim": [apelido_mascarado(m.aparelho) for m in medidas if m.aparelho.hidraw in depois],
        "mexeu": [],
        "medidas": {
            "segundos": round(decorrido, 3),
            "limite_ms": LIMITE_DO_VAO_MS,
            "pares": pares,
            "sem_par": sem_par,
            "recusas": recusas,
            "nao_abriram": [
                {"no": m.aparelho.hidraw, "porque": m.erro} for m in medidas if m.fd < 0
            ],
            "ligacao_mudou": mudou,
        },
    }
    print(mascarar(json.dumps(dado, ensure_ascii=False, indent=1), conhecidos))
    return 0 if abertos and not mudou else 2


if __name__ == "__main__":
    raise SystemExit(main())
