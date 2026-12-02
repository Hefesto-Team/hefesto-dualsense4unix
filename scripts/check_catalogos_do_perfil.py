#!/usr/bin/env python3
"""check_catalogos_do_perfil.py: um catálogo do perfil, escrito à mão, fora do dono.

O perfil guarda escolhas de listas fechadas (alvos e momentos, bases da luz, padrões dos motores,
selos da coluna Atenção, curvas do analógico). Cada tela e cada motor que reescreve a lista em tupla, lista ou conjunto
literal envelhece calado: a chave nova some do perfil ao reler, ou a tela oferece o que o perfil
recusa. Reprova, em `src/**/*.py`, todo literal de strings que traga todas as chaves de um catálogo,
menos uma no máximo, fora do módulo dono. O que a tela precisa é importar (ou derivar por
`typing.get_args`). Dicionário por chave (rótulo, dica, passos) não entra: a conferência dele é
o teste `test_os_catalogos_do_perfil_tem_um_dono`.
Sem `src/`, sai «NÃO MEDIDO», que o `portoes.sh` não conta como verde.
"""

from __future__ import annotations

import argparse
import ast
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import NamedTuple, get_args

RAIZ_PADRAO = Path(__file__).resolve().parents[1]
PACOTE = "src/hefesto_dualsense4unix"
MINIMO_DE_CHAVES = 3
FALTAM_NO_MAXIMO = 1


class Catalogo(NamedTuple):
    chaves: frozenset[str]
    donos: frozenset[str]


def catalogos_do_produto(raiz: Path) -> dict[str, Catalogo]:
    """Os catálogos, lidos dos donos: o schema, os padrões, o painel da Jogar e as curvas."""
    sys.path.insert(0, str(raiz / "src"))
    from hefesto_dualsense4unix.app.actions.jogar import painel
    from hefesto_dualsense4unix.core import curva_do_analogico
    from hefesto_dualsense4unix.profiles import padroes_dos_motores, schema

    def donos(*modulos: str) -> frozenset[str]:
        return frozenset(f"{PACOTE}/{m}" for m in modulos)

    return {
        "alvos do perfil": Catalogo(
            frozenset(get_args(schema.AlvoDoPerfil)), donos("profiles/schema.py")),
        "momentos do perfil": Catalogo(
            frozenset(get_args(schema.EventoDoPerfil)), donos("profiles/schema.py")),
        "bases da luz": Catalogo(
            frozenset(schema.TODAS_AS_BASES_DA_LUZ), donos("profiles/schema.py")),
        "padrões dos motores": Catalogo(
            frozenset(padroes_dos_motores.ESCOLHAS), donos("profiles/padroes_dos_motores.py")),
        "selos da coluna Atenção": Catalogo(
            frozenset(painel.ORDEM_DA_GRAVIDADE), donos("app/actions/jogar/painel.py")),
        "curvas do analógico": Catalogo(
            frozenset(curva_do_analogico.CURVAS), donos("core/curva_do_analogico.py")),
    }


def _strings_do_literal(no: ast.AST) -> list[str] | None:
    if not isinstance(no, (ast.Tuple, ast.List, ast.Set)):
        return None
    elementos = no.elts
    if not elementos or not all(
            isinstance(e, ast.Constant) and isinstance(e.value, str) for e in elementos):
        return None
    return [e.value for e in elementos if isinstance(e, ast.Constant)]


def _pode_ter_copia(texto: str, catalogos: Mapping[str, Catalogo]) -> bool:
    """Se o texto cita entre aspas chaves bastantes de algum catálogo (o atalho antes do `ast`)."""
    for catalogo in catalogos.values():
        piso = max(MINIMO_DE_CHAVES, len(catalogo.chaves) - FALTAM_NO_MAXIMO)
        citadas = sum(1 for c in catalogo.chaves if f'"{c}"' in texto or f"'{c}'" in texto)
        if citadas >= piso:
            return True
    return False


def copias_no_texto(texto: str, catalogos: Mapping[str, Catalogo]) -> list[tuple[int, str]]:
    """Cada literal do texto que repete um catálogo: ``(linha, nome do catálogo)``."""
    if not _pode_ter_copia(texto, catalogos):
        return []
    try:
        arvore = ast.parse(texto)
    except SyntaxError:
        return []
    achados: list[tuple[int, str]] = []
    for no in ast.walk(arvore):
        valores = _strings_do_literal(no)
        if valores is None or len(set(valores)) < MINIMO_DE_CHAVES:
            continue
        for nome, catalogo in catalogos.items():
            tem = set(valores)
            if tem <= catalogo.chaves and len(catalogo.chaves - tem) <= FALTAM_NO_MAXIMO:
                achados.append((getattr(no, "lineno", 0), nome))
    return achados


def varrer(raiz: Path, catalogos: Mapping[str, Catalogo]) -> list[str]:
    problemas: list[str] = []
    for arquivo in sorted((raiz / "src").rglob("*.py")):
        relativo = arquivo.relative_to(raiz).as_posix()
        try:
            texto = arquivo.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for linha, nome in copias_no_texto(texto, catalogos):
            if relativo in catalogos[nome].donos:
                continue
            problemas.append(
                f"{relativo}:{linha}: lista à mão dos {nome}; importe do dono "
                f"({', '.join(sorted(catalogos[nome].donos))}) ou derive dele.")
    return problemas


def main(argv: list[str] | None = None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--raiz", type=Path, default=RAIZ_PADRAO)
    args = analisador.parse_args(argv)

    if not (args.raiz / "src").is_dir():
        print(f"NÃO MEDIDO: {args.raiz} não tem src/ para varrer.")
        return 1
    catalogos = catalogos_do_produto(args.raiz)
    problemas = varrer(args.raiz, catalogos)
    if problemas:
        print(f"VERMELHO: {len(problemas)} catálogo(s) do perfil escrito(s) à mão fora do dono:")
        for problema in problemas:
            print(f"  {problema}")
        return 1
    print(f"ok: {len(catalogos)} catálogos do perfil, nenhuma lista à mão fora do dono.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
