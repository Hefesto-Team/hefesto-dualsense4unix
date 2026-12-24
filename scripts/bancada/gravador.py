from __future__ import annotations

import argparse
import datetime
import fcntl
import gzip
import json
import os
import select
import sys
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

if __package__ in (None, ""):
    sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2] / "src")]

from bancada import controle as ct

ANTES_S, DEPOIS_S, PRAZO_S, REPOUSO_S = 0.25, 0.25, 25.0, 2.0
PRODUTOS = {0x0CE6: "dualsense", 0x0DF2: "edge", 0x05C4: "dualshock4", 0x09CC: "dualshock4"}
TENTATIVAS = 5
CABE_NA_RESPOSTA, MENOR_RESPOSTA = 64, 16
ASSINATURA_DA_PECA = slice(55, 63)
GIRO_DE_QUEM_MEXE = 500


@dataclass
class Visto:
    botoes: set[str] = field(default_factory=set)
    menor: dict[str, int] = field(default_factory=dict)
    maior: dict[str, int] = field(default_factory=dict)
    dedos: int = 0
    arrasto: int = 0
    giro: int = 0
    inclinou: int = 0
    fones: set[bool] = field(default_factory=set)
    _x: list[int] = field(default_factory=list)
    _acel: tuple[int, int, int] | None = None

    def somar(self, estado: ct.Estado) -> None:
        self.botoes |= estado.botoes
        for nome, valor in estado.eixos.items():
            self.menor[nome] = min(valor, self.menor.get(nome, 255))
            self.maior[nome] = max(valor, self.maior.get(nome, 0))
        self.dedos = max(self.dedos, len(estado.dedos))
        if estado.dedos:
            self._x.append(estado.dedos[0][0])
            self.arrasto = max(self._x) - min(self._x)
        self.giro = max(self.giro, *(abs(v) for v in estado.giro))
        self._acel = self._acel or estado.aceleracao
        self.inclinou = max(self.inclinou, *(abs(a - b) for a, b in zip(estado.aceleracao, self._acel, strict=True)))
        self.fones.add(estado.fone)


Confere = Callable[[Visto], bool]


@dataclass(frozen=True)
class Pedido:
    nome: str
    texto: str
    chegou: Confere
    modelos: tuple[str, ...] = ("dualsense", "edge", "dualshock4")
    solta: bool = True
    movimento: bool = False


def _aperta(nome: str, texto: str, *modelos: str) -> Pedido:
    return Pedido(nome, texto, lambda v: nome in v.botoes, modelos or Pedido.modelos)


def _roda(x: str, y: str) -> Confere:
    return lambda v: all(v.menor.get(e, 128) < 30 and v.maior.get(e, 128) > 225 for e in (x, y))


ROTEIRO = (
    Pedido("repouso", "Pouse o controle e solte tudo", lambda v: not v.botoes and not v.dedos and v.giro < 200),
    _aperta("cross", "Cruz"), _aperta("circle", "Círculo"), _aperta("square", "Quadrado"),
    _aperta("triangle", "Triângulo"), _aperta("dpad_up", "Seta para cima"), _aperta("dpad_right", "Seta para a direita"),
    _aperta("dpad_down", "Seta para baixo"), _aperta("dpad_left", "Seta para a esquerda"),
    _aperta("l1", "L1"), _aperta("r1", "R1"),
    Pedido("l2", "L2 até o fundo, devagar", lambda v: v.maior.get("l2", 0) > 240),
    Pedido("r2", "R2 até o fundo, devagar", lambda v: v.maior.get("r2", 0) > 240),
    _aperta("l3", "L3 (aperte o analógico esquerdo)"), _aperta("r3", "R3 (aperte o analógico direito)"),
    _aperta("create", "Create (o botão pequeno da esquerda)"),
    _aperta("options", "Options (o botão pequeno da direita)"),
    _aperta("ps", "PS, um toque curto"), _aperta("mic_btn", "O botão do microfone", "dualsense", "edge"),
    _aperta("touchpad", "Aperte o touchpad até clicar"),
    Pedido("analogico_esquerdo", "Uma volta inteira no analógico esquerdo, encostando na borda", _roda("lx", "ly")),
    Pedido("analogico_direito", "Uma volta inteira no analógico direito, encostando na borda", _roda("rx", "ry")),
    Pedido("um_dedo", "Um dedo no touchpad, da esquerda para a direita", lambda v: v.dedos == 1 and v.arrasto > 800),
    Pedido("dois_dedos", "Dois dedos juntos no touchpad", lambda v: v.dedos == 2),
    Pedido("giro", "Gire o controle rápido para um lado e volte", lambda v: v.giro > 2000, movimento=True),
    Pedido("inclina", "Incline o controle de lado e volte", lambda v: v.inclinou > 4000, movimento=True),
    _aperta("fn_esquerdo", "O botão Fn da esquerda", "edge"), _aperta("fn_direito", "O botão Fn da direita", "edge"),
    _aperta("traseira_esquerda", "A traseira da esquerda", "edge"),
    _aperta("traseira_direita", "A traseira da direita", "edge"),
    Pedido("fone_entra", "Ligue um fone no controle", lambda v: v.fones == {False, True}, solta=False),
    Pedido("fone_sai", "Tire o fone", lambda v: v.fones == {False, True}, solta=False),
)


def parado(estado: ct.Estado, movimento: bool) -> bool:
    e = estado.eixos
    if movimento and max(abs(v) for v in estado.giro) > GIRO_DE_QUEM_MEXE:
        return False
    return (not estado.botoes and not estado.dedos and e["l2"] < 10 and e["r2"] < 10
            and all(abs(e[n] - 128) < 30 for n in ct.EIXOS[:4]))


def miolo_do_relatorio(modelo: str, transporte: str, cru: bytes) -> bytes | None:
    if transporte == "cabo":
        return cru[1:64] if len(cru) == 64 and cru[0] == 0x01 else None
    ds4 = modelo == "dualshock4"
    if len(cru) != 78 or cru[0] != (0x11 if ds4 else 0x31):
        return None
    if ct.assinar(bytearray(cru), ct.SEMENTE_ENTRADA) != cru or (not ds4 and cru[1] & 0x02):
        return None
    return cru[3:66] if ds4 else cru[2:65]


def sem_marca_da_peca(modelo: str, miolo: bytes) -> bytes:
    if modelo == "dualshock4":
        return miolo
    limpo = bytearray(miolo)
    limpo[ASSINATURA_DA_PECA] = bytes(8)
    return bytes(limpo)


def forjar_resposta(numero: int, dados: bytes, base: ct.Resposta) -> bytes:
    novo = bytearray(dados)
    if base.endereco is not None:
        novo[1:7] = bytes(6)
        novo[10:16] = bytes(6)
    if numero == 0x20:
        novo[32:44] = bytes(12)
    return ct.assinar(novo, ct.SEMENTE_FEATURE) if base.crc else bytes(novo)


def tem_identidade(texto: str, enderecos: Iterable[str]) -> bool:
    baixo = texto.lower()
    for endereco in enderecos:
        seco = endereco.lower().replace(":", "")
        if len(seco) == 12 and seco != "0" * 12 and (
                seco in baixo or bytes.fromhex(seco)[::-1].hex() in baixo or endereco.lower() in baixo):
            return True
    return False


def gravar_fita(caminho: Path, fita: ct.Fita, enderecos: Iterable[str]) -> None:
    texto = json.dumps({
        "versao": 1, "modelo": fita.modelo, "transporte": fita.transporte, "origem": fita.origem,
        "descritor": fita.descritor.hex(), "respostas": {f"{i:02x}": d.hex() for i, d in fita.respostas.items()},
        "trechos": {n: [[q, m.hex()] for q, m in t.quadros] for n, t in fita.trechos.items()}}, ensure_ascii=False)
    if tem_identidade(texto, enderecos):
        raise ValueError("a gravação ainda tem o endereço do aparelho; nada foi gravado")
    caminho.write_bytes(gzip.compress(texto.encode(), mtime=0))


Fonte = Iterator[tuple[float, bytes]]


def gravar_pedido(pedido: Pedido, modelo: str, fonte: Fonte, prazo_s: float = PRAZO_S) -> ct.Trecho | None:
    visto = Visto()
    guardados: list[tuple[float, bytes]] = []
    inicio = comecou = chegou_em = fim = None
    repouso = pedido.nome == "repouso"
    for instante, miolo in fonte:
        inicio = instante if inicio is None else inicio
        if instante - inicio > prazo_s:
            return None
        estado = ct.ler_miolo(modelo, miolo)
        quieto = parado(estado, pedido.movimento)
        if comecou is None and (not quieto or not pedido.solta or repouso):
            comecou = instante
        visto.somar(estado)
        guardados.append((instante, miolo))
        if comecou is None:
            guardados = [g for g in guardados if g[0] >= instante - ANTES_S]
        chegou = pedido.chegou(visto)
        if repouso:
            if not chegou:
                visto, guardados, comecou = Visto(), [], None
            elif comecou is not None and instante - comecou >= REPOUSO_S:
                break
            continue
        chegou_em = instante if chegou and chegou_em is None else chegou_em
        if chegou_em is None:
            if quieto and comecou is not None and pedido.solta and not pedido.movimento:
                visto, guardados, comecou = Visto(), guardados[-1:], None
        elif quieto or not pedido.solta:
            fim = instante if fim is None else fim
            if instante - fim >= DEPOIS_S:
                break
        else:
            fim = None
    else:
        return None
    zero = guardados[0][0]
    return ct.Trecho(pedido.nome, tuple(
        (int((quando - zero) * 1e6), sem_marca_da_peca(modelo, miolo)) for quando, miolo in guardados))


def ler_resposta(fd: int, numero: int) -> bytes | None:
    pedido = (3 << 30) | (CABE_NA_RESPOSTA << 16) | (ord("H") << 8) | 0x07
    for _ in range(TENTATIVAS):
        cru = bytearray(CABE_NA_RESPOSTA)
        cru[0] = numero
        try:
            veio = fcntl.ioctl(fd, pedido, cru, True)
        except OSError:
            continue
        if veio >= MENOR_RESPOSTA and cru[0] == numero:
            return bytes(cru[:veio])
    return None


def abrir_para_ler(no: str) -> int:
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import abrir_hidraw

    try:
        return os.open(no, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    except PermissionError:
        fd = abrir_hidraw(no, escrita=False).fd
    os.set_blocking(fd, False)
    return fd


class AparelhoDeVerdade:
    def __init__(self, no: str, raiz: Path = Path("/sys/class/hidraw")) -> None:
        from hefesto_dualsense4unix.integrations.pad_usb import e_hidraw_de_pad_nosso

        if e_hidraw_de_pad_nosso(no, raiz_class_hidraw=str(raiz)):
            raise ValueError(f"{no} é um controle virtual do Hefesto")
        pasta = raiz / Path(no).name / "device"
        linhas = (pasta / "uevent").read_text(encoding="utf-8").splitlines()
        campos = dict(linha.split("=", 1) for linha in linhas if "=" in linha)
        barramento, marca, produto = (int(n, 16) for n in campos["HID_ID"].split(":"))
        if marca != ct.SONY or produto not in PRODUTOS or barramento not in ct.BARRAMENTO.values():
            raise ValueError(f"{no} não é um controle que o gravador conhece: {campos['HID_ID']}")
        self.modelo = PRODUTOS[produto]
        self.transporte = "cabo" if barramento == ct.BARRAMENTO["cabo"] else "radio"
        self.descritor = (pasta / "report_descriptor").read_bytes()
        self.enderecos = {campos.get("HID_UNIQ", ""), campos.get("HID_PHYS", "")}
        self.origem = "controle virtual" if campos.get("HID_UNIQ", "").startswith(ct.FAIXA_FORJADA) else "captura real"
        self.fd = abrir_para_ler(no)

    def respostas(self) -> dict[int, bytes]:
        prontas = {}
        for numero, base in ct.ler_corpo(self.modelo, self.transporte).respostas.items():
            dados = ler_resposta(self.fd, numero)
            if dados is None:
                continue
            if base.endereco is not None:
                self.enderecos |= {dados[i:i + 6][::-1].hex(":") for i in (1, 10)}
            prontas[numero] = forjar_resposta(numero, dados, base)
        return prontas

    def miolos(self) -> Fonte:
        try:
            while select.select([self.fd], [], [], 0)[0]:
                os.read(self.fd, 128)
            while select.select([self.fd], [], [], 5.0)[0]:
                miolo = miolo_do_relatorio(self.modelo, self.transporte, os.read(self.fd, 128))
                if miolo is not None:
                    yield time.monotonic(), miolo
        except OSError:
            return


def pedidos_do_modelo(modelo: str, so: str = "") -> list[Pedido]:
    return [p for p in ROTEIRO if modelo in p.modelos and (not so or p.nome in so.split(","))]


def rodar(aparelho: AparelhoDeVerdade, saida: Path, so: str = "", dizer: Callable[[str], None] = print) -> int:
    respostas = aparelho.respostas()
    pedidos = pedidos_do_modelo(aparelho.modelo, so)
    trechos: dict[str, ct.Trecho] = {}
    for n, pedido in enumerate(pedidos, 1):
        dizer(f"\n[{n}/{len(pedidos)}] {pedido.texto}")
        trecho = gravar_pedido(pedido, aparelho.modelo, aparelho.miolos())
        if trecho is not None:
            trechos[pedido.nome] = trecho
        dizer("    Chegou." if trecho else "    Não chegou. Segue o próximo.")
    dia = datetime.date.today().isoformat()
    fita = ct.Fita(aparelho.modelo, aparelho.transporte, f"{aparelho.origem}: {dia}", aparelho.descritor, respostas, trechos)
    caminho = saida / f"{aparelho.modelo}-{aparelho.transporte}-{dia}.json.gz"
    saida.mkdir(parents=True, exist_ok=True)
    gravar_fita(caminho, fita, aparelho.enderecos)
    faltaram = [p.nome for p in pedidos if p.nome not in trechos]
    dizer(f"\nGravado em {caminho}: {len(trechos)} gestos, {caminho.stat().st_size // 1024} KiB.")
    dizer(f"Respostas lidas: {', '.join(f'0x{i:02x}' for i in respostas) or 'nenhuma'}.")
    dizer(f"Faltaram: {', '.join(faltaram) or 'nenhum'}.")
    return 1 if faltaram else 0


def main() -> int:
    fala = argparse.ArgumentParser(prog="gravador.py", description="Grava um controle de verdade, só lendo o nó dele.")
    fala.add_argument("no", nargs="?", help="o nó do controle, /dev/hidrawN")
    fala.add_argument("--saida", type=Path, default=ct.GRAVACOES)
    fala.add_argument("--so", default="", help="só estes gestos, separados por vírgula")
    fala.add_argument("--listar", action="store_true", help="mostra o roteiro e sai")
    opcoes = fala.parse_args()
    if opcoes.listar or not opcoes.no:
        for pedido in ROTEIRO:
            print(f"{pedido.nome:20} {pedido.texto}")
        return 0
    return rodar(AparelhoDeVerdade(opcoes.no), opcoes.saida, opcoes.so)


if __name__ == "__main__":
    raise SystemExit(main())
