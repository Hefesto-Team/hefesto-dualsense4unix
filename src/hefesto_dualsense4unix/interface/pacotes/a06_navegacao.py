#!/usr/bin/env python3
from __future__ import annotations

import functools
import html
import re
from typing import Any

from hefesto_dualsense4unix.core import acoes_de_botao as acoes
from hefesto_dualsense4unix.core import ativacao_de_botao as _ativacao
from hefesto_dualsense4unix.core import curva_do_analogico as _curvas
from hefesto_dualsense4unix.core import filtro_de_botao as _filtro
from hefesto_dualsense4unix.core import keyboard_mappings as teclas
from hefesto_dualsense4unix.core import nomes_dos_botoes
from hefesto_dualsense4unix.core import remapeamento_de_botao as remap

from . import (
    Contexto,
    perfil,
    registrar,
)
from .nome_do_jogador import mesa_com_o_nome

SEM_DONO: dict[str, str] = {}
SEM_ENDERECO: dict[str, str] = {}

TECLADO_SO_FORA = "Só fora do jogo"
TECLADO_DESATIVADO = "Desativado"
TECLADO_SO_DENTRO = "Só dentro do jogo"
TECLADO_SEMPRE = "Sempre"

QUEM_HEFESTO = "hefesto"
QUEM_STEAM = "steam"

PERMITIR = "permitir-navegacao"
TRAVAR = "travar-navegacao"
PERMITIR_INTERNA = "interna"
PERMITIR_STEAM = "steam"
PERMITIR_USO_GERAL = "uso-geral"
DO_PERMITIR: dict[str, tuple[str, str]] = {
    PERMITIR_INTERNA: ("Interna", "O controle navega as abas do Hefesto"),
    PERMITIR_STEAM: ("Steam", "A Steam navega com o controle, no Big Picture"),
    PERMITIR_USO_GERAL: ("Uso geral", "O controle vira mouse e teclado do computador"),
}
PERMITIDAS_DE_FABRICA = (PERMITIR_INTERNA, PERMITIR_USO_GERAL)
QUEM_NENHUM = "nenhum"
CAMPO_DA_STEAM = "steam-permitida"
STEAM_ACESA = "acesa"
STEAM_APAGADA = "apagada"


def campo_da_pilula(valor: str) -> str:
    return f"permitir-{valor}"


PREFIXO_DA_VALIDADE = "vale-"
PREFIXO_DA_LIBERDADE = "livre-"
NA_STEAM_BIG_PICTURE = "big-picture"
NA_STEAM_PADRAO = "padrao"
BLOCO_PARA_QUEM = "para-quem"
BLOCO_DOS_MEUS_PERFIS = "meus-perfis"
PREFIXO_DO_ATALHO = "atalho-"
PREFIXO_DO_MOLDE = "molde:"
PREFIXO_DO_PERFIL = "perfil:"
PADRAO_DO_POINT_AND_CLICK = "molde:point_and_click"

PALAVRAS_DO_TECLADO: dict[bool, tuple[str, ...]] = {
    True: (TECLADO_SO_FORA,),
    False: (TECLADO_DESATIVADO,),
}


def _navegacao(estado: dict[str, Any] | None) -> dict[str, Any]:
    bloco = (estado or {}).get("navegacao")
    return bloco if isinstance(bloco, dict) else {}


def big_picture_ligado(estado: dict[str, Any] | None) -> bool | None:
    bloco = _navegacao(estado).get("big_picture")
    ligado = bloco.get("ligado") if isinstance(bloco, dict) else None
    return ligado if isinstance(ligado, bool) else None


def na_steam_de_agora(estado: dict[str, Any] | None) -> str:
    bloco = _navegacao(estado).get("big_picture")
    escolhido = bloco.get("na_steam") if isinstance(bloco, dict) else None
    return NA_STEAM_PADRAO if escolhido == NA_STEAM_PADRAO else NA_STEAM_BIG_PICTURE


_CHAVE_DA_PILULA = {PERMITIR_INTERNA: "interna", PERMITIR_USO_GERAL: "uso_geral"}


def pilula_acesa(estado: dict[str, Any] | None, valor: str) -> bool | None:
    if valor == PERMITIR_STEAM:
        return big_picture_ligado(estado)
    acesa = _navegacao(estado).get(_CHAVE_DA_PILULA[valor])
    return acesa if isinstance(acesa, bool) else None


def quem_navega_os_botoes(estado: dict[str, Any] | None) -> str:
    if pilula_acesa(estado, PERMITIR_USO_GERAL) is not False:
        return QUEM_HEFESTO
    return QUEM_STEAM if pilula_acesa(estado, PERMITIR_STEAM) else QUEM_NENHUM


def pilulas_de_agora(estado: dict[str, Any] | None) -> dict[str, Any]:
    steam = pilula_acesa(estado, PERMITIR_STEAM)
    return {
        **{campo_da_pilula(v): pilula_acesa(estado, v) is True for v in DO_PERMITIR},
        "quem-navega": quem_navega_os_botoes(estado),
        CAMPO_DA_STEAM: STEAM_ACESA if steam else STEAM_APAGADA,
    }


def interna_ligada(estado: dict[str, Any] | None) -> bool:
    return _navegacao(estado).get("interna_ligada") is True

CAMPO_DA_COR = "cor-de-quem-navega"
CHAVE_PRIMARIA = "primario"
PREFIXO_DA_ACAO = "acao-"

_DESTINOS_DA_TROCA: tuple[tuple[str, str], ...] = (
    ("triangle", "triangle"),
    ("circle", "circle"),
    ("square", "square"),
    ("cross", "cross"),
    ("l1", "l1"),
    ("r1", "r1"),
    ("l2", "l2"),
    ("r2", "r2"),
    ("l3", "l3"),
    ("l3_direcao", acoes.EIXO_ESQUERDO),
    ("r3", "r3"),
    ("r3_direcao", acoes.EIXO_DIREITO),
    ("dpad_up", "dpad_up"),
    ("dpad_right", "dpad_right"),
    ("dpad_down", "dpad_down"),
    ("dpad_left", "dpad_left"),
    ("create", "create"),
    ("options", "options"),
    ("ps", remap.BOTAO_PS),
)

ROTULOS_DA_TROCA: dict[str, str] = {
    **{nomes_dos_botoes.nome(botao): alvo for botao, alvo in _DESTINOS_DA_TROCA},
    f"{nomes_dos_botoes.nome_da_peca('touchpad')} {nomes_dos_botoes.SUFIXO_DO_CLIQUE}":
        remap.DESTINO_TOUCHPAD,
}

_SELECT_DO_TECLADO = re.compile(
    r'<select[^>]*data-campo="teclado-estado"[^>]*>(.*?)</select>', re.S)
_OPCAO = re.compile(r"<option[^>]*>(.*?)</option>", re.S)

_OFERTAS: tuple[tuple[int, int], frozenset[str]] | None = None


def _o_que_a_pagina_oferece() -> frozenset[str]:
    global _OFERTAS
    from hefesto_dualsense4unix.interface import onde

    try:
        arquivo = onde.pagina(PAGINA, publicado=True)
        st = arquivo.stat()
        selo = (st.st_mtime_ns, st.st_size)
    except OSError:
        return frozenset()
    if _OFERTAS is not None and _OFERTAS[0] == selo:
        return _OFERTAS[1]
    try:
        doc = arquivo.read_text(encoding="utf-8")
    except OSError:
        return frozenset()
    bloco = _SELECT_DO_TECLADO.search(doc)
    ofertas = frozenset(_OPCAO.findall(bloco.group(1))) if bloco else frozenset()
    _OFERTAS = (selo, ofertas)
    return ofertas


def _o_teclado_em_palavras(ligado: bool, so_dentro: bool = False, sempre: bool = False) -> str:
    if ligado and sempre:
        candidatas: tuple[str, ...] = (TECLADO_SEMPRE,)
    elif ligado and so_dentro:
        candidatas = (TECLADO_SO_DENTRO,)
    else:
        candidatas = PALAVRAS_DO_TECLADO[ligado]
    ofertas = _o_que_a_pagina_oferece()
    for palavra in candidatas:
        if palavra in ofertas:
            return palavra
    return candidatas[0]


def _nome_do_botao(botao: str) -> str:
    try:
        from hefesto_dualsense4unix.app.actions.input_actions import humanize_button
    except Exception:
        return botao
    return humanize_button(botao)


SEM_LEITURA = ""


def _monta() -> Any:
    import monta

    return monta


def cor_do_plastico(slug: str) -> str:
    if not slug:
        return SEM_LEITURA
    try:
        return str(_monta().cor_de_css(slug))
    except Exception:
        return SEM_LEITURA
    except SystemExit:
        return SEM_LEITURA


_ZONAS_DE_IDENTIDADE: frozenset[str] | None = None
_FOLHA: dict[str, dict[str, str]] | None = None


def _ler_a_folha() -> dict[str, dict[str, str]]:
    global _FOLHA, _ZONAS_DE_IDENTIDADE
    if _FOLHA is not None:
        return _FOLHA
    folha: dict[str, dict[str, str]] = {}
    for slug, corpo in re.findall(
            r'svg\[data-colorway="([^"]+)"\]\{([^}]*)\}', _monta().DS):
        zonas = {}
        for par in corpo.split(";"):
            chave, _, valor = par.partition(":")
            if chave.strip().startswith("--z-"):
                zonas[chave.strip()] = valor.strip()
        folha[slug] = zonas
    vistos: dict[str, set[str]] = {}
    for zonas in folha.values():
        for chave, valor in zonas.items():
            vistos.setdefault(chave, set()).add(valor)
    _ZONAS_DE_IDENTIDADE = frozenset(k for k, v in vistos.items() if len(v) > 1)
    _FOLHA = folha
    return folha


def colorway_do_aparelho(slug: str) -> str:
    if not slug:
        return SEM_LEITURA
    return slug if slug in _ler_a_folha() else SEM_LEITURA


def folha_do_plastico(mesa: list[dict[str, Any]], caixa: str = ".nav-ctl") -> str:
    folha = _ler_a_folha()
    identidade = _ZONAS_DE_IDENTIDADE or frozenset()
    regras = []
    ocupados: set[str] = set()
    for lugar in mesa:
        pref = str(lugar.get("pref") or "")
        if not pref:
            continue
        ocupados.add(pref)
        zonas = folha.get(str(lugar.get("cor") or ""))
        if zonas:
            corpo = ";".join(f"{k}:{v}" for k, v in zonas.items())
        else:
            corpo = ";".join(f"{k}:var(--border-forte)" for k in sorted(identidade))
        if corpo:
            regras.append(f'{caixa}[data-controle="{pref}"] .ds-svg{{{corpo}}}')
    regras.extend(_apagar_os_lugares_sem_dono(caixa, ocupados, identidade))
    return "".join(regras)


LUGARES_DO_DESENHO = 4


def _apagar_os_lugares_sem_dono(
    caixa: str, ocupados: set[str], identidade: frozenset[str],
) -> list[str]:
    if not identidade:
        return []
    zonas = ";".join(f"{k}:var(--linha)" for k in sorted(identidade))
    regras = []
    for n in range(1, LUGARES_DO_DESENHO + 1):
        pref = f"p{n}"
        if pref in ocupados:
            continue
        regras.append(f'{caixa}[data-controle="{pref}"] .ds-svg{{{zonas}}}')
        regras.append(f'{caixa}[data-controle="{pref}"] [id$="-lightbar"]'
                      f'{{--luz:var(--linha) !important}}')
    return regras


def chips_de_quem_navega(lugares: list[dict[str, Any]], escolhido: str = "") -> str:
    monta = _monta()
    if not lugares:
        return ""
    aceso = next((i for i, x in enumerate(lugares)
                  if escolhido and str(x.get("uniq") or "") == escolhido),
                 next((i for i, x in enumerate(lugares) if x.get(CHAVE_PRIMARIA)), 0))
    chips = []
    for i, lugar in enumerate(lugares):
        nome = html.escape(str(lugar.get("nome") or ""))
        slug = str(lugar.get("cor") or "")
        cor = ""
        if slug and monta.o_desenho_conhece(slug):
            cor = (f' data-campo="{CAMPO_DA_COR}-{i}" data-hef-alvo="plastico"'
                   f' style="--plastico:{monta.cor_da_zona(slug)}"')
        marca = " on" if i == aceso else ""
        pref = html.escape(str(lugar.get("pref") or f"p{i + 1}"))
        chips.append(f'<span class="chip plastico{marca}"{cor} data-gesto="ac-quem" '
                     f'data-v="{pref}"><span class="nm" title="{nome}">{nome}</span></span>')
    return "".join(chips)


def o_mouse_navega(estado: dict[str, Any] | None) -> bool:
    rato = (estado or {}).get("mouse_emulation")
    return not (isinstance(rato, dict) and rato.get("enabled") is False)


def _linhas_dos_botoes(p: dict[str, Any]) -> dict[str, str]:
    perfil_ = p or {}
    escolhas = perfil_.get("button_actions") or None
    atalhos = perfil_.get("key_bindings") or None
    tabela = acoes.tabela_efetiva(escolhas, atalhos)
    _, _, sem_dono = acoes.resolver(escolhas, atalhos)
    return {
        f"{PREFIXO_DA_ACAO}{botao}": _o_que_a_linha_mostra(
            botao, str(tabela.get(botao) or ""), sem_dono)
        for botao in acoes.BOTOES
    }


def _o_que_a_linha_mostra(botao: str, token: str, sem_dono: list[str]) -> str:
    rotulo = acoes.rotulo(token)
    if botao in sem_dono and rotulo not in _oferecidos(botao):
        return acoes.rotulo(acoes.TOKEN_NADA)
    return rotulo


@functools.cache
def _oferecidos(botao: str) -> frozenset[str]:
    return frozenset(r for _grupo, rotulos in acoes.por_grupo(botao) for r in rotulos)


def _atalho_em_palavras(colado: str) -> str:
    try:
        from hefesto_dualsense4unix.app.actions.input_actions import humanize_binding
    except Exception:
        return colado
    return str(humanize_binding(colado))


def _o_ps_digita(token: str | None) -> bool | None:
    try:
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import (
            _o_ps_digita as do_dono,
        )
    except Exception:
        return None
    return bool(do_dono(token))


def _rotulo_do_destino(botao: str) -> str:
    for rotulo, alvo in ROTULOS_DA_TROCA.items():
        if alvo == botao:
            return rotulo
    return botao


def _os_atalhos_fora_da_lista(linhas: dict[str, str]) -> dict[str, str]:
    fora: dict[str, str] = {}
    for campo, rotulo in list(linhas.items()):
        if acoes.token_do_rotulo(rotulo) is not None:
            continue
        em_palavras = _atalho_em_palavras(rotulo)
        linhas[campo] = em_palavras
        fora[campo.removeprefix(PREFIXO_DA_ACAO)] = em_palavras
    return fora


def _quem_navega(ctx: Contexto) -> list[dict[str, Any]]:
    chefe = next((str(c.get("uniq") or "") for c in ctx.conectados if c.get("is_primary")), "")
    return [{**m, CHAVE_PRIMARIA: bool(chefe) and str(m.get("uniq") or "") == chefe}
            for m in ctx.mesa]


def _o_point_and_click_de_hoje(ativo: str | None = None) -> str:
    vale = (perfil.ativo_que_vale(ativo).get("mouse") or {}).get("point_and_click")
    computador = getattr(_a_maquina(), "computador", None)
    mouse = getattr(getattr(computador, "global_", None), "mouse", None)
    escolha = vale or getattr(mouse, "point_and_click", None)
    return str(escolha) if escolha else PADRAO_DO_POINT_AND_CLICK


BLOCO_DOS_MOLDES = 'select[data-gesto="point-and-click-perfil"] optgroup[label="Moldes"]'


def _moldes_a_vista(escolha: str) -> tuple[Any, ...]:
    from hefesto_dualsense4unix.mods.manifesto import estilos_pedidos
    from hefesto_dualsense4unix.profiles import loader

    guardado = escolha.removeprefix(PREFIXO_DO_MOLDE) if escolha.startswith(
        PREFIXO_DO_MOLDE) else None
    return loader.moldes_a_vista(estilos_pedidos(), guardado)


def _opcoes_dos_moldes(escolha: str) -> str:
    return "".join(
        f'<option value="{PREFIXO_DO_MOLDE}{m.chave}"'
        f'{" selected" if f"{PREFIXO_DO_MOLDE}{m.chave}" == escolha else ""}>'
        f'{html.escape(m.nome)}</option>' for m in _moldes_a_vista(escolha))


ROTULO_DO_ARRANJO_DO_COMPUTADOR = "Do computador"


def _opcoes_dos_meus_perfis(ctx: Contexto, escolha: str = "") -> str:
    from hefesto_dualsense4unix.profiles.schema import ESCOLHA_DO_COMPUTADOR

    from . import a13_mapa_do_controle as mapa

    do_computador = (f'<option value="{ESCOLHA_DO_COMPUTADOR}">'
                     f'{ROTULO_DO_ARRANJO_DO_COMPUTADOR}</option>'
                     if escolha == ESCOLHA_DO_COMPUTADOR else "")
    return do_computador + "".join(
        f'<option value="{PREFIXO_DO_PERFIL}{html.escape(str(c.get("name") or ""), quote=True)}">'
        f'{html.escape(str(c.get("name") or ""))}</option>'
        for c in mapa._perfis_do_disco(ctx))


@registrar("06-navegacao.html")
def pacote(ctx: Contexto) -> dict[str, Any]:
    st = ctx.state
    rato = st.get("mouse_emulation") or {}
    tecla = st.get("keyboard_emulation") or {}
    p = perfil.ativo_que_vale(st.get("active_profile"))
    mesa: dict[str, Any] = {
        **pilulas_de_agora(st),
        "na-steam": na_steam_de_agora(st),
        "vel-cursor": rato.get("speed"),
        "vel-rolagem": rato.get("scroll_speed"),
        "point-and-click-perfil": _o_point_and_click_de_hoje(st.get("active_profile")),
    }
    if "keyboard_emulation" in st:
        mesa["teclado-estado"] = _o_teclado_em_palavras(
            bool(tecla.get("enabled")), so_dentro=bool((p or {}).get("teclado_so_no_jogo")),
            sempre=bool((p or {}).get("teclado_sempre")))
    linhas = _linhas_dos_botoes(p)
    atalhos = _os_atalhos_fora_da_lista(linhas)
    mesa.update(linhas)
    mesa.update(_o_que_os_gestos_fazem())
    mesa.update(_pinta_acessibilidade(ctx))
    mesa[f"{PREFIXO_DA_ACAO}ps"] = _o_que_o_ps_faz(p, linhas[f"{PREFIXO_DA_ACAO}ps"])
    blocos = {
        f'[data-bloco="{BLOCO_PARA_QUEM}"]': chips_de_quem_navega(
            mesa_com_o_nome(_quem_navega(ctx)), _controle_da_janela(ctx)),
        f'[data-bloco="{BLOCO_DOS_MEUS_PERFIS}"]': _opcoes_dos_meus_perfis(
            ctx, mesa["point-and-click-perfil"]),
        BLOCO_DOS_MOLDES: _opcoes_dos_moldes(mesa["point-and-click-perfil"]),
        **{f'[data-bloco="{PREFIXO_DO_ATALHO}{b}"]': f"<option>{html.escape(r)}</option>"
           for b, r in atalhos.items()},
        **_blocos_dos_gestos(),
    }
    return {
        "mesa": mesa,
        "blocos": blocos,
        "sem_dono": {},
        "cobertura": {"pintados": len(mesa) + len(blocos), "sem_dono": 0},
    }


from hefesto_dualsense4unix.core.limites_do_mouse import (  # noqa: E402
    MOUSE_SPEED_MAX,
    MOUSE_SPEED_MIN,
    SCROLL_SPEED_MAX,
    SCROLL_SPEED_MIN,
)
from hefesto_dualsense4unix.integrations.uinput_mouse import DEFAULT_MOUSE_SPEED  # noqa: E402

from . import gesto  # noqa: E402

MANUAL = "manual"


def _rato(ctx: Contexto) -> dict[str, Any]:
    return ctx.state.get("mouse_emulation") or {}


_DO_RATO: dict[str, str] = {
    "mouse_speed": "speed",
    "mouse_scroll": "scroll_speed",
    "point_and_click": "point_and_click",
}


def _secao_do_mouse(prof: Any, ctx: Contexto, campos: dict[str, Any]) -> Any:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import velocidades_do_computador
    from hefesto_dualsense4unix.profiles.schema import ProfileMouseConfig

    atual = getattr(prof, "mouse", None)
    if atual is not None:
        base = {"enabled": atual.enabled, "speed": atual.speed,
                "scroll_speed": atual.scroll_speed, "point_and_click": atual.point_and_click}
    else:
        vivo = _rato(ctx)
        if vivo.get("speed") is None and "point_and_click" not in campos:
            return None
        speed, scroll = velocidades_do_computador()
        base = {"enabled": bool(vivo.get("enabled")),
                "speed": int(speed or vivo.get("speed") or DEFAULT_MOUSE_SPEED),
                "scroll_speed": int(scroll or vivo.get("scroll_speed") or SCROLL_SPEED_MIN)}
    novo = {**base, **campos}
    if atual is not None and novo == base:
        return None
    return ProfileMouseConfig(**novo)


def _o_que_nao_guardou(nome: str) -> str:
    if not nome:
        return ("mudei agora, mas não guardei: não há perfil ativo. "
                "Escolha um na aba Perfis.")
    return (f"mudei agora, mas não guardei: não consegui abrir o "
            f"perfil “{nome}” para gravar.")


def _guardar_no_perfil(ctx: Contexto, **campos: Any) -> str:
    nome = perfil.nome_do_ativo(ctx.state).strip()
    loader = perfil._com_o_src()
    if nome:
        try:
            loader.load_profile(nome)
        except Exception:
            return _o_que_nao_guardou(nome)

    def _com_o_que_mudou(prof: Any) -> Any:
        mudanca: dict[str, Any] = {}
        for campo in ("teclado_emulado", "teclado_so_no_jogo", "teclado_sempre", "tabela_no_jogo"):
            if campo in campos:
                quer = bool(campos[campo])
                if getattr(prof, campo, None) is not quer:
                    mudanca[campo] = quer
        do_rato = {_DO_RATO[k]: v for k, v in campos.items() if k in _DO_RATO}
        if do_rato:
            secao = _secao_do_mouse(prof, ctx, do_rato)
            if secao is not None:
                mudanca["mouse"] = secao
        return prof.model_copy(update=mudanca) if mudanca else None

    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import gravar_pelo_gesto

    cartao = "teclado" if "teclado_emulado" in campos else "mouse"
    try:
        gravar_pelo_gesto(cartao, nome, _com_o_que_mudou, origem="interface-nova")
    except (OSError, ValueError):
        return _o_que_nao_guardou(nome)
    return ""


def _numero_da_barra(o: dict[str, Any], oque: str) -> int:
    bruto = str(o.get("valor") or "").strip()
    if not bruto:
        raise RuntimeError(
            f"{oque} ficou como estava. "
            "Arraste o cursor da barra em vez de clicar no rótulo ao lado.")
    try:
        return round(float(bruto))
    except ValueError as erro:
        raise RuntimeError(
            f"a barra mandou {bruto!r}, que não é um número — {oque} ficou "
            "como estava") from erro


def _recusa_do_mouse(resposta: Any) -> str:
    from hefesto_dualsense4unix.app.actions.mouse_actions import (
        frase_da_recusa_do_mouse,
    )

    if not isinstance(resposta, dict) or resposta.get("status") != "failed":
        return ""
    return frase_da_recusa_do_mouse(resposta)


def _recusa_do_teclado(resposta: Any) -> str:
    from hefesto_dualsense4unix.app.actions.emulation_actions import (
        descrever_teclado_emulado,
    )

    bloco = resposta.get("keyboard_emulation") if isinstance(resposta, dict) else None
    if isinstance(bloco, dict) and isinstance(bloco.get("enabled"), bool):
        _posicao, frase = descrever_teclado_emulado(bloco)
        if frase:
            return frase
    return "o Hefesto recusou e não disse por quê"


def _velocidade(p: Any, o: dict[str, Any], campo: str,
                minimo: int, maximo: int, oque: str) -> int:
    alvo = max(minimo, min(maximo, _numero_da_barra(o, oque)))
    _mandar(p, origin=MANUAL, **{campo: alvo})
    return alvo


def _mandar(p: Any, **params: Any) -> None:
    try:
        resposta = p.resultado("mouse.emulation.set", **params)
    except RuntimeError as erro:
        raise RuntimeError(
            "o Hefesto não respondeu — a velocidade não mudou") from erro
    recusa = _recusa_do_mouse(resposta)
    if recusa:
        raise RuntimeError(recusa)


@gesto("06-navegacao.html", PERMITIR, grava="navegacao.interna.set")
def permitir_navegacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    escolhido = str(o.get("valor") or o.get("rotulo") or "").strip().lower()
    if escolhido not in DO_PERMITIR:
        raise ValueError(
            f"{PERMITIR}: não reconheci a opção escolhida ({escolhido!r}); as três são "
            + ", ".join(f"«{v}»" for v in DO_PERMITIR) + ".")
    acesa = pilula_acesa(ctx.state, escolhido)
    if acesa is None:
        raise RuntimeError("o Hefesto não respondeu — a navegação ficou como estava")
    if escolhido == PERMITIR_STEAM:
        _big_picture(p, not acesa)
        return None
    try:
        resposta = p.resultado(
            "navegacao.interna.set", **{_CHAVE_DA_PILULA[escolhido]: not acesa}, origin=MANUAL)
    except RuntimeError as erro:
        raise RuntimeError(
            "o Hefesto não respondeu — a navegação ficou como estava") from erro
    if isinstance(resposta, dict) and resposta.get("status") != "ok":
        raise RuntimeError("a navegação ficou como estava")
    return None


@gesto("*", TRAVAR, grava="navegacao.interna.set")
def travar_navegacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    if "interna_ligada" not in _navegacao(ctx.state):
        raise RuntimeError("o Hefesto não respondeu — a navegação ficou como estava")
    try:
        resposta = p.resultado(
            "navegacao.interna.set", ligada=not interna_ligada(ctx.state), origin=MANUAL)
    except RuntimeError as erro:
        raise RuntimeError(
            "o Hefesto não respondeu — a navegação ficou como estava") from erro
    if isinstance(resposta, dict) and resposta.get("status") != "ok":
        raise RuntimeError("a navegação ficou como estava")
    return None


DICA_DA_TRAVA = "Travar navegação: os controles deixam de mexer na janela do Hefesto"


def dica_da_trava(maquina: Any = None) -> str:
    perfil._com_o_src()
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    combos = [" + ".join(nomes_dos_botoes.na_grade(b) for b in botoes)
              for botoes in ag.combos_do_ato(maquina, ag.TRAVAR_A_NAVEGACAO)]
    if not combos:
        return DICA_DA_TRAVA
    faz = "trava e destrava" if len(combos) == 1 else "travam e destravam"
    return f"{DICA_DA_TRAVA}. {' ou '.join(combos)} {faz}"


def dica_da_trava_agora() -> str:
    return dica_da_trava(_a_maquina())


@gesto("06-navegacao.html", "na-steam", grava="navegacao.big_picture.set")
def na_steam(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    escolhido = str(o.get("valor") or o.get("rotulo") or "").strip().lower()
    if escolhido not in (NA_STEAM_BIG_PICTURE, NA_STEAM_PADRAO):
        raise ValueError(
            f"na-steam: não reconheci a opção escolhida ({escolhido!r}); as duas são "
            f"«{NA_STEAM_BIG_PICTURE}» e «{NA_STEAM_PADRAO}».")
    _big_picture(p, True, escolhido)
    return None


def _big_picture(p: Any, ligado: bool, na_steam: str | None = None) -> None:
    extra = {} if na_steam is None else {"na_steam": na_steam}
    try:
        resposta = p.resultado("navegacao.big_picture.set", ligado=ligado, **extra, origin=MANUAL)
    except RuntimeError as erro:
        raise RuntimeError(
            "o Hefesto não respondeu — o Big Picture ficou como estava") from erro
    if isinstance(resposta, dict) and resposta.get("status") != "ok":
        raise RuntimeError("o Big Picture ficou como estava")


@gesto("06-navegacao.html", "point-and-click-perfil", grava="gravar_pelo_gesto")
def point_and_click_perfil(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    from hefesto_dualsense4unix.profiles import loader

    valor = str(o.get("valor") or o.get("rotulo") or "").strip()
    if valor.startswith(PREFIXO_DO_MOLDE):
        vista = _moldes_a_vista(_o_point_and_click_de_hoje(ctx.state.get("active_profile")))
        if valor[len(PREFIXO_DO_MOLDE):] not in loader.MOLDE_POR_CHAVE:
            raise ValueError(f"point-and-click-perfil: o molde {valor!r} não existe.")
        if loader.MOLDE_POR_CHAVE[valor[len(PREFIXO_DO_MOLDE):]] not in vista:
            raise ValueError(f"point-and-click-perfil: o molde {valor!r} só aparece com a "
                             f"extensão que o pede, instalada e ligada.")
    elif not (valor.startswith(PREFIXO_DO_PERFIL) and valor[len(PREFIXO_DO_PERFIL):].strip()):
        raise ValueError(
            f"point-and-click-perfil: {valor!r} não é um molde nem um perfil "
            f"(`{PREFIXO_DO_MOLDE}<chave>` ou `{PREFIXO_DO_PERFIL}<nome>`).")
    recado = guardar_a_escolha_do_point_and_click(ctx, valor, p)
    return {"recado": recado} if recado else None


def escolha_do_point_and_click_mora_no_perfil(ctx: Contexto) -> bool:
    nome = perfil.nome_do_ativo(ctx.state).strip()
    if not nome:
        return False
    return bool((perfil.ativo(nome).get("mouse") or {}).get("point_and_click"))


def _guardar_so_a_escolha_no_computador(valor: str) -> str:
    from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc

    try:
        opc.gravar("mouse", {"mouse": {"point_and_click": valor}}, origem="interface-nova")
    except (OSError, ValueError):
        return _o_que_nao_guardou("")
    return ""


def guardar_a_escolha_do_point_and_click(
        ctx: Contexto, valor: str, p: Any, *, de_onde_veio: bool = False) -> str:
    if de_onde_veio and not escolha_do_point_and_click_mora_no_perfil(ctx):
        recado = _guardar_so_a_escolha_no_computador(valor)
    else:
        recado = _guardar_no_perfil(ctx, point_and_click=valor)
    if not recado:
        try:
            p.resultado(REPOR_O_POINT_AND_CLICK)
        except RuntimeError:
            recado = ("guardei a escolha, mas o Hefesto não respondeu: a escolha vale na próxima "
                      "entrada no Point and click.")
    return recado


_ESCOLHA: dict[str, tuple[bool, bool, bool]] = {
    "fora": (True, False, False), "desativado": (False, False, False),
    "dentro": (True, True, False), "sempre": (True, False, True)}


@gesto("06-navegacao.html", "teclado", grava="gravar_pelo_gesto")
def teclado(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    escolhido = str(o.get("valor") or o.get("rotulo") or "").strip()
    palavras = {x.strip(".,;:—-").lower() for x in escolhido.split()}
    chaves = palavras & set(_ESCOLHA)
    if len(chaves) != 1:
        raise ValueError(
            f"teclado: não reconheci a opção escolhida ({escolhido!r}). Cada opção do "
            f"desenho traz exatamente uma destas palavras: {', '.join(sorted(_ESCOLHA))}.")
    ligar, so_dentro, sempre = _ESCOLHA[chaves.pop()]
    nome = perfil.nome_do_ativo(ctx.state).strip()
    antes = perfil.ativo_que_vale(nome) or {}
    mudou_o_portao = (bool(antes.get("teclado_so_no_jogo")) != so_dentro
                      or bool(antes.get("teclado_sempre")) != sempre)
    try:
        resposta = p.resultado("keyboard.emulation.set", enabled=ligar)
    except RuntimeError as erro:
        raise RuntimeError(
            "o Hefesto não respondeu — o teclado ficou como estava") from erro
    if isinstance(resposta, dict) and resposta.get("status") == "failed":
        raise RuntimeError(
            f"o teclado ficou como estava: {_recusa_do_teclado(resposta)}")
    recado = _guardar_no_perfil(ctx, teclado_emulado=ligar, teclado_so_no_jogo=so_dentro,
                                teclado_sempre=sempre)
    if not recado and nome and mudou_o_portao:
        perfil.reaplicar(nome, ctx, p)
    return {"recado": recado} if recado else None


@gesto("06-navegacao.html", "vel-cursor", grava="gravar_pelo_gesto")
def vel_cursor(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    alvo = _velocidade(p, o, "speed", MOUSE_SPEED_MIN, MOUSE_SPEED_MAX,
                       "a velocidade do cursor")
    recado = _guardar_no_perfil(ctx, mouse_speed=alvo)
    return {"recado": recado} if recado else None


@gesto("06-navegacao.html", "vel-rolagem", grava="gravar_pelo_gesto")
def vel_rolagem(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    alvo = _velocidade(p, o, "scroll_speed", SCROLL_SPEED_MIN, SCROLL_SPEED_MAX,
                       "a velocidade da rolagem")
    recado = _guardar_no_perfil(ctx, mouse_scroll=alvo)
    return {"recado": recado} if recado else None


@gesto("06-navegacao.html", "linha-de-botao", grava="gravar_pelo_gesto")
def linha_de_botao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    botao = str(o.get("linha") or o.get("campo") or "").removeprefix(PREFIXO_DA_ACAO)
    if botao not in acoes.BOTOES:
        raise ValueError(
            f"linha-de-botao: o clique não disse qual botão (veio {botao!r}). O "
            "`data-linha` de cada `<select>` é o id do botão, e ele vem do gerador.")
    rotulo = str(o.get("valor") or o.get("rotulo") or "").strip()
    if botao == "ps":
        return _a_linha_do_ps(ctx, p, rotulo)
    token = acoes.token_do_rotulo(rotulo)
    if token is None:
        raise ValueError(
            f"{_nome_do_botao(botao)}: a opção {rotulo!r} não é do produto. A lista da tela e "
            "a do produto saem de `core/acoes_de_botao.ACOES`.")
    _gravar_a_linha(ctx, p, botao, token)
    _, _, sem_dono = acoes.resolver({botao: token})
    if botao in sem_dono:
        raise RuntimeError(
            f"guardei, e {_nome_do_botao(botao)} fica sem quem o atenda — escolha outra ação.")
    _avisar_se_sem_teclado_na_tela(ctx, token)
    return {"mesa": {f"{PREFIXO_DA_ACAO}{botao}": rotulo}}


def _avisar_se_sem_teclado_na_tela(ctx: Contexto, token: str) -> None:
    if token not in (teclas.TOKEN_TOGGLE_OSK, teclas.TOKEN_OPEN_OSK, teclas.TOKEN_CLOSE_OSK):
        return
    from hefesto_dualsense4unix.app.actions.input_actions import frase_do_teclado_na_tela

    bloco = ctx.state.get("keyboard_emulation")
    osk = bloco.get("osk_disponivel") if isinstance(bloco, dict) else None
    frase = frase_do_teclado_na_tela(osk if isinstance(osk, bool) else None)
    if frase:
        raise RuntimeError(f"guardei, e {frase}")


def _gravar_a_linha(ctx: Contexto, p: Any, botao: str, token: str) -> None:
    nome = perfil.nome_do_ativo(ctx.state).strip()
    de_fabrica = acoes.padrao()
    perfil._com_o_src()
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import gravar_pelo_gesto

    def _com_a_linha(prof: Any) -> Any:
        atuais = acoes.sem_o_que_ninguem_faz(prof.button_actions)
        if token == de_fabrica.get(botao):
            atuais.pop(botao, None)
        else:
            atuais[botao] = token
        novo = atuais or None
        if novo == prof.button_actions:
            return None
        return prof.model_copy(update={"button_actions": novo})

    try:
        onde, _ = gravar_pelo_gesto("mouse", nome, _com_a_linha, origem="interface-nova")
        if nome and onde == "computador":
            _acertar_o_arquivo_do_perfil(nome)
    except (OSError, ValueError) as erro:
        raise RuntimeError(
            f"não consegui guardar a linha {_nome_do_botao(botao)}: {erro}") from erro
    perfil.reaplicar(nome, ctx, p)


def _acertar_o_arquivo_do_perfil(nome: str) -> None:
    from hefesto_dualsense4unix.profiles import loader

    cru = loader.load_profile(nome)
    guardado = dict(cru.button_actions or {})
    lido = acoes.sem_o_que_ninguem_faz(guardado)
    if guardado and lido != guardado:
        loader.save_profile(
            cru.model_copy(update={"button_actions": lido}), origem="interface-nova")


def _a_linha_do_ps(ctx: Contexto, p: Any, rotulo: str) -> dict[str, Any] | None:
    perfil._com_o_src()
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    ato = ag.token_do_rotulo(rotulo)
    if ato is not None:
        if not _declarar_o_gesto(ag.GESTO_DO_PS, rotulo, p):
            return None
        _gravar_a_linha(ctx, p, "ps", acoes.padrao()["ps"])
        _avisar_se_sem_saida_de_emergencia()
        return None
    token = acoes.token_do_rotulo(rotulo)
    if token is None or not _o_ps_digita(token):
        raise ValueError(
            f"PS: a opção {rotulo!r} não é do produto. A lista junta `core/acoes_do_gesto` e "
            "as teclas que o PS sabe digitar.")
    _gravar_a_linha(ctx, p, "ps", token)
    ok, motivo = _ok_e_motivo(p.machine_declare({"gestos": {ag.GESTO_DO_PS: {"faz": ag.NADA}}}))
    if not ok:
        raise RuntimeError(
            "guardei a tecla, e o ato do PS continua: " + (motivo or "o Hefesto não respondeu"))
    _esquecer_a_maquina()
    _avisar_se_sem_saida_de_emergencia()
    _avisar_se_sem_teclado_na_tela(ctx, token)
    return {"mesa": {f"{PREFIXO_DA_ACAO}ps": rotulo}}


def _nome_do_ativo_ou_nada(ctx: Contexto) -> str:
    return perfil.nome_do_ativo(ctx.state).strip()


@gesto("06-navegacao.html", "padrao-da-aba", grava="voltar_o_computador_ao_de_fabrica")
def padrao_da_aba(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag
    from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc
    from hefesto_dualsense4unix.profiles.schema import ProfileMouseConfig

    nome = _nome_do_ativo_ou_nada(ctx)
    loader = perfil._com_o_src()
    cru = None
    if nome:
        try:
            cru = loader.load_profile(nome)
        except Exception:
            cru = None
    no_jogo = cru is not None
    for cartao in ("mouse", "teclado"):
        if cru is not None and no_jogo and opc.sobrepoe(cru, cartao):
            opc.voltar_ao_do_computador(cartao, None, cru.name)
        else:
            opc.voltar_o_computador_ao_de_fabrica(cartao)
    if not no_jogo:
        ok, motivo = _ok_e_motivo(
            p.machine_declare({"gestos": dict.fromkeys(ag.TODOS_OS_GESTOS)}))
        if not ok:
            raise RuntimeError(
                "o mouse e o teclado voltaram, e os gestos não: "
                + (motivo or "o Hefesto não respondeu"))
        _esquecer_a_maquina()
    vista = opc.carregar_o_que_vale(nome) if no_jogo else None
    mouse = vista.mouse if vista is not None else None
    speed, scroll = opc.velocidades_do_computador()
    if mouse is not None:
        speed, scroll = mouse.speed, mouse.scroll_speed
    campos = ProfileMouseConfig.model_fields
    _mandar(p, origin=MANUAL,
            speed=speed if speed is not None else campos["speed"].default,
            scroll_speed=scroll if scroll is not None else campos["scroll_speed"].default)
    perfil.reaplicar(nome, ctx, p)


def _nome_na_troca(botao: str) -> str:
    rotulo = _rotulo_do_destino(botao)
    return rotulo if rotulo != botao else _nome_do_botao(botao)


def _frase_da_troca(exc: remap.RemapeamentoRecusadoError) -> str:
    if exc.motivo == remap.MOTIVO_COLISAO:
        *origens, destino = exc.botoes
        return (
            "não guardei: " + " e ".join(_nome_na_troca(b) for b in origens)
            + f" passam a ser o mesmo botão, {_nome_na_troca(destino)} — cada "
              "botão do jogo recebe uma linha só.")
    nomes = ", ".join(_nome_na_troca(b) for b in exc.botoes)
    if exc.motivo == remap.MOTIVO_PS:
        return (f"não guardei: o PS não se troca, nem troca outro botão ({nomes})"
                " — os gestos desta aba começam nele, e ele é a saída de "
                "emergência.")
    if exc.motivo == remap.MOTIVO_FORA:
        return (f"não guardei: {nomes} — a direção dos analógicos e o clique do "
                "touchpad ficam fora da troca de botões.")
    return f"não guardei: a troca traz um botão desconhecido ({nomes})."


SEM_ECO = ("linha-de-botao", "point-and-click-perfil")

SEM_GESTO: dict[str, str] = {}

PONTE = {"chamar", "machine_declare", "escolher_arquivo", "profile_reaplicar"}
REPOR_O_POINT_AND_CLICK = "desktop.arranjo.repor"
METODOS = {"mouse.emulation.set", "keyboard.emulation.set", "machine.declare",
           "navegacao.interna.set", "navegacao.big_picture.set", REPOR_O_POINT_AND_CLICK,
           "perfil.ativacao.set", "perfil.analogicos.set", "mira.set"}


PAGINA = "06-navegacao.html"
PISO_DA_ABA = 15


def _prova(nome: str, clique: dict[str, Any], chama: list[Any]) -> dict[str, Any]:
    return {"pagina": PAGINA, "gesto": nome,
            "clique": clique, "chama": chama}


_MOUSE = "mouse.emulation.set"
_BIG_PICTURE = "navegacao.big_picture.set"
PROVAS = [
    _prova("na-steam", {"valor": NA_STEAM_BIG_PICTURE},
           [("resultado", [_BIG_PICTURE],
             {"ligado": True, "na_steam": NA_STEAM_BIG_PICTURE, "origin": "manual"})]),
    _prova("na-steam", {"valor": NA_STEAM_PADRAO},
           [("resultado", [_BIG_PICTURE],
             {"ligado": True, "na_steam": NA_STEAM_PADRAO, "origin": "manual"})]),
    _prova("vel-cursor", {"valor": "9"},
           [("resultado", [_MOUSE], {"speed": 9, "origin": "manual"})]),
    _prova("vel-cursor", {"valor": "99"},
           [("resultado", [_MOUSE], {"speed": MOUSE_SPEED_MAX, "origin": "manual"})]),
    _prova("vel-rolagem", {"valor": "4"},
           [("resultado", [_MOUSE], {"scroll_speed": 4, "origin": "manual"})]),
    _prova("vel-rolagem", {"valor": "0"},
           [("resultado", [_MOUSE], {"scroll_speed": SCROLL_SPEED_MIN, "origin": "manual"})]),
    _prova("teclado", {"valor": TECLADO_SO_FORA},
           [("resultado", ["keyboard.emulation.set"], {"enabled": True})]),
    _prova("teclado", {"valor": TECLADO_SEMPRE},
           [("resultado", ["keyboard.emulation.set"], {"enabled": True}),
            ("profile_reaplicar", ["regua"], {}),
            ("chamar", ["launch_env.refresh"], {})]),
    _prova("teclado", {"valor": TECLADO_DESATIVADO},
           [("resultado", ["keyboard.emulation.set"], {"enabled": False})]),
    _prova("point-and-click-perfil", {"valor": "molde:visual_novel"},
           [("resultado", [REPOR_O_POINT_AND_CLICK], {})]),
    _prova("acao-do-gesto", {"linha": "ps_l3", "rotulo": "— Nada —", "valor": "— Nada —"},
           [("machine_declare", [{"gestos": {"ps_l3": {"faz": "nada"}}}], {})]),
    _prova("novo-gesto", {"b": "square"},
           [("machine_declare", [{"gestos": {"ps_square": {"faz": "nada"}}}], {})]),
    _prova("remover-gesto", {"linha": "ps_cross"},
           [("machine_declare", [{"gestos": {"ps_cross": None}}], {})]),
]

PREFIXO_DO_GESTO = "faz-"
PREFIXO_DO_SCRIPT = "script-"

TITULO_DO_SELETOR_DO_SCRIPT = "Escolher um script"
FILTRO_DO_SCRIPT = "*.sh"

_A_MAQUINA: Any = None
_SELO_DA_MAQUINA: Any = None


def _selo_da_maquina() -> tuple[int, int, int] | None:
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.utils.maquina import caminho_da_maquina

        st = caminho_da_maquina().stat()
    except Exception:
        return None
    return (st.st_ino, st.st_mtime_ns, st.st_size)


def _a_maquina() -> Any:
    global _A_MAQUINA, _SELO_DA_MAQUINA
    selo = _selo_da_maquina()
    if _A_MAQUINA is None or selo != _SELO_DA_MAQUINA:
        try:
            perfil._com_o_src()
            from hefesto_dualsense4unix.utils.maquina import carregar_maquina

            _A_MAQUINA, _SELO_DA_MAQUINA = carregar_maquina(), selo
        except Exception:
            return None
    return _A_MAQUINA


def _esquecer_a_maquina() -> None:
    global _A_MAQUINA
    _A_MAQUINA = None


def _os_gestos_das_extensoes() -> tuple[dict[str, str], ...]:
    from hefesto_dualsense4unix.mods.manifesto import gestos_das_extensoes

    try:
        return gestos_das_extensoes()
    except Exception:
        return ()


def _ids_dos_gestos_das_extensoes() -> frozenset[str]:
    return frozenset(g["mod"] for g in _os_gestos_das_extensoes())


def opcoes_da_lista_do_gesto(chave: str, gestos: tuple[dict[str, str], ...] = ()) -> str:
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    script = ag.rotulo(ag.SCRIPT)
    partes: list[str] = []
    for grupo, ops in ag.por_grupo():
        itens = "".join(
            f'<option data-campo="{PREFIXO_DO_SCRIPT}{chave}">{o}</option>' if o == script
            else f"<option>{o}</option>" for o in ops)
        if not grupo:
            partes.extend(
                f'<optgroup label="{html.escape(g["nome"], quote=True)}">'
                f'<option value="{ag.ato_da_extensao(g["mod"])}">'
                f'{html.escape(g["rotulo"], quote=False)}</option></optgroup>' for g in gestos)
        partes.append(f'<optgroup label="{grupo}">{itens}</optgroup>' if grupo else itens)
    return "".join(partes)


def _blocos_dos_gestos() -> dict[str, str]:
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    gestos = _os_gestos_das_extensoes()
    return {f'select[data-gesto="acao-do-gesto"][data-linha="{chave}"]':
            opcoes_da_lista_do_gesto(chave, gestos)
            for chave in ag.TODOS_OS_GESTOS if chave != ag.GESTO_DO_PS}


def _o_que_os_gestos_fazem() -> dict[str, str]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    maquina = _a_maquina()
    escolhas = ag.tabela(maquina, _ids_dos_gestos_das_extensoes())
    ativos = ag.gestos_ativos(maquina)
    fora: dict[str, str] = {}
    for chave in ag.TODOS_OS_GESTOS:
        escolha = escolhas.get(chave) or ag.EscolhaDoGesto(ag.NADA)
        fora[PREFIXO_DO_SCRIPT + chave] = (
            ag.nome_do_script(escolha.script) if escolha.faz == ag.SCRIPT and escolha.script
            else ag.rotulo(ag.SCRIPT))
        if chave == ag.GESTO_DO_PS:
            continue
        fora[PREFIXO_DO_GESTO + chave] = ag.rotulo_da_escolha(escolha)
        fora[PREFIXO_DA_VALIDADE + chave] = (
            "sim" if chave in ativos else "nao")
    for botao in ag.BOTOES_DA_ESCOLHA:
        if botao in ag.BOTOES_PROIBIDOS:
            continue
        fora[PREFIXO_DA_LIBERDADE + botao] = (
            "sim" if ag.botao_livre(maquina, botao) else "nao")
    return fora


def _o_que_o_ps_faz(p: dict[str, Any] | None, da_linha: str) -> str:
    perfil._com_o_src()
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    perfil_ = p or {}
    token = acoes.tabela_efetiva(
        perfil_.get("button_actions") or None, perfil_.get("key_bindings") or None).get("ps")
    if token and token != acoes.padrao()["ps"] and _o_ps_digita(str(token)):
        return da_linha
    escolha = ag.tabela(_a_maquina()).get(ag.GESTO_DO_PS) or ag.EscolhaDoGesto(ag.NADA)
    return ag.rotulo_da_escolha(escolha)


def _ok_e_motivo(resposta: Any) -> tuple[bool, str | None]:
    if isinstance(resposta, tuple) and len(resposta) == 2:
        return bool(resposta[0]), resposta[1]
    return bool(resposta), None


def _avisar_se_sem_saida_de_emergencia() -> None:
    perfil._com_o_src()
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    maquina = _a_maquina()
    ativos = ag.gestos_ativos(maquina)
    valem = {c: e for c, e in ag.tabela(maquina).items() if c == ag.GESTO_DO_PS or c in ativos}
    faltam = ag.saidas_sem_gesto(valem)
    if len(faltam) == len(ag.SAIDAS_DE_EMERGENCIA):
        nomes = " nem ".join(ag.rotulo(t) for t in faltam)
        raise RuntimeError(
            f"guardei, e nenhum gesto do PS faz {nomes}, a saída de emergência — "
            "escolha um deles em algum gesto.")


@gesto("06-navegacao.html", "acao-do-gesto", grava="machine_declare")
def acao_do_gesto(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    perfil._com_o_src()
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    qual = str(o.get("linha") or "").strip()
    if qual not in ag.TODOS_OS_GESTOS:
        raise ValueError(f"a lista não disse de qual gesto se trata ({qual!r})")
    valor = str(o.get("valor") or "").strip()
    if ag.extensao_do_ato(valor) is not None:
        _declarar_o_gesto_da_extensao(qual, valor, p)
        return None
    if _declarar_o_gesto(qual, str(o.get("rotulo") or valor).strip(), p):
        _avisar_se_sem_saida_de_emergencia()
    return None


def _declarar_o_gesto_da_extensao(qual: str, token: str, p: Any) -> None:
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    if qual == ag.GESTO_DO_PS or ag.extensao_do_ato(token) not in _ids_dos_gestos_das_extensoes():
        raise ValueError(f"o gesto da extensão {token!r} não está na lista do {qual!r}")
    declarado: dict[str, Any] = {"faz": token}
    if ag.removido(_a_maquina(), qual):
        declarado["removido"] = True
    ok, motivo = _ok_e_motivo(p.machine_declare({"gestos": {qual: declarado}}))
    if not ok:
        raise RuntimeError(motivo or "Não consegui guardar o que o gesto faz.")
    _esquecer_a_maquina()
    _avisar_se_sem_saida_de_emergencia()


def _declarar_o_gesto(qual: str, texto: str, p: Any) -> bool:
    import os

    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    declarado: dict[str, Any] = {}
    faz = ag.token_do_rotulo(texto)
    if faz is None or faz == ag.SCRIPT:
        caminho = p.escolher_arquivo(TITULO_DO_SELETOR_DO_SCRIPT, padrao=FILTRO_DO_SCRIPT)
        if not caminho:
            return False
        real = os.path.realpath(str(caminho))
        motivo = ag.conferir_o_script(real)
        if motivo is not None:
            raise RuntimeError(f"Não dá para usar {ag.nome_do_script(real)}: {motivo}.")
        declarado = {"faz": ag.SCRIPT, "script": real}
    else:
        declarado = {"faz": faz}
    if qual != ag.GESTO_DO_PS and ag.removido(_a_maquina(), qual):
        declarado["removido"] = True
    ok, motivo_da_recusa = _ok_e_motivo(p.machine_declare({"gestos": {qual: declarado}}))
    if not ok:
        raise RuntimeError(motivo_da_recusa or "Não consegui guardar o que o gesto faz.")
    _esquecer_a_maquina()
    return True


@gesto("06-navegacao.html", "novo-gesto", grava="machine_declare")
def novo_gesto(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    perfil._com_o_src()
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    botao = str(o.get("b") or "").strip()
    maquina = _a_maquina()
    chave = ag.gesto_do_botao(botao)
    if chave is None or not ag.botao_livre(maquina, botao):
        raise ValueError(f"o PS + {botao!r} não está livre para virar gesto")
    if ag.de_fabrica(chave, maquina):
        escolha = ag.tabela(maquina)[chave]
        declarado: dict[str, Any] = {"faz": escolha.faz, "removido": False}
        if escolha.script:
            declarado["script"] = escolha.script
    else:
        declarado = {"faz": ag.NADA}
    ok, motivo = _ok_e_motivo(p.machine_declare({"gestos": {chave: declarado}}))
    if not ok:
        raise RuntimeError(motivo or "Não consegui acrescentar o gesto.")
    _esquecer_a_maquina()
    return None


@gesto("06-navegacao.html", "remover-gesto", grava="machine_declare")
def remover_gesto(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    perfil._com_o_src()
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    chave = str(o.get("linha") or "").strip()
    if chave not in ag.TODOS_OS_GESTOS or chave == ag.GESTO_DO_PS:
        raise ValueError(f"o botão de tirar não disse qual gesto sai ({chave!r})")
    declarado: dict[str, Any] | None = None
    if ag.de_fabrica(chave, _a_maquina()):
        escolha = ag.tabela(_a_maquina())[chave]
        declarado = {"faz": escolha.faz, "removido": True}
        if escolha.script:
            declarado["script"] = escolha.script
    ok, motivo = _ok_e_motivo(p.machine_declare({"gestos": {chave: declarado}}))
    if not ok:
        raise RuntimeError(motivo or "Não consegui tirar o gesto.")
    _esquecer_a_maquina()
    _avisar_se_sem_saida_de_emergencia()
    return None


ACESSIBILIDADE = "ac"
BOTOES_DO_DIRECIONAL = ("dpad_up", "dpad_down", "dpad_left", "dpad_right")


def _chip(botao: str) -> tuple[str, str, tuple[str, ...]]:
    return (botao, nomes_dos_botoes.na_grade(botao), (botao,))


AC_CHIPS: dict[str, tuple[tuple[str, str, tuple[str, ...]], ...]] = {
    "ativacao.alternar": (_chip("l1"), _chip("l2"),
                          _chip("r1"), _chip("r2"),
                          _chip("cross"), _chip("circle")),
    "ativacao.repetir": (("direcional", "Direcional", BOTOES_DO_DIRECIONAL),
                         _chip("cross"), _chip("circle")),
    "ativacao.travar": (_chip("l1"), _chip("r1"),
                        _chip("l2"), _chip("r2")),
    "analogicos.inverter": (("y", "Eixo Y", ("ly", "ry")), ("x", "Eixo X", ("lx", "rx"))),
}
AC_EXCLUSIVAS = ("ativacao.alternar", "ativacao.repetir", "ativacao.travar")
AC_TROCAR = "analogicos.trocar"
AC_PS_TRAVADO = "ativacao.ps_travado_ms"
AC_MAO = "analogicos.mao"
AC_CURVA = "analogicos.curva"
AC_MAOS = (("desligada", None), ("esquerda", "esquerda"), ("direita", "direita"))
AC_CURVAS = _curvas.CURVAS
AC_GIRO_LADO = "giro.lado"
AC_GIRO_GATILHO = "giro.gatilho"
AC_GIRO_LADOS = ("desligado", "analogico_direito", "analogico_esquerdo")
AC_GIRO_GATILHOS = ("sempre", "l2")
AC_PASSOS: dict[str, tuple[int, int, int, str]] = {
    "ativacao.longo_ms": (100, *_ativacao.FAIXA_DO_LONGO_MS, "s"),
    "ativacao.duplo_ms": (100, *_ativacao.FAIXA_DO_DUPLO_MS, "s"),
    "ativacao.repete_apos_ms": (100, *_ativacao.FAIXA_DO_ATRASO_MS, "s"),
    "ativacao.repete_por_segundo": (1, *_ativacao.FAIXA_DA_TAXA, "Hz"),
    "ativacao.repique_ms": (10, 0, _filtro.FAIXA_DO_REPIQUE_MS[1], "ms"),
    "ativacao.aperto_minimo_ms": (10, 0, _filtro.FAIXA_DO_APERTO_MINIMO_MS[1], "ms"),
    "analogicos.zona_morta": (5, 0, 50, "%"),
    "analogicos.sensibilidade": (5, 50, 150, "%"),
}
AC_DE_FABRICA: dict[str, Any] = {
    "ativacao.alternar": [], "ativacao.repetir": [], "ativacao.travar": [],
    "ativacao.longo_ms": round(_ativacao.LONGO_S * 1000),
    "ativacao.duplo_ms": round(_ativacao.DUPLO_S * 1000),
    "ativacao.repete_apos_ms": round(_ativacao.REPETE_APOS_S * 1000),
    "ativacao.repete_por_segundo": _ativacao.REPETE_POR_SEGUNDO,
    "ativacao.repique_ms": 0, "ativacao.aperto_minimo_ms": 0,
    AC_PS_TRAVADO: 0, "analogicos.zona_morta": 0, AC_CURVA: "linear",
    "analogicos.sensibilidade": 100, "analogicos.inverter": [], AC_TROCAR: False, AC_MAO: None,
    AC_GIRO_LADO: "desligado", AC_GIRO_GATILHO: "sempre",
}
AC_TODO_PERFIL = "todo-perfil"
_AC_RASCUNHO: dict[str, dict[str, Any]] = {}
_AC_ESCOPO: dict[str, bool] = {}
_AC_QUEM: dict[str, str] = {"uniq": ""}


def campo_do_chip(campo: str, chip: str) -> str:
    return f"{ACESSIBILIDADE}-{campo.replace('.', '-')}-{chip}"


def campo_da_linha(campo: str) -> str:
    return f"{ACESSIBILIDADE}-{campo.replace('.', '-')}"


def _o_primario(ctx: Contexto) -> str:
    lugares = _quem_navega(ctx)
    aceso = next((x for x in lugares if x.get(CHAVE_PRIMARIA)), lugares[0] if lugares else {})
    return str(aceso.get("uniq") or "")


def _controle_da_janela(ctx: Contexto) -> str:
    if any(str(m.get("uniq") or "") == _AC_QUEM["uniq"] for m in ctx.mesa):
        return _AC_QUEM["uniq"]
    return _o_primario(ctx)


def _em_todo(uniq: str) -> bool:
    return _AC_ESCOPO.get(uniq, True)


def _rascunho(ctx: Contexto) -> dict[str, Any]:
    return _AC_RASCUNHO.setdefault(_controle_da_janela(ctx), {})


def _do_pref(ctx: Contexto, pref: str) -> str:
    return next((str(m.get("uniq") or "") for m in ctx.mesa
                 if pref and str(m.get("pref") or "") == pref), "")


def _do_controle_no_perfil(p: dict[str, Any], uniq: str, secao: str) -> dict[str, Any]:
    from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc

    quem = opc.chave(uniq)
    for original, dele in (p.get("controllers") or {}).items():
        if quem is not None and opc.chave(original) == quem:
            return dict((dele or {}).get(secao) or {})
    return {}


def _o_que_vale_agora(ctx: Contexto, uniq: str | None = None) -> dict[str, Any]:
    from hefesto_dualsense4unix.profiles.schema import (
        ProfileAnalogicosConfig,
        ProfileAtivacaoConfig,
    )

    p = perfil.ativo_que_vale(ctx.state.get("active_profile"))
    uniq = _controle_da_janela(ctx) if uniq is None else uniq
    vale: dict[str, Any] = {}
    for secao, modelo in (("ativacao", ProfileAtivacaoConfig),
                          ("analogicos", ProfileAnalogicosConfig)):
        campos = {n: f.get_default(call_default_factory=True)
                  for n, f in modelo.model_fields.items()}
        campos.update(p.get(secao) or {})
        if not _em_todo(uniq) and uniq:
            campos.update(_do_controle_no_perfil(p, uniq, secao))
        for nome, valor in campos.items():
            vale[f"{secao}.{nome}"] = list(valor) if isinstance(valor, list) else valor
    mira = ctx.por_uniq(uniq).get("mira") or {} if uniq else {}
    virtual = bool(mira.get("virtual"))
    vale[AC_GIRO_LADO] = (str(mira.get("lado") or "analogico_direito")
                          if virtual else "desligado")
    vale[AC_GIRO_GATILHO] = "l2" if mira.get("gatilho") == "l2" else "sempre"
    return vale


def _o_que_a_janela_mostra(ctx: Contexto, uniq: str | None = None) -> dict[str, Any]:
    uniq = _controle_da_janela(ctx) if uniq is None else uniq
    return {**_o_que_vale_agora(ctx, uniq), **_AC_RASCUNHO.get(uniq, {})}


def _em_segundos(ms: int) -> str:
    from hefesto_dualsense4unix.app.fala_do_mapa import formata_pt_br

    return formata_pt_br(ms / 1000)


def _pinta_acessibilidade(ctx: Contexto) -> dict[str, str]:
    mostra = _o_que_a_janela_mostra(ctx)
    saida: dict[str, str] = {}
    for campo, chips in AC_CHIPS.items():
        ligados = set(mostra[campo])
        for chip, _rotulo, botoes in chips:
            saida[campo_do_chip(campo, chip)] = "sim" if set(botoes) <= ligados else ""
    saida[campo_do_chip(AC_TROCAR, "lados")] = "sim" if mostra[AC_TROCAR] else ""
    ligado = bool(mostra[AC_PS_TRAVADO])
    saida[campo_da_linha(AC_PS_TRAVADO)] = "sim" if ligado else ""
    saida[campo_da_linha(AC_PS_TRAVADO) + "-txt"] = "Ligado" if ligado else "Desligado"
    saida[campo_da_linha(AC_MAO)] = next(
        (nome for nome, valor in AC_MAOS if valor == mostra[AC_MAO]), "desligada")
    saida[campo_da_linha(AC_CURVA)] = str(mostra[AC_CURVA])
    for campo, (_passo, _minimo, _maximo, unidade) in AC_PASSOS.items():
        valor = int(mostra[campo])
        saida[campo_da_linha(campo)] = _em_segundos(valor) if unidade == "s" else str(valor)
    saida[campo_da_linha(AC_GIRO_LADO)] = str(mostra[AC_GIRO_LADO])
    saida[campo_da_linha(AC_GIRO_GATILHO)] = str(mostra[AC_GIRO_GATILHO])
    todo = _em_todo(_controle_da_janela(ctx))
    saida[campo_da_linha(AC_TODO_PERFIL)] = "sim" if todo else ""
    saida[campo_da_linha(AC_TODO_PERFIL) + "-txt"] = "Sim" if todo else "Não"
    return saida


def _o_gesto_da_janela(o: dict[str, Any]) -> tuple[str, str]:
    campo = str(o.get("ac") or "").strip()
    valor = str(o.get("v") or o.get("valor") or "").strip()
    if not campo:
        raise ValueError("a Acessibilidade: o clique não disse qual ajuste é (`data-ac`)")
    return campo, valor


def _eco_da_janela(ctx: Contexto) -> dict[str, Any]:
    return {"mesa": _pinta_acessibilidade(ctx)}


@gesto("06-navegacao.html", "ac-liga")
def ac_liga(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    campo, valor = _o_gesto_da_janela(o)
    mostra = _o_que_a_janela_mostra(ctx)
    rascunho = _rascunho(ctx)
    if campo in AC_CHIPS:
        botoes = next((b for chip, _r, b in AC_CHIPS[campo] if chip == valor), None)
        if botoes is None:
            raise ValueError(f"a Acessibilidade: {valor!r} não é um chip de {campo}")
        atual = list(mostra[campo])
        if set(botoes) <= set(atual):
            novo = [b for b in atual if b not in botoes]
        else:
            novo = [*atual, *(b for b in botoes if b not in atual)]
            for outro in AC_EXCLUSIVAS:
                if outro != campo:
                    rascunho[outro] = [b for b in mostra[outro] if b not in botoes]
        rascunho[campo] = novo
    elif campo == AC_TROCAR:
        rascunho[AC_TROCAR] = not mostra[AC_TROCAR]
        if rascunho[AC_TROCAR]:
            rascunho[AC_MAO] = None
    elif campo == AC_PS_TRAVADO:
        from hefesto_dualsense4unix.core.filtro_de_botao import PS_TRAVADO_DE_FABRICA_MS

        rascunho[AC_PS_TRAVADO] = 0 if mostra[AC_PS_TRAVADO] else PS_TRAVADO_DE_FABRICA_MS
    else:
        raise ValueError(f"a Acessibilidade: {campo!r} não é um chip nem uma chave")
    return _eco_da_janela(ctx)


@gesto("06-navegacao.html", "ac-passo")
def ac_passo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    campo, sentido = _o_gesto_da_janela(o)
    if campo not in AC_PASSOS or sentido not in ("-", "+"):
        raise ValueError(f"a Acessibilidade: {campo!r} {sentido!r} não é um passo de número")
    passo, minimo, maximo, _unidade = AC_PASSOS[campo]
    atual = int(_o_que_a_janela_mostra(ctx)[campo])
    _rascunho(ctx)[campo] = max(minimo, min(maximo,
                                            atual + (passo if sentido == "+" else -passo)))
    return _eco_da_janela(ctx)


@gesto("06-navegacao.html", "ac-escolhe")
def ac_escolhe(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    campo, valor = _o_gesto_da_janela(o)
    rascunho = _rascunho(ctx)
    if campo == AC_MAO:
        achada = [m for nome, m in AC_MAOS if nome == valor]
        if not achada:
            raise ValueError(f"a Acessibilidade: a mão {valor!r} não existe")
        rascunho[AC_MAO] = achada[0]
        if achada[0] is not None:
            rascunho[AC_TROCAR] = False
    elif campo == AC_CURVA and valor in AC_CURVAS:
        rascunho[AC_CURVA] = valor
    elif campo == AC_GIRO_LADO and valor in AC_GIRO_LADOS:
        rascunho[AC_GIRO_LADO] = valor
    elif campo == AC_GIRO_GATILHO and valor in AC_GIRO_GATILHOS:
        rascunho[AC_GIRO_GATILHO] = valor
    else:
        raise ValueError(f"a Acessibilidade: {valor!r} não é uma escolha de {campo!r}")
    return _eco_da_janela(ctx)


@gesto("06-navegacao.html", "ac-escopo")
def ac_escopo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    uniq = _controle_da_janela(ctx)
    _AC_ESCOPO[uniq] = not _em_todo(uniq)
    return _eco_da_janela(ctx)


@gesto("06-navegacao.html", "ac-quem")
def ac_quem(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    uniq = _do_pref(ctx, str(o.get("v") or "").strip())
    if not uniq:
        raise ValueError(f"a Acessibilidade: {o.get('v')!r} não é um controle ligado")
    _AC_QUEM["uniq"] = uniq
    return _eco_da_janela(ctx)


@gesto("06-navegacao.html", "ac-abre")
def ac_abre(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    _AC_QUEM["uniq"] = _do_pref(ctx, str(o.get("pelo") or "").strip()) or _o_primario(ctx)
    return _eco_da_janela(ctx)


@gesto("06-navegacao.html", "ac-padrao")
def ac_padrao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    rascunho = _rascunho(ctx)
    rascunho.clear()
    rascunho.update({k: list(v) if isinstance(v, list) else v
                     for k, v in AC_DE_FABRICA.items()})
    return _eco_da_janela(ctx)


@gesto("06-navegacao.html", "ac-cancela")
def ac_cancela(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    _AC_RASCUNHO.clear()
    return _eco_da_janela(ctx)


def _o_que_mudou_na_janela(ctx: Contexto, uniq: str) -> dict[str, dict[str, Any]]:
    from hefesto_dualsense4unix.core.ativacao_de_botao import ATIVAVEIS

    vale = _o_que_vale_agora(ctx, uniq)
    por_secao: dict[str, dict[str, Any]] = {
        "ativacao": {}, "analogicos": {}, "giro": {}}
    for chave, novo in _AC_RASCUNHO.get(uniq, {}).items():
        if chave not in vale:
            continue
        antes = vale[chave]
        if isinstance(novo, list):
            if set(novo) == set(antes):
                continue
            novo = [b for b in (*ATIVAVEIS, "lx", "ly", "rx", "ry") if b in novo]
        elif novo == antes:
            continue
        secao, _, campo = chave.partition(".")
        por_secao[secao][campo] = novo
    return por_secao


def _conferir_a_secao(modelo: Any, inteira: dict[str, Any], campos: dict[str, Any]) -> None:
    try:
        modelo.model_validate({**inteira, **campos})
    except ValueError as erro:
        achados = getattr(erro, "errors", None)
        frase = str(achados()[0]["msg"]) if callable(achados) else str(erro)
        raise RuntimeError(f"não guardei: {frase.removeprefix('Value error, ')}") from erro


def _conferir_a_resposta(corpo: Any, metodo: str) -> None:
    if isinstance(corpo, dict) and corpo.get("status") == "ok":
        return
    if not isinstance(corpo, dict):
        raise RuntimeError(f"o Hefesto não respondeu a {metodo}; nada foi guardado")
    raise RuntimeError(str(corpo.get("motivo") or f"o Hefesto recusou: {corpo.get('status')}"))


AC_JUNTOS: dict[str, tuple[str, ...]] = {
    "ativacao": tuple(c.partition(".")[2] for c in AC_EXCLUSIVAS),
    "analogicos": (AC_MAO.partition(".")[2], AC_TROCAR.partition(".")[2]),
}

AC_METODO_DA_SECAO = {"ativacao": "perfil.ativacao.set",
                      "analogicos": "perfil.analogicos.set"}


def _na_ordem_do_controle(valor: Any) -> Any:
    from hefesto_dualsense4unix.core.ativacao_de_botao import ATIVAVEIS

    if not isinstance(valor, list):
        return valor
    return [b for b in (*ATIVAVEIS, "lx", "ly", "rx", "ry") if b in valor]


def _em_todo_perfil(ctx: Contexto, p: Any, mudou: dict[str, dict[str, Any]], uniq: str) -> None:
    from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc
    from hefesto_dualsense4unix.profiles.schema import (
        ProfileAnalogicosConfig,
        ProfileAtivacaoConfig,
    )

    mostra = _o_que_a_janela_mostra(ctx, uniq)
    do_computador = opc.o_computador().global_
    secoes: dict[str, dict[str, Any]] = {}
    for secao, modelo in (("ativacao", ProfileAtivacaoConfig),
                          ("analogicos", ProfileAnalogicosConfig)):
        campos = dict(mudou[secao])
        if not campos:
            continue
        if any(c in campos for c in AC_JUNTOS[secao]):
            for c in AC_JUNTOS[secao]:
                campos.setdefault(c, _na_ordem_do_controle(mostra[f"{secao}.{c}"]))
        ja = getattr(do_computador, secao, None)
        _conferir_a_secao(modelo, ja.model_dump(mode="json", exclude_unset=True) if ja else {},
                          campos)
        secoes[secao] = campos
    if not secoes:
        return
    opc._no_computador(secoes, None)
    nome = perfil.nome_do_ativo(ctx.state).strip()
    if not nome:
        return
    cru = perfil._com_o_src().load_profile(nome)
    for secao, campos in secoes.items():
        if secao in cru.model_fields_set and getattr(cru, secao, None) is not None:
            metodo = AC_METODO_DA_SECAO[secao]
            _conferir_a_resposta(p.resultado(metodo, **campos), metodo)
    perfil.reaplicar(nome, ctx, p)


@gesto("06-navegacao.html", "ac-guarda", grava="perfil.ativacao.set")
def ac_guarda(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    from hefesto_dualsense4unix.profiles.schema import (
        ProfileAnalogicosConfig,
        ProfileAtivacaoConfig,
    )

    mudou = {u: _o_que_mudou_na_janela(ctx, u) for u, r in _AC_RASCUNHO.items() if r}
    for uniq, dele in mudou.items():
        if (not _em_todo(uniq) or dele["giro"]) and not uniq:
            raise RuntimeError("não há controle ligado para guardar estes ajustes")
        vale = _o_que_vale_agora(ctx, uniq)
        for secao, modelo in (("ativacao", ProfileAtivacaoConfig),
                              ("analogicos", ProfileAnalogicosConfig)):
            if dele[secao]:
                _conferir_a_secao(modelo, {c: vale[f"{secao}.{c}"] for c in modelo.model_fields},
                                  dele[secao])
    for uniq, dele in mudou.items():
        _guardar_um(ctx, p, uniq, dele)
    _AC_RASCUNHO.clear()
    return _eco_da_janela(ctx)


def _guardar_um(ctx: Contexto, p: Any, uniq: str, mudou: dict[str, dict[str, Any]]) -> None:
    if _em_todo(uniq):
        _em_todo_perfil(ctx, p, mudou, uniq)
    else:
        if mudou["ativacao"]:
            pedido = {**mudou["ativacao"], "uniq": uniq}
            _conferir_a_resposta(p.resultado("perfil.ativacao.set", **pedido),
                                 "perfil.ativacao.set")
        if mudou["analogicos"]:
            corpo = p.resultado("perfil.analogicos.set", **mudou["analogicos"], uniq=uniq)
            _conferir_a_resposta(corpo, "perfil.analogicos.set")
    giro = mudou["giro"]
    if giro:
        pedido_do_giro: dict[str, Any] = {"uniq": uniq}
        if "lado" in giro:
            if giro["lado"] == "desligado":
                pedido_do_giro["ligada"] = False
            else:
                pedido_do_giro.update(ligada=True, lado=giro["lado"])
        if "gatilho" in giro:
            pedido_do_giro["gatilho"] = "l2" if giro["gatilho"] == "l2" else None
        _conferir_a_resposta(p.resultado("mira.set", **pedido_do_giro), "mira.set")
