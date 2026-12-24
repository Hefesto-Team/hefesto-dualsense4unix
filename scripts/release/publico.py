#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _comum

BLOCO = re.compile(r"^```publico[ \t]*\n(.*?)^```[ \t]*$", re.DOTALL | re.MULTILINE)
CAMPO = re.compile(r"^([a-z]+):[ \t]*(.*)$")
CAMPOS = ("titulo", "tipo", "area", "muda", "pronto", "marco")
OBRIGATORIOS = ("titulo", "tipo", "muda", "pronto")
TIPOS = ("adicionado", "mudado", "removido", "corrigido")
MARCADOR = "A-PREENCHER"
LIMITES = {"titulo": 80, "muda": 400, "pronto": 400}
VAZAMENTOS = (
    ("um endereço de rádio", re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f])")),
    ("um caminho da máquina", re.compile(
        r"(?:/home/|/mnt/|/run/user/|/tmp/|/root/|~/|\bhefesto-(?:casa|voo)\b|\.local/state)", re.IGNORECASE)),
    ("rastro de ferramenta", re.compile(
        r"\b(?:workflows?|prompts?|intelig[êe]ncia artificial|modelos? de (?:linguagem|ia))\b"
        r"|(?-i:\bIA\b)", re.IGNORECASE)),
)
DA_CASA = (
    ("mesa", re.compile(r"\bmesa\b", re.IGNORECASE)),
    ("agente", re.compile(r"\bagentes?\b", re.IGNORECASE)),
    ("leva", re.compile(r"\blevas?\b", re.IGNORECASE)),
    ("worktree", re.compile(r"\bworktrees?\b", re.IGNORECASE)),
    ("catraca", re.compile(r"\bcatracas?\b", re.IGNORECASE)),
    ("fecho", re.compile(r"\bfechos?\b", re.IGNORECASE)),
    ("suíte", re.compile(r"\bsu[ií]tes?\b", re.IGNORECASE)),
    ("costura", re.compile(r"\bcosturas?\b", re.IGNORECASE)),
    ("roupa", re.compile(r"\broupas?\b", re.IGNORECASE)),
)
NADA_MUDA = re.compile(r"(?:^|[.;!?]\s+)nada\s+(?:muda|mudou|mudar[áa])\b", re.IGNORECASE)
ABA_CITADA = re.compile(r"\b[Aa]bas?\s+((?:[A-ZÀ-Ý][\wÀ-ÿ]*)(?:(?:,\s*|\s+e\s+)[A-ZÀ-Ý][\wÀ-ÿ]*)*)")
ABA_DA_TIRA = re.compile(r'\("([^"]+)",\s*"\d\d-[a-z-]+"\)')


def vazamentos(texto: str) -> list[str]:
    achados = []
    for nome, padrao in VAZAMENTOS:
        if padrao.search(texto):
            achados.append(nome)
    return achados


def abas_das_paginas(raiz: Path) -> set[str]:
    monta = raiz / "src" / "hefesto_dualsense4unix" / "interface" / "monta.py"
    return set(ABA_DA_TIRA.findall(monta.read_text(encoding="utf-8"))) if monta.is_file() else set()


def abas_que_nao_existem(texto: str, raiz: Path) -> list[str]:
    existentes = abas_das_paginas(raiz)
    if not existentes:
        return []
    citadas = [n for lista in ABA_CITADA.findall(texto) for n in re.split(r",\s*|\s+e\s+", lista)]
    return sorted({n for n in citadas if n not in existentes})


def extrair(texto: str) -> dict[str, str] | None:
    achado = BLOCO.search(texto)
    if not achado:
        return None
    campos: dict[str, str] = {}
    atual: str | None = None
    for linha in achado.group(1).splitlines():
        if not linha.strip():
            continue
        if linha[0] in " \t" and atual:
            campos[atual] = (campos[atual] + " " + linha.strip()).strip()
            continue
        m = CAMPO.match(linha)
        if not m:
            campos["_erro"] = f"linha que não é «campo: valor»: {linha[:60]}"
            continue
        atual = m.group(1)
        campos[atual] = re.sub(r"\s+#\s.*$", "", m.group(2)).strip()
    return campos


def areas_do_arquivo(raiz: Path) -> list[str]:
    arq = raiz / ".github" / "repositorio.yml"
    if not arq.is_file():
        return []
    return re.findall(r'nome:\s*"área: ([^"]+)"', arq.read_text(encoding="utf-8"))


def _script(raiz: Path, nome: str) -> ModuleType | None:
    arq = raiz / "scripts" / f"{nome}.py"
    spec = importlib.util.spec_from_file_location(f"{nome}_do_publico", arq) if arq.is_file() else None
    if spec is None or spec.loader is None:
        return None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def _expressoes_da_casa(raiz: Path) -> list[tuple[str, re.Pattern[str]]]:
    lista = list(DA_CASA)
    modulo = _script(raiz, "check_texto_publico")
    if modulo is not None:
        lista += list(modulo.EXPRESSOES)
    return lista


def passa_pelo_vocabulario(raiz: Path, texto: str, autoria: bool = True) -> str | None:
    portao = _script(raiz, "check_o_vocabulario_vedado_fica_fora")
    if portao is None:
        return None
    termos, _ = portao.ler_lista(portao.texto_da_lista(None) or "")
    if any(termo.search(texto) for termo in termos):
        return "tem um termo da lista que mora fora do repositório: tire-o do texto"
    if autoria and not termos:
        return f"a lista do vocabulário vedado não chegou ({portao.ENV_LISTA}): nada foi medido"
    return None


def passa_pela_autoria(raiz: Path, texto: str) -> str | None:
    script = raiz / "scripts" / "check_autoria.py"
    if not script.is_file():
        return None
    r = subprocess.run([sys.executable, str(script), "texto"], input=texto, capture_output=True, text=True, check=False)
    if r.returncode == 0:
        return None
    primeira = (r.stdout.strip() or r.stderr.strip()).splitlines()
    return "a régua de autoria recusou o texto" + (f": {primeira[0][:120]}" if primeira else "")


def _marcos(raiz: Path) -> list[dict[str, str]]:
    arq = raiz / ".github" / "repositorio.yml"
    if not arq.is_file():
        return []
    secao = re.search(r"^milestones:\n((?:[ \t]+.*\n|\n)*)", arq.read_text(encoding="utf-8"), re.MULTILINE)
    if not secao:
        return []
    marcos: list[dict[str, str]] = []
    for linha in secao.group(1).splitlines():
        m = re.match(r'^\s+-\s+titulo:\s*"([^"]+)"', linha)
        if m:
            marcos.append({"titulo": m.group(1)})
            continue
        m = re.match(r"^\s+(recebe|sai):\s*(\S+)", linha)
        if m and marcos:
            marcos[-1][m.group(1)] = m.group(2)
    return marcos


def marcos_do_arquivo(raiz: Path) -> list[str]:
    return [m["titulo"] for m in _marcos(raiz) if m.get("sai") != "true"]


def marco_que_recebe(raiz: Path, estado: str) -> str | None:
    chave = estado if estado in {"feita", "espera-teste-no-aparelho"} else "aberta"
    return next((m["titulo"] for m in _marcos(raiz) if m.get("recebe") == chave and m.get("sai") != "true"), None)


def erros_de_texto(texto: str, raiz: Path, autoria: bool = True) -> list[str]:
    erros: list[str] = [f"vaza {v}: tire-o do texto" for v in vazamentos(texto)]
    for nome, padrao in _expressoes_da_casa(raiz):
        if padrao.search(texto):
            erros.append(f"tem uma palavra da casa («{nome}»): escreva para quem usa")
    motivo = passa_pelo_vocabulario(raiz, texto, autoria)
    if motivo:
        erros.append(motivo)
    if autoria and not erros:
        motivo = passa_pela_autoria(raiz, texto)
        if motivo:
            erros.append(motivo)
    return erros


def validar(bloco: dict[str, str], raiz: Path, autoria: bool = True) -> list[str]:
    erros: list[str] = []
    if "_erro" in bloco:
        erros.append(bloco["_erro"])
    erros += [f"falta o campo `{c}`" for c in OBRIGATORIOS if not bloco.get(c)]
    erros += [f"campo desconhecido `{c}`" for c in bloco if c not in CAMPOS and c != "_erro"]
    erros += [f"`{c}` ainda traz o marcador do molde ({MARCADOR}): escreva o texto" for c in CAMPOS if MARCADOR in bloco.get(c, "")]
    if bloco.get("tipo") and bloco["tipo"] not in TIPOS:
        erros.append(f"`tipo` é um destes: {', '.join(TIPOS)}")
    areas = areas_do_arquivo(raiz)
    if bloco.get("area") and areas and bloco["area"] not in areas:
        erros.append(f"`area` é uma destas (os rótulos «área: …» do repositório): {', '.join(areas)}")
    marcos = marcos_do_arquivo(raiz)
    if bloco.get("marco") and marcos and bloco["marco"] not in marcos:
        erros.append(f"`marco` é um destes (os `milestones` do repositório): {', '.join(marcos)}")
    if NADA_MUDA.search(bloco.get("muda", "")):
        erros.append(
            "`muda` diz que nada muda para quem usa: a sprint que não muda nada fica em casa, com "
            "`# publico: em-casa motivo=processo` no frontmatter e sem o bloco"
        )
    for campo in CAMPOS:
        for nome in abas_que_nao_existem(bloco.get(campo, ""), raiz):
            erros.append(f"`{campo}` cita a aba «{nome}», que a janela não tem: use o nome da tira de abas")
    for campo, limite in LIMITES.items():
        if len(bloco.get(campo, "")) > limite:
            erros.append(f"`{campo}` passa de {limite} caracteres")
    for campo in CAMPOS:
        erros += [f"`{campo}` vaza {v}: tire-o do texto" for v in vazamentos(bloco.get(campo, ""))]
        for nome, padrao in _expressoes_da_casa(raiz):
            if padrao.search(bloco.get(campo, "")):
                erros.append(f"`{campo}` tem uma palavra da casa («{nome}»): escreva para quem usa")
    motivo = passa_pelo_vocabulario(raiz, "\n".join(bloco.get(c, "") for c in CAMPOS), autoria)
    if motivo:
        erros.append(motivo)
    if autoria and not erros:
        motivo = passa_pela_autoria(raiz, "\n".join(bloco.get(c, "") for c in CAMPOS))
        if motivo:
            erros.append(motivo)
    return erros


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    raiz = _comum.RAIZ_PADRAO
    if not args:
        print("publico.py: diga os arquivos de sprint")
        return 2
    ruins = 0
    for nome in args:
        texto = Path(nome).read_text(encoding="utf-8")
        bloco = extrair(texto)
        if bloco is None:
            print(f"{nome}: sem bloco `publico` (a sprint não vai a quem usa)")
            continue
        for erro in validar(bloco, raiz):
            print(f"{nome}: {erro}")
            ruins += 1
    print(f"publico.py: {ruins} defeito(s) em {len(args)} arquivo(s)")
    return 1 if ruins else 0


if __name__ == "__main__":
    sys.exit(main())
