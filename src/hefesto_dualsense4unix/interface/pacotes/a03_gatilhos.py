#!/usr/bin/env python3
from __future__ import annotations

import html
import importlib
import re
import time
from typing import Any

from hefesto_dualsense4unix.interface import a_chegada as _a_chegada
from hefesto_dualsense4unix.interface.monta import MODO_AUTOMATICO
from hefesto_dualsense4unix.profiles import formas_de_haptica as _formas
from hefesto_dualsense4unix.profiles import sem_efeito as _sem_efeito

from . import LUGAR_VAZIO, Contexto, jogador_de, perfil, registrar
from .meus_efeitos import (
    PREFIXO_DO_MEU,
    TETO_DO_NOME,
    criar_efeito,
)
from .meus_efeitos import meus_efeitos as _meus_efeitos_da
from .nome_do_jogador import como_se_chama

SEM_DONO: dict[str, str] = {}

LADOS = {"e": "left", "d": "right"}
CHEGADAS = tuple(f"gatilho_{sig}" for sig in LADOS)

NOME_DO_LADO = {"left": "Gatilho esquerdo (L2)", "right": "Gatilho direito (R2)"}

DEGRAUS_DA_FORCA = 8
CAMPO_DA_FORCA = {"l2": "forca-l2", "r2": "forca-r2"}


def nivel_da_forca(cru: Any) -> int:
    if not isinstance(cru, int) or isinstance(cru, bool):
        return 0
    return max(0, min(cru, 255)) * DEGRAUS_DA_FORCA // 255


PAGINA = "03-gatilhos.html"

_LUGAR_VAZIO = re.compile(r'data-controle="(p\d+)"[^>]*data-conectado="nao"')

_QUALQUER_LUGAR = re.compile(r'data-controle="(p\d+)"')

_COMENTARIO_CSS = re.compile(r"/\*.*?\*/", re.S)

_ENDERECOS: frozenset[str] | None = None
_VAZIOS: frozenset[str] | None = None


def _pagina_publicada() -> str:
    from hefesto_dualsense4unix.interface import onde

    try:
        return onde.pagina(PAGINA, publicado=True).read_text(encoding="utf-8")
    except OSError:
        return ""


def sem_comentarios_de_css(doc: str) -> str:
    return _COMENTARIO_CSS.sub(" ", doc).replace(" ", "").replace("\n", "")


def _a_pagina_diz_o_estilo() -> bool:
    return f"{CAMPO_DO_DO_ESTILO}-e" in _enderecos_da_pagina()


def _enderecos_da_pagina() -> frozenset[str]:
    global _ENDERECOS
    if _ENDERECOS is None:
        _ENDERECOS = frozenset(re.findall(r'data-campo="([^"]+)"', _pagina_publicada()))
    return _ENDERECOS


def _lugares_que_o_desenho_da_por_vazios() -> frozenset[str]:
    global _VAZIOS
    if _VAZIOS is None:
        _VAZIOS = frozenset(_LUGAR_VAZIO.findall(_pagina_publicada()))
    return _VAZIOS


def _todos_os_lugares_da_pagina() -> frozenset[str]:
    return frozenset(_QUALQUER_LUGAR.findall(_pagina_publicada()))


TRAVESSAO = "—"


def _escapar(texto: str) -> str:
    return (texto.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _modulo_do_src(nome: str) -> Any:
    try:
        perfil._com_o_src()
        return importlib.import_module(f"hefesto_dualsense4unix.{nome}")
    except Exception:
        return None


def _specs() -> Any:
    return _modulo_do_src("app.actions.trigger_specs")


SEM_APARELHO_AQUI = "Nenhum controle neste lugar."


def descricao_do_modo(chave: str) -> str:
    specs = _specs()
    spec = specs.get_spec(chave) if specs else None
    return str(getattr(spec, "description", "") or "")


ROTULO_DO_JOGO_DECIDE = _sem_efeito.ROTULO

GESTO_DO_MODO = "modo-dos-gatilhos"


def _rotulo_do_modo(chave: str) -> str:
    specs = _specs()
    spec = specs.get_spec(chave) if specs else None
    return str(getattr(spec, "label", "") or chave)


_PERFIL_DO_RASCUNHO: str = ""
_RASCUNHO: dict[tuple[str, str], dict[str, Any]] = {}


def _chave_do_rascunho(uniq: str, disco: str) -> tuple[str, str]:
    return (uniq.replace(":", "").lower(), disco)


def esquecer_o_rascunho() -> None:
    _RASCUNHO.clear()


def _o_rascunho_e_deste_perfil(perfil: str) -> None:
    global _PERFIL_DO_RASCUNHO
    if perfil != _PERFIL_DO_RASCUNHO:
        _PERFIL_DO_RASCUNHO = perfil
        esquecer_o_rascunho()


def _o_rascunho_e_de_quem_esta_na_mesa(uniqs: set[str]) -> None:
    for chave in [k for k in _RASCUNHO if k[0] not in uniqs]:
        _RASCUNHO.pop(chave, None)


def _lembrar_o_aplicado(perfil: str, uniq: str, disco: str,
                        cfg: dict[str, Any]) -> None:
    _o_rascunho_e_deste_perfil(perfil)
    _RASCUNHO[_chave_do_rascunho(uniq, disco)] = {
        "mode": str(cfg.get("mode") or "Off"),
        "params": [int(v) for v in (cfg.get("params") or [])],
    }


def _do_rascunho(uniq: str, disco: str) -> dict[str, Any] | None:
    return _RASCUNHO.get(_chave_do_rascunho(uniq, disco))


def _chave_no_perfil(uniq: str) -> str:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    return norm_mac(str(uniq or "").strip()) or ""


def _o_lado_que_o_perfil_cala(disco: str) -> dict[str, Any]:
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.profiles.schema import TriggersConfig

        lado = getattr(TriggersConfig(), disco)
        return {"mode": str(lado.mode), "params": list(lado.params)}
    except Exception:
        return {}


def _modo_do_lado(lado: Any) -> str:
    from hefesto_dualsense4unix.profiles.schema import MODO_DE_NASCIMENTO_DO_GATILHO

    if isinstance(lado, dict) and lado:
        return str(lado.get("mode") or MODO_DE_NASCIMENTO_DO_GATILHO)
    return MODO_DE_NASCIMENTO_DO_GATILHO


def _todos_os_gatilhos_sem_efeito(p: dict[str, Any]) -> bool:
    from hefesto_dualsense4unix.profiles.schema import MODO_SEM_EFEITO_DO_GATILHO

    globais = p.get("triggers")
    lados: list[Any] = [
        globais.get(disco) if isinstance(globais, dict) else None for disco in LADOS.values()]
    controles = p.get("controllers")
    for dele in (controles.values() if isinstance(controles, dict) else ()):
        seus = dele.get("triggers") if isinstance(dele, dict) else None
        if isinstance(seus, dict):
            lados.extend(seus.get(disco) for disco in LADOS.values()
                         if isinstance(seus.get(disco), dict) and seus.get(disco))
    return all(_modo_do_lado(lado) == MODO_SEM_EFEITO_DO_GATILHO for lado in lados)


def modo_dos_gatilhos_do_perfil(p: dict[str, Any] | None) -> str:
    from hefesto_dualsense4unix.profiles.schema import (
        MODO_PERSONALIZADO,
        decidir_o_modo_dos_gatilhos,
        extensao_do_modo,
    )

    if not isinstance(p, dict) or not p:
        return MODO_PERSONALIZADO
    globais = p.get("triggers")
    escrito = globais.get("modo") if isinstance(globais, dict) else None
    if "name" not in p:
        vale = escrito == MODO_AUTOMATICO or extensao_do_modo(escrito) is not None
        return str(escrito) if vale else MODO_PERSONALIZADO
    return decidir_o_modo_dos_gatilhos(
        escrito if isinstance(escrito, str) else None, _todos_os_gatilhos_sem_efeito(p))


def _o_modo_escrito_e_automatico(p: dict[str, Any] | None) -> bool:
    globais = p.get("triggers") if isinstance(p, dict) else None
    return isinstance(globais, dict) and globais.get("modo") == MODO_AUTOMATICO


RECADO_DO_AUTOMATICO_PARADO = (
    "Os gatilhos estão no modo automático: o jogo comanda, e o estilo do perfil ajusta. "
    "Passe para o modo personalizado para escolher.")


def _nao_no_automatico(ctx: Contexto) -> None:
    nome = perfil.nome_do_ativo(ctx.state).strip()
    if _o_modo_escrito_e_automatico(perfil.ativo_que_vale(nome)):
        raise RuntimeError(RECADO_DO_AUTOMATICO_PARADO)


def _o_que_o_controle_recebe(p: dict[str, Any] | None, uniq: str,
                             disco: str) -> dict[str, Any]:
    if _o_modo_escrito_e_automatico(p):
        return {"mode": "Off", "params": []}
    seu = _do_rascunho(uniq, disco)
    if seu:
        return seu
    if not p:
        return {}
    return _o_lado_da_peca(p, uniq, disco) or _o_que_o_perfil_da(p, disco)


def _o_lado_da_peca(p: dict[str, Any] | None, uniq: str, disco: str) -> dict[str, Any] | None:
    alvo = _chave_no_perfil(uniq)
    controles = (p or {}).get("controllers")
    for chave, dele in (controles.items() if isinstance(controles, dict) else ()):
        if not alvo or _chave_no_perfil(str(chave)) != alvo or not isinstance(dele, dict):
            continue
        seus = dele.get("triggers")
        escrito = seus.get(disco) if isinstance(seus, dict) else None
        if isinstance(escrito, dict) and escrito:
            return escrito
    return None


def _receita_do_lado(estilo: str, disco: str) -> dict[str, Any] | None:
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import (
        POR_CHAVE,
        chave_do_catalogo,
        numeros_do_lado,
    )

    dele = POR_CHAVE.get(str(chave_do_catalogo(estilo))) if estilo else None
    lado = getattr(dele, "l2" if disco == "left" else "r2", None)
    specs = _specs()
    spec = specs.get_spec(lado.modo) if specs is not None and lado is not None else None
    if dele is None or lado is None or specs is None or spec is None:
        return None
    if not getattr(dele, "gatilho", None):
        return None
    return {"mode": str(lado.modo),
            "params": list(specs.preset_to_positional_params(spec, numeros_do_lado(dele, lado)))}


def _o_mesmo_gatilho(um: dict[str, Any] | None, outro: dict[str, Any] | None) -> bool:
    return (str((um or {}).get("mode") or "Off") == str((outro or {}).get("mode") or "Off")
            and _params_inteiros(um or {}) == _params_inteiros(outro or {}))


def _o_que_o_perfil_da(p: dict[str, Any] | None, disco: str) -> dict[str, Any]:
    globais = (p or {}).get("triggers")
    escrito = globais.get(disco) if isinstance(globais, dict) else None
    if isinstance(escrito, dict) and escrito:
        return escrito
    return _o_lado_que_o_perfil_cala(disco)


def _a_escolha_e_do_estilo(p: dict[str, Any] | None, uniq: str, disco: str) -> bool:
    if not p or not _formas.tem_estilo(_estilo_do_perfil(p)) or _o_modo_escrito_e_automatico(p):
        return False
    if _do_rascunho(uniq, disco) or _o_lado_da_peca(p, uniq, disco):
        return False
    globais = p.get("triggers")
    escrito = globais.get(disco) if isinstance(globais, dict) else None
    receita = _receita_do_lado(_estilo_do_perfil(p), disco)
    return not escrito or receita is None or _o_mesmo_gatilho(escrito, receita)


def meus_efeitos() -> dict[str, Any]:
    return _meus_efeitos_da("gatilhos")


def _meia_do_efeito(efeito: Any, disco: str) -> dict[str, Any] | None:
    if not isinstance(efeito, dict):
        return None
    meia = efeito.get(disco)
    if not isinstance(meia, dict) or not meia.get("mode"):
        return None
    return meia


def _meu_efeito_que_casa(disco: str, cfg: dict[str, Any]) -> str:
    modo_agora = str((cfg or {}).get("mode") or "Off")
    params_agora = list((cfg or {}).get("params") or [])
    for nome, efeito in meus_efeitos().items():
        meia = _meia_do_efeito(efeito, disco)
        if meia is None:
            continue
        if str(meia.get("mode")) == modo_agora and list(meia.get("params") or []) == params_agora:
            return nome
    return ""


def _na_lista_da_tela(modo: str, params: list[int], specs: Any) -> tuple[str, list[int]]:
    if specs is None:
        return modo, params
    nome, ajustes = specs.na_lista_de_onze(modo, params)
    return str(nome), [int(v) for v in ajustes]


def _do_lado(cfg: dict[str, Any], specs: Any) -> dict[str, Any]:
    nome, params = _na_lista_da_tela(
        str((cfg or {}).get("mode") or "Off"), _params_inteiros(cfg or {}), specs)
    spec = specs.get_spec(nome) if specs else None
    return {"modo": spec.label if spec else nome, "modo-chave": nome, "params": params,
            "cru": (str((cfg or {}).get("mode") or "Off"), _params_inteiros(cfg or {}))}


SEUS_EFEITOS = "Seus efeitos"

SEM_IMERSAO = _sem_efeito.VALOR

PREFIXO_DO_ACIONAMENTO = "acionamento:"
PREFIXO_DO_SEU_ACIONAMENTO = "meu-acionamento:"
GRUPO_DO_PERFIL = "Do perfil"


def _imersoes() -> Any:
    return _modulo_do_src("profiles.efeitos_de_imersao")


def _estilo_do_perfil(p: dict[str, Any] | None) -> str:
    return str((p or {}).get("estilo") or "")


def _rotulo_do_estilo(chave: str) -> str:
    if not chave:
        return ""
    estilos = _modulo_do_src("profiles.estilos_de_jogo")
    estilo = estilos.POR_CHAVE.get(chave) if estilos else None
    return estilo.rotulo if estilo else ""


def _grupo_dos_seus(itens: list[tuple[str, str]]) -> str:
    if not itens:
        return ""
    dentro = "".join(f'<option value="{_escapar(valor)}">{_escapar(nome)}</option>'
                     for valor, nome in itens)
    return f'<optgroup label="{SEUS_EFEITOS}">{dentro}</optgroup>'


def _seus_efeitos_do_gatilho(disco: str) -> list[tuple[str, str]]:
    seus = [(PREFIXO_DO_MEU + n, n) for n in _meus_efeitos_da("imersao")]
    if disco:
        seus += [(PREFIXO_DO_SEU_ACIONAMENTO + n, n) for n, e in meus_efeitos().items()
                 if _meia_do_efeito(e, disco) is not None]
    return seus


def _params_da_imersao(imersao: Any, modo: str, estilo: str) -> list[int] | None:
    imer, specs = _imersoes(), _specs()
    spec = specs.get_spec(modo) if specs else None
    if imer is None or spec is None:
        return None
    ajustes = imer.ajustes_da_imersao(imersao, modo, estilo)
    if ajustes is None:
        return None
    return [int(v) for v in specs.preset_to_positional_params(spec, ajustes)]


def _metade_da_imersao_criada(item: Any) -> dict[str, Any] | None:
    specs = _specs()
    if specs is None or not isinstance(item, dict):
        return None
    base, nomeados = str(item.get("base") or ""), item.get("parametros")
    spec = specs.get_spec(base)
    if spec is None or not isinstance(nomeados, dict):
        return None
    valores = {str(k): int(v) for k, v in nomeados.items()
               if isinstance(v, (int, float)) and not isinstance(v, bool)}
    return {"mode": base,
            "params": [int(v) for v in specs.preset_to_positional_params(spec, valores)]}


CAMPO_DA_IMERSAO = "imersao"

PREFIXO_DA_DICA_DA_IMERSAO = "dica-imersao-"

PREFIXO_DA_FAMILIA_DA_IMERSAO = "familia-imersao-"
DICA_DO_SEM_IMERSAO = "O gatilho livre, de fábrica."

CAMPO_DO_ESTILO = "estilo-do-perfil"

DO_ESTILO = "do_estilo"

ROTULO_DO_ESTILO = "Do estilo"

SELETOR_DOS_SEUS = "#criar-gatilhos .meus"


def rotulo_do_do_estilo(estilo: str, disco: str) -> str:
    estilos = _modulo_do_src("profiles.estilos_de_jogo") if estilo and disco else None
    dele = estilos.POR_CHAVE.get(str(estilos.chave_do_catalogo(estilo))) if estilos else None
    lado = (getattr(dele, "l2" if disco == "left" else "r2", None)
            if dele is not None and getattr(dele, "gatilho", None) else None)
    if lado is None:
        return ROTULO_DO_ESTILO
    imer = _imersoes()
    feita = imer.POR_CHAVE.get(str(getattr(lado, "imersao", None) or "")) if imer else None
    modo = str(getattr(lado, "modo", "") or "Off")
    if feita is not None:
        nome = " ".join(p for p in (imer.familia_da_pagina(feita),
                                    imer.variante_da_pagina(feita)) if p)
    elif modo == "Off":
        nome = "livre"
    else:
        nome = _rotulo_do_modo(modo)
    return f"{ROTULO_DO_ESTILO} · {nome}"


CAMPO_DO_DO_ESTILO = "imersao-do-estilo"
SIGLA_DO_DISCO = {"left": "e", "right": "d"}


def opcao_do_do_estilo(estilo: str, disco: str, diz_o_que_e: bool = False) -> str:
    if not diz_o_que_e or disco not in SIGLA_DO_DISCO:
        return f'<option value="{DO_ESTILO}">{ROTULO_DO_ESTILO}</option>'
    campo = f"{CAMPO_DO_DO_ESTILO}-{SIGLA_DO_DISCO[disco]}"
    texto = _escapar(rotulo_do_do_estilo(estilo, disco))
    return (f'<option value="{DO_ESTILO}" data-campo="{campo}" '
            f'data-hef-alvo="texto">{texto}</option>')


def _params_inteiros(cfg: dict[str, Any]) -> list[int]:
    fora: list[int] = []
    for v in (cfg or {}).get("params") or []:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return []
        fora.append(int(v))
    return fora


def dica_da_imersao(chave: str) -> str:
    imer = _imersoes()
    feita = imer.POR_CHAVE.get(chave) if imer else None
    if feita is not None:
        return f"{feita.rotulo}. {feita.dica}"
    if chave.startswith((PREFIXO_DO_MEU, PREFIXO_DO_SEU_ACIONAMENTO)):
        return "Um efeito que você criou"
    if chave.startswith(PREFIXO_DO_ACIONAMENTO):
        modo_ = chave[len(PREFIXO_DO_ACIONAMENTO):]
        return f"{_rotulo_do_modo(modo_)}. {descricao_do_modo(modo_)}"
    if chave == SEM_IMERSAO:
        return DICA_DO_SEM_IMERSAO
    return "O que o gatilho faz no jogo"


def familia_da_imersao(chave: str) -> str:
    imer = _imersoes()
    feita = imer.POR_CHAVE.get(chave) if imer else None
    return str(imer.familia_da_pagina(feita)) if imer and feita is not None else ""


def html_dos_seus_efeitos() -> str:
    return "".join(
        f'<span class="meu" data-dica="Efeito do gatilho"><i style="--cor:var(--pink)"></i>'
        f"{_escapar(n)}</span>"
        for n in [*meus_efeitos(), *_meus_efeitos_da("imersao")])


def _imersao_que_casa(
    modo: str, params: list[int], cru: tuple[str, list[int]] | None = None,
) -> str:
    for nome, item in _meus_efeitos_da("imersao").items():
        meia = _metade_da_imersao_criada(item)
        if meia and meia["mode"] == modo and meia["params"] == params:
            return f"{PREFIXO_DO_MEU}{nome}"
    imer, specs = _imersoes(), _specs()
    spec = specs.get_spec(modo) if specs else None
    if imer is None or spec is None:
        return SEM_IMERSAO
    achada = imer.imersao_dos_numeros(modo, params)
    if achada is None and cru is not None and cru[0] != modo:
        achada = imer.imersao_dos_numeros(cru[0], cru[1])
        if achada is not None and modo not in imer.FAMILIAS.get(achada[0].familia, ()):
            achada = None
    if achada is not None:
        return str(imer.IGUAL_A.get(achada[0].chave, achada[0].chave))
    if not params or params == _padroes(modo):
        return SEM_IMERSAO
    if cru is not None and not cru[1]:
        return SEM_IMERSAO
    return ""


def _efeito_da_lista(modo_: str, params: list[int], cru: tuple[str, list[int]] | None,
                     disco: str, cfg: dict[str, Any]) -> str:
    feita = _imersao_que_casa(modo_, params, cru)
    if feita not in (SEM_IMERSAO, "") or modo_ in ("Off", ""):
        return feita
    nome = _meu_efeito_que_casa(disco, cfg)
    if nome:
        return f"{PREFIXO_DO_SEU_ACIONAMENTO}{nome}"
    return f"{PREFIXO_DO_ACIONAMENTO}{modo_}"


def _com_maiuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


def html_das_opcoes_de_imersao(estilo: str = "", disco: str = "", do_perfil: str = "",
                               diz_o_estilo: bool = False) -> str:
    partes = [_sem_efeito.opcao(DICA_DO_SEM_IMERSAO),
              opcao_do_do_estilo(estilo, disco, diz_o_estilo)]
    if do_perfil.startswith(PREFIXO_DO_ACIONAMENTO):
        modo_ = do_perfil[len(PREFIXO_DO_ACIONAMENTO):]
        partes.append(
            f'<optgroup label="{GRUPO_DO_PERFIL}"><option value="{_escapar(do_perfil)}" '
            f'title="{_escapar(descricao_do_modo(modo_))}">{_escapar(_rotulo_do_modo(modo_))}'
            f"</option></optgroup>")
    imer = _imersoes()
    for familia, da_familia in (imer.imersoes_por_familia(estilo) if imer else ()):
        itens = "".join(
            f'<option value="{_escapar(i.chave)}" title="{_escapar(i.dica)}">'
            f"{_escapar(_com_maiuscula(imer.variante_da_pagina(i)))}</option>" for i in da_familia)
        partes.append(f'<optgroup label="{_escapar(familia)}">{itens}</optgroup>')
    partes.append(_grupo_dos_seus(_seus_efeitos_do_gatilho(disco)))
    return "".join(partes)


CLASSE_DO_CHIP = "cabeca"

CAMPO_DO_CHIP = "chip-do-controle"

CAMPO_DO_PLASTICO = "plastico"

ALVO_DO_PLASTICO = "plastico"

PONTO = ' <span class="pt">•</span> '


def cor_de_borda(tinta: str) -> str:
    tinta = (tinta or "").strip()
    return tinta if tinta.startswith("#") else ""


def miolo_do_chip(jogador: int, nome: str, via: str,
                  conectado: bool = True) -> str:
    if not conectado:
        return f"P{jogador}{PONTO}Desconectado"
    pedacos = [f"P{jogador}"]
    if nome:
        pedacos.append(html.escape(nome, quote=False))
    if via:
        pedacos.append(via)
    return PONTO.join(pedacos)


def chip_do_controle(jogador: int, nome: str, via: str, plastico: str,
                     conectado: bool = True) -> str:
    cor = cor_de_borda(plastico)
    classe = "chip plastico" if conectado else "chip vazio"
    if not conectado:
        dica = SEM_APARELHO_AQUI
    elif cor:
        dica = f"{nome} — a borda é a cor do plástico" if nome else ""
    elif plastico:
        dica = (f"{nome} — o acabamento deste modelo não cabe num hexadecimal, "
                f"e a borda fica neutra" if nome else
                "O acabamento deste modelo não cabe num hexadecimal, e a borda "
                "fica neutra.")
    else:
        dica = nome
    titulo = f' data-dica="{html.escape(dica, quote=True)}"' if dica else ""
    return (f'<span class="{classe}"{titulo}>'
            f"{miolo_do_chip(jogador, nome, via, conectado)}</span>")


def _cabeca_do_controle(jogador: int, nome: str, via: str, plastico: str,
                        conectado: bool = True) -> str:
    cor = cor_de_borda(plastico) if conectado else ""
    estilo = f' style="--plastico:{cor}"' if cor else ""
    return (f'<div class="{CLASSE_DO_CHIP}" data-campo="{CAMPO_DO_PLASTICO}"'
            f' data-hef-alvo="{ALVO_DO_PLASTICO}"{estilo}>'
            f'<span data-campo="{CAMPO_DO_CHIP}" data-hef-alvo="html">'
            f"{chip_do_controle(jogador, nome, via, plastico, conectado)}"
            f"</span></div>")


def _cor_do_plastico(slug: str) -> str:
    if not slug:
        return ""
    try:
        import monta

        return str(monta.cor_de_css(slug))
    except (Exception, SystemExit):
        return ""


def _casa_na_mesa(ctx: Contexto, uniq: str) -> dict[str, Any]:
    for m in ctx.mesa:
        if str(m.get("uniq") or "") == uniq:
            return m
    return {}


def seletor_do_chip(pref: str) -> str:
    return f'[data-controle="{pref}"] [data-campo="{CAMPO_DO_CHIP}"]'


def _numero_da_posicao(pref: str) -> int:
    digitos = "".join(ch for ch in pref if ch.isdigit())
    return int(digitos) if digitos else 0


def _identidade_viva(ctx: Contexto, c: dict[str, Any]) -> tuple[int, str, str, str]:
    from . import VIA_DO_TRANSPORTE

    casa = _casa_na_mesa(ctx, str(c.get("uniq") or ""))
    via = str(casa.get("via")
              or VIA_DO_TRANSPORTE.get(str(c.get("transport") or "").lower(), ""))
    nome = como_se_chama(c.get("uniq"), c.get("nome_declarado") or casa.get("nome"))
    jogador = casa.get("jogador")
    if not isinstance(jogador, int) or isinstance(jogador, bool):
        jogador = _numero_da_posicao(str(casa.get("pref") or ""))
    return jogador, nome, via, _cor_do_plastico(str(casa.get("cor") or ""))


def _cabecalho_vivo(ctx: Contexto, c: dict[str, Any]) -> tuple[str, str]:
    identidade = _identidade_viva(ctx, c)
    chip = chip_do_controle(*identidade)
    return chip, cor_de_borda(identidade[3])


def _chip_do_lugar_vazio(pref: str) -> str:
    return chip_do_controle(_numero_da_posicao(pref), "", "", "", conectado=False)


@registrar("03-gatilhos.html")
def pacote(ctx: Contexto) -> dict[str, Any]:
    specs = _specs()
    p = perfil.ativo(ctx.state.get("active_profile"))
    vale = perfil.ativo_que_vale(ctx.state.get("active_profile"))
    tem_endereco = _enderecos_da_pagina()

    _o_rascunho_e_deste_perfil(perfil.nome_do_ativo(ctx.state))
    _o_rascunho_e_de_quem_esta_na_mesa(
        {_chave_do_rascunho(str(c.get("uniq") or ""), "")[0] for c in ctx.conectados})

    pref_de = {str(m.get("uniq") or ""): str(m.get("pref") or "") for m in ctx.mesa}
    estilo = _estilo_do_perfil(p)

    colunas: dict[str, dict[str, Any]] = {}
    blocos: dict[str, str] = {}
    pintados = 0
    for c in ctx.conectados:
        uniq = str(c.get("uniq") or "")
        entradas = c.get("inputs") or {}
        l2, r2 = entradas.get("l2_raw"), entradas.get("r2_raw")

        cfgs = {sig: _o_que_o_controle_recebe(vale, uniq, disco)
                for sig, disco in LADOS.items()}
        deste = {sig: _do_lado(cfgs[sig], specs) for sig in LADOS}

        chip, plastico = _cabecalho_vivo(ctx, c)
        col: dict[str, object] = {
            CAMPO_DO_CHIP: chip,
            CAMPO_DO_PLASTICO: plastico,
            "l2-raw": l2, "r2-raw": r2,
            "l2-pct": round((l2 or 0) / 255 * 100),
            "r2-pct": round((r2 or 0) / 255 * 100),
            CAMPO_DA_FORCA["l2"]: nivel_da_forca(l2),
            CAMPO_DA_FORCA["r2"]: nivel_da_forca(r2), **_intensidade_da_coluna(vale, uniq),
        }
        for sig, d in deste.items():
            col[f"modo-{sig}"] = d["modo"]
            feita = _efeito_da_lista(
                str(d["modo-chave"]), list(d["params"]), d["cru"], LADOS[sig], cfgs[sig])
            d["feita"] = feita
            do_estilo = _a_escolha_e_do_estilo(p, uniq, LADOS[sig])
            col[f"{CAMPO_DA_IMERSAO}-{sig}"] = DO_ESTILO if do_estilo else feita
            col[f"{PREFIXO_DA_DICA_DA_IMERSAO}{sig}"] = dica_da_imersao(feita)
            if _a_pagina_diz_o_estilo():
                rotulo = rotulo_do_do_estilo(estilo, LADOS[sig])
                col[f"{CAMPO_DO_DO_ESTILO}-{sig}"] = rotulo
                if do_estilo:
                    col[f"{PREFIXO_DA_DICA_DA_IMERSAO}{sig}"] = (
                        f"{rotulo}. {dica_da_imersao(feita).partition('. ')[2]}".rstrip(". "))
            col[f"{PREFIXO_DA_FAMILIA_DA_IMERSAO}{sig}"] = (
                "" if do_estilo else familia_da_imersao(feita))
            col.update(_a_chegada.campos_da_coluna(
                f"gatilho_{sig}", _a_chegada.chegada(ctx.state, c, f"gatilho_{sig}")))
        colunas[uniq] = col
        pintados += sum(1 for k in col if k in tem_endereco)
        blocos.update(_blocos_da_coluna(pref_de.get(uniq) or uniq, deste, estilo=estilo))

    ocupados = {str(m.get("pref") or "") for m in ctx.mesa}
    sem_ninguem = _do_lado({}, specs)
    chegada_vazia = _a_chegada.do_lugar_vazio(ctx.state, CHEGADAS)
    for pref in sorted(_lugares_que_o_desenho_da_por_vazios() - ocupados):
        vazia: dict[str, Any] = {f"{PREFIXO_DA_DICA_DA_IMERSAO}{sig}": SEM_APARELHO_AQUI
                                 for sig in LADOS}
        vazia.update({f"{CAMPO_DA_IMERSAO}-{sig}": _sem_efeito.VALOR for sig in LADOS})
        vazia.update({f"{PREFIXO_DA_FAMILIA_DA_IMERSAO}{sig}": "" for sig in LADOS})
        vazia[CAMPO_DO_CHIP] = _chip_do_lugar_vazio(pref)
        vazia[CAMPO_DO_PLASTICO] = ""
        vazia.update(dict.fromkeys(CAMPO_DA_FORCA.values(), 0))
        vazia.update(chegada_vazia)
        colunas[pref] = vazia
        pintados += sum(1 for k in vazia if k in tem_endereco)

    for pref in sorted(_todos_os_lugares_da_pagina() - ocupados):
        blocos.update(_blocos_da_coluna(
            pref, dict.fromkeys(LADOS, sem_ninguem), estilo=estilo))
        if CAMPO_DO_CHIP not in (colunas.get(pref) or {}):
            blocos[seletor_do_chip(pref)] = _chip_do_lugar_vazio(pref)

    blocos[SELETOR_DOS_SEUS] = html_dos_seus_efeitos()
    modo_da_aba = _monta().modo_na_tela(modo_dos_gatilhos_do_perfil(vale), ABA_DO_MODO)
    return {
        "colunas": colunas,
        "blocos": blocos,
        LUGAR_VAZIO: chegada_vazia,
        CAMPO_DO_ESTILO: _rotulo_do_estilo(estilo),
        GESTO_DO_MODO: modo_da_aba,
        f"{GESTO_DO_MODO}-{MODO_AUTOMATICO}": "sim" if modo_da_aba == MODO_AUTOMATICO else "",
        f"{GESTO_DO_MODO}-personalizado": "sim" if modo_da_aba == "personalizado" else "",
        **_monta().campo_da_extensao(GESTO_DO_MODO, ABA_DO_MODO, modo_da_aba),
        "sem_dono": {},
        "cobertura": {"pintados": pintados, "sem_dono": len(SEM_DONO),
                      "sem_endereco": sum(1 for col in colunas.values()
                                          for k in col if k not in tem_endereco),
                      "blocos": len(blocos)},
    }


def _blocos_da_coluna(pref: str, deste: dict[str, dict[str, Any]],
                      estilo: str = "") -> dict[str, str]:
    fora: dict[str, str] = {}
    if not pref:
        return fora
    for sig, lado in deste.items():
        fora[f'[data-controle="{pref}"] select.g2-imersao[data-lado="{sig}"]'] = (
            html_das_opcoes_de_imersao(estilo, LADOS[sig], str(lado.get("feita") or ""),
                                       _a_pagina_diz_o_estilo()))
    return fora


from . import gesto  # noqa: E402


def _uniq(o: dict[str, Any]) -> str:
    return str(o.get("uniq") or "")


def _exigir_controle(o: dict[str, Any], gesto_: str) -> str:
    uniq = _uniq(o)
    if uniq:
        return uniq
    lugar = str(o.get("controle") or "").strip()
    if lugar:
        raise RuntimeError(
            f"não há controle no lugar {lugar.upper()}. Ligue um aqui e ele "
            f"pega o efeito.")
    raise ValueError(f"{gesto_}: o clique não disse em qual controle")


def _lado(o: dict[str, Any]) -> str:
    sigla = str(o.get("lado") or "").strip()
    if sigla not in LADOS:
        raise ValueError(
            f"o clique não disse qual gatilho (veio {sigla!r}; espero 'e' ou 'd'). "
            f"É o `data-lado` do campo de escolha.")
    return LADOS[sigla]


def _escolhido(o: dict[str, Any]) -> str:
    return str(o.get("modo") or o.get("v") or o.get("valor") or "").strip()


def _desfecho(resposta: Any) -> tuple[bool, str, dict[str, Any] | None]:
    if isinstance(resposta, tuple):
        motivo = resposta[1] if len(resposta) > 1 else ""
        corpo = resposta[2] if len(resposta) > 2 else None
        return (bool(resposta[0]), str(motivo or ""),
                corpo if isinstance(corpo, dict) else None)
    return bool(resposta), "", None


def _na_lingua_da_tela(motivo: str, modo: str) -> str:
    if not motivo:
        return motivo
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.app.actions.triggers_actions import (
            humanizar_erro_gatilho,
        )
    except Exception:
        return motivo
    specs = _specs()
    spec = specs.get_spec(modo) if specs else None
    return humanizar_erro_gatilho(motivo, spec) or motivo


def _padroes(nome: str) -> list[int]:
    specs = _specs()
    if specs is None:
        raise RuntimeError(
            "modo: não consegui ler os ajustes deste modo, e aplicá-lo assim "
            "deixaria o gatilho solto. Nada foi mandado.")
    spec = specs.get_spec(nome)
    if spec is None:
        raise ValueError(
            f"modo: {nome!r} não é um dos modos do produto "
            f"(`app/actions/trigger_specs.PRESETS`).")
    return list(specs.preset_to_positional_params(spec, {}))


_E_TAMBEM = " · "


def _aplicar(p: Any, lado: str, modo_: str, params: list[int],
             uniq: str, ctx: Contexto | None = None) -> tuple[bool, str, str]:
    if modo_ == "Off":
        params = []
    seguem = _os_que_seguem_o_perfil(ctx, uniq, lado)
    ok, motivo, corpo = _mandar(p, lado, modo_, params, uniq)
    nao_guardou = ""
    if ok and _chegou_ao_aparelho(corpo):
        nome = perfil.nome_do_ativo(ctx.state if ctx else None)
        _lembrar_o_aplicado(nome, uniq, lado, {"mode": modo_, "params": params})
        nao_guardou = _guardar_no_perfil(ctx, p, uniq, lado,
                                         {"mode": modo_, "params": params})
        _levar_aos_que_seguem(p, nome, seguem, lado, {"mode": modo_, "params": params})
    ok, motivo = _conferir_o_desfecho(lado, modo_, ok, motivo, corpo, ctx, uniq)
    recibo = ""
    if nao_guardou:
        recibo = _recibo(lado, modo_, corpo, ctx, uniq)
    if nao_guardou:
        recibo = _E_TAMBEM.join((recibo, nao_guardou))
    return ok, motivo, recibo


def _mandar(p: Any, disco: str, modo_: str, params: list[int],
            uniq: str) -> tuple[bool, str, dict[str, Any] | None]:
    if modo_ == "Off":
        return _desfecho(p.trigger_reset_detalhado(disco, uniq=uniq))
    return _desfecho(p.trigger_set_detalhado(disco, modo_, params, uniq=uniq))


def _os_que_seguem_o_perfil(ctx: Contexto | None, uniq: str, disco: str) -> list[str]:
    nome = perfil.nome_do_ativo(getattr(ctx, "state", None)).strip() if ctx else ""
    if not nome:
        return []
    cru = perfil.ativo(nome)
    if not cru or _o_lado_da_peca(cru, uniq, disco):
        return []
    alvo = _chave_no_perfil(uniq)
    outros = [str(c.get("uniq") or "") for c in (ctx.conectados if ctx else [])]
    return [o for o in dict.fromkeys(outros)
            if o and _chave_no_perfil(o) != alvo and not _o_lado_da_peca(cru, o, disco)]


def _levar_aos_que_seguem(p: Any, nome: str, seguem: list[str], disco: str,
                          cfg: dict[str, Any]) -> None:
    modo_, params = str(cfg.get("mode") or "Off"), _params_inteiros(cfg)
    for outro in seguem:
        ok, _motivo, corpo = _mandar(p, disco, modo_, params, outro)
        if ok and _chegou_ao_aparelho(corpo):
            _lembrar_o_aplicado(nome, outro, disco, {"mode": modo_, "params": params})


def _guardar_no_perfil(ctx: Contexto | None, p: Any, uniq: str, disco: str,
                       cfg: dict[str, Any]) -> str:
    nome = perfil.nome_do_ativo(getattr(ctx, "state", None)).strip()
    perfil._com_o_src()
    if not nome:
        return _guardar_no_computador(nome, uniq, disco, cfg)
    try:
        prof = perfil._com_o_src().load_profile(nome)
    except Exception:
        return (f"o efeito foi para o aparelho, mas não entrou no perfil "
                f"{nome}. Ele vale até você trocar de perfil.")
    try:
        novo = (_com_os_gatilhos(prof, uniq, {disco: cfg}) if _a_peca_escreve(prof, uniq, disco)
                else _com_o_lado_do_perfil(prof, disco, cfg))
        if novo is not None:
            _gravar_so_o_gatilho(novo, p)
    except Exception as erro:
        raise RuntimeError(
            f"o efeito foi para o aparelho, mas não entrou no perfil "
            f"{nome}. Ele vale até você trocar de perfil.") from erro
    return ""


def _a_peca_escreve(prof: Any, uniq: str, disco: str) -> bool:
    alvo = _chave_no_perfil(uniq)
    for chave, dele in (prof.controllers or {}).items():
        seus = getattr(dele, "triggers", None)
        if seus is not None and _chave_no_perfil(chave) == alvo and disco in seus.model_fields_set:
            return True
    return False


def _com_o_lado_do_perfil(prof: Any, disco: str, cfg: dict[str, Any]) -> Any:
    from hefesto_dualsense4unix.profiles.schema import TriggerConfig

    novo = TriggerConfig(**cfg)
    antes = prof.triggers
    if "triggers" in prof.model_fields_set and disco in antes.model_fields_set and (
            getattr(antes, disco) == novo):
        return None
    return prof.model_copy(update={"triggers": antes.model_copy(update={disco: novo})})


def _guardar_no_computador(nome: str, uniq: str, disco: str, cfg: dict[str, Any]) -> str:
    chave = _chave_no_perfil(uniq)
    if not chave:
        return ("o efeito foi para o aparelho, mas este controle não tem endereço fixo. "
                "Ele vale até você desligar o controle.")
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import gravar_pelo_gesto

    try:
        gravar_pelo_gesto(
            CARTAO_DA_INTENSIDADE, nome,
            lambda vista: _com_os_gatilhos(vista, uniq, {disco: cfg}),
            uniq=chave, origem="interface-nova")
    except Exception as erro:
        raise RuntimeError(
            "o efeito foi para o aparelho, mas não ficou guardado no computador. "
            "Ele vale até você desligar o controle.") from erro
    return ""


_CAMPOS_DE_DESTINO = ("aplicado_em", "guardado_em")


def _fala_de_destino(corpo: dict[str, Any] | None) -> bool:
    return isinstance(corpo, dict) and any(c in corpo for c in _CAMPOS_DE_DESTINO)


def _chegou_ao_aparelho(corpo: dict[str, Any] | None) -> bool:
    if not _fala_de_destino(corpo):
        return True
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.app.ipc_bridge import destinos_da_aplicacao
    except Exception:
        return True
    aplicado, _ = destinos_da_aplicacao(corpo)
    return bool(aplicado)


def _como_a_janela_pergunta(ctx: Contexto | None, uniq: str) -> Any:
    from hefesto_dualsense4unix.app.alvo_de_edicao import AlvoDeEdicao, EstadoDoAlvo

    conectados = list((ctx.conectados if ctx else []) or [])
    rotulo = ""
    for c in conectados:
        if str(c.get("uniq") or "") == uniq:
            rotulo = f"Controle {jogador_de(c) or '?'}"
            break

    class _Janela:
        def __init__(self) -> None:
            self._alvo_de_edicao = AlvoDeEdicao(EstadoDoAlvo.CONTROLE, uniq=uniq,
                                                label=rotulo or None)
            self._target_uniq_by_index = {i: str(c.get("uniq") or "")
                                          for i, c in enumerate(conectados)}
            self._modo_nativo_ligado = bool(
                (ctx.state if ctx else {}).get("native_mode"))

    return _Janela()


def _assunto(lado: str, modo_: str) -> str:
    return f"{NOME_DO_LADO.get(lado, lado)}: {modo_}"


def _recibo(lado: str, modo_: str, corpo: dict[str, Any] | None,
            ctx: Contexto | None, uniq: str) -> str:
    assunto = _assunto(lado, modo_)
    if not _fala_de_destino(corpo):
        return f"{assunto} aplicado"
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.app.textos_de_aplicacao import frase_do_desfecho

        return frase_do_desfecho(assunto, corpo, _como_a_janela_pergunta(ctx, uniq))
    except Exception:
        return f"{assunto} aplicado"


def _conferir_o_desfecho(lado: str, modo_: str, ok: bool, motivo: str,
                         corpo: dict[str, Any] | None,
                         ctx: Contexto | None, uniq: str) -> tuple[bool, str]:
    assunto = _assunto(lado, modo_)
    if not ok or corpo is None:
        return ok, motivo
    calado = ((not _fala_de_destino(corpo) or _chegou_ao_aparelho(corpo))
              and not str(corpo.get("motivo") or ""))
    if calado:
        return ok, motivo
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.app.textos_de_aplicacao import frase_do_desfecho

        frase = frase_do_desfecho(assunto, corpo, _como_a_janela_pergunta(ctx, uniq))
    except Exception:
        frase = f"{assunto} — o Hefesto respondeu, e nenhum controle recebeu."
    raise RuntimeError(frase)


def _metade_do_meu(nome: str, lado: str) -> tuple[str, list[int]]:
    meia = _meia_do_efeito(meus_efeitos().get(nome), lado)
    if meia is None:
        raise RuntimeError(
            f"«{nome}» não tem nada para este gatilho: quando ele foi "
            f"guardado, só o outro lado estava ajustado.")
    return (str(meia.get("mode") or "Off"),
            [int(v) for v in (meia.get("params") or [])])


def _ajustes_de_agora(ctx: Contexto, uniq: str, disco: str, modo_: str) -> list[int]:
    p = perfil.ativo_que_vale(ctx.state.get("active_profile"))
    cfg = _o_que_o_controle_recebe(p, uniq, disco)
    agora, params = _na_lista_da_tela(str(cfg.get("mode") or "Off"), _params_inteiros(cfg),
                                      _specs())
    return list(params) if agora == modo_ else _padroes(modo_)


@gesto("03-gatilhos.html", "imersao", grava="_gravar_so_o_gatilho")
def imersao_escolhida(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    _nao_no_automatico(ctx)
    uniq, lado = _exigir_controle(o, "imersão"), _lado(o)
    chave = str(_sem_efeito.do_clique(_escolhido(o)))
    if not chave:
        raise ValueError("imersão: o clique não trouxe qual imersão foi escolhida.")
    if chave == DO_ESTILO:
        return _seguir_o_estilo(ctx, p, uniq, lado)
    modo_ = _modo_de_agora(ctx, uniq, lado)
    nome = chave
    if chave == SEM_IMERSAO:
        modo_ = "Off"
        params = _padroes(modo_)
    elif chave.startswith(PREFIXO_DO_ACIONAMENTO):
        modo_ = chave[len(PREFIXO_DO_ACIONAMENTO):]
        specs = _specs()
        if specs is None or specs.get_spec(modo_) is None:
            raise ValueError(f"imersão: {modo_!r} não é um dos modos do produto.")
        nome = _rotulo_do_modo(modo_)
        params = _ajustes_de_agora(ctx, uniq, lado, modo_)
    elif chave.startswith(PREFIXO_DO_SEU_ACIONAMENTO):
        nome = chave[len(PREFIXO_DO_SEU_ACIONAMENTO):]
        modo_, params = _metade_do_meu(nome, lado)
    elif chave.startswith(PREFIXO_DO_MEU):
        nome = chave[len(PREFIXO_DO_MEU):]
        criada = _metade_da_imersao_criada(_meus_efeitos_da("imersao").get(nome))
        if criada is None:
            raise RuntimeError(f"«{nome}» não está mais nos seus efeitos de imersão.")
        modo_, params = str(criada["mode"]), list(criada["params"])
    else:
        imer = _imersoes()
        feita = imer.POR_CHAVE.get(chave) if imer else None
        if feita is None:
            raise ValueError(f"imersão: {chave!r} não é uma imersão do produto.")
        nome = feita.rotulo
        estilo = _estilo_do_perfil(perfil.ativo(ctx.state.get("active_profile")))
        modo_ = imer.modo_que_a_imersao_pede(feita, modo_)
        achados = _params_da_imersao(feita, modo_, estilo)
        if achados is None:
            raise RuntimeError(
                f"«{feita.rotulo}» não vale para o acionamento «{_rotulo_do_modo(modo_)}». "
                f"Escolha outro acionamento ou outra imersão.")
        params = achados
    ok, motivo, recibo = _aplicar(p, lado, modo_, params, uniq, ctx)
    if not ok:
        raise RuntimeError(_na_lingua_da_tela(motivo, modo_)
                           or f"o Hefesto não aplicou a imersão «{nome}»")
    return {"recado": recibo}


SLOTS_DA_CRIACAO: dict[str, tuple[str, ...]] = {
    "inicio": ("start", "position"),
    "fim": ("end",),
    "forca": ("strength", "force", "amplitude", "start_strength", "end_strength"),
    "freq": ("frequency",),
}

FAIXA_DOS_SLOTS: dict[str, tuple[int, int]] = {
    "inicio": (0, 9), "fim": (0, 9), "forca": (0, 8), "freq": (0, 255)}

SENTIR_S = 1.5


def _ajustes_da_criacao(modo_: str, forma: dict[str, Any]) -> dict[str, int]:
    specs = _specs()
    spec = specs.get_spec(modo_) if specs else None
    if spec is None:
        raise ValueError(f"{modo_!r} não é um dos modos do produto.")
    fora: dict[str, int] = {}
    for slot, nomes in SLOTS_DA_CRIACAO.items():
        cru = str(forma.get(slot) or "").strip()
        if not cru:
            continue
        try:
            valor = float(cru)
        except ValueError:
            raise ValueError(f"a barra {slot!r} devolveu {cru!r}, que não é número.") from None
        de, ate = FAIXA_DOS_SLOTS[slot]
        fracao = max(0.0, min(1.0, (valor - de) / (ate - de)))
        for q in spec.params:
            if q.name in nomes or (slot == "forca" and q.name.startswith("pos_")):
                fora[q.name] = round(q.min_value + fracao * (q.max_value - q.min_value))
    return fora


def _da_area_de_criar(o: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    forma = o.get("forma")
    if not isinstance(forma, dict) or not forma:
        raise RuntimeError("não consegui ler a área de criar efeitos. Nada foi feito.")
    partir = str(forma.get("partir") or "").strip()
    if not partir or _sem_efeito.e_sem_efeito(partir):
        raise RuntimeError("Escolha em qual efeito partir.")
    return partir, forma


@gesto("03-gatilhos.html", "criar-efeito", grava="guardar_meus_efeitos")
def criar_efeito_dos_gatilhos(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    partir, forma = _da_area_de_criar(o)
    apelido = str(forma.get("nome") or "").strip()
    if not apelido:
        raise RuntimeError("Dê um nome ao efeito.")
    if len(apelido) > TETO_DO_NOME:
        raise RuntimeError(f"O nome do efeito tem no máximo {TETO_DO_NOME} letras.")
    ajustes = _ajustes_da_criacao(partir, forma)
    criar_efeito("imersao", apelido, partir, ajustes)


def _controle_do_sentir(ctx: Contexto, o: dict[str, Any]) -> str:
    if _uniq(o):
        return _uniq(o)
    lugar = str(o.get("controle") or getattr(ctx, "escolhido", "") or "").strip()
    for m in ctx.mesa:
        if lugar and lugar in (str(m.get("pref") or ""), str(m.get("uniq") or "")):
            return str(m.get("uniq") or "")
    for c in ctx.conectados:
        if c.get("uniq"):
            return str(c["uniq"])
    raise RuntimeError("Nenhum controle ligado para sentir o efeito. Ligue um e tente de novo.")


def _tocar(p: Any, disco: str, modo_: str, params: list[int], uniq: str) -> None:
    if modo_ == "Off":
        ok, motivo, _ = _desfecho(p.trigger_reset_detalhado(disco, uniq=uniq))
    else:
        ok, motivo, _ = _desfecho(
            p.trigger_set_detalhado(disco, modo_, params, uniq=uniq))
    if not ok:
        raise RuntimeError(_na_lingua_da_tela(motivo, modo_)
                           or f"o controle não tocou o efeito «{_rotulo_do_modo(modo_)}»")


def _segurar_o_toque() -> None:
    time.sleep(SENTIR_S)


@gesto("03-gatilhos.html", "sentir")
def sentir(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    if (str(o.get("tipo") or "").lower() in ("input", "select")
            and str(o.get("evento") or "").lower() == "click"):
        return
    partir, forma = _da_area_de_criar(o)
    uniq = _controle_do_sentir(ctx, o)
    params = _padroes(partir)
    ajustes = _ajustes_da_criacao(partir, forma)
    specs = _specs()
    if specs is not None and ajustes:
        params = list(specs.preset_to_positional_params(specs.get_spec(partir), ajustes))
    try:
        for disco in LADOS.values():
            _tocar(p, disco, partir, params, uniq)
        _segurar_o_toque()
    finally:
        agora = perfil.ativo_que_vale(ctx.state.get("active_profile"))
        for disco in LADOS.values():
            volta = _o_que_o_controle_recebe(agora, uniq, disco)
            _tocar(p, disco, str(volta.get("mode") or "Off"),
                   list(volta.get("params") or []), uniq)


def _gravar_so_o_gatilho(novo: Any, p: Any) -> None:
    loader = perfil._com_o_src()
    loader.save_profile(novo, origem="interface-nova")
    p.chamar("launch_env.refresh")


ABA_DO_MODO = "03"


def _monta() -> Any:
    import monta

    return monta


@gesto("03-gatilhos.html", GESTO_DO_MODO, grava="gravar_pelo_gesto")
def modo_dos_gatilhos(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    pedido = str(o.get("modo") or "")
    if not _monta().pedido_da_aba(pedido, ABA_DO_MODO):
        raise ValueError(
            f"{GESTO_DO_MODO}: o clique não disse qual modo. Cada botão do par manda o "
            f"`data-modo`; um pedido sem ele não vem da tela")
    nome = perfil.nome_do_ativo(ctx.state).strip()
    perfil._com_o_src()
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import gravar_pelo_gesto

    if _monta().modo_na_tela(
            modo_dos_gatilhos_do_perfil(perfil.ativo_que_vale(nome)), ABA_DO_MODO) == pedido:
        return None
    gravar_pelo_gesto(
        "modo_dos_gatilhos", nome,
        lambda prof: prof.model_copy(update={
            "triggers": prof.triggers.model_copy(update={"modo": pedido})}),
        origem="interface-nova")
    perfil.reaplicar(nome, ctx, p)
    if pedido not in (MODO_AUTOMATICO, "personalizado"):
        return {"recado": f"Gatilhos no {_monta().rotulo_do_modo(pedido, ABA_DO_MODO)}."}
    return {"recado": ("Gatilhos no modo automático: o jogo decide; o estilo ajusta."
                       if pedido == MODO_AUTOMATICO
                       else "Gatilhos no modo personalizado: valem as suas escolhas.")}


def _modo_de_agora(ctx: Contexto, uniq: str, disco: str) -> str:
    p = perfil.ativo_que_vale(ctx.state.get("active_profile"))
    cfg = _o_que_o_controle_recebe(p, uniq, disco)
    return _na_lista_da_tela(
        str(cfg.get("mode") or "Off"), _params_inteiros(cfg), _specs())[0]


def _com_os_gatilhos(prof: Any, uniq: str, dos_lados: dict[str, Any]) -> Any:
    from hefesto_dualsense4unix.profiles.schema import (
        ControllerOverrides,
        TriggerConfig,
        TriggersConfig,
    )

    chave = uniq.replace(":", "").lower()
    atuais = dict(prof.controllers or {})
    dele = atuais.get(chave) or ControllerOverrides()
    antes = dele.triggers
    ja_escritos = antes.model_fields_set if antes is not None else set()
    lados: dict[str, Any] = {}
    for lado in ("left", "right"):
        if lado in dos_lados:
            lados[lado] = TriggerConfig(**dos_lados[lado])
        elif lado in ja_escritos:
            lados[lado] = getattr(antes, lado)
    novos = TriggersConfig(**lados, **_a_intensidade_que_fica(antes))
    if (antes is not None and antes == novos
            and antes.model_fields_set == novos.model_fields_set):
        return None
    atuais[chave] = dele.model_copy(update={"triggers": novos})
    return prof.model_copy(update={"controllers": atuais})


def _seguir_o_estilo(ctx: Contexto, p: Any, uniq: str, disco: str) -> dict[str, Any]:
    cru = perfil.ativo(ctx.state.get("active_profile"))
    seguem = _os_que_seguem_o_perfil(ctx, uniq, disco)
    receita = (_receita_do_lado(_estilo_do_perfil(cru), disco)
               if cru and not _o_lado_da_peca(cru, uniq, disco) else None)
    cfg = receita or _o_que_o_perfil_da(cru, disco)
    modo_, params = str(cfg.get("mode") or "Off"), _params_inteiros(cfg)
    ok, motivo, corpo = _mandar(p, disco, modo_, params, uniq)
    if not ok:
        raise RuntimeError(_na_lingua_da_tela(motivo, modo_)
                           or f"o Hefesto não aplicou «{ROTULO_DO_ESTILO}»")
    nao_guardou = ""
    if _chegou_ao_aparelho(corpo):
        nome = perfil.nome_do_ativo(ctx.state)
        _RASCUNHO.pop(_chave_do_rascunho(uniq, disco), None)
        if receita is None:
            nao_guardou = _tirar_do_perfil(ctx, p, uniq, disco)
        else:
            nao_guardou = _guardar_no_perfil(ctx, p, uniq, disco, receita)
            _levar_aos_que_seguem(p, nome, seguem, disco, receita)
            for outro in seguem:
                _RASCUNHO.pop(_chave_do_rascunho(outro, disco), None)
    _conferir_o_desfecho(disco, modo_, ok, motivo, corpo, ctx, uniq)
    if not nao_guardou:
        return {"recado": ""}
    return {"recado": _E_TAMBEM.join((_recibo(disco, modo_, corpo, ctx, uniq), nao_guardou))}


def _tirar_do_perfil(ctx: Contexto, p: Any, uniq: str, disco: str) -> str:
    nome = perfil.nome_do_ativo(ctx.state).strip()
    if not nome:
        return ""
    try:
        prof = perfil._com_o_src().load_profile(nome)
    except Exception:
        return (f"o gatilho voltou ao estilo, mas o perfil {nome} não abriu. "
                f"Ele vale até você trocar de perfil.")
    try:
        novo = _sem_o_lado(prof, uniq, disco)
        if novo is not None:
            _gravar_so_o_gatilho(novo, p)
    except Exception as erro:
        raise RuntimeError(
            f"o gatilho voltou ao estilo, mas o perfil {nome} não guardou. "
            f"Ele vale até você trocar de perfil.") from erro
    return ""


def _sem_o_lado(prof: Any, uniq: str, disco: str) -> Any:
    from hefesto_dualsense4unix.profiles.schema import ControllerOverrides, TriggersConfig

    alvo = _chave_no_perfil(uniq)
    atuais = dict(prof.controllers or {})
    for chave, dele in atuais.items():
        antes = getattr(dele, "triggers", None)
        if _chave_no_perfil(chave) != alvo or antes is None:
            continue
        if disco not in antes.model_fields_set:
            return None
        resto = {k: getattr(antes, k) for k in antes.model_fields_set if k != disco}
        campos = {k: getattr(dele, k) for k in dele.model_fields_set if k != "triggers"}
        if resto:
            campos["triggers"] = TriggersConfig(**resto)
        if campos:
            atuais[chave] = ControllerOverrides(**campos)
        else:
            del atuais[chave]
        return prof.model_copy(update={"controllers": atuais or None})
    return None


GESTO_DA_INTENSIDADE = "intensidade-do-gatilho"
CAMPO_DA_INTENSIDADE = "intensidade-do-gatilho"
TETO_DA_INTENSIDADE = 200
CARTAO_DA_INTENSIDADE = "gatilho"


def _intensidade_no_perfil(p: dict[str, Any] | None, uniq: str) -> int:
    alvo = _chave_no_perfil(uniq)
    controles = (p or {}).get("controllers")
    for chave, dele in (controles.items() if isinstance(controles, dict) else ()):
        if not alvo or _chave_no_perfil(str(chave)) != alvo or not isinstance(dele, dict):
            continue
        seus = dele.get("triggers")
        escala = seus.get("intensidade") if isinstance(seus, dict) else None
        if isinstance(escala, (int, float)):
            return round(float(escala) * 100)
    return 100


def _intensidade_da_coluna(p: dict[str, Any] | None, uniq: str) -> dict[str, Any]:
    pct = _intensidade_no_perfil(p, uniq)
    return {CAMPO_DA_INTENSIDADE: pct, f"{CAMPO_DA_INTENSIDADE}-pct": pct}


def _a_intensidade_que_fica(antes: Any) -> dict[str, Any]:
    escala = getattr(antes, "intensidade", None)
    return {} if escala is None else {"intensidade": escala}


def _com_a_intensidade(prof: Any, uniq: str, pontos: int, *, cem_por_cima: bool = False) -> Any:
    from hefesto_dualsense4unix.profiles.schema import ControllerOverrides, TriggersConfig

    chave = uniq.replace(":", "").lower()
    atuais = dict(prof.controllers or {})
    dele = atuais.get(chave) or ControllerOverrides()
    antes = dele.triggers
    escala = None if pontos == 100 and not cem_por_cima else pontos / 100
    if (antes.intensidade if antes is not None else None) == escala:
        return None
    if antes is None:
        novos = TriggersConfig.model_validate({"intensidade": escala})
    else:
        novos = antes.model_copy(update={"intensidade": escala})
    atuais[chave] = dele.model_copy(update={"triggers": novos})
    return prof.model_copy(update={"controllers": atuais})


def _cem_por_cima(nome: str, uniq: str) -> bool:
    from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc

    loader = perfil._com_o_src()
    cru = loader.load_profile(nome) if nome else None
    if opc.onde_grava(CARTAO_DA_INTENSIDADE, cru) != opc.JOGO:
        return False
    dele = opc.o_computador().controles.get(opc.chave(uniq) or "")
    escala = dele.triggers.intensidade if dele is not None and dele.triggers is not None else None
    return escala is not None and escala != 1.0


@gesto("03-gatilhos.html", GESTO_DA_INTENSIDADE, grava="gravar_pelo_gesto")
def intensidade_do_gatilho(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    uniq = _exigir_controle(o, "intensidade do gatilho")
    bruto = str(o.get("valor") or "").strip()
    if not bruto:
        raise RuntimeError("Arraste o cursor da barra, em vez de clicar no número ao lado.")
    try:
        pontos = round(float(bruto))
    except ValueError as erro:
        raise RuntimeError(
            f"a barra mandou {bruto!r}, que não é um número de porcentagem") from erro
    if not 0 <= pontos <= TETO_DA_INTENSIDADE:
        raise RuntimeError(
            f"a intensidade vai de 0 a {TETO_DA_INTENSIDADE}%, e a barra mandou {pontos}%.")
    nome = perfil.nome_do_ativo(ctx.state).strip()
    perfil._com_o_src()
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import gravar_pelo_gesto

    if not _chave_no_perfil(uniq):
        raise RuntimeError(
            "este controle não tem um endereço fixo, e sem ele a intensidade cairia em outro "
            "aparelho amanhã.")
    por_cima = _cem_por_cima(nome, uniq)
    _onde, novo = gravar_pelo_gesto(
        CARTAO_DA_INTENSIDADE, nome,
        lambda vista: _com_a_intensidade(vista, uniq, pontos, cem_por_cima=por_cima),
        uniq=_chave_no_perfil(uniq), origem="interface-nova")
    if novo is not None:
        perfil.reaplicar(nome, ctx, p)


PONTE = {"trigger_set_detalhado", "trigger_reset_detalhado"}
METODOS: set[str] = set()


PISO_DA_ABA = 5
_UNIQ = "aa:bb:cc:00:00:01"
_GUARDOU: tuple[str, list[str], dict[str, Any]] = (
    "chamar", ["launch_env.refresh"], {})

_IMERSAO_DE_PROVA = _imersoes().imersoes_do_acionamento("Machine")[0]


PROVAS = [
    {"pagina": PAGINA,
     "gesto": "imersao", "clique": {"lado": "e", "valor": _IMERSAO_DE_PROVA.chave},
     "chama": [("trigger_set_detalhado",
                ["left", "Machine", _params_da_imersao(_IMERSAO_DE_PROVA, "Machine", "")],
                {"uniq": _UNIQ}), _GUARDOU]},
    {"pagina": PAGINA,
     "gesto": "imersao", "clique": {"lado": "d", "valor": SEM_IMERSAO},
     "chama": [("trigger_reset_detalhado", ["right"], {"uniq": _UNIQ})]},
]

SEM_ECO = ("imersao",)
