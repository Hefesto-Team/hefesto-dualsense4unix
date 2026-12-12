from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from hefesto_dualsense4unix.core import banco_do_udev
from hefesto_dualsense4unix.core import formas_do_endereco as _formas
from hefesto_dualsense4unix.core.numeros_da_sony import (
    PAR_DUALSENSE_EDGE_TEXTO,
    PAR_DUALSENSE_TEXTO,
)
from hefesto_dualsense4unix.integrations.usb_pai import RAIZ_HIDRAW

RAIZ_UHID = "/sys/devices/virtual/misc/uhid"
_IDS_DUALSENSE = (PAR_DUALSENSE_TEXTO.upper(), PAR_DUALSENSE_EDGE_TEXTO.upper())

CONFIANCA_LIMPA = "limpa"
CONFIANCA_SUSPEITA = "suspeita"
CONFIANCA_NAO_SEI = "nao_sei"

JANELA_DE_NASCIMENTO_S: float = 5.0

ORCAMENTO_DO_DIARIO_S: float = 8.0

JANELA_DO_DIARIO_S: float = 6 * 3600.0

_RE_UEVENT = re.compile(r"^(HID_PHYS|HID_UNIQ|HID_ID)=(.*)$", re.MULTILINE)

_RE_ESCRITOR = re.compile(r"escritor_cru_detectado.*?nos=\[(?P<nos>[^\]]*)\]")


def mascarar(mac: str) -> str:
    return _formas.mascarar(mac)


def endereco_normalizado(valor: object) -> str:
    return "".join(ch for ch in str(valor or "").lower() if ch in "0123456789abcdef")


@dataclass(frozen=True)
class Instancia:
    instancia: str
    uniq: str
    adaptador: str
    hw_version: str
    input_n: int | None
    hidraw: str | None
    transporte: str

    @property
    def no_radio(self) -> bool:
        return self.transporte == "bt"

    @property
    def apelido(self) -> str:
        return f"{mascarar(self.uniq)} (.{self.instancia})" if self.uniq else f".{self.instancia}"


@dataclass(frozen=True)
class Leitura:
    alvo: Instancia
    confianca: str
    porque: str
    pids_do_escritor: tuple[int, ...] = ()
    nasceu_em: float | None = None

    @property
    def pede_reconexao(self) -> bool:
        return self.confianca == CONFIANCA_SUSPEITA


@dataclass(frozen=True)
class Nascimento:
    instancia: str
    quando: float
    no: str
    transporte: str
    escritor: tuple[int, ...] = ()
    sujo: bool = False
    escritor_conhecido: bool = True


@dataclass(frozen=True)
class Carimbo:
    leitura: Leitura
    visto_em: float
    carimbado_em: float
    firme: bool = False
    nasceu_sob_nossos_olhos: bool = False

    @property
    def instancia(self) -> str:
        return self.leitura.alvo.instancia

    @property
    def uniq(self) -> str:
        return self.leitura.alvo.uniq

    @property
    def hw_version(self) -> str:
        return self.leitura.alvo.hw_version

    @property
    def confianca(self) -> str:
        return self.leitura.confianca

    @property
    def porque(self) -> str:
        return self.leitura.porque

    @property
    def pede_reconexao(self) -> bool:
        return self.leitura.pede_reconexao


Sonda = Callable[[Iterable[str] | None], Mapping[str, Sequence[int]]]

LeitorDeNascimentos = Callable[[], Mapping[str, Nascimento] | None]


def instancias_dualsense(raiz_uhid: str = RAIZ_UHID) -> list[Instancia]:
    achadas: list[Instancia] = []
    try:
        nomes = sorted(os.listdir(raiz_uhid))
    except OSError:
        return achadas
    from hefesto_dualsense4unix.integrations import pad_usb

    for nome in nomes:
        if not any(ident in nome.upper() for ident in _IDS_DUALSENSE):
            continue
        base = os.path.join(raiz_uhid, nome)
        campos: dict[str, str] = {}
        try:
            with open(os.path.join(base, "uevent"), encoding="utf-8") as fh:
                for chave, valor in _RE_UEVENT.findall(fh.read()):
                    campos[chave] = valor.strip()
        except OSError:
            continue
        if pad_usb.e_pad_nosso(
            os.path.join(RAIZ_UHID, nome),
            phys=campos.get("HID_PHYS", ""),
            uniq=campos.get("HID_UNIQ", ""),
            bus=pad_usb.bus_do_hid_id(campos.get("HID_ID", "")),
        ):
            continue
        instancia = nome.rsplit(".", 1)[-1]
        bus = campos.get("HID_ID", "").split(":")[0].lower()
        transporte = "bt" if bus == "0005" else "usb"
        achadas.append(
            Instancia(
                instancia=instancia,
                uniq=campos.get("HID_UNIQ", ""),
                adaptador=campos.get("HID_PHYS", ""),
                hw_version=_ler(os.path.join(base, "hardware_version")),
                input_n=_primeiro_input(base),
                hidraw=_primeiro_hidraw(base),
                transporte=transporte,
            )
        )
    return achadas


def _ler(caminho: str) -> str:
    try:
        with open(caminho, encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _primeiro_input(base: str) -> int | None:
    try:
        nomes = sorted(os.listdir(os.path.join(base, "input")))
    except OSError:
        return None
    for nome in nomes:
        if nome.startswith("input"):
            with contextlib.suppress(ValueError):
                return int(nome[5:])
    return None


def _primeiro_hidraw(base: str) -> str | None:
    try:
        nomes = sorted(os.listdir(os.path.join(base, "hidraw")))
    except OSError:
        return None
    return f"/dev/{nomes[0]}" if nomes else None


def nascimentos_do_udev(
    instancias: Sequence[Instancia] | None = None,
    *,
    unidade: str = "hefesto-dualsense4unix.service",
    orcamento_s: float = ORCAMENTO_DO_DIARIO_S,
    janela_s: float = JANELA_DE_NASCIMENTO_S,
    desde_s: float = JANELA_DO_DIARIO_S,
    raiz_uhid: str = RAIZ_UHID,
    perguntar: Callable[[str, str], str | None] | None = None,
    relogio: Callable[[], float] = time.monotonic,
) -> dict[str, Nascimento] | None:
    vivas = list(instancias) if instancias is not None else instancias_dualsense(raiz_uhid)
    pergunta = perguntar or banco_do_udev.propriedade_do_syspath
    agora = relogio()
    nascimentos: dict[str, Nascimento] = {}
    perguntou = respondeu = 0
    for viva in vivas:
        if not viva.hidraw:
            continue
        perguntou += 1
        no = os.path.basename(viva.hidraw)
        usec = pergunta(f"{RAIZ_HIDRAW}/{no}", "USEC_INITIALIZED") or ""
        if not (usec.isascii() and usec.isdigit()):
            continue
        quando = int(usec) / 1e6
        respondeu += 1
        if desde_s > 0 and quando < agora - desde_s:
            continue
        chave = viva.instancia.lower()
        nascimentos[chave] = Nascimento(
            instancia=chave, quando=quando, no=viva.hidraw, transporte=viva.transporte
        )
    if perguntou and not respondeu:
        return None
    if not nascimentos:
        return {}

    daemon = _linhas_do_diario(
        ["journalctl", "--user", "-u", unidade, "-b", "-o", "json", *_recorte_do_diario(desde_s)],
        orcamento_s,
    )
    if daemon is None:
        return {
            chave: replace(nasc, escritor_conhecido=False)
            for chave, nasc in nascimentos.items()
        }
    return casar_escritores(nascimentos, deteccoes_de_escritor(daemon), janela_s)


def deteccoes_de_escritor(
    linhas: Iterable[tuple[float, str]],
) -> list[tuple[float, frozenset[str], tuple[int, ...]]]:
    achadas: list[tuple[float, frozenset[str], tuple[int, ...]]] = []
    for quando, texto in linhas:
        achou = _RE_ESCRITOR.search(texto)
        if not achou:
            continue
        nos = frozenset(
            n.strip().strip("'\"") for n in achou.group("nos").split(",") if n.strip()
        )
        pids: tuple[int, ...] = ()
        if "pids=" in texto:
            pids = tuple(int(p) for p in re.findall(r"\d+", texto.split("pids=")[-1]))
        achadas.append((quando, nos, pids))
    return achadas


def casar_escritores(
    nascimentos: Mapping[str, Nascimento],
    deteccoes: Iterable[tuple[float, frozenset[str], tuple[int, ...]]],
    janela_s: float = JANELA_DE_NASCIMENTO_S,
) -> dict[str, Nascimento]:
    casados = dict(nascimentos)
    for quando, nos, pids in deteccoes:
        for chave, nasc in list(casados.items()):
            if nasc.no in nos and -1.0 <= quando - nasc.quando <= janela_s:
                casados[chave] = Nascimento(
                    instancia=nasc.instancia,
                    quando=nasc.quando,
                    no=nasc.no,
                    transporte=nasc.transporte,
                    escritor=pids,
                    sujo=True,
                )
    return casados


def _recorte_do_diario(desde_s: float) -> list[str]:
    if desde_s <= 0:
        return []
    return ["-S", f"@{int(time.time() - float(desde_s))}"]


def _linhas_do_diario(
    argv: Sequence[str], orcamento_s: float
) -> list[tuple[float, str]] | None:
    try:
        proc = subprocess.run(
            list(argv),
            capture_output=True,
            timeout=orcamento_s,
            check=False,
            text=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    linhas: list[tuple[float, str]] = []
    for linha in proc.stdout.splitlines():
        try:
            evento = json.loads(linha)
        except (ValueError, TypeError):
            continue
        mensagem = evento.get("MESSAGE")
        if not isinstance(mensagem, str):
            continue
        with contextlib.suppress(TypeError, ValueError):
            linhas.append((int(evento["__MONOTONIC_TIMESTAMP"]) / 1e6, mensagem))
    return linhas


def veredito_do_nascimento(
    *,
    instancias: Sequence[Instancia] | None = None,
    nascimentos: Mapping[str, Nascimento] | None = None,
    raiz_uhid: str = RAIZ_UHID,
    leitor: LeitorDeNascimentos | None = None,
) -> list[Leitura]:
    alvos = list(instancias) if instancias is not None else instancias_dualsense(raiz_uhid)
    if nascimentos is None:
        nascimentos = (leitor or (lambda: nascimentos_do_udev(alvos)))()
    return [_veredito(alvo, nascimentos) for alvo in alvos]


def _veredito(
    alvo: Instancia, nascimentos: Mapping[str, Nascimento] | None
) -> Leitura:
    if not alvo.no_radio:
        return Leitura(
            alvo=alvo,
            confianca=CONFIANCA_LIMPA,
            porque="no cabo — o travamento é do rádio, e pelo cabo a barra sempre obedeceu",
        )
    if nascimentos is None:
        return Leitura(
            alvo=alvo,
            confianca=CONFIANCA_NAO_SEI,
            porque=(
                "o sistema não disse quando esta conexão nasceu — sem isso "
                "não dá para saber como nasceu"
            ),
        )
    nasc = nascimentos.get(alvo.instancia.lower())
    if nasc is None:
        return Leitura(
            alvo=alvo,
            confianca=CONFIANCA_NAO_SEI,
            porque=(
                "esta conexão é mais velha que o diário desta sessão — "
                "não dá para saber como nasceu"
            ),
        )
    if nasc.sujo:
        quantos = len(nasc.escritor)
        quem = f"{quantos} processo(s)" if quantos else "outro processo"
        return Leitura(
            alvo=alvo,
            confianca=CONFIANCA_SUSPEITA,
            porque=(
                f"nasceu com {quem} segurando o nó do controle — nesta "
                "condição a barra pode não obedecer, e reconectar devolve"
            ),
            pids_do_escritor=nasc.escritor,
            nasceu_em=nasc.quando,
        )
    if not nasc.escritor_conhecido:
        return Leitura(
            alvo=alvo,
            confianca=CONFIANCA_NAO_SEI,
            porque=(
                "o udev registrou o nascimento desta conexão, mas o diário do "
                "daemon não pôde ser lido — não dá para saber se alguém segurava "
                "o nó na hora"
            ),
            nasceu_em=nasc.quando,
        )
    return Leitura(
        alvo=alvo,
        confianca=CONFIANCA_LIMPA,
        porque="nasceu com o nó livre — nenhuma disputa registrada no nascimento",
        nasceu_em=nasc.quando,
    )


class CartorioDoNascimento:
    def __init__(self, *, janela_s: float = JANELA_DE_NASCIMENTO_S) -> None:
        self._janela_s = float(janela_s)
        self._carimbos: dict[str, Carimbo] = {}
        self._vistas: dict[str, tuple[float, bool]] = {}
        self._ja_observou = False

    def observar(
        self, instancias: Iterable[Instancia], agora: float
    ) -> list[Instancia]:
        vivas: dict[str, Instancia] = {}
        for alvo in instancias:
            vivas[alvo.instancia.lower()] = alvo
        for morta in [c for c in self._carimbos if c not in vivas]:
            del self._carimbos[morta]
        for morta in [v for v in self._vistas if v not in vivas]:
            del self._vistas[morta]
        for chave in vivas:
            if chave not in self._vistas:
                self._vistas[chave] = (float(agora), self._ja_observou)
        self._ja_observou = True
        return [
            alvo
            for chave, alvo in vivas.items()
            if not (chave in self._carimbos and self._carimbos[chave].firme)
        ]

    def carimbar(
        self,
        leituras: Iterable[Leitura],
        agora: float,
        *,
        nos_segurados: Collection[str] = (),
    ) -> list[Carimbo]:
        gravados: list[Carimbo] = []
        for leitura in leituras:
            chave = leitura.alvo.instancia.lower()
            visto_em, sob_olhos = self._vistas.get(chave, (float(agora), False))
            fechou = (float(agora) - visto_em) >= self._janela_s
            final = leitura
            if (
                not final.pede_reconexao
                and sob_olhos
                and not fechou
                and leitura.alvo.hidraw
                and leitura.alvo.hidraw in nos_segurados
                and leitura.alvo.no_radio
            ):
                final = replace(
                    final,
                    confianca=CONFIANCA_SUSPEITA,
                    porque=(
                        "nasceu com outro processo segurando o nó do controle "
                        "(visto pela sonda do próprio daemon, no tique em que a "
                        "conexão apareceu) — nesta condição a barra pode não "
                        "obedecer, e reconectar devolve"
                    ),
                )
            antigo = self._carimbos.get(chave)
            if antigo is not None and antigo.pede_reconexao:
                final = antigo.leitura
            carimbo = Carimbo(
                leitura=final,
                visto_em=visto_em,
                carimbado_em=float(agora),
                firme=(
                    fechou or final.pede_reconexao or not final.alvo.no_radio
                ),
                nasceu_sob_nossos_olhos=sob_olhos,
            )
            self._carimbos[chave] = carimbo
            gravados.append(carimbo)
        return gravados

    def da_instancia(self, instancia: str) -> Carimbo | None:
        return self._carimbos.get(str(instancia).lower())

    def do_uniq(self, uniq: str) -> Carimbo | None:
        alvo = endereco_normalizado(uniq)
        if not alvo:
            return None
        for carimbo in self._carimbos.values():
            if endereco_normalizado(carimbo.uniq) == alvo:
                return carimbo
        return None

    def do_hw_version(self, hw_version: str) -> list[Carimbo]:
        alvo = str(hw_version).lower()
        return [c for c in self._carimbos.values() if c.hw_version.lower() == alvo]

    def todos(self) -> list[Carimbo]:
        return [self._carimbos[c] for c in sorted(self._carimbos)]

    def condenados(self) -> list[Carimbo]:
        return [c for c in self.todos() if c.pede_reconexao]


def limpo_para_conectar(
    *, sonda: Sonda | None = None
) -> tuple[str, str, tuple[int, ...]]:
    if sonda is None:
        try:
            from hefesto_dualsense4unix.core.escritor_cru import holders_de_hidraw
        except ImportError:
            return (
                CONFIANCA_NAO_SEI,
                "a sonda de quem segura o nó não está disponível nesta instalação",
                (),
            )
        sonda = holders_de_hidraw
    try:
        segurados = sonda(None)
    except OSError:
        return (CONFIANCA_NAO_SEI, "a sonda de quem segura o nó falhou", ())
    pids = tuple(sorted({p for lista in segurados.values() for p in lista}))
    if pids:
        return (
            CONFIANCA_SUSPEITA,
            "outro processo está segurando nó de controle agora — reconectar "
            "nesta condição faz a conexão nova nascer travada igual",
            pids,
        )
    return (
        CONFIANCA_LIMPA,
        "nenhum outro processo está segurando nó de controle — é hora boa de reconectar",
        (),
    )


def relatorio(leituras: Sequence[Leitura]) -> str:
    if not leituras:
        return "Nenhum DualSense conectado."
    marca = {
        CONFIANCA_LIMPA: "●",
        CONFIANCA_SUSPEITA: "▲",
        CONFIANCA_NAO_SEI: "○",
    }
    linhas = []
    for leitura in leituras:
        linhas.append(
            f"{marca.get(leitura.confianca, '○')} {leitura.alvo.apelido}: {leitura.porque}"
        )
    suspeitas = sum(1 for leitura in leituras if leitura.pede_reconexao)
    if suspeitas:
        linhas.append("")
        linhas.append(
            f"{suspeitas} conexão(ões) suspeita(s). A cura medida é reconectar: "
            "Disconnect pelo BlueZ (não precisa de sudo) e o botão PS — MAS só "
            "com a mesa limpa, senão a conexão nova nasce travada igual."
        )
    return "\n".join(linhas)


def main(argv: Sequence[str] | None = None) -> int:
    analisador = argparse.ArgumentParser(
        prog="sinal-da-barra",
        description=(
            "Diz se cada DualSense conectado nasceu com o nó disputado. "
            "NÃO lê a lâmpada: nenhuma leitura de lâmpada existe."
        ),
    )
    analisador.add_argument("--json", action="store_true", help="saída de máquina")
    analisador.add_argument(
        "--agora",
        action="store_true",
        help="responde só 'é hora boa de reconectar?' (prognóstico)",
    )
    opcoes = analisador.parse_args(argv)

    if opcoes.agora:
        confianca, porque, pids = limpo_para_conectar()
        if opcoes.json:
            print(
                json.dumps(
                    {"confianca": confianca, "porque": porque, "pids": list(pids)},
                    ensure_ascii=False,
                )
            )
        else:
            print(f"{confianca}: {porque}")
        return 0 if confianca == CONFIANCA_LIMPA else 1

    leituras = veredito_do_nascimento()
    if opcoes.json:
        print(
            json.dumps(
                [
                    {
                        "instancia": leitura.alvo.instancia,
                        "uniq": mascarar(leitura.alvo.uniq),
                        "transporte": leitura.alvo.transporte,
                        "hw_version": leitura.alvo.hw_version,
                        "confianca": leitura.confianca,
                        "porque": leitura.porque,
                    }
                    for leitura in leituras
                ],
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(relatorio(leituras))
    return 1 if any(leitura.pede_reconexao for leitura in leituras) else 0


if __name__ == "__main__":
    sys.exit(main())
