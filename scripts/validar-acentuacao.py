#!/usr/bin/env python3
"""Validador estrito de acentuação PT-BR para o repositório Hefesto - DualSense4Unix.

Uso:
    scripts/validar-acentuacao.py --all
    scripts/validar-acentuacao.py --check-file caminho/arquivo.py
    scripts/validar-acentuacao.py --check-file arquivo1.py arquivo2.md
    scripts/validar-acentuacao.py arquivo1.py arquivo2.md
    scripts/validar-acentuacao.py --show-whitelist
"""
from __future__ import annotations

import argparse
import io
import re
import subprocess
import sys
import tokenize
from collections.abc import Iterable
from functools import cache
from pathlib import Path
from typing import Any

A = "á"
E = "é"
I_ = "í"
O_ = "ó"
U = "ú"
AT = "ã"
OT = "õ"
AC = "â"
EC = "ê"
OC = "ô"
CC = "ç"


def _par(errada: str, correta: str) -> tuple[str, str]:
    return (errada, correta)


_PARES: list[tuple[str, str]] = [
    _par("a" + "cao", "a" + CC + AT + "o"),
    _par("a" + "coes", "a" + CC + OT + "es"),
    _par("n" + "ao", "n" + AT + "o"),
    _par("func" + "ao", "fun" + CC + AT + "o"),
    _par("func" + "oes", "fun" + CC + OT + "es"),
    _par("execuc" + "ao", "execu" + CC + AT + "o"),
    _par("execuc" + "oes", "execu" + CC + OT + "es"),
    _par("descric" + "ao", "descri" + CC + AT + "o"),
    _par("descric" + "oes", "descri" + CC + OT + "es"),
    _par("configurac" + "ao", "configura" + CC + AT + "o"),
    _par("configurac" + "oes", "configura" + CC + OT + "es"),
    _par("operac" + "ao", "opera" + CC + AT + "o"),
    _par("operac" + "oes", "opera" + CC + OT + "es"),
    _par("informac" + "ao", "informa" + CC + AT + "o"),
    _par("informac" + "oes", "informa" + CC + OT + "es"),
    _par("validac" + "ao", "valida" + CC + AT + "o"),
    _par("validac" + "oes", "valida" + CC + OT + "es"),
    _par("instalac" + "ao", "instala" + CC + AT + "o"),
    _par("instalac" + "oes", "instala" + CC + OT + "es"),
    _par("remoc" + "ao", "remo" + CC + AT + "o"),
    _par("remoc" + "oes", "remo" + CC + OT + "es"),
    _par("selec" + "ao", "sele" + CC + AT + "o"),
    _par("selec" + "oes", "sele" + CC + OT + "es"),
    _par("atenc" + "ao", "aten" + CC + AT + "o"),
    _par("direc" + "ao", "dire" + CC + AT + "o"),
    _par("verificac" + "ao", "verifica" + CC + AT + "o"),
    _par("verificac" + "oes", "verifica" + CC + OT + "es"),
    _par("criac" + "ao", "cria" + CC + AT + "o"),
    _par("criac" + "oes", "cria" + CC + OT + "es"),
    _par("opc" + "ao", "op" + CC + AT + "o"),
    _par("opc" + "oes", "op" + CC + OT + "es"),
    _par("produc" + "ao", "produ" + CC + AT + "o"),
    _par("conex" + "ao", "cone" + "x" + AT + "o"),
    _par("conex" + "oes", "cone" + "x" + OT + "es"),
    _par("vers" + "ao", "vers" + AT + "o"),
    _par("vers" + "oes", "vers" + OT + "es"),
    _par("padr" + "ao", "padr" + AT + "o"),
    _par("padr" + "oes", "padr" + OT + "es"),
    _par("sess" + "ao", "sess" + AT + "o"),
    _par("sess" + "oes", "sess" + OT + "es"),
    _par("impress" + "ao", "impress" + AT + "o"),
    _par("impress" + "oes", "impress" + OT + "es"),
    _par("express" + "ao", "express" + AT + "o"),
    _par("express" + "oes", "express" + OT + "es"),
    _par("dimens" + "ao", "dimens" + AT + "o"),
    _par("dimens" + "oes", "dimens" + OT + "es"),
    _par("tens" + "ao", "tens" + AT + "o"),
    _par("divis" + "ao", "divis" + AT + "o"),
    _par("decis" + "ao", "decis" + AT + "o"),
    _par("precis" + "ao", "precis" + AT + "o"),
    _par("revis" + "ao", "revis" + AT + "o"),
    _par("televis" + "ao", "televis" + AT + "o"),
    _par("transmiss" + "ao", "transmiss" + AT + "o"),
    _par("permiss" + "ao", "permiss" + AT + "o"),
    _par("permiss" + "oes", "permiss" + OT + "es"),
    _par("comiss" + "ao", "comiss" + AT + "o"),
    _par("colis" + "ao", "colis" + AT + "o"),
    _par("eros" + "ao", "eros" + AT + "o"),
    _par("explos" + "ao", "explos" + AT + "o"),
    _par("conclus" + "ao", "conclus" + AT + "o"),
    _par("inclus" + "ao", "inclus" + AT + "o"),
    _par("exclus" + "ao", "exclus" + AT + "o"),
    _par("confus" + "ao", "confus" + AT + "o"),
    _par("invas" + "ao", "invas" + AT + "o"),
    _par("evas" + "ao", "evas" + AT + "o"),
    _par("ocas" + "iao", "ocasi" + AT + "o"),
    _par("compreens" + "ao", "compreens" + AT + "o"),
    _par("extens" + "ao", "extens" + AT + "o"),
    _par("extens" + "oes", "extens" + OT + "es"),
    _par("suspens" + "ao", "suspens" + AT + "o"),
    _par("aplicac" + "ao", "aplica" + CC + AT + "o"),
    _par("aplicac" + "oes", "aplica" + CC + OT + "es"),
    _par("comunicac" + "ao", "comunica" + CC + AT + "o"),
    _par("comunicac" + "oes", "comunica" + CC + OT + "es"),
    _par("indicac" + "ao", "indica" + CC + AT + "o"),
    _par("indicac" + "oes", "indica" + CC + OT + "es"),
    _par("implementac" + "ao", "implementa" + CC + AT + "o"),
    _par("implementac" + "oes", "implementa" + CC + OT + "es"),
    _par("apresentac" + "ao", "apresenta" + CC + AT + "o"),
    _par("representac" + "ao", "representa" + CC + AT + "o"),
    _par("documentac" + "ao", "documenta" + CC + AT + "o"),
    _par("documentac" + "oes", "documenta" + CC + OT + "es"),
    _par("manutenc" + "ao", "manuten" + CC + AT + "o"),
    _par("prevenc" + "ao", "preven" + CC + AT + "o"),
    _par("intenc" + "ao", "inten" + CC + AT + "o"),
    _par("intervenc" + "ao", "interven" + CC + AT + "o"),
    _par("notificac" + "ao", "notifica" + CC + AT + "o"),
    _par("notificac" + "oes", "notifica" + CC + OT + "es"),
    _par("autenticac" + "ao", "autentica" + CC + AT + "o"),
    _par("autorizac" + "ao", "autoriza" + CC + AT + "o"),
    _par("organizac" + "ao", "organiza" + CC + AT + "o"),
    _par("organizac" + "oes", "organiza" + CC + OT + "es"),
    _par("utilizac" + "ao", "utiliza" + CC + AT + "o"),
    _par("atualizac" + "ao", "atualiza" + CC + AT + "o"),
    _par("inicializac" + "ao", "inicializa" + CC + AT + "o"),
    _par("finalizac" + "ao", "finaliza" + CC + AT + "o"),
    _par("serializac" + "ao", "serializa" + CC + AT + "o"),
    _par("sincronizac" + "ao", "sincroniza" + CC + AT + "o"),
    _par("otimizac" + "ao", "otimiza" + CC + AT + "o"),
    _par("geracao", "gera" + CC + AT + "o"),
    _par("geracoes", "gera" + CC + OT + "es"),
    _par("integrac" + "ao", "integra" + CC + AT + "o"),
    _par("integrac" + "oes", "integra" + CC + OT + "es"),
    _par("migrac" + "ao", "migra" + CC + AT + "o"),
    _par("migrac" + "oes", "migra" + CC + OT + "es"),
    _par("iterac" + "ao", "itera" + CC + AT + "o"),
    _par("iterac" + "oes", "itera" + CC + OT + "es"),
    _par("interac" + "ao", "intera" + CC + AT + "o"),
    _par("interac" + "oes", "intera" + CC + OT + "es"),
    _par("relac" + "ao", "rela" + CC + AT + "o"),
    _par("relac" + "oes", "rela" + CC + OT + "es"),
    _par("correlac" + "ao", "correla" + CC + AT + "o"),
    _par("populac" + "ao", "popula" + CC + AT + "o"),
    _par("alocac" + "ao", "aloca" + CC + AT + "o"),
    _par("dedicac" + "ao", "dedica" + CC + AT + "o"),
    _par("complicac" + "ao", "complica" + CC + AT + "o"),
    _par("replicac" + "ao", "replica" + CC + AT + "o"),
    _par("multiplicac" + "ao", "multiplica" + CC + AT + "o"),
    _par("modificac" + "ao", "modifica" + CC + AT + "o"),
    _par("modificac" + "oes", "modifica" + CC + OT + "es"),
    _par("especificac" + "ao", "especifica" + CC + AT + "o"),
    _par("especificac" + "oes", "especifica" + CC + OT + "es"),
    _par("classificac" + "ao", "classifica" + CC + AT + "o"),
    _par("identificac" + "ao", "identifica" + CC + AT + "o"),
    _par("quantificac" + "ao", "quantifica" + CC + AT + "o"),
    _par("notific" + "ao", "notifi" + CC + AT + "o"),
    _par("eliminac" + "ao", "elimina" + CC + AT + "o"),
    _par("terminac" + "ao", "termina" + CC + AT + "o"),
    _par("determinac" + "ao", "determina" + CC + AT + "o"),
    _par("coordenac" + "ao", "coordena" + CC + AT + "o"),
    _par("subordinac" + "ao", "subordina" + CC + AT + "o"),
    _par("observac" + "ao", "observa" + CC + AT + "o"),
    _par("observac" + "oes", "observa" + CC + OT + "es"),
    _par("conservac" + "ao", "conserva" + CC + AT + "o"),
    _par("preservac" + "ao", "preserva" + CC + AT + "o"),
    _par("reservac" + "ao", "reserva" + CC + AT + "o"),
    _par("alterac" + "ao", "altera" + CC + AT + "o"),
    _par("alterac" + "oes", "altera" + CC + OT + "es"),
    _par("aceitac" + "ao", "aceita" + CC + AT + "o"),
    _par("limitac" + "ao", "limita" + CC + AT + "o"),
    _par("limitac" + "oes", "limita" + CC + OT + "es"),
    _par("solicitac" + "ao", "solicita" + CC + AT + "o"),
    _par("negociac" + "ao", "negocia" + CC + AT + "o"),
    _par("inovac" + "ao", "inova" + CC + AT + "o"),
    _par("aprovac" + "ao", "aprova" + CC + AT + "o"),
    _par("ativac" + "ao", "ativa" + CC + AT + "o"),
    _par("desativac" + "ao", "desativa" + CC + AT + "o"),
    _par("inativac" + "ao", "inativa" + CC + AT + "o"),
    _par("motivac" + "ao", "motiva" + CC + AT + "o"),
    _par("derivac" + "ao", "deriva" + CC + AT + "o"),
    _par("privac" + "ao", "priva" + CC + AT + "o"),
    _par("captac" + "ao", "capta" + CC + AT + "o"),
    _par("adaptac" + "ao", "adapta" + CC + AT + "o"),
    _par("aceitac" + "oes", "aceita" + CC + OT + "es"),
    _par("reputac" + "ao", "reputa" + CC + AT + "o"),
    _par("execuc" + "oes", "execu" + CC + OT + "es"),
    _par("cooperac" + "ao", "coopera" + CC + AT + "o"),
    _par("colaborac" + "ao", "colabora" + CC + AT + "o"),
    _par("elaborac" + "ao", "elabora" + CC + AT + "o"),
    _par("evaporac" + "ao", "evapora" + CC + AT + "o"),
    _par("exploracao", "explora" + CC + AT + "o"),
    _par("importac" + "ao", "importa" + CC + AT + "o"),
    _par("exportac" + "ao", "exporta" + CC + AT + "o"),
    _par("deportac" + "ao", "deporta" + CC + AT + "o"),
    _par("transportac" + "ao", "transporta" + CC + AT + "o"),
    _par("transformac" + "ao", "transforma" + CC + AT + "o"),
    _par("formac" + "ao", "forma" + CC + AT + "o"),
    _par("reformac" + "ao", "reforma" + CC + AT + "o"),
    _par("informac" + "oes", "informa" + CC + OT + "es"),
    _par("nomeac" + "ao", "nomea" + CC + AT + "o"),
    _par("situac" + "ao", "situa" + CC + AT + "o"),
    _par("situac" + "oes", "situa" + CC + OT + "es"),
    _par("diretor" + "io", "diret" + O_ + "rio"),
    _par("diretor" + "ios", "diret" + O_ + "rios"),
    _par("reposit" + "orio", "reposit" + O_ + "rio"),
    _par("reposit" + "orios", "reposit" + O_ + "rios"),
    _par("hist" + "orico", "hist" + O_ + "rico"),
    _par("hist" + "oricos", "hist" + O_ + "ricos"),
    _par("obrig" + "atorio", "obrig" + "at" + O_ + "rio"),
    _par("obrig" + "atorios", "obrig" + "at" + O_ + "rios"),
    _par("trans" + "itorio", "trans" + "it" + O_ + "rio"),
    _par("crit" + "ico", "cr" + I_ + "tico"),
    _par("crit" + "ica", "cr" + I_ + "tica"),
    _par("crit" + "icos", "cr" + I_ + "ticos"),
    _par("crit" + "icas", "cr" + I_ + "ticas"),
    _par("ult" + "imo", U + "ltimo"),
    _par("ult" + "imos", U + "ltimos"),
    _par("ult" + "ima", U + "ltima"),
    _par("ult" + "imas", U + "ltimas"),
    _par("prox" + "imo", "pr" + O_ + "ximo"),
    _par("prox" + "imos", "pr" + O_ + "ximos"),
    _par("prox" + "ima", "pr" + O_ + "xima"),
    _par("prox" + "imas", "pr" + O_ + "ximas"),
    _par("peri" + "odo", "per" + I_ + "odo"),
    _par("peri" + "odos", "per" + I_ + "odos"),
    _par("un" + "ico", U + "nico"),
    _par("un" + "ica", U + "nica"),
    _par("un" + "icos", U + "nicos"),
    _par("un" + "icas", U + "nicas"),
    _par("m" + "inimo", "m" + I_ + "nimo"),
    _par("m" + "aximo", "m" + "á" + "ximo"),
    _par("m" + "edio", "m" + E + "dio"),
    _par("m" + "edia", "m" + E + "dia"),
    _par("m" + "etodo", "m" + E + "todo"),
    _par("m" + "etodos", "m" + E + "todos"),
    _par("m" + "odulo", "m" + O_ + "dulo"),
    _par("m" + "odulos", "m" + O_ + "dulos"),
    _par("p" + "agina", "p" + "á" + "gina"),
    _par("p" + "aginas", "p" + "á" + "ginas"),
    _par("v" + "arias", "v" + "á" + "rias"),
    _par("v" + "arios", "v" + "á" + "rios"),
    _par("pr" + "aticas", "pr" + "á" + "ticas"),
    _par("pr" + "atica", "pr" + "á" + "tica"),
    _par("pr" + "atico", "pr" + "á" + "tico"),
    _par("pr" + "aticos", "pr" + "á" + "ticos"),
    _par("autom" + "atico", "autom" + "á" + "tico"),
    _par("autom" + "atica", "autom" + "á" + "tica"),
    _par("pol" + "itica", "pol" + I_ + "tica"),
    _par("pol" + "iticas", "pol" + I_ + "ticas"),
    _par("l" + "ogica", "l" + O_ + "gica"),
    _par("l" + "ogico", "l" + O_ + "gico"),
    _par("l" + "ogicas", "l" + O_ + "gicas"),
    _par("c" + "odigo", "c" + O_ + "digo"),
    _par("c" + "odigos", "c" + O_ + "digos"),
    _par("anal" + "ise", "an" + "á" + "lise"),
    _par("anal" + "ises", "an" + "á" + "lises"),
    _par("b" + "asico", "b" + "á" + "sico"),
    _par("b" + "asica", "b" + "á" + "sica"),
    _par("t" + "ecnico", "t" + E + "cnico"),
    _par("t" + "ecnica", "t" + E + "cnica"),
    _par("t" + "ecnicas", "t" + E + "cnicas"),
    _par("t" + "ecnicos", "t" + E + "cnicos"),
    _par("din" + "amico", "din" + AC + "mico"),
    _par("din" + "amica", "din" + AC + "mica"),
    _par("est" + "atico", "est" + "á" + "tico"),
    _par("est" + "atica", "est" + "á" + "tica"),
    _par("us" + "uario", "us" + "u" + "á" + "rio"),
    _par("us" + "uarios", "us" + "u" + "á" + "rios"),
    _par("necess" + "ario", "necess" + "á" + "rio"),
    _par("necess" + "arios", "necess" + "á" + "rios"),
    _par("prim" + "ario", "prim" + "á" + "rio"),
    _par("secund" + "ario", "secund" + "á" + "rio"),
    _par("tern" + "ario", "tern" + "á" + "rio"),
    _par("bin" + "ario", "bin" + "á" + "rio"),
    _par("bin" + "arios", "bin" + "á" + "rios"),
    _par("salv" + "ario", "salv" + "á" + "rio"),
    _par("pr" + "opria", "pr" + O_ + "pria"),
    _par("pr" + "oprio", "pr" + O_ + "prio"),
    _par("impr" + "oprio", "impr" + O_ + "prio"),
    _par("f" + "isico", "f" + I_ + "sico"),
    _par("f" + "isica", "f" + I_ + "sica"),
    _par("m" + "usica", "m" + U + "sica"),
    _par("m" + "usicas", "m" + U + "sicas"),
    _par("f" + "acil", "f" + "á" + "cil"),
    _par("dif" + "icil", "dif" + I_ + "cil"),
    _par("dif" + "iceis", "dif" + I_ + "ceis"),
    _par("impr" + "essao", "impr" + "ess" + AT + "o"),
    _par("conte" + "udo", "conte" + U + "do"),
    _par("conte" + "udos", "conte" + U + "dos"),
    _par("depend" + "encia", "depend" + EC + "ncia"),
    _par("depend" + "encias", "depend" + EC + "ncias"),
    _par("frequ" + "encia", "frequ" + EC + "ncia"),
    _par("refer" + "encia", "refer" + EC + "ncia"),
    _par("refer" + "encias", "refer" + EC + "ncias"),
    _par("prefer" + "encia", "prefer" + EC + "ncia"),
    _par("trans" + "ferencia", "trans" + "fer" + EC + "ncia"),
    _par("exist" + "encia", "exist" + EC + "ncia"),
    _par("persist" + "encia", "persist" + EC + "ncia"),
    _par("resist" + "encia", "resist" + EC + "ncia"),
    _par("assist" + "encia", "assist" + EC + "ncia"),
    _par("tend" + "encia", "tend" + EC + "ncia"),
    _par("presenc" + "a", "presen" + CC + "a"),
    _par("ausenc" + "ia", "aus" + EC + "ncia"),
    _par("preced" + "encia", "preced" + EC + "ncia"),
    _par("inflien" + "cia", "influ" + EC + "ncia"),
    _par("conseq" + "uencia", "conseq" + U + "" + EC + "ncia"),
    _par("pot" + "encia", "pot" + EC + "ncia"),
    _par("pot" + "encias", "pot" + EC + "ncias"),
    _par("agenc" + "ia", "ag" + EC + "ncia"),
    _par("emerg" + "encia", "emerg" + EC + "ncia"),
    _par("diverg" + "encia", "diverg" + EC + "ncia"),
    _par("converg" + "encia", "converg" + EC + "ncia"),
    _par("urg" + "encia", "urg" + EC + "ncia"),
    _par("consci" + "encia", "consci" + EC + "ncia"),
    _par("paci" + "encia", "paci" + EC + "ncia"),
    _par("experi" + "encia", "experi" + EC + "ncia"),
    _par("experi" + "encias", "experi" + EC + "ncias"),
    _par("audi" + "encia", "audi" + EC + "ncia"),
    _par("obedi" + "encia", "obedi" + EC + "ncia"),
    _par("diferenc" + "a", "diferen" + CC + "a"),
    _par("diferenc" + "as", "diferen" + CC + "as"),
    _par("prefer" + "encia", "prefer" + EC + "ncia"),
    _par("provid" + "encia", "provid" + EC + "ncia"),
    _par("serv" + "ico", "servi" + CC + "o"),
    _par("serv" + "icos", "servi" + CC + "os"),
    _par("prec" + "o", "pre" + CC + "o"),
    _par("esfor" + "co", "esfor" + CC + "o"),
    _par("cora" + "cao", "cora" + CC + AT + "o"),
    _par("cora" + "coes", "cora" + CC + OT + "es"),
    _par("pao", "p" + AT + "o"),
    _par("maos", "m" + AT + "os"),
    _par("mao", "m" + AT + "o"),
    _par("irm" + "ao", "irm" + AT + "o"),
    _par("irm" + "aos", "irm" + AT + "os"),
    _par("irm" + "a", "irm" + AT),
    _par("am" + "anha", "a" + "manh" + AT),
    _par("manh" + "a", "manh" + AT),
    _par("tamb" + "em", "tamb" + E + "m"),
    _par("port" + "ugues", "portugu" + EC + "s"),
    _par("ingl" + "es", "ingl" + EC + "s"),
    _par("franc" + "es", "franc" + EC + "s"),
    _par("chin" + "es", "chin" + EC + "s"),
    _par("tr" + "es", "tr" + EC + "s"),
    _par("m" + "es", "m" + EC + "s"),
    _par("voc" + "e", "voc" + EC),
    _par("gr" + "afico", "gr" + "á" + "fico"),
    _par("gr" + "aficos", "gr" + "á" + "ficos"),
    _par("est" + "rategia", "est" + "rat" + E + "gia"),
    _par("acess" + "ivel", "acess" + I_ + "vel"),
    _par("acess" + "iveis", "acess" + I_ + "veis"),
    _par("conclu" + "ido", "conclu" + I_ + "do"),
    _par("conclu" + "ida", "conclu" + I_ + "da"),
]

_vistos: set[str] = set()
_CORRECOES: dict[str, str] = {}
for errada, correta in _PARES:
    key = errada.lower()
    if errada and correta and errada != correta and key not in _vistos:
        _vistos.add(key)
        _CORRECOES[errada] = correta

WHITELIST_PATTERNS: list[str] = [
    r"^LICENSE$",
    r"^NOTICE$",
    r"^packaging/terceiros/licencas/.*",
    r"^CHANGELOG\.md$",
    r"^tests/.*",
    r"^scripts/validar-acentuacao\.py$",
    r"^scripts/check_anonymity\.sh$",
    r"\.json$",
    r"\.lock$",
    r"^\.git/.*",
    r"^\.venv/.*",
    r"^venv/.*",
    r"^node_modules/.*",
    r"^__pycache__/.*",
    r".*/__pycache__/.*",
    r".*\.pyc$",
    r".*\.png$",
    r".*\.svg$",
    r".*\.ico$",
    r".*\.desktop$",
    r".*\.service$",
    r".*\.rules$",
    r".*\.glade$",
    r".*\.bin$",
]
_WHITELIST_RE = [re.compile(p) for p in WHITELIST_PATTERNS]

EXTENSOES_ALVO = (
    ".py", ".sh", ".zsh", ".bash",
    ".md", ".yml", ".yaml", ".toml",
    ".cfg", ".ini", ".txt", ".csv",
)


def is_whitelisted(rel_path: str) -> bool:
    rel = rel_path.replace("\\", "/")
    return any(pat.search(rel) for pat in _WHITELIST_RE)


_IDENT_CHAR = re.compile(r"[A-Za-z0-9_]")


def _is_uppercase_snake_token(line: str, start: int, end: int) -> bool:
    i = start
    while i > 0 and _IDENT_CHAR.match(line[i - 1]):
        i -= 1
    j = end
    while j < len(line) and _IDENT_CHAR.match(line[j]):
        j += 1
    token = line[i:j]
    letras = [c for c in token if c.isalpha()]
    if not letras:
        return False
    return all(c.isupper() for c in letras)


def _esta_em_identificador_snake(line: str, start: int, end: int) -> bool:
    antes = line[start - 1] if start > 0 else ""
    depois = line[end] if end < len(line) else ""
    sep = {"_", ".", "-", "$", "{", "=", "/", "@"}
    depois2 = line[end + 1] if end + 1 < len(line) else ""
    if depois == "." and not _IDENT_CHAR.match(depois2 or " "):
        depois = ""
    if antes in sep or depois in sep:
        return True
    if antes in {'"', "'"} and start >= 2 and line[start - 2] == "=":
        return True
    if antes in {'"', "'"} and depois == antes:
        return True
    if depois == ":" and line[end + 1 : end + 2] == " " and line[:start].rstrip()[-1:] in {"", "{", ","}:
        return True
    prefix = line[:start].rstrip()
    for kw in ("def ", "class ", "alias ", "function ", "local "):
        if prefix.endswith(kw.strip()):
            return True
    return False


def _compila_pattern(errada: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?<![A-Za-z0-9_]){re.escape(errada)}(?![A-Za-z0-9_])",
        re.IGNORECASE,
    )


_PATTERNS: dict[str, re.Pattern[str]] = {e: _compila_pattern(e) for e in _CORRECOES}

_cache_alternancia: tuple[tuple[int, int], re.Pattern[str]] | None = None


def _como_arvore_de_prefixos(palavras: Iterable[str]) -> str:
    raiz: dict[str, Any] = {}
    for palavra in palavras:
        no = raiz
        for letra in palavra:
            no = no.setdefault(letra, {})
        no[""] = {}

    def escreve(no: dict[str, Any]) -> str:
        ramos = [re.escape(letra) + escreve(sub) for letra, sub in sorted(no.items()) if letra]
        if not ramos:
            return ""
        corpo = ramos[0] if len(ramos) == 1 else "(?:" + "|".join(ramos) + ")"
        return f"(?:{corpo})?" if "" in no else corpo

    return escreve(raiz)


def _alternancia() -> re.Pattern[str]:
    global _cache_alternancia
    chave = (id(_CORRECOES), len(_CORRECOES))
    if _cache_alternancia is not None and _cache_alternancia[0] == chave:
        return _cache_alternancia[1]
    pat = re.compile(
        r"(?<![A-Za-z0-9_])(?:"
        + _como_arvore_de_prefixos(_CORRECOES)
        + r")(?![A-Za-z0-9_])",
        re.IGNORECASE,
    )
    _cache_alternancia = (chave, pat)
    return pat


UNICODE_ALLOWED_RANGES: tuple[tuple[int, int], ...] = (
    (0x2190, 0x21FF),
    (0x2500, 0x257F),
    (0x2580, 0x259F),
    (0x25A0, 0x25FF),
)


def is_protected_codepoint(cp: int) -> bool:
    return any(lo <= cp <= hi for lo, hi in UNICODE_ALLOWED_RANGES)


def _linhas_markdown_codigo(linhas: list[str]) -> set[int]:
    dentro_fenced = False
    fence_set: set[int] = set()
    for idx, ln in enumerate(linhas):
        stripped = ln.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            fence_set.add(idx)
            dentro_fenced = not dentro_fenced
            continue
        if dentro_fenced:
            fence_set.add(idx)
    indent_set: set[int] = set()
    prev_vazia = True
    bloco_ativo = False
    for idx, ln in enumerate(linhas):
        if ln.strip() == "":
            prev_vazia = True
            bloco_ativo = False
            continue
        if prev_vazia and (ln.startswith("    ") or ln.startswith("\t")):
            bloco_ativo = True
        if bloco_ativo and (ln.startswith("    ") or ln.startswith("\t")):
            indent_set.add(idx)
        else:
            bloco_ativo = False
        prev_vazia = False
    return fence_set | indent_set


_INLINE_CODE_MD = re.compile(r"`[^`\n]+`")


def _mascara_inline_code_md(linha: str) -> str:
    def _sub(m: re.Match[str]) -> str:
        return " " * len(m.group())
    return _INLINE_CODE_MD.sub(_sub, linha)


def _mascara_chaves_da_fstring(literal: str) -> str:
    i = 0
    while i < len(literal) and literal[i] not in "'\"":
        i += 1
    prefixo = literal[:i].lower()
    if "f" not in prefixo or i >= len(literal):
        return literal
    aspas = literal[i : i + 3] if literal[i : i + 3] in ('"""', "'''") else literal[i]
    ini = i + len(aspas)
    fim = len(literal) - len(aspas)
    if fim < ini:
        return literal
    cru = "r" in prefixo
    saida = list(literal)

    def apagar(a: int, b: int) -> None:
        for k in range(a, b):
            if saida[k] != "\n":
                saida[k] = " "

    def string_de_dentro(j: int) -> int:
        comeco = j
        while comeco > 0 and j - comeco < 2 and literal[comeco - 1] in "rRbBuUfF":
            comeco -= 1
        if comeco > 0 and (literal[comeco - 1].isalnum() or literal[comeco - 1] == "_"):
            comeco = j
        q = literal[j : j + 3] if literal[j : j + 3] in ('"""', "'''") else literal[j]
        k = j + len(q)
        while k < fim and not literal.startswith(q, k):
            k += 2 if literal[k] == "\\" else 1
        fechou = k < fim
        k = min(k + len(q), fim)
        if "f" in literal[comeco:j].lower():
            saida[comeco:k] = _mascara_chaves_da_fstring(literal[comeco:k])
        else:
            apagar(comeco, j + len(q))
            if fechou:
                apagar(k - len(q), k)
        return k

    def especificacao(j: int) -> int:
        k = j
        while k < fim:
            if literal[k] == "{":
                apagar(k, k + 1)
                k = campo(k + 1)
                continue
            if literal[k] == "}":
                apagar(k, k + 1)
                return k + 1
            k += 1
        return fim

    def campo(j: int) -> int:
        profundidade = 0
        codigo = j
        k = j
        while k < fim:
            c = literal[k]
            if c in "'\"":
                apagar(codigo, k)
                k = codigo = string_de_dentro(k)
                continue
            if c in "([{":
                profundidade += 1
            elif c in ")]" or (c == "}" and profundidade > 0):
                profundidade -= 1
            elif c == "}":
                apagar(codigo, k + 1)
                return k + 1
            elif c == ":" and profundidade == 0:
                apagar(codigo, k + 1)
                return especificacao(k + 1)
            k += 1
        apagar(codigo, fim)
        return fim

    apagar(0, ini)
    apagar(fim, len(literal))
    k = ini
    while k < fim:
        c = literal[k]
        if c == "\\" and not cru:
            if literal[k + 1 : k + 3] == "N{":
                fecha = literal.find("}", k + 3, fim)
                k = fim if fecha < 0 else fecha + 1
            else:
                k += 2
            continue
        if c == "{" and literal[k + 1 : k + 2] != "{":
            apagar(k, k + 1)
            k = campo(k + 1)
            continue
        if c in "{}" and literal[k + 1 : k + 2] == c:
            apagar(k + 1, k + 2)
            k += 2
            continue
        k += 1
    return "".join(saida)


def _sobrepor(
    mascarado: list[str], linhas: list[str], inicio: tuple[int, int], texto: str
) -> None:
    lin_ini, col_ini = inicio
    for k, pedaco in enumerate(texto.split("\n")):
        i = lin_ini - 1 + k
        if not 0 <= i < len(linhas):
            continue
        comeco = col_ini if k == 0 else 0
        fim = min(comeco + len(pedaco), len(linhas[i]))
        mascarado[i] = (
            mascarado[i][:comeco] + pedaco[: fim - comeco] + mascarado[i][fim:]
        )


def _mascara_codigo_python(conteudo: str, linhas: list[str]) -> list[str]:
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(conteudo).readline))
    except (tokenize.TokenError, SyntaxError, IndentationError, ValueError):
        return linhas

    tipos_texto = {tokenize.COMMENT, tokenize.STRING}
    fstring_middle = getattr(tokenize, "FSTRING_MIDDLE", None)
    if fstring_middle is not None:
        tipos_texto.add(fstring_middle)

    mascarado = [" " * len(linha) for linha in linhas]
    for tok in tokens:
        if tok.type not in tipos_texto:
            continue
        if fstring_middle is None and tok.type == tokenize.STRING:
            so_texto = _mascara_chaves_da_fstring(tok.string)
            if so_texto is not tok.string:
                _sobrepor(mascarado, linhas, tok.start, so_texto)
                continue
        (lin_ini, col_ini), (lin_fim, col_fim) = tok.start, tok.end
        for n in range(lin_ini, lin_fim + 1):
            i = n - 1
            if not 0 <= i < len(linhas):
                continue
            original = linhas[i]
            inicio = col_ini if n == lin_ini else 0
            fim = col_fim if n == lin_fim else len(original)
            fim = min(fim, len(original))
            mascarado[i] = (
                mascarado[i][:inicio]
                + original[inicio:fim]
                + mascarado[i][fim:]
            )
        if tok.type == tokenize.STRING:
            _apaga_as_aspas_da_string(mascarado, tok.string, tok.start, tok.end)
    for trechos in _strings_emendadas(tokens):
        _apaga_os_nomes_do_css(mascarado, trechos)
    return mascarado


_COMENTARIO_DO_CSS = re.compile(r"/\*.*?(?:\*/|\Z)", re.DOTALL)
_REGRA_DE_ARROBA = re.compile(
    r"@(?:-[a-z]+-)?(?:container|counter-style|keyframes|layer|property|scope|view-transition)\b([^{};\n]*)(?=[{;])")
_ID_DO_SELETOR = re.compile(r"#[\w-]+(?=[^{};\n]*\{)")
_DECLARACAO = re.compile(
    r"(?<=[{;}])(?:\s|\\n)*(-*[a-z][a-z-]*)\s*:((?:\\?\"[^\"{}]*\"|\\?'[^'{}]*'|[^;{}\"'])*)")
_TEXTO_ENTRE_ASPAS = re.compile(r"""(["']).*?\1""", re.DOTALL)
_PROPRIEDADE_SEM_TEXTO = re.compile(r"grid|-?[a-z]+(?:-[a-z]+)+")


def _strings_emendadas(tokens: list[Any]) -> list[list[tuple[tuple[int, int], tuple[int, int]]]]:
    grupos: list[list[tuple[tuple[int, int], tuple[int, int]]]] = [[]]
    abertas, inicio = 0, (0, 0)
    for tok in tokens:
        nome = tokenize.tok_name[tok.type]
        if nome == "FSTRING_START":
            inicio = inicio if abertas else tok.start
            abertas += 1
        elif nome == "FSTRING_END":
            abertas -= 1
            if not abertas:
                grupos[-1].append((inicio, tok.end))
        elif not abertas and nome == "STRING":
            grupos[-1].append((tok.start, tok.end))
        elif not abertas and nome not in ("NL", "COMMENT") and grupos[-1]:
            grupos.append([])
    return grupos


def _apaga_os_nomes_do_css(mascarado: list[str], trechos: list[tuple[tuple[int, int], tuple[int, int]]]) -> None:
    texto, lugares = "", []
    for (lin_ini, col_ini), (lin_fim, col_fim) in trechos:
        for i in range(lin_ini - 1, min(lin_fim, len(mascarado))):
            de = col_ini if i == lin_ini - 1 else 0
            pedaco = mascarado[i][de:col_fim if i == lin_fim - 1 else None] + ("" if i == lin_fim - 1 else "\n")
            lugares += [(i, de + k) for k in range(len(pedaco))]
            texto += pedaco
    if "{" not in texto and "@" not in texto:
        return
    texto = _COMENTARIO_DO_CSS.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), texto)
    nomes = [m.span(1) for m in _REGRA_DE_ARROBA.finditer(texto)] + [m.span() for m in _ID_DO_SELETOR.finditer(texto)]
    for m in _DECLARACAO.finditer(texto):
        if texto.count("{", 0, m.start(1)) <= texto.count("}", 0, m.start(1)):
            continue
        lidos = [] if _PROPRIEDADE_SEM_TEXTO.fullmatch(m[1]) else [
            a.span() for a in _TEXTO_ENTRE_ASPAS.finditer(texto, *m.span(2))]
        de = m.start(2)
        for a, b in [*lidos, (m.end(2), m.end(2))]:
            nomes.append((de, a))
            de = b
    for de, ate in nomes:
        for k in range(de, ate):
            i, coluna = lugares[k]
            if not texto[k].isspace():
                mascarado[i] = mascarado[i][:coluna] + " " + mascarado[i][coluna + 1:]


def _apaga_as_aspas_da_string(
    mascarado: list[str], texto: str, inicio: tuple[int, int], fim: tuple[int, int]
) -> None:
    prefixo = len(texto) - len(texto.lstrip("rbuRBUfF"))
    aspas = 3 if texto[prefixo:prefixo + 3] in ('"""', "'''") else 1
    (lin_ini, col_ini), (lin_fim, col_fim) = inicio, fim
    for i, de, ate in ((lin_ini - 1, col_ini, col_ini + prefixo + aspas), (lin_fim - 1, col_fim - aspas, col_fim)):
        if 0 <= i < len(mascarado):
            mascarado[i] = mascarado[i][:de] + " " * (ate - de) + mascarado[i][ate:]


_NOME_INTERNO = re.compile(r"""(["'])[^"'\s]+\1|[\w-]+=\\?["'][^"'\s]*|(?<=")[a-z]+(?=\|)|:[a-z]+\b|`[^`]+`""")


LISTA_DAS_LINGUAS = "docs/data/linguas.toml"
MENOR_FRASE_DE_OUTRA_LINGUA = 12


_DOCUMENTOS: dict[Path, tuple[dict[str, Any], dict[str, str]]] = {}
_LINHA_DAS_LINGUAS = re.compile(r"\[[^\]]+\]\([^)]+\)(?: · \[[^\]]+\]\([^)]+\))+")
_BLOCO_DA_LINGUA = re.compile(r"<!-- lingua: (\w+)")
_ATE_O_PORTUGUES = re.compile(r'(?:"(?:[^"]|"")*"|[^,"]*),(?:"(?:[^"]|"")*"|[^,"]*)')


def so_o_portugues(rel: str, linhas: list[str], raiz: Path) -> list[str]:
    de_outra_lingua(raiz)
    docs, nomes = _DOCUMENTOS.get(raiz, ({}, {}))
    siglas = docs.get("linguas", [])
    if any(rel == f"{original.removesuffix('.md')}.{sigla}.md" for original in docs.get("ao_lado", [])
           for sigla in siglas):
        return [""] * len(linhas)
    if rel in docs.get("em_colunas", []):
        return [achado.group() if (achado := _ATE_O_PORTUGUES.match(linha)) else linha for linha in linhas]
    if rel in docs.get("em_linhas", []):
        prefixos = tuple(f"{nomes[sigla]}: " for sigla in siglas)
        return ["" if linha.strip().startswith(prefixos) else
                linha.split(" · ")[0] if linha.count(" · ") == len(siglas) else linha for linha in linhas]
    if rel not in (*docs.get("ao_lado", []), *docs.get("em_blocos", [])):
        return linhas
    ficam, lingua = [], "pt"
    for numero, linha in enumerate(linhas):
        if bloco := _BLOCO_DA_LINGUA.match(linha):
            lingua = bloco.group(1)
        ficam.append("" if lingua != "pt" or (not numero and _LINHA_DAS_LINGUAS.match(linha)) else linha)
    return ficam


@cache
def de_outra_lingua(raiz: Path) -> tuple[re.Pattern[str] | None, re.Pattern[str] | None]:
    arquivo = raiz / LISTA_DAS_LINGUAS
    if not arquivo.is_file():
        return None, None
    try:
        import tomllib
    except ModuleNotFoundError:
        import tomli as tomllib  # type: ignore[no-redef]

    conf = tomllib.loads(arquivo.read_text(encoding="utf-8"))
    _DOCUMENTOS[raiz] = (conf.get("documentos", {}), {lingua["sigla"]: lingua["nome"] for lingua in conf["lingua"]})
    pastas = [re.escape(pasta).replace(re.escape("{lingua}"), "[^/]+") for pasta in conf["pastas"]]
    onde_pode = re.compile("^(?:" + "|".join([re.escape(LISTA_DAS_LINGUAS), *pastas]) + ")")
    frases = {lingua["nome"] for lingua in conf["lingua"] if lingua["sigla"] != conf["partida"]}
    leitor = Path(__file__).resolve().with_name("linguas.py")
    if leitor.is_file():
        sys.path.insert(0, str(leitor.parent))
        import linguas

        for po in sorted((raiz / "po").glob("*.po")):
            for entrada in linguas.ler_po(po.read_text(encoding="utf-8"))[1]:
                frases.update(forma for forma in entrada.msgstr
                              if forma not in (entrada.msgid, entrada.plural) and " " in forma.strip()
                              and len(forma) >= MENOR_FRASE_DE_OUTRA_LINGUA)
    if not frases:
        return onde_pode, None
    return onde_pode, re.compile(_como_arvore_de_prefixos(frases).join((r"(?<![^\W_])(?:", r")(?![^\W_])")))


def frases_de_outra_lingua(rel: str, linhas: list[str], raiz: Path) -> list[tuple[int, str, str, str]]:
    onde_pode, frases = de_outra_lingua(raiz)
    if frases is None or onde_pode is None or onde_pode.match(rel):
        return []
    return [(numero, achado.group(), "frase de outra língua: o lugar dela é o arquivo da língua, em po/",
             linha.strip())
            for numero, linha in enumerate(linhas, 1) if "noqa-acento" not in linha
            for achado in frases.finditer(linha)]


def checar_arquivo(path: Path, raiz: Path) -> list[tuple[int, str, str, str]]:
    rel, conteudo = _ler(path, raiz)
    return frases_de_outra_lingua(rel, so_o_portugues(rel, conteudo.splitlines(), raiz), raiz) + [
        (idx + 1, errada, correta, texto.strip()) for idx, _ini, errada, correta, texto in _achados(path, raiz)]


def _na_caixa_de(errada: str, correta: str) -> str:
    if len(errada) > 1 and errada.isupper():
        return correta.upper()
    return correta[:1].upper() + correta[1:] if errada[:1].isupper() else correta


_SO_PROSA = re.compile(r"\s*(#|(- )?(name|description)\s*[:=])")


def _em_prosa(path: Path, linha: str, ini: int) -> bool:
    if path.suffix.lower() in (".md", ".py", ".txt"):
        return True
    return bool(_SO_PROSA.match(linha)) or " #" in linha[:ini]


def gravar(path: Path, raiz: Path) -> int:
    achados = [a for a in _achados(path, raiz) if _em_prosa(path, a[4], a[1])]
    if not achados:
        return 0
    linhas = path.read_text(encoding="utf-8").splitlines(keepends=True)
    for idx, ini, errada, correta, _texto in sorted(achados, key=lambda a: (a[0], -a[1])):
        linhas[idx] = linhas[idx][:ini] + _na_caixa_de(errada, correta) + linhas[idx][ini + len(errada):]
    path.write_text("".join(linhas), encoding="utf-8")
    return len(achados)


def _ler(path: Path, raiz: Path) -> tuple[str, str]:
    try:
        rel = path.resolve().relative_to(raiz).as_posix()
    except ValueError:
        rel = path.as_posix()
    if is_whitelisted(rel) or path.suffix.lower() not in EXTENSOES_ALVO:
        return rel, ""
    try:
        return rel, path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return rel, ""


def _achados(path: Path, raiz: Path) -> list[tuple[int, int, str, str, str]]:
    rel, conteudo = _ler(path, raiz)
    linhas = so_o_portugues(rel, conteudo.splitlines(), raiz)
    pular_idx: set[int] = set()
    eh_markdown = path.suffix.lower() == ".md"
    if eh_markdown:
        pular_idx = _linhas_markdown_codigo(linhas)
    eh_python = path.suffix.lower() == ".py"
    linhas_texto = _mascara_codigo_python(conteudo, linhas) if eh_python else linhas

    violacoes: list[tuple[int, int, str, str, str]] = []
    alternancia = _alternancia()
    for idx, linha in enumerate(linhas):
        if idx in pular_idx:
            continue
        if "noqa-acento" in linha or "noqa: acentuacao" in linha:
            continue
        if eh_markdown:
            linha_busca = _mascara_inline_code_md(linha)
        elif eh_python:
            linha_busca = linhas_texto[idx]
        else:
            linha_busca = linha
        internos = [] if eh_markdown else [m.span() for m in _NOME_INTERNO.finditer(linha)]
        for m in alternancia.finditer(linha_busca):
            if any(a <= m.start() < b for a, b in internos):
                continue
            correta = _CORRECOES.get(m.group().lower())
            if correta is None:
                continue
            if _is_uppercase_snake_token(linha_busca, m.start(), m.end()):
                continue
            if _esta_em_identificador_snake(linha_busca, m.start(), m.end()):
                continue
            if m.group().lower() == correta.lower():
                continue
            violacoes.append((idx, m.start(), m.group(), correta, linha))
    return violacoes


def listar_arquivos_git(raiz: Path) -> list[Path]:
    try:
        out = subprocess.check_output(
            [
                "git",
                "ls-files",
                "-z",
                "--cached",
                "--others",
                "--exclude-standard",
            ],
            cwd=str(raiz),
            text=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return []
    arquivos: list[Path] = []
    vistos: set[Path] = set()
    for nome in out.split("\x00"):
        if not nome:
            continue
        p = raiz / nome
        if p in vistos:
            continue
        if p.is_file() and p.suffix.lower() in EXTENSOES_ALVO:
            vistos.add(p)
            arquivos.append(p)
    return arquivos


def descobrir_raiz() -> Path:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--show-toplevel"], text=True
        ).strip()
        return Path(out)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return Path.cwd()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument(
        "--all",
        action="store_true",
        help="Varre todo o repo via git ls-files",
    )
    grp.add_argument(
        "--check-file",
        metavar="PATH",
        nargs="+",
        help="Varre um ou mais arquivos (modo pre-commit)",
    )
    grp.add_argument(
        "--show-whitelist",
        action="store_true",
        help="Imprime a whitelist de paths e sai",
    )
    parser.add_argument("--gravar", action="store_true", help="Grava a palavra acentuada no arquivo")
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="Arquivos a varrer (padrão: --all se omitido e sem --check-file)",
    )
    args = parser.parse_args()

    if args.show_whitelist:
        for p in WHITELIST_PATTERNS:
            print(p)
        return 0

    raiz = descobrir_raiz()

    recebidos: list[Path] = [Path(p) for p in (args.check_file or [])]
    recebidos.extend(args.paths)

    if args.all or not recebidos:
        alvos = listar_arquivos_git(raiz)
    else:
        alvos = []
        for recebido in recebidos:
            if recebido.is_dir():
                for ext in EXTENSOES_ALVO:
                    alvos.extend(recebido.rglob(f"*{ext}"))
            else:
                alvos.append(recebido)

    total = 0
    for arq in alvos:
        if args.gravar and (feitas := gravar(arq, raiz)):
            print(f"{arq}: {feitas} palavra(s) acentuada(s)")
        viols = checar_arquivo(arq, raiz)
        for linha, errada, correta, _texto in viols:
            try:
                rel = arq.resolve().relative_to(raiz)
            except ValueError:
                rel = arq
            print(f"{rel}:{linha}:{errada} -> sugest{AT}o {correta}")
            total += 1

    if total:
        msg = (
            f"\n{total} viola{CC}{AT}o(es) de acentua{CC}{AT}o "
            "PT-BR encontrada(s)."
        )
        print(msg, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
