"""Os gestos e a pintura dos primeiros passos, válidos em toda aba.

A janela passo a passo abre sozinha na primeira vez em que o registro da instalação aparece, e de
novo só quando uma instalação traz permissão nova ou reinício novo pendente; «Fazer depois» liga a
seção de abertura da Jogar, que some quando as entradas são medidas. A marca do que já se viu é o
``primeiros-passos.json``, ao lado do registro. O passo das entradas é o Mapear da aba Conexões.
"""
from __future__ import annotations

import contextlib
import json
import os
import sys
import tempfile
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.app.actions import atualizador as at
from hefesto_dualsense4unix.integrations import entrada_a_entrada as ee
from hefesto_dualsense4unix.integrations import registro_da_instalacao as rdi
from hefesto_dualsense4unix.interface import caixa_da_janela
from hefesto_dualsense4unix.interface import primeiros_passos as tela

from . import Contexto, fios, gesto
from .em_fundo import VigiaDasPastas

PAGINA = "*"
PAGINA_DO_MAPEAR = "08-conexoes.html"
ARQUIVO_DA_MARCA = "primeiros-passos.json"
REDE_DO_MAPEAR_S = 0.5
FORCAR = "\0"
SEM_CAIXA = json.dumps(["", None])
ULTIMO = len(tela.PASSOS)
PASSO_DAS_ENTRADAS = 3

TELA: dict[str, Any] = {"aberta": False, "decidido": False, "passo": 1, "calada": False,
                        "entradas": False, "mapeando": False, "enviado": "", "aba": "",
                        "sujo": True, "vez": 0, "calculado": None, "calculando": False,
                        "lido_em": 0.0}


@dataclass
class Marca:
    """O que já se viu e escolheu: regras e reinícios vistos, o «Fazer depois» e as entradas."""

    regras: frozenset[str] = frozenset()
    reinicios: frozenset[str] = frozenset()
    faixa: bool = False
    entradas: bool = False


def caminho_da_marca() -> Path:
    return rdi.pasta_de_estado() / ARQUIVO_DA_MARCA


def ler_a_marca() -> Marca | None:
    """A marca gravada, ou ``None``: quem usa nunca passou pelos primeiros passos."""
    destino = caminho_da_marca()
    if not destino.is_file():
        return None
    try:
        dado = json.loads(destino.read_text(encoding="utf-8"))
    except (OSError, ValueError) as erro:
        print(f"[primeiros passos] a marca não se lê: {erro}", file=sys.stderr)
        return None
    if not isinstance(dado, dict):
        return None

    def _conjunto(chave: str) -> frozenset[str]:
        valor = dado.get(chave)
        return frozenset(str(x) for x in valor) if isinstance(valor, list) else frozenset()

    return Marca(regras=_conjunto("regras"), reinicios=_conjunto("reinicios"),
                 faixa=dado.get("faixa") is True, entradas=dado.get("entradas") is True)


def gravar_a_marca(marca: Marca) -> None:
    """Grava a marca inteira, por troca atômica."""
    destino = caminho_da_marca()
    destino.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    corpo = {"regras": sorted(marca.regras), "reinicios": sorted(marca.reinicios),
             "faixa": marca.faixa, "entradas": marca.entradas}
    descritor, temporario = tempfile.mkstemp(prefix=".primeiros-passos-", dir=destino.parent)
    try:
        with os.fdopen(descritor, "w", encoding="utf-8") as saida:
            json.dump(corpo, saida, ensure_ascii=False)
        os.replace(temporario, destino)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporario)
        raise


def deve_abrir(registro: rdi.Registro | None, marca: Marca | None, boot: str) -> bool:
    """A janela abre na primeira vez, e de novo só com regra nova ou reinício novo pendente."""
    if registro is None:
        return False
    if marca is None:
        return True
    novas = registro.gravadas() - marca.regras
    reinicios = set(registro.reinicio_pendente(boot)) - marca.reinicios
    return bool(novas or reinicios)


FALTA_MEDIR = "Falta medir as entradas USB"
FALTA_MEDIR_E_REINICIAR = "Falta medir as entradas USB e reiniciar"


def falta_na_jogar() -> str:
    """A frase da seção de abertura da Jogar, ou ``""``: do «Fazer depois» até as entradas serem
    medidas; o reinício pendente entra na frase e não segura a seção."""
    marca = ler_a_marca()
    if marca is None or not marca.faixa or marca.entradas:
        return ""
    registro = rdi.ler()
    reinicio = registro is not None and bool(registro.reinicio_pendente(rdi.boot_de_agora()))
    return FALTA_MEDIR_E_REINICIAR if reinicio else FALTA_MEDIR


def marcar(*, faixa: bool | None = None, entradas: bool | None = None,
           visto: bool = False) -> Marca:
    """Muda só o que veio; com ``visto``, o registro de agora entra na marca."""
    nova = ler_a_marca() or Marca()
    if faixa is not None:
        nova.faixa = faixa
    if entradas is not None:
        nova.entradas = entradas
    if visto:
        registro = rdi.ler()
        if registro is not None:
            nova.regras = nova.regras | registro.gravadas()
            nova.reinicios = nova.reinicios | set(registro.reinicio_pendente())
    gravar_a_marca(nova)
    return nova


def _entradas() -> tela.Entradas:
    """O passo das entradas pelo dono do Mapear; parado, as entradas do disco."""
    foto: dict[str, Any] = {}
    if TELA["mapeando"]:
        try:
            foto = ee.o_mapa().foto_sem_esperar()
        except Exception as erro:
            print(f"[primeiros passos] o Mapear não respondeu: {erro}", file=sys.stderr)
    estado = "porta" if foto.get("estado") == ee.NA_PORTA and foto.get("porta") else "esperando"
    if estado == "esperando" and (TELA["calada"] or foto.get("calada")):
        estado = "calada"
    portas = foto.get("portas")
    if portas is None or not TELA["mapeando"]:
        portas = _portas_do_disco()
    medidas, _ = tela.medidas_e_caladas(portas)
    porta = tela.html_da_porta(foto.get("porta")) if estado == "porta" else ""
    return tela.Entradas(estado=estado, porta=porta, lista=tela.html_da_lista(portas),
                         conta=tela.conta_das_medidas(portas), medidas=medidas,
                         marca=str(zlib.crc32(porta.encode())) if porta else "")


def _portas_do_disco() -> list[dict[str, Any]]:
    """As entradas que o ``maquina.json`` já tem, na forma que a lista dos primeiros passos lê."""
    try:
        from hefesto_dualsense4unix.utils.maquina import carregar_maquina

        mapa = carregar_maquina().mapa
    except Exception:
        return []
    faces = {n: f.nome for f in mapa.faces for n in f.portas}
    return [{"numero": n, "nome": p.nome or "", "lugar_no_gabinete": faces.get(n, ""),
             "usb": f"{p.usb}.0" if p.usb else "", "hub": "hub" if p.liga == "hub" else "",
             "sem_resposta": bool(p.sem_resposta)}
            for n, p in mapa.portas.items()]


def _extensoes() -> str:
    try:
        from hefesto_dualsense4unix.mods import instalador

        registro = instalador.ler_registro(instalador.Lugares.do_xdg().registro)
    except Exception:
        return ""
    entradas = list(registro.values())
    if len(entradas) == 1:
        return f"{entradas[0].nome} · {'Ligada' if entradas[0].ligada else 'Desligada'}"
    if entradas:
        ligadas = sum(e.ligada for e in entradas)
        return f"{len(entradas)} instaladas · {ligadas} ligadas"
    return ""


def vista(registro: rdi.Registro | None, boot: str, *, entradas: bool = True) -> tela.Vista:
    """A vista das três telas: o registro, a escolha da atualização e as entradas."""
    escolha = at.ler_a_escolha()
    return tela.vista_do_registro(
        registro or rdi.Registro(), boot, sozinho=escolha.sozinho, dias=escolha.dias,
        canal=escolha.canal, extensoes=_extensoes(),
        entradas=_entradas() if entradas else tela.Entradas(), passo=int(TELA["passo"]))


def conteudo(pagina: str) -> tuple[str, str | None]:
    """A caixa por cima da aba e, na página dos primeiros passos, o miolo da página."""
    registro = rdi.ler()
    marca = ler_a_marca()
    boot = rdi.boot_de_agora()
    if not TELA["decidido"]:
        TELA["decidido"] = True
        if pagina != tela.PAGINA and deve_abrir(registro, marca, boot):
            TELA["aberta"], TELA["passo"] = True, 1
    if pagina == tela.PAGINA:
        v = vista(registro, boot)
        caixa = tela.janela_das_entradas(v) if TELA["entradas"] else ""
        return caixa, tela.pagina_dos_primeiros_passos(v, caixa_da_janela.voltar(tela.BASE))
    if TELA["aberta"]:
        return tela.janela_passo_a_passo(vista(registro, boot)), None
    return "", None


def _calcular(pagina: str, vez: int) -> None:
    try:
        TELA["calculado"] = (vez, pagina, conteudo(pagina))
    except (OSError, ValueError) as erro:
        print(f"[primeiros passos] a caixa não se leu: {erro}", file=sys.stderr)
    finally:
        TELA["calculando"] = False


def _sujar() -> None:
    TELA["sujo"] = True


_VIGIA = VigiaDasPastas(_sujar)


def _pastas_e_nomes() -> dict[str, frozenset[str]]:
    """Os arquivos que a caixa lê, por pasta."""
    from hefesto_dualsense4unix.utils import xdg_paths
    from hefesto_dualsense4unix.utils.maquina import caminho_da_maquina

    pastas: dict[str, set[str]] = {}
    escolha = xdg_paths.config_dir() / at.ARQUIVO_DA_ESCOLHA
    for arquivo in (rdi.caminho(), caminho_da_marca(), escolha, caminho_da_maquina(),
                    xdg_paths.mods_registro_path()):
        pastas.setdefault(str(arquivo.parent), set()).add(arquivo.name)
    return {pasta: frozenset(nomes) for pasta, nomes in pastas.items()}


def pintar(ponte: Any, pagina: str, ctx: Contexto | None, *, em_fundo: bool = True) -> None:
    """Entrega o conteúdo pronto e só calcula outro com a caixa suja (o arquivo lido que muda, o
    gesto, a aba nova, que nasce sem a caixa); o Mapear aberto se relê a cada 0,5 s."""
    if not TELA.get("vigiado"):
        TELA["vigiado"] = True
        for pasta, nomes in _pastas_e_nomes().items():
            _VIGIA.vigiar(pasta, nomes.__contains__)
    if pagina != TELA["aba"]:
        TELA["aba"], TELA["enviado"] = pagina, SEM_CAIXA
        TELA["sujo"] = True
        TELA["vez"] += 1
    pronto = TELA["calculado"]
    if pronto is not None:
        TELA["calculado"] = None
        vez, de_qual, (caixa, miolo) = pronto
        chave = json.dumps([caixa, miolo])
        if vez == TELA["vez"] and de_qual == pagina and chave != TELA["enviado"]:
            TELA["enviado"] = chave
            ponte.rodar(tela.js_da_caixa(caixa, miolo))
    agora = time.monotonic()
    vivo = TELA["mapeando"] and agora - TELA["lido_em"] >= REDE_DO_MAPEAR_S
    if TELA["calculando"] or not (TELA["sujo"] or vivo):
        return
    TELA["sujo"], TELA["lido_em"], TELA["calculando"] = False, agora, True
    if em_fundo:
        fios.soltar("primeiros-passos-caixa", _calcular, pagina, TELA["vez"])
    else:
        _calcular(pagina, TELA["vez"])


def _repintar() -> None:
    TELA["vez"] += 1
    TELA["sujo"] = True
    TELA["calculado"] = None
    TELA["calculando"] = False
    TELA["enviado"] = FORCAR


def _o_mapear(nome: str, ctx: Contexto, o: dict[str, Any], p: Any) -> Any:
    from . import gesto_da_pagina

    feito = gesto_da_pagina(PAGINA_DO_MAPEAR, nome)
    if feito is None:
        raise RuntimeError(f"o Mapear da aba Conexões não atende {nome!r}")
    return feito(ctx, o, p)


def _mapear(ligado: bool, ctx: Contexto, p: Any) -> None:
    """Abre ou fecha o Mapear junto com o passo das entradas, uma vez por troca."""
    if ligado == TELA["mapeando"]:
        return
    TELA["mapeando"] = ligado
    TELA["calada"] = False
    _o_mapear("mapear-comecar" if ligado else "mapear-parar", ctx, {}, p)


def _ir(passo: int, ctx: Contexto, p: Any) -> None:
    TELA["passo"] = min(max(passo, 1), ULTIMO)
    _mapear(TELA["aberta"] and TELA["passo"] == PASSO_DAS_ENTRADAS, ctx, p)
    _repintar()


def _fechar(ctx: Contexto, p: Any) -> None:
    TELA["aberta"] = False
    TELA["entradas"] = False
    _mapear(False, ctx, p)
    _repintar()


@gesto("*", "bv-ir")
def ir(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """Um número da trilha: leva direto àquele passo."""
    try:
        passo = int(str(o.get("v") or ""))
    except ValueError:
        raise ValueError(f"bv-ir: passo inválido {o.get('v')!r}") from None
    _ir(passo, ctx, p)


@gesto("*", "bv-voltar")
def voltar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """«Voltar»: o passo anterior."""
    _ir(int(TELA["passo"]) - 1, ctx, p)


@gesto("*", "bv-seguir", grava="gravar_a_marca")
def seguir(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """«Continuar» anda um passo (sair das entradas as mede); «Começar a jogar» fecha a janela."""
    passo = int(TELA["passo"])
    if passo >= ULTIMO:
        marcar(visto=True, faixa=False, entradas=True)
        _fechar(ctx, p)
        return
    if passo == PASSO_DAS_ENTRADAS:
        marcar(entradas=True)
    _ir(passo + 1, ctx, p)


@gesto("*", "bv-depois", grava="gravar_a_marca")
def depois(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """«Fazer depois» e o fechar: a seção da Jogar lembra até as entradas serem medidas."""
    marcar(visto=True, faixa=True)
    _fechar(ctx, p)


@gesto("*", "bv-canal", grava="mudar_a_escolha")
def canal(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """A linha «Versão»: a publicada ou a em teste, pelo caminho do ``--canal`` do terminal."""
    escolhido = str(o.get("v") or "")
    if escolhido not in at.CANAIS:
        raise ValueError(f"bv-canal: versão desconhecida {escolhido!r}")
    at.mudar_a_escolha(canal=escolhido)
    _repintar()


@gesto("*", "bv-calada")
def calada(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """«Esta entrada não responde»: o porquê mais comum e o conselho."""
    TELA["calada"] = True
    _repintar()


@gesto("*", "bv-tentar")
def tentar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """«Tentar de novo»: volta a esperar o controle, com o meio minuto de novo."""
    TELA["calada"] = False
    ee.o_mapa().esperar_de_novo()
    _repintar()


def _forma_da_entrada(o: dict[str, Any]) -> tuple[str | None, str | None]:
    forma = o.get("forma")
    campos: dict[str, Any] = forma if isinstance(forma, dict) else {}
    return (str(campos.get("nome") or "").strip() or None,
            str(campos.get("lugar") or "").strip() or None)


@gesto("*", "bv-gravar-entrada", grava="mapear_gravar")
def gravar_entrada(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """«Salvar e ir para a próxima»: o nome e o lugar da entrada da vez, pelo Mapear da Conexões."""
    from . import a08_conexoes

    a08_conexoes.mapear_gravar(ctx, o, p)
    ultima = ee.o_mapa().foto_sem_esperar().get("ultima") or {}  # (noqa-acento)
    if not ultima.get("gravou"):
        raise RuntimeError("não consegui guardar esta entrada")
    TELA["calada"] = False
    ee.o_mapa().esperar_de_novo()
    _repintar()


@gesto("*", "bv-anotar-entrada", grava="anotar_sem_resposta")
def anotar_entrada(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """«Anotar e seguir»: a entrada que não respondeu fica no mapa, com nome e lugar."""
    nome, lugar = _forma_da_entrada(o)
    gravacao = ee.o_mapa().anotar_sem_resposta(nome=nome, lugar=lugar)
    if not gravacao.gravou:
        raise RuntimeError("não consegui anotar esta entrada")
    TELA["calada"] = False
    _repintar()


@gesto("*", "bv-medir")
def medir(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """«Medir as entradas», da página: a janela das entradas por cima da página."""
    TELA["entradas"] = True
    _mapear(True, ctx, p)
    _repintar()


@gesto("*", "bv-fechar-entradas")
def fechar_entradas(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """«Fazer depois» e o fechar da janela das entradas."""
    _fechar(ctx, p)


@gesto("*", "bv-medi-todas", grava="gravar_a_marca")
def medi_todas(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """«Já medi todas»: as entradas contam como medidas, e a seção de abertura da Jogar some."""
    marcar(entradas=True)
    _fechar(ctx, p)


PISO_DA_ABA = 12
PONTE: set[str] = set()
METODOS: set[str] = set()
