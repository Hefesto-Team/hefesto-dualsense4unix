#!/usr/bin/env python3
"""O pacote da aba `07` Lançadores — a aba que era desenho inteiro.

A DECISÃO DE PRODUTO QUE ABRIU ESTA ABA, que CADUCOU outra, de um dia antes:

    01/09/2026 — a única aba que não se faria, com só o botão levando para a
    janela antiga, era a de lançadores.

    02/09/2026 — incluir G e F aqui, porque a GTK tem um mapa funcional
    disso; a estrutura sim, e a validação de fato só junto com o mapa da
    GTK.

A `F` é esta aba (o registro «ROTA-F-a-aba-lancadores» de 02/09/2026).
A segunda decisão vale, e traz a razão: **o GTK tem o mapa funcional** —
`sentinela_do_wrapper`, `prontuario_dos_jogos`, `carona_do_wrapper` e
`launch_wrapper_dialog` já sabiam responder o que esta tela pergunta. A primeira
fica registrada com data nas duas réguas que a codificavam
(`test_o_despachante_serve_as_dez.py`, `test_o_casamento_das_dez.py`): não se
apaga decisão medida, e a nota é o que impede a próxima pessoa de reabrir.

O QUE ESTA ABA AFIRMAVA, E O QUE O PRODUTO RESPONDE
---------------------------------------------------
Medido em 02/09/2026 na máquina do usuário, com `censo_do_wrapper(anotar=False)` e
`prontuario_dos_jogos.levantar_censo` — leitura pura, nada escrito:

    o HTML afirmava                  o produto responde
    ------------------------------   -------------------------------------------
    Steam · 412 jogos                23 jogos INSTALADOS; 63 appids com o
                                     wrapper na linha do `localconfig.vdf`
    ◆ 3 jogos já sabem por onde      0 pontes confirmadas
    5 encontrados · 1 impedimento    2 lançadores achados, 0 impedidos
    Heroic · 28 jogos · NÃO CHEGAM   não achei o Heroic nesta máquina

Quatro afirmações, quatro contradições. **A cura não é apagar o desenho** — é
dar-lhe fonte, e dizer `NÃO SEI` onde não há fonte. Um selo `CHEGAM` sobre um
lançador que ninguém olhou é a `A-CASA-SABE-E-O-PRODUTO-NAO-FAZ` na cor verde.

E O NÚMERO ANDOU NO MESMO DIA, o que é o argumento inteiro desta aba: às 19h20
de 02/09, `censo_do_wrapper(anotar=False)` respondia **62** appids com o wrapper
e **um reparável — o jogo, com motivo `regressao`** (*"tinha o atalho e
perdeu"*). Às 15h a mesma leitura dava 63 e zero reparáveis. A Steam comeu a
linha de novo entre as duas medições, e **nada a repôs**: a carona
(`carona_do_wrapper.pegar_carona_no_gesto`) nunca migrou para a interface nova
— `grep -rn carona_do_wrapper src/hefesto_dualsense4unix/interface/` devolve só
comentário. Enquanto o usuário não abrir esta aba e clicar em Consertar, o jogo fica
sem o atalho. Está relatado como trabalho de fora desta aba.

O QUE MUDOU EM 02/09, À TARDE, e é a diferença entre duas perguntas
-------------------------------------------------------------------
Os cinco cartões sem censo diziam `NÃO SEI` por CONSTANTE: o pacote escrevia
sempre a mesma palavra, e a tela não podia diferir *"o produto mediu e não
sabe"* de *"ninguém pintou"*. **São duas perguntas, e o produto responde uma
das funções de graça:**

    "sei ler a biblioteca deste lançador?"   não, em nenhum dos cinco
    "este lançador está instalado aqui?"     SIM, e é um `stat` por candidato

`_onde_estao_os_lancadores` responde a segunda pelas pastas de `.desktop` que
`jogos_locais.pastas_de_atalhos()` já resolve (a spec XDG, não dois caminhos
cravados). Medido nesta máquina em 02/09/2026, com 4 pastas de atalhos:

    heroic                                      NÃO ACHEI
    flatpak                                     achado em `/usr/bin/flatpak`
    steam                     achada em `/usr/local/share/applications/steam.desktop`

O selo `off` (`NÃO ACHEI`) existia em `SELOS` desde que o desenho nasceu e
**nenhum caminho o produzia**. Ele era a palavra que faltava para a tela dizer
o que o produto mediu.

E A SEXTA ENTROU NA BUSCA À NOITE, porque a segunda pergunta não era só dos
cinco. O cartão da Steam era o único cuja presença ninguém mediu — ele tinha
CENSO, e ter censo do interior responde outra coisa. Medido com o `HOME` numa
casa de mentira, `PATH` sem binário e `pastas_de_atalhos` numa pasta vazia:

    ANTES   steam · selo 'ok' (CHEGAM) · presente True · topo "1 encontrado"
            "Os controles chegam. O atalho de inicialização está no lugar em
             0 jogos da sua biblioteca."
    DEPOIS  steam · selo 'off' (NÃO ACHEI) · presente False · topo "0 encontrados"

Uma máquina sem Steam recebia o selo VERDE, na mesma tela em que os outros
cinco diziam `NÃO ACHEI`. **Na máquina do usuário nada muda** — a Steam está lá, e a
busca a acha pelo `.desktop`.

NADA SE REESCREVE — o que este arquivo NÃO faz
----------------------------------------------
Nenhuma linha daqui decide se um jogo tem o wrapper, nem repõe o wrapper, nem
nomeia um impedimento. Quem faz é o motor, e cada função tem endereço:

    integrations/sentinela_do_wrapper.censo_do_wrapper   quem tem e quem não tem
    integrations/steam_launch_options.rotulo_do_jogo     o nome, do `appmanifest`
    integrations/prontuario_dos_jogos.jogos_instalados   os `appmanifest` do disco
    integrations/prontuario_dos_jogos.pontes_confirmadas quem já sabe por onde entrar
    integrations/prontuario_dos_jogos.classes_com_ponte  o mesmo, para os outros
    integrations/lista_de_exclusao                       a lista de exclusão
    integrations/jogos_locais.pastas_de_atalhos          onde moram os `.desktop`
    integrations/steam_launch_options.WRAPPER_LAUNCH     a linha à mostra
    app/actions/launch_wrapper_dialog.load_dismissed_appids  quem o usuário dispensou
    app/actions/launch_wrapper_dialog.extract_steam_appid    o jogo em foco
    daemon/launch_env.launch_session_appid               1º degrau da escada
    daemon/launch_env.read_last_run_marker               3º degrau da escada

O REPARO SAIU DESTA ABA — 21/09/2026, decisão de produto: os
mesmos botões para todos os lançadores, sempre. O «Consertar», o «Ver o que
impede», o «Posso fechar a Steam», o «Não perguntar», o «Copiar a linha» e os
dois do Steam Input saíram, e com eles a vigia de dentro da aba
(`_VigiaDaSteam`) e os portões do censo. Quem repõe o atalho é o vigia de fora
(`hefesto-steam-input-guard`, a cada 30 min e a cada escrita da Steam), que
na mesma noite repôs o do jogo sem clique nenhum. Os parágrafos abaixo
contam como a aba chegou até ali, e ficam como registro.

O QUE ENTROU EM 03/09/2026, e é PONTE e não código novo: a interface nova
jogava fora `gamepad_emulation.wrapper_used` — a chave que o daemon publica a
cada tique e que a GTK vira banner em DUAS abas, sem clique nenhum. `grep -rn
wrapper_used src/hefesto_dualsense4unix/interface/` só achava o dublê de
perfis. Junto vieram as duas metades que faltavam do mesmo assunto: o botão que
DISPENSA o aviso (a lista existia e só a GTK a escrevia) e o caminho para
`with_steam_closed`, sem o qual o `Consertar` recusa sempre no ensaio.

`carona_do_wrapper.passada()` responderia parte disto — mas ESCREVE no
`localconfig.vdf` quando há o que repor, e uma PINTURA que escreve em disco a
cada tique é a coisa mais perigosa que esta aba poderia fazer. A pintura usa o
CENSO (read-only, seguro com a Steam aberta — e é por isso que ele é uma camada
separada do reparo); quem chama o caminho que escreve é o gesto "Consertar" e,
desde 03/09/2026, a :class:`_VigiaDaSteam` que esse gesto arma quando é adiado
— nunca a pintura, e nunca sem um clique do usuário antes.

E FOI A ÚLTIMA METADE QUE FALTAVA: com a Steam aberta o `Consertar` recusa
dizendo *"Feche a Steam e eu reponho"*, e até 03/09 **nada reperguntava** — a
tela prometia e o usuário é que tinha de lembrar. A janela velha cumpre essa frase
desde 16/08 com um tique de `INTERVALO_DA_VIGIA_S`; a página cumpre agora com o
mesmo tique, a mesma frase e o mesmo desligador.

O DESENHO dos cartões mora em `interface/desenho_dos_lancadores.py`, e é o MESMO
que o gerador `aba07.py` usa. Um dono, dois dados — é o que impede o número
digitado de voltar: não há onde digitá-lo.

O CUSTO, E POR QUE O DISCO NÃO ENTRA NO TIQUE
----------------------------------------------
Medido em 02/09/2026, na máquina do usuário:

    censo_do_wrapper()          26 ms (85 ms na primeira)
    jogos_instalados()          12 ms
    levantar_censo()        13.440 ms   <- treze segundos e meio

O tique do piloto é de 100 ms. Ler 40 ms de disco a cada tique seria 40% do
orçamento gasto relendo um arquivo que muda uma vez por semana; o prontuário
sequer cabe. (A 500 ms, que era o tique até 04/09/2026, isso já custava 8% — a
cura vale MAIS agora, não menos.) Por isso a leitura vive na :class:`_Vigia`: a pintura NUNCA
bloqueia, uma thread refaz a conta quando passa de :data:`TTL_S`, e o
prontuário só sai do lugar quando o usuário clica em "Ver o que impede".
"""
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
    """Guarda a última leitura do disco e a refaz FORA da thread da janela.

    O CONTRATO É "NUNCA BLOQUEIE": :meth:`agora` devolve o que tem — ``None`` na
    primeira volta — e dispara a releitura quando o dado passou do TTL. Quem
    precisa do valor de verdade (um gesto, uma régua) chama :meth:`ler`, que
    bloqueia; os gestos já rodam em thread (`hefesto_vivo._gesto`).

    UMA LEITURA POR VEZ: duas varreduras concorrentes do mesmo
    `localconfig.vdf` não corrompem nada (o censo é read-only), mas dobrariam o
    I/O sem dar resposta mais nova — é o mesmo cuidado do
    `carona_do_wrapper._carona_em_curso`, pelo mesmo motivo.
    """

    def __init__(self) -> None:
        self._dado: desenho.Leitura | None = None
        self._quando = 0.0
        self._em_curso = False
        self._trava = threading.Lock()

    def agora(self) -> desenho.Leitura | None:
        """O que se sabe AGORA. Nunca bloqueia, nunca levanta."""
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
        """Invalida o cache: a próxima pintura relê o disco."""
        self._quando = 0.0

    def ler(self) -> desenho.Leitura:
        """BLOQUEIA — lê o disco. Só de thread worker, nunca do tique."""
        dado = _ler_do_disco()
        self._dado = dado
        self._quando = time.monotonic()
        return dado


VIGIA = _Vigia()


def _porque(motivo: str) -> str:
    """O motivo do censo em português de tela. As CHAVES saem do motor."""
    from hefesto_dualsense4unix.integrations import sentinela_do_wrapper as sw

    return {
        sw.MOTIVO_REGRESSAO: "tinha o atalho e perdeu",
        sw.MOTIVO_NOVO: "nunca recebeu o atalho",
        sw.MOTIVO_ESTENDIDO: "linha editada à mão — não vou tocar",
    }.get(motivo, motivo)


def _declarados() -> tuple[desenho.SemCenso, ...]:
    """O que o usuário declarou no `maquina.json`, no molde do procurador."""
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
    """Os lançadores que as extensões LIGADAS trazem, no molde do procurador.

    Quem lê o registro e confere o manifesto é o censo
    (:func:`censo_dos_lancadores.lancadores_das_extensoes`), o mesmo que o serviço consulta para
    a chave de janela e o Proton em uso: uma lista só. Desligou, o cartão sai na volta seguinte da
    vigia. Nunca levanta.
    """
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    return tuple(
        desenho.SemCenso(
            chave=ext.bloco.chave, nome=ext.bloco.rotulo, atalhos=ext.bloco.atalhos,
            comandos=ext.bloco.comandos, janelas=ext.bloco.janelas,
            titulo_do_jogo=ext.bloco.titulo_do_jogo, leitor=ext.bloco.leitor,
            modificacao=ext.bloco.chave, pela_porta=ext.pela_porta)
        for ext in censo.lancadores_das_extensoes(lugares))


def _achados_por_conteudo() -> tuple[desenho.SemCenso, ...]:
    """Os lançadores que a máquina DECLARA ser, e que ninguém digitou."""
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
    """Os atalhos que já têm linha na fila: o da extensão ligada e o do que virou extensão.

    Medido no ensaio de 19/10/2026: com o Lutris no Flatpak da máquina, o achado por conteúdo
    punha uma linha «Lutris» genérica ao lado da linha da migração (e, com a extensão ligada, ao
    lado da própria linha). O lançador que virou extensão fala por uma linha só.
    """
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    fora = {str(x["flatpak"]) for x in censo._os_que_viraram_extensao()
            if isinstance(x.get("flatpak"), str)}
    for ext in censo.lancadores_das_extensoes():
        fora |= set(ext.bloco.atalhos)
    return fora


def _onde_estao_os_lancadores(
    declarados: tuple[desenho.SemCenso, ...] | None = None,
) -> tuple[tuple[str, str], ...]:
    """PROCURA os lançadores desta máquina. Não lê dentro de nenhum.

    `declarados=None` LÊ O DISCO; uma tupla dispensa a leitura. O parâmetro
    existe para que uma passada da vigia abra o `maquina.json` UMA vez em vez de
    duas (a busca e a `Leitura` precisam da mesma lista), e para que uma régua
    monte a declaração à mão sem tocar no disco.

    A PERGUNTA É ESTREITA DE PROPÓSITO, e é a única que o produto sabe
    responder hoje sem inventar: *"este lançador está instalado aqui?"* — não
    *"quais jogos ele tem"*, nem *"os controles chegam neles"*. Responder a
    estreita com honestidade vale mais que calar as três.

    A STEAM ENTROU EM 02/09, e era a AUSÊNCIA que custava: a busca percorria
    `SEM_FONTE`, que é a lista de *"não sei ler a biblioteca dele"* — e a Steam
    não está ali porque o produto LÊ a biblioteca do usuário. Só que ter censo do
    interior não responde se o lançador está aqui, e o cartão da Steam nascia
    com `presente=True` cravado. Numa casa de mentira sem Steam nenhuma o topo
    dizia **"1 encontrado"** e o cartão acendia o selo verde `CHEGAM`. Agora a
    lista percorrida é :func:`desenho.procurados`, que devolve os de fábrica
    **mais** o que o usuário declarou.

    UM PROCURADOR SÓ, E É ESTE — 08/09/2026. O lançador que o usuário acrescenta pelo
    botão de registro não ganha busca própria: ele entra na MESMA lista,
    com os MESMOS três campos, e é achado pelas MESMAS duas buscas. Um segundo
    caminho seria a assimetria que produz duas respostas para a mesma pergunta —
    e a segunda envelhece calada, porque só a máquina do usuário a exercita.

    AS PASTAS SÃO AS DO MOTOR, e não uma lista local:
    `jogos_locais.pastas_de_atalhos()` já resolve `XDG_DATA_HOME` e
    `XDG_DATA_DIRS` pela spec, e já pagou o preço de não fazê-lo — em 23/08 o
    produto olhava DOIS diretórios cravados e perdia os 54 atalhos de
    `~/.local/share/flatpak/exports/share/applications`, que é onde um Heroic
    ou um Lutris instalados por Flatpak apareceriam. Repetir a lista aqui seria
    repetir aquele defeito num segundo lugar.

    O CUSTO É UM `stat` POR CANDIDATO, e nenhum `glob`: são seis lançadores,
    dezesseis `stem` no total e quatro pastas nesta máquina — 64 verificações de
    existência, contra as centenas de arquivos que um `glob("*.desktop")`
    abriria. Ainda assim a busca roda pela :class:`_Vigia`, fora do tique: disco é
    disco, e o orçamento do tique é de 100 ms para a janela inteira.

    NUNCA LEVANTA. Um `PATH` estranho ou uma pasta sem permissão devolve
    "não achei" para aquele lançador, que é o pior caso honesto — e degradar
    calado AQUI é requisito, o mesmo que `pastas_de_atalhos` já declara.

    O `onde` É O CAMINHO INTEIRO, e isso é o que a frase prometia. A docstring
    do `DIZ_ACHEI` (a frase saiu da tela em 11/09 e o nome em 21/09/2026) dizia
    que dizer ONDE «é o que deixa o usuário conferir a resposta sem acreditar em
    mim» — e o código tinha
    o caminho na mão e o jogava fora: `shutil.which` já devolve
    `/usr/bin/flatpak` e a linha o trocava por `PATH/flatpak`, uma notação que
    o produto não pode `ls`. O mesmo no laço das pastas: ele sabe em QUAL das quatro
    pastas o arquivo estava e guardava só o `stem`. Numa máquina com o Heroic
    nativo **e** o Heroic por Flatpak, o cartão não dizia qual dos dois achou.
    """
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
    """Os jogos que O usuário mandou não perguntar mais — e que tela nenhuma mostrava."""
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
    """Os cartões ACHADOS em que o ambiente do Hefesto falta — AS-SOLUCOES-NOS-LANCADORES-01."""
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
    """``((cartão, ((jogo, porquê), …)), …)``: o que o Proton fixado não alcança, por cartão.

    Só mede (``escrever=False``): quem fixa é o vigia da Steam, o install e o «Aplicar soluções».
    """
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
    """A frase da Steam em caixa que não deixa o Hefesto entrar (o Snap), ou ``""``. Só lê."""
    from hefesto_dualsense4unix.integrations import steam_em_caixa

    try:
        return steam_em_caixa.frase_de_quem_recusa()
    except Exception:
        return ""


def _o_aviso_da_steam_em_caixa() -> str:
    """O aviso amarelo da fila da Steam quando a caixa do Snap recusa; vazio nos demais casos."""
    from hefesto_dualsense4unix.integrations import steam_em_caixa

    frase = _DA_CAIXA["recusa"]
    if not frase:
        return ""
    return (f'<span class="lf-imped" tabindex="0" data-dica="{html.escape(frase, quote=True)}">'
            f'{html.escape(steam_em_caixa.ROTULO_DO_SNAP)}</span>')


def _ler_do_disco() -> desenho.Leitura:
    """Uma passada de leitura. **Nunca escreve** — nem no vdf, nem no registro.

    `anotar=False` NÃO É ZELO: o `censo_do_wrapper` com `anotar=True` grava o
    `wrapper-visto.json`, que é a memória que separa *"perdeu o wrapper"* de
    *"nunca teve"*. Uma PINTURA que anotasse transformaria todo jogo novo em
    "já visto" antes de o usuário ver o aviso uma única vez — e a regressão do
    jogo, que essa memória existe para nomear, ficaria muda para sempre.

    A PRESENÇA DOS LANÇADORES FICA FORA DO `try` DO CENSO, e de propósito: a
    Steam quebrada não pode apagar a resposta sobre o Heroic. Eram duas
    perguntas independentes tratadas como uma só, e é assim que uma tela inteira
    cai por causa de um arquivo.

    E DESDE QUE A STEAM ENTROU NA BUSCA, essa ordem passou a valer para a Steam
    também: o ramo de erro devolve `onde_estao=onde_estao`, então o cartão da
    Steam sabe dizer "não achei" mesmo com o vdf ilegível — e sabe **não** dizer
    isso quando o erro prova que o arquivo existe (ver
    :meth:`desenho.Leitura.viu_a_biblioteca`).
    """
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
    """``{chave do cartão: jogos}`` das extensões de lançador que entregam pela porta.

    BLOQUEIA (um RPC por extensão): só da vigia. A pergunta é o ``mods.jogos`` ao serviço, que
    guarda o que a extensão entregou pelo ``lancador.jogos``; o serviço fora do ar, a extensão sem
    conexão ou a resposta torta deixam a chave de fora, e o cartão fica sem contagem, que é a
    resposta honesta de «não sei». Nunca levanta.
    """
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
    """O cartão de extensão que entregou jogos pela porta conta como achado.

    A extensão é o lançador: o programa pode não ter atalho nem comando nesta máquina (um
    lançador que mora na rede, um script), e a lista entregue é a prova de que ele está
    aqui. O ``onde`` diz de onde veio, em palavra de tela.
    """
    nomes = {x.chave: x.nome for x in declarados if x.pela_porta}
    return tuple((chave, onde or (f"pela extensão {nomes[chave]}"
                                  if chave in da_porta and chave in nomes else ""))
                 for chave, onde in onde_estao)


def _os_que_viraram_extensao() -> tuple[tuple[str, str, str], ...]:
    """``(chave, nome, endereço)`` de quem virou extensão, tem pasta aqui e não está instalado.

    É a linha da migração: quem usava o Lutris (ou o RetroArch, o Dolphin, o mGBA) lê na fila que
    o lançador virou extensão e o endereço. Nada se instala sozinho. Nunca levanta.
    """
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    try:
        achados = censo.lancadores_que_viraram_extensao()
        instaladas = {e.entrada.id for e in REGISTRO.ler()}
    except Exception:
        _LOG.debug("os_que_viraram_extensao_falhou", exc_info=True)
        return ()
    return tuple((x.chave, x.nome, x.endereco) for x in achados if x.chave not in instaladas)


def _o_jogo_em_foco(state: dict[str, Any] | None) -> str:
    """O appid do jogo Steam em foco AGORA, ou `""`. **Não toca o disco.**"""
    from hefesto_dualsense4unix.app.actions import launch_wrapper_dialog as lwd

    if not isinstance(state, dict):
        return ""
    return lwd.extract_steam_appid(state.get("window_detect_last_class")) or ""


@dataclasses.dataclass
class _Escolha:
    """Qual cartão abriu a escolha do jogo, e para quê."""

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

_COM_BIBLIOTECA = ("heroic",)
_SEM_JOGOS = ("flatpak",)


def _chave_do_emulador(lancador: str) -> str:
    return f"emulador:{lancador}"


def _titulo_que_casa(titulo: str) -> str:
    """``PPSA21567`` → a expressão que acha o ID no título, e nada colado nele."""
    return rf"(?<!\w){re.escape(titulo)}(?!\w)"


def _biblioteca_da_extensao(item: desenho.SemCenso) -> Any:
    """A biblioteca do lançador da extensão: a do próprio leitor ou a entregue pela porta."""
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    if item.leitor is None and item.pela_porta:
        return censo.biblioteca_da_porta(item.nome, _jogos_pela_porta((item,)).get(item.chave))
    return censo.biblioteca_do_cartao(item.chave, leitor=item.leitor)


def _jogos_da_extensao(
    item: desenho.SemCenso, ja: set[str], marcado: str,
) -> tuple[list[desenho.JogoParaEscolher], dict[str, str]]:
    """Os jogos da extensão que casam uma janela, e o título de cada um que casa pelo título.

    O jogo com a janela própria (o ``janela`` que a extensão entrega, como o ``steam_app_N`` do
    jogo do Lutris que vai pelo Proton) entra pela chave da janela, como o do Heroic; o que só tem
    o ID no título entra pela chave dele, e o perfil casa pelo título (``_ESCOLHA.titulos``).
    """
    jogos: list[desenho.JogoParaEscolher] = []
    titulos: dict[str, str] = {}
    vistos: set[str] = set()
    for jogo in _biblioteca_da_extensao(item).jogos:
        if jogo.janela:
            chave = jogo.janela
        elif jogo.titulo_do_jogo:
            chave = jogo.chave
        else:
            continue
        if chave in ja or chave in vistos:
            continue
        vistos.add(chave)
        jogos.append(desenho.JogoParaEscolher(
            chave=chave, nome=jogo.nome, instalado=jogo.instalado, marcado=chave == marcado))
        if not jogo.janela:
            titulos[chave] = _titulo_que_casa(jogo.titulo_do_jogo)
    jogos.sort(key=lambda j: (not j.marcado, not j.instalado, j.nome.casefold()))
    return jogos, titulos


def _jogos_para_escolher(
    lancador: str, nome: str, state: dict[str, Any] | None,
) -> tuple[list[desenho.JogoParaEscolher], dict[str, tuple[str, ...]], bool]:
    """``(jogos, janelas por chave, é emulador)`` — a lista DAQUELE lançador.

    Só entra jogo com chave de janela (a regra da LANCADOR-AGNOSTICO-01); o jogo da escada nasce
    marcado (D-2109-O-JOGO-SE-ESCOLHE-NA-LISTA). O lançador de extensão lista os jogos do leitor
    ou da porta com a janela própria ou o ID do título (os títulos ficam em ``_ESCOLHA.titulos``);
    sem nenhum, sobra a linha «todos os jogos». Nunca levanta: é chamado de dentro de um clique.
    """
    _ESCOLHA.titulos = {}
    appid, _quando = a_escada_do_jogo(state)
    marcado = f"steam_app_{appid}" if appid is not None else ""
    ja = {e.chave for e in lista_de_exclusao.ler()}
    jogos: list[desenho.JogoParaEscolher] = []
    try:
        if lancador == desenho.STEAM:
            from hefesto_dualsense4unix.integrations import proton_pin
            from hefesto_dualsense4unix.integrations import steam_launch_options as slo

            for numero in proton_pin.list_installed_appids():
                chave = f"steam_app_{numero}"
                jogos.append(desenho.JogoParaEscolher(
                    chave=chave, nome=slo.nome_do_appid(numero) or f"appid {numero}",
                    marcado=chave == marcado))
        elif lancador in _COM_BIBLIOTECA:
            from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

            for jogo in censo.biblioteca_do_cartao(lancador).jogos:
                chave = jogo.classe_de_janela
                if chave and not jogo.e_acessorio:
                    jogos.append(desenho.JogoParaEscolher(
                        chave=chave, nome=jogo.nome, instalado=bool(jogo.instalado),
                        marcado=chave == marcado))
        elif lancador not in _SEM_JOGOS:
            chave = _chave_do_emulador(lancador)
            item = next((x for x in desenho.procurados(_declarados())
                         if x.chave == lancador), None)
            if item is not None and (item.leitor is not None or item.pela_porta):
                da_extensao, titulos = _jogos_da_extensao(item, ja, marcado)
                if da_extensao:
                    _ESCOLHA.titulos = titulos
                    return da_extensao, {}, False
            janelas = tuple(dict.fromkeys(
                (*(item.atalhos if item else ()), *(item.comandos if item else ()),
                 *(item.janelas if item else ()))))
            linha = desenho.JogoParaEscolher(
                chave=chave, nome=f"{nome} — todos os jogos", marcado=True)
            return ([] if chave in ja else [linha]), {chave: janelas}, True
    except Exception:
        logging.getLogger(__name__).debug("lista_da_escolha_falhou", exc_info=True)
    jogos = [j for j in jogos if j.chave not in ja]
    jogos.sort(key=lambda j: (not j.marcado, not j.instalado, j.nome.casefold()))
    return jogos, {}, False


def _abrir_a_escolha(modo: str, lancador: str, state: dict[str, Any] | None) -> None:
    """Monta a lista do lançador clicado na janela «Criar perfis». Nunca levanta."""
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
    """O recibo de um gesto da exclusão, no diário — a tela mostra o cartão."""
    print(f"[relato] {PAGINA} · {gesto_}: {frase}", file=sys.stderr)


def _resposta(lida: desenho.Leitura | None,
              state: dict[str, Any] | None = None) -> dict[str, Any]:
    """A carga da aba, a mesma no tique e no gesto: a conta, a fila e as janelas abertas."""
    cartoes = desenho.cartoes(lida)
    return _com_as_extensoes({"mesa": {}, "blocos": {}}, cartoes,
                             lida.viraram_extensao if lida is not None else (),
                             desenho.os_outros(lida, cartoes))


@registrar("07-lancadores.html")
def pacote(ctx: Contexto) -> dict[str, Any]:
    """A aba inteira, e NÃO depende de controle nenhum."""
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
    """`(appid, "aberto"|"fechado")` — as TRÊS evidências da GTK, nesta ordem.

    A ORDEM É A DA JANELA VELHA, e a ordem vem de lá: `daemon_actions`
    (`_appid_do_jogo_ativo`) já respondia esta pergunta com as três, da mais
    forte para a mais tolerante, e a interface nova usava UMA.

    1. `launch_env.launch_session_appid()` — jogo lançado PELO wrapper e ainda
       vivo (marker no disco + pid vivo). Autoritativa e imune a alt-tab, que é
       exatamente o que acontece aqui: para clicar nesta aba o usuário SAI do jogo;
    2. `window_detect_last_class` do estado do daemon, traduzida pelo
       `extract_steam_appid` do lembrete. Cobre o jogo aberto SEM o wrapper —
       o que a primeira, por construção, não alcança;
    3. o marker `last_run` cru — o ÚLTIMO jogo lançado pelo wrapper, **mesmo já
       fechado**. É o caso que a GTK documenta com todas as letras: *"o jogo
       não funcionou, o usuário fechou, e só então veio reclamar"*.

    QUEM A USA: a lista da escolha do jogo (o aberto, ou o último, nasce
    marcado) e a aba Jogar. Com uma evidência só, a do jogo RODANDO enquanto o usuário
    clica na janela do Hefesto, a escada falharia justamente quando o usuário saiu do
    jogo para clicar.

    A ESCADA É DAQUI E O ESTADO VEM DE FORA: a GTK faz uma chamada de IPC no
    degrau 2 (`daemon_state_full()`); aqui o `state` já chegou pelo `Contexto`,
    então o degrau sai de graça. Um IPC dentro de um gesto de tela seria uma
    segunda ida ao daemon para saber o que a janela acabou de receber.

    NUNCA LEVANTA — os três degraus leem disco, e disco falha. Um degrau que
    explode não pode comer os outros dois: cada um vai no seu `try`, como a GTK
    faz com o `contextlib.suppress`.
    """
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
    """«Criar perfil para um jogo»: a mesma escolha, no modo do perfil."""
    _abrir_a_escolha(desenho.CRIAR_PERFIL, str(o.get("v") or ""), ctx.state)
    return _resposta(VIGIA.agora(), ctx.state)


def _criar_o_perfil_de(ctx: Contexto, p: Any, jogo: desenho.JogoParaEscolher) -> str:
    """Cria o perfil do jogo pela aba Perfis e devolve a frase do produto."""
    from . import a10_perfis

    titulo = _ESCOLHA.titulos.get(jogo.chave, "")
    if titulo:
        from hefesto_dualsense4unix.profiles.schema import MatchCriteria

        regra = MatchCriteria(window_title_regex=titulo)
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
    """`Meu Emulador à Solta` → `meu emulador a solta`. Só para fabricar a CHAVE."""
    import unicodedata

    cru = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in cru if not unicodedata.combining(c)).lower()


def chave_do_rotulo(rotulo: str) -> str:
    """A chave de um lançador novo, a partir do nome que o usuário deu.

    O NOME VIRA ATRIBUTO DE HTML (`data-lancador`, e o prefixo de todo `data-campo`
    do cartão), então a forma é a que `maquina._CHAVE_DE_LANCADOR` cobra:
    minúscula, sem acento, sem espaço. Fabricá-la aqui é o que poupa o usuário de
    digitar um identificador — o que a tela pede é o NOME.

    DEVOLVE `""` QUANDO NÃO SOBRA NADA (um rótulo só de pontuação), e quem chama
    recusa dizendo. Fabricar uma chave de um nome que não tem letra nem número
    daria um cartão endereçado por acaso.
    """
    limpo = re.sub(r"[^a-z0-9]+", "-", _sem_acento(rotulo)).strip("-")
    return limpo[:32].strip("-")


def onde_isso_esta(alvo: str) -> tuple[str, str, str]:
    """O que o usuário digitou, resolvido no disco: `(campo, agulha, onde)`."""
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
    """Os botões que o cartão de `chave` tem ACESOS na 07 publicada NESTE instante.

    A fileira é a da página (`exp.BOTOES`, acesa por `exp.botao_ativo`): o achado acende «Criar
    perfis» e «Configurar», o não achado acende só o «Identificar». Não é a de `desenho.cartoes`,
    que descreve a fileira velha e já não é o que a tela mostra.
    """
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
    """A recusa do botão global para um lançador que já tem cartão de fábrica.

    Cita só o botão que o cartão tem aceso: o «Configurar», que abre a janela do «Onde ele está».
    Sem ele aceso (o lançador não foi achado, ou a leitura falhou), a frase diz o fato e para.
    """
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
    """`(rótulo, alvo)` da tela de registro, já aparados."""
    forma = o.get("forma") or {}
    if not isinstance(forma, dict):
        forma = {}
    return (str(forma.get(desenho.NOVO_ROTULO) or "").strip(),
            str(forma.get(desenho.NOVO_ALVO) or "").strip())


COMO_EXTENSAO = "extensao"  # (noqa-acento)


def _entra_como_extensao(o: dict[str, Any]) -> bool:
    """O seletor «Do sistema | Como extensão» da janela Adicionar um lançador, lido da forma."""
    forma = o.get("forma") or {}
    return isinstance(forma, dict) and str(forma.get(desenho.NOVO_COMO) or "") == COMO_EXTENSAO


@gesto("07-lancadores.html", desenho.ADICIONAR, grava="machine_declare")
def adicionar_lancador(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """«Localizar este Lançador» — o usuário diz ONDE ele está, e o cartão acende.

    ELE NÃO INSTALA NADA, e o cartão já explicava por quê antes de este gesto
    existir: *"Instalado de outro jeito (um AppImage solto, por exemplo) ele não
    aparece aqui"*. O que faltava não era o programa — era o produto saber onde
    procurá-lo. Ver :data:`desenho.ADICIONAR_ROTULO`.

    **AS DUAS METADES.** Sem `forma`, o clique é o do botão de um cartão: ele só
    aponta a tela para aquele cartão e devolve a aba repintada, com a linha de
    cima dizendo de quem se trata. Com `forma`, é o «Adicionar» da tela — e é
    aqui que se grava.

    **NÃO GRAVA O QUE NÃO ESTÁ NO DISCO**, e esta é a regra que mais importa:
    :func:`onde_isso_esta` procura antes, com as MESMAS duas buscas do
    procurador. Se não acha, o gesto recusa dizendo o que procurou. Um declarado
    que a busca nunca acha é um cartão «NÃO LOCALIZADO» permanente — a tela
    mentindo sobre uma coisa que o usuário mesmo declarou.

    **A CHAVE REPETIDA ENSINA, NÃO DUPLICA** (ver :func:`desenho.procurados`).
    Pelo botão de um cartão isso é o ato inteiro. Pelo botão GLOBAL não é: ali
    o usuário quis um lançador NOVO, e um nome que por acaso caia sobre um cartão de
    fábrica faria o rótulo dado ser descartado em silêncio. Esse caso recusa
    dizendo qual cartão já responde por aquele nome.

    O `machine.declare` E NÃO UMA ESCRITA DAQUI: o `maquina.json` tem UM
    escritor (`_handle_machine_declare`), e o lock dele é de PROCESSO. Uma
    segunda escrita viva noutro processo perde a declaração de quem gravou
    primeiro, sem uma linha de erro.
    """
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
    """`onde_isso_esta`, e a RECUSA na língua de quem DIGITOU."""
    achado = onde_isso_esta(alvo)
    if not achado[0]:
        raise RuntimeError(
            f"Não achei {alvo!r} nesta máquina. Procurei o comando no `PATH` e "
            f"o atalho `{alvo.rsplit('/', 1)[-1]}.desktop` nas pastas de "
            f"aplicativos. Confira e tente de novo; nada foi guardado.")
    return achado


def _guardar_onde_ele_esta(p: Any, rotulo: str, alvo: str,
                           achar: Callable[[str], tuple[str, str, str]]) -> str:
    """Grava a agulha no `maquina.json` e devolve o RECIBO. Dono único da escrita."""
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
    """A primeira pasta de atalhos que existe, ou `""`. NUNCA levanta."""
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
    """`onde_isso_esta`, e a RECUSA na língua de quem APONTOU um arquivo.

    **A RECUSA É OUTRA, e a diferença é medida.** Quem digitou errou o comando
    ou o nome do atalho, e a frase manda conferir os dois. Quem apontou com o
    mouse acertou o arquivo — o que ele pode ter errado é a PASTA: o produto só
    reencontra um `.desktop` que esteja numa das quatro pastas de aplicativos
    (`jogos_locais.pastas_de_atalhos`), e mandar a frase do teclado aqui seria
    dizer *"confira o caminho"* sobre um caminho que o usuário apontou com o dedo.

    **E A RECUSA ESTÁ CERTA, não é aspereza:** um atalho fora das quatro pastas
    é um lançador que a busca nunca acharia — o cartão diria «NÃO LOCALIZADO»
    para sempre sobre uma coisa que o usuário mesmo acabou de apontar. É a mesma regra
    de `onde_isso_esta`: *não se grava o que não está no disco onde o produto
    procura*.
    """
    achado = onde_isso_esta(alvo)
    if not achado[0]:
        pastas = ", ".join(str(x) for x in _pastas_de_atalhos_para_a_frase())
        raise RuntimeError(
            f"Este arquivo está fora das pastas em que eu procuro, e eu não o "
            f"reencontraria: {alvo}. Escolha um atalho de "
            f"{pastas or 'uma pasta de aplicativos'}. Nada foi guardado.")
    return achado


def _pastas_de_atalhos_para_a_frase() -> tuple[str, ...]:
    """As pastas que a recusa NOMEIA — lidas do dono, nunca digitadas."""
    from hefesto_dualsense4unix.integrations import jogos_locais as jl

    try:
        return tuple(str(x) for x in jl.pastas_de_atalhos())
    except Exception:  # pragma: no cover
        return ()


NOME_ANTES_DO_ARQUIVO = "Diga como ele se chama antes de escolher o arquivo"


class RecusaNoCampoError(ValueError):
    """A recusa que a tela conserta num campo: o piloto leva o foco ao `data-linha` de nome
    `campo`, e a frase vai só ao diário. `procurar_o_arquivo` a levanta antes do seletor."""

    def __init__(self, frase: str, campo: str) -> None:
        super().__init__(frase)
        self.campo = campo


@gesto("07-lancadores.html", desenho.PROCURAR_O_ARQUIVO, grava="machine_declare")
def procurar_o_arquivo(ctx: Contexto, o: dict[str, Any], p: Any
                       ) -> dict[str, Any] | None:
    """«Escolher o arquivo…» — o usuário aponta o `.desktop` com o mouse.

    **DECISÃO, 09/09/2026, a opção (C):** *"Ou no Máximo Localizar o
    lançador. aí eu mesmo abro a tela e procuro o .desktop."* — o campo de
    texto FICA (é o único caminho para um AppImage solto, que não tem
    `.desktop`) e ganha ao lado o botão que abre o seletor do sistema.

    **NÃO É CAPACIDADE NOVA.** `ponte.escolher_arquivo` é um ponto de extensão
    que o piloto preenche ao subir, com precedente vivo no «Importar» do
    rodapé. O pacote continua PURO — quem importa GTK é o piloto —, e é por
    isso que a régua o prova com um dublê.

    **CANCELAR NÃO É ERRO NEM NOTÍCIA**, e o `None` explícito diz isso: o usuário
    fechou o diálogo, nada mudou, e a tela não fala. Um `RuntimeError` aqui
    acenderia a tarja laranja de 30 s por um clique que o usuário mesmo desfez.

    **COM A JANELA OCULTA NÃO HÁ DIÁLOGO**, e é de propósito: uma
    `Gtk.OffscreenWindow` não tem onde pôr um modal, e abrir um sem pai o
    jogaria NA TELA DO USUÁRIO. O piloto devolve `None` e imprime no `stderr`, e este
    gesto o lê como "cancelou" — que é a leitura certa: nada foi escolhido.
    Logo a prova botão a botão (`--prova-gesto`) **não pode** exercitá-lo, e é
    por isso que ele declara `grava=` e entra em `pacotes.perigosos()` **pela
    derivação** — como o `importar` do rodapé já entra.

    **A GRAVAÇÃO É A MESMA DO «Adicionar»** (:func:`_guardar_onde_ele_esta`), e
    tem de ser: dois caminhos escrevendo o `maquina.json` cada um do seu jeito
    é como um deles esquece a colisão com cartão de fábrica. O que muda é só a
    frase de "não achei" — ver :func:`_achar_o_que_o_usuario_apontou`.
    """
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
    """`(ok, motivo)`, seja tupla ou `bool` o que a ponte devolveu."""
    if isinstance(resposta, tuple) and len(resposta) == 2:
        return bool(resposta[0]), resposta[1]
    return bool(resposta), None


TTL_DO_REGISTRO_S = 1.0
CAMPO_DA_CONTA = "mod-conta"
JANELA_DA_EXTENSAO = "#modificacao"  # (noqa-acento)
JANELA_DO_LANCADOR = "#lanc-conf"
NOME_DO_ARQUIVO_DO_MANIFESTO = "hefesto-mod.json"
TITULO_DO_SELETOR_DA_EXTENSAO = "Escolha o hefesto-mod.json da pasta da extensão"


@dataclasses.dataclass(frozen=True)
class _Instalada:
    """Uma linha do registro com o manifesto relido e o estado vivo."""

    entrada: Any
    manifesto: Any
    estado: str = ""
    nota_do_css: str = ""
    porque: str = ""
    recusas: Any = None


class _Registro:
    """As extensões instaladas, relidas no máximo a cada ``TTL_DO_REGISTRO_S`` e a cada gesto."""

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
    """A vitrine do lar de agora: o catálogo guardado ao lado dos diários dos gestos."""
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
    """O que a pessoa abriu: o ⋮ de uma extensão e as janelas, com o miolo já montado no clique."""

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
    jogo: str = ""
    vivas: tuple[Any, ...] | None = None
    controle_vivo: int | None = None
    clima: list[tuple[float, int]] = dataclasses.field(default_factory=list)
    vereditos: dict[str, Any] = dataclasses.field(default_factory=dict)
    ultimas: dict[tuple[str, str], tuple[float, str]] = dataclasses.field(default_factory=dict)
    trilhas: dict[str, list[float]] = dataclasses.field(default_factory=dict)
    trilha_em: float = float("-inf")

    def limpar(self) -> None:
        self.menu = self.permissoes = self.remover = self.conf = self.imp = self.mod = ""
        self.menu_na_conf = False
        self.impedimentos = ()
        self.layouts = {}
        self.vistas = {}
        self.frases = {}
        self.movimento = {}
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
        self.jogo = ""
        self.vivas = None
        self.opcoes_vistas: tuple[int, int] | None = None
        self.controle_vivo = None
        self.clima = []
        self.vereditos = {}
        self.ultimas = {}
        self.trilhas = {}
        self.trilha_em = float("-inf")


_MEXIDA = _Mexida()

PEDACOS_DO_VIVO = frozenset({"controle", "clima"})
PASSO_DO_CLIMA_S = 0.5
PONTOS_DO_CLIMA = 60


def _vivo_da_janela(manifesto: Any, estado: dict[str, Any] | None) -> Any:
    """O controle vivo da janela aberta: os controles e o que a extensão escreveu (o ``ao_vivo``
    do ``mods.agora``), o controle do desenho e o nível dos últimos instantes, que a janela
    guarda a cada ``PASSO_DO_CLIMA_S``; ``None`` quando o ``agora`` não pede nada disso."""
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
    return cv.vivo_de(estado, _MEXIDA.controle_vivo, tuple(n for _t, n in _MEXIDA.clima))

ULTIMAS_POR_S = 60.0
PASSO_DA_TRILHA_S = 0.5


def _ultimas_da_janela(estado: dict[str, Any] | None) -> list[Any]:
    """As últimas escritas que chegaram ao controle, para a faixa do alto: as do ``ao_vivo`` de
    agora e as que a janela lembra do último minuto, uma por canal e controle, da mais nova à mais
    velha."""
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
    """A trilha de cada canal: a cada ``PASSO_DA_TRILHA_S``, quão perto daquele instante a última
    escrita do canal chegou a algum controle (zero sem escrita no passo)."""
    agora = time.monotonic()
    if agora - _MEXIDA.trilha_em < PASSO_DA_TRILHA_S:
        return _MEXIDA.trilhas
    _MEXIDA.trilha_em = agora
    janela_ms = PASSO_DA_TRILHA_S * 1000
    mais_perto: dict[str, float] = {}
    if (estado or {}).get("ligado") is True:
        for u in exp.ultimas_do_estado(estado):
            if u.ha_ms < janela_ms:
                v = 1.0 - 0.6 * u.ha_ms / janela_ms
                mais_perto[u.canal] = max(v, mais_perto.get(u.canal, 0.0))
    for canal in exp.PALAVRA_DO_CANAL:
        pontos = _MEXIDA.trilhas.setdefault(canal, [])
        pontos.append(mais_perto.get(canal, 0.0))
        del pontos[:-exp.PONTOS_DA_TRILHA]
    return _MEXIDA.trilhas


def _blocos_dos_sentidos(manifesto: Any, estado: dict[str, Any] | None) -> dict[str, str]:
    """A cada tique, o que cada sentido lê (as ``leituras`` do estado, ao lado da opção) e a
    trilha de cada chave de canal."""
    das_opcoes = {o.id for o in manifesto.opcoes}
    blocos = {f"#mod-leitura-{ident}": exp.leitura_html(leitura)
              for ident, leitura in exp.leituras_do_estado(estado).items()
              if ident in das_opcoes}
    trilhas = _trilhas_da_janela(estado)
    for o in manifesto.opcoes:
        if o.tipo == "ligado" and o.canal:
            blocos[f"#mod-trilha-{o.id}"] = exp.trilha_html(trilhas.get(o.canal, ()))
    return blocos


TTL_DO_AGORA_S = 0.5
METODO_DO_AGORA = "mods.agora"
METODO_DO_PARAR = "mods.parar_tudo"


class _Agora:
    """O último ``acessorios.estado`` da extensão de janela aberta, relido FORA do tique.

    A pintura nunca bloqueia: :meth:`agora` devolve o que tem e, passado o ``TTL_DO_AGORA_S``,
    dispara a pergunta numa thread, pela ponte que o gesto da engrenagem trouxe. Sem serviço,
    o valor é ``None`` e a coluna fica vazia.
    """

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
        """O que se sabe AGORA. Nunca bloqueia, nunca levanta."""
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
        """BLOQUEIA: pergunta ao serviço. Só de thread de gesto, nunca do tique."""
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
    """O registro, o estado vivo e o manifesto de cada uma. Nunca levanta."""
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
    """O motivo e a última linha do diário que o supervisor gravou: a dica da chave que não roda."""
    motivo = str(do_mod.get("motivo") or "").strip()
    linha = " ".join(str(do_mod.get("ultima_linha") or "").split())
    if len(linha) > TETO_DA_ULTIMA_LINHA:
        linha = linha[: TETO_DA_ULTIMA_LINHA - 1] + "…"
    return " ".join(x for x in (motivo, f"«{linha}»" if linha else "") if x)


@contextlib.contextmanager
def _dizendo_a_recusa() -> Any:
    """A recusa da infra de modificações vira a frase que a tela mostra."""
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError

    try:
        yield
    except InstalacaoRecusadaError as exc:
        raise RuntimeError(exc.frase) from exc


@contextlib.contextmanager
def _marcando_a_recusa(mod_id: str) -> Any:
    """A recusa de ligar ou de atualizar vira a marca curta na linha da extensão, com a frase na
    dica, até o próximo gesto sobre a extensão. Quem chama põe no valor entregue a palavra da marca
    (``exp.RECUSA_DO_LIGAR``, ``exp.RECUSA_DO_ATUALIZAR``) quando o gesto é um desses; a recusa
    de outro gesto só vai ao diário. A frase é a mesma de :func:`_dizendo_a_recusa`."""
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
    """A recusa de gravar aparece na linha da opção, e a janela volta ao que está guardado."""
    try:
        with _dizendo_a_recusa():
            yield
    except RuntimeError as exc:
        _MEXIDA.recusa_do_importar = {_linha_do_importar(item, opcao_id): str(exc)}
        _montar_a_janela_da_extensao(item.entrada.id)
        raise


def _frases_do_sim(manifesto: Any, entrada: Any) -> list[str]:
    """As linhas do «sim»: as permissões e cada aparelho com a classe e o VID:PID ao lado."""
    from hefesto_dualsense4unix.mods.instalador import aceitos_de
    from hefesto_dualsense4unix.mods.manifesto import o_que_a_permissao_deixa, pedidos_do_sim
    from hefesto_dualsense4unix.mods.supervisor import frase_do_pedido

    if manifesto is None:
        return [o_que_a_permissao_deixa(x) for x in aceitos_de(entrada)]
    return [frase_do_pedido(x, manifesto) for x in pedidos_do_sim(manifesto)]


def _guardar_as_frases(mod_id: str, manifesto: Any, entrada: Any) -> None:
    """O clique lê o ``/sys`` uma vez; a pintura só repete o que o clique guardou."""
    _MEXIDA.frases[mod_id] = tuple(_frases_do_sim(manifesto, entrada))


def _frases_guardadas(manifesto: Any, entrada: Any) -> list[str]:
    from hefesto_dualsense4unix.mods.instalador import aceitos_de
    from hefesto_dualsense4unix.mods.manifesto import o_que_a_permissao_deixa, pedidos_do_sim

    if entrada.id in _MEXIDA.frases:
        return list(_MEXIDA.frases[entrada.id])
    pedidas = pedidos_do_sim(manifesto) if manifesto is not None else aceitos_de(entrada)
    return [o_que_a_permissao_deixa(x) for x in pedidas]


def _a_dica_da_barrada(item: _Instalada) -> str:
    """A dica da chave «Barrada» da extensão ligada, pela conta da porta no estado; ou vazio."""
    from hefesto_dualsense4unix.mods.porta import recusas_da_linha

    recusas = recusas_da_linha(item.recusas, time.time()) if item.entrada.ligada else None
    return exp.dica_da_barrada(recusas.total, recusas.ultima, recusas.em) if recusas else ""


def _extensao_de(item: _Instalada) -> Any:
    """A linha do quadro «Extensões» de uma modificação instalada."""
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
    """O motivo da versão que este Hefesto recusou, que espera um Hefesto novo e não o clique.
    Vazio quando o «Atualizar» tenta de verdade (nada espera, ou o Hefesto já é outro)."""
    from hefesto_dualsense4unix.mods.manifesto import versao_do_hefesto

    recusou = getattr(entrada, "hefesto_da_recusa", "")
    if not getattr(entrada, "versao_esperando", "") or recusou != versao_do_hefesto():
        return ""
    return getattr(entrada, "motivo_da_espera", "") or "Este Hefesto recusa a versão nova."


def _exige_o_sim(item: _Instalada) -> bool:
    """A chave desligada abre a folha do «sim»: há permissão nova ou aviso por ver."""
    from hefesto_dualsense4unix.mods.instalador import aceitos_de, aviso_por_ver
    from hefesto_dualsense4unix.mods.manifesto import pedidos_do_sim, permissoes_novas

    e, m = item.entrada, item.manifesto
    if e.ligada or m is None:
        return False
    return bool(permissoes_novas(aceitos_de(e), list(pedidos_do_sim(m))) or aviso_por_ver(e, m))


def _o_que_a_engrenagem_abre(manifesto: Any) -> tuple[bool, bool]:
    """``(ajustavel, abre_a_configuracao)``: a engrenagem abre a janela das opções, ou o comando
    ``lancador.configuracao`` da extensão que não tem opções; sem nenhum dos dois, não nasce. O
    manifesto que não se lê deixa a engrenagem, e a janela diz a recusa."""
    from hefesto_dualsense4unix.mods.manifesto import configuracao_do_lancador, tem_o_que_ajustar

    if manifesto is None or tem_o_que_ajustar(manifesto):
        return True, False
    if "lancador" in manifesto.tipos and configuracao_do_lancador(manifesto):
        return True, True
    return False, False


def _o_que_a_atualizacao_espera(item: _Instalada) -> tuple[str, ...]:
    """As frases do que a atualização da extensão espera o «sim» para ligar de novo."""
    from hefesto_dualsense4unix.mods.instalador import o_que_a_atualizacao_espera

    if item.manifesto is None:
        return ()
    return tuple(o_que_a_atualizacao_espera(item.entrada, item.manifesto))


def _o_que_pede(item: _Instalada) -> str:
    """O aviso e as permissões da extensão cuja folha do «sim» já foi aberta: a chave diz
    «Aceitar e ligar» e a folha traz o texto.

    Vazio quando a folha ainda não foi aberta, ou quando a extensão já está ligada.
    """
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
    """A contagem da fila: «48 jogos», sem o «instalados» do cartão velho.

    A linha da fila só tem lugar para a contagem: a frase do cartão velho («Abra o Heroic uma
    vez…») passava por baixo dos três botões, e fica fora. A biblioteca lida (o Heroic, a
    extensão de lançador) conta os instalados: «12 jogos na biblioteca · 2 instalados» vira
    «2 jogos», o mesmo número que a Steam conta.
    """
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
    """A fila: um cartão por lançador, a migração de quem virou extensão e, no fim, «Outros»."""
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
    """Acrescenta à carga da aba o quadro das extensões, a fila e as janelas abertas."""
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
    if _MEXIDA.html_mod and _MEXIDA.agora:
        do_mod = next((i for i in instaladas if i.entrada.id == _MEXIDA.mod), None)
        estado = _AGORA.agora()
        vivo = _vivo_da_janela(do_mod.manifesto if do_mod else None, estado)
        blocos["#mod-agora"] = exp.agora_html(
            _MEXIDA.agora, estado,
            processo=exp.processo_de(do_mod.entrada.ligada, do_mod.estado) if do_mod else "",
            porque=do_mod.porque if do_mod else "", ligas=_MEXIDA.ligas, vivo=vivo,
            mod=_MEXIDA.mod, ultimas=_ultimas_da_janela(estado))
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


def _jogos_com_perfil() -> tuple[tuple[str, str], ...]:
    """Os jogos que o Hefesto conhece: (``steam_app_<N>``, nome do perfil), na ordem dos nomes.

    É o perfil que declara o jogo (``match.window_class``); sem perfil, o jogo não está aqui.
    """
    from hefesto_dualsense4unix.profiles.loader import load_all_profiles
    from hefesto_dualsense4unix.profiles.schema import MatchCriteria
    from hefesto_dualsense4unix.profiles.steam_app import steam_appid_from_wm_class

    try:
        perfis = list(load_all_profiles())
    except Exception:
        _LOG.debug("perfis_ilegiveis_para_a_lista_de_jogos", exc_info=True)
        return ()
    achados: dict[str, str] = {}
    for perfil_ in perfis:
        if not isinstance(perfil_.match, MatchCriteria):
            continue
        for classe in perfil_.match.window_class:
            appid = steam_appid_from_wm_class(classe)
            if appid is not None:
                achados.setdefault(f"steam_app_{appid}", perfil_.name)
    return tuple(sorted(achados.items(), key=lambda par: (par[1].casefold(), par[0])))


def _seguir_o_meu_css(instaladas: Sequence[_Instalada]) -> None:
    """A janela da extensão aberta segue o ``meu.css`` salvo e o ligar e desligar feitos de fora,
    como a página segue a folha: a frase da recusa e o tema em uso entram e saem sem reabrir a
    janela. Usa só o que o registro já leu."""
    if not (_MEXIDA.html_mod and _MEXIDA.mod):
        return
    item = next((i for i in instaladas if i.entrada.id == _MEXIDA.mod), None)
    if item is not None and item.manifesto is not None and (
            item.nota_do_css != _MEXIDA.nota_do_css or _pinta(item) != _MEXIDA.pinta):
        with em_fundo.etapa("janela"):
            _montar_a_janela_da_extensao(_MEXIDA.mod, item)


def _pinta(item: _Instalada) -> bool:
    """A extensão pinta a tela: ligada e com a permissão ``tema`` aceita (o ``tema_da_casa``)."""
    return bool(item.entrada.ligada) and "tema" in item.entrada.permissoes_aceitas


def _notas_do_tema(manifesto: Any, mod_id: str) -> dict[str, str]:
    """A recusa do tema e a do destaque, na linha da opção que os escolhe, quando o tema que vale
    na casa é o desta extensão."""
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
    """O tema que a extensão pinta quando ligada, ou ``None`` quando não pinta tema."""
    return _retrato_da_janela(manifesto, pinta=True)


def _retrato_da_janela(manifesto: Any, pinta: bool) -> Any:
    """O tema para a janela da extensão: com ``pinta`` falso, o que a tela pinta sem a extensão."""
    from hefesto_dualsense4unix.mods import retrato_do_tema

    if "tema" not in manifesto.tipos or not manifesto.tema:
        return None
    return retrato_do_tema.retratar(manifesto, _lugares(), pinta=pinta)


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
    _MEXIDA.agora = tuple(manifesto.agora)
    estado = _estado_da_janela(manifesto)
    para, proprios = _o_para_da_janela(manifesto, retrato)
    valores = {**guardados, **proprios}
    jogos = _jogos_com_perfil() if any(x.tipo == "jogos" for x in manifesto.opcoes) else ()
    nota = _MEXIDA.nota_do_css = item.nota_do_css
    notas = {**_notas_do_tema(manifesto, mod_id), **_MEXIDA.recusa_do_importar}
    vivas = _MEXIDA.vivas = _o_que_muda_a_janela(manifesto, estado)
    _MEXIDA.opcoes_vistas = _as_opcoes_no_disco(mod_id)
    presentes, jogo, memoria, _lidos = vivas
    valores = {**valores, **{x.id: memoria for x in manifesto.opcoes if x.tipo == "memoria"}}
    aparecem = opcoes.aparecem(manifesto, valores, presentes)
    linhas = [exp.OpcaoDaJanela(
        mod=mod_id, id=x.id, rotulo=x.rotulo, tipo=x.tipo, valor=_valor_na_tela(valores[x.id]),
        escolhas=opcoes.escolhas_de(manifesto, x, valores, _publicadas(manifesto, x, estado)),
        grupo=x.grupo or "",
        minimo=x.minimo or 0,
        maximo=x.maximo or 0, passo=x.passo or 1,
        jogos=jogos if x.tipo == "jogos" else (),
        nota=notas.get(x.id) or (nota if x.tipo == "css" else ""),
        formas=_formas_da_opcao(manifesto, x, valores),
        botoes=x.botoes_da_janela if x.tipo == "por_botao" else (),
        modo=_o_modo_de(manifesto, valores) if x.tipo == "livre" else "",
        dica=x.dica or "", unidade=x.unidade or "", zero=x.zero or "",
        degraus=x.degraus or 0,
        pede=_MEXIDA.aviso_da_memoria[2] if _MEXIDA.aviso_da_memoria[:2] == (mod_id, jogo)
        and x.tipo == "memoria" else "",
        cartao=x.cartao or "", canal=x.canal or "", marca=x.marca or "",
        desligada=x.desligada or "",
        do_jogo=_nome_do_jogo(para) if x.id in proprios else "",
        no_padrao=_dito_na_tela(x, guardados[x.id]) if x.id in proprios else "")
        for x in manifesto.opcoes
        if (x.id in aparecem or retrato is not None) and x.id != manifesto.chave
        and (x.tipo != "memoria" or jogo)]
    chave = bool(guardados[manifesto.chave]) if manifesto.chave else None
    _MEXIDA.desligada = chave is False
    _MEXIDA.mod = mod_id
    _VIVA.com_o_modo(mod_id, _o_modo_de(manifesto, valores) or None)
    _MEXIDA.ligas = _ligas_de(manifesto, mod_id, valores)
    if retrato is not None:
        _MEXIDA.html_mod = dtema.janela_do_tema_html(
            manifesto.nome, linhas, retrato, mod=mod_id, aba=_MEXIDA.aba, aparecem=aparecem,
            parar=exp.chave_da_extensao_html(mod_id, chave) if chave is not None else "")
        return
    _MEXIDA.html_mod = exp.modificacao_miolo_html(
        manifesto.nome, linhas, mod=mod_id, agora=_MEXIDA.agora, ligas=_MEXIDA.ligas,
        estado=estado, parar_tudo=manifesto.parar_tudo, chave=chave,
        aba=_MEXIDA.aba, processo=exp.processo_de(item.entrada.ligada, item.estado),
        porque=item.porque, em_abas=bool(manifesto.tema),
        pagina=_pagina_da_janela(manifesto, mod_id),
        vivo=_vivo_da_janela(manifesto, estado), abas=tuple(manifesto.abas),
        vereditos=_MEXIDA.vereditos, ultimas=_ultimas_da_janela(estado),
        espera_o_sim=_o_que_a_atualizacao_espera(item), para=para,
        **_pecas_da_janela(manifesto, mod_id))


def _o_jogo_em_cena() -> str:
    """O jogo em cena que o serviço disse à janela (``jogo`` do estado); vazio sem jogo."""
    jogo = (_AGORA.agora() or {}).get("jogo")
    return jogo if isinstance(jogo, str) else ""


def _o_para_da_janela(
        manifesto: Any, retrato: Any) -> tuple[exp.ParaDaJanela | None, dict[str, Any]]:
    """O «Para» da janela e os valores próprios do jogo escolhido. Sem opção que valha por jogo,
    ou na extensão de tema, a janela não tem «Para» e o jogo escolhido se esquece."""
    from hefesto_dualsense4unix.mods import opcoes

    if retrato is not None or not any(opcoes.vale_por_jogo(manifesto, x) for x in manifesto.opcoes):
        _MEXIDA.jogo = ""
        return None, {}
    em_cena = _o_jogo_em_cena()
    jogos = dict(_jogos_com_perfil())
    if em_cena and em_cena not in jogos:
        jogos[em_cena] = em_cena
    if _MEXIDA.jogo not in jogos:
        _MEXIDA.jogo = ""
    proprios = opcoes.do_jogo(manifesto, _MEXIDA.jogo, _lugares()) if _MEXIDA.jogo else {}
    return exp.ParaDaJanela(tuple(jogos.items()), _MEXIDA.jogo, em_cena), proprios


def _nome_do_jogo(para: exp.ParaDaJanela | None) -> str:
    if para is None:
        return ""
    return next((nome for chave, nome in para.jogos if chave == para.escolhido), "")


def _dito_na_tela(opcao: Any, valor: Any) -> str:
    """O valor como a linha o diz (o degrau do deslizante, Ligado, a escolha)."""
    if opcao.tipo == "ligado":
        return "Ligado" if valor else "Desligado"
    return str(exp.numero_do_deslizante(
        _valor_na_tela(valor), opcao.unidade or "", opcao.zero or "", opcao.degraus or 0,
        opcao.minimo or 0, opcao.maximo or 0))


def _o_jogo_da_janela(item: _Instalada) -> str:
    """O jogo que o «Para» da janela aberta escolheu para esta extensão; vazio é «Todo jogo»."""
    return _MEXIDA.jogo if _MEXIDA.mod == item.entrada.id else ""


@gesto("07-lancadores.html", exp.GESTO_DO_PARA)
def opcao_por_jogo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    """O «Para» do topo da janela: o jogo cujo valor a janela mostra e muda. Vazio é «Todo jogo»."""
    if str(o.get("evento") or "") == "click":
        return None
    _MEXIDA.armada = ()
    if not _MEXIDA.mod:
        raise RuntimeError("A janela da extensão não está aberta. Nada foi alterado.")
    jogo = str(o.get("valor") or "")
    if jogo and jogo not in {chave for chave, _nome in _jogos_com_perfil()} | {_o_jogo_em_cena()}:
        raise RuntimeError("Esse jogo não tem perfil. Nada foi alterado.")
    _MEXIDA.jogo = jogo
    _montar_a_janela_da_extensao(_MEXIDA.mod)
    return _a_pintura_agora(ctx)


@gesto("07-lancadores.html", exp.GESTO_AO_PADRAO, grava="_ao_padrao_da_opcao")
def opcao_ao_padrao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """O ↺ da opção com valor próprio: tira o valor do jogo escolhido, e o padrão vale no jogo."""
    _MEXIDA.armada = ()
    mod_id, opcao_id = _partes_do_clique(o, exp.GESTO_AO_PADRAO, 2)
    item = _a_instalada(mod_id)
    jogo = _o_jogo_da_janela(item)
    if item.manifesto is None or not jogo:
        raise RuntimeError("Escolha um jogo em «Para». Nada foi alterado.")
    _ao_padrao_da_opcao(item, opcao_id, jogo)
    _montar_a_janela_da_extensao(mod_id)
    return _a_pintura_agora(ctx)


def _ao_padrao_da_opcao(item: _Instalada, opcao_id: str, jogo: str) -> None:
    from hefesto_dualsense4unix.mods import opcoes
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError

    try:
        opcoes.ao_padrao(item.manifesto, opcao_id, jogo, _lugares())
    except InstalacaoRecusadaError as exc:
        raise RuntimeError(f"{exc.frase} Nada foi alterado.") from exc


def _pagina_da_janela(manifesto: Any, mod_id: str) -> exp.PaginaDaJanela | None:
    """A página própria da extensão, lida da pasta do código instalado e conferida de novo
    (dentro da pasta, HTML em UTF-8); ``None`` sem página no manifesto ou sem o arquivo."""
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
    """As linhas do mapa das conexões do manifesto, com o valor de agora: cada conexão declarada
    vira a chave da própria linha na coluna «Conexão»."""
    return {conexao: exp.Liga(mod_id, liga.liga, valores.get(liga.liga) is True,
                              liga.escolha or "", str(valores.get(liga.escolha) or "")
                              if liga.escolha else "")
            for conexao, liga in manifesto.conexoes.items()}


def _publicadas(manifesto: Any, opcao: Any, estado: dict[str, Any] | None) -> tuple[str, ...]:
    """Os nomes que a extensão publica na conexão cuja ``escolha`` é a opção (os adaptadores
    do computador), para a lista da opção oferecer os mesmos nomes da coluna."""
    ids = {c for c, liga in manifesto.conexoes.items()
           if liga.escolha == opcao.id}
    return tuple(n for c in exp.itens_do_estado(estado, "conexoes")  # (noqa-acento)
                 if c.get("id") in ids and isinstance(c.get("escolhas"), list)
                 for n in c["escolhas"] if isinstance(n, str)) if ids else ()


def _a_pintura_agora(ctx: Contexto) -> dict[str, Any]:
    return _resposta(VIGIA.agora(), ctx.state)


@gesto("07-lancadores.html", exp.GESTO_DO_SIM, grava="_ligar_ou_desligar_a_modificacao")
def ver_o_sim_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """A chave da extensão que pede o «sim»: abre a folha com o aviso e cada permissão.

    A folha se lê inteira e o «Aceitar e ligar» da folha é o gesto ``ligar-modificacao``, que liga
    porque a folha já foi vista. A extensão que não pede nada (ou já está ligada) segue o
    caminho da chave de sempre.
    """
    mod_id = _id_do_clique(o, exp.GESTO_DO_SIM)
    miolo = _armar_o_sim(mod_id)
    if miolo is None:
        return _ligar_pela_chave(ctx, mod_id)
    _MEXIDA.html_sim = miolo
    return {**_a_pintura_agora(ctx), "armou": True}


def _armar_o_sim(mod_id: str) -> str | None:
    """Marca o «sim» como visto e devolve o miolo da folha; ``None`` quando não há o que ler."""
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
    """A chave da extensão. Permissão nova pede um segundo clique, depois de mostrada."""
    return _ligar_pela_chave(ctx, _id_do_clique(o, "ligar-modificacao"))


def _ligar_pela_chave(ctx: Contexto, mod_id: str) -> dict[str, Any]:
    recado = _ligar_ou_desligar_a_modificacao(mod_id)
    if recado is None:
        return {**_a_pintura_agora(ctx), "armou": True}
    return {**_a_pintura_agora(ctx), "recado": recado}


def _fixar_o_proton_da_extensao(mod_id: str, manifesto: Any, lugares: Any) -> None:
    """Depois do «ligar», a extensão de lançador com ``fixador`` já fica no Proton que vale.

    O mesmo ponto da linha de comando (:func:`proton_pin.fixar_a_extensao_que_ligou`); a falha do
    fixador não desfaz o «ligar», o cartão da aba diz o porquê.
    """
    lancador = getattr(manifesto, "lancador", None)
    if isinstance(lancador, dict) and lancador.get("fixador"):
        from hefesto_dualsense4unix.integrations import proton_pin

        proton_pin.fixar_a_extensao_que_ligou(mod_id, lugares=lugares)


def _ligar_ou_desligar_a_modificacao(mod_id: str) -> str | None:
    """Liga ou desliga pela infra. Permissão nova pede o «sim»: o primeiro clique só arma.

    A chave armada diz «Aceitar e ligar», com o aviso e as permissões na dica (``_o_que_pede``;
    o recado não chega à tela), e o ``None`` é o clique que só armou.
    """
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
    """A engrenagem da extensão: a janela com as opções que o manifesto declara.

    A coluna «Agora» nasce com o estado lido aqui (o gesto roda em thread) e segue pela ponte.
    """
    _MEXIDA.armada = ()
    _MEXIDA.menu = _MEXIDA.permissoes = ""
    _MEXIDA.recusa_do_importar = {}
    mod_id = _id_do_clique(o, "configurar-modificacao")
    anterior = _VIVA.mod
    recusa = _desfazer_o_modo(anterior, p) if anterior else None
    _MEXIDA.mod, _MEXIDA.aba, _MEXIDA.jogo = mod_id, "", ""
    _MEXIDA.pintura.esquecer()
    _AGORA.abrir(mod_id, p)
    _AGORA.ler(mod_id, p)
    _montar_a_janela_da_extensao(mod_id)
    carga = _a_pintura_agora(ctx)
    return {**carga, "recado": recusa} if recusa else carga


@gesto("07-lancadores.html", exp.GESTO_DA_CONFIGURACAO_DO_LANCADOR,
       grava="roda fora da caixa o comando de configuração que a extensão declara")
def abrir_a_configuracao_do_lancador(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """A engrenagem da extensão de lançador que não tem opções: abre a configuração do programa.

    O comando é o ``lancador.configuracao`` do manifesto, coberto pelo «sim» como «Abrir fora da
    caixa»; a extensão sem ele não tem engrenagem, e o gesto recusa.
    """
    mod_id = _id_do_clique(o, exp.GESTO_DA_CONFIGURACAO_DO_LANCADOR)
    recado = _abrir_a_configuracao_do_lancador(mod_id)
    return {**_a_pintura_agora(ctx), "recado": recado}


def _abrir_a_configuracao_do_lancador(mod_id: str) -> str:
    """Roda o comando de configuração da extensão, solto da interface, e diz o que abriu.

    Confere tudo na hora do clique (:func:`_o_que_impede_a_configuracao`) e roda sem shell, com o
    ambiente mínimo da sessão gráfica (:func:`_ambiente_da_configuracao`).
    """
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
    """Por que a engrenagem do lançador não abre agora (vazio: abre); o desenho e o gesto perguntam
    aqui. Pede o «sim» em dia (o comando é um pedido dele), a extensão ligada e o censo."""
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
    """A sessão gráfica e as pastas da pessoa, com o ``PATH`` absoluto; nada a mais da interface."""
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
    """O «Parar tudo» da janela: o serviço publica o gesto ``para`` só para esta extensão."""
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
    """A opção da chave gravada na hora."""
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
    """A chave Ligado/Desligado do topo da janela: grava na hora o contrário do guardado.

    Desligar pede ao serviço o gesto ``para`` (``mods.parar_tudo``), que grava a chave de novo e
    põe os aparelhos a zero; com a extensão fora da porta, a chave fica desligada assim mesmo.
    Ligar só grava: a extensão relê as opções a cada volta.
    """
    _MEXIDA.armada = ()
    from hefesto_dualsense4unix.mods import opcoes

    mod_id = _id_do_clique(o, exp.GESTO_DA_CHAVE_DA_EXTENSAO)
    item = _a_instalada(mod_id)
    manifesto = item.manifesto
    if manifesto is None or not manifesto.chave:
        raise RuntimeError("Esta extensão não tem a chave Ligado/Desligado. Nada foi guardado.")
    ligada = not bool(opcoes.ler(manifesto, _lugares())[manifesto.chave])
    _guardar_a_chave_da_modificacao(mod_id, ligada)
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
    """Uma opção da janela, validada, grava na hora no ``opcoes.json``: a janela nunca mostra uma
    escolha que não vale (medido em 28/10/2026: o rascunho esperava um Guardar que não se via, e o
    Sacudir e o Inclinar em «Direto» na janela seguiam «Nenhum» no disco).

    A caixa e o número agem no ``change``; a chave de ligado, no clique.
    """
    _MEXIDA.armada = ()
    _MEXIDA.recusa_do_importar = {}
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
        valor = _jogos_com_a_caixa(_valor_na_janela(item, opcao), jogo)
    elif opcao.tipo == "por_botao":
        if evento == "click":
            return None
        if jogo not in opcao.botoes_da_janela:
            raise RuntimeError("Qual botão? O clique não disse. Nada foi guardado.")
        valor = {**_valor_na_janela(item, opcao), jogo: o.get("valor")}
    elif opcao.tipo == "escolha" and evento == "click":
        if o.get("tipo") != "button":
            return None
        valor = o.get("valor")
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


def _o_pedido_da_chave(o: dict[str, Any], item: _Instalada, opcao: Any) -> bool:
    """O valor que o clique na chave pede: o que a chave trazia escrito (``data-ligado``, o
    contrário do que a tela mostrava); sem ele, o contrário do guardado."""
    pedido = str(o.get("ligado") or "")
    if pedido in ("0", "1"):
        return pedido == "1"
    return not bool(_valor_na_janela(item, opcao))


def _as_opcoes_no_disco(mod_id: str) -> tuple[int, int] | None:
    """A marca do ``opcoes.json`` da extensão (hora e tamanho), ``None`` sem arquivo: o que diz
    se alguém gravou por fora desde a última pintura da janela."""
    from hefesto_dualsense4unix.mods import opcoes

    alvo = opcoes.caminho(mod_id, _lugares())
    if not alvo.is_file():
        return None
    visto = alvo.stat()
    return visto.st_mtime_ns, visto.st_size


def _a_extensao_volta_ao_guardado(item: _Instalada, opcao_id: str, p: Any) -> None:
    """O soltar não gravou: a extensão recebe o valor guardado, o que a barra voltou a mostrar,
    no lugar do último arrastar, aplicado sem gravar."""
    from hefesto_dualsense4unix.mods import opcoes

    if not _vale_agora(item, opcao_id):
        return
    jogo = _o_jogo_da_janela(item)
    guardado = opcoes.ler(item.manifesto, _lugares(), jogo or None)[opcao_id]
    p.chamar_com_o_corpo(METODO_DA_OPCAO, mod=item.entrada.id, id=opcao_id, valor=guardado)


def _o_destaque_que_liga(item: _Instalada, opcao_id: str) -> dict[str, bool]:
    """Escolher a cor do destaque é querer vê-lo: a chave dele liga junto, se estava desligada."""
    from hefesto_dualsense4unix.mods import opcoes, retrato_do_tema

    chave = retrato_do_tema.ligar_o_destaque(item.manifesto, opcao_id)
    if chave is None or opcoes.ler(item.manifesto, _lugares()).get(chave) is True:
        return {}
    return {chave: True}


def _abrir_no_editor(alvo: pathlib.Path) -> None:
    """Pede o arquivo ao editor padrão do sistema (``xdg-open``), sem esperar por ele."""
    import subprocess

    try:
        subprocess.Popen(["xdg-open", str(alvo)], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except OSError as erro:
        raise RuntimeError(f"Não consegui abrir o editor. O arquivo está em {alvo}.") from erro


def _criar_o_css_da_modificacao(mod_id: str) -> pathlib.Path:
    """O ``meu.css`` da extensão, criado com o exemplo comentado se ainda não existe."""
    from hefesto_dualsense4unix.mods import meu_css

    return meu_css.garantir(mod_id, _lugares())


@gesto("07-lancadores.html", exp.GESTO_DO_CSS, grava="_criar_o_css_da_modificacao")
def editar_o_css_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """«Editar»: o ``meu.css`` da extensão nasce com o exemplo, se ainda não existe, e
    abre no editor do sistema. Salvar o aplica na janela, sem reabrir (o vigia é o do tema). A
    recusa aparece na linha da opção."""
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
                      "json": "Escolha o arquivo JSON para importar"}
FILTRO_DO_IMPORTAR = {"css": "*.css", "tema": "*.css", "logo": "*", "json": "*.json"}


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
    """«Importar»: o arquivo escolhido passa pela régua do formato da opção e a cópia fica nos
    dados da extensão. Cancelar não é erro: o seletor devolve vazio e a tela não fala."""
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
    """A opção em cuja linha a recusa do importar aparece: a do tema, quando o arquivo é o tema
    importado de uma das escolhas da cor; senão, a própria opção."""
    from hefesto_dualsense4unix.mods import retrato_do_tema

    if not (item.manifesto and item.manifesto.tema):
        return opcao_id
    p = retrato_do_tema.papeis(item.manifesto)
    return p.cor if p.cor and opcao_id in p.importados.values() else opcao_id


def _escolher_o_importado(item: _Instalada, opcao_id: str) -> None:
    """O tema importado passa a valer: importar é escolhê-lo."""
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
    """«Exportar»: o tema que a extensão pinta agora vira um ``.css`` que o «Importar» aceita
    de volta. Cancelar não é erro: o seletor devolve vazio e a tela não fala."""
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
    """«Tirar»: apaga a cópia importada, e a opção volta a vazia."""
    _MEXIDA.armada = ()
    _MEXIDA.recusa_do_importar = {}
    item, opcao = _opcao_de_importar(o, exp.GESTO_DE_TIRAR, "importar")
    _tirar_da_modificacao(item, opcao.id)
    _MEXIDA.aba = opcao.grupo or ""
    _montar_a_janela_da_extensao(item.entrada.id)
    return _a_pintura_agora(ctx)


def _guardar_a_opcao_da_modificacao(item: _Instalada, valores: dict[str, Any]) -> None:
    """Grava cada opção validada no ``opcoes.json``, o ``livre`` primeiro. A recusa velha sai: a
    nota da linha diz a última gravação, não a de antes."""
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


def _jogos_com_a_caixa(marcados: list[str], jogo: str) -> list[str]:
    """A lista com a caixa virada: o jogo sai se estava ali, entra no fim se não estava."""
    if not jogo:
        raise RuntimeError("Qual jogo? O clique não disse. Nada foi guardado.")
    if jogo in marcados:
        return [x for x in marcados if x != jogo]
    if jogo not in {chave for chave, _nome in _jogos_com_perfil()}:
        raise RuntimeError("Esse jogo não tem perfil. Nada foi guardado.")
    return [*marcados, jogo]


def _valor_na_janela(item: _Instalada, opcao: Any) -> Any:
    """O que a janela mostra agora: o guardado, com o valor do jogo escolhido por cima."""
    from hefesto_dualsense4unix.mods import opcoes

    jogo = _o_jogo_da_janela(item) if opcoes.vale_por_jogo(item.manifesto, opcao) else ""
    return opcoes.ler(item.manifesto, _lugares(), jogo or None)[opcao.id]


@gesto("07-lancadores.html", "mais-da-modificacao", grava="_mexer_na_modificacao")
def mais_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """O ⋮ da extensão: abre o menu; o ``data-v`` é ``id:<ação>``, um dos três botões dele."""
    mod_id, _, acao = _id_do_clique(o, "mais-da-modificacao").partition(":")
    na_conf = o.get("onde") == exp.ONDE_DA_CONF
    if not acao:
        mesmo = _MEXIDA.menu == mod_id and _MEXIDA.menu_na_conf == na_conf
        _MEXIDA.menu = "" if mesmo else mod_id
        _MEXIDA.menu_na_conf = na_conf
        _MEXIDA.permissoes = _MEXIDA.remover = ""
        if not mesmo:
            _MEXIDA.movimento[mod_id] = _o_item_do_movimento(mod_id)
        _repintar_a_conf_da(mod_id)
        return _a_pintura_agora(ctx)
    _MEXIDA.menu, _MEXIDA.menu_na_conf = mod_id, na_conf
    if acao == "permissoes":  # (noqa-acento)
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
    """A folha do diário de ``mod_id``, lida agora e na máscara da casa, pedida ao dono que a aba
    Sistema usa (``a09_sistema.mascarar_com_o_que_a_tela_sabe``)."""
    from hefesto_dualsense4unix.mods.instalador import ler_o_diario_da_extensao

    from . import a09_sistema

    item = _a_instalada(mod_id)
    linhas = [(hora, a09_sistema.mascarar_com_o_que_a_tela_sabe(texto, ctx))
              for hora, texto in ler_o_diario_da_extensao(mod_id, lugares=_lugares())]
    return exp.diario_miolo_html(item.entrada.nome, linhas)


def _repintar_a_conf_da(mod_id: str) -> None:
    """A janela «Configurar» aberta acompanha o ⋮: o da extensão, ou o do próprio lançador.

    O lançador que vem com o Hefesto manda a chave dele no ⋮ (o menu é o apagado). Removida a
    extensão, o lançador sai junto: a confirmação da janela já a fechou (``href="#"``).
    """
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
    """Atualiza ou remove. Remover apaga o código e os dados da extensão: pede o segundo clique.

    O primeiro clique em Remover troca o botão por «Confirmar remoção» e devolve ``None``.
    """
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
        if acao != "remover":
            raise RuntimeError("Essa ação do menu não existe. Nada foi alterado.")
        if _MEXIDA.remover != mod_id:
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
    """O bloco ``lancador`` da extensão ligada que declara o ``configurador``, ou ``None``."""
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import lancadores_das_extensoes

    return next((e.bloco for e in lancadores_das_extensoes(_lugares())
                 if e.bloco.chave == mod_id and e.bloco.configurador is not None), None)


def _o_movimento_ligado(bloco: Any, acao: str = "estado") -> bool | None:
    """Roda o configurador do emulador com a ação pedida e diz se o movimento e o toque ficaram."""
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import configurar_por_processo
    from hefesto_dualsense4unix.utils.maquina import servidor_dsu_declarado

    return configurar_por_processo(bloco.configurador, acao, lar=pathlib.Path.home(),
                                   porta_dsu=servidor_dsu_declarado().porta)


def _o_item_do_movimento(mod_id: str) -> tuple[str, str]:
    """``(rótulo, dica)`` do item do ⋮ que liga o movimento e o toque no emulador: «Desfazer»
    depois de ligado e apagado com o emulador aberto; sem configurador que responda, não nasce."""
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import programa_aberto

    bloco = _o_configurador(mod_id)
    ligado = _o_movimento_ligado(bloco) if bloco is not None else None
    if ligado is None:
        return "", ""
    rotulo = exp.ROTULO_DO_DESFAZER_MOVIMENTO if ligado else exp.ROTULO_DO_MOVIMENTO
    aberto = programa_aberto(bloco.comandos)
    return rotulo, exp.DICA_DO_EMULADOR_ABERTO.format(bloco.rotulo) if aberto else ""


def _ligar_ou_desfazer_o_movimento(mod_id: str) -> str:
    """O clique no item: liga o movimento e o toque no emulador fechado, ou devolve a cópia."""
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import programa_aberto

    bloco = _o_configurador(mod_id)
    if bloco is None:
        raise RuntimeError("Esta extensão não configura o emulador. Nada foi alterado.")
    if programa_aberto(bloco.comandos):
        _MEXIDA.movimento[mod_id] = _o_item_do_movimento(mod_id)
        raise RuntimeError(
            f"{exp.DICA_DO_EMULADOR_ABERTO.format(bloco.rotulo)}. Nada foi alterado.")
    antes = _o_movimento_ligado(bloco)
    depois = _o_movimento_ligado(bloco, "desfazer" if antes else "ligar")
    _MEXIDA.movimento[mod_id] = _o_item_do_movimento(mod_id)
    if depois is None or depois == antes:
        raise RuntimeError(
            f"O {bloco.rotulo} não mudou. Abra o {bloco.rotulo} uma vez e tente de novo.")
    return f"Movimento e toque {'ligados' if depois else 'desfeitos'} no {bloco.rotulo}."


def _instalar_a_modificacao(origem: str) -> str:
    """Instala de um endereço git ou de uma pasta local. Não liga: ligar é a chave.

    O ``aviso`` do manifesto fica por ver: o recado do gesto não chega à tela, e o ⋮ do
    primeiro «sim» da chave o mostra antes de a extensão fazer qualquer coisa. A recusa fica
    na linha de instalar até o próximo instalar.
    """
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
    """O nome de cada extensão instalada, lido ANTES de instalar: a que o ``substitui`` manda
    embora sai do registro, e o recado a conhece pelo nome (sem ele, pelo id). Nunca levanta."""
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, ler_registro

    try:
        return {mod_id: e.nome for mod_id, e in ler_registro(lg.registro).items()}
    except (InstalacaoRecusadaError, OSError):
        return {}


def _saiu(ids: Sequence[str], nomes: dict[str, str], entrou: str = "") -> str:
    """« Saiu a X.» (ou « Saíram a X e a Y.»), com o espaço da frase de antes; vazio sem nenhuma."""
    from hefesto_dualsense4unix.mods.instalador import nome_na_frase

    if not ids:
        return ""
    citadas = [f"a {nome_na_frase(mod_id, nomes.get(mod_id, ''), entrou)}" for mod_id in ids]
    lista = citadas[0] if len(citadas) == 1 else f"{', '.join(citadas[:-1])} e {citadas[-1]}"
    return f" {'Saiu' if len(ids) == 1 else 'Saíram'} {lista}."


@gesto("07-lancadores.html", "instalar-modificacao", grava="_instalar_a_modificacao")
def instalar_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """«Instalar»: o endereço digitado na linha do rodapé do quadro."""
    forma = o.get("forma") or {}
    origem = str(forma.get("mod-endereco") or "").strip()
    if not origem:
        raise RuntimeError("Digite o endereço da extensão, ou escolha a pasta.")
    recado = _instalar_a_modificacao(origem)
    return {**_a_pintura_agora(ctx), "recado": recado}


@gesto("07-lancadores.html", exp.GESTO_DA_VITRINE, grava="_instalar_a_modificacao")
def instalar_da_vitrine(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """«Instalar» de um cartão da vitrine: o instalador de sempre, do endereço da entrada.

    Só entra o que o catálogo conferido lista; a entrada que sumiu entre o desenho e o clique
    recusa sem mexer em nada. Não liga: ligar é a chave.
    """
    entrada = _a_vitrine().entrada(_id_do_clique(o, exp.GESTO_DA_VITRINE))
    if entrada is None:
        raise RuntimeError("Essa extensão não está mais na vitrine. Nada foi alterado.")
    recado = _instalar_a_modificacao(entrada.endereco)
    return {**_a_pintura_agora(ctx), "recado": recado}


@gesto("07-lancadores.html", "escolher-arquivo-da-modificacao", grava="_instalar_a_modificacao")
def escolher_arquivo_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any
                                    ) -> dict[str, Any] | None:
    """«Escolher a pasta…»: o usuário aponta o ``hefesto-mod.json`` e a pasta dele é instalada.

    Cancelar não é erro: o seletor devolve vazio e a tela não fala.
    """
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
    """«Ver e resolver»: sonda a Steam de novo e abre a lista, uma linha por jogo."""
    chave = _id_do_clique(o, "ver-impedimentos")
    if chave != desenho.STEAM:
        raise RuntimeError("Só a Steam tem esta leitura. Nada foi alterado.")
    _MEXIDA.impedimentos = _sondar_a_steam()
    _montar_os_impedimentos(chave)
    _montar_a_conf(chave, ctx.state)
    return _a_pintura_agora(ctx)


def _curar_o_impedimento(chaves: tuple[str, ...] | None) -> str:
    """Cura os impedimentos nomeados (todos, se ``None``) pelas primitivas da Steam."""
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
    """O layout que a Steam guarda de cada jogo que vai sair do Steam Input, lido ANTES da cura.

    Só entra o jogo cujo layout traz troca de botões ou mira que o perfil entende. A leitura que
    falha deixa o jogo sem linha de layout e nunca atrapalha a cura.
    """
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
    """Leva o layout guardado ao perfil do jogo (o eleito com o ``incumbente``) e devolve o nome."""
    from hefesto_dualsense4unix.integrations import layout_de_outro_programa as lop

    jogo, layout = _MEXIDA.layouts[appid]
    nome = lop.levar_ao_perfil_do_jogo(appid, layout, jogo, incumbente)
    del _MEXIDA.layouts[appid]
    return nome


@gesto("07-lancadores.html", exp.GESTO_DO_LAYOUT, grava="_levar_o_layout")
def layout_da_steam_no_perfil(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """«Levar ao perfil»: a troca de botões e a mira da Steam vão ao perfil do jogo, sem recado."""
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
    """O botão de UM jogo: ``tipo:appid``. Com a Steam aberta a cura recusa dizendo."""
    chave = _id_do_clique(o, "resolver-impedimento")
    frase = _curar_o_impedimento((chave,))
    _montar_os_impedimentos(desenho.STEAM)
    _montar_a_conf(desenho.STEAM, ctx.state)
    return {**_a_pintura_agora(ctx), "recado": frase}


@gesto("07-lancadores.html", "resolver-todos-os-impedimentos", grava="_curar_o_impedimento")
def resolver_todos_os_impedimentos(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """O botão do rodapé: cura todos os jogos da lista de uma vez."""
    frase = _curar_o_impedimento(None)
    _montar_os_impedimentos(desenho.STEAM)
    _montar_a_conf(desenho.STEAM, ctx.state)
    return {**_a_pintura_agora(ctx), "recado": frase}


def _montar_a_conf(chave: str, state: dict[str, Any] | None = None) -> None:
    """O miolo da janela «Configurar», com o que o produto sabe do lançador e o rascunho."""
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
    """O caminho com a pasta da casa trocada por ``~``, como o desenho mostra."""
    casa = str(pathlib.Path.home())
    if caminho == casa or caminho.startswith(casa + "/"):
        return "~" + caminho[len(casa):]
    return caminho


def _pastas_dos_jogos(chave: str) -> tuple[str, ...]:
    """As bibliotecas da Steam (a raiz e as do ``libraryfolders.vdf``); os outros não têm."""
    if chave != desenho.STEAM:
        return ()
    from hefesto_dualsense4unix.integrations.steam_launch_options import pastas_steamapps

    try:
        return tuple(dict.fromkeys(_abreviado(str(x.parent)) for x in pastas_steamapps()))
    except Exception:  # pragma: no cover
        return ()


def _perfil_por_jogo(chave: str) -> bool:
    """A chave «Cada jogo ganha o seu perfil» deste lançador, no ``maquina.json``; nasce ligada."""
    from hefesto_dualsense4unix.utils.maquina import carregar_maquina

    try:
        return carregar_maquina().perfil_por_jogo.get(chave, True)
    except Exception:  # pragma: no cover
        return True


@gesto("07-lancadores.html", "configurar-lancador")
def configurar_lancador(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """«Configurar»: a janela igual para todos. A Steam sonda os impedimentos ao abrir."""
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
    """«Escolher o arquivo…» da janela «Configurar»: o atalho apontado vai ao rascunho.

    A busca é a mesma do «Adicionar um lançador» (um atalho fora das pastas de aplicativos
    recusa); quem grava é o Guardar. Cancelar o seletor não é erro: a tela não fala.
    """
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
    """O Guardar da janela «Configurar»: o atalho escolhido e a chave do perfil por jogo.

    As duas escritas vão pelo ``machine.declare``; o atalho, pelo mesmo dono do «Adicionar».
    """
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
    """«Identificar»: procura de novo no disco e diz o que achou, ou como ensinar onde ele está.

    Achou: a fila repintada mostra a linha achada, e a frase vai ao diário. Não achou: sobe como
    recusa e o botão pisca a recusa; pelo recado, ele piscaria «deu certo» sem ter achado nada.
    """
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
    """As classes de janela e os títulos que algum perfil já casa."""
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
        if isinstance(regra, MatchCriteria):
            classes.update(c.casefold() for c in regra.window_class)
            if regra.window_title_regex:
                titulos.add(regra.window_title_regex)
    return classes, titulos


def _montar_a_escolha_nova(nome: str) -> None:
    """A lista da janela «Criar perfis»: cada jogo, com «Criar» ou «Tem perfil»."""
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
    """O «Criar» de um jogo da lista: o perfil nasce na aba Perfis e a janela continua aberta."""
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
    """O que as peças que agem seguram entre um gesto e outro, de UMA extensão: as ações à espera
    do estado novo e o controle livre (o valor, o rastro, a gravação e, com ``modos``, o modo e o
    trecho que o «Repetir» toca em laço).

    O arrastar chega por gestos vivos, cada um na sua thread: a série do vivo e o carimbo do
    evento descartam o que chega fora de ordem, e a chamada ao serviço sai dentro da trava do
    envio, na ordem em que foi aceita. A trava do estado nunca segura a chamada: o tique que lê
    o que espera e o que se arrastou não espera o serviço.
    """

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
        """O modo que a janela de ``mod`` mostra, a cada vez que se monta."""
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
        """O laço do «Repetir» entra no rastro (e na gravação) até ``agora``: cada volta toca o
        trecho do último soltar com os tempos dele."""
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
        """O que a barra faz ao soltar: «Soltar» volta a 0, «Segurar» fica e «Repetir» toca o
        trecho em laço (o curto demais fica)."""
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
        """As ações à espera: saem quando a extensão devolve um estado novo, ou no teto."""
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
        """O arrastar (ou o soltar) do livre ao serviço; ``None`` quando chegou fora de ordem.

        A ordem é a do carimbo do evento, e a série do vivo só desempata: a série recomeça em cada
        página que a janela carrega (medido em 28/10/2026: depois de trocar de aba, a faixa «Ao
        vivo» caía inteira como fora de ordem, até a série nova passar a antiga)."""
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
        """O modo novo vale na hora, como um soltar nele: a barra faz o que ele faz e, depois de um
        arrastar, a extensão recebe o soltar com o valor de agora e o modo novo. ``None`` quando
        o modo não mudou ou nada foi arrastado nesta janela. O soltar que não chega à extensão
        (recusado, ou a extensão fora da porta) devolve a barra e o modo ao que eram."""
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
        """A extensão fora da porta não segura modo nenhum (ao voltar, lê o guardado): a barra
        faz o ``modo`` sem mandar nada."""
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
        """O modo que vale agora na barra (e na extensão) de ``mod``, ou ``None``."""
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
        """Começa a gravar (devolve ``None``) ou para, e devolve o que se arrastou."""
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
    """O arrastar gravado como forma: ``[[força, segundos], ...]``, no máximo 16 passos de 10 s.

    ``amostras`` é ``(instante, valor)``, a última o instante do «Parar»: cada valor vale até o
    seguinte. O tempo se divide em 16 fatias iguais (até 160 s), cada fatia leva a média da força
    pesada pelo tempo, e as vizinhas iguais se juntam enquanto cabem em 10 s. Sem arrastar
    nenhum (um valor só), a lista é vazia.
    """
    from hefesto_dualsense4unix.mods.manifesto import PASSOS_DA_FORMA, SEGUNDOS_DO_PASSO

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
    """As formas gravadas que a janela mostra agora."""
    from hefesto_dualsense4unix.mods import opcoes

    livre = item.manifesto.opcao_livre if item.manifesto else None
    if livre is None:
        return {}
    return dict(opcoes.formas_do_livre(item.manifesto, {livre.id: _valor_na_janela(item, livre)}))


def _formas_da_janela(item: _Instalada) -> tuple[str, ...]:
    """Os nomes das formas gravadas no livre: os botões as aceitam."""
    return tuple(_formas_do_livre_na_janela(item))


def _formas_da_opcao(manifesto: Any, opcao: Any, valores: dict[str, Any]) -> tuple[Any, ...]:
    """As formas que a linha da opção desenha (``opcoes.formas_da_opcao``), como tuplas."""
    from hefesto_dualsense4unix.mods import opcoes

    formas = opcoes.formas_da_opcao(manifesto, opcao, valores)
    return tuple((f, tuple((a, b) for a, b in passos)) for f, passos in formas.items())


def _livre_primeiro(manifesto: Any, valores: dict[str, Any]) -> list[tuple[str, Any]]:
    """Os valores com o ``livre`` na frente: o ``por_botao`` que usa uma forma gravada agora só
    passa depois que o modo está no disco."""
    livre = manifesto.opcao_livre if manifesto else None
    return sorted(valores.items(), key=lambda par: livre is None or par[0] != livre.id)


def _o_modo_de(manifesto: Any, valores: dict[str, Any]) -> str:
    """O modo do ``livre`` com ``modos`` que a janela mostra, ou vazio sem ``modos``."""
    from hefesto_dualsense4unix.mods import opcoes

    chave = opcoes.chave_do_modo(manifesto)
    return str(valores.get(chave) or "") if chave else ""


def _estado_da_janela(manifesto: Any) -> dict[str, Any] | None:
    """O ``acessorios.estado`` que a janela desenha: com a coluna «Agora», com aparelhos ou com
    os controles deles, com a chave «Memória», com uma opção que aparece com ``@presente`` ou com
    uma ação ``pedida``."""
    precisa = (_MEXIDA.agora or manifesto.aparelhos_acoes or manifesto.aparelhos_controles
               or _muda_com_o_estado(manifesto) or any(a.pedida for a in manifesto.acoes))
    return _BARRAS.no_estado(_MEXIDA.mod, _AGORA.agora()) if precisa else None


def _muda_com_o_estado(manifesto: Any) -> bool:
    from hefesto_dualsense4unix.mods.manifesto import PRESENTE_NO_ESTADO

    return any(x.tipo == "memoria" or PRESENTE_NO_ESTADO in (x.aparece_com or {})
               for x in manifesto.opcoes)


def _o_que_muda_a_janela(manifesto: Any, estado: dict[str, Any] | None
                         ) -> tuple[tuple[str, ...] | None, str, bool, tuple[str, ...]]:
    """O que redesenha as opções sem gesto: os ``presentes`` que a extensão publica, o jogo em
    cena, a chave «Memória» dele e as opções que têm leitura (com o lugar do medidor).
    Sem estado publicado, os ``presentes`` são ``None``: a extensão desligada mostra todas as
    opções; quando nenhuma opção depende deles, nem do jogo, são vazios."""
    lidos = tuple(sorted(exp.leituras_do_estado(estado)))
    if not _muda_com_o_estado(manifesto):
        return (), "", False, lidos
    from hefesto_dualsense4unix.integrations.leitor_do_estado import (
        ChavesDaMemoria,
        arquivo_das_chaves,
    )

    bruto = (estado or {}).get("presentes")
    presentes = tuple(n for n in bruto if isinstance(n, str)) if isinstance(bruto, list) else None
    jogo = (estado or {}).get("jogo")
    jogo = jogo if isinstance(jogo, str) else ""
    return (presentes, jogo, bool(jogo) and ChavesDaMemoria(arquivo_das_chaves()).ligada(jogo),
            lidos)


def _redesenhar_se_mudou(instaladas: Sequence[_Instalada]) -> None:
    """A cada tique, a janela aberta cuja opção depende do estado se redesenha quando ele muda:
    a linha do ``@presente`` some e volta, e a «Memória» segue o jogo em cena. Lê a lista que o
    tique já leu, sem esvaziar a memória do registro."""
    if _MEXIDA.vivas is None or not (_MEXIDA.html_mod and _MEXIDA.mod):
        return
    item = next((i for i in instaladas if i.entrada.id == _MEXIDA.mod), None)
    if item is None or item.manifesto is None:
        return
    if (_o_que_muda_a_janela(item.manifesto, _AGORA.agora()) != _MEXIDA.vivas
            or _as_opcoes_no_disco(_MEXIDA.mod) != _MEXIDA.opcoes_vistas):
        with contextlib.suppress(RuntimeError):
            _montar_a_janela_da_extensao(_MEXIDA.mod, item)


@gesto("07-lancadores.html", exp.GESTO_DA_MEMORIA, grava="_gravar_a_memoria_do_jogo")
def memoria_do_jogo_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """A chave «Memória» do jogo em cena, que só o Hefesto grava (D-IMERSAO-MEMORIA-CHAVE): o
    clique liga ou desliga. Num jogo com anticheat, o primeiro clique mostra o aviso («Aceitar e
    ligar») e só o segundo liga; o aviso não impede."""
    _MEXIDA.armada = ()
    mod_id = _id_do_clique(o, exp.GESTO_DA_MEMORIA)
    item = _a_instalada(mod_id)
    vivas = _o_que_muda_a_janela(item.manifesto, _AGORA.ler(mod_id, p)) if item.manifesto else None
    jogo = vivas[1] if vivas else ""
    if not jogo:
        raise RuntimeError("Nenhum jogo aberto agora. Nada foi gravado.")
    ligar = not vivas[2]  # type: ignore[index]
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


def _gravar_a_memoria_do_jogo(jogo: str, ligada: bool, anticheat: str, *,
                              aviso_visto: bool, carregador: str = "") -> None:
    """Só o Hefesto grava a chave, e junto o carregador que a extensão declara."""
    from hefesto_dualsense4unix.integrations.leitor_do_estado import (
        ChavesDaMemoria,
        arquivo_das_chaves,
    )

    ChavesDaMemoria(arquivo_das_chaves()).gravar(jogo, ligada, anticheat=anticheat,
                                                 aviso_visto=aviso_visto, carregador=carregador)


def _anticheat_de(jogo: str) -> str:
    """O anticheat do jogo, pela pasta dele, como o leitor o lê ao abrir o jogo."""
    from hefesto_dualsense4unix.integrations.leitor_do_estado import anticheat_do_jogo
    from hefesto_dualsense4unix.integrations.prontuario_dos_jogos import jogos_instalados

    appid = jogo.removeprefix("steam_app_")
    raiz = next((r for a, _nome, r in jogos_instalados() if a == appid), None)
    return anticheat_do_jogo(raiz, appid)


def _aba_dos_controles(manifesto: Any) -> str:
    """A aba dos controles dos aparelhos (``aparelhos_controles.grupo``), ou vazio sem a aba."""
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
    """O que a janela desenha das peças que agem: as ações, os aparelhos, o «Em curso» e o livre."""
    return {"acoes": tuple(_acao_da_janela(a) for a in manifesto.acoes),  # (noqa-acento)
            "aparelhos": _aparelhos_da_janela(manifesto),
            "em_curso": _VIVA.esperando(mod_id, _AGORA.agora()),
            "livre": _VIVA.ao_vivo(mod_id), "controles": _aba_dos_controles(manifesto),
            "armada": _armada_de(mod_id)}


def _armada_de(mod_id: str) -> tuple[str, ...]:
    """A ação desta extensão que espera o segundo clique, como (ação, alvo), ou vazio."""
    return _MEXIDA.armada[1:] if _MEXIDA.armada[:1] == (mod_id,) else ()


def _pede_o_segundo_clique(mod_id: str, acao: str, alvo: str) -> bool:
    """A ação com o glifo que desfaz (``exp.ICONE_QUE_CONFIRMA``): a do aparelho, com ``alvo``, ou
    a da janela, sem ele."""
    item = _a_instalada_ou_nada(mod_id)
    manifesto = item.manifesto if item else None
    if manifesto is None:
        return False
    geridos = manifesto.aparelhos_acoes
    lista = (geridos.acoes if geridos else ()) if alvo else manifesto.acoes
    return any(a.id == acao and a.icone == exp.ICONE_QUE_CONFIRMA for a in lista)


def _com_os_aparelhos(carga: dict[str, Any]) -> dict[str, Any]:
    """A cada tique, os blocos vivos da janela aberta: os aparelhos, as ações em curso, o rastro
    do livre e quem o recebe. A barra que se arrasta nunca se troca sob o dedo."""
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
    gestao = (exp.Gestao(mod_id, aparelhos, estado, em_curso, armada, _MEXIDA.desligada,
                         bool(aba_cc) and aba_cc == aparelhos.grupo)
              if aparelhos else None)
    if gestao and gestao.aparelhos.grupo:
        if not _BARRAS.sob_o_dedo(mod_id):
            blocos["#mod-aparelhos"] = exp.aparelhos_geridos_html(gestao)
    elif gestao and _MEXIDA.agora:
        blocos["#mod-agora"] = exp.agora_html(
            _MEXIDA.agora, estado, processo=exp.processo_de(item.entrada.ligada, item.estado),
            porque=item.porque, gestao=gestao, ligas=_MEXIDA.ligas,
            vivo=_vivo_da_janela(manifesto, estado), mod=mod_id,
            ultimas=_ultimas_da_janela(estado))
    if aba_cc and not (gestao and gestao.controles):
        blocos["#mod-controles"] = exp.controles_dos_aparelhos_html(mod_id, estado, em_curso,
                                                                    _MEXIDA.desligada)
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
def acao_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """Um botão de ação da janela, ou a chave e os botões de um aparelho gerido: o serviço leva o
    clique só a esta extensão (``data-v`` é ``mod:ação[:alvo]``). O botão diz «Em curso» até a
    extensão devolver o estado novo. A ação que desfaz pede o segundo clique: o primeiro só a arma
    («Confirmar») e não manda nada; qualquer outro gesto da janela a desarma."""
    mod_id, acao, alvo = _partes_do_clique(o, exp.GESTO_DA_ACAO, 3)
    if not acao:
        raise RuntimeError("O clique não disse qual ação. Nada foi enviado.")
    armar = (mod_id, acao, alvo)
    if _MEXIDA.armada != armar and _pede_o_segundo_clique(mod_id, acao, alvo):
        _MEXIDA.armada = armar
        return _a_pintura_agora(ctx)
    _MEXIDA.armada = ()
    params: dict[str, Any] = {"mod": mod_id, "acao": acao}  # (noqa-acento)
    if alvo:
        params["alvo"] = alvo
    if alvo and acao == exp.ACAO_DE_LIGAR:
        params["valor"] = str(o.get("ligado") or "") == "1"
    antes = _AGORA.ler(mod_id, p) if _MEXIDA.mod == mod_id else None
    if alvo and o.get("quer") is not None:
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
    """O «Copiar» da ação ``copia``: o texto do estado vai à área, sem ir à extensão."""
    mod_id, acao, _alvo = _partes_do_clique(o, exp.GESTO_DE_COPIAR, 3)
    manifesto = getattr(_a_instalada_ou_nada(mod_id), "manifesto", None)
    acoes = tuple(_acao_da_janela(a) for a in manifesto.acoes) if manifesto else ()
    texto, recusa = exp.copia_da_acao(acoes, _AGORA.ler(mod_id, p), acao)
    if recusa:
        raise RuntimeError(recusa)
    if not _area.por(texto):
        raise RuntimeError("Não consegui usar a área de transferência.")


def _redesenhar_a_janela(mod_id: str) -> None:
    """A janela aberta de ``mod_id`` se monta de novo, com o veredito ao lado do botão."""
    if _MEXIDA.mod == mod_id and _MEXIDA.html_mod:
        with contextlib.suppress(RuntimeError):
            _montar_a_janela_da_extensao(mod_id, _a_instalada(mod_id))


def _valor_do_controle(estado: dict[str, Any] | None, alvo: str, controle_id: str,
                       quer: str) -> bool | str:
    """O valor que o clique num controle do aparelho pede, no tipo do controle do estado de agora:
    a chave, verdadeiro ou falso (``quer`` é ``1`` ou ``0``); a paleta e a escolha, o ``id``."""
    aparelho = next((a for a in exp.com_controles(estado) if a.get("id") == alvo), None)
    controle = next((c for c in (aparelho or {}).get("controles") or []
                     if c.get("id") == controle_id), None)
    if controle is None:
        raise RuntimeError("Este controle não está mais no aparelho. Nada foi enviado.")
    return quer == "1" if controle.get("tipo") == "chave" else quer


def _nao_esta_rodando(mod_id: str) -> str:
    return f"{_a_instalada(mod_id).entrada.nome} não está rodando: nada foi enviado."


def _a_recusa_do_soltar(resposta: tuple[bool, str | None, Any] | None) -> str | None:
    """Por que o soltar não chegou à extensão (a frase do serviço, ou vazio com a extensão fora
    da porta); ``None`` quando chegou, ou quando nada foi mandado."""
    if resposta is None:
        return None
    ok, motivo, corpo = resposta
    if not ok:
        return motivo or "O serviço não respondeu. Nada foi enviado."
    return None if isinstance(corpo, dict) and corpo.get("enviado") is True else ""


def _o_modo_na_extensao(mod_id: str, opcao_id: str, modo: str, p: Any) -> str | None:
    """O ``modo`` do livre na barra e na extensão. Fora da porta, volta lendo o guardado: a
    barra segue o modo sem acusar recusa. Devolve a frase da recusa de verdade, ou ``None``."""
    porque = _a_recusa_do_soltar(_VIVA.mudar_o_modo(mod_id, opcao_id, modo, p))
    if porque == "":
        _VIVA.sem_a_extensao(mod_id, modo)
        return None
    return porque


def _desfazer_o_modo(mod_id: str, p: Any) -> str | None:
    """O Cancelar (e o reabrir) devolve à extensão o modo guardado do ``livre``, pelo mesmo
    caminho que aplica: o soltar com ele, só quando o modo vivo difere. Devolve a frase da recusa,
    ou ``None`` quando nada havia a desfazer, a extensão recebeu ou está fora da porta."""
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
    """O chip de um controle no controle vivo (o lugar dele na lista): o desenho passa a mostrar
    aquele controle, com o plástico dele e as peças que a extensão escreveu nele. Só a tela muda;
    nada se grava."""
    mod_id, numero = _partes_do_clique(o, exp.GESTO_DO_CONTROLE_VIVO, 2)
    if _MEXIDA.mod != mod_id:
        raise RuntimeError("Esta janela já fechou. Nada foi alterado.")
    _MEXIDA.controle_vivo = int(numero) if numero.isdigit() else None
    _montar_a_janela_da_extensao(mod_id)
    return _a_pintura_agora(ctx)


@gesto("07-lancadores.html", exp.GESTO_DA_ABA)
def aba_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any] | None:
    """A aba trocada na janela da extensão: a aba fica a aberta ao redesenhar, e a ação armada
    desarma. Age no ``change`` do rádio; o clique que o precede não pinta nada."""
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
    """O X da janela da extensão (o Esc clica o X): fecha. Toda escolha já está gravada; o modo do
    ``livre`` volta ao guardado na extensão, e a recusa da extensão aparece."""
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
    """A extensão que gere aparelhos e não tem nenhum ativo agora: a barra não tem para onde ir,
    pela mesma regra que a apaga (``exp.sem_alvo``)."""
    item = _a_instalada_ou_nada(mod_id)
    aparelhos = _aparelhos_da_janela(item.manifesto) if item and item.manifesto else None
    if not aparelhos:
        return False
    return exp.sem_alvo(exp.Gestao(mod_id, aparelhos, _AGORA.agora(), frozenset()))


@gesto("07-lancadores.html", exp.GESTO_DO_LIVRE)
def mover_o_livre_da_modificacao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """O arrastar do controle livre, um gesto VIVO (a cada ``input``): manda e não grava nada.

    O serviço segura em 20 por segundo; o que chega fora de ordem cai aqui. Não pinta: o rastro
    é do tique, e a barra é a que o dedo está arrastando.
    """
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
    """O soltar da barra (o ``change``): sai sempre, com o valor final, fora do compasso."""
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
    """O valor da opção validado contra o manifesto e as formas gravadas; a recusa aparece."""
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
    """«Gravar» começa; o segundo clique, com ele aceso, faz do que se arrastou uma forma nova
    («Meu N»), gravada na hora, que entra na escolha dos botões desta extensão."""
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
    """O «x» de uma forma gravada: sai na hora do ``opcoes.json``, e o botão ou a entrada que a
    usava volta ao padrão."""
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
    """«Soltar», «Segurar» ou «Repetir» (o ``livre`` com ``modos``): o modo grava na hora, como
    as outras escolhas, e vale na barra e na extensão. ``data-v`` é ``mod:id:modo``.

    A recusa de gravar já remontou a janela no guardado, e a extensão segue no ``certo``: o modo
    vivo volta a ele para o ``_desfazer_o_modo`` ver a diferença.
    """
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
    """A ordem do arrastar de cada deslizante: o carimbo do evento descarta o arrastar que chega
    fora de ordem e o que chega depois do soltar, que grava; a chamada ao serviço sai dentro da
    trava, na ordem em que foi aceita."""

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
    """O arrastar de um deslizante da extensão, um gesto VIVO (a cada ``input``): a extensão
    aplica o valor na hora e nada se grava; grava o soltar (``guardar-opcao-da-modificacao``).
    O serviço segura em 20 por segundo; o que chega fora de ordem cai aqui."""
    _MEXIDA.armada = ()
    mod_id, opcao_id = _partes_do_clique(o, exp.GESTO_DA_OPCAO_VIVA, 2)
    valor = _valor_do_deslizante(o)
    if valor is None or not _vale_agora(_a_instalada(mod_id), opcao_id):
        return {}
    _OPCOES_VIVAS.enviar(mod_id, opcao_id, valor, _numero(o.get("carimbo")), p)
    return {}


def _vale_agora(item: _Instalada, opcao_id: str) -> bool:
    """O que se muda na janela já vale na extensão: sem jogo escolhido, quando o jogo em cena não
    tem valor próprio na opção; com jogo escolhido, quando ele é o que está em cena."""
    from hefesto_dualsense4unix.mods import opcoes

    escolhido, em_cena = _o_jogo_da_janela(item), _o_jogo_em_cena()
    if escolhido:
        return escolhido == em_cena
    return not (em_cena and item.manifesto is not None
                and opcao_id in opcoes.do_jogo(item.manifesto, em_cena, _lugares()))


BARRA_SOB_O_DEDO_S = 1.5


class _Barras:
    """A barra de cada aparelho entre o arrastar e o estado novo da extensão.

    O arrastar segue a ordem do carimbo do evento, como o dos deslizantes; enquanto ele dura (até
    ``BARRA_SOB_O_DEDO_S`` depois do último), o tique não repinta a lista dos aparelhos, e a barra
    sob o dedo nunca é trocada. O soltar guarda o valor pedido até a extensão devolver um estado
    novo (ou até ``TETO_DO_EM_CURSO_S``): a barra não volta ao valor de antes no meio do caminho.
    ``vez`` sobe a cada soltar, e a barra se repinta com o que a extensão publica, mesmo quando
    ele é o de antes (o soltar que não chegou)."""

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
        """O ``estado`` com o valor pedido em cada barra que espera a extensão; o pedido sai
        quando o estado é novo (o ``serie`` passou o do soltar) ou no teto."""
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
    """O ``valor`` de um deslizante da janela (o das opções e a barra de cada aparelho), ou
    ``None`` quando não é um número finito."""
    try:
        valor = float(str(o.get("valor")))
    except ValueError:
        valor = math.nan
    return valor if math.isfinite(valor) else None


@gesto("07-lancadores.html", exp.GESTO_DA_BARRA_VIVA)
def arrastar_a_barra_do_aparelho(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    """O arrastar da barra de um aparelho, um gesto VIVO (a cada ``input``): a extensão aplica o
    valor na hora naquele aparelho, e nada se grava; grava o soltar
    (``soltar-a-barra-do-aparelho``). ``data-v`` é ``mod:barra:alvo``."""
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
    """O soltar da barra de um aparelho (o ``change``): a extensão grava o valor daquele
    aparelho, e a barra mostra o que a extensão publica no estado seguinte."""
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
    """O que a página da extensão mandou (``data-v`` é o ``mod``; ``valor``, ``{n, dados}``): o
    serviço leva à extensão, e a resposta da extensão volta à página pelo campo escondido, com o
    ``n`` do pedido. Nunca levanta: a falha volta à página, como ``{ok: false, erro}``."""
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
    """O tamanho de ``dados`` como a porta o mede (``mods.porta._tamanho_da_mensagem``): a linha
    até o serviço leva os espaços dos separadores, que o ``JSON.stringify`` da página não conta."""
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
           exp.GESTO_DO_CANCELAR, exp.GESTO_DO_PARA, exp.GESTO_AO_PADRAO)
