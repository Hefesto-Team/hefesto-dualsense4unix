"""O registro da instalação: o que o install deixou pronto, o que espera o reinício e o que pulou.

O ``install.sh`` grava o ``instalacao.json`` na pasta de estado do usuário no fim de toda
instalação de verdade, de qualquer família de pacotes, com ou sem a senha; a tela dos primeiros
passos só o lê. Só a biblioteca padrão: o install o chama com ``python3 -I``. Uso::

    python3 -I registro_da_instalacao.py gravar --grupo pronto|reiniciar|fora \
        [--regra /etc/sudoers.d/49-hefesto-<id>: …]… [--reinicio TEXTO]… [--pulos ARQUIVO]
        [--raiz /]
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import pathlib
import sys
import tempfile
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

APP = "hefesto-dualsense4unix"
ARQUIVO = "instalacao.json"
VERSAO = 1

REGRAS = ("bt-ponte", "placa", "atualizador")
PREFIXO_DA_REGRA = "/etc/sudoers.d/49-hefesto-"
GRAVADA, FORA = "gravada", "fora"

GRUPOS = ("pronto", "reiniciar", "fora")

REGRA_DO_CABO = "etc/udev/rules.d/73-hefesto-ps5-controller.rules"
REGRA_DO_VIRTUAL = "etc/udev/rules.d/71-uinput.rules"

BOOT_ID = "proc/sys/kernel/random/boot_id"


def pasta_de_estado() -> pathlib.Path:
    """A pasta de estado do produto, resolvida como o install a resolve."""
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local",
                                                            "state")
    return pathlib.Path(base) / APP


def caminho() -> pathlib.Path:
    return pasta_de_estado() / ARQUIVO


def boot_de_agora(raiz: pathlib.Path | None = None) -> str:
    """O ``boot_id`` do kernel: muda a cada boot, e é o que diz que o reinício aconteceu."""
    try:
        return ((raiz or pathlib.Path("/")) / BOOT_ID).read_text(encoding="ascii").strip()
    except OSError:
        return ""


@dataclass
class Registro:
    """O que a última instalação deixou, lido do disco."""

    regras: dict[str, str] = field(default_factory=dict)
    reinicio: list[str] = field(default_factory=list)
    pulados: list[str] = field(default_factory=list)
    grupo: str = "fora"
    cabo: bool = False
    virtual: bool = False
    boot: str = ""
    gravado_em: float = 0.0

    def gravadas(self) -> frozenset[str]:
        return frozenset(r for r, estado in self.regras.items() if estado == GRAVADA)

    def reinicio_pendente(self, boot: str | None = None) -> list[str]:
        """O que espera o reinício, enquanto o boot é o da instalação; depois dele, nada."""
        agora = boot_de_agora() if boot is None else boot
        if self.boot and agora and agora != self.boot:
            return []
        return list(self.reinicio)

    def como_dicionario(self) -> dict[str, Any]:
        return {"versão": VERSAO, "regras": dict(self.regras), "reinicio": list(self.reinicio),
                "pulados": list(self.pulados), "grupo": self.grupo, "cabo": self.cabo,
                "virtual": self.virtual, "boot": self.boot, "gravado_em": self.gravado_em}


def _lista_de_textos(valor: object) -> list[str]:
    if not isinstance(valor, list):
        return []
    return [str(x) for x in valor if isinstance(x, str) and x.strip()]


def ler(arquivo: pathlib.Path | None = None) -> Registro | None:
    """O registro gravado, ou ``None`` sem arquivo (instalação de antes dele, ou de pacote)."""
    destino = arquivo or caminho()
    if not destino.is_file():
        return None
    try:
        dado = json.loads(destino.read_text(encoding="utf-8"))
    except (OSError, ValueError) as erro:
        print(f"o registro da instalação não se lê ({destino}): {erro}", file=sys.stderr)
        return None
    if not isinstance(dado, dict):
        return None
    regras_lidas = dado.get("regras")
    regras = {str(r): (GRAVADA if e == GRAVADA else FORA)
              for r, e in (regras_lidas.items() if isinstance(regras_lidas, dict) else ())}
    grupo = dado.get("grupo")
    try:
        gravado_em = float(dado.get("gravado_em") or 0.0)
    except (TypeError, ValueError):
        gravado_em = 0.0
    return Registro(regras={r: regras.get(r, FORA) for r in REGRAS},
                    reinicio=_lista_de_textos(dado.get("reinicio")),
                    pulados=_lista_de_textos(dado.get("pulados")),
                    grupo=grupo if grupo in GRUPOS else "fora",
                    cabo=dado.get("cabo") is True, virtual=dado.get("virtual") is True,
                    boot=str(dado.get("boot") or ""), gravado_em=gravado_em)


def regra_da_linha(linha: str) -> str | None:
    """O id da regra numa linha do ``_REGRAS_DO_SUDO_GRAVADAS`` do install, ou ``None``."""
    caminho_da_regra = linha.split(":", 1)[0].strip()
    if not caminho_da_regra.startswith(PREFIXO_DA_REGRA):
        return None
    ident = caminho_da_regra[len(PREFIXO_DA_REGRA):]
    return ident if ident in REGRAS else None


def montar(linhas_das_regras: Sequence[str], reinicio: Sequence[str], pulados: Sequence[str],
           grupo: str, anterior: Registro | None = None, raiz: pathlib.Path | None = None,
           agora: float | None = None) -> Registro:
    """O registro desta instalação. A regra que esta instalação não gravou (pulada pela falta da
    senha, ou pela escolha de instalar sem as regras) fica como a anterior: o arquivo da regra segue
    em ``/etc/sudoers.d`` até o desinstalar, que apaga também este registro."""
    base = raiz or pathlib.Path("/")
    gravadas = {r for r in (regra_da_linha(x) for x in linhas_das_regras) if r}
    antes = anterior.regras if anterior is not None else {}
    regras = {r: GRAVADA if r in gravadas else antes.get(r, FORA) for r in REGRAS}
    vistos: list[str] = []
    for item in reinicio:
        if item.strip() and item not in vistos:
            vistos.append(item)
    return Registro(regras=regras, reinicio=vistos,
                    pulados=[p for p in pulados if p.strip()],
                    grupo=grupo if grupo in GRUPOS else "fora",
                    cabo=(base / REGRA_DO_CABO).is_file(),
                    virtual=(base / REGRA_DO_VIRTUAL).is_file(),
                    boot=boot_de_agora(base),
                    gravado_em=time.time() if agora is None else agora)


def gravar(registro: Registro, arquivo: pathlib.Path | None = None) -> pathlib.Path:
    """Grava inteiro, por troca atômica, com a pasta do produto fechada (``0700``)."""
    destino = arquivo or caminho()
    destino.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descritor, temporario = tempfile.mkstemp(prefix=".instalacao-", dir=destino.parent)
    try:
        with os.fdopen(descritor, "w", encoding="utf-8") as saida:
            json.dump(registro.como_dicionario(), saida, ensure_ascii=False, indent=1)
            saida.write("\n")
        os.replace(temporario, destino)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporario)
        raise
    return destino


def _pulos_do_arquivo(arquivo: str) -> list[str]:
    if not arquivo:
        return []
    try:
        return [x.strip() for x in pathlib.Path(arquivo).read_text(encoding="utf-8").splitlines()
                if x.strip()]
    except OSError:
        return []


def main(argv: Sequence[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(prog="registro_da_instalacao")
    sub = leitor.add_subparsers(dest="pedido", required=True)
    g = sub.add_parser("gravar")
    g.add_argument("--grupo", choices=GRUPOS, required=True)
    g.add_argument("--regra", action="append", default=[])
    g.add_argument("--reinicio", action="append", default=[])
    g.add_argument("--pulos", default="")
    g.add_argument("--raiz", default="/")
    sub.add_parser("ler")
    args = leitor.parse_args(argv)
    if args.pedido == "ler":
        registro = ler()
        print(json.dumps(registro.como_dicionario() if registro else None, ensure_ascii=False))
        return 0
    registro = montar(args.regra, args.reinicio, _pulos_do_arquivo(args.pulos), args.grupo,
                      anterior=ler(), raiz=pathlib.Path(args.raiz))
    try:
        print(gravar(registro))
    except OSError as erro:
        print(f"o registro da instalação não gravou: {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
