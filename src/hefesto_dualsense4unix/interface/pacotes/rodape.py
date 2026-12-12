#!/usr/bin/env python3
from __future__ import annotations

import copy
import pathlib
import sys
import time
from typing import Any

from . import Contexto, gesto, perfil

PAGINA = "*"

PASSO_DA_ESPERA_S = 0.5

_dormir = time.sleep

_relogio = time.monotonic


def _recado(frase: str) -> None:
    frase = frase.strip()
    if frase:
        print(f"[relato] rodapé · carona: {frase}", file=sys.stderr)


def _draft_do_ativo(nome: str) -> Any:
    perfil._com_o_src()
    from hefesto_dualsense4unix.app.draft_config import DraftConfig
    from hefesto_dualsense4unix.profiles.loader import load_profile

    if not nome:
        return None
    try:
        return DraftConfig.from_profile(load_profile(nome))
    except Exception:
        return None


def _esperar_o_servico_que_reinicia(ctx: Contexto, p: Any) -> Contexto:
    from hefesto_dualsense4unix.app.actions.daemon_actions import prazo_do_systemctl
    from hefesto_dualsense4unix.utils import session

    if not session.reinicio_em_curso():
        return ctx
    if not session.o_nome_que_vale_sem_o_servico():
        return ctx
    limite = _relogio() + prazo_do_systemctl(["start"])
    while True:
        if session.reinicio_subiu():
            estado = p.daemon_state_full()
            if isinstance(estado, dict) and estado.get("active_profile"):
                de_volta = copy.copy(ctx)
                de_volta.state = estado
                return de_volta
        if _relogio() >= limite or not session.reinicio_em_curso():
            break
        _dormir(PASSO_DA_ESPERA_S)
    from .a09_sistema import REINICIO_EM_CURSO

    raise RuntimeError(REINICIO_EM_CURSO)


@gesto("*", "aplicar")
def aplicar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from .a04_iluminacao import sem_resposta_do_daemon

    ctx = _esperar_o_servico_que_reinicia(ctx, p)
    nome = perfil_do_rodape(ctx.state)
    if not nome:
        raise ValueError(
            "aplicar: não há perfil ativo para mandar aos controles. "
            "Escolha um na aba Perfis.")
    if p.profile_reaplicar(nome, prender=True) is None:
        raise sem_resposta_do_daemon()
    perfil.a_volta_do_perfil(ctx, p)
    _recado(perfil.com_a_carona())
    return None


@gesto("*", "salvar", grava="gravar_e_reaplicar")
def salvar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    ctx = _esperar_o_servico_que_reinicia(ctx, p)
    nome = perfil_do_rodape(ctx.state)
    if not nome:
        _salvar_o_computador()
        perfil.a_volta_do_perfil(ctx, p)
        _recado(perfil.com_a_carona())
        return None
    draft = _draft_do_ativo(nome)
    if draft is None:
        raise ValueError(f"salvar: o perfil {nome} não abre. Escolha outro na aba Perfis.")
    perfil.gravar_e_reaplicar(
        draft.to_profile(nome, priority=draft.source_priority), ctx, p)
    perfil.a_volta_do_perfil(ctx, p)
    _recado(perfil.com_a_carona())
    return None


def _salvar_o_computador() -> None:
    perfil._com_o_src()
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_computador
    from hefesto_dualsense4unix.utils.maquina import gravar_o_computador

    if not gravar_o_computador(o_computador().model_dump(mode="json")):
        raise RuntimeError("salvar: o padrão do computador não foi regravado.")


@gesto("*", "salvar-e-aplicar", grava="gravar_e_reaplicar")
def salvar_e_aplicar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from .a04_iluminacao import sem_resposta_do_daemon

    ctx = _esperar_o_servico_que_reinicia(ctx, p)
    salvar(ctx, o, p)
    if not perfil_do_rodape(ctx.state):
        return
    if p.profile_reaplicar(perfil_do_rodape(ctx.state), prender=True) is None:
        raise sem_resposta_do_daemon()


def perfil_do_rodape(state: Any) -> str:
    return perfil.nome_do_ativo(state)


def _sem_o_comando(bruto: bytes) -> bytes:
    perfil._com_o_src()
    import json as _json

    from hefesto_dualsense4unix.profiles.schema import CHAVE_DO_COMANDO_NO_ARQUIVO

    if CHAVE_DO_COMANDO_NO_ARQUIVO.encode() not in bruto:
        return bruto
    dados = _json.loads(bruto)
    if not isinstance(dados, dict) or CHAVE_DO_COMANDO_NO_ARQUIVO not in dados:
        return bruto
    del dados[CHAVE_DO_COMANDO_NO_ARQUIVO]
    return (_json.dumps(dados, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _os_ligados_por_jogador(ctx: Contexto) -> tuple[list[str], dict[str, int]]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    from . import jogador_de

    ligados: list[tuple[int, int, str]] = []
    numeros: dict[str, int] = {}
    for i, c in enumerate(ctx.conectados):
        mac = norm_mac(str(c.get("uniq") or ""))
        if not mac or any(m == mac for _, _, m in ligados):
            continue
        n = jogador_de(c)
        if n is not None:
            numeros[mac] = n
        ligados.append((n if n is not None else 99, i, mac))
    return [mac for _, _, mac in sorted(ligados)], numeros


def _os_controles_que_esta_maquina_conhece(ctx: Contexto) -> set[str]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
    from hefesto_dualsense4unix.profiles.loader import _dados_crus_do_perfil
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    vistos = {str(c.get("uniq") or "") for c in (ctx.state.get("controllers") or [])
              if isinstance(c, dict)}
    for arquivo in sorted(profiles_dir().glob("*.json")):
        controles = (_dados_crus_do_perfil(arquivo) or {}).get("controllers")
        if isinstance(controles, dict):
            vistos.update(str(chave) for chave in controles)
    return {mac for mac in (norm_mac(v) for v in vistos) if mac}


def _para_compartilhar(bruto: bytes, jogadores: dict[str, int]) -> bytes:
    perfil._com_o_src()
    import json as _json

    from hefesto_dualsense4unix.profiles.schema import perfil_para_compartilhar

    dados = _json.loads(bruto)
    if not isinstance(dados, dict):
        return bruto
    return (_json.dumps(perfil_para_compartilhar(dados, jogadores), ensure_ascii=False, indent=2)
            + "\n").encode("utf-8")


@gesto("*", "exportar")
def exportar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    nome = perfil_do_rodape(ctx.state)
    if not nome:
        raise ValueError("exportar: não há perfil ativo para exportar.")
    pasta = perfil.pasta()
    if pasta is None:
        raise RuntimeError("exportar: não achei a pasta de perfis.")
    origem = perfil.arquivo(nome, pasta)
    if origem is None:
        raise FileNotFoundError(f"exportar: não achei o arquivo de {nome!r}.")
    sugestao = str(pathlib.Path.home() / f"hefesto-{origem.name}")
    escolhido = p.salvar_arquivo("Onde guardar o perfil", sugestao=sugestao)
    if not escolhido:
        return
    destino = pathlib.Path(escolhido)
    bruto = origem.read_bytes()
    if o.get("v") == "compartilhar":
        destino.write_bytes(_para_compartilhar(bruto, _os_ligados_por_jogador(ctx)[1]))
    else:
        destino.write_bytes(_sem_o_comando(bruto))
    print(f"[exportar] {destino}")


def _os_controles_de_fora_nos_daqui(ctx: Contexto, dados: Any) -> Any:
    controles = dados.get("controllers") if isinstance(dados, dict) else None
    if not isinstance(controles, dict) or not controles:
        return dados
    perfil._com_o_src()
    from hefesto_dualsense4unix.profiles.schema import controles_de_fora_nos_daqui

    daqui, numeros = _os_ligados_por_jogador(ctx)
    levadas, foram, saiu = controles_de_fora_nos_daqui(
        controles, daqui, numeros, _os_controles_que_esta_maquina_conhece(ctx))
    novo = {k: v for k, v in dados.items() if k != "controllers"}
    if levadas:
        novo["controllers"] = levadas
    print(f"[relato] rodapé · importar: {foram} seção(ões) por controle foram aos controles daqui, "
          f"{saiu} saíram por falta de controle", file=sys.stderr)
    return novo


def _o_perfil_de_outro_programa(texto: str, nome: str) -> Any:
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import layout_de_outro_programa as lop

    if not lop.e_perfil_do_ds4windows(texto):
        return None
    return lop.perfil_do_layout(lop.layout_do_ds4windows(texto), nome)


@gesto("*", "importar", grava="save_profile")
def importar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    caminho = p.escolher_arquivo("Escolha o perfil para importar", padrao="*")
    if not caminho:
        return None

    perfil._com_o_src()
    import json as _json

    from hefesto_dualsense4unix.profiles.schema import Profile

    origem = pathlib.Path(caminho)
    try:
        texto = origem.read_text(encoding="utf-8")
        novo = _o_perfil_de_outro_programa(texto, origem.stem)
        if novo is None:
            dados = _os_controles_de_fora_nos_daqui(ctx, _json.loads(texto))
            novo = Profile.model_validate(dados)
    except Exception as erro:
        raise ValueError(f"{origem.name} não é um perfil do Hefesto: {erro}") from erro

    from hefesto_dualsense4unix.profiles import loader

    nome = loader.nome_livre(novo.name)
    destino = loader.save_profile(novo.model_copy(update={"name": nome}), origem="importar")
    print(f"[importar] {nome!r} → {destino}")
    from . import a10_perfis

    a10_perfis.abrir_no_editor(nome)
    perfil.a_volta_do_perfil(ctx, p)
    _recado(perfil.com_a_carona())
    return None


PISO_DA_ABA = 4
PROVAS: list[dict[str, Any]] = [
]
PONTE = {"profile_reaplicar", "escolher_arquivo", "salvar_arquivo",
         "chamar", "resultado"}
METODOS: set[str] = {"launch_env.refresh", "coop.sync", "identity.renumber"}
