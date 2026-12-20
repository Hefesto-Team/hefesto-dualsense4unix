#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib
import sys
import time
from typing import Any


def _com_o_src() -> Any:
    from hefesto_dualsense4unix.profiles import loader

    return loader


def pasta() -> pathlib.Path | None:
    try:
        from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

        return profiles_dir()
    except Exception:
        return None


def nome_do_ativo(state: Any = None) -> str:
    do_daemon = ""
    if isinstance(state, dict):
        do_daemon = str(state.get("active_profile") or "")
    if do_daemon:
        return do_daemon
    try:
        from hefesto_dualsense4unix.app.actions.profiles_actions import (
            perfil_que_esta_valendo,
        )

        return str(perfil_que_esta_valendo(state).nome or "")
    except Exception:
        return ""


def ativo(nome: str | None) -> dict[str, Any]:
    if not nome:
        nome = nome_do_ativo(None)
    if not nome:
        return {}
    onde = pasta()
    if onde is None:
        return {}
    alvo = arquivo(str(nome), onde)
    if alvo is not None:
        texto = _texto_do_perfil(alvo)
        try:
            lido = json.loads(texto) if texto is not None else None
        except Exception:
            lido = None
        if isinstance(lido, dict) and texto is not None:
            _lembrar(onde, str(nome), texto)
            return lido
    return _o_que_a_tela_leu(onde, str(nome))


def ativo_que_vale(nome: str | None) -> dict[str, Any]:
    cru = ativo(nome)
    if not cru:
        return _o_computador_sem_perfil()
    try:
        from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc
        from hefesto_dualsense4unix.profiles.schema import Profile

        computador = opc.o_computador()
        if opc.computador_vazio(computador):
            return cru
        chave = (json.dumps(cru, sort_keys=True), opc.selo_da_maquina())
        lembrado = _VISTA_LIDA.get(str(cru.get("name") or ""))
        if lembrado is not None and lembrado[0] == chave:
            return dict(lembrado[1])
        vista = opc.perfil_que_vale(Profile.model_validate(cru), computador).model_dump(
            mode="json", exclude_unset=True)
        _VISTA_LIDA[str(cru.get("name") or "")] = (chave, vista)
        return dict(vista)
    except Exception:
        return cru


_VISTA_LIDA: dict[str, tuple[Any, dict[str, Any]]] = {}


def _o_computador_sem_perfil() -> dict[str, Any]:
    try:
        from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc

        computador = opc.o_computador()
        if opc.computador_vazio(computador):
            return {}
        vista = opc.o_perfil_sem_perfil_ativo(computador)
        cru = vista.model_dump(mode="json", exclude_unset=True)
    except Exception:
        return {}
    return {chave: valor for chave, valor in cru.items() if chave not in ("name", "match")}


VALIDADE_DO_ARQUIVO_S = 1.0

CUSTO_QUE_SE_GUARDA_S = 0.001

_ONDE_ACHOU: dict[tuple[str, str], tuple[tuple[Any, ...], float, pathlib.Path | None]] = {}

_DAS_DUAS_PRIMEIRAS_PERNAS: dict[tuple[str, str], pathlib.Path] = {}

_LIDO: dict[tuple[str, str], str] = {}

_DO_DISCO: dict[tuple[str, str], tuple[tuple[int, int, int], str, dict[str, Any]]] = {}


def _carimbo(p: pathlib.Path | None) -> tuple[int, int, int] | None:
    if p is None:
        return None
    try:
        st = p.stat()
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size, st.st_ino)


def _linha_da_lista(texto: str, arquivo: pathlib.Path) -> dict[str, Any]:
    try:
        j = json.loads(texto)
    except ValueError:
        j = None
    if not isinstance(j, dict):
        return {}
    return {
        "nome": j.get("name") or arquivo.stem,
        "prioridade": j.get("priority", 0),
        "casamento": (j.get("match") or {}).get("type", "criteria"),
        "arquivo": arquivo.name,
    }


def _leitura_do_perfil(p: pathlib.Path) -> tuple[str, dict[str, Any]] | None:
    carimbo = _carimbo(p)
    if carimbo is None:
        return None
    chave = (str(p.parent), p.name)
    guardado = _DO_DISCO.get(chave)
    if guardado is not None and guardado[0] == carimbo:
        return guardado[1], guardado[2]
    try:
        texto: str | None = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        texto = None
    if texto is None:
        return None
    _DO_DISCO[chave] = (carimbo, texto, _linha_da_lista(texto, p))
    return _DO_DISCO[chave][1], _DO_DISCO[chave][2]


def _texto_do_perfil(p: pathlib.Path) -> str | None:
    lido = _leitura_do_perfil(p)
    return lido[0] if lido is not None else None


def _assinatura_da_pasta(onde: pathlib.Path) -> tuple[Any, ...]:
    from hefesto_dualsense4unix.profiles.loader import ESTILOS_DE_JOGO_DIR_NAME

    return (_carimbo(onde), _carimbo(onde / ESTILOS_DE_JOGO_DIR_NAME))


def _assinatura(onde: pathlib.Path, achado: pathlib.Path | None) -> tuple[Any, ...]:
    return (*_assinatura_da_pasta(onde), _carimbo(achado))


def _ainda_vale_o_do_nome_ou_do_slug(
    chave: tuple[str, str], direto: pathlib.Path,
) -> pathlib.Path | None:
    achado = _DAS_DUAS_PRIMEIRAS_PERNAS.get(chave)
    if achado is not None and achado.exists() and (achado == direto or not direto.exists()):
        return achado
    return None


def arquivo(nome: str, onde: pathlib.Path | None = None) -> pathlib.Path | None:
    if onde is None:
        onde = pasta()
    if onde is None or not nome:
        return None
    chave = (str(onde), nome)
    direto = onde / f"{nome}.json"
    das_pernas = _ainda_vale_o_do_nome_ou_do_slug(chave, direto)
    if das_pernas is not None:
        return das_pernas
    guardado = _ONDE_ACHOU.pop(chave, None)
    if guardado is not None:
        assinatura, quando, achado = guardado
        if ((time.monotonic() - quando) < VALIDADE_DO_ARQUIVO_S
                and _assinatura(onde, achado) == assinatura):
            _ONDE_ACHOU[chave] = guardado
            return achado
    da_pasta = _assinatura_da_pasta(onde)
    inicio = time.perf_counter()
    try:
        loader = _com_o_src()
        achado = loader.arquivo_do_perfil(nome, onde)
    except Exception:
        achado = None
    pernas = (direto, onde / f"{_slug(nome)}.json")
    if achado in pernas:
        _DAS_DUAS_PRIMEIRAS_PERNAS[chave] = achado
    if time.perf_counter() - inicio >= CUSTO_QUE_SE_GUARDA_S:
        _ONDE_ACHOU[chave] = ((*da_pasta, _carimbo(achado)), time.monotonic(), achado)
    return achado


def _slug(nome: str) -> str:
    try:
        from hefesto_dualsense4unix.profiles.slug import slugify

        return slugify(nome)
    except Exception:
        return nome


def _chave_da_lembranca(onde: pathlib.Path, nome: str) -> tuple[str, str]:
    try:
        from hefesto_dualsense4unix.profiles.slug import slugify

        return (str(onde), slugify(nome))
    except Exception:
        return (str(onde), nome)


def _lembrar(onde: pathlib.Path, nome: str, texto: str) -> None:
    _LIDO[_chave_da_lembranca(onde, nome)] = texto


def _o_que_a_tela_leu(onde: pathlib.Path, nome: str) -> dict[str, Any]:
    texto = _LIDO.get(_chave_da_lembranca(onde, nome))
    if texto is None:
        return {}
    try:
        lido = json.loads(texto)
    except Exception:
        return {}
    return lido if isinstance(lido, dict) else {}


def lista() -> list[dict[str, Any]]:
    onde = pasta()
    if onde is None or not onde.exists():
        return []
    fora = []
    arquivos = sorted(onde.glob("*.json"))
    for p in arquivos:
        lido = _leitura_do_perfil(p)
        if lido is not None and lido[1]:
            fora.append(dict(lido[1]))
    de_agora = {(str(onde), p.name) for p in arquivos}
    for chave in [c for c in _DO_DISCO if c[0] == str(onde) and c not in de_agora]:
        del _DO_DISCO[chave]
    return fora


def gravar_e_reaplicar(prof: Any, ctx: Any, p: Any, *, era: str = "") -> None:
    loader = _com_o_src()
    loader.save_profile(prof, origem="interface-nova")
    reaplicar(prof.name, ctx, p, era=era)


def reaplicar(nome: str, ctx: Any, p: Any, *, era: str = "") -> None:
    from hefesto_dualsense4unix.app.actions.profiles_actions import (
        perfil_que_esta_valendo,
    )
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    ativo_agora = perfil_que_esta_valendo(getattr(ctx, "state", None)).nome or ""
    if ativo_agora and mesmo_slug(ativo_agora, era or nome):
        p.profile_reaplicar(nome)
    p.chamar("launch_env.refresh")


def com_a_carona(frase: str = "") -> str:
    from hefesto_dualsense4unix.app.actions import carona_do_wrapper as carona

    if not carona.ligada():
        return frase
    try:
        resultado = carona.passada(completa=True)
    except Exception:
        return frase
    if not resultado.frase:
        return frase
    return f"{frase} · {resultado.frase}" if frase else resultado.frase


def os_jogadores_de_volta(p: Any, *, reconectar: bool = False) -> tuple[Any, Any]:
    from hefesto_dualsense4unix.daemon.subsystems.coop import PEDIDO_DE_RECONECTAR

    sync = p.resultado("coop.sync", **({PEDIDO_DE_RECONECTAR: True} if reconectar else {}))
    try:
        renumerou = p.resultado("identity.renumber")
    except Exception:
        renumerou = None
    return sync, renumerou


def o_radio_de_volta(ctx: Any) -> tuple[int, int]:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
    from hefesto_dualsense4unix.integrations import gesto_de_reconexao as radio

    na_mesa = {
        norm_mac(str(peca.get("uniq") or "")) or ""
        for peca in (getattr(ctx, "mesa", None) or [])
        if isinstance(peca, dict)
    }
    voltaram = esperam = 0
    try:
        conhecidos = radio.dualsenses_do_radio()
    except Exception:
        return (0, 0)
    vistos: set[str] = set()
    for mac, conectado in conhecidos:
        chave = norm_mac(mac) or mac
        if chave in na_mesa or chave in vistos:
            continue
        vistos.add(chave)
        if conectado is not True:
            continue
        try:
            desfecho = radio.reconectar(mac)
        except Exception:
            continue
        if desfecho.estado == radio.ESTADO_VOLTOU:
            voltaram += 1
        elif desfecho.estado == radio.ESTADO_SO_O_PS:
            esperam += 1
    return (voltaram, esperam)


def _relatar_a_volta(passo: str, motivo: object) -> None:
    print(f"[relato] volta do perfil · {passo}: {motivo}", file=sys.stderr)


def a_volta_do_perfil(ctx: Any, p: Any) -> None:
    try:
        if not p.chamar("launch_env.refresh"):
            _relatar_a_volta("launch_env.refresh", "o serviço não respondeu")
    except Exception as erro:
        _relatar_a_volta("launch_env.refresh", erro)
    o_radio_de_volta(ctx)
    try:
        os_jogadores_de_volta(p)
    except Exception as erro:
        _relatar_a_volta("coop.sync", erro)
