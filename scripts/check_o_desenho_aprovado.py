#!/usr/bin/env python3
"""O produto não anda na frente do desenho aprovado, e não fica atrás dele calado."""
from __future__ import annotations

import hashlib
import re
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
from hefesto_dualsense4unix.interface import onde

sys.path.insert(0, str(RAIZ / "src" / "hefesto_dualsense4unix" / "interface"))
from monta import PAGINAS_QUE_SAIRAM

ENSAIO = onde.ENSAIO
SAIRAM = frozenset(PAGINAS_QUE_SAIRAM)

PUBLICADO = onde.PUBLICADO
DECLARACOES = ENSAIO / "DIVERGENCIAS.md"
IGNORE = RAIZ / ".ignore"
GERADOS_DA_BUSCA = ("docs/specs.html",)
CABECALHO_DO_IGNORE = (
    "# O que a busca (ripgrep e a dos agentes) não lê duas vezes: o que se gera ou se copia.\n"
    "# docs/specs.html é gerado do mapa-controles.csv; cada mockup/ igual ao publicado em\n"
    "# interface/paginas/ é a mesma página. Quem regrava: scripts/check_o_desenho_aprovado.py\n"
    "# (--publicar e --ignore). Os portões abrem esses arquivos pelo caminho e não mudam.\n"
)


def paginas() -> list[str]:
    """As páginas que a régua cobre, enumeradas a partir do DESENHO (`mockup/`), menos as que saíram do produto."""
    return sorted(
        p.name
        for p in ENSAIO.glob("*.html")
        if not p.name.startswith(".") and not p.name.endswith(".dc.html")
        and p.name not in SAIRAM
    )


INVISIVEIS = re.compile(
    r'\s(?:data-campo|data-papel|data-gesto|data-controle|data-uniq|data-id'
    r'|data-eixo|data-bloco|data-lado|data-sensor|data-mudo|data-rota'
    r'|data-mic-modo|data-forca|data-mascara|data-conectado|data-lista'
    r'|data-degrau|data-modo|data-gatilho|data-entrada|data-clique'
    r'|data-hef-gesto|data-hef|data-ajuste|data-player'
        r'|data-hex|data-v|data-hef-alvo|data-hef-rolar'
    r'|data-hef-quando|data-hef-classe'
    r'|data-linha|data-hef-forma|data-face'
    r')="[^"]*"'
)


def o_que_se_ve(caminho: Path) -> bytes:
    """O HTML sem os endereços de pintura — o que chega aos olhos."""
    return INVISIVEIS.sub("", caminho.read_text(encoding="utf-8")).encode("utf-8")


def soma(caminho: Path) -> str:
    return hashlib.sha256(o_que_se_ve(caminho)).hexdigest()


def declaradas() -> set[str]:
    """As páginas declaradas EM TRABALHO, lidas dos títulos `## nome.html`."""
    if not DECLARACOES.exists():
        return set()
    texto = DECLARACOES.read_text(encoding="utf-8")
    corpo = texto.split("\n---\n", 1)[-1]
    return {m.group(1).strip() for m in re.finditer(r"^##\s+(\S+\.html)\s*$", corpo, re.M)}


def medir() -> tuple[list[str], list[str], list[str]]:
    """Devolve (atrasadas, só-no-ensaio, só-no-publicado)."""
    atrasadas, so_ensaio, so_publicado = [], [], []
    for nome in paginas():
        no_produto = PUBLICADO / nome
        if not no_produto.exists():
            so_ensaio.append(nome)
        elif soma(ENSAIO / nome) != soma(no_produto):
            atrasadas.append(nome)
    for p in PUBLICADO.glob("*.html"):
        if p.name.endswith(".dc.html") or p.name in SAIRAM:
            continue
        if not (ENSAIO / p.name).exists():
            so_publicado.append(p.name)
    return atrasadas, so_ensaio, sorted(so_publicado)


def iguais_ao_publicado(ensaio: Path = ENSAIO, publicado: Path = PUBLICADO) -> list[str]:
    """Os `mockup/NN.html` byte a byte iguais à página publicada: a mesma página, duas vezes."""
    return sorted(
        p.name for p in ensaio.glob("*.html")
        if (publicado / p.name).is_file() and p.read_bytes() == (publicado / p.name).read_bytes()
    )


def conteudo_do_ignore(raiz: Path = RAIZ, ensaio: Path = ENSAIO, publicado: Path = PUBLICADO) -> str:
    """O texto que o `.ignore` tem de ter: os gerados e cada desenho igual ao publicado."""
    pasta = ensaio.relative_to(raiz).as_posix()
    linhas = [*GERADOS_DA_BUSCA, *(f"{pasta}/{nome}" for nome in iguais_ao_publicado(ensaio, publicado))]
    return CABECALHO_DO_IGNORE + "\n".join(linhas) + "\n"


def divergencia_do_ignore(texto: str, raiz: Path = RAIZ, ensaio: Path = ENSAIO,
                          publicado: Path = PUBLICADO) -> tuple[list[str], list[str]]:
    """``(faltam, sobram)``: o que o `.ignore` deveria listar e não lista, e o que lista sem dever."""
    pedido = {l for l in conteudo_do_ignore(raiz, ensaio, publicado).splitlines() if not l.startswith("#")}
    tem = {l.strip() for l in texto.splitlines() if l.strip() and not l.startswith("#")}
    return sorted(pedido - tem), sorted(tem - pedido)


def divergencia_que_reprova(texto: str, raiz: Path = RAIZ, ensaio: Path = ENSAIO,
                            publicado: Path = PUBLICADO,
                            em_trabalho: set[str] | None = None) -> tuple[list[str], list[str]]:
    """A divergência sem as páginas declaradas em trabalho, cujo desenho anda à frente do
    publicado até o `--publicar`, que regrava o `.ignore`."""
    faltam, sobram = divergencia_do_ignore(texto, raiz, ensaio, publicado)
    pasta = ensaio.relative_to(raiz).as_posix()
    dispensadas = {f"{pasta}/{nome}" for nome in (declaradas() if em_trabalho is None else em_trabalho)}
    return faltam, [s for s in sobram if s not in dispensadas]


def regravar_o_ignore() -> bool:
    """Regrava o `.ignore` quando ele difere do que a árvore pede. True se mexeu."""
    novo = conteudo_do_ignore(RAIZ, ENSAIO, PUBLICADO)
    if IGNORE.is_file() and IGNORE.read_text(encoding="utf-8") == novo:
        return False
    IGNORE.write_text(novo, encoding="utf-8")
    return True


def _alvos(argv: list[str]) -> list[str]:
    """Traduz `--publicar 02 09` nos nomes de arquivo. Sem argumento: todas."""
    pedidos = [a for a in argv if not a.startswith("-")]
    if not pedidos:
        return paginas()
    escolhidas, desconhecidos = [], []
    for pedido in pedidos:
        casam = [n for n in paginas() if n == pedido or n.startswith(f"{pedido}-")]
        if casam:
            escolhidas.extend(casam)
        else:
            desconhecidos.append(pedido)
    if desconhecidos:
        raise SystemExit(
            f"ERRO: não achei página para {', '.join(desconhecidos)}.\n"
            f"  As que existem no desenho: {', '.join(paginas())}"
        )
    return sorted(set(escolhidas))


def publicar(argv: list[str]) -> int:
    """Leva o desenho ao produto. É o que roda depois do OK numa aba."""
    alvos = _alvos(argv)
    atrasadas, _, _ = medir()
    for nome in alvos:
        shutil.copy2(ENSAIO / nome, PUBLICADO / nome)
    if len(alvos) == len(paginas()):
        for p in PUBLICADO.glob("*.html"):
            if not p.name.endswith(".dc.html") and (
                    p.name in SAIRAM or not (ENSAIO / p.name).exists()):
                p.unlink()
    _tirar_declaracoes(alvos)
    regravar_o_ignore()
    mudaram = [n for n in alvos if n in atrasadas]
    print(f"publicado: {len(alvos)} página(s) · {len(mudaram)} mudou/mudaram de fato")
    for nome in mudaram:
        print(f"  - {nome}")
    if not mudaram:
        print("  (o produto já estava igual ao desenho nessas páginas)")
    return 0


DIZ_O_QUE_ESPERA = re.compile(
    r"enquanto|at[ée] (?:voc[êe] )?publicar|hoje (?:se|quem usa) v[êe]|"
    r"o produto continua|na tela de hoje|sem publicar|at[ée] l[áa]",
    re.I,
)


def declaracoes_sem_custo() -> list[str]:
    """As seções que não dizem o que o produto faz enquanto espera o OK."""
    if not DECLARACOES.exists():
        return []
    _, sep, corpo = DECLARACOES.read_text(encoding="utf-8").partition("\n---\n")
    if not sep:
        return []
    mudas, atual, texto = [], None, []
    for linha in corpo.splitlines():
        titulo = re.match(r"^##\s+(\S+\.html)\s*$", linha)
        if titulo:
            if atual and not DIZ_O_QUE_ESPERA.search("\n".join(texto)):
                mudas.append(atual)
            atual, texto = titulo.group(1), []
        elif atual:
            texto.append(linha)
    if atual and not DIZ_O_QUE_ESPERA.search("\n".join(texto)):
        mudas.append(atual)
    return mudas


def so_mudou_endereco(nome: str) -> bool:
    """O desenho e o produto MOSTRAM a mesma coisa, e só os endereços mudaram?"""
    no_produto = PUBLICADO / nome
    if not no_produto.exists():
        return False
    return o_que_se_ve(ENSAIO / nome) == o_que_se_ve(no_produto)


def publicar_enderecos(argv: list[str]) -> int:
    """Leva ao produto SÓ o que não muda um pixel — e recusa o resto."""
    alvos = _alvos(argv)
    levadas, recusadas, ja_iguais = [], [], []
    for nome in alvos:
        if not (PUBLICADO / nome).exists():
            recusadas.append((nome, "a página não existe no produto — é desenho novo"))
        elif (ENSAIO / nome).read_bytes() == (PUBLICADO / nome).read_bytes():
            ja_iguais.append(nome)
        elif so_mudou_endereco(nome):
            shutil.copy2(ENSAIO / nome, PUBLICADO / nome)
            levadas.append(nome)
        else:
            recusadas.append((nome, "o DESENHO mudou, e isto pede uma decisão de produto antes de publicar"))

    print(f"endereços: {len(levadas)} levada(s) · {len(recusadas)} recusada(s) "
          f"· {len(ja_iguais)} já igual(is)")
    for nome in levadas:
        print(f"  levada   {nome}  (nenhum pixel mudou)")
    for nome, porque in recusadas:
        print(f"  RECUSADA {nome}  ({porque})")
    if recusadas:
        print("\n  As recusadas esperam o OK:")
        for nome, _ in recusadas:
            print(f"      scripts/check_o_desenho_aprovado.py --publicar {nome[:2]}")
    _tirar_declaracoes([n for n in levadas if soma(ENSAIO / n) == soma(PUBLICADO / n)])
    regravar_o_ignore()
    return 0


def _tirar_declaracoes(alvos: list[str]) -> None:
    """Apaga do DIVERGENCIAS.md a seção das páginas publicadas."""
    if not DECLARACOES.exists():
        return
    texto = DECLARACOES.read_text(encoding="utf-8")
    cabeca, sep, corpo = texto.partition("\n---\n")
    if not sep:
        return
    guardadas, pulando = [], False
    for linha in corpo.splitlines():
        titulo = re.match(r"^##\s+(\S+\.html)\s*$", linha)
        if titulo:
            pulando = titulo.group(1).strip() in alvos
        if not pulando:
            guardadas.append(linha)
    novo = "\n".join(guardadas).strip("\n")
    if not re.search(r"^##\s+\S+\.html\s*$", novo, re.M):
        novo = "<!-- Nenhuma aba em trabalho: o produto está igual ao desenho. -->"
    DECLARACOES.write_text(f"{cabeca}\n---\n\n{novo}\n", encoding="utf-8")


def main() -> int:
    if not ENSAIO.exists():
        print("ERRO: não há `mockup/`, e sem `mockup/` não há desenho.")
        return 2
    if "--ignore" in sys.argv:
        print(".ignore regravado" if regravar_o_ignore() else ".ignore já estava em dia")
        return 0
    if "--publicar-enderecos" in sys.argv:
        return publicar_enderecos(
            sys.argv[sys.argv.index("--publicar-enderecos") + 1:]
        )
    if "--publicar" in sys.argv:
        return publicar(sys.argv[sys.argv.index("--publicar") + 1:])
    if "--aprovar" in sys.argv:
        print("ERRO: `--aprovar` copiava o PRODUTO para o DESENHO — a direção errada.")
        print("  O fluxo é `mockup/` → `layout/`. O comando de hoje é:")
        print("      scripts/check_o_desenho_aprovado.py --publicar [NN ...]")
        return 2

    atrasadas, so_ensaio, so_publicado = medir()
    decl = declaradas()
    sem_declarar = [n for n in atrasadas if n not in decl]
    orfas = sorted(decl - set(atrasadas) - set(so_ensaio))

    print(f"desenho: {len(paginas())} página(s) em `mockup/`")
    print(f"  o produto já tem ..... {len(paginas()) - len(atrasadas) - len(so_ensaio)}")
    print(f"  o produto está atrás . {len(atrasadas)}  ({len(atrasadas) - len(sem_declarar)} em trabalho)")

    if so_publicado:
        print(f"\nFALHA: {len(so_publicado)} página(s) do produto sumiram do desenho:")
        for n in so_publicado:
            print(f"  - {n}")
        print("  O produto renderiza uma página sem referência — é o colapso que a decisão de 31/08/2026 mandou desfazer.")
    if so_ensaio and any(n not in decl for n in so_ensaio):
        novas = [n for n in so_ensaio if n not in decl]
        print(f"\nFALHA: {len(novas)} página(s) novas no desenho e ainda fora do produto:")
        for n in novas:
            print(f"  - {n}")
        print("  Declare a aba em trabalho, ou publique quando a aba for aprovada.")
    if sem_declarar:
        print(f"\nFALHA: o produto está ATRÁS do desenho em {len(sem_declarar)} página(s), sem declaração:")
        for n in sem_declarar:
            print(f"  - {n}")
        print(f"\n  Veja o que mudou:   diff <(git show HEAD:layout/{sem_declarar[0]}) mockup/{sem_declarar[0]}")
        print(f"  Se a aba ainda está em trabalho, declare em {DECLARACOES.relative_to(RAIZ)}:")
        print(f"      ## {sem_declarar[0]}")
        print("      - **31/08/2026** — o ponto da lista que está aberto na aba.")
        print("  Se a aba INTEIRA foi aprovada:")
        print(f"      scripts/check_o_desenho_aprovado.py --publicar {sem_declarar[0][:2]}")
    if orfas:
        print(f"\nFALHA: {len(orfas)} declaração(ões) sem trabalho aberto — APAGUE de {DECLARACOES.name}:")
        for n in orfas:
            print(f"  - {n}")
        print("  Declaração que envelhece calada vira paisagem, e paisagem ninguém lê.")

    mudas = declaracoes_sem_custo()
    if mudas:
        print(f"\nFALHA: {len(mudas)} declaração(ões) não dizem o que o produto FAZ")
        print("       enquanto espera o OK:")
        for n in mudas:
            print(f"  - {n}")
        print("\n  Isto custou TRÊS frentes em 02/09/2026, e sempre do mesmo jeito: o")
        print("  pacote foi para o merge com o rótulo novo e a página publicada ficou")
        print("  com o antigo. O produto rodou com metade nova e metade velha —")
        print("  clique morto, tela afirmando o contrário, conteúdo vazando.")
        print("\n  Escreva na seção o que quem usa vê HOJE, com a página de agora. Por")
        print("  exemplo: `Até publicar, o pacote se limita às quatro casas que a")
        print("  página tem e diz quantos ajustes ficaram de fora.`")

    if (sem_declarar or so_publicado or orfas or mudas
            or [n for n in so_ensaio if n not in decl]):
        return 1
    print("\nOK: o produto não está atrás do desenho sem dizer por quê.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
