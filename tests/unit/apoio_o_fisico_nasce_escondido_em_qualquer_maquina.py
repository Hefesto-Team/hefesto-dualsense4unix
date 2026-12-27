from __future__ import annotations

import fnmatch
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path


RAIZ = Path(__file__).resolve().parents[2]
ASSETS = RAIZ / "assets"
TERCEIROS = RAIZ / "tests" / "fixtures" / "udev" / "de-terceiros"


DIRETORIOS = ("etc", "run", "usr/local/lib", "usr/lib")


def a_regra_do_no() -> Path:
    achados = [
        p
        for p in sorted(ASSETS.glob("[0-9][0-9]-*.rules"))
        if 'KERNELS=="0005:054C:0CE6.*"' in p.read_text(encoding="utf-8")
        and 'SUBSYSTEM=="hidraw"' in p.read_text(encoding="utf-8")
    ]
    assert len(achados) == 1, achados
    return achados[0]


_TERMO = re.compile(
    r'([A-Z_]+(?:\{[^}]*\})?)\s*(==|!=|\+=|-=|:=|=)\s*"((?:[^"\\]|\\.)*)"'
)

_DE_PAI = ("KERNELS", "SUBSYSTEMS", "DRIVERS")


@dataclass
class Elo:
    kernel: str
    subsystem: str = ""
    driver: str = ""
    attrs: dict[str, str] = field(default_factory=dict)


class EtiquetasQueNaoSaem(set[str]):
    def discard(self, _etiqueta: str) -> None:
        return


@dataclass
class Aparelho:
    devpath: str
    pais: list[Elo]
    acao: str = "add"
    env: dict[str, str] = field(default_factory=dict)
    tags: set[str] = field(default_factory=set)
    modo: str | None = None
    dono: str | None = None
    grupo: str | None = None
    finais: set[str] = field(default_factory=set)
    run: list[tuple[str, str]] = field(default_factory=list)
    subsistema: str = "hidraw"

    @property
    def kernel(self) -> str:
        return self.devpath.rsplit("/", 1)[-1]

    @property
    def corrente(self) -> list[Elo]:
        return [Elo(self.kernel, self.subsistema), *self.pais]

    @property
    def acl_da_sessao(self) -> bool:
        return ("builtin", "uaccess") in self.run


def _casa(padrao: str, valor: str) -> bool:
    return any(fnmatch.fnmatchcase(valor, p) for p in padrao.split("|"))


def _linhas(arquivo: Path) -> list[tuple[int, str]]:
    texto = arquivo.read_text(encoding="utf-8").replace("\\\n", " ")
    return [
        (n, linha.strip())
        for n, linha in enumerate(texto.splitlines(), start=1)
        if linha.strip() and not linha.lstrip().startswith("#")
    ]


def _substituir(valor: str, ap: Aparelho) -> str:
    return re.sub(r"\$env\{([^}]*)\}", lambda m: ap.env.get(m.group(1), ""), valor)


def _casa_o_elo(elo: Elo, chave: str, op: str, valor: str) -> bool:
    if chave in ("KERNELS",):
        ok = _casa(valor, elo.kernel)
    elif chave == "SUBSYSTEMS":
        ok = _casa(valor, elo.subsystem)
    elif chave == "DRIVERS":
        ok = _casa(valor, elo.driver)
    else:
        nome = chave[6:-1]
        if nome not in elo.attrs:
            return False
        ok = _casa(valor, elo.attrs[nome])
    return ok if op == "==" else not ok


def _a_linha_casa(ap: Aparelho, termos: list[tuple[str, str, str]], existentes: set[str]) -> bool:
    de_pai: list[tuple[str, str, str]] = []
    for chave, op, valor in termos:
        if op not in ("==", "!="):
            if chave == "IMPORT{cmdline}":
                return False
            continue
        if chave in _DE_PAI or chave.startswith("ATTRS{"):
            de_pai.append((chave, op, valor))
            continue
        if chave == "ACTION":
            ok = _casa(valor, ap.acao)
        elif chave == "KERNEL":
            ok = _casa(valor, ap.kernel)
        elif chave == "SUBSYSTEM":
            ok = _casa(valor, ap.subsistema)
        elif chave == "DEVPATH":
            ok = _casa(valor, ap.devpath)
        elif chave == "DRIVER":
            ok = _casa(valor, "")
        elif chave == "TAG":
            ok = any(_casa(valor, t) for t in ap.tags)
        elif chave == "TEST":
            ok = valor in existentes
        elif chave.startswith("ENV{"):
            ok = _casa(valor, ap.env.get(chave[4:-1], ""))
        elif chave.startswith("ATTR{"):
            ok = False
        else:  # pragma: no cover
            raise AssertionError(f"o udev de bolso não conhece a chave {chave}{op}")
        falhou = (not ok) if op == "==" else ok
        if falhou:
            return False
    if de_pai:
        return any(
            all(_casa_o_elo(elo, c, o, v) for c, o, v in de_pai) for elo in ap.corrente
        )
    return True


def _aplicar(ap: Aparelho, termos: list[tuple[str, str, str]]) -> str | None:
    goto = None
    for chave, op, valor in termos:
        if op in ("==", "!="):
            continue
        valor = _substituir(valor, ap)
        if chave == "TAG":
            if op == "+=":
                ap.tags.add(valor)
            elif op == "-=":
                ap.tags.discard(valor)
            else:
                ap.tags = {valor}
        elif chave in ("MODE", "OWNER", "GROUP"):
            if chave in ap.finais:
                continue
            setattr(ap, {"MODE": "modo", "OWNER": "dono", "GROUP": "grupo"}[chave], valor)
            if op == ":=":
                ap.finais.add(chave)
        elif chave.startswith("ENV{"):
            ap.env[chave[4:-1]] = valor
        elif chave == "RUN" or chave.startswith("RUN{"):
            tipo = chave[4:-1] if chave.startswith("RUN{") else "program"
            if "RUN" in ap.finais or not valor:
                continue
            if op in ("=", ":="):
                ap.run.clear()
            if op == ":=":
                ap.finais.add("RUN")
            ap.run.append((tipo, valor))
        elif chave == "GOTO":
            goto = valor
    return goto


def cadeia(raiz: Path) -> list[Path]:
    por_nome: dict[str, Path] = {}
    for d in DIRETORIOS:
        pasta = raiz / d / "udev" / "rules.d"
        if not pasta.is_dir():
            continue
        for arquivo in pasta.glob("*.rules"):
            por_nome.setdefault(arquivo.name, arquivo)
    return [por_nome[nome] for nome in sorted(por_nome, key=lambda n: n.encode())]


def rodar(ap: Aparelho, raiz: Path, *, existentes: set[str] | None = None) -> Aparelho:
    existentes = existentes or set()
    ap.env.setdefault("MAJOR", "237")
    ap.env.setdefault("MINOR", ap.kernel.removeprefix("hidraw") or "0")
    ap.env.setdefault("SUBSYSTEM", ap.subsistema)
    for arquivo in cadeia(raiz):
        pulando_ate: str | None = None
        for _n, linha in _linhas(arquivo):
            termos = _TERMO.findall(linha)
            if pulando_ate is not None:
                if ("LABEL", "=", pulando_ate) in termos:
                    pulando_ate = None
                continue
            if _a_linha_casa(ap, termos, existentes):
                pulando_ate = _aplicar(ap, termos)
    return ap


def pelo_cabo(pid: str, instancia: str = "0005") -> Aparelho:
    hid = f"0003:054C:{pid.upper()}.{instancia}"
    return Aparelho(
        f"/devices/pci0000:00/0000:00:08.1/0000:0c:00.3/usb3/3-4/3-4:1.3/{hid}/hidraw/hidraw4",
        [
            Elo(hid, "hid", "playstation"),
            Elo("3-4:1.3", "usb", "usbhid"),
            Elo("3-4", "usb", "usb", {"idVendor": "054c", "idProduct": pid}),
            Elo("usb3", "usb", "usb", {"idVendor": "1d6b", "idProduct": "0003"}),
        ],
    )


TERCEIROS_POR_MAQUINA = {
    "as-duas": ("60-steam-input.rules", "71-sony-controllers.rules"),
    "so-steam-devices": ("60-steam-input.rules",),
    "so-game-devices-udev": ("71-sony-controllers.rules",),
    "nenhuma": (),
    "arch-so-steam": ("70-steam-input.rules",),
    "arch-com-game-devices-udev": ("70-steam-input.rules", "71-sony-controllers.rules"),
}

CONTEUDO_DE = {"70-steam-input.rules": "60-steam-input.rules"}


def montar(
    tmp: Path,
    *,
    terceiros: tuple[str, ...] = TERCEIROS_POR_MAQUINA["as-duas"],
    nome_da_regra: str | None = None,
    conteudo_da_regra: str | None = None,
    extra_etc: dict[str, str] | None = None,
    extra_usr: dict[str, str] | None = None,
) -> Path:
    etc = tmp / "etc" / "udev" / "rules.d"
    usr = tmp / "usr/lib" / "udev" / "rules.d"
    etc.mkdir(parents=True)
    usr.mkdir(parents=True)
    for nome in ("70-uaccess.rules", "71-seat.rules", "73-seat-late.rules", *terceiros):
        shutil.copy(TERCEIROS / CONTEUDO_DE.get(nome, nome), usr / nome)
    regra = a_regra_do_no()
    for asset in sorted(ASSETS.glob("[0-9][0-9]-*.rules")):
        if asset == regra:
            continue
        shutil.copy(asset, etc / asset.name)
    (etc / (nome_da_regra or regra.name)).write_text(
        conteudo_da_regra if conteudo_da_regra is not None else regra.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    for nome, texto in (extra_etc or {}).items():
        (etc / nome).write_text(texto, encoding="utf-8")
    for nome, texto in (extra_usr or {}).items():
        (usr / nome).write_text(texto, encoding="utf-8")
    return tmp


def _fechado(ap: Aparelho) -> tuple[bool, str]:
    motivo = (
        f"tags={sorted(ap.tags)} modo={ap.modo} dono={ap.dono} grupo={ap.grupo} "
        f"run={ap.run}"
    )
    return (
        not ap.acl_da_sessao
        and "uaccess" not in ap.tags
        and ap.modo == "0600"
        and ap.dono == "root"
        and ap.grupo == "root",
        motivo,
    )


