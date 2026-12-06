"""As receitas de ambiente por sinal: o jogo que só abre com uma variável a recebe pelo wrapper.

A tabela `docs/data/receitas-de-ambiente.csv` diz, por sinal no disco do jogo, qual variável vale
e que peça exige: sem appid embarcado, só com a peça no lugar (sem a peça o prontuário diz «falta a
peça») e só o que o wrapper aceita. O sinal pode ter curinga (`*_Data/Plugins/x86_64/X.dll`). A peça
é um arquivo ao lado do executável, o próprio sinal (`@sinal`), a peça do Hefesto (`@hefesto`, a
`xgameruntime.dll` no sha256 do `assets/gdk-runtime/pino.txt`) ou o GameInput do Hefesto
(`@hefesto-gameinput`: a xgameruntime e o `gameinput.dll` no sha do pino ou num anterior aceito;
sem ele o jogo abre como abria). A extensão ligada traz as suas no manifesto, com a mesma forma
(:func:`receitas_das_extensoes`). 100% stdlib, como o prontuário.
"""
from __future__ import annotations

import csv
import hashlib
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

try:
    from .api_de_entrada import escolher_executavel
    from .leitor_do_estado import ChavesDaMemoria, arquivo_das_chaves
except ImportError:  # pragma: no cover
    from api_de_entrada import escolher_executavel  # type: ignore[no-redef]
    from leitor_do_estado import ChavesDaMemoria, arquivo_das_chaves  # type: ignore[no-redef]

_RAIZ = Path(__file__).resolve().parents[3]


def _do_repo(relpath: str) -> Path:
    """Onde ESTA instalação pôs o arquivo: o clone, o `share/` do prefixo, o Flatpak ou o usuário.

    Sem o pacote do produto à vista (o módulo solto, como o prontuário o usa) ou sem o arquivo em
    base nenhuma, devolve o caminho do clone, que não se abre e cai no ramo do arquivo ausente.
    """
    try:
        from hefesto_dualsense4unix.utils.repo_files import encontrar_arquivo_do_repo
    except ImportError:  # pragma: no cover
        return _RAIZ / relpath
    return encontrar_arquivo_do_repo(relpath) or _RAIZ / relpath


TABELA = _do_repo("docs/data/receitas-de-ambiente.csv")
PINO_DA_PECA = _do_repo("assets/gdk-runtime/pino.txt")

VARIAVEIS_DO_WRAPPER = frozenset({"WINEDLLOVERRIDES", "WINEDLLPATH"})

_NOME_DE_DLL = re.compile(r"^[A-Za-z0-9_.-]+$")

MODOS_DO_OVERRIDE = ("n", "n,b", "b", "d")

PECA_E_O_SINAL = "@sinal"

PECA_DO_HEFESTO = "@hefesto"

PECA_GAMEINPUT_DO_HEFESTO = "@hefesto-gameinput"

PASTA_DA_PECA = "@hefesto-wine"

NOME_DA_PECA_DO_HEFESTO = "a peça GDK do Hefesto (xgameruntime.dll)"


def pasta_da_peca(home: Path | None = None) -> Path:
    """A pasta que o `WINEDLLPATH=@hefesto-wine` nomeia (a mesma do install e do wrapper)."""
    base = home if home is not None else Path.home()
    return base / ".local" / "share" / "hefesto-dualsense4unix" / "wine"


PASTA_DO_AJUDANTE = (".local", "share", "dungeons2-compat")
NOME_DO_AJUDANTE = "xauth.py"


def _casa_que_a_peca_ve() -> Path:
    """A casa que a peça enxerga: ``HOME``, ``WINE_HOST_HOME`` e, sem as duas, ``/home/<usuário>``.

    A mesma escada de `compat_paths` no fonte C, e só caminho absoluto vale em cada degrau.
    """
    for nome in ("HOME", "WINE_HOST_HOME"):
        valor = os.environ.get(nome, "")
        if valor.startswith("/"):
            return Path(valor)
    usuario = os.environ.get("USER") or os.environ.get("LOGNAME") or "steamuser"
    return Path("/home") / usuario


def caminho_do_ajudante_de_login(home: Path | None = None) -> Path:
    """Onde a peça GDK procura o ajudante de login (``…/dungeons2-compat/xauth.py``)."""
    base = home if home is not None else _casa_que_a_peca_ve()
    return base.joinpath(*PASTA_DO_AJUDANTE, NOME_DO_AJUDANTE)


def _sha256_do_pino(pino: Path | None = None, chave: str = "sha256") -> str | None:
    try:
        texto = (pino if pino is not None else PINO_DA_PECA).read_text(encoding="utf-8")
    except OSError:
        texto = ""
    for linha in texto.splitlines():
        nome, igual, valor = linha.partition("=")
        if igual and nome.strip() == chave and re.fullmatch(r"[0-9a-f]{64}", valor.strip()):
            return valor.strip()
    return None


def peca_do_hefesto_instalada(home: Path | None = None, pino: Path | None = None) -> bool:
    """A `xgameruntime.dll` da pasta da peça existe e o sha256 do arquivo é o do pino."""
    esperado = _sha256_do_pino(pino)
    if esperado is None:
        return False
    dll = pasta_da_peca(home) / "x86_64-windows" / "xgameruntime.dll"
    try:
        return hashlib.sha256(dll.read_bytes()).hexdigest() == esperado
    except OSError:
        return False


def peca_do_hefesto_de_antes(home: Path | None = None, pino: Path | None = None) -> bool:
    """A `xgameruntime.dll` da pasta da peça é uma das que a casa já pinou e o pino ainda aceita
    (`sha256_anteriores`): a peça de antes, posta por um install, que a receita mantém até o
    install pôr a do pino. Um sha estranho ou o arquivo ausente dá falso."""
    dll = pasta_da_peca(home) / "x86_64-windows" / "xgameruntime.dll"
    return _dll_e_um_de(dll, _shas_anteriores_do_pino(pino, "sha256"))


def _shas_anteriores_do_pino(pino: Path | None, chave: str) -> frozenset[str]:
    try:
        texto = (pino if pino is not None else PINO_DA_PECA).read_text(encoding="utf-8")
    except OSError:
        return frozenset()
    for linha in texto.splitlines():
        nome, igual, valor = linha.partition("=")
        if igual and nome.strip() == f"{chave}_anteriores":
            return frozenset(s for s in valor.split() if re.fullmatch(r"[0-9a-f]{64}", s))
    return frozenset()


def _dll_e_um_de(dll: Path, aceitos: frozenset[str]) -> bool:
    try:
        return hashlib.sha256(dll.read_bytes()).hexdigest() in aceitos
    except OSError:
        return False


def _gameinput_e_um_de(home: Path | None, aceitos: frozenset[str]) -> bool:
    return _dll_e_um_de(pasta_da_peca(home) / "nativa" / "gameinput.dll", aceitos)


def gameinput_do_hefesto_instalado(home: Path | None = None, pino: Path | None = None) -> bool:
    """O `gameinput.dll` da pasta da peça (`nativa/`) existe e o sha256 dele é o `gameinput_sha256`
    do pino."""
    esperado = _sha256_do_pino(pino, "gameinput_sha256")
    return esperado is not None and _gameinput_e_um_de(home, frozenset({esperado}))


def gameinput_do_hefesto_de_antes(home: Path | None = None, pino: Path | None = None) -> bool:
    """O `gameinput.dll` de `nativa/` é um dos que a casa já pinou e o pino ainda aceita
    (`gameinput_sha256_anteriores`): a peça de antes, posta por um install, que a receita mantém
    até o install pôr a do pino. Um sha estranho ou o arquivo ausente dá falso."""
    return _gameinput_e_um_de(home, _shas_anteriores_do_pino(pino, "gameinput_sha256"))


def valor_valido(variavel: str, valor: str) -> bool:
    """A forma que o wrapper aceita para cada variável da tabela."""
    if variavel == "WINEDLLOVERRIDES":
        return override_valido(valor)
    if variavel == "WINEDLLPATH":
        return valor == PASTA_DA_PECA
    return False


def override_valido(valor: str) -> bool:
    """A forma que o wrapper aceita: ``nome[,nome]=n``, ``=n,b``, ``=b`` ou ``=d``, por ``;``.

    O espelho em Python de ``override_de_dll_valido`` em ``assets/hefesto-launch.sh``; uma régua
    confere as duas pontas com o mesmo vetor.
    """
    if not valor:
        return False
    entradas = [e for e in valor.split(";") if e]
    if not entradas:
        return False
    for entrada in entradas:
        nomes, igual, modo = entrada.partition("=")
        if not igual or modo not in MODOS_DO_OVERRIDE or not nomes:
            return False
        for nome in nomes.split(","):
            if not _NOME_DE_DLL.match(nome):
                return False
    return True


CARREGADORES_DE_MOD: dict[str, str] = {"ue4ss": "dwmapi=n,b"}


def override_do_carregador(nome: str, *, chave_ligada: bool) -> str:
    """O override do carregador de mod que a extensão pede, só da lista fechada e só com a chave
    «Memória» do jogo ligada; vazio em qualquer outro caso."""
    valor = CARREGADORES_DE_MOD.get(nome, "")
    if not chave_ligada or not valor or not override_valido(valor):
        return ""
    return valor


@dataclass(frozen=True)
class Receita:
    """Uma linha da tabela."""

    id: str
    sinais: tuple[str, ...]
    variavel: str
    valor: str
    peca: str


@dataclass(frozen=True)
class Leitura:
    """O que o disco de UM jogo diz sobre uma receita que o sinal ligou."""

    receita: Receita
    sinal: str
    peca_presente: bool | None


def _sinal_valido(sinal: str) -> bool:
    """Um caminho relativo à pasta do jogo: sem subir, sem raiz, curinga só ``*`` num nome.

    O ``**`` fica fora: ele desceria a pasta inteira do jogo a cada censo.
    """
    if sinal.startswith(("/", ".")) or any(c in sinal for c in ("\\", "?", "[", "**")):
        return False
    return all(parte not in ("", ".", "..") for parte in sinal.split("/"))


def arquivos_do_sinal(raiz: Path, sinal: str) -> tuple[Path, ...]:
    """Os arquivos da pasta que o sinal nomeia, em ordem; pasta que não se lê não tem nenhum."""
    try:
        if "*" not in sinal:
            alvo = raiz / sinal
            return (alvo,) if alvo.is_file() else ()
        return tuple(p for p in sorted(raiz.glob(sinal)) if p.is_file())
    except OSError:
        return ()


def achar_sinal(raiz: Path, sinal: str) -> Path | None:
    """O arquivo da pasta do jogo que o sinal nomeia, ou ``None``; o caminho aceita ``*``.

    O leitor único do curinga da casa (a receita usa este): nunca sai de ``raiz`` (o sinal sem
    ``..`` nem barra inicial), nunca levanta.
    """
    if not _sinal_valido(sinal):
        return None
    return next(iter(arquivos_do_sinal(raiz, sinal)), None)


def linha_valida(linha: dict[str, str]) -> Receita | None:
    """A linha da tabela (ou a receita que uma extensão declara) como :class:`Receita`, ou
    ``None`` quando a linha foge da regra: sinal fora da pasta do jogo, peça com barra, variável
    que o wrapper não aceita ou valor fora da forma."""
    sinais = tuple(s.strip() for s in (linha.get("sinais") or "").split("|") if s.strip())
    variavel = (linha.get("variavel") or "").strip()
    valor = (linha.get("valor") or "").strip()
    peca = (linha.get("peca") or "").strip()
    ident = (linha.get("id") or "").strip()
    if not (ident and sinais and peca):
        return None
    if not all(_sinal_valido(s) for s in sinais) or "/" in peca:
        return None
    if variavel not in VARIAVEIS_DO_WRAPPER or not valor_valido(variavel, valor):
        return None
    if variavel == "WINEDLLPATH" and peca != PECA_DO_HEFESTO:
        return None
    return Receita(ident, sinais, variavel, valor, peca)


def carregar_tabela(caminho: Path | None = None) -> tuple[Receita, ...]:
    """As receitas da tabela; tabela ausente ou linha fora da regra não derruba nada."""
    alvo = caminho if caminho is not None else TABELA
    try:
        texto = alvo.read_text(encoding="utf-8")
    except OSError:
        return ()
    corpo = (ln for ln in texto.splitlines() if ln.strip() and not ln.lstrip().startswith("#"))
    achadas: list[Receita] = []
    vistos: set[str] = set()
    for linha in csv.DictReader(corpo):
        receita = linha_valida({k: (v or "") for k, v in linha.items() if k})
        if receita is None or receita.id in vistos:
            continue
        vistos.add(receita.id)
        achadas.append(receita)
    return tuple(achadas)


def receitas_das_extensoes() -> tuple[Receita, ...]:
    """As receitas que as extensões ligadas declaram no manifesto, pela mesma régua da tabela.

    Sem o pacote do produto à vista (o módulo solto, como o prontuário o usa), nenhuma.
    """
    try:
        from hefesto_dualsense4unix.mods.manifesto import receitas_pedidas
    except ImportError:  # pragma: no cover
        return ()
    achadas = (linha_valida(linha) for linha in receitas_pedidas())
    return tuple(r for r in achadas if r is not None and not r.peca.startswith("@hefesto"))


def tabela_inteira() -> tuple[Receita, ...]:
    """A tabela do produto e, depois da tabela, as receitas das extensões ligadas."""
    da_tabela = carregar_tabela()
    ids = {r.id for r in da_tabela}
    return (*da_tabela, *(r for r in receitas_das_extensoes() if r.id not in ids))


def linhas_do_doctor(
    tabela: Path | None = None, pino: Path | None = None, home: Path | None = None
) -> list[tuple[str, str]]:
    """O que o `hefesto doctor` diz das receitas de ambiente desta instalação.

    Tabela ou pino ausentes dizem que não vieram, nunca o silêncio de «nenhum jogo precisa». A
    DLL da peça que é a de antes, e que a receita mantém, tem a sua linha: o install põe a nova.
    """
    alvo = tabela if tabela is not None else TABELA
    peca = pino if pino is not None else PINO_DA_PECA
    linhas: list[tuple[str, str]] = []
    if not alvo.is_file():
        linhas.append((
            "[WARN]",
            "as receitas de ambiente não vieram nesta instalação: o jogo que só abre com a "
            f"variável da receita não a recebe ({alvo.name}); reinstale o Hefesto",
        ))
    else:
        quantas = len(carregar_tabela(alvo))
        if quantas:
            linhas.append(("[ OK ]", f"receitas de ambiente: {quantas} presentes em {alvo}"))
        else:
            linhas.append((
                "[WARN]",
                f"as receitas de ambiente não se leem ({alvo}): nenhuma receita válida na tabela",
            ))
    if _sha256_do_pino(peca) is None:
        linhas.append((
            "[WARN]",
            "o pino da peça GDK não veio nesta instalação: a peça do Hefesto não se confere "
            f"({peca.name})",
        ))
    de_antes = [
        nome for nome, esta in (
            ("xgameruntime.dll", peca_do_hefesto_de_antes(home, peca)),
            ("gameinput.dll", gameinput_do_hefesto_de_antes(home, peca)),
        ) if esta
    ]
    if de_antes:
        linhas.append((
            "[INFO]",
            f"a peça GDK do Hefesto é a de antes ({', '.join(de_antes)}); o install põe a nova",
        ))
    return linhas


def _nomes_ao_lado_do_executavel(raiz: Path) -> frozenset[str]:
    """Os arquivos (minúsculos) da pasta do executável; vazio quando nenhum se lê.

    Vazio é sem ambiguidade: com executável lido, a pasta tem ao menos ele.
    """
    exe = escolher_executavel(raiz)
    if exe is None:
        return frozenset()
    try:
        return frozenset(p.name.lower() for p in exe.parent.iterdir() if p.is_file())
    except OSError:
        return frozenset()


def ler_jogo(
    raiz: Path | None, tabela: Iterable[Receita] | None = None, home: Path | None = None
) -> tuple[Leitura, ...]:
    """As receitas que o disco do jogo liga, cada uma com o veredito da peça."""
    if raiz is None:
        return ()
    receitas = tabela_inteira() if tabela is None else tuple(tabela)
    achadas: list[Leitura] = []
    nomes: frozenset[str] | None = None
    instalada: bool | None = None
    gameinput: bool | None = None
    for receita in receitas:
        achado = next(
            ((s, p) for s in receita.sinais if (p := achar_sinal(raiz, s)) is not None), None
        )
        if achado is None:
            continue
        sinal, arquivo = achado
        if receita.peca == PECA_E_O_SINAL:
            achadas.append(Leitura(receita, sinal, arquivo.is_file()))
            continue
        if receita.peca == PECA_DO_HEFESTO:
            if instalada is None:
                instalada = peca_do_hefesto_instalada(home) or peca_do_hefesto_de_antes(home)
            achadas.append(Leitura(receita, sinal, instalada))
            continue
        if receita.peca == PECA_GAMEINPUT_DO_HEFESTO:
            if instalada is None:
                instalada = peca_do_hefesto_instalada(home) or peca_do_hefesto_de_antes(home)
            if gameinput is None:
                gameinput = instalada and (
                    gameinput_do_hefesto_instalado(home) or gameinput_do_hefesto_de_antes(home)
                )
            achadas.append(Leitura(receita, sinal, gameinput))
            continue
        if nomes is None:
            nomes = _nomes_ao_lado_do_executavel(raiz)
        presente = receita.peca.lower() in nomes if nomes else None
        achadas.append(Leitura(receita, sinal, presente))
    return tuple(achadas)


def ambiente_do_jogo(
    raiz: Path | None, tabela: Iterable[Receita] | None = None, home: Path | None = None,
    *, carregador: str = "", chave_ligada: bool = False,
) -> dict[str, str]:
    """As receitas com a peça no lugar e, com a chave «Memória» ligada, o ``carregador``."""
    env: dict[str, str] = {}
    for leitura in ler_jogo(raiz, tabela, home):
        if leitura.peca_presente is not True:
            continue
        r = leitura.receita
        env[r.variavel] = f"{env[r.variavel]};{r.valor}" if r.variavel in env else r.valor
    override = override_do_carregador(carregador, chave_ligada=chave_ligada)
    if override:
        atual = env.get("WINEDLLOVERRIDES")
        env["WINEDLLOVERRIDES"] = f"{atual};{override}" if atual else override
    return env


def pecas_que_faltam(
    raiz: Path | None, tabela: Iterable[Receita] | None = None, home: Path | None = None
) -> tuple[str, ...]:
    """Os nomes das peças que o sinal pede e o disco não tem, sem repetir (o par da peça do
    Hefesto são duas linhas e uma peça só). O GameInput do Hefesto não entra: sem ele o jogo abre
    como abria, só sem vibrar."""
    faltam: list[str] = []
    for leitura in ler_jogo(raiz, tabela, home):
        if leitura.peca_presente is not False or leitura.receita.peca == PECA_GAMEINPUT_DO_HEFESTO:
            continue
        peca = leitura.receita.peca
        nome = NOME_DA_PECA_DO_HEFESTO if peca == PECA_DO_HEFESTO else peca
        if nome not in faltam:
            faltam.append(nome)
    return tuple(faltam)


def jogo_gdk_sem_ajudante(
    raiz: Path | None, tabela: Iterable[Receita] | None = None, home: Path | None = None
) -> bool:
    """O jogo recebe a peça GDK do Hefesto (no lugar, no sha do pino) e falta o ajudante de login.

    Sem o ajudante a peça grava «sem conta, o jogo segue local» no log e o jogo abre sem conta,
    amigos nem online. Jogo que não recebe a peça (sem o sinal, ou com a peça faltando, que o
    prontuário já diz em ``falta_a_peca``) nunca cai aqui.
    """
    recebe = any(
        leitura.receita.peca == PECA_DO_HEFESTO and leitura.peca_presente is True
        for leitura in ler_jogo(raiz, tabela, home)
    )
    return recebe and not caminho_do_ajudante_de_login(home).exists()


def ambientes_dos_jogos(home: Path | None = None) -> dict[str, dict[str, str]]:
    """``{appid: ambiente}`` dos jogos com receita de peça ou carregador na chave ligada."""
    tabela = tabela_inteira()
    carregadores = ChavesDaMemoria(arquivo_das_chaves()).carregadores()
    if not tabela and not carregadores:
        return {}
    try:
        from .prontuario_dos_jogos import jogos_instalados
    except ImportError:  # pragma: no cover
        from prontuario_dos_jogos import jogos_instalados  # type: ignore[no-redef]
    fora: dict[str, dict[str, str]] = {}
    for appid, _nome, raiz in jogos_instalados(home):
        carregador = carregadores.get(f"steam_app_{appid}", "")
        env = ambiente_do_jogo(raiz, tabela, home, carregador=carregador,
                               chave_ligada=bool(carregador))
        if env:
            fora[appid] = env
    return fora


__all__ = [
    "CARREGADORES_DE_MOD",
    "MODOS_DO_OVERRIDE",
    "NOME_DA_PECA_DO_HEFESTO",
    "NOME_DO_AJUDANTE",
    "PASTA_DA_PECA",
    "PASTA_DO_AJUDANTE",
    "PECA_DO_HEFESTO",
    "PECA_E_O_SINAL",
    "PECA_GAMEINPUT_DO_HEFESTO",
    "PINO_DA_PECA",
    "TABELA",
    "VARIAVEIS_DO_WRAPPER",
    "Leitura",
    "Receita",
    "achar_sinal",
    "ambiente_do_jogo",
    "ambientes_dos_jogos",
    "arquivos_do_sinal",
    "caminho_do_ajudante_de_login",
    "carregar_tabela",
    "gameinput_do_hefesto_de_antes",
    "gameinput_do_hefesto_instalado",
    "jogo_gdk_sem_ajudante",
    "ler_jogo",
    "linha_valida",
    "linhas_do_doctor",
    "override_do_carregador",
    "override_valido",
    "pasta_da_peca",
    "peca_do_hefesto_de_antes",
    "peca_do_hefesto_instalada",
    "pecas_que_faltam",
    "receitas_das_extensoes",
    "tabela_inteira",
    "valor_valido",
]
