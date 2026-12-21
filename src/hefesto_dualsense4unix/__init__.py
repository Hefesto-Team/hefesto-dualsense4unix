import os
from collections.abc import Mapping, MutableMapping
from typing import TYPE_CHECKING

FIOS_DO_CALCULO: tuple[str, ...] = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS")
MARCA_DOS_FIOS_DO_CALCULO = "HEFESTO_DUALSENSE4UNIX_FIOS_DO_CALCULO"


def postas_pelo_pacote(environ: Mapping[str, str]) -> frozenset[str]:
    marca = environ.get(MARCA_DOS_FIOS_DO_CALCULO, "")
    return frozenset(n for n in marca.split(":") if n in FIOS_DO_CALCULO)


def um_fio_no_calculo(environ: MutableMapping[str, str]) -> frozenset[str]:
    postas = set(postas_pelo_pacote(environ))
    for nome in FIOS_DO_CALCULO:
        if nome not in environ:
            environ[nome] = "1"
            postas.add(nome)
    if postas:
        environ[MARCA_DOS_FIOS_DO_CALCULO] = ":".join(sorted(postas))
    return frozenset(postas)


um_fio_no_calculo(os.environ)

if TYPE_CHECKING:
    __version__: str
else:

    def _versao_do_codigo() -> str | None:
        import re
        from pathlib import Path

        try:
            raiz = Path(__file__).resolve().parents[2]
            texto = (raiz / "pyproject.toml").read_text(encoding="utf-8")
        except (IndexError, OSError, ValueError):
            texto = ""
        projeto = texto.partition("[project]\n")[2].partition("\n[")[0]
        nome = re.search(r'^name\s*=\s*"([^"]+)"', projeto, re.MULTILINE)
        numero = re.search(r'^version\s*=\s*"([^"]+)"', projeto, re.MULTILINE)
        if nome is None or numero is None or nome.group(1) != "hefesto-dualsense4unix":
            return None
        return numero.group(1)

    def __getattr__(nome: str) -> str:
        if nome != "__version__":
            raise AttributeError(f"module {__name__!r} has no attribute {nome!r}")
        __version__ = _versao_do_codigo()
        if __version__ is None:
            from importlib.metadata import PackageNotFoundError, version

            try:
                __version__ = version("hefesto-dualsense4unix")
            except PackageNotFoundError:
                __version__ = "0.9.5.9"
        globals()["__version__"] = __version__
        return __version__


def _check_pydantic_v2() -> None:
    try:
        import pydantic
    except ImportError:
        return
    pv_str = getattr(pydantic, "VERSION", "") or getattr(pydantic, "__version__", "")
    if not pv_str:
        return
    major = pv_str.split(".", 1)[0]
    if major.isdigit() and int(major) < 2:
        import warnings

        warnings.warn(
            f"pydantic {pv_str} detectado; Hefesto - DualSense4Unix requer pydantic >= 2.0. "
            "Instale via: pip install --user 'pydantic>=2'.",
            ImportWarning,
            stacklevel=2,
        )


_check_pydantic_v2()
del _check_pydantic_v2
