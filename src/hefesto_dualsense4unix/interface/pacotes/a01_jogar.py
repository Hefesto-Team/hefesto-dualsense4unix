#!/usr/bin/env python3
from __future__ import annotations

import dataclasses
import html
import sys
import threading
import time
from typing import Any, NamedTuple

from hefesto_dualsense4unix.app.actions.jogar.painel import (
    ORDEM_DA_GRAVIDADE,
    SELO_DO_ERRO,
    SELO_DO_GAMEPAD,
)
from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.daemon.subsystems.coop import PEDIDO_DE_RECONECTAR
from hefesto_dualsense4unix.integrations import steam_input_do_modo

from . import (
    MESA_EM_ESPERA,
    TRAVESSAO,
    Contexto,
    confirmacao,
    fios,
    registrar,
)

CADEADO_CEGO = "cadeado-cego"

CAMPO_DOS_PRIMEIROS_PASSOS = "primeiros-passos"
CAMPO_DO_TEXTO_DOS_PRIMEIROS_PASSOS = "primeiros-passos-texto"
PRIMEIROS_PASSOS_PRONTOS = "PRONTO"
CAMPO_DO_MODO_QUE_CHEGA = "modo-chegando"
MODO_CHEGANDO = "CHEGANDO"
PRIMEIROS_PASSOS_FALTANDO = "FALTA"

DA_PAGINA: tuple[str, ...] = (
    "abas-externos",
    "cadeado",
    "externos",
    CADEADO_CEGO,
    "hef-posicao",
    "modo-aceso",
    CAMPO_DO_MODO_QUE_CHEGA,
    CAMPO_DOS_PRIMEIROS_PASSOS,
    CAMPO_DO_TEXTO_DOS_PRIMEIROS_PASSOS,
    "steam-input-aceso",
)


POSICAO_COM_O_SERVICO_PARADO = "desligado"


def lugares_da_mesa() -> int:
    return len(_monta().MESA)


ESPERA_DICA = "O número acende quando o jogo receber o controle"

CADEADO_ROTULO = "Modo Freestyle"
CADEADO_DICA = "O perfil ativo vale em qualquer jogo"

CADEADO_RECUSA = "O Hefesto está desligado: a trava não foi aplicada."


CADEADO_LIGADO = "LIGADO"
CADEADO_DESLIGADO = "DESLIGADO"


def _cadeado(state: dict[str, Any]) -> str:
    lido = state.get("freestyle_ligado")
    if lido is True:
        return CADEADO_LIGADO
    if lido is False:
        return CADEADO_DESLIGADO
    return TRAVESSAO


MARCA_DO_PRIMARIO = "primário"

PRIMARIO_DICA = "Este controle navega o computador"


def mascaras_montaveis() -> frozenset[str]:
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import mascaras_validas
    from hefesto_dualsense4unix.interface.mesa_viva import NOME_DA_MASCARA

    return frozenset(
        NOME_DA_MASCARA[f] for f in mascaras_validas() if f in NOME_DA_MASCARA)


@registrar("01-jogar.html")
def pacote(ctx: Contexto) -> dict[str, Any]:
    _relatar_a_pendencia(_faixa_do_pendente(ctx.state)[0])
    tela = _a_fileira_com_a_mesa(_estado_da_tela(ctx.state), ctx.mesa)

    fora: dict[str, Any] = {
        "cadeado": _cadeado(ctx.state),
        CADEADO_CEGO: _cadeado_cego(ctx.state),
        "cartoes": {},
        "externos": _html_dos_externos(ctx),
        "abas-externos": _abas_dos_externos(ctx),
        **tela,
        CAMPO_DO_MODO_QUE_CHEGA: _o_modo_chega(ctx.state),
        **_os_primeiros_passos(),
        "blocos": _o_rotulo_do_chip(ctx.state),
    }
    fora["cobertura"] = {"pintados": len(DA_PAGINA), "sem_dono": 0}
    from . import a02_controles

    if a02_controles.a_secao_esta_na_pagina(PAGINA):
        _com_a_secao_dos_controles(fora, a02_controles.pacote(ctx))
    return fora


def _a_frase_dos_primeiros_passos() -> str:
    from . import primeiros_passos

    try:
        return primeiros_passos.falta_na_jogar()
    except Exception as erro:
        print(f"[jogar] os primeiros passos não se leram: {erro}", file=sys.stderr)
        return ""


def _os_primeiros_passos() -> dict[str, str]:
    frase = _a_frase_dos_primeiros_passos()
    if not frase:
        return {CAMPO_DOS_PRIMEIROS_PASSOS: PRIMEIROS_PASSOS_PRONTOS,
                CAMPO_DO_TEXTO_DOS_PRIMEIROS_PASSOS: TRAVESSAO}
    return {CAMPO_DOS_PRIMEIROS_PASSOS: PRIMEIROS_PASSOS_FALTANDO,
            CAMPO_DO_TEXTO_DOS_PRIMEIROS_PASSOS: frase}


def _com_a_secao_dos_controles(fora: dict[str, Any], secao: dict[str, Any]) -> None:
    from . import LUGAR_VAZIO

    cartoes = fora["cartoes"]
    for uniq, campos in (secao.get("cards") or {}).items():
        cartoes[uniq] = {**cartoes.get(uniq, {}), **campos}
    for chave, valor in (secao.get("mesa") or {}).items():
        fora.setdefault(chave, valor)
    fora[LUGAR_VAZIO] = {**(secao.get(LUGAR_VAZIO) or {}), **(fora.get(LUGAR_VAZIO) or {})}
    fora["cobertura"]["pintados"] += int((secao.get("cobertura") or {}).get("pintados") or 0)


def _cor_do_plastico(slug: str) -> str:
    if not slug:
        return ""
    try:
        import monta

        return str(monta.cor_de_css(slug))
    except BaseException:
        return ""


def _monta() -> Any:
    import monta

    return monta


FONTES_DO_PAINEL_COM_OUTRA_CASA: dict[str, str] = {
    "home_actions.texto_da_pausa":
        "a linha «Serviço» do Status da 09 diz PAUSADO",
    "home_actions.texto_do_cadeado_cego":
        "a linha «Troca de perfil ao abrir o jogo» do Status da 09 diz SEM VER",
    "home_actions.autoswitch_lock_text":
        "a pílula «Modo Freestyle» da Jogar acende",
}


def _do_painel(ctx: Contexto) -> list[dict[str, str]]:
    painel = _painel()
    return [a for a in painel.avisos_do_estado(ctx.state)
            if a.get("fonte") not in FONTES_DO_PAINEL_COM_OUTRA_CASA]


def _avisos_sem_outra_casa(ctx: Contexto) -> list[dict[str, str]]:
    fora: list[dict[str, str]] = _do_painel(ctx)

    try:
        divergencia = _aviso_da_divergencia_de_mascara(ctx.state)
        if divergencia:
            fora.append(divergencia)
    except Exception as erro:
        fora.append({"selo": SELO_DO_ERRO,
                     "texto": f"a divergência de modo não respondeu "
                              f"({type(erro).__name__}).",
                     "fonte": "home_actions.mascara_divergente_do_daemon"})

    return fora


def _sem_markup(frase: str) -> str:
    from hefesto_dualsense4unix.interface.sistema import sem_markup

    return sem_markup(frase)


def _aviso_da_divergencia_de_mascara(state: dict[str, Any]) -> dict[str, str] | None:
    if not state:
        return None
    from hefesto_dualsense4unix.app.actions import home_actions

    alarme = home_actions.mascara_divergente_do_daemon(state)
    if alarme is None:
        return None
    frase = home_actions.texto_da_divergencia(
        alarme.get("mascara_perfil"),
        alarme.get("mascara_viva"),
        jogo_aberto=home_actions.jogo_com_autoridade(state),
        fonte=home_actions.FONTE_PERFIL,
        perfil=alarme.get("profile"),
    )
    if not frase:
        return None
    return {"selo": SELO_DO_GAMEPAD, "texto": _sem_markup(frase),
            "fonte": "home_actions.mascara_divergente_do_daemon"}


def _em_ordem(avisos: list[dict[str, str]]) -> list[dict[str, str]]:
    posto = {selo: i for i, selo in enumerate(ORDEM_DA_GRAVIDADE)}
    fim = len(ORDEM_DA_GRAVIDADE)
    return sorted(avisos, key=lambda a: posto.get(str(a.get("selo") or ""), fim))


def coluna_de_atencao(ctx: Contexto) -> list[dict[str, str]]:
    return _em_ordem(_avisos_sem_outra_casa(ctx))


def _html_dos_externos(ctx: Contexto) -> str:
    if not ctx.externos:
        return str(_monta().NADA_A_DIZER)
    from hefesto_dualsense4unix.app.actions.external_controllers import (
        nintendo_bt_warning,
    )
    from hefesto_dualsense4unix.app.actions.home_actions import (
        _format_external_subtitle,
        _format_external_title,
        externos_na_mesa,
    )

    from . import a02_controles, a08_conexoes

    def _e(x: object) -> str:
        return html.escape(str(x), quote=True)

    fora = []
    for entrada in externos_na_mesa(None, ctx.externos):
        aviso = nintendo_bt_warning(entrada)
        linha_do_aviso = (f'<div class="ext-aviso">{_e(aviso)}</div>'
                          if aviso else "")
        da_borda, botoes = a08_conexoes.marcas_do_externo(entrada, "div")
        mira, aviso_da_mira = a02_controles.mira_do_externo(entrada)
        fora.append(
            f'<div class="ext-cartao"{da_borda}>'
            f'<input class="radio-mesa" type="radio" name="mesa" id="c-{_id_do_externo(entrada)}">'
            f'<div class="ext-nome">{_e(_format_external_title(entrada))}</div>'
            f'<div class="ext-via">{_e(_format_external_subtitle(entrada))}</div>'
            f'{botoes}{mira}{linha_do_aviso}{aviso_da_mira}</div>')
    return "".join(fora) or str(_monta().NADA_A_DIZER)


def _id_do_externo(entrada: dict[str, Any]) -> str:
    from hefesto_dualsense4unix.app.actions.external_controllers import slot_label, slot_of

    return f"x{slot_label(slot_of(entrada, 0, 0))}"


def _abas_dos_externos(ctx: Contexto) -> str:
    if not ctx.externos:
        return str(_monta().NADA_A_DIZER)
    from hefesto_dualsense4unix.app.actions.external_controllers import (
        brand_of,
        slot_label,
        slot_of,
    )
    from hefesto_dualsense4unix.app.actions.home_actions import (
        externos_na_mesa,
        palavra_do_transporte,
    )
    from hefesto_dualsense4unix.integrations.cor_do_plastico import tom_para_a_borda

    from . import a02_controles, a08_conexoes

    def _e(x: object) -> str:
        return html.escape(str(x), quote=True)

    fora = []
    for entrada in externos_na_mesa(None, ctx.externos):
        numero = slot_label(slot_of(entrada, 0, 0))
        marca = brand_of(entrada)
        via = palavra_do_transporte(entrada.get("bus"))
        tom = tom_para_a_borda(a08_conexoes.a_declaracao_do_externo(entrada)["cor"])
        borda = tom or a02_controles.BORDA_SEM_COR
        tinta = a02_controles.tinta_sobre(tom) if tom else "var(--fg)"
        fora.append(
            f'<label class="aba-ctl aba-ext" for="c-{_id_do_externo(entrada)}" role="tab" '
            f'data-dica="{_e(f"{marca} · {via}")}" '
            f'style="order:{_e(numero)};--plastico:{borda};--tinta:{tinta}">'
            f'<span class="n-jog">{_e(numero)}</span>'
            f'<span class="aba-nome">{_e(marca)}</span>'
            f'<span class="via-g" data-via="{a02_controles.VIAS_DA_ABA.get(via, "")}"></span>'
            f'</label>')
    return "".join(fora) or str(_monta().NADA_A_DIZER)


def _cadeado_cego(state: dict[str, Any]) -> str:
    from hefesto_dualsense4unix.app.actions.home_actions import (
        texto_do_cadeado_cego,
    )

    return texto_do_cadeado_cego(state) or str(_monta().NADA_A_DIZER)


TTL_DO_STEAM_INPUT_S = 20.0

CHIP_DO_STEAM_INPUT = modos.POR_SERVICO[modos.NO_SERVICO_STEAM_INPUT].chave

CHIP_DO_NATIVO = modos.POR_SERVICO[modos.NO_SERVICO_NATIVO].chave
ROTULO_DO_NATIVO = modos.POR_CHAVE[CHIP_DO_NATIVO].rotulo

CHIPS_DO_DESLIGADO: tuple[str, ...] = tuple(m.chave for m in modos.da_fileira(modos.DESLIGADO))

CHIP_DA_NAVEGACAO = modos.POR_SERVICO[modos.NO_SERVICO_NAVEGACAO].chave


class LinhaDaFileira(NamedTuple):
    modo: str
    caminho: str | None
    steam_input: bool


def o_que_o_chip_faz(chave: str) -> LinhaDaFileira:
    from hefesto_dualsense4unix.app.actions.mode_transition import MODE_NATIVE
    from hefesto_dualsense4unix.integrations.virtual_pad import caminho_resolvido

    if chave == CHIP_DO_NATIVO:
        return LinhaDaFileira(MODE_NATIVE, None, False)
    chip = next((c for c in _painel().CHIPS_DA_ESCADA if c.chave == chave), None)
    if chip is None or (chip.ponte is None and not chip.modo):
        raise ValueError(f"modo: {chave!r} não é chip da fileira desta aba")
    if chip.ponte is None:
        return LinhaDaFileira(str(chip.modo), None, False)
    ponte = chip.ponte
    if chave == CHIP_DO_STEAM_INPUT:
        return LinhaDaFileira(MODE_NATIVE, None, bool(ponte.steam_input))
    if chip.modo:
        return LinhaDaFileira(str(chip.modo), None, bool(ponte.steam_input))
    return LinhaDaFileira(str(ponte.kind),
                          caminho_resolvido(chip.caminho, ponte.mascara),
                          bool(ponte.steam_input))


@dataclasses.dataclass(frozen=True)
class _DoSteamInput:
    lista: frozenset[str] = frozenset()
    ligados: frozenset[str] = frozenset()
    pendentes: frozenset[str] = frozenset()
    frase: str = ""
    o_guarda_liga: bool = False


class _VigiaDoSteamInput:
    def __init__(self) -> None:
        self._dado: _DoSteamInput | None = None
        self._quando = 0.0
        self._em_curso = False
        self._trava = threading.Lock()
        self._geracao = 0

    def agora(self) -> _DoSteamInput | None:
        if self._precisa():
            self._disparar()
        return self._dado

    def _precisa(self) -> bool:
        return not self._em_curso and (
            self._dado is None
            or (time.monotonic() - self._quando) > TTL_DO_STEAM_INPUT_S
        )

    def _disparar(self) -> None:
        with self._trava:
            if self._em_curso:
                return
            self._em_curso = True
        fios.soltar(
            "hefesto-steam-input", self._corpo
        )

    def _corpo(self) -> None:
        try:
            self.ler()
        except Exception:
            pass
        finally:
            self._em_curso = False

    def esquecer(self) -> None:
        self._quando = 0.0

    def renovar(self) -> None:
        with self._trava:
            self._geracao += 1
        try:
            self.ler()
        except Exception:
            self.esquecer()

    def ler(self) -> _DoSteamInput:
        geracao = self._geracao
        ponte = _ponte_do_steam_input()
        lista = ponte.ler_allowlist()
        if not lista:
            dado = _DoSteamInput(frase=ponte.Estado().frase())
        else:
            estado = ponte.estado_da_ponte(allowlist=lista)
            dado = _DoSteamInput(
                lista=frozenset(estado.lista),
                ligados=frozenset(estado.ligados),
                pendentes=frozenset(p.appid for p in estado.pendentes),
                frase=estado.frase(),
                o_guarda_liga=o_guarda_liga_o_steam_input(),
            )
        with self._trava:
            if geracao == self._geracao:
                self._dado = dado
                self._quando = time.monotonic()
        return dado


VIGIA_DO_STEAM_INPUT = _VigiaDoSteamInput()


def _ponte_do_steam_input() -> Any:
    from hefesto_dualsense4unix.integrations import steam_input_ponte

    return steam_input_ponte


def _qual_jogo(state: dict[str, Any] | None) -> tuple[int | None, str]:
    from .a07_lancadores import a_escada_do_jogo

    return a_escada_do_jogo(state)


def _steam_input_da_tela(state: dict[str, Any]) -> str:
    return (CHIP_DO_STEAM_INPUT
            if _o_jogo_na_lista(state, VIGIA_DO_STEAM_INPUT.agora())
            else "")


def _o_jogo_na_lista(state: dict[str, Any] | None,
                     dado: _DoSteamInput | None) -> str:
    if dado is None or not dado.lista:
        return ""
    appid, _quando = _qual_jogo(state)
    if appid is None:
        return ""
    return str(appid) if str(appid) in dado.lista else ""


def _a_ponte_que_falta(state: dict[str, Any] | None) -> str:
    dado = VIGIA_DO_STEAM_INPUT.agora()
    if dado is None or not dado.pendentes:
        return ""
    appid, _quando = _qual_jogo(state)
    if appid is None or str(appid) not in dado.pendentes:
        return ""
    return dado.frase


def _unidade_do_guarda() -> str:
    from hefesto_dualsense4unix.app.actions.daemon_actions import (
        GUARDA_STEAM_INPUT_TIMER,
    )

    return GUARDA_STEAM_INPUT_TIMER.rsplit(".", 1)[0]


def o_guarda_liga_o_steam_input() -> bool:
    import os

    from hefesto_dualsense4unix.daemon.service_install import user_unit_dir

    try:
        base = _unidade_do_guarda()
        pasta = user_unit_dir()
        texto = (pasta / f"{base}.service").read_text(encoding="utf-8")
        habilitado = any(os.path.lexists(pasta / quer / f"{base}.{tipo}")
                         for quer, tipo in (("default.target.wants", "path"),
                                            ("timers.target.wants", "timer")))
    except Exception:
        return False
    liga = any(linha.startswith("ExecStart=") and "disable_steam_input.sh" in linha
               and "--apply-quiet" in linha for linha in texto.splitlines())
    return liga and habilitado


def _a_fileira_com_a_mesa(tela: dict[str, str], mesa: list[dict[str, Any]]) -> dict[str, str]:
    if mesa:
        return tela
    return {**tela, "modo-aceso": "", "steam-input-aceso": ""}


ARRANJO_DO_CHIP: dict[str, str] = {
    CHIP_DA_NAVEGACAO: "navegacao",
}


def _estado_da_tela(state: dict[str, Any]) -> dict[str, str]:
    if not state:
        return {"hef-posicao": POSICAO_COM_O_SERVICO_PARADO, "modo-aceso": "",
                "steam-input-aceso": ""}

    painel = _painel()
    ligado = painel.hefesto_ligado(state)
    aceso = _chip_do_caminho(state)

    steam = ""
    if ligado is False and aceso not in painel.NO_DESLIGADO:
        steam = _steam_input_da_tela(state)
        aceso = "" if steam else CHIP_DO_NATIVO
    return {
        "hef-posicao": "" if ligado is None else ("ligado" if ligado else "desligado"),
        "modo-aceso": aceso,
        "steam-input-aceso": steam,
    }


def _o_modo_chega(state: dict[str, Any]) -> str:
    from hefesto_dualsense4unix.app.actions.rumble_actions import o_pad_nasce

    return MODO_CHEGANDO if o_pad_nasce(state) else ""


def _chip_do_caminho(state: dict[str, Any]) -> str:
    from hefesto_dualsense4unix.app.actions.mode_transition import MODE_GAMEPAD

    painel = _painel()
    modo = painel.modo_vivo(state)
    unico = painel.modo_unico_vivo(state)
    for chip in painel.CHIPS_DA_ESCADA:
        linha = o_que_o_chip_faz(str(chip.chave))
        if linha.steam_input or linha.modo != modo:
            continue
        if linha.modo != MODE_GAMEPAD or str(chip.chave) == unico:
            return str(chip.chave)
    return ""


def _mascara_da_sessao(state: dict[str, Any] | None) -> str | None:
    if not state:
        return None
    from hefesto_dualsense4unix.app.actions.home_actions import mascara_do_aparelho

    return mascara_do_aparelho(state)


def _mascara_do_cartao(casa: dict[str, Any], da_sessao: str) -> str:
    from hefesto_dualsense4unix.interface.mesa_viva import NOME_DA_MASCARA

    rotulo = str(casa.get("mascara") or "")
    if rotulo in set(NOME_DA_MASCARA.values()):
        return rotulo
    return da_sessao if not rotulo or rotulo not in _MASCARAS_DESENHADAS() else ""


def _MASCARAS_DESENHADAS() -> set[str]:  # noqa: N802
    import monta

    return set(monta.MASCARAS)


_ESCOLHA: dict[str, str] = {}
_ROTULO: dict[str, str] = {}


def _lembrar(campo: str, valor: str, rotulo: str) -> None:
    if not valor:
        return
    _ESCOLHA[campo] = valor
    _ROTULO[campo] = rotulo or _rotulo_de(campo, valor)


def _rotulo_de(campo: str, valor: str) -> str:
    for chip in _painel().CHIPS_DA_ESCADA:
        if (campo, valor) in (("caminho", chip.caminho), ("mascara", chip.chave)):
            return str(chip.rotulo)
    return valor


def _pendencia(state: dict[str, Any]) -> dict[str, str]:
    if not state:
        return dict(_ESCOLHA)
    from types import SimpleNamespace

    from hefesto_dualsense4unix.app.actions.home_actions import (
        mascara_do_aparelho,
        reconciliar_pendente,
    )
    from hefesto_dualsense4unix.app.actions.mode_transition import mode_of_state
    from hefesto_dualsense4unix.integrations.virtual_pad import par_do_modo

    unico = _painel().modo_unico_vivo(state)
    lembrete = SimpleNamespace(
        _escolha_pendente=dict(_ESCOLHA) or None,
        _modo_vigente_do_daemon=mode_of_state(state),
        _caminho_vigente_do_daemon=par_do_modo(unico)[0] if unico else None,
        _mascara_vigente_do_daemon=mascara_do_aparelho(state),
    )
    sobra: dict[str, str] = dict(reconciliar_pendente(lembrete) or {})
    _ESCOLHA.clear()
    _ESCOLHA.update(sobra)
    for campo in [c for c in _ROTULO if c not in sobra]:
        del _ROTULO[campo]
    return sobra


def _faixa_do_pendente(state: dict[str, Any]) -> tuple[str, str]:
    from hefesto_dualsense4unix.app.actions.relancar import (
        MARCADOR_PENDENTE,
        texto_do_pendente,
    )

    sobra = _pendencia(state)
    da_ponte = _a_ponte_que_falta(state)
    marca = f"{MARCADOR_PENDENTE} "
    if not sobra:
        return (marca + da_ponte, _rotulo_do_chip(CHIP_DO_STEAM_INPUT)) if da_ponte else ("", "")
    rotulos = [_ROTULO.get(c, sobra[c])
               for c in ("modo", "caminho", "mascara") if c in sobra]
    eixo_do_modo = next((c for c in ("modo", "caminho") if c in sobra), None)
    frase = texto_do_pendente(
        modo=(_ROTULO.get(eixo_do_modo, sobra[eixo_do_modo])
              if eixo_do_modo else None),
        mascara=(_ROTULO.get("mascara", sobra.get("mascara"))
                 if "mascara" in sobra else None),
    )
    if frase.startswith(marca):
        resto = frase[len(marca):]
        frase = marca + resto[:1].upper() + resto[1:]
    if da_ponte:
        frase = f"{frase} {da_ponte}"
        rotulos.append(_rotulo_do_chip(CHIP_DO_STEAM_INPUT))
    return frase, ", ".join(rotulos)


def _rotulo_do_chip(chave: str) -> str:
    if chave == CHIP_DO_NATIVO:
        return ROTULO_DO_NATIVO
    return next((str(c.rotulo) for c in _painel().CHIPS_DA_ESCADA
                 if c.chave == chave), chave)


_PENDENCIA_RELATADA = ""


def _relatar_a_pendencia(frase: str) -> None:
    global _PENDENCIA_RELATADA
    if frase == _PENDENCIA_RELATADA:
        return
    _PENDENCIA_RELATADA = frase
    if frase:
        print(f"[relato] {PAGINA} · pendente: {frase}", file=sys.stderr)


from . import gesto  # noqa: E402

BOTOES_SEM_DONO: dict[str, str] = {}


def _painel() -> Any:
    from hefesto_dualsense4unix.app.actions.jogar import painel

    return painel


def _plano(
    chave: str, mascara: str | None = None, caminho: str | None = None
) -> list[tuple[str, dict[str, Any]]]:
    painel = _painel()
    plano: list[tuple[str, dict[str, Any]]] | None = painel.plano_do_modo(
        chave, mascara, **({"caminho": caminho} if caminho else {}))
    if plano is None:
        raise RuntimeError(painel.porque_nao_aplica(chave))
    return plano


def _aplicar(p: Any, plano: list[tuple[str, dict[str, Any]]]) -> bool:
    confirmou = True
    for metodo, params in plano:
        if not p.chamar(metodo, **params):
            confirmou = False
    return confirmou


MODO_SEM_CONFIRMACAO = (
    "O Hefesto demorou a responder, e a troca pode não ter acontecido. Se o "
    "botão não acender, clique de novo."
)


def _dizer_se_nao_confirmou(confirmou: bool) -> None:
    if not confirmou:
        raise RuntimeError(MODO_SEM_CONFIRMACAO)


@gesto("01-jogar.html", "hefesto",
       grava="o modo no perfil ativo, pelo native.mode.set e pelo "
             "gamepad.emulation.set à mão (o daemon grava)")
def hefesto(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    if str(o.get("modo") or "") in _painel().MODOS_LIGADOS:
        from . import a09_sistema

        a09_sistema.ativar_o_servico()
    return _hefesto_o_modo(ctx, o, p)


def _hefesto_o_modo(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    chave = str(o.get("modo") or "")
    if not chave:
        raise ValueError(
            "hefesto: o clique não disse qual posição do interruptor — o "
            "`data-modo` do rótulo não chegou")
    painel = _painel()
    plano = (painel.plano_do_interruptor(chave in painel.MODOS_LIGADOS, ctx.state)
             if chave in painel.ESCRITOR_DOS_MODOS else None)
    confirmou = _aplicar(p, plano or _plano(chave))
    _lembrar("modo", chave, str(o.get("texto") or ""))
    _dizer_se_nao_confirmou(confirmou)


def _plano_do_chip(chave: str) -> list[tuple[str, dict[str, Any]]]:
    from hefesto_dualsense4unix.app.actions.mode_transition import (
        MODE_DESKTOP,
        MODE_GAMEPAD,
        plan_mode_transition,
    )
    from hefesto_dualsense4unix.integrations.virtual_pad import normalizar_modo

    linha = o_que_o_chip_faz(chave)
    if linha.modo == MODE_DESKTOP and chave in ARRANJO_DO_CHIP:
        return plan_mode_transition(MODE_DESKTOP, arranjo=ARRANJO_DO_CHIP[chave])
    if linha.modo != MODE_GAMEPAD:
        return _plano(linha.modo)
    if linha.caminho:
        return _plano(MODE_GAMEPAD, caminho=linha.caminho)
    sem_caminho = normalizar_modo(chave)
    if sem_caminho is None:
        raise RuntimeError(BOTOES_SEM_DONO.get(f"modo-{chave}", "sem dono no produto"))
    return _plano(MODE_GAMEPAD, mascara=sem_caminho)


def _lembrar_do_chip(chave: str, o: dict[str, Any]) -> None:
    from hefesto_dualsense4unix.app.actions.mode_transition import MODE_GAMEPAD

    try:
        linha = o_que_o_chip_faz(chave)
    except ValueError:
        return
    rotulo = str(o.get("texto") or "") or _rotulo_do_chip(chave)
    if linha.modo != MODE_GAMEPAD:
        _lembrar("modo", linha.modo, rotulo)
        return
    campo, outro = ("caminho", "mascara") if linha.caminho else ("mascara", "caminho")
    _ESCOLHA.pop(outro, None)
    _ROTULO.pop(outro, None)
    _lembrar(campo, linha.caminho or chave, rotulo)


def _o_clique_da_fileira(ctx: Contexto, o: dict[str, Any], p: Any,
                         chave: str) -> dict[str, Any] | None:
    from hefesto_dualsense4unix.app.actions.daemon_actions import (
        format_game_broken_result,
    )

    from .a07_lancadores import METODO_DA_RECARGA

    linha = o_que_o_chip_faz(chave)
    _desarmar_o_chip()
    appid, _quando = _qual_jogo(ctx.state)
    if linha.steam_input and appid is None:
        raise RuntimeError(str(format_game_broken_result(status="sem_jogo")))

    confirmou = _aplicar(p, _plano_do_chip(chave))
    _lembrar_do_chip(chave, o)

    recado = ""
    if appid is not None:
        alvo = str(appid)
        status = steam_input_do_modo.a_vontade(alvo, linha.steam_input)
        if status in ("appid_invalido", "erro"):
            raise RuntimeError(str(format_game_broken_result(status=status, appid=alvo)))
        if status != "nao_estava":
            p.chamar(METODO_DA_RECARGA)
            try:
                recado = _reconciliar_o_vdf(alvo, linha.steam_input)
            finally:
                VIGIA_DO_STEAM_INPUT.renovar()

    _dizer_se_nao_confirmou(confirmou)
    return {"recado": recado} if recado else None


@gesto("01-jogar.html", "modo-dualsense",
       grava="o caminho no perfil ativo, pelo gamepad.emulation.set à mão "
             "(o daemon grava)")
def modo_dualsense(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    return _o_clique_da_fileira(ctx, o, p, "dualsense")


@gesto("01-jogar.html", "modo-xbox",
       grava="o caminho no perfil ativo, pelo gamepad.emulation.set à mão "
             "(o daemon grava)")
def modo_xbox(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    return _o_clique_da_fileira(ctx, o, p, "xbox")


@gesto("01-jogar.html", "modo-nintendo",
       grava="o modo no perfil ativo, pelo gamepad.emulation.set à mão (o daemon grava)")
def modo_nintendo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    return _o_clique_da_fileira(ctx, o, p, "nintendo")


@gesto("01-jogar.html", "modo-nativo",
       grava="a_vontade")
def modo_nativo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    return _o_clique_da_fileira(ctx, o, p, CHIP_DO_NATIVO)


NOTA_DA_ESCOLHA = steam_input_do_modo.NOTA_DA_ESCOLHA

def _o_que_o_vdf_diz(alvo: str) -> str | None:
    ponte = _ponte_do_steam_input()
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    for vdf in slo.discover_vdfs(None):
        if slo.is_sandboxed_layout(vdf):
            continue
        try:
            texto = vdf.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        viva = ponte.arvore_viva(ponte.ler_arvores(texto))
        if viva is None:
            continue
        achado = viva.chaves.get(alvo)
        if achado is not None:
            return str(achado[0]).strip()
    return None


def _os_que_ficam(alvo: str) -> list[str]:
    return steam_input_do_modo.os_que_ficam(alvo)


STEAM_INPUT_SAIU_E_A_STEAM_ESTA_ABERTA = (
    "Tirei este jogo da lista. A Steam sai do comando dele quando você fechar "
    "a Steam."
)
STEAM_INPUT_NAO_MUDOU_O_ARQUIVO = (
    "Anotei este jogo, mas a Steam ainda não mudou de lado para ele. Abra-o "
    "uma vez pela Steam e clique aqui de novo."
)
STEAM_INPUT_SAIU_E_A_STEAM_CONTINUA = (
    "Tirei este jogo da lista, mas a Steam continua no comando dele."
)
STEAM_INPUT_SAIU_MAS_CONTINUA = (
    f"{STEAM_INPUT_SAIU_E_A_STEAM_CONTINUA} O Hefesto a tira de lá em até meia "
    "hora, ou na próxima vez que a Steam fechar."
)


def _reconciliar_o_vdf(alvo: str, ligar: bool) -> str:
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    ponte = _ponte_do_steam_input()

    def _acao() -> Any:
        return steam_input_do_modo.a_ponte(alvo, ligar, None if ligar else _os_que_ficam(alvo))

    resultado = _acao()

    atual = _o_que_o_vdf_diz(alvo)
    adiado = (resultado[0] in (ponte.PONTE_ADIADA_JOGO, ponte.PONTE_ADIADA_STEAM)
              or slo.steam_running())
    if ligar:
        if atual == ponte.LIGADO or adiado:
            return ""
        raise RuntimeError(STEAM_INPUT_NAO_MUDOU_O_ARQUIVO)
    if atual in (None, ponte.DESLIGADO):
        return ""
    if not o_guarda_liga_o_steam_input():
        return STEAM_INPUT_SAIU_E_A_STEAM_CONTINUA
    return STEAM_INPUT_SAIU_E_A_STEAM_ESTA_ABERTA if adiado else STEAM_INPUT_SAIU_MAS_CONTINUA


GESTO_DO_STEAM_INPUT = "modo-steam"


@gesto("01-jogar.html", GESTO_DO_STEAM_INPUT,
       grava="add_appid_to_steam_input_allowlist")
def modo_steam(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    confirmado = _o_clique_que_confirma(ctx, o)
    if confirmado:
        return _fechar_a_steam_e_ligar(confirmado)
    recado = _o_clique_da_fileira(ctx, o, p, CHIP_DO_STEAM_INPUT)
    return recado or _armar_se_a_steam_segura(ctx)


STEAM_INPUT_ARMADO = "Fechar a Steam?"

SELETOR_DO_ROTULO_DO_STEAM_INPUT = f'[data-gesto="{GESTO_DO_STEAM_INPUT}"] .rot-do-modo'


def _chave_do_chip(appid: object) -> str:
    return confirmacao.chave(PAGINA, GESTO_DO_STEAM_INPUT, appid)


def _desarmar_o_chip() -> None:
    if confirmacao.armado_agora().startswith(_chave_do_chip("")):
        confirmacao.desarmar()


def _o_rotulo_do_chip(state: dict[str, Any] | None) -> dict[str, str]:
    rotulo = _rotulo_do_chip(CHIP_DO_STEAM_INPUT)
    armado = confirmacao.armado_agora()
    if armado.startswith(_chave_do_chip("")):
        appid, _quando = _qual_jogo(state)
        if appid is not None and armado == _chave_do_chip(appid):
            rotulo = STEAM_INPUT_ARMADO
    return {SELETOR_DO_ROTULO_DO_STEAM_INPUT: html.escape(rotulo)}


def _armar_se_a_steam_segura(ctx: Contexto) -> dict[str, Any] | None:
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    appid, _quando = _qual_jogo(ctx.state)
    if appid is None:
        return None
    alvo = str(appid)
    if _o_que_o_vdf_diz(alvo) != _ponte_do_steam_input().DESLIGADO:
        return None
    if not slo.steam_running() or slo.steam_game_running():
        return None
    confirmacao.armar(_chave_do_chip(alvo))
    return {"blocos": _o_rotulo_do_chip(ctx.state)}


def _o_clique_que_confirma(ctx: Contexto, o: dict[str, Any]) -> str:
    if str(o.get("texto") or "").strip() != STEAM_INPUT_ARMADO:
        return ""
    appid, _quando = _qual_jogo(ctx.state)
    armado = confirmacao.armado_agora()
    confirmacao.desarmar()
    if appid is None or armado != _chave_do_chip(appid):
        raise RuntimeError(STEAM_INPUT_A_PERGUNTA_VENCEU)
    return str(appid)


STEAM_INPUT_A_PERGUNTA_VENCEU = (
    f"Passaram-se mais de {int(confirmacao.SEGUNDOS_PARA_CONFIRMAR)} segundos "
    "desde a pergunta — não fechei a Steam. Clique de novo para começar.")


def _fechar_a_steam_e_ligar(alvo: str) -> dict[str, Any]:
    from hefesto_dualsense4unix.app.actions.daemon_actions import (
        format_game_broken_result,
        format_steam_janela_recusa,
    )
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    ponte = _ponte_do_steam_input()
    status = slo.add_appid_to_steam_input_allowlist(alvo, nota=NOTA_DA_ESCOLHA)
    if status in ("appid_invalido", "erro"):
        raise RuntimeError(str(format_game_broken_result(status=status, appid=alvo)))
    try:
        if _o_que_o_vdf_diz(alvo) == ponte.LIGADO:
            return {"blocos": _o_rotulo_do_chip(None)}
        janela, _resultado = slo.with_steam_closed(
            lambda: ponte.garantir_ponte(allowlist=[alvo]))
        recusa = format_steam_janela_recusa(janela)
        if recusa is not None:
            raise RuntimeError(recusa)
        if _o_que_o_vdf_diz(alvo) != ponte.LIGADO:
            raise RuntimeError(STEAM_INPUT_NAO_MUDOU_O_ARQUIVO)
    finally:
        VIGIA_DO_STEAM_INPUT.renovar()
    return {"blocos": _o_rotulo_do_chip(None)}


@gesto("01-jogar.html", "modo-navegacao",
       grava="liga o mouse emulado e o ponteiro anda na tela")
def modo_navegacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    return _o_clique_da_fileira(ctx, o, p, "navegacao")


@gesto("01-jogar.html", "cadeado", grava="freestyle_set")
def cadeado(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    if str(o.get("evento") or "click") != "click":
        return
    pedido = _cadeado(ctx.state) != CADEADO_LIGADO
    if p.freestyle_set(ligado=pedido) is None:
        raise RuntimeError(CADEADO_RECUSA)


def _o_radio_de_volta(ctx: Contexto) -> tuple[int, int]:
    from . import perfil

    return perfil.o_radio_de_volta(ctx)


@gesto("01-jogar.html", "reconectar")
def reconectar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    voltaram, esperam_o_ps = _o_radio_de_volta(ctx)
    from . import perfil

    try:
        sync, renumerou = perfil.os_jogadores_de_volta(p, reconectar=True)
    except Exception as erro:
        raise RuntimeError(_painel().RECONECTAR_SEM_SERVICO) from erro
    jogadores = sync.get("players") if isinstance(sync, dict) else None
    recibo = _painel().recibo_do_reconectar(jogadores, renumerou)
    do_radio = _painel().recado_do_radio(voltaram, esperam_o_ps)
    junto = " ".join(parte for parte in (do_radio, recibo) if parte)
    return {"recado": junto} if junto else None


PONTE = {"chamar", "chamar_detalhado", "freestyle_set", "resultado"}
METODOS_DA_TROCA_DE_MODO = {
    "native.mode.set",
    "gamepad.emulation.set",
    "coop.sync",
    "identity.renumber",
}
METODOS = METODOS_DA_TROCA_DE_MODO | {
    "desktop.arranjo.apply",
    "launch_env.refresh",
}


PAGINA = "01-jogar.html"
PISO_DA_ABA = 7
MESA_EM_ESPERA[PAGINA] = lambda: bool(_a_frase_dos_primeiros_passos())

_MANUAL_ON = {"enabled": True, "origin": "manual"}
_MANUAL_OFF = {"enabled": False, "origin": "manual"}

PROVAS = [
    {"pagina": PAGINA, "gesto": "hefesto", "clique": {"modo": "gamepad"},
     "chama": [("chamar", ["gamepad.emulation.set"], _MANUAL_OFF),
               ("chamar", ["desktop.arranjo.apply"], {"origin": "manual"})]},
    {"pagina": PAGINA, "gesto": "hefesto", "clique": {"modo": "native"},
     "chama": [("chamar", ["native.mode.set"], _MANUAL_ON)]},
    {"pagina": PAGINA, "gesto": "modo-dualsense", "clique": {},
     "chama": [("chamar", ["gamepad.emulation.set"],
                {**_MANUAL_ON, "caminho": "dualsense"})]},
    {"pagina": PAGINA, "gesto": "modo-xbox", "clique": {},
     "chama": [("chamar", ["gamepad.emulation.set"],
                {**_MANUAL_ON, "caminho": "xbox"})]},
    {"pagina": PAGINA, "gesto": "modo-navegacao", "clique": {},
     "chama": [("chamar", ["gamepad.emulation.set"], _MANUAL_OFF),
               ("chamar", ["desktop.arranjo.apply"],
                {"origin": "manual", "arranjo": "navegacao"})]},
    {"pagina": PAGINA, "gesto": "reconectar", "clique": {},
     "chama": [("resultado", ["coop.sync"], {PEDIDO_DE_RECONECTAR: True}),
               ("resultado", ["identity.renumber"], {})]},
    {"pagina": PAGINA,
     "gesto": "cadeado", "clique": {"evento": "click"},
     "chama": [("freestyle_set", [], {"ligado": True})]},
]
