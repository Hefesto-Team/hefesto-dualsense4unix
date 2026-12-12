from __future__ import annotations

from datetime import datetime
from typing import Any

from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.profiles import estilos_de_jogo
from hefesto_dualsense4unix.profiles.schema import (
    ControllerOverrides,
    MatchAny,
    MatchCriteria,
)
from hefesto_dualsense4unix.utils.maquina import comando_do_evento

from hefesto_dualsense4unix.app.actions.profiles_actions import (  # isort:skip
    explicacao_da_disputa,
    ordem_de_exibicao,
    rotulo_quando_usar,
)
from hefesto_dualsense4unix.profiles.loader import e_perfil_de_jogo_automatico  # isort:skip
from hefesto_dualsense4unix.profiles.simple_match import (  # isort:skip
    detect_simple_preset,
    jogo_do_perfil,
)


SEM_DONO = (
    "SEM LINHA na tabela de donos — este gesto chegou de um endereço que o "
    "gerador não escreve. Nada foi aplicado."
)

GESTOS_SEM_MOTOR: dict[str, str] = {}

ESTILO_APLICA_E_SAI = (
    "Escolher um estilo ajusta o gatilho, a vibração e a cor de cada controle "
    "de uma vez. O perfil guarda os três e o estilo escolhido, e mexer numa aba "
    "depois não apaga o estilo."
)

AMBIENTE_DO_PRESET: dict[str, str] = {
    "any": "Todos",
    "steam": "Steam",
    "game": "Jogo",
    "steam_game": "Jogo da Steam",
    "janela": "Jogo (pela janela)",
}

MODO_SEM_OPINIAO = "none"

FORA_DO_DESENHO: dict[str, str] = {
    "browser": "o preset “Navegador” existe no produto e não no desenho",
    "terminal": "o preset “Terminal” existe no produto e não no desenho",
    "editor": "o preset “Editor” existe no produto e não no desenho",
}

AMBIENTE_QUE_A_TELA_NAO_MOSTRA = (
    "Este perfil casa por uma regra que esta tela não sabe mostrar — o seletor "
    "fica travado para que salvar não a rebaixe."
)

LISTA_VAZIA = (
    "Nenhum perfil no disco ainda. Ajuste o que quiser nas outras abas e clique "
    "em “Salvar perfil” no rodapé — o primeiro perfil nasce daí."
)

GUARDA_SEM_MESA = (
    "Nenhum controle ligado agora. Conecte um pelo cabo ou pelo rádio — a "
    "tabela aparece sozinha, sem recarregar esta tela."
)

GUARDA_SEM_DAEMON = (
    "Hefesto desligado — abra a aba Sistema e clique em “Ligar o Hefesto”. "
    "Enquanto ele estiver parado, esta tela não sabe quais controles estão "
    "ligados; o que o perfil guarda para cada peça continua no disco, intacto."
)

SECOES_POR_CONTROLE: tuple[str, ...] = tuple(ControllerOverrides.model_fields)


def _texto_da_conta(quantos: int) -> str:
    return f"{quantos} perfil" if quantos == 1 else f"{quantos} perfis"


def _texto_do_ajuste(com_ajuste: int, total: int) -> str:
    if total <= 0:
        return "— controles com ajuste próprio"
    peca = "controle" if total == 1 else "controles"
    return f"{com_ajuste} de {total} {peca} com ajuste próprio"


def _ambiente_do_perfil(profile: Any) -> tuple[str | None, str]:
    match = getattr(profile, "match", None)
    preset = detect_simple_preset(match) if match is not None else None
    if preset in AMBIENTE_DO_PRESET:
        return (AMBIENTE_DO_PRESET[preset], "")
    return (None, f"{AMBIENTE_QUE_A_TELA_NAO_MOSTRA} ({_como_e_a_regra(match, preset)})")


def _como_e_a_regra(match: Any, preset: str | None) -> str:
    if preset in FORA_DO_DESENHO:
        return FORA_DO_DESENHO[str(preset)]
    if isinstance(match, MatchCriteria):
        partes = []
        if match.window_title_regex:
            partes.append("título de janela")
        if match.window_class:
            partes.append(f"{len(match.window_class)} classe(s) de janela")
        if match.process_name:
            partes.append(f"{len(match.process_name)} nome(s) de programa")
        if partes:
            return "casa por " + " e ".join(partes)
        return "critério vazio: nunca ativa sozinho"
    tipo = str(getattr(match, "type", "") or "?")
    return f"regra do tipo “{tipo}”"


def _rotulo_do_estilo(chave: object) -> str | None:
    estilo = estilos_de_jogo.POR_CHAVE.get(str(chave or ""))
    return estilo.rotulo if estilo is not None else None


def _alvo_do_perfil(profile: Any) -> str:
    guardado = getattr(profile, "alvo", None)
    if guardado:
        return str(guardado)
    return "navegacao" if isinstance(getattr(profile, "match", None), MatchAny) else "jogos"


def _assinatura_do_jogo(profile: Any) -> frozenset[str]:
    match = getattr(profile, "match", None)
    if not isinstance(match, MatchCriteria):
        return frozenset()
    return frozenset(x.lower() for x in (*match.window_class, *match.process_name))


def _ordem_do_jogo(
    profile: Any, perfis: list[Any], ativo: str | None
) -> list[dict[str, Any]]:
    assinatura = _assinatura_do_jogo(profile)
    if not assinatura:
        return []
    do_jogo = [p for p in perfis if _assinatura_do_jogo(p) == assinatura]
    if len(do_jogo) < 2:
        return []
    do_jogo.sort(key=lambda p: (-int(getattr(p, "priority", 0) or 0),
                                not e_perfil_de_jogo_automatico(p)))
    return [{"perfil": str(getattr(p, "name", "") or ""), "pos": i,
             "ativo": bool(ativo) and str(getattr(p, "name", "")) == ativo}
            for i, p in enumerate(do_jogo, 1)]


def _pacote_do_editor(
    profile: Any, perfis: list[Any] | None = None, ativo: str | None = None
) -> dict[str, Any]:
    ambiente, recado = _ambiente_do_perfil(profile)
    match = getattr(profile, "match", None)
    return {
        "nome": str(getattr(profile, "name", "") or ""),
        "ambiente": ambiente,
        "ambiente_travado": ambiente is None,
        "ambiente_recado": recado,
        "jogo": jogo_do_perfil(match, getattr(profile, "nome_do_jogo", None)),
        "estilo": _rotulo_do_estilo(getattr(profile, "estilo", None)),
        "estilo_travado": False,
        "estilo_recado": ESTILO_APLICA_E_SAI,
        "alvo": _alvo_do_perfil(profile),
        "evento": str(getattr(profile, "evento", None) or ""),
        "evento_comando": (comando_do_evento(getattr(profile, "name", None))
                           if getattr(profile, "alvo", None) == "eventos" else ""),
        "ordem": _ordem_do_jogo(profile, perfis or [], ativo),
        "modo": str(getattr(getattr(profile, "mode", None), "kind", "")
                    or MODO_SEM_OPINIAO),
    }


def _data_da_lista(iso: object) -> tuple[str, str]:
    if not isinstance(iso, str) or not iso:
        return ("—", "")
    try:
        return (datetime.fromisoformat(iso).strftime("%d/%m/%Y"), iso)
    except ValueError:
        return ("—", "")


def _linhas_da_lista(
    perfis: list[Any], ativo: str | None, incumbente: str | None
) -> list[dict[str, Any]]:
    return [
        {
            "perfil": str(getattr(p, "name", "") or ""),
            "nome": str(getattr(p, "name", "") or ""),
            "prioridade": str(int(getattr(p, "priority", 0) or 0)),
            "criado": _data_da_lista(getattr(p, "criado_em", None))[0],
            "criado_iso": _data_da_lista(getattr(p, "criado_em", None))[1],
            "modificado": _data_da_lista(getattr(p, "modificado_em", None))[0],
            "modificado_iso": _data_da_lista(getattr(p, "modificado_em", None))[1],
            "quando": rotulo_quando_usar(p, perfis, incumbente),
            "ativo": bool(ativo) and str(getattr(p, "name", "")) == ativo,
            "dica": explicacao_da_disputa(p, perfis, incumbente),
        }
        for p in ordem_de_exibicao(perfis, ativo)
    ]


SECOES_QUE_MORAM_NO_MAPA: frozenset[str] = frozenset({"remapeamento"})

SECOES_ESPERANDO_A_SESSAO_DO_USUARIO: frozenset[str] = SECOES_QUE_MORAM_NO_MAPA

SECOES_NA_TELA: tuple[str, ...] = tuple(
    s for s in SECOES_POR_CONTROLE if s not in SECOES_ESPERANDO_A_SESSAO_DO_USUARIO
)

_EXTENSO: dict[int, str] = {
    1: "um", 2: "dois", 3: "três", 4: "quatro", 5: "cinco", 6: "seis",
    7: "sete", 8: "oito", 9: "nove", 10: "dez",
}


def _quantos_ajustes_por_extenso() -> str:
    return _EXTENSO.get(len(SECOES_NA_TELA), str(len(SECOES_NA_TELA)))


def _secoes_do_controle(overrides: Any) -> dict[str, bool]:
    return {
        secao: getattr(overrides, secao, None) is not None
        for secao in SECOES_POR_CONTROLE
    }


def _linhas_da_guarda(mesa: list[dict[str, Any]], profile: Any) -> list[dict[str, Any]]:
    controllers = getattr(profile, "controllers", None) or {}
    linhas = []
    for controle in mesa:
        uniq = str(controle.get("uniq") or "")
        dele = controllers.get(norm_mac(uniq) or uniq) or controllers.get(uniq)
        secoes = _secoes_do_controle(dele)
        quantos = sum(1 for secao in SECOES_NA_TELA if secoes.get(secao))
        total = len(SECOES_NA_TELA)
        quanto = (
            f"{quantos} de {total} ajustes só deste controle"
            if quantos
            else f"nada só dele — herda os {_quantos_ajustes_por_extenso()} "
            f"ajustes do perfil"
        )
        linhas.append(
            {
                "uniq": uniq,
                "plastico": str(controle.get("plastico") or ""),
                "nome": str(controle.get("rotulo") or ""),
                "secoes": secoes,
                "dica": f"{controle.get('nome') or '—'} — {quanto}.",
                "entrada": dict(controle.get("entrada") or {}),
                "mascara": str(controle.get("mascara") or ""),
            }
        )
    return linhas


def pacote_da_aba(
    perfis: list[Any],
    *,
    ativo: str | None = None,
    mesa: list[dict[str, Any]] | None = None,
    daemon_vivo: bool = True,
    incumbente: str | None = None,
    editado: Any = None,
) -> dict[str, Any]:
    incumbente = incumbente if incumbente is not None else ativo
    linhas = _linhas_da_lista(perfis, ativo, incumbente)

    alvo = editado
    if alvo is None:
        alvo = next((p for p in perfis if str(getattr(p, "name", "")) == ativo), None)
    if alvo is None and perfis:
        alvo = perfis[0]

    mesa_de_agora = list(mesa or [])
    guarda = _linhas_da_guarda(mesa_de_agora, alvo)
    com_ajuste = sum(
        1 for linha in guarda if any(linha["secoes"].get(s) for s in SECOES_NA_TELA))

    if mesa is None and not daemon_vivo:
        guarda_vazia = GUARDA_SEM_DAEMON
    elif not mesa_de_agora:
        guarda_vazia = GUARDA_SEM_MESA
    else:
        guarda_vazia = ""

    return {
        "conta": _texto_da_conta(len(perfis)),
        "com_ajuste": _texto_do_ajuste(com_ajuste, len(mesa_de_agora)),
        "lista": linhas,
        "lista_vazia": "" if linhas else LISTA_VAZIA,
        "editor": _pacote_do_editor(alvo, perfis, ativo) if alvo is not None else None,
        "guarda": guarda,
        "guarda_vazia": guarda_vazia,
        "travados": dict(GESTOS_SEM_MOTOR),
    }
