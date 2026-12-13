from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[3] / "utils"))

from arquivo_de_terceiro import escrever

_CAMPO = r"^{}:[ \t]*(?P<valor>[^\r\n]*?)[ \t]*$"
_RUNNER = re.compile(_CAMPO.format("Runner"), re.MULTILINE)
_NOME = re.compile(_CAMPO.format("Name"), re.MULTILINE)


def _sem_aspas(valor: str) -> str:
    if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "'\"":
        return valor[1:-1]
    return valor


def _pelo_proton(runners: Path, runner: str) -> bool:
    if not runner or runner.startswith("sys-"):
        return False
    pasta = runners / runner
    if (pasta / "proton").is_file():
        return True
    nome = runner.casefold()
    return not pasta.exists() and "proton" in nome and "wine" not in nome


class Casa:
    def __init__(self, runners: Path, pino: str, modo: str) -> None:
        self.runners, self.garrafas = runners, runners.parent / "bottles"
        self.pino, self.modo = pino, modo
        self.fixados = 0
        self.fora: list[dict[str, str]] = []
        self.pede_o_proton = False

    def _fica(self, nome: str, porque: str) -> None:
        self.fora.append({"nome": nome, "porque": porque})

    def _ler(self) -> list[tuple[Path, str, str, re.Match[str], bool]]:
        lidas = []
        for pasta in sorted(self.garrafas.iterdir()):
            arquivo = pasta / "bottle.yml"
            try:
                if not arquivo.is_file():
                    continue
                texto = arquivo.read_text(encoding="utf-8")
                runner = _RUNNER.search(texto)
                pelo_proton = runner is not None and _pelo_proton(
                    self.runners, _sem_aspas(runner["valor"]))
            except (OSError, ValueError):
                self._fica(pasta.name, "ilegivel")
                continue
            achado = _NOME.search(texto)
            nome = (_sem_aspas(achado["valor"]) if achado else "") or pasta.name
            if runner is None:
                self._fica(nome, "ilegivel")
                continue
            lidas.append((arquivo, nome, texto, runner, pelo_proton))
        return lidas

    def fixar(self) -> None:
        try:
            if not self.garrafas.is_dir():
                return
            if self.pino and self.modo == "aberto":
                self._fica("", "aberto")
            lidas = self._ler()
        except OSError:
            self._fica("", "ilegivel")
            return
        for arquivo, nome, texto, runner, pelo_proton in lidas:
            self.pede_o_proton |= pelo_proton
            if self.pino and _sem_aspas(runner["valor"]) == Path(self.pino).name:
                continue
            if not pelo_proton:
                self._fica(nome, "pelo_wine")
            elif not self.pino:
                continue
            elif self.modo != "fixar":
                self._fica(nome, "ainda_nao")
            else:
                try:
                    inicio, fim = runner.span("valor")
                    escrever(arquivo, texto[:inicio] + Path(self.pino).name + texto[fim:],
                             familia="hefesto-proton")
                    self.fixados += 1
                except OSError:
                    self._fica(nome, "ilegivel")
        if self.pede_o_proton and not self.pino:
            self.fora.insert(0, {"nome": "", "porque": "sem_o_pino"})


def main() -> None:
    casas = [Casa(Path(runners), pino, os.environ["HEFESTO_FIXADOR"])
             for runners, pino in json.loads(os.environ["HEFESTO_PROTON_EM"]).items()]
    for casa in casas:
        casa.fixar()
    print(json.dumps({"fixados": sum(c.fixados for c in casas),
                      "fora": [x for c in casas for x in c.fora],
                      "proton_em": [str(c.runners) for c in casas if c.pede_o_proton]}))


if __name__ == "__main__":
    main()
