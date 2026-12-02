#!/usr/bin/env python3
"""O RODAPÉ, e ele é das DEZ abas: Aplicar · Salvar perfil · Importar · Exportar.

Ele mora no `topo.html`, que é o esqueleto compartilhado — logo não pertence a
nenhum pacote de aba. Os gestos são registrados em `("*", nome)`, que o
`gesto_da_pagina` resolve depois de não achar o da página.

O QUE CADA BOTÃO É NO PRODUTO ESTÁVEL, medido em 01/09/2026 a pedido
(salvar, exportar e importar, separados, conferindo se o que cada botão faz
condiz com o que ele diz):

    Aplicar   `profile.reaplicar`, a cadeia da ativação (desde 01/10/2026; o
              `profile.apply_draft` antigo saiu do daemon)
    Salvar    `footer_actions.on_save_profile` → diálogo de nome + save_profile
    Importar  `footer_actions.on_import_profile` → FileChooser + validação
    Exportar  **NÃO EXISTE**

**"Exportar" é um botão que o desenho criou e o produto nunca teve.** Não há
handler no `src/` e não há botão no `main.glade` (que traz `btn_footer_apply`,
`btn_footer_import` e `btn_footer_save_profile`, e mais nenhum). É feature NOVA
— barata, porque o perfil já é JSON no disco — e chamá-la de "ligação"
esconderia trabalho.

O "APLICAR" NÃO É REDUNDANTE, mesmo com a decisão de produto de que clicar já aplica.
O que ele carrega sozinho é o **depois**: modo e máscara, que o jogo só lê
quando abre, e que por isso não podem ir na hora. Foi um defeito real de
08/08/2026, na queixa de uso: o clique no Aplicar verde do rodapé não aplicava
nem abria o pop-up.

A CARONA DO ATALHO DE INICIALIZAÇÃO — QUEM PEGA E QUEM NÃO PEGA (06/09/2026)
---------------------------------------------------------------------------
Decisão do produto, `07-Q1`: aplicar automaticamente, como era na GTK — e o
desenho é esse desde 16/08: sem botão na interface, o atalho se corrige
sozinho ao aplicar ou salvar o perfil, dentro ou fora da guia
de perfis. Quem repõe é `perfil.com_a_carona()`, atrás do `carona.ligada()`
do dono. A notícia (quando há) vai ao diário da janela e não à tela — desde
13/09/2026, ver `_recado`.

=========  =======  ==========================================================
gesto      carona?  a razão
=========  =======  ==========================================================
Aplicar    SIM      manda o perfil aos controles; sem o atalho o jogo continua
                    sem enxergar o controle
Salvar     SIM      grava o perfil no disco do usuário — o "salvar" literal do
                    pedido
Importar   SIM      um perfil novo entra na pasta e passa a valer
Exportar   não      copia um arquivo para FORA (`origem.read_bytes()`) e não
                    toca o perfil ativo: não há nada a repor
=========  =======  ==========================================================

**E a carona não muda o desfecho do gesto**: a carona roda DEPOIS do trabalho dar
certo, nunca antes, e `com_a_carona` nunca levanta. Uma exceção ali
transformaria uma gravação bem-sucedida em tarja de recusa.

OS DOIS DE FORA NA JANELA ESTÁVEL CONTINUAM DE FORA AQUI, pelas razões medidas
do dono (`app/actions/carona_do_wrapper.py:62-80`): o **«Aplicar aos jogos da
Steam»** já É a aplicação em massa e tem uma máquina que a sentinela não tem
(pedir consentimento para fechar a Steam) — trocá-la seria regressão; e o
**AUTOSWITCH** aplica perfil exatamente quando o jogo está SUBINDO, que é a
condição em que escrever a linha da Steam é jogar o reparo fora.
"""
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
    """A notícia da carona vai ao DIÁRIO da janela — e não mais à tela.

    ATÉ 13/09/2026 A FRASE IA AO CARTÃO, como `{"recado": …}` pelo canal de sucesso
    do piloto (a D-01). Saíram por pedido de produto, com a foto deste rodapé: as
    frases de status do rodapé não aparecem
    em nenhuma aba da interface (TELA-CALADA-01). Medido no
    piloto oculto antes da cura: o «Aplicar» com um jogo sem o atalho escrevia
    a frase na faixa da 01, no cartão do P1 da 02 — onde a frase já chegava vinda
    da 01 — e na faixa da 05.

    QUEM REPÕE O ATALHO É A CARONA, NÃO A FRASE: os três gestos continuam
    chamando `perfil.com_a_carona()` e o `localconfig.vdf` continua consertado.
    O que muda é só a notícia, que sai no `interface.log` como `[relato]`. O
    "deu certo" na tela é a piscada verde de ~1,5 s no botão (decisão de produto,
    `03-Q4`).

    UM LUGAR SÓ para os três gestos do rodapé: a terceira cópia de um `print` é
    a que esquece o `strip()` e relata uma linha vazia.
    """
    frase = frase.strip()
    if frase:
        print(f"[relato] rodapé · carona: {frase}", file=sys.stderr)


def _draft_do_ativo(nome: str) -> Any:
    """O `DraftConfig` do perfil `nome`, lido do disco e só dele."""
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
    """O contexto do gesto, com o estado do serviço, quando o reinício é desta janela.

    Com a marca acesa (`session.reinicio_em_curso`), espera o serviço responder com perfil ativo
    DEPOIS de o `restart` voltar, pelo teto do `start`, e segue com o estado dele: o boot restaura
    o perfil do jogo 2 s depois de escutar (21/11/2026), e mandar o nome da escolha antes o fazia
    desistir (`a_escolha_nao_entra_por_cima`). Sem o que restaurar, não espera. Vencido o teto,
    recusa com `a09_sistema.REINICIO_EM_CURSO`. Sem a marca, devolve o contexto como veio.
    """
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
    """O botão verde. Manda o perfil ativo INTEIRO aos controles, sem gravar."""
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
    """Regrava o perfil ATIVO como o disco o tem, normalizado, e roda a carona.

    O MESMO RASCUNHO DO «APLICAR», EM TODA ABA (:func:`_draft_do_ativo`), e
    nunca o aparelho: cada escolha do usuário já foi ao disco no gesto que a fez
    (decisão D2 de 05/09). O que sobra ao Salvar é a rede de segurança dessa
    decisão: validar, migrar e escrever o arquivo na forma de hoje. Salvar duas
    vezes grava o mesmo arquivo. Decisão `D-2709-O-SALVAR-LE-O-PERFIL`.

    A JANELA ESTÁVEL PERGUNTA O NOME; aqui ele grava no perfil ativo, sem
    perguntar (a interface nova é de ação imediata, decisão de 01/09).
    Salvar com outro nome é o "Duplicar" da aba Perfis.

    SEM PERFIL ATIVO, REGRAVA O PADRÃO DO COMPUTADOR, sem recado
    (D-0112-QUEM-MANDA-NO-CONTROLE, :func:`_salvar_o_computador`).

    PELO FUNIL DOS GESTOS DE CAMPO, desde 02/10/2026
    (O-APLICAR-E-O-SALVAR-JA-ATUALIZAM-01): :func:`perfil.gravar_e_reaplicar`
    grava, reaplica o perfil quando ele é o que vale, e avisa o lançamento. Até
    aqui o Salvar ia ao `save_profile` direto e não falava com o daemon: o
    arquivo mudava e o controle seguia com o que tinha. Depois, a volta
    (:func:`perfil.a_volta_do_perfil`), como o «Aplicar» e o «Importar».
    """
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
    """O Salvar sem perfil ativo: o padrão do computador regravado como o disco o tem."""
    perfil._com_o_src()
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_computador
    from hefesto_dualsense4unix.utils.maquina import gravar_o_computador

    if not gravar_o_computador(o_computador().model_dump(mode="json")):
        raise RuntimeError("salvar: o padrão do computador não foi regravado.")


@gesto("*", "salvar-e-aplicar", grava="gravar_e_reaplicar")
def salvar_e_aplicar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """O Start na Navegação Interna: o «Salvar» e, na mesma fila, o «Aplicar».

    Pedido de 19/10/2026: o Start do controle grava o perfil e o manda aos controles, como a troca
    de jogo faz sozinha. Os dois num gesto só, porque dois gestos soltos se cruzariam: o «Aplicar»
    não grava e não espera a fila de quem grava.
    """
    from .a04_iluminacao import sem_resposta_do_daemon

    ctx = _esperar_o_servico_que_reinicia(ctx, p)
    salvar(ctx, o, p)
    if not perfil_do_rodape(ctx.state):
        return
    if p.profile_reaplicar(perfil_do_rodape(ctx.state), prender=True) is None:
        raise sem_resposta_do_daemon()


def perfil_do_rodape(state: Any) -> str:
    """O perfil dos três gestos do rodapé: o ativo, ou a escolha do usuário.

    O-MODO-FREESTYLE-02, 24/09/2026: nasceu `perfil_do_salvar` e servia só ao
    Salvar; agora os três perguntam aqui. `perfil.nome_do_ativo` responde as
    duas pernas: o daemon, depois o disco — e a perna do disco é a pergunta do boot
    (`utils.session.o_nome_que_vale_sem_o_servico`, pela `perfil_que_esta_valendo`). `""`
    quando as duas dizem "ninguém": a recusa de cada gesto continua dizendo o
    que fazer.

    NOTA DATADA — 01/10/2026, item 10 da `D-2909-O-HEFESTO-ABRE-NA-ESCOLHA-
    DO USUÁRIO`: havia uma terceira perna, o Freestyle (`loader.o_perfil_de_fora_do_
    jogo`), quando as duas calavam. Com «sem escolha» o chip diz «—», e o
    «Aplicar», o «Salvar» e o «Exportar» mirariam o Freestyle — e um «Aplicar»
    que o reativasse poria o Freestyle desligado como o perfil ativo. Saiu.

    NUNCA LEVANTA: as dicas do rodapé perguntam o mesmo a cada tique.
    """
    return perfil.nome_do_ativo(state)


def _sem_o_comando(bruto: bytes) -> bytes:
    """Os bytes do perfil sem o «Meu comando», que é deste computador e não viaja no arquivo."""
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
    """Os endereços dos controles ligados, na ordem do jogador, e o número de quem o tem."""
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
    """Os endereços do estado do serviço e das seções por controle dos perfis na pasta."""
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
    """Os bytes do perfil sem o endereço dos controles (o dono é o schema)."""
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
    """Escreve o perfil ativo num `.json` na pasta pessoal do usuário.

    FEATURE NOVA, e a nota importa: o produto estável NÃO tem exportação — não
    há handler no `src/` nem botão no `main.glade`. O botão veio do desenho.

    O USUÁRIO ESCOLHE ONDE, pelo seletor do sistema — o mesmo ponto de extensão do
    "Importar", injetado pelo piloto. A sugestão é `hefesto-<perfil>.json` na
    pasta pessoal, para que aceitar sem pensar já dê num lugar previsível.

    Copia o arquivo sem o pydantic (que normalizaria campos); o `v` «compartilhar» tira o endereço.

    SEM PERFIL ATIVO, EXPORTA O «FREESTYLE» (:func:`perfil_do_rodape`).
    """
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
    """As seções de controle de fora vão aos daqui pelo número do jogador, ou saem (no diário)."""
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
    """O perfil novo de um XML do DS4Windows (botões, luz e zona morta); ``None`` se não é um."""
    perfil._com_o_src()
    from hefesto_dualsense4unix.integrations import layout_de_outro_programa as lop

    if not lop.e_perfil_do_ds4windows(texto):
        return None
    return lop.perfil_do_layout(lop.layout_do_ds4windows(texto), nome)


@gesto("*", "importar", grava="save_profile")
def importar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    """Carrega o perfil que o usuário escolhe (`.json` do Hefesto ou XML do DS4Windows).

    A validação é a do produto (`Profile.model_validate`) e vem ANTES de tocar a pasta. O conflito
    de nome não sobrescreve: o `name` muda junto (`loader.nome_livre`, «Corrida 2») e a gravação é
    a do `save_profile`; o importado vira o aberto no editor da aba Perfis. Depois de gravar vem a
    volta (:func:`perfil.a_volta_do_perfil`), como no «Salvar». O porquê de cada peça mora em
    `docs/research/o-porque-dos-modulos.md`.
    """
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
