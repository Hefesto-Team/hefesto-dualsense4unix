#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""O MAPA DO CONTROLE — a fonte da verdade das peças, funcional."""
import colorsys, csv, math, pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import onde  # noqa: E402
import caixa_da_janela, tokens_do_topo  # noqa: E402
from hefesto_dualsense4unix.utils.repo_files import (  # noqa: E402
    encontrar_glifo,
    ler_arquivo_do_repo,
)

SVG = pathlib.Path(__file__).resolve().parent / "ds_limpo.svg"
SAIDA = onde.pagina("mapa-do-controle.html")


def _do_repo(relativo):
    """O texto de um arquivo de `docs/data` desta instalação; a falta é erro de quem consulta."""
    texto = ler_arquivo_do_repo(relativo)
    if texto is None:
        raise FileNotFoundError(f"a instalação não trouxe {relativo}")
    return texto


def le_csv():
    linhas = [l for l in _do_repo("docs/data/pecas-do-dualsense.csv").splitlines()
              if l and not l.startswith("#")]
    return list(csv.DictReader(linhas))


def glifo(nome, tam=30, ativo=False):
    arq = encontrar_glifo(f"{nome}{'_active' if ativo else ''}.svg")
    if arq is None:
        return ""
    x = arq.read_text()
    x = re.sub(r"<\?xml[^>]*\?>\s*", "", x)
    x = re.sub(r"<!--.*?-->", "", x, flags=re.S)
    x = re.sub(r'(stroke|fill)="#[0-9a-fA-F]{3,8}"', r'\1="currentColor"', x)
    x = re.sub(r'\s+width="32"\s+height="32"', "", x)
    return x.replace("<svg ", f'<svg width="{tam}" height="{tam}" ', 1).strip()


_FORA_DA_SILHUETA = ("grupo-invisiveis", "grupo-glifos", "grupo-luzes", "glifo-stick_r")


def _sem_o_grupo(x, gid):
    """O desenho sem o `<g id=gid>` inteiro, com os `<g>` de dentro contados."""
    ini = x.find(f'<g id="{gid}"')
    if ini < 0:
        raise SystemExit(f"ERRO: o grupo {gid!r} sumiu do ds_limpo.svg")
    fundo = 0
    for m in re.finditer(r"<g\b|</g>", x[ini:]):
        fundo += 1 if m.group(0) == "<g" else -1
        if fundo == 0:
            return x[:ini] + x[ini + m.end():]
    raise SystemExit(f"ERRO: o grupo {gid!r} do ds_limpo.svg não fecha")


def silhueta_do_dualsense(tam=40, traco=0.9):
    """O DualSense do mapa (o MESMO `ds_limpo.svg`) como ícone de uma cor só, `currentColor`.

    Sem `id` nenhum, para não colidir com outro desenho na página, e sem as cores, as features,
    as letras e as luzes. O `traco` engrossa o contorno, que no tamanho de ícone some.
    """
    x = re.sub(r"<\?xml[^>]*\?>\s*", "", SVG.read_text())
    x = re.sub(r"<!--.*?-->", "", x, flags=re.S)
    x = re.sub(r"<defs\b.*?</defs>", "", x, flags=re.S)
    for gid in _FORA_DA_SILHUETA:
        x = _sem_o_grupo(x, gid)
    x = re.sub(r"<title>[^<]*</title>|<text\b.*?</text>", "", x, flags=re.S)
    x = re.sub(r'\s(?:id|class|filter|style|data-[a-z-]+|xmlns:bx|bx:[a-z]+)="[^"]*"', "", x)
    x = re.sub(r'(fill|stroke)="(?:#[0-9a-fA-F]{3,8}|rgb[^"]*|url\([^"]*\))"',
               r'\1="currentColor"', x)
    x = re.sub(r'\swidth="[^"]*"\s+height="[^"]*"', "", x, count=1)
    x = x.replace("<svg ", f'<svg width="{tam}" height="{tam}" aria-hidden="true" '
                  f'stroke="currentColor" stroke-width="{traco}" stroke-linejoin="round" ', 1)
    return re.sub(r">\s+<", "><", x).strip()


def glifo_do_controle():
    """O ícone do controle inteiro, de uma cor só: a «Força da vibração» da 05 e a «Intensidade
    do gatilho» da 03. Mora com a silhueta, fora do produto: só os geradores o leem."""
    return silhueta_do_dualsense(22, traco=1.4).replace("<svg ", '<svg class="gl gl-ctrl" ', 1)


CAIXAS_PROPRIAS = {
    "lightbar": [(38.9, 30.0, 45.1, 52.0), (82.9, 30.0, 89.3, 52.0)],
}


EXTERNO = {}
_ext = pathlib.Path(__file__).with_name("subpath-externo.json")
if _ext.exists():
    EXTERNO = __import__("json").loads(_ext.read_text())


def subpath_externo(d, pid=None, k=0):
    """De um path de vários subpaths, o que CONTÉM os outros."""
    partes = [p for p in re.split(r"(?<=Z)\s*(?=M)|\s(?=M\s)", d.strip()) if p.strip()]
    if len(partes) < 2:
        return d
    q = EXTERNO.get(f"{pid}|{k}", 0)
    return partes[q] if q < len(partes) else partes[0]


def bloco_fim(s, i):
    """O índice logo depois do </g> que fecha o <g> que abre em `i`."""
    prof, j = 0, i
    while True:
        n = re.search(r"<g\b|</g>", s[j:])
        if not n:
            return len(s)
        j += n.end()
        prof += 1 if n.group(0) == "<g" else -1
        if prof == 0:
            return j


def forma_cheia(svg_txt, pid):
    """O desenho da peça, com cada path reduzido ao seu contorno EXTERNO."""
    marca = f'id="mp-{pid}"'
    if marca not in svg_txt:
        return ""
    i = svg_txt.index(marca)
    ini = svg_txt.rindex("<g ", 0, i)
    prof, j = 0, ini
    while True:
        n = re.search(r"<g\b|</g>", svg_txt[j:])
        if not n:
            break
        j += n.end()
        prof += 1 if n.group(0) == "<g" else -1
        if prof == 0:
            break
    bloco = svg_txt[ini:j]
    cadeia = []
    k = ini
    while True:
        p = svg_txt.rfind("<g ", 0, k)
        if p < 0:
            break
        if bloco_fim(svg_txt, p) > j:
            t = re.search(r'\stransform="([^"]*)"', svg_txt[p:svg_txt.index(">", p)])
            if t:
                cadeia.insert(0, t.group(1))
        k = p
    tg_self = re.search(r'<g\b[^>]*\stransform="([^"]*)"', bloco)
    if tg_self:
        cadeia.append(tg_self.group(1))
    tg = type("M", (), {"group": lambda s, i: " ".join(cadeia)})() if cadeia else None
    fora, k = [], -1
    for mm in re.finditer(r"<(rect|path|circle|ellipse|polygon)\b[^>]*?/?>", bloco):
        t = mm.group(0)
        if not t.endswith("/>"):
            t = t[:-1] + "/>"
        if mm.group(1) == "path":
            k += 1
        d_ = re.search(r'\sd="([^"]*)"', t)
        if d_:
            t = t.replace(d_.group(0), f' d="{subpath_externo(d_.group(1), pid, k)}"')
        st = re.search(r'\sstyle="([^"]*)"', t)
        posicao = ""
        if st:
            manter = [d_.strip() for d_ in st.group(1).split(";")
                      if d_.strip().startswith(("transform-origin", "transform-box", "transform"))]
            if manter:
                posicao = ' style="' + "; ".join(manter) + '"'
        t = re.sub(r'\s(class|id|fill|fill-rule|stroke|stroke-width|style|opacity)="[^"]*"', "", t)
        t = t[:-2] + posicao + "/>"
        fora.append(t)
    if not fora:
        return ""
    dentro = "".join(fora)
    return f'<g transform="{tg.group(1)}">{dentro}</g>' if tg else dentro


def caixas(pid, x1, y1, x2, y2):
    return CAIXAS_PROPRIAS.get(pid, [(x1, y1, x2, y2)])


POS_GLIFO = {}
_pos = pathlib.Path(__file__).with_name("posicao-dos-glifos.json")
if _pos.exists():
    POS_GLIFO = __import__("json").loads(_pos.read_text())

TINTA = {}
_tinta = pathlib.Path(__file__).with_name("centro-da-tinta.json")
if _tinta.exists():
    TINTA = {k: tuple(v) for k, v in __import__("json").loads(_tinta.read_text()).items()}

SEM_ALVO = {"feat-giroscopio", "feat-acelerometro", "feat-bateria"}

SEM_BOTAO = {"corpo"}

HAPTICA = "feat-haptica"


def ondas_da_haptica():
    """O grupo `feat-haptica`: duas faixas onduladas logo acima do touchpad."""
    def faixa(base, x0=48.0, x1=80.0, onda=0.45, espessura=0.42, passos=32):
        xs = [x0 + (x1 - x0) * i / passos for i in range(passos + 1)]
        de_cima = [(x, base + onda * math.sin(2 * math.pi * (x - x0) / 16)) for x in xs]
        de_baixo = [(x, y + espessura) for x, y in reversed(de_cima)]
        pts = de_cima + de_baixo
        return "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in pts) + " Z"
    return (f'  <g id="mp-{HAPTICA}" class="oculta" data-feature="haptica">'
            f'<path class="peca" d="{faixa(25.7)}"/>'
            f'<path class="peca" d="{faixa(24.2)}"/></g>')

SO_O_GLIFO_ACENDE = {"ps"}

AO_LADO = {"mic": (0, 3.4)}
MESMA_LINHA = {"share": 31.4, "options": 31.4}
DESLOCA_X = {"share": -1.4, "options": 1.4}

TAMANHO = {"ps": 8.6, "stick_l": 14.0, "stick_r": 14.0,
           "share": 3.4, "options": 3.4, "mic": 3.0,
           "triangle": 4.2, "circle": 4.2, "square": 4.2, "cross": 4.2,
           "dpad_up": 4.4, "dpad_down": 4.4, "dpad_left": 4.4, "dpad_right": 4.4}
SEM_GLIFO_NO_DESENHO = set()


SOBE_A_LETRA = {"l1": "-0.2em", "r1": "-0.2em", "l2": "-0.2em", "r2": "-0.2em"}


def sobe_a_letra(svg_txt):
    """Acrescenta o `dy` ao `<text>` dos glifos que pedem, e a nenhum outro."""
    for pid, dy in SOBE_A_LETRA.items():
        alvo = f'id="glifo-{pid}"'
        if alvo not in svg_txt:
            continue
        i = svg_txt.index(alvo)
        j = svg_txt.index("</g>", i)
        bloco = svg_txt[i:j]
        novo = re.sub(r"(<text\b(?![^>]*\bdy=)[^>]*?)(/?>)", rf'\1 dy="{dy}"\2',
                      bloco, count=1)
        svg_txt = svg_txt[:i] + novo + svg_txt[j:]
    return svg_txt



TECLAS_CHEIAS = ("triangle", "circle", "square", "cross", "dpad_up", "dpad_right", "dpad_down",
                 "dpad_left", "l1", "r1", "l2", "r2", "touchpad")

GLIFO_NO_CENTRO = {"dpad_up": (0, -1, 4.4), "dpad_down": (0, 1, 4.4),
                   "dpad_left": (-1, 0, 4.4), "dpad_right": (1, 0, 4.4), "ps": (0, 0, 5.6)}

PUXA_PARA_FORA = 0.18

GLIFO_FORA_DO_MAPA = ("mic",)



def _afim(texto):
    """A matriz (a, b, c, d, e, f) de um atributo `transform` inteiro, na ordem do SVG."""
    m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    for nome, args in re.findall(r"(matrix|translate|scale|rotate)\s*\(([^)]*)\)", texto):
        v = [float(n) for n in re.findall(r"-?[\d.]+(?:e-?\d+)?", args)]
        if nome == "matrix":
            f = tuple(v)
        elif nome == "translate":
            f = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif nome == "scale":
            f = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        else:
            r = math.radians(v[0])
            f = (math.cos(r), math.sin(r), -math.sin(r), math.cos(r), 0, 0)
        a, b, c, d, e, g = m
        m = (a * f[0] + c * f[1], b * f[0] + d * f[1], a * f[2] + c * f[3],
             b * f[2] + d * f[3], a * f[4] + c * f[5] + e, b * f[4] + d * f[5] + g)
    return m


def _cadeia(svg_txt, marca):
    """A matriz que leva o `<g>` de `marca` (com a dele) ao espaço da raiz do desenho."""
    i = svg_txt.index(marca)
    ini = svg_txt.rindex("<g ", 0, i)
    fim = bloco_fim(svg_txt, ini)
    textos, k = [], ini + 3
    while True:
        p = svg_txt.rfind("<g ", 0, k)
        if p < 0:
            break
        if bloco_fim(svg_txt, p) >= fim:
            t = re.search(r'\stransform="([^"]*)"', svg_txt[p:svg_txt.index(">", p)])
            if t:
                textos.insert(0, t.group(1))
        k = p
    return _afim(" ".join(textos))


def _aplica(m, x, y):
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def _desfaz(m, x, y):
    det = m[0] * m[3] - m[1] * m[2]
    x, y = x - m[4], y - m[5]
    return (m[3] * x - m[2] * y) / det, (m[0] * y - m[1] * x) / det


def _centro(peca):
    return ((float(peca["x1"]) + float(peca["x2"])) / 2, (float(peca["y1"]) + float(peca["y2"])) / 2)


def teclas_cheias(x):
    """Cada tecla pintada por inteiro (o contorno de fora), e não só o anel: a tecla tem miolo, e
    nenhuma traz contorno de cor própria (o do touchpad era rosa em todo modelo)."""
    for pid in TECLAS_CHEIAS:
        ini = x.rindex("<g ", 0, x.index(f'id="mp-{pid}"'))
        fim = bloco_fim(x, ini)
        k = [-1]

        def cheia(mm, pid=pid, k=k):
            k[0] += 1
            d = subpath_externo(mm.group(2), pid, k[0])
            inicio = mm.group(1).replace('class="peca"', 'class="peca cheia"', 1)
            return re.sub(r'\sfill-rule="evenodd"', "", inicio) + f'd="{d}"'

        bloco = re.sub(r'(<path\b[^>]*?\sclass="peca"[^>]*?)d="([^"]*)"', cheia, x[ini:fim])
        bloco = re.sub(r"filter:\s*url\([^)]*\);?\s*", "", bloco, count=1)
        x = x[:ini] + bloco + x[fim:]
    return x.replace('class="peca sem-tinta" fill="none" stroke="none" ', 'class="peca cheia" ', 1)


def ps_entre_os_analogicos(x, pecas):
    """A bola do PS no ponto do meio dos dois analógicos, nos dois eixos."""
    (lx, ly), (rx, ry) = _centro(pecas["stick_l"]), _centro(pecas["stick_r"])
    m = _cadeia(x, 'id="mp-ps"')
    bola = re.search(r'(<circle class="peca cheia"[^>]*?)cx="([\d.]+)" cy="([\d.]+)"', x)
    if not bola or 'id="mp-ps"' not in x[x.rindex("<g ", 0, bola.start()):bola.start()]:
        raise SystemExit("ERRO: a bola do PS sumiu do desenho")
    cx, cy = _desfaz(m, (lx + rx) / 2, (ly + ry) / 2)
    return x[:bola.start()] + f'{bola.group(1)}cx="{cx:.4f}" cy="{cy:.4f}"' + x[bola.end():], \
        _aplica(m, cx, cy)


def glifo_no_centro(pid, nome, cx, cy, lado):
    """O glifo da linha (o mesmo arquivo), com o centro da tinta no centro da tecla."""
    tx, ty = TINTA.get(nome, (16, 16))
    corpo = re.sub(r"^<svg\b[^>]*>|</svg>$", "", glifo(nome)).strip()
    if not corpo:
        raise SystemExit(f"ERRO: o glifo {nome!r} sumiu de assets/glyphs")
    return (f'<g id="mp-glifo-{pid}" class="sobre s-{pid}" style="--lado:{lado}" '
            f'transform="translate({cx - tx * lado / 32:.4f} {cy - ty * lado / 32:.4f}) '
            f'scale({lado / 32:.6f})">{corpo}</g>')


def sem_letra_solta(x):
    """O grupo dos glifos sem a letra que não mora em glifo nenhum (o «R» solto do desenho, que
    saía escuro por baixo do glifo do analógico direito)."""
    ini = x.index('<g id="mp-grupo-glifos"')
    fim = bloco_fim(x, ini)
    prof, soltas = 0, []
    for m in re.finditer(r"<g\b|</g>|\s*<text\b[^>]*>[^<]*</text>", x[ini:fim]):
        if m.group(0) == "<g":
            prof += 1
        elif m.group(0) == "</g>":
            prof -= 1
        elif prof == 1:
            soltas.append((ini + m.start(), ini + m.end()))
    for a, b in reversed(soltas):
        x = x[:a] + x[b:]
    return x


def glifos_do_mapa(x, pecas, centro_do_ps):
    """Troca os glifos do direcional e do PS pelos da lista, centrados; tira o que sobra fora da tecla."""
    x = sem_letra_solta(x)
    novos = []
    for pid, (ox, oy, lado) in GLIFO_NO_CENTRO.items():
        x = _sem_o_grupo(x, f"mp-glifo-{pid}")
        cx, cy = centro_do_ps if pid == "ps" else _centro(pecas[pid])
        p = pecas[pid]
        cx += ox * PUXA_PARA_FORA * (float(p["x2"]) - float(p["x1"]))
        cy += oy * PUXA_PARA_FORA * (float(p["y2"]) - float(p["y1"]))
        novos.append(glifo_no_centro(pid, p["glifo"], cx, cy, lado))
    for pid in GLIFO_FORA_DO_MAPA:
        x = _sem_o_grupo(x, f"mp-glifo-{pid}")
    return x.replace("</svg>", "".join(novos) + "\n</svg>", 1)


def _luz(hexa):
    r, g, b = (int(hexa.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _zonas():
    return dict(re.findall(r'<g id="([a-z0-9_-]+)" class="z-([a-z_]+)"', SVG.read_text()))


def css_da_zona(pecas):
    """Cada peça da lista na cor da própria zona, e no plástico neutro quando o modelo não se sabe:
    a cor que o desenho traz escrita na peça (o carmim do Share e dos analógicos) não vaza."""
    zona_de = _zonas()
    return "\n".join(
        f"  .mc svg.ds #mp-{p} :is(path,rect,circle,ellipse,polygon):not([fill=\"none\"])"
        f"{{fill:var(--z-{zona_de[p]}, var(--sem-plastico)) !important}}"
        for p in pecas if p in zona_de)


def _contraste(a, b):
    x, y = sorted((_luz(a), _luz(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def _cor_do_tema(nome):
    return re.search(rf"--{nome}:(#[0-9a-fA-F]{{6}})", CSS_BASE).group(1)


PISO_DO_GLIFO = 3.0
MIOLO_SOB_O_GLIFO = {"stick_l": "analogicos", "stick_r": "analogicos"}


def cor_que_se_le(cor, fundos, piso=PISO_DO_GLIFO):
    """`cor` quando já dá `piso` de contraste contra todo fundo; abaixo disso, a mesma matiz
    clareada ou escurecida, no menor passo que alcança o piso (D-0312-O-GLIFO-DO-MAPA-TEM-PISO-DE-
    CONTRASTE)."""
    def chega(c):
        return min(_contraste(c, f) for f in fundos) >= piso

    if chega(cor):
        return cor
    h, l, sat = colorsys.rgb_to_hls(*(int(cor.lstrip("#")[k:k + 2], 16) / 255 for k in (0, 2, 4)))
    for passo in range(1, 256):
        for claridade in (l + passo / 255, l - passo / 255):
            if 0 <= claridade <= 1:
                tom = "#%02x%02x%02x" % tuple(
                    round(v * 255) for v in colorsys.hls_to_rgb(h, claridade, sat))
                if chega(tom):
                    return tom
    return max(("#ffffff", "#000000"), key=lambda c: min(_contraste(c, f) for f in fundos))


def css_do_contraste():
    """A cor de cada glifo do desenho em contorno, em cada modelo: a real do símbolo quando se lê
    contra o que fica por baixo (o painel, ou o miolo do analógico, na pior faixa da hachura),
    e a de :func:`cor_que_se_le` quando não. Só escreve regra para o glifo que muda; o símbolo de
    cor não medida fica com a cor que herda."""
    svg = SVG.read_text()
    hachuras = {h: re.findall(r'fill="(#[0-9a-fA-F]{6})"', corpo) for h, corpo in
                re.findall(r'<pattern id="([^"]+)"[^>]*>(.*?)</pattern>', svg, flags=re.S)}
    painel, branco, neutro = (_cor_do_tema(n) for n in ("app-bg", "branco", "sem-plastico"))
    do_simbolo = set(re.findall(r'<g id="glifo-([a-z0-9_]+)" class="z-simbolos"', svg))
    glifos = sorted(set(re.findall(r'id="glifo-([a-z0-9_]+)"', svg)))
    regras = []
    for cw, corpo in re.findall(r'svg\[data-colorway="([^"]+)"\]\{([^}]*)\}', svg):
        cores = dict(re.findall(r"--z-([a-z_-]+):([^;]+)", corpo))

        def faixas(zona, cores=cores):
            v = cores.get(zona, neutro).strip()
            h = re.fullmatch(r"url\(#([^)]+)\)", v)
            if h:
                return hachuras.get(h.group(1)) or [neutro]
            return [v] if re.fullmatch(r"#[0-9a-fA-F]{6}", v) else [neutro]

        do_modelo = cores.get("simbolos", "").strip()
        for pid in glifos:
            real = do_modelo if pid in do_simbolo else branco
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", real):
                continue
            fundos = faixas(MIOLO_SOB_O_GLIFO[pid]) if pid in MIOLO_SOB_O_GLIFO else [painel]
            lida = cor_que_se_le(real, fundos)
            if lida.lower() != real.lower():
                regras.append(f'  .mc svg.ds[data-colorway="{cw}"] #mp-glifo-{pid}'
                              f"{{color:{lida} !important}}")
    return "\n".join(regras)


COLORWAY_DO_DESENHO = "cosmic-red"


def controle(pecas):
    """O desenho do controle na pintura dos cartões da Gestão, com os alvos do ponteiro por cima."""
    import monta

    x = monta.svg("mp", COLORWAY_DO_DESENHO, classes="ds ds-svg", todos_os_modelos=True)
    x = x.replace('id="mp-lightbar"',
                  'id="mp-lightbar" data-campo="luz-cor" data-hef-alvo="cor"', 1)
    x = x.replace("</svg>", ondas_da_haptica() + "\n</svg>", 1)
    return _com_os_alvos(x, pecas)


def controle_cheio(pecas):
    """O desenho de teclas cheias, de antes de 02/12/2026: o do `controle_vivo.molde_svg`."""
    x = sobe_a_letra(SVG.read_text())
    x = re.sub(r'\s*<g id="grupo-chassi">\s*<title>[^<]*</title>\s*</g>', "", x)
    for i in sorted(set(re.findall(r'id="([^"]+)"', x)), key=len, reverse=True):
        x = (x.replace(f'id="{i}"', f'id="mp-{i}"')
              .replace(f"url(#{i})", f"url(#mp-{i})").replace(f"#{i} ", f"#mp-{i} ")
              .replace(f"url(&quot;#{i}&quot;)", f"url(&quot;#mp-{i}&quot;)")
              .replace(f'url("#{i}")', f'url("#mp-{i}")')
              .replace(f"url('#{i}')", f"url('#mp-{i}')"))
    x = x.replace("<svg ", '<svg class="ds" ', 1)
    x = x.replace('id="mp-lightbar"',
                  'id="mp-lightbar" data-campo="luz-cor" data-hef-alvo="cor"', 1)
    if "data-colorway=" not in x[: x.index(">")]:
        x = x.replace("<svg ", '<svg data-colorway="cosmic-red" ', 1)

    for pid in re.findall(r'\bid="mp-glifo-([^"]+)"', x):
        alvo = f'id="mp-glifo-{pid}"'
        i = x.index(alvo)
        fim = x.index(">", i)
        tag = x[i:fim]
        ja = re.search(r'\sclass="([^"]*)"', tag)
        if ja:
            x = x[:i] + tag.replace(ja.group(0), f' class="{ja.group(1)} sobre s-{pid}"', 1) + x[fim:]
        else:
            x = x.replace(alvo, f'{alvo} class="sobre s-{pid}"', 1)
    def _sem_cor(mm):
        dentro = re.sub(r"(^|;)\s*(fill|stroke)\s*:[^;]*", r"\1", mm.group(1))
        dentro = re.sub(r";\s*;", ";", dentro).strip(" ;")
        return f' style="{dentro}"' if dentro else ""

    sobre = re.compile(r'<g\b[^>]*\bclass="[^"]*\bsobre s-([^"]+?)"')
    depois = 0
    while (mm := sobre.search(x, depois)) is not None:
        i0 = mm.start()
        prof, j0 = 0, i0
        while True:
            n = re.search(r"<g\b|</g>", x[j0:])
            if not n:
                break
            j0 += n.end()
            prof += 1 if n.group(0) == "<g" else -1
            if prof == 0:
                break
        bloco = re.sub(r'\sstyle="([^"]*)"', _sem_cor, x[i0:j0])
        x = x[:i0] + bloco + x[j0:]
        depois = i0 + len(bloco)

    por_id = {p["id"]: p for p in pecas}
    x, centro_do_ps = ps_entre_os_analogicos(teclas_cheias(x), por_id)
    x = glifos_do_mapa(x, por_id, centro_do_ps)
    x = x.replace("</svg>", ondas_da_haptica() + "\n</svg>", 1)
    return _com_os_alvos(x, pecas)


def _com_os_alvos(x, pecas):
    alvos = []
    for p in pecas:
        pid = p["id"]
        if pid in SEM_ALVO or pid in SEM_BOTAO or p["x1"] == "-":
            continue
        corpo = forma_cheia(x, pid)
        if not corpo:
            continue
        x1, y1, x2, y2 = (float(p[k]) for k in ("x1", "y1", "x2", "y2"))
        alvos.append(((x2 - x1) * (y2 - y1), (x1, y1, x2, y2),
                      f'  <g class="alvo a-{pid}">{corpo}</g>'))

    def dentro(a, b):
        return (a[1][0] >= b[1][0] and a[1][1] >= b[1][1]
                and a[1][2] <= b[1][2] and a[1][3] <= b[1][3])

    ordem, saida = sorted(alvos, key=lambda t: -t[0]), []
    for a in ordem:
        pos = len(saida)
        for k, b in enumerate(saida):
            if dentro(b, a):
                pos = k
                break
        saida.insert(pos, a)

    return x.replace("</svg>", "\n".join(t[2] for t in saida) + "\n</svg>", 1)


CSS_BASE = """
  :root{
    --app-bg:#21222c; --panel:#282a36; --elevated:#2b2d3a;
    --fundo-da-pagina:#11121a;
    --border-sutil:#343746; --border-forte:#44475a;
    --branco:#ffffff; --fg:#f8f8f2; --texto-suave:#c8ccda; --texto-mudo:@TEXTO_MUDO@; --comment:@COMMENT@;
    --cyan:#8be9fd; --green:#50fa7b; --orange:#ffb86c;
    --pink:#ff79c6; --purple:#bd93f9; --red:#ff5555; --yellow:#f1fa8c;
    --luz-apagada:#3f4350; --led-apagado:#4a4f5c; --led-aceso:#e8ecf5;
    --sem-plastico:#3a3f4b;
    --f:ui-sans-serif,system-ui,"Cantarell","Segoe UI",Roboto,sans-serif;
    --m:ui-monospace,"JetBrains Mono","Fira Mono","DejaVu Sans Mono",monospace;
  }
  *{box-sizing:border-box;margin:0;padding:0}
  body{background:var(--fundo-da-pagina);color:var(--fg);font-family:var(--f);
       display:flex;flex-direction:column;align-items:center;gap:16px}
  .cx{background:var(--app-bg);border-radius:11px;border:1px solid var(--border-sutil);
      overflow:hidden;display:flex;flex-direction:column}
  .ds{width:100%;height:auto}
  .alvo,.alvo *{fill:transparent;stroke:transparent;stroke-width:1.8;
                stroke-linejoin:round;stroke-linecap:round;pointer-events:all;cursor:pointer}
"""
CSS_DA_PINTURA_CHEIA = """
  .ds .peca,.ds .corpo{stroke:none}
  .ds g[id^="mp-"]:not([id^="mp-glifo"]):not(.sobre):not(.alvo)
    > :is(rect,path,circle,ellipse,polygon){fill:var(--z-casca-solida, var(--sem-plastico))}
  .ds #mp-lightbar{color:var(--luz-apagada)}
  .ds #mp-lightbar *{fill:var(--luz, currentColor)}
  .ds #mp-led-jogador rect{fill:var(--led-apagado)}
  .ds #mp-led-jogador rect.led-on{fill:var(--led-aceso)}
  .ds .sem-tinta{fill:none !important;stroke:none !important}
  .ds #mp-corpo .peca,.ds #mp-corpo .corpo{stroke:var(--z-casca-solida, var(--sem-plastico));stroke-width:.42;
                      stroke-linejoin:round;stroke-linecap:round}
  .ds .oculta{opacity:0 !important}
  .ds .peca.cheia{stroke:var(--app-bg);stroke-width:.4;paint-order:stroke}
  .sobre{color:var(--branco);opacity:1;pointer-events:none;--pena:.35}
  .sobre *:not([fill="none"]):not(title){fill:currentColor !important}
  .sobre [stroke]:not([stroke="none"]){stroke:currentColor !important}
  .sobre text,.sobre tspan{fill:currentColor !important}
  .sobre svg{overflow:visible}
  .sobre [stroke-width]{stroke-width:calc(var(--pena) * 32 / var(--lado))}
"""

CSS_BASE = CSS_BASE.replace("@TEXTO_MUDO@", tokens_do_topo.token_do_topo("texto-mudo")).replace(
    "@COMMENT@", tokens_do_topo.token_do_topo("comment"))

CSS_TELA = """
  .mc{--tipo:var(--purple)}
  .mc[data-tipo="pac"]{--tipo:var(--cyan)}
  .mc[data-tipo="troca"]{--tipo:var(--orange)}
  .mc-topo{display:flex;align-items:center;gap:16px;padding:12px 20px;border-bottom:1px solid var(--border-sutil);flex:none}
  .mc-topo h1{font-size:17px;font-weight:700;color:var(--pink)}
  .voltar2{display:inline-flex;align-items:center;height:30px;padding:0 12px;border-radius:7px;text-decoration:none;
    border:1px solid var(--border-forte);background:var(--panel);color:var(--texto-suave);font-size:12px}
  .voltar2:hover{border-color:var(--purple);color:var(--fg)}
  .mc-vale{display:flex;align-items:center;gap:16px;margin-left:auto;min-width:0}
  .mc-chips{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:8px}
  .chip{height:30px;padding:0 12px;border-radius:7px;border:2px solid var(--plastico,var(--border-forte));
    background:var(--app-bg);color:var(--texto-suave);font:12px var(--f);cursor:pointer;white-space:nowrap;text-align:center;
    overflow:hidden;text-overflow:ellipsis}
  .chip.on{background:rgba(189,147,249,.16);color:var(--fg);font-weight:600}
  .chip .pt{color:var(--fg);margin:0 2px}
  @media (max-width:1000px){.mc-chips{flex:1 1 auto;gap:5px;grid-auto-columns:auto}.chip{padding:0 7px}
    .mc-topo h1{flex:none;width:6em}.mc-topo{flex-wrap:wrap;row-gap:10px}.mc-vale{flex:1 1 auto}}
  .mc-perfil{display:flex;gap:20px;align-items:center;justify-content:space-between;
    padding:12px 20px;border-bottom:1px solid var(--border-sutil);flex:none}
  .mc-destino{height:26px;display:inline-flex;align-items:center;padding:0 12px;border-radius:13px;
    font-size:12.5px;font-weight:600;color:var(--fg);border:1px solid var(--tipo);min-width:0;
    white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .mc-modelo select{width:230px}
  .mc-perfil .cel{display:flex;align-items:center;gap:12px;min-width:0}
  .mc-rot{font-size:12px;color:var(--texto-suave);white-space:nowrap}
  .mc-rot[data-dica]{cursor:help}
  .campo2{height:32px;border-radius:7px;border:1px solid var(--border-forte);background:var(--app-bg);color:var(--fg);
    font:12.5px var(--f);padding:0 10px}
  #perfil,.nome2{width:auto;flex:1 1 0;min-width:0}
  .mc-perfil[data-fixo="sim"] .nome2{color:var(--fg)}
  .etiqueta{height:24px;display:inline-flex;align-items:center;padding:0 10px;border-radius:12px;font-size:11.5px;
    font-weight:600;color:var(--app-bg);background:var(--tipo)}
  .usar-em{display:flex;gap:6px;align-items:center;margin-left:auto;min-width:0}
  .usar-em .jogo{height:26px;display:block;line-height:24px;padding:0 10px;border-radius:13px;font-size:11.5px;
    border:1px solid var(--tipo);color:var(--fg);background:transparent;font-family:var(--f);
    min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .usar-em .mais{flex:none;border-style:dashed;color:var(--fg);border-color:var(--border-forte);cursor:pointer}
  .cx > .corpo{flex:1;min-height:0;overflow-y:auto;display:flex;flex-direction:column}
  .mapa.mc-mapa{flex:1 0 auto;display:grid;grid-template-columns:306px minmax(0,1fr) 306px;gap:20px;
    padding:14px 20px;align-items:stretch;align-content:center}
  @media (max-width:1000px){.mc-perfil,.mapa.mc-mapa{grid-template-columns:284px minmax(0,1fr) 284px;gap:12px}
    .mc-perfil{grid-template-columns:284px minmax(0,1fr) fit-content(284px)}}
  .mc-lado{display:flex;flex-direction:column;gap:7px;justify-content:space-between}
  .b2{display:grid;grid-template-columns:24px 74px minmax(0,1fr);align-items:center;gap:8px;height:37px;padding:0 10px;
    border-radius:8px;border:1px solid var(--border-sutil);background:var(--panel);color:var(--fg);font:12px var(--f);
    cursor:pointer;text-align:left}
  .b2:hover{border-color:var(--comment)}
  .b2-gl{display:flex;align-items:center;justify-content:center;color:var(--texto-suave)}
  .b2-gl svg{width:18px;height:18px}
  .b2-nm{font-size:11.5px;color:var(--texto-suave);white-space:nowrap}
  .b2-val{height:25px;line-height:25px;padding:0 9px;border-radius:6px;background:var(--app-bg);
    color:var(--fg);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:11.5px}
  .b2[data-estado~="muda"]{border-left:1px solid var(--tipo);box-shadow:inset 2px 0 0 var(--tipo)}
  .b2[data-estado~="muda"] .b2-val{color:var(--fg);box-shadow:inset 0 0 0 1px var(--tipo)}
  .b2[data-estado~="pisca"]{border-color:var(--pink)}
  .b2[data-estado~="on"]{border-color:var(--pink);background:rgba(255,121,198,.10)}
  .b2[data-estado~="on"] .b2-gl,.b2[data-estado~="pisca"] .b2-gl{color:var(--pink)}
  .mc-centro{position:relative;display:flex;flex-direction:column;gap:12px;min-width:0;justify-content:flex-start}
  .mc-desenho{display:flex;justify-content:center;min-height:0}
  .mc-desenho .ds{width:100%;height:auto;max-height:380px}
  .mc-baixo{display:grid;grid-template-columns:1fr 1fr;gap:7px 12px}
  .mc-baixo .b2{display:flex;flex-wrap:wrap;align-items:center;align-content:center;height:auto;min-height:37px;
    padding:5px 10px;gap:4px 8px}
  .mc-baixo .b2-gl{flex:none;width:24px}.mc-baixo .b2-nm{flex:none;width:58px}
  .mc-baixo .b2-val{flex:1 1 auto;min-width:0}
  .mc-baixo .b2:last-child{grid-column:1 / -1;justify-self:center;width:calc(50% - 6px)}
  @media (max-width:1000px){.b2,.mc-baixo .b2{grid-template-columns:24px 60px minmax(0,1fr);gap:6px;padding:0 8px}
    .mc-baixo{grid-template-columns:minmax(0,1fr)}
    .mc-baixo .b2:last-child{grid-column:auto;justify-self:stretch;width:auto}
    .mc-baixo .b2{padding:5px 8px;gap:4px 6px}.mc-baixo .b2-nm{width:60px}}
  .sel2{position:absolute;left:0;right:0;top:50%;transform:translateY(-50%);z-index:5;background:var(--panel);
    border:1px solid var(--pink);border-radius:11px;box-shadow:0 18px 50px rgba(0,0,0,.55);
    display:flex;flex-direction:column;padding:14px 16px;gap:12px}
  .sel2[hidden]{display:none}
  .sel2-topo{display:flex;align-items:center;gap:14px}
  .sel2-tit{font-size:13.5px;font-weight:600;color:var(--fg)}
  .sel2-b{color:var(--pink)}
  .seg2{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:6px;margin-left:auto}
  .seg2 button{height:30px;padding:0 14px;border-radius:7px;border:1px solid var(--border-forte);background:var(--app-bg);
    color:var(--texto-suave);font:12px var(--f);cursor:pointer}
  .seg2 button[hidden]{display:none}
  .seg2 button.on{border-color:var(--purple);background:rgba(189,147,249,.16);color:var(--fg);font-weight:600}
  .sel2-x{width:30px;height:30px;border-radius:7px;border:1px solid var(--border-forte);background:transparent;
    color:var(--fg);font-size:15px;cursor:pointer}
  .sel2-grade{flex:none;display:grid;grid-template-columns:repeat(3,1fr);grid-auto-rows:42px;gap:9px;align-content:start}
  .sel2-grade[hidden]{display:none}
  .op3{display:flex;align-items:center;gap:9px;padding:0 12px;border-radius:8px;border:1px solid var(--border-sutil);
    background:var(--app-bg);color:var(--fg);font:12px var(--f);cursor:pointer;text-align:left;min-width:0}
  .op3:hover{border-color:var(--purple)}
  .op3 svg{width:18px;height:18px;flex:none;color:var(--texto-suave)}
  .op3.on{border-color:var(--tipo);box-shadow:inset 0 0 0 1px var(--tipo);background:rgba(255,184,108,.08)}
  .op3.gravar{grid-column:1 / -1;justify-content:center;border-color:var(--red);color:var(--red);font-weight:600}
  .op3.gravar .ponto{width:9px;height:9px;border-radius:50%;background:var(--red)}
  .op3.gravar.ouvindo{background:rgba(255,85,85,.12)}
  .op3.gravar.recusou{border-color:var(--orange);color:var(--orange);background:rgba(255,184,108,.10)}
  .op3.gravar.recusou .ponto{background:transparent;box-shadow:inset 0 0 0 2px var(--orange)}
  .op3.gravar[data-gravando="sim"]{background:rgba(255,85,85,.12)}
  .seq-grade{grid-template-columns:repeat(2,1fr)}
  .seq-passos{grid-column:1 / -1;display:flex;flex-wrap:wrap;align-items:center;gap:6px;min-height:42px;padding:6px 10px;border-radius:8px;
    border:1px dashed var(--border-forte);background:var(--app-bg)}
  .seq-p{padding:4px 10px;border-radius:6px;border:1px solid var(--purple);color:var(--fg);font-size:12px}
  .seq-t{font-size:11px;color:var(--texto-mudo);font-family:'JetBrains Mono',monospace}
  .seq-campo{display:flex;align-items:center;gap:10px;font-size:12px;color:var(--texto-suave)}
  .seq-campo select{flex:1;min-width:0;height:34px;border-radius:7px;border:1px solid var(--border-forte);background:var(--app-bg);color:var(--fg);font:12px var(--f)}
  .seq-tocar{grid-column:1 / -1;justify-content:center}
  .sel2-rod{display:flex;justify-content:flex-end}
  .sel2-rod .op3{height:32px}
  .mc-cursor{display:flex;align-items:center;gap:12px;padding:10px 20px;border-top:1px solid var(--border-sutil);flex:none}
  .mc-cursor .campo2{height:30px}
  .mc-cursor .par2{display:flex;align-items:center;gap:12px}
  .mc:not([data-tipo="pac"]) .mc-cursor{display:none}
  .mc-rod{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;padding:12px 20px;border-top:1px solid var(--border-sutil);flex:none}
  .btn2{height:36px;display:flex;align-items:center;justify-content:center;border-radius:7px;border:1px solid var(--border-forte);
    background:transparent;color:var(--texto-suave);font:12.5px var(--f);cursor:pointer;text-decoration:none}
  .btn2.amarelo{border-color:#f1fa8c;color:#f1fa8c}
  .btn2.roxo{border-color:var(--purple);color:var(--purple)}
"""

_PINTA = (":is(.peca, rect, circle, path, ellipse):not(.sem-tinta)"
          "{fill:var(--%s) !important;stroke:var(--%s) !important}")


def pecas_sem_tinta(desenho):
    return set(re.findall(r'<g id="mp-([a-z0-9_]+)"[^>]*>\s*(?:<title>[^<]*</title>\s*)?'
                          r'<[a-z]+ class="peca sem-tinta"', desenho))


def css_das_pecas(pecas, sem_tinta=()):
    """A peça acende em rosa só enquanto é usada (apertada, escolhida, em foco ou sob o ponteiro);
    a peça sem tinta acende o glifo, o glifo sobre o miolo aceso escurece, e o alvo do clique
    nunca se pinta."""
    regras = []
    for i in pecas:
        quando = [f".mc .mapa:has(.item-{i}{g})" for g in
                  ('[data-estado~="on"]', '[data-estado~="pisca"]', ":hover", ":focus")]
        quando.append(f".mc .mapa:has(.a-{i}:hover)")
        for q in quando:
            if i in sem_tinta:
                regras.append(f"{q} #mp-glifo-{i}{{color:var(--pink) !important}}")
                continue
            regras.append(f"{q} #mp-{i} {_PINTA % ('pink', 'pink')}")
            if i in MIOLO_SOB_O_GLIFO:
                regras.append(f"{q} #mp-glifo-{i}{{color:var(--app-bg) !important}}")
        regras.append(f".mc .mapa:has(.a-{i}:hover) .item-{i}"
                      "{border-color:var(--pink);background:rgba(255,121,198,.12);color:var(--fg)}")
    return "\n".join("  " + r for r in regras)


JS = r"""
(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const mc = $('.mc'), pop = $('.sel2'), ds = $('svg.ds'), modelo = $('#modelo');
  const captura = $('#mapa-captura'), gravar = $('.op3.gravar:not(.seq-grava)', pop), grava_seq = $('.seq-grava', pop);
  const PADRAO = {"1": [3], "2": [2, 4], "3": [1, 3, 5], "4": [1, 2, 4, 5]};
  const ROTULO = gravar.querySelector('span:last-child').textContent;
  let linha = null, ouvindo = false, soModificador = null;

  const mostra = aba => {
    $$('.seg2 button', pop).forEach(x => x.classList.toggle('on', x.dataset.aba === aba));
    $$('.sel2-grade', pop).forEach(g => g.hidden = g.dataset.aba !== aba);
    escuta(false);
  };
  const abre = b => {
    if (b.dataset.fixo === 'sim') return;
    linha = b;
    $('.sel2-b', pop).textContent = $('.b2-nm', b).textContent;
    const lido = (($('.b2-atual', b) || {}).textContent || '').trim();
    const atual = lido === '—' ? '' : lido;
    $$('.op3', pop).forEach(o => o.classList.toggle('on', !!atual && o.dataset.v === atual));
    const troca = b.dataset.troca === 'sim';
    $('.seg2 [data-aba="controle"]', pop).hidden = !troca;
    $('.seg2 [data-aba="sequencia"]', pop).hidden = !troca;
    const em = aba => !!$(`.sel2-grade[data-aba="${aba}"] .op3[data-v="${atual}"]`, pop);
    mostra(atual.startsWith('sequencia:') && troca ? 'sequencia' : atual.startsWith('troca:') && troca ? 'controle' : em('mouse') ? 'mouse' : atual && !em('controle') ? 'teclado' : troca ? 'controle' : 'mouse');
    pop.hidden = false;
  };
  const solta = () => setTimeout(() => $('#mapa-solta').click(), 0);
  const fecha = () => { escuta(false); pop.hidden = true; solta(); };

  const MODIFICADOR = {ControlLeft: 'LEFTCTRL', ControlRight: 'RIGHTCTRL', ShiftLeft: 'LEFTSHIFT', ShiftRight: 'RIGHTSHIFT',
    AltLeft: 'LEFTALT', AltRight: 'RIGHTALT', MetaLeft: 'LEFTMETA', MetaRight: 'RIGHTMETA'};
  const CODIGOS = __CODIGOS__;
  const FRASE_DA_RECUSA = __FRASE__;
  const tecla = e => {
    const c = e.code;
    return CODIGOS[c] || '';
  };
  const modificadores = e => [e.ctrlKey && 'KEY_LEFTCTRL', e.altKey && 'KEY_LEFTALT', e.shiftKey && 'KEY_LEFTSHIFT',
    e.metaKey && 'KEY_LEFTMETA'].filter(Boolean);
  const escuta = on => {
    ouvindo = on; soModificador = null;
    gravar.classList.toggle('ouvindo', on);
    gravar.classList.remove('recusou'); gravar.removeAttribute('title');
    gravar.querySelector('span:last-child').textContent = on ? 'Aperte uma tecla ou um botão' : ROTULO;
  };
  let enviada = null;
  const recusa = nome => {
    gravar.classList.add('recusou');
    gravar.title = FRASE_DA_RECUSA.replace('{}', nome);
    gravar.querySelector('span:last-child').textContent = nome + ' não está no teclado virtual';
  };
  const manda = (campo, valor) => {
    delete captura.dataset.tecla; delete captura.dataset.troca;
    captura.dataset[campo] = valor;
    enviada = campo === 'tecla' ? {b: linha, nome: valor.split('+').pop().replace(/^KEY_/, '')} : null;
    escuta(false); pop.hidden = true;
    captura.click();
    solta();
  };
  document.addEventListener('keydown', e => {
    if (!ouvindo) return;
    e.preventDefault(); e.stopPropagation();
    if (e.code === 'Escape' && !modificadores(e).length) { escuta(false); return; }
    if (MODIFICADOR[e.code]) { soModificador = 'KEY_' + MODIFICADOR[e.code]; return; }
    const c = e.code;
    if (!c || c === 'Unidentified') { recusa(e.key || '?'); return; }
    soModificador = null; manda('tecla', [...modificadores(e), tecla(e) || c].join('+'));
  }, true);
  document.addEventListener('keyup', e => {
    if (!ouvindo || !soModificador || !MODIFICADOR[e.code]) return;
    e.preventDefault(); manda('tecla', soModificador);
  }, true);
  const BOTAO_DO_MOUSE = ['BTN_LEFT', 'BTN_MIDDLE', 'BTN_RIGHT'];
  document.addEventListener('mousedown', e => {
    if (!ouvindo) return;
    if (e.target.closest('.op3.gravar')) return;
    if (e.target.closest('.sel2')) { escuta(false); return; }
    if (BOTAO_DO_MOUSE[e.button]) { e.preventDefault(); e.stopPropagation(); manda('tecla', BOTAO_DO_MOUSE[e.button]); }
  }, true);
  document.addEventListener('contextmenu', e => { if (ouvindo) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
  new MutationObserver(lista => {
    for (const m of lista) {
      if (!enviada || !m.target.classList.contains('hef-recusou') || (m.oldValue || '').includes('hef-recusou')) continue;
      const u = enviada; enviada = null;
      abre(u.b); mostra('teclado'); recusa(u.nome);
    }
  }).observe(captura, {attributes: true, attributeFilter: ['class'], attributeOldValue: true});
  const olho = new MutationObserver(lista => {
    if (!ouvindo) return;
    for (const m of lista) {
      const antes = (m.oldValue || '').split(' '), agora = (m.target.dataset.estado || '').split(' ');
      if (agora.includes('pisca') && !antes.includes('pisca') && m.target.dataset.destino)
        { manda('troca', m.target.dataset.destino); return; }
    }
  });
  $$('.b2[data-destino]').forEach(b => olho.observe(b, {attributes: true, attributeFilter: ['data-estado'], attributeOldValue: true}));

  $$('.b2').forEach(b => b.addEventListener('click', () => abre(b)));
  $$('.alvo').forEach(a => a.addEventListener('click', () => {
    const peca = [...a.classList].find(c => c.startsWith('a-'));
    const b = peca && $(`.b2.item-${peca.slice(2)}`);
    if (b) b.click();
  }));
  $('.seg2', pop).addEventListener('click', e => { const t = e.target.closest('button'); if (t) mostra(t.dataset.aba); });
  $('.sel2-x', pop).addEventListener('click', fecha);
  gravar.addEventListener('click', () => escuta(!ouvindo));
  const ROTULO_SEQ = grava_seq.querySelector('span:last-child').textContent;
  grava_seq.addEventListener('click', () => {
    const on = grava_seq.dataset.gravando !== 'sim';
    grava_seq.dataset.gravando = on ? 'sim' : '';
    grava_seq.querySelector('span:last-child').textContent = on ? 'Parar de gravar' : ROTULO_SEQ;
  });
  pop.addEventListener('click', e => {
    const o = e.target.closest('.op3');
    if (o && o !== gravar && !o.closest('.seq-grade')) fecha();
  });

  const acende = c => {
    if (!c) return;
    ds.dataset.colorway = c.dataset.colorway || '';
    if (c.dataset.colorway) modelo.value = c.dataset.colorway;
    for (let i = 1; i <= 5; i++) {
      const led = document.getElementById('mp-led-jogador-' + i);
      if (led) led.classList.toggle('led-on', (PADRAO[c.dataset.jogador] || []).includes(i));
    }
    if (c.dataset.luz) document.getElementById('mp-lightbar').style.setProperty('--luz', c.dataset.luz);
  };
  const chips = $('.mc-chips');
  new MutationObserver(() => acende($('.chip.on', chips))).observe(chips, {childList: true, subtree: true, attributes: true});
  acende($('.chip.on', chips));
  modelo.addEventListener('change', () => { ds.dataset.colorway = modelo.value; });
  const MARCADOR = {'#point-and-click': 'ancora-pac', '#trocar': 'ancora-trocar'};
  const porta = $('#perfil');
  let seguida = null;
  const seguirAncora = () => {
    if (seguida === location.hash) return;
    const campo = MARCADOR[location.hash];
    const marca = campo && $('[data-campo="' + campo + '"]');
    const chave = marca ? marca.dataset.chave : '';
    if (campo && !chave) return;
    seguida = location.hash;
    if (!chave || porta.value === chave) return;
    porta.value = chave;
    porta.dispatchEvent(new Event('change', {bubbles: true}));
  };
  const TITULO = {'#trocar': 'Trocar os botões', '#point-and-click': 'Point and click'};
  const titula = () => {
    const t = TITULO[location.hash] || 'Mapa do controle';
    $('#mc-titulo').textContent = t;
    mc.setAttribute('aria-label', t);
    document.title = 'Hefesto — ' + t;
  };
  titula();
  addEventListener('hashchange', titula);
  addEventListener('hashchange', () => { seguida = null; seguirAncora(); });
  new MutationObserver(seguirAncora).observe($('.mc-perfil'), {subtree: true, attributes: true, attributeFilter: ['data-chave']});
  seguirAncora();
})();
"""


def _chips_de_exemplo():
    """Os quatro controles do desenho, um por cor do plástico (o produto troca por `blocos`)."""
    import monta
    luzes = ("#0000ff", "#ff0000", "#00ff00", "#ff0080")
    return "".join(
        f'<button class="chip plastico on" '
        f'style="--plastico:{monta.cor_da_zona(c["cor"])}" data-colorway="{c["cor"]}" '
        f'data-jogador="{c["jogador"]}" data-luz="{luz}">{c["nome"]} <span class="pt">•</span> {c["via"]}</button>'
        for c, luz in zip(monta.MESA, luzes, strict=True))


def _linha_da_tela(x, pecas, valores, escolhida):
    """Uma linha da lista: o glifo, o nome e o valor. O piloto escreve `data-estado` e o valor."""
    from pacotes import a13_mapa_do_controle as a13

    g = glifo(pecas[x.peca]["glifo"], tam=18) if pecas[x.peca]["glifo"] != "-" else ""
    par = valores.get(x.b)
    palavras = (["muda"] if par else []) + (["on"] if x.b == escolhida else [])
    fisico = x.b in a13.PODE_TROCAR
    fixo = ' data-fixo="sim"' if x.fixo else ""
    destino = f' data-destino="{x.motor}"' if fisico else ""
    dica = {"ps": "Os gestos do PS ficam na aba Navegação",
            "tp_toque": "O toque no touchpad move o cursor; não se troca aqui"}.get(x.b)
    dica = f' data-dica="{dica}"' if dica else ""
    return (
        f'<button class="b2 item-{x.peca}" data-b="{x.b}" data-gesto="mapa-botao"'
        f'{fixo}{destino}{dica} data-troca="{"sim" if fisico else "não"}"'
        f' data-campo="estado-{x.b}" data-hef-alvo="atributo" data-hef-atributo="data-estado"'
        f' data-estado="{" ".join(palavras)}">'
        f'<span class="b2-gl">{g}</span><span class="b2-nm">{x.nome}</span>'
        f'<span class="b2-val" data-campo="val-{x.b}" data-hef-alvo="texto">'
        f'{a13._texto_do_valor(par, x.b)}</span>'
        f'<span class="b2-atual" hidden data-campo="atual-{x.b}" data-hef-alvo="texto">'
        f'{"" if x.fixo or not par else par[0] + ":" + par[1]}</span></button>')


def _aba_da_sequencia():
    """A aba Sequência do «vira», copiada do desenho final: gravar, os passos, o jeito e o ritmo."""
    from pacotes import a13_mapa_do_controle as a13

    exemplo = a13.passos_em_html([("cross", 80), ("circle", 120), ("r1", 60), ("dpad_up", 0)])
    ao_apertar = "".join(
        f'<option value="{v}"{" selected" if v == "uma_vez" else ""}>{r}</option>'
        for v, r in a13.JEITOS_DA_SEQUENCIA)
    ritmo = "".join(
        f'<option value="{v}"{" selected" if v == "gravado" else ""}>{r}</option>'
        for v, r in a13.RITMOS_DA_SEQUENCIA)
    return (
        '<div class="sel2-grade seq-grade" data-aba="sequencia" hidden>\n'
        '          <button class="op3 gravar seq-grava" data-gesto="mapa-sequencia-gravar" data-gravando=""'
        ' data-campo="seq-gravando" data-hef-alvo="atributo" data-hef-atributo="data-gravando">'
        '<span class="ponto"></span><span data-campo="seq-rotulo" data-hef-alvo="texto">'
        'Gravar a sequência</span></button>\n'
        '          <div class="seq-passos" aria-label="A sequência gravada" data-campo="seq-passos"'
        f' data-hef-alvo="html">{exemplo}</div>\n'
        '          <label class="seq-campo">Ao apertar<select data-gesto="mapa-sequencia-jeito"'
        f' data-campo="seq-jeito" data-hef-alvo="valor">{ao_apertar}</select></label>\n'
        '          <label class="seq-campo">Ritmo<select data-gesto="mapa-sequencia-ritmo"'
        f' data-campo="seq-ritmo" data-hef-alvo="valor">{ritmo}</select></label>\n'
        '          <button class="op3 txt seq-tocar" data-gesto="mapa-sequencia-tocar">'
        '<span>Tocar para ouvir</span></button>\n'
        '        </div>')


def _grade_do_seletor(pecas):
    from pacotes import a13_mapa_do_controle as a13

    controle_ = "".join(
        f'<button class="op3" data-v="troca:{d}" data-gesto="mapa-escolher">'
        f'{glifo(pecas[peca]["glifo"], tam=18)}<span>{rotulo}</span></button>'
        for d, rotulo, peca in a13.OPCOES_DE_CONTROLE)
    mouse = "".join(
        f'<button class="op3 txt" data-v="acao:{t}" data-gesto="mapa-escolher"><span>{r}</span></button>'
        for t, r in a13.OPCOES_DE_MOUSE)
    teclado = "".join(
        f'<button class="op3 txt" data-v="acao:{t}" data-gesto="mapa-escolher"><span>{r}</span></button>'
        for t, r in a13.OPCOES_DE_TECLADO)
    return (
        '<div class="sel2" hidden role="dialog" aria-label="O que o botão faz">\n'
        '        <div class="sel2-topo"><span class="sel2-tit"><span class="sel2-b">Cruz</span> vira</span>\n'
        '          <div class="seg2" role="tablist"><button class="on" data-aba="controle">Controle</button>'
        '<button data-aba="mouse">Mouse</button><button data-aba="teclado">Teclado</button>'
        '<button data-aba="sequencia">Sequência</button></div>\n'
        '          <button class="sel2-x" aria-label="Fechar">×</button></div>\n'
        f'        <div class="sel2-grade" data-aba="controle">{controle_}</div>\n'
        f'        <div class="sel2-grade" data-aba="mouse" hidden>{mouse}</div>\n'
        '        <div class="sel2-grade" data-aba="teclado" hidden>'
        '<button class="op3 gravar"><span class="ponto"></span><span>Gravar tecla</span></button>'
        f'{teclado}</div>\n'
        f'        {_aba_da_sequencia()}\n'
        '        <div class="sel2-rod"><button class="op3 txt limpar" data-v="sem" data-gesto="mapa-escolher">'
        '<span>Sem mudança</span></button></div>\n'
        '      </div>')


def _opcoes_de_modelo():
    from hefesto_dualsense4unix.integrations import cor_do_plastico

    grupos = {"De fábrica": [], "Edições especiais": []}
    for codigo, cor in sorted(cor_do_plastico.ler_a_tabela().items()):
        marcado = " selected" if cor.id == COLORWAY_DO_DESENHO else ""
        grupos["Edições especiais" if codigo.startswith("Z") else "De fábrica"].append(
            f'<option value="{cor.id}"{marcado}>{cor.nome}</option>')
    return "".join(f'<optgroup label="{rotulo}">{"".join(ops)}</optgroup>'
                   for rotulo, ops in grupos.items() if ops)


def main():
    from pacotes import a13_mapa_do_controle as a13
    import monta
    from hefesto_dualsense4unix.core import acoes_de_botao as acoes

    pecas = {p["id"]: p for p in le_csv()}
    ds = controle(list(pecas.values()))
    valores = a13._por_botao({m: (a13.ACAO, t) for m, t in acoes.tabela_efetiva(None, None).items() if t})
    escolhida = None

    def coluna(lado):
        return "\n".join(_linha_da_tela(x, pecas, valores, escolhida)
                         for x in a13.BOTOES_DA_PAGINA if x.lado == lado)

    import json

    from hefesto_dualsense4unix.integrations.uinput_keyboard import SUPPORTED_KEYS

    codigos = {c: k for c, k in a13.CODIGO_DA_TECLA.items() if k in SUPPORTED_KEYS}
    js = (JS.replace("__CODIGOS__", json.dumps(codigos))
          .replace("__FRASE__", json.dumps(a13.FRASE_DA_RECUSA, ensure_ascii=False)))
    doc = f'''<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>Hefesto — o mapa do controle</title>
<style>{CSS_BASE}{monta.css_do_desenho_em_contorno(".mc .ds")}{caixa_da_janela.moldura()}{CSS_TELA}
{css_do_contraste()}
{css_das_pecas(sorted({x.peca for x in a13.BOTOES_DA_PAGINA}), pecas_sem_tinta(ds))}
</style>
</head>
<body>
<div class="cx mc" role="dialog" aria-modal="true" aria-label="Mapa do controle" data-tipo="nav"
     data-campo="mc-tipo" data-hef-alvo="atributo" data-hef-atributo="data-tipo">
  <div class="mc-topo">
    <a class="voltar2 voltar" href="06-navegacao.html" data-gesto="mapa-cancelar" onclick="if (history.length > 1) {{ history.back(); return false }}" title="Volta para onde você estava">← Voltar</a>
    <h1 id="mc-titulo">Mapa do controle</h1>
    <span class="mc-vale"><span class="mc-rot" data-dica="A troca e a sequência valem para os controles acesos. A tecla e o mouse valem para todos, pelo perfil.">Vale para</span><div class="mc-chips" data-bloco="controles-do-mapa">{_chips_de_exemplo()}</div></span>
  </div>
  <div class="corpo">
  <div class="mc-perfil">
    <span class="cel">
    <span class="mc-rot" data-dica="Onde o Guardar grava">Guarda em</span>
    <span class="mc-destino" data-campo="guarda-em" data-hef-alvo="texto">{a13.GUARDA_NO_COMPUTADOR}</span>
    <input type="hidden" id="perfil" data-gesto="mapa-perfil" data-campo="perfil" data-hef-alvo="valor" value="{a13.NAV}">
    <i hidden data-campo="ancora-pac" data-hef-alvo="atributo" data-hef-atributo="data-chave" data-chave=""></i>
    <i hidden data-campo="ancora-trocar" data-hef-alvo="atributo" data-hef-atributo="data-chave" data-chave=""></i>
    </span>
    <span class="cel mc-modelo">
    <label class="mc-rot" for="modelo">Modelo</label>
    <select id="modelo" class="campo2" data-dica="Mostra o desenho em outro modelo de controle">{_opcoes_de_modelo()}</select>
    </span>
  </div>
  <div class="mapa mc-mapa">
    <div class="mc-lado">
{coluna("esq")}
    </div>
    <div class="mc-centro">
      <div class="mc-desenho">
{ds}
      </div>
      <div class="mc-baixo">
{coluna("baixo")}
      </div>
      {_grade_do_seletor(pecas)}
    </div>
    <div class="mc-lado">
{coluna("dir")}
    </div>
  </div>
  <div class="mc-cursor">
    <span class="par2"><span class="mc-rot">Mover com</span><select class="campo2" data-gesto="mapa-mover-com" data-campo="cursor-mover" data-hef-alvo="valor"><option value="esq" selected>Analógico esquerdo</option><option value="dir">Analógico direito</option></select></span>
  </div>
  </div>
  <div class="mc-rod">
    <a class="btn2" href="06-navegacao.html" data-gesto="mapa-cancelar" onclick="if (history.length > 1) {{ history.back(); return false }}">Cancelar</a>
    <button class="btn2 amarelo" data-gesto="mapa-padrao">Voltar ao padrão</button>
    <button class="btn2 roxo" data-gesto="mapa-guardar">Guardar</button>
  </div>
  <button id="mapa-captura" hidden tabindex="-1" aria-hidden="true" data-gesto="mapa-gravar-tecla"></button>
  <button id="mapa-solta" hidden tabindex="-1" aria-hidden="true" data-gesto="mapa-botao" data-b=""></button>
</div>
<script>{js}</script>
</body>
</html>
'''
    onde.gravar(SAIDA.name, monta.com_a_base(doc))
    print(f"mapa-do-controle.html: {len(a13.BOTOES_DA_PAGINA)} botões, {len(pecas)} peças")


if __name__ == "__main__":
    main()
