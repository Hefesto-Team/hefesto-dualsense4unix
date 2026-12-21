from __future__ import annotations

from collections.abc import Mapping, MutableMapping

VARIAVEIS_DO_INTERPRETADOR: tuple[str, ...] = (
    "VIRTUAL_ENV",
    "CONDA_PREFIX",
    "CONDA_DEFAULT_ENV",
    "CONDA_SHLVL",
    "PYTHONHOME",
    "PYTHONPATH",
    "PYENV_VERSION",
)

PREFIXOS_COM_BIN_NO_PATH: tuple[str, ...] = ("VIRTUAL_ENV", "CONDA_PREFIX")

VARIAVEIS_DE_BUSCA: tuple[str, ...] = ("PATH", "SYSTEM_PATH")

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


def _bins_do_chamador(environ: Mapping[str, str]) -> frozenset[str]:
    bins: set[str] = set()
    for nome in PREFIXOS_COM_BIN_NO_PATH:
        base = environ.get(nome, "").removesuffix("/")
        if base:
            bins.add(f"{base}/bin")
    return frozenset(bins)


def _podar(caminho: str, bins: frozenset[str]) -> str:
    novo = ":".join(e for e in caminho.split(":") if e.removesuffix("/") not in bins)
    return novo or caminho


def ambiente_limpo(environ: Mapping[str, str]) -> dict[str, str]:
    env = dict(environ)
    bins = _bins_do_chamador(env)
    podadas = (*VARIAVEIS_DO_INTERPRETADOR, *postas_pelo_pacote(env), MARCA_DOS_FIOS_DO_CALCULO)
    for nome in podadas:
        env.pop(nome, None)
    if bins:
        for nome in VARIAVEIS_DE_BUSCA:
            caminho = env.get(nome)
            if caminho:
                env[nome] = _podar(caminho, bins)
    return env


__all__ = [
    "FIOS_DO_CALCULO",
    "MARCA_DOS_FIOS_DO_CALCULO",
    "PREFIXOS_COM_BIN_NO_PATH",
    "VARIAVEIS_DE_BUSCA",
    "VARIAVEIS_DO_INTERPRETADOR",
    "ambiente_limpo",
    "postas_pelo_pacote",
    "um_fio_no_calculo",
]
