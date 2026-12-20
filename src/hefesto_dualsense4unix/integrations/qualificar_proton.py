from __future__ import annotations

import argparse
import ast
import csv
import io
import re
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from hefesto_dualsense4unix.utils.repo_files import encontrar_arquivo_do_repo

ENVS_ALEM_DA_ALLOWLIST = ("PROTON_USE_XALIA", "PROTON_SONY_AUTO_XINPUT")

_PASTAS_DO_WINE = ("files/lib/wine", "files/lib64/wine")

CONTRATO_DE_STRINGS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("winebus", ("x86_64-unix/winebus.so", "x86_64-windows/winebus.sys"),
     "PROTON_DISABLE_HIDRAW"),
    ("winebus", ("x86_64-unix/winebus.so", "x86_64-windows/winebus.sys"),
     "SDL_GAMECONTROLLER_IGNORE_DEVICES"),
    ("winebus", ("x86_64-unix/winebus.so",), "hidraw handles native reports"),
    ("winepulse", ("x86_64-unix/winepulse.so",), "Speaker__sink"),
    ("winepulse", ("x86_64-unix/winepulse.so",), "Wireless_Controller"),
    ("winepulse", ("x86_64-unix/winepulse.so",), "PROTON_DUALSENSE_SPLIT_AUDIO"),
    ("mmdevapi", ("x86_64-windows/mmdevapi.dll",), "PROTON_ENABLE_MHWILDS_USB_AUDIO"),
    ("mmdevapi", ("x86_64-windows/mmdevapi.dll",),
     "PROTON_KEEP_SONY_AUDIO_ENDPOINT_VISIBLE"),
    ("setupapi", ("x86_64-windows/setupapi.dll",), "PROTON_ENABLE_MHWILDS_USB_AUDIO"),
    ("sechost", ("x86_64-windows/sechost.dll",), "PROTON_KEEP_SONY_AUDIO_ENDPOINT_VISIBLE"),
    ("hidclass", ("x86_64-windows/hidclass.sys",), "PROTON_SONY_WINDOWS_DEVICE_NAMES"),
    ("winebus", ("x86_64-unix/winebus.so",), "PROTON_SONY_DUALSENSE_AS_DUALSHOCK4"),
    ("winebus", ("x86_64-unix/winebus.so", "x86_64-windows/winebus.sys"),
     "PROTON_SONY_HIDRAW_XINPUT"),
    ("lsteamclient", ("x86_64-windows/lsteamclient.dll",), "PROTON_STEAMINPUT_XINPUT_FALLBACK"),
)

ACAO_ATRIBUI = "atribui"
ACAO_APAGA = "apaga"
ACAO_PADRAO = "padrão"

VEREDITO_PASSOU = "passou"
VEREDITO_REPROVOU = "reprovou"
RODADA_HERDADA = "herdada"
RODADA_NAO_RODOU = "não rodou"

CAMINHO_DO_RECIBO = "docs/data/proton-qualificacao.csv"

TAG_OK = "[ OK ]"
TAG_INFO = "[INFO]"
TAG_WARN = "[WARN]"

CAMPOS_DO_RECIBO = ("versão", "sha256", "ficha", "rodada", "veredito", "prova", "data", "runtime")
RODADA_NAO_MEDIDA = "não medida"

_VERSAO_GE_RE = re.compile(r"GE-Proton(\d+)-(\d+)", re.IGNORECASE)


def envs_pedidas() -> tuple[str, ...]:
    from hefesto_dualsense4unix.integrations.envs_do_lancamento import (
        ENV_ALLOWLIST,
        VARIAVEIS_DA_ROTA,
    )

    return (*ENV_ALLOWLIST, *VARIAVEIS_DA_ROTA, *ENVS_ALEM_DA_ALLOWLIST)


@dataclass(frozen=True)
class Toque:
    env: str
    acao: str
    ramo: tuple[str, ...]
    linha: int

    def chave(self) -> tuple[str, str, tuple[str, ...]]:
        return (self.env, self.acao, self.ramo)

    def legivel(self) -> str:
        ramo = " > ".join(self.ramo) if self.ramo else "sempre"
        return f"{self.env} {self.acao} em [{ramo}] (linha {self.linha})"


def _nome_da_env(no: ast.AST, envs: frozenset[str]) -> str | None:
    if not isinstance(no, ast.Subscript):
        return None
    alvo = no.value
    if not (isinstance(alvo, ast.Attribute) and alvo.attr in ("env", "environ")):
        return None
    chave = no.slice
    if isinstance(chave, ast.Constant) and isinstance(chave.value, str):
        return chave.value if chave.value in envs else None
    return None


class _Leitor(ast.NodeVisitor):
    def __init__(self, envs: frozenset[str]) -> None:
        self.envs = envs
        self.ramo: list[str] = []
        self.toques: list[Toque] = []

    def _anota(self, env: str | None, acao: str, linha: int) -> None:
        if env is not None:
            self.toques.append(Toque(env, acao, tuple(self.ramo), linha))

    def visit_FunctionDef(self, no: ast.FunctionDef) -> None:
        self.ramo.append(f"def {no.name}")
        self.generic_visit(no)
        self.ramo.pop()

    def visit_If(self, no: ast.If) -> None:
        teste = ast.unparse(no.test)
        self.ramo.append(teste)
        for filho in no.body:
            self.visit(filho)
        self.ramo.pop()
        if no.orelse:
            self.ramo.append(f"not ({teste})")
            for filho in no.orelse:
                self.visit(filho)
            self.ramo.pop()

    def visit_Assign(self, no: ast.Assign) -> None:
        for alvo in no.targets:
            self._anota(_nome_da_env(alvo, self.envs), ACAO_ATRIBUI, no.lineno)
        self.generic_visit(no)

    def visit_AugAssign(self, no: ast.AugAssign) -> None:
        self._anota(_nome_da_env(no.target, self.envs), ACAO_ATRIBUI, no.lineno)
        self.generic_visit(no)

    def visit_Delete(self, no: ast.Delete) -> None:
        for alvo in no.targets:
            self._anota(_nome_da_env(alvo, self.envs), ACAO_APAGA, no.lineno)
        self.generic_visit(no)

    def visit_Call(self, no: ast.Call) -> None:
        func = no.func
        if (
            isinstance(func, ast.Attribute)
            and func.attr in ("pop", "setdefault")
            and isinstance(func.value, ast.Attribute)
            and func.value.attr in ("env", "environ")
            and no.args
            and isinstance(no.args[0], ast.Constant)
            and no.args[0].value in self.envs
        ):
            acao = ACAO_APAGA if func.attr == "pop" else ACAO_PADRAO
            self._anota(str(no.args[0].value), acao, no.lineno)
        self.generic_visit(no)


def toques_do_script(texto: str, envs: Iterable[str]) -> list[Toque]:
    leitor = _Leitor(frozenset(envs))
    leitor.visit(ast.parse(texto))
    return leitor.toques


def _pasta_do_wine(raiz: Path) -> Path | None:
    for relativo in _PASTAS_DO_WINE:
        pasta = raiz / relativo
        if pasta.is_dir():
            return pasta
    return None


def strings_que_faltam(raiz: Path) -> list[str]:
    pasta = _pasta_do_wine(raiz)
    if pasta is None:
        return [f"a pasta do Wine não existe ({' nem '.join(_PASTAS_DO_WINE)})"]
    cache: dict[str, bytes | None] = {}

    def conteudo(relativo: str) -> bytes | None:
        if relativo not in cache:
            try:
                cache[relativo] = (pasta / relativo).read_bytes()
            except OSError:
                cache[relativo] = None
        return cache[relativo]

    faltas: list[str] = []
    for componente, arquivos, texto in CONTRATO_DE_STRINGS:
        agulhas = (texto.encode("ascii"), texto.encode("utf-16-le"))
        achou = False
        for relativo in arquivos:
            dados = conteudo(relativo)
            if dados is not None and any(a in dados for a in agulhas):
                achou = True
                break
        if not achou:
            faltas.append(f"{componente}: sem {texto} ({', '.join(arquivos)})")
    return faltas


@dataclass
class Ficha:
    versao: str
    faltas: list[str] = field(default_factory=list)
    mudancas: list[str] = field(default_factory=list)

    @property
    def passou(self) -> bool:
        return not self.faltas

    def resumo(self) -> str:
        if self.faltas:
            return "reprovou: " + "; ".join(self.faltas)
        if self.mudancas:
            return "passou, com mudança de ramo para a rodada: " + "; ".join(self.mudancas)
        return VEREDITO_PASSOU


def versao_da_pasta(raiz: Path) -> str:
    try:
        partes = (raiz / "version").read_text(encoding="utf-8", errors="replace").split()
    except OSError:
        partes = []
    return partes[1] if len(partes) >= 2 else raiz.name


def _toques_da_pasta(raiz: Path, envs: Sequence[str]) -> list[Toque] | str:
    try:
        texto = (raiz / "proton").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "o script proton não existe"
    try:
        return toques_do_script(texto, envs)
    except SyntaxError as erro:
        return f"o script proton não se lê ({erro.msg}, linha {erro.lineno})"


def ficha(
    candidata: Path,
    fixada: Path | None = None,
    envs: Sequence[str] | None = None,
) -> Ficha:
    pedidas = tuple(envs) if envs is not None else envs_pedidas()
    resultado = Ficha(versao=versao_da_pasta(candidata))
    resultado.faltas.extend(strings_que_faltam(candidata))
    toques = _toques_da_pasta(candidata, pedidas)
    if isinstance(toques, str):
        resultado.faltas.append(toques)
        return resultado
    if fixada is None:
        return resultado
    da_fixada = _toques_da_pasta(fixada, pedidas)
    if isinstance(da_fixada, str):
        resultado.faltas.append(f"a fixada não se lê: {da_fixada}")
        return resultado
    conhecidos = {t.chave() for t in da_fixada}
    for toque in toques:
        if toque.chave() not in conhecidos:
            resultado.mudancas.append(toque.legivel())
    return resultado


def contrato_da_ficha() -> str:
    import hashlib

    return hashlib.sha256(repr((CONTRATO_DE_STRINGS, envs_pedidas())).encode()).hexdigest()


def caminho_do_recibo(raiz_do_repo: Path | None = None) -> Path:
    if raiz_do_repo is not None:
        return raiz_do_repo / CAMINHO_DO_RECIBO
    achado = encontrar_arquivo_do_repo(CAMINHO_DO_RECIBO)
    return achado or Path(__file__).resolve().parents[3] / CAMINHO_DO_RECIBO


def ler_recibo(texto: str) -> list[dict[str, str]]:
    linhas = [
        linha for linha in texto.splitlines() if linha.strip() and not linha.startswith("#")
    ]
    leitor = csv.DictReader(io.StringIO("\n".join(linhas)))
    if tuple(leitor.fieldnames or ()) not in (CAMPOS_DO_RECIBO, CAMPOS_DO_RECIBO[:-1]):
        raise ValueError(f"o recibo tem de ter as colunas {', '.join(CAMPOS_DO_RECIBO)}")
    return [
        {k: (linha.get(k) or "").strip() for k in CAMPOS_DO_RECIBO} for linha in leitor
    ]


def ordem_da_versao(versao: str) -> tuple[int, int]:
    achado = _VERSAO_GE_RE.search(versao)
    return (int(achado.group(1)), int(achado.group(2))) if achado else (-1, -1)


def recibo_do_repositorio() -> list[dict[str, str]]:
    try:
        return ler_recibo(caminho_do_recibo().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        linhas: list[dict[str, str]] = []
    return linhas


def reprovada_pela_rodada(versao: str, recibo: Sequence[dict[str, str]]) -> str | None:
    ordem = ordem_da_versao(versao)
    if ordem == (-1, -1):
        return None
    for linha in recibo:
        rodada = linha["rodada"]
        if (
            ordem_da_versao(linha["versão"]) == ordem
            and linha["veredito"] == VEREDITO_REPROVOU
            and linha["ficha"].startswith(VEREDITO_PASSOU)
            and rodada not in (RODADA_HERDADA, RODADA_NAO_RODOU)
        ):
            return linha["prova"] or rodada
    return None


def a_mais_recente_que_passa(recibo: Sequence[dict[str, str]]) -> str | None:
    passaram = [
        linha["versão"] for linha in recibo
        if linha["veredito"] == VEREDITO_PASSOU and ordem_da_versao(linha["versão"]) > (-1, -1)
    ]
    return max(passaram, key=ordem_da_versao) if passaram else None


def o_pino_sem_recibo(pino: dict[str, str], recibo: Sequence[dict[str, str]]) -> list[str]:
    nome = pino.get("name", "")
    sha = pino.get("sha256", "").lower()
    da_versao = [linha for linha in recibo if linha["versão"] == nome]
    if not da_versao:
        return [f"o pino {nome} não tem linha no recibo"]
    passou = [
        linha for linha in da_versao
        if linha["veredito"] == VEREDITO_PASSOU
        and linha["ficha"].startswith(VEREDITO_PASSOU)
        and linha["rodada"] in (VEREDITO_PASSOU, RODADA_HERDADA)
    ]
    if not passou:
        return [f"o pino {nome} não tem a linha «passou» no recibo"]
    if not any(linha["sha256"].lower() == sha for linha in passou):
        return [f"o sha256 do pino {nome} não é o que passou no recibo"]
    recente = a_mais_recente_que_passa(recibo)
    if recente != nome:
        return [f"o pino {nome} não é a mais recente que passa ({recente})"]
    return []


def linha_do_recibo(f: Ficha, sha256: str, rodada: str, data: str, runtime: str = "") -> str:
    passou = f.passou and rodada == VEREDITO_PASSOU
    if passou:
        veredito = VEREDITO_PASSOU
    elif f.passou and rodada.startswith(RODADA_NAO_MEDIDA):
        veredito = RODADA_NAO_MEDIDA
    else:
        veredito = VEREDITO_REPROVOU
    saida = io.StringIO()
    csv.writer(saida, lineterminator="").writerow([
        f.versao,
        sha256,
        f.resumo(),
        rodada,
        veredito,
        "" if passou else ("; ".join(f.faltas) or rodada),
        data,
        runtime,
    ])
    return saida.getvalue()


def recibo_das_instaladas(
    compat_dir: Path, recibo: Sequence[dict[str, str]]
) -> list[tuple[str, str]]:
    vereditos = {linha["versão"]: linha for linha in recibo}
    saida: list[tuple[str, str]] = []
    if not compat_dir.is_dir():
        return saida
    for pasta in sorted(p for p in compat_dir.iterdir() if (p / "proton").is_file()):
        f = ficha(pasta)
        linha = vereditos.get(pasta.name)
        if linha is None:
            tag, no_recibo = TAG_INFO, "sem recibo"
        else:
            no_recibo = linha["veredito"] + (f" ({linha['prova']})" if linha["prova"] else "")
            passou = linha["veredito"] == VEREDITO_PASSOU and f.passou
            tag = TAG_OK if passou else TAG_WARN
        saida.append((tag, f"{pasta.name}: recibo {no_recibo}; ficha de hoje {f.resumo()}"))
    return saida


def _lista_de_jogos(nomes: Sequence[str]) -> str:
    nomes = sorted(nomes, key=str.lower)
    visiveis = ", ".join(nomes[:5])
    return visiveis + (f" e mais {len(nomes) - 5}" if len(nomes) > 5 else "")


def linhas_do_doctor(
    *,
    recibo: Sequence[dict[str, str]] | None,
    pino: dict[str, str] | None,
    compat_dir: Path,
    mapa_dos_jogos: dict[str, str],
    nome_do_jogo: Callable[[str], str],
    sem_steam: str | None = None,
    vale: str | None = None,
) -> list[tuple[str, str]]:
    from hefesto_dualsense4unix.integrations.proton_pin import (
        nomes_internos,
        pinned_proton_installed,
    )

    linhas: list[tuple[str, str]] = []
    if pino is None:
        linhas.append(
            (
                TAG_INFO,
                "sem assets/proton-pin.conf nesta instalação: não há Proton fixado a conferir",
            )
        )
    else:
        nome = pino.get("name", "")
        if sem_steam is None and vale and vale != nome:
            linhas.append((TAG_OK, f"o Proton fixado é o {vale}: mais recente que o {nome} do "
                                   "recibo e passa na ficha de hoje"))
            nome = vale
        if sem_steam is not None:
            linhas.append((TAG_INFO, f"{sem_steam}: o {nome} não tem onde ser conferido no disco"))
        elif not pinned_proton_installed(nome, compat_dir):
            linhas.append((TAG_WARN, f"o Proton fixado ({nome}) não está em {compat_dir}"))
        if nome != pino.get("name", ""):
            pass
        elif recibo is None:
            linhas.append(
                (
                    TAG_INFO,
                    f"o recibo dos Protons não veio nesta instalação; "
                    f"{nome} fica sem a conferência dele",
                )
            )
        else:
            problemas = o_pino_sem_recibo(pino, recibo)
            linhas.extend((TAG_WARN, problema) for problema in problemas)
            if not problemas:
                linhas.append(
                    (TAG_OK, f"o Proton fixado ({nome}) tem o recibo «passou» com o mesmo sha256")
                )
    if sem_steam is not None:
        if pino is None:
            linhas.append((TAG_INFO, sem_steam))
        return linhas
    if recibo is not None:
        linhas.extend(recibo_das_instaladas(compat_dir, recibo))

    presentes = {
        nome.lower()
        for pasta in (compat_dir.iterdir() if compat_dir.is_dir() else ())
        if pasta.is_dir()
        for nome in (pasta.name, *nomes_internos(pasta))
    }
    por_ferramenta: dict[str, list[str]] = {}
    for appid, ferramenta in mapa_dos_jogos.items():
        if appid != "0" and ferramenta:
            por_ferramenta.setdefault(ferramenta, []).append(nome_do_jogo(appid))
    for ferramenta, nomes in sorted(por_ferramenta.items()):
        de_terceiro = ferramenta.lower().startswith("ge-proton")
        if de_terceiro and ferramenta.lower() not in presentes:
            linhas.append(
                (
                    TAG_WARN,
                    f"{_lista_de_jogos(nomes)} usa(m) o {ferramenta}, que sumiu de {compat_dir}",
                )
            )
        else:
            linhas.append((TAG_INFO, f"{ferramenta}: {_lista_de_jogos(nomes)}"))
    return linhas


def linhas_do_doctor_desta_maquina(home: Path | None = None) -> list[tuple[str, str]]:
    from hefesto_dualsense4unix.integrations import proton_pin as pp
    from hefesto_dualsense4unix.integrations.steam_launch_options import nome_do_appid

    caminho = caminho_do_recibo()
    recibo: list[dict[str, str]] | None = None
    if caminho.is_file():
        try:
            recibo = ler_recibo(caminho.read_text(encoding="utf-8"))
        except (OSError, ValueError) as erro:
            return [(TAG_WARN, f"o recibo dos Protons ({caminho}) não se lê: {erro}")]
    conf = encontrar_arquivo_do_repo("assets/proton-pin.conf") or pp.default_pin_conf_path()
    pino: dict[str, str] | None = None
    if conf is not None:
        try:
            pino = pp.parse_pin_conf(conf.read_text(encoding="utf-8")) or None
        except OSError:
            pino = None
    try:
        texto_do_vdf = pp.default_config_vdf(home).read_text(encoding="utf-8", errors="replace")
    except OSError:
        texto_do_vdf = ""
    mapa = {a: f for a, f in pp.extract_compat_tool_mapping(texto_do_vdf).items() if f}
    return linhas_do_doctor(
        recibo=recibo,
        pino=pino,
        compat_dir=pp.default_compat_dir(home),
        mapa_dos_jogos=mapa,
        nome_do_jogo=lambda appid: nome_do_appid(appid, home) or f"appid {appid}",
        sem_steam=pp.steam_root_ou_recusa(home).motivo,
        vale=pp.pino_que_vale(pino, pp.default_compat_dir(home)) if pino else None,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="qualificar_proton",
        description="A ficha e o recibo de uma versão do Proton.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_ficha = sub.add_parser("ficha", help="a ficha estática de uma pasta de Proton")
    p_ficha.add_argument("pasta", type=Path)
    p_ficha.add_argument("--fixada", type=Path, default=None)
    p_rec = sub.add_parser("recibo", help="o recibo de cada Proton instalado")
    p_rec.add_argument("--compat-dir", type=Path, default=None)
    sub.add_parser("pino", help="a régua do pino contra o recibo")
    args = parser.parse_args(argv)

    if args.cmd == "ficha":
        f = ficha(args.pasta, args.fixada)
        print(f"{f.versao}: {f.resumo()}")
        return 0 if f.passou else 1
    recibo = ler_recibo(caminho_do_recibo().read_text(encoding="utf-8"))
    if args.cmd == "recibo":
        from hefesto_dualsense4unix.integrations.proton_pin import default_compat_dir

        for _tag, linha in recibo_das_instaladas(args.compat_dir or default_compat_dir(), recibo):
            print(linha)
        return 0
    from hefesto_dualsense4unix.integrations.proton_pin import (
        default_pin_conf_path,
        parse_pin_conf,
    )

    conf = default_pin_conf_path()
    if conf is None:
        print("o proton-pin.conf não existe", file=sys.stderr)
        return 1
    problemas = o_pino_sem_recibo(parse_pin_conf(conf.read_text(encoding="utf-8")), recibo)
    for problema in problemas:
        print(problema)
    return 1 if problemas else 0


if __name__ == "__main__":
    raise SystemExit(main())
