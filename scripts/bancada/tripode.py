#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import tempfile
import traceback
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager, redirect_stdout
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "src"))

from bancada import contrato, pecas, rodar
from bancada.contrato import (
    CURA_ARRANCADA, FICHAS, FORA_DO_PRODUTO, VOLTAS_DO_VERDE, Cenario, Espera, Passo, Produto, a_cura, decide_o_resultado,
    e_verde, lados_de, ler_cenario, ler_recibos, recibos_das_voltas, soma_do_cenario,
)

VERDE, VERMELHO, INVALIDO, SEM_MEDIDA = 0, 1, 2, 76
SAIDA = {**rodar.SAIDA, rodar.NAO_MEDIDO: SEM_MEDIDA}
FEITO, NAO_FEITO = "feito", "nao_feito"
ABERTO, NAO_MEDIDO = rodar.DITO[rodar.ABERTO], rodar.DITO[rodar.NAO_MEDIDO]
SEM_CHAVE, NUNCA_USADO = "sem chave", "nunca usado"
TRAVAM = ("mudou", "guarda", "arranca")
ACONSELHAM = ("evento", "mapa")
SO_GENTE = frozenset({"humano", "pousado"})
DO_DIARIO = "unidade.diario"
FONTE = "src/"
SALTOS = 2
ENTRE_ASPAS = re.compile(r"""["']([^"'\s]+)["']""")
IMPORTA = re.compile(r"^[ \t]*(?:from[ \t]+([\w.]+)[ \t]+import[ \t]+(\([^)]*\)|.+)|import[ \t]+(.+))$", re.M)
PALAVRA = re.compile(r"[\w.]+")
CITADA = re.compile(r"[\w./@-]+")
DA_ABA = re.compile(r"/interface/(?:aba|pacotes/a)(\d\d)(?:_|\.py$)")


class PedidoInvalidoError(ValueError):
    pass


class CorridaQuebradaError(RuntimeError):
    pass


def o_que_mudou(base: str) -> list[str]:
    comeco = contrato.git("merge-base", base, "HEAD").strip()
    if not comeco:
        raise PedidoInvalidoError(f"a base «{base}» não se acha nesta árvore")
    ditos = (contrato.git("diff", "--name-only", "--no-renames", "-z", comeco)
             + contrato.git("ls-files", "--others", "--exclude-standard", "-z"))
    return sorted({*ditos.split("\0")} - {""})


def onde_mora(cura: Mapping[str, Any]) -> str:
    try:
        return a_cura(cura)[0]
    except (LookupError, OSError):
        return f"{FICHAS}/{cura.get('ficha', '')}.json"


def no_mapa(arquivo: str) -> str:
    aba = DA_ABA.search(arquivo)
    return f"aba {aba[1]}" if aba else arquivo


def as_linhas_do_mapa() -> list[dict[str, str]]:
    if not contrato.MAPA.is_file():
        return []
    with contrato.MAPA.open(encoding="utf-8", newline="") as aberto:
        return [*csv.DictReader(aberto)]


def do_mapa() -> dict[str, set[str]]:
    achados: dict[str, set[str]] = {}
    for linha in as_linhas_do_mapa():
        for onde in linha["onde"].split():
            achados.setdefault(no_mapa(onde), set()).update(linha["cenarios"].split())
    return achados


def o_que_escreve(arquivo: str) -> set[str]:
    caminho = contrato.RAIZ / arquivo
    if not arquivo.startswith(FONTE) or not caminho.is_file():
        return set()
    return {*ENTRE_ASPAS.findall(caminho.read_text(encoding="utf-8", errors="replace"))}


def camadas_de(cenario: Cenario, caminho: str, mudados: set[str], escritos: Mapping[str, set[str]],
               mapa: Mapping[str, set[str]]) -> dict[str, list[str]]:
    eventos = {i.igual for i in cenario.roteiro
               if isinstance(i, Espera) and i.canal == DO_DIARIO and isinstance(i.igual, str)}
    arrancadas = [i.valores for i in cenario.roteiro if isinstance(i, Passo) and i.faz == CURA_ARRANCADA]
    achados = {
        "mudou": {caminho} & mudados,
        "guarda": {onde_mora(c) for c in cenario.guarda} & mudados,
        "arranca": {onde_mora(c) for c in arrancadas} & mudados,
        "evento": {a for a, nomes in escritos.items() if nomes & eventos},
        "mapa": {a for a in mudados if cenario.id in mapa.get(no_mapa(a), ())},
    }
    return {camada: sorted(arquivos) for camada, arquivos in achados.items() if arquivos}


def quem_importa() -> dict[str, set[str]]:
    fonte = contrato.RAIZ / FONTE
    modulos = {".".join(p.relative_to(fonte).with_suffix("").parts).removesuffix(".__init__"): p for p in fonte.rglob("*.py")}
    chegam: dict[str, set[str]] = {}
    for caminho in modulos.values():
        pasta = caminho.relative_to(fonte).parent.parts
        ditos: set[str] = set()
        for de, nomes, soltos in IMPORTA.findall(caminho.read_text(encoding="utf-8", errors="replace")):
            acima = len(de) - len(de.lstrip("."))
            de = ".".join((*(pasta[:len(pasta) - acima + 1] if acima else ()), *filter(None, [de.lstrip(".")])))
            ditos |= {de, *(f"{de}.{n}" for n in PALAVRA.findall(nomes))} if de else {*PALAVRA.findall(soltos)}
        for alvo in {modulos[n] for n in ditos if n in modulos} - {caminho}:
            chegam.setdefault(alvo.relative_to(contrato.RAIZ).as_posix(), set()).add(
                caminho.relative_to(contrato.RAIZ).as_posix())
    return chegam


def importado_por(arquivo: str, chegam: Mapping[str, set[str]], mapa: Mapping[str, set[str]]) -> list[dict[str, Any]]:
    vistos, borda, achados = {arquivo}, {arquivo}, []
    for salto in range(1, SALTOS + 1):
        borda = {q for a in borda for q in chegam.get(a, ())} - vistos
        vistos |= borda
        achados += [{"onde": a, "saltos": salto, "cenarios": sorted(mapa[no_mapa(a)])}
                    for a in sorted(borda) if mapa.get(no_mapa(a))]
    return achados


def alcance(arquivos: Iterable[str]) -> dict[str, Any]:
    mudados, mapa = {*arquivos}, do_mapa()
    escritos = {a: nomes for a in mudados if (nomes := o_que_escreve(a))}
    chamados = []
    for arquivo in sorted((contrato.RAIZ / FORA_DO_PRODUTO[0]).glob("*.json")):
        cenario = ler_cenario(arquivo)
        if camadas := camadas_de(cenario, arquivo.relative_to(contrato.RAIZ).as_posix(), mudados, escritos, mapa):
            chamados.append({"cenario": cenario.id, "nivel": cenario.nivel, "trava": any(c in TRAVAM for c in camadas),
                             "lados": [*lados_de(cenario)], "camadas": camadas, "reproduz": cenario.reproduz,
                             "soma": soma_do_cenario(arquivo.read_text(encoding="utf-8"))})
    com_camada = {a for c in chamados for da_camada in c["camadas"].values() for a in da_camada}
    fora_do_mapa = [a for a in sorted(mudados) if a.startswith(FONTE) and a.endswith(".py") and not mapa.get(no_mapa(a))]
    chegam = quem_importa() if fora_do_mapa else {}
    return {
        "mudados": sorted(mudados),
        "cenarios": [c for c in chamados if c["nivel"] not in SO_GENTE],
        "so_gente": [c for c in chamados if c["nivel"] in SO_GENTE],
        "sem_cenario": [a for a in sorted(mudados - com_camada) if decide_o_resultado(a)],
        "importado_por": {a: quem for a in fora_do_mapa if (quem := importado_por(a, chegam, mapa))},
    }


def candidatos(pasta: Path | None) -> list[dict[str, str]]:
    if pasta and not pasta.is_dir():
        raise PedidoInvalidoError(f"a pasta de recibos não existe: {pasta}")
    arquivos = [rodar.RECIBOS, recibos_das_voltas(), *(sorted(pasta.glob("*.csv")) if pasta else ())]
    return [recibo for arquivo in arquivos for recibo in ler_recibos(arquivo).values()]


def o_que_diz(recibos: Sequence[Mapping[str, str]], soma: str, produto: str) -> tuple[str, str]:
    de_hoje = [r for r in recibos if produto and (r["soma"], r["produto"]) == (soma, produto)]
    if not de_hoje:
        return "", "o recibo é de outro produto ou de outro roteiro" if recibos else "nenhum recibo"
    sem_medida = [r for r in de_hoje if r["estado"] == NAO_MEDIDO]
    if ruim := next((r for r in de_hoje if r not in sem_medida and r["estado"] != contrato.VERDE[r["lado"]]), None):
        return ruim["estado"], f"a corrida de {ruim['data']} deu «{ruim['estado']}»"
    if any(e_verde(r) for r in de_hoje):
        return "verde", ""
    if sem_medida:
        return NAO_MEDIDO, f"a corrida de {sem_medida[0]['data']} não mediu ({sem_medida[0]['onde']})"
    return "", f"o recibo tem menos de {VOLTAS_DO_VERDE} voltas"


def conferir(base: str, pasta: Path | None) -> tuple[int, dict[str, Any]]:
    recibos, produto, resposta = candidatos(pasta), Produto(), alcance(o_que_mudou(base))
    if not produto.commit:
        raise PedidoInvalidoError(rodar.SEM_COMMIT)
    listas: dict[str, list[dict[str, str]]] = {"verdes": [], "defeito_aberto": [], "nao_medido": [], "sem_recibo": []}
    for chamado in (c for c in resposta["cenarios"] if c["trava"]):
        nome = chamado["cenario"]
        for lado in chamado["lados"]:
            do_lado = [r for r in recibos if (r["cenario"], r["lado"]) == (nome, lado)]
            estado, porque = o_que_diz(do_lado, chamado["soma"], produto(nome, lado))
            dito = {"cenario": nome, "lado": lado}
            if estado == "verde":
                listas["verdes"].append(dito)
            elif estado == ABERTO:
                listas["defeito_aberto"].append({**dito, "reproduz": chamado["reproduz"]})
            elif estado == NAO_MEDIDO:
                listas["nao_medido"].append({**dito, "porque": porque})
            else:
                rode = f"python3 scripts/bancada/rodar.py {nome} --vezes {VOLTAS_DO_VERDE}"
                listas["sem_recibo"].append({**dito, "porque": porque, "rodar": rode})
                print(f"SEM RECIBO: {nome} {lado} ({porque}); rode: {rode}", file=sys.stderr)
    vermelho = listas["sem_recibo"] or listas["defeito_aberto"]
    return VERMELHO if vermelho else SEM_MEDIDA if listas["nao_medido"] else VERDE, {**listas, **resposta}


def sem_peca(roteiro: Iterable[Mapping[str, Any]]) -> list[str]:
    pecas = rodar.juntar()
    gestos = {gesto for peca in pecas.estimulos for gesto in peca.gestos}
    faltam = sorted({passo["faz"] for passo in roteiro} - gestos)
    return faltam + [f"{nome} não carregou ({porque})" for nome, porque in pecas.faltam.items() if faltam]


def coladas(roteiro: Iterable[Mapping[str, Any]], espera_s: float) -> list[str]:
    achadas, antes, intervalo, andou = [], {}, 0.0, False
    for passo in roteiro:
        if passo["faz"] == "tempo.passa":
            intervalo, andou = passo["valores"]["intervalo_s"], True
            continue
        do_repetidor = not intervalo and (antes.get("faz"), passo["faz"]) == ("controle.sai", "controle.volta") \
            and antes["em"] == passo["em"]
        if andou and intervalo < espera_s and not do_repetidor:
            par = " e ".join(" ".join(str(x[c]) for c in ("faz", "em") if c in x) for x in (antes, passo))
            achadas.append(f"{par} ({intervalo:g} s)")
        antes, intervalo = passo, 0.0
    return achadas


def repetir(registro: Path, ate: str, diario: Path | None) -> dict[str, Any]:
    from hefesto_dualsense4unix.daemon.subsystems.ouvido_do_usb import ACOMODAR_S
    from hefesto_dualsense4unix.utils import repetidor

    if sumido := next((a for a in (registro, diario) if a and not a.is_file()), None):
        raise PedidoInvalidoError(f"o arquivo não existe: {sumido}")
    try:
        instante = datetime.fromisoformat(ate)
    except ValueError as erro:
        raise PedidoInvalidoError(f"o instante não se lê: «{ate}»") from erro
    rascunho = repetidor.repetir(registro, instante, diario)
    if faltam := sem_peca(rascunho.roteiro["roteiro"]):
        raise PedidoInvalidoError(f"estímulo que nenhuma peça da bancada faz: {', '.join(faltam)}")
    if juntas := coladas(rascunho.roteiro["roteiro"], ACOMODAR_S):
        rascunho.avisos.append(f"passos mais próximos que a espera do serviço ({ACOMODAR_S:g} s), "
                               f"rode várias voltas: {', '.join(juntas)}")
    tipos = {p["valores"]["tipo"] for p in rascunho.roteiro["roteiro"] if "tipo" in p.get("valores", {})}
    if sem_igual := sorted(tipos - {"computador", "usb"}):
        rascunho.avisos.append(f"na bancada, a saída {' e '.join(sem_igual)} vira outra placa USB")
    return asdict(rascunho)


@contextmanager
def fora_da_resposta() -> Iterator[None]:
    sys.stdout.flush()
    resposta = os.dup(1)
    os.dup2(2, 1)
    try:
        with redirect_stdout(sys.stderr):
            yield
    finally:
        os.dup2(resposta, 1)
        os.close(resposta)


def ler_o_pedido(nome: str, fio: str) -> tuple[Path, Cenario, bool]:
    from bancada import operar

    curto = f"{Path(nome).stem}.json"
    onde = next((a for a in (Path(nome), rodar.CENARIOS / curto, rodar.CENARIOS.parent / "roteiros" / curto) if a.is_file()), None)
    if onde is None:
        raise PedidoInvalidoError(f"nem cenário nem roteiro: {nome}")
    cru = json.loads(onde.read_text(encoding="utf-8"))
    solto = isinstance(cru, dict) and cru.keys() <= operar.CHAVES
    try:
        return onde.resolve(), operar.ler_o_roteiro(cru, fio) if solto else ler_cenario(onde), solto
    except (KeyError, TypeError, AttributeError) as erro:
        raise PedidoInvalidoError(f"o cenário não se lê: {nome} ({type(erro).__name__}: {erro})") from erro


def pelo_corredor(caminhos: Sequence[Path], vezes: int, pasta: Path) -> list[dict[str, Any]]:
    saida = pasta / "corredor.json"
    try:
        rodar.main([*map(str, caminhos), "--vezes", str(vezes), "--saida", str(saida)])
    except SystemExit as erro:
        raise PedidoInvalidoError(str(erro.code)) from erro
    except Exception as erro:
        traceback.print_exc()
        raise CorridaQuebradaError(f"a corrida quebrou: {type(erro).__name__}: {erro}") from erro
    relatos: list[dict[str, Any]] = json.loads(saida.read_text(encoding="utf-8"))["relatos"]
    return relatos


def pelo_operar(caminho: Path, fio: str, pasta: Path) -> dict[str, Any]:
    from bancada import operar

    rc = operar.main(["--roteiro", str(caminho), "--fio", fio, "--saida", str(pasta)])
    feito = json.loads((pasta / operar.RESULTADO).read_text(encoding="utf-8"))
    if rc == INVALIDO:
        raise PedidoInvalidoError(feito["porque"])
    return {"cenario": str(caminho), "lado": contrato.DEPOIS, "estado": feito["veredito"], "nota": feito["porque"],
            "passos": feito.get("passos", []), "esperas": feito.get("esperas", [])}


def as_linhas(cenario: Cenario, relato: Mapping[str, Any]) -> list[dict[str, Any]]:
    feitos, vistos, linhas = iter(relato["passos"]), iter(relato["esperas"]), []
    for item in cenario.roteiro:
        if isinstance(item, Passo):
            erro = next(feitos, {"erro": relato["nota"]}).get("erro", "")
            linhas.append({"faz": item.faz, "em": item.em, "estado": NAO_FEITO if erro else FEITO, "porque": erro})
        else:
            dito = next(vistos, {"estado": rodar.NAO_MEDIDO, "porque": relato["nota"], "visto": []})
            linhas.append({"espera": rodar.a_condicao(asdict(item)), "em": item.em, "estado": dito["estado"], "porque": dito["porque"],
                           "visto": dito["visto"][-1]["valor"] if dito["visto"] else None})
    return linhas + [{"faz": p["faz"], "em": None, "estado": NAO_FEITO, "porque": p["erro"]} for p in feitos]


def correr(nomes: Sequence[str], vezes: int, fio: str, estrito: bool, guardar: Path | None) -> tuple[int, dict[str, Any]]:
    if vezes < 1:
        raise PedidoInvalidoError("--vezes começa em 1")
    with fora_da_resposta(), tempfile.TemporaryDirectory(prefix="tripode-") as temporaria:
        pasta = guardar or Path(temporaria)
        pasta.mkdir(parents=True, exist_ok=True)
        pedidos = {onde: (cenario, solto) for onde, cenario, solto in (ler_o_pedido(nome, fio) for nome in nomes)}
        relatos = [pelo_operar(onde, fio, pasta / f"{n}-{onde.stem}-{volta}")
                   for n, (onde, (_, solto)) in enumerate(pedidos.items()) if solto for volta in range(1, vezes + 1)]
        if cenarios := [onde for onde, (_, solto) in pedidos.items() if not solto]:
            relatos += pelo_corredor(cenarios, vezes, pasta)
    lidos = {str(onde) if solto else cenario.id: (cenario, solto) for onde, (cenario, solto) in pedidos.items()}
    corridas = []
    for corrida in (fechado := rodar.fechar(relatos))["corridas"]:
        (cenario, solto), lado = lidos[corrida["cenario"]], corrida["lado"]
        voltas = [r for r in relatos if (r["cenario"], r["lado"]) == (corrida["cenario"], lado)]
        corridas.append({"roteiro" if solto else "cenario": corrida["cenario"], "lado": lado, "estado": corrida["estado"], "voltas": [
            {"estado": r["estado"], "nota": r["nota"], "passos": as_linhas(lados_de(cenario)[lado], r)} for r in voltas]})
    aberto = estrito and any(c["estado"] == rodar.ABERTO for c in corridas)
    return VERMELHO if aberto else SAIDA[fechado["estado"]], {
        "veredito": fechado["estado"], "corridas": corridas, "arquivos": str(guardar.resolve()) if guardar else ""}


def no_jogo(pedido: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    from bancada import no_pc

    if junto := [f"--{nome}" for nome in ("fio", "vezes", "estrito", "saida") if (dito := getattr(pedido, nome)) is not None and dito is not False]:
        raise PedidoInvalidoError(f"--no-jogo não anda com {', '.join(junto)}")
    if len(pedido.nomes) != 1:
        raise PedidoInvalidoError("--no-jogo toca um pedido por comando")
    with fora_da_resposta():
        return no_pc.responder(pedido.nomes[0], pedido.trechos or "", no_pc.TETO_S if pedido.teto_s is None else pedido.teto_s)


def o_mapa() -> tuple[int, dict[str, Any]]:
    if not (linhas := as_linhas_do_mapa()):
        raise PedidoInvalidoError(f"o mapa não se lê: {contrato.MAPA.name}")
    return VERDE, {"estados": dict(Counter(linha["estado"] for linha in linhas)), "mapa": linhas}


def citadas_nos_testes() -> set[str]:
    return {dita.strip(".") for arquivo in (contrato.RAIZ / "tests").rglob("test_*.py")
            for dita in CITADA.findall(arquivo.read_text(encoding="utf-8", errors="replace"))}


def inventario() -> tuple[int, dict[str, Any]]:
    from bancada import mapa

    em_falta = [linha for linha in o_mapa()[1]["mapa"] if linha["estado"] == mapa.FALTA]
    citadas = citadas_nos_testes()
    orfas = [{c: linha[c] for c in ("chave", "classe", "onde")} for linha in em_falta
             if not linha["cenarios"] and linha["chave"] not in citadas]
    return VERDE, {"em_falta": len(em_falta), "orfas": orfas}


def vocabulario() -> tuple[int, dict[str, Any]]:
    from bancada import mapa

    linhas = o_mapa()[1]["mapa"]
    itens = [(a.stem, item) for a in sorted(rodar.CENARIOS.glob("*.json")) for item in ler_cenario(a).roteiro]
    feitos = {(nome, item.faz) for nome, item in itens if isinstance(item, Passo)}
    vistos = {(nome, item.canal) for nome, item in itens if isinstance(item, Espera)}

    def dito(nome: str, chaves: int, usos: set[tuple[str, str]]) -> dict[str, Any]:
        cenarios = sum(usado == nome for _, usado in usos)
        marcas = [marca for marca, falta in ((SEM_CHAVE, not chaves), (NUNCA_USADO, not cenarios)) if falta]
        return {"nome": nome, "chaves": chaves, "cenarios": cenarios, "marcas": marcas}

    achadas, faltam = [], {}
    with fora_da_resposta():
        for peca in pecas.as_pecas():
            montada = rodar.juntar([peca])
            faltam |= montada.faltam
            achadas.append({
                "peca": peca,
                "gestos": [dito(g, sum(g in x["estimulo"].split() for x in linhas), feitos)
                           for g in sorted({g for mao in montada.estimulos for g in mao.gestos})],
                "canais": [dito(c, sum(mapa._ve(c, x["olho"].split()) for x in linhas), vistos)
                           for c in sorted({c for olho in montada.observadores for c in olho.canais})],
            })
    return SEM_MEDIDA if faltam else VERDE, {"pecas": achadas, "faltam": faltam}


def responder(pedido: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    if pedido.verbo == "conferir":
        return conferir(pedido.base, pedido.recibos)
    if pedido.verbo == "listar":
        return vocabulario() if pedido.vocabulario else o_mapa()
    if pedido.verbo == "inventario":
        return inventario()
    if pedido.verbo == "rodar":
        if pedido.no_jogo:
            return no_jogo(pedido)
        if pedido.trechos is not None or pedido.teto_s is not None:
            raise PedidoInvalidoError("--trechos e --teto-s só valem com --no-jogo")
        vezes = 1 if pedido.vezes is None else pedido.vezes
        return correr(pedido.nomes, vezes, pedido.fio or "simulado", pedido.estrito, pedido.saida)
    if pedido.verbo == "repetir":
        return VERDE, repetir(pedido.registro, pedido.ate, pedido.diario)
    return VERDE, alcance(o_que_mudou(pedido.mudou))


def main(argumentos: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="a porta do Trípode: um verbo, e a resposta em JSON")
    verbos = ap.add_subparsers(dest="verbo", required=True)
    do_alcance = verbos.add_parser("alcance", help="os cenários que uma mudança chama, por camada")
    do_alcance.add_argument("--mudou", metavar="BASE", required=True)
    do_conferir = verbos.add_parser("conferir", help="o recibo verde de cada cenário que a mudança chama e trava")
    do_conferir.add_argument("--base", required=True)
    do_conferir.add_argument("--recibos", type=Path, metavar="PASTA")
    do_repetir = verbos.add_parser("repetir", help="o roteiro, sem espera, do trecho do registro de estímulos")
    do_repetir.add_argument("--registro", type=Path, metavar="ARQUIVO", required=True)
    do_repetir.add_argument("--ate", metavar="INSTANTE", required=True)
    do_repetir.add_argument("--diario", type=Path, metavar="ARQUIVO", help="traz as esperas candidatas do intervalo")
    do_listar = verbos.add_parser("listar", help="devolve o mapa do que o Trípode prova, ou as peças e o que cada uma faz e vê")
    do_listar.add_argument("--vocabulario", action="store_true", help="os gestos e os canais de cada peça")
    verbos.add_parser("inventario", help="lista a chave em Falta que nenhum cenário nem teste cita pelo nome; nunca apaga")
    do_rodar = verbos.add_parser("rodar", help="roda cenário ou roteiro e devolve o veredito, uma linha por passo")
    do_rodar.add_argument("nomes", nargs="+", metavar="CENÁRIO|ROTEIRO|FITA")
    do_rodar.add_argument("--vezes", type=int)
    do_rodar.add_argument("--fio", choices=("simulado", "uhid", "cabo", "ar"), help="como o roteiro liga os controles; sem isto, simulado")
    do_rodar.add_argument("--estrito", action="store_true", help="o defeito aberto também sai vermelho")
    do_rodar.add_argument("--saida", type=Path, metavar="PASTA", help="guarda os arquivos de cada volta")
    do_rodar.add_argument("--no-jogo", action="store_true",
                          help="toca um roteiro ou uma fita neste PC, com o serviço e o jogo abertos; os controles saem no fim")
    do_rodar.add_argument("--trechos", metavar="1:UM,2:DOIS", help="com --no-jogo: o trecho da fita que cada lugar toca")
    do_rodar.add_argument("--teto-s", type=float, metavar="N", help="com --no-jogo: o tempo máximo com os controles ligados")
    try:
        rc, resposta = responder(ap.parse_args(argumentos))
    except ValueError as erro:
        rc, resposta = INVALIDO, {"erro": str(erro)}
    except CorridaQuebradaError as erro:
        rc, resposta = SEM_MEDIDA, {"erro": str(erro)}
    print(json.dumps(resposta, ensure_ascii=False, indent=1))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
