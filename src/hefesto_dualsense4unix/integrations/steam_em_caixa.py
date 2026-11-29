"""A Steam que mora numa caixa (Flatpak ou Snap): a casa da caixa e o que o Hefesto leva.

Dentro da caixa o ``$HOME`` do atalho é a casa da própria caixa
(``~/.var/app/com.valvesoftware.Steam`` no Flatpak, ``~/snap/steam/common`` no Snap), e o
soquete do serviço só aparece onde a caixa o deixa entrar. O Flatpak recebe o soquete por um
override de usuário; o Snap estrito só o alcança quando o perfil do AppArmor dele cita o
serviço, e quando não cita o Hefesto não entra nos jogos dele nem fixa o Proton: a frase
:data:`FRASE_DO_SNAP` diz isso, sem prometer.

Módulo 100% stdlib: o ``steam_launch_options`` o executa solto (install e uninstall).
"""
from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

_LOG = logging.getLogger(__name__)

FLATPAK_ID = "com.valvesoftware.Steam"

TIPO_FLATPAK = "Flatpak"
TIPO_SNAP = "Snap"

CASAS_RELATIVAS = (
    (TIPO_FLATPAK, f".var/app/{FLATPAK_ID}"),
    (TIPO_SNAP, "snap/steam/common"),
)

SOQUETE_DO_SERVICO = "xdg-run/hefesto-dualsense4unix"

PASTA_DOS_OVERRIDES = ".local/share/flatpak/overrides"

PERFIS_DO_SNAP = Path("/var/lib/snapd/apparmor/profiles")

ENV_DOS_PERFIS_DO_SNAP = "HEFESTO_PERFIS_DO_SNAP"

NOME_DO_PRODUTO = "hefesto-dualsense4unix"

BIN_RELATIVO = f".local/share/{NOME_DO_PRODUTO}/bin"

ESTADO_RELATIVO = f".local/state/{NOME_DO_PRODUTO}"

AMBIENTE_RELATIVO = f"{ESTADO_RELATIVO}/launch_env"

FRASE_DO_SNAP = (
    "A Steam do Snap não deixa o Hefesto entrar nos jogos nem fixar o Proton. "
    "Com a Steam do Flatpak ou do sistema, tudo funciona."
)

ROTULO_DO_SNAP = "Snap: jogos sem o Hefesto"

_OK = "[ OK ]"
_WARN = "[WARN]"


@dataclass(frozen=True)
class Caixa:
    """Uma Steam em caixa: ``lar`` é o do sistema; ``casa``, o que a caixa vê como ``$HOME``."""

    tipo: str
    lar: Path
    casa: Path
    deixa: bool

    @property
    def raiz(self) -> Path:
        return self.casa / ".steam/steam"

    @property
    def bin(self) -> Path:
        return self.casa / BIN_RELATIVO

    @property
    def ambiente(self) -> Path:
        return self.casa / AMBIENTE_RELATIVO

    @property
    def override(self) -> Path:
        return self.lar / PASTA_DOS_OVERRIDES / FLATPAK_ID


def perfis_do_snap() -> Path:
    """A pasta dos perfis do AppArmor do snapd; ``HEFESTO_PERFIS_DO_SNAP`` a troca (ensaio)."""
    ambiente = os.environ.get(ENV_DOS_PERFIS_DO_SNAP, "").strip()
    return Path(ambiente) if ambiente else PERFIS_DO_SNAP


def _o_snap_deixa(perfis: Path | None = None) -> bool:
    """O perfil do Snap da Steam cita o serviço? Sem perfil legível, não deixa."""
    pasta = perfis if perfis is not None else perfis_do_snap()
    try:
        arquivos = sorted(pasta.glob("snap.steam.*"))
    except OSError:
        return False
    for arquivo in arquivos:
        try:
            if NOME_DO_PRODUTO in arquivo.read_text(encoding="utf-8", errors="replace"):
                return True
        except OSError as erro:
            _LOG.debug("perfil do Snap ilegível: %s (%s)", arquivo, erro)
    return False


def _caixa(tipo: str, lar: Path, casa: Path, perfis: Path | None) -> Caixa:
    deixa = True if tipo == TIPO_FLATPAK else _o_snap_deixa(perfis)
    return Caixa(tipo, lar, casa, deixa)


def caixas(home: Path | None = None, perfis: Path | None = None) -> tuple[Caixa, ...]:
    """As Steams em caixa que existem neste ``home``, a do Flatpak primeiro."""
    lar = home or Path.home()
    achadas: list[Caixa] = []
    for tipo, relativo in CASAS_RELATIVAS:
        casa = lar / relativo
        if (casa / ".steam/steam").is_dir():
            achadas.append(_caixa(tipo, lar, casa, perfis))
    return tuple(achadas)


def caixa_do_vdf(vdf: Path, perfis: Path | None = None) -> Caixa | None:
    """A caixa a que este ``localconfig.vdf`` pertence, pelo caminho; ``None`` fora de caixa."""
    texto = str(vdf)
    for tipo, relativo in CASAS_RELATIVAS:
        marca = "/" + relativo + "/"
        achado = texto.find(marca)
        if achado >= 0:
            lar = Path(texto[:achado] or "/")
            return _caixa(tipo, lar, lar / relativo, perfis)
    return None


def a_caixa_recusa(vdf: Path) -> bool:
    """True quando o vdf é de uma caixa que não deixa o Hefesto entrar (o Snap sem o perfil)."""
    caixa = caixa_do_vdf(vdf)
    return caixa is not None and not caixa.deixa


def frase_de_quem_recusa(home: Path | None = None) -> str:
    """A frase da caixa que não deixa, ou ``""`` quando nenhuma Steam em caixa recusa."""
    return FRASE_DO_SNAP if any(not c.deixa for c in caixas(home)) else ""


def _atomico(destino: Path, conteudo: bytes, modo: int | None = None) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_name(destino.name + ".tmp-hefesto")
    temporario.write_bytes(conteudo)
    if modo is not None:
        temporario.chmod(modo)
    temporario.replace(destino)


def levar_o_wrapper(caixa: Caixa) -> list[Path]:
    """Copia o ``bin`` do Hefesto do lar para a casa da caixa; devolve o que escreveu."""
    origem = caixa.lar / BIN_RELATIVO
    escritos: list[Path] = []
    if origem.is_dir():
        for arquivo in sorted(origem.iterdir()):
            if not arquivo.is_file() or arquivo.is_symlink():
                continue
            destino = caixa.bin / arquivo.name
            conteudo = arquivo.read_bytes()
            try:
                igual = destino.read_bytes() == conteudo
            except OSError:
                igual = False
            if igual:
                continue
            _atomico(destino, conteudo, arquivo.stat().st_mode & 0o777)
            escritos.append(destino)
    caixa.ambiente.mkdir(parents=True, exist_ok=True)
    return escritos


def _linhas_do_override(caixa: Caixa) -> list[str]:
    try:
        return caixa.override.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []


def _indice_da_secao(linhas: list[str], secao: str) -> int:
    for i, linha in enumerate(linhas):
        if linha.strip() == f"[{secao}]":
            return i
    return -1


def _fim_da_secao(linhas: list[str], inicio: int) -> int:
    for i in range(inicio + 1, len(linhas)):
        if linhas[i].strip().startswith("["):
            return i
    return len(linhas)


def _itens(valor: str) -> list[str]:
    return [x for x in valor.split(";") if x]


def o_soquete_esta_no_override(caixa: Caixa) -> bool:
    """O override de usuário da Steam do Flatpak já dá o soquete do serviço?"""
    linhas = _linhas_do_override(caixa)
    inicio = _indice_da_secao(linhas, "Context")
    if inicio < 0:
        return False
    for linha in linhas[inicio + 1:_fim_da_secao(linhas, inicio)]:
        chave, _, valor = linha.partition("=")
        if chave.strip() == "filesystems" and SOQUETE_DO_SERVICO in _itens(valor.strip()):
            return True
    return False


def dar_o_soquete(caixa: Caixa) -> bool:
    """Põe ``filesystems=xdg-run/hefesto-dualsense4unix`` no override do Flatpak, o resto intacto.

    Só o Flatpak: o Snap não tem override. Devolve True quando escreveu.
    """
    if caixa.tipo != TIPO_FLATPAK or o_soquete_esta_no_override(caixa):
        return False
    linhas = _linhas_do_override(caixa)
    inicio = _indice_da_secao(linhas, "Context")
    if inicio < 0:
        linhas += (["[Context]"] if not linhas else ["", "[Context]"])
        inicio = len(linhas) - 1
    fim = _fim_da_secao(linhas, inicio)
    for i in range(inicio + 1, fim):
        chave, _, valor = linhas[i].partition("=")
        if chave.strip() == "filesystems":
            itens = [*_itens(valor.strip()), SOQUETE_DO_SERVICO]
            linhas[i] = "filesystems=" + ";".join(itens) + ";"
            break
    else:
        linhas.insert(fim, f"filesystems={SOQUETE_DO_SERVICO};")
    _atomico(caixa.override, ("\n".join(linhas) + "\n").encode("utf-8"))
    return True


def tirar_o_soquete(caixa: Caixa) -> bool:
    """Desfaz :func:`dar_o_soquete`: tira só o nosso item, e o arquivo some se ficar vazio."""
    if caixa.tipo != TIPO_FLATPAK or not o_soquete_esta_no_override(caixa):
        return False
    linhas = _linhas_do_override(caixa)
    inicio = _indice_da_secao(linhas, "Context")
    fim = _fim_da_secao(linhas, inicio)
    for i in range(inicio + 1, fim):
        chave, _, valor = linhas[i].partition("=")
        if chave.strip() != "filesystems":
            continue
        itens = [x for x in _itens(valor.strip()) if x != SOQUETE_DO_SERVICO]
        if itens:
            linhas[i] = "filesystems=" + ";".join(itens) + ";"
        else:
            del linhas[i]
        break
    secao = _indice_da_secao(linhas, "Context")
    if secao >= 0 and not any(
        x.strip() for x in linhas[secao + 1:_fim_da_secao(linhas, secao)]
    ):
        del linhas[secao]
    if not any(x.strip() for x in linhas):
        caixa.override.unlink(missing_ok=True)
        return True
    _atomico(caixa.override, ("\n".join(linhas).strip("\n") + "\n").encode("utf-8"))
    return True


def preparar(caixa: Caixa) -> list[str]:
    """Deixa a caixa pronta: o wrapper na casa da caixa e, no Flatpak, o soquete."""
    feitos: list[str] = []
    for escrito in levar_o_wrapper(caixa):
        feitos.append(str(escrito))
    if dar_o_soquete(caixa):
        feitos.append(str(caixa.override))
    return feitos


def recolher(caixa: Caixa) -> list[str]:
    """O inverso de :func:`preparar` (uninstall): o que o Hefesto pôs na caixa sai; o resto fica."""
    tirados: list[str] = []
    for relativo in (f".local/share/{NOME_DO_PRODUTO}", ESTADO_RELATIVO):
        alvo = caixa.casa / relativo
        if alvo.is_dir():
            shutil.rmtree(alvo, ignore_errors=True)
            tirados.append(str(alvo))
    if tirar_o_soquete(caixa):
        tirados.append(str(caixa.override))
    return tirados


def espelhar_o_ambiente(
    origem: Path, nomes: set[str], home: Path | None = None
) -> list[Path]:
    """Leva ``default.env`` e ``steam_app_*.env`` à casa de cada caixa que deixa; poda os velhos.

    É o que o wrapper lê quando o soquete não responde. Só espelha o ``launch_env`` do próprio
    lar (um estado de outra pasta, como o de um ensaio, não vai para a casa de ninguém). Devolve
    os destinos escritos.
    """
    escritos: list[Path] = []
    lar = home or Path.home()
    if origem.resolve() != (lar / AMBIENTE_RELATIVO).resolve():
        return escritos
    for caixa in caixas(lar):
        if not caixa.deixa:
            continue
        caixa.ambiente.mkdir(parents=True, exist_ok=True)
        for nome in sorted(nomes):
            try:
                conteudo = (origem / nome).read_bytes()
            except OSError as erro:
                _LOG.debug("ambiente sem origem: %s (%s)", nome, erro)
                continue
            destino = caixa.ambiente / nome
            if destino.is_file() and destino.read_bytes() == conteudo:
                continue
            _atomico(destino, conteudo)
            escritos.append(destino)
        for velho in caixa.ambiente.glob("steam_app_*.env"):
            if velho.name not in nomes:
                velho.unlink(missing_ok=True)
    return escritos


def linhas_do_doctor(home: Path | None = None) -> list[tuple[str, str]]:
    """``(tag, mensagem)`` por Steam em caixa: o que alcança e o que falta."""
    linhas: list[tuple[str, str]] = []
    for caixa in caixas(home):
        if not caixa.deixa:
            linhas.append((_WARN, f"Steam do {caixa.tipo}: {FRASE_DO_SNAP}"))
            continue
        faltam = []
        if not (caixa.bin / "hefesto-launch").is_file():
            faltam.append("o atalho na casa da caixa")
        if caixa.tipo == TIPO_FLATPAK and not o_soquete_esta_no_override(caixa):
            faltam.append("o soquete do serviço no override do Flatpak")
        if faltam:
            linhas.append((
                _WARN,
                f"Steam do {caixa.tipo}: falta {' e '.join(faltam)}; o install repõe",
            ))
        else:
            linhas.append((_OK, f"Steam do {caixa.tipo}: o Hefesto alcança os jogos"))
    return linhas


def main(argv: list[str] | None = None) -> int:
    """``--frase``: imprime a frase da caixa que não deixa, ou nada (o install a repete)."""
    import sys

    argumentos = sys.argv[1:] if argv is None else argv
    if argumentos == ["--frase"]:
        frase = frase_de_quem_recusa()
        if frase:
            print(frase)
        return 0
    print("uso: steam_em_caixa.py --frase", file=sys.stderr)
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
