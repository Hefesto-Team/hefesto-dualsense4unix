#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import dataclasses
import html
import logging
import math
import pathlib
import re
import sys
import threading
import time
from collections.abc import Callable, Sequence
from typing import Any

from hefesto_dualsense4unix.integrations import lista_de_exclusao
from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.interface import desenho_da_janela_do_tema as dtema
from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho
from hefesto_dualsense4unix.utils import area_de_transferencia as _area

from . import Contexto, em_fundo, fios, perfil, registrar

_LOG = logging.getLogger(__name__)

TTL_S = 20.0

SEM_DONO: dict[str, str] = {}


class _Vigia:
    def __init__(self) -> None:
        self._dado: desenho.Leitura | None = None
        self._quando = 0.0
        self._em_curso = False
        self._trava = threading.Lock()

    def agora(self) -> desenho.Leitura | None:
        if self._precisa():
            self._disparar()
        return self._dado

    def _precisa(self) -> bool:
        return not self._em_curso and (
            self._dado is None or (time.monotonic() - self._quando) > TTL_S
        )

    def _disparar(self) -> None:
        with self._trava:
            if self._em_curso:
                return
            self._em_curso = True
        fios.soltar(
            "hefesto-lancadores", self._corpo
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

    def ler(self) -> desenho.Leitura:
        dado = _ler_do_disco()
        self._dado = dado
        self._quando = time.monotonic()
        return dado


VIGIA = _Vigia()


def _porque(motivo: str) -> str:
    from hefesto_dualsense4unix.integrations import sentinela_do_wrapper as sw

    return {
        sw.MOTIVO_REGRESSAO: "tinha o atalho e perdeu",
        sw.MOTIVO_NOVO: "nunca recebeu o atalho",
        sw.MOTIVO_ESTENDIDO: "linha editada à mão — não vou tocar",
    }.get(motivo, motivo)


def _declarados() -> tuple[desenho.SemCenso, ...]:
    perfil._com_o_src()
    from hefesto_dualsense4unix.utils.maquina import carregar_maquina

    try:
        declaracao = carregar_maquina()
    except Exception:  # pragma: no cover
        return ()
    return tuple(
        desenho.SemCenso(chave=chave, nome=item.rotulo,
                         atalhos=tuple(item.atalhos),
                         comandos=tuple(item.comandos),
                         declarado=True)
        for chave, item in sorted(declaracao.lancadores.items())
    ) + _achados_por_conteudo() + _das_modificacoes()


def _das_modificacoes(lugares: Any = None) -> tuple[desenho.SemCenso, ...]:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    return tuple(
        desenho.SemCenso(
            chave=ext.bloco.chave, nome=ext.bloco.rotulo, atalhos=ext.bloco.atalhos,
            comandos=ext.bloco.comandos, janelas=ext.bloco.janelas,
            titulo_do_jogo=ext.bloco.titulo_do_jogo, leitor=ext.bloco.leitor,
            modificacao=ext.bloco.chave, pela_porta=ext.pela_porta)
        for ext in censo.lancadores_das_extensoes(lugares))


def _achados_por_conteudo() -> tuple[desenho.SemCenso, ...]:
    from hefesto_dualsense4unix.integrations import jogos_locais as jl

    try:
        achados = jl.lancadores_por_conteudo()
    except Exception:  # pragma: no cover
        return ()
    de_fabrica = {atalho for item in desenho.SEM_FONTE for atalho in item.atalhos}
    if desenho.A_STEAM is not None:
        de_fabrica |= set(desenho.A_STEAM.atalhos)
    tem_linha = {a.casefold() for a in de_fabrica | _atalhos_que_tem_linha_propria()}
    return tuple(
        desenho.SemCenso(chave=stem.lower().replace(".", "-"), nome=nome,
                         atalhos=(stem,), comandos=())
        for stem, nome in sorted(achados.items())
        if stem.casefold() not in tem_linha
    )


def _atalhos_que_tem_linha_propria() -> set[str]:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    fora = {str(x["flatpak"]) for x in censo._os_que_viraram_extensao()
            if isinstance(x.get("flatpak"), str)}
    for ext in censo.lancadores_das_extensoes():
        fora |= set(ext.bloco.atalhos)
    return fora


def _onde_estao_os_lancadores(
    declarados: tuple[desenho.SemCenso, ...] | None = None,
) -> tuple[tuple[str, str], ...]:
    import shutil

    from hefesto_dualsense4unix.integrations import jogos_locais as jl

    try:
        pastas = jl.pastas_de_atalhos()
    except Exception:
        pastas = []

    fora: list[tuple[str, str]] = []
    lista = _declarados() if declarados is None else declarados
    for item in desenho.procurados(lista):
        onde = ""
        for pasta in pastas:
            for stem in item.atalhos:
                try:
                    caminho = pasta / f"{stem}.desktop"
                    if caminho.is_file():
                        onde = str(caminho)
                        break
                except OSError:  # pragma: no cover
                    continue
            if onde:
                break
        if not onde:
            for comando in item.comandos:
                try:
                    achado = shutil.which(comando)
                except Exception:  # pragma: no cover
                    continue
                if achado:
                    onde = achado
                    break
        fora.append((item.chave, onde))
    return tuple(fora)


def _dispensados() -> tuple[tuple[str, str], ...]:
    from hefesto_dualsense4unix.app.actions import launch_wrapper_dialog as lwd
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    try:
        appids = sorted(lwd.load_dismissed_appids())
    except Exception:
        return ()
    return tuple((a, slo.rotulo_do_jogo(a)) for a in appids)


def _onde_falta_o_ambiente(
    onde_estao: tuple[tuple[str, str], ...], declarados: tuple[desenho.SemCenso, ...],
) -> tuple[tuple[str, tuple[str, ...]], ...]:
    from hefesto_dualsense4unix.integrations import cura_por_estrada as cpe

    onde = dict(onde_estao)
    try:
        exclusao = lista_de_exclusao.o_que_a_carona_pula()
    except Exception:
        exclusao = cpe.NaExclusao()
    fora: list[tuple[str, tuple[str, ...]]] = []
    for item in desenho.procurados(declarados):
        if item.chave == desenho.STEAM or not onde.get(item.chave):
            continue
        try:
            faltam = cpe.onde_falta_o_ambiente(item.chave, item.atalhos, exclusao=exclusao)
        except Exception:
            continue
        if faltam:
            fora.append((item.chave, faltam))
    return tuple(fora)


def _fora_do_pino() -> tuple[tuple[str, tuple[tuple[str, str], ...]], ...]:
    from hefesto_dualsense4unix.integrations import proton_pin

    por_cartao: dict[str, list[tuple[str, str]]] = {}
    try:
        medida = proton_pin.apontar_os_lancadores_para_o_pino(escrever=False)
    except Exception:
        return ()
    for fora in medida.fora:
        por_cartao.setdefault(fora.lancador, []).append((fora.jogo, fora.porque))
    return tuple((chave, tuple(linhas)) for chave, linhas in por_cartao.items())


_DA_CAIXA: dict[str, str] = {"recusa": ""}


def _a_caixa_que_recusa() -> str:
    from hefesto_dualsense4unix.integrations import steam_em_caixa

    try:
        return steam_em_caixa.frase_de_quem_recusa()
    except Exception:
        return ""


def _o_aviso_da_steam_em_caixa() -> str:
    from hefesto_dualsense4unix.integrations import steam_em_caixa

    frase = _DA_CAIXA["recusa"]
    if not frase:
        return ""
    return (f'<span class="lf-imped" tabindex="0" data-dica="{html.escape(frase, quote=True)}">'
            f'{html.escape(steam_em_caixa.ROTULO_DO_SNAP)}</span>')


def _ler_do_disco() -> desenho.Leitura:
    from hefesto_dualsense4unix.integrations import prontuario_dos_jogos as pdj
    from hefesto_dualsense4unix.integrations import sentinela_do_wrapper as sw
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    declarados = _declarados()
    _DA_CAIXA["recusa"] = _a_caixa_que_recusa()
    onde_estao = _onde_estao_os_lancadores(declarados)
    try:
        com_ponte = frozenset(pdj.classes_com_ponte())
    except Exception:
        com_ponte = frozenset()
    da_porta = _jogos_pela_porta(declarados)
    onde_estao = _com_os_da_porta(onde_estao, declarados, da_porta)
    do_disco = desenho.medir_no_disco(onde_estao, declarados, com_ponte=com_ponte,
                                      da_porta=da_porta)
    do_disco = dataclasses.replace(
        do_disco, sem_ambiente=_onde_falta_o_ambiente(onde_estao, declarados),
        fora_do_pino=_fora_do_pino())

    viraram = _os_que_viraram_extensao()
    try:
        censo = sw.censo_do_wrapper(anotar=False)
    except Exception as erro:
        return desenho.Leitura(erros=(str(erro),), onde_estao=onde_estao,
                               declarados=declarados, do_disco=do_disco,
                               viraram_extensao=viraram)

    try:
        instalados = len(pdj.jogos_instalados())
    except Exception:
        instalados = 0

    try:
        pontes = len(pdj.pontes_confirmadas())
    except Exception:
        pontes = 0

    def trio(jogos: list[Any]) -> tuple[tuple[str, str, str], ...]:
        return tuple((j.appid, j.rotulo, _porque(j.motivo)) for j in jogos)

    return desenho.Leitura(
        com_wrapper=tuple(censo.com_wrapper),
        reparaveis=trio(censo.reparaveis),
        intocaveis=trio(censo.intocaveis),
        recusados=tuple((a, slo.rotulo_do_jogo(a)) for a in censo.recusados),
        dispensados=_dispensados(),
        instalados=instalados,
        pontes=pontes,
        onde_estao=onde_estao,
        declarados=declarados,
        linha=slo.WRAPPER_LAUNCH,
        erros=tuple(censo.erros),
        do_disco=do_disco,
        viraram_extensao=viraram,
    )


PRAZO_DOS_JOGOS_DA_PORTA_S = 1.5


def _jogos_pela_porta(declarados: Sequence[desenho.SemCenso]) -> dict[str, object]:
    from hefesto_dualsense4unix.app import ipc_bridge

    fora: dict[str, object] = {}
    for item in declarados:
        if not item.pela_porta or item.leitor is not None or not item.modificacao:
            continue
        try:
            corpo = ipc_bridge._corpo_do_daemon(
                "mods.jogos", {"mod": item.modificacao}, timeout=PRAZO_DOS_JOGOS_DA_PORTA_S)
        except Exception:
            _LOG.debug("jogos_da_porta_sem_resposta", exc_info=True)
            continue
        jogos = corpo.get("jogos") if isinstance(corpo, dict) else None
        if isinstance(jogos, list):
            fora[item.chave] = jogos
    return fora


def _com_os_da_porta(onde_estao: tuple[tuple[str, str], ...],
                     declarados: Sequence[desenho.SemCenso],
                     da_porta: dict[str, object]) -> tuple[tuple[str, str], ...]:
    nomes = {x.chave: x.nome for x in declarados if x.pela_porta}
    return tuple((chave, onde or (f"pela extensão {nomes[chave]}"
                                  if chave in da_porta and chave in nomes else ""))
                 for chave, onde in onde_estao)


def _os_que_viraram_extensao() -> tuple[tuple[str, str, str], ...]:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    try:
        achados = censo.lancadores_que_viraram_extensao()
        instaladas = {e.entrada.id for e in REGISTRO.ler()}
    except Exception:
        _LOG.debug("os_que_viraram_extensao_falhou", exc_info=True)
        return ()
    return tuple((x.chave, x.nome, x.endereco) for x in achados if x.chave not in instaladas)


def _o_jogo_em_foco(state: dict[str, Any] | None) -> str:
    from hefesto_dualsense4unix.app.actions import launch_wrapper_dialog as lwd

    if not isinstance(state, dict):
        return ""
    return lwd.extract_steam_appid(state.get("window_detect_last_class")) or ""


@dataclasses.dataclass
class _Escolha:
    modo: str = ""
    lancador: str = ""
    jogos: tuple[desenho.JogoParaEscolher, ...] = ()
    janelas: dict[str, tuple[str, ...]] = dataclasses.field(default_factory=dict)
    titulos: dict[str, str] = dataclasses.field(default_factory=dict)
    miolo_novo: str = ""

    def limpar(self) -> None:
        self.modo = self.lancador = self.miolo_novo = ""
        self.jogos = ()
        self.janelas = {}
        self.titulos = {}


_ESCOLHA = _Escolha()

def _de_fabrica(chave: str) -> Any:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import DE_FABRICA

    return next((f for f in DE_FABRICA if f.bloco.chave == chave), None)


def _chave_do_emulador(lancador: str) -> str:
    return f"emulador:{lancador}"


def _biblioteca_da_extensao(item: desenho.SemCenso) -> Any:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    if item.leitor is None and item.pela_porta:
        return censo.biblioteca_da_porta(item.nome, _jogos_pela_porta((item,)).get(item.chave))
    return censo.biblioteca_do_cartao(item.chave, leitor=item.leitor)


def _jogos_da_extensao(
    item: desenho.SemCenso | None, ja: set[str], marcado: str,
) -> tuple[list[desenho.JogoParaEscolher], dict[str, str], dict[str, tuple[str, ...]],
           tuple[str, ...]]:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
    from hefesto_dualsense4unix.integrations.jogos_locais import JogoLocal
    from hefesto_dualsense4unix.profiles.loader import forma_da_regra

    do_emulador = censo.janelas_do_emulador(*((item.atalhos, item.comandos, item.janelas)
                                             if item else ((), (), ())))
    jogos: list[desenho.JogoParaEscolher] = []
    titulos: dict[str, str] = {}
    janelas: dict[str, tuple[str, ...]] = {}
    lidos = _biblioteca_da_extensao(item).jogos if item and (
        item.leitor is not None or item.pela_porta) else []
    for jogo in censo.com_as_janelas_do_emulador(item.chave if item else "", lidos, do_emulador):
        forma = forma_da_regra(JogoLocal(
            appid="", nome=jogo.nome, fonte="", chave=jogo.janela, titulo=jogo.titulo_do_jogo,
            janelas=jogo.janelas_do_emulador))
        chave = jogo.janela or jogo.chave
        if forma is None or chave in ja or chave in janelas or chave in titulos:
            continue
        jogos.append(desenho.JogoParaEscolher(
            chave=chave, nome=jogo.nome, instalado=jogo.instalado, marcado=chave == marcado))
        if not jogo.janela:
            janelas[chave], titulos[chave] = forma
    jogos.sort(key=lambda j: (not j.marcado, not j.instalado, j.nome.casefold()))
    return jogos, titulos, janelas, do_emulador


def _jogos_para_escolher(
    lancador: str, nome: str, state: dict[str, Any] | None,
) -> tuple[list[desenho.JogoParaEscolher], dict[str, tuple[str, ...]], bool]:
    _ESCOLHA.titulos = {}
    appid, _quando = a_escada_do_jogo(state)
    marcado = f"steam_app_{appid}" if appid is not None else ""
    ja = {e.chave for e in lista_de_exclusao.ler()}
    jogos: list[desenho.JogoParaEscolher] = []
    fabrica = _de_fabrica(lancador)
    try:
        if lancador == desenho.STEAM:
            from hefesto_dualsense4unix.integrations import proton_pin
            from hefesto_dualsense4unix.integrations import steam_launch_options as slo

            for numero in proton_pin.list_installed_appids():
                chave = f"steam_app_{numero}"
                jogos.append(desenho.JogoParaEscolher(
                    chave=chave, nome=slo.nome_do_appid(numero) or f"appid {numero}",
                    marcado=chave == marcado))
        elif fabrica is not None and fabrica.programas:
            from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

            for jogo in censo.biblioteca_do_cartao(lancador).jogos:
                chave = jogo.classe_de_janela
                if chave and not jogo.e_acessorio:
                    jogos.append(desenho.JogoParaEscolher(
                        chave=chave, nome=jogo.nome, instalado=bool(jogo.instalado),
                        marcado=chave == marcado))
        elif fabrica is None:
            chave = _chave_do_emulador(lancador)
            item = next((x for x in desenho.procurados(_declarados())
                         if x.chave == lancador), None)
            da_extensao, _ESCOLHA.titulos, dos_jogos, janelas = _jogos_da_extensao(
                item, ja, marcado)
            linha = desenho.JogoParaEscolher(chave=chave, nome=f"{nome} — todos os jogos",
                                             marcado=not any(j.marcado for j in da_extensao))
            todos = [] if chave in ja else [linha]
            return ([*(j for j in da_extensao if j.marcado), *todos,
                     *(j for j in da_extensao if not j.marcado)],
                    {**dos_jogos, chave: janelas}, True)
    except Exception:
        logging.getLogger(__name__).debug("lista_da_escolha_falhou", exc_info=True)
    jogos = [j for j in jogos if j.chave not in ja]
    jogos.sort(key=lambda j: (not j.marcado, not j.instalado, j.nome.casefold()))
    return jogos, {}, False


def _abrir_a_escolha(modo: str, lancador: str, state: dict[str, Any] | None) -> None:
    lida = VIGIA.agora()
    nomes = {x.chave: x.nome for x in desenho.cartoes(lida)}
    nome = nomes.get(lancador, lancador)
    _ESCOLHA.limpar()
    _ESCOLHA.modo = modo
    jogos, janelas, _emulador = _jogos_para_escolher(lancador, nome, state)
    _ESCOLHA.lancador = lancador
    _ESCOLHA.jogos, _ESCOLHA.janelas = tuple(jogos), janelas
    _montar_a_escolha_nova(nome)


def _relatar(gesto_: str, frase: str) -> None:
    print(f"[relato] {PAGINA} · {gesto_}: {frase}", file=sys.stderr)


def _resposta(lida: desenho.Leitura | None,
              state: dict[str, Any] | None = None) -> dict[str, Any]:
    cartoes = desenho.cartoes(lida)
    _MEXIDA.perfil_ativo = perfil.nome_do_ativo(state)
    if state:
        _MEXIDA.modo = _o_modo_do_servico(state)
        if exp.ID_DO_VIBRA_COM in _MEXIDA.html_mod:
            _MEXIDA.vibra_com = _vibra_com_da_mesa(state)
        _MEXIDA.tintas = _tintas_da_mesa(state)
        _MEXIDA.fortes = _fortes_da_mesa(state)
    return _com_as_extensoes({"mesa": {}, "blocos": {}}, cartoes,
                             lida.viraram_extensao if lida is not None else (),
                             desenho.os_outros(lida, cartoes))


@registrar("07-lancadores.html")
def pacote(ctx: Contexto) -> dict[str, Any]:
    with em_fundo.etapa("vigia"):
        lida = VIGIA.agora()
    carga = _resposta(lida, ctx.state)
    valores = carga["mesa"]
    fora: dict[str, Any] = dict(valores)
    fora["blocos"] = dict(carga["blocos"])
    fora["sem_dono"] = {k: {"sem_dono": True, "oque": v} for k, v in SEM_DONO.items()}
    fora["cobertura"] = {"pintados": len(valores), "sem_dono": len(SEM_DONO)}
    return fora


from . import gesto  # noqa: E402

FECHADO = "fechado"
ABERTO = "aberto"


def a_escada_do_jogo(state: dict[str, Any] | None) -> tuple[int | None, str]:
    from hefesto_dualsense4unix.daemon.launch_env import (
        launch_session_appid,
        read_last_run_marker,
    )

    try:
        vivo = launch_session_appid()
        if vivo is not None:
            return vivo, ABERTO
    except Exception:  # pragma: no cover
        pass
    foco = _o_jogo_em_foco(state)
    if foco:
        try:
            return int(foco), ABERTO
        except ValueError:  # pragma: no cover
            pass
    try:
        marker = read_last_run_marker()
        if marker is not None:
            return marker[0], FECHADO
    except Exception:  # pragma: no cover
        pass
    return None, FECHADO


@gesto("07-lancadores.html", desenho.CRIAR_PERFIL)
def abrir_o_criar_perfil(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _abrir_a_escolha(desenho.CRIAR_PERFIL, str(o.get("v") or ""), ctx.state)
    return _resposta(VIGIA.agora(), ctx.state)


def _criar_o_perfil_de(ctx: Contexto, p: Any, jogo: desenho.JogoParaEscolher) -> str:
    from . import a10_perfis

    titulo = _ESCOLHA.titulos.get(jogo.chave, "")
    if titulo:
        from hefesto_dualsense4unix.profiles.schema import MatchCriteria

        regra = MatchCriteria(window_class=list(_ESCOLHA.janelas.get(jogo.chave, ())),
                              window_title_regex=titulo)
        try:
            return a10_perfis._nascer(ctx, p, regra, jogo.nome.strip() or "Novo perfil")
        except ValueError:
            return a10_perfis._nascer(ctx, p, regra, "Novo perfil")
    janelas = _ESCOLHA.janelas.get(jogo.chave, ())
    classes = janelas if janelas else (jogo.chave,)
    return a10_perfis.criar_para_o_jogo(
        ctx, p, classes=classes, nome_do_jogo=jogo.nome.split(" — ")[0])


_PARA_QUEM = ""

_MAXIMO_DA_AGULHA = 240


def _sem_acento(texto: str) -> str:
    import unicodedata

    cru = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in cru if not unicodedata.combining(c)).lower()


def chave_do_rotulo(rotulo: str) -> str:
    limpo = re.sub(r"[^a-z0-9]+", "-", _sem_acento(rotulo)).strip("-")
    return limpo[:32].strip("-")


def onde_isso_esta(alvo: str) -> tuple[str, str, str]:
    import shutil

    from hefesto_dualsense4unix.integrations import jogos_locais as jl

    stem = alvo[:-len(".desktop")] if alvo.endswith(".desktop") else alvo
    nu = stem.rsplit("/", 1)[-1]
    if nu:
        try:
            pastas = jl.pastas_de_atalhos()
        except Exception:  # pragma: no cover
            pastas = []
        for pasta in pastas:
            try:
                caminho = pasta / f"{nu}.desktop"
                if caminho.is_file():
                    return "atalhos", nu, str(caminho)
            except OSError:  # pragma: no cover
                continue

    try:
        achado = shutil.which(alvo)
    except Exception:  # pragma: no cover
        achado = None
    if achado:
        return "comandos", alvo, achado
    return "", "", ""


def _botoes_do_cartao_agora(chave: str) -> tuple[str, ...]:
    try:
        lida = VIGIA.agora()
        for cartao in desenho.cartoes(lida):
            if cartao.chave == chave:
                return tuple(rotulo for gesto, rotulo, _ in exp.BOTOES
                             if exp.botao_ativo(gesto, cartao.presente))
    except Exception:
        return ()
    return ()


def _recusa_de_quem_ja_tem_cartao(chave: str, nome: str,
                                  tem: tuple[str, ...] | None = None) -> str:
    if tem is None:
        tem = _botoes_do_cartao_agora(chave)
    abertura = f"{nome} já tem cartão nesta aba"

    if desenho.CONFIGURAR_ROTULO in tem:
        return (f"{abertura}. Use o «{desenho.CONFIGURAR_ROTULO}» do cartão dele, em «Onde ele "
                f"está» — assim o que você disser entra na busca daquele cartão, em vez de criar "
                f"um segundo.")

    return (f"{abertura} — o que você digitar aqui criaria um segundo com o "
            f"mesmo nome.")


def _o_que_o_usuario_digitou(o: dict[str, Any]) -> tuple[str, str]:
    forma = o.get("forma") or {}
    if not isinstance(forma, dict):
        forma = {}
    return (str(forma.get(desenho.NOVO_ROTULO) or "").strip(),
            str(forma.get(desenho.NOVO_ALVO) or "").strip())


COMO_EXTENSAO = "extensao"


def _entra_como_extensao(o: dict[str, Any]) -> bool:
    forma = o.get("forma") or {}
    return isinstance(forma, dict) and str(forma.get(desenho.NOVO_COMO) or "") == COMO_EXTENSAO


@gesto("07-lancadores.html", desenho.ADICIONAR, grava="machine_declare")
def adicionar_lancador(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    global _PARA_QUEM

    rotulo, alvo = _o_que_o_usuario_digitou(o)
    if not o.get("forma"):
        _PARA_QUEM = str(o.get("v") or "").strip()
        return _resposta(VIGIA.agora(), ctx.state)

    if _entra_como_extensao(o):
        if not alvo:
            raise RuntimeError("Digite o endereço da extensão, ou escolha a pasta.")
        recado = _instalar_a_modificacao(alvo)
        return {**_a_pintura_agora(ctx), "recado": recado}

    if not alvo:
        raise ValueError(
            "Diga onde ele está — os exemplos estão no campo. Ou clique em "
            f"«{desenho.PROCURAR_O_ARQUIVO_ROTULO}» e aponte com o mouse.")
    if len(alvo) > _MAXIMO_DA_AGULHA:
        raise ValueError(
            f"São {len(alvo)} caracteres, e o teto é {_MAXIMO_DA_AGULHA}. Diga "
            "só o comando ou o nome do atalho.")
    recado = _guardar_onde_ele_esta(p, rotulo, alvo, _achar_o_que_o_usuario_digitou)
    return {**_resposta(VIGIA.ler(), ctx.state), "recado": recado}


def _achar_o_que_o_usuario_digitou(alvo: str) -> tuple[str, str, str]:
    achado = onde_isso_esta(alvo)
    if not achado[0]:
        raise RuntimeError(
            f"Não achei {alvo!r} nesta máquina. Procurei o comando no `PATH` e "
            f"o atalho `{alvo.rsplit('/', 1)[-1]}.desktop` nas pastas de "
            f"aplicativos. Confira e tente de novo; nada foi guardado.")
    return achado


def _guardar_onde_ele_esta(p: Any, rotulo: str, alvo: str,
                           achar: Callable[[str], tuple[str, str, str]]) -> str:
    global _PARA_QUEM

    para_quem = _PARA_QUEM
    de_fabrica = {x.chave: x.nome for x in desenho.EMBUTIDOS}

    chave = para_quem or chave_do_rotulo(rotulo)
    if not chave:
        raise ValueError(
            "Diga como ele se chama — é o nome que aparece no topo do cartão.")
    if not para_quem and chave in de_fabrica:
        raise RuntimeError(_recusa_de_quem_ja_tem_cartao(chave, de_fabrica[chave]))

    campo, agulha, onde = achar(alvo)

    de_hoje = {x.chave: x.nome for x in desenho.procurados(_declarados())}
    ok, motivo = _ok_e_motivo(p.machine_declare({"lancadores": {
        chave: {"rotulo": de_hoje.get(chave) or rotulo or chave,
                campo: [agulha]}}}))
    if not ok:
        raise RuntimeError(
            motivo or "Não consegui guardar isso agora. Nada foi alterado.")

    _PARA_QUEM = ""
    VIGIA.esquecer()
    nome = de_fabrica.get(chave) if para_quem else rotulo
    recado = f"Guardei: {nome or chave} está em {onde}."

    if para_quem and rotulo and nome and rotulo.strip().casefold() != nome.casefold():
        recado += (f" O nome «{rotulo.strip()}» não entrou: este cartão já se "
                   f"chama {nome}, e o botão dele só acrescenta onde procurar.")

    return recado


def _pasta_de_partida() -> str:
    from hefesto_dualsense4unix.integrations import jogos_locais as jl

    try:
        for pasta in jl.pastas_de_atalhos():
            if pasta.is_dir():
                return str(pasta)
    except Exception:  # pragma: no cover
        return ""
    return ""


TITULO_DO_SELETOR = "Escolha o atalho do lançador (.desktop)"


def _achar_o_que_o_usuario_apontou(alvo: str) -> tuple[str, str, str]:
    achado = onde_isso_esta(alvo)
    if not achado[0]:
        pastas = ", ".join(str(x) for x in _pastas_de_atalhos_para_a_frase())
        raise RuntimeError(
            f"Este arquivo está fora das pastas em que eu procuro, e eu não o "
            f"reencontraria: {alvo}. Escolha um atalho de "
            f"{pastas or 'uma pasta de aplicativos'}. Nada foi guardado.")
    return achado


def _pastas_de_atalhos_para_a_frase() -> tuple[str, ...]:
    from hefesto_dualsense4unix.integrations import jogos_locais as jl

    try:
        return tuple(str(x) for x in jl.pastas_de_atalhos())
    except Exception:  # pragma: no cover
        return ()


NOME_ANTES_DO_ARQUIVO = "Diga como ele se chama antes de escolher o arquivo"


class RecusaNoCampoError(ValueError):
    def __init__(self, frase: str, campo: str) -> None:
        super().__init__(frase)
        self.campo = campo


@gesto("07-lancadores.html", desenho.PROCURAR_O_ARQUIVO, grava="machine_declare")
def procurar_o_arquivo(ctx: Contexto, o: dict[str, Any], p: Any
                       ) -> dict[str, Any] | None:
    if _entra_como_extensao(o):
        return escolher_arquivo_da_modificacao(ctx, o, p)
    rotulo, _digitado = _o_que_o_usuario_digitou(o)
    if not (_PARA_QUEM or chave_do_rotulo(rotulo)):
        raise RecusaNoCampoError(NOME_ANTES_DO_ARQUIVO, desenho.NOVO_ROTULO)
    caminho = p.escolher_arquivo(TITULO_DO_SELETOR, padrao="*.desktop",
                                 sugestao=_pasta_de_partida())
    if not caminho:
        return None
    recado = _guardar_onde_ele_esta(p, rotulo, str(caminho),
                                    _achar_o_que_o_usuario_apontou)
    return {**_resposta(VIGIA.ler(), ctx.state), "recado": recado}


def _ok_e_motivo(resposta: Any) -> tuple[bool, str | None]:
    if isinstance(resposta, tuple) and len(resposta) == 2:
        return bool(resposta[0]), resposta[1]
    return bool(resposta), None


TTL_DO_REGISTRO_S = 1.0
CAMPO_DA_CONTA = "mod-conta"
JANELA_DA_EXTENSAO = "#modificacao"
JANELA_DO_LANCADOR = "#lanc-conf"
NOME_DO_ARQUIVO_DO_MANIFESTO = "hefesto-mod.json"
TITULO_DO_SELETOR_DA_EXTENSAO = "Escolha o hefesto-mod.json da pasta da extensão"


@dataclasses.dataclass(frozen=True)
class _Instalada:
    entrada: Any
    manifesto: Any
    estado: str = ""
    nota_do_css: str = ""
    porque: str = ""
    recusas: Any = None


class _Registro:
    def __init__(self) -> None:
        self._em = float("-inf")
        self._valor: tuple[_Instalada, ...] = ()
        self._trava = threading.Lock()

    def esquecer(self) -> None:
        with self._trava:
            self._em = float("-inf")

    def ler(self) -> tuple[_Instalada, ...]:
        with self._trava:
            agora = time.monotonic()
            if agora - self._em >= TTL_DO_REGISTRO_S:
                with em_fundo.etapa("registro"):
                    self._valor, self._em = _ler_as_instaladas(), agora
            return self._valor


REGISTRO = _Registro()

_VITRINES: dict[str, Any] = {}


def _a_vitrine() -> Any:
    from hefesto_dualsense4unix.mods.vitrine import PASTA_DA_VITRINE, Vitrine

    pasta = _lugares().dados.parent / PASTA_DA_VITRINE
    achada = _VITRINES.get(str(pasta))
    if achada is None:
        achada = _VITRINES[str(pasta)] = Vitrine(pasta)
    return achada


def _vitrinado_de(entrada: Any) -> Any:
    return exp.Vitrinado(
        chave=entrada.id, nome=entrada.nome, versao=entrada.versao, toca=entrada.toca,
        icone=entrada.icone, cor=entrada.cor, selo=exp.SELO_DA_ORIGEM[entrada.origem])


@dataclasses.dataclass
class _Mexida:
    menu: str = ""
    menu_na_conf: bool = False
    permissoes: str = ""
    remover: str = ""
    conf: str = ""
    imp: str = ""
    mod: str = ""
    impedimentos: tuple[Any, ...] = ()
    layouts: dict[str, tuple[str, Any]] = dataclasses.field(default_factory=dict)
    vistas: dict[str, tuple[str, ...]] = dataclasses.field(default_factory=dict)
    frases: dict[str, tuple[str, ...]] = dataclasses.field(default_factory=dict)
    movimento: dict[str, tuple[str, str]] = dataclasses.field(default_factory=dict)
    quem_joga: list[int] | None = None
    html_conf: str = ""
    html_imp: str = ""
    html_mod: str = ""
    html_sim: str = ""
    html_dia: str = ""
    agora: tuple[str, ...] = ()
    ligas: dict[str, exp.Liga] = dataclasses.field(default_factory=dict)
    onde_escolhido: str = ""
    conf_da_modificacao: str = ""
    nota_do_css: str = ""
    aba: str = ""
    armada: tuple[str, ...] = ()
    desligada: bool = False
    recusa_do_importar: dict[str, str] = dataclasses.field(default_factory=dict)
    recusa_do_instalar: tuple[str, str] = ("", "")
    recusa_da_extensao: dict[str, tuple[str, str]] = dataclasses.field(default_factory=dict)
    pinta: bool = True
    pintura: exp.PinturaDaJanela = dataclasses.field(default_factory=exp.PinturaDaJanela)
    aviso_da_memoria: tuple[str, ...] = ()
    jogo: tuple[str, str] = ("", "")
    perfil_ativo: str | None = None
    perfil_da_janela: str | None = None
    vivas: tuple[Any, ...] | None = None
    controle_vivo: int | None = None
    clima: list[tuple[float, int]] = dataclasses.field(default_factory=list)
    vereditos: dict[str, Any] = dataclasses.field(default_factory=dict)
    ultimas: dict[tuple[str, str], tuple[float, str]] = dataclasses.field(default_factory=dict)
    trilhas: dict[str, list[float]] = dataclasses.field(default_factory=dict)
    trilha_em: float = float("-inf")
    tecla: tuple[str, ...] = ()
    atalho: tuple[Any, ...] = ()
    modo: str = ""
    agora_em: str | None = None
    mao: str = ""
    vista: tuple[str, str] = ("", "")
    botao: tuple[str, ...] = ()
    vibra_com: tuple[str, ...] = ()
    apagadas: frozenset[str] = frozenset()
    tintas: dict[int, str] = dataclasses.field(default_factory=dict)
    fortes: dict[int, str] = dataclasses.field(default_factory=dict)

    def limpar(self) -> None:
        self.menu = self.permissoes = self.remover = self.conf = self.imp = self.mod = ""
        self.menu_na_conf = False
        self.impedimentos = ()
        self.layouts = {}
        self.vistas = {}
        self.frases = {}
        self.movimento = {}
        self.quem_joga = None
        self.html_conf = self.html_imp = self.html_mod = self.html_sim = self.html_dia = ""
        self.agora = ()
        self.ligas = {}
        self.onde_escolhido = self.conf_da_modificacao = self.nota_do_css = self.aba = ""
        self.armada = ()
        self.desligada = False
        self.recusa_do_importar = {}
        self.recusa_do_instalar = ("", "")
        self.recusa_da_extensao = {}
        self.pinta = True
        self.pintura.esquecer()
        self.aviso_da_memoria = ()
        self.jogo = ("", "")
        self.perfil_ativo = self.perfil_da_janela = None
        self.vivas = None
        self.opcoes_vistas: tuple[tuple[int, int] | None, ...] = ()
        self.controle_vivo = None
        self.clima = []
        self.vereditos = {}
        self.ultimas = {}
        self.trilhas = {}
        self.trilha_em = float("-inf")
        self.tecla = ()
        self.atalho = ()
        self.vista = ("", "")
        self.botao = ()
        self.vibra_com = ()
        self.apagadas = frozenset()
        self.tintas = {}
        self.fortes = {}


_MEXIDA = _Mexida()

PEDACOS_DO_VIVO = frozenset({"controle", "clima"})
PASSO_DO_CLIMA_S = 0.5
PONTOS_DO_CLIMA = 60


def _vivo_da_janela(manifesto: Any, estado: dict[str, Any] | None) -> Any:
    from hefesto_dualsense4unix.interface import controle_vivo as cv

    if manifesto is None or not PEDACOS_DO_VIVO & set(manifesto.agora):
        return None
    nivel = (estado or {}).get("nivel")
    agora = time.monotonic()
    if (estado or {}).get("ligado") is not True:
        _MEXIDA.clima = []
    elif isinstance(nivel, int) and not isinstance(nivel, bool):
        recentes = [p for p in _MEXIDA.clima if agora - p[0] <= PASSO_DO_CLIMA_S * PONTOS_DO_CLIMA]
        if not recentes or agora - recentes[-1][0] >= PASSO_DO_CLIMA_S:
            recentes.append((agora, nivel))
        _MEXIDA.clima = recentes[-PONTOS_DO_CLIMA:]
    return cv.vivo_de(estado, _MEXIDA.controle_vivo, tuple(n for _t, n in _MEXIDA.clima),
                      _MEXIDA.mao)

ULTIMAS_POR_S = 60.0
PASSO_DA_TRILHA_S = 0.5


def _ultimas_da_janela(estado: dict[str, Any] | None) -> list[Any]:
    agora = time.monotonic()
    if (estado or {}).get("ligado") is not True:
        _MEXIDA.ultimas = {}
        return []
    for u in exp.ultimas_do_estado(estado):
        quando = agora - u.ha_ms / 1000
        chave = (u.canal, u.controle)
        antes = _MEXIDA.ultimas.get(chave)
        if antes is None or quando >= antes[0]:
            _MEXIDA.ultimas[chave] = (quando, u.efeito)
    _MEXIDA.ultimas = {k: v for k, v in _MEXIDA.ultimas.items() if agora - v[0] <= ULTIMAS_POR_S}
    ordem = sorted(_MEXIDA.ultimas.items(), key=lambda kv: -kv[1][0])
    return [exp.Ultima(canal, quem, max(0, round((agora - t) * 1000)), efeito)
            for (canal, quem), (t, efeito) in ordem[:exp.ULTIMAS_DA_FAIXA]]


def _trilhas_da_janela(estado: dict[str, Any] | None) -> dict[str, list[float]]:
    agora = time.monotonic()
    if agora - _MEXIDA.trilha_em < PASSO_DA_TRILHA_S:
        return _MEXIDA.trilhas
    _MEXIDA.trilha_em = agora
    janela_ms = PASSO_DA_TRILHA_S * 1000
    mais_perto: dict[str, float] = {}
    if (estado or {}).get("ligado") is True:
        for u in exp.ultimas_do_estado(estado):
            if u.ha_ms < janela_ms:
                v = exp.forca_da_escrita(u.ha_ms, janela_ms)
                mais_perto[u.canal] = max(v, mais_perto.get(u.canal, 0.0))
    for canal in exp.PALAVRA_DO_CANAL:
        pontos = _MEXIDA.trilhas.setdefault(canal, [])
        pontos.append(mais_perto.get(canal, 0.0))
        del pontos[:-exp.PONTOS_DA_TRILHA]
    return _MEXIDA.trilhas


def _blocos_dos_sentidos(manifesto: Any, estado: dict[str, Any] | None) -> dict[str, str]:
    das_opcoes = {o.id for o in manifesto.opcoes}
    blocos = {f"#mod-leitura-{ident}": exp.leitura_html(leitura)
              for ident, leitura in exp.leituras_do_estado(estado).items()
              if ident in das_opcoes}
    trilhas = _trilhas_da_janela(estado)
    for o in manifesto.opcoes:
        if o.tipo == "ligado" and o.canal:
            blocos[f"#mod-trilha-{o.id}"] = exp.trilha_html(trilhas.get(o.canal, ()))
    figuras = exp.figuras_do_painel(manifesto.opcoes,
                                    [a.cartao for a in getattr(manifesto, "acoes", ()) if a.cartao])
    if figuras:
        forcas, lados = exp.forcas_do_estado(estado), exp.lados_do_estado(estado)
        leituras = exp.leituras_do_estado(estado)
        da_luz = [o for o in manifesto.opcoes if figuras.get(o.id) == exp.SENTE
                  and o.canal in exp.CANAIS_DA_LUZ]
        if da_luz:
            ligadas = {o.canal for o in da_luz if o.id not in _MEXIDA.apagadas}
            blocos[f"#mod-figura-{da_luz[0].id}"] = exp.figura_da_luz(
                estado, _MEXIDA.tintas, "luz" in ligadas, "leds" in ligadas)
        for ident, lado in figuras.items():
            canal = next(o.canal for o in manifesto.opcoes if o.id == ident)
            if lado == exp.SENTE and canal in exp.CANAIS_DA_LUZ:
                continue
            ligada = ident not in _MEXIDA.apagadas
            blocos[f"#mod-figura-{ident}"] = (
                exp.figura_do_que_sente(canal, forcas.get(canal, 0.0) if ligada else 0.0,
                                        lados.get(canal) if ligada else None)
                if lado == exp.SENTE
                else exp.figura_do_que_escuta(canal, leituras.get(ident) if ligada else None))
        blocos["#mod-vibra-com"] = exp.vibra_com_html(_MEXIDA.mod, _MEXIDA.vibra_com)
    return blocos


def _uniqs_da_mesa(state: dict[str, Any] | None) -> list[str]:
    return list(dict.fromkeys(
        str(c.get("uniq") or "").strip() for c in (state or {}).get("controllers") or ()
        if isinstance(c, dict) and str(c.get("uniq") or "").strip()))


def _tintas_da_mesa(state: dict[str, Any] | None) -> dict[int, str]:
    from hefesto_dualsense4unix.app.actions.base import numero_do_controle
    from hefesto_dualsense4unix.interface.cartao_do_controle import cor_do_swatch

    tintas: dict[int, str] = {}
    for c in (state or {}).get("controllers") or ():
        rgb = cor_do_swatch(c) if isinstance(c, dict) and c.get("lightbar_on") is not False else None
        if rgb is not None and any(rgb):
            tintas.setdefault(numero_do_controle(c), "#%02X%02X%02X" % tuple(rgb))
    return tintas


def _fortes_da_mesa(state: dict[str, Any] | None) -> dict[int, str]:
    from hefesto_dualsense4unix.app.actions.base import numero_do_controle

    return {numero_do_controle(c): str(c.get("luz_forte_do_jogador") or "")
            for c in (state or {}).get("controllers") or () if isinstance(c, dict)}


def _vibra_com_da_mesa(state: dict[str, Any] | None) -> tuple[str, ...]:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
    from hefesto_dualsense4unix.profiles.formas_de_haptica import (
        VIBRA_COM_TUDO,
        vibra_com_valido,
    )

    uniqs = _uniqs_da_mesa(state)
    if not uniqs:
        return ()
    dos_controles = perfil.ativo_que_vale(perfil.nome_do_ativo(state)).get("controllers")
    dos_controles = dos_controles if isinstance(dos_controles, dict) else {}
    valores = []
    for uniq in uniqs:
        dele = dos_controles.get(norm_mac(uniq) or "") or dos_controles.get(uniq) or {}
        seu = dele.get("rumble") if isinstance(dele, dict) else None
        valores.append(vibra_com_valido(seu.get("vibra_com") if isinstance(seu, dict) else None)
                       or VIBRA_COM_TUDO)
    return tuple(dict.fromkeys(valores))


TTL_DO_AGORA_S = 0.5
METODO_DO_AGORA = "mods.agora"
METODO_DO_PARAR = "mods.parar_tudo"


class _Agora:
    def __init__(self) -> None:
        self._mod = ""
        self._ponte: Any = None
        self._estado: dict[str, Any] | None = None
        self._quando = float("-inf")
        self._em_curso = False
        self._trava = threading.Lock()

    def abrir(self, mod: str, ponte: Any) -> None:
        with self._trava:
            if mod != self._mod:
                self._estado = None
            self._mod, self._ponte, self._quando = mod, ponte, float("-inf")

    def esquecer(self) -> None:
        with self._trava:
            self._quando = float("-inf")

    def agora(self) -> dict[str, Any] | None:
        with self._trava:
            precisa = (bool(self._mod) and self._ponte is not None and not self._em_curso
                       and time.monotonic() - self._quando >= TTL_DO_AGORA_S)
            if precisa:
                self._em_curso = True
            mod, ponte, estado = self._mod, self._ponte, self._estado
        if precisa:
            fios.soltar("hefesto-agora", self._corpo,
                        mod, ponte)
        return estado

    def _corpo(self, mod: str, ponte: Any) -> None:
        try:
            self.ler(mod, ponte)
        finally:
            with self._trava:
                self._em_curso = False

    def ler(self, mod: str, ponte: Any) -> dict[str, Any] | None:
        try:
            resposta = ponte.resultado(METODO_DO_AGORA, mod=mod)
        except Exception:
            _LOG.debug("agora_da_extensao_sem_resposta", exc_info=True)
            resposta = None
        estado = resposta if isinstance(resposta, dict) and resposta.get("mod") == mod else None
        with self._trava:
            if mod == self._mod:
                self._estado, self._quando = estado, time.monotonic()
        return estado


_AGORA = _Agora()


def _lugares() -> Any:
    from hefesto_dualsense4unix.mods.instalador import Lugares

    return Lugares.do_xdg()


def _ler_as_instaladas() -> tuple[_Instalada, ...]:
    from hefesto_dualsense4unix.mods import tema
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        ler_estado,
        ler_registro,
    )
    from hefesto_dualsense4unix.mods.manifesto import ManifestoRecusadoError, ler_manifesto

    try:
        lg = _lugares()
        registro = ler_registro(lg.registro)
        vivo = ler_estado(lg.estado)
    except (InstalacaoRecusadaError, OSError):
        _LOG.debug("registro_das_extensoes_ilegivel", exc_info=True)
        return ()
    saida: list[_Instalada] = []
    for mod_id, entrada in sorted(registro.items()):
        try:
            manifesto = ler_manifesto(lg.codigo / mod_id, exigir_api=False)
        except (ManifestoRecusadoError, OSError):
            manifesto = None
        nota = tema.css_da_extensao(manifesto, lg).recusa_curta if manifesto is not None else ""
        do_mod = vivo.get(mod_id) or {}
        saida.append(_Instalada(entrada, manifesto, str(do_mod.get("estado") or ""), nota,
                                _porque_do_supervisor(do_mod), do_mod.get("recusas")))
    return tuple(saida)


TETO_DA_ULTIMA_LINHA = 160


def _porque_do_supervisor(do_mod: dict[str, Any]) -> str:
    motivo = str(do_mod.get("motivo") or "").strip()
    linha = " ".join(str(do_mod.get("ultima_linha") or "").split())
    if len(linha) > TETO_DA_ULTIMA_LINHA:
        linha = linha[: TETO_DA_ULTIMA_LINHA - 1] + "…"
    return " ".join(x for x in (motivo, f"«{linha}»" if linha else "") if x)


@contextlib.contextmanager
def _dizendo_a_recusa() -> Any:
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError

    try:
        yield
    except InstalacaoRecusadaError as exc:
        raise RuntimeError(exc.frase) from exc


@contextlib.contextmanager
def _marcando_a_recusa(mod_id: str) -> Any:
    palavra = [""]
    _MEXIDA.recusa_da_extensao.pop(mod_id, None)
    try:
        with _dizendo_a_recusa():
            yield palavra
    except RuntimeError as exc:
        if palavra[0]:
            _MEXIDA.recusa_da_extensao[mod_id] = (palavra[0], str(exc))
        raise


@contextlib.contextmanager
def _dizendo_na_linha(item: _Instalada, opcao_id: str) -> Any:
    try:
        with _dizendo_a_recusa():
            yield
    except RuntimeError as exc:
        _MEXIDA.recusa_do_importar = {_linha_do_importar(item, opcao_id): str(exc)}
        _montar_a_janela_da_extensao(item.entrada.id)
        raise


def _frases_do_sim(manifesto: Any, entrada: Any) -> list[str]:
    from hefesto_dualsense4unix.mods.instalador import aceitos_de
    from hefesto_dualsense4unix.mods.manifesto import o_que_a_permissao_deixa, pedidos_do_sim
    from hefesto_dualsense4unix.mods.supervisor import frase_do_pedido

    if manifesto is None:
        return [o_que_a_permissao_deixa(x, manifesto) for x in aceitos_de(entrada)]
    return [frase_do_pedido(x, manifesto) for x in pedidos_do_sim(manifesto)]


def _guardar_as_frases(mod_id: str, manifesto: Any, entrada: Any) -> None:
    _MEXIDA.frases[mod_id] = tuple(_frases_do_sim(manifesto, entrada))


def _frases_guardadas(manifesto: Any, entrada: Any) -> list[str]:
    from hefesto_dualsense4unix.mods.instalador import aceitos_de
    from hefesto_dualsense4unix.mods.manifesto import o_que_a_permissao_deixa, pedidos_do_sim

    if entrada.id in _MEXIDA.frases:
        return list(_MEXIDA.frases[entrada.id])
    pedidas = pedidos_do_sim(manifesto) if manifesto is not None else aceitos_de(entrada)
    return [o_que_a_permissao_deixa(x, manifesto) for x in pedidas]


def _a_dica_da_barrada(item: _Instalada) -> str:
    from hefesto_dualsense4unix.mods.porta import recusas_da_linha

    recusas = recusas_da_linha(item.recusas, time.time()) if item.entrada.ligada else None
    return exp.dica_da_barrada(recusas.total, recusas.ultima, recusas.em) if recusas else ""


def _extensao_de(item: _Instalada) -> Any:
    from hefesto_dualsense4unix.mods.instalador import aviso_por_ver

    e = item.entrada
    sem_atualizar = _o_que_barra_o_atualizar(e)
    menu = ""
    if _MEXIDA.menu == e.id and not _MEXIDA.menu_na_conf:
        aviso = aviso_por_ver(e, item.manifesto) if item.manifesto is not None else ""
        menu = exp.menu_html(
            e.id, [x for x in (aviso,) if x] + _frases_guardadas(item.manifesto, e)
            if _MEXIDA.permissoes == e.id else None, remover=_MEXIDA.remover == e.id,
            sem_atualizar=sem_atualizar, movimento=_MEXIDA.movimento.get(e.id, ("", "")))
    dica = item.manifesto.descricao if item.manifesto is not None else ""
    versao = e.versao
    esperando = getattr(e, "versao_esperando", "")
    if sem_atualizar:
        dica = sem_atualizar
    elif esperando:
        versao = f"{e.versao} · a {esperando} espera o «Atualizar»"
        dica = " ".join(x for x in (getattr(e, "motivo_da_espera", ""), dica) if x)
    ajustavel, configuracao = _o_que_a_engrenagem_abre(item.manifesto)
    if configuracao and _o_que_impede_a_configuracao(item):
        ajustavel = configuracao = False
    return exp.Extensao(
        chave=e.id, nome=e.nome, dica=dica, janela=JANELA_DA_EXTENSAO,
        versao=versao, selo=exp.SELO_DA_ORIGEM.get(e.origem, "Oficial"),
        recusa=_MEXIDA.recusa_da_extensao.get(e.id, ("", "")),
        ligada=e.ligada, menu=menu, processo=exp.processo_de(e.ligada, item.estado),
        barrada=_a_dica_da_barrada(item),
        porque=item.porque, pede=_o_que_pede(item), exige_o_sim=_exige_o_sim(item),
        espera=aviso_por_ver(e, item.manifesto) if item.manifesto is not None else "",
        atualizacao=_o_que_a_atualizacao_espera(item), ajustavel=ajustavel,
        abre_a_configuracao=configuracao, sem_atualizar=sem_atualizar,
        icone=(item.manifesto.icone or "") if item.manifesto is not None else "",
        cor=(item.manifesto.cor or "purple") if item.manifesto is not None else "purple")


def _o_que_barra_o_atualizar(entrada: Any) -> str:
    from hefesto_dualsense4unix.mods.manifesto import versao_do_hefesto

    recusou = getattr(entrada, "hefesto_da_recusa", "")
    if not getattr(entrada, "versao_esperando", "") or recusou != versao_do_hefesto():
        return ""
    return getattr(entrada, "motivo_da_espera", "") or "Este Hefesto recusa a versão nova."


def _exige_o_sim(item: _Instalada) -> bool:
    from hefesto_dualsense4unix.mods.instalador import aceitos_de, aviso_por_ver
    from hefesto_dualsense4unix.mods.manifesto import pedidos_do_sim, permissoes_novas

    e, m = item.entrada, item.manifesto
    if e.ligada or m is None:
        return False
    return bool(permissoes_novas(aceitos_de(e), list(pedidos_do_sim(m))) or aviso_por_ver(e, m))


def _o_que_a_engrenagem_abre(manifesto: Any) -> tuple[bool, bool]:
    from hefesto_dualsense4unix.mods.manifesto import configuracao_do_lancador, tem_o_que_ajustar

    if manifesto is None or tem_o_que_ajustar(manifesto):
        return True, False
    if "lancador" in manifesto.tipos and configuracao_do_lancador(manifesto):
        return True, True
    return False, False


def _o_que_a_atualizacao_espera(item: _Instalada) -> tuple[str, ...]:
    from hefesto_dualsense4unix.mods.instalador import o_que_a_atualizacao_espera

    if item.manifesto is None:
        return ()
    return tuple(o_que_a_atualizacao_espera(item.entrada, item.manifesto))


def _o_que_pede(item: _Instalada) -> str:
    from hefesto_dualsense4unix.mods.instalador import aceitos_de, aviso_por_ver
    from hefesto_dualsense4unix.mods.manifesto import pedidos_do_sim, permissoes_novas

    e, m = item.entrada, item.manifesto
    if e.ligada or m is None:
        return ""
    pedidas = tuple(sorted(pedidos_do_sim(m)))
    aviso = aviso_por_ver(e, m)
    if not (permissoes_novas(aceitos_de(e), list(pedidas)) or aviso) or (
            _MEXIDA.vistas.get(e.id) != (*pedidas, aviso)):
        return ""
    return " ".join([x for x in (aviso,) if x] + _frases_guardadas(m, e))


def _jogos_da_fila(lanc: desenho.Lancador) -> str:
    if not lanc.presente:
        return ""
    lida = _BIBLIOTECA_DA_FILA.fullmatch(lanc.jogos)
    conta = f"{lida[1]} {'jogo' if lida[1] == '1' else 'jogos'}" if lida else (
        lanc.jogos.replace("jogos instalados", "jogos").replace("jogo instalado", "jogo"))
    return conta if _CONTAGEM_DA_FILA.fullmatch(conta) else ""


_CONTAGEM_DA_FILA = re.compile(r"\d+ jogos?")
_BIBLIOTECA_DA_FILA = re.compile(r"\d+ jogos? na biblioteca · (\d+) instalados?")


def _fila_de(lancadores: list[desenho.Lancador],
             viraram: Sequence[tuple[str, str, str]] = (),
             outros: desenho.Lancador | None = None) -> list[Any]:
    cartoes = {x.chave for x in lancadores}
    return [exp.Fila(chave=x.chave, nome=x.nome, jogos=_jogos_da_fila(x), achado=x.presente,
                     configurar=JANELA_DO_LANCADOR,
                     fora_do_pino=(_o_aviso_da_steam_em_caixa() or x.fora_do_pino)
                     if x.chave == desenho.STEAM else x.fora_do_pino)
            for x in lancadores] + [
        exp.Fila(chave=chave, nome=nome, jogos="", achado=False,
                 configurar=JANELA_DO_LANCADOR, virou=endereco)
        for chave, nome, endereco in viraram if chave not in cartoes] + [
        exp.Fila(chave=x.chave, nome=x.nome, jogos="", achado=False,
                 configurar=JANELA_DO_LANCADOR, fora_do_pino=x.fora_do_pino, avulsa=True)
        for x in (outros,) if x is not None]


def _com_as_extensoes(carga: dict[str, Any], lancadores: list[desenho.Lancador],
                      viraram: Sequence[tuple[str, str, str]] = (),
                      outros: desenho.Lancador | None = None) -> dict[str, Any]:
    instaladas = REGISTRO.ler()
    for id_ in set(_MEXIDA.recusa_da_extensao) - {i.entrada.id for i in instaladas}:
        del _MEXIDA.recusa_da_extensao[id_]
    carga["mesa"][CAMPO_DA_CONTA] = exp.conta_das_extensoes(len(instaladas))
    carga["mesa"][exp.CAMPO_DA_BARRA_FORA] = ""
    carga["mesa"][exp.CAMPO_DA_RESPOSTA] = ""
    blocos = carga["blocos"]
    blocos[".ext-lista"] = exp.extensoes_html([_extensao_de(i) for i in instaladas])
    vitrine = _a_vitrine()
    vitrine.pedir_a_busca()
    na_vitrine = vitrine.para_instalar({i.entrada.id for i in instaladas})
    carga["mesa"][exp.CAMPO_DA_CONTA_DA_VITRINE] = exp.conta_da_vitrine(len(na_vitrine))
    blocos[f"#{exp.ID_DA_LISTA_DA_VITRINE}"] = exp.vitrine_html(
        [_vitrinado_de(e) for e in na_vitrine])
    blocos[".lanc-fila"] = exp.fila_com_novo_html(_fila_de(lancadores, viraram, outros))
    blocos["#ext-instalar"] = exp.instalar_html(*_MEXIDA.recusa_do_instalar)
    _seguir_o_meu_css(instaladas)
    janelas = (("#lanc-janela", _MEXIDA.html_conf), ("#imp-janela", _MEXIDA.html_imp),
               ("#lanc-escolha", _ESCOLHA.miolo_novo), ("#sim-janela", _MEXIDA.html_sim),
               (f"#{exp.ID_DA_JANELA_DO_DIARIO}", _MEXIDA.html_dia))
    for seletor, miolo in janelas:
        if miolo:
            blocos[seletor] = miolo
    if _MEXIDA.html_mod and _MEXIDA.atalho and _o_atalho_no_tique(_AGORA.agora()):
        _montar_a_janela_da_extensao(_MEXIDA.mod)
    if _MEXIDA.html_mod and _MEXIDA.agora:
        do_mod = next((i for i in instaladas if i.entrada.id == _MEXIDA.mod), None)
        estado = _AGORA.agora()
        vivo = _vivo_da_janela(do_mod.manifesto if do_mod else None, estado)
        blocos["#mod-agora"] = exp.agora_html(
            _MEXIDA.agora, estado,
            processo=exp.processo_de(do_mod.entrada.ligada, do_mod.estado) if do_mod else "",
            porque=do_mod.porque if do_mod else "", ligas=_MEXIDA.ligas, vivo=vivo,
            mod=_MEXIDA.mod, ultimas=_ultimas_da_janela(estado), agora_em=_MEXIDA.agora_em)
    carga = _com_os_aparelhos(carga)
    _redesenhar_se_mudou(instaladas)
    carga["blocos"] = {**_MEXIDA.pintura.blocos(_MEXIDA.html_mod), **carga["blocos"]}
    return carga


def _id_do_clique(o: dict[str, Any], gesto_: str) -> str:
    mod_id = str(o.get("v") or "").strip()
    if not mod_id:
        _LOG.warning("%s: clique sem `data-v`", gesto_)
        raise ValueError("O clique não disse de qual extensão se trata. Nada foi alterado.")
    return mod_id


def _a_instalada_ou_nada(mod_id: str) -> _Instalada | None:
    REGISTRO.esquecer()
    return next((i for i in REGISTRO.ler() if i.entrada.id == mod_id), None)


def _a_instalada(mod_id: str) -> _Instalada:
    item = _a_instalada_ou_nada(mod_id)
    if item is None:
        raise RuntimeError(f"«{mod_id}» não está instalada.")
    return item


def _valor_na_tela(valor: Any) -> Any:
    return int(valor) if isinstance(valor, float) and valor == int(valor) else valor


def _na_amostra(opcao: Any, valor: Any) -> Any:
    from hefesto_dualsense4unix.mods.manifesto import COR_DO_JOGADOR

    if opcao.tipo == "cor" and valor == COR_DO_JOGADOR:
        return exp.cor_do_jogador_na_amostra(_MEXIDA.fortes)
    return valor


def _jogos_com_perfil(de_lancador: Sequence[Any] | None = None) -> tuple[tuple[str, str], ...]:
    from hefesto_dualsense4unix.profiles.loader import load_all_profiles

    try:
        perfis = list(load_all_profiles())
    except Exception:
        _LOG.debug("perfis_ilegiveis_para_a_lista_de_jogos", exc_info=True)
        return ()
    achados: dict[str, str] = {}
    if de_lancador is None:
        de_lancador = _jogos_de_lancador_com_regra()
    for perfil_ in perfis:
        for chave in _chaves_do_perfil(perfil_, de_lancador):
            achados.setdefault(chave, perfil_.name)
    return tuple(sorted(achados.items(), key=lambda par: (par[1].casefold(), par[0])))


def _chaves_do_perfil(perfil_: Any, de_lancador: Sequence[Any]) -> list[str]:
    from hefesto_dualsense4unix.profiles.loader import jogo_do_perfil
    from hefesto_dualsense4unix.profiles.schema import MatchCriteria
    from hefesto_dualsense4unix.profiles.steam_app import steam_appid_from_wm_class

    if not isinstance(perfil_.match, MatchCriteria):
        return []
    chaves = [f"steam_app_{appid}" for appid in map(steam_appid_from_wm_class,
                                                    perfil_.match.window_class)
              if appid is not None]
    chave = jogo_do_perfil(perfil_, de_lancador)
    return [*chaves, chave] if chave else chaves


def _jogos_de_lancador_com_regra() -> list[Any]:
    from hefesto_dualsense4unix.integrations import jogos_locais

    try:
        return [j for j in jogos_locais.jogos_com_regra() if j.jogo]
    except Exception:
        _LOG.debug("caderno_ilegivel_para_a_lista_de_jogos", exc_info=True)
        return []


def _seguir_o_meu_css(instaladas: Sequence[_Instalada]) -> None:
    if not (_MEXIDA.html_mod and _MEXIDA.mod):
        return
    item = next((i for i in instaladas if i.entrada.id == _MEXIDA.mod), None)
    if item is not None and item.manifesto is not None and (
            item.nota_do_css != _MEXIDA.nota_do_css or _pinta(item) != _MEXIDA.pinta):
        with em_fundo.etapa("janela"):
            _montar_a_janela_da_extensao(_MEXIDA.mod, item)


def _pinta(item: _Instalada) -> bool:
    return bool(item.entrada.ligada) and "tema" in item.entrada.permissoes_aceitas


def _notas_do_tema(manifesto: Any, mod_id: str) -> dict[str, str]:
    from hefesto_dualsense4unix.mods import tema

    if "tema" not in manifesto.tipos or not manifesto.tema:
        return {}
    casa = tema.tema_da_casa(_lugares())
    if casa.de != mod_id:
        return {}
    pares = ((manifesto.tema.get(tema.CHAVE_DA_OPCAO_DA_COR), casa.recusa),
             (manifesto.tema.get(tema.CHAVE_DO_DESTAQUE), casa.recusa_do_destaque))
    return {str(opcao): frase for opcao, frase in pares if opcao and frase}


def _retrato_do_tema(manifesto: Any) -> Any:
    return _retrato_da_janela(manifesto, pinta=True)


def _retrato_da_janela(manifesto: Any, pinta: bool) -> Any:
    from hefesto_dualsense4unix.mods import retrato_do_tema

    if "tema" not in manifesto.tipos or not manifesto.tema:
        return None
    return retrato_do_tema.retratar(manifesto, _lugares(), pinta=pinta)


def _com_um_censo_so(montar: Callable[..., None]) -> Callable[..., None]:

    def montar_com_um_censo(*args: Any, **kwargs: Any) -> None:
        from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

        with censo.uma_leitura_das_chaves_de_janela():
            montar(*args, **kwargs)

    return montar_com_um_censo


@_com_um_censo_so
def _montar_a_janela_da_extensao(mod_id: str, item: _Instalada | None = None) -> None:
    """O miolo da janela de opções: o valor guardado de cada opção. A extensão de tema ganha a
    janela do tema (``desenho_da_janela_do_tema``), com toda opção que tem papel no bloco."""
    from hefesto_dualsense4unix.mods import opcoes

    item = item or _a_instalada(mod_id)
    manifesto = item.manifesto
    if manifesto is None:
        raise RuntimeError("O manifesto desta extensão não pôde ser lido. Nada foi alterado.")
    _MEXIDA.pinta = _pinta(item)
    retrato = _retrato_da_janela(manifesto, _MEXIDA.pinta)
    guardados = opcoes.ler(manifesto, _lugares())
    _MEXIDA.agora, _MEXIDA.agora_em = tuple(manifesto.agora), manifesto.agora_em
    estado = _estado_da_janela(manifesto)
    proprios = _o_jogo_da_janela_lido(manifesto, retrato)
    valores = {**guardados, **proprios}
    jogos = _jogos_com_perfil() if any(x.tipo == "jogos" for x in manifesto.opcoes) else ()
    nota = _MEXIDA.nota_do_css = item.nota_do_css
    notas = {**_notas_do_tema(manifesto, mod_id), **_MEXIDA.recusa_do_importar}
    vivas = _MEXIDA.vivas = _o_que_muda_a_janela(manifesto, estado)
    _MEXIDA.opcoes_vistas = _as_opcoes_no_disco(mod_id)
    presentes, jogo, memoria, nativo, _lidos = vivas
    valores = {**valores, **{x.id: memoria if x.tipo == "memoria" else nativo
                             for x in manifesto.opcoes if x.tipo in opcoes.CHAVES_DO_JOGO}}
    aparecem = opcoes.aparecem(manifesto, valores, presentes)
    linhas = [exp.OpcaoDaJanela(
        mod=mod_id, id=x.id, rotulo=x.rotulo, tipo=x.tipo,
        valor=_valor_na_tela(_na_amostra(x, valores[x.id])),
        escolhas=tuple(x.gestos) if x.tipo == "atalho" else opcoes.escolhas_de(
            manifesto, x, valores, _publicadas(manifesto, x, estado)),
        grupo=x.grupo or "",
        minimo=x.minimo or 0,
        maximo=x.maximo or 0, passo=x.passo or 1,
        jogos=(_jogos_marcados(valores[x.id]) if x.so_os_marcados else jogos)
        if x.tipo == "jogos" else (),
        nota=notas.get(x.id) or (nota if x.tipo == "css" else ""),
        formas=_formas_da_opcao(manifesto, x, valores),
        botoes=x.botoes_da_janela if x.tipo == "por_botao" else tuple(x.botoes),
        modo=_o_modo_de(manifesto, valores) if x.tipo == "livre" else "",
        dica=x.dica or "", unidade=x.unidade or "", zero=x.zero or "",
        degraus=x.degraus or 0,
        pede=_MEXIDA.aviso_da_memoria[2] if _MEXIDA.aviso_da_memoria[:2] == (mod_id, jogo)
        and x.tipo == "memoria" else "",
        cartao=x.cartao or "", canal=x.canal or "", marca=x.marca or "",
        desligada=x.desligada or "",
        do_jogo=_MEXIDA.jogo[1] if _tem_o_proprio(manifesto, x, proprios) else "",
        no_padrao=_dito_na_tela(x, guardados[x.id]) if _tem_o_proprio(manifesto, x, proprios)
        else "", lugar=x.lugar or "", fora_de_uso=x.fora_de_uso(valores),
        preparando=bool((estado or {}).get("preparando")) and manifesto.prepara_de_novo_com(x.id),
        **_pecas_da_linha(manifesto, x, valores, mod_id))
        for x in manifesto.opcoes
        if (x.id in aparecem or retrato is not None) and x.id != manifesto.chave
        and (x.tipo != "memoria" or jogo)
        and (x.tipo != "nativo" or (retrato is None and bool(_appid_da_chave(jogo))))]
    chave = bool(guardados[manifesto.chave]) if manifesto.chave else None
    _MEXIDA.apagadas = frozenset(o.id for o in linhas if o.tipo == "ligado" and not o.valor)
    _MEXIDA.mao = _mao_da_janela(manifesto, valores)
    _MEXIDA.desligada = chave is False
    _MEXIDA.mod = mod_id
    _VIVA.com_o_modo(mod_id, _o_modo_de(manifesto, valores) or None)
    _MEXIDA.ligas = _ligas_de(manifesto, mod_id, valores)
    if retrato is not None:
        _MEXIDA.html_mod = dtema.janela_do_tema_html(
            manifesto.nome, linhas, retrato, mod=mod_id, aba=_MEXIDA.aba, aparecem=aparecem,
            parar=exp.chave_da_extensao_html(mod_id, chave, _dica_da_chave(manifesto))
            if chave is not None else "")
        return
    _MEXIDA.html_mod = exp.modificacao_miolo_html(
        manifesto.nome, linhas, mod=mod_id, agora=_MEXIDA.agora, ligas=_MEXIDA.ligas,
        estado=estado, parar_tudo=manifesto.parar_tudo, chave=chave,
        aba=_MEXIDA.aba, processo=exp.processo_de(item.entrada.ligada, item.estado),
        porque=item.porque, em_abas=bool(manifesto.tema),
        pagina=_pagina_da_janela(manifesto, mod_id),
        vivo=_vivo_da_janela(manifesto, estado), abas=tuple(manifesto.abas),
        vereditos=_MEXIDA.vereditos, ultimas=_ultimas_da_janela(estado),
        espera_o_sim=_o_que_a_atualizacao_espera(item), jogo=_MEXIDA.jogo[1],
        vibra_com=_MEXIDA.vibra_com, tintas=_MEXIDA.tintas,
        selos=any(x.tipo == "nativo" for x in manifesto.opcoes),
        fora_de_cena=jogo != _o_jogo_em_cena(), **_pecas_da_janela(manifesto, mod_id))


def _donos_do_conjunto(manifesto: Any, escolha_id: str) -> list[Any]:
    return [x for x in manifesto.opcoes if x.tipo == "botao_acao" and x.conjuntos == escolha_id]


def _tem_o_proprio(manifesto: Any, opcao: Any, proprios: dict[str, Any]) -> bool:
    return opcao.id in proprios or any(
        x.id in proprios for x in _donos_do_conjunto(manifesto, opcao.id))


def _mao_da_janela(manifesto: Any, valores: dict[str, Any]) -> str:
    if manifesto.mao is None:
        return ""
    return str(valores.get(manifesto.mao) or "").casefold()


def _gravadas(valor: Any) -> list[str]:
    mapas = [valor] if not isinstance(valor, dict) else (
        [v for v in valor.values() if isinstance(v, dict)] or [valor])
    return [t for m in mapas if isinstance(m, dict) for t in m.values()
            if isinstance(t, str) and t.startswith("KEY_")]


def _acoes_da_linha(opcao: Any, valor: Any) -> tuple[tuple[str, tuple[tuple[str, str], ...]], ...]:
    from hefesto_dualsense4unix.core import acessivel

    gravadas = _gravadas(valor) if opcao.outra_tecla else []
    return tuple((grupo, tuple((t, acessivel.rotulo_da_acao(t)) for t in lista))
                 for grupo, lista in acessivel.acoes_da_grade(opcao.acoes_da_extensao, gravadas))


def _pecas_da_linha(manifesto: Any, x: Any, valores: dict[str, Any], mod_id: str) -> dict[str, Any]:
    from hefesto_dualsense4unix.mods import manifesto as mf
    from hefesto_dualsense4unix.mods import opcoes

    pecas: dict[str, Any] = {"mao": _mao_da_janela(manifesto, valores),  # (noqa-acento)
                             "entradas": tuple(x.entradas),
                             "entradas_juntas": x.entradas_juntas, "forma": x.forma or "",
                             "teto": x.teto or "", "nunca_acima": x.nunca_acima_de or "",
                             "nunca_abaixo": x.nunca_abaixo_de or "",
                             "mostra_o_maximo": x.mostra_o_maximo}
    if x.tipo == "curva":
        pecas.update(partes=tuple((p, getattr(x, p)) for p in ("eixo", *mf.PAPEIS_DA_CURVA)),
                     ritmos=tuple((n, tuple(r.items())) for n, r in x.ritmos.items()))
    if x.tipo == "botao_acao":
        pecas.update(acoes=_acoes_da_linha(x, valores[x.id]), outra_tecla=x.outra_tecla,
                     conjunto=str(valores.get(x.conjuntos) or "") if x.conjuntos else "",
                     da_chave=x.da_chave or "",
                     esperando=_MEXIDA.tecla[2] if _MEXIDA.tecla[:2] == (mod_id, x.id) else "",
                     vista=_MEXIDA.vista[1] if _MEXIDA.vista[0] == mod_id else "",
                     escolhido=_MEXIDA.botao[2] if _MEXIDA.botao[:2] == (mod_id, x.id) else "")
    if x.tipo == "atalho":
        pecas.update(so_o_longo=tuple(sorted(x.botoes_so_do_longo)),
                     esperando="botao" if _MEXIDA.atalho[:2] == (mod_id, x.id) else "",
                     sem_atalho=_sem_atalho_no_modo())
    if x.tipo == "jogos" and x.so_os_marcados:
        pecas.update(so_os_marcados=True, em_cena=_o_jogo_em_cena(),
                     jogo_da_janela=_MEXIDA.jogo[0],
                     candidatos=tuple(c for c in _jogos_do_censo()
                                      if c[0] not in set(valores[x.id])),
                     mostrados=_os_valores_de_cada_jogo(manifesto, x, valores[x.id]))
    donos = _donos_do_conjunto(manifesto, x.id)
    if donos:
        pecas["mudados"] = tuple(c for c in x.escolhas if any(
            opcoes.conjunto_mudado(d, valores[d.id], c) for d in donos))
    return pecas


def _o_modo_do_servico(state: dict[str, Any] | None) -> str:
    if not state:
        return ""
    try:
        from . import a01_jogar

        return str(a01_jogar._estado_da_tela(state).get("modo-aceso") or "")
    except Exception:
        _LOG.debug("modo_do_servico_ilegivel", exc_info=True)
        return ""


def _sem_atalho_no_modo() -> str:
    from hefesto_dualsense4unix.core import modos

    nativo = modos.POR_SERVICO[modos.NO_SERVICO_NATIVO]
    return f"No Modo {nativo.rotulo} não há atalhos" if _MEXIDA.modo == nativo.chave else ""


def _jogos_do_censo() -> tuple[tuple[str, str], ...]:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import chave_de_jogo_do
    from hefesto_dualsense4unix.integrations.jogos_locais import jogo_local_do_lancador
    from hefesto_dualsense4unix.mods.manifesto import CHAVE_DE_JOGO

    try:
        do_censo = censo.jogos_com_chave_de_janela()
    except Exception:
        _LOG.debug("censo_ilegivel_para_a_lista_de_jogos", exc_info=True)
        do_censo = []
    locais = [jogo_local_do_lancador(lancador, jogo) for lancador, jogo in do_censo]
    achados = dict(_jogos_com_perfil([j for j in locais if j is not None and j.jogo]))
    for _lancador, jogo in do_censo:
        chave = chave_de_jogo_do(jogo) or (jogo.chave if CHAVE_DE_JOGO.match(jogo.chave) else (
            f"steam_app_{jogo.appid_da_steam}" if jogo.appid_da_steam else ""))
        if chave and CHAVE_DE_JOGO.match(chave):
            achados.setdefault(chave, jogo.nome)
    return tuple(sorted(achados.items(), key=lambda par: (par[1].casefold(), par[0])))


def _jogos_marcados(marcados: Any) -> tuple[tuple[str, str], ...]:
    nomes = dict(_jogos_do_censo()) if marcados else {}
    return tuple((c, nomes.get(c, c)) for c in (marcados or ()) if isinstance(c, str))


def _os_valores_de_cada_jogo(manifesto: Any, opcao: Any, marcados: Any
                             ) -> tuple[tuple[str, str], ...]:
    from hefesto_dualsense4unix.mods import opcoes

    mostrada = next((x for x in manifesto.opcoes if x.id == opcao.mostra), None)
    if mostrada is None:
        return ()
    return tuple((c, _dito_na_tela(mostrada, opcoes.ler(manifesto, _lugares(), c)[mostrada.id]))
                 for c in (marcados or ()) if isinstance(c, str))


def _o_jogo_em_cena() -> str:
    jogo = (_AGORA.agora() or {}).get("jogo")
    return jogo if isinstance(jogo, str) else ""


def _o_perfil_ativo() -> str:
    if _MEXIDA.perfil_ativo is None:
        _MEXIDA.perfil_ativo = perfil.nome_do_ativo()
    return _MEXIDA.perfil_ativo


def _o_jogo_do_perfil(nome: str) -> str:
    from hefesto_dualsense4unix.profiles.loader import load_all_profiles

    if not nome:
        return ""
    try:
        dele = next((x for x in load_all_profiles() if x.name == nome), None)
    except Exception:
        _LOG.debug("perfis_ilegiveis_para_o_jogo_da_janela", exc_info=True)
        return ""
    return next(iter(_chaves_do_perfil(dele, _jogos_de_lancador_com_regra())), "") if dele else ""


def _o_jogo_da_janela_lido(manifesto: Any, retrato: Any) -> dict[str, Any]:
    from hefesto_dualsense4unix.mods import opcoes

    nome = _MEXIDA.perfil_da_janela = _o_perfil_ativo()
    por_jogo = retrato is None and any(opcoes.vale_por_jogo(manifesto, x)
                                       or x.tipo in opcoes.CHAVES_DO_JOGO for x in manifesto.opcoes)
    chave = _o_jogo_do_perfil(nome) if por_jogo else ""
    _MEXIDA.jogo = (chave, nome) if chave else ("", "")
    return opcoes.do_jogo(manifesto, chave, _lugares()) if chave else {}


def _dito_na_tela(opcao: Any, valor: Any) -> str:
    if opcao.tipo == "ligado":
        return "Ligado" if valor else "Desligado"
    return str(exp.numero_do_deslizante(
        _valor_na_tela(valor), opcao.unidade or "", opcao.zero or "", opcao.degraus or 0,
        opcao.minimo or 0, opcao.maximo or 0))


def _o_jogo_da_janela(item: _Instalada) -> str:
    return _MEXIDA.jogo[0] if _MEXIDA.mod == item.entrada.id else ""


@gesto("07-lancadores.html", exp.GESTO_DO_VIBRA_COM, grava="rumble_motores_set")
def vibra_com_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    from hefesto_dualsense4unix.app.ipc_bridge import erro_sem_resposta
    from hefesto_dualsense4unix.profiles.formas_de_haptica import VIBRA_COM

    mod_id, escolha = _partes_do_clique(o, exp.GESTO_DO_VIBRA_COM, 2)
    if escolha not in VIBRA_COM:
        raise RuntimeError(f"{escolha!r} não é uma escolha de «Vibra com». Nada foi alterado.")
    state = getattr(ctx, "state", None)
    uniqs = _uniqs_da_mesa(state)
    if not uniqs:
        raise RuntimeError("Nenhum controle conectado. Nada foi gravado.")
    valem = []
    for uniq in uniqs:
        ok, corpo = p.rumble_motores_set(vibra_com=escolha, uniq=uniq)
        if not ok:
            raise erro_sem_resposta()
        resposta = corpo if isinstance(corpo, dict) else {}
        if str(resposta.get("status") or "") != "ok":
            raise RuntimeError(str(resposta.get("motivo")
                                   or "O Hefesto não gravou «Vibra com». Tente de novo."))
        valem.append(str(resposta.get("vibra_com") or escolha))
    _MEXIDA.vibra_com = tuple(dict.fromkeys(valem))
    _montar_a_janela_da_extensao(mod_id)
    return _a_pintura_agora(ctx)


@gesto("07-lancadores.html", exp.GESTO_AO_PADRAO, grava="_ao_padrao_da_opcao")
def opcao_ao_padrao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    mod_id, opcao_id = _partes_do_clique(o, exp.GESTO_AO_PADRAO, 2)
    item = _a_instalada(mod_id)
    jogo = _o_jogo_da_janela(item)
    if item.manifesto is None or not jogo:
        raise RuntimeError("O perfil em uso não tem jogo. Nada foi alterado.")
    _ao_padrao_da_opcao(item, opcao_id, jogo)
    _montar_a_janela_da_extensao(mod_id)
    return _a_pintura_agora(ctx)


def _ao_padrao_da_opcao(item: _Instalada, opcao_id: str, jogo: str) -> None:
    from hefesto_dualsense4unix.mods import opcoes
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError

    try:
        for alvo in (opcao_id, *(x.id for x in _donos_do_conjunto(item.manifesto, opcao_id))):
            opcoes.ao_padrao(item.manifesto, alvo, jogo, _lugares())
    except InstalacaoRecusadaError as exc:
        raise RuntimeError(f"{exc.frase} Nada foi alterado.") from exc


@gesto("07-lancadores.html", exp.GESTO_DA_TECLA, grava="_guardar_a_opcao_da_modificacao")
def gravar_tecla_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """«Outra tecla…»: o clique põe o campo do botão à espera (de novo, desiste); a tecla que a
    janela leu (``tecla``, o ``KeyboardEvent.code``) vira a ``KEY_*`` da tabela única e grava no
    botão, no conjunto aceso e no jogo do «Para», se o teclado virtual a emite."""
    from hefesto_dualsense4unix.core import acessivel
    from hefesto_dualsense4unix.core.acoes_de_botao import tecla_do_codigo
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError

    _MEXIDA.armada = ()
    _MEXIDA.recusa_do_importar = {}
    mod_id, opcao_id, botao = _partes_do_clique(o, exp.GESTO_DA_TECLA, 3)
    item = _a_instalada(mod_id)
    opcao = next((x for x in (item.manifesto.opcoes if item.manifesto else ())
                  if x.id == opcao_id and x.tipo == "botao_acao" and x.outra_tecla), None)
    if opcao is None:
        raise RuntimeError("Esta extensão não grava tecla nessa opção. Nada foi guardado.")
    _MEXIDA.aba = opcao.grupo or ""
    esperava = _MEXIDA.tecla == (mod_id, opcao_id, botao)
    codigo = str(o.get("tecla") or "")
    if str(o.get("evento") or "") != "change" or not codigo:
        _MEXIDA.tecla = () if esperava else (mod_id, opcao_id, botao)
        _montar_a_janela_da_extensao(mod_id)
        return _a_pintura_agora(ctx)
    _MEXIDA.tecla = ()
    if not esperava:
        raise RuntimeError("O campo não esperava tecla. Nada foi guardado.")
    tecla = tecla_do_codigo(codigo)
    with _dizendo_na_linha(item, opcao_id):
        if tecla is None or not acessivel.acao_aceita(tecla):
            raise InstalacaoRecusadaError(
                f"A tecla «{codigo}» o teclado virtual não emite. Nada foi guardado.")
        valor = _botao_acao_com(item, opcao, botao, tecla)
    _guardar_a_opcao_da_modificacao(item, {opcao_id: _validada(opcao, valor, item)})
    _montar_a_janela_da_extensao(mod_id)
    return _a_pintura_agora(ctx)


PRAZO_DO_ATALHO_S = 10.0


def _apertados_de(estado: dict[str, Any] | None) -> dict[int, frozenset[str]]:
    vivo = (estado or {}).get("ao_vivo")
    controles = vivo.get("controles") if isinstance(vivo, dict) else None
    return {n: frozenset(b for b in (c.get("apertados") or ()) if isinstance(b, str))
            for n, c in enumerate(controles or ()) if isinstance(c, dict)}


@gesto("07-lancadores.html", exp.GESTO_DO_ATALHO,
       grava="o tique seguinte grava o botão que desce no opcoes.json da extensão")
def gravar_atalho_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """O glifo do atalho: o clique põe o campo à espera do primeiro botão que desce depois, em
    qualquer controle (o que já estava apertado não conta); o clique de novo desiste."""
    _MEXIDA.armada = ()
    _MEXIDA.recusa_do_importar = {}
    mod_id, opcao_id = _partes_do_clique(o, exp.GESTO_DO_ATALHO, 2)
    item = _a_instalada(mod_id)
    opcao = next((x for x in (item.manifesto.opcoes if item.manifesto else ())
                  if x.id == opcao_id and x.tipo == "atalho"), None)
    if opcao is None:
        raise RuntimeError("Esta extensão não tem esse atalho. Nada foi alterado.")
    _MEXIDA.aba = opcao.grupo or ""
    if _MEXIDA.atalho[:2] == (mod_id, opcao_id) or _sem_atalho_no_modo():
        _MEXIDA.atalho = ()
    else:
        _MEXIDA.atalho = (mod_id, opcao_id, time.monotonic(), _apertados_de(_AGORA.agora()))
    _montar_a_janela_da_extensao(mod_id)
    return _a_pintura_agora(ctx)


def _o_atalho_no_tique(estado: dict[str, Any] | None) -> bool:
    mod_id, opcao_id, desde, antes = _MEXIDA.atalho
    if time.monotonic() - desde > PRAZO_DO_ATALHO_S or _sem_atalho_no_modo():
        _MEXIDA.atalho = ()
        return True
    agora = _apertados_de(estado)
    descidos = [b for n, botoes in agora.items()
                for b in sorted(botoes - antes.get(n, frozenset()))]
    _MEXIDA.atalho = (mod_id, opcao_id, desde,
                      {n: botoes & agora.get(n, frozenset()) for n, botoes in antes.items()})
    if not descidos:
        return False
    _MEXIDA.atalho = ()
    item = _a_instalada_ou_nada(mod_id)
    opcao = next((x for x in (item.manifesto.opcoes if item and item.manifesto else ())
                  if x.id == opcao_id), None)
    if item is None or opcao is None:
        return True
    try:
        _gravar_o_atalho(item, opcao, descidos[0])
    except RuntimeError as exc:
        _MEXIDA.recusa_do_importar = {opcao_id: str(exc)}
    return True


def _o_botao_ja_faz(item: _Instalada, botao: str) -> str:
    from hefesto_dualsense4unix.core import acessivel
    from hefesto_dualsense4unix.core.acoes_de_botao import TOKEN_NADA

    manifesto = item.manifesto
    valores = {x.id: _valor_na_janela(item, x) for x in manifesto.opcoes}
    mao = _mao_da_janela(manifesto, valores)
    for grade in (x for x in manifesto.opcoes if x.tipo == "botao_acao"):
        if grade.da_chave and valores.get(grade.da_chave) is not True:
            continue
        mapa = valores[grade.id]
        if grade.conjuntos:
            mapa = mapa.get(str(valores.get(grade.conjuntos)), {})
        for declarado, token in mapa.items():
            if token != TOKEN_NADA and exp.no_lado_da_mao(declarado, mao) == botao:
                return acessivel.rotulo_da_acao(token)
    return ""


def _gravar_o_atalho(item: _Instalada, opcao: Any, botao: str) -> None:
    from hefesto_dualsense4unix.mods.manifesto import APERTO_LONGO, botao_do_atalho

    nome = exp.nome_do_botao(botao)
    if not botao_do_atalho(botao):
        raise RuntimeError("O analógico não vira atalho. Nada foi guardado.")
    faz = _o_botao_ja_faz(item, botao)
    if faz:
        raise RuntimeError(f"«{nome}» já faz «{faz}» nos botões. Nada foi guardado.")
    gesto_ = (APERTO_LONGO if botao in opcao.botoes_so_do_longo
              else _valor_na_janela(item, opcao).get("gesto"))
    _guardar_a_opcao_da_modificacao(item, {opcao.id: _validada(
        opcao, {"botoes": [botao], "gesto": gesto_}, item)})


@gesto("07-lancadores.html", exp.GESTO_DE_ACRESCENTAR, grava="_guardar_a_opcao_da_modificacao")
def acrescentar_jogo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    """A busca da lista dos jogos escolhidos: o jogo escolhido (pelo nome ou pela chave), dos
    lançadores desta máquina, entra marcado no fim da lista."""
    if str(o.get("evento") or "") != "change":
        return None
    _MEXIDA.armada = ()
    mod_id, opcao_id = _partes_do_clique(o, exp.GESTO_DE_ACRESCENTAR, 2)
    item = _a_instalada(mod_id)
    opcao = next((x for x in (item.manifesto.opcoes if item.manifesto else ())
                  if x.id == opcao_id and x.tipo == "jogos" and x.so_os_marcados), None)
    if opcao is None:
        raise RuntimeError("Esta extensão não tem essa lista de jogos. Nada foi guardado.")
    texto = str(o.get("valor") or "").strip().casefold()
    chave = next((c for c, nome in _jogos_do_censo() if texto in (c.casefold(),
                                                                   nome.casefold())), None)
    if chave is None:
        raise RuntimeError("Esse jogo não está nos lançadores desta máquina. Nada foi guardado.")
    _MEXIDA.aba = opcao.grupo or ""
    marcados = list(_valor_na_janela(item, opcao))
    _guardar_a_opcao_da_modificacao(item, {opcao_id: _validada(
        opcao, [*marcados, chave] if chave not in marcados else marcados, item)})
    _montar_a_janela_da_extensao(mod_id)
    return _a_pintura_agora(ctx)


@gesto("07-lancadores.html", exp.GESTO_DE_FABRICA, grava="_guardar_a_opcao_da_modificacao")
def conjunto_de_fabrica(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """O ↺ «Voltar ao de fábrica» da linha do conjunto: os botões gravados do conjunto aceso, em
    toda grade dele, voltam ao de fábrica (no padrão, ou no jogo do «Para»)."""
    from hefesto_dualsense4unix.mods import opcoes

    _MEXIDA.armada = ()
    _MEXIDA.tecla = ()
    mod_id, escolha_id, conjunto = _partes_do_clique(o, exp.GESTO_DE_FABRICA, 3)
    item = _a_instalada(mod_id)
    donos = _donos_do_conjunto(item.manifesto, escolha_id) if item.manifesto else []
    if not donos or conjunto not in donos[0].escolhas_dos_conjuntos:
        raise RuntimeError("Esse conjunto não existe nesta extensão. Nada foi alterado.")
    _MEXIDA.aba = donos[0].grupo or ""
    _guardar_a_opcao_da_modificacao(item, {
        x.id: opcoes.com_o_conjunto_de_fabrica(x, _valor_na_janela(item, x), conjunto)
        for x in donos})
    _montar_a_janela_da_extensao(mod_id)
    return _a_pintura_agora(ctx)


def _pagina_da_janela(manifesto: Any, mod_id: str) -> exp.PaginaDaJanela | None:
    from hefesto_dualsense4unix.mods.manifesto import ManifestoRecusadoError, texto_da_pagina

    pagina = manifesto.pagina
    if pagina is None:
        return None
    try:
        texto = texto_da_pagina(_lugares().codigo / mod_id, pagina)
    except ManifestoRecusadoError as exc:
        return exp.PaginaDaJanela("", pagina.rotulo, pagina.altura_max, exc.frase)
    return exp.PaginaDaJanela(texto, pagina.rotulo, pagina.altura_max)


def _ligas_de(manifesto: Any, mod_id: str, valores: dict[str, Any]) -> dict[str, exp.Liga]:
    return {conexao: exp.Liga(mod_id, liga.liga, valores.get(liga.liga) is True,
                              liga.escolha or "", str(valores.get(liga.escolha) or "")
                              if liga.escolha else "")
            for conexao, liga in manifesto.conexoes.items()}


def _publicadas(manifesto: Any, opcao: Any, estado: dict[str, Any] | None) -> tuple[str, ...]:
    ids = {c for c, liga in manifesto.conexoes.items()
           if liga.escolha == opcao.id}
    return tuple(n for c in exp.itens_do_estado(estado, "conexoes")
                 if c.get("id") in ids and isinstance(c.get("escolhas"), list)
                 for n in c["escolhas"] if isinstance(n, str)) if ids else ()


def _a_pintura_agora(ctx: Contexto) -> dict[str, Any]:
    return _resposta(VIGIA.agora(), ctx.state)


@gesto("07-lancadores.html", exp.GESTO_DO_SIM, grava="_ligar_ou_desligar_a_modificacao")
def ver_o_sim_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    mod_id = _id_do_clique(o, exp.GESTO_DO_SIM)
    miolo = _armar_o_sim(mod_id)
    if miolo is None:
        return _ligar_pela_chave(ctx, mod_id)
    _MEXIDA.html_sim = miolo
    return {**_a_pintura_agora(ctx), "armou": True}


def _armar_o_sim(mod_id: str) -> str | None:
    from hefesto_dualsense4unix.mods.instalador import (
        aceitos_de,
        aviso_por_ver,
        ler_registro,
        manifesto_instalado,
    )
    from hefesto_dualsense4unix.mods.manifesto import pedidos_do_sim, permissoes_novas
    from hefesto_dualsense4unix.mods.supervisor import frase_do_pedido

    lg = _lugares()
    with _marcando_a_recusa(mod_id) as marca:
        entrada = ler_registro(lg.registro).get(mod_id)
        if entrada is None:
            raise RuntimeError(f"«{mod_id}» não está instalada.")
        if entrada.ligada:
            return None
        marca[0] = exp.RECUSA_DO_LIGAR
        manifesto = manifesto_instalado(mod_id, lugares=lg)
        pedidas = tuple(sorted(pedidos_do_sim(manifesto)))
        aviso = aviso_por_ver(entrada, manifesto)
        if not (permissoes_novas(aceitos_de(entrada), list(pedidas)) or aviso):
            return None
        _MEXIDA.vistas[mod_id] = (*pedidas, aviso)
        _guardar_as_frases(mod_id, manifesto, entrada)
        return exp.sim_miolo_html(
            entrada.nome, aviso,
            [(x, frase_do_pedido(x, manifesto)) for x in pedidos_do_sim(manifesto)], mod_id)


@gesto("07-lancadores.html", "ligar-modificacao", grava="_ligar_ou_desligar_a_modificacao")
def ligar_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    return _ligar_pela_chave(ctx, _id_do_clique(o, "ligar-modificacao"))


def _ligar_pela_chave(ctx: Contexto, mod_id: str) -> dict[str, Any]:
    recado = _ligar_ou_desligar_a_modificacao(mod_id)
    if recado is None:
        return {**_a_pintura_agora(ctx), "armou": True}
    return {**_a_pintura_agora(ctx), "recado": recado}


def _fixar_o_proton_da_extensao(mod_id: str, manifesto: Any, lugares: Any) -> None:
    lancador = getattr(manifesto, "lancador", None)
    if isinstance(lancador, dict) and lancador.get("fixador"):
        from hefesto_dualsense4unix.integrations import proton_pin

        proton_pin.fixar_a_extensao_que_ligou(mod_id, lugares=lugares)


def _ligar_ou_desligar_a_modificacao(mod_id: str) -> str | None:
    from hefesto_dualsense4unix.mods.instalador import (
        aceitos_de,
        aviso_por_ver,
        desligar,
        ler_registro,
        ligar,
        manifesto_instalado,
    )
    from hefesto_dualsense4unix.mods.manifesto import pedidos_do_sim, permissoes_novas

    lg = _lugares()
    with _marcando_a_recusa(mod_id) as marca:
        entrada = ler_registro(lg.registro).get(mod_id)
        if entrada is None:
            raise RuntimeError(f"«{mod_id}» não está instalada.")
        if entrada.ligada:
            desligar(mod_id, lugares=lg, por="tela")
            REGISTRO.esquecer()
            return f"{entrada.nome} desligada."
        marca[0] = exp.RECUSA_DO_LIGAR
        manifesto = manifesto_instalado(mod_id, lugares=lg)
        pedidas = tuple(sorted(pedidos_do_sim(manifesto)))
        aviso = aviso_por_ver(entrada, manifesto)
        if (permissoes_novas(aceitos_de(entrada), list(pedidas)) or aviso) and (
                _MEXIDA.vistas.get(mod_id) != (*pedidas, aviso)):
            _MEXIDA.vistas[mod_id] = (*pedidas, aviso)
            _guardar_as_frases(mod_id, manifesto, entrada)
            return None
        ligar(mod_id, permissoes_vistas=pedidas, aviso_visto=aviso, lugares=lg, por="tela")
        _fixar_o_proton_da_extensao(mod_id, manifesto, lg)
        _MEXIDA.vistas.pop(mod_id, None)
        _MEXIDA.html_sim = ""
        if _MEXIDA.menu == mod_id:
            _MEXIDA.menu = _MEXIDA.permissoes = ""
    REGISTRO.esquecer()
    return f"{entrada.nome} ligada."


@gesto("07-lancadores.html", "configurar-modificacao")
def configurar_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    _MEXIDA.menu = _MEXIDA.permissoes = ""
    _MEXIDA.recusa_do_importar = {}
    mod_id = _id_do_clique(o, "configurar-modificacao")
    anterior = _VIVA.mod
    recusa = _desfazer_o_modo(anterior, p) if anterior else None
    _MEXIDA.mod, _MEXIDA.aba = mod_id, ""
    _MEXIDA.perfil_ativo = perfil.nome_do_ativo(ctx.state)
    _MEXIDA.pintura.esquecer()
    _AGORA.abrir(mod_id, p)
    _AGORA.ler(mod_id, p)
    _montar_a_janela_da_extensao(mod_id)
    carga = _a_pintura_agora(ctx)
    return {**carga, "recado": recusa} if recusa else carga


@gesto("07-lancadores.html", exp.GESTO_DA_CONFIGURACAO_DO_LANCADOR,
       grava="roda fora da caixa o comando de configuração que a extensão declara")
def abrir_a_configuracao_do_lancador(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    mod_id = _id_do_clique(o, exp.GESTO_DA_CONFIGURACAO_DO_LANCADOR)
    recado = _abrir_a_configuracao_do_lancador(mod_id)
    return {**_a_pintura_agora(ctx), "recado": recado}


def _abrir_a_configuracao_do_lancador(mod_id: str) -> str:
    import subprocess

    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import resolver_a_configuracao
    from hefesto_dualsense4unix.mods.manifesto import configuracao_do_lancador

    item = _a_instalada(mod_id)
    nome = item.entrada.nome
    recusa = _o_que_impede_a_configuracao(item)
    if recusa:
        raise RuntimeError(f"{recusa} Nada foi aberto.")
    comando = configuracao_do_lancador(item.manifesto)
    codigo = _lugares().codigo / mod_id
    resolvido = resolver_a_configuracao(codigo, comando)
    if resolvido is None:
        raise RuntimeError(f"Não achei o programa de configuração de {nome}: {comando[0]}.")
    try:
        subprocess.Popen(
            resolvido, cwd=codigo, env=_ambiente_da_configuracao(), start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as exc:
        raise RuntimeError(
            f"Não consegui abrir a configuração de {nome}: {exc.strerror or exc}.") from exc
    return f"Abri a configuração de {nome}."


def _o_que_impede_a_configuracao(item: _Instalada) -> str:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import _conferir_a_configuracao
    from hefesto_dualsense4unix.mods.instalador import aceitos_de, aviso_por_ver
    from hefesto_dualsense4unix.mods.manifesto import (
        configuracao_do_lancador,
        pedidos_do_sim,
        permissoes_novas,
    )

    e, m = item.entrada, item.manifesto
    comando = (configuracao_do_lancador(m)
               if m is not None and "lancador" in m.tipos else ())
    if not comando:
        return f"{e.nome} não declara uma configuração para abrir."
    if (e.espera_o_sim or permissoes_novas(aceitos_de(e), list(pedidos_do_sim(m)))
            or aviso_por_ver(e, m)):
        return f"A configuração de {e.nome} espera o «Aceitar e ligar» antes de abrir."
    if not e.ligada:
        return f"{e.nome} está desligada."
    try:
        _conferir_a_configuracao(m.lancador)
    except ValueError:
        return f"A configuração de {e.nome} aponta para fora da extensão."
    return ""


_AMBIENTE_DA_CONFIGURACAO = (
    "HOME", "USER", "LOGNAME", "LANG", "LANGUAGE", "LC_ALL", "LC_MESSAGES",
    "DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS",
    "XDG_RUNTIME_DIR", "XDG_SESSION_TYPE", "XDG_CURRENT_DESKTOP",
    "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME",
    "XDG_CONFIG_DIRS", "XDG_DATA_DIRS",
)


def _ambiente_da_configuracao() -> dict[str, str]:
    import os

    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import (
        caminhos_absolutos_do_path,
    )

    ambiente = {k: os.environ[k] for k in _AMBIENTE_DA_CONFIGURACAO if os.environ.get(k)}
    ambiente["PATH"] = caminhos_absolutos_do_path()
    ambiente.setdefault("LANG", "C.UTF-8")
    return ambiente


@gesto("07-lancadores.html", exp.GESTO_DO_PARAR)
def parar_tudo_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    mod_id = _id_do_clique(o, exp.GESTO_DO_PARAR)
    ok, motivo, corpo = p.chamar_com_o_corpo(METODO_DO_PARAR, mod=mod_id)
    if not ok:
        raise RuntimeError(motivo or "O serviço não respondeu. Nada foi parado.")
    if not (isinstance(corpo, dict) and corpo.get("parado") is True):
        raise RuntimeError(f"{_a_instalada(mod_id).entrada.nome} não está rodando: nada a parar.")
    _AGORA.esquecer()
    return {**_a_pintura_agora(ctx), "recado": "Parar tudo enviado."}


def _guardar_a_chave_da_modificacao(mod_id: str, ligada: bool) -> None:
    from hefesto_dualsense4unix.mods import opcoes

    item = _a_instalada(mod_id)
    if item.manifesto is None or not item.manifesto.chave:
        raise RuntimeError("Esta extensão não tem a chave Ligado/Desligado. Nada foi guardado.")
    _MEXIDA.recusa_do_importar = {}
    with _dizendo_a_recusa():
        opcoes.guardar(item.manifesto, item.manifesto.chave, ligada, _lugares())


@gesto("07-lancadores.html", exp.GESTO_DA_CHAVE_DA_EXTENSAO,
       grava="_guardar_a_chave_da_modificacao")
def chave_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    from hefesto_dualsense4unix.mods import opcoes

    mod_id = _id_do_clique(o, exp.GESTO_DA_CHAVE_DA_EXTENSAO)
    item = _a_instalada(mod_id)
    manifesto = item.manifesto
    if manifesto is None or not manifesto.chave:
        raise RuntimeError("Esta extensão não tem a chave Ligado/Desligado. Nada foi guardado.")
    ligada = not bool(opcoes.ler(manifesto, _lugares())[manifesto.chave])
    try:
        _guardar_a_chave_da_modificacao(mod_id, ligada)
    except Exception:
        if not ligada:
            p.chamar_com_o_corpo(METODO_DO_PARAR, mod=mod_id)
        raise
    recado = "Ligada." if ligada else "Desligada: os aparelhos estão a zero."
    if not ligada:
        ok, _motivo, corpo = p.chamar_com_o_corpo(METODO_DO_PARAR, mod=mod_id)
        if not ok or not (isinstance(corpo, dict) and corpo.get("parado") is True):
            recado = "Desligada."
    _AGORA.esquecer()
    _montar_a_janela_da_extensao(mod_id)
    return {**_a_pintura_agora(ctx), "recado": recado}


@gesto("07-lancadores.html", "guardar-opcao-da-modificacao",
       grava="_guardar_a_opcao_da_modificacao")
def guardar_opcao_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    _MEXIDA.armada = ()
    _MEXIDA.recusa_do_importar = {}
    _MEXIDA.tecla = ()
    mod_id, _, resto = _id_do_clique(o, "guardar-opcao-da-modificacao").partition(":")
    opcao_id, _, jogo = resto.partition(":")
    item = _a_instalada(mod_id)
    declaradas = item.manifesto.opcoes if item.manifesto else ()
    opcao = next((x for x in declaradas if x.id == opcao_id), None)
    if opcao is None:
        raise RuntimeError("Esta extensão não tem essa opção. Nada foi guardado.")
    evento = str(o.get("evento") or "")
    if opcao.tipo in ("ligado", "css"):
        if evento == "change":
            return None
        valor: Any = _o_pedido_da_chave(o, item, opcao)
    elif opcao.tipo == "jogos":
        if evento == "click":
            return None
        valor = _jogos_com_a_caixa(_valor_na_janela(item, opcao), jogo, opcao.so_os_marcados)
    elif opcao.tipo == "atalho":
        if evento == "click" or jogo != "gesto":
            return None
        valor = {**_valor_na_janela(item, opcao), "gesto": o.get("valor")}
    elif opcao.tipo == "por_botao":
        if evento == "click":
            return None
        if jogo not in opcao.botoes_da_janela:
            raise RuntimeError("Qual botão? O clique não disse. Nada foi guardado.")
        valor = {**_valor_na_janela(item, opcao), jogo: o.get("valor")}
    elif opcao.tipo == "botao_acao":
        if evento == "click" and o.get("tipo") != "button":
            return None
        valor = _botao_acao_com(item, opcao, jogo, _a_acao_pedida(item, opcao, o.get("valor")))
        if valor is None:
            _MEXIDA.tecla = (mod_id, opcao_id, jogo)
            _MEXIDA.aba = opcao.grupo or ""
            _montar_a_janela_da_extensao(mod_id)
            return _a_pintura_agora(ctx)
    elif opcao.tipo == "curva":
        if evento != "click" or o.get("tipo") != "button" or jogo not in opcao.ritmos:
            return None
        _MEXIDA.aba = opcao.grupo or ""
        _guardar_a_opcao_da_modificacao(item, _o_ritmo_em_ordem(item.manifesto, opcao, jogo))
        _montar_a_janela_da_extensao(mod_id)
        return _a_pintura_agora(ctx)
    elif opcao.tipo == "escolha" and evento == "click":
        if o.get("tipo") != "button":
            return None
        valor = jogo
    else:
        if evento == "click":
            return None
        valor = o.get("valor")
    _MEXIDA.aba = opcao.grupo or ""
    if opcao.tipo == "deslizante":
        _OPCOES_VIVAS.soltou(mod_id, opcao_id, _numero(o.get("carimbo")))
    valores = {opcao_id: _validada(opcao, valor, item), **_o_destaque_que_liga(item, opcao_id)}
    try:
        _guardar_a_opcao_da_modificacao(item, valores)
    except RuntimeError:
        if opcao.tipo == "deslizante":
            _a_extensao_volta_ao_guardado(item, opcao_id, p)
        raise
    _montar_a_janela_da_extensao(mod_id)
    return _a_pintura_agora(ctx)


def _o_ritmo_em_ordem(manifesto: Any, curva: Any, ritmo: str) -> dict[str, float]:
    numeros = curva.ritmos[ritmo]
    return {ident: numeros[ident] for ident in sorted(numeros, key=lambda i: i != curva.inicio)}


def _a_acao_pedida(item: _Instalada, opcao: Any, pedido: Any) -> str | None:
    token = str(pedido or "").strip()
    if opcao.outra_tecla and token == exp.ID_DA_OUTRA_TECLA:
        return None
    for _grupo, acoes in _acoes_da_linha(opcao, _valor_na_janela(item, opcao)):
        if any(token == da_lista for da_lista, _dito in acoes):
            return token
    raise RuntimeError("Essa ação não está na lista deste botão. Nada foi guardado.")


def _botao_acao_com(item: _Instalada, opcao: Any, botao: str, token: str | None) -> Any:
    import copy

    if token is None:
        return None
    alvos = ([t for t in exp.TERCAS_DO_TOUCHPAD if t in opcao.botoes]
             if botao == exp.BOTAO_DO_TOUCHPAD else [botao])
    if not alvos or any(b not in opcao.botoes for b in alvos):
        raise RuntimeError("Qual botão? O clique não disse. Nada foi guardado.")
    valor = copy.deepcopy(_valor_na_janela(item, opcao))
    mapa = valor
    if opcao.conjuntos:
        dona = next(x for x in item.manifesto.opcoes if x.id == opcao.conjuntos)
        mapa = valor.setdefault(str(_valor_na_janela(item, dona)), {})
    for b in alvos:
        mapa[b] = token
    return valor


def _o_pedido_da_chave(o: dict[str, Any], item: _Instalada, opcao: Any) -> bool:
    pedido = str(o.get("ligado") or "")
    if pedido in ("0", "1"):
        return pedido == "1"
    return not bool(_valor_na_janela(item, opcao))


def _as_opcoes_no_disco(mod_id: str) -> tuple[tuple[int, int] | None, ...]:
    from hefesto_dualsense4unix.mods import opcoes

    alvos = (opcoes.caminho(mod_id, _lugares()), opcoes.caminho_por_jogo(mod_id, _lugares()))
    vistos = [alvo.stat() if alvo.is_file() else None for alvo in alvos]
    return tuple(None if v is None else (v.st_mtime_ns, v.st_size) for v in vistos)


def _a_extensao_volta_ao_guardado(item: _Instalada, opcao_id: str, p: Any) -> None:
    from hefesto_dualsense4unix.mods import opcoes

    if not _vale_agora(item, opcao_id):
        return
    jogo = _o_jogo_da_janela(item)
    guardado = opcoes.ler(item.manifesto, _lugares(), jogo or None)[opcao_id]
    p.chamar_com_o_corpo(METODO_DA_OPCAO, mod=item.entrada.id, id=opcao_id, valor=guardado)


def _o_destaque_que_liga(item: _Instalada, opcao_id: str) -> dict[str, bool]:
    from hefesto_dualsense4unix.mods import opcoes, retrato_do_tema

    chave = retrato_do_tema.ligar_o_destaque(item.manifesto, opcao_id)
    if chave is None or opcoes.ler(item.manifesto, _lugares()).get(chave) is True:
        return {}
    return {chave: True}


def _abrir_no_editor(alvo: pathlib.Path) -> None:
    import os
    import subprocess

    from hefesto_dualsense4unix.integrations.ambiente_do_jogo import ambiente_limpo

    try:
        subprocess.Popen(["xdg-open", str(alvo)], env=ambiente_limpo(os.environ),
                         start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as erro:
        raise RuntimeError(f"Não consegui abrir o editor. O arquivo está em {alvo}.") from erro


def _criar_o_css_da_modificacao(mod_id: str) -> pathlib.Path:
    from hefesto_dualsense4unix.mods import meu_css

    return meu_css.garantir(mod_id, _lugares())


@gesto("07-lancadores.html", exp.GESTO_DO_CSS, grava="_criar_o_css_da_modificacao")
def editar_o_css_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    _MEXIDA.recusa_do_importar = {}
    mod_id, _, opcao_id = _id_do_clique(o, exp.GESTO_DO_CSS).partition(":")
    item = _a_instalada(mod_id)
    opcao = item.manifesto.opcao_do_css if item.manifesto else None
    if opcao is None or opcao.id != opcao_id:
        raise RuntimeError("Esta extensão não aceita o CSS de quem usa. Nada foi aberto.")
    with _dizendo_na_linha(item, opcao_id):
        _abrir_no_editor(_criar_o_css_da_modificacao(mod_id))
    _montar_a_janela_da_extensao(mod_id, item)
    return _a_pintura_agora(ctx)


TITULO_DO_IMPORTAR = {"css": "Escolha o CSS para importar", "tema": "Escolha o tema para importar",
                      "logo": "Escolha a logo para importar",
                      "json": "Escolha o arquivo JSON para importar",
                      "arquivo": "Escolha o arquivo para importar"}
FILTRO_DO_IMPORTAR = {"css": "*.css", "tema": "*.css", "logo": "*", "json": "*.json",
                      "arquivo": "*"}


def _opcao_de_importar(o: dict[str, Any], gesto_: str, *tipos: str) -> tuple[_Instalada, Any]:
    mod_id, _, opcao_id = _id_do_clique(o, gesto_).partition(":")
    item = _a_instalada(mod_id)
    declaradas = item.manifesto.opcoes if item.manifesto else ()
    opcao = next((x for x in declaradas if x.id == opcao_id and x.tipo in tipos), None)
    if opcao is None:
        raise RuntimeError("Esta extensão não importa arquivo nessa opção. Nada foi alterado.")
    return item, opcao


def _importar_na_modificacao(item: _Instalada, opcao_id: str, origem: str) -> str:
    from hefesto_dualsense4unix.mods import importados

    with _dizendo_a_recusa():
        return importados.importar(item.manifesto, opcao_id, pathlib.Path(origem), _lugares())


def _tirar_da_modificacao(item: _Instalada, opcao_id: str) -> None:
    from hefesto_dualsense4unix.mods import importados

    with _dizendo_na_linha(item, opcao_id):
        importados.tirar(item.manifesto, opcao_id, _lugares())


@gesto("07-lancadores.html", exp.GESTO_DE_IMPORTAR, grava="_importar_na_modificacao")
def importar_na_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    _MEXIDA.armada = ()
    item, opcao = _opcao_de_importar(o, exp.GESTO_DE_IMPORTAR, "importar", "css")
    formato = "css" if opcao.tipo == "css" else str(opcao.formato)
    caminho = p.escolher_arquivo(TITULO_DO_IMPORTAR[formato], padrao=FILTRO_DO_IMPORTAR[formato])
    if not caminho:
        return None
    _MEXIDA.recusa_do_importar = {}
    _MEXIDA.aba = opcao.grupo or ""
    try:
        nome = _importar_na_modificacao(item, opcao.id, str(caminho))
    except RuntimeError as exc:
        _MEXIDA.recusa_do_importar = {_linha_do_importar(item, opcao.id): str(exc)}
        _montar_a_janela_da_extensao(item.entrada.id)
        raise
    _escolher_o_importado(item, opcao.id)
    _montar_a_janela_da_extensao(item.entrada.id)
    return {**_a_pintura_agora(ctx), "recado": f"Importado: {nome}."}


def _linha_do_importar(item: _Instalada, opcao_id: str) -> str:
    from hefesto_dualsense4unix.mods import retrato_do_tema

    if not (item.manifesto and item.manifesto.tema):
        return opcao_id
    p = retrato_do_tema.papeis(item.manifesto)
    return p.cor if p.cor and opcao_id in p.importados.values() else opcao_id


def _escolher_o_importado(item: _Instalada, opcao_id: str) -> None:
    from hefesto_dualsense4unix.mods import retrato_do_tema

    escolha = retrato_do_tema.escolha_do_importado(item.manifesto, opcao_id)
    if escolha is not None:
        _guardar_a_opcao_da_modificacao(item, {escolha[0]: escolha[1]})


def _exportar_o_tema(retrato: Any, destino: str) -> None:
    from hefesto_dualsense4unix.mods import retrato_do_tema, tema

    try:
        texto = retrato_do_tema.exportar(retrato)
    except tema.TemaRecusadoError as exc:
        raise RuntimeError(exc.frase) from exc
    try:
        pathlib.Path(destino).write_text(texto, encoding="utf-8")
    except OSError as exc:
        raise RuntimeError(f"O tema não foi salvo: {exc.strerror or exc}.") from exc


@gesto("07-lancadores.html", dtema.GESTO_DE_EXPORTAR, grava="_exportar_o_tema")
def exportar_o_tema_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any
                                   ) -> dict[str, Any] | None:
    _MEXIDA.armada = ()
    item = _a_instalada(_id_do_clique(o, dtema.GESTO_DE_EXPORTAR))
    retrato = _retrato_do_tema(item.manifesto) if item.manifesto else None
    if retrato is None:
        raise RuntimeError("Esta extensão não tem tema para exportar. Nada foi salvo.")
    nome = re.sub(r"[^\w-]+", "-", retrato.escolhida or "tema").strip("-").lower() or "tema"
    destino = p.salvar_arquivo("Onde salvar o tema", sugestao=f"{nome}.css")
    if not destino:
        return None
    _exportar_o_tema(retrato, str(destino))
    return {**_a_pintura_agora(ctx), "recado": f"Exportado: {pathlib.Path(destino).name}."}


@gesto("07-lancadores.html", exp.GESTO_DE_TIRAR, grava="_tirar_da_modificacao")
def tirar_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    _MEXIDA.recusa_do_importar = {}
    item, opcao = _opcao_de_importar(o, exp.GESTO_DE_TIRAR, "importar")
    _tirar_da_modificacao(item, opcao.id)
    _MEXIDA.aba = opcao.grupo or ""
    _montar_a_janela_da_extensao(item.entrada.id)
    return _a_pintura_agora(ctx)


def _guardar_a_opcao_da_modificacao(item: _Instalada, valores: dict[str, Any]) -> None:
    from hefesto_dualsense4unix.mods import opcoes

    _MEXIDA.recusa_do_importar = {}
    jogo = _o_jogo_da_janela(item)
    por_id = {x.id: x for x in item.manifesto.opcoes}
    for opcao_id, valor in _livre_primeiro(item.manifesto, valores):
        propria = bool(jogo) and opcao_id in por_id and opcoes.vale_por_jogo(
            item.manifesto, por_id[opcao_id])
        with _dizendo_na_linha(item, opcao_id):
            opcoes.guardar(item.manifesto, opcao_id, valor, _lugares(),
                           jogo=jogo if propria else None)


def _jogos_com_a_caixa(marcados: list[str], jogo: str, so_os_marcados: bool = False
                      ) -> list[str]:
    if not jogo:
        raise RuntimeError("Qual jogo? O clique não disse. Nada foi guardado.")
    if jogo in marcados:
        return [x for x in marcados if x != jogo]
    if so_os_marcados:
        raise RuntimeError("Procure o jogo para acrescentá-lo. Nada foi guardado.")
    if jogo not in {chave for chave, _nome in _jogos_com_perfil()}:
        raise RuntimeError("Esse jogo não tem perfil. Nada foi guardado.")
    return [*marcados, jogo]


def _valor_na_janela(item: _Instalada, opcao: Any) -> Any:
    from hefesto_dualsense4unix.mods import opcoes

    jogo = _o_jogo_da_janela(item) if opcoes.vale_por_jogo(item.manifesto, opcao) else ""
    return opcoes.ler(item.manifesto, _lugares(), jogo or None)[opcao.id]


@gesto("07-lancadores.html", "mais-da-modificacao", grava="_mexer_na_modificacao")
def mais_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    mod_id, _, acao = _id_do_clique(o, "mais-da-modificacao").partition(":")
    na_conf = o.get("onde") == exp.ONDE_DA_CONF
    _MEXIDA.quem_joga = (ctx.state or {}).get("dsu_jogadores")
    if not acao:
        mesmo = _MEXIDA.menu == mod_id and _MEXIDA.menu_na_conf == na_conf
        _MEXIDA.menu = "" if mesmo else mod_id
        _MEXIDA.menu_na_conf = na_conf
        _MEXIDA.permissoes = _MEXIDA.remover = ""
        if not mesmo:
            _MEXIDA.movimento[mod_id] = _o_item_do_movimento(mod_id)
        _repintar_a_conf_da(mod_id)
        return _a_pintura_agora(ctx)
    if acao == exp.ACAO_DE_FECHAR:
        if _MEXIDA.menu == mod_id and _MEXIDA.menu_na_conf == na_conf:
            _MEXIDA.menu = _MEXIDA.permissoes = _MEXIDA.remover = ""
            _repintar_a_conf_da(mod_id)
        return _a_pintura_agora(ctx)
    _MEXIDA.menu, _MEXIDA.menu_na_conf = mod_id, na_conf
    if acao == "permissoes":
        item = _a_instalada(mod_id)
        _guardar_as_frases(mod_id, item.manifesto, item.entrada)
        _MEXIDA.permissoes, _MEXIDA.remover = mod_id, ""
        _repintar_a_conf_da(mod_id)
        return _a_pintura_agora(ctx)
    if acao == "diario":
        _MEXIDA.html_dia = _o_diario_da_extensao(ctx, mod_id)
        _MEXIDA.remover = ""
        _repintar_a_conf_da(mod_id)
        return _a_pintura_agora(ctx)
    recado = _mexer_na_modificacao(mod_id, acao)
    _repintar_a_conf_da(mod_id)
    if recado is None:
        return {**_a_pintura_agora(ctx), "armou": True}
    return {**_a_pintura_agora(ctx), "recado": recado}


def _o_diario_da_extensao(ctx: Contexto, mod_id: str) -> str:
    from hefesto_dualsense4unix.mods.instalador import ler_o_diario_da_extensao

    from . import a09_sistema

    item = _a_instalada(mod_id)
    linhas = [(hora, a09_sistema.mascarar_com_o_que_a_tela_sabe(texto, ctx))
              for hora, texto in ler_o_diario_da_extensao(mod_id, lugares=_lugares())]
    return exp.diario_miolo_html(item.entrada.nome, linhas)


def _repintar_a_conf_da(mod_id: str) -> None:
    if not _MEXIDA.conf:
        return
    if _MEXIDA.conf_da_modificacao != mod_id and (
            _MEXIDA.conf_da_modificacao or _MEXIDA.conf != mod_id):
        return
    VIGIA.esquecer()
    try:
        _montar_a_conf(_MEXIDA.conf)
    except RuntimeError:
        _MEXIDA.conf = _MEXIDA.html_conf = _MEXIDA.conf_da_modificacao = ""


def _mexer_na_modificacao(mod_id: str, acao: str) -> str | None:
    from hefesto_dualsense4unix.mods.instalador import atualizar, aviso_por_ver, remover
    from hefesto_dualsense4unix.mods.manifesto import pedidos_do_sim

    if acao == exp.ACAO_DO_MOVIMENTO:
        return _ligar_ou_desfazer_o_movimento(mod_id)
    item = _a_instalada(mod_id)
    nome = item.entrada.nome
    lg = _lugares()
    with _marcando_a_recusa(mod_id) as marca:
        if acao == "atualizar":
            marca[0] = exp.RECUSA_DO_ATUALIZAR
            nomes = _nomes_das_instaladas(lg)
            feito = atualizar(mod_id, lugares=lg)
            REGISTRO.esquecer()
            aviso = aviso_por_ver(feito.entrada, feito.manifesto)
            if feito.permissoes_novas or aviso:
                _MEXIDA.vistas[mod_id] = (*sorted(pedidos_do_sim(feito.manifesto)), aviso)
                _guardar_as_frases(mod_id, feito.manifesto, feito.entrada)
                _MEXIDA.menu = _MEXIDA.permissoes = mod_id
                _MEXIDA.remover = ""
            extra = (" A extensão pede permissão nova: ligue-a de novo para aceitar."
                     if feito.permissoes_novas else "")
            return (f"{nome} atualizada para a versão {feito.entrada.versao}."
                    f"{_saiu(feito.substituidas, nomes, feito.entrada.nome)}{extra}")
        if acao not in ("remover", exp.ACAO_DA_CONFIRMACAO):
            raise RuntimeError("Essa ação do menu não existe. Nada foi alterado.")
        if acao == "remover" or _MEXIDA.remover != mod_id:
            _MEXIDA.remover = mod_id
            return None
        restos = remover(mod_id, lugares=lg)
    _MEXIDA.menu = _MEXIDA.permissoes = _MEXIDA.remover = ""
    if _MEXIDA.mod == mod_id:
        _MEXIDA.mod = _MEXIDA.html_mod = ""
    REGISTRO.esquecer()
    if restos:
        raise RuntimeError(f"Não consegui remover {nome} por inteiro: {'; '.join(restos)}.")
    return f"{nome} removida."


def _o_configurador(mod_id: str) -> Any:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import lancadores_das_extensoes

    return next((e.bloco for e in lancadores_das_extensoes(_lugares())
                 if e.bloco.chave == mod_id and e.bloco.configurador is not None), None)


def _o_movimento_ligado(bloco: Any, acao: str = "estado") -> Any:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import configurar_por_processo
    from hefesto_dualsense4unix.utils.maquina import servidor_dsu_declarado

    return configurar_por_processo(bloco.configurador, acao, lar=pathlib.Path.home(),
                                   porta_dsu=servidor_dsu_declarado().porta,
                                   jogadores=_MEXIDA.quem_joga)


def _o_item_do_movimento(mod_id: str) -> tuple[str, str]:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import programa_aberto

    bloco = _o_configurador(mod_id)
    resposta = _o_movimento_ligado(bloco) if bloco is not None else None
    if resposta is None or resposta.aplicado is None:
        return "", ""
    rotulo = exp.ROTULO_DO_DESFAZER_MOVIMENTO if resposta.aplicado else exp.ROTULO_DO_MOVIMENTO
    if programa_aberto(bloco.comandos):
        return rotulo, exp.DICA_DO_EMULADOR_ABERTO.format(bloco.rotulo)
    return rotulo, "" if resposta.aplicado else resposta.motivo


def _ligar_ou_desfazer_o_movimento(mod_id: str) -> str:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import programa_aberto

    bloco = _o_configurador(mod_id)
    if bloco is None:
        raise RuntimeError("Esta extensão não configura o emulador. Nada foi alterado.")
    if programa_aberto(bloco.comandos):
        _MEXIDA.movimento[mod_id] = _o_item_do_movimento(mod_id)
        raise RuntimeError(
            f"{exp.DICA_DO_EMULADOR_ABERTO.format(bloco.rotulo)}. Nada foi alterado.")
    mostrado = _MEXIDA.movimento.get(mod_id) or _o_item_do_movimento(mod_id)
    ligar = mostrado[0] != exp.ROTULO_DO_DESFAZER_MOVIMENTO
    depois = _o_movimento_ligado(bloco, "ligar" if ligar else "desfazer")
    _MEXIDA.movimento[mod_id] = _o_item_do_movimento(mod_id)
    if depois.motivo and depois.aplicado is not True:
        raise RuntimeError(f"{depois.motivo.rstrip('.')}. Nada foi alterado.")
    if depois.aplicado is not ligar:
        raise RuntimeError(
            f"O {bloco.rotulo} não mudou. Abra o {bloco.rotulo} uma vez e tente de novo.")
    return f"Movimento e toque {'ligados' if depois.aplicado else 'desfeitos'} no {bloco.rotulo}."


def _instalar_a_modificacao(origem: str) -> str:
    from hefesto_dualsense4unix.mods.instalador import instalar

    lg = _lugares()
    nomes = _nomes_das_instaladas(lg)
    _MEXIDA.recusa_do_instalar = ("", "")
    try:
        with _dizendo_a_recusa():
            feito = instalar(origem, lugares=lg)
    except RuntimeError as exc:
        _MEXIDA.recusa_do_instalar = (origem, str(exc))
        raise
    REGISTRO.esquecer()
    fim = "Ligue-a na chave quando quiser."
    if feito.entrada.ligada:
        lugar = {0: "", 1: " no lugar da antiga"}.get(len(feito.substituidas),
                                                       " no lugar das antigas")
        fim = f"Ficou ligada{lugar}."
    return (f"{feito.entrada.nome} instalada."
            f"{_saiu(feito.substituidas, nomes, feito.entrada.nome)} {fim}")


def _nomes_das_instaladas(lg: Any) -> dict[str, str]:
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, ler_registro

    try:
        return {mod_id: e.nome for mod_id, e in ler_registro(lg.registro).items()}
    except (InstalacaoRecusadaError, OSError):
        return {}


def _saiu(ids: Sequence[str], nomes: dict[str, str], entrou: str = "") -> str:
    from hefesto_dualsense4unix.mods.instalador import nome_na_frase

    if not ids:
        return ""
    citadas = [f"a {nome_na_frase(mod_id, nomes.get(mod_id, ''), entrou)}" for mod_id in ids]
    lista = citadas[0] if len(citadas) == 1 else f"{', '.join(citadas[:-1])} e {citadas[-1]}"
    return f" {'Saiu' if len(ids) == 1 else 'Saíram'} {lista}."


@gesto("07-lancadores.html", "instalar-modificacao", grava="_instalar_a_modificacao")
def instalar_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    forma = o.get("forma") or {}
    origem = str(forma.get("mod-endereco") or "").strip()
    if not origem:
        raise RuntimeError("Digite o endereço da extensão, ou escolha a pasta.")
    recado = _instalar_a_modificacao(origem)
    return {**_a_pintura_agora(ctx), "recado": recado}


@gesto("07-lancadores.html", exp.GESTO_DA_VITRINE, grava="_instalar_a_modificacao")
def instalar_da_vitrine(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    entrada = _a_vitrine().entrada(_id_do_clique(o, exp.GESTO_DA_VITRINE))
    if entrada is None:
        raise RuntimeError("Essa extensão não está mais na vitrine. Nada foi alterado.")
    recado = _instalar_a_modificacao(entrada.endereco)
    return {**_a_pintura_agora(ctx), "recado": recado}


@gesto("07-lancadores.html", "escolher-arquivo-da-modificacao", grava="_instalar_a_modificacao")
def escolher_arquivo_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any
                                    ) -> dict[str, Any] | None:
    caminho = p.escolher_arquivo(TITULO_DO_SELETOR_DA_EXTENSAO, padrao=NOME_DO_ARQUIVO_DO_MANIFESTO)
    if not caminho:
        return None
    alvo = pathlib.Path(str(caminho))
    if alvo.name != NOME_DO_ARQUIVO_DO_MANIFESTO:
        raise RuntimeError(
            f"Escolha o arquivo {NOME_DO_ARQUIVO_DO_MANIFESTO} da pasta da extensão.")
    recado = _instalar_a_modificacao(str(alvo.parent))
    return {**_a_pintura_agora(ctx), "recado": recado}


def _sondar_a_steam() -> tuple[Any, ...]:
    from hefesto_dualsense4unix.integrations import impedimentos_da_steam

    return impedimentos_da_steam.sondar()


def _montar_os_impedimentos(chave: str) -> None:
    com_layout = [exp.LinhaDeImpedimento(f"entrada:{appid}", jogo, "", "", layout.resumo())
                  for appid, (jogo, layout) in _MEXIDA.layouts.items()]
    linhas = com_layout + [exp.LinhaDeImpedimento(i.chave, i.jogo, i.frase, i.botao)
                           for i in _MEXIDA.impedimentos]
    nome = next((x.nome for x in desenho.cartoes(VIGIA.agora()) if x.chave == chave), chave)
    _MEXIDA.imp = chave
    _MEXIDA.html_imp = exp.impedimentos_miolo_html(nome, linhas)


@gesto("07-lancadores.html", "ver-impedimentos")
def ver_impedimentos(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    chave = _id_do_clique(o, "ver-impedimentos")
    if chave != desenho.STEAM:
        raise RuntimeError("Só a Steam tem esta leitura. Nada foi alterado.")
    _MEXIDA.impedimentos = _sondar_a_steam()
    _montar_os_impedimentos(chave)
    _montar_a_conf(chave, ctx.state)
    return _a_pintura_agora(ctx)


def _curar_o_impedimento(chaves: tuple[str, ...] | None) -> str:
    from hefesto_dualsense4unix.integrations import impedimentos_da_steam as imp

    atuais = _sondar_a_steam()
    alvo = [i for i in atuais if chaves is None or i.chave in chaves]
    layouts = _layouts_dos_que_saem_do_steam_input(alvo, imp.ENTRADA)
    try:
        frase = imp.curar(alvo)
    except imp.ImpedimentoNaoCuradoError as exc:
        _MEXIDA.impedimentos = _sondar_a_steam() if alvo else atuais
        raise RuntimeError(exc.frase) from exc
    finally:
        VIGIA.esquecer()
    _MEXIDA.impedimentos = _sondar_a_steam()
    _MEXIDA.layouts.update(layouts)
    return frase


def _layouts_dos_que_saem_do_steam_input(
        alvo: list[Any], tipo_da_entrada: str) -> dict[str, tuple[str, Any]]:
    from hefesto_dualsense4unix.integrations import layout_de_outro_programa as lop

    achados: dict[str, tuple[str, Any]] = {}
    for i in alvo:
        if i.tipo != tipo_da_entrada:
            continue
        try:
            layout = lop.layout_do_jogo(i.appid)
        except Exception:
            _LOG.warning("layout_do_jogo_falhou appid=%s", i.appid, exc_info=True)
            continue
        if not layout.vazio:
            achados[i.appid] = (i.jogo, layout)
    return achados


def _levar_o_layout(appid: str, incumbente: str | None = None) -> str:
    from hefesto_dualsense4unix.integrations import layout_de_outro_programa as lop

    jogo, layout = _MEXIDA.layouts[appid]
    nome = lop.levar_ao_perfil_do_jogo(appid, layout, jogo, incumbente)
    del _MEXIDA.layouts[appid]
    return nome


@gesto("07-lancadores.html", exp.GESTO_DO_LAYOUT, grava="_levar_o_layout")
def layout_da_steam_no_perfil(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    chave = _id_do_clique(o, exp.GESTO_DO_LAYOUT)
    appid = chave.partition(":")[2]
    if appid not in _MEXIDA.layouts:
        raise RuntimeError("Esse layout já foi levado ao perfil.")
    from hefesto_dualsense4unix.app.actions.profiles_actions import perfil_que_esta_valendo

    valendo = perfil_que_esta_valendo(getattr(ctx, "state", None)).nome or None
    try:
        nome = _levar_o_layout(appid, valendo)
    except ValueError as erro:
        raise RuntimeError("O perfil do jogo não aceitou o layout.") from erro
    perfil.reaplicar(nome, ctx, p)
    _montar_os_impedimentos(desenho.STEAM)
    _montar_a_conf(desenho.STEAM, ctx.state)
    return _a_pintura_agora(ctx)


@gesto("07-lancadores.html", "resolver-impedimento", grava="_curar_o_impedimento")
def resolver_impedimento(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    chave = _id_do_clique(o, "resolver-impedimento")
    frase = _curar_o_impedimento((chave,))
    _montar_os_impedimentos(desenho.STEAM)
    _montar_a_conf(desenho.STEAM, ctx.state)
    return {**_a_pintura_agora(ctx), "recado": frase}


@gesto("07-lancadores.html", "resolver-todos-os-impedimentos", grava="_curar_o_impedimento")
def resolver_todos_os_impedimentos(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    frase = _curar_o_impedimento(None)
    _montar_os_impedimentos(desenho.STEAM)
    _montar_a_conf(desenho.STEAM, ctx.state)
    return {**_a_pintura_agora(ctx), "recado": frase}


def _montar_a_conf(chave: str, state: dict[str, Any] | None = None) -> None:
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import lancadores_com_jogos

    lida = VIGIA.agora()
    cartao = next((x for x in desenho.cartoes(lida) if x.chave == chave), None)
    if cartao is None:
        raise RuntimeError("Não conheço esse lançador. Nada foi alterado.")
    mod_id = next((x.modificacao for x in _declarados() if x.chave == chave and x.modificacao), "")
    onde = dict(lida.onde_estao).get(chave, "") if lida is not None else ""
    impedimentos = len(_MEXIDA.impedimentos) if chave == desenho.STEAM else None
    menu = ""
    if mod_id and _MEXIDA.menu == mod_id and _MEXIDA.menu_na_conf:
        item = _a_instalada(mod_id)
        menu = exp.menu_html(
            mod_id, _frases_guardadas(item.manifesto, item.entrada)
            if _MEXIDA.permissoes == mod_id else None, remover=_MEXIDA.remover == mod_id,
            fecha=True, sem_atualizar=_o_que_barra_o_atualizar(item.entrada),
            movimento=_MEXIDA.movimento.get(mod_id, ("", "")))
    elif not mod_id and _MEXIDA.menu == chave:
        menu = "aberto"
    _MEXIDA.conf, _MEXIDA.conf_da_modificacao = chave, mod_id
    _MEXIDA.html_conf = exp.lanc_conf_miolo_html(exp.Conf(
        chave=chave, nome=cartao.nome, entrou="Como extensão" if mod_id else "Do sistema",
        onde=_abreviado(_MEXIDA.onde_escolhido or onde), jogos=_jogos_da_fila(cartao),
        impedimentos=impedimentos, pastas=_pastas_dos_jogos(chave),
        perfil_por_jogo=_perfil_por_jogo(chave) if chave in lancadores_com_jogos() else None,
        modificacao=mod_id, menu=menu))


def _abreviado(caminho: str) -> str:
    casa = str(pathlib.Path.home())
    if caminho == casa or caminho.startswith(casa + "/"):
        return "~" + caminho[len(casa):]
    return caminho


def _pastas_dos_jogos(chave: str) -> tuple[str, ...]:
    if chave != desenho.STEAM:
        return ()
    from hefesto_dualsense4unix.integrations.steam_launch_options import pastas_steamapps

    try:
        return tuple(dict.fromkeys(_abreviado(str(x.parent)) for x in pastas_steamapps()))
    except Exception:  # pragma: no cover
        return ()


def _perfil_por_jogo(chave: str) -> bool:
    from hefesto_dualsense4unix.utils.maquina import carregar_maquina

    try:
        return carregar_maquina().perfil_por_jogo.get(chave, True)
    except Exception:  # pragma: no cover
        return True


@gesto("07-lancadores.html", "configurar-lancador")
def configurar_lancador(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    chave = _id_do_clique(o, "configurar-lancador")
    _MEXIDA.conf = chave
    _MEXIDA.onde_escolhido = ""
    _MEXIDA.menu = _MEXIDA.permissoes = _MEXIDA.remover = ""
    _MEXIDA.menu_na_conf = False
    _MEXIDA.imp = _MEXIDA.html_imp = ""
    _MEXIDA.impedimentos = _sondar_a_steam() if chave == desenho.STEAM else ()
    _montar_a_conf(chave, ctx.state)
    return _a_pintura_agora(ctx)


@gesto("07-lancadores.html", exp.GESTO_DE_ESCOLHER)
def escolher_o_lancador(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    chave = _id_do_clique(o, exp.GESTO_DE_ESCOLHER)
    if chave != _MEXIDA.conf:
        raise RuntimeError("Abra o «Configurar» deste lançador de novo. Nada foi alterado.")
    caminho = p.escolher_arquivo(TITULO_DO_SELETOR, padrao="*.desktop",
                                 sugestao=_pasta_de_partida())
    if not caminho:
        return None
    _achar_o_que_o_usuario_apontou(str(caminho))
    _MEXIDA.onde_escolhido = str(caminho)
    _montar_a_conf(chave, ctx.state)
    return _a_pintura_agora(ctx)


@gesto("07-lancadores.html", exp.GESTO_DO_GUARDAR_LANCADOR, grava="machine_declare")
def guardar_lancador(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    global _PARA_QUEM

    chave = _id_do_clique(o, exp.GESTO_DO_GUARDAR_LANCADOR)
    if chave != _MEXIDA.conf:
        raise RuntimeError("Abra o «Configurar» deste lançador de novo. Nada foi guardado.")
    bruta = o.get("forma")
    forma: dict[str, Any] = bruta if isinstance(bruta, dict) else {}
    recados: list[str] = []
    if _MEXIDA.onde_escolhido:
        _PARA_QUEM = chave
        try:
            recados.append(_guardar_onde_ele_esta(p, "", _MEXIDA.onde_escolhido,
                                                  _achar_o_que_o_usuario_apontou))
        finally:
            _PARA_QUEM = ""
        _MEXIDA.onde_escolhido = ""
    dito = str(forma.get(exp.CAMPO_DO_PERFIL) or "").strip()
    if dito:
        ligado = dito == "Ligado"
        if ligado != _perfil_por_jogo(chave):
            ok, motivo = _ok_e_motivo(p.machine_declare({"perfil_por_jogo": {chave: ligado}}))
            if not ok:
                raise RuntimeError(motivo or "Não consegui guardar isso agora. Nada foi alterado.")
            recados = recados or ["Guardado."]
    VIGIA.esquecer()
    _montar_a_conf(chave, ctx.state)
    carga = _resposta(VIGIA.ler(), ctx.state)
    return {**carga, "recado": " ".join(recados)} if recados else carga


@gesto("07-lancadores.html", "identificar-lancador")
def identificar_lancador(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    chave = _id_do_clique(o, "identificar-lancador")
    VIGIA.esquecer()
    lida = VIGIA.ler()
    cartao = next((x for x in desenho.cartoes(lida) if x.chave == chave), None)
    if cartao is None:
        raise RuntimeError("Não conheço esse lançador. Nada foi alterado.")
    if not cartao.presente:
        raise RuntimeError(
            f"Não achei {cartao.nome} nesta máquina. Instale-o, ou aponte o atalho dele "
            "em «Adicionar um lançador».")
    onde = dict(lida.onde_estao).get(chave, "") if lida is not None else ""
    frase = f"Achei {cartao.nome}" + (f" em {onde}." if onde else ".")
    return {**_resposta(lida, ctx.state), "recado": frase}


def _perfis_que_casam() -> tuple[set[str], set[str]]:
    from hefesto_dualsense4unix.profiles.loader import load_all_profiles
    from hefesto_dualsense4unix.profiles.schema import MatchCriteria

    classes: set[str] = set()
    titulos: set[str] = set()
    try:
        perfis = list(load_all_profiles())
    except Exception:
        _LOG.debug("perfis_ilegiveis_para_a_lista", exc_info=True)
        return classes, titulos
    for perfil_ in perfis:
        regra = perfil_.match
        if not isinstance(regra, MatchCriteria):
            continue
        if regra.window_title_regex:
            titulos.add(regra.window_title_regex)
        else:
            classes.update(c.casefold() for c in regra.window_class)
    return classes, titulos


def _montar_a_escolha_nova(nome: str) -> None:
    classes, titulos = _perfis_que_casam()
    linhas = []
    for jogo in _ESCOLHA.jogos:
        titulo = _ESCOLHA.titulos.get(jogo.chave, "")
        janelas = _ESCOLHA.janelas.get(jogo.chave, ()) or (jogo.chave,)
        tem = titulo in titulos if titulo else any(j.casefold() in classes for j in janelas)
        linhas.append(exp.JogoDaLista(jogo.chave, jogo.nome, tem))
    _ESCOLHA.miolo_novo = exp.escolha_miolo_html(nome, linhas)


@gesto("07-lancadores.html", "criar-perfil-do-jogo", grava="criar_para_o_jogo")
def criar_perfil_do_jogo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    chave = str(o.get("v") or "").strip()
    jogo = next((j for j in _ESCOLHA.jogos if j.chave == chave), None)
    if jogo is None:
        raise RuntimeError("Esse jogo não está mais na lista. Nada foi criado.")
    frase = _criar_o_perfil_de(ctx, p, jogo)
    _relatar("criar-perfil-do-jogo", frase)
    _montar_a_escolha_nova(_nome_da_escolha())
    return {**_resposta(VIGIA.agora(), ctx.state), "recado": frase}


def _nome_da_escolha() -> str:
    return next((x.nome for x in desenho.cartoes(VIGIA.agora()) if x.chave == _ESCOLHA.lancador),
                _ESCOLHA.lancador)


METODO_DA_RECARGA = "launch_env.refresh"

PONTE: set[str] = {"chamar", "chamar_detalhado", "resultado", "machine_declare", "escolher_arquivo",
                   "profile_reaplicar"}
METODOS: set[str] = {"machine.declare", METODO_DO_AGORA, METODO_DO_PARAR}


PAGINA = "07-lancadores.html"
PISO_DA_ABA = 14

PROVAS: list[dict[str, Any]] = []

SEM_ECO: tuple[str, ...] = (
           desenho.ADICIONAR, desenho.PROCURAR_O_ARQUIVO,
           "ligar-modificacao", "configurar-modificacao", "guardar-opcao-da-modificacao",
           exp.GESTO_DA_CONFIGURACAO_DO_LANCADOR, exp.GESTO_DO_SIM,
           "mais-da-modificacao", "instalar-modificacao", "escolher-arquivo-da-modificacao",
           exp.GESTO_DA_VITRINE,
           exp.GESTO_DE_IMPORTAR, exp.GESTO_DE_TIRAR, dtema.GESTO_DE_EXPORTAR,
           exp.GESTO_DO_PARAR, exp.GESTO_DA_CHAVE_DA_EXTENSAO,
           exp.GESTO_DE_ESCOLHER,
           exp.GESTO_DO_GUARDAR_LANCADOR,
           "ver-impedimentos", "resolver-impedimento", "resolver-todos-os-impedimentos",
           exp.GESTO_DO_LAYOUT, "identificar-lancador", "configurar-lancador",
           "criar-perfil-do-jogo")



METODO_DA_ACAO = "mods.acao"
METODO_DO_LIVRE = "mods.livre"
TETO_DO_EM_CURSO_S = 5.0
SEGUNDOS_DA_GRAVACAO = 160.0
LACO_MINIMO_S = 0.1


class _Viva:
    def __init__(self) -> None:
        self._trava = threading.Lock()
        self._envio = threading.Lock()
        self._zerar("")

    def _zerar(self, mod: str) -> None:
        self.mod = mod
        self.em_curso: dict[tuple[str, str], tuple[int, float]] = {}
        self.valor = 0.0
        self.ultimo_vivo = (float("-inf"), 0)
        self.solto_em = float("-inf")
        self.rastro: list[tuple[float, float]] = []
        self.gravando = False
        self.gravadas: list[tuple[float, float]] = []
        self.modo: str | None = None
        self.trecho: list[tuple[float, float]] = []
        self.ultimo: list[tuple[float, float]] = []
        self.laco: tuple[float, float] | None = None
        self.laco_ate = 0.0

    def _da(self, mod: str) -> None:
        if mod != self.mod:
            self._zerar(mod)

    def com_o_modo(self, mod: str, modo: str | None) -> None:
        with self._trava:
            self._da(mod)
            self.modo = modo

    def _anotar(self, t: float, valor: float) -> None:
        self.valor = valor
        self.rastro = [(a, v) for a, v in self.rastro if t - a <= 2 * exp.RASTRO_S]
        self.rastro.append((t, valor))
        if self.gravando:
            self.gravadas.append((t, valor))

    def _assentar(self, agora: float) -> None:
        if self.laco is None:
            return
        inicio, periodo = self.laco
        t0 = self.ultimo[0][0]
        desde = max(self.laco_ate, agora - 2 * exp.RASTRO_S)
        volta = max(0, int((desde - inicio) // periodo))
        while (base := inicio + volta * periodo) <= agora:
            for t, v in self.ultimo[:-1]:
                if desde < base + (t - t0) <= agora:
                    self._anotar(base + (t - t0), v)
            volta += 1
        self.laco_ate = agora

    def _soltar_no_modo(self, agora: float, modo: str | None) -> None:
        self.laco = None
        if modo == "soltar" and self.valor:
            self._anotar(agora, 0.0)
        elif modo == "repetir" and len(self.ultimo) >= 2 and (
                self.ultimo[-1][0] - self.ultimo[0][0] >= LACO_MINIMO_S):
            self.laco = (agora, self.ultimo[-1][0] - self.ultimo[0][0])
            self.laco_ate = agora - 1e-6
            self._assentar(agora)

    def marcar(self, mod: str, acao: str, alvo: str, serie: int) -> None:
        with self._trava:
            self._da(mod)
            self.em_curso[(acao, alvo)] = (serie, time.monotonic())

    def esperando(self, mod: str, estado: dict[str, Any] | None) -> frozenset[tuple[str, str]]:
        serie = estado.get("serie") if isinstance(estado, dict) else None
        with self._trava:
            if mod != self.mod:
                return frozenset()
            agora = time.monotonic()
            self.em_curso = {
                k: (s, t) for k, (s, t) in self.em_curso.items()
                if agora - t < TETO_DO_EM_CURSO_S and not (isinstance(serie, int) and serie > s)}
            return frozenset(self.em_curso)

    def enviar(self, mod: str, opcao_id: str, valor: float, *, vivo: int, carimbo: float,
               soltou: bool, ponte: Any) -> tuple[bool, str | None, Any] | None:
        with self._envio:
            with self._trava:
                self._da(mod)
                if soltou:
                    self.solto_em = max(self.solto_em, carimbo)
                elif (carimbo, vivo) <= self.ultimo_vivo or carimbo <= self.solto_em:
                    return None
                else:
                    self.ultimo_vivo = (carimbo, vivo)
                agora = time.monotonic()
                self._assentar(agora)
                if not soltou and self.laco is not None:
                    self.laco, self.trecho = None, []
                self._anotar(agora, valor)
                self.trecho.append((agora, valor))
                if soltou:
                    self.ultimo, self.trecho = self.trecho, []
                    self._soltar_no_modo(agora, self.modo)
                com_o_modo = {"modo": self.modo} if self.modo else {}
            return ponte.chamar_com_o_corpo(  # type: ignore[no-any-return]
                METODO_DO_LIVRE, mod=mod, id=opcao_id, valor=valor, soltou=soltou, **com_o_modo)

    def mudar_o_modo(self, mod: str, opcao_id: str, modo: str,
                     ponte: Any) -> tuple[bool, str | None, Any] | None:
        with self._envio:
            with self._trava:
                self._da(mod)
                if modo == self.modo:
                    return None
                antes = (self.modo, self.valor, list(self.rastro), list(self.gravadas), self.laco,
                         self.laco_ate)
                self.modo = modo
                if not self.rastro:
                    return None
                agora = time.monotonic()
                self._assentar(agora)
                valor = self.valor
                self._soltar_no_modo(agora, modo)
            resposta: tuple[bool, str | None, Any] = ponte.chamar_com_o_corpo(
                METODO_DO_LIVRE, mod=mod, id=opcao_id, valor=valor, soltou=True, modo=modo)
            if _a_recusa_do_soltar(resposta) is not None:
                with self._trava:
                    if mod == self.mod:
                        (self.modo, self.valor, self.rastro, self.gravadas, self.laco,
                         self.laco_ate) = antes
            return resposta

    def sem_a_extensao(self, mod: str, modo: str) -> None:
        with self._trava:
            self._da(mod)
            if modo == self.modo:
                return
            self.modo = modo
            if self.rastro:
                agora = time.monotonic()
                self._assentar(agora)
                self._soltar_no_modo(agora, modo)

    def modo_de(self, mod: str) -> str | None:
        with self._trava:
            return self.modo if mod == self.mod else None

    def ao_vivo(self, mod: str) -> exp.LivreAoVivo:
        with self._trava:
            if mod != self.mod:
                return exp.LivreAoVivo()
            agora = time.monotonic()
            self._assentar(agora)
            return exp.LivreAoVivo(self.valor, self.gravando, tuple(self.rastro), agora)

    def gravar(self, mod: str) -> list[tuple[float, float]] | None:
        with self._trava:
            self._da(mod)
            agora = time.monotonic()
            self._assentar(agora)
            if not self.gravando:
                self.gravando, self.gravadas = True, [(agora, self.valor)]
                return None
            self.gravando = False
            amostras, self.gravadas = [*self.gravadas, (agora, self.valor)], []
            return amostras


_VIVA = _Viva()


def passos_da_gravacao(amostras: Sequence[tuple[float, float]]) -> list[list[float]]:
    from hefesto_dualsense4unix.mods.valores_validos import PASSOS_DA_FORMA, SEGUNDOS_DO_PASSO

    if len(amostras) < 3:
        return []
    inicio = amostras[0][0]
    fim = min(amostras[-1][0], inicio + SEGUNDOS_DA_GRAVACAO)
    if fim - inicio <= 0:
        return []
    fatia = (fim - inicio) / PASSOS_DA_FORMA
    trechos = [(t, amostras[n + 1][0], v) for n, (t, v) in enumerate(amostras[:-1])]
    passos: list[list[float]] = []
    for n in range(PASSOS_DA_FORMA):
        a, b = inicio + n * fatia, inicio + (n + 1) * fatia
        soma = sum(v * (min(b, t1) - max(a, t0)) for t0, t1, v in trechos if t1 > a and t0 < b)
        forca = round(max(0.0, min(1.0, soma / fatia)), 2)
        if passos and passos[-1][0] == forca and passos[-1][1] + fatia <= SEGUNDOS_DO_PASSO:
            passos[-1][1] += fatia
        else:
            passos.append([forca, fatia])
    return [[f, max(0.01, round(s, 2))] for f, s in passos]


def _nome_da_forma_nova(formas: dict[str, Any]) -> str:
    n = 1
    while f"Meu {n}" in formas:
        n += 1
    return f"Meu {n}"


def _formas_do_livre_na_janela(item: _Instalada) -> dict[str, Any]:
    from hefesto_dualsense4unix.mods import opcoes

    livre = item.manifesto.opcao_livre if item.manifesto else None
    if livre is None:
        return {}
    return dict(opcoes.formas_do_livre(item.manifesto, {livre.id: _valor_na_janela(item, livre)}))


def _formas_da_janela(item: _Instalada) -> tuple[str, ...]:
    return tuple(_formas_do_livre_na_janela(item))


def _formas_da_opcao(manifesto: Any, opcao: Any, valores: dict[str, Any]) -> tuple[Any, ...]:
    from hefesto_dualsense4unix.mods import opcoes

    formas = opcoes.formas_da_opcao(manifesto, opcao, valores)
    return tuple((f, tuple((a, b) for a, b in passos)) for f, passos in formas.items())


def _livre_primeiro(manifesto: Any, valores: dict[str, Any]) -> list[tuple[str, Any]]:
    livre = manifesto.opcao_livre if manifesto else None
    return sorted(valores.items(), key=lambda par: livre is None or par[0] != livre.id)


def _o_modo_de(manifesto: Any, valores: dict[str, Any]) -> str:
    from hefesto_dualsense4unix.mods import opcoes

    chave = opcoes.chave_do_modo(manifesto)
    return str(valores.get(chave) or "") if chave else ""


def _estado_da_janela(manifesto: Any) -> dict[str, Any] | None:
    precisa = (_MEXIDA.agora or manifesto.aparelhos_acoes or manifesto.aparelhos_controles
               or _muda_com_o_estado(manifesto) or any(a.pedida for a in manifesto.acoes)
               or manifesto.preparar_de_novo
               or any(x.tipo == "atalho" or x.so_os_marcados for x in manifesto.opcoes))
    return _BARRAS.no_estado(_MEXIDA.mod, _AGORA.agora()) if precisa else None


def _muda_com_o_estado(manifesto: Any) -> bool:
    from hefesto_dualsense4unix.mods.manifesto import PRESENTE_NO_ESTADO
    from hefesto_dualsense4unix.mods.opcoes import CHAVES_DO_JOGO

    return any(x.tipo in CHAVES_DO_JOGO or PRESENTE_NO_ESTADO in (x.aparece_com or {})
               for x in manifesto.opcoes)


def _o_que_muda_a_janela(manifesto: Any, estado: dict[str, Any] | None
                         ) -> tuple[tuple[str, ...] | None, str, bool, bool, tuple[str, ...]]:
    lidos = (*sorted(exp.leituras_do_estado(estado)), *_o_que_as_pecas_leem(manifesto, estado),
             *_o_que_os_selos_leem(estado))
    if not _muda_com_o_estado(manifesto):
        return (), "", False, False, lidos
    from hefesto_dualsense4unix.integrations.leitor_do_estado import (
        ChavesDaMemoria,
        arquivo_das_chaves,
    )

    bruto = (estado or {}).get("presentes")
    presentes = tuple(n for n in bruto if isinstance(n, str)) if isinstance(bruto, list) else None
    jogo = _MEXIDA.jogo[0]
    return (presentes, jogo, bool(jogo) and ChavesDaMemoria(arquivo_das_chaves()).ligada(jogo),
            _o_nativo_ligado(jogo), lidos)


def _o_que_os_selos_leem(estado: dict[str, Any] | None) -> tuple[str, ...]:
    trilhas = exp.trilhas_do_estado(estado)
    if trilhas is None:
        return ()
    situacao = (estado or {}).get("situacao")
    calado = (str(situacao.get("frase") or "") if isinstance(situacao, dict)
              and situacao.get("estado") == "calado" else None)
    return (*(f"trilha:{t}={v}" for t, v in sorted(trilhas.items())),
            f"em-cena:{(estado or {}).get('jogo')}", f"calado:{calado}")


def _appid_da_chave(jogo: str) -> str:
    appid = jogo.removeprefix("steam_app_")
    return appid if appid != jogo and appid.isdigit() else ""


def _o_nativo_ligado(jogo: str) -> bool:
    from hefesto_dualsense4unix.integrations.escada_de_rotas import trilha_ligada

    appid = _appid_da_chave(jogo)
    return bool(appid) and trilha_ligada(appid)


def _o_que_as_pecas_leem(manifesto: Any, estado: dict[str, Any] | None) -> tuple[str, ...]:
    tipos = {x.tipo for x in manifesto.opcoes}
    cegas = sorted(i for i, x in exp.leituras_do_estado(estado).items() if x.get("cego") is True)
    jogo = (estado or {}).get("jogo") if any(
        x.tipo == "jogos" and x.so_os_marcados for x in manifesto.opcoes) else ""
    return (f"modo:{_MEXIDA.modo if 'atalho' in tipos else ''}",
            f"preparando:{(estado or {}).get('preparando') is True}",
            *(f"cego:{i}" for i in cegas),
            f"jogo:{jogo if isinstance(jogo, str) else ''}")


def _redesenhar_se_mudou(instaladas: Sequence[_Instalada]) -> None:
    if _MEXIDA.vivas is None or not (_MEXIDA.html_mod and _MEXIDA.mod):
        return
    item = next((i for i in instaladas if i.entrada.id == _MEXIDA.mod), None)
    if item is None or item.manifesto is None:
        return
    if (_o_que_muda_a_janela(item.manifesto, _AGORA.agora()) != _MEXIDA.vivas
            or _as_opcoes_no_disco(_MEXIDA.mod) != _MEXIDA.opcoes_vistas
            or _o_perfil_ativo() != _MEXIDA.perfil_da_janela):
        with contextlib.suppress(RuntimeError):
            _montar_a_janela_da_extensao(_MEXIDA.mod, item)


@gesto("07-lancadores.html", exp.GESTO_DA_MEMORIA, grava="_gravar_a_memoria_do_jogo")
def memoria_do_jogo_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    mod_id = _id_do_clique(o, exp.GESTO_DA_MEMORIA)
    item = _a_instalada(mod_id)
    vivas = _o_que_muda_a_janela(item.manifesto, _AGORA.ler(mod_id, p)) if item.manifesto else None
    jogo = _o_jogo_da_janela(item)
    if not (vivas and jogo):
        raise RuntimeError(SEM_JOGO_NA_JANELA)
    ligar = not vivas[2]
    anticheat = _anticheat_de(jogo) if ligar else ""
    if anticheat and _MEXIDA.aviso_da_memoria[:2] != (mod_id, jogo):
        from hefesto_dualsense4unix.integrations.leitor_do_estado import AvisoDoAnticheatError

        try:
            _gravar_a_memoria_do_jogo(jogo, True, anticheat, aviso_visto=False)
        except AvisoDoAnticheatError as aviso:
            _MEXIDA.aviso_da_memoria = (mod_id, jogo, str(aviso))
    else:
        _gravar_a_memoria_do_jogo(jogo, ligar, anticheat, aviso_visto=bool(anticheat),
                                  carregador=getattr(item.manifesto, "carregador", None) or "")
        _MEXIDA.aviso_da_memoria = ()
    _montar_a_janela_da_extensao(mod_id, item)
    return _a_pintura_agora(ctx)


SEM_JOGO_NA_JANELA = "O perfil em uso não tem jogo. Nada foi gravado."


@gesto("07-lancadores.html", exp.GESTO_DO_NATIVO, grava="_gravar_a_chave_do_nativo")
def nativo_do_jogo_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    mod_id = _id_do_clique(o, exp.GESTO_DO_NATIVO)
    item = _a_instalada(mod_id)
    jogo = _o_jogo_da_janela(item)
    if not (item.manifesto and jogo):
        raise RuntimeError(SEM_JOGO_NA_JANELA)
    appid = _appid_da_chave(jogo)
    if not appid:
        raise RuntimeError("Este jogo não abre pela Steam. Nada foi gravado.")
    _gravar_a_chave_do_nativo(appid, not _o_nativo_ligado(jogo))
    _montar_a_janela_da_extensao(mod_id, item)
    return _a_pintura_agora(ctx)


def _gravar_a_chave_do_nativo(appid: str, ligada: bool) -> None:
    from hefesto_dualsense4unix.integrations.escada_de_rotas import gravar_a_chave

    gravar_a_chave(appid, ligada)


def _gravar_a_memoria_do_jogo(jogo: str, ligada: bool, anticheat: str, *,
                              aviso_visto: bool, carregador: str = "") -> None:
    from hefesto_dualsense4unix.integrations.leitor_do_estado import (
        ChavesDaMemoria,
        arquivo_das_chaves,
    )

    ChavesDaMemoria(arquivo_das_chaves()).gravar(jogo, ligada, anticheat=anticheat,
                                                 aviso_visto=aviso_visto, carregador=carregador)


def _anticheat_de(jogo: str) -> str:
    from hefesto_dualsense4unix.integrations.leitor_do_estado import anticheat_do_jogo
    from hefesto_dualsense4unix.integrations.prontuario_dos_jogos import jogos_instalados

    appid = jogo.removeprefix("steam_app_")
    raiz = next((r for a, _nome, r in jogos_instalados() if a == appid), None)
    return anticheat_do_jogo(raiz, appid)


def _aba_dos_controles(manifesto: Any) -> str:
    return str(manifesto.aparelhos_controles.grupo) if manifesto.aparelhos_controles else ""


def _acao_da_janela(a: Any) -> exp.AcaoDaJanela:
    return exp.AcaoDaJanela(a.id, a.rotulo, a.grupo or "", a.icone or "", a.cartao or "",
                            a.pedida, a.dica or "", a.copia)


def _aparelhos_da_janela(manifesto: Any) -> exp.AparelhosDaJanela | None:
    geridos = manifesto.aparelhos_acoes
    if geridos is None:
        return None
    b = geridos.barra
    barra = (exp.BarraDaJanela(b.id, b.rotulo, b.minimo, b.maximo, b.passo, b.degraus or 0,
                               b.dica or "", _BARRAS.vez) if b is not None else None)
    return exp.AparelhosDaJanela(tuple(_acao_da_janela(a) for a in geridos.acoes),
                                 geridos.grupo or "", barra)


def _pecas_da_janela(manifesto: Any, mod_id: str) -> dict[str, Any]:
    return {"acoes": tuple(_acao_da_janela(a) for a in manifesto.acoes),
            "aparelhos": _aparelhos_da_janela(manifesto),
            "em_curso": _VIVA.esperando(mod_id, _AGORA.agora()),
            "livre": _VIVA.ao_vivo(mod_id), "controles": _aba_dos_controles(manifesto),
            "armada": _armada_de(mod_id), "agora_em": manifesto.agora_em,
            "dica_da_chave": _dica_da_chave(manifesto)}


def _dica_da_chave(manifesto: Any) -> str:
    chave = next((x for x in manifesto.opcoes if x.id == manifesto.chave), None)
    return (chave.dica or "") if chave is not None else ""


def _armada_de(mod_id: str) -> tuple[str, ...]:
    return _MEXIDA.armada[1:] if _MEXIDA.armada[:1] == (mod_id,) else ()


def _pede_o_segundo_clique(mod_id: str, acao: str, alvo: str) -> bool:
    item = _a_instalada_ou_nada(mod_id)
    manifesto = item.manifesto if item else None
    if manifesto is None:
        return False
    geridos = manifesto.aparelhos_acoes
    lista = (geridos.acoes if geridos else ()) if alvo else manifesto.acoes
    return any(a.id == acao and a.icone == exp.ICONE_QUE_CONFIRMA for a in lista)


def _com_os_aparelhos(carga: dict[str, Any]) -> dict[str, Any]:
    if not (_MEXIDA.html_mod and _MEXIDA.mod):
        return carga
    item = next((i for i in REGISTRO.ler() if i.entrada.id == _MEXIDA.mod), None)
    manifesto = item.manifesto if item else None
    if item is None or manifesto is None:
        return carga
    mod_id, blocos = _MEXIDA.mod, carga["blocos"]
    estado = _BARRAS.no_estado(mod_id, _AGORA.agora())
    aparelhos = _aparelhos_da_janela(manifesto)
    em_curso = _VIVA.esperando(mod_id, estado)
    armada = _armada_de(mod_id)
    aba_cc = _aba_dos_controles(manifesto)
    vivo = _vivo_da_janela(manifesto, estado)
    gestao = (exp.Gestao(mod_id, aparelhos, estado, em_curso, armada, _MEXIDA.desligada,
                         bool(aba_cc) and aba_cc == aparelhos.grupo, vivo)
              if aparelhos else None)
    if gestao and gestao.aparelhos.grupo:
        if not _BARRAS.sob_o_dedo(mod_id):
            blocos["#mod-aparelhos"] = exp.aparelhos_geridos_html(gestao)
    elif gestao and _MEXIDA.agora:
        blocos["#mod-agora"] = exp.agora_html(
            _MEXIDA.agora, estado, processo=exp.processo_de(item.entrada.ligada, item.estado),
            porque=item.porque, gestao=gestao, ligas=_MEXIDA.ligas,
            vivo=vivo, mod=mod_id,
            ultimas=_ultimas_da_janela(estado), agora_em=_MEXIDA.agora_em)
    if aba_cc and not (gestao and gestao.controles):
        blocos["#mod-controles"] = exp.controles_dos_aparelhos_html(mod_id, estado, em_curso,
                                                                    _MEXIDA.desligada, vivo)
    acoes = tuple(_acao_da_janela(a) for a in manifesto.acoes)
    if acoes or (aparelhos and aparelhos.grupo) or aba_cc:
        grupos = [exp.OpcaoDaJanela(mod_id, o.id, o.rotulo, o.tipo, "", grupo=o.grupo or "")
                  for o in manifesto.opcoes if o.tipo != "livre" and o.id != manifesto.chave]
        for n, acoes_da_aba in exp.acoes_por_aba(grupos, acoes, aparelhos, aba_cc,
                                                 tuple(manifesto.abas)).items():
            blocos[f"#mod-acoes-{n}"] = exp.barra_de_acoes_html(
                mod_id, acoes_da_aba, em_curso, _armada_de(mod_id), _MEXIDA.desligada,
                _MEXIDA.vereditos, estado=estado)
        for cartao, botoes in exp.acoes_dos_cartoes_html(
                mod_id, acoes, em_curso, _armada_de(mod_id), _MEXIDA.desligada,
                _MEXIDA.vereditos, estado).items():
            blocos[f"#{exp.id_do_cartao(cartao)}"] = botoes
    blocos.update(_blocos_dos_sentidos(manifesto, estado))
    if manifesto.opcao_livre is not None:
        blocos["#mod-livre-rastro"] = exp.rastro_html(_VIVA.ao_vivo(mod_id))
        blocos["#mod-livre-alvos"] = exp.alvos_do_livre_html(gestao)
        carga.setdefault("mesa", {})[exp.CAMPO_DA_BARRA_FORA] = exp.dica_da_barra_fora(
            manifesto.nome, exp.processo_de(item.entrada.ligada, item.estado), gestao)
    return carga


def _partes_do_clique(o: dict[str, Any], gesto_: str, quantas: int) -> list[str]:
    partes = _id_do_clique(o, gesto_).split(":", quantas - 1)
    return partes + [""] * (quantas - len(partes))


@gesto("07-lancadores.html", exp.GESTO_DA_ACAO)
def acao_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    mod_id, acao, alvo = _partes_do_clique(o, exp.GESTO_DA_ACAO, 3)
    if not acao:
        raise RuntimeError("O clique não disse qual ação. Nada foi enviado.")
    armar = (mod_id, acao, alvo)
    if _MEXIDA.armada != armar and _pede_o_segundo_clique(mod_id, acao, alvo):
        _MEXIDA.armada = armar
        return _a_pintura_agora(ctx)
    _MEXIDA.armada = ()
    params: dict[str, Any] = {"mod": mod_id, "acao": acao}
    if alvo:
        params["alvo"] = alvo
    if alvo and acao == exp.ACAO_DE_LIGAR:
        params["valor"] = str(o.get("ligado") or "") == "1"
    antes = _AGORA.ler(mod_id, p) if _MEXIDA.mod == mod_id else None
    if alvo and o.get("quer") is None and str(o.get("tipoDoCampo") or "") == "range":
        if str(o.get("evento") or "") != "change":
            return None
        params["valor"] = _valor_do_controle(antes, alvo, acao, str(o.get("valor")))
    elif alvo and o.get("quer") is not None:
        params["valor"] = _valor_do_controle(antes, alvo, acao, str(o.get("quer")))
    ok, motivo, corpo = p.chamar_com_o_corpo(METODO_DA_ACAO, **params)
    if not ok:
        raise RuntimeError(motivo or "O serviço não respondeu. Nada foi enviado.")
    if not (isinstance(corpo, dict) and corpo.get("enviada") is True):
        raise RuntimeError(_nao_esta_rodando(mod_id))
    if not alvo and "respondeu" in corpo:
        veredito = (exp.veredito_da_resposta(corpo.get("resposta"))
                    if corpo.get("respondeu") is True
                    else exp.Veredito(exp.SEM_RESPOSTA_A_TEMPO, False))
        if veredito is None:
            _MEXIDA.vereditos.pop(acao, None)
        else:
            _MEXIDA.vereditos[acao] = veredito
        _AGORA.esquecer()
        _redesenhar_a_janela(mod_id)
        return _a_pintura_agora(ctx)
    serie = antes.get("serie") if isinstance(antes, dict) else None
    _VIVA.marcar(mod_id, acao, alvo, serie if isinstance(serie, int) else 0)
    _AGORA.esquecer()
    return _a_pintura_agora(ctx)


@gesto("07-lancadores.html", exp.GESTO_DE_COPIAR,
       grava="põe o texto da ação na área de transferência")
def copiar_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    mod_id, acao, _alvo = _partes_do_clique(o, exp.GESTO_DE_COPIAR, 3)
    manifesto = getattr(_a_instalada_ou_nada(mod_id), "manifesto", None)
    acoes = tuple(_acao_da_janela(a) for a in manifesto.acoes) if manifesto else ()
    texto, recusa = exp.copia_da_acao(acoes, _AGORA.ler(mod_id, p), acao)
    if recusa:
        raise RuntimeError(recusa)
    if not _area.por(texto):
        raise RuntimeError("Não consegui usar a área de transferência.")


def _redesenhar_a_janela(mod_id: str) -> None:
    if _MEXIDA.mod == mod_id and _MEXIDA.html_mod:
        with contextlib.suppress(RuntimeError):
            _montar_a_janela_da_extensao(mod_id, _a_instalada(mod_id))


def _valor_do_controle(estado: dict[str, Any] | None, alvo: str, controle_id: str,
                       quer: str) -> bool | str:
    aparelho = next((a for a in exp.com_controles(estado) if a.get("id") == alvo), None)
    controle = next((c for c in (aparelho or {}).get("controles") or []
                     if c.get("id") == controle_id), None)
    if controle is None:
        raise RuntimeError("Este controle não está mais no aparelho. Nada foi enviado.")
    if controle.get("tipo") == "deslizante":
        from hefesto_dualsense4unix.mods.porta import passo_do_deslizante

        try:
            return passo_do_deslizante(controle, quer)
        except ValueError:
            raise RuntimeError("O deslizante não disse o valor. Nada foi enviado.") from None
    return quer == "1" if controle.get("tipo") == "chave" else quer


def _nao_esta_rodando(mod_id: str) -> str:
    return f"{_a_instalada(mod_id).entrada.nome} não está rodando: nada foi enviado."


def _a_recusa_do_soltar(resposta: tuple[bool, str | None, Any] | None) -> str | None:
    if resposta is None:
        return None
    ok, motivo, corpo = resposta
    if not ok:
        return motivo or "O serviço não respondeu. Nada foi enviado."
    return None if isinstance(corpo, dict) and corpo.get("enviado") is True else ""


def _o_modo_na_extensao(mod_id: str, opcao_id: str, modo: str, p: Any) -> str | None:
    porque = _a_recusa_do_soltar(_VIVA.mudar_o_modo(mod_id, opcao_id, modo, p))
    if porque == "":
        _VIVA.sem_a_extensao(mod_id, modo)
        return None
    return porque


def _desfazer_o_modo(mod_id: str, p: Any) -> str | None:
    from hefesto_dualsense4unix.mods import opcoes

    item = _a_instalada_ou_nada(mod_id)
    manifesto = item.manifesto if item else None
    livre = manifesto.opcao_livre if manifesto else None
    chave = opcoes.chave_do_modo(manifesto) if manifesto else None
    if manifesto is None or livre is None or chave is None:
        return None
    guardado = str(opcoes.ler(manifesto, _lugares())[chave])
    return _o_modo_na_extensao(mod_id, livre.id, guardado, p)


@gesto("07-lancadores.html", exp.GESTO_DO_CONTROLE_VIVO)
def controle_vivo_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    mod_id, numero = _partes_do_clique(o, exp.GESTO_DO_CONTROLE_VIVO, 2)
    if _MEXIDA.mod != mod_id:
        raise RuntimeError("Esta janela já fechou. Nada foi alterado.")
    _MEXIDA.controle_vivo = int(numero) if numero.isdigit() else None
    _montar_a_janela_da_extensao(mod_id)
    return _a_pintura_agora(ctx)


@gesto("07-lancadores.html", exp.GESTO_DO_ALVO)
def clicar_no_alvo(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """O alvo da faixa «Ao vivo»: a conta e a trilha são da tela (a janela conta o clique que
    chega); nada se grava nem se repinta."""
    return None


@gesto("07-lancadores.html", exp.GESTO_DE_ZERAR_O_ALVO)
def zerar_o_alvo(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """O «Zerar» da faixa «Ao vivo»: a tela zera a conta e a trilha; nada se grava."""
    return None


@gesto("07-lancadores.html", exp.GESTO_DO_BOTAO)
def escolher_o_botao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """O chip da vista e a etiqueta do botão (``mod:opção:botão``): da tela, nada se grava."""
    mod_id, opcao_id, botao = _partes_do_clique(o, exp.GESTO_DO_BOTAO, 3)
    if _MEXIDA.mod != mod_id:
        raise RuntimeError("Esta janela já fechou. Nada foi alterado.")
    item = _a_instalada(mod_id)
    if not botao:
        _MEXIDA.vista = (mod_id, opcao_id if opcao_id == exp.VISTA_DO_CONTROLE else "")
    else:
        opcao = next((x for x in item.manifesto.opcoes if x.id == opcao_id
                      and x.tipo == "botao_acao"), None)
        if opcao is None or botao not in exp.linhas_da_grade(opcao.botoes):
            raise RuntimeError("Qual botão? O clique não disse. Nada foi alterado.")
        _MEXIDA.vista, _MEXIDA.botao = (mod_id, exp.VISTA_DO_CONTROLE), (mod_id, opcao_id, botao)
        _MEXIDA.aba = opcao.grupo or ""
    _MEXIDA.tecla = ()
    _montar_a_janela_da_extensao(mod_id, item)
    return _a_pintura_agora(ctx)


@gesto("07-lancadores.html", exp.GESTO_DA_ABA)
def aba_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    mod_id, aba = _partes_do_clique(o, exp.GESTO_DA_ABA, 2)
    if str(o.get("evento") or "") != "change" or _MEXIDA.mod != mod_id:
        return None
    _MEXIDA.aba = aba
    if not _MEXIDA.armada:
        return None
    _MEXIDA.armada = ()
    return _a_pintura_agora(ctx)


@gesto("07-lancadores.html", exp.GESTO_DO_CANCELAR)
def cancelar_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    mod_id = _id_do_clique(o, exp.GESTO_DO_CANCELAR)
    recusa = _desfazer_o_modo(mod_id, p)
    if recusa is not None:
        raise RuntimeError(recusa)
    if _MEXIDA.mod == mod_id:
        _montar_a_janela_da_extensao(mod_id)
    return _a_pintura_agora(ctx)


def _do_trilho(o: dict[str, Any], gesto_: str) -> tuple[str, str, float]:
    mod_id, opcao_id = _partes_do_clique(o, gesto_, 2)
    try:
        valor = float(str(o.get("valor") or "0")) / 100
    except ValueError as erro:
        raise RuntimeError("A barra não disse a força. Nada foi enviado.") from erro
    return mod_id, opcao_id, max(0.0, min(1.0, valor))


def _numero(texto: Any) -> float:
    try:
        return float(str(texto or "0"))
    except ValueError:
        return 0.0


def _sem_alvo(mod_id: str) -> bool:
    item = _a_instalada_ou_nada(mod_id)
    aparelhos = _aparelhos_da_janela(item.manifesto) if item and item.manifesto else None
    if not aparelhos:
        return False
    return exp.sem_alvo(exp.Gestao(mod_id, aparelhos, _AGORA.agora(), frozenset()))


@gesto("07-lancadores.html", exp.GESTO_DO_LIVRE)
def mover_o_livre_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    mod_id, opcao_id, valor = _do_trilho(o, exp.GESTO_DO_LIVRE)
    if _sem_alvo(mod_id):
        return {}
    _VIVA.enviar(mod_id, opcao_id, valor, vivo=int(_numero(o.get("vivo"))),
                 carimbo=_numero(o.get("carimbo")), soltou=False, ponte=p)
    return {}


@gesto("07-lancadores.html", exp.GESTO_DE_SOLTAR)
def soltar_o_livre_da_modificacao(ctx: Contexto, o: dict[str, Any],
                                  p: Any) -> dict[str, Any] | None:
    _MEXIDA.armada = ()
    if str(o.get("evento") or "") != "change":
        return None
    mod_id, opcao_id, valor = _do_trilho(o, exp.GESTO_DE_SOLTAR)
    if _sem_alvo(mod_id):
        raise RuntimeError(f"{exp.DICA_DA_BARRA_SEM_ALVO} Nada foi enviado.")
    resposta = _VIVA.enviar(mod_id, opcao_id, valor, vivo=0, carimbo=_numero(o.get("carimbo")),
                            soltou=True, ponte=p)
    ok, motivo, corpo = resposta or (True, None, {"enviado": True})
    if not ok:
        raise RuntimeError(motivo or "O serviço não respondeu. Nada foi enviado.")
    if not (isinstance(corpo, dict) and corpo.get("enviado") is True):
        raise RuntimeError(_nao_esta_rodando(mod_id))
    return _a_pintura_agora(ctx)


def _o_livre_de(item: _Instalada, opcao_id: str) -> Any:
    livre = item.manifesto.opcao_livre if item.manifesto else None
    if livre is None or livre.id != opcao_id:
        raise RuntimeError("Esta extensão não tem esse controle livre. Nada foi guardado.")
    return livre


def _validada(opcao: Any, valor: Any, item: _Instalada) -> Any:
    from hefesto_dualsense4unix.mods import opcoes

    efeitos = item.manifesto is not None and opcoes.por_botao_dos_efeitos(
        item.manifesto, opcao) is not None
    extras = tuple(_formas_da_janela(item)) if efeitos else ()
    nome = opcoes.nome_de_conexao(valor) if item.manifesto is not None and (
        opcoes.escolha_de_conexao(item.manifesto, opcao)) else None
    with _dizendo_a_recusa():
        return opcoes.validar(opcao, valor,
                              formas_extras=(*extras, nome) if nome is not None else extras)


@gesto("07-lancadores.html", exp.GESTO_DE_GRAVAR, grava="_guardar_a_opcao_da_modificacao")
def gravar_o_livre_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    from hefesto_dualsense4unix.mods.manifesto import FORMAS_POR_OPCAO

    mod_id, opcao_id = _partes_do_clique(o, exp.GESTO_DE_GRAVAR, 2)
    item = _a_instalada(mod_id)
    livre = _o_livre_de(item, opcao_id)
    formas = _formas_do_livre_na_janela(item)
    gravando = _VIVA.ao_vivo(mod_id).gravando
    if not gravando and _sem_alvo(mod_id):
        raise RuntimeError(f"{exp.DICA_DA_BARRA_SEM_ALVO} Nada foi gravado.")
    if len(formas) >= FORMAS_POR_OPCAO and not gravando:
        raise RuntimeError(
            f"Já há {FORMAS_POR_OPCAO} formas gravadas: esqueça uma antes de gravar.")
    amostras = _VIVA.gravar(mod_id)
    recado = ""
    if amostras is not None:
        passos = passos_da_gravacao(amostras)
        if not passos:
            recado = "Nada foi arrastado enquanto gravava: nenhuma forma nova."
        else:
            nome = _nome_da_forma_nova(formas)
            _guardar_a_opcao_da_modificacao(
                item, {livre.id: _validada(livre, {**formas, nome: passos}, item)})
            recado = f"«{nome}» gravada: já está na escolha dos botões."
    _montar_a_janela_da_extensao(mod_id)
    carga = _a_pintura_agora(ctx)
    return {**carga, "recado": recado} if recado else carga


@gesto("07-lancadores.html", exp.GESTO_DE_ESQUECER_A_FORMA,
       grava="_guardar_a_opcao_da_modificacao")
def esquecer_a_forma_do_livre(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    from hefesto_dualsense4unix.mods import opcoes

    mod_id, opcao_id, nome = _partes_do_clique(o, exp.GESTO_DE_ESQUECER_A_FORMA, 3)
    item = _a_instalada(mod_id)
    livre = _o_livre_de(item, opcao_id)
    formas = _formas_do_livre_na_janela(item)
    if nome not in formas:
        raise RuntimeError("Essa forma não está gravada. Nada foi esquecido.")
    valores = {livre.id: _validada(livre, {f: s for f, s in formas.items() if f != nome}, item)}
    atuais = opcoes.ler(item.manifesto, _lugares()) if item.manifesto else {}
    for opcao in (item.manifesto.opcoes if item.manifesto else ()):
        atual = atuais.get(opcao.id)
        if opcao.tipo == "escolha" and atual == nome:
            valores[opcao.id] = opcoes.padrao_de(opcao)
        elif opcao.tipo == "por_botao" and isinstance(atual, dict) and nome in atual.values():
            valores[opcao.id] = _validada(
                opcao, {b: f for b, f in atual.items() if f != nome}, item)
    _guardar_a_opcao_da_modificacao(item, valores)
    _montar_a_janela_da_extensao(mod_id)
    return {**_a_pintura_agora(ctx), "recado": f"«{nome}» esquecida."}


@gesto("07-lancadores.html", exp.GESTO_DO_MODO, grava="_guardar_a_opcao_da_modificacao")
def modo_do_livre_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    from hefesto_dualsense4unix.mods import opcoes

    mod_id, opcao_id, modo = _partes_do_clique(o, exp.GESTO_DO_MODO, 3)
    item = _a_instalada(mod_id)
    livre = _o_livre_de(item, opcao_id)
    chave = opcoes.chave_do_modo(item.manifesto)
    if chave is None:
        raise RuntimeError("Este controle livre não tem modos. Nada foi guardado.")
    with _dizendo_a_recusa():
        certo = opcoes.modo_valido(modo)
    recusa = _o_modo_na_extensao(mod_id, livre.id, certo, p)
    if recusa is not None:
        _montar_a_janela_da_extensao(mod_id)
        raise RuntimeError(recusa)
    try:
        _guardar_a_opcao_da_modificacao(item, {chave: certo})
    except RuntimeError:
        _VIVA.com_o_modo(mod_id, certo)
        _desfazer_o_modo(mod_id, p)
        raise
    _montar_a_janela_da_extensao(mod_id)
    return _a_pintura_agora(ctx)


METODO_DA_OPCAO = "mods.opcao"


class _OpcoesVivas:
    def __init__(self) -> None:
        self._trava = threading.Lock()
        self._ultimo: dict[tuple[str, str], float] = {}

    def soltou(self, mod: str, opcao_id: str, carimbo: float) -> None:
        with self._trava:
            chave = (mod, opcao_id)
            self._ultimo[chave] = max(self._ultimo.get(chave, float("-inf")), carimbo)

    def enviar(self, mod: str, opcao_id: str, valor: float, carimbo: float,
               ponte: Any) -> tuple[bool, str | None, Any] | None:
        with self._trava:
            chave = (mod, opcao_id)
            if carimbo <= self._ultimo.get(chave, float("-inf")):
                return None
            self._ultimo[chave] = carimbo
            numero: int | float = int(valor) if float(valor).is_integer() else valor
            return ponte.chamar_com_o_corpo(  # type: ignore[no-any-return]
                METODO_DA_OPCAO, mod=mod, id=opcao_id, valor=numero)


_OPCOES_VIVAS = _OpcoesVivas()


@gesto("07-lancadores.html", exp.GESTO_DA_OPCAO_VIVA)
def arrastar_a_opcao_da_modificacao(ctx: Contexto, o: dict[str, Any],
                                    p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    mod_id, opcao_id = _partes_do_clique(o, exp.GESTO_DA_OPCAO_VIVA, 2)
    valor = _valor_do_deslizante(o)
    if valor is None or not _vale_agora(_a_instalada(mod_id), opcao_id):
        return {}
    _OPCOES_VIVAS.enviar(mod_id, opcao_id, valor, _numero(o.get("carimbo")), p)
    return {}


def _vale_agora(item: _Instalada, opcao_id: str) -> bool:
    from hefesto_dualsense4unix.mods import opcoes

    escolhido, em_cena = _o_jogo_da_janela(item), _o_jogo_em_cena()
    if escolhido:
        return escolhido == em_cena
    return not (em_cena and item.manifesto is not None
                and opcao_id in opcoes.do_jogo(item.manifesto, em_cena, _lugares()))


BARRA_SOB_O_DEDO_S = 1.5


class _Barras:
    def __init__(self) -> None:
        self._trava = threading.Lock()
        self._ultimo: dict[tuple[str, str, str], float] = {}
        self._mexida: dict[str, float] = {}
        self._pedidos: dict[tuple[str, str, str], tuple[float, int, float]] = {}
        self.vez = 0

    def arrastar(self, mod: str, barra: str, alvo: str, valor: float, carimbo: float,
                 ponte: Any) -> tuple[bool, str | None, Any] | None:
        with self._trava:
            chave = (mod, barra, alvo)
            if carimbo <= self._ultimo.get(chave, float("-inf")):
                return None
            self._ultimo[chave] = carimbo
            self._mexida[mod] = time.monotonic()
            return ponte.chamar_com_o_corpo(  # type: ignore[no-any-return]
                METODO_DA_ACAO, mod=mod, acao=barra, alvo=alvo, valor=_inteiro_ou(valor),
                soltou=False)

    def soltar(self, mod: str, barra: str, alvo: str, valor: float, carimbo: float, serie: int,
               ponte: Any) -> tuple[bool, str | None, Any]:
        with self._trava:
            chave = (mod, barra, alvo)
            self._ultimo[chave] = max(self._ultimo.get(chave, float("-inf")), carimbo)
            self._mexida.pop(mod, None)
            self.vez += 1
            resposta = ponte.chamar_com_o_corpo(
                METODO_DA_ACAO, mod=mod, acao=barra, alvo=alvo, valor=_inteiro_ou(valor),
                soltou=True)
            ok, _motivo, corpo = resposta
            if ok and isinstance(corpo, dict) and corpo.get("enviada") is True:
                self._pedidos[chave] = (valor, serie, time.monotonic())
            return resposta  # type: ignore[no-any-return]

    def sob_o_dedo(self, mod: str) -> bool:
        with self._trava:
            return time.monotonic() - self._mexida.get(mod, float("-inf")) < BARRA_SOB_O_DEDO_S

    def no_estado(self, mod: str, estado: dict[str, Any] | None) -> dict[str, Any] | None:
        serie = estado.get("serie") if isinstance(estado, dict) else None
        with self._trava:
            agora = time.monotonic()
            self._pedidos = {
                k: (v, s, t) for k, (v, s, t) in self._pedidos.items()
                if agora - t < TETO_DO_EM_CURSO_S and not (isinstance(serie, int) and serie > s)}
            pedidos = {a: v for (m, _b, a), (v, _s, _t) in self._pedidos.items() if m == mod}
        if not pedidos or not isinstance(estado, dict):
            return estado
        aparelhos = [
            {**ap, "barra": pedidos[ap["id"]]}
            if isinstance(ap, dict) and ap.get("id") in pedidos else ap
            for ap in estado.get("aparelhos") or []]
        return {**estado, "aparelhos": aparelhos}


def _inteiro_ou(valor: float) -> int | float:
    return int(valor) if float(valor).is_integer() else valor


_BARRAS = _Barras()


def _valor_do_deslizante(o: dict[str, Any]) -> float | None:
    try:
        valor = float(str(o.get("valor")))
    except ValueError:
        valor = math.nan
    return valor if math.isfinite(valor) else None


@gesto("07-lancadores.html", exp.GESTO_DA_BARRA_VIVA)
def arrastar_a_barra_do_aparelho(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _MEXIDA.armada = ()
    mod_id, barra_id, alvo = _partes_do_clique(o, exp.GESTO_DA_BARRA_VIVA, 3)
    valor = _valor_do_deslizante(o)
    if valor is None or not (barra_id and alvo):
        return {}
    _BARRAS.arrastar(mod_id, barra_id, alvo, valor, _numero(o.get("carimbo")), p)
    return {}


@gesto("07-lancadores.html", exp.GESTO_DE_SOLTAR_A_BARRA)
def soltar_a_barra_do_aparelho(ctx: Contexto, o: dict[str, Any],
                               p: Any) -> dict[str, Any] | None:
    if str(o.get("evento") or "") != "change":
        return None
    _MEXIDA.armada = ()
    mod_id, barra_id, alvo = _partes_do_clique(o, exp.GESTO_DE_SOLTAR_A_BARRA, 3)
    valor = _valor_do_deslizante(o)
    if valor is None or not (barra_id and alvo):
        raise RuntimeError("A barra não disse o valor. Nada foi enviado.")
    antes = _AGORA.ler(mod_id, p) if _MEXIDA.mod == mod_id else None
    serie = antes.get("serie") if isinstance(antes, dict) else None
    ok, motivo, corpo = _BARRAS.soltar(mod_id, barra_id, alvo, valor,
                                       _numero(o.get("carimbo")),
                                       serie if isinstance(serie, int) else 0, p)
    _AGORA.esquecer()
    if not ok:
        raise RuntimeError(motivo or "O serviço não respondeu. Nada foi enviado.")
    if not (isinstance(corpo, dict) and corpo.get("enviada") is True):
        raise RuntimeError(_nao_esta_rodando(mod_id))
    return _a_pintura_agora(ctx)


METODO_DA_MENSAGEM = "mods.mensagem"
PRAZO_DA_MENSAGEM_S = 1.5


@gesto("07-lancadores.html", exp.GESTO_DA_PAGINA)
def mensagem_da_pagina_da_modificacao(ctx: Contexto, o: dict[str, Any],
                                      p: Any) -> dict[str, Any]:
    import json

    mod_id = str(o.get("v") or "")
    try:
        pedido = json.loads(str(o.get("valor") or ""))
        n = int(pedido["n"])
    except (ValueError, TypeError, KeyError):
        return {}
    volta: dict[str, Any] = {"n": n, "ok": False, "dados": None}
    if _tamanho_da_pagina(pedido.get("dados")) > exp.TETO_DA_MENSAGEM_DA_PAGINA:
        volta["erro"] = "A mensagem passa de 64 KB."
        return {"mesa": {exp.CAMPO_DA_RESPOSTA: json.dumps(volta, ensure_ascii=False)}}
    try:
        corpo = p.resultado(METODO_DA_MENSAGEM, timeout=PRAZO_DA_MENSAGEM_S, mod=mod_id,
                            dados=pedido.get("dados"))
    except Exception:
        corpo = None
    if not isinstance(corpo, dict):
        volta["erro"] = "O serviço não respondeu. Nada foi enviado."
    elif corpo.get("recusa"):
        volta["erro"] = str(corpo["recusa"])
    elif corpo.get("enviada") is not True:
        volta["erro"] = _nao_esta_rodando(mod_id) if _a_instalada_ou_nada(mod_id) else (
            "Esta extensão não está instalada. Nada foi enviado.")
    elif corpo.get("respondeu") is not True:
        volta["erro"] = "A extensão não respondeu a tempo."
    else:
        volta.update(ok=True, dados=corpo.get("resposta"))
    return {"mesa": {exp.CAMPO_DA_RESPOSTA: json.dumps(volta, ensure_ascii=False)}}


def _tamanho_da_pagina(dados: Any) -> int:
    import json

    try:
        return len(json.dumps(dados))
    except (TypeError, ValueError):
        return exp.TETO_DA_MENSAGEM_DA_PAGINA + 1


METODOS |= {METODO_DA_ACAO, METODO_DO_LIVRE, METODO_DA_OPCAO, METODO_DA_MENSAGEM}
SEM_ECO = (*SEM_ECO, exp.GESTO_DA_ACAO, exp.GESTO_DO_LIVRE, exp.GESTO_DE_SOLTAR,
           exp.GESTO_DA_OPCAO_VIVA, exp.GESTO_DA_BARRA_VIVA, exp.GESTO_DE_SOLTAR_A_BARRA,
           exp.GESTO_DA_PAGINA,
           exp.GESTO_DE_GRAVAR, exp.GESTO_DE_ESQUECER_A_FORMA, exp.GESTO_DO_MODO,
           exp.GESTO_DO_CANCELAR, exp.GESTO_AO_PADRAO)
