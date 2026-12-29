from __future__ import annotations

import contextlib
import dataclasses
import fcntl
import importlib
import os
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from hefesto_dualsense4unix.app.actions import atualizador as at
from hefesto_dualsense4unix.app.actions import versao_ao_abrir as va
from hefesto_dualsense4unix.app.actions.troca_no_fim_do_jogo import (
    PRAZO_DA_VIGIA_S,
    UNIT_DO_DAEMON,
    esperar,
    troca_pendente,
)
from hefesto_dualsense4unix.app.fala_do_mapa import formata_pt_br
from hefesto_dualsense4unix.core.taxa_do_laco import DEFAULT_POLL_HZ
from hefesto_dualsense4unix.utils.marca_do_parar import marca_do_parar

CAMPO = "prova"
TRAVA = "prova-da-versao.trava"
MELHOR_OU_IGUAL = "melhor ou igual"
PIOR = "pior"
NAO_MEDIDO = "não medido"
NAO_SUBIU = "não subiu"

JANELA_S = 600.0
PASSO_S = 10.0
FOLGA_DA_SUBIDA_S = 120.0
MUDO_S = 60.0
PRAZO_DA_PROVA_S = 2 * 3600.0
PRAZO_DA_PERGUNTA_S = 3.0
VEZES_A_BASE = 2.0
TIQUES_POR_MINUTO = 60 * DEFAULT_POLL_HZ
TIQUES_DA_BASE = 5 * TIQUES_POR_MINUTO
ESPERA_DA_CARGA_S = 10.0
ESPERA_DO_AVANCO_S = 120.0
PASSO_DA_CARGA_S = 0.2
_PACOTE = "hefesto_dualsense4unix"
O_QUE_A_PROVA_USA = tuple(f"{_PACOTE}.{nome}" for nome in (
    "app.actions.pecas_do_atualizador", "app.actions.recarga_do_install", "app.ipc_bridge",
    "cli.cmd_doctor", "integrations.ambiente_do_jogo", "integrations.fora_do_servico",
    "integrations.hidraw_broker_client", "integrations.uhid_gamepad", "mods.instalador",
    "utils.leitura_do_diario", "utils.session", "utils.systemctl_do_usuario"))

PASSAGEIROS = (at.ATUALIZACAO_RODANDO, at.HA_JOGO_ABERTO, va.JOGO_ABERTO, va.INSTALL_EM_CURSO)
NIVEIS_DE_ERRO = ("error", "critical")
PROPRIEDADES = ("ActiveState", "Result", "NRestarts", "ActiveEnterTimestampMonotonic")
CONTADORES = {
    "tiques": ("poll.tique.medidos",),
    "estouros": ("poll.tique.estouros",),
    "paradas": ("poll.laco.lentas", "poll.pool.lentas"),
    "nascimentos": ("vpad.nascimentos",),
}
POR_MINUTO = ("paradas", "nascimentos")


@dataclass(frozen=True)
class Servico:
    estado: str
    resultado: str = ""
    voltas: int = 0
    subida: str = ""
    vida_s: float = 0.0

    @property
    def de_pe(self) -> bool:
        return self.estado == "active"

    @property
    def caido(self) -> bool:
        return self.estado in ("failed", "activating") or (
            not self.de_pe and self.resultado not in ("", "success"))


def _inteiro(texto: str | None) -> int:
    return int(texto) if texto and texto.isdigit() else 0


def ler_o_servico(perguntar: Callable[..., Any] | None = None) -> Servico | None:
    from hefesto_dualsense4unix.integrations import fora_do_servico
    from hefesto_dualsense4unix.utils.systemctl_do_usuario import systemctl_do_usuario

    if perguntar is None and fora_do_servico._a_suite_esta_rodando():
        return None
    try:
        feito = (perguntar or systemctl_do_usuario)(
            ["show", UNIT_DO_DAEMON, f"--property={','.join(PROPRIEDADES)}"],
            prazo=PRAZO_DA_PERGUNTA_S)
    except (OSError, subprocess.SubprocessError):
        return None
    campos = dict(linha.split("=", 1) for linha in feito.stdout.splitlines() if "=" in linha)
    if not campos.get("ActiveState"):
        return None
    subida = _inteiro(campos.get("ActiveEnterTimestampMonotonic"))
    return Servico(campos["ActiveState"], campos.get("Result", ""),
                   _inteiro(campos.get("NRestarts")), str(subida or ""),
                   max(time.monotonic() - subida / 1e6, 0.0) if subida else 0.0)


def ler_o_estado() -> dict[str, Any] | None:
    from hefesto_dualsense4unix.app import ipc_bridge

    atendeu, estado = ipc_bridge._safe_call(
        "daemon.state_full", {"entradas": False, "saude": False}, timeout=PRAZO_DA_PERGUNTA_S)
    return estado if atendeu and isinstance(estado, dict) else None


def contar_os_erros(ate: str = "") -> int | None:
    from hefesto_dualsense4unix.utils.leitura_do_diario import ler_o_diario
    from hefesto_dualsense4unix.utils.logging_config import caminho_do_registro

    try:
        linhas = ler_o_diario(caminho_do_registro(), ate)
    except OSError:
        return None
    return sum(linha.vezes for linha in linhas if linha.nivel in NIVEIS_DE_ERRO)


def _install_a_caminho() -> bool:
    linhas = va._linhas_da_nota()
    return bool(linhas) and not va._motivo_da_nota(linhas or [])


def troca_em_curso() -> bool:
    return at.em_curso() or va._install_em_curso() or _install_a_caminho() or troca_pendente()


@dataclass(frozen=True)
class Maquina:
    servico: Callable[[], Servico | None] = ler_o_servico
    estado: Callable[[], dict[str, Any] | None] = ler_o_estado
    erros: Callable[[str], int | None] = contar_os_erros
    trocando: Callable[[], bool] = troca_em_curso
    parado: Callable[[], bool] = lambda: marca_do_parar().exists()
    relogio: Callable[[], float] = time.monotonic
    dormir: Callable[[float], None] = time.sleep


def _somas(estado: dict[str, Any] | None) -> dict[str, int]:
    contadores = (estado or {}).get("counters")
    contadores = contadores if isinstance(contadores, dict) else {}
    return {nome: sum(v for v in map(contadores.get, chaves) if isinstance(v, int))
            for nome, chaves in CONTADORES.items()}


def _por_minuto(vezes: int, minutos: float) -> float:
    from hefesto_dualsense4unix.cli.cmd_doctor import _VIDA_MINIMA_DA_TAXA_MIN

    return round(vezes / max(minutos, _VIDA_MINIMA_DA_TAXA_MIN), 4)


def _taxas(somas: dict[str, int], minimo: int) -> dict[str, float]:
    if somas["tiques"] < minimo:
        return {}
    minutos = somas["tiques"] / TIQUES_POR_MINUTO
    return {"estouros": round(somas["estouros"] / somas["tiques"], 4),
            **{nome: round(somas[nome] / minutos, 4) for nome in POR_MINUTO}}


def linha_de_base(maquina: Maquina | None = None) -> dict[str, Any]:
    maquina = maquina or Maquina()
    servico = maquina.servico()
    if servico is None or not servico.de_pe:
        return {"de_pe": False, "subida": servico.subida if servico else "", "taxas": {}}
    minutos = servico.vida_s / 60
    return {"de_pe": True, "subida": servico.subida, "voltas": servico.voltas,
            "minutos": round(minutos, 1), "taxas": _taxas(_somas(maquina.estado()), TIQUES_DA_BASE)}


def _julgada(veredito: str, motivo: str = "", **mais: Any) -> dict[str, Any]:
    return {"veredito": veredito, "motivo": motivo, "em": time.time(), **mais}


def a_prova_nova(canal: str, pede: str, *,
                 base: Callable[[], dict[str, Any]] = linha_de_base) -> dict[str, Any]:
    if canal != at.CANAL_PUBLICADO:
        return _julgada(NAO_MEDIDO, f"o canal {canal} não volta à versão anterior")
    if not pede:
        return _julgada(NAO_MEDIDO, "a troca não mexeu no serviço")
    return {"veredito": "", "base": base()}


def pendente(registro: dict[str, Any]) -> bool:
    prova = registro.get(CAMPO)
    return isinstance(prova, dict) and not prova.get("veredito") \
        and isinstance(prova.get("base"), dict)


def _ainda_e_esta(registro: dict[str, Any]) -> bool:
    atual = va.ler_a_anterior()
    return all(atual.get(chave) == registro.get(chave) for chave in ("alvo", "em"))


@dataclass
class _Conta:
    somas: dict[str, int] = field(default_factory=lambda: dict.fromkeys(CONTADORES, 0))
    com_controle_s: float = 0.0
    antes: tuple[float, str, dict[str, int]] | None = None

    def somar(self, agora: float, subida: str, estado: dict[str, Any]) -> None:
        controles = estado.get("controllers")
        if not any(isinstance(c, dict) and c.get("connected")
                   for c in (controles if isinstance(controles, list) else [])):
            self.antes = None
            return
        somas = _somas(estado)
        if self.antes is not None and self.antes[1] == subida:
            self.com_controle_s += agora - self.antes[0]
            for nome, valor in somas.items():
                self.somas[nome] += max(valor - self.antes[2][nome], 0)
        self.antes = (agora, subida, somas)


def _sem_subir(base: dict[str, Any], servico: Servico | None) -> dict[str, Any]:
    if servico is None:
        return _julgada(NAO_MEDIDO, "o serviço não se lê")
    if servico.de_pe:
        return _julgada(NAO_MEDIDO, "o serviço ainda roda a versão de antes")
    if servico.caido:
        return _julgada(NAO_SUBIU, f"o serviço ficou em {servico.estado}",
                        forte=bool(base.get("de_pe")))
    return _julgada(NAO_MEDIDO, "o serviço está parado")


def _esperar_a_subida(registro: dict[str, Any], maquina: Maquina) -> dict[str, Any] | None:
    base = registro[CAMPO]["base"]
    inicio = maquina.relogio()
    quieto: float | None = None
    while (agora := maquina.relogio()) - inicio < PRAZO_DA_VIGIA_S:
        if not _ainda_e_esta(registro):
            return None
        if maquina.trocando():
            quieto = None
        elif maquina.parado():
            return _julgada(NAO_MEDIDO, "o serviço está parado a pedido")
        else:
            servico = maquina.servico()
            if servico is not None and servico.de_pe and servico.subida != base.get("subida"):
                return _olhar(registro, maquina)
            quieto = agora if quieto is None else quieto
            if agora - quieto >= FOLGA_DA_SUBIDA_S:
                return _sem_subir(base, servico)
        maquina.dormir(PASSO_S)
    return _julgada(NAO_MEDIDO, "a troca não terminou no prazo")


def _responde(estado: dict[str, Any] | None) -> bool:
    if estado is None:
        return False
    contadores = estado.get("counters")
    ultimo = contadores.get("poll.tique.ultimo_ms") if isinstance(contadores, dict) else None
    return not isinstance(ultimo, int) or time.time() - ultimo / 1000 < MUDO_S


def _olhar(registro: dict[str, Any], maquina: Maquina) -> dict[str, Any] | None:
    conta = _Conta()
    inicio = maquina.relogio()
    caido: float | None = None
    mudo: float | None = None
    vida_s = 0.0
    while conta.com_controle_s < JANELA_S \
            and (agora := maquina.relogio()) - inicio < PRAZO_DA_PROVA_S:
        if not _ainda_e_esta(registro):
            return None
        servico = None if maquina.trocando() else maquina.servico()
        if servico is None:
            caido = mudo = conta.antes = None
        elif servico.voltas:
            return _julgada(PIOR, "o serviço reiniciou sozinho", forte=True, voltas=servico.voltas)
        elif not servico.de_pe:
            mudo = conta.antes = None
            caido = agora if caido is None else caido
            if maquina.parado():
                return _julgada(NAO_MEDIDO, "o serviço está parado a pedido")
            if agora - caido >= FOLGA_DA_SUBIDA_S:
                return _julgada(PIOR, "o serviço caiu e não voltou", forte=True) \
                    if servico.caido else _julgada(NAO_MEDIDO, "o serviço está parado")
        else:
            caido, vida_s = None, servico.vida_s
            estado = maquina.estado()
            if estado is not None and _responde(estado):
                mudo = None
                conta.somar(agora, servico.subida, estado)
            else:
                conta.antes = None
                mudo = agora if mudo is None else mudo
                if agora - mudo >= MUDO_S:
                    return _julgada(PIOR, "o laço do serviço parou", forte=True)
        maquina.dormir(PASSO_S)
    return _comparar(registro, conta, maquina, vida_s)


def _comparar(registro: dict[str, Any], conta: _Conta, maquina: Maquina,
              vida_s: float) -> dict[str, Any]:
    from hefesto_dualsense4unix.cli import cmd_doctor

    minutos = conta.com_controle_s / 60
    com_controle: dict[str, Any] = {"com_controle_min": round(minutos, 1)}
    if conta.com_controle_s < JANELA_S:
        return _julgada(NAO_MEDIDO, "sem dez minutos de controle ligado", **com_controle)
    base = registro[CAMPO]["base"]
    antes = dict(base.get("taxas") or {})
    agora = _taxas(conta.somas, cmd_doctor._TIQUES_PARA_JULGAR)
    if not antes or not agora:
        return _julgada(NAO_MEDIDO, "sem os contadores do serviço", taxas=agora, **com_controle)
    ate = datetime.fromtimestamp(float(registro.get("em") or 0)).isoformat()
    for taxas, erros, vida_min in ((antes, maquina.erros(ate), float(base.get("minutos") or 0)),
                                   (agora, maquina.erros(""), vida_s / 60)):
        if erros is not None:
            taxas["erros"] = _por_minuto(erros, vida_min)
    pisos = {"estouros": cmd_doctor._ESTOURO_DO_TIQUE_QUE_AVISA}
    piores = [nome for nome, taxa in agora.items() if nome in antes
              and taxa >= pisos.get(nome, cmd_doctor._PARADAS_POR_MINUTO_QUE_AVISAM)
              and taxa > VEZES_A_BASE * antes[nome]]
    mais: dict[str, Any] = {"taxas": agora, "taxas_de_antes": antes, **com_controle}
    if piores:
        return _julgada(PIOR, f"piorou aos poucos: {', '.join(piores)}", forte=False, **mais)
    return _julgada(MELHOR_OU_IGUAL, **mais)


def frase(registro: dict[str, Any]) -> str:
    if pendente(registro):
        return "a prova da versão está em curso"
    prova = registro.get(CAMPO)
    if not isinstance(prova, dict):
        return f"{NAO_MEDIDO}: " + ("a versão de antes não guardava a linha de base"
                                    if registro else "sem versão anterior guardada")
    minutos = prova.get("com_controle_min")
    return "".join((
        str(prova.get("veredito")),
        f": {prova['motivo']}" if prova.get("motivo") else "",
        f" ({formata_pt_br(minutos)} min com controle ligado)" if minutos is not None else ""))


def _gravar(registro: dict[str, Any], prova: dict[str, Any]) -> bool:
    if not _ainda_e_esta(registro):
        return False
    julgado = {**registro, CAMPO: {**prova, "base": registro[CAMPO]["base"]}}
    at._gravar_json(va._arquivo_da_anterior(), julgado)
    at._anotar(f"hefesto: a prova da versão {registro.get('para')}: {frase(julgado)}")
    return True


def _a_trava() -> int | None:
    try:
        fd = os.open(at._runtime() / TRAVA, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as erro:
        at._anotar(f"a trava da prova da versão não abre: {erro}")
        return None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


def _esperar_o_avanco(alvo: str, maquina: Maquina) -> None:
    inicio = maquina.relogio()
    while alvo and va.ler_a_anterior().get("alvo") != alvo \
            and maquina.relogio() - inicio < ESPERA_DO_AVANCO_S:
        maquina.dormir(PASSO_DA_CARGA_S)


def provar(maquina: Maquina | None = None, *, alvo: str = "") -> bool:
    trava = _a_trava()
    if trava is None:
        return False
    try:
        _esperar_o_avanco(alvo, maquina or Maquina())
        while pendente(registro := va.ler_a_anterior()):
            prova = _esperar_a_subida(registro, maquina or Maquina())
            if prova is not None:
                _gravar(registro, prova)
        return True
    finally:
        os.close(trava)


def pede_a_volta(registro: dict[str, Any]) -> bool:
    prova = registro.get(CAMPO)
    return isinstance(prova, dict) and prova.get("forte") is True and "volta" not in prova \
        and bool(prova["base"].get("de_pe"))


def _tentar_a_volta(voltar: Callable[[str], str]) -> list[str]:
    registro = va.ler_a_anterior()
    if not pede_a_volta(registro):
        return []
    motivo = voltar(va.PECA_DO_HEFESTO)
    if motivo in PASSAGEIROS:
        return []
    if motivo:
        at._anotar(f"hefesto: a volta sozinha parou: {motivo}")
        if _ainda_e_esta(registro):
            at._gravar_json(va._arquivo_da_anterior(), {
                **registro, CAMPO: {**registro[CAMPO], "volta": motivo}})
        return []
    at._anotar(f"hefesto: a versão {registro.get('para')} saiu sozinha: "
               f"{registro[CAMPO]['motivo']}")
    return [va.PECA_DO_HEFESTO]


def voltar_sozinho(maquina: Maquina | None = None, *,
                   voltar: Callable[[str], str] = at.voltar,
                   jogo_aberto: Callable[[], bool] = at._jogo_aberto) -> None:
    maquina = maquina or Maquina()
    esperar(jogo_aberto=jogo_aberto, aplicar_os=lambda _itens: _tentar_a_volta(voltar),
            relogio=maquina.relogio, dormir=maquina.dormir, travar=_a_trava,
            pendente=lambda: pede_a_volta(va.ler_a_anterior()),
            colher=lambda: (va.PECA_DO_HEFESTO,))


def _esperar_a_carga(dormir: Callable[[float], None]) -> None:
    for _ in range(round(ESPERA_DA_CARGA_S / PASSO_DA_CARGA_S)):
        if at.em_curso(trava=TRAVA):
            return
        dormir(PASSO_DA_CARGA_S)


def soltar(alvo: str = "", *, abrir: Callable[..., Any] | None = None,
           dormir: Callable[[float], None] = time.sleep) -> bool:
    from hefesto_dualsense4unix.integrations import fora_do_servico
    from hefesto_dualsense4unix.integrations.ambiente_do_jogo import ambiente_limpo

    registro = va.ler_a_anterior()
    if not (alvo or pendente(registro) or pede_a_volta(registro)):
        return False
    if abrir is None and va._a_suite_esta_rodando():
        return False
    contexto = fora_do_servico.contexto_atual()
    with contextlib.suppress(OSError):
        (abrir or fora_do_servico.abrir)(
            [sys.executable, "-m", at.MODULO, at.PEDIDO_DE_PROVAR, *([alvo] if alvo else [])],
            env=ambiente_limpo(os.environ), aplicativo="prova-da-versao",
            contexto=dataclasses.replace(
                contexto, herdaria=contexto.herdaria or "a prova vive depois de quem a abriu"))
        if alvo:
            _esperar_a_carga(dormir)
        return True
    return False


def carregar() -> None:
    for modulo in O_QUE_A_PROVA_USA:
        importlib.import_module(modulo)
    at._jogo_aberto()
    at.anteriores_a_mostrar()


def main(alvo: str = "") -> int:
    carregar()
    while provar(alvo=alvo):
        voltar_sozinho()
        alvo = ""
        if not pendente(va.ler_a_anterior()):
            break
    print(frase(va.ler_a_anterior()))
    return 0
