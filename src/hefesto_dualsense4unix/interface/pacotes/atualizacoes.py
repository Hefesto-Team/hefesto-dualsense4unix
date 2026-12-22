from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.app.actions import atualizador as at
from hefesto_dualsense4unix.integrations import curas_da_casa
from hefesto_dualsense4unix.interface import atualizacoes as tela

from . import Contexto, fios, gesto
from .em_fundo import VigiaDasPastas

PAGINA = "*"
REDE_DA_FILA_S = 2.0
VALIDADE_DO_FIM_S = 3600.0
IDADE_DA_CONFERENCIA_S = 600.0

FORCAR = "\0"

TELA: dict[str, Any] = {"vista": "", "perguntou": False, "escondida": 0.0, "sujo": True,
                        "enviado": "", "aba": "", "vez": 0, "calculado": None,
                        "calculando": False, "prazo": None, "rede_em": None, "do_ctx": None}


def _com_a_escolha(conferencia: dict[str, Any], escolha: at.Escolha,
                   reinstalar: set[str] | frozenset[str] = frozenset(),
                   agora: float | None = None) -> dict[str, Any]:
    momento = time.time() if agora is None else agora
    pecas = []
    for item in conferencia.get("pecas") or []:
        if isinstance(item, dict):
            marcada = escolha.marcadas.get(str(item.get("id")), bool(item.get("marcada", True)))
            try:
                publicada = float(item.get("publicada_em") or 0)
            except (TypeError, ValueError):
                publicada = 0.0
            sobe = at.sobe_sozinha_em(publicada, escolha) if escolha.sozinho else 0.0
            idade = {"idade_dias": max(0, int((momento - publicada) // at.DIA_S)),
                     "sobe_em": sobe if sobe > momento else 0.0} if publicada > 0 else {}
            pecas.append({**item, "marcada": marcada and item.get("volta", 1) == 1,
                          "reinstalar": str(item.get("id")) in reinstalar, **idade})
    return {**conferencia, "pecas": pecas}


def _reinstalar() -> set[str]:
    marcadas: set[str] = TELA.setdefault("reinstalar", set())
    return marcadas


def conferencia_vista() -> dict[str, Any]:
    return _com_a_escolha(at.ler_a_conferencia(), at.ler_a_escolha(), _reinstalar())


def _jogo_aberto(ctx: Contexto | None) -> bool:
    from hefesto_dualsense4unix.app.actions.home_actions import jogo_com_autoridade

    return jogo_com_autoridade(getattr(ctx, "state", None))


def _a_steam_segura(andamento: dict[str, Any], ctx: Contexto | None) -> bool:
    from hefesto_dualsense4unix.integrations.proton_pin import _PORQUE_A_STEAM_BARRA

    espera = andamento.get("espera") if andamento.get("fase") == at.ESPERA else None
    if isinstance(espera, dict) and espera.get("motivo") in _PORQUE_A_STEAM_BARRA.values():
        return True
    estado = getattr(ctx, "state", None)
    jogo = estado.get("jogo_steam") if isinstance(estado, dict) else None
    appid = jogo.get("appid") if isinstance(jogo, dict) else None
    return isinstance(appid, int) and not isinstance(appid, bool)


def _nome_do_jogo(ctx: Contexto | None) -> str:
    from hefesto_dualsense4unix.integrations.steam_launch_options import nome_do_appid
    from hefesto_dualsense4unix.profiles.loader import perfil_em_disco
    from hefesto_dualsense4unix.profiles.schema import perfil_e_de_jogo

    estado = getattr(ctx, "state", None)
    if not isinstance(estado, dict):
        return ""
    jogo = estado.get("jogo_steam")
    appid = jogo.get("appid") if isinstance(jogo, dict) else None
    if isinstance(appid, int) and not isinstance(appid, bool):
        nome = nome_do_appid(str(appid))
        if nome:
            return nome
    ativo = estado.get("active_profile")
    if not isinstance(ativo, str) or not ativo.strip():
        return ""
    perfil = perfil_em_disco(ativo)
    if perfil is None or not perfil_e_de_jogo(perfil):
        return ""
    return str(getattr(perfil, "nome_do_jogo", None) or perfil.name).strip()


def _inicio(andamento: dict[str, Any]) -> float:
    try:
        return float(andamento.get("inicio", 0) or 0)
    except (TypeError, ValueError):
        return 0.0


def _andamento_a_mostrar(andamento: dict[str, Any], rodando: bool, agora: float) -> bool:
    pecas = andamento.get("pecas")
    if not isinstance(pecas, list) or not any(isinstance(p, dict) for p in pecas):
        return False
    inicio = _inicio(andamento)
    if not inicio or inicio == TELA["escondida"]:
        return False
    if rodando:
        return True
    return not andamento.get("visto") and agora - _fim(andamento, inicio) < VALIDADE_DO_FIM_S


def _fim(andamento: dict[str, Any], inicio: float) -> float:
    try:
        return float(andamento.get("fim_em") or inicio)
    except (TypeError, ValueError):
        return inicio


def _prazo_da_pergunta(agora: float) -> float | None:
    escolha = at.ler_a_escolha()
    vence = escolha.perguntada_em + escolha.dias * at.DIA_S
    return None if escolha.sozinho or vence <= agora else vence


def _o_reinicio(andamento: dict[str, Any], rodando: bool) -> str:
    return "" if rodando else curas_da_casa.pede_reinicio(
        trocou_em=at.trocou_o_que_pede_reinicio(andamento))


def _a_pergunta_do_reinicio_aberta() -> bool:
    if TELA["vista"] != "reiniciar":
        return False
    andamento = at.ler_o_andamento()
    rodando = at.em_curso()
    return _andamento_a_mostrar(andamento, rodando, time.time()) and tela.oferece_o_reinicio(
        andamento, rodando=rodando, pede_reinicio=_o_reinicio(andamento, rodando))


def conteudo(ctx: Contexto | None, *, agora: float | None = None) -> str:
    momento = time.time() if agora is None else agora
    andamento = at.ler_o_andamento()
    rodando = at.em_curso()
    TELA["prazo"] = None
    TELA["rede_em"] = time.monotonic() + REDE_DA_FILA_S if rodando else None
    espera = rodando and andamento.get("fase") in (at.ESPERA, at.ESPERA_O_JOGO)
    if TELA["vista"] == "registro":
        return tela.html_do_registro(_o_registro())
    if _andamento_a_mostrar(andamento, rodando, momento) \
            and not (espera and TELA["vista"] in ("pergunta", "voltar")):
        if not rodando:
            TELA["prazo"] = _fim(andamento, _inicio(andamento)) + VALIDADE_DO_FIM_S
        reinicio = _o_reinicio(andamento, rodando)
        if TELA["vista"] == "reiniciar" and tela.oferece_o_reinicio(
                andamento, rodando=rodando, pede_reinicio=reinicio):
            return tela.html_da_pergunta_do_reinicio()
        TELA["vista"] = "andamento"
        return tela.html_do_andamento(andamento, rodando=rodando,
                                      parando=rodando and at.parada_pedida(),
                                      pede_reinicio=reinicio,
                                      fecha_a_steam=espera and _a_steam_segura(andamento, ctx))
    if TELA["vista"] in ("andamento", "reiniciar"):
        TELA["vista"] = ""
    if not TELA["vista"] and not TELA["perguntou"]:
        if at.hora_da_pergunta(momento):
            TELA["perguntou"] = True
            TELA["vista"] = "pergunta"
        else:
            TELA["prazo"] = _prazo_da_pergunta(momento)
    if TELA["vista"] == "pergunta":
        escolha = at.ler_a_escolha()
        aberto = _jogo_aberto(ctx)
        return tela.html_da_pergunta(conferencia_vista(), {"sozinho": escolha.sozinho,
                                                          "dias": escolha.dias},
                                     jogo_aberto=aberto,
                                     nome_do_jogo=_nome_do_jogo(ctx) if aberto else "",
                                     fila_espera=espera)
    if TELA["vista"] == "voltar":
        voltam = [p.id for p in at.pecas() if p.voltar is not None]
        return tela.html_das_anteriores(at.anteriores_a_mostrar(), voltam)
    return ""


def _calcular(ctx: Contexto | None, vez: int) -> None:
    try:
        TELA["calculado"] = (vez, conteudo(ctx))
    except (OSError, ValueError) as erro:
        print(f"[atualizações] a caixa não se leu: {erro}", file=sys.stderr)
    finally:
        TELA["calculando"] = False


def _sujar() -> None:
    TELA["sujo"] = True


_VIGIA = VigiaDasPastas(_sujar)


def _pastas_do_motor() -> list[str]:
    from hefesto_dualsense4unix.utils import xdg_paths

    return [str(xdg_paths.state_dir()), str(xdg_paths.config_dir()),
            str(xdg_paths.runtime_dir())]


def _do_motor(nome: str) -> bool:
    return nome.startswith("atualizador")


def _o_jogo_do_ctx(ctx: Contexto | None) -> tuple[bool, object]:
    estado = getattr(ctx, "state", None)
    jogo = estado.get("jogo_steam") if isinstance(estado, dict) else None
    return _jogo_aberto(ctx), jogo.get("appid") if isinstance(jogo, dict) else None


def _venceu() -> bool:
    prazo, rede_em = TELA["prazo"], TELA["rede_em"]
    return (prazo is not None and time.time() >= prazo) or (
        rede_em is not None and time.monotonic() >= rede_em)


def pintar(ponte: Any, pagina: str, ctx: Contexto | None, *, em_fundo: bool = True) -> None:
    if not TELA.get("vigiado"):
        TELA["vigiado"] = True
        for pasta in _pastas_do_motor():
            _VIGIA.vigiar(pasta, _do_motor)
    if pagina != TELA["aba"]:
        TELA["aba"], TELA["enviado"] = pagina, ""
        TELA["sujo"] = True
    do_ctx = _o_jogo_do_ctx(ctx)
    if do_ctx != TELA["do_ctx"]:
        TELA["do_ctx"], TELA["sujo"] = do_ctx, True
    pronto = TELA["calculado"]
    if pronto is not None:
        TELA["calculado"] = None
        vez, novo = pronto
        if vez == TELA["vez"] and novo != TELA["enviado"]:
            TELA["enviado"] = novo
            ponte.rodar(tela.js_da_caixa(novo))
    if TELA["calculando"] or not (TELA["sujo"] or _venceu()):
        return
    TELA["sujo"], TELA["calculando"] = False, True
    TELA["prazo"] = TELA["rede_em"] = None
    if em_fundo:
        fios.soltar("atualizador-caixa", _calcular, ctx, TELA["vez"])
    else:
        _calcular(ctx, TELA["vez"])


def _repintar() -> None:
    TELA["vez"] += 1
    TELA["sujo"] = True
    TELA["calculado"] = None
    TELA["calculando"] = False
    TELA["enviado"] = FORCAR


def _conferir_em_fundo() -> None:
    conferencia = at.ler_a_conferencia()
    if time.time() - float(conferencia.get("em", 0) or 0) < IDADE_DA_CONFERENCIA_S:
        return

    def _conferir() -> None:
        try:
            at.conferir(rede=True)
        except OSError as erro:
            print(f"[atualizações] a conferência não gravou: {erro}", file=sys.stderr)
        _repintar()

    fios.soltar("atualizador-conferir", _conferir)


@gesto("*", "atualizacoes-abrir")
def abrir(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    TELA["vista"] = "pergunta"
    TELA["escondida"] = 0.0
    _conferir_em_fundo()
    _repintar()


@gesto("*", "atualizacoes-anteriores")
def anteriores(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    TELA["vista"] = "voltar"
    _repintar()


@gesto("*", "atualizacoes-lista")
def lista(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    TELA["vista"] = "pergunta"
    _repintar()


@gesto("*", "atualizacoes-fechar")
def fechar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    if TELA["vista"] in ("andamento", "registro", "reiniciar"):
        andamento = at.ler_o_andamento()
        TELA["escondida"] = _inicio(andamento)
        if not at.em_curso():
            at.marcar_o_andamento_visto()
    TELA["vista"] = ""
    _repintar()


@gesto("*", "atualizacoes-agora-nao", grava="mudar_a_escolha")
def agora_nao(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    at.mudar_a_escolha(perguntada_em=time.time())
    TELA["vista"] = ""
    _repintar()


@gesto("*", "atualizacoes-atualizar", grava="instala as peças marcadas e reinicia o serviço")
def atualizar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    vista = conferencia_vista()
    reinstalar = tela.ids_para_reinstalar(vista)
    ids = [i for i in tela.ids_para_atualizar(vista) if i not in reinstalar]
    if not ids and not reinstalar:
        raise ValueError("atualizar: nenhuma peça marcada")
    if not at.soltar(ids, reinstalar=reinstalar):
        raise RuntimeError("atualizar: a fila não abriu (outra já roda)")
    _reinstalar().clear()
    at.mudar_a_escolha(perguntada_em=time.time())
    TELA["vista"] = ""
    TELA["escondida"] = 0.0
    _repintar()


@gesto("*", "atualizar-sozinho", grava="mudar_a_escolha")
def sozinho(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    at.mudar_a_escolha(sozinho=not at.ler_a_escolha().sozinho)
    _repintar()


@gesto("*", "prazo-da-atualizacao", grava="mudar_a_escolha")
def prazo(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    try:
        passo = int(str(o.get("v") or "0"))
    except ValueError:
        raise ValueError(f"prazo: passo inválido {o.get('v')!r}") from None
    at.mudar_a_escolha(dias=at.ler_a_escolha().dias + passo)
    _repintar()


def _so_na_troca(o: dict[str, Any]) -> bool:
    return str(o.get("evento") or "change") == "change"


@gesto("*", "peca-da-atualizacao", grava="mudar_a_escolha")
def peca(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    if not _so_na_troca(o):
        return
    ident = str(o.get("v") or "")
    registro = {x.id: x for x in at.pecas()}
    if ident not in registro or registro[ident].volta != 1:
        raise ValueError(f"peça desconhecida: {ident!r}")
    item = _item_da_vista(ident)
    if item is None or not tela.marcavel(item):
        raise ValueError(f"a peça {ident!r} não se marca")
    at.mudar_a_escolha(peca=ident, marcada=not at.ler_a_escolha().marcada(registro[ident]))
    _repintar()


def _item_da_vista(ident: str) -> dict[str, Any] | None:
    return next((i for i in conferencia_vista().get("pecas") or [] if str(i.get("id")) == ident),
                None)


@gesto("*", tela.GESTO_DA_REINSTALACAO)
def reinstalar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    ident = str(o.get("v") or "")
    item = _item_da_vista(ident)
    if item is None or not tela.reinstalavel(item):
        raise ValueError(f"a peça {ident!r} não se reinstala pela janela")
    _reinstalar().symmetric_difference_update({ident})
    _repintar()


@gesto("*", "pecas-do-grupo", grava="mudar_a_escolha")
def grupo(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    if not _so_na_troca(o):
        return
    marcar = str(o.get("v") or "1") == "1"
    for item in conferencia_vista().get("pecas") or []:
        if item.get("grupo") != "hefesto" and item.get("estado") == at.NOVA:
            at.mudar_a_escolha(peca=str(item["id"]), marcada=marcar)
    _repintar()


@gesto("*", "voltar-a-anterior", grava="volta a peça à versão anterior")
def voltar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    motivo = at.voltar(str(o.get("v") or ""))
    _repintar()
    if motivo:
        raise RuntimeError(f"voltar: {motivo}")


def abrir_no_navegador(endereco: str) -> None:
    try:
        subprocess.Popen(["xdg-open", endereco], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except OSError as erro:
        raise RuntimeError(f"atualizacoes: o navegador não abriu {endereco}") from erro


@gesto("*", tela.GESTO_DA_PAGINA, grava="abre o navegador na página da versão")
def abrir_a_pagina(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    peca = str(o.get("v") or "")
    for item in conferencia_vista().get("pecas") or []:
        if isinstance(item, dict) and str(item.get("id")) == peca:
            endereco = tela.pagina_da_versao(item)
            if endereco:
                abrir_no_navegador(endereco)
                return
    raise RuntimeError(f"atualizacoes: a peça {peca!r} não tem página da versão")


def _soltar_as(linhas: list[dict[str, Any]]) -> bool:
    reinstalar = [str(x.get("id")) for x in linhas if x.get("fazer") == at.REINSTALAR]
    return at.soltar([str(x.get("id")) for x in linhas if str(x.get("id")) not in reinstalar],
                     reinstalar=reinstalar)


@gesto("*", "atualizacoes-parar")
def parar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    at.pedir_para_parar()
    _repintar()


@gesto("*", "atualizacoes-tentar", grava="instala de novo as peças que falharam")
def tentar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    falhas = [x for x in at.ler_o_andamento().get("pecas") or []
              if isinstance(x, dict) and x.get("selo") == at.FALHOU]
    ids = [str(x.get("id")) for x in falhas]
    if not ids:
        raise ValueError("tentar: nenhuma peça falhou")
    if at.em_curso():
        at.pedir_para_tentar(ids)
    elif not _soltar_as(falhas):
        raise RuntimeError("tentar: a fila não abriu")
    TELA["escondida"] = 0.0
    _repintar()


TETO_DO_REGISTRO = 64 * 1024


def _o_registro() -> str:
    try:
        dado = at.caminho_do_registro().read_bytes()
    except OSError:
        return ""
    return dado[-TETO_DO_REGISTRO:].decode("utf-8", "replace")


@gesto("*", "atualizacoes-registro")
def registro(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    TELA["vista"] = "registro"
    _repintar()


@gesto("*", "atualizacoes-registro-voltar")
def registro_voltar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    TELA["vista"] = "andamento"
    TELA["escondida"] = 0.0
    _repintar()


@gesto("*", "atualizacoes-registro-copiar")
def registro_copiar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from hefesto_dualsense4unix.utils import area_de_transferencia

    if not area_de_transferencia.por(_o_registro()):
        raise RuntimeError("registro: a área de transferência não aceitou")


@gesto("*", "atualizacoes-registro-salvar", grava="salva o registro da atualização")
def registro_salvar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from gi.repository import GLib

    destino = Path(os.environ.get("XDG_DOWNLOAD_DIR")
                   or GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
                   or Path.home() / "Downloads")
    destino.mkdir(parents=True, exist_ok=True)
    arquivo = destino / f"hefesto-atualizacao-{time.strftime('%Y-%m-%d-%H%M%S')}.log"
    arquivo.write_text(_o_registro(), encoding="utf-8")


@gesto("*", "atualizacoes-continuar", grava="continua a atualização parada")
def continuar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    ficaram = [x for x in at.ler_o_andamento().get("pecas") or []
               if isinstance(x, dict) and x.get("selo") not in at.ACABADAS]
    if not ficaram:
        raise ValueError("continuar: nada ficou para trás")
    if not _soltar_as(ficaram):
        raise RuntimeError("continuar: a fila não abriu")
    TELA["escondida"] = 0.0
    _repintar()


@gesto("*", "atualizacoes-fechar-a-steam", grava="fecha a Steam para a atualização seguir")
def fechar_a_steam(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    at.pedir_para_fechar_a_steam()
    _repintar()


@gesto("*", "atualizacoes-reiniciar-o-computador")
def perguntar_o_reinicio(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    TELA["vista"] = "reiniciar"
    _repintar()


@gesto("*", "atualizacoes-nao-reiniciar")
def nao_reiniciar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    if TELA["vista"] == "reiniciar":
        TELA["vista"] = "andamento"
    _repintar()


@gesto("*", "atualizacoes-confirmar-o-reinicio", grava="reinicia o computador")
def reiniciar_o_computador(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from hefesto_dualsense4unix.app.actions.daemon_actions import prazo_do_systemctl

    if not _a_pergunta_do_reinicio_aberta():
        raise ValueError("reiniciar: a pergunta do reinício não está aberta")
    TELA["vista"] = "andamento"
    _repintar()
    feito = subprocess.run(["systemctl", "reboot"], check=False, capture_output=True,
                           text=True, timeout=prazo_do_systemctl(["reboot"]))
    if feito.returncode != 0:
        raise RuntimeError(f"reiniciar: {feito.stderr.strip() or feito.returncode}")


PISO_DA_ABA = 15
PONTE: set[str] = set()
METODOS: set[str] = set()
