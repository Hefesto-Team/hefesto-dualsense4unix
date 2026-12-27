#!/usr/bin/env python3
"""o_caminho_do_mic_no_cabo.py — MIC-CABO-LIMPO-01: o censo do caminho do cabo.

USO
====
    scripts/ensaios/o_caminho_do_mic_no_cabo.py --censo
    scripts/ensaios/o_caminho_do_mic_no_cabo.py --descritor
    scripts/ensaios/o_caminho_do_mic_no_cabo.py --canais --segundos 10
    scripts/ensaios/o_caminho_do_mic_no_cabo.py --ganho-plano
"""

from __future__ import annotations

import argparse
import array
import math
import os
import re
import shutil
import subprocess
import sys

_PREFIXO_ALSA_INPUT = "alsa_input."
_MARCA_NO_NOME = "dualsense"

_BYTES_POR_AMOSTRA = 2

_APARELHOS_UAC = {
    ("054c", "0ce6"): "DualSense",
    ("054c", "0df2"): "DualSense Edge",
}

_TIPOS_DE_TERMINAL = {
    0x0100: "USB Undefined", 0x0101: "USB Streaming", 0x01FF: "USB vendor specific",
    0x0200: "Input Undefined", 0x0201: "Microphone", 0x0202: "Desktop microphone",
    0x0203: "Personal microphone", 0x0204: "Omni-directional microphone",
    0x0205: "Microphone array", 0x0206: "Processing microphone array",
    0x0300: "Output Undefined", 0x0301: "Speaker", 0x0302: "Headphones",
    0x0303: "Head Mounted Display Audio", 0x0304: "Desktop speaker",
    0x0305: "Room speaker", 0x0306: "Communication speaker",
    0x0307: "Low frequency effects speaker",
    0x0400: "Bi-directional Undefined", 0x0401: "Handset", 0x0402: "Headset",
    0x0403: "Speakerphone, no echo reduction",
    0x0404: "Echo-suppressing speakerphone", 0x0405: "Echo-canceling speakerphone",
    0x0500: "Telephony Undefined", 0x0501: "Phone line", 0x0502: "Telephone",
    0x0503: "Down Line Phone",
    0x0600: "External Undefined", 0x0601: "Analog connector",
    0x0602: "Digital audio interface", 0x0603: "Line connector",
    0x0604: "Legacy audio connector", 0x0605: "S/PDIF interface",
    0x0606: "1394 DA stream", 0x0607: "1394 DV stream soundtrack",
    0x0700: "Embedded Undefined", 0x0703: "CD player", 0x0710: "Radio Receiver",
}

_TIPOS_DIGITAIS = (0x0602, 0x0605)

_AC_HEADER, _AC_INPUT, _AC_OUTPUT, _AC_FEATURE = 0x01, 0x02, 0x03, 0x06


def _rodar(argv: list[str], *, entrada: bytes | None = None) -> str:
    if shutil.which(argv[0]) is None:
        return ""
    try:
        saida = subprocess.run(
            argv,
            input=entrada,
            capture_output=True,
            timeout=15,
            env={**os.environ, "LC_ALL": "C", "PULSE_PROP": "hefesto.interno=1"},
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return saida.stdout.decode("utf-8", "replace")


def _no_do_cabo() -> str:
    for linha in _rodar(["pactl", "list", "sources", "short"]).splitlines():
        campos = linha.split("\t")
        if len(campos) < 2:
            continue
        nome = campos[1].strip()
        if nome.startswith(_PREFIXO_ALSA_INPUT) and _MARCA_NO_NOME in nome.lower():
            return nome
    return ""


def _bloco_da_source(nome: str) -> list[str]:
    bloco: list[str] = []
    dentro = False
    for linha in _rodar(["pactl", "list", "sources"]).splitlines():
        if re.match(r"^\s*Name:\s", linha):
            dentro = linha.split(":", 1)[1].strip() == nome
        if linha.startswith("Source #"):
            dentro = False
        if dentro:
            bloco.append(linha.rstrip())
    return bloco


def _cartao_do_dualsense() -> tuple[str, str]:
    card = ativo = ""
    alvo = False
    for linha in _rodar(["pactl", "list", "cards"]).splitlines():
        if re.match(r"^\s*Name:\s", linha):
            nome = linha.split(":", 1)[1].strip()
            alvo = _MARCA_NO_NOME in nome.lower()
            if alvo:
                card = nome
            continue
        if alvo and re.match(r"^\s*Active Profile:\s", linha):
            ativo = linha.split(":", 1)[1].strip()
    return card, ativo


def _indice_alsa() -> str:
    try:
        with open("/proc/asound/cards", encoding="utf-8", errors="replace") as fonte:
            texto = fonte.read()
    except OSError:
        return ""
    for linha in texto.splitlines():
        if _MARCA_NO_NOME in linha.lower():
            achado = re.match(r"\s*(\d+)\s", linha)
            if achado:
                return achado.group(1)
    return ""


def _mixer_de_captura(indice: str) -> list[str]:
    if not indice:
        return []
    texto = _rodar(["amixer", "-c", indice, "scontents"])
    achados: list[str] = []
    nome = ""
    for linha in texto.splitlines():
        achado = re.match(r"Simple mixer control '([^']+)'", linha)
        if achado:
            nome = achado.group(1)
            continue
        if nome and "Capture" in linha and "%" in linha:
            achados.append(f"{nome}: {linha.strip()}")
    return achados


def _parametros_nativos(indice: str) -> list[str]:
    if not indice or shutil.which("arecord") is None:
        return []
    try:
        saida = subprocess.run(
            ["arecord", "-D", f"hw:{indice},0", "--dump-hw-params", "-d", "1"],
            capture_output=True,
            timeout=15,
            env={**os.environ, "LC_ALL": "C", "PULSE_PROP": "hefesto.interno=1"},
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    texto = saida.stderr.decode("utf-8", "replace")
    guardar = ("FORMAT:", "CHANNELS:", "RATE:", "PERIOD_SIZE:", "ACCESS:")
    return [ln.strip() for ln in texto.splitlines() if ln.strip().startswith(guardar)]


def _rms_e_pico(pcm: bytes, canais: int) -> list[tuple[float, int]]:
    amostras = array.array("h")
    amostras.frombytes(pcm[: len(pcm) - len(pcm) % (_BYTES_POR_AMOSTRA * canais)])
    if sys.byteorder == "big":
        amostras.byteswap()
    saida: list[tuple[float, int]] = []
    for canal in range(canais):
        fatia = amostras[canal::canais]
        if not fatia:
            saida.append((0.0, 0))
            continue
        soma = sum(float(v) * v for v in fatia)
        saida.append((math.sqrt(soma / len(fatia)), max(abs(v) for v in fatia)))
    return saida


def _aparelho_uac() -> tuple[str, str, str]:
    raiz = "/sys/bus/usb/devices"
    try:
        nomes = sorted(os.listdir(raiz))
    except OSError:
        return "", "", ""
    for nome in nomes:
        pasta = os.path.join(raiz, nome)
        try:
            with open(os.path.join(pasta, "idVendor"), encoding="ascii") as fonte:
                vid = fonte.read().strip().lower()
            with open(os.path.join(pasta, "idProduct"), encoding="ascii") as fonte:
                pid = fonte.read().strip().lower()
        except OSError:
            continue
        rotulo = _APARELHOS_UAC.get((vid, pid))
        if rotulo:
            return pasta, rotulo, f"{vid}:{pid}"
    return "", "", ""


def _descritores_crus(pasta: str) -> bytes:
    try:
        with open(os.path.join(pasta, "descriptors"), "rb") as fonte:
            return fonte.read()
    except OSError:
        return b""


def _ler_uac(bruto: bytes) -> tuple[dict[int, dict], list[str]]:
    unidades: dict[int, dict] = {}
    fluxo: list[str] = []
    subclasse = 0
    ligado_a = 0
    pos = 0
    while pos + 1 < len(bruto):
        tamanho = bruto[pos]
        tipo = bruto[pos + 1]
        if tamanho < 2 or pos + tamanho > len(bruto):
            break
        corpo = bruto[pos : pos + tamanho]
        if tipo == 0x04 and tamanho >= 9:
            subclasse = corpo[6] if corpo[5] == 0x01 else 0
            ligado_a = 0
        elif tipo == 0x24 and tamanho >= 3 and subclasse == 0x01:
            sub = corpo[2]
            if sub == _AC_INPUT and tamanho >= 12:
                unidades[corpo[3]] = {
                    "tipo": "entrada",
                    "terminal": corpo[4] | (corpo[5] << 8),
                    "fonte": None,
                    "canais": corpo[7],
                    "mapa": corpo[8] | (corpo[9] << 8),
                }
            elif sub == _AC_OUTPUT and tamanho >= 9:
                unidades[corpo[3]] = {
                    "tipo": "saida",
                    "terminal": corpo[4] | (corpo[5] << 8),
                    "fonte": corpo[7],
                    "canais": 0,
                    "mapa": 0,
                }
            elif sub == _AC_FEATURE and tamanho >= 7:
                unidades[corpo[3]] = {
                    "tipo": "ganho",
                    "terminal": None,
                    "fonte": corpo[4],
                    "canais": 0,
                    "mapa": 0,
                    "controles": bytes(corpo[6 : tamanho - 1]),
                }
        elif tipo == 0x24 and tamanho >= 3 and subclasse == 0x02:
            sub = corpo[2]
            if sub == 0x01 and tamanho >= 4:
                ligado_a = corpo[3]
            elif sub == 0x02 and tamanho >= 11:
                taxa = corpo[8] | (corpo[9] << 8) | (corpo[10] << 16)
                fluxo.append(
                    f"terminal {ligado_a}: {corpo[4]} canal(is) × "
                    f"{corpo[6]} bits × {taxa} Hz"
                )
        pos += tamanho
    return unidades, fluxo


def _terminal_da_captura(unidades: dict[int, dict]) -> int | None:
    origem: int | None = None
    for unidade in unidades.values():
        if unidade["tipo"] == "saida" and unidade["terminal"] == 0x0101:
            origem = unidade["fonte"]
            break
    vistos: set[int] = set()
    while origem is not None and origem in unidades and origem not in vistos:
        vistos.add(origem)
        unidade = unidades[origem]
        if unidade["tipo"] == "entrada":
            terminal = unidade["terminal"]
            return terminal if isinstance(terminal, int) else None
        origem = unidade["fonte"]
    return None


def _nome_do_terminal(codigo: int) -> str:
    return _TIPOS_DE_TERMINAL.get(codigo, "(fora da tabela do padrão)")


def _descritor() -> int:
    pasta, rotulo, ids = _aparelho_uac()

    print("=" * 78)
    print("  o_caminho_do_mic_no_cabo — o DESCRITOR USB (leitura de /sys)")
    print("=" * 78)
    print(f"  interpretador ..... {sys.executable}")
    print("  porta ............. /sys/bus/usb/devices (nem pactl, nem ALSA)")
    print("  precisa de som? ... NÃO — roda com o PipeWire caído")
    print("=" * 78)

    if not pasta:
        print()
        print("  NÃO HÁ DUALSENSE NO CABO NESTA MÁQUINA.")
        print("  O descritor só existe enquanto o aparelho está plugado.")
        print("-" * 78)
        print("RESUMO: mesa vazia — nada a afirmar sobre o descritor.")
        print("-" * 78)
        return 2

    bruto = _descritores_crus(pasta)
    if not bruto:
        print()
        print(f"  achei {rotulo} em {pasta}, mas não consegui ler `descriptors`.")
        print("-" * 78)
        print("RESUMO: leitura falhou — NÃO é o mesmo que «não é S/PDIF».")
        print("-" * 78)
        return 2

    unidades, fluxo = _ler_uac(bruto)
    print()
    print(f"  aparelho .......... {rotulo}  ({ids})")
    print(f"  em ................ {pasta}")
    print(f"  descritores ....... {len(bruto)} bytes")

    print()
    print("  -- OS TERMINAIS, com o tipo TRADUZIDO pela tabela do padrão UAC ------")
    if not unidades:
        print("   (nenhuma unidade de AudioControl — o aparelho não declara áudio?)")
    for uid in sorted(unidades):
        unidade = unidades[uid]
        if unidade["tipo"] == "ganho":
            controles = unidade.get("controles", b"").hex(" ") or "(vazio)"
            print(
                f"   unidade {uid:2d}  GANHO (Feature Unit)  fonte={unidade['fonte']}"
                f"  bmaControls={controles}"
            )
            continue
        codigo = unidade["terminal"] or 0
        lado = "ENTRADA" if unidade["tipo"] == "entrada" else "SAÍDA  "
        extra = ""
        if unidade["tipo"] == "entrada":
            extra = f"  canais={unidade['canais']}  mapa=0x{unidade['mapa']:04x}"
        else:
            extra = f"  fonte={unidade['fonte']}"
        print(
            f"   unidade {uid:2d}  {lado}  0x{codigo:04x}"
            f"  «{_nome_do_terminal(codigo)}»{extra}"
        )

    if fluxo:
        print()
        print("  -- O QUE CADA FLUXO CARREGA ------------------------------------------")
        for linha in fluxo:
            print(f"   {linha}")

    digitais = sorted(
        {
            unidade["terminal"]
            for unidade in unidades.values()
            if unidade["terminal"] in _TIPOS_DIGITAIS
        }
    )
    captura = _terminal_da_captura(unidades)

    print()
    print("-" * 78)
    if captura is None:
        print("VEREDITO: não achei a corrente de captura no descritor. NÃO conclua")
        print("          nada sobre o microfone a partir desta corrida.")
        print("-" * 78)
        return 2
    print(
        f"captura: terminal 0x{captura:04x} ({_nome_do_terminal(captura)})"
        f" · S/PDIF declarado: {'SIM' if digitais else 'NÃO'}"
    )
    if not digitais:
        print()
        print("Os dois códigos que declarariam digital — 0x0602 («Digital audio")
        print("interface») e 0x0605 («S/PDIF interface») — NÃO aparecem no descritor.")
        print("Toda palavra «S/PDIF» ou «iec958» que a tela do sistema mostrar é")
        print("rótulo do HOST, não do aparelho, e não custa um byte de áudio.")
    print("-" * 78)
    return 0


def _ganho_plano() -> int:
    print("=" * 78)
    print("  o_caminho_do_mic_no_cabo — o PLANO do ganho (não mede, não escreve)")
    print("=" * 78)
    print()
    print("  O par controlado: a MESMA frase, a MESMA duração, o MESMO comando,")
    print("  um fator por vez, em três degraus do `Headset Capture Volume`:")
    print()
    print("      +48 dB (o de hoje)   ·   +24 dB   ·   0 dB")
    print()
    print("  Em cada degrau, TRÊS números: RMS da voz · pico · piso ENTRE as frases.")
    print()
    print("  -- A CONTA QUE DECIDE, escrita ANTES de medir ------------------------")
    print("   piso e voz caem os MESMOS dB → o ganho é digital, aplicado depois do")
    print("       conversor. O SNR não muda. A H1 morre inteira, e fica registrado")
    print("       para ninguém remedir.")
    print("   o piso cai MAIS que a voz  → o ganho é analógico e o pré-amp traz")
    print("       ruído próprio. Há cura, e o número é de quem usa.")
    print("   a voz satura em +48 e não em +24 → há recorte hoje, e é audível.")
    print("       Há cura, e é urgente.")
    print()
    print("  -- POR QUE ESTE COMANDO NÃO O EXECUTA --------------------------------")
    print("   Escrever no `Headset Capture Volume` é escrever no SISTEMA, não")
    print("   no Hefesto. O produto não tem hoje uma linha de amixer/alsactl em")
    print("   src/, scripts/ nem install.sh. Se esse ganho ganhar dono, o dono é o")
    print("   scripts/doctor.sh — que já é dono da camada 2 e já tem --fix — e ele")
    print("   nasce com DEFAULT escrito e justificado, nunca «deixa como está».")
    print()
    print("  -- A RECOMENDAÇÃO, EM UMA LINHA, PARA QUEM USA ----------------------")
    print("   NÃO trocar o perfil da placa: o perfil está certo e quem mentia era")
    print("   o nome. O que há a decidir é se o Hefesto passa a LIGAR o")
    print("   `Headset Capture Volume` no próprio UCM — ligar dá o botão a quem usa e")
    print("   traz uma camada a mais de estado persistido; não ligar mantém os")
    print("   +48 dB fixos, fora do alcance de todos.")
    print("-" * 78)
    print("RESUMO: plano impresso. Nada foi medido e nada foi escrito.")
    print("-" * 78)
    return 0


def _censo() -> int:
    no = _no_do_cabo()
    card, perfil = _cartao_do_dualsense()
    indice = _indice_alsa()

    print("=" * 78)
    print("  o_caminho_do_mic_no_cabo — PASSO 1, o censo (leitura pura)")
    print("=" * 78)
    print(f"  interpretador ..... {sys.executable}")
    print("  porta ............. PulseAudio/ALSA (pactl, amixer, arecord)")
    print("  escreve? .......... NÃO — nem no aparelho, nem no mixer, nem no perfil")
    print("=" * 78)

    if not (no or card or indice):
        print()
        print("  NÃO HÁ DUALSENSE NO CABO NESTA MÁQUINA.")
        print("  O passo 0 é de quem usa, e nada abaixo se mede sem ele.")
        print("-" * 78)
        print("RESUMO: mesa vazia — nenhuma afirmação sobre o caminho do cabo é")
        print("        possível a partir desta corrida.")
        print("-" * 78)
        return 2

    print()
    print(f"  placa ............. {card or '(não achei em pactl list cards)'}")
    print(f"  perfil ATIVO ...... {perfil or '(não sei)'}")
    print(f"  índice ALSA ....... {indice or '(não achei em /proc/asound/cards)'}")
    print(f"  nó de captura ..... {no or '(não achei em pactl list sources short)'}")

    print()
    print("  -- H2: O FORMATO DA ORIGEM (o que o `parec` recebe) ------------------")
    interessa = ("Sample Specification:", "Channel Map:", "Base Volume:",
                 "Volume:", "Latency:", "Active Port:", "Mute:")
    linhas = [ln for ln in _bloco_da_source(no) if ln.strip().startswith(interessa)]
    for linha in linhas or ["    (nó sem bloco no `pactl list sources`)"]:
        print(f"   {linha.strip()}")
    print()
    print("   O DESTINO é s16le 1ch 48000Hz — o `module-pipe-source` do canal.")
    print("   Toda diferença acima vira remix ou reamostragem no pipewire-pulse,")
    print("   e HOJE nenhuma régua desta casa a enxerga.")

    print()
    print("  -- H1: O GANHO DE HARDWARE (o estágio que o produto não conhece) -----")
    controles = _mixer_de_captura(indice)
    for linha in controles or ["    (nenhum controle de captura no mixer desta placa)"]:
        print(f"   {linha}")
    print()
    print("   O produto NUNCA escreve aqui: `amixer`/`alsactl`/`snd_ctl` não")
    print("   aparecem em src/, scripts/ nem install.sh. E a `mic.volume` do perfil")
    print("   trava em 0–100% — ATENUA, nunca amplifica, e não fala com este")
    print("   elemento.")
    print()
    print("   O 31% de 25/07/2026 (MIC-USB-01) CAIU. Lido em repouso em 17/09 e")
    print("   de novo em 20/09/2026: 100% / +48,00 dB — o TOPO da faixa. A H1 não")
    print("   morreu, virou do avesso: não é que falte ganho, é que SOBRA ganho e")
    print("   ele não tem dono. Se é analógico ou digital, só o par controlado do")
    print("   `--ganho-plano` separa, e esse passo é com quem usa.")

    print()
    print("  -- A ORIGEM NATIVA (antes do perfil) ---------------------------------")
    nativos = _parametros_nativos(indice)
    for linha in nativos or ["    (não deu para ler os parâmetros nativos)"]:
        print(f"   {linha}")

    print()
    print("-" * 78)
    print("RESUMO: censo feito. O passo 2 (`--canais`) decide a H2 sozinho; o")
    print("        passo 3 mede a H1 mas o VALOR final é de quem usa; o passo 5 é")
    print("        inteiramente de quem usa, por decisão escrita desta casa.")
    print("-" * 78)
    return 0


def _canais(segundos: int) -> int:
    no = _no_do_cabo()
    if not no:
        print("NÃO HÁ nó de captura de DualSense. O passo 0 é de quem usa.")
        return 2
    if shutil.which("parec") is None:
        print("`parec` não está nesta máquina — sem ele não há como ler a origem.")
        return 2

    canais = 2
    print(f"gravando {segundos} s de {no} em {canais} canais, sem converter nada…")
    argv = [
        "parec", f"--device={no}", "--raw", "--format=s16le",
        f"--channels={canais}", "--rate=48000", "--latency-msec=40",
        "--client-name=hefesto-ensaio-mic-no-cabo",
    ]
    try:
        proc = subprocess.run(
            argv, capture_output=True, timeout=segundos + 5, check=False,
            env={**os.environ, "LC_ALL": "C", "PULSE_PROP": "hefesto.interno=1"},
        )
        pcm = proc.stdout
    except subprocess.TimeoutExpired as expirou:
        pcm = expirou.stdout or b""
    except (OSError, subprocess.SubprocessError):
        pcm = b""

    if not pcm:
        print("nada saiu do nó. Confira o mudo do firmware (camada 3) e o mute da rota.")
        return 2

    medidas = _rms_e_pico(pcm, canais)
    print()
    for i, (rms, pico) in enumerate(medidas):
        print(f"  canal {i}: RMS {rms:9.1f}   pico {pico:6d}")
    print()
    vivos = [i for i, (rms, _) in enumerate(medidas) if rms > 0]
    if len(vivos) < canais:
        mortos = [i for i in range(canais) if i not in vivos]
        print("-" * 78)
        print(f"RESUMO: H2 CONFIRMADA — o(s) canal(is) {mortos} não traz(em) sinal, e o")
        print("        remix 2→1 que o pipewire-pulse faz hoje custa ~6 dB de voz.")
        print("-" * 78)
        return 0
    razao = max(r for r, _ in medidas) / max(1e-9, min(r for r, _ in medidas))
    print("-" * 78)
    if razao > 2.0:
        print(f"RESUMO: H2 PROVÁVEL — os dois canais diferem por {razao:.1f}x; um deles")
        print("        é muito mais fraco, e o remix mistura os dois em partes iguais.")
    else:
        print(f"RESUMO: H2 FRACA — os dois canais estão a {razao:.2f}x um do outro; o")
        print("        remix 2→1 é aproximadamente uma média de sinais equivalentes.")
    print("-" * 78)
    return 0


def main() -> int:
    partidor = argparse.ArgumentParser(description=__doc__ and __doc__.splitlines()[0])
    partidor.add_argument("--censo", action="store_true", help="PASSO 1 (padrão)")
    partidor.add_argument("--canais", action="store_true", help="PASSO 2 — decide a H2")
    partidor.add_argument(
        "--descritor",
        action="store_true",
        help="o descritor USB: responde «é S/PDIF?» sem servidor de som",
    )
    partidor.add_argument(
        "--ganho-plano",
        action="store_true",
        help="imprime o protocolo do par controlado do ganho — NÃO mede, NÃO escreve",
    )
    partidor.add_argument("--segundos", type=int, default=10)
    args = partidor.parse_args()
    if args.descritor:
        return _descritor()
    if args.ganho_plano:
        return _ganho_plano()
    if args.canais:
        return _canais(max(1, args.segundos))
    return _censo()


if __name__ == "__main__":
    raise SystemExit(main())
