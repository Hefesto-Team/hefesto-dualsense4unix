from __future__ import annotations

import contextlib
import json
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.utils.estimulos import (
    _EVENTO,
    APARELHOS,
    ESTIMULOS,
    ESTIMULOS_DO_EVENTO,
    FORA,
    NAO_LIDO,
    VERSAO_DO_FORMATO,
    _o_que_se_viu,
    _os_valores,
    geracoes_dos_estimulos,
)
from hefesto_dualsense4unix.utils.leitura_do_diario import ler_o_diario
from hefesto_dualsense4unix.utils.logging_config import mascarar_a_linha

TETO_DA_ESPERA_S = 10.0
SEM_A_MESA = "o trecho não tem a mesa: nenhuma foto e nenhuma subida do serviço antes do instante"


class SemRoteiro(ValueError):  # noqa: N818
    pass


@dataclass(frozen=True)
class Rascunho:
    roteiro: dict[str, list[dict[str, Any]]]
    candidatas: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def repetir(registro: Path, ate: datetime | None = None, diario: Path | None = None) -> Rascunho:
    ate = ate.astimezone() if ate else None
    linhas, quebradas = _ler(registro, ate)
    onde = max((i for i, x in enumerate(linhas) if _abre_o_trecho(x)), default=None)
    if onde is None:
        raise SemRoteiro(SEM_A_MESA)
    corte = linhas[onde]
    bordas = [x for x in linhas[onde + 1:] if x["tipo"] == "borda" and x["n"] > corte["n"]]
    for borda in bordas:
        if borda["estimulo"] not in ESTIMULOS:
            raise SemRoteiro(mascarar_a_linha(f"estímulo fora da tabela: {borda['estimulo']}"))
    avisos = [f"linhas do registro que não se leem: {quebradas}"] if quebradas else []
    passos = [b for b in bordas if b["origem"] == FORA and _tem_lugar(b, avisos)]
    foto = corte if corte["tipo"] == "foto" else {}
    aparelhos = {a["em"]: a for a in foto.get("aparelhos", ()) if _tem_lugar(a, avisos)}
    presentes = set(aparelhos)
    chegam: dict[int, dict[str, Any]] = {}
    for borda in passos:
        em = borda["em"]
        if borda["estimulo"].startswith("controle.") and em not in aparelhos and em not in chegam:
            chegam[em] = _os_valores(borda["valores"])
            if borda["estimulo"] == "controle.sai":
                presentes.add(em)
    mesa = [_o_aparelho(em, {**chegam.get(em, {}), **aparelhos.get(em, {})}, avisos)
            for em in sorted({*aparelhos, *chegam})]
    roteiro = [{"faz": "controle.sai", "em": em} for em in sorted(chegam.keys() - presentes)]
    roteiro += [{"faz": "servico.sobe"}, *_o_preparo(foto, passos, avisos)]
    fim = {"quando": ate, "tipo": "fim"} if ate else None
    roteiro += _os_passos(corte, passos, presentes, fim)
    avisos += [f"bordas de {b['estimulo']} que passaram do teto, fora do registro: {b['passaram']}"
               for b in bordas if type(b.get("passaram")) is int]
    return Rascunho({"mesa": mesa, "roteiro": roteiro},
                    _as_candidatas(diario, corte, bordas, ate, avisos), avisos)


def _hora(texto: str) -> datetime:
    quando = datetime.fromisoformat(texto)
    return quando if quando.tzinfo else quando.astimezone()


def _ler(registro: Path, ate: datetime | None) -> tuple[list[dict[str, Any]], int]:
    linhas: list[dict[str, Any]] = []
    quebradas = 0
    for geracao in reversed(geracoes_dos_estimulos(registro)):
        if not geracao.is_file():
            continue
        for texto in geracao.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                linha = json.loads(texto)
                if linha["v"] != VERSAO_DO_FORMATO:
                    raise SemRoteiro("o registro é de outra versão do formato")
                linha.update(quando=_hora(linha["quando"]), n=int(linha["n"]))
                if linha["tipo"] == "borda":
                    linha.update(estimulo=str(linha["estimulo"]), origem=linha["origem"],
                                 em=linha["em"] if type(linha["em"]) is int else None,
                                 valores=dict(linha["valores"]))
                elif linha["tipo"] == "foto":
                    linha["aparelhos"] = [dict(a) for a in linha["aparelhos"]]
            except SemRoteiro:
                raise
            except (ValueError, KeyError, TypeError, OverflowError):
                quebradas += 1
                continue
            if ate is None or linha["quando"] <= ate:
                linhas.append(linha)
    return linhas, quebradas


def _abre_o_trecho(linha: Mapping[str, Any]) -> bool:
    return linha["tipo"] == "foto" or linha.get("estimulo") == "servico.sobe"


def _tem_lugar(linha: Mapping[str, Any], avisos: list[str]) -> bool:
    em = linha.get("em")
    if type(em) is int and 1 <= em <= APARELHOS:
        return True
    if "estimulo" in linha and not linha["estimulo"].startswith("controle."):
        return True
    quem = linha.get("estimulo", "controle da foto")
    avisos.append(f"{quem} sem lugar conhecido ficou de fora")
    return False


def _o_aparelho(em: int, visto: Mapping[str, Any], avisos: list[str]) -> dict[str, Any]:
    aparelho = {"lugar": em}
    for campo, aceitos in (("transporte", ("cabo", "radio")), ("modelo", ("dualsense", "edge"))):
        if visto.get(campo) in aceitos:
            aparelho[campo] = visto[campo]
        else:
            avisos.append(f"o {campo} do controle {em} não está no registro")
    return aparelho


def _o_preparo(
    foto: Mapping[str, Any], passos: Sequence[Mapping[str, Any]], avisos: list[str]
) -> Iterator[dict[str, Any]]:
    som = foto.get("som")
    visto = _o_que_se_viu({**foto, **(som if isinstance(som, dict) else {})})
    if visto["modo"] != NAO_LIDO:
        yield {"faz": "servico.modo", "valores": {"modo": visto["modo"]}}
    else:
        avisos.append("o modo da partida não está no registro")
    do_jogo = [b["estimulo"] for b in passos if b["estimulo"].startswith("jogo.")]
    if foto.get("jogo") is True or do_jogo[:1] == ["jogo.fecha"]:
        yield {"faz": "jogo.abre"}
    som = visto["som"]
    escolhas = som["escolhas"]
    dito = escolhas if escolhas == NAO_LIDO else ", ".join(escolhas) or "nenhuma"
    numeros = ", ".join(f"{a['jogador']} no controle {a['em']}" for a in foto.get("aparelhos", ())
                        if type(a.get("jogador")) is int and type(a.get("em")) is int)
    avisos.append(f"o roteiro não põe: jogador {numeros or NAO_LIDO}, perfil {visto['perfil']}, "
                  f"saída {som['saida']}, fonte {som['fonte']}, escolhas antigas de saída {dito}, "
                  f"controles de outra marca {visto['de_fora']}, versão {visto['versao']}"
                  .replace(NAO_LIDO, "não lido"))


def _os_passos(
    corte: Mapping[str, Any], passos: Sequence[Mapping[str, Any]], presentes: set[int],
    fim: Mapping[str, Any] | None,
) -> Iterator[dict[str, Any]]:
    antes = corte["quando"]
    for borda in (*passos, *([fim] if fim else [])):
        quando = borda["quando"]
        intervalo = round((quando - antes).total_seconds(), 3)
        antes = quando
        if intervalo > 0:
            yield {"faz": "tempo.passa", "por_s": min(intervalo, TETO_DA_ESPERA_S),
                   "valores": {"intervalo_s": intervalo}}
        if borda["tipo"] == "fim":
            return
        faz, em = borda["estimulo"], borda["em"]
        if faz == "controle.volta":
            if em in presentes:
                yield {"faz": "controle.sai", "em": em}
            presentes.add(em)
        elif faz == "controle.sai":
            presentes.discard(em)
        passo = {"faz": faz, "em": em, "valores": _os_valores(borda["valores"])}
        yield {campo: valor for campo, valor in passo.items() if valor not in (None, {})}


def _as_candidatas(
    diario: Path | None, corte: Mapping[str, Any], bordas: Sequence[Mapping[str, Any]],
    ate: datetime | None, avisos: list[str],
) -> list[str]:
    if diario is None:
        return []
    fora = ESTIMULOS_DO_EVENTO.keys() | {b.get("evento") for b in bordas}
    fuso = corte["quando"].tzinfo
    limite = ate.astimezone(fuso).replace(tzinfo=None) if ate else datetime.max
    vistos: dict[str, list[Any]] = {}
    for linha in ler_o_diario(diario, limite.isoformat(timespec="microseconds")):
        quando = datetime.min
        with contextlib.suppress(ValueError):
            quando = datetime.fromisoformat(linha.quando)
        quando = quando.replace(tzinfo=quando.tzinfo or fuso)
        if quando < corte["quando"]:
            continue
        if linha.evento not in fora and _EVENTO.fullmatch(linha.evento):
            visto = vistos.setdefault(linha.evento, [quando, 0])
            visto[1] += linha.vezes
    if not vistos:
        avisos.append("o diário não tem evento deste trecho")
    return [mascarar_a_linha(f"{quando.isoformat(timespec='seconds')} {evento} ({vezes})")
            for evento, (quando, vezes) in vistos.items()]


__all__ = ["TETO_DA_ESPERA_S", "Rascunho", "SemRoteiro", "repetir"]
