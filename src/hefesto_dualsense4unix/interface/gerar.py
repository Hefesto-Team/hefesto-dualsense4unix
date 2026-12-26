from __future__ import annotations

import contextlib
import fcntl
import os
import pathlib
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

AQUI = pathlib.Path(__file__).resolve().parent
PASTA = AQUI / "paginas"
BASE = "01-jogar.html"
DE_ONDE_SAEM = frozenset({".py", ".html", ".css", ".js", ".svg", ".json"})
SO_O_QUE_FALTA = "--so-o-que-falta"
CHAMADA = ("import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); "
           "runpy.run_module(sys.argv.pop(1), run_name='__main__', alter_sys=True)")
PRIMEIROS_PASSOS = ("pagina_dos_primeiros_passos", "primeiros-passos.html")

PAGINAS = {
    "aba01": BASE,
    "aba03": "03-gatilhos.html",
    "aba04": "04-iluminacao.html",
    "aba05": "05-vibracao.html",
    "aba06": "06-navegacao.html",
    "aba07": "07-lancadores.html",
    "aba08": "08-conexoes.html",
    "aba09": "09-sistema.html",
    "aba10": "10-perfis.html",
    "calibrar": "calibrar-sensores.html",
    "mapa": "mapa-do-controle.html",
    "pagina_do_mapa": "mapa-das-portas.html",
    PRIMEIROS_PASSOS[0]: PRIMEIROS_PASSOS[1],
}


class PaginaQueNaoSaiuError(RuntimeError):
    pass


def faltam(pasta: pathlib.Path = PASTA) -> list[str]:
    return [nome for nome in PAGINAS.values() if not (pasta / nome).is_file()]


def vencidas(pasta: pathlib.Path = PASTA) -> bool:
    if faltam(pasta):
        return True
    fontes = [f for f in AQUI.rglob("*") if f.suffix in DE_ONDE_SAEM and pasta not in f.parents]
    fontes += (AQUI.parents[2] / "docs/data").glob("*.csv")
    fontes.append(AQUI.parent / "locale/linguas.json")
    mais_nova = max(f.stat().st_mtime for f in fontes)
    return mais_nova > min((pasta / nome).stat().st_mtime for nome in PAGINAS.values())


def _rodar(modulo: str, saida: pathlib.Path) -> pathlib.Path:
    saida.mkdir(exist_ok=True)
    raiz = str(AQUI.parents[1])
    herdado = os.environ.get("PYTHONPATH", "").split(os.pathsep)
    caminho = os.pathsep.join([raiz, *(p for p in herdado if os.path.isabs(p))])
    feito = subprocess.run(
        [sys.executable, "-c", CHAMADA, raiz, f"hefesto_dualsense4unix.interface.{modulo}"],
        cwd=raiz,
        env={**os.environ, "PYTHONPATH": caminho, "PYTHONSAFEPATH": "1", "PYTHONIOENCODING": "utf-8",
             "PYTHONUTF8": "1", "HEFESTO_ENSAIO": str(saida.resolve())},
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    pagina = saida / PAGINAS[modulo]
    if feito.returncode != 0 or not pagina.is_file():
        raise PaginaQueNaoSaiuError(
            f"{PAGINAS[modulo]}: {(feito.stderr or feito.stdout).strip()[-600:]}")
    return pagina


def _publicar(pagina: pathlib.Path, pasta: pathlib.Path) -> None:
    provisoria = pasta / f".{pagina.name}.nova"
    provisoria.write_bytes(pagina.read_bytes())
    provisoria.chmod(0o644)
    provisoria.replace(pasta / pagina.name)


def gerar(pasta: pathlib.Path = PASTA) -> list[str]:
    modulo_final, _ = PRIMEIROS_PASSOS
    with tempfile.TemporaryDirectory(prefix="hefesto-paginas-") as provisorio:
        tmp = pathlib.Path(provisorio)
        with ThreadPoolExecutor(max_workers=max(2, min(len(PAGINAS), os.cpu_count() or 2))) as fila:
            prontas = list(fila.map(lambda m: _rodar(m, tmp / m),
                                    [m for m in PAGINAS if m != modulo_final]))
        prontas.append(_rodar(modulo_final, tmp / "aba01"))
        for pagina in prontas:
            _publicar(pagina, pasta)
    return [p.name for p in prontas]


@contextlib.contextmanager
def _uma_por_vez(pasta: pathlib.Path) -> Iterator[None]:
    descritor = os.open(pasta, os.O_RDONLY)
    try:
        fcntl.flock(descritor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descritor)


def garantir(pasta: pathlib.Path = PASTA, *, em_dia: bool = False) -> bool:
    precisa = vencidas if em_dia else faltam
    if not precisa(pasta):
        return False
    with _uma_por_vez(pasta):
        if not precisa(pasta):
            return False
        gerar(pasta)
    return True


def main(argv: list[str]) -> int:
    if SO_O_QUE_FALTA in argv:
        garantir()
        return 0
    with _uma_por_vez(PASTA):
        print(f"{len(gerar())} páginas geradas em {PASTA}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
