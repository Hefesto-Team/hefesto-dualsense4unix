from __future__ import annotations

import importlib.util
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

SCRIPTS = Path(__file__).resolve().parent.parent
ENV_CONHECIDOS = "WIKI_ENDERECOS_CONHECIDOS"


def carregar(nome: str) -> ModuleType:
    alvo = SCRIPTS / f"{nome}.py"
    spec = importlib.util.spec_from_file_location(f"_wiki_{nome}", alvo)
    if spec is None or spec.loader is None:
        raise ImportError(str(alvo))
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


@dataclass
class Veredito:
    seguradas: dict[str, list[str]] = field(default_factory=dict)
    nao_medido: list[str] = field(default_factory=list)

    def segura(self, pagina: str, motivo: str) -> None:
        self.seguradas.setdefault(pagina, []).append(motivo)


def _linhas(texto: str) -> list[tuple[int, str]]:
    return list(enumerate(texto.splitlines(), 1))


def conhecidos_do_ambiente() -> list[str]:
    return [v for v in re.split(r"[\s,;]+", os.environ.get(ENV_CONHECIDOS, "")) if v]


def endereco_de_radio(paginas: dict[str, str], veredito: Veredito, conhecidos: list[str] | None) -> None:
    portao = carregar("check_endereco_de_radio")
    if conhecidos is None:
        conhecidos = conhecidos_do_ambiente()
        if not conhecidos:
            veredito.nao_medido.append(f"endereço: a lista de endereços conhecidos não chegou ({ENV_CONHECIDOS})")
            return
    if any(portao.octetos_de(c) is None for c in conhecidos):
        veredito.nao_medido.append(f"endereço: há endereço da lista que não se lê ({ENV_CONHECIDOS})")
        return
    acusados = [o for o in (portao.octetos_de(c) for c in conhecidos) if o]
    achados: list[tuple[str, int, str]] = []
    for nome, texto in paginas.items():
        for numero, linha in _linhas(texto):
            if portao.ISENCAO.search(linha):
                continue
            for rotulo, achou in (("MAC real", portao.acusa_mac(linha)), ("serial USB", portao.acusa_serial(linha)),
                                  ("nó de som", portao.acusa_no(linha))):
                for a in achou:
                    achados.append((nome, numero, rotulo))
                    acusados.append(portao.octetos_de(a) or ())
    pedacos = portao.pedacos_dos_acusados([o for o in dict.fromkeys(acusados) if o])
    for nome, texto in paginas.items():
        for numero, linha in _linhas(texto) if pedacos else ():
            if not portao.ISENCAO.search(linha) and portao.acusa_pedaco(linha, pedacos):
                achados.append((nome, numero, "pedaço de endereço"))
    for nome, numero, rotulo in dict.fromkeys(achados):
        veredito.segura(nome, f"{nome}:{numero}: endereço [{rotulo}]")


def rastro(paginas: dict[str, str], veredito: Veredito) -> None:
    lista = carregar("check_autoria")._lista()
    if lista is None:
        veredito.nao_medido.append("rastro: a lista de termos não chegou (AUTORIA_VEDADOS ou `git config autoria.vedados`)")
        return
    if lista.invalidas:
        veredito.nao_medido.append("rastro: há linhas da lista que não se leem")
        return
    for nome, texto in paginas.items():
        for numero, linha in _linhas(texto):
            if lista.vedado(linha, 1):
                veredito.segura(nome, f"{nome}:{numero}: rastro [termo da lista]")


def vocabulario(paginas: dict[str, str], veredito: Veredito) -> None:
    portao = carregar("check_o_vocabulario_vedado_fica_fora")
    texto_da_lista = portao.texto_da_lista(None)
    if texto_da_lista is None:
        veredito.nao_medido.append(f"vocabulário: a lista não chegou ({portao.ENV_LISTA})")
        return
    termos, _ = portao.ler_lista(texto_da_lista)
    if not termos:
        veredito.nao_medido.append(f"vocabulário: a lista chegou sem termo ({portao.ENV_LISTA})")
        return
    for nome, texto in paginas.items():
        for numero, linha in _linhas(texto):
            for n, termo in enumerate(termos, 1):
                if termo.search(linha):
                    veredito.segura(nome, f"{nome}:{numero}: vocabulário [termo nº {n}]")


def medir(paginas: dict[str, str], *, conhecidos: list[str] | None = None) -> Veredito:
    veredito = Veredito()
    endereco_de_radio(paginas, veredito, conhecidos)
    rastro(paginas, veredito)
    vocabulario(paginas, veredito)
    return veredito
