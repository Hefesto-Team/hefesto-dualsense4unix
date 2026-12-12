#!/usr/bin/env python3
from __future__ import annotations

import re
import sys
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any, get_args

from hefesto_dualsense4unix.app import gui_prefs as _prefs
from hefesto_dualsense4unix.app.actions import perfis_web as _tela
from hefesto_dualsense4unix.core.jogadores_na_mesa import e_jogador_da_mesa
from hefesto_dualsense4unix.integrations.jogos_locais import LANCADOR_DIRETO
from hefesto_dualsense4unix.profiles import jogo_desinstalado as _catalogo
from hefesto_dualsense4unix.profiles.jogo_desinstalado import (
    FotoDoCatalogo as _FotoDoCatalogo,
)
from hefesto_dualsense4unix.profiles.jogo_desinstalado import fora_do_disco as _fora_do_disco
from hefesto_dualsense4unix.profiles.schema import AlvoDoPerfil, EventoDoPerfil
from hefesto_dualsense4unix.profiles.simple_match import (
    PROCEDENCIA_DA_NAVEGACAO,
    PROCEDENCIA_DA_STEAM,
    PROCEDENCIA_DE_QUALQUER_JOGO,
    SEPARADOR_DA_PROCEDENCIA,
)

from . import (
    TODOS_OS_LUGARES,
    TRAVESSAO,
    Contexto,
    ao_abrir,
    perfil,
    registrar,
)

SEM_DONO: dict[str, str] = {}


SECOES_DA_COLUNA: tuple[str, ...] = (
    "leds", "triggers", "rumble", "speaker", "mic", "sensores",
    "movimento", "ativacao", "analogicos")

ESPERANDO_O_ESQUEMA: frozenset[str] = frozenset()


_ESCOLHIDO: str = ""

_VISTO: tuple[str, str] = ("", "")


def _escolhido(todos: list[dict[str, Any]], ativo: str) -> str:
    global _ESCOLHIDO, _VISTO
    nomes = {p["nome"] for p in todos}
    if _ESCOLHIDO and _ESCOLHIDO not in nomes:
        _ESCOLHIDO = ""
    ativo_visto, linha_vista = _VISTO
    if ativo_visto and ativo != ativo_visto and ativo in nomes and linha_vista == _ESCOLHIDO:
        _ESCOLHIDO = ativo
    if not _ESCOLHIDO and ativo in nomes:
        _ESCOLHIDO = ativo
    _VISTO = (ativo, _ESCOLHIDO)
    return _ESCOLHIDO or ativo


_PROCURA: str = ""

_RECUSA_DO_JOGO: tuple[str, str] = ("", "")

FRASE_DO_FREESTYLE = "Freestyle é o botão do controle, não um jogo"


def _esquecer_a_recusa_do_jogo() -> None:
    global _RECUSA_DO_JOGO
    _RECUSA_DO_JOGO = ("", "")

TABELA_DA_LISTA = "10-perfis.lista"

TABELA_DA_GUARDA = "10-perfis.guarda"

COLUNAS_DA_LISTA = ("nome", "criado", "modificado")

_NOME_DA_COLUNA = {"nome": "Nome", "criado": "Criado em", "modificado": "Modificado em"}

COLUNAS_DE_DATA = ("criado", "modificado")


def _sem_acento(texto: str) -> str:
    from hefesto_dualsense4unix.profiles.slug import slugify
    try:
        return slugify(texto)
    except ValueError:
        return ""


def _casa(linha: dict[str, Any], termo: str) -> bool:
    alvo = " ".join(str(linha.get(c) or "") for c in ("nome", "quando", "dica"))
    return termo in _sem_acento(alvo)


def _filtrada(lista: list[dict[str, Any]]) -> list[dict[str, Any]]:
    termo = _sem_acento(_PROCURA)
    if not termo:
        return list(lista)
    return [x for x in lista if _casa(x, termo)]


def _chave_da_ordem(coluna: str) -> Callable[[dict[str, Any]], Any]:
    if coluna in COLUNAS_DE_DATA:
        def por_data(x: dict[str, Any]) -> tuple[int, float, str]:
            try:
                quando = datetime.fromisoformat(str(x.get(f"{coluna}_iso") or ""))
            except ValueError:
                return (1, 0.0, "")
            return (0, -quando.timestamp(), "")
        return por_data

    def por_texto(x: dict[str, Any]) -> tuple[int, float, str]:
        return (0, 0.0, _sem_acento(str(x.get(coluna) or "")))
    return por_texto


def _seta_da_coluna(coluna: str) -> str:
    escolhida, sentido = _prefs.ordem_da_tabela(TABELA_DA_LISTA)
    if coluna != escolhida:
        return ""
    return "↓" if sentido == "desc" else "↑"


def _larguras_em_texto(tabela: str) -> str:
    larguras = _prefs.larguras_da_tabela(tabela)
    return "·".join(f"{c}:{px}" for c, px in sorted(larguras.items()))


def _ordenada(lista: list[dict[str, Any]]) -> list[dict[str, Any]]:
    coluna, sentido = _prefs.ordem_da_tabela(TABELA_DA_LISTA)
    if coluna not in COLUNAS_DA_LISTA:
        return list(lista)
    sem_data = [x for x in lista if coluna in COLUNAS_DE_DATA and not x.get(f"{coluna}_iso")]
    com_data = [x for x in lista if x not in sem_data]
    return sorted(com_data, key=_chave_da_ordem(coluna), reverse=(sentido == "desc")) + sem_data


SEGUNDOS_PARA_CONFIRMAR = 8.0
ROTULO_DO_QUE_VALE = "Remover o que vale?"
CAMPO_DA_PERGUNTA_DO_REMOVER = "perfis.remover-pergunta"

_DESFECHO: tuple[str, float] | None = None

SEGUNDOS_DO_DESFECHO = 30.0


def _com_a_carona(frase: str) -> str:
    from hefesto_dualsense4unix.app.actions import carona_do_wrapper as carona

    if not carona.ligada():
        return frase
    try:
        resultado = carona.passada(completa=True)
    except Exception:
        return frase
    curta = getattr(resultado, "frase_curta", "") or resultado.frase
    return f"{frase} · {curta}" if resultado.frase else frase


def _dizer(frase: str, **campos: Any) -> dict[str, Any]:
    global _CARONA_PENDENTE
    if _CARONA_PENDENTE:
        frase = f"{frase} · {_CARONA_PENDENTE}" if frase else _CARONA_PENDENTE
        _CARONA_PENDENTE = ""
    _anotar(frase)
    return {"mesa": {"perfis.desfecho": "", **campos}, "relato": frase}


def _anotar(frase: str) -> None:
    global _DESFECHO
    _DESFECHO = None
    if frase:
        print(f"[desfecho] {PAGINA} · {frase}", file=sys.stderr)


def _desfecho_para_a_tela() -> str:
    global _DESFECHO
    if _DESFECHO is None:
        return ""
    frase, quando = _DESFECHO
    if time.monotonic() - quando >= SEGUNDOS_DO_DESFECHO:
        _DESFECHO = None
        return ""
    return frase


NAO_PINTAVEIS = ("guarda.linhas",)

CAMPOS_DO_EDITOR_NA_PAGINA = ("jogo", "estilo", "evento", "evento_comando")

SEM_ENDERECO = {
    "quantos": "a tela nova não desenha contagem de perfis",
    "travado": "a trava da troca automática não é desenhada nesta aba",
}


FIM_DA_EXIGENCIA_AQUI = "Esta tela não mostra esses campos."


def _exigencia_para_esta_tela(match: Any) -> str:
    try:
        from hefesto_dualsense4unix.profiles.simple_match import (
            exigencia_invisivel,
        )

        frase = str(exigencia_invisivel(match) or "") if match is not None else ""
    except Exception:
        return ""
    if not frase:
        return ""
    return f"{frase} {FIM_DA_EXIGENCIA_AQUI}"

_ARMADO: tuple[str, float] | None = None

@ao_abrir("10-perfis.html")
def _a_aba_abriu() -> None:
    global _ESCOLHIDO
    _ESCOLHIDO = ""


SEPARADOR_EM_TEXTO = " • "


def _rotulo_curto(controle: dict[str, Any]) -> str:
    return SEPARADOR_EM_TEXTO.join([
        str(controle.get("nome") or "—"),
        str(controle.get("via") or "—"),
    ])


CORES_DO_PLASTICO = (("cosmic-red", "Cosmic Red"), ("starlight-blue", "Starlight Blue"),
                     ("galactic-purple", "Galactic Purple"), ("white", "White"))


def _lugar_vazio(n: int, presentes: list[str]) -> tuple[str, str]:
    livres = [(slug, nome) for slug, nome in CORES_DO_PLASTICO
              if not any(nome in dado for dado in presentes)] or list(CORES_DO_PLASTICO)
    slug, nome = livres[(n - 1 - len(presentes)) % len(livres)]
    return nome, _plastico({"cor": slug})


def _plastico(controle: dict[str, Any]) -> str:
    slug = str(controle.get("cor") or "")
    if not slug:
        return ""
    try:
        from hefesto_dualsense4unix.interface import monta

        return str(monta.cor_da_zona(slug))
    except (Exception, SystemExit):
        return ""


def _mesa_com_rotulo(mesa: list[dict[str, Any]], conectados: Any = ()) -> list[dict[str, Any]]:
    return [{**c, "rotulo": _rotulo_curto(c), "plastico": _plastico(c),
             "entrada": _entrada_viva(conectados, str(c.get("uniq") or ""))}
            for c in mesa]


SELETOR_DA_LISTA = 'tbody[data-hef="perfis.lista"]'

SELETOR_DOS_JOGOS = 'datalist[data-hef="editor.jogo.lista"]'

SELETOR_DA_ORDEM = 'ol[data-hef="editor.ordem"]'

SELETOR_DOS_ESTILOS = 'select[data-hef="editor.estilo"]'


def _estilos_a_vista(guardado: object) -> tuple[Any, ...]:
    from hefesto_dualsense4unix.mods.manifesto import estilos_pedidos
    from hefesto_dualsense4unix.profiles import estilos_de_jogo as receitas

    return receitas.estilos_a_vista(estilos_pedidos(), guardado)


def _html_dos_estilos(guardado: object) -> str:
    from hefesto_dualsense4unix.profiles import estilos_de_jogo as receitas

    vista = _estilos_a_vista(guardado)
    chave = receitas.chave_do_catalogo(guardado)
    nenhum = not any(e.chave == chave for e in vista)
    linhas = [f'<option value="" disabled{" selected" if nenhum else ""}>—</option>']
    linhas += [f'<option{" selected" if e.chave == chave else ""}'
               f'{f" data-dica={chr(34)}{_atr(e.dica_na_lista)}{chr(34)}" * bool(e.dica_na_lista)}'
               f'>{_texto(e.rotulo)}</option>' for e in vista]
    return "".join(linhas)

TETO_DA_LISTA_DE_JOGOS = 500

_RECUO = " " * 16


def _texto(v: Any) -> str:
    s = str(v if v is not None else "")
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace("\xa0", "&nbsp;"))


def _atr(v: Any) -> str:
    s = str(v if v is not None else "")
    return s.replace("&", "&amp;").replace('"', "&quot;").replace("\xa0", "&nbsp;")


def _linha_da_lista(nome: str, criado: str, modificado: str,
                    ativo: bool, dica: str = "", escolhido: bool = False) -> str:
    return (f'{_RECUO}<tr tabindex="0" data-dica="Clique: ativa e abre no editor" '
            f'class="{"ativo" if ativo else ""}" '
            f'data-hef-perfil="{_atr(nome)}" data-hef-gesto="selecionar" '
            f'aria-selected="{"true" if escolhido else "false"}">'
            f'<td data-hef="perfis.linha.nome" '
            f'data-dica="Clique abre no editor; duplo clique renomeia">{_texto(nome)}</td>'
            f'<td class="data" data-hef="perfis.linha.criado">{_texto(criado)}</td>'
            f'<td class="data" data-hef="perfis.linha.modificado">{_texto(modificado)}</td></tr>')


def _html_da_lista(lista: list[dict[str, Any]], vazia: str,
                   escolhido: str = "") -> str:
    if not lista:
        return (f'{_RECUO}<tr class="vazia"><td colspan="3">'
                f'{_texto(vazia)}</td></tr>')
    return "\n".join(
        _linha_da_lista(str(x.get("nome") or ""), str(x.get("criado") or TRAVESSAO),
                        str(x.get("modificado") or TRAVESSAO), bool(x.get("ativo")),
                        "",
                        escolhido=bool(escolhido)
                        and str(x.get("nome") or "") == escolhido)
        for x in lista)


def _html_da_ordem(ordem: list[dict[str, Any]]) -> str:
    return "\n".join(
        f'{_RECUO}<li class="{"ativo" if x.get("ativo") else ""}" draggable="true" tabindex="0" '
        f'data-hef-gesto="editor.ordem" data-hef-perfil="{_atr(x.get("perfil"))}">'
        f'<span class="pos">{int(x.get("pos") or 0)}</span><span class="pega">⋮⋮</span>'
        f'{_texto(x.get("perfil"))}</li>'
        for x in ordem)


def _html_dos_jogos(procedencia: str = "", foto: _FotoDoCatalogo | None = None) -> str:
    jogos = _ofertas_de(foto)
    if procedencia and procedencia not in _PROCEDENCIAS_SEM_JOGO:
        jogos = [j for j in jogos if _procedencia_do_jogo(j) == procedencia]
    linhas = [
        f'<option value="{_atr(jogo.valor)}" label="{_atr(_linha_do_jogo(jogo))}">'
        f'</option>'
        for jogo in jogos
    ]
    return "".join(linhas[:TETO_DA_LISTA_DE_JOGOS])


_PROCEDENCIAS_SEM_JOGO = frozenset(
    {PROCEDENCIA_DA_NAVEGACAO, PROCEDENCIA_DE_QUALQUER_JOGO})


def _ofertas_de_jogos(nomes: dict[str, str] | None = None) -> list[Any]:
    try:
        if nomes is None:
            nomes = _nomes_dos_jogos()
    except Exception:
        return []
    return _catalogo.ofertas_de_jogos(nomes)


def _foto_do_catalogo() -> _FotoDoCatalogo:
    try:
        nomes = _nomes_dos_jogos()
    except Exception:
        nomes = {}
    return _FotoDoCatalogo(nomes=nomes, ofertas=_ofertas_de_jogos(nomes))


def _sem_os_ocultos(todos: list[Any], ocultos: list[Any]) -> list[Any]:
    fora = {id(p) for p in ocultos}
    return [p for p in todos if id(p) not in fora]


def _so_os_instalados(todos: list[Any], foto: _FotoDoCatalogo, janela: str = "") -> list[Any]:
    return _sem_os_ocultos(todos, _fora_do_disco(todos, foto, janela))


def _ofertas_de(foto: _FotoDoCatalogo | None) -> list[Any]:
    return foto.ofertas if foto is not None else _ofertas_de_jogos()


def _nomes_de(foto: _FotoDoCatalogo | None) -> dict[str, str]:
    return foto.nomes if foto is not None else _nomes_dos_jogos()


def _nome_no_campo(valor: str, nomes: dict[str, str]) -> str:
    from hefesto_dualsense4unix.profiles.simple_match import normalize_appid

    appid = normalize_appid(valor) if valor else None
    return nomes.get(str(appid), valor) if appid is not None else valor


def _appid_do_nome(texto: str, nomes: dict[str, str]) -> str:
    alvo = texto.casefold()
    return next((appid for appid, nome in nomes.items() if nome.casefold() == alvo), texto)


def _procedencia_do_jogo(jogo: Any) -> str:
    return str(getattr(jogo, "lancador", "") or "") or PROCEDENCIA_DA_STEAM


def _linha_do_jogo(jogo: Any) -> str:
    appid = str(getattr(jogo, "appid", "") or "")
    nome = str(getattr(jogo, "nome", "") or "")
    return f"{nome} · {appid}" if appid else nome


def _lancador_da_chave(chave: str, foto: _FotoDoCatalogo | None = None) -> str:
    from hefesto_dualsense4unix.profiles.steam_app import steam_appid_from_wm_class

    residual = (PROCEDENCIA_DA_STEAM
                if steam_appid_from_wm_class(chave) is not None
                else LANCADOR_DIRETO)
    try:
        from hefesto_dualsense4unix.integrations.jogos_locais import jogo_da_janela

        achado = jogo_da_janela(chave, _ofertas_de(foto))
    except Exception:
        return residual
    return _procedencia_do_jogo(achado) if achado is not None else residual


def _com_a_procedencia(lista: list[dict[str, Any]], todos: list[Any],
                       foto: _FotoDoCatalogo | None = None) -> list[dict[str, Any]]:
    por_nome = {str(getattr(p, "name", "")): p for p in todos}
    fora: list[dict[str, Any]] = []
    for linha in lista:
        prof = por_nome.get(str(linha.get("perfil") or linha.get("nome") or ""))
        if prof is None:
            fora.append(linha)
            continue
        nova = dict(linha)
        nova["quando"] = _quando_usar(getattr(prof, "match", None),
                                      str(linha.get("quando") or ""), foto)
        fora.append(nova)
    return fora


def _nome_no_catalogo(chave: str, foto: _FotoDoCatalogo | None = None) -> str:
    try:
        from hefesto_dualsense4unix.integrations.jogos_locais import jogo_da_janela

        achado = jogo_da_janela(chave, _ofertas_de(foto))
    except Exception:
        return ""
    return str(getattr(achado, "nome", "") or "") if achado is not None else ""


def _nome_e_codigo(chave: str, foto: _FotoDoCatalogo | None = None) -> tuple[str, str]:
    from hefesto_dualsense4unix.profiles.simple_match import normalize_appid

    if not chave:
        return ("", "")
    appid = normalize_appid(chave)
    if appid is not None:
        da_steam = _nomes_de(foto).get(appid, "")
        if da_steam:
            return (da_steam, appid)
        do_lancador = _nome_no_catalogo(f"steam_app_{appid}", foto)
        return (do_lancador, "") if do_lancador else ("", appid)
    do_catalogo = _nome_no_catalogo(chave, foto)
    return (do_catalogo, "") if do_catalogo else ("", chave)


def _quando_usar(match: Any, base: str, foto: _FotoDoCatalogo | None = None) -> str:
    procedencia, _recado = _procedencia_e_recado(match, foto=foto)
    if not procedencia or procedencia == PROCEDENCIA_DE_QUALQUER_JOGO:
        return base
    from hefesto_dualsense4unix.profiles.simple_match import simple_extra

    nome, codigo = _nome_e_codigo(simple_extra(match) if match is not None else "", foto)
    return SEPARADOR_DA_PROCEDENCIA.join(
        p for p in (procedencia, nome, codigo) if p)


def _procedencia_e_recado(match: Any, recado_do_produto: Any = "",
                          foto: _FotoDoCatalogo | None = None) -> tuple[str, str]:
    from hefesto_dualsense4unix.profiles.simple_match import procedencia_do_match

    procedencia = procedencia_do_match(
        match, _lancador_da_chave if foto is None
        else (lambda chave: _lancador_da_chave(chave, foto)))
    if procedencia:
        return (procedencia, "")
    return ("", str(recado_do_produto or ""))


def _valendo(ctx: Contexto, todos: list[Any] | None = None) -> str:
    from hefesto_dualsense4unix.app.actions.profiles_actions import (
        perfil_que_esta_valendo,
    )
    from hefesto_dualsense4unix.profiles.slug import find_by_slug

    nome = str(perfil_que_esta_valendo(ctx.state).nome or "")
    if not nome:
        return ""
    if todos is None:
        from hefesto_dualsense4unix.profiles.loader import load_all_profiles

        try:
            todos = list(load_all_profiles())
        except Exception:
            return nome
    if not todos:
        return nome
    achado = find_by_slug(nome, todos)
    return str(getattr(achado, "name", "") or "") if achado is not None else ""


def _rotulo_do_remover(alvo: str, vale: bool = False) -> str:
    if not _perguntando(alvo):
        return "Remover"
    return ROTULO_DO_QUE_VALE if vale else f"Remover “{alvo}”? Clique de novo"


def _perguntando(alvo: str) -> bool:
    return bool(_ARMADO and _ARMADO[0] == alvo
                and (time.monotonic() - _ARMADO[1]) < SEGUNDOS_PARA_CONFIRMAR)


def _dica_da_pergunta_do_que_vale(nome: str) -> str:
    return (f"«{nome}» está valendo. Clique de novo em até oito segundos: ele sai do disco e "
            f"os controles passam ao perfil do computador.")


LUGARES_DA_TABELA = len(TODOS_OS_LUGARES)


def _com_os_lugares_vazios(
    da_mesa: list[Any], para_o_vazio: Callable[[int], Any]
) -> list[Any]:
    completa = list(da_mesa)
    for n in range(len(completa) + 1, LUGARES_DA_TABELA + 1):
        completa.append(para_o_vazio(n))
    return completa


@registrar("10-perfis.html")
def pacote(ctx: Contexto) -> dict[str, Any]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.profiles.loader import perfis_para_consulta
    from hefesto_dualsense4unix.profiles.manager import os_perfis_de_escolher

    try:
        do_disco = os_perfis_de_escolher(perfis_para_consulta())
        foto = _foto_do_catalogo()
        ocultos = _fora_do_disco(do_disco, foto, _classe_de_outro_app(ctx))
        todos = _sem_os_ocultos(do_disco, ocultos)
        ativo = _em_uso(ctx, todos)
        alvo = _alvo_do_editor(ctx, todos)
        escolhido = str(getattr(alvo, "name", "") or "")
        bruto = _tela.pacote_da_aba(todos, ativo=ativo or None,
                                    mesa=_mesa_com_rotulo(ctx.mesa, getattr(ctx, "conectados", ())),
                                    editado=alvo)
    except Exception as e:
        print(f"[10-perfis.html] o pacote não montou: {e!r}", file=sys.stderr)
        return {"sem_dono": {}, "cobertura": {"pintados": 0, "sem_dono": 1}}

    lista = _ordenada(_filtrada(_com_a_procedencia(bruto.get("lista") or [], todos, foto)))
    editor = bruto.get("editor") or {}
    fora = {
        "perfis.linha.nome": [x.get("nome", "") for x in lista],
        "perfis.linha.criado": [x.get("criado", "") for x in lista],
        "perfis.linha.modificado": [x.get("modificado", "") for x in lista],
        "perfis.procura": _PROCURA,
        "perfis.procura.conta": (f"{len(bruto.get('lista') or []) - len(lista)} "
                                 f"fora da busca" if _PROCURA.strip() else ""),
        **{f"perfis.ordem.{c}": (_seta_da_coluna(c)) for c in COLUNAS_DA_LISTA},
        "perfis.larguras": _larguras_em_texto(TABELA_DA_LISTA),
        "guarda.larguras": _larguras_em_texto(TABELA_DA_GUARDA),
        "quantos": len(lista),
        "travado": bool(ctx.state.get("freestyle_ligado")),
        "sem_dono": {},
    }
    for chave in ("jogo", "estilo"):
        fora.setdefault(f"editor.{chave}", "—")
    for chave in CAMPOS_DO_EDITOR_NA_PAGINA:
        if chave in editor:
            fora[f"editor.{chave.replace('_', '.')}"] = editor[chave]
    if "jogo" in editor:
        fora["editor.jogo"] = _nome_no_campo(str(editor["jogo"] or ""), foto.nomes)

    alvo_do_editor = str(editor.get("alvo") or "")
    for valor in ALVOS_DO_PERFIL:
        fora[f"editor.alvo.{valor}"] = "sim" if valor == alvo_do_editor else ""
    fora["editor.ordem.ha"] = "sim" if len(editor.get("ordem") or []) >= 2 else ""

    exigencia = _exigencia_para_esta_tela(getattr(alvo, "match", None))
    if _RECUSA_DO_JOGO[0] == escolhido:
        exigencia = _RECUSA_DO_JOGO[1] or exigencia
    else:
        _esquecer_a_recusa_do_jogo()
    fora["editor.jogo.exigencia"] = exigencia
    fora["editor.jogo.exige"] = "sim" if exigencia else ""

    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    vale = bool(escolhido) and mesmo_slug(_valendo(ctx, todos), escolhido)
    fora["perfis.remover"] = _rotulo_do_remover(escolhido, vale)
    fora[CAMPO_DA_PERGUNTA_DO_REMOVER] = (
        _dica_da_pergunta_do_que_vale(escolhido) if vale and _perguntando(escolhido) else "")

    fora["perfis.desfecho"] = _desfecho_para_a_tela()
    if _servico_responde(ctx):
        _RECUSA_DO_ATIVAR[0] = ""
    fora[CAMPO_DA_RAZAO_DO_ATIVAR] = _RECUSA_DO_ATIVAR[0]

    guarda = bruto.get("guarda") or []
    if isinstance(guarda, list):
        nomes_da_mesa = [g.get("nome", "") for g in guarda]
        fora["guarda.nome"] = _com_os_lugares_vazios(
            nomes_da_mesa, lambda n: _lugar_vazio(n, nomes_da_mesa)[0])
        fora["guarda.vazio"] = _com_os_lugares_vazios(
            ["" for _ in guarda], lambda _n: "sim")
        fora["guarda.plastico"] = _com_os_lugares_vazios(
            [g.get("plastico", "") for g in guarda],
            lambda n: _lugar_vazio(n, nomes_da_mesa)[1])
        estado = getattr(ctx, "state", None) or {}
        agora = [o_agora_da_linha(g, estado) for g in guarda]
        vazio = [("", "") for _ in SECOES_DA_COLUNA]
        celulas = [c for bloco in _com_os_lugares_vazios(agora, lambda _n: vazio)
                   for c in bloco]
        fora["guarda.secao"] = [valor for valor, _dica in celulas]
        fora["guarda.incerto"] = ["sim" if valor == AGORA_NAO_DIZ else ""
                                  for valor, _dica in celulas]
        fora["guarda.dica"] = [dica for _valor, dica in celulas]
        por_linha = [
            ["sim" if (g.get("secoes") or {}).get(secao) else ""
             for secao in SECOES_DA_COLUNA]
            for g in guarda
        ]
        fora["guarda.proprio"] = [
            valor
            for bloco in _com_os_lugares_vazios(
                por_linha, lambda _n: ["" for _ in SECOES_DA_COLUNA])
            for valor in bloco
        ]
        fora["guarda.linhas"] = str(len(guarda))

    for chave in NAO_PINTAVEIS:
        fora.pop(chave, None)

    escolhido_na_lista = str(getattr(alvo, "name", "") or escolhido)

    procedencia, _recado = _procedencia_e_recado(
        getattr(alvo, "match", None), editor.get("ambiente_recado"), foto)
    sem_jogo = procedencia == PROCEDENCIA_DE_QUALQUER_JOGO
    if sem_jogo:
        procedencia = ""

    fora["blocos"] = {
        SELETOR_DA_LISTA: _html_da_lista(
            lista, str(bruto.get("lista_vazia") or ""), escolhido_na_lista),
        SELETOR_DOS_JOGOS: _html_dos_jogos(procedencia, foto),
        SELETOR_DA_ORDEM: _html_da_ordem(list(editor.get("ordem") or [])),
        SELETOR_DOS_ESTILOS: _html_dos_estilos(getattr(alvo, "estilo", None)),
    }
    fora["cobertura"] = {"pintados": len(fora) + len(lista) * 3, "sem_dono": 0}
    return fora


from . import gesto  # noqa: E402


@gesto("10-perfis.html", "selecionar")
def selecionar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    global _ESCOLHIDO
    nome = str(o.get("hefPerfil") or o.get("texto") or "").strip()
    if not nome:
        raise ValueError("selecionar: o clique não trouxe o nome do perfil")
    _ESCOLHIDO = nome
    if ctx.state.get("freestyle_ligado"):
        return None
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    ativo = _em_uso(ctx)
    if ativo and mesmo_slug(ativo, nome):
        return None
    return _ativar_o(nome, p, ctx)


CAMPO_DA_RAZAO_DO_ATIVAR = "perfis.ativar-razao"
_RECUSA_DO_ATIVAR: list[str] = [""]
SERVICO_NAO_SUBIU = "O serviço não subiu"
SERVICO_NAO_RESPONDEU = ("O serviço subiu e não respondeu à troca. Veja a aba Sistema e clique "
                         "de novo")
SERVICO_NAO_LIGOU = ("O serviço está parado e não liguei: ele não está instalado, ou um Hefesto "
                     "roda por fora. Veja a aba Sistema")


def _servico_responde(ctx: Contexto) -> bool:
    from . import servico_do_menu

    return servico_do_menu(ctx.state) != "parado"


def _em_uso(ctx: Contexto, todos: list[Any] | None = None) -> str:
    return _valendo(ctx, todos) if _servico_responde(ctx) else ""


def _recusar_o_nome(frase: str) -> RuntimeError:
    global _DESFECHO
    _DESFECHO = (frase, time.monotonic())
    return RuntimeError(frase)


def _recusar_o_ativar(frase: str) -> RuntimeError:
    _RECUSA_DO_ATIVAR[0] = frase
    return RuntimeError(frase)


def _religar_o_servico() -> bool:
    from hefesto_dualsense4unix.app.actions import atos_da_bandeja

    from . import a09_sistema

    try:
        subiu = a09_sistema.ativar_o_servico()
    except RuntimeError as erro:
        raise _recusar_o_ativar(f"{SERVICO_NAO_SUBIU}: {erro}") from erro
    if subiu:
        atos_da_bandeja.garantir_a_bandeja()
    return subiu


def _ativar_o(nome: str, p: Any, ctx: Contexto) -> dict[str, Any]:
    parado = not _servico_responde(ctx)
    subiu = _religar_o_servico() if parado else False
    try:
        corpo = p.resultado("profile.switch", name=nome)
    except RuntimeError as erro:
        if parado:
            raise _recusar_o_ativar(SERVICO_NAO_RESPONDEU if subiu else SERVICO_NAO_LIGOU) from erro
        raise RuntimeError(
            f"o Hefesto não confirmou a troca para {nome!r}") from erro
    _RECUSA_DO_ATIVAR[0] = ""
    from hefesto_dualsense4unix.app.actions.profiles_actions import (
        mensagem_de_ativacao,
    )

    return _dizer(_com_a_carona(mensagem_de_ativacao(nome, corpo)))


@gesto("10-perfis.html", "ativar")
def ativar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    nome = _perfil_do_editor(ctx)
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    ativo = _em_uso(ctx)
    if ativo and mesmo_slug(ativo, nome):
        raise RuntimeError(
            f"“{nome}” já é o perfil que está valendo. Escolha outro na lista "
            f"e clique em Ativar — reativar o mesmo não muda nada, "
            f"e dizer “aplicado” seria mentira.")
    return _ativar_o(nome, p, ctx)


@gesto("10-perfis.html", "voltar-a-de-ontem", grava="restaurar_do_historico")
def voltar_a_de_ontem(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    from hefesto_dualsense4unix.profiles.loader import restaurar_do_historico
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    nome = _perfil_do_editor(ctx)
    _, versao = restaurar_do_historico(nome)
    ativo = _valendo(ctx)
    if ativo and mesmo_slug(ativo, nome):
        p.profile_reaplicar(nome, prender=True)
    p.chamar("launch_env.refresh")
    return _dizer(_com_a_carona(
        f"Perfil restaurado: {nome} · versão {versao.stem}"))


def _alvo_do_editor(ctx: Contexto, todos: list[Any] | None = None) -> Any:
    from hefesto_dualsense4unix.profiles.slug import find_by_slug

    if todos is None:
        from hefesto_dualsense4unix.profiles.loader import load_all_profiles
        from hefesto_dualsense4unix.profiles.manager import os_perfis_de_escolher

        do_disco = os_perfis_de_escolher(load_all_profiles())
        todos = _so_os_instalados(do_disco, _foto_do_catalogo(), _classe_de_outro_app(ctx))
    escolhido = _escolhido([{"nome": x.name} for x in todos], _valendo(ctx, todos))
    alvo = find_by_slug(escolhido, todos) if escolhido else None
    if alvo is None and todos:
        alvo = todos[0]
    return alvo


def _perfil_do_editor(ctx: Contexto) -> str:
    nome = str(getattr(_alvo_do_editor(ctx), "name", "") or "")
    if not nome:
        raise RuntimeError("escolha um perfil na lista primeiro — a coluna da "
                           "esquerda; o editor abre na linha que você clicar.")
    return nome


def _o_perfil_no_disco(nome: str) -> Any:
    from hefesto_dualsense4unix.profiles.loader import load_profile

    return load_profile(nome)


PRESET_DO_ROTULO = {v: k for k, v in _tela.AMBIENTE_DO_PRESET.items()}


_CARONA_PENDENTE: str = ""


def _gravar(prof: Any, ctx: Contexto, p: Any, *, era: str = "") -> None:
    global _CARONA_PENDENTE
    perfil.gravar_e_reaplicar(prof, ctx, p, era=era)
    _CARONA_PENDENTE = _com_a_carona("")


def _nome_livre(base: str, todos: Any) -> str:
    from hefesto_dualsense4unix.profiles.loader import nome_livre

    return nome_livre(base, todos)


def abrir_no_editor(nome: str) -> None:
    global _ESCOLHIDO
    _ESCOLHIDO = nome


def _nomes_dos_jogos() -> dict[str, str]:
    return _catalogo.nomes_dos_jogos()


def _forma_do_que_o_usuario_escolheu(texto: str) -> str:
    from hefesto_dualsense4unix.profiles.simple_match import normalize_appid

    if normalize_appid(texto) is not None:
        return "steam_game"
    try:
        from hefesto_dualsense4unix.integrations.jogos_locais import (
            jogo_da_janela,
            jogos_de_janela,
        )

        achado = jogo_da_janela(texto, jogos_de_janela())
    except Exception:
        return "game"
    return achado.forma if achado is not None else "game"


def _jogo_reconhecido(texto: str, foto: _FotoDoCatalogo | None = None) -> tuple[str, bool]:
    try:
        from hefesto_dualsense4unix.integrations.jogos_locais import (
            frase_do_campo_do_jogo,
            nomes_das_janelas,
        )

        decisao = frase_do_campo_do_jogo(texto, _nomes_de(foto),
                                         nomes_das_janelas())
    except Exception:
        return ("", False)
    if decisao is None:
        return ("", False)
    return (str(decisao[0]), bool(decisao[1]))


def _agora_vale_em(prof: Any, texto: str = "") -> str:
    from hefesto_dualsense4unix.app.actions.profiles_actions import _match_label

    frase = f"“{prof.name}” agora vale em: {_match_label(prof.match)}"
    jogo = _jogo_reconhecido(texto)[0] if texto else ""
    return f"{frase} · {jogo}" if jogo else frase


def _so_mudou(o: dict[str, Any]) -> bool:
    return str(o.get("evento") or "") in ("", "change")


@gesto("10-perfis.html", "perfis.renomear", grava="_gravar")
def perfis_renomear(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    global _ESCOLHIDO
    from hefesto_dualsense4unix.app.actions.profiles_actions import (
        mensagem_do_salvar,
    )
    from hefesto_dualsense4unix.profiles.loader import (
        delete_profile,
        load_all_profiles,
    )
    from hefesto_dualsense4unix.profiles.schema import recusa_do_nome_do_perfil
    from hefesto_dualsense4unix.profiles.slug import slugify

    if not _so_mudou(o):
        return None
    from hefesto_dualsense4unix.profiles.manager import (
        e_o_freestyle,
        levar_o_perfil_renomeado,
    )

    novo = str(o.get("valor") or "").strip()
    do_editor = _perfil_do_editor(ctx)
    era = str(o.get("hefPerfil") or "").strip() or do_editor
    if not novo:
        raise _recusar_o_nome("o perfil precisa de um nome — o campo ficou vazio.")
    if (frase := recusa_do_nome_do_perfil(novo)) is not None:
        raise _recusar_o_nome(frase)
    if e_o_freestyle(novo):
        raise _recusar_o_nome(FRASE_DO_FREESTYLE)
    prof = _o_perfil_no_disco(era)
    if prof.name == novo:
        _anotar("")
        return None
    troca_de_arquivo = slugify(novo) != slugify(prof.name)
    if troca_de_arquivo:
        for outro in load_all_profiles():
            if slugify(outro.name) == slugify(novo):
                raise _recusar_o_nome(
                    f"já existe um perfil chamado “{outro.name}”. Escolha outro "
                    f"nome — gravar este por cima apagaria o dele.")
    _gravar(prof.renomeado(novo), ctx, p, era=era)
    if troca_de_arquivo:
        _o_perfil_no_disco(novo)
        delete_profile(era)
    levar_o_perfil_renomeado(prof.name, novo)
    if era == do_editor:
        _ESCOLHIDO = novo
    return _dizer(mensagem_do_salvar(novo, renomeado_de=prof.name))


def _sem_o_ajuste_do_estilo(controllers: Any, *, gatilho: bool,
                            vibracao: bool) -> tuple[dict[str, Any], int]:
    from hefesto_dualsense4unix.profiles.schema import (
        ControllerOverrides,
        ControllerRumbleOverride,
    )

    saida: dict[str, Any] = {}
    largaram = 0
    for uniq, cfg in dict(controllers or {}).items():
        campos = {k: getattr(cfg, k) for k in cfg.model_fields_set}
        mudou = tinha = False
        if gatilho and "triggers" in campos:
            mudou = True
            tinha = campos.pop("triggers") is not None
        rumble = campos.get("rumble")
        degrau = (rumble.model_fields_set & {"policy", "custom_mult"}
                  if vibracao and rumble is not None else set())
        if degrau and rumble is not None:
            mudou = True
            tinha = tinha or any(getattr(rumble, k) is not None for k in degrau)
            resto = rumble.model_fields_set - degrau
            if resto:
                campos["rumble"] = ControllerRumbleOverride(
                    **{k: getattr(rumble, k) for k in resto})
            else:
                campos.pop("rumble")
        if not mudou:
            saida[uniq] = cfg
        elif campos:
            saida[uniq] = ControllerOverrides(**campos)
        largaram += int(tinha)
    return saida, largaram


def _tabela_do_molde(chave: str | None) -> dict[str, str]:
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import MOLDES

    return dict(MOLDES.get(str(chave or ""), {}))


def _molde_do(estilo: Any) -> str | None:
    invisivel = getattr(estilo, "receita_invisivel", None)
    return getattr(invisivel, "molde", None)


def _linhas_que_o_estilo_deixou(estilo: Any) -> dict[str, str]:
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import MOLDE_QUE_O_ESTILO_GRAVAVA

    de_antes = MOLDE_QUE_O_ESTILO_GRAVAVA.get(str(getattr(estilo, "chave", "") or ""))
    return {**_tabela_do_molde(de_antes), **_tabela_do_molde(_molde_do(estilo))}


def _com_a_tabela_do_estilo(prof: Any, estilo: Any) -> dict[str, Any]:
    anterior = _linhas_que_o_estilo_deixou(_estilo_do_perfil(prof))
    atual = dict(getattr(prof, "button_actions", None) or {})
    base = {b: a for b, a in atual.items() if anterior.get(b) != a}
    novo = _tabela_do_molde(_molde_do(estilo))
    if not novo:
        if len(base) == len(atual):
            return {}
        return {"button_actions": base or None, "tabela_no_jogo": None}
    return {"button_actions": {**base, **novo}, "tabela_no_jogo": True}


def _estilo_do_perfil(prof: Any) -> Any:
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import POR_CHAVE

    return POR_CHAVE.get(str(getattr(prof, "estilo", "") or ""))


def _gatilho_do_lado(specs: Any, estilo: Any, lado: Any) -> Any:
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import numeros_do_lado
    from hefesto_dualsense4unix.profiles.schema import TriggerConfig

    spec = specs.get_spec(lado.modo)
    if spec is None:  # pragma: no cover
        raise RuntimeError(
            f"o estilo “{estilo.rotulo}” pede o gatilho {lado.modo!r}, "
            f"que não é um dos modos do produto. Nada foi salvo.")
    numeros = numeros_do_lado(estilo, lado)
    return TriggerConfig(
        mode=lado.modo, params=list(specs.preset_to_positional_params(spec, numeros)))


def _efeito_da_luz_do_estilo(invisivel: Any, cor: tuple[int, int, int]) -> dict[str, Any]:
    from hefesto_dualsense4unix.profiles.schema import escrever_o_efeito_da_luz

    base = getattr(invisivel, "luz_base", None)
    if not base:
        return {}
    cores = [] if base == "arco-iris" else [f"{cor[0]:02X}{cor[1]:02X}{cor[2]:02X}"]
    return {"efeito": escrever_o_efeito_da_luz(base, cores, int(invisivel.luz_ritmo))}


def _com_o_estilo(prof: Any, estilo: Any, mesa: list[dict[str, Any]]) -> tuple[Any, int]:
    from hefesto_dualsense4unix.app.actions import trigger_specs as specs
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import cor_da_unidade
    from hefesto_dualsense4unix.profiles.manager import secao_do_modo_do_estilo
    from hefesto_dualsense4unix.profiles.schema import (
        ControllerOverrides,
        LedsConfig,
        RumbleConfig,
        TriggersConfig,
        com_o_brilho_das_luzes_de,
    )

    mudanca: dict[str, Any] = {"estilo": estilo.chave}
    invisivel = estilo.receita_invisivel
    if estilo.gatilho:
        direito = _gatilho_do_lado(specs, estilo, estilo.r2)
        esquerdo = _gatilho_do_lado(specs, estilo, estilo.l2)
        mudanca["triggers"] = TriggersConfig(left=esquerdo, right=direito)
    if estilo.vibracao:
        mudanca["rumble"] = RumbleConfig(
            passthrough=bool(getattr(prof.rumble, "passthrough", True)),
            policy=estilo.vibracao)
    mudou, secao = secao_do_modo_do_estilo(
        prof.mode, invisivel.modo if invisivel else None, invisivel.arranjo if invisivel else None)
    if mudou:
        mudanca["mode"] = secao
    mudanca.update(_com_a_tabela_do_estilo(prof, estilo))

    atuais, largaram = _sem_o_ajuste_do_estilo(
        prof.controllers, gatilho=bool(estilo.gatilho), vibracao=bool(estilo.vibracao))
    lugares: dict[int, str] = {}
    pintados = 0
    for controle in mesa:
        uniq = str(controle.get("uniq") or "").replace(":", "").lower()
        try:
            jogador = int(controle.get("jogador"))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        if not uniq or not e_jogador_da_mesa(jogador):
            continue
        if jogador in lugares and lugares[jogador] != uniq:
            raise RuntimeError(
                f"dois controles estão no lugar P{jogador}, e o estilo "
                f"daria a MESMA cor aos dois — a regra é que nenhum controle "
                f"repete a cor de outro. Nada foi salvo.")
        lugares[jogador] = uniq
        dele = atuais.get(uniq) or ControllerOverrides()
        cor = cor_da_unidade(estilo, jogador)
        novos = LedsConfig(
            lightbar=cor,
            lightbar_brightness=estilo.brilho,
            lightbar_para_o_numero=jogador,
            **_efeito_da_luz_do_estilo(invisivel, cor))
        atuais[uniq] = dele.model_copy(
            update={"leds": com_o_brilho_das_luzes_de(dele.leds, novos)})
        pintados += 1
    if pintados or largaram:
        mudanca["controllers"] = atuais
    _sai_do_nativo(prof, mudanca)
    return prof.model_copy(update=mudanca), pintados


def _sai_do_nativo(prof: Any, mudanca: dict[str, Any]) -> None:
    if getattr(prof, "estilo", None) != "nativo":
        return
    for campo in ("triggers", "leds", "rumble"):
        atual = mudanca.get(campo, getattr(prof, campo))
        mudanca[campo] = atual.model_copy(update={"modo": "personalizado"})
    mudanca["controles_modo"] = "personalizado"


def _com_o_nativo(prof: Any, estilo: Any) -> tuple[Any, int]:
    from hefesto_dualsense4unix.profiles.manager import secao_do_modo_do_estilo
    from hefesto_dualsense4unix.profiles.schema import MODO_AUTOMATICO, RumbleConfig

    mudanca: dict[str, Any] = {
        "estilo": estilo.chave,
        "triggers": prof.triggers.model_copy(update={"modo": MODO_AUTOMATICO}),
        "leds": prof.leds.model_copy(update={"modo": MODO_AUTOMATICO}),
        "rumble": RumbleConfig(
            passthrough=bool(getattr(prof.rumble, "passthrough", True)),
            policy=None, modo="automatico"),
        "controles_modo": MODO_AUTOMATICO,
        "receita_do_tato": None,
    }
    mudou, secao = secao_do_modo_do_estilo(prof.mode, None)
    if mudou:
        mudanca["mode"] = secao
    mudanca.update(_com_a_tabela_do_estilo(prof, estilo))
    atuais, largaram = _sem_o_ajuste_do_estilo(prof.controllers, gatilho=True, vibracao=True)
    if atuais != dict(prof.controllers or {}):
        mudanca["controllers"] = atuais
    return prof.model_copy(update=mudanca), largaram


@gesto("10-perfis.html", "editor.estilo", grava="_gravar")
def editor_estilo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    from hefesto_dualsense4unix.profiles import estilos_de_jogo as receitas

    escolhido = str(o.get("valor") or o.get("rotulo") or "").strip()
    if escolhido == "—":
        escolhido = ""
    if not escolhido:
        raise RuntimeError(
            "escolha um estilo de jogo na lista — um estilo de jogo não foi "
            "salvo, e o que vale continua sendo o que está nas abas.")
    nome = _perfil_do_editor(ctx)
    prof = _o_perfil_no_disco(nome)
    vista = _estilos_a_vista(getattr(prof, "estilo", None))
    estilo = receitas.POR_ROTULO.get(escolhido)
    if estilo is None:
        raise RuntimeError(
            f"“{escolhido}” não é um dos estilos de jogo do produto. Nada foi "
            f"salvo, e o que vale continua sendo o que está nas abas.")
    if estilo.chave not in {e.chave for e in vista}:
        raise RuntimeError(
            f"“{escolhido}” só aparece com a extensão que o pede, instalada e ligada. Nada foi "
            f"salvo, e o que vale continua sendo o que está nas abas.")
    if estilo.chave == "personalizado":
        era = receitas.POR_CHAVE.get(str(getattr(prof, "estilo", "") or ""))
        if era is not estilo:
            mudanca: dict[str, Any] = {"estilo": estilo.chave}
            _sai_do_nativo(prof, mudanca)
            _gravar(prof.model_copy(update=mudanca), ctx, p)
        desligou = (f"a receita de “{era.rotulo}” foi desligada, e "
                    if era is not None and era is not estilo else "")
        return _dizer(
            f"“{estilo.rotulo}” em “{prof.name}”: {desligou}o que vale é o que "
            f"está nas abas.")
    if estilo.chave == "nativo":
        novo, largaram = _com_o_nativo(prof, estilo)
        _gravar(novo, ctx, p)
        proprio = (f" {largaram} controle{'s deixaram' if largaram != 1 else ' deixou'} "
                   f"o ajuste próprio de gatilho e vibração." if largaram else "")
        return _dizer(
            f"“{estilo.rotulo}” em “{prof.name}”: o jogo decide o gatilho, a vibração, a luz "
            f"e o toque.{proprio}")
    _, largaram = _sem_o_ajuste_do_estilo(
        prof.controllers, gatilho=bool(estilo.gatilho), vibracao=bool(estilo.vibracao))
    novo, pintados = _com_o_estilo(prof, estilo, ctx.mesa)
    _gravar(novo, ctx, p)
    luz = (f"e a luz de {pintados} controle{'s' if pintados != 1 else ''}"
           if pintados else "e nenhum controle ligado para acender")
    invisivel = estilo.receita_invisivel
    modo = ((", e o Point and click" if invisivel.arranjo == "point_and_click"
             else ", e o modo Navegação") if invisivel and invisivel.modo else "")
    tabela = (" A tabela de botões do estilo entrou no perfil."
              if invisivel and invisivel.molde else "")
    proprio = (f" {largaram} controle{'s deixaram' if largaram != 1 else ' deixou'} "
               f"o ajuste próprio de gatilho e vibração." if largaram else "")
    return _dizer(
        f"“{estilo.rotulo}” aplicado em “{prof.name}”: gatilho, vibração {luz}{modo}."
        f"{tabela}{proprio}")


@gesto("10-perfis.html", "editor.jogo", grava="_gravar")
def editor_jogo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    from hefesto_dualsense4unix.profiles.simple_match import (
        from_simple_choice,
        jogo_do_perfil,
    )

    global _RECUSA_DO_JOGO
    from hefesto_dualsense4unix.profiles.manager import e_o_freestyle

    if not _so_mudou(o):
        return None
    nome = _perfil_do_editor(ctx)
    cru = str(o.get("valor") or "").strip()
    if e_o_freestyle(cru):
        _RECUSA_DO_JOGO = (nome, FRASE_DO_FREESTYLE)
        return _dizer(FRASE_DO_FREESTYLE, **{"editor.jogo.exige": "sim",
                                             "editor.jogo.exigencia": FRASE_DO_FREESTYLE})
    _RECUSA_DO_JOGO = ("", "")
    try:
        nomes = _nomes_dos_jogos()
    except Exception:
        nomes = {}
    texto = _appid_do_nome(cru, nomes)
    prof = _o_perfil_no_disco(nome)
    editor = _editor_de(prof)
    _procedencia, recado = _procedencia_e_recado(
        getattr(prof, "match", None), editor.get("ambiente_recado"))
    if not _procedencia:
        raise RuntimeError(recado)
    chave = PRESET_DO_ROTULO.get(str(editor.get("ambiente") or ""))
    if chave not in ("game", "steam_game", "janela"):
        chave = _forma_do_que_o_usuario_escolheu(texto)
    prof.match = from_simple_choice(chave, texto, regra_do_disco=prof.match)
    prof.nome_do_jogo = None
    _gravar(prof, ctx, p)
    return _dizer(_agora_vale_em(prof, texto),
                  **{"editor.jogo": _nome_no_campo(
                      jogo_do_perfil(prof.match, prof.nome_do_jogo) or texto, nomes)})


ALVOS_DO_PERFIL: tuple[str, ...] = get_args(AlvoDoPerfil)
EVENTOS_DO_PERFIL: tuple[str, ...] = get_args(EventoDoPerfil)
ROTULO_DO_ALVO = {"jogos": "Jogos", "navegacao": "Navegação", "programas": "Programas",
                  "eventos": "Eventos"}
ROTULO_DO_MOMENTO = {"cena": "Cena", "menu": "Menu", "pausa": "Pausa",
                     "controle_conectado": "Controle conectado",
                     "programa_aberto": "Programa aberto", "hora_marcada": "Hora marcada",
                     "meu_comando": "Meu comando"}


@gesto("10-perfis.html", "editor.alvo", grava="_gravar")
def editor_alvo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    from hefesto_dualsense4unix.app.actions.profiles_actions import mensagem_do_salvar
    from hefesto_dualsense4unix.utils.maquina import gravar_os_comandos_dos_eventos

    novo = str(o.get("v") or o.get("valor") or "").strip()
    if novo not in ALVOS_DO_PERFIL:
        raise RuntimeError(f"“{novo}” não é um lugar onde o perfil vale. Nada foi salvo.")
    prof = _o_perfil_no_disco(_perfil_do_editor(ctx))
    if prof.alvo == novo:
        return None
    mudanca: dict[str, Any] = {"alvo": novo}
    if novo != "eventos":
        mudanca.update(evento=None)
    _gravar(prof.model_copy(update=mudanca), ctx, p)
    if novo != "eventos":
        gravar_os_comandos_dos_eventos({prof.name: None})
    return _dizer(f"{mensagem_do_salvar(prof.name)} · aplica em {ROTULO_DO_ALVO[novo]}")


@gesto("10-perfis.html", "editor.quando", grava="_gravar")
def editor_quando(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    from hefesto_dualsense4unix.app.actions.profiles_actions import mensagem_do_salvar
    from hefesto_dualsense4unix.utils.maquina import (
        comando_do_evento,
        gravar_os_comandos_dos_eventos,
    )

    if not _so_mudou(o):
        return None
    prof = _o_perfil_no_disco(_perfil_do_editor(ctx))
    valor = str(o.get("valor") or "").strip()
    momento = prof.evento
    if str(o.get("que") or "") == "comando":
        if valor == comando_do_evento(prof.name):
            return None
        if not gravar_os_comandos_dos_eventos({prof.name: valor}):
            raise RuntimeError(f"O comando de “{prof.name}” não foi salvo.")
    else:
        momento = valor or None
        if momento is not None and momento not in EVENTOS_DO_PERFIL:
            raise RuntimeError(
                f"“{momento}” não é um momento que o perfil conhece. Nada foi salvo.")
        if momento == prof.evento:
            return None
        _gravar(prof.model_copy(update={"evento": momento}), ctx, p)
    rotulo = ROTULO_DO_MOMENTO[momento] if momento else "—"
    return _dizer(f"{mensagem_do_salvar(prof.name)} · quando: {rotulo}")


def _valores_da_nova_ordem(atuais: list[int], teto: int) -> list[int]:
    novos = sorted(atuais, reverse=True)
    for k in range(len(novos) - 2, -1, -1):
        novos[k] = max(novos[k], novos[k + 1] + 1)
    return [max(0, min(v, teto - k)) for k, v in enumerate(novos)]


@gesto("10-perfis.html", "editor.ordem", grava="_gravar")
def editor_ordem(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    from hefesto_dualsense4unix.profiles.loader import load_all_profiles
    from hefesto_dualsense4unix.profiles.schema import PRIORIDADE_MAXIMA

    movido = str(o.get("hefPerfil") or "").strip()
    if not str(o.get("posNova") or "").strip():
        return None
    try:
        destino = int(str(o.get("posNova") or ""))
    except ValueError:
        raise RuntimeError(
            "não entendi para onde o perfil foi arrastado. Nada foi salvo.") from None
    aberto = _o_perfil_no_disco(_perfil_do_editor(ctx))
    grupo = _tela._ordem_do_jogo(aberto, load_all_profiles(), None)
    nomes = [x["perfil"] for x in grupo]
    if movido not in nomes or not 1 <= destino <= len(nomes):
        raise RuntimeError("esse perfil não está na lista deste jogo. Nada foi salvo.")
    atuais = {n: int(_o_perfil_no_disco(n).priority or 0) for n in nomes}
    nomes.remove(movido)
    nomes.insert(destino - 1, movido)
    valores = _valores_da_nova_ordem(list(atuais.values()), PRIORIDADE_MAXIMA)
    mexeu = False
    for nome, valor in zip(nomes, valores, strict=True):
        if atuais[nome] != valor:
            prof = _o_perfil_no_disco(nome)
            _gravar(prof.model_copy(update={"priority": valor}), ctx, p)
            mexeu = True
    if not mexeu:
        return None
    return _dizer(f"Ordem salva · {nomes[0]} vale primeiro")


def _classe_de_outro_app(ctx: Contexto) -> str:
    from hefesto_dualsense4unix.profiles.autoswitch import OWN_GUI_WM_CLASSES

    for chave in ("window_detect_last_class", "window_detect_current_class"):
        classe = str(ctx.state.get(chave) or "").strip()
        if not classe or classe == "unknown":
            continue
        if classe.casefold() in OWN_GUI_WM_CLASSES:
            continue
        return classe
    return ""


@gesto("10-perfis.html", "novo", grava="_gravar")
def novo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    from hefesto_dualsense4unix.profiles.schema import MatchAny
    from hefesto_dualsense4unix.profiles.simple_match import from_simple_choice
    from hefesto_dualsense4unix.profiles.steam_app import steam_appid_from_wm_class

    classe = _classe_de_outro_app(ctx)
    appid = steam_appid_from_wm_class(classe) if classe else None
    regra = (from_simple_choice("steam_game", str(appid)) if appid is not None
             else MatchAny())
    return _dizer(_nascer(ctx, p, regra, "Novo perfil"))


def _o_modo_que_o_jogo_pede(regra: Any) -> Any:
    from hefesto_dualsense4unix.integrations.prontuario_dos_jogos import pontes_confirmadas
    from hefesto_dualsense4unix.profiles.manager import secao_do_modo_com_o_caminho
    from hefesto_dualsense4unix.profiles.schema import (
        MatchCriteria,
        normalizar_gamepad_flavor,
    )
    from hefesto_dualsense4unix.profiles.steam_app import steam_appid_from_wm_class

    if not isinstance(regra, MatchCriteria):
        return None
    appids = [str(a) for a in map(steam_appid_from_wm_class, regra.window_class) if a is not None]
    if not appids:
        return None
    pontes = pontes_confirmadas()
    for appid in appids:
        ponte = pontes.get(appid)
        mascara = normalizar_gamepad_flavor(ponte.gamepad_flavor) if ponte is not None else None
        if ponte is not None and ponte.kind == "gamepad" and mascara is not None:
            return secao_do_modo_com_o_caminho(None, kind="gamepad", mascara=mascara)
    return None


NOME_DO_PERFIL_NOVO = "Novo perfil"


def _nascer(ctx: Contexto, p: Any, regra: Any, base: str, *, jogo: str | None = None) -> str:
    global _ESCOLHIDO
    from types import SimpleNamespace

    from hefesto_dualsense4unix.app.actions.profiles_actions import (
        ProfilesActionsMixin,
    )
    from hefesto_dualsense4unix.profiles.loader import load_all_profiles
    from hefesto_dualsense4unix.profiles.schema import Profile

    todos = list(load_all_profiles())
    nome = _nome_livre(base, todos)
    so_o_cache: Any = SimpleNamespace(_profiles_cache=todos)
    prioridade = ProfilesActionsMixin._prioridade_acima_dos_catch_all(so_o_cache)
    dito = jogo if jogo is not None else (base if base != NOME_DO_PERFIL_NOVO else "")
    _gravar(Profile(name=nome, match=regra, priority=prioridade, nome_do_jogo=dito or None,
                    mode=_o_modo_que_o_jogo_pede(regra)), ctx, p)
    _ESCOLHIDO = nome
    return f"Perfil criado: {nome}"


def criar_para_o_jogo(ctx: Contexto, p: Any, *, classes: tuple[str, ...],
                      nome_do_jogo: str) -> str:
    from hefesto_dualsense4unix.profiles.schema import MatchCriteria
    from hefesto_dualsense4unix.profiles.simple_match import from_simple_choice
    from hefesto_dualsense4unix.profiles.steam_app import steam_appid_from_wm_class

    limpas = tuple(c.strip() for c in classes if c.strip())
    appid = steam_appid_from_wm_class(limpas[0]) if limpas else None
    if appid is not None:
        regra: Any = from_simple_choice("steam_game", str(appid))
    else:
        regra = MatchCriteria(window_class=list(limpas))
    jogo = nome_do_jogo.strip()
    nome = " ".join(re.sub(r"/|\.\.+", " ", jogo).split())
    try:
        return _nascer(ctx, p, regra, nome or NOME_DO_PERFIL_NOVO, jogo=jogo)
    except ValueError:
        return _nascer(ctx, p, regra, NOME_DO_PERFIL_NOVO, jogo=jogo)


@gesto("10-perfis.html", "duplicar", grava="_gravar")
def duplicar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    global _ESCOLHIDO
    from hefesto_dualsense4unix.app.actions.profile_writer import (
        carimbo_que_o_save_leva,
    )
    from hefesto_dualsense4unix.profiles.loader import load_all_profiles, load_profile
    from hefesto_dualsense4unix.profiles.slug import find_by_slug
    from hefesto_dualsense4unix.utils.maquina import (
        comando_do_evento,
        gravar_os_comandos_dos_eventos,
    )

    era = _perfil_do_editor(ctx)
    todos = list(load_all_profiles())
    prof = load_profile(era)
    copia = _nome_livre(f"{prof.name} (cópia)", todos)
    carimbo = carimbo_que_o_save_leva(find_by_slug(copia, todos), None)
    _gravar(prof.renomeado(copia, ponte=carimbo), ctx, p)
    comando = comando_do_evento(prof.name)
    if comando and not gravar_os_comandos_dos_eventos({copia: comando}):
        raise RuntimeError(f"“{copia}” nasceu sem o comando de “{prof.name}”.")
    _ESCOLHIDO = copia
    return _dizer(f"Cópia criada: {copia}")


@gesto("10-perfis.html", "remover", grava="delete_profile")
def remover(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    global _ARMADO, _ESCOLHIDO
    from hefesto_dualsense4unix.profiles.loader import delete_profile, o_perfil_de_fora_do_jogo
    from hefesto_dualsense4unix.profiles.manager import esquecer_o_perfil_apagado
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    nome = _perfil_do_editor(ctx)
    if not _perguntando(nome):
        _ARMADO = (nome, time.monotonic())
        raise RuntimeError(
            f"Apagar “{nome}” do disco? Clique em Remover de novo para "
            f"confirmar — o botão espera oito segundos.")
    _ARMADO = None
    if mesmo_slug(_valendo(ctx), nome) and _servico_responde(ctx):
        destino = o_perfil_de_fora_do_jogo()
        if destino:
            _ativar_o(destino, p, ctx)
    delete_profile(nome)
    esquecer_o_perfil_apagado(nome)
    _ESCOLHIDO = ""
    p.chamar("launch_env.refresh")
    return _dizer(f"Perfil removido: {nome}")


@gesto("10-perfis.html", "recarregar")
def recarregar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    carga = pacote(ctx)
    quantos = len(carga.get("perfis.linha.nome") or [])
    frase = f"Lista recarregada · {quantos} perfis"
    _anotar(frase)
    carga["perfis.desfecho"] = ""
    return {"blocos": carga.get("blocos") or {},
            "mesa": {k: v for k, v in carga.items()
                     if k != "blocos" and not isinstance(v, dict)},
            "relato": frase}


FRASE_SEM_JOGO_DA_STEAM = "Escolha o perfil de um jogo da Steam"


@gesto("10-perfis.html", "comunidade", grava="buscar_o_perfil_da_comunidade")
def comunidade(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    from hefesto_dualsense4unix.profiles.loader import load_profile
    from hefesto_dualsense4unix.profiles.perfis_da_comunidade import (
        FRASES_DA_BUSCA,
        buscar_o_perfil_da_comunidade,
    )
    from hefesto_dualsense4unix.profiles.schema import appid_do_perfil_da_comunidade

    perfil = load_profile(_perfil_do_editor(ctx))
    appid = appid_do_perfil_da_comunidade(perfil.model_dump(mode="json"))
    if appid is None:
        raise RuntimeError(FRASE_SEM_JOGO_DA_STEAM)
    busca = buscar_o_perfil_da_comunidade(appid)
    return _dizer(FRASES_DA_BUSCA[busca.desfecho])


@gesto("10-perfis.html", "procurar")
def procurar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    global _PROCURA
    _PROCURA = str(o.get("valor") or "")
    return {}


_SENTIDO_DA_FRASE = {False: ("de A a Z", "de Z a A"),
                     True: ("do mais novo ao mais antigo", "do mais antigo ao mais novo")}


@gesto("10-perfis.html", "ordenar")
def ordenar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    coluna = str(o.get("coluna") or "").strip()
    if coluna not in COLUNAS_DA_LISTA:
        raise ValueError(
            f"ordenar: o duplo clique não disse por qual coluna ({coluna!r}). "
            f"As que ordenam são {COLUNAS_DA_LISTA}.")
    atual, sentido = _prefs.ordem_da_tabela(TABELA_DA_LISTA)
    if atual != coluna:
        _prefs.guardar_ordem_da_tabela(TABELA_DA_LISTA, coluna, "asc")
        sentidos = _SENTIDO_DA_FRASE[coluna in COLUNAS_DE_DATA]
        frase = f"Ordenado por {_NOME_DA_COLUNA[coluna]}, {sentidos[0]}"
    elif sentido == "asc":
        _prefs.guardar_ordem_da_tabela(TABELA_DA_LISTA, coluna, "desc")
        sentidos = _SENTIDO_DA_FRASE[coluna in COLUNAS_DE_DATA]
        frase = f"Ordenado por {_NOME_DA_COLUNA[coluna]}, {sentidos[1]}"
    else:
        _prefs.guardar_ordem_da_tabela(TABELA_DA_LISTA, "", "")
        frase = "Ordem de sempre: o perfil que está valendo em primeiro"
    carga = pacote(ctx)
    _anotar(frase)
    carga["perfis.desfecho"] = ""
    return {"blocos": carga.get("blocos") or {},
            "mesa": {k: v for k, v in carga.items()
                     if k != "blocos" and not isinstance(v, dict)},
            "relato": frase}


@gesto("10-perfis.html", "largura-da-coluna")
def largura_da_coluna(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    tabela = str(o.get("tabela") or "").strip()
    coluna = str(o.get("coluna") or "").strip()
    if tabela not in (TABELA_DA_LISTA, TABELA_DA_GUARDA):
        raise ValueError(f"largura-da-coluna: tabela desconhecida ({tabela!r})")
    if not coluna:
        raise ValueError("largura-da-coluna: o arraste não disse qual coluna")
    try:
        pedido = int(float(str(o.get("px") or "")))
    except ValueError:
        raise ValueError(
            f"largura-da-coluna: {o.get('px')!r} não é um número de pixels"
        ) from None
    ficou = _prefs.guardar_largura_de_coluna(tabela, coluna, pedido)
    carga = pacote(ctx)
    return {"mesa": {k: v for k, v in carga.items()
                     if k != "blocos" and not isinstance(v, dict)},
            "relato": f"Coluna com {ficou} pixels"}


def _editor_de(prof: Any) -> dict[str, Any]:
    editor: dict[str, Any] = _tela.pacote_da_aba(
        [prof], ativo=None, editado=prof)["editor"]
    return editor


PONTE = {"profile_reaplicar", "chamar", "resultado"}
METODOS = {"launch_env.refresh", "profile.switch"}


PAGINA = "10-perfis.html"
PISO_DA_ABA = 17
PROVAS: list[dict[str, Any]] = [
    {"pagina": PAGINA, "gesto": "selecionar",
     "clique": {"hefPerfil": "Ensaio"},
     "chama": [("resultado", ["profile.switch"], {"name": "Ensaio"})]},
]

SEM_ECO = ("perfis.renomear", "editor.jogo", "editor.estilo",
           "editor.alvo", "editor.quando", "editor.ordem", "novo", "duplicar", "remover",
           "voltar-a-de-ontem", "recarregar", "comunidade",
           "procurar", "ordenar", "largura-da-coluna")


AGORA_NAO_DIZ = TRAVESSAO

DICA_DO_NAO_DIZ = "O controle não diz"


def _luz_agora(entrada: dict[str, Any], state: dict[str, Any], _linha: dict[str, Any]
               ) -> bool | None:
    from hefesto_dualsense4unix.interface.cartao_do_controle import rotulo_lightbar

    from . import a04_iluminacao

    estado = a04_iluminacao.estado_da_tira(rotulo_lightbar(entrada, state)[0])
    if estado == a04_iluminacao.ACESA:
        return True
    return False if estado == a04_iluminacao.APAGADA else None


def _gatilhos_agora(_entrada: dict[str, Any], _state: dict[str, Any],
                    _linha: dict[str, Any]) -> bool | None:
    return None


def _vibracao_agora(_entrada: dict[str, Any], state: dict[str, Any],
                    linha: dict[str, Any]) -> bool | None:
    if not isinstance(state.get("rumble_motores"), dict):
        return None
    from . import a05_vibracao

    barras = a05_vibracao._barras_dos_motores(state, str(linha.get("uniq") or ""))
    return any(valor > 0 for valor in barras.values())


def _alto_falante_agora(entrada: dict[str, Any], _state: dict[str, Any],
                        _linha: dict[str, Any]) -> bool | None:
    from hefesto_dualsense4unix.interface.cartao_do_controle import speaker_do_entry

    lido = speaker_do_entry(entrada)
    if lido is None:
        return None
    volume, mudo = lido
    if mudo is True or volume == 0:
        return False
    return None if mudo is None else True


def _microfone_agora(entrada: dict[str, Any], _state: dict[str, Any],
                     _linha: dict[str, Any]) -> bool | None:
    audio = entrada.get("audio")
    if not isinstance(audio, dict):
        return None
    from . import a02_controles

    calado, nao_sei = a02_controles._faces_do_microfone(audio)
    if calado:
        return False
    return None if nao_sei else True


def _sensores_agora(entrada: dict[str, Any], _state: dict[str, Any],
                    _linha: dict[str, Any]) -> bool | None:
    from . import a02_controles

    lidos = [a02_controles._sensor_ligado(entrada, qual)
             for qual in ("giroscopio", "acelerometro")]
    if any(valor is True for valor in lidos):
        return True
    return False if all(valor is False for valor in lidos) else None


def _comandos_virtuais_agora(entrada: dict[str, Any], _state: dict[str, Any],
                             _linha: dict[str, Any]) -> bool | None:
    from hefesto_dualsense4unix.core import roteador_de_movimento as rot

    from . import a02_controles

    ligada = a02_controles._mira_ligada(entrada)
    if ligada is None:
        return None
    toque = a02_controles._destino_da_mira(entrada, "toque")
    return ligada or toque not in (None, rot.DESTINO_NENHUM)


def _da_acessibilidade(entrada: dict[str, Any], secao: str) -> bool | None:
    bloco = entrada.get("acessibilidade")
    valor = bloco.get(secao) if isinstance(bloco, dict) else None
    return valor if isinstance(valor, bool) else None


def _ativacao_agora(entrada: dict[str, Any], _state: dict[str, Any],
                    _linha: dict[str, Any]) -> bool | None:
    return _da_acessibilidade(entrada, "ativacao")


def _analogicos_agora(entrada: dict[str, Any], _state: dict[str, Any],
                      _linha: dict[str, Any]) -> bool | None:
    return _da_acessibilidade(entrada, "analogicos")


QUEM_DIZ_O_AGORA: dict[str, Callable[[dict[str, Any], dict[str, Any], dict[str, Any]],
                                     bool | None]] = {
    "leds": _luz_agora,
    "triggers": _gatilhos_agora,
    "rumble": _vibracao_agora,
    "speaker": _alto_falante_agora,
    "mic": _microfone_agora,
    "sensores": _sensores_agora,
    "movimento": _comandos_virtuais_agora,
    "ativacao": _ativacao_agora,
    "analogicos": _analogicos_agora,
}


def o_agora_da_linha(linha: dict[str, Any], state: dict[str, Any]
                     ) -> list[tuple[str, str]]:
    entrada = linha.get("entrada")
    fora: list[tuple[str, str]] = []
    for secao in SECOES_DA_COLUNA:
        dono = QUEM_DIZ_O_AGORA.get(secao)
        if not isinstance(entrada, dict) or not entrada or dono is None:
            fora.append((AGORA_NAO_DIZ, DICA_DO_NAO_DIZ))
            continue
        aceso = dono(entrada, state, linha)
        if aceso is None:
            fora.append((AGORA_NAO_DIZ, DICA_DO_NAO_DIZ))
        else:
            fora.append(("sim" if aceso else "", _dica_do_agora(secao, entrada)))
    return fora


def _dica_do_agora(secao: str, entrada: dict[str, Any]) -> str:
    if secao != "movimento":
        return ""
    from .a11_calibrar_sensores import resumo_da_mira

    return resumo_da_mira(entrada.get("mira")) or ""


def _entrada_viva(conectados: Any, uniq: str) -> dict[str, Any]:
    for entrada in conectados or ():
        if isinstance(entrada, dict) and str(entrada.get("uniq") or "") == uniq:
            return entrada
    return {}


