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

PINTURA_PELO_PROCESSADOR = "WEBKIT_SKIA_ENABLE_CPU_RENDERING"

_DO_PACOTE: tuple[str, ...] = (*FIOS_DO_CALCULO, PINTURA_PELO_PROCESSADOR)

PROPRIEDADES_DO_SOM = "PULSE_PROP"

MARCA_DO_SOM_DA_CASA = "hefesto.interno=1"

MARCA_DOS_FIOS_DO_CALCULO = "HEFESTO_DUALSENSE4UNIX_FIOS_DO_CALCULO"


def postas_pelo_pacote(environ: Mapping[str, str]) -> frozenset[str]:
    marca = environ.get(MARCA_DOS_FIOS_DO_CALCULO, "")
    return frozenset(n for n in marca.split(":") if n in _DO_PACOTE)


def _por_a_marcar(environ: MutableMapping[str, str], nomes: tuple[str, ...]) -> frozenset[str]:
    postas = set(postas_pelo_pacote(environ))
    for nome in nomes:
        if nome not in environ:
            environ[nome] = "1"
            postas.add(nome)
    if postas:
        environ[MARCA_DOS_FIOS_DO_CALCULO] = ":".join(sorted(postas))
    return frozenset(postas)


def um_fio_no_calculo(environ: MutableMapping[str, str]) -> frozenset[str]:
    return _por_a_marcar(environ, FIOS_DO_CALCULO)


def pintar_pelo_processador(environ: MutableMapping[str, str]) -> frozenset[str]:
    return _por_a_marcar(environ, (PINTURA_PELO_PROCESSADOR,))


def ver_todo_o_som(environ: MutableMapping[str, str]) -> None:
    atual = environ.get(PROPRIEDADES_DO_SOM, "")
    if MARCA_DO_SOM_DA_CASA not in atual.split():
        environ[PROPRIEDADES_DO_SOM] = f"{atual} {MARCA_DO_SOM_DA_CASA}".strip()


def _sem_a_marca_do_som(env: dict[str, str]) -> None:
    atual = env.get(PROPRIEDADES_DO_SOM, "")
    if MARCA_DO_SOM_DA_CASA not in atual.split():
        return
    resto = atual.replace(MARCA_DO_SOM_DA_CASA, "").strip()
    env.pop(PROPRIEDADES_DO_SOM)
    if resto:
        env[PROPRIEDADES_DO_SOM] = resto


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
    _sem_a_marca_do_som(env)
    if bins:
        for nome in VARIAVEIS_DE_BUSCA:
            caminho = env.get(nome)
            if caminho:
                env[nome] = _podar(caminho, bins)
    return env


__all__ = [
    "FIOS_DO_CALCULO",
    "MARCA_DOS_FIOS_DO_CALCULO",
    "MARCA_DO_SOM_DA_CASA",
    "PINTURA_PELO_PROCESSADOR",
    "PREFIXOS_COM_BIN_NO_PATH",
    "PROPRIEDADES_DO_SOM",
    "VARIAVEIS_DE_BUSCA",
    "VARIAVEIS_DO_INTERPRETADOR",
    "ambiente_limpo",
    "pintar_pelo_processador",
    "postas_pelo_pacote",
    "um_fio_no_calculo",
    "ver_todo_o_som",
]
