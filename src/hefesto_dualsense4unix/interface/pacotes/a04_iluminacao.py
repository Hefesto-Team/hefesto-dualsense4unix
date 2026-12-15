#!/usr/bin/env python3
from __future__ import annotations

import contextlib
from typing import Any

from hefesto_dualsense4unix.core.jogadores_na_mesa import (
    JOGADORES_NA_MESA,
    NUMEROS_DOS_JOGADORES,
    e_jogador_da_mesa,
)
from hefesto_dualsense4unix.interface import a_chegada as _a_chegada
from hefesto_dualsense4unix.interface.monta import (
    MODO_AUTOMATICO,
    MODO_PERSONALIZADO,
    partes_do_modelo,
)
from hefesto_dualsense4unix.profiles import sem_efeito as _sem_efeito
from hefesto_dualsense4unix.profiles.schema import BASES_SEM_COR_DA_LUZ, TODAS_AS_BASES_DA_LUZ

from . import LUGAR_VAZIO, TRAVESSAO, Contexto, perfil, registrar
from .meus_efeitos import meus_efeitos
from .nome_do_jogador import nomes_dos_donos, o_nome_de

SEM_DONO: dict[str, str] = {}


def _hex(rgb: Any) -> str:
    if not rgb:
        return "—"
    return "#{:02X}{:02X}{:02X}".format(*rgb)


NUMEROS = NUMEROS_DOS_JOGADORES

ANEL_DO_DONO = "players.dono"

ALVO_DO_PLASTICO = "plastico"


def endereco_do_anel(n: int) -> str:
    return f"{ANEL_DO_DONO}.{int(n)}"


CAMPO_DO_DESENHO = "desenho"

ALVO_DO_DESENHO = "atributo"

_PEDE_O_DESENHO = (
    f'data-campo="{CAMPO_DO_DESENHO}"',
    f'data-hef-alvo="{ALVO_DO_DESENHO}"',
    'data-hef-atributo="data-colorway"',
)

_PINTA_O_DESENHO: bool | None = None


def a_pintura_alcanca_o_desenho() -> bool:
    global _PINTA_O_DESENHO
    if _PINTA_O_DESENHO is None:
        from hefesto_dualsense4unix.interface import onde

        try:
            pagina = onde.pagina(PAGINA, publicado=True).read_text(encoding="utf-8")
        except OSError:
            pagina = ""
        try:
            piloto = (onde.AQUI / "hefesto_vivo.py").read_text(encoding="utf-8")
        except OSError:
            piloto = ""
        _PINTA_O_DESENHO = (all(p in pagina for p in _PEDE_O_DESENHO)
                            and f"alvo === '{ALVO_DO_DESENHO}'" in piloto)
    return _PINTA_O_DESENHO


def colorway_do_aparelho(casa: dict[str, Any]) -> str:
    return str(casa.get("cor") or "")
ANEL_INCERTO = "border:2px dashed var(--comment)"


def _tinta(rgb: Any) -> str:
    if not rgb:
        return ""
    import monta

    return str(monta.tom_da_casa(_hex(rgb)))


def chave_do_override(uniq: str) -> str:
    if not uniq:
        return ""
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    return norm_mac(uniq) or uniq


def brilho_do_controle(p: dict[str, Any] | None, uniq: str) -> float | None:
    if not isinstance(p, dict):
        return None
    leds = p.get("leds")
    global_ = leds.get("lightbar_brightness") if isinstance(leds, dict) else None
    alvo = chave_do_override(uniq)
    meu = next((v for k, v in (p.get("controllers") or {}).items()
                if chave_do_override(str(k)) == alvo), None)
    seus = (meu.get("leds") or {}) if isinstance(meu, dict) else {}
    b = seus.get("lightbar_brightness", global_) if isinstance(seus, dict) else global_
    if b is None:
        return None
    try:
        return max(0.0, min(1.0, float(b)))
    except (TypeError, ValueError):
        return None


def brilho_aceso(c: dict[str, Any] | None, p: dict[str, Any] | None,
                 uniq: str) -> float | None:
    vivo = (c or {}).get("brilho_da_barra")
    if isinstance(vivo, (int, float)) and not isinstance(vivo, bool):
        return max(0.0, min(1.0, float(vivo)))
    return brilho_do_controle(p, uniq)


GESTO_DO_MODO = "modo-da-luz"


def automatico_do_perfil(p: dict[str, Any] | None) -> bool:
    if not isinstance(p, dict):
        return True
    leds = p.get("leds")
    if not isinstance(leds, dict) or "auto_player_colors" not in leds:
        return True
    return bool(leds.get("auto_player_colors"))


def _tem_cor_propria(p: dict[str, Any]) -> bool:
    from hefesto_dualsense4unix.core.led_control import cor_escolhida as a_cor_nao_e_o_preto

    def _vale(leds: Any) -> bool:
        rgb = leds.get("lightbar") if isinstance(leds, dict) else None
        if not rgb or len(tuple(rgb)) < 3:
            return False
        r, g, b = tuple(rgb)[:3]
        return a_cor_nao_e_o_preto((int(r), int(g), int(b))) is not None

    return any(_vale((dono or {}).get("leds"))
               for dono in (p.get("controllers") or {}).values() if isinstance(dono, dict))


def modo_da_luz_do_perfil(p: dict[str, Any] | None) -> str:
    from hefesto_dualsense4unix.profiles.schema import decidir_o_modo_da_luz, extensao_do_modo

    if not isinstance(p, dict) or not p:
        return MODO_PERSONALIZADO
    leds = p.get("leds")
    escrito = leds.get("modo") if isinstance(leds, dict) else None
    if "name" not in p:
        vale = escrito == MODO_AUTOMATICO or extensao_do_modo(escrito) is not None
        return str(escrito) if vale else MODO_PERSONALIZADO
    return decidir_o_modo_da_luz(
        escrito if isinstance(escrito, str) else None,
        automatico_do_perfil(p), _tem_cor_propria(p))


def _o_modo_escrito_e_automatico(p: dict[str, Any] | None) -> bool:
    leds = p.get("leds") if isinstance(p, dict) else None
    return isinstance(leds, dict) and leds.get("modo") == MODO_AUTOMATICO


RECADO_DO_AUTOMATICO_PARADO = (
    "A iluminação está no modo automático: cada controle acende a cor do estilo do perfil "
    "ou a do plástico dele. Passe para o modo personalizado para escolher.")


def _nao_no_automatico(ctx: Contexto) -> None:
    nome = perfil.nome_do_ativo(ctx.state).strip()
    _recusar_no_automatico(perfil.ativo_que_vale(nome))


def _recusar_no_automatico(cru: dict[str, Any] | None) -> None:
    if _o_modo_escrito_e_automatico(cru):
        raise RuntimeError(RECADO_DO_AUTOMATICO_PARADO)


ROTULO_DO_BRILHO = "Brilho da barra de luz deste controle"

DICA_DO_BRILHO = ("Brilho da barra deste controle. Grava no perfil ao "
                  "soltar — não espera o Salvar perfil.")


def _com_o_brilho(rgb: tuple[int, int, int], brilho: float) -> tuple[int, int, int]:
    from hefesto_dualsense4unix.core.led_control import LedSettings

    return LedSettings(lightbar=rgb).apply_brightness(brilho).lightbar


FORA_DA_GUIA = ("#0080FF", "#FF00FF", "#000000", "#80FF00", "#00FF80")

PRIMEIRA_CASA = (255, 255, 255)
SAI_DA_GUIA = 6


def tons_da_guia() -> tuple[tuple[int, int, int], ...]:
    import monta

    from hefesto_dualsense4unix.core.led_control import player_slot_color

    automaticos = tuple(player_slot_color(n) for n in range(1, 9))
    guia = (PRIMEIRA_CASA, *(t for n, t in enumerate(automaticos, start=1) if n != SAI_DA_GUIA))
    ja_tem = {"#{:02X}{:02X}{:02X}".format(*rgb) for rgb in (*automaticos, PRIMEIRA_CASA)}
    fora = {h.upper() for h in FORA_DA_GUIA}
    desconhecidos = sorted(fora - {h.upper() for h in monta.TOM_DA_CASA})
    if desconhecidos:
        raise ValueError(
            "FORA_DA_GUIA cita tom que `monta.TOM_DA_CASA` não conhece e por "
            f"isso não tira nada da fileira: {', '.join(desconhecidos)}")
    automaticos_podados = sorted(fora & ja_tem)
    if automaticos_podados:
        raise ValueError(
            "FORA_DA_GUIA cita cor automática de jogador, e a guia numera as "
            "oito primeiras casas pela posição — a casa seguinte passaria a "
            f"dizer o número da anterior: {', '.join(automaticos_podados)}")
    extras = tuple(
        (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))
        for h in monta.TOM_DA_CASA
        if h not in ja_tem and h.upper() not in fora
    )
    return guia + extras


def titulo_da_casa(i: int) -> str:
    from hefesto_dualsense4unix.core.led_control import player_slot_color

    tons = tons_da_guia()
    tom = tons[i - 1] if 0 < i <= len(tons) else None
    numero = next((n for n in range(1, 9) if tuple(player_slot_color(n)) == tom), None)
    quem = "Branco. " if tom == PRIMEIRA_CASA else f"Cor do Player {numero}. " if numero else ""
    return f"{quem}Pinta a barra, não muda o número."


def _acende_em_alguma_intensidade(tom: tuple[int, int, int],
                                  alvo: tuple[int, int, int]) -> bool:
    from hefesto_dualsense4unix.core.led_control import _escala_crua

    baixo, alto = 0.0, float("inf")
    for c, v in zip(tom, alvo, strict=True):
        if c == 0:
            if v != 0:
                return False
            continue
        baixo, alto = max(baixo, v / c), min(alto, (v + 1) / c)
    if baixo <= 0.0 or baixo >= alto or baixo > 1.0:
        return False
    topo = min(alto, 1.0)
    fator = 1.0 if topo <= baixo else (baixo + topo) / 2
    return _escala_crua(tom, fator) == alvo


def _as_luzes_do_plastico() -> frozenset[tuple[int, int, int]]:
    from hefesto_dualsense4unix.integrations.cor_do_plastico import TABELA, tom_da_luz

    luzes = (tom_da_luz(cor) for cor in TABELA.values())
    return frozenset(luz for luz in luzes if luz is not None)


def a_casa_da_cor(rgb: Any) -> str | None:
    if not rgb or len(tuple(rgb)) < 3:
        return None
    r, g, b = tuple(rgb)[:3]
    alvo = (int(r), int(g), int(b))
    if alvo == (0, 0, 0):
        return None
    tons = tons_da_guia()
    if alvo in tons:
        return _hex(alvo)
    casados = [t for t in tons if _acende_em_alguma_intensidade(t, alvo)]
    if casados:
        return _hex(casados[0]) if len(casados) == 1 else None
    if alvo not in _as_luzes_do_plastico():
        return None
    return _hex(min(tons, key=lambda t: sum((a - b) ** 2
                                            for a, b in zip(t, alvo, strict=True))))


def a_chave_da_cor(rgb: Any) -> str | None:
    if not rgb or len(tuple(rgb)) < 3 or tuple(rgb)[:3] == (0, 0, 0):
        return None
    return a_casa_da_cor(rgb) or _hex(tuple(int(c) for c in tuple(rgb)[:3]))


def as_casas_da_mesa(pecas: Any) -> dict[str, list[dict[str, Any]]]:
    casas: dict[str, list[dict[str, Any]]] = {}
    for peca in sorted(pecas, key=lambda p: int(p.get("numero") or 0)):
        chave = a_chave_da_cor(peca.get("cor"))
        if chave is not None:
            casas.setdefault(chave, []).append(peca)
    return casas


def os_outros_donos(casas: dict[str, list[dict[str, Any]]], chave: str | None,
                    meu: str) -> list[dict[str, Any]]:
    if chave is None:
        return []
    return [d for d in casas.get(chave, ()) if d.get("quem") != meu]


def _os_nomes(donos: list[dict[str, Any]]) -> str:
    nomes = [str(d.get("nome") or "") for d in donos if d.get("nome")]
    if len(nomes) <= 1:
        return "".join(nomes)
    return f"{', '.join(nomes[:-1])} e {nomes[-1]}"


LINHA_INCERTA = ("repeating-linear-gradient(90deg,var(--comment) 0 3px,"
                 "transparent 3px 5px)")


def plastico_da_linha(slug: str) -> str:
    from hefesto_dualsense4unix.integrations.cor_do_plastico import tom_para_a_borda

    return tom_para_a_borda(_cor_do_plastico(slug))


def tinta_da_linha(donos: list[dict[str, Any]]) -> str:
    def tinta(d: dict[str, Any]) -> str:
        cor = str(d.get("plastico") or "")
        return f"linear-gradient({cor},{cor})" if cor else LINHA_INCERTA

    if len(donos) == 1:
        cor = str(donos[0].get("plastico") or "")
        return cor or LINHA_INCERTA
    n = len(donos)
    return ",".join(
        f"{tinta(d)} {100 * i / (n - 1):.4g}% 0/{100 / n:.4g}% 100% no-repeat"
        for i, d in enumerate(donos))


def fileira_de_tons(meu: str, casas: dict[str, list[dict[str, Any]]],
                    recuo: str = "", *, ligado: bool = True) -> str:
    import monta

    linhas = []
    for i, rgb in enumerate(tons_da_guia(), start=1):
        cru = "#{:02X}{:02X}{:02X}".format(*rgb)
        donos = list(casas.get(cru, ())) if ligado else []
        outros = os_outros_donos(casas, cru, meu) if ligado else []
        dele = len(outros) < len(donos)
        alheia = bool(outros) and not dele
        classes = "tom"
        if dele:
            classes += " on"
        if alheia:
            classes += " tomado"
        if donos:
            classes += " com-dono"
        estilo = f"background:{monta.tom_da_casa(cru)}"
        if donos:
            estilo += f";--dono:{tinta_da_linha(donos)}"
        titulo = _os_nomes(outros) if outros else titulo_da_casa(i)
        aberto = ("" if outros else f' data-gesto="cor" data-hex="{cru}"')
        travado = ' aria-disabled="true"' if outros else ""
        linhas.append(
            f'{recuo}<button class="{classes}" style="{estilo}"'
            f'{aberto}{travado} data-dica="{titulo}"></button>')
    return "\n".join(linhas)


def cor_escolhida(efetiva: Any, brilho: float | None) -> Any:
    if not efetiva:
        return efetiva
    if brilho is None or brilho >= 1.0:
        return efetiva
    tom = _o_tom_que_acende(efetiva, brilho)
    return efetiva if tom is None else tom


def _o_tom_que_acende(efetiva: Any,
                      brilho: float | None) -> tuple[int, int, int] | None:
    import monta

    if not efetiva:
        return None
    r, g, b = (int(c) for c in tuple(efetiva)[:3])
    alvo = (r, g, b)
    if alvo == (0, 0, 0):
        return None
    if brilho is None or brilho >= 1.0:
        return alvo if _hex(alvo) in monta.TOM_DA_CASA else None
    casados = []
    for h in monta.TOM_DA_CASA:
        tom = (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))
        if _com_o_brilho(tom, brilho) == alvo:
            casados.append(tom)
    return casados[0] if len(casados) == 1 else None


TIRA_APAGADA = "background:var(--panel);color:transparent;opacity:1"

ACESA, APAGADA, INCERTA = "acesa", "apagada", "incerta"

ENDERECO_DA_INCERTA = "luz-incerta"

CLASSE_DA_INCERTA = "incerta"


def estado_da_tira(recado: str | None) -> str:
    from .a02_controles import ROTULO_DA_LUZ_APAGADA

    if recado is None:
        return ACESA
    return APAGADA if recado == ROTULO_DA_LUZ_APAGADA else INCERTA


def o_coop_manda(state: dict[str, Any]) -> bool:
    coop = state.get("coop")
    if not isinstance(coop, dict):
        return False
    try:
        return int(coop.get("players") or 0) > 1
    except (TypeError, ValueError):
        return False


def dica_da_luz(nome: str, via: str, recado: str) -> str:
    frases = [recado] if recado else []
    quem = f"{nome} ({via})" if via and via != "—" else nome
    return (f"{quem} · " + " · ".join(frases)) if frases else quem


def _da_mesa(ctx: Contexto, uniq: str) -> dict[str, Any]:
    for m in ctx.mesa:
        if str(m.get("uniq") or "") == uniq:
            return m
    return {}


def _numero(ctx: Contexto, c: dict[str, Any]) -> int:
    da_mesa = _da_mesa(ctx, str(c.get("uniq") or "")).get("jogador")
    if isinstance(da_mesa, int) and not isinstance(da_mesa, bool):
        return da_mesa
    from hefesto_dualsense4unix.app.actions.base import numero_do_controle

    return numero_do_controle(c)


def _cor_do_plastico(slug: str) -> str:
    if not slug:
        return ""
    try:
        import monta

        return str(monta.cor_de_css(slug))
    except Exception:
        return ""


def um_botao_de_player(nome: str, meu: int, n: int,
                       dono: dict[str, Any] | None, *, quantos: int) -> str:
    cor = _cor_do_plastico(str(dono.get("cor") or "")) if dono else ""
    onde = (f'data-hef="{endereco_do_anel(n)}" '
            f'data-hef-alvo="{ALVO_DO_PLASTICO}"')
    if dono is None:
        anel = ""
    elif cor:
        anel = f'<i class="dono" {onde} style="--plastico:{cor}"></i>'
    else:
        anel = f'<i class="dono incerta" {onde} style="{ANEL_INCERTO}"></i>'
    fora = dono is None and n > quantos
    if n == meu:
        dica = f"O {nome} é o Player {n} hoje."
    elif fora:
        dica = f"Player {n}"
    elif dono is None:
        dica = f"Player {n} — livre."
    else:
        dica = (f"Dar o {n} ao {nome}: o {dono['nome']} fica com o {meu}. "
                f"Os dois trocam.")
    marca = " ".join(x for x in ("on" if n == meu else "", "fora" if fora else "") if x)
    aria = ' aria-disabled="true"' if fora else ""
    return (f'<button class="{marca}"{aria} '
            f'data-gesto="player" data-player="{n}" data-dica="{dica}">{anel}{n}</button>')


def fileira_de_players(nome: str, meu: int, donos: dict[int, dict[str, Any]],
                       recuo: str = "", *, quantos: int) -> str:
    return "\n".join(recuo + um_botao_de_player(nome, meu, n, donos.get(n),
                                                quantos=quantos)
                     for n in NUMEROS)


ENDERECO_DO_BRILHO_DAS_LUZES = "brilho-luzes"
GESTO_DO_BRILHO_DAS_LUZES = "brilho-luzes"
ROTULO_DO_BRILHO_DAS_LUZES = {
    "fraco": "Fraco",
    "medio": "Médio",
    "forte": "Forte",
}


def fileira_de_brilhos_das_luzes(escolhido: str, recuo: str = "") -> str:
    from hefesto_dualsense4unix.core.led_control import BRILHOS_DAS_LUZES

    botoes = []
    for valor in BRILHOS_DAS_LUZES:
        rotulo = ROTULO_DO_BRILHO_DAS_LUZES[valor]
        marca = ' class="on"' if valor == escolhido else ""
        botoes.append(
            f'{recuo}<button{marca} data-gesto="{GESTO_DO_BRILHO_DAS_LUZES}" '
            f'data-luzes="{valor}" data-dica="Luzes de número: {rotulo}">{rotulo}</button>')
    return "\n".join(botoes)


_TEM_AS_PILULAS: bool | None = None


def a_pagina_tem_as_pilulas() -> bool:
    global _TEM_AS_PILULAS
    if _TEM_AS_PILULAS is None:
        from hefesto_dualsense4unix.interface import onde

        try:
            pagina = onde.pagina(PAGINA, publicado=True).read_text(encoding="utf-8")
        except OSError:
            pagina = ""
        _TEM_AS_PILULAS = f'data-campo="{ENDERECO_DO_BRILHO_DAS_LUZES}"' in pagina
    return _TEM_AS_PILULAS


def brilho_das_luzes_do_controle(p: dict[str, Any] | None, uniq: str) -> str:
    from hefesto_dualsense4unix.core.led_control import (
        BRILHO_DAS_LUZES_PADRAO,
        BRILHOS_DAS_LUZES,
    )

    if not isinstance(p, dict):
        return BRILHO_DAS_LUZES_PADRAO
    leds = p.get("leds")
    global_ = leds.get("player_led_brightness") if isinstance(leds, dict) else None
    alvo = chave_do_override(uniq)
    meu = next((v for k, v in (p.get("controllers") or {}).items()
                if chave_do_override(str(k)) == alvo), None)
    seus = (meu.get("leds") or {}) if isinstance(meu, dict) else {}
    valor = seus.get("player_led_brightness", global_) if isinstance(seus, dict) else global_
    return valor if valor in BRILHOS_DAS_LUZES else BRILHO_DAS_LUZES_PADRAO


def brilho_das_luzes_acesas(c: dict[str, Any] | None, p: dict[str, Any] | None,
                            uniq: str) -> str:
    from hefesto_dualsense4unix.core.led_control import BRILHOS_DAS_LUZES

    vivo = (c or {}).get("brilho_das_luzes")
    if isinstance(vivo, str) and vivo in BRILHOS_DAS_LUZES:
        return vivo
    return brilho_das_luzes_do_controle(p, uniq)


def desenho_da_luz(tinta: str, brilho: float, jogador: int, dica: str = "",
                   recuo: str = "", estado: str = "", acesas: str | None = None) -> str:
    import monta

    incerta = estado == INCERTA
    estilo = (TIRA_APAGADA if (incerta or estado == APAGADA or not tinta)
              else f"background:{tinta};color:{tinta};opacity:{brilho}")
    veste = f' style="{estilo}"'
    marca = (f' data-campo="{ENDERECO_DA_INCERTA}" data-hef-alvo="classe"'
             f' data-hef-classe="{CLASSE_DA_INCERTA}"')
    aviso = f" {CLASSE_DA_INCERTA}" if incerta else ""
    diz = f' title="{dica}"' if dica else ""
    tira = f'<span class="tira-luz %s{aviso}"{veste}{marca}{diz}></span>'
    try:
        lampadas = monta.luzinhas(jogador, acesas=acesas)
    except KeyError:
        lampadas = ""
    return "\n".join(recuo + linha for linha in (
        tira % "esq",
        f'<span class="pad"{diz}>{lampadas}</span>',
        tira % "dir",
    ))


CAIXA_DA_COLUNA = ".ctrl"


def _folha_do_plastico(mesa: list[dict[str, Any]], caixa: str) -> str:
    from . import a06_navegacao

    return a06_navegacao.folha_do_plastico(mesa, caixa)


ALVO_DA_BARRA = '[id$="-lightbar"]'
ALVO_DAS_LAMPADAS = '[id*="-led-jogador-"]'

BARRA_APAGADA = "initial"


ESCOPO_DO_DESENHO = ".luz-grade"


def token_das_luzinhas(nome: str) -> str:
    import re

    import monta

    achado = re.search(rf"{re.escape(nome)}\s*:\s*([^;}}]+)", monta.CSS_LUZINHAS)
    if achado is None:
        raise SystemExit(
            f"ERRO em 04-iluminacao: `{nome}` sumiu do `monta.CSS_LUZINHAS` — o "
            f"desenho grande lê de lá o par de cores das lâmpadas.")
    return achado.group(1).strip()


def tokens_da_luz() -> str:
    return (f"{ESCOPO_DO_DESENHO}{{"
            f"--led-apagado:{token_das_luzinhas('--led-apagado')};"
            f"--led-aceso:{token_das_luzinhas('--led-aceso')}}}")


def folha_da_luz(luzes: dict[str, tuple[str, int | None]],
                 caixa: str = CAIXA_DA_COLUNA) -> str:
    from hefesto_dualsense4unix.core.led_control import player_led_pattern

    from . import TODOS_OS_LUGARES, TRAVESSAO

    regras: list[str] = [tokens_da_luz()]
    for pref in sorted(TODOS_OS_LUGARES | set(luzes)):
        onde = f'{caixa}[data-controle="{pref}"]'
        cor, numero = luzes.get(pref) or ("", None)
        cor = "" if str(cor).strip() in ("", TRAVESSAO) else str(cor).strip()
        regras.append(f"{onde} {ALVO_DA_BARRA}"
                      f"{{--luz:{cor or BARRA_APAGADA} !important}}")
        regras.append(f"{onde} {ALVO_DAS_LAMPADAS}"
                      f"{{fill:var(--led-apagado) !important;"
                      f"filter:none !important}}")
        if not isinstance(numero, int) or isinstance(numero, bool):
            continue
        for i, acesa in enumerate(player_led_pattern(numero), 1):
            if acesa:
                regras.append(
                    f'{onde} [id$="-led-jogador-{i}"]'
                    f"{{fill:var(--led-aceso) !important;"
                    f"filter:drop-shadow(0 0 .5px var(--led-aceso)) !important}}")
    return "".join(regras)


def o_lugar_vazio() -> dict[str, str]:
    pilulas = ({ENDERECO_DO_BRILHO_DAS_LUZES: ""} if a_pagina_tem_as_pilulas() else {})
    return {
        "luz": desenho_da_luz("", 1.0, 0, estado=APAGADA),
        "players": (f'<span class="nada" style="{ESTILO_DO_TRACO_VAZIO}">'
                    f'{TRAVESSAO}</span>'),
        **pilulas,
    }


ESTILO_DO_TRACO_VAZIO = ("display:flex;align-items:center;justify-content:center;"
                         "height:100%;width:100%;color:var(--linha)")


GESTO_DO_EFEITO = "efeito-da-luz"
GESTO_DE_CRIAR_EFEITO = "criar-efeito"
CAMPO_DO_EFEITO = "efeito"
CAMPO_DA_DICA_DO_EFEITO = "efeito-dica"
CAMPO_DA_DICA_DA_IDENTIDADE = "identidade-dica"
SEM_EFEITO = _sem_efeito.VALOR
PREFIXO_DA_BASE = "base:"
ROTULO_DA_BASE = {"respirar": "Respirar", "piscar": "Piscar",
                  "arco-iris": "Arco-íris",
                  "batimento": "Batida", "chama": "Chama", "mare": "Maré", "onda": "Onda",
                  "relampago": "Relâmpago", "reage-ao-botao": "Reage ao botão",
                  "inclinacao": "Inclinação", "dedo-no-touchpad": "Dedo no touchpad",
                  "ao-som": "Ao som", "aurora": "Aurora", "estrelas": "Estrelas",
                  "cor-da-bateria": "Cor da bateria", "cor-da-temperatura": "Cor da temperatura",
                  "ondulacao": "Ondulação", "vaivem": "Vaivém", "enche": "Enche",
                  "respira-em-cores": "Respira em cores"}
RITMO_DA_BASE = {"respirar": 2, "piscar": 3, "arco-iris": 7,
                 "batimento": 10, "chama": 5, "mare": 10, "onda": 5, "relampago": 5,
                 "reage-ao-botao": 5, "inclinacao": 5, "dedo-no-touchpad": 5, "ao-som": 5,
                 "aurora": 5, "estrelas": 5, "cor-da-bateria": 5, "cor-da-temperatura": 5,
                 "ondulacao": 5, "vaivem": 5, "enche": 5, "respira-em-cores": 2}
DICA_SEM_EFEITO = "A cor do controle, parada."
DICA_DO_EFEITO_CRIADO = "Um efeito que você montou."
DICA_DA_BASE = {
    "respirar": "A cor sobe e desce devagar.",
    "batimento": "Duas subidas e uma pausa.",
    "chama": "O brilho oscila, sem padrão.",
    "mare": "Vai e volta para uma cor vizinha.",
    "piscar": "Lampejos da cor, de borda suave.",
    "arco-iris": "As cores giram em cada controle.",
    "onda": "Corre pelas luzinhas e pela barra.",
    "relampago": "Clarões curtos, de borda suave.",
    "reage-ao-botao": "A cor do botão que você aperta.",
    "inclinacao": "A cor muda ao inclinar o controle.",
    "dedo-no-touchpad": "A cor segue o dedo no touchpad.",
    "ao-som": "A luz acompanha o som que toca.",
    "aurora": "As cores passam devagar.",
    "estrelas": "As luzinhas cintilam.",
    "cor-da-bateria": "Verde cheia, vermelha no fim.",
    "cor-da-temperatura": "Azul no frio, vermelha no calor.",
    "ondulacao": "O aperto corre pelas luzinhas.",
    "vaivem": "Uma luz vai e volta nas luzinhas.",
    "enche": "As luzinhas acendem uma a uma.",
    "respira-em-cores": "Cada respiração numa cor.",
}
GRUPOS_DA_LISTA = (
    ("Parado", (SEM_EFEITO,)),
    ("Que respira", ("respirar", "batimento", "chama", "mare", "respira-em-cores")),
    ("Que se move", ("piscar", "arco-iris",
                     "onda", "relampago", "vaivem", "enche")),
    ("Que reage", ("reage-ao-botao", "inclinacao", "dedo-no-touchpad", "ao-som", "ondulacao")),
    ("De ambiente", ("aurora", "estrelas", "cor-da-bateria", "cor-da-temperatura")),
)


def _exigir_o_catalogo_da_luz_inteiro() -> None:
    donas = set(TODAS_AS_BASES_DA_LUZ)
    nos_grupos = [b for _, bases in GRUPOS_DA_LISTA for b in bases if b != SEM_EFEITO]
    tabelas = {"ROTULO_DA_BASE": set(ROTULO_DA_BASE), "RITMO_DA_BASE": set(RITMO_DA_BASE),
               "DICA_DA_BASE": set(DICA_DA_BASE), "GRUPOS_DA_LISTA": set(nos_grupos)}
    torto = {n: sorted(donas ^ c) for n, c in tabelas.items() if c != donas}
    if torto or len(nos_grupos) != len(set(nos_grupos)):
        raise RuntimeError(f"a tabela de bases da luz não bate com o schema: {torto}")


_exigir_o_catalogo_da_luz_inteiro()


def token_da_base(base: str) -> str:
    return f"{PREFIXO_DA_BASE}{base}"


def base_do_token(valor: str) -> str | None:
    if not valor.startswith(PREFIXO_DA_BASE):
        return None
    base = valor[len(PREFIXO_DA_BASE):]
    return base if base in TODAS_AS_BASES_DA_LUZ else None


def rotulo_da_opcao(valor: str) -> str:
    if valor == SEM_EFEITO:
        return _sem_efeito.ROTULO
    return ROTULO_DA_BASE[base_do_token(valor) or ""]


def dica_do_efeito(valor: str) -> str:
    if valor == SEM_EFEITO or not valor:
        return DICA_SEM_EFEITO
    base = base_do_token(valor)
    return DICA_DA_BASE[base] if base else DICA_DO_EFEITO_CRIADO


def valores_da_biblioteca(biblioteca: dict[str, Any] | None = None) -> frozenset[str]:
    guardados = meus_efeitos("luz") if biblioteca is None else biblioteca
    return frozenset(v for v in (efeito_do_item(i) for i in guardados.values()) if v is not None)


def cor_da_base(cor: tuple[int, int, int]) -> tuple[int, int, int]:
    return cor if cor != (0, 0, 0) else (255, 255, 255)


def valor_da_lista_para(texto: str | None, proprios: frozenset[str] = frozenset(),
                        cor: tuple[int, int, int] | None = None) -> str:
    from hefesto_dualsense4unix.profiles.schema import ler_o_efeito_da_luz

    if not texto:
        return SEM_EFEITO
    if texto in proprios:
        return texto
    lido = ler_o_efeito_da_luz(texto)
    if lido is None or RITMO_DA_BASE.get(lido.base) != lido.ritmo:
        return texto
    if lido.base in BASES_SEM_COR_DA_LUZ:
        return token_da_base(lido.base) if not lido.cores else texto
    if cor is not None and lido.cores == (cor_da_base(cor),):
        return token_da_base(lido.base)
    return texto


def efeito_do_item(item: Any) -> str | None:
    from hefesto_dualsense4unix.profiles.schema import (
        RITMO_PADRAO_DA_LUZ,
        escrever_o_efeito_da_luz,
        ler_o_efeito_da_luz,
    )

    if not isinstance(item, dict):
        return None
    par = item.get("parametros")
    par = par if isinstance(par, dict) else {}
    cores = [c.strip() for c in str(par.get("cores") or "").split(",") if c.strip()]
    try:
        ritmo = int(par.get("ritmo", RITMO_PADRAO_DA_LUZ))
    except (TypeError, ValueError):
        ritmo = RITMO_PADRAO_DA_LUZ
    texto = escrever_o_efeito_da_luz(str(item.get("base") or ""), cores, ritmo)
    return texto if ler_o_efeito_da_luz(texto) is not None else None


def opcoes_do_efeito(biblioteca: dict[str, Any] | None = None,
                     escolhido: str | None = None,
                     cor: tuple[int, int, int] | None = None) -> str:
    import html as _html

    guardados = meus_efeitos("luz") if biblioteca is None else biblioteca
    proprios: list[tuple[str, str]] = []
    for nome, item in sorted(guardados.items()):
        valor = efeito_do_item(item)
        if valor is not None:
            proprios.append((nome, valor))
    partes = []
    for rotulo_do_grupo, nomes in GRUPOS_DA_LISTA:
        itens = "".join(
            _sem_efeito.opcao(DICA_SEM_EFEITO) if v == SEM_EFEITO
            else f'<option value="{v}">{_html.escape(rotulo_da_opcao(v))}</option>'
            for v in (n if n == SEM_EFEITO else token_da_base(n) for n in nomes))
        partes.append(f'<optgroup label="{rotulo_do_grupo}">{itens}</optgroup>')
    valores = frozenset(v for _, v in proprios)
    if (escolhido and escolhido not in valores
            and valor_da_lista_para(escolhido, valores, cor) == escolhido):
        from hefesto_dualsense4unix.profiles.schema import ler_o_efeito_da_luz

        lido = ler_o_efeito_da_luz(escolhido)
        if lido is not None:
            proprios.append((ROTULO_DA_BASE[lido.base], escolhido))
    if proprios:
        itens = "".join(
            f'<option value="{_html.escape(v, quote=True)}">{_html.escape(n)}</option>'
            for n, v in proprios)
        partes.append(f'<optgroup label="Seus efeitos">{itens}</optgroup>')
    return "".join(partes)


def efeito_do_controle(p: dict[str, Any] | None, uniq: str) -> str | None:
    if not isinstance(p, dict):
        return None
    leds = p.get("leds")
    do_perfil = leds.get(CAMPO_DO_EFEITO) if isinstance(leds, dict) else None
    alvo = chave_do_override(uniq)
    meu = next((v for k, v in (p.get("controllers") or {}).items()
                if chave_do_override(str(k)) == alvo), None)
    seus = meu.get("leds") if isinstance(meu, dict) else None
    if isinstance(seus, dict) and CAMPO_DO_EFEITO in seus:
        return seus[CAMPO_DO_EFEITO] or None
    return do_perfil or None


def perfil_da_lista_de_efeito(p: dict[str, Any] | None) -> dict[str, Any] | None:
    if p:
        return p
    try:
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            o_perfil_sem_perfil_ativo,
        )

        vista = o_perfil_sem_perfil_ativo()
        return vista.model_dump(mode="json", exclude_unset=True)
    except Exception:
        return p


def escolha_da_lista(p: dict[str, Any] | None, uniq: str,
                     proprios: frozenset[str] = frozenset(),
                     cor: tuple[int, int, int] | None = None) -> str:
    return valor_da_lista_para(
        efeito_do_controle(perfil_da_lista_de_efeito(p), uniq), proprios, cor)


@registrar("04-iluminacao.html")
def pacote(ctx: Contexto) -> dict[str, Any]:
    p = perfil.ativo_que_vale(ctx.state.get("active_profile"))
    modo_da_aba = _monta().modo_na_tela(modo_da_luz_do_perfil(p), ABA_DO_MODO)

    from hefesto_dualsense4unix.interface.cartao_do_controle import (
        cor_do_swatch,
        rotulo_lightbar,
    )

    donos: dict[int, dict[str, Any]] = {}
    for c in ctx.conectados:
        casa_dele = _da_mesa(ctx, str(c.get("uniq") or ""))
        if casa_dele:
            donos[_numero(ctx, c)] = casa_dele

    nomes_do_usuario = nomes_dos_donos()
    pecas = _as_pecas_da_mesa(ctx, p)
    cor_de = [peca["cor"] for peca in pecas]
    casas = as_casas_da_mesa(pecas)

    colunas: dict[str, dict[str, Any]] = {}
    luz_do_desenho: dict[str, tuple[str, int | None]] = {}
    biblioteca = meus_efeitos("luz")
    criados = valores_da_biblioteca(biblioteca)
    do_efeito = perfil_da_lista_de_efeito(p)
    listas_de_efeito: dict[str, str] = {}
    for c, cor_dele in zip(ctx.conectados, cor_de, strict=True):
        uniq = str(c.get("uniq") or "")
        crua = cor_do_swatch(c)
        b = brilho_aceso(c, p, uniq)
        pct = None if b is None else round(float(b) * 100)
        casa = _da_mesa(ctx, uniq)
        n = _numero(ctx, c)
        nome = str(casa.get("nome") or "—")
        via = str(casa.get("via") or (c.get("transport") or "").upper() or "—")
        recado, base = rotulo_lightbar(c, ctx.state)
        acesa = base if recado is None else None
        pedida = cor_dele if crua else None
        estado = estado_da_tira(recado)
        if casa.get("pref"):
            luz_do_desenho[str(casa["pref"])] = (_hex(acesa) if acesa else "", n)
            listas_de_efeito[f'[data-controle="{casa["pref"]}"] select.g4-efeito'] = (
                opcoes_do_efeito(biblioteca, efeito_do_controle(do_efeito, uniq), cor_dele))
        na_lista = escolha_da_lista(do_efeito, uniq, criados, cor_dele)
        identidade = " • ".join(partes_do_modelo(
            {"jogador": n, "dono": o_nome_de(nomes_do_usuario, uniq), "nome": nome, "via": via}))
        colunas[uniq] = {
            "brilho": "—" if pct is None else f"{pct}%",
            CAMPO_DO_EFEITO: na_lista,
            CAMPO_DA_DICA_DO_EFEITO: dica_do_efeito(na_lista),
            **_a_chegada.campos_da_coluna("luz", _a_chegada.chegada(
                ctx.state, c, "luz", anima=na_lista != SEM_EFEITO)),
            "brilho-pct": pct,
            "hex": _hex(pedida),
            "tons": fileira_de_tons(uniq, casas, "              "),
            "plastico": _cor_do_plastico(str(casa.get("cor") or "")),
            **({CAMPO_DO_DESENHO: colorway_do_aparelho(casa)}
               if a_pintura_alcanca_o_desenho() else {}),
            "luz": desenho_da_luz(_tinta(cor_escolhida(acesa, b)),
                                  1.0 if b is None else float(b), n,
                                  dica_da_luz(nome, via, recado or ""),
                                  estado=estado),
            ENDERECO_DA_INCERTA: "sim" if estado == INCERTA else "",
            "identidade": identidade,
            CAMPO_DA_DICA_DA_IDENTIDADE: identidade,
            "players": fileira_de_players(nome, n, donos,
                                          quantos=len(ctx.conectados)),
            **({ENDERECO_DO_BRILHO_DAS_LUZES: fileira_de_brilhos_das_luzes(
                brilho_das_luzes_acesas(c, p, uniq), "              ")}
               if a_pagina_tem_as_pilulas() else {}),
            **{endereco_do_anel(k):
               _cor_do_plastico(str((donos.get(k) or {}).get("cor") or ""))
               for k in NUMEROS},
        }
    return {
        "colunas": colunas,
        LUGAR_VAZIO: {**o_lugar_vazio(), **_a_chegada.do_lugar_vazio(ctx.state, ("luz",))},
        GESTO_DO_MODO: modo_da_aba,
        f"{GESTO_DO_MODO}-{MODO_AUTOMATICO}": "sim" if modo_da_aba == MODO_AUTOMATICO else "",
        f"{GESTO_DO_MODO}-{MODO_PERSONALIZADO}": "sim" if modo_da_aba == MODO_PERSONALIZADO else "",
        **_monta().campo_da_extensao(GESTO_DO_MODO, ABA_DO_MODO, modo_da_aba),
        "sem_dono": {},
        "blocos": {**listas_de_efeito,
                   "#plastico-vivo": (_folha_do_plastico(ctx.mesa, CAIXA_DA_COLUNA)
                                      + folha_da_luz(luz_do_desenho))},
        "cobertura": {"pintados": sum(len(v) for v in colunas.values()),
                      "sem_dono": len(SEM_DONO)},
    }


from . import gesto  # noqa: E402


def _uniq(o: dict[str, Any]) -> str:
    return str(o.get("uniq") or "")


def sem_resposta_do_daemon() -> RuntimeError:
    from hefesto_dualsense4unix.app.actions import lightbar_actions
    from hefesto_dualsense4unix.app.ipc_bridge import erro_sem_resposta

    return erro_sem_resposta(parado=str(lightbar_actions._AVISO_HEFESTO_DESLIGADO))


def _so_abriu_o_seletor(o: dict[str, Any]) -> bool:
    return (str(o.get("tipo") or "").lower() == "input"
            and str(o.get("evento") or "").lower() == "click")


def _o_dono_da_frase() -> Any:
    from hefesto_dualsense4unix.app.actions.lightbar_actions import (
        LightbarActionsMixin,
    )

    return LightbarActionsMixin


class _Janela:
    _alvo_de_edicao: Any
    _edit_target_uniq: str | None
    _edit_target_label: str | None
    _target_uniq_by_index: dict[int, str | None]
    _modo_nativo_ligado: bool
    _coop_ligado: bool

    __slots__ = ("_alvo_de_edicao", "_coop_ligado", "_edit_target_label",
                 "_edit_target_uniq", "_modo_nativo_ligado", "_target_uniq_by_index")

    def _edit_uniq(self) -> Any:
        return _o_dono_da_frase()._edit_uniq(self)

    def _uniqs_conectados(self) -> list[str]:
        return list(_o_dono_da_frase()._uniqs_conectados(self))

    def _quantos_recebem_o_desenho(self) -> int:
        return int(_o_dono_da_frase()._quantos_recebem_o_desenho(self))


def _janela_do_desfecho(ctx: Contexto, uniq: str, rotulo: str = "") -> Any:
    from hefesto_dualsense4unix.app.alvo_de_edicao import definir_alvo

    janela = _Janela()
    definir_alvo(janela, uniq or None, rotulo or None)
    janela._target_uniq_by_index = {
        int(c.get("index") or i): (str(c.get("uniq") or "") or None)
        for i, c in enumerate(ctx.conectados)}
    janela._modo_nativo_ligado = bool(ctx.state.get("native_mode"))
    janela._coop_ligado = o_coop_manda(ctx.state)
    return janela


def _nome_da_coluna(ctx: Contexto, uniq: str) -> str:
    casa = _da_mesa(ctx, uniq)
    return str(casa.get("nome") or "")


def _textos_do_desfecho(brilho: float | None) -> tuple[str, str]:
    from hefesto_dualsense4unix.app.actions import lightbar_actions

    pct = 100 if brilho is None else round(brilho * 100)
    return (str(lightbar_actions._ASSUNTO_COR).format(pct=pct),
            str(lightbar_actions._TOAST_COR_ENVIADA).format(pct=pct))


_DO_PERFIL: Any = object()


def _escrever_a_cor(ctx: Contexto, p: Any, uniq: str,
                    rgb: tuple[int, int, int], *,
                    escolha: bool = False,
                    brilho: Any = _DO_PERFIL) -> str | None:
    from hefesto_dualsense4unix.app.actions.lightbar_actions import frase_do_envio

    recado: str | None = None
    if escolha:
        rgb, recado = _sem_repetir_a_cor_do_vizinho(ctx, uniq, rgb)
    cru: dict[str, Any] | None = None
    if brilho is _DO_PERFIL:
        cru = perfil.ativo_que_vale(ctx.state.get("active_profile"))
        brilho = brilho_aceso(ctx.por_uniq(uniq), cru, uniq)
    religar = bool(escolha and brilho is not None and float(brilho) <= 0.0)
    if religar:
        brilho = _o_brilho_de_religar(
            cru if cru is not None else perfil.ativo_que_vale(ctx.state.get("active_profile")),
            uniq)
    corpo = p.led_set_detalhado(rgb, brightness=brilho, uniq=uniq)
    if corpo is None:
        raise sem_resposta_do_daemon()
    assunto, enviado = _textos_do_desfecho(brilho)
    frase = frase_do_envio(assunto, enviado, corpo,
                           _janela_do_desfecho(ctx, uniq, _nome_da_coluna(ctx, uniq)))
    if frase != enviado:
        raise RuntimeError(frase)
    if escolha:
        _guardar_a_cor_no_perfil(ctx, uniq, rgb, religar=religar)
    return recado


def _o_brilho_de_religar(cru: dict[str, Any] | None, uniq: str) -> float:
    leds = (cru or {}).get("leds") if isinstance(cru, dict) else None
    try:
        do_perfil = float(leds.get("lightbar_brightness", 1.0)) if isinstance(
            leds, dict) else 1.0
    except (TypeError, ValueError):
        do_perfil = 1.0
    for candidato in (brilho_do_controle(cru, uniq), do_perfil):
        if candidato is not None and 0.0 < candidato <= 1.0:
            return candidato
    return 1.0


def _guardar_a_cor_no_perfil(ctx: Contexto, uniq: str,
                             rgb: tuple[int, int, int], *,
                             religar: bool = False) -> None:
    nome = perfil.nome_do_ativo(ctx.state).strip()
    dele = next((c for c in ctx.conectados
                 if str(c.get("uniq") or "") == uniq), None)
    numero = _numero(ctx, dele) if dele is not None else None
    perfil._com_o_src()
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import gravar_pelo_gesto

    efeito = _a_base_na_cor_nova(ctx, nome, dele, rgb) if dele is not None else None
    with contextlib.suppress(OSError):
        gravar_pelo_gesto(
            "luz", nome,
            lambda prof: _com_a_cor_gravada(prof, uniq, rgb, numero, religar=religar,
                                            efeito=efeito),
            uniq=uniq, origem="interface-nova")


def _a_base_na_cor_nova(ctx: Contexto, nome: str, c: dict[str, Any],
                        rgb: tuple[int, int, int]) -> str | None:
    from hefesto_dualsense4unix.profiles.schema import escrever_o_efeito_da_luz

    cru = perfil.ativo_que_vale(nome)
    uniq = str(c.get("uniq") or "")
    hoje = valor_da_lista_para(efeito_do_controle(perfil_da_lista_de_efeito(cru), uniq),
                               valores_da_biblioteca(), _a_cor_de_agora(ctx, cru, c))
    base = base_do_token(hoje)
    if base is None or base in BASES_SEM_COR_DA_LUZ:
        return None
    r, g, b = cor_da_base(rgb)
    return escrever_o_efeito_da_luz(base, [f"{r:02X}{g:02X}{b:02X}"], RITMO_DA_BASE[base])


def _a_cor_guardada(cru: dict[str, Any] | None,
                    uniq: str) -> tuple[int, int, int] | None:
    dono = ((cru or {}).get("controllers") or {}).get(chave_do_override(uniq))
    rgb = ((dono or {}).get("leds") or {}).get("lightbar")
    if not rgb or len(tuple(rgb)) < 3:
        return None
    r, g, b = tuple(rgb)[:3]
    from hefesto_dualsense4unix.core.led_control import cor_escolhida as a_cor_nao_e_o_preto

    return a_cor_nao_e_o_preto((int(r), int(g), int(b)))


def _a_cor_guardada_que_vale(ctx: Contexto, cru: dict[str, Any] | None,
                             c: dict[str, Any]) -> tuple[int, int, int] | None:
    from hefesto_dualsense4unix.core.led_control import (
        LEGADO,
        PecaDaMesa,
        fosseis,
        player_slot_color,
    )
    from hefesto_dualsense4unix.interface.cartao_do_controle import cor_do_swatch

    uniq = str(c.get("uniq") or "")
    guardada = _a_cor_guardada(cru, uniq)
    if guardada is None:
        return None
    dono = ((cru or {}).get("controllers") or {}).get(chave_do_override(uniq))
    para = ((dono or {}).get("leds") or {}).get("lightbar_para_o_numero")
    numero = _numero(ctx, c)
    procedencia = LEGADO if para is None else para
    if not automatico_do_perfil(cru):
        sem_paleta = PecaDaMesa(uniq=uniq, pedida=guardada, do_numero=None,
                                procedencia=procedencia, numero=numero)
        luz = _o_tom_que_acende(cor_do_swatch(c), brilho_aceso(c, cru, uniq))
        return None if luz is not None and uniq in fosseis([sem_paleta]) else guardada
    mesa = [PecaDaMesa(uniq=uniq, pedida=guardada,
                       do_numero=player_slot_color(numero),
                       procedencia=procedencia, numero=numero,
                       do_plastico=_tom_do_plastico(c))]
    for outro in ctx.conectados:
        dele = str(outro.get("uniq") or "")
        if dele and dele != uniq:
            mesa.append(PecaDaMesa(uniq=dele, pedida=None,
                                   do_numero=player_slot_color(_numero(ctx, outro)),
                                   numero=_numero(ctx, outro),
                                   do_plastico=_tom_do_plastico(outro)))
    return None if uniq in fosseis(mesa) else guardada


def _tom_do_plastico(c: dict[str, Any]) -> tuple[int, int, int] | None:
    from hefesto_dualsense4unix.integrations.cor_do_plastico import (
        tom_da_luz_do_nome,
    )

    for chave in ("modelo", "cor"):
        tom = tom_da_luz_do_nome(str(c.get(chave) or ""))
        if tom is not None:
            return tom
    return None


def _a_cor_do_global(cru: dict[str, Any] | None) -> tuple[int, int, int] | None:
    from hefesto_dualsense4unix.core.led_control import (
        cor_escolhida as a_cor_nao_e_o_preto,
    )

    leds = (cru or {}).get("leds") if isinstance(cru, dict) else None
    rgb = leds.get("lightbar") if isinstance(leds, dict) else None
    if not rgb or len(tuple(rgb)) < 3:
        return None
    try:
        r, g, b = (int(c) for c in tuple(rgb)[:3])
    except (TypeError, ValueError):
        return None
    return a_cor_nao_e_o_preto((r, g, b))


@gesto("04-iluminacao.html", "cor", grava="gravar_pelo_gesto")
def cor(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    _nao_no_automatico(ctx)
    from hefesto_dualsense4unix.core.led_control import hex_to_rgb

    uniq = _uniq(o)
    if not uniq:
        raise ValueError("cor: o clique não disse em qual controle")
    pedido = str(o.get("hex") or "")
    if not pedido:
        raise ValueError(
            "cor: o clique não disse qual tom. Todo botão da fileira manda o "
            "próprio hex; quem mandava a cor por outro campo era o seletor de "
            "cores do sistema, que saiu da guia em 11/09/2026")
    recado = _escrever_a_cor(ctx, p, uniq, hex_to_rgb(pedido), escolha=True)
    return {"recado": recado} if recado else None


def _sem_repetir_a_cor_do_vizinho(
    ctx: Contexto, uniq: str, rgb: tuple[int, int, int]
) -> tuple[tuple[int, int, int], str | None]:

    cru = perfil.ativo_que_vale(ctx.state.get("active_profile"))
    casas = as_casas_da_mesa(_as_pecas_da_mesa(ctx, cru))
    outros = os_outros_donos(casas, a_chave_da_cor(rgb), uniq)
    if not outros:
        return rgb, None
    raise RuntimeError(
        f"O {outros[0]['nome']} já está nesse tom: duas peças nunca ficam da "
        f"mesma cor. Nada mudou — escolha outro tom.")


def _as_pecas_da_mesa(ctx: Contexto, cru: dict[str, Any]
                      ) -> list[dict[str, Any]]:
    pecas = []
    for c in ctx.conectados:
        uniq = str(c.get("uniq") or "")
        casa = _da_mesa(ctx, uniq)
        pecas.append({
            "quem": uniq,
            "cor": _a_cor_de_agora(ctx, cru, c),
            "nome": _quem_e(ctx, c),
            "numero": _numero(ctx, c),
            "plastico": plastico_da_linha(str(casa.get("cor") or "")),
        })
    return pecas


def _quem_e(ctx: Contexto, c: dict[str, Any]) -> str:
    modelo = str(_da_mesa(ctx, str(c.get("uniq") or "")).get("nome") or "").strip()
    numero = f"P{_numero(ctx, c)}"
    return f"{numero} ({modelo})" if modelo else numero


def _pct_pedido(o: dict[str, Any]) -> int:
    from hefesto_dualsense4unix.app.draft_config import LedsDraft

    cru = str(o.get("valor") or "").strip()
    try:
        return int(LedsDraft(lightbar_brightness=int(float(cru))).lightbar_brightness)
    except (TypeError, ValueError) as erro:
        raise ValueError(
            f"brilho: o trilho mandou {cru!r}, que não é uma porcentagem de "
            f"0 a 100 ({erro})") from erro


def _fracao_do_disco(pct: int) -> float:
    from hefesto_dualsense4unix.app.draft_config import (
        LedsDraft,
        _leds_draft_to_config,
    )

    so_o_brilho = _leds_draft_to_config(LedsDraft(lightbar_brightness=pct),
                                        only_fields={"lightbar_brightness"})
    return float(so_o_brilho.lightbar_brightness)


def _com_o_brilho_gravado(prof: Any, uniq: str, pct: int) -> Any:
    from hefesto_dualsense4unix.profiles.schema import ControllerOverrides

    fracao = _fracao_do_disco(pct)
    chave = chave_do_override(uniq)
    atuais = dict(prof.controllers or {})
    dele = atuais.get(chave) or ControllerOverrides()
    antes = dele.leds
    if antes is None:
        from hefesto_dualsense4unix.app.draft_config import (
            LedsDraft,
            _leds_draft_to_config,
        )

        novos = _leds_draft_to_config(LedsDraft(lightbar_brightness=pct),
                                      only_fields={"lightbar_brightness"})
    else:
        if antes.lightbar_brightness == fracao:
            return None
        novos = antes.model_copy(update={"lightbar_brightness": fracao})
    atuais[chave] = dele.model_copy(update={"leds": novos})
    return prof.model_copy(update={"controllers": atuais})


@gesto("04-iluminacao.html", "brilho", grava="gravar_pelo_gesto")
def brilho(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    _nao_no_automatico(ctx)
    uniq = _uniq(o)
    if not uniq:
        raise ValueError("brilho: o clique não disse em qual controle")
    if _so_abriu_o_seletor(o):
        return None
    pct = _pct_pedido(o)

    nome = perfil.nome_do_ativo(ctx.state).strip()

    from hefesto_dualsense4unix.interface.cartao_do_controle import rotulo_lightbar

    dele = next((c for c in ctx.conectados if str(c.get("uniq") or "") == uniq), None)
    if dele is None:
        raise RuntimeError(
            "este controle não está ligado agora — não há barra em que "
            "aplicar o brilho.")
    antes = perfil.ativo_que_vale(nome)
    recado, _base = rotulo_lightbar(dele, ctx.state)

    perfil._com_o_src()
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import gravar_pelo_gesto

    gravar_pelo_gesto("luz", nome, lambda prof: _com_o_brilho_gravado(prof, uniq, pct),
                      uniq=uniq, origem="interface-nova")

    alvo = _a_cor_guardada_que_vale(ctx, antes, dele) or _a_cor_de_agora(ctx, antes, dele)
    _escrever_a_cor(ctx, p, uniq, alvo, brilho=_fracao_do_disco(pct))
    if recado is not None:
        return {"recado": f"Brilho em {pct}%. {recado}."}
    return None


def _com_o_brilho_das_luzes_gravado(prof: Any, uniq: str, palavra: str) -> Any:
    from hefesto_dualsense4unix.profiles.schema import ControllerOverrides, LedsConfig

    chave = chave_do_override(uniq)
    atuais = dict(prof.controllers or {})
    dele = atuais.get(chave) or ControllerOverrides()
    antes = dele.leds
    if antes is None:
        novos = LedsConfig.model_validate({"player_led_brightness": palavra})
    else:
        if ("player_led_brightness" in antes.model_fields_set
                and antes.player_led_brightness == palavra):
            return None
        novos = antes.model_copy(update={"player_led_brightness": palavra})
    atuais[chave] = dele.model_copy(update={"leds": novos})
    return prof.model_copy(update={"controllers": atuais})


@gesto("04-iluminacao.html", GESTO_DO_BRILHO_DAS_LUZES, grava="gravar_pelo_gesto")
def brilho_luzes(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    _nao_no_automatico(ctx)
    from hefesto_dualsense4unix.core.led_control import BRILHOS_DAS_LUZES

    uniq = _uniq(o)
    if not uniq:
        raise ValueError("brilho-luzes: o clique não disse em qual controle")
    palavra = str(o.get("luzes") or "").strip()
    if palavra not in BRILHOS_DAS_LUZES:
        raise ValueError(
            f"brilho-luzes: a pílula mandou {palavra!r}, e as palavras são "
            f"{', '.join(BRILHOS_DAS_LUZES)}")
    nome = perfil.nome_do_ativo(ctx.state).strip()
    perfil._com_o_src()
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import gravar_pelo_gesto

    gravar_pelo_gesto(
        "luz", nome, lambda prof: _com_o_brilho_das_luzes_gravado(prof, uniq, palavra),
        uniq=uniq, origem="interface-nova")
    if p.player_led_brightness_set_detalhado(palavra, uniq=uniq) is None:
        raise sem_resposta_do_daemon()
    return None


def _a_cor_de_agora(ctx: Contexto, cru: dict[str, Any],
                    c: dict[str, Any]) -> tuple[int, int, int]:
    from hefesto_dualsense4unix.interface.cartao_do_controle import cor_do_swatch

    uniq = str(c.get("uniq") or "")
    efetiva = cor_do_swatch(c)
    tom = _o_tom_que_acende(efetiva, brilho_aceso(c, cru, uniq))
    if tom is not None:
        return tom
    if modo_da_luz_do_perfil(cru) == MODO_AUTOMATICO:
        return _a_cor_automatica(ctx, cru, c)
    guardada = _a_cor_guardada_que_vale(ctx, cru, c)
    if guardada is not None:
        return guardada
    if not automatico_do_perfil(cru):
        do_global = _a_cor_do_global(cru)
        if do_global is not None:
            return do_global
        if efetiva and tuple(efetiva)[:3] != (0, 0, 0):
            r, g, b = tuple(efetiva)[:3]
            return (int(r), int(g), int(b))
    return _a_cor_automatica(ctx, cru, c)


def _com_a_cor_gravada(prof: Any, uniq: str, rgb: tuple[int, int, int],
                       numero: int | None = None, *, religar: bool = False,
                       efeito: str | None = None) -> Any:
    from hefesto_dualsense4unix.profiles.schema import ControllerOverrides, LedsConfig

    chave = chave_do_override(uniq)
    atuais = dict(prof.controllers or {})
    dele = atuais.get(chave) or ControllerOverrides()
    antes = dele.leds
    campos: dict[str, Any] = {"lightbar": rgb}
    if efeito is not None:
        campos[CAMPO_DO_EFEITO] = efeito
    if numero is not None:
        campos["lightbar_para_o_numero"] = int(numero)
    if religar:
        proprio = antes is not None and "lightbar_brightness" in antes.model_fields_set
        if antes is not None and proprio and float(antes.lightbar_brightness) <= 0.0:
            antes = LedsConfig.model_validate({
                k: getattr(antes, k) for k in antes.model_fields_set
                if k != "lightbar_brightness"})
            proprio = False
        if not proprio and float(getattr(prof.leds, "lightbar_brightness", 1.0)) <= 0.0:
            campos["lightbar_brightness"] = 1.0
    novos = (LedsConfig(**campos) if antes is None
             else antes.model_copy(update=campos))
    atuais[chave] = dele.model_copy(update={"leds": novos})
    return prof.model_copy(update={"controllers": atuais})


_RECADO_DO_AUTOMATICO = (
    "Modo automático: cada controle acende a cor do estilo do perfil, a do plástico dele ou a "
    "do número, e duas "
    "nunca ficam iguais. A cor que você escolheu para cada um fica guardada e volta no "
    "modo personalizado.")

_RECADO_DO_PERSONALIZADO = (
    "Modo personalizado: valem a cor, o brilho e as luzes que você escolher. Guardei a "
    "cor de cada controle que ainda não tinha uma, para nenhuma se perder e nenhuma "
    "se repetir.")


ABA_DO_MODO = "04"


def _monta() -> Any:
    import monta

    return monta


@gesto("04-iluminacao.html", GESTO_DO_MODO, grava="gravar_pelo_gesto")
def modo_da_luz(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    pedido = str(o.get("modo") or "")
    if not _monta().pedido_da_aba(pedido, ABA_DO_MODO):
        raise ValueError(
            f"{GESTO_DO_MODO}: o clique não disse qual modo. Cada botão do par manda o "
            f"`data-modo`; um pedido sem ele não vem da tela")

    nome = perfil.nome_do_ativo(ctx.state).strip()
    perfil._com_o_src()
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import gravar_pelo_gesto

    cru = perfil.ativo_que_vale(nome)
    if _monta().modo_na_tela(modo_da_luz_do_perfil(cru), ABA_DO_MODO) == pedido:
        return None

    def _virar(prof: Any) -> Any:
        if pedido != MODO_AUTOMATICO:
            for c in ctx.conectados:
                uniq = str(c.get("uniq") or "")
                if not uniq or _a_cor_guardada_que_vale(ctx, cru, c) is not None:
                    continue
                prof = _com_a_cor_gravada(
                    prof, uniq, _a_cor_de_agora(ctx, cru, c), _numero(ctx, c))
        leds = prof.leds.model_copy(update={
            "modo": pedido, "auto_player_colors": pedido == MODO_AUTOMATICO})
        return prof.model_copy(update={"leds": leds})

    gravar_pelo_gesto("luz", nome, _virar, origem="interface-nova")
    perfil.reaplicar(nome, ctx, p)
    if pedido not in (MODO_AUTOMATICO, MODO_PERSONALIZADO):
        return {"recado": f"Luz no {_monta().rotulo_do_modo(pedido, ABA_DO_MODO)}."}
    return {"recado": (_RECADO_DO_AUTOMATICO if pedido == MODO_AUTOMATICO
                       else _RECADO_DO_PERSONALIZADO)}


def _com_o_efeito_gravado(prof: Any, uniq: str, efeito: str | None, *,
                          religar: bool = False) -> Any:
    from hefesto_dualsense4unix.profiles.schema import ControllerOverrides, LedsConfig

    chave = chave_do_override(uniq)
    atuais = dict(prof.controllers or {})
    dele = atuais.get(chave) or ControllerOverrides()
    antes = dele.leds
    campos: dict[str, Any] = {CAMPO_DO_EFEITO: efeito}
    if religar:
        proprio = antes is not None and "lightbar_brightness" in antes.model_fields_set
        if antes is not None and proprio and float(antes.lightbar_brightness) <= 0.0:
            antes = LedsConfig.model_validate({
                k: getattr(antes, k) for k in antes.model_fields_set
                if k != "lightbar_brightness"})
            proprio = False
        if not proprio and float(getattr(prof.leds, "lightbar_brightness", 1.0)) <= 0.0:
            campos["lightbar_brightness"] = 1.0
    novos = LedsConfig(**campos) if antes is None else antes.model_copy(update=campos)
    atuais[chave] = dele.model_copy(update={"leds": novos})
    return prof.model_copy(update={"controllers": atuais})


@gesto("04-iluminacao.html", GESTO_DO_EFEITO, grava="gravar_pelo_gesto")
def efeito_da_luz(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    from hefesto_dualsense4unix.profiles.schema import (
        escrever_o_efeito_da_luz,
        ler_o_efeito_da_luz,
    )

    _nao_no_automatico(ctx)
    uniq = _uniq(o)
    if not uniq:
        raise ValueError(f"{GESTO_DO_EFEITO}: o clique não disse em qual controle")
    pedido = str(_sem_efeito.do_clique(str(o.get("valor") or "").strip()))
    base = base_do_token(pedido)
    if pedido.startswith(PREFIXO_DA_BASE) and base is None:
        raise ValueError(f"{GESTO_DO_EFEITO}: a lista não tem a base {pedido!r}")
    efeito = None if pedido == SEM_EFEITO else pedido
    if base is None and efeito is not None and ler_o_efeito_da_luz(efeito) is None:
        raise ValueError(
            f"{GESTO_DO_EFEITO}: o valor {pedido!r} não é um efeito. A lista oferece "
            f"{SEM_EFEITO!r}, uma base ou um efeito que você criou")

    nome = perfil.nome_do_ativo(ctx.state).strip()
    perfil._com_o_src()
    cru = perfil.ativo_que_vale(nome)
    dele = next((c for c in ctx.conectados if str(c.get("uniq") or "") == uniq), None)
    if base is not None:
        if dele is None:
            raise ValueError(f"{GESTO_DO_EFEITO}: o controle da coluna não está ligado")
        cor = _a_cor_de_agora(ctx, cru, dele)
        r, g, b = cor_da_base(cor)
        cores = [] if base in BASES_SEM_COR_DA_LUZ else [f"{r:02X}{g:02X}{b:02X}"]
        efeito = escrever_o_efeito_da_luz(base, cores, RITMO_DA_BASE[base])
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import gravar_pelo_gesto

    gravar_pelo_gesto(
        "luz", nome,
        lambda prof: _com_o_efeito_gravado(prof, uniq, efeito, religar=efeito is not None),
        uniq=uniq, origem="interface-nova")
    return None


_RECONCILIAR_O_COOP = "coop.sync"


def _pares_da_troca(ctx: Contexto, uniq: str, n: int) -> list[tuple[str, int]]:
    velho = 0
    parceiro = ""
    for c in ctx.conectados:
        chave = str(c.get("uniq") or "")
        if not chave:
            continue
        numero = _numero(ctx, c)
        if chave == uniq:
            velho = numero
        elif numero == n:
            parceiro = chave
    pares = [(uniq, n)]
    if parceiro and velho:
        pares.append((parceiro, velho))
    return pares


def _acender_o_numero(ctx: Contexto, p: Any, uniq: str, n: int) -> str:
    from hefesto_dualsense4unix.core.led_control import player_led_pattern

    if o_coop_manda(ctx.state):
        if not p.chamar(_RECONCILIAR_O_COOP):
            raise RuntimeError(
                f"o número deste controle mudou para {n}, mas as cinco "
                f"lâmpadas não.")
        return ""

    recado = ""
    for alvo, numero in _pares_da_troca(ctx, uniq, n):
        bits = tuple(player_led_pattern(numero))
        corpo = p.player_leds_set_detalhado(bits, uniq=alvo)
        if corpo is None:
            raise sem_resposta_do_daemon()
        recado = _cobrar_a_frase_do_desenho(ctx, alvo, bits, corpo) or recado
    return recado


def _o_recado(frase: str) -> dict[str, Any] | None:
    return {"recado": frase} if frase else None


def _o_aviso_dos_n(janela: Any) -> str:
    quantos = int(janela._quantos_recebem_o_desenho())
    if quantos < 2:
        return ""
    from hefesto_dualsense4unix.app.actions.lightbar_actions import (
        _AVISO_MESMO_DESENHO_NOS_QUATRO,
    )

    return str(_AVISO_MESMO_DESENHO_NOS_QUATRO.format(n=quantos))


def _cobrar_a_frase_do_desenho(ctx: Contexto, uniq: str,
                               bits: tuple[bool, ...], corpo: Any) -> str:
    dono = _o_dono_da_frase()
    janela = _janela_do_desfecho(ctx, uniq, _nome_da_coluna(ctx, uniq))
    descricao = dono._descreve_player_leds(bits)

    def diz(qual: Any) -> str:
        return str(dono._msg_do_desenho(
            janela, ok=True, motivo=None, corpo=qual, descricao=descricao,
            feito="atualizado", fazer="atualizar"))

    feliz = diz({"status": "ok", "aplicado_em": [uniq], "guardado_em": []})
    frase = diz(corpo)
    if frase != feliz:
        raise RuntimeError(frase)
    aviso = _o_aviso_dos_n(janela)
    if not aviso:
        return ""
    if aviso not in frase:
        raise RuntimeError(
            f"o número mudou em {janela._quantos_recebem_o_desenho()} "
            f"controles.")
    return frase


@gesto("04-iluminacao.html", "player")
def player(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    _nao_no_automatico(ctx)
    uniq = _uniq(o)
    try:
        n = int(str(o.get("player") or "0"))
    except ValueError:
        n = 0
    if not uniq or not e_jogador_da_mesa(n):
        raise ValueError(
            f"player: preciso do controle e de um número 1..{JOGADORES_NA_MESA} (veio {n})"
        )
    ok, motivo = p.identity_number_set(uniq, n)
    if not ok:
        raise RuntimeError(motivo or "não consegui trocar o número")
    return _o_recado(_acender_o_numero(ctx, p, uniq, n))


PONTE = {"led_set_detalhado", "identity_number_set",
         "player_leds_set_detalhado", "player_led_brightness_set_detalhado",
         "chamar", "profile_switch"}
METODOS = {"coop.sync"}


PAGINA = "04-iluminacao.html"
PISO_DA_ABA = 6
PROVAS = [
    {"pagina": PAGINA, "gesto": "cor", "clique": {"hex": "#FF8000"},
     "chama": [("led_set_detalhado", [(255, 128, 0)],
                {"uniq": "aa:bb:cc:00:00:01"})]},
    {"pagina": PAGINA, "gesto": "player", "clique": {"player": "2"},
     "chama": [("identity_number_set", ["aa:bb:cc:00:00:01", 2], {}),
               ("player_leds_set_detalhado", [(False, True, False, True, False)],
                {"uniq": "aa:bb:cc:00:00:01"})]},
]


def _a_cor_automatica(ctx: Contexto, cru: dict[str, Any] | None,
                      c: dict[str, Any]) -> tuple[int, int, int]:
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import luz_automatica

    estilo = (cru or {}).get("estilo") if isinstance(cru, dict) else None
    return luz_automatica(estilo, _numero(ctx, c), _tom_do_plastico(c))[0]
