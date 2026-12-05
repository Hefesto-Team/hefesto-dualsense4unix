#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GERADOR — a cor do plástico sai do CSV e entra no desenho, zona por zona.

O DEFEITO QUE ELE MATA (27/08/2026). As cinco cores que o produto conhecia eram
CSS escrito à mão, numa zona só (`.corpo` / `[id$="-touchpad"] .peca`), repetido
em `src/hefesto_dualsense4unix/interface/topo.html:295-326` e em `mapa.py`. Duas
consequências, e as duas já custaram:

  1. **nenhuma régua sabia dizer se o hex ali estava certo**, porque não havia
     com o que comparar — o Cosmic Red do desenho era `#b11f54` e a amostragem
     de 27/08 devolveu `#A51C48`, uma distância de 17 que ninguém tinha como ver;
  2. **o desenho pintava o controle inteiro de uma cor**, e o DualSense não é de
     uma cor só: no Cosmic Red a casca é carmim, o painel central é PRETO e os
     analógicos são pretos.

Agora a cor é DADO. Três arquivos, um dono cada, e este script os cruza:

    docs/data/cores-do-dualsense.csv   modelo + zona -> hex        (as CORES)
    docs/data/pecas-do-dualsense.csv   peça -> zona                (as PEÇAS)
    assets/control-svg/dualsense.svg   o desenho do controle       (a GEOMETRIA)

O que ele escreve no SVG, e SÓ isto:

  * `class="z-<zona>"` em cada grupo de peça, e `z-simbolos` nos quatro glifos da
    face — as zonas nomeadas, legíveis também na árvore do editor de SVG;
  * um `<defs id="cores-do-dualsense">` com a hachura do SEM-HEX, os gradientes
    das cascas de duas cores, e o `<style>` dos 28 modelos.

**Ele não toca em geometria.** Nenhum `d`, nenhum `transform`, nenhum `x/y`. É
por isso que ele pode rodar depois de todo `importar.py` sem risco: o que se
desenha volta intacto, e as zonas são reaplicadas por cima.

    scripts/gerar_cores_do_dualsense.py            gera
    scripts/gerar_cores_do_dualsense.py --check    reprova se o disco divergir

O PORTÃO que mede o resultado é `scripts/check_cores_do_dualsense.py`. Este aqui
gera; aquele confere no navegador, que é onde a cor de verdade acontece.
"""
from __future__ import annotations

import colorsys
import csv
import pathlib
import re
import sys
from collections.abc import Sequence

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from hefesto_dualsense4unix.integrations.cor_do_plastico import (
    FUNDO_DO_CARD,
    RAZAO_DA_BORDA,
    tom_para_a_borda,
)
from hefesto_dualsense4unix.utils.color_contrast import razao_contraste, rgb_para_hex
from hefesto_dualsense4unix.interface.tokens_do_topo import token_do_topo

CSV_CORES = RAIZ / "docs/data/cores-do-dualsense.csv"
CSV_PECAS = RAIZ / "docs/data/pecas-do-dualsense.csv"
ALVOS = (
    RAIZ / "assets/control-svg/dualsense.svg",
    RAIZ / "src/hefesto_dualsense4unix/interface/ds_limpo.svg",
)

ZONAS_DE_SUPERFICIE = (
    "casca", "painel", "touch", "gatilhos", "dpad", "analogicos",
    "botoes_face", "simbolos",
)

ZONAS_SEM_ALVO = ("detalhe",)

ZONAS_DA_CASCA = ("casca_esq", "casca_dir")

GLIFOS_DA_FACE = ("glifo-triangle", "glifo-circle", "glifo-square", "glifo-cross")

_FUNDO = FUNDO_DO_CARD
_PISO = RAZAO_DA_BORDA
RAZAO_DO_GLIFO = 3.0

NAO_MEDIDA = "#4A4A52"

FUNDO_DO_GLIFO = "#%02x%02x%02x" % FUNDO_DO_CARD
HACHURA_SEM_HEX = ("#5A5A64", "#8A8A96")
LETRA_DO_ANALOGICO = "#C8CCDA"
GLIFOS_DO_MIOLO = ("glifo-stick_l", "glifo-stick_r")
ZONA_DO_MIOLO = "analogicos"
MIOLO_SEM_MODELO = "#6b7385"
SEM_MODELO = 'svg:where(:not([data-colorway]),[data-colorway=""])'

ABRE = '<defs id="cores-do-dualsense">'
FECHA = "</defs>"

PINTAVEL = ':is(path,rect,circle,ellipse,polygon):not([fill="none"])'

BANG = " !important"

TRACO_DA_BORDA = ".42"
NEUTRO_DA_BORDA = "#3a3f4b"
BORDA_DO_PLASTICO = (
    "    :is(svg[data-colorway]) .z-casca > .corpo{stroke:var(--z-casca-solida, var(--sem-plastico, "
    f"{NEUTRO_DA_BORDA}));stroke-width:{TRACO_DA_BORDA};stroke-linejoin:round;stroke-linecap:round}}")
CAMADAS_APAGADAS = "    :is(svg[data-colorway]) .oculta:not(.acesa):not(.marcada){opacity:0 !important}"
ALFA_DO_FORRO = 0.3
FUNDOS_DA_TELA = (FUNDO_DO_GLIFO, token_do_topo("app-bg"))
GLIFOS_SOBRE_O_FORRO = (
    (("glifo-dpad_up", "glifo-dpad_right", "glifo-dpad_down", "glifo-dpad_left"),
     "dpad", "casca_esq", "#D8D8D8", False),
    (("glifo-l1", "glifo-l2"), "gatilhos", "casca_esq", LETRA_DO_ANALOGICO, True),
    (("glifo-r1", "glifo-r2"), "gatilhos", "casca_dir", LETRA_DO_ANALOGICO, True),
)
FORRO = (f"    :is(svg) .forro{{fill-opacity:{ALFA_DO_FORRO};stroke:none}}\n"
         f"    {SEM_MODELO} .forro{{fill:{MIOLO_SEM_MODELO}}}")


def _le(caminho: pathlib.Path) -> list[dict[str, str]]:
    linhas = [x for x in caminho.read_text().splitlines() if x and not x.startswith("#")]
    return list(csv.DictReader(linhas))


def zonas_das_pecas() -> dict[str, list[str]]:
    """zona -> ids de peça, lido da coluna `zona` do CSV de peças.

    `luz` (lightbar e indicador de jogador) e `-` (os cinco `feat-*`) ficam de
    fora de propósito: luz não é plástico, e marcador de região não tem
    superfície. Pintá-los com a cor do casco foi o que os fazia sumir sobre a
    borda do touchpad — está medido no `mapa.py`.
    """
    fora: dict[str, list[str]] = {}
    for p in _le(CSV_PECAS):
        z = p["zona"]
        if z in ("-", "luz", ""):
            continue
        fora.setdefault(z, []).append(p["id"])
    return fora


def modelos() -> dict[str, dict[str, dict[str, str]]]:
    """id do modelo -> zona -> a linha inteira do CSV de cores."""
    fora: dict[str, dict[str, dict[str, str]]] = {}
    for c in _le(CSV_CORES):
        fora.setdefault(c["id"], {})[c["zona"]] = c
    return fora


def _tinta(linha: dict[str, str] | None) -> str:
    """O `fill` de uma zona: hex, hachura, ou a marca de não-medida.

    As duas respostas que NÃO são um hexadecimal são o ponto desta função:
      * `SEM-HEX`  — iridescente, camuflado, metálico, arte. O CSV manda, com
        todas as letras, não inventar um fill. Hachura, e a lista avisa.
      * ausente    — a zona não tem linha no CSV. Não medido não é sem cor.
    """
    if linha is None:
        return NAO_MEDIDA
    if linha["grau"] == "SEM-HEX" or not linha["hex"].strip():
        return "url(#hachura-sem-hex)"
    return linha["hex"].strip()


def e_split(zonas: dict[str, dict[str, str]]) -> bool:
    """A casca tem duas cores? Spider-Man 2 e God of War 20th têm."""
    esq, dir_ = zonas.get("casca_esq"), zonas.get("casca_dir")
    return bool(esq and dir_ and _tinta(esq) != _tinta(dir_))


def gerar_defs(mods: dict[str, dict[str, dict[str, str]]]) -> str:
    """A hachura do SEM-HEX e um gradiente por casca de duas cores.

    O corte é DURO — dois `stop` no mesmo offset —, e não um degradê: as cascas
    do Spider-Man 2 e do God of War 20th são duas metades, não uma transição.
    """
    partes = [
        '    <pattern id="hachura-sem-hex" width="4" height="4"'
        ' patternUnits="userSpaceOnUse" patternTransform="rotate(45)">',
        f'      <rect width="4" height="4" fill="{HACHURA_SEM_HEX[0]}"/>',
        f'      <rect width="2" height="4" fill="{HACHURA_SEM_HEX[1]}"/>',
        "    </pattern>",
    ]
    for mid in sorted(mods):
        if not e_split(mods[mid]):
            continue
        a = legivel(_tinta(mods[mid]["casca_esq"]))
        b = legivel(_tinta(mods[mid]["casca_dir"]))
        partes += [
            f'    <linearGradient id="casca-{mid}" x1="0" y1="0" x2="1" y2="0">',
            f'      <stop offset="50%" stop-color="{a}"/>',
            f'      <stop offset="50%" stop-color="{b}"/>',
            "    </linearGradient>",
        ]
    return "\n".join(partes)


def legivel(tinta: str) -> str:
    """A mesma cor, clareada só o quanto for preciso para se ver no fundo escuro.

    **O DEFEITO VISTO EM 27/08/2026:** com a cor pintando zona por zona, os
    glifos, a borda do touchpad, a caixa de som, o botão do microfone, os
    analógicos, share e options e os glifos da face sumiam do desenho no Cosmic Red. E estava CERTO pelo dado: naquele modelo o painel,
    o touch, os analógicos e os símbolos são `#1A1A1C` — **preto**. O que o dado
    não sabia é que **este desenho é de LINHA sobre fundo escuro**: preto sobre
    `#282a36` dá razão de contraste **1,22**, e a peça deixa de existir.

    É o mesmo defeito que `tom_para_a_borda` já resolve para a borda do card —
    *"Midnight Black pintado cru não é uma borda preta: é a AUSÊNCIA de borda"* —
    e por isso a conta é a DELE, importada, e não uma segunda escrita aqui.
    Acima do piso a cor passa **intacta**: White e Starlight Blue não são mexidos.

    O dado cru não se perde: ele continua em `--z-<zona>-crua`, para quem precisa
    da cor do plástico e não da cor que se vê.
    """
    if not tinta.startswith("#"):
        return tinta
    return tom_para_a_borda(tinta) or tinta


def tom_que_se_le(tom: str, fundos: Sequence[str], *, piso: float = RAZAO_DO_GLIFO) -> str:
    """`tom` quando já dá `piso` de contraste contra todo fundo; abaixo disso, a mesma matiz
    clareada ou escurecida, no menor passo que alcança o piso
    (D-0312-O-PISO-DO-GLIFO-VALE-EM-TODA-TELA-QUE-DESENHA-O-CONTROLE)."""
    def rgb(hexa: str) -> tuple[int, int, int]:
        bruto = hexa.strip().lstrip("#")
        return int(bruto[0:2], 16), int(bruto[2:4], 16), int(bruto[4:6], 16)

    contra = [rgb(f) for f in fundos]

    def razao(cor: tuple[int, int, int]) -> float:
        return min(razao_contraste(cor, f) for f in contra)

    cor = rgb(tom)
    if razao(cor) >= piso:
        return tom
    matiz, luz, saturacao = colorsys.rgb_to_hls(*(c / 255 for c in cor))
    for passo in range(1, 256):
        for claridade in (luz + passo / 255, luz - passo / 255):
            if 0 <= claridade <= 1:
                r, g, b = colorsys.hls_to_rgb(matiz, claridade, saturacao)
                tentativa = (round(r * 255), round(g * 255), round(b * 255))
                if razao(tentativa) >= piso:
                    return rgb_para_hex(tentativa)
    extremos: list[tuple[int, int, int]] = [(255, 255, 255), (0, 0, 0)]
    return rgb_para_hex(max(extremos, key=razao))


def faixas(valor: str) -> list[str]:
    """As cores que um `fill` pinta: o hex, ou as duas faixas da hachura do SEM-HEX."""
    return list(HACHURA_SEM_HEX) if valor.startswith("url(") else [valor]


def sobre(fundo: str, tinta: str, alfa: float = ALFA_DO_FORRO) -> str:
    """`tinta` a `alfa` por cima de `fundo`, misturadas como o navegador mistura (sRGB)."""
    f, t = (tuple(int(c.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) for c in (fundo, tinta))
    return rgb_para_hex(tuple(round(a * (1 - alfa) + b * alfa) for a, b in zip(f, t, strict=True)))


def fundos_do_forro(zona: str, casca: str, fora_da_casca: bool = False) -> list[str]:
    """O que fica por baixo de um glifo sobre o forro de uma peça: o forro da peça (`zona`, já
    legível) a `ALFA_DO_FORRO` sobre o forro da casca (`casca`) e o fundo da tela; com
    `fora_da_casca`, também direto sobre o fundo (a peça que passa da borda, como os ombros)."""
    fora = []
    for tela in FUNDOS_DA_TELA:
        meios = [sobre(tela, c) for c in faixas(casca)] + ([tela] if fora_da_casca else [])
        for meio in meios:
            fora += [sobre(meio, z) for z in faixas(zona)]
    return fora


def a_que_pinta(zona: str, crua: str, fundos: Sequence[str] = (FUNDO_DO_GLIFO,)) -> str:
    """A cor que pinta a zona, a partir do dado cru: a legível; no símbolo da face, que é
    informação e não plástico, a que se lê a 3:1 sobre `fundos` (:func:`tom_que_se_le`)."""
    if zona == "simbolos" and crua.startswith("#"):
        return tom_que_se_le(crua, fundos)
    return legivel(crua)


def letra_do_miolo(miolo: str) -> str:
    """A cor da letra do analógico sobre o miolo pintado de `miolo` (na pior faixa da hachura):
    a do desenho quando se lê a 3:1, e a mesma matiz mais escura ou mais clara quando não."""
    faixas = list(HACHURA_SEM_HEX) if miolo.startswith("url(") else [miolo]
    return tom_que_se_le(LETRA_DO_ANALOGICO, faixas)


def regras_da_letra(escopo: str, letra: str, quais: str = "") -> list[str]:
    """As duas linhas de folha que pintam a letra do analógico de `letra` sob `escopo`."""
    alvo = ",".join(f'[id$="{g}"]' for g in GLIFOS_DO_MIOLO)
    return [f"    {escopo} :is({alvo}){quais}{{color:{letra}{BANG}}}",
            f"    {escopo} :is({alvo}){quais} text{{fill:currentColor{BANG}}}"]


def tintas_do_modelo(
    mid: str, zonas: dict[str, dict[str, str]]
) -> dict[str, str]:
    """zona -> o valor de `fill` daquele modelo, já resolvido.

    Cada zona sai em DUAS variáveis: `--z-<zona>-crua` é o dado do CSV, intocado,
    e `--z-<zona>` é a cor **legível** (ver `legivel`), que é a que pinta.

    `casca` é a única que pode não ser uma cor: quando as duas metades diferem,
    é o gradiente de corte duro. `casca_solida` acompanha, com o hex da
    metade esquerda, para quem precisa de UMA cor — a borda de identidade da
    peça, o traço que arredonda o bico do punho, o chip da fita.
    """
    cru: dict[str, str] = {}
    for zona in ZONAS_DE_SUPERFICIE:
        if zona == "casca":
            cru["casca"] = (f"url(#casca-{mid})" if e_split(zonas)
                            else _tinta(zonas.get("casca_esq")))
            cru["casca-solida"] = _tinta(zonas.get("casca_esq"))
        else:
            cru[zona] = _tinta(zonas.get(zona))
    fora: dict[str, str] = {}
    for k, v in cru.items():
        fora[f"{k}-crua"] = v
        fora[k] = legivel(v)
    fora["simbolos"] = a_que_pinta("simbolos", cru["simbolos"], fundos_do_forro(
        fora["botoes_face"], casca_do_lado(zonas, fora, "casca_dir")))
    return fora


def casca_do_lado(zonas: dict[str, dict[str, str]], tintas: dict[str, str], lado: str) -> str:
    """A tinta da casca que pinta o lado `lado` (`casca_esq` ou `casca_dir`)."""
    return legivel(_tinta(zonas.get(lado))) if e_split(zonas) else tintas["casca"]


def regras_do_glifo_sobre_o_forro(mid: str, zonas: dict[str, dict[str, str]],
                                  tintas: dict[str, str]) -> list[str]:
    """A cor de cada glifo que fica sobre o forro (o direcional e os ombros) quando a do desenho
    não se lê a 3:1 sobre ele (D-0312-O-PISO-DO-GLIFO-VALE-EM-TODA-TELA-QUE-DESENHA-O-CONTROLE)."""
    linhas = []
    escopo = f'svg[data-colorway="{mid}"]'
    for glifos, zona, lado, tom, fora_da_casca in GLIFOS_SOBRE_O_FORRO:
        cor = tom_que_se_le(tom, fundos_do_forro(
            tintas[zona], casca_do_lado(zonas, tintas, lado), fora_da_casca))
        if cor.lower() != tom.lower():
            alvo = ",".join(f'[id$="{g}"]' for g in glifos)
            linhas += [f"    {escopo} :is({alvo}){{color:{cor}{BANG}}}",
                       f"    {escopo} :is({alvo}) :is(path,text){{fill:currentColor{BANG}}}"]
    return linhas


def _regra(mid: str, zona: str) -> str:
    """Uma linha de folha. `simbolos` pinta a PALAVRA, não o preenchimento.

    Os quatro glifos da face são traço puro — `fill="none" stroke="currentColor"`.
    Pintar `fill` neles não faz nada, e pintar `stroke` os arrancaria da folha do
    mapa, que usa `currentColor` para acender no hover. `color` resolve os dois:
    o traço herda a cor do plástico em repouso, e o hover continua mandando.
    """
    if zona == "simbolos":
        return f'    svg[data-colorway="{mid}"] .z-simbolos{{color:var(--z-simbolos){BANG}}}'
    return (f'    svg[data-colorway="{mid}"] .z-{zona} {PINTAVEL}'
            f"{{fill:var(--z-{zona}){BANG}}}")


def gerar_style(
    mods: dict[str, dict[str, dict[str, str]]],
    por_zona: dict[str, list[str]],
) -> tuple[str, list[str]]:
    """As regras dos 28 modelos: primeiro as VARIÁVEIS, depois quem as usa.

    O rodeio pela variável não é enfeite. Sem a variável, quem precisa da cor fora de um
    `fill` — o traço que arredonda o bico do punho, a borda que diz a identidade
    da peça, o chip da fita — teria de reescrever a tabela inteira, e voltaríamos
    à duplicata que este gerador existe para matar. Com a variável, todo consumidor lê
    `var(--z-casca-solida)` e a fonte continua sendo o CSV. Fecha com `BORDA_DO_PLASTICO` e
    `CAMADAS_APAGADAS`, em `:is(` para a poda de um modelo só (`monta._so_o_colorway`) as manter.
    """
    linhas = ['  <style id="cores-do-dualsense-folha">']
    incompletos = []
    ordem = sorted(mods, key=lambda k: (next(iter(mods[k].values()))["codigo_da_cor"], k))
    zonas_com_alvo = [z for z in ZONAS_DE_SUPERFICIE
                      if z == "simbolos" or por_zona.get(z)]
    for mid in ordem:
        z = mods[mid]
        obrigatorias = [x for x in ZONAS_DE_SUPERFICIE if x != "casca"] + list(ZONAS_DA_CASCA)
        faltam = [x for x in obrigatorias if x not in z]
        if faltam:
            incompletos.append(f"{mid}: {', '.join(faltam)}")
        tintas = tintas_do_modelo(mid, z)
        decl = ";".join(f"--z-{k}:{v}" for k, v in tintas.items())
        linhas.append(f'    svg[data-colorway="{mid}"]{{{decl}}}')
        for zona in zonas_com_alvo:
            linhas.append(_regra(mid, zona))
        linhas += regras_do_glifo_sobre_o_forro(mid, z, tintas)
        letra = letra_do_miolo(tintas[ZONA_DO_MIOLO])
        if letra.lower() != LETRA_DO_ANALOGICO.lower():
            linhas += regras_da_letra(f'svg[data-colorway="{mid}"]', letra)
    linhas.append(BORDA_DO_PLASTICO)
    linhas.append(CAMADAS_APAGADAS)
    linhas.append(FORRO)
    linhas += regras_da_letra(SEM_MODELO, letra_do_miolo(MIOLO_SEM_MODELO), ":not(.sobre)")
    linhas.append("  </style>")
    return "\n".join(linhas), incompletos


def marcar_zonas(svg: str, por_zona: dict[str, list[str]]) -> str:
    """Escreve `class="z-<zona>"` em cada grupo de peça. Idempotente.

    FUNDE com a classe que já estiver lá em vez de acrescentar um segundo
    atributo `class` — dois `class` na mesma tag e o navegador ignora o segundo,
    em silêncio. O grupo do PS carrega `sem-tinta` e não pode perdê-la.
    """
    porid = {pid: z for z, ids in por_zona.items() for pid in ids}
    for pid in GLIFOS_DA_FACE:
        porid[pid] = "simbolos"

    def _no_grupo(m: re.Match[str]) -> str:
        tag, pid = m.group(0), m.group(1)
        zona = porid.get(pid)
        if not zona:
            return tag
        classe = f"z-{zona}"
        atual = re.search(r'\sclass="([^"]*)"', tag)
        if atual:
            nomes = [c for c in atual.group(1).split() if not c.startswith("z-")]
            nomes.append(classe)
            return tag.replace(atual.group(0), f' class="{" ".join(nomes)}"', 1)
        return tag.replace(f'id="{pid}"', f'id="{pid}" class="{classe}"', 1)

    return re.sub(r'<g\b[^>]*\bid="([^"]+)"[^>]*>', _no_grupo, svg)


def montar(svg: str) -> tuple[str, list[str]]:
    por_zona = zonas_das_pecas()
    mods = modelos()
    style, incompletos = gerar_style(mods, por_zona)
    miolo = gerar_defs(mods) + "\n" + style

    svg = marcar_zonas(svg, por_zona)
    cabeca = svg[: svg.index(">", svg.index("<svg ")) + 1]
    if "data-colorway=" not in cabeca:
        svg = svg.replace("<svg ", '<svg data-colorway="cosmic-red" ', 1)

    novo = f"{ABRE}\n{miolo}\n  {FECHA}"
    i = svg.find(ABRE)
    if i >= 0:
        j = svg.index(FECHA, i) + len(FECHA)
        return svg[:i] + novo + svg[j:], incompletos
    k = svg.find("</defs>")
    if k < 0:
        raise SystemExit("ERRO: o SVG não tem <defs> — âncora ausente")
    k += len("</defs>")
    return svg[:k] + "\n  " + novo + svg[k:], incompletos


def main() -> int:
    checar = "--check" in sys.argv
    problemas: list[pathlib.Path] = []
    incompletos: list[str] = []
    for alvo in ALVOS:
        atual = alvo.read_text()
        novo, incompletos = montar(atual)
        if novo == atual:
            if not checar:
                print(f"  igual   {alvo.relative_to(RAIZ)}")
        elif checar:
            problemas.append(alvo)
        else:
            alvo.write_text(novo)
            print(f"  gerado  {alvo.relative_to(RAIZ)}")

    if checar and problemas:
        print("FALHA: o desenho não bate com os CSV. Rode:")
        print("  scripts/gerar_cores_do_dualsense.py")
        for p in problemas:
            print(f"    diverge: {p.relative_to(RAIZ)}")
        return 1

    mods = modelos()
    print(f"\n{len(mods)} modelos · {len(ZONAS_DE_SUPERFICIE)} zonas de superfície"
          f" · {len(ZONAS_SEM_ALVO)} declarada sem alvo ({', '.join(ZONAS_SEM_ALVO)})")
    if incompletos:
        print("SEM AMOSTRAGEM — a zona cai na cor de não-medida, e a tela diz:")
        for x in incompletos:
            print(f"    {x}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
