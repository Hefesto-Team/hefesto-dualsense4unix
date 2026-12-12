#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import html
import math
import re
import sys
import textwrap
import time
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.app.actions import ambiente_na_tela as _ambiente
from hefesto_dualsense4unix.app.actions import atos_da_bandeja as _bandeja
from hefesto_dualsense4unix.app.actions import daemon_actions as _daemon
from hefesto_dualsense4unix.app.actions.config import secao_orcamento as _orcamento
from hefesto_dualsense4unix.app.actions.home_actions import palavra_do_transporte
from hefesto_dualsense4unix.app.actions.versao_ao_abrir import pendencia_do_install
from hefesto_dualsense4unix.app.fala_do_mapa import formata_pt_br
from hefesto_dualsense4unix.core import formas_do_endereco as _formas
from hefesto_dualsense4unix.daemon.subsystems.rumble import sem_dono_do_rumble
from hefesto_dualsense4unix.integrations import curas_da_casa as _curas
from hefesto_dualsense4unix.integrations import storm_doctor as _exame
from hefesto_dualsense4unix.integrations import vigia_do_jogo_novo as _vigia
from hefesto_dualsense4unix.interface import folha_da_casa as _folha
from hefesto_dualsense4unix.interface import onde as _onde
from hefesto_dualsense4unix.interface import sistema as _tela
from hefesto_dualsense4unix.utils import area_de_transferencia as _area
from hefesto_dualsense4unix.utils import maquina as _maquina
from hefesto_dualsense4unix.utils import pedido_ao_servico
from hefesto_dualsense4unix.utils.escrita_inteira import escrever_inteiro
from hefesto_dualsense4unix.utils.marca_do_parar import lembrar_o_parar

from . import (
    TRAVESSAO,
    Contexto,
    fios,
    identidade_de,
    jogador_de,
    na_fila,
    perfil,
    poda,
    registrar,
)
from . import confirmacao as _confirmacao

SEM_DONO: dict[str, str] = {
    "plugins": "o IPC `plugin.list` existe e só a CLI o chama — não há botão no "
               "produto de hoje (medido em `interface/sistema.py:68`)",
}


SEM_ALVO_NA_PAGINA: dict[str, str] = {}

LENTO_S = 2.0

_LENTO: dict[str, Any] = {}

REGISTRO = "registro-texto"

CAMPO_DA_FITA = "fita-chips"
CAMPO_DO_CHIP = "fita-chip"

CAMPO_DO_MODO_AVULSO = "corrigir-modo-quando"

CAMPO_DO_STATUS = "status-lista"

CAMPO_DO_VERDE = "parar-ou-retomar-verde"

MODO_A_CORRIGIR = "sim"

CAMPO_DAS_CORRECOES = "correcoes-automaticas"
CAMPO_DA_BANDEJA = "bandeja"

TAMANHOS_DA_INTERFACE = (
    (100, "Padrão", "O tamanho de hoje"),
    (125, "Confortável", "Letras e botões maiores"),
    (150, "Espaçoso", "Letras e botões maiores ainda"),
)
CAMPO_DO_TAMANHO = "tamanho-da-interface"
if tuple(v for v, _, _ in TAMANHOS_DA_INTERFACE) != _folha.PERCENTUAIS_DO_TAMANHO:
    raise RuntimeError("os tamanhos da 09 divergem dos que a folha da casa aceita")
ARQUIVO_DO_TAMANHO = _folha.ARQUIVO_DO_TAMANHO
_arquivo_do_tamanho = _folha.caminho_do_tamanho
caminho_do_tamanho = _folha.caminho_do_tamanho
tamanho_da_interface = _folha.tamanho_guardado


def guardar_o_tamanho(valor: int) -> None:
    destino = _arquivo_do_tamanho()
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(f"{destino.name}.tmp")
        tmp.write_text(f"{valor}\n", encoding="utf-8")
        tmp.replace(destino)
    except OSError as erro:
        raise RuntimeError(
            "Não consegui guardar o tamanho na pasta de configuração: "
            f"{erro.strerror or erro}.") from erro

_PAINEL: list[str | None] = [None]

_PERGUNTA: dict[str, Any] = {}


def _a_pergunta_venceu() -> None:
    dono = _PERGUNTA.get("gesto")
    if not dono or _armado_agora() == dono:
        return
    if _PAINEL[0] == _PERGUNTA.get("texto"):
        _PAINEL[0] = _PERGUNTA.get("fica")
    _PERGUNTA.clear()


def _no_painel(repouso: Any) -> str:
    _a_pergunta_venceu()
    guardado = _PAINEL[0]
    if guardado is not None:
        return guardado
    return "—" if repouso is None else str(repouso)


def _para_o_painel(texto: str, pergunta_de: str = "",
                   fica: str | None = None) -> dict[str, Any]:
    _PAINEL[0] = texto
    _PERGUNTA.clear()
    if pergunta_de:
        _PERGUNTA.update(gesto=pergunta_de, texto=texto, fica=fica)
    return {"mesa": {REGISTRO: texto}}


def _limpar_o_painel() -> None:
    _PAINEL[0] = None
    _PERGUNTA.clear()


RECIBO_QUE_FICA_NA_TELA = (CAMPO_DAS_CORRECOES,)


def _relatar_o_recibo(gesto_: str, frase: str, na_tela: bool = False) -> None:
    if not frase:
        return
    print(f"[relato] {PAGINA} · {gesto_}: {frase}", file=sys.stderr)
    if na_tela or gesto_ in RECIBO_QUE_FICA_NA_TELA:
        _para_o_painel(frase)


CLIQUE_DE_NOVO = "Clique de novo para confirmar."

LARGURA_DA_PERGUNTA = 120


ARMOU = "armou"

_DICAS: dict[str, str] = {}


def _dica_do_desenho(gesto_: str) -> str:
    if not _DICAS:
        for publicado in (True, False):
            try:
                doc = _onde.pagina(PAGINA, publicado=publicado).read_text(
                    encoding="utf-8")
            except Exception:  # pragma: no cover
                continue
            for tag in re.findall(r"<button\b[^>]*>", doc):
                nome = re.search(r'data-gesto="([^"]+)"', tag)
                dica = re.search(r'(?:data-dica|title)="([^"]*)"', tag)
                if nome and dica:
                    _DICAS.setdefault(nome.group(1),
                                      html.unescape(dica.group(1)).strip())
    return _DICAS.get(gesto_, "")


def _pergunta_do_botao(gesto_: str) -> str:
    dica = _dica_do_desenho(gesto_)
    if not dica:
        return CLIQUE_DE_NOVO
    return f"{textwrap.fill(dica, LARGURA_DA_PERGUNTA)}\n\n{CLIQUE_DE_NOVO}"


def _so_armou(de_pe: bool, carga: dict[str, Any] | None = None) -> dict[str, Any]:
    fora = dict(carga or {})
    fora["blocos"] = blocos_dos_botoes(de_pe)
    fora[ARMOU] = True
    return fora


def _versao() -> str:
    try:
        perfil._com_o_src()
        import hefesto_dualsense4unix as h

        return str(getattr(h, "__version__", "") or "")
    except Exception:
        return ""


def _unidade() -> str:
    from hefesto_dualsense4unix.daemon.service_install import SERVICE_NORMAL

    return str(SERVICE_NORMAL)


def _autostart() -> str | None:
    import subprocess

    from hefesto_dualsense4unix.utils import identidade

    try:
        return subprocess.run(
            ["systemctl", "--user", "is-enabled", identidade.atual().unit_daemon],
            capture_output=True, text=True, timeout=3).stdout.strip()
    except Exception:
        return None


def _achados(state: dict[str, Any] | None,
             pode_perguntar: bool = True) -> list[tuple[str, ...]] | None:
    try:
        linhas: list[tuple[str, ...]] = list(
            _exame.storm_report(controles_no_cabo=_exame.controles_no_cabo(state)))
    except Exception:
        return None
    try:
        vigia = _daemon.medir_guarda_do_steam_input()
    except Exception:
        vigia = None
    if vigia:
        linhas.append((*vigia, TEMA_DOS_ACRESCIMOS["vigia"]))
    prontuario = _prontuario(pode_perguntar)
    if prontuario:
        linhas.append((*prontuario, TEMA_DOS_ACRESCIMOS["prontuario"]))
    som = linha_do_som_do_sistema(state)
    if som:
        linhas.append((*som, TEMA_DOS_ACRESCIMOS["som"]))
    vulkan = linha_da_sobreposicao_vulkan()
    if vulkan:
        linhas.append((*vulkan, TEMA_DOS_ACRESCIMOS["vulkan"]))
    with contextlib.suppress(Exception):
        linhas.extend((*p, TEMA_DOS_ACRESCIMOS["perfis"])
                      for p in linhas_dos_perfis(pode_perguntar))
    install = pendencia_do_install()
    if install:
        linhas.append((*install, TEMA_DOS_ACRESCIMOS["install"]))
    return linhas


SELO_INFORMATIVO = "[INFO]"


def linha_do_som_do_sistema(
        state: dict[str, Any] | None) -> tuple[str, str] | None:
    if not isinstance(state, dict):
        return None
    bloco = state.get("som_do_sistema")
    if not isinstance(bloco, dict):
        return None
    saida = str(bloco.get("saida_nome") or bloco.get("saida") or "").strip()
    entrada = str(bloco.get("entrada_nome") or bloco.get("entrada") or "").strip()
    if not saida and not entrada:
        return None
    partes = []
    if saida:
        partes.append(f"sai em {saida}")
    if entrada:
        partes.append(f"entra por {entrada}")
    return (SELO_INFORMATIVO, f"Som do sistema: {', '.join(partes)}")


def vulkan_corrigido() -> bool:
    from hefesto_dualsense4unix.integrations import camadas_vulkan as cv

    try:
        return cv.camadas_da_steam_fora()
    except Exception:
        return False


def linha_da_sobreposicao_vulkan() -> tuple[str, str] | None:
    try:
        from hefesto_dualsense4unix.integrations import camadas_vulkan as cv

        if not cv.a_steam_instalou_as_camadas():
            return None
        return (SELO_INFORMATIVO, cv.frase_do_estado(vulkan_corrigido()))
    except Exception:
        return None


_PERFIS: dict[str, Any] = {}


def linhas_dos_perfis(pode_perguntar: bool = True) -> list[tuple[str, str]]:
    if not pode_perguntar:
        return list(_PERFIS.get("linhas") or [])
    from hefesto_dualsense4unix.profiles import sanidade
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    try:
        pasta = profiles_dir()
        assinatura: tuple[Any, ...] | None = (str(pasta), *(
            (arq.name, arq.stat().st_mtime_ns) for arq in sorted(pasta.glob("*.json"))))
    except OSError:
        assinatura = None
    if assinatura is not None and _PERFIS.get("assinatura") == assinatura:
        return list(_PERFIS.get("linhas") or [])
    try:
        achados = sanidade.verificar_perfis_do_disco()
    except OSError as erro:
        motivo = erro.strerror or type(erro).__name__
        linhas = [("[WARN]", f"não deu para ler os perfis ({motivo})")]
    else:
        linhas = [(tag, achado.mensagem) for (tag, _), achado in zip(
            sanidade.linhas_de_relatorio(achados), achados, strict=True)
        ] if achados else []
    _PERFIS.update(assinatura=assinatura, linhas=linhas)
    return list(linhas)


_PRONTUARIO: dict[str, Any] = {}

_PRONTUARIO_EM_VOO: list[bool] = [False]

PRONTUARIO_S = 300.0


def _prontuario(pode_perguntar: bool = True) -> tuple[str, str] | None:
    agora = time.monotonic()
    venceu = (not _PRONTUARIO
              or agora - float(_PRONTUARIO.get("quando") or 0.0) > PRONTUARIO_S)
    if venceu and pode_perguntar and not _PRONTUARIO_EM_VOO[0]:
        _PRONTUARIO_EM_VOO[0] = True
        fios.soltar("hefesto-prontuario", _perguntar_o_prontuario)
    achado = _PRONTUARIO.get("achado")
    return achado if isinstance(achado, tuple) else None


def _perguntar_o_prontuario() -> None:
    try:
        from hefesto_dualsense4unix.integrations import prontuario_dos_jogos

        achado = _daemon.interpretar_prontuario_dos_jogos(
            prontuario_dos_jogos.levantar_censo(examinar=False))
    except Exception:
        achado = None
    _PRONTUARIO["achado"], _PRONTUARIO["quando"] = achado, time.monotonic()
    _PRONTUARIO_EM_VOO[0] = False


ROTULO_DA_IDENTIDADE = "Identidade de fábrica"

SEM_SERIAL_LIDO = "o serial só é lido no cabo"


def _nome_do_plastico(c: dict[str, Any], mesa: list[dict[str, Any]]) -> str:
    nome = str(identidade_de(c, mesa) or "").strip()
    ultimo_degrau = str(identidade_de({"transport": c.get("transport")}) or "").strip()
    return "" if nome in (TRAVESSAO, ultimo_degrau) else nome


def _linha_de_identidade(c: dict[str, Any], mesa: list[dict[str, Any]]) -> str:
    numero = jogador_de(c)
    serial = str(c.get("serial") or "")
    via = palavra_do_transporte(c.get("transport"))
    quem = " · ".join(p for p in (f"P{numero}" if numero else "",
                                 _nome_do_plastico(c, mesa), via) if p)
    return f"{quem} · {serial or SEM_SERIAL_LIDO}"


def _repouso_do_painel(state: dict[str, Any] | None,
                       mesa: list[dict[str, Any]] | None = None) -> str:
    partes: list[str] = []
    try:
        status = _daemon.systemctl_status_text(_unidade())
    except Exception as erro:
        status = f"Não consegui perguntar ao systemd: {erro}"
    partes.append(str(status).strip())
    controles = (state or {}).get("controllers") if isinstance(state, dict) else None
    vivos = [c for c in (controles or [])
             if isinstance(c, dict) and c.get("connected") is not False]
    if vivos:
        partes.append("")
        partes.append(ROTULO_DA_IDENTIDADE)
        partes += [f"  {_linha_de_identidade(c, mesa or [])}" for c in vivos]
    partes += ["", ROTULO_DO_DIARIO, _diario()]
    return "\n".join(partes).strip()


ROTULO_DO_DIARIO = "Registro do serviço"


APELIDO_NA_TELA: dict[str, str] = {
    "Barra de luz": "luz",
    "Microfone por BT": "microfone",
}


def _plural(quantos: int, singular: str, plural: str) -> str:
    return singular if quantos == 1 else plural


def _lista_em_portugues(nomes: list[str]) -> str:
    if not nomes:
        return ""
    if len(nomes) == 1:
        return nomes[0]
    return f"{', '.join(nomes[:-1])} e {nomes[-1]}"


def _perfil_da_bateria() -> str | None:
    try:
        return _orcamento.perfil_na_tela()
    except Exception:
        return None


def _status_do_daemon(state: dict[str, Any] | None) -> str:
    try:
        status = str(_daemon.daemon_status())
    except Exception:
        status = "offline"
    if state and status == "offline":
        return "online_avulso"
    return status


_LENTO_EM_VOO: list[bool] = [False]

_LENTO_SELO: list[int] = [0]


def _ler_a_faixa_lenta(state: dict[str, Any] | None,
                       pode_perguntar: bool = True,
                       mesa: list[dict[str, Any]] | None = None,
                       ) -> tuple[Any, Any, Any, Any, Any]:
    return fios.ao_mesmo_tempo(
        "hefesto-faixa-lenta", _autostart, lambda: _achados(state, pode_perguntar),
        _perfil_da_bateria, lambda: _status_do_daemon(state),
        lambda: _repouso_do_painel(state, mesa))


def _guardar_a_faixa_lenta(state: dict[str, Any] | None,
                           mesa: list[dict[str, Any]] | None = None,
                           selo: int | None = None) -> None:
    try:
        valor = _ler_a_faixa_lenta(state, mesa=mesa)
        if selo is None or selo == _LENTO_SELO[0]:
            _LENTO["valor"] = valor
    finally:
        if "valor" in _LENTO and (selo is None or selo == _LENTO_SELO[0]):
            _LENTO["quando"] = time.monotonic()
        _LENTO_EM_VOO[0] = False


def _faixa_lenta(state: dict[str, Any] | None,
                 mesa: list[dict[str, Any]] | None = None,
                 ) -> tuple[Any, Any, Any, Any, Any]:
    agora = time.monotonic()
    if not _LENTO:
        _LENTO["valor"] = _a_primeira_da_faixa_lenta(state, mesa)
        _LENTO["quando"] = agora
        return _LENTO["valor"]  # type: ignore[no-any-return]
    if agora - float(_LENTO["quando"]) >= LENTO_S and not _LENTO_EM_VOO[0]:
        _LENTO_EM_VOO[0] = True
        fios.soltar("hefesto-faixa-lenta", _guardar_a_faixa_lenta, state, mesa, _LENTO_SELO[0])
    return _LENTO["valor"]  # type: ignore[no-any-return]


@poda
def _esquecer_a_mesa_de_antes(na_mesa: frozenset[str]) -> None:
    if "valor" in _LENTO:
        _LENTO["quando"] = 0.0
    _LENTO_SELO[0] += 1


_BARATO: dict[str, Any] = {}


def _sessao(variaveis: dict[str, str] | None = None) -> str | None:
    import os

    from hefesto_dualsense4unix.app import ambiente

    fonte = os.environ if variaveis is None else variaveis
    tipo = {"wayland": "Wayland", "x11": "X11"}.get(
        str(fonte.get("XDG_SESSION_TYPE", "")).strip().lower(), "")
    try:
        ident = ambiente.ambiente_efetivo(variaveis=fonte)
        cru = ambiente.ambiente_lido(variaveis=fonte)
    except Exception:
        ident, cru = "", ""
    if ident in ambiente.NOMES_DE_TELA and ident != "outro":
        area = ambiente.NOMES_DE_TELA[ident]
    else:
        area = cru.split(":", 1)[0].strip() if cru else ""
    partes = [p for p in (tipo, area) if p]
    return " · ".join(partes) or None


def _adaptadores() -> int | None:
    try:
        from hefesto_dualsense4unix.integrations import mesa_de_radio

        return len(mesa_de_radio.adaptadores_bluetooth())
    except Exception:
        return None


def proton_fixado() -> bool | None:
    import json

    try:
        from hefesto_dualsense4unix.integrations import proton_pin

        caminho = proton_pin.default_lock_state_path()
    except Exception:
        return None
    try:
        dado = json.loads(caminho.read_text(encoding="utf-8"))
    except OSError:
        return False
    except ValueError:
        return None
    if not isinstance(dado, dict):
        return None
    return bool(dado.get("tool_name")) and bool(dado.get("changes"))


def _leituras_baratas() -> tuple[int | None, str | None, bool | None]:
    agora = time.monotonic()
    if not _BARATO or agora - float(_BARATO.get("quando") or 0.0) >= LENTO_S:
        _BARATO["valor"] = _as_baratas_sem_esperar()
        _BARATO["quando"] = agora
    return _BARATO["valor"]  # type: ignore[no-any-return]


def _leitura(ctx: Contexto) -> Any:
    perfil._com_o_src()

    auto, achados, perfil_da_bateria, status, _repouso = _faixa_lenta(
        ctx.state or None, ctx.mesa)
    return _tela.Leitura(
        status=status,
        autostart=auto,
        state=ctx.state or None,
        achados=achados,
        deteccao=_frase(_daemon.descrever_deteccao_de_janela, ctx.state),
        ambiente=_frase(_ambiente.descrever_display_grafico, ctx.state),
        perfil=perfil_da_bateria,
        sessao=_leituras_baratas()[1],
        adaptadores=_leituras_baratas()[0],
    )


def _frase(fn: Any, state: Any) -> str | None:
    try:
        return str(fn(state))
    except Exception:
        return None


def _monta() -> Any:
    import sys

    from hefesto_dualsense4unix.interface import onde as _onde

    sys.modules.setdefault("onde", _onde)
    from hefesto_dualsense4unix.interface import monta

    return monta


def _cor_da_zona(colorway: str) -> str:
    return str(_monta().cor_da_zona(colorway))


def _rotulo_da_fita() -> str:
    try:
        return str(_monta().ROTULO_DA_FITA)
    except Exception:
        return ""


def _um_chip(c: dict[str, Any], acesos: frozenset[str] = frozenset()) -> str:
    nome = str(c.get("nome") or "")
    cor = str(c.get("cor") or "")
    via = html.escape(palavra_do_transporte(c.get("transporte")))
    jogador = html.escape(str(c.get("jogador") or ""))
    ponto = ' <span class="pt">•</span> '
    aceso = " on" if str(c.get("pref") or "") in acesos else ""
    if not cor:
        return (f'<label class="chip{aceso}" data-campo="{CAMPO_DO_CHIP}">'
                f"P{jogador}{ponto}{via}</label>")
    return (f'<label class="chip plastico{aceso}" data-campo="{CAMPO_DO_CHIP}"'
            f' style="--plastico:{html.escape(_cor_da_zona(cor))}"'
            f' title="{html.escape(nome)} — a borda é a cor do plástico">'
            f"P{jogador}{ponto}{html.escape(nome)}{ponto}{via}</label>")


def _html_da_fita(mesa: list[dict[str, Any]]) -> str:
    if not mesa:
        return ""
    monta = _monta()
    mostra_todos, _ = monta.escolha_da_fita("todos", mesa)
    acesos = monta.acesos_da_fita("todos", mesa, escolhe=False)
    partes = [f"<span>{html.escape(_rotulo_da_fita())}</span>"]
    if mostra_todos:
        partes.append(f'<label class="chip{" on" if "todos" in acesos else ""}">Todos</label>')
    partes += [_um_chip(c, acesos) for c in mesa]
    return "\n      ".join(partes)


def _curto(classe: str) -> str:
    pedaco = classe.rsplit(".", 1)[-1].strip()
    return pedaco or classe


def _quem_esta_na_frente(state: Any) -> str:
    if not isinstance(state, dict) or not state.get("window_detect_seeing"):
        return ""
    valor = state.get("window_detect_current_class")
    if isinstance(valor, str) and valor and valor != "unknown":
        return valor
    return ""


def _com_quem_esta_na_frente(valor: Any, state: Any) -> str | None:
    if not isinstance(valor, str) or not valor or valor == _tela.NAO_DEU:
        return None
    classe = _quem_esta_na_frente(state)
    if not classe:
        return None
    return (f"{html.escape(valor)} <span class=\"pt\">·</span> "
            f'<span title="{html.escape(classe)}">{html.escape(_curto(classe))}</span>')


CAMPO_DO_SOZINHO = "atualizar-sozinho"
CAMPO_DO_PRAZO = "prazo-da-atualizacao"
CAMPO_DAS_NOVAS = "atualizacoes-novas"


def campos_das_atualizacoes() -> dict[str, Any]:
    from hefesto_dualsense4unix.app.actions import atualizador as at
    from hefesto_dualsense4unix.interface import atualizacoes as tela
    from hefesto_dualsense4unix.interface.pacotes.atualizacoes import conferencia_vista

    escolha = at.ler_a_escolha()
    novas = tela.quantas_novas(conferencia_vista())
    return {CAMPO_DO_SOZINHO: escolha.sozinho,
            CAMPO_DO_PRAZO: str(escolha.dias),
            CAMPO_DAS_NOVAS: str(novas) if novas else ""}


@registrar("09-sistema.html")
def pacote(ctx: Contexto) -> dict[str, Any]:
    perfil._com_o_src()

    try:
        bruto = _tela.pacote(_leitura(ctx))
    except Exception as erro:
        nada = str(_monta().NADA_A_DIZER)
        return {"sem_dono": {"tela": {"sem_dono": True, "oque": str(erro)}},
                "blocos": blocos_dos_botoes(_de_pe(ctx)),
                CAMPO_DO_MODO_AVULSO: _modo_a_corrigir(_status_do_daemon(ctx.state)),
                REGISTRO: _no_painel(None),
                CAMPO_DO_VERDE: "",
                "exame-lista": nada,
                CAMPO_DAS_CORRECOES: _vigia.interruptor_ligado(),
                CAMPO_DA_BANDEJA: _bandeja.bandeja_ligada(), **_da_janela_ao_entrar(),
                CAMPO_DO_TAMANHO: str(tamanho_da_interface()),
                **razoes_do_cinza(ctx),
                **campos_das_atualizacoes(),
                "cobertura": {"pintados": 0, "sem_dono": 1}}

    fora: dict[str, object] = {}
    _, _, perfil_da_bateria, estado, repouso = _faixa_lenta(ctx.state or None, ctx.mesa)
    status = _linhas_do_status_sem_promessa(list(bruto.get("status") or []), estado)
    do_status = [linha for linha in status if linha.get("id") in LINHAS_DO_STATUS]
    fora[CAMPO_DO_STATUS] = _html_do_status(do_status)
    fora["hefesto-autostart"] = bruto.get("autostart")
    fora[CAMPO_DAS_CORRECOES] = _vigia.interruptor_ligado()
    fora.update({CAMPO_DA_BANDEJA: _bandeja.bandeja_ligada(), **_da_janela_ao_entrar()})
    fora[CAMPO_DO_TAMANHO] = str(tamanho_da_interface())
    fora["bateria-perfil"] = perfil_da_bateria
    fora[REGISTRO] = _no_painel(repouso)
    exame = bruto.get("exame")
    if isinstance(exame, dict):
        seis = list(_so_o_que_a_tela_mostra(_com_os_avisos(exame, ctx), status,
                                            ctx.state)["linhas"])
        fora[CAMPO_DO_STATUS], fora["exame-lista"] = _notas_em_tercos(
            seis[:len(LINHAS_DO_STATUS)], seis[len(LINHAS_DO_STATUS):])
    tira = _html_da_fita(ctx.mesa)
    if tira:
        fora[CAMPO_DA_FITA] = tira
    fora.update(razoes_do_cinza(ctx))
    fora.update(campos_das_atualizacoes())
    fora["sem_dono"] = {k: {"sem_dono": True, "oque": v} for k, v in SEM_DONO.items()}
    fora["cobertura"] = {"pintados": len(fora), "sem_dono": len(SEM_DONO)}
    fora[CAMPO_DO_MODO_AVULSO] = _modo_a_corrigir(estado)
    de_pe = estado in _tela.DE_PE
    pausado = _pausado(ctx)
    fora[CAMPO_DO_VERDE] = MODO_A_CORRIGIR if (pausado or not de_pe) else ""
    fora["blocos"] = blocos_dos_botoes(de_pe, pausado)
    return fora


VEREDITO_DO_AVISO = "[WARN]"


def _avisos_do_produto(ctx: Contexto) -> list[dict[str, Any]]:
    from . import a01_jogar

    try:
        avisos = a01_jogar.coluna_de_atencao(ctx)
    except Exception as erro:
        avisos = [{"texto": f"os avisos do produto não responderam "
                            f"({type(erro).__name__})."}]
    achados: list[tuple[str, ...]] = [
        (VEREDITO_DO_AVISO, str(a.get("texto") or ""),
         TEMA_DA_FONTE.get(str(a.get("fonte") or ""), TEMA_SEM_DONO)) for a in avisos
        if a.get("texto") and a.get("fonte") not in FONTES_QUE_NAO_PEDEM_ACAO]
    linhas: list[dict[str, Any]] = _tela.exame(achados)["linhas"]
    return linhas


FONTES_QUE_NAO_PEDEM_ACAO: dict[str, str] = {
    "painel.aviso_da_origem_do_modo": "diz quem ligou o modo; não há o que fazer",
}

TEMAS = ("serviço", "troca-de-perfil", "bluetooth", "steam-input", "audio", "gamepad")
ROTULO_DO_TEMA = {"serviço": "Serviço", "troca-de-perfil": "Troca de perfil ao abrir o jogo",
                  "bluetooth": "Bluetooth", "steam-input": "Steam Input", "audio": "Áudio",
                  "gamepad": "Gamepad virtual"}
TEMA_SEM_DONO = "serviço"

TEMA_DA_FONTE: dict[str, str] = {
    "home_actions.vpad_degradation_text": "gamepad",
    "home_actions.texto_do_radio_fragil": "bluetooth",
    "home_actions.aviso_do_wrapper": "steam-input",
    "painel.aviso_do_modo_nativo": "gamepad",
    "home_actions.texto_do_desktop_sem_emulacao": "gamepad",
    "painel.aviso_do_grab_dobrado": "gamepad",
    "home_actions._reconciliar_gate_text": "gamepad",
    "home_actions.mascara_divergente_do_daemon": "gamepad",
}

TEMA_DO_EXAME = ("audio", "audio", "audio", "steam-input", "audio", "audio")

TEMA_DOS_ACRESCIMOS = {"vigia": "steam-input", "prontuario": "steam-input", "som": "audio",
                       "vulkan": "steam-input", "perfis": "troca-de-perfil",
                       "install": "serviço"}

TEMA_DAS_CURAS = "correcoes-do-sistema"
POSICAO_DAS_CURAS = 6
GESTO_DAS_CURAS = "correcoes-do-sistema"
FRASE_DA_CURA_QUE_CAIU = {
    "dkms": "A atualização desfez a correção do controle",
    "bluetooth": "A atualização desfez a correção do Bluetooth",
    "som": "A atualização desfez a correção do som",
    "portal": "A atualização desfez a correção da captura de tela",
}
FRASE_DE_VARIAS_CURAS = "A atualização desfez {n} correções"
FRASE_DA_CURA_SEM_NOME = "A atualização desfez uma correção do Hefesto"


def linha_das_curas(achado: dict[str, Any]) -> dict[str, Any]:
    frase, _, cura = str(achado.get("txt") or "").partition(_exame.PREFIXO_DA_CURA)
    caidas = [c for c in _curas.curas_de_agora() if c.estado == _curas.CAIU]
    if len(caidas) == 1:
        curta = FRASE_DA_CURA_QUE_CAIU.get(caidas[0].id, FRASE_DA_CURA_SEM_NOME)
    elif caidas:
        curta = FRASE_DE_VARIAS_CURAS.format(n=len(caidas))
    else:
        curta = FRASE_DA_CURA_SEM_NOME
    dica = " ".join(p for p in (f"{_curas.ROTULO}.", frase.strip(), cura.strip()) if p)
    return {"selo": achado.get("selo"), "cls": achado.get("cls"), "g": achado.get("g"),
            "txt": curta, "curta": curta, "dica": dica, "tema": TEMA_DAS_CURAS,
            "href": "#", "gesto": GESTO_DAS_CURAS}


def _com_os_avisos(exame: dict[str, Any], ctx: Contexto) -> dict[str, Any]:
    avisos = _avisos_do_produto(ctx)
    if not avisos:
        return exame
    linhas = list(exame.get("linhas") or [])
    vazio = str(exame.get("vazio") or "")
    if not linhas and vazio:
        linhas = _tela.exame([("[INFO]", vazio)])["linhas"]
    return {**exame, "linhas": linhas + avisos, "vazio": ""}


LINHAS_DO_STATUS = ("hefesto-estado", "hefesto-troca-de-perfil")
ID_DO_BLUETOOTH = "status-bluetooth"
ID_DO_GAMEPAD = "gamepad-por-jogador"
LINHAS_DO_EXAME_COMPLETO = 6
ID_DO_TEMA = {"serviço": "hefesto-estado", "troca-de-perfil": "hefesto-troca-de-perfil",
              "bluetooth": ID_DO_BLUETOOTH, "gamepad": ID_DO_GAMEPAD}

POSICAO_NO_EXAME = {"steam-input": 3, "audio": 1}
ROTULO_DO_AUDIO_BEM = "Áudio roteado"
TEMAS_DE_CURTA_INTEIRA = ("bluetooth",)

PEDEM_ACAO = ("aviso", "falha")


def linha_do_gamepad_por_jogador(state: Any) -> dict[str, Any]:
    ok = (_tela.GLIFO_OK, "OK", "ok")
    nota = (_tela.GLIFO_INFO, "NOTA", "nt")
    falha = (_tela.GLIFO_AVISO, "AVISO", "falha")

    def linha(sinal: tuple[str, str, str], txt: str, dica: str = "") -> dict[str, Any]:
        g, selo, cls = sinal
        return {"id": ID_DO_GAMEPAD, "selo": selo, "cls": cls, "g": g, "txt": txt,
                "dica": dica or txt}

    ff = state.get("rumble_ff") if isinstance(state, dict) else None
    vpads = ff.get("vpads") if isinstance(ff, dict) else None
    bloco = state.get("gamepad_emulation") if isinstance(state, dict) else None
    if (not isinstance(vpads, int) or isinstance(vpads, bool)
            or not isinstance(bloco, dict) or "enabled" not in bloco):
        return linha(nota, "Gamepads virtuais: sem leitura do serviço",
                     "O serviço não respondeu quantos gamepads virtuais existem.")
    conectados = _tela.quantos_controles(state)
    if not conectados:
        return linha(nota, "Nenhum controle ligado",
                     "Sem controle ligado não há gamepad virtual a esperar.")
    native = bool(state.get("native_mode"))
    emulacao = bool(bloco["enabled"])
    if native:
        return linha(nota, "Modo Nativo: sem gamepad virtual")
    if not emulacao:
        return linha(nota, "Gamepad virtual: emulação desligada")
    if sem_dono_do_rumble(native=native, backends=("vpad",) * max(0, vpads), emulacao=emulacao):
        return linha(falha, "Nenhum gamepad virtual subiu")
    if vpads >= conectados:
        return linha(ok, "Um gamepad virtual por jogador")
    return linha(nota, f"{vpads} de {conectados} controles com gamepad virtual")


def _sem_o_prefixo_da_cura(txt: str) -> str:
    return txt.split(_exame.PREFIXO_DA_CURA, 1)[0].rstrip()


GRAVIDADE = {"falha": 3, "aviso": 2, "nt": 1, "ok": 0}
_GESTO_NA_ABA = re.compile(r"^(?P<curta>.+?):\s+(?P<gesto>.*\bna aba (?P<aba>[A-ZÀ-Ú]\w+).*)$")
SEM_LEITURA_DO_EXAME = "O exame não respondeu — não dá para dizer o que esta máquina tem."


def _sem_leitura(tema: str, motivo: str) -> dict[str, Any]:
    return {"id": ID_DO_TEMA.get(tema, ""), "selo": "NOTA", "cls": "nt", "g": _tela.GLIFO_INFO,
            "txt": f"{ROTULO_DO_TEMA[tema]}: sem leitura", "dica": motivo}


def _pagina_da_aba(nome: str) -> str:
    return next((f"{slug}.html" for rotulo, slug in _monta().ABAS if rotulo == nome), "")


def _cabeca_e_destino(achado: dict[str, Any]) -> tuple[str, str]:
    txt = _sem_o_prefixo_da_cura(str(achado.get("txt") or ""))
    curta = str(achado.get("curta") or "") or frase_curta_do_exame(txt)
    casou = _GESTO_NA_ABA.match(curta)
    destino = _pagina_da_aba(casou.group("aba")) if casou else ""
    if casou and destino:
        curta = casou.group("curta")
    elif not achado.get("curta"):
        curta = curta.split(": ", 1)[0]
    return curta, destino or str(achado.get("href") or "")


def _na_linha_do_tema(tema: str, cara: dict[str, Any],
                      avisos: list[dict[str, Any]]) -> dict[str, Any]:
    todas = [{**cara, "tema": tema}, *avisos]
    if not avisos:
        return todas[0]
    pior = max(todas, key=lambda a: GRAVIDADE.get(str(a.get("cls")), 1))
    curta, destino = _cabeca_e_destino(pior)
    longa = _sem_o_prefixo_da_cura(str(pior.get("dica") or pior.get("txt") or ""))
    outras = [_cabeca_e_destino(a)[0] for a in todas if a is not pior]
    fecho = "" if longa.endswith((".", "!", "?", "…")) or not outras else "."
    dica = " ".join([longa + fecho, *(f"{o.rstrip('.')}." for o in outras if o)])
    return {**pior, "id": cara.get("id", ""), "tema": tema, "txt": curta, "curta": curta,
            "dica": dica, "href": destino}


def _so_o_que_a_tela_mostra(exame: dict[str, Any], status: list[dict[str, Any]],
                            state: Any) -> dict[str, Any]:
    linhas = list(exame.get("linhas") or [])
    do_dono = [a for a in linhas if not a.get("tema")]
    completo = len(do_dono) >= LINHAS_DO_EXAME_COMPLETO
    motivo = (str(exame.get("vazio") or "")
              or next((str(a.get("txt")) for a in do_dono if a.get("cls") == "nt"), "")
              or SEM_LEITURA_DO_EXAME)
    caras: dict[str, dict[str, Any]] = {
        t: dict(s) for t in ("serviço", "troca-de-perfil", "bluetooth")
        for s in status if s.get("id") == ID_DO_TEMA[t]}
    for cara in (caras.get(t) for t in TEMAS_DE_CURTA_INTEIRA):
        if cara is not None:
            cara["curta"] = cara.get("txt", "")
    avisos: dict[str, list[dict[str, Any]]] = {t: [] for t in TEMAS}
    das_curas: dict[str, Any] | None = None
    for i, achado in enumerate(do_dono):
        if completo and i == POSICAO_DAS_CURAS:
            if achado.get("cls") in PEDEM_ACAO:
                das_curas = linha_das_curas(achado)
            continue
        tema = TEMA_DO_EXAME[i] if completo and i < len(TEMA_DO_EXAME) else TEMA_SEM_DONO
        if completo and POSICAO_NO_EXAME.get(tema) == i:
            caras[tema] = dict(achado)
            if achado.get("cls") == "ok" and tema == "audio":
                caras[tema]["curta"] = ROTULO_DO_AUDIO_BEM
        elif achado.get("cls") in PEDEM_ACAO:
            avisos[tema].append(dict(achado))
    for achado in linhas:
        tema = str(achado.get("tema") or "")
        if tema and achado.get("cls") in PEDEM_ACAO:
            avisos[tema if tema in avisos else TEMA_SEM_DONO].append(dict(achado))
    caras["gamepad"] = linha_do_gamepad_por_jogador(state)
    saida = [_na_linha_do_tema(t, caras.get(t) or _sem_leitura(t, motivo), avisos[t])
             for t in TEMAS]
    if das_curas is not None:
        saida.insert(TEMAS.index("steam-input") + 1, das_curas)
    return {"linhas": saida, "vazio": ""}


def _pausado(ctx: Contexto) -> bool:
    return bool(isinstance(ctx.state, dict) and ctx.state.get("paused"))


def _classes_da_linha(linha: dict[str, Any], href: str) -> str:
    return (" vai" if href else "") + (" longa" if linha.get("cls") in PEDEM_ACAO else "")


def _do_tema(linha: dict[str, Any]) -> str:
    tema = str(linha.get("tema") or "")
    return f' data-tema="{html.escape(tema)}"' if tema else ""


def _html_do_status(linhas: list[dict[str, Any]]) -> str:
    return "".join(linha_do_status(linha) for linha in linhas)


def dica_da_linha(frase: str, dica: str = "", longa: bool = False) -> str:
    frase, dica = frase.strip(), dica.strip()
    if longa or frase in dica:
        return dica
    return f"{frase.rstrip('.')}. {dica}" if dica else frase


def linha_do_status(linha: dict[str, Any]) -> str:
    cls = html.escape(str(linha.get("cls") or "nt"))
    ident = html.escape(str(linha.get("id") or ""))
    dica = html.escape(dica_da_linha(str(linha.get("txt") or ""), str(linha.get("dica") or ""),
                                     linha.get("cls") in PEDEM_ACAO), quote=True)
    titulo = f' data-dica="{dica}"' if dica else ""
    href = str(linha.get("href") or "")
    tag, fim = ("a", "a") if href else ("div", "div")
    destino = f' href="{html.escape(href)}"' if href else ""
    return (f'<{tag} class="saude{_classes_da_linha(linha, href)}" data-id="{ident}"'
            f'{_do_tema(linha)}{destino}>'
            f'<span class="selo {cls}"><span class="sg">'
            f'{html.escape(str(linha.get("g") or ""))}</span>'
            f'{html.escape(str(linha.get("selo") or ""))}</span>'
            f'<span class="txt"{titulo}>'
            f'<span>{html.escape(str(linha.get("txt") or ""))}</span></span>'
            f"</{fim}>")


def em_tres_colunas(linhas: list[Any]) -> list[list[Any]]:
    base, sobra = divmod(len(linhas), 3)
    cortes = [0]
    for i in range(3):
        cortes.append(cortes[-1] + base + (1 if i < sobra else 0))
    return [linhas[cortes[i]:cortes[i + 1]] for i in range(3)]


def _notas_em_tercos(status: list[dict[str, Any]], achados: list[dict[str, Any]]
                     ) -> tuple[str, str]:
    pecas = ([linha_do_status(linha) for linha in status]
             + [_linha_do_exame(a) for a in achados])
    um, dois, tres = ("".join(c) for c in em_tres_colunas(pecas))
    return um, (f'<div class="col-lista">{dois}</div><div class="risco"></div>'
                f'<div class="col-lista">{tres}</div>')


def _html_do_exame(exame: dict[str, Any]) -> str:
    linhas = exame.get("linhas") or []
    if not linhas:
        vazio = html.escape(str(exame.get("vazio") or ""))
        return ('<div class="col-lista"><div class="saude" style="color:var(--fg)">'
                f'<span class="txt"><span>{vazio}</span></span></div></div>'
                '<div class="risco"></div><div class="col-lista"></div>')
    meio = (len(linhas) + 1) // 2
    return (f'<div class="col-lista">{"".join(_linha_do_exame(a) for a in linhas[:meio])}</div>'
            '<div class="risco"></div>'
            f'<div class="col-lista">{"".join(_linha_do_exame(a) for a in linhas[meio:])}</div>')


def _linha_do_exame(achado: dict[str, Any]) -> str:
    cls = html.escape(str(achado.get("cls") or "nt"))
    txt = _sem_o_prefixo_da_cura(str(achado.get("txt") or ""))
    curta = str(achado.get("curta") or "") or frase_curta_do_exame(txt)
    propria = _sem_o_prefixo_da_cura(str(achado.get("dica") or ""))
    dica = dica_da_linha(curta, propria, achado.get("cls") in PEDEM_ACAO) if propria else txt
    ident = f' data-id="{html.escape(str(achado["id"]))}"' if achado.get("id") else ""
    href = str(achado.get("href") or "")
    tag = "a" if href else "div"
    destino = f' href="{html.escape(href)}"' if href else ""
    gesto = f' data-gesto="{html.escape(str(achado["gesto"]))}"' if achado.get("gesto") else ""
    return (f'<{tag} class="saude{_classes_da_linha(achado, href)}"{ident}'
            f'{_do_tema(achado)}{destino}{gesto}>'
            f'<span class="selo {cls}">'
            f'<span class="sg">{html.escape(str(achado.get("g") or ""))}</span>'
            f'{html.escape(str(achado.get("selo") or ""))}</span>'
            f'<span class="txt" data-dica="{html.escape(dica, quote=True)}">'
            f'<span>{html.escape(curta)}</span>'
            f"</span></{tag}>")


CORTES_DA_CABECA = (" (", " — ", ". ")


def cabeca_da_frase(frase: str) -> str:
    cabeca = frase.strip()
    for corte in CORTES_DA_CABECA:
        pedaco = cabeca.split(corte, 1)[0].strip()
        if pedaco:
            cabeca = pedaco
    cabeca = cabeca.rstrip(".").strip()
    return cabeca[:1].upper() + cabeca[1:] if cabeca else ""


FRASES_CURTAS_DO_EXAME: tuple[tuple[str, str], ...] = (
    ("quirk anti-storm ativo", "Proteção do áudio USB ligada"),
    ("o cinto extra do áudio usb não está posto",
     "Proteção extra do áudio desligada"),
    ("steam input: não encontrei a steam", "Steam não encontrada"),
    ("steam input ligado para", "Steam Input ligado em jogos"),
    ("steam input ligado no ajuste global", "Steam Input ligado na Steam toda"),
    ("steam input desligado (com exceções", "Steam Input desligado, com exceções"),
    ("steam input desligado para o dualsense", "Steam Input desligado"),
    ("wireplumber configurado", "Ajuste de áudio instalado"),
    ("o ajuste de áudio do hefesto não está instalado",
     "Ajuste de áudio não instalado"),
    ("o mic e o fone do controle estão desligados de propósito",
     "Mic e fone desligados por escolha"),
    ("regra áudio-off inativa", "Mic e fone do controle liberados"),
    ("cura do travamento do usb ativa", "Cura do travamento do USB ativa"),
    ("a cura do travamento está agendada", "Cura do travamento agendada"),
    ("cura do travamento do usb ausente", "Cura do travamento do USB ausente"),
)


def frase_curta_do_exame(frase: str) -> str:
    chave = frase.strip().lower()
    for comeco, curta in FRASES_CURTAS_DO_EXAME:
        if chave.startswith(comeco):
            return curta
    return cabeca_da_frase(frase)


from . import gesto  # noqa: E402

SUFIXO_DA_RAZAO = "-razao"

BOTOES_CINZAS = ("reiniciar",)


def razoes_do_cinza(ctx: Contexto) -> dict[str, str]:
    try:
        travas = _tela.travas(_leitura(ctx))
    except Exception:
        travas = {}
    return {f"{nome}{SUFIXO_DA_RAZAO}": (_trava(ctx, nome, travas) or "")
            for nome in BOTOES_CINZAS}


def _trava(ctx: Contexto, nome: str,
           travas: dict[str, str] | None = None) -> str | None:
    if nome == "retomar" and not (
            isinstance(ctx.state, dict) and "paused" in ctx.state):
        return None
    if travas is not None:
        return travas.get(nome)
    try:
        return _tela.travas(_leitura(ctx)).get(nome)
    except Exception:
        return None


def retomar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    motivo = _trava(ctx, "retomar")
    if motivo:
        raise RuntimeError(motivo)
    ok, recusa = _ok_e_motivo(p.chamar_detalhado("daemon.resume"))
    if not ok:
        raise RuntimeError(recusa or SEM_RESPOSTA_PARA_RETOMAR)


SEM_RESPOSTA_PARA_RETOMAR = (
    "Não consegui falar com o serviço: ele pode continuar pausado. Clique de novo com o "
    "serviço de pé.")
SEM_RESPOSTA_DO_SERVICO = (
    "Não consegui falar com o serviço: pode não ter reaplicado nada, e pode ter "
    "reaplicado sem me responder. Clique de novo com o serviço de pé.")


@gesto("09-sistema.html", GESTO_DAS_CURAS)
def abrir_as_correcoes(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from . import atualizacoes

    atualizacoes.abrir(ctx, o, p)


@gesto("09-sistema.html", "atualizar")
def atualizar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    ok, motivo = _ok_e_motivo(p.chamar_detalhado("daemon.reload"))
    _LENTO.clear()
    if not ok:
        raise RuntimeError(motivo or SEM_RESPOSTA_DO_SERVICO)


def _teto_do_perfil(escolha: str) -> str | None:
    perfil._com_o_src()
    from hefesto_dualsense4unix.app.actions.config.secao_orcamento import (
        TETO_POR_PERFIL,
    )

    return TETO_POR_PERFIL[escolha]


def _ok_e_motivo(resposta: Any) -> tuple[bool, str | None]:
    if isinstance(resposta, tuple) and len(resposta) == 2:
        return bool(resposta[0]), resposta[1]
    return bool(resposta), None


@gesto("09-sistema.html", "perfil-da-mesa")
def perfil_da_mesa(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    escolha = str(o.get("v") or "")
    if not escolha:
        raise ValueError(
            "perfil-da-mesa: o clique não disse qual dos três perfis. O botão "
            "manda `data-v` — se ele voltou a ser `data-perfil`, o piloto não o "
            "encaminha e os três viram o mesmo clique.")
    try:
        teto = _teto_do_perfil(escolha)
    except KeyError:
        raise ValueError(
            f"perfil-da-mesa: {escolha!r} não é perfil do produto. Os que existem "
            f"estão em `secao_orcamento.PERFIS`.") from None
    ok, motivo = _ok_e_motivo(p.machine_declare({"orcamento": {"teto": teto}}))
    if not ok:
        raise RuntimeError(motivo or "não consegui gravar o perfil de bateria")


REINICIO_EM_CURSO = (
    "O reinício está demorando e segue em curso; os lançadores abertos voltam quando o serviço "
    "voltar.")

FILA_DO_REINICIO = "reinício do serviço"


class ReinicioEmCursoError(RuntimeError):
    ...


def _systemctl(verbo: str, motivo: str = "") -> None:
    if verbo in pedido_ao_servico.VERBOS:
        pedido_ao_servico.anotar(verbo, "aba-sistema", motivo or verbo)
    if verbo in ("start", "restart"):
        _daemon.invoke_systemctl(["reset-failed", _unidade()], check=False)
    r = _daemon.invoke_systemctl([verbo, _unidade()], capture=True)
    rc = getattr(r, "returncode", -1) if r is not None else -1
    if verbo == "restart" and rc == _daemon.PRAZO_ESTOURADO_RC:
        raise ReinicioEmCursoError(REINICIO_EM_CURSO)
    if rc != 0:
        detalhe = str(getattr(r, "stderr", "") or "").strip() if r is not None else ""
        recusa = _daemon._SYSTEMCTL_FAIL_MSG.get(verbo, "Não consegui falar com o sistema")
        raise RuntimeError(f"{recusa}{f': {detalhe}' if detalhe else '.'}")
    _LENTO.clear()


@gesto("09-sistema.html", "autostart", grava="_systemctl", um_por_vez=True)
def autostart(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    ligado = _tela.autostart_ligado(_autostart())
    if ligado is None:
        raise RuntimeError(
            "Não consegui saber se o serviço liga sozinho, então o interruptor "
            "não se mexe.")
    _systemctl("disable" if ligado else "enable")


@gesto("09-sistema.html", "reiniciar", grava="_systemctl", um_por_vez=True)
def reiniciar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    motivo = _trava(ctx, "reiniciar")
    if motivo:
        raise RuntimeError(motivo)
    from hefesto_dualsense4unix.utils import session

    session.marcar_o_reinicio(_daemon.prazo_do_systemctl(["restart"]))
    try:
        _systemctl("restart", "gesto-reiniciar")
    except ReinicioEmCursoError as em_curso:
        session.marcar_o_reinicio(_daemon.prazo_do_systemctl(["start"]))
        _para_o_painel(str(em_curso))
        na_fila([FILA_DO_REINICIO], _repor_quando_o_servico_voltar, nome=FILA_DO_REINICIO)
        return
    except BaseException:
        session.encerrar_o_reinicio()
        raise
    session.marcar_que_o_servico_subiu(_daemon.prazo_do_systemctl(["start"]))
    _repor_o_lancador()


def _repor_quando_o_servico_voltar() -> None:
    from hefesto_dualsense4unix.utils import session

    session.marcar_o_reinicio(_daemon.prazo_do_systemctl(["start"]))
    pedido_ao_servico.anotar("start", "aba-sistema", "o-reinicio-passou-do-prazo")
    resultado = _daemon.invoke_systemctl(["start", _unidade()], capture=True)
    if getattr(resultado, "returncode", -1) == 0:
        session.marcar_que_o_servico_subiu(_daemon.prazo_do_systemctl(["start"]))
        _repor_o_lancador()
    else:
        session.encerrar_o_reinicio()


def _repor_o_lancador() -> None:
    from hefesto_dualsense4unix.integrations import reposicao_dos_lancadores as rl

    try:
        recibo = rl.repor()
    except Exception as erro:
        _relatar_o_recibo("reiniciar", f"não consegui repor o lançador: {erro}", na_tela=True)
        return
    _relatar_o_recibo("reiniciar", rl.frase_do_recibo(recibo), na_tela=recibo.falhou)


CONFIRMA = "Confirma?"

_CONFIRMA_DO_GESTO: dict[str, str] = {}


ATIVAR = "Ativar o serviço"

DESLIGAR = "parar-ou-retomar"

DESTRUTIVOS = (DESLIGAR, "restaurar-de-fabrica")

RETOMAR = "Retomar"

SEM_MOTOR: dict[str, str] = {
}


def _seletor(gesto: str) -> str:
    return f'[data-gesto="{gesto}"]'


_ROTULOS: dict[str, str] = {}


def _rotulo_do_desenho(gesto: str) -> str:
    if not _ROTULOS:
        for publicado in (True, False):
            try:
                doc = _onde.pagina(PAGINA, publicado=publicado).read_text(
                    encoding="utf-8")
            except Exception:  # pragma: no cover
                continue
            for achado in re.finditer(
                    r'data-gesto="([^"]+)"[^>]*>(?:<span[^>]*></span>)?([^<]*)</button>', doc):
                _ROTULOS.setdefault(
                    achado.group(1),
                    html.unescape(achado.group(2)).strip())
    return _ROTULOS.get(gesto, "")


_ARMADO: dict[str, Any] = _confirmacao.ARMADO


def segundos_para_confirmar() -> float:
    from . import confirmacao

    return float(confirmacao.SEGUNDOS_PARA_CONFIRMAR)


def _armado_agora() -> str:
    return _confirmacao.armado_agora()


def _rotulo_de_agora(gesto: str, de_pe: bool, pausado: bool = False) -> str:
    if gesto == _armado_agora():
        return _CONFIRMA_DO_GESTO.get(gesto) or CONFIRMA
    if gesto == DESLIGAR and not de_pe:
        return ATIVAR
    if gesto == DESLIGAR and pausado:
        return RETOMAR
    return _rotulo_do_desenho(gesto)


def blocos_dos_botoes(de_pe: bool, pausado: bool = False) -> dict[str, str]:
    fora: dict[str, str] = {}
    for gesto_ in DESTRUTIVOS:
        rotulo = _rotulo_de_agora(gesto_, de_pe, pausado)
        if rotulo:
            fora[_seletor(gesto_)] = html.escape(rotulo)
    return fora


def _de_pe(ctx: Contexto) -> bool:
    return _status_do_daemon(ctx.state) in _tela.DE_PE


def _confirmado(o: dict[str, Any], gesto_: str,
                antes_de_armar: Any = None) -> bool:
    rotulo = str(o.get("texto") or "").strip()
    armado = _armado_agora() == gesto_
    palavras_armadas = {CONFIRMA}
    especifica = _CONFIRMA_DO_GESTO.get(gesto_)
    if especifica:
        palavras_armadas.add(especifica)
    if rotulo in palavras_armadas:
        _ARMADO.clear()
        if not armado:
            raise RuntimeError(
                f"Passaram-se mais de {int(segundos_para_confirmar())} segundos "
                "desde a pergunta — não fiz nada. Clique de novo para começar.")
        return True
    _ARMADO.clear()
    if antes_de_armar is not None:
        antes_de_armar()
    _ARMADO.update(gesto=gesto_, ate=time.monotonic() + segundos_para_confirmar())
    return False


@gesto("09-sistema.html", DESLIGAR, grava="_systemctl", um_por_vez=True)
def desligar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    if _status_do_daemon(ctx.state) == "mudando":
        _ARMADO.clear()
        raise RuntimeError(_tela.SERVICO_MUDANDO_ESPERE)
    if _de_pe(ctx) and _pausado(ctx):
        _ARMADO.clear()
        retomar(ctx, o, p)
        _bandeja.garantir_a_bandeja()
        return {"blocos": blocos_dos_botoes(True, False)}
    if not _de_pe(ctx):
        _ARMADO.clear()
        if not ativar_o_servico():
            raise RuntimeError(
                "Não liguei o serviço. Ou esta máquina não tem o Hefesto "
                "instalado pelo sistema, ou já há um Hefesto rodando por fora "
                "— e subir outro criaria um segundo.")
        _bandeja.garantir_a_bandeja()
        return {"blocos": blocos_dos_botoes(_de_pe(ctx))}
    if not _confirmado(o, DESLIGAR):
        return _so_armou(True, _para_o_painel(_pergunta_do_botao(DESLIGAR),
                                              pergunta_de=DESLIGAR))
    _limpar_o_painel()
    if _status_do_daemon(ctx.state) == "online_avulso":
        _parar_o_avulso()
    else:
        _systemctl("stop", "gesto-desligar")
    lembrar_o_parar(True)
    return {"blocos": blocos_dos_botoes(False)}


def _parar_o_avulso() -> None:
    pid = _daemon.read_daemon_pid()
    if pid is None:
        raise RuntimeError(
            "Não achei o processo do serviço que roda por fora, e por isso não desliguei nada.")
    if not _o_avulso_saiu(pid):
        raise RuntimeError(
            "O Hefesto que roda por fora não saiu quando pedi — ele pode estar no meio de "
            "alguma coisa.")


def ativar_o_servico() -> bool:
    from hefesto_dualsense4unix.daemon.service_install import ServiceInstaller

    try:
        if ServiceInstaller().detect_installed_unit() is None:
            return False
    except Exception:
        return False
    estado = str(_daemon.is_service_active())
    if estado == "active":
        return False
    if estado == "activating":
        lembrar_o_parar(False)
        _systemctl("start", "ativar-o-servico")
        return True
    if _daemon.daemon_pid_alive():
        return False
    lembrar_o_parar(False)
    _systemctl("start", "ativar-o-servico")
    return True


def _ha_como_subir_a_unit() -> bool:
    import shutil

    from hefesto_dualsense4unix.daemon.service_install import ServiceInstaller

    try:
        if ServiceInstaller().detect_installed_unit() is None:
            return False
    except Exception:
        return False
    return shutil.which("systemctl") is not None


def _o_systemd_responde() -> bool:
    return str(_daemon.is_service_active()) != ""


def _modo_a_corrigir(estado: str) -> str:
    return MODO_A_CORRIGIR if estado == "online_avulso" and _ha_como_subir_a_unit() else ""


def _linhas_do_status_sem_promessa(linhas: list[dict[str, Any]],
                                   estado: str) -> list[dict[str, Any]]:
    if estado != "online_avulso" or _ha_como_subir_a_unit():
        return linhas
    return [{**linha, "dica": DICA_DO_IMPROVISADO_SEM_UNIT}
            if linha.get("id") == "hefesto-estado" else linha for linha in linhas]


def _o_avulso_saiu(pid: int) -> bool:
    import os
    import signal

    from hefesto_dualsense4unix.utils.single_instance import (
        PRAZO_DO_DESLIGAMENTO_S,
        _is_hefesto_dualsense4unix_process,
        is_alive,
        quem_segura_a_vez,
    )

    if not is_alive(pid):
        return True
    if not _is_hefesto_dualsense4unix_process(pid):
        return False
    pedido_ao_servico.anotar("stop", "aba-sistema", "desligar-o-servico-avulso")
    try:
        os.kill(pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        return not is_alive(pid)
    limite = time.monotonic() + PRAZO_DO_DESLIGAMENTO_S
    while time.monotonic() < limite:
        if quem_segura_a_vez("daemon") != pid:
            return True
        time.sleep(0.1)
    return quem_segura_a_vez("daemon") != pid


NADA_A_CORRIGIR = "O serviço já sobe pelo sistema — não há o que corrigir."

SEM_COMO_SUBIR_A_UNIT = (
    "Esta instalação não tem como subir o serviço pelo sistema, e por isso não encerrei o que "
    "roda por fora.")

DICA_DO_IMPROVISADO_SEM_UNIT = (
    "Roda por fora do sistema, e esta instalação não tem o serviço do sistema para corrigir. "
    "Parar desliga e pergunta antes.")


@gesto("09-sistema.html", "corrigir-modo", grava="_systemctl", um_por_vez=True)
def corrigir_modo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    if _status_do_daemon(ctx.state) != "online_avulso":
        raise RuntimeError(NADA_A_CORRIGIR)
    if not _ha_como_subir_a_unit() or not _o_systemd_responde():
        raise RuntimeError(SEM_COMO_SUBIR_A_UNIT)
    pid = _daemon.read_daemon_pid()
    if pid is not None and not _o_avulso_saiu(pid):
        raise RuntimeError(
            f"{_daemon.MIGRAR_NAO_DEU} O Hefesto que roda por fora não saiu "
            "quando pedi — ele pode estar no meio de alguma coisa.")
    if not ativar_o_servico():
        raise RuntimeError(_daemon.MIGRAR_NAO_DEU)
    _LENTO.clear()
    return {"blocos": blocos_dos_botoes(_de_pe(ctx)),
            "recado": _daemon.MIGRAR_DEU_CERTO}


@gesto("09-sistema.html", "restaurar-de-fabrica", grava="gravar_e_reaplicar")
def restaurar_de_fabrica(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    import json

    from hefesto_dualsense4unix.app.actions import footer_actions as _rodape
    from hefesto_dualsense4unix.app.actions.profiles_actions import (
        perfil_que_esta_valendo,
    )
    from hefesto_dualsense4unix.profiles.loader import NOME_DO_PADRAO
    from hefesto_dualsense4unix.profiles.schema import Profile

    asset = _rodape._meu_perfil_asset()
    if asset is None:
        raise RuntimeError(_rodape.frase_do_preset_ausente())
    if not _confirmado(o, "restaurar-de-fabrica"):
        return _so_armou(_de_pe(ctx), _para_o_painel(
            _pergunta_do_botao("restaurar-de-fabrica"),
            pergunta_de="restaurar-de-fabrica"))
    _limpar_o_painel()
    cru = json.loads(asset.read_text(encoding="utf-8"))
    cru["name"] = NOME_DO_PADRAO
    prof = Profile.model_validate(cru)
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
        restaurar_o_computador,
    )

    restaurar_o_computador()
    era = perfil_que_esta_valendo(getattr(ctx, "state", None)).nome or ""
    perfil.gravar_e_reaplicar(prof, ctx, p, era=era)
    return {"blocos": blocos_dos_botoes(_de_pe(ctx)),
            "recado": _rodape.frase_do_restauro()}


def _porque_o_proton_nao_trava(pin: Any, travar: Any) -> str | None:
    sem_o_pin = _daemon.frase_sem_o_proton_pinado()
    if travar is None:
        return sem_o_pin
    onde_mora = getattr(pin, "default_pin_conf_path", None)
    try:
        conf = onde_mora() if onde_mora is not None else None
    except Exception:
        conf = None
    if conf is None or not Path(conf).is_file():
        return sem_o_pin
    no_disco = getattr(pin, "pino_instalado_nesta_maquina", None)
    try:
        instalado = no_disco() if no_disco is not None else True
    except Exception:
        instalado = False
    if not instalado:
        return sem_o_pin
    steam_viva = getattr(pin, "steam_running", None)
    if steam_viva is None:
        from hefesto_dualsense4unix.integrations import steam_launch_options as slo

        steam_viva = slo.steam_running
    if steam_viva():
        return ("A Steam está aberta — feche-a e clique de novo. Com a Steam aberta a "
                "mudança seria perdida ao sair.")
    return None


CONSERTOS: tuple[tuple[str, list[str]], ...] = (
    ("scripts/disable_steam_input.sh", ["--apply-quiet"]),
)

SEGUNDOS_DO_CONSERTO = 30


def _versoes_que_sobram() -> list[Any]:
    try:
        from hefesto_dualsense4unix.integrations import proton_pin
        return list(proton_pin.versoes_que_sobram())
    except Exception:
        return []


def _gb(total: int) -> str:
    return formata_pt_br(total / 1e9) + " GB"


def _versoes(quantas: int) -> str:
    return "1 versão" if quantas == 1 else f"{quantas} versões"


def _frase_do_que_saiu(saiu: list[Any], recusadas: dict[str, str]) -> str:
    partes: list[str] = []
    if saiu:
        verbo = "foi apagada" if len(saiu) == 1 else "foram apagadas"
        partes.append(f"{_versoes(len(saiu))} do Proton sem uso {verbo} "
                      f"({_gb(sum(s.tamanho for s in saiu))}).")
    por_motivo: dict[str, list[str]] = {}
    for nome, motivo in recusadas.items():
        por_motivo.setdefault(motivo, []).append(nome)
    for motivo, nomes in por_motivo.items():
        if len(nomes) == 1:
            partes.append(f"{nomes[0]} ficou: {motivo}.")
        else:
            partes.append(f"{_versoes(len(nomes))} do Proton sem uso ficaram "
                          f"({', '.join(nomes)}): {motivo}.")
    return " ".join(partes)


def _levar_as_que_sobram(sobras: list[Any]) -> str:
    if not sobras:
        return ""
    try:
        from hefesto_dualsense4unix.integrations import proton_pin
        saiu, recusadas = proton_pin.desinstalar_as_que_sobram(sobras)
        return _frase_do_que_saiu(list(saiu), recusadas)
    except Exception as erro:
        return f"As versões do Proton sem uso ficaram: {erro}."


def _rodar_os_consertos(jogos: list[str] | None) -> dict[str, Any]:
    import subprocess

    relatorio: dict[str, Any] = {"ran": 0, "missing": 0, "steam_input": None,
                                 "steam_input_jogos": jogos}
    for relpath, args in CONSERTOS:
        caminho = _daemon.find_repo_file(relpath)
        if caminho is None:
            relatorio["missing"] += 1
            continue
        with contextlib.suppress(Exception):
            proc = subprocess.run(["bash", str(caminho), *args], check=False,
                                  timeout=SEGUNDOS_DO_CONSERTO,
                                  capture_output=True, text=True)
            relatorio["ran"] += 1
            if "disable_steam_input" in relpath:
                relatorio["steam_input"] = (proc.returncode,
                                            (proc.stdout or "") + (proc.stderr or ""))
    return relatorio


LINHAS_DO_DIARIO = 80


def mascarar_o_diario(texto: str) -> str:
    return _formas.mascarar(texto)


def _diario() -> str:
    import subprocess

    from hefesto_dualsense4unix.interface.frases_banidas import citar
    from hefesto_dualsense4unix.utils import identidade

    unidade = identidade.atual().unit_daemon
    try:
        saida = subprocess.run(
            ["journalctl", "--user", "-u", unidade, "-n", str(LINHAS_DO_DIARIO),
             "--no-pager", "--output", "cat"],
            capture_output=True, text=True, timeout=8)
    except Exception as erro:
        return f"Não consegui ler o registro de {unidade}: {erro}"
    texto = (saida.stdout or "").strip() or (saida.stderr or "").strip()
    if not texto:
        return f"O registro de {unidade} está vazio."
    return citar(mascarar_o_diario(texto))


def _por_na_area_de_transferencia(texto: str) -> bool:
    return _area.por(texto)


def _conhecidos_do_copiar(ctx: Contexto) -> list[str]:
    conhecidos: list[str] = []
    estado = ctx.state if isinstance(ctx.state, dict) else {}
    for controle in [*(estado.get("controllers") or []), *(ctx.mesa or [])]:
        if isinstance(controle, dict):
            conhecidos += [str(controle[chave]) for chave in ("uniq", "serial")
                           if controle.get(chave)]
    maquina = _maquina.carregar_maquina()
    conhecidos += [*(maquina.controles or {}), *(maquina.adaptadores or {})]
    return conhecidos


@gesto("09-sistema.html", "copiar-registro",
       grava="põe o registro na área de transferência")
def copiar_registro(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    texto = _no_painel(_faixa_lenta(ctx.state or None, ctx.mesa)[4])
    if not texto or texto == _tela.NAO_DEU:
        raise RuntimeError("O registro ainda está vazio — não há o que copiar.")
    texto = mascarar_com_o_que_a_tela_sabe(texto, ctx)
    if not _por_na_area_de_transferencia(texto):
        raise RuntimeError("Não consegui usar a área de transferência.")


def _o_pino() -> tuple[Any, Any]:
    import importlib

    try:
        pin: Any = importlib.import_module(
            "hefesto_dualsense4unix.integrations.proton_pin")
    except ImportError:
        pin = None
    return pin, getattr(pin, "lock_proton_for_all_games", None)


SEGUNDOS_DO_DUPLO_CLIQUE = 0.5
_ULTIMO_CLIQUE_DAS_CORRECOES: dict[str, float] = {}

FILA_DO_VIGIA = "vigia do jogo novo"


def _hora_do_clique(o: dict[str, Any]) -> float | None:
    ms = o.get("carimbo")
    if isinstance(ms, bool) or not isinstance(ms, (int, float)) or not math.isfinite(ms):
        return None
    return ms / 1000.0


def _guardar_o_interruptor(ligado: bool) -> None:
    caminho = _vigia.caminho_do_interruptor()
    try:
        escrever_inteiro(caminho, f"{_vigia.LIGADO if ligado else _vigia.DESLIGADO}\n")
    except OSError as erro:
        raise RuntimeError(
            "Não consegui guardar a escolha na pasta de configuração: "
            f"{erro.strerror or erro}.") from erro


def _reaplicar_as_correcoes() -> str:
    partes: list[str] = []
    try:
        jogos = _daemon.medir_jogos_com_steam_input()
    except Exception:
        jogos = None
    partes.append(_daemon.format_fix_safe_result(_rodar_os_consertos(jogos)))
    try:
        from hefesto_dualsense4unix.integrations import cura_por_estrada as cpe

        partes.append(cpe.frase_das_estradas(
            cpe.curar_todas_as_estradas(espera=cpe.ESPERA_DA_JANELA_S)))
    except Exception as erro:
        partes.append(f"Os outros lançadores ficaram como estavam: {erro}.")
    try:
        from hefesto_dualsense4unix.integrations import camadas_vulkan as cv

        cv.gravar_camadas_da_steam_fora(True)
        partes.append(cv.frase_do_ato(True))
    except Exception as erro:
        partes.append(f"A escolha do Vulkan ficou como estava: {erro}.")
    pin, travar = _o_pino()
    motivo = _porque_o_proton_nao_trava(pin, travar)
    if motivo:
        partes.append(motivo)
    else:
        fixado_antes = proton_fixado()
        resultado = travar(todos=True)
        if not fixado_antes or resultado.get("status") != "noop":
            partes.append(_daemon.format_proton_lock_result(resultado))
        if proton_fixado():
            apontar = getattr(pin, "apontar_os_lancadores_para_o_pino", None)
            if apontar is not None:
                apontar()
            partes.append(_levar_as_que_sobram(_versoes_que_sobram()))
    return " ".join(p for p in partes if p)


def _o_recibo_do_duplo_clique(state: Any) -> str:
    recibo = _reaplicar_as_correcoes()
    anti_storm = _daemon.frase_do_anti_storm(_tela.quantos_controles(state))
    return f"{recibo} {anti_storm}" if anti_storm else recibo


@gesto("09-sistema.html", CAMPO_DAS_CORRECOES,
       grava="liga ou desliga as correções automáticas a cada jogo novo e, no duplo clique, "
             "reaplica agora o Steam Input, os lançadores, o Vulkan e o Proton fixado")
def correcoes_automaticas(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _ARMADO.clear()
    quando = _hora_do_clique(o)
    antes = _ULTIMO_CLIQUE_DAS_CORRECOES.pop("t", None)
    duplo = (quando is not None and antes is not None
             and 0.0 <= quando - antes < SEGUNDOS_DO_DUPLO_CLIQUE)
    if quando is not None and not duplo:
        _ULTIMO_CLIQUE_DAS_CORRECOES["t"] = quando
    _guardar_o_interruptor(True if duplo else not _vigia.interruptor_ligado())
    na_fila([FILA_DO_VIGIA], _vigia.garantir, nome=FILA_DO_VIGIA)
    _LENTO.clear()
    _BARATO.clear()
    if duplo:
        _relatar_o_recibo(CAMPO_DAS_CORRECOES, _o_recibo_do_duplo_clique(ctx.state))


@gesto("09-sistema.html", CAMPO_DA_BANDEJA, grava="escolher_a_bandeja")
def bandeja(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    _ARMADO.clear()
    try:
        _bandeja.escolher_a_bandeja(not _bandeja.bandeja_ligada())
    except OSError as erro:
        raise RuntimeError(
            f"Não consegui gravar a escolha do ícone: {erro.strerror or erro}.") from erro


@gesto("09-sistema.html", CAMPO_DO_TAMANHO,
       grava="guarda o tamanho da interface na pasta de configuração")
def tamanho_da_interface_gesto(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    escolha = str(o.get("v") or "")
    validos = [v for v, _, _ in TAMANHOS_DA_INTERFACE]
    if not escolha.isdigit() or int(escolha) not in validos:
        raise ValueError(
            f"{CAMPO_DO_TAMANHO}: {escolha!r} não é um dos tamanhos ({validos}). O botão manda "
            "`data-v` com o percentual.")
    guardar_o_tamanho(int(escolha))


@gesto("09-sistema.html", "salvar-registro",
       grava="grava o registro num arquivo que o usuário escolhe")
def salvar_registro(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    texto = _no_painel(_faixa_lenta(ctx.state or None, ctx.mesa)[4])
    if not texto or texto == _tela.NAO_DEU:
        raise RuntimeError("O registro ainda está vazio — não há o que guardar.")
    escolhido = p.salvar_arquivo("Onde guardar o registro",
                                 sugestao=str(Path.home() / "hefesto-registro.txt"))
    if not escolhido:
        return
    texto = mascarar_com_o_que_a_tela_sabe(texto, ctx)
    try:
        Path(escolhido).write_text(texto + "\n", encoding="utf-8")
    except OSError as erro:
        raise RuntimeError(
            f"Não consegui guardar o registro: {erro.strerror or erro}.") from erro


PONTE = {"chamar", "chamar_detalhado", "machine_declare", "profile_switch"}
METODOS = {"daemon.resume", "daemon.reload", "launch_env.refresh",
           "machine.declare"}


PAGINA = "09-sistema.html"
PISO_DA_ABA = 12
PROVAS = [
    {"pagina": PAGINA, "gesto": "atualizar", "clique": {},
     "chama": [("chamar_detalhado", ["daemon.reload"], {})]},
    {"pagina": PAGINA, "gesto": "perfil-da-mesa",
     "clique": {"v": "bateria_longa"},
     "chama": [("machine_declare",
                [{"orcamento": {"teto": _teto_do_perfil("bateria_longa")}}], {})]},
    {"pagina": PAGINA, "gesto": "perfil-da-mesa", "clique": {"v": "eu_escolho"},
     "chama": [("machine_declare",
                [{"orcamento": {"teto": _teto_do_perfil("eu_escolho")}}], {})]},
]

CAMPO_DA_JANELA_AO_ENTRAR = "janela-ao-entrar"


def _da_janela_ao_entrar() -> dict[str, bool]:
    from hefesto_dualsense4unix.app.actions import janela_ao_entrar as _janela

    return {CAMPO_DA_JANELA_AO_ENTRAR: _janela.ligada()}


@gesto("09-sistema.html", CAMPO_DA_JANELA_AO_ENTRAR, grava="escolher_a_janela_ao_entrar",
       um_por_vez=True)
def janela_ao_entrar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from hefesto_dualsense4unix.app.actions import janela_ao_entrar as _janela

    _janela.escolher_a_janela_ao_entrar(not _janela.ligada())


SEM_ECO = ("atualizar", "autostart", "perfil-da-mesa", "reiniciar",
           "copiar-registro", CAMPO_DAS_CORRECOES, CAMPO_DO_TAMANHO, "salvar-registro",
           CAMPO_DA_BANDEJA, CAMPO_DA_JANELA_AO_ENTRAR)


def _a_primeira_da_faixa_lenta(state: dict[str, Any] | None,
                               mesa: list[dict[str, Any]] | None) -> tuple[Any, ...]:
    if not fios.no_fio_da_janela():
        return _ler_a_faixa_lenta(state, pode_perguntar=False, mesa=mesa)
    if not _LENTO_EM_VOO[0]:
        _LENTO_EM_VOO[0] = True
        fios.soltar("hefesto-faixa-lenta", _guardar_a_faixa_lenta, state, mesa, _LENTO_SELO[0])
    raise fios.AindaNaoChegou("a faixa lenta da 09")


def _as_baratas_sem_esperar() -> tuple[int | None, str | None, bool | None]:
    from . import em_fundo

    def ler() -> tuple[int | None, str | None, bool | None]:
        return (_adaptadores(), _sessao(), proton_fixado())

    if not fios.no_fio_da_janela():
        return ler()
    valor = em_fundo.em_fundo("baratas-da-09", ler, 0.0)
    if valor is None:
        raise fios.AindaNaoChegou("as leituras baratas da 09")
    return valor  # type: ignore[no-any-return]


def mascarar_com_o_que_a_tela_sabe(texto: str, ctx: Contexto) -> str:
    return _formas.mascarar(texto, _conhecidos_do_copiar(ctx))
