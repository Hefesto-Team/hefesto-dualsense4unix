#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import base64
import io
import json
import os
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

INTERFACE = Path("src/hefesto_dualsense4unix/interface")
MODOS = ("escuro", "claro")
ESCALAS = (1, 2)
PASTA = "telas"
VOLTA = "volta"
INDICE = "indice.json"
EXTENSAO_DO_TEMA = "gerenciador-de-tema"
PASTA_DA_EXTENSAO = "hefesto-mod-tema"
ESCOLHA_CLARA = "Claro"
VARIAVEL_DO_CLARO = "HEFESTO_TEMA_CLARO"
PREFIXO_DO_TRABALHO = "hefesto-telas-"
LAR = "lar"
NAVEGADORES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
PRAZO_DA_REDE_S = 15
PRAZO_DO_RETRATO_S = 1800
ORIGEM_DO_PADRAO = {
    "aba01": "aba01.py", "aba03": "aba03.py", "aba04": "aba04.py", "aba05": "aba05.py",
    "aba06": "aba06.py", "aba07": "aba07.py", "aba08": "aba08.py", "aba09": "aba09.py",
    "aba10": "aba10.py", "calibrar": "calibrar.py", "mapa": "mapa.py",
    "pagina_do_mapa": "pagina_do_mapa.py",
    "pagina_dos_primeiros_passos": "pagina_dos_primeiros_passos.py",
}

DESCRICOES = {
    "01-jogar": "A tela de entrada: os controles ligados, o modo de cada um (DualSense, Xbox, "
                "mouse e teclado) e o som de cada jogador.",
    "03-gatilhos": "Os efeitos dos gatilhos adaptativos L2 e R2 de cada controle.",
    "04-iluminacao": "A cor e o brilho da barra de luz e as luzes do número do jogador.",
    "05-vibracao": "A força dos motores e da háptica de cada controle.",
    "06-navegacao": "O controle como mouse e teclado para andar pelo sistema.",
    "07-lancadores": "A aba Experimental: as extensões e os lançadores de jogos, com as "
                     "opções de cada um.",
    "08-conexoes": "Os controles e os adaptadores no cabo e no rádio, o pareamento e os "
                   "controles de outras marcas.",
    "09-sistema": "O estado do serviço, as correções do sistema e as atualizações.",
    "10-perfis": "Os perfis por jogo: a lista, o editor e a troca automática.",
    "calibrar-sensores": "A calibração do giroscópio e da mira de cada controle.",
    "mapa-das-portas": "O mapa das entradas: em que porta e em que rádio está cada controle.",
    "mapa-do-controle": "O mapa do controle: o que cada peça faz, desenhado sobre o controle.",
    "mapa-do-radio": "Os adaptadores de rádio e o que cada um alcança.",
    "primeiros-passos": "A primeira abertura: o guia dos primeiros passos.",
}

FIGMA_DO_PNG = ("Arraste o PNG para o Figma: vira um quadro com a imagem da tela, no tamanho "
                "da janela (o @2x é a mesma tela em dobro, para ver o detalhe).")
FIGMA_DA_INTEIRA = ("A mesma tela com a janela esticada até caber o que rola por dentro: "
                    "mostra o conteúdo que a janela do tamanho padrão esconde.")
FIGMA_DO_HTML = ("No plugin html.to.design, aba File, solte este .html (ou um .zip da pasta) "
                 "com a largura da janela do indice.json: a tela vira camadas editáveis.")
FIGMA_DO_SVG = ("Arraste o SVG para o Figma (ou abra no Boxy SVG): a tela entra inteira, em vetor, "
                "no tamanho da janela, sem filtro nem composição que o importador perde.")
FIGMA_DA_PENDENTE = ("A Jogar com os Primeiros passos por acabar, o único estado travado de "
                     "propósito; as outras fotos saem acesas.")
FIGMA_DO_INDICE = ("Não se importa: diz o nome, a aba, o que a tela faz e o tamanho da janela "
                   "de cada quadro.")
SVG = "svg"
JOGAR = "01-jogar"
PENDENTE = "primeiros-passos"
FAZ_DA_PENDENTE = ("A Jogar antes de acabar os Primeiros passos: a faixa no topo e os "
                   "quadros legíveis e travados, sem clique.")
OPACIDADE_ACESA = 0.6
FATIA_DA_JANELA = 0.15
PRAZO_DO_PDFTOCAIRO_S = 120
FIGMA_DA_VOLTA = "Ponha aqui os PNG ou PDF das telas redesenhadas, com o nome da tela."

LEIA_DA_VOLTA = """# As telas que voltam

Ponha nesta pasta as telas redesenhadas, em PNG ou PDF, com o nome da tela no começo do arquivo
(por exemplo `01-jogar-claro.png`). A volta só as lista: a tela do Hefesto muda pelo mockup escolhido,
nunca direto da imagem.
"""

ESPERA_DOIS_QUADROS = ("() => new Promise(r => requestAnimationFrame("
                       "() => requestAnimationFrame(() => r(true))))")

SOBRA_QUE_ROLA = """() => {
  let sobra = 0;
  for (const el of document.querySelectorAll('body *')) {
    const s = getComputedStyle(el);
    if (s.overflowY === 'auto' || s.overflowY === 'scroll') {
      sobra = Math.max(sobra, el.scrollHeight - el.clientHeight);
    }
  }
  return sobra > 2 ? sobra : 0;
}"""

RETRATO_DO_DOM = """(modo) => {
  const vivos = document.querySelectorAll('input,select,textarea,option');
  const copia = document.documentElement.cloneNode(true);
  const copias = copia.querySelectorAll('input,select,textarea,option');
  vivos.forEach((v, i) => {
    const c = copias[i];
    if (!c) return;
    if (v.tagName === 'OPTION') { c.toggleAttribute('selected', v.selected); return; }
    if (v.tagName === 'TEXTAREA') { c.textContent = v.value; return; }
    if (v.tagName === 'INPUT' && (v.type === 'checkbox' || v.type === 'radio')) {
      c.toggleAttribute('checked', v.checked); return;
    }
    if (v.tagName === 'INPUT') c.setAttribute('value', v.value);
  });
  copia.querySelectorAll('script,noscript').forEach(s => s.remove());
  copia.querySelectorAll('*').forEach(el => {
    for (const a of Array.from(el.attributes)) {
      if (a.name.toLowerCase().startsWith('on')) el.removeAttribute(a.name);
    }
  });
  copia.setAttribute('data-modo', modo);
  return '<!DOCTYPE html>\\n' + copia.outerHTML;
}"""

APAGADOS = """([opacidade, fatia]) => {
  const vista = window.innerWidth * window.innerHeight;
  const fora = [];
  for (const el of document.querySelectorAll('body *')) {
    const r = el.getBoundingClientRect();
    if (r.width * r.height < vista * fatia) continue;
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden') continue;
    if (el.matches('.miolo:has(> .pp-intro:not(.pronto)) > .quadro')) {
      fora.push('quadro à espera dos Primeiros passos');
      continue;
    }
    let o = 1, cinza = false;
    for (let p = el; p && p.nodeType === 1; p = p.parentElement) {
      const c = getComputedStyle(p);
      o *= parseFloat(c.opacity);
      cinza = cinza || /grayscale\\((1|100%)/.test(c.filter);
    }
    if ((o > 0.05 && o < opacidade) || (cinza && o > 0.05)) {
      fora.push((el.className && typeof el.className === 'string'
                 ? el.tagName.toLowerCase() + '.' + el.className.trim().split(/\\s+/).join('.')
                 : el.tagName.toLowerCase()) + ' a ' + o.toFixed(2) + (cinza ? ' em cinza' : ''));
    }
  }
  return fora;
}"""

PINTAR = "(carga) => window.__hef.pintar(carga)"
ALTURA_DO_DOCUMENTO = "() => document.documentElement.scrollHeight"

_FILTRO = re.compile(r'<filter id="([^"]+)"[^>]*>(.*?)</filter>', re.S)
_FONTE_DO_FILTRO = re.compile(r'<feImage xlink:href="#([^"]+)" result="source"')
_DESTINO_DO_FILTRO = re.compile(r'<feImage xlink:href="#([^"]+)" result="destination"')
_SOMA = re.compile(r'operator="arithmetic" k1="0" k2="1" k3="1" k4="0"')
_TAMANHO_DO_SVG = re.compile(r'<svg([^>]*?) width="[^"]*" height="[^"]*"')
_MASCARA = re.compile(r'<mask id="([^"]+)".*?</mask>', re.S)
_LUZ_EM_ALFA = re.compile(r'<use xlink:href="#([^"]+)" filter="url\(#filter-color-to-alpha\)"')
_ATRIBUTO_DE_FILTRO = re.compile(r'\sfilter="url\(#[^)]*\)"')
_URL_DA_FONTE = re.compile(r"url\((['\"]?)\.\./assets/fontes/([^'\")]+)\1\)")
_PAGINA_DO_PDF = re.compile(rb"/Type\s*/Page(?![a-zA-Z])")


def raiz_padrao() -> Path:
    return Path(__file__).resolve().parents[1]


def _ler_manifesto_da_extensao(texto: str) -> str:
    dados = json.loads(texto)
    return str(dados["tema"]["folhas_por_escolha"][ESCOLHA_CLARA])


def _endereco_da_extensao(raiz: Path) -> str:
    arquivo = raiz / "src/hefesto_dualsense4unix/mods/de_fabrica_por_endereco.json"
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    for extensao in dados.get("extensoes", []):
        if extensao.get("id") == EXTENSAO_DO_TEMA:
            return str(extensao["endereco"])
    raise LookupError(f"{arquivo.name} não tem a extensão {EXTENSAO_DO_TEMA}")


def _baixar(endereco: str) -> str:
    with urllib.request.urlopen(endereco, timeout=PRAZO_DA_REDE_S) as resposta:
        return str(resposta.read().decode("utf-8"))


def folha_clara(raiz: Path) -> str:
    tentativas: list[str] = []
    pedida = os.environ.get(VARIAVEL_DO_CLARO, "")
    if pedida:
        return Path(pedida).read_text(encoding="utf-8")
    tentativas.append(f"a variável {VARIAVEL_DO_CLARO}")
    for acima in raiz.resolve().parents:
        pasta = acima / PASTA_DA_EXTENSAO
        manifesto = pasta / "hefesto-mod.json"
        if manifesto.is_file():
            nome = _ler_manifesto_da_extensao(manifesto.read_text(encoding="utf-8"))
            return (pasta / nome).read_text(encoding="utf-8")
    tentativas.append(f"uma pasta {PASTA_DA_EXTENSAO} acima da árvore")
    try:
        endereco = _endereco_da_extensao(raiz)
        cru = endereco.replace("https://github.com/", "https://raw.githubusercontent.com/")
        nome = _ler_manifesto_da_extensao(_baixar(f"{cru}/main/hefesto-mod.json"))
        return _baixar(f"{cru}/main/{nome}")
    except (OSError, LookupError, KeyError, ValueError) as erro:
        tentativas.append(f"a extensão publicada ({erro})")
    raise FileNotFoundError("A folha do tema claro não foi achada. Tentei: "
                            + "; ".join(tentativas)
                            + f". Aponte {VARIAVEL_DO_CLARO} para o tema.css da extensão.")


def _alfa_da_luz(uri: str) -> str:
    from PIL import Image

    luz = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))).convert("L")
    branca = Image.new("RGBA", luz.size, (255, 255, 255, 0))
    branca.putalpha(luz)
    saida = io.BytesIO()
    branca.save(saida, "PNG")
    return "data:image/png;base64," + base64.b64encode(saida.getvalue()).decode("ascii")


def svg_para_o_figma(texto: str, largura: int, altura: int) -> str:
    somas: dict[str, tuple[str, str]] = {}
    for m in _FILTRO.finditer(texto):
        fonte, destino = _FONTE_DO_FILTRO.search(m.group(2)), _DESTINO_DO_FILTRO.search(m.group(2))
        if fonte and destino and _SOMA.search(m.group(2)):
            somas[m.group(1)] = (fonte.group(1), destino.group(1))
    for nome, (fonte, destino) in somas.items():
        texto, feitos = re.subn(
            rf'<g filter="url\(#{re.escape(nome)}\)"([^>]*)>\s*<rect [^>]*/>\s*</g>',
            rf'<g\1><use xlink:href="#{destino}"/><use xlink:href="#{fonte}"/></g>', texto)
        if feitos != 1:
            raise ValueError(f"a composição {nome} não tem o retângulo que o cairo pinta")
        texto = re.sub(rf'(<g id="{re.escape(destino)}") mask="url\(#[^)]*\)"', r"\1", texto)
    usadas = set(re.findall(r'mask="url\(#([^)]+)\)"', texto))
    texto = _MASCARA.sub(lambda m: m.group(0) if m.group(1) in usadas else "", texto)
    for fonte in sorted(set(_LUZ_EM_ALFA.findall(texto))):
        imagem = re.search(rf'<image id="{re.escape(fonte)}"([^>]*?) xlink:href="([^"]+)"', texto)
        if imagem is None:
            raise ValueError(f"a máscara {fonte} não é uma imagem: o Figma não a traduz")
        texto = texto.replace(imagem.group(0), f'<image id="{fonte}-alfa"{imagem.group(1)} '
                              f'xlink:href="{_alfa_da_luz(imagem.group(2))}"/>' + imagem.group(0))
        texto = texto.replace(f'<use xlink:href="#{fonte}" filter="url(#filter-color-to-alpha)"',
                              f'<use xlink:href="#{fonte}-alfa"')
    texto = texto.replace(' filter="url(#filter-remove-color)"', "")
    texto = texto.replace("<mask ", '<mask style="mask-type:alpha" ')
    if _ATRIBUTO_DE_FILTRO.search(texto):
        raise ValueError("sobrou filtro no SVG: o Figma o perde e pinta a tela de preto")
    texto = _FILTRO.sub("", texto)
    return _TAMANHO_DO_SVG.sub(rf'<svg\1 width="{largura}" height="{altura}"', texto, count=1)


def _pintor(raiz: Path) -> str:
    arvore = ast.parse((raiz / INTERFACE / "hefesto_vivo.py").read_text(encoding="utf-8"))
    for no in arvore.body:
        if (isinstance(no, ast.Assign) and any(isinstance(a, ast.Name) and a.id == "BOOTSTRAP"
                                               for a in no.targets)
                and isinstance(no.value, ast.Constant)):
            return str(no.value.value)
    raise LookupError("o hefesto_vivo.py não tem o BOOTSTRAP que pinta a carga")


def carga_de_exemplo() -> dict[str, Any]:
    from hefesto_dualsense4unix.interface import pacotes
    from hefesto_dualsense4unix.interface.pacotes import a01_jogar, primeiros_passos

    primeiros_passos.marcar(faixa=True, entradas=True)
    return pacotes.normalizar(a01_jogar._os_primeiros_passos())


def acender(pg: Any, pintor: str, carga: dict[str, Any]) -> list[str]:
    pg.add_script_tag(content=pintor)
    pg.evaluate(PINTAR, carga)
    pg.wait_for_function(ESPERA_DOIS_QUADROS)
    return list(pg.evaluate(APAGADOS, [OPACIDADE_ACESA, FATIA_DA_JANELA]))


def _svg_da_vista(pg: Any, trabalho: Path, largura: int, altura: int) -> str:
    pdftocairo = shutil.which("pdftocairo")
    if not pdftocairo:
        raise SystemExit("O SVG das telas pede o pdftocairo (pacote poppler-utils).")
    pdf, svg = trabalho / "vista.pdf", trabalho / "vista.svg"
    pg.emulate_media(media="screen")
    pg.pdf(path=str(pdf), width=f"{largura}px", height=f"{altura}px", print_background=True,
           page_ranges="1")
    subprocess.run([pdftocairo, "-svg", "-f", "1", "-l", "1", str(pdf), str(svg)], check=True,
                   capture_output=True, timeout=PRAZO_DO_PDFTOCAIRO_S)
    return svg_para_o_figma(svg.read_text(encoding="utf-8"), largura, altura)


def _navegador() -> str:
    for nome in NAVEGADORES:
        achado = shutil.which(nome)
        if achado:
            return achado
    return ""


def _ambiente_do_lar(raiz: Path, trabalho: Path) -> dict[str, str]:
    lar = trabalho / LAR
    ambiente = {chave: valor for chave, valor in os.environ.items()
                if chave not in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS")}
    navegadores = Path.home() / ".cache" / "ms-playwright"
    if "PLAYWRIGHT_BROWSERS_PATH" not in ambiente and navegadores.is_dir():
        ambiente["PLAYWRIGHT_BROWSERS_PATH"] = str(navegadores)
    rodando = trabalho / "rodando"
    rodando.mkdir(mode=0o700)
    ambiente.update({
        "HOME": str(lar),
        "XDG_CONFIG_HOME": str(lar / ".config"),
        "XDG_DATA_HOME": str(lar / ".local" / "share"),
        "XDG_CACHE_HOME": str(lar / ".cache"),
        "XDG_STATE_HOME": str(lar / ".local" / "state"),
        "XDG_RUNTIME_DIR": str(rodando),
        "DBUS_SESSION_BUS_ADDRESS": "disabled:",
        "PYTHONPATH": str(raiz / "src"),
        "PYTHONUTF8": "1",
    })
    return ambiente


def exportar(raiz: Path, destino: Path) -> list[dict[str, str]]:
    raiz, destino = raiz.resolve(), destino.resolve()
    if destino == raiz or raiz in destino.parents:
        raise ValueError(f"O pacote sai fora da árvore, não em {destino}")
    folha = folha_clara(raiz)
    destino.mkdir(parents=True, exist_ok=True)
    trabalho = Path(tempfile.mkdtemp(prefix=PREFIXO_DO_TRABALHO))
    try:
        (trabalho / LAR).mkdir()
        (trabalho / "claro.css").write_text(folha, encoding="utf-8")
        feito = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--retratar", str(raiz),
             str(destino), str(trabalho)],
            env=_ambiente_do_lar(raiz, trabalho), capture_output=True, text=True,
            timeout=PRAZO_DO_RETRATO_S, check=False)
        if feito.returncode != 0:
            raise RuntimeError("As telas não saíram: "
                               + (feito.stderr or feito.stdout).strip()[-1500:])
        entradas: list[dict[str, str]] = json.loads(
            (trabalho / "saida.json").read_text(encoding="utf-8"))
        return entradas
    finally:
        if trabalho.name.startswith(PREFIXO_DO_TRABALHO) and trabalho.parent == Path(
                tempfile.gettempdir()):
            shutil.rmtree(trabalho, ignore_errors=True)


def _guardar_o_lar(trabalho: Path) -> None:
    real = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
    lar = Path(os.environ.get("HOME", "")).resolve()
    if lar == real or lar != (trabalho / LAR).resolve() or not lar.is_dir():
        raise SystemExit(f"GUARDA: o HOME tem de ser o lar de mentira {trabalho / LAR}, "
                         f"veio {lar}")


def _fontes_embutidas(raiz: Path) -> dict[str, str]:
    pasta = raiz / INTERFACE / "assets" / "fontes"
    return {f.name: "data:font/ttf;base64," + base64.b64encode(f.read_bytes()).decode("ascii")
            for f in sorted(pasta.glob("*.ttf"))}


def _embutir_fontes(html: str, fontes: dict[str, str]) -> str:
    def trocar(m: re.Match[str]) -> str:
        dado = fontes.get(m.group(2))
        return f"url('{dado}')" if dado else m.group(0)

    return _URL_DA_FONTE.sub(trocar, html)


def _paginas(raiz: Path, pasta: Path, monta: Any) -> dict[str, str]:
    from hefesto_dualsense4unix.interface import gerar

    gerar.gerar(pasta)
    origem = {nome: str(INTERFACE / ORIGEM_DO_PADRAO.get(modulo, f"{modulo}.py"))
              for modulo, nome in gerar.PAGINAS.items()}
    for arquivo in sorted((raiz / INTERFACE / "paginas").glob("*.html")):
        if arquivo.name in origem or arquivo.name in monta.PAGINAS_QUE_SAIRAM:
            continue
        shutil.copyfile(arquivo, pasta / arquivo.name)
        origem[arquivo.name] = str(INTERFACE / "paginas" / arquivo.name)
    return dict(sorted(origem.items()))


def _aba(pagina: Path, abas: dict[str, str]) -> str:
    if pagina.stem in abas:
        return abas[pagina.stem]
    m = re.search(r"<title>([^<]*)</title>", pagina.read_text(encoding="utf-8"))
    titulo = (m.group(1) if m else pagina.stem).split("—", 1)[-1].strip()
    titulo = re.sub(r"^aba\s+", "", titulo, flags=re.I)
    return titulo[:1].upper() + titulo[1:].lower() if titulo.isupper() else (
        titulo[:1].upper() + titulo[1:])


def _entrada(caminho: Path, destino: Path, tipo: str, origem: str, figma: str) -> dict[str, str]:
    return {"caminho": caminho.relative_to(destino).as_posix(), "tipo": tipo, "origem": origem,
            "figma": figma}


def _svg_da_tela(pg: Any, item: dict[str, Any], destino: Path, modo: str, nome: str,
                 tamanho: tuple[int, int], trabalho: Path, tipo: str = "tela-svg",
                 origem: str = "") -> dict[str, str]:
    svg = destino / PASTA / SVG / modo / f"{nome}.svg"
    svg.parent.mkdir(parents=True, exist_ok=True)
    svg.write_text(_svg_da_vista(pg, trabalho, *tamanho), encoding="utf-8")
    item["svg"].setdefault(modo, []).append(svg.relative_to(destino).as_posix())
    return _entrada(svg, destino, tipo, origem or item["origem"], FIGMA_DO_SVG)


def _retratar_a_tela(pg: Any, item: dict[str, Any], destino: Path, modo: str, escala: int,
                     janela: tuple[int, int], fontes: dict[str, str],
                     trabalho: Path) -> list[dict[str, str]]:
    saida: list[dict[str, str]] = []
    alvo, origem, stem = destino / PASTA, item["origem"], item["nome"]
    sufixo = "" if escala == 1 else f"@{escala}x"
    largura, altura = janela
    if escala == 1:
        html = _embutir_fontes(pg.evaluate(RETRATO_DO_DOM, modo), fontes)
        arquivo = alvo / "html" / modo / item["arquivo"]
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(html, encoding="utf-8")
        saida.append(_entrada(arquivo, destino, "tela-html", origem, FIGMA_DO_HTML))
        item["html"][modo] = arquivo.relative_to(destino).as_posix()
    png = alvo / modo / f"{stem}{sufixo}.png"
    png.parent.mkdir(parents=True, exist_ok=True)
    pg.screenshot(path=str(png), full_page=True, animations="disabled")
    saida.append(_entrada(png, destino, f"tela-png{sufixo}", origem, FIGMA_DO_PNG))
    item["png"].setdefault(modo, []).append(png.relative_to(destino).as_posix())
    if escala == 1:
        documento = int(pg.evaluate(ALTURA_DO_DOCUMENTO))
        saida.append(_svg_da_tela(pg, item, destino, modo, stem,
                                  (largura, max(altura, documento)), trabalho))
    sobra = int(pg.evaluate(SOBRA_QUE_ROLA))
    if sobra <= 0:
        return saida
    pg.set_viewport_size({"width": largura, "height": altura + sobra})
    pg.wait_for_function(ESPERA_DOIS_QUADROS)
    inteira = alvo / modo / f"{stem}-inteira{sufixo}.png"
    pg.screenshot(path=str(inteira), full_page=True, animations="disabled")
    saida.append(_entrada(inteira, destino, f"tela-inteira-png{sufixo}", origem,
                          FIGMA_DA_INTEIRA))
    item["png"][modo].append(inteira.relative_to(destino).as_posix())
    if escala == 1:
        documento = int(pg.evaluate(ALTURA_DO_DOCUMENTO))
        saida.append(_svg_da_tela(pg, item, destino, modo, f"{stem}-inteira",
                                  (largura, max(altura + sobra, documento)), trabalho))
    item["rola"][modo] = sobra
    return saida


def _retratar_a_pendente(pg: Any, item: dict[str, Any], destino: Path, modo: str,
                         escala: int, janela: tuple[int, int],
                         trabalho: Path) -> list[dict[str, str]]:
    sufixo = "" if escala == 1 else f"@{escala}x"
    nome = f"{item['nome']}-{PENDENTE}"
    png = destino / PASTA / modo / f"{nome}{sufixo}.png"
    png.parent.mkdir(parents=True, exist_ok=True)
    pg.screenshot(path=str(png), full_page=True, animations="disabled")
    pendente = item.setdefault(PENDENTE, {"nome": nome, "faz": FAZ_DA_PENDENTE, "png": {},
                                          "svg": {}})
    pendente["png"].setdefault(modo, []).append(png.relative_to(destino).as_posix())
    saida = [_entrada(png, destino, f"tela-pendente-png{sufixo}", item["origem"],
                      FIGMA_DA_PENDENTE)]
    if escala == 1:
        largura, altura = janela
        documento = int(pg.evaluate(ALTURA_DO_DOCUMENTO))
        saida.append(_svg_da_tela(pg, pendente, destino, modo, nome,
                                  (largura, max(altura, documento)), trabalho,
                                  "tela-pendente-svg", item["origem"]))
    return saida


def retratar(raiz: Path, destino: Path, trabalho: Path) -> list[dict[str, str]]:
    _guardar_o_lar(trabalho)
    sys.path.insert(0, str(raiz / "src"))
    from hefesto_dualsense4unix.interface import olhar
    from hefesto_dualsense4unix.interface import folha_da_casa

    monta: Any = sys.modules["monta"]
    from hefesto_dualsense4unix.interface.folha_da_casa import VISTA_DO_DESENHO
    from hefesto_dualsense4unix.mods import tema

    if raiz.resolve() not in Path(tema.__file__).resolve().parents:
        raise SystemExit(f"GUARDA: o código veio de {tema.__file__}, não de {raiz}")
    interface = trabalho / "interface"
    pasta = interface / "paginas"
    pasta.mkdir(parents=True)
    (interface / "assets").symlink_to(raiz / INTERFACE / "assets")
    origens = _paginas(raiz, pasta, monta)
    jogar = (pasta / "01-jogar.html").read_text(encoding="utf-8")
    casa, apelidos = tema.tokens_do_root(jogar), tema.apelidos_do_root(jogar)
    aceito = tema.validar((trabalho / "claro.css").read_text(encoding="utf-8"),
                          casa=casa, apelidos=apelidos)
    if tema.e_escuro(aceito.tokens, casa):
        raise SystemExit("A folha clara pinta escuro: não é o tema claro.")
    folhas = {"escuro": "", "claro": aceito.folha}
    escondidos = "".join(f"{s}{{display:none}}" for s in folha_da_casa.seletores_escondidos())
    fontes = _fontes_embutidas(raiz)
    pintor, carga = _pintor(raiz), carga_de_exemplo()
    abas = {stem: nome for nome, stem in monta.ABAS}
    largura, altura = VISTA_DO_DESENHO
    alvo = destino / PASTA
    saida: list[dict[str, str]] = []
    indice: dict[str, dict[str, Any]] = {}
    executavel = _navegador()
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=executavel or None, args=["--no-sandbox"])
        try:
            for escala in ESCALAS:
                contexto = nav.new_context(viewport={"width": largura, "height": altura},
                                           device_scale_factor=escala)
                for nome, origem in origens.items():
                    pagina = pasta / nome
                    item = indice.setdefault(pagina.stem, {
                        "nome": pagina.stem, "arquivo": nome, "aba": _aba(pagina, abas),
                        "faz": DESCRICOES.get(pagina.stem, _aba(pagina, abas)),
                        "janela": {"largura": largura, "altura": altura},
                        "origem": origem, "rola": {}, "png": {}, "svg": {}, "html": {}})
                    for modo in MODOS:
                        pg = contexto.new_page()
                        try:
                            pg.emulate_media(color_scheme="dark" if modo == "escuro" else "light")
                            endereco = pagina.as_uri()
                            olhar.abrir_pronta(pg, endereco, lambda e=endereco, p=pg, **ir:
                                               p.goto(e, **ir))
                            pg.add_style_tag(content=escondidos)
                            if folhas[modo]:
                                pg.add_style_tag(content=folhas[modo])
                            pg.wait_for_function(ESPERA_DOIS_QUADROS)
                            if pagina.stem == JOGAR:
                                saida += _retratar_a_pendente(pg, item, destino, modo, escala,
                                                              (largura, altura), trabalho)
                            apagados = acender(pg, pintor, carga)
                            if apagados:
                                raise SystemExit(f"{nome} ({modo}) sai apagada: "
                                                 + "; ".join(apagados[:5]))
                            saida += _retratar_a_tela(pg, item, destino, modo, escala,
                                                      (largura, altura), fontes, trabalho)
                        finally:
                            pg.close()
                contexto.close()
        finally:
            nav.close()
    arquivo_do_indice = alvo / INDICE
    arquivo_do_indice.write_text(
        json.dumps({"modos": list(MODOS), "padrao": MODOS[0], "telas": list(indice.values())},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    saida.append(_entrada(arquivo_do_indice, destino, "indice-das-telas",
                          str(INTERFACE / "paginas"), FIGMA_DO_INDICE))
    leia = alvo / VOLTA / "LEIA.md"
    leia.parent.mkdir(parents=True, exist_ok=True)
    leia.write_text(LEIA_DA_VOLTA, encoding="utf-8")
    saida.append(_entrada(leia, destino, "volta-das-telas", str(INTERFACE / "paginas"),
                          FIGMA_DA_VOLTA))
    return saida


def _tamanho_do_png(arquivo: Path) -> str:
    cabeca = arquivo.read_bytes()[:24]
    if cabeca[:8] != b"\x89PNG\r\n\x1a\n" or cabeca[12:16] != b"IHDR":
        return "PNG que não abre"
    largura, altura = int.from_bytes(cabeca[16:20], "big"), int.from_bytes(cabeca[20:24], "big")
    return f"PNG de {largura}x{altura}"


def _paginas_do_pdf(arquivo: Path) -> str:
    dados = arquivo.read_bytes()
    if not dados.startswith(b"%PDF"):
        return "PDF que não abre"
    paginas = len(_PAGINA_DO_PDF.findall(dados))
    return f"PDF de {paginas} página{'s' if paginas != 1 else ''}"


def _telas_conhecidas(pacote: Path) -> list[str]:
    try:
        dados = json.loads((pacote / PASTA / INDICE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    telas = dados.get("telas", [])
    nomes = [t.get("nome", "") for t in telas] + [t[PENDENTE].get("nome", "") for t in telas
                                                  if isinstance(t.get(PENDENTE), dict)]
    return sorted(map(str, nomes), key=len, reverse=True)


def importar(raiz: Path, pacote: Path, aplicar: bool) -> list[str]:
    pasta = pacote / PASTA / VOLTA
    if not pasta.is_dir():
        return []
    conhecidas = [t for t in _telas_conhecidas(pacote) if t]
    linhas: list[str] = []
    for arquivo in sorted(pasta.iterdir()):
        sufixo = arquivo.suffix.lower()
        if not arquivo.is_file() or sufixo not in (".png", ".pdf"):
            continue
        tipo = _tamanho_do_png(arquivo) if sufixo == ".png" else _paginas_do_pdf(arquivo)
        tela = next((t for t in conhecidas if arquivo.stem.startswith(t)), "")
        para = f", para a tela {tela}" if tela else ", sem tela conhecida no nome"
        linhas.append(f"{PASTA}/{VOLTA}/{arquivo.name}: {tipo}{para}; fica no pacote, a tela "
                      "muda pelo mockup escolhido")
    return linhas


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--retratar"] and len(args) == 4:
        saida = retratar(Path(args[1]), Path(args[2]), Path(args[3]))
        (Path(args[3]) / "saida.json").write_text(json.dumps(saida, ensure_ascii=False),
                                                  encoding="utf-8")
        return 0
    p = argparse.ArgumentParser(description="As telas do Hefesto em PNG, SVG e HTML para o Figma")
    p.add_argument("--raiz", type=Path, default=raiz_padrao())
    verbos = p.add_subparsers(dest="verbo", required=True)
    ida = verbos.add_parser("exportar")
    ida.add_argument("destino", type=Path)
    volta = verbos.add_parser("importar")
    volta.add_argument("pacote", type=Path)
    volta.add_argument("--aplicar", action="store_true")
    a = p.parse_args(args)
    if a.verbo == "exportar":
        inicio = time.monotonic()
        entradas = exportar(a.raiz, a.destino)
        print(f"{len(entradas)} arquivos em {a.destino / PASTA} em "
              f"{time.monotonic() - inicio:.0f} s")
        return 0
    for linha in importar(a.raiz, a.pacote, a.aplicar) or ["nada voltou nas telas"]:
        print(linha)
    return 0


if __name__ == "__main__":
    sys.exit(main())
