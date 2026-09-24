"""Handlers do rodapé global: Aplicar, Salvar Perfil, Importar, Restaurar Default.

``FooterActionsMixin`` é incorporado na MRO de ``HefestoApp``. Todos os handlers
atuam sobre ``self.draft`` (DraftConfig) e instrumentam ``self._footer_toast``
para feedback ao usuário.

Padrão de thread:
- ``on_apply_draft``: usa ``ipc_bridge.call_async`` para não bloquear GTK.
- ``on_save_profile`` / ``on_import_profile`` / ``on_restore_default``: diálogos
  na thread GTK, mas o I/O de disco (carregar/checar conflito/salvar) é despachado
  para um worker via ``ipc_bridge.run_in_thread`` e renderizado no callback
  (``GLib.idle_add``) — PERF-FOOTER-ASYNC-IO-01.

O-SALVAR-TAMBEM-APLICA-01 (11/08/2026), decisão dela, textual: *"salvar também
aplica"*. Os DOIS botões que mexem no modo — o verde "Aplicar" e o "Salvar
Perfil" — passam pela MESMA sequência de transição (``_transicao_de_modo``, no
fim deste módulo), que por sua vez passa por ``mode_transition.apply_mode``.
Nunca por dentro do ``apply_draft``: o porquê está na docstring de
``on_apply_draft`` e é a armadilha mais cara desta fronteira.

GRAVA-POR-UM-FUNIL-01 (04/08/2026): os TRÊS botões que gravam perfil (Salvar,
Importar, Restaurar Padrão) não chamam ``save_profile`` — eles montam o
``Profile`` e entregam ao ``_gravar_perfil_async`` do ``ProfileWriterMixin``,
que grava e deixa o rascunho apontando para o que ficou em disco. Ver
``actions/profile_writer.py`` para a invariante e o porquê dela; o portão que
impede a recaída é ``tests/unit/test_gravacao_de_perfil_passa_pelo_funil.py``.

Importações de topo para permitir patch nos testes:
- ``ipc_bridge`` exposto como variável de módulo.
- ``gui_dialogs`` exposto como variável de módulo.
- Funções de loader importadas em nível de módulo.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.app import gui_dialogs, ipc_bridge
from hefesto_dualsense4unix.app.actions.carona_do_wrapper import GESTO_APLICAR
from hefesto_dualsense4unix.app.actions.profile_writer import (
    ProfileWriterMixin,
    carimbo_que_o_save_leva,
)
from hefesto_dualsense4unix.integrations.lugar_declarado import declarar_a_maquina
from hefesto_dualsense4unix.profiles.loader import (
    ARQUIVO_ANTIGO_DO_PADRAO,
    ARQUIVO_DO_PADRAO,
    ARQUIVO_DO_PERSONALIZADO,
    NOME_DO_PADRAO,
    _seed_source_file,
    load_all_profiles,
    load_profile,
)
from hefesto_dualsense4unix.profiles.schema import (
    Match,
    MatchManual,
    PonteConfirmada,
    Profile,
)
from hefesto_dualsense4unix.profiles.slug import find_by_slug
from hefesto_dualsense4unix.utils.i18n import _
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

# Asset canônico do perfil do usuário (FEAT-PROFILES-PRESET-06).
# PERFIL-PADRAO-PERSONALIZADO-01 (05/09/2026): o nome vem do loader, que é o
# dono da decisão — duplicar a string aqui foi o que deixou o botão apontando
# para um arquivo que a renomeação já tinha movido.
_MEU_PERFIL_NOME = NOME_DO_PADRAO
_MEU_PERFIL_ARQUIVO = ARQUIVO_DO_PADRAO


def frase_do_preset_ausente() -> str:
    """A recusa do "Restaurar de fábrica" quando não há preset em lugar nenhum.

    ELA ERA DEV-FALA E ESTAVA NUM TOAST — 06/09/2026: *"Asset
    'personalizado.json' não encontrado — Restaurar Default indisponível."*
    Nome de arquivo, a palavra "Asset" e o rótulo de um botão que a tela nova
    não usa. O glossário desta casa (`docs/A-LINGUA-DESTA-CASA`) diz que texto
    de tela vem do dono e não inventa termo; o dono é este, e ele passou a
    falar a língua dela.

    UM DONO PARA OS DOIS CHAMADORES: `on_restore_default` (o motor da janela
    que saiu) e o gesto `restaurar-de-fabrica` da interface nova. Corrigir só
    um deixaria as duas versões vivas, que é o defeito que a regra do fato
    errado existe para matar.
    """
    return _(
        "Não encontrei o perfil de fábrica instalado nesta máquina — sem ele "
        "não há para onde voltar."
    )


def frase_do_restauro(caminho: object = None) -> str:
    """O recibo do "Restaurar de fábrica", com o destino quando há um a dizer.

    O `caminho` é opcional porque os dois chamadores têm plateias diferentes: o
    motor da janela antiga escrevia o arquivo no toast, e a interface nova põe
    a frase no cartão — onde um caminho de disco é ruído. A FRASE é a mesma; o
    que muda é o rabicho.
    """
    if caminho:
        return _("Pronto — o perfil {nome} voltou ao de fábrica ({destino}).").format(
            nome=NOME_DO_PADRAO, destino=caminho
        )
    return _("Pronto — o perfil {nome} voltou ao de fábrica.").format(
        nome=NOME_DO_PADRAO
    )


def _meu_perfil_asset() -> Path | None:
    """Acha o preset do perfil padrão; ``None`` quando não há em lugar nenhum.

    Tenta o nome de hoje (`freestyle.json`) e cai nos antigos
    (`personalizado.json`, depois `meu_perfil.json`): num `/usr/share` de uma
    versão anterior o asset ainda está lá sob o nome velho, e o botão tem de
    continuar funcionando. Quem normaliza a IDENTIDADE do que sai daí é
    `on_restore_default`, que reescreve o `name` — assim o botão restaura
    sempre PARA o «Freestyle», venha o asset de onde vier.

    JANELA-FIEL-01/E3: este caminho era `ROOT_DIR / "assets" / ...`, e
    `ROOT_DIR` é `parents[3]` do módulo — a raiz do repositório SÓ em instalação
    editável. Num `.deb`/AppImage/Flatpak o módulo vive dentro de um venv e
    `parents[3]` cai num diretório onde `assets/` nunca existiu, então o botão
    "Restaurar Padrão" desistia com o toast de indisponível numa máquina onde o
    preset ESTÁ instalado — os três pacotes o embalam, em
    `sys.prefix/share/...` ou em `/usr/share/...`.

    Quem responde é a cascata do loader (`_seed_source_file`), a mesma que
    semeia os presets em produção: repo editável → prefixo → `/usr/share`. Sem
    caminho duplicado aqui, o botão passa a achar o arquivo onde ele realmente
    está.
    """
    return (_seed_source_file(ARQUIVO_DO_PADRAO) or _seed_source_file(
        ARQUIVO_DO_PERSONALIZADO) or _seed_source_file(ARQUIVO_ANTIGO_DO_PADRAO))


# APLICAR-VERDADE-01: nome de cada seção do contrato IPC na língua da janela.
# O daemon fala "leds"/"triggers"; o rodapé precisa dizer o que não entrou com
# as palavras que ela lê nas abas. O dicionário guarda o PT-BR cru porque é
# construído no import, antes de `init_locale()` — traduzir AQUI congelaria o
# idioma errado. A tradução acontece no ponto de USO, em `_lista_de_secoes`.
_NOMES_DE_SECAO: dict[str, str] = {
    "leds": "luzes",
    "triggers": "gatilhos",
    "rumble": "vibração",
    "mouse": "mouse",
    "keyboard": "teclado",
    "mic": "microfone",
    # O-VERDE-NAO-LEVAVA-O-SOM-01: sem esta linha a seção aparecia na statusbar
    # como `speaker` cru, em inglês, no meio de uma frase em português — e é
    # justamente a linha que ela leria quando o som falhasse.
    "speaker": "alto-falante",
    "controllers": "ajustes por controle",
}

# A statusbar trunca com reticências em meia tela: acima disto a lista vira
# "os três primeiros e mais N".
_MAX_SECOES_NO_TEXTO = 3

# Widgets congelados durante operação de aplicar draft.
FROZEN_WIDGET_IDS: tuple[str, ...] = (
    "btn_footer_apply",
    "btn_footer_save_profile",
    "btn_footer_import",
    "btn_footer_restore_default",
    "lightbar_color_button",
    "lightbar_brightness_scale",
    # BUG-FROZEN-WIDGET-IDS-01: IDs reais do glade (eram *_combo / mouse_toggle,
    # que não existem -> freeze nunca cobria triggers nem o toggle de mouse).
    # FEAT-DSX-COMBO-TO-SEGMENTED-01: o combo de modo virou um slot (GtkBox) com
    # o SegmentedSelector dentro; congelar o slot propaga insensitive aos botões.
    "trigger_left_mode_slot",
    "trigger_right_mode_slot",
    "rumble_weak_scale",
    "rumble_strong_scale",
    "mouse_emulation_toggle",
    # BUG-MOUSE-GUI-SYNC-01: os sliders da aba Mouse também disparam IPC —
    # precisam congelar junto durante a transação do Aplicar.
    "mouse_speed_scale",
    "mouse_scroll_speed_scale",
)


class FooterActionsMixin(ProfileWriterMixin):
    """Handlers dos 4 botões do rodapé global da GUI.

    GRAVA-POR-UM-FUNIL-01: a base é o ``ProfileWriterMixin`` porque os TRÊS
    botões que gravam perfil (Salvar, Importar, Restaurar Padrão) passam pelo
    mesmo funil — nenhum deles chama ``save_profile`` por conta própria. Herdar
    (em vez de importar uma função) é o que dá ao funil o ``self.draft`` e o
    ``_active_profile_name`` que ele precisa manter coerentes com o disco.
    """

    # Referência ao draft central (definida em HefestoApp.__init__).
    draft: Any  # DraftConfig — evita import circular; validado em runtime

    #: Piso usado quando o cálculo do irmão não está alcançável — ver
    #: `_persist_profile_async`. Vale mais que TODO catch-all medido no disco
    #: dela em 30/07 (o maior era 5), então mesmo o caminho degradado nasce
    #: vencendo; e vale MENOS que a regra de jogo mais baixa de fábrica (50),
    #: então não atropela perfil de jogo alheio.
    _PISO_ACIMA_DOS_CATCH_ALL = 15

    #: CONFIG-05 (23/08/2026): o que a declaração de máquina tem a dizer,
    #: esperando o toast FINAL do "Aplicar" para viajar junto com ele. Existe
    #: porque a statusbar guarda UMA mensagem por contexto (``_status_toast``
    #: faz ``pop``+``push``): escrever a frase da declaração e o resultado da
    #: aplicação no mesmo tique do GTK apagava a primeira antes de ela receber
    #: um quadro de tela. Contexto próprio foi medido e só troca o defeito de
    #: lugar — a barra mostra o topo da pilha, seja qual for o contexto.
    _recado_da_maquina: str | None = None

    # ------------------------------------------------------------------
    # Controle de freeze
    # ------------------------------------------------------------------

    def _freeze_ui(self, freeze: bool) -> None:
        """Habilita ou desabilita widgets conhecidos durante operação longa.

        Itera ``FROZEN_WIDGET_IDS`` e seta ``sensitive`` conforme ``freeze``.
        Widgets ausentes no builder são ignorados silenciosamente.
        """
        sensitive = not freeze
        for widget_id in FROZEN_WIDGET_IDS:
            widget = self._get(widget_id)
            if widget is not None:
                widget.set_sensitive(sensitive)
        if freeze:
            return
        # HARM-05: descongelar é "devolver o que a transação tomou", não "liberar
        # tudo" — o switch do mouse tem um gate próprio (só em "Controlar o PC")
        # e um set_sensitive(True) cego aqui o reabria fora do modo desktop,
        # ressuscitando o clique que derruba o vpad no meio do jogo. Reconciliar
        # com o daemon reaplica o gate (e a aba volta a mostrar o estado vivo).
        reconcile = getattr(self, "_refresh_mouse_from_daemon_async", None)
        if reconcile is not None:
            try:
                reconcile()
            except Exception as exc:
                logger.warning("footer_regate_mouse_falhou", erro=str(exc))

    # ------------------------------------------------------------------
    # Statusbar
    # ------------------------------------------------------------------

    def _footer_toast(self, msg: str, context: str = "footer") -> None:
        """Empurra mensagem na statusbar com contexto ``context``."""
        self._status_toast(context, msg)

    # ------------------------------------------------------------------
    # DEDUP-04: aviso ao daemon quando o conjunto de perfis muda
    # ------------------------------------------------------------------

    def _notify_launch_env_refresh(self) -> None:
        """Avisa o daemon que o conjunto de perfis mudou (`launch_env.refresh`).

        save/import/restore de perfil rodam no processo da GUI, direto no
        disco — sem este aviso o `steam_app_<appid>.env` de antecipação só
        seria regravado na PRÓXIMA transição de estado do daemon, tarde demais
        para o primeiro launch de um jogo com perfil recém-criado (achado MED
        da revisão adversarial da Fase 2). Best-effort: daemon offline é
        normal (ele rematerializa sozinho no boot).
        """
        ipc_bridge.call_async(
            method="launch_env.refresh",
            params={},
            on_success=lambda _result: False,
            on_failure=lambda _exc: False,
        )

    # ------------------------------------------------------------------
    # Handler: Aplicar
    # ------------------------------------------------------------------

    def on_apply_draft(self, _btn: Any = None) -> None:
        """O botão verde do rodapé. Aplica o AGORA e, se houver, o DEPOIS.

        AGORA-E-DEPOIS-01 (08/08/2026). Este handler mandava só o ``DraftConfig``
        — e o payload dele **não carrega modo nem máscara** por contrato
        (``draft_config.to_ipc_dict``, e o porquê está lá). Era o defeito 1 da
        OITO-DEFEITOS-01, na palavra dela: *"quando eu clico ali no inferior no
        verde em aplicar, ele não aplica e não abre o pop up"*.

        Agora ele é o dono dos DOIS tempos da janela:

        - o **AGORA** (gatilhos, LEDs, rumble, mouse, mic, teclado) segue pelo
          ``profile.apply_draft``, como sempre;
        - o **DEPOIS** (modo e máscara, que o jogo só lê quando abre) vem da
          escolha pendente da aba Início e passa antes, pelo caminho que já
          existe — ``mode_transition.apply_mode``, nunca por dentro do
          ``apply_draft``. Ver o fato 5 do plano: ``apply_mode`` dispara até 3
          chamadas de 2,0 s e o ``apply_draft`` daqui tem ``timeout_s=1.5``;
          juntá-los produziria "ERRO ao aplicar" com o modo JÁ aplicado, que é
          exatamente a mentira que o APLICAR-VERDADE-02 existe para matar.

        Sem pendência nada disto acontece e o caminho é o de sempre — inclusive
        para quem não tem a aba Início montada (``getattr`` devolve ``None``).

        O-SALVAR-TAMBEM-APLICA-01 (11/08/2026): o botão do lado passou a fazer o
        DEPOIS também, e pelo mesmo caminho — ``_transicao_de_modo``, que é este
        parágrafo virado função. A armadilha acima continua valendo palavra por
        palavra: quem for juntar modo e rascunho numa chamada só vai encontrar
        de novo o "ERRO ao aplicar" com o modo JÁ aplicado.

        CARONA-DO-WRAPPER-01 (16/08/2026): este é o "aplicar o perfil" que mora
        FORA da guia de perfis, e por isso ele também repõe a chamada do
        `hefesto-launch` que a Steam apagou das Opções de Inicialização.
        Primeira linha do handler, antes dos dois tempos: a carona corre numa
        thread própria e o que ela decide não depende do resultado do
        ``apply_draft`` — o wrapper é da Steam, não do daemon.

        CONFIG-03 (22/08/2026): logo depois da carona, este botão passou a ser
        também o "Aplicar" da aba Configurações, que é diferida e não grava nada
        sozinha. Ver ``_gravar_declaracao_de_maquina`` para por que o lugar é
        aqui em cima, e não lá dentro do ``_apply_draft_agora``.
        """
        self.pegar_carona_no_gesto(GESTO_APLICAR)
        _gravou, self._recado_da_maquina = self._gravar_declaracao_de_maquina()
        pendente = getattr(self, "_escolha_pendente", None)
        if pendente:
            self._aplicar_escolha_pendente(dict(pendente))
            return
        self._apply_draft_agora()

    def _gravar_declaracao_de_maquina(self) -> tuple[bool, str | None]:
        """Grava o que a aba Configurações declarou, e devolve ``(gravou, frase)``.

        **POR QUE UM PAR, e não só a frase** (achado da auditoria de
        rastreabilidade, 24/08/2026). A versão anterior devolvia ``str | None``,
        e a string significava TRÊS coisas: sucesso, sucesso com descarte, e
        fracasso. Dois chamadores fazem perguntas DIFERENTES — o rodapé quer a
        FRASE, o fechamento da janela quer saber se GRAVOU — e o segundo lia
        "há string, logo falhou".

        O defeito era vivo no uso diário: ela declarava, clicava "Aplicar e
        fechar", **o arquivo era gravado, a janela NÃO fechava**, e o rodapé
        exibia *"Configurações gravadas."* como se fosse o motivo da recusa.

        Nasceu de uma cura ler o contrato antigo de outra: a metade "e DIZ" do
        descarte mudou o retorno, e o portão do fechamento continuou lendo
        ``is not None``. **Duas perguntas exigem dois valores** — é a mesma lei
        que separou ``orcamento_em_vigor`` de ``orcamento_na_tela``.

        Sem declaração, sai cedo.

        DEVOLVE a frase que o rodapé deve dizer sobre a declaração — ou ``None``
        quando não havia nada a declarar. Quem a mostra é o toast FINAL do
        "Aplicar" (``_apply_draft_agora``), e a razão está no
        ``_recado_da_maquina``: escrever aqui perdia a frase no mesmo tique.

        CONFIG-03 (22/08/2026). A aba Configurações é DIFERIDA por decisão de
        produto (D-A4): clicar num seletor lá não muda nada — acumula em
        ``_maquina_pendente`` (``actions/base.py``). Quem salva é este botão, e
        a aba diz isso na linha do rodapé dela.

        **O lugar é o TOPO de ``on_apply_draft``, não ``_apply_draft_agora``**, e
        duas medições fixam o ponto. Logo abaixo, ``on_apply_draft`` RETORNA CEDO
        quando há escolha de modo pendente — pendurar depois daquele ramo faria o
        "Aplicar com modo pendente" nunca gravar a declaração. E
        ``_apply_draft_agora`` tem CINCO chamadores neste arquivo (o caminho
        direto, a saída "sem modo vigente" e os três callbacks da transição de
        modo), então pendurar lá dentro gravaria até duas vezes por clique.

        Síncrono na thread do GTK pelo mesmo argumento do
        ``_ha_jogo_aberto_agora`` (ver a docstring dele): o clique no "Aplicar"
        já congela a janela, e o teto de 1,0 s da ponte é menor que o do
        ``apply_draft`` que vem em seguida.

        A pendência só é limpa quando a gravação CONFIRMA — pelo daemon ou pelo
        disco. Recusa deixa a declaração de pé: as escolhas seguem marcadas na
        aba e clicar de novo tenta de novo — o contrário perderia em silêncio o
        que ela declarou.

        O HEFESTO DESLIGADO NÃO É MOTIVO PARA PERDER O QUE ELA DECLAROU
        ---------------------------------------------------------------

        CONEXÕES · MAPA 2D 01 / G3 (25/08/2026). Até hoje o ÚNICO escritor de
        produção do ``maquina.json`` era o handler ``machine.declare``, atrás do
        IPC — e o ``maquina.json`` não depende de daemon nenhum: é um arquivo
        de configuração que a própria janela sabe gravar, com o mesmo lock e a
        mesma gravação atômica (``utils/maquina``). Com o Hefesto parado, a tela
        respondia *"não gravei o que você declarou"* e jogava fora a mesa, o
        desenho, os controles e o orçamento que ela acabara de declarar.

        O caminho de disco é FALLBACK, e o gatilho é exato: ``motivo is None``
        quer dizer que o daemon **não respondeu** (contrato de
        ``machine_declare_detalhado``). Daemon VIVO que recusou vem com motivo, e
        aí o disco não é tentado — gravar por trás de um daemon que disse "não"
        deixaria a memória dele divergindo do arquivo, que é pior que não
        gravar.

        **Não nasce um segundo dono do gesto.** O dono continua sendo este
        método; o que mudou foi o que ele faz quando a ponte está morta. A
        objeção escrita em ``config/secao_mesa._ao_declarar`` — *"chamar
        ``machine.declare`` daqui criaria um segundo dono do gesto de gravar"* —
        segue valendo, e nenhuma seção da aba ganhou porta própria para o disco.

        E o daemon lê o arquivo ao ligar (``daemon/lifecycle.py``:788,
        ``carregar_maquina``), então o que desce ao disco aqui chega a ele
        sozinho no próximo start — não há segunda metade a fazer depois.
        """
        declaracao = self._maquina_pendente
        if not declaracao:
            return (True, None)
        ok, motivo, descartados = ipc_bridge.machine_declare_detalhado(
            dict(declaracao)
        )
        if not ok and motivo is None:
            return self._gravar_declaracao_no_disco(dict(declaracao))
        if ok:
            self._maquina_pendente = None
            if descartados:
                logger.warning(
                    "footer_declaracao_de_maquina_com_descartes",
                    descartados=list(descartados),
                )
                # Redação PROVISÓRIA: texto novo na tela é classe estrutural e
                # espera o olho dela.
                return (True, _(
                    "Gravei o que deu. Isto o Hefesto não entendeu e "
                    "descartou: {campos}."
                ).format(campos=", ".join(descartados)))
            return (True, _("Configurações gravadas."))
        logger.warning("footer_declaracao_de_maquina_nao_gravada", motivo=motivo)
        return (False, motivo or _(
            "O Hefesto está desligado — não gravei o que você declarou"
        ))

    def _gravar_declaracao_no_disco(
        self, declaracao: dict[str, Any]
    ) -> tuple[bool, str | None]:
        """O mesmo gesto, sem a ponte: grava direto no ``maquina.json``.

        Só é alcançado quando o daemon NÃO RESPONDEU — ver
        ``_gravar_declaracao_de_maquina``, que é o dono do gesto e o único
        chamador desta função.

        Síncrono na thread do GTK como o irmão de cima, e pelo mesmo argumento:
        o clique no "Aplicar" já congela a janela, e aqui não há sequer o teto
        de 1,0 s da ponte a esperar — é uma escrita de arquivo pequeno.

        ``declarar_a_maquina`` **nunca levanta**: um erro de disco ou de schema
        volta como recusa com motivo, porque quem chama é um handler de clique e
        uma exceção aqui levaria junto a declaração inteira.
        """
        recibo = declarar_a_maquina(declaracao)
        if not recibo.gravou:
            logger.warning(
                "footer_declaracao_de_maquina_nem_no_disco", motivo=recibo.motivo
            )
            return (False, _(
                "O Hefesto está desligado — não gravei o que você declarou"
            ))
        self._maquina_pendente = None
        if recibo.descartados:
            # Os nomes dos campos ficam no log, e não na frase: a tabela de
            # rótulos de tela (`ipc_bridge._CAMPOS_DA_MAQUINA`) tem dono único e
            # não é este arquivo. Uma segunda cópia dela aqui divergiria da
            # primeira no dia em que o esquema ganhasse um campo.
            logger.warning(
                "footer_declaracao_no_disco_com_descartes",
                descartados=list(recibo.descartados),
            )
        # Redação PROVISÓRIA: texto novo na tela é classe estrutural e espera o
        # olho dela.
        return (True, _(
            "O Hefesto está desligado — gravei aqui, e ele lê isso ao ligar."
        ))

    def _dizer_com_o_recado_da_maquina(self, msg: str) -> None:
        """Uma linha só: o recado da declaração seguido do resultado do Aplicar.

        CONFIG-05 (23/08/2026). Os DOIS finais do ``_apply_draft_agora`` passam
        por aqui, e o recado é consumido (zerado) na primeira frase que sair —
        senão ele reapareceria colado no próximo Aplicar.
        """
        recado = self._recado_da_maquina
        self._recado_da_maquina = None
        self._footer_toast(f"{recado} {msg}" if recado else msg)

    def _marcar_declaracao_por_aplicar(self) -> None:
        """Diz na linha do rodapé que há escolha declarada e não aplicada.

        CONFIG-05 (23/08/2026), achado A5: nada na tela distinguia "declarei e
        não apliquei" de "está tudo gravado" — fechar a janela perdia a escolha
        sem aviso nenhum.

        **Dono único do estado:** a fonte é ``_maquina_pendente``, a MESMA que o
        portão do fechamento (``app.on_window_delete_event``) consulta. Dois
        donos do mesmo estado é o defeito que a sprint ABAS-01 curou.

        Não apaga nada quando não há pendência: a linha do rodapé guarda UMA
        mensagem por contexto, e quem substitui a marca é o toast final do
        "Aplicar" — que sai no mesmo gesto que zera a declaração.
        """
        if getattr(self, "_maquina_pendente", None):
            # Redação PROVISÓRIA: texto novo na tela é classe estrutural e
            # espera o olho dela.
            self._footer_toast(
                _('Há escolhas declaradas por aplicar — clique em "Aplicar".')
            )

    def _ha_jogo_aberto_agora(self) -> bool:
        """Relê o sinal de jogo aberto NA HORA. Devolve o que ficou em cache.

        JOGO-ABERTO-SO-NA-INICIO-01 (09/08/2026) — defeito achado por
        verificação adversarial poucas horas depois de a cura que ele fura ter
        sido entregue.

        O ``_jogo_aberto`` tem UM escritor: `home_actions._render_home`
        (`:1339`), e ele **só roda com a aba Início à vista** — quem o chama é
        o tique `home_actions._refresh_home_tab`, que desiste antes de
        trabalhar se a aba não estiver instalada.

        A ÂNCORA ERA UM PAR DE NÚMEROS DE LINHA E VIROU O SÍMBOLO —
        11/09/2026. Cinco linhas de comentário postas naquele arquivo (a dica
        do cadeado, A3-014) empurraram o alvo e a âncora caiu em linha em
        branco; o portão `citacoes-no-codigo` pegou. O nome da função não anda
        quando o arquivo cresce.

        E O NÚMERO VELHO NÃO SE ESCREVE AQUI, nem para contar a história: a
        régua varre o COMENTÁRIO, e citá-lo faria desta explicação a primeira
        ocorrência do defeito que ela descreve — que é a armadilha de prosa
        que esta casa já pagou quatro vezes em uma semana.
        Consequência: clicar no "Aplicar" a partir da aba Lightbar, ou nos
        primeiros 2 s da janela, deixava o flag em ``False`` e o diálogo **não
        aparecia** — a transição saía direto, com o jogo aberto. É exatamente o
        caminho que produziu o "Jogador 3" fantasma, e que esta leva dizia ter
        fechado.

        Por que uma leitura SÍNCRONA aqui é aceitável, sendo que a casa recusa
        I/O bloqueante na thread do GTK: este método só roda no clique do
        "Aplicar", que **já congela a janela** para a transação
        (`_apply_draft_agora`), e o teto é o mesmo `STATE_IPC_TIMEOUT_S` que a
        aba Início usa para a MESMA leitura. Não há caminho de tique por aqui.

        NOTA DATADA — 11/08/2026 (O-SALVAR-TAMBEM-APLICA-01): a frase *"só roda
        no clique do Aplicar"* caducou. O "Salvar Perfil" também chega aqui, por
        `_transicao_de_modo`, e ele **não congela a janela**. O que sustenta a
        leitura síncrona continua de pé, e agora por três razões em vez de uma:
        o teto é 1,0 s, ela roda UMA vez por clique dela (nunca em tique), e a
        pergunta que ela responde é a que impede o Salvar de recriar o vpad no
        meio da partida — o caminho do "Jogador 3" fantasma. Sem esta leitura o
        `_jogo_aberto` do Salvar seria o que a aba Início deixou lá, e a partir
        de qualquer aba que não a Início isso é `False` por omissão.

        Falha para o lado de **não mudar de opinião**: qualquer erro mantém o
        valor que estava lá. Um diálogo que não aparece por engano é ruim, mas
        um diálogo que aparece porque o IPC engasgou interrompe a partida dela —
        e essa é a assimetria que o `_perguntar_antes_de_relancar` já declara.
        """
        import contextlib

        from hefesto_dualsense4unix.app.actions.mode_transition import (
            STATE_IPC_TIMEOUT_S,
        )

        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.app.ipc_bridge import _run_call

            estado = _run_call("daemon.state_full", None, timeout=STATE_IPC_TIMEOUT_S)
            if isinstance(estado, dict):
                sinal = estado.get("game_signal")
                # MESMO critério da aba Início (`home_actions.py:770-773`) —
                # duas leituras do mesmo fato não podem discordar.
                self._jogo_aberto = (
                    isinstance(sinal, dict) and sinal.get("authority") == "game"
                )
        return bool(getattr(self, "_jogo_aberto", False))

    def _aplicar_escolha_pendente(self, pendente: dict[str, str]) -> None:
        """Aplica o que ela escolheu na aba Início e SÓ ENTÃO o rascunho.

        AGORA-E-DEPOIS-01. Três caminhos, e a diferença entre eles é uma só
        pergunta — *há um jogo aberto agora?*:

        1. **sem jogo** → aplica a transição e emenda o ``apply_draft`` no
           callback de sucesso;
        2. **com jogo aberto** → o diálogo de relançamento pergunta
           (``base._perguntar_antes_de_relancar``), tanto para a máscara quanto
           para o modo: os dois mexem no que o jogo em curso já leu, e ela
           decidiu isso vendo a tela em 08/08 à noite (§12.2 do plano).

        NOTA DATADA (09/08/2026, madrugada): as três linhas que estavam aqui
        diziam que o modo **não** perguntava, e caducaram na mesma noite em que
        foram escritas — ``"modo"`` voltou a `relancar.EXIGEM_RELANCAR`
        (`relancar.py:47-71`) horas depois. Uma verificação adversarial pegou a
        contradição entre este texto e o código. Fica registrado porque é a
        mesma família de defeito que esta casa persegue na tela: **um comentário
        que descreve o gesto errado mente onde mais custa** — para quem for
        mexer aqui depois.

        O ESTADO DO JOGO É LIDO NA HORA, e essa parte é a metade que faltava.
        Ver `_ha_jogo_aberto_agora`.

        O-SALVAR-TAMBEM-APLICA-01 (11/08/2026): a SEQUÊNCIA (ler o sinal de jogo,
        perguntar quando há jogo aberto, disparar o `apply_mode`) saiu daqui para
        `_transicao_de_modo` porque o "Salvar Perfil" passou a precisar dela
        inteira. O que ficou neste método é só o que é DO VERDE: o degrau de trás
        do modo alvo, o registro no rascunho e as sete seções do AGORA. Uma
        diferença de ORDEM veio junto e está declarada: a leitura do sinal de
        jogo agora acontece DEPOIS do teste de modo vigente, dentro do núcleo —
        sem modo alvo não há transição para decidir, então não há o que perguntar
        ao daemon.
        """
        from hefesto_dualsense4unix.app.actions.home_actions import (
            DESFECHO_BLOQUEADO,
            DESFECHO_FALHOU,
            desfecho_da_troca,
            lembrar_mascara_recusada,
            registrar_modo_no_rascunho,
            toast_da_troca_de_mascara,
        )

        # O alvo do modo: a escolha dela, ou — quando só a máscara mudou — o que
        # já está valendo. Nunca um default nosso: escolher "gamepad" por conta
        # própria aqui seria um segundo dono do valor, o defeito que a AUTO-01.3
        # enterrou.
        modo_alvo = pendente.get("modo") or getattr(
            self, "_modo_vigente_do_daemon", None
        )
        mascara_alvo = pendente.get("mascara")
        if not modo_alvo:
            # Sem modo vigente conhecido (daemon offline, aba nunca renderizada)
            # não há transição honesta a fazer — some com a pendência não, que
            # é dela; só segue com o que este botão sempre soube aplicar.
            logger.info("aplicar_pendencia_sem_modo_vigente")
            self._apply_draft_agora()
            return

        def _done(resultado: Any) -> None:
            # Decisão 3 dela (08/08, noite): o modo entra no rascunho AQUI —
            # quando o Aplicar confirma —, nunca no clique. O rascunho descreve
            # o que ficou DE PÉ; uma intenção que falhou não pode virar perfil
            # salvo. (Este registro morava nos callbacks dos seletores da aba
            # Início, e veio junto com o IPC que saiu de lá.)
            #
            # A-VONTADE-DA-GUI-PREVALECE-01 (09/08/2026) — decisão dela, e ela
            # resolve uma dúvida que a auditoria desta madrugada levantou.
            #
            # A auditoria apontou que registrar aqui planta um `mode.kind` no
            # perfil mesmo quando ela mexeu SÓ na máscara (o `modo_alvo` cai no
            # vigente do daemon, `:311`), e chamou isso de eco virando opinião —
            # a família do `enabled` do mouse que o HARM-05 arrancou.
            #
            # Cheguei a recusar o registro nesse caso. **Estava errado**, e ela
            # cortou em uma frase: *"a vontade na GUI prevalece sempre"*.
            #
            # O raciocínio dela fecha melhor que o meu: a máscara SÓ existe
            # dentro de "Jogar pelo Hefesto" (`home_actions._on_home_flavor_
            # changed` recusa em qualquer outro modo), então escolher máscara É
            # escolher o modo em que ela vale. O `kind` que viaja junto não é
            # eco — é a metade implícita do gesto dela. E o esquema não aceita
            # máscara sem `kind` (`profiles/schema.ProfileModeConfig`), então
            # recusar o `kind` era recusar a máscara: perder o gesto dela para
            # proteger o perfil de uma opinião que ela deu.
            registrar_modo_no_rascunho(
                self,
                modo_alvo,
                mascara_alvo or getattr(self, "_mascara_vigente_do_daemon", None),
            )
            # I1 (25/08/2026) — A RECUSA DO DAEMON CHEGA À TELA.
            #
            # `desfecho_da_troca` separa apliquei / já-estava / recusei-pelo-
            # gate a partir do payload que o daemon já mandava: a MÁSCARA
            # DEVOLVIDA. O handler responde `flavor: config.gamepad_flavor`, e
            # o daemon só grava esse campo DEPOIS de o vpad novo nascer — uma
            # troca recusada volta com a máscara ANTIGA. Era só ninguém olhar.
            #
            # Só quando ela escolheu máscara EXPLICITAMENTE: sem escolha, o
            # passo reportado é o do modo e não há troca de máscara sobre a qual
            # ter desfecho. Inventar um aqui seria a mesma família de alarme
            # falso que os banners desta aba evitam de propósito.
            desfecho = (
                desfecho_da_troca(resultado, pedida=mascara_alvo)
                if mascara_alvo
                else None
            )
            if desfecho is not None:
                # O recado vai JUNTO do toast final do "Aplicar", e não em vez
                # dele: o `_apply_draft_agora` logo abaixo escreve a frase das
                # sete seções, e um toast escrito aqui seria apagado por ela no
                # mesmo tique. Ver `_dizer_com_o_recado_da_maquina`.
                self._recado_da_maquina = " ".join(
                    parte
                    for parte in (
                        self._recado_da_maquina,
                        toast_da_troca_de_mascara(desfecho, mascara_alvo),
                    )
                    if parte
                )
            # I2 (25/08/2026) — A ESCOLHA RECUSADA SOBREVIVE AO PRÓXIMO TIQUE.
            #
            # Recusa EXPLÍCITA (o gate R-04 bloqueou, ou o daemon falhou) é a
            # única situação em que a escolha dela precisa de memória: o
            # `_render_home` reescreve o seletor com o valor do daemon a cada
            # 2 s, e sem isto a escolha sumiria da tela em dois segundos.
            #
            # `incerto` NÃO entra: ali não se sabe se aplicou, e guardar um
            # pedido sobre o que não se sabe acenderia a divergência contra o
            # aparelho sem base — a frase do desfecho incerto já manda ela
            # conferir na linha "Ponte com o jogo", que é quem sabe responder.
            if desfecho in (DESFECHO_BLOQUEADO, DESFECHO_FALHOU):
                lembrar_mascara_recusada(self, mascara_alvo)
                # A pendência FICA, pela mesma regra do `_fail`: ela descreve o
                # que o daemon ainda não alcançou, e ele não alcançou.
                logger.info(
                    "aplicar_mascara_recusada", desfecho=desfecho,
                    mascara=mascara_alvo,
                )
            else:
                _esquecer_a_pendencia(self)
            # E só agora o AGORA: as sete seções do rascunho. Emendado no
            # sucesso, não disparado em paralelo — duas transações concorrentes
            # sobre o mesmo controle é como se recria vpad no meio de uma
            # aplicação de LEDs.
            self._apply_draft_agora()

        def _fail(exc: Exception) -> None:
            # A pendência FICA quando a transição falha: ela ainda não valeu, e
            # apagá-la aqui faria a linha "vai mudar para:" sumir da tela sem
            # que nada tivesse mudado — a janela mentindo por omissão.
            logger.warning("aplicar_pendencia_falhou", erro=str(exc))
            # O-AGORA-NAO-E-REFEM-DO-DEPOIS-01 (08/08/2026, noite): esta linha
            # é o conserto de um defeito MEU, achado por verificação adversarial
            # e provável causa do *"não aplica mais as cores"* que ela relatou.
            #
            # Sem ela, uma transição de modo que FALHASSE engolia as sete seções
            # do rascunho — gatilhos, LEDs, rumble, mouse, mic, teclado — em
            # silêncio, e o toast falava só do modo. E não é hipótese remota: o
            # `apply_mode` espera 2,0 s por chamada, e a recriação do vpad com
            # dois controles, MEDIDA no journal dela hoje, levou ~1,7 s. Está na
            # borda: um estouro do timeout levava a cor dela junto.
            #
            # A regra que fica: **o AGORA nunca é refém do DEPOIS.** Cor,
            # brilho, gatilho e vibração mudam na hora e não dependem de o jogo
            # abrir — falhar em preparar a próxima abertura não pode cancelar o
            # que já valia agora.
            self._footer_toast(
                _(
                    "Não consegui preparar o que vale na próxima abertura "
                    "({erro}) — o resto dos ajustes foi aplicado."
                ).format(erro=exc)
            )
            self._apply_draft_agora()

        def _sem_relancar(escolha: str) -> None:
            """Os dois ramos em que o jogo NÃO é relançado.

            Em ambos, o modo/máscara não são aplicados — recriariam o vpad ao
            vivo, que é o dano que o diálogo existe para evitar
            (DEPOIS-QUE-APLICAVA-AGORA-01). E em ambos **o AGORA sai**: as sete
            seções do rascunho não mexem no jogo em curso e são trabalho dela.

            A diferença está na PENDÊNCIA:

            - *"na próxima abertura"* → some da tela, porque o toast do diálogo
              acabou de dizer que ela precisa refazer a escolha depois de fechar
              o jogo. Deixar a linha "vai mudar para:" acesa poria a tela
              contradizendo o rodapé no mesmo segundo. (É aqui que o passo 6 do
              plano entra quando existir: a pendência gravada em disco, aplicada
              sozinha quando o jogo fechar.)
            - *"cancelar"* → **fica**. Ela não desistiu da escolha; ela recusou
              relançar o jogo agora. Apagá-la seria decidir no lugar dela.
            """
            if escolha != "cancelar":
                _esquecer_a_pendencia(self)
            self._apply_draft_agora()

        _transicao_de_modo(
            self,
            modo=modo_alvo,
            mascara=mascara_alvo,
            ao_aplicar=_done,
            ao_falhar=_fail,
            ao_nao_relancar=_sem_relancar,
        )

    def _apply_draft_agora(self) -> None:
        """Envia DraftConfig inteiro ao daemon via IPC ``profile.apply_draft``.

        Congela UI durante a transação (~500ms); callback via GLib.idle_add
        reabilita e exibe resultado na statusbar.
        """
        # O-AGORA-NAO-E-REFEM-DO-DEPOIS-01: o payload é montado ANTES do
        # congelamento, e a ordem não é estética. `FROZEN_WIDGET_IDS` inclui o
        # `lightbar_color_button` e o `lightbar_brightness_scale`: se
        # `to_ipc_dict()` levantasse com a UI já congelada, a exceção subiria e
        # os controles de cor ficariam INSENSÍVEIS pelo resto da sessão — que é,
        # ao pé da letra, "não aplica mais as cores". Montar primeiro faz uma
        # falha de serialização não deixar rastro na tela.
        draft_dict = self.draft.to_ipc_dict()
        self._freeze_ui(True)
        self._footer_toast(_("Aplicando perfil inteiro..."))

        def _on_ok(result: Any) -> bool:
            self._freeze_ui(False)
            # APLICAR-VERDADE-02: DUAS perguntas diferentes, que eram uma só.
            # `aceita` = o daemon respondeu (não está offline nem recusou) e
            # decide QUAL frase o rodapé usa. `aplicou` = alguma seção entrou
            # de fato no controle, e é o que pode baixar o `dirty` e o que o
            # journal registra. Enquanto foram a mesma variável, `ok` era
            # SEMPRE True (o `status` do `apply_draft` é fixo em "ok" por
            # contrato): o rodapé parou de mentir em e8f9060, mas a
            # contabilidade continuava dizendo `ok=True` e baixando o `dirty`
            # do mouse com as sete seções fora.
            if isinstance(result, bool):
                aceita = result
            elif isinstance(result, dict):
                aceita = result.get("status") == "ok"
            else:
                aceita = bool(result)
            aplicou = aceita and _algo_foi_aplicado(result)
            # A pendência do mouse só acaba se a seção MOUSE entrou: com
            # `applied=["leds"]` e `failed={"mouse": ...}` algo foi aplicado,
            # mas a edição do mouse continua por aplicar — baixar o `dirty`
            # aqui a perderia em silêncio.
            if aplicou and _secao_aplicada(result, "mouse"):
                self._clear_mouse_dirty()
            # O-VERDE-NAO-LEVAVA-O-SOM-01 (10/08/2026): o som ganhou o mesmo
            # tratamento do mouse no MESMO tique em que passou a viajar. Sem
            # isto o `speaker.dirty` ficaria de pé o resto da sessão e todo
            # Aplicar seguinte reenviaria o mesmo volume — idempotente, sem dano
            # medido, e assimétrico com o vizinho de cima sem nenhuma razão.
            if aplicou and _secao_aplicada(result, "speaker"):
                self._clear_speaker_dirty()
            msg = (
                _mensagem_de_aplicacao(result)
                if aceita
                else _("ERRO ao aplicar perfil (daemon offline?).")
            )
            self._dizer_com_o_recado_da_maquina(msg)
            logger.info(
                "footer_apply_draft_resultado", ok=aplicou, aceita=aceita
            )
            return False  # GLib.idle_add não repete

        def _on_err(exc: Exception) -> bool:
            self._freeze_ui(False)
            self._dizer_com_o_recado_da_maquina(
                _("ERRO ao aplicar: {erro}").format(erro=exc)
            )
            logger.warning("footer_apply_draft_falhou", erro=str(exc))
            return False

        ipc_bridge.call_async(
            "profile.apply_draft",
            draft_dict,
            on_success=_on_ok,
            on_failure=_on_err,
            timeout_s=1.5,
        )

    def _clear_mouse_dirty(self) -> None:
        """Baixa o ``dirty`` da seção mouse DEPOIS de aplicar com sucesso (HARM-05).

        ``dirty`` quer dizer "há uma edição de mouse por aplicar" — e era ligado
        para nunca mais baixar (o único ``dirty=False`` era a carga programática
        do bootstrap): a seção viajava em todo "Aplicar" pelo resto da sessão, e
        a aba Mouse nunca mais se reconciliava com o estado vivo (o overlay do
        daemon pula enquanto houver edição pendente). Aplicou, acabou a
        pendência.

        Isto NÃO é o que impede o Aplicar de mexer no modo — quem garante isso é
        ``to_ipc_dict``, que não emite ``enabled`` (o dano vinha do PRIMEIRO
        Aplicar, que uma limpeza no callback de sucesso não alcança: ela roda
        depois de o payload já ter ido e voltado).

        ``in_profile=True`` junto: a seção deixa de ser "edição pendente" e passa
        a fazer parte da configuração, que é exatamente o que ``to_profile``
        pergunta. Sem isso, "Aplicar" antes de "Salvar Perfil" faria o perfil
        salvo perder a seção mouse (BUG-MOUSE-SAVE-DROPS-SECTION-01 de novo).
        """
        draft = getattr(self, "draft", None)
        if draft is None or not draft.mouse.dirty:
            return
        novo_mouse = draft.mouse.model_copy(update={"dirty": False, "in_profile": True})
        self.draft = draft.model_copy(update={"mouse": novo_mouse})

    def _clear_speaker_dirty(self) -> None:
        """Baixa o ``dirty`` do alto-falante depois de aplicar — irmão do mouse.

        Mesma regra e mesma razão do ``_clear_mouse_dirty``, que a docstring ao
        lado explica por extenso: aplicou, acabou a pendência. E o
        ``in_profile=True`` junto pelo mesmo motivo — sem ele, "Aplicar" antes de
        "Salvar Perfil" faria o perfil salvo perder a seção do som, que é
        exatamente o defeito que ela relatou em 10/08 no outro sentido.
        """
        draft = getattr(self, "draft", None)
        if draft is None or not draft.speaker.dirty:
            return
        novo = draft.speaker.model_copy(update={"dirty": False, "in_profile": True})
        self.draft = draft.model_copy(update={"speaker": novo})

    # ------------------------------------------------------------------
    # Handler: Salvar Perfil
    # ------------------------------------------------------------------

    def on_save_profile(self, _btn: Any = None) -> None:
        """Abre diálogo de nome e persiste DraftConfig como perfil nomeado.

        Usa ``DraftConfig.to_profile(name)`` e ``save_profile(profile)``.
        Após salvar, dispara refresh da aba Perfis se disponível.

        PERF-FOOTER-ASYNC-IO-01: o diálogo de nome roda na thread GTK, mas o I/O
        de disco (checagem de conflito + gravação) é despachado para um worker via
        ``ipc_bridge.run_in_thread``, com o resultado renderizado no callback
        (``GLib.idle_add``). A checagem de conflito é feita NO DISCO dentro do
        worker (nunca no cache em memória), evitando decisão com estado stale.
        """
        window = self._get("main_window")
        active_name: str = self._perfil_que_as_abas_editam()
        nome = gui_dialogs.prompt_profile_name(parent=window, default_name=active_name)
        if nome is None:
            return  # usuário cancelou

        # Worker: lê os perfis do disco (sem cache) p/ checar conflito.
        def _perfis_em_disco() -> list[Profile]:
            return load_all_profiles()

        def _on_checked(existentes: list[Profile]) -> bool:
            # R-10 (auditoria 23/07): a identidade de um perfil em disco é o
            # SLUG — `save_profile` grava `<slugify(name)>.json`. Este gate
            # comparava NOME CRU, então "Navegacao" digitado aqui não casava com
            # a "Navegação" dela em disco: o diálogo não aparecia e
            # `navegacao.json` era regravado em silêncio, com prioridade e regra
            # de janela recalculadas — um catch-all a mais no lugar do perfil.
            # O diálogo cita `alvo.name` e não `nome`: quem some é o perfil do
            # disco. Mesma guarda que a aba Perfis e a CLI já usam.
            alvo = find_by_slug(nome, existentes)
            if alvo is not None and not gui_dialogs.prompt_overwrite_existing(
                parent=window, name=alvo.name
            ):
                self._footer_toast(_("Operação cancelada."))
                return False
            # GRAVA-POR-UM-FUNIL-01: `alvo` viaja junto porque é a resposta à
            # pergunta "este perfil JÁ existe em disco?" — quem existe herda a
            # prioridade do próprio arquivo em vez de receber um número novo
            # (ver `_prioridade_do_save`).
            self._persist_profile_async(nome, existente=alvo)
            return False

        ipc_bridge.run_in_thread(_perfis_em_disco, on_success=_on_checked)

    def _perfil_que_as_abas_editam(self) -> str:
        """Nome com que o diálogo do rodapé nasce pré-preenchido.

        NUNCA-TROCA-O-ALVO-01 (06/08/2026), terceiro caminho da queixa *"clico
        em salvar e ele salva com um nome aleatório ou de outro perfil"*.

        A fonte era `_active_profile_name` — uma segunda variável, escrita pela
        janela com a resposta do DAEMON, e que por isso descreve o perfil que
        está TOCANDO no controle, não o que as abas estão mostrando. As duas
        divergem, e foi medido: com o jogo abrindo, a reconciliação do tique de
        2 Hz movia `_active_profile_name` sozinha e o diálogo nascia perguntando
        "substituir 'ficticio07_nativo'?" — um nome que ela nunca digitou nem
        escolheu. Pior: o "Salvar este perfil" da aba Perfis e o "Salvar Perfil"
        do rodapé, na MESMA janela e no mesmo instante, miravam arquivos
        diferentes.

        A fonte passa a ser a fotografia que o próprio rascunho carrega
        (``draft.source_name``, gravada por ``from_profile`` /
        ``with_profile_identity``). É a única resposta honesta para este botão:
        ele emite o RASCUNHO, então o perfil que ele quer sobrescrever é aquele
        de onde o rascunho veio. Uma fonte só, e ela viaja junto do dado que vai
        para o disco em vez de ao lado dele.

        `_active_profile_name` continua como degrau de trás: o rascunho pode não
        ter fotografia (defaults seguros no boot sem daemon), e nesse caso o
        nome do perfil ativo ainda é melhor do que campo vazio.
        """
        draft = getattr(self, "draft", None)
        origem = getattr(draft, "source_name", None) if draft is not None else None
        if isinstance(origem, str) and origem:
            return origem
        return str(getattr(self, "_active_profile_name", "") or "")

    def _prioridade_do_save(self, existente: Profile | None) -> int:
        """Número que o perfil recebe ao ser gravado pelo rodapé.

        GRAVA-POR-UM-FUNIL-01 (04/08/2026): a prioridade só é CALCULADA para
        perfil que NÃO existe em disco. Quem já existe herda a do próprio
        arquivo — recalcular era o segundo dente da catraca medida no rodapé
        (1º save prioridade 10, 2º save 20, 3º 30): um perfil que ela salva
        três vezes subia sozinho até atropelar as regras de jogo dela.

        O ``to_profile`` já protege o caso mais comum — salvar por cima do
        MESMO perfil de onde o rascunho veio preserva ``source_priority``. Mas
        essa guarda depende da fotografia estar fresca, e é exatamente ela que
        envelhecia; e não cobre salvar por cima de um perfil DIFERENTE do
        ativo, onde o número calculado entrava por cima do dela do mesmo jeito.
        Perguntar ao DISCO fecha os dois, sem depender da fotografia.

        PERFIL-NASCE-CERTO-01, que continua valendo para o perfil NOVO: o
        número sai de ``_prioridade_acima_dos_catch_all`` (o mesmo que a aba
        Perfis usa, ``profiles_actions.py``): ``max(prioridade dos catch-all) +
        folga``. Com o disco dela hoje isso dá 15, acima de todos os "vale
        sempre" que ela tem (medido em 30/07: ``fallback`` 0, ``vitoria`` 0,
        ``meu_perfil`` 1, ``Ficticio03`` 5, ``Ficticio03_2`` 5). Sem ele o perfil
        recém-salvo nasceria no default do ESQUEMA (``0``) e perderia para o
        Ficticio03 — a queixa crônica dela, "a config que eu deixo nunca é
        respeitada".

        O acesso é por `getattr` e não direto, pelo mesmo motivo que o resto
        desta base usa `getattr` para falar com irmão de mixin: dublê de teste
        (e qualquer composição degradada) monta só ESTE mixin, e uma chamada
        direta viraria `AttributeError` no gesto de salvar. O piso do fallback
        não é 0 de propósito — 0 é justamente o valor que reabria o defeito.
        """
        if existente is not None:
            return int(existente.priority)
        calcula = getattr(self, "_prioridade_acima_dos_catch_all", None)
        return int(calcula()) if callable(calcula) else self._PISO_ACIMA_DOS_CATCH_ALL

    def _regra_do_save(self, existente: Profile | None, draft: Any) -> Match:
        """Regra de casamento que o perfil recebe ao ser gravado pelo rodapé.

        REGRA-NAO-SE-PERDE-02 (05/08/2026, decisão dela). Irmão de
        ``_prioridade_do_save``, e pela mesma razão: o diálogo do rodapé não
        tem campo de regra, então a regra tem de VIR de algum lugar. Cada
        degrau desta escada é uma fonte, da mais autoritária para a menos.

        Degrau 1 — ``existente.match``, o DISCO. REGRA-NAO-SE-PERDE-01
        (05/08): quem já existe tem regra, e regra não se perde por um gesto
        que a tela nem sabe nomear. Foi o que transformou o ``ficticio07_nativo``
        dela — regra ``steam_app_1599660`` — num catch-all no meio da sessão
        de jogo. A herança sai do disco, não da fotografia do rascunho, pelo
        mesmo motivo do ``_prioridade_do_save``: a fotografia envelhece.

        Degrau 2 — ``draft.source_match``, a regra do perfil de ORIGEM. É a
        herança NOVA, e é a revogação medida da frase *"nome NOVO pelo rodapé
        nasce ``MatchAny()``"* (``draft_config.py``, 23/07): ela nasceu para
        impedir que um perfil novo herdasse o regex de OUTRO jogo, mas o que
        entregava no lugar era um catch-all — e catch-all, dentro do jogo, é
        pior que a regra errada (ver o degrau 3). Quando ela está com o jogo em
        foco e salva "MadJack", a regra de origem É a regra do jogo, e é ela
        que faz o perfil recém-salvo valer dentro da partida.

        O predicado do degrau 2 é ESTRUTURAL, não de tipo: constrói-se o
        candidato e pergunta-se ``e_catch_all``. Isso cobre de uma vez o
        ``MatchAny`` e o ``MatchCriteria`` de campos vazios (as DUAS formas de
        catch-all, R-01) sem inventar predicado novo — herdar "vale sempre" não
        é herdar regra nenhuma.

        Degrau 3 — órfão, sem disco e sem origem: ``MatchManual()``, e **não**
        ``MatchAny()``. ``MatchAny`` não é neutro, é catch-all:

        - perde para QUALQUER regra na chave de seleção
          (``profiles/manager.py``, ``(não é catch-all, prioridade)``);
        - dispara o veto R-21 — janela ``steam_app_*`` com só catch-all
          candidato devolve ``MOTIVO_JOGO_SEM_PERFIL_PROPRIO``, ou seja, o
          perfil NUNCA ativa dentro do jogo;
        - e, ao mesmo tempo, nasce com ``max(catch-all) + folga`` de prioridade
          e ganha o desktop INTEIRO, carregando junto o
          ``suppress_desktop_emulation``.

        É exatamente a forma do ``ficticio07_nativo`` de 05/08: invisível onde
        deveria valer, soberano onde não deveria. ``MatchManual`` não tem nada
        disso — ``matches()`` é sempre ``False`` (nunca vira candidato),
        ``e_catch_all`` é ``False`` para ele (não dispara o veto nem a
        reversão de modo), a ``profiles/sanidade.py`` o isenta, e ele é a
        tradução literal do que o diálogo do rodapé significa: *"guarde o que
        eu tenho agora; quando usar, eu digo"*.

        RESSALVA de downgrade, a mesma do ``MatchManual`` no esquema
        (``profiles/schema.py``): perfil gravado com ``{"type": "manual"}`` é
        rejeitado por binário ANTIGO, que não conhece o discriminador.
        """
        if existente is not None:
            return existente.match
        origem = getattr(draft, "source_match", None)
        if origem is not None:
            candidato = Profile(name="sonda", match=origem)
            if candidato.e_catch_all is False:
                return candidato.match
        return MatchManual()

    @staticmethod
    def _carimbo_do_save(
        existente: Profile | None, do_rascunho: PonteConfirmada | None
    ) -> PonteConfirmada | None:
        """Carimbo de ponte que o perfil leva ao disco. Irmão de ``_regra_do_save``.

        A escada inteira — e o porquê de cada degrau — mora em
        ``profile_writer.carimbo_que_o_save_leva``, que é o dono único desta
        resposta desde a PONTE-SOBREVIVE-A-CORRIDA-01 (28/08/2026): a aba Perfis
        pergunta o MESMO a partir de lá.

        Aqui o degrau 1 chega FRESCO: ``existente`` vem do
        ``load_all_profiles()`` que ``on_save_profile`` roda no worker no
        instante do save, nunca de cache. É por isso que o rodapé nunca teve a
        corrida que a aba Perfis tinha.
        """
        return carimbo_que_o_save_leva(existente, do_rascunho)

    def _persist_profile_async(
        self, nome: str, existente: Profile | None = None
    ) -> None:
        """Grava o DraftConfig como perfil ``nome`` pelo funil único.

        GRAVA-POR-UM-FUNIL-01: aqui só se monta o ``Profile``; gravar,
        reapontar o rascunho (``with_profile_identity``), zerar a linha de base,
        recarregar a lista e avisar o daemon é trabalho do
        ``_gravar_perfil_async`` — o mesmo para os três botões que gravam.

        ``adotar_como_ativo=True`` porque este gesto É trocar o que a janela
        edita: depois de "Salvar Perfil" como "MadJack", o rascunho descreve o
        MadJack. Era a linha que faltava — sem ela o ``source_name`` continuava
        no perfil anterior e o SEGUNDO save do mesmo nome caía no ramo "nome
        novo" do ``to_profile``, gravando ``MatchAny()`` por cima da regra de
        janela que ela acabara de criar.

        REGRA-NAO-SE-PERDE-01 (05/08/2026, decisão dela) — **quem já existe em
        disco herda o próprio ``match``**, exatamente como já herdava a
        prioridade. Era o rodapé aplicando o ramo "nome novo" a **nome que JÁ
        EXISTE**: ali ele não estava "nascendo" coisa nenhuma, estava apagando
        a regra de um perfil que já tinha uma. Foi o que transformou o
        ``ficticio07_nativo`` dela — regra ``steam_app_1599660`` — num catch-all,
        no meio da sessão de jogo, e o que fez o perfil do jogo perder DENTRO
        do jogo (a chave de seleção é ``(não é catch-all, prioridade)``:
        catch-all perde para qualquer regra, e por isso a prioridade 191 não a
        salvava).

        REGRA-NAO-SE-PERDE-02 (05/08/2026, mesma decisão dela, um degrau
        adiante) — o ``model_copy`` do ``match`` deixou de ser condicional. Até
        aqui ele só valia para quem existia em disco, e o nome NOVO caía no
        ``MatchAny()`` do ``to_profile``; a nota deste dia em
        ``draft_config.py`` conta por que aquela frase caducou. Agora a regra
        de TODO save do rodapé sai de ``_regra_do_save`` — disco, depois a
        origem do rascunho, e ``MatchManual()`` para o órfão. O ``to_profile``
        não foi tocado de propósito: ele tem dois chamadores, e o gate
        ``mesmo_perfil`` governa quatro campos com a mesma regra.

        Por que ``model_copy`` e não ``model_validate``: o ``model_dump`` do
        segundo DENSIFICA os ``controllers`` parciais (defaults do esquema
        viram campos explícitos) e reabriria a resolução-por-objeto refutada —
        a guarda está escrita no fim do ``DraftConfig.to_profile``.
        """
        # A-INICIO-TAMBEM-SALVA-01 (10/08/2026) — PRIMEIRA linha, antes de
        # `self.draft` ser lido: o que ela marcou na aba Início mora em
        # `_escolha_pendente`, não no rascunho, e até hoje só o botão VERDE o
        # trazia para cá. Quem salvasse sem clicar no verde gravava `mode: null`
        # em cima da própria escolha — a Início era a ÚNICA das oito abas que
        # não contribuía para o Salvar. O porquê inteiro está no escritor.
        #
        # A ordem é medição, não estética: `draft = self.draft` fotografa o
        # rascunho para o worker, e recolher DEPOIS dessa linha escreveria num
        # objeto que ninguém mais lê.
        #
        # Import TARDIO pelo mesmo motivo do `_aplicar_escolha_pendente` logo
        # acima: `home_actions` puxa a aba inteira, e o rodapé é importado no
        # bootstrap da janela.
        from hefesto_dualsense4unix.app.actions.home_actions import (
            recolher_escolha_pendente_no_rascunho,
        )

        # O-SALVAR-TAMBEM-APLICA-01 (11/08/2026): a máscara que vai VIAJAR no IPC
        # é fotografada ANTES do recolhimento, e ela é a **escolha explícita**
        # dela — nunca o que o recolhimento devolve. Os dois divergem de
        # propósito: o recolhido cai no `_mascara_vigente_do_daemon` quando ela
        # mexeu só no modo (o esquema não aceita `kind` gamepad sem máscara), e
        # mandar esse eco de volta ao daemon é exatamente o "segundo dono do
        # valor" que a AUTO-01.3 enterrou e que o
        # `test_a_inicio_sem_mascara_escolhida_nao_impoe_mascara_nenhuma` tranca
        # para o botão verde. Sem escolha explícita o passo sai sem o campo e o
        # daemon preserva a máscara que já está lá.
        escolhida = dict(getattr(self, "_escolha_pendente", None) or {}).get("mascara")
        recolhido = recolher_escolha_pendente_no_rascunho(self)
        draft = self.draft
        prioridade = self._prioridade_do_save(existente)
        regra = self._regra_do_save(existente, draft)

        def _construir() -> Profile:
            # A anotação é o que dá tipo ao retorno: `self.draft` é `Any` no
            # mixin (o `DraftConfig` viria por import circular).
            perfil: Profile = draft.to_profile(nome, priority=prioridade)
            # PONTE-CONFIRMADA-01: o carimbo entra junto da regra, e pelo mesmo
            # motivo — os dois têm um degrau de DISCO que o `to_profile` não
            # alcança (ver `_carimbo_do_save`). `model_copy` e não
            # `model_validate` pela guarda dos `controllers` parciais, escrita
            # no fim de `DraftConfig.to_profile`.
            return perfil.model_copy(
                update={
                    "match": regra,
                    "ponte": self._carimbo_do_save(existente, perfil.ponte),
                }
            )

        # GRAVAR PRIMEIRO, APLICAR DEPOIS — e a ordem é decisão, não acaso. Ela
        # está por extenso em `_aplicar_o_modo_que_foi_gravado`; em uma linha:
        # o disco é a verdade, e a máquina é levada até ele.
        depois: Callable[[Profile, Path, Any], None] | None = None
        if recolhido:
            gravado: dict[str, str] = recolhido

            def _levar_a_maquina_ate_o_arquivo(
                _perfil: Profile, _caminho: Path, _extra: Any
            ) -> None:
                self._aplicar_o_modo_que_foi_gravado(gravado, escolhida)

            depois = _levar_a_maquina_ate_o_arquivo

        self._gravar_perfil_async(
            _construir,
            adotar_como_ativo=True,
            mensagem_ok=lambda _perfil, caminho: self._texto_do_perfil_salvo(
                caminho, recolhido
            ),
            mensagem_erro=lambda exc: _("Falha ao salvar perfil: {erro}").format(
                erro=exc
            ),
            evento="footer_save_profile",
            depois_na_janela=depois,
        )

    def _aplicar_o_modo_que_foi_gravado(
        self, gravado: dict[str, str], mascara_escolhida: str | None
    ) -> None:
        """O Salvar leva a MÁQUINA até o arquivo que ele acabou de gravar.

        O-SALVAR-TAMBEM-APLICA-01 (11/08/2026) — decisão dela, textual:
        *"salvar também aplica"*.

        Ela responde a pergunta que ficou EM ABERTO em 10/08 (a nota estava em
        ``_texto_do_perfil_salvo``, e está revogada lá). O defeito que a resposta
        fecha era visível na tela: depois do Salvar o ARQUIVO já tinha o modo
        novo e o DAEMON continuava no antigo, então a linha "vai mudar para:"
        ficava acesa apontando para um valor **já gravado** — a janela cobrando
        dela um segundo clique para terminar um gesto que ela deu por terminado.

        A ORDEM — gravar primeiro, aplicar depois — tem três razões, e nenhuma é
        estética:

        1. **o Salvar carrega SETE abas de trabalho dela**, é barato e é
           reversível; a transição de modo é cara (até 3 chamadas de 2,0 s),
           pode falhar e pode depender de uma decisão dela num diálogo. Pendurar
           a gravação no sucesso da transição faria o trabalho das sete abas
           refém do DEPOIS — a O-AGORA-NAO-E-REFEM-DO-DEPOIS-01 vista pelo outro
           lado do espelho;
        2. **falha em gravar não pode mexer na máquina**: se o disco recusa, o
           gesto dela não aconteceu, e mudar o modo do mesmo jeito seria a janela
           agindo por um pedido que ela viu falhar. Por isso este método é o
           ``depois_na_janela`` do funil, que só roda no sucesso da gravação;
        3. **com o jogo aberto a transição pode não acontecer** (ela pode
           cancelar no diálogo), e o arquivo tem de estar gravado do mesmo jeito:
           o diálogo pergunta sobre o JOGO, não sobre salvar.

        E SE A APLICAÇÃO FALHAR? O arquivo FICA como está, com o modo dela.
        Não se desfaz a gravação, e isto é decisão:

        - um perfil descreve o que vale **quando ele ativa**, não o que a máquina
          está fazendo agora — o daemon aplica a seção ``mode`` na ativação
          (``daemon/lifecycle.apply_profile_mode``, com pendência própria para o
          jogo aberto). Um arquivo à frente do daemon não é mentira: é a próxima
          abertura, que é exatamente o que a linha "vai mudar para:" diz;
        - desfazer exigiria uma SEGUNDA gravação, por cima da que ela pediu, para
          apagar a escolha dela por causa de um engasgo de IPC — o contrário do
          *"a vontade na GUI prevalece sempre"* (09/08);
        - o que sobra de desonesto seria a TELA, e é lá que se paga: a pendência
          **fica acesa** e o toast diz as duas metades — gravei, não apliquei.

        Aplica-se o que FOI GRAVADO (``gravado`` vem do rascunho, depois da
        normalização do ``rascunho_com_modo``), nunca o que se pediu: se a
        máscara foi descartada por não ser modo gamepad, o arquivo não a tem e a
        máquina também não pode tê-la. A máscara que VIAJA, porém, é só a
        explícita — ver o comentário no chamador.
        """
        modo = gravado.get("modo")
        if not modo:
            # Rascunho sem `kind` legível: não há transição honesta a fazer, e
            # `apply_mode` levantaria `ValueError` dentro do callback do funil,
            # depois de o arquivo já estar em disco.
            logger.info("salvar_nao_aplica_sem_modo")
            return
        alvo = _rotulo_do_modo(gravado)

        def _aplicou(resultado: Any) -> None:
            # I1 (25/08/2026): o Salvar herda a mesma leitura do verde. Sem ela
            # esta frase — *"o modo já está valendo"* — era a instância deste
            # botão do defeito que a APLICAR-VERDADE-01 curou no outro: dizer
            # "pronto" sobre uma resposta que nunca foi olhada.
            from hefesto_dualsense4unix.app.actions.home_actions import (
                DESFECHO_BLOQUEADO,
                DESFECHO_FALHOU,
                desfecho_da_troca,
                lembrar_mascara_recusada,
                toast_da_troca_de_mascara,
            )

            desfecho = (
                desfecho_da_troca(resultado, pedida=mascara_escolhida)
                if mascara_escolhida
                else None
            )
            if desfecho in (DESFECHO_BLOQUEADO, DESFECHO_FALHOU):
                # O ARQUIVO ficou com a escolha dela — é o que este botão
                # promete e o que ele acabou de fazer. A MÁQUINA não. As duas
                # metades vão na mesma frase, e a pendência fica de pé: ela é a
                # única coisa na tela que ainda diz que o daemon está atrasado
                # em relação ao arquivo.
                lembrar_mascara_recusada(self, mascara_escolhida)
                logger.info(
                    "salvar_gravou_e_a_mascara_foi_recusada",
                    desfecho=desfecho,
                    mascara=mascara_escolhida,
                )
                self._footer_toast(
                    _("Perfil salvo. {recado}").format(
                        recado=toast_da_troca_de_mascara(desfecho, mascara_escolhida)
                    )
                )
                return
            # A linha "vai mudar para:" APAGA aqui, e só aqui: é o único ponto
            # em que o daemon confirmou que já mudou. Mesmo gesto do verde, pela
            # mesma função.
            _esquecer_a_pendencia(self)
            logger.info("salvar_aplicou_o_modo", modo=modo)
            self._footer_toast(
                _("Perfil salvo, e o modo “{alvo}” já está valendo.").format(alvo=alvo)
            )

        def _falhou(exc: Exception) -> None:
            # A pendência FICA — mesma regra do verde, e aqui ela carrega o peso
            # extra de ser a única coisa na tela que ainda diz que o daemon está
            # atrasado em relação ao arquivo.
            logger.warning("salvar_nao_aplicou_o_modo", modo=modo, erro=str(exc))
            self._footer_toast(
                _(
                    "Perfil salvo, mas não consegui mudar para “{alvo}” agora "
                    "({erro}) — a escolha continua marcada."
                ).format(alvo=alvo, erro=exc)
            )

        def _sem_relancar(_escolha: str) -> None:
            # Os DOIS ramos do diálogo em que o jogo não é relançado dizem a
            # mesma coisa aqui, e é uma frase verdadeira nos dois: o arquivo tem
            # a escolha, a máquina não. A pendência fica nos dois pelo mesmo
            # motivo — ela descreve o daemon, e o daemon não mudou.
            #
            # É a diferença deste botão para o verde, onde "na próxima abertura"
            # APAGA a linha: lá o produto não tinha onde guardar a escolha, e o
            # toast do diálogo mandava refazê-la depois de fechar o jogo. Aqui
            # ela está guardada — no arquivo —, e mandar refazer seria mentira.
            # Este toast vem DEPOIS do toast do diálogo de propósito
            # (`base._relancar_decidir`): a última palavra é de quem sabe o que
            # aconteceu por inteiro.
            self._footer_toast(
                _(
                    "Perfil salvo — o modo “{alvo}” está no arquivo e vale "
                    "quando o jogo abrir de novo."
                ).format(alvo=alvo)
            )

        _transicao_de_modo(
            self,
            modo=modo,
            mascara=mascara_escolhida,
            ao_aplicar=_aplicou,
            ao_falhar=_falhou,
            ao_nao_relancar=_sem_relancar,
        )

    def _texto_do_perfil_salvo(
        self, caminho: Any, recolhido: dict[str, str] | None
    ) -> str:
        """O toast do Salvar, dito no instante em que o ARQUIVO ficou pronto.

        A-INICIO-TAMBEM-SALVA-01 (10/08/2026). O Salvar passou a gravar o modo
        que ela escolheu na aba Início, e um toast que dissesse só *"Perfil
        salvo"* deixaria a metade cara da verdade de fora.

        NOTA DATADA — 11/08/2026, O-SALVAR-TAMBEM-APLICA-01. A frase que estava
        aqui — *"o modo foi para o arquivo e vale na próxima abertura do jogo;
        para mudar agora, clique em Aplicar"* — **caducou por decisão dela**,
        textual: *"salvar também aplica"*. A divisão que ela ensinava (o Salvar
        grava, o verde muda a máquina) deixou de existir para o modo: os dois
        botões mudam a máquina agora. Manter aquele texto seria mandá-la clicar
        num botão para terminar um gesto que já terminou — e a pergunta EM
        ABERTO que a nota antiga registrava está respondida em
        ``_aplicar_o_modo_que_foi_gravado``, com a ordem e o desfecho da falha.

        Esta frase é a PRIMEIRA de duas, e o funil a diz antes de
        ``depois_na_janela`` rodar (``profile_writer._ao_gravar``). Ela cobre a
        janela de até 6 s em que o ``apply_mode`` está em voo: sem um "aplicando"
        no rodapé, o silêncio seria lido como "não fez nada" — e a última palavra
        (aplicou / não consegui / está no arquivo) vem do callback.

        Os rótulos vêm de ``_mode_label``/``_flavor_label`` — os MESMOS da aba
        Início e da linha do pendente. Ela lê "Jogar pelo Hefesto" no botão; um
        toast dizendo "gamepad" falaria de uma coisa que não está escrita em
        lugar nenhum da tela (LEIGO-02).
        """
        base = _("Perfil salvo em {caminho}").format(caminho=caminho)
        if not recolhido:
            return base
        return base + " " + _("Aplicando o modo “{alvo}”...").format(
            alvo=_rotulo_do_modo(recolhido)
        )

    # ------------------------------------------------------------------
    # Handler: Importar
    # ------------------------------------------------------------------

    def on_import_profile(self, _btn: Any = None) -> None:
        """Abre FileChooserDialog para importar perfil JSON.

        Valida via ``Profile.model_validate``, copia para profiles_dir e
        resolve conflito de nome se necessário.
        """
        # Import tardio de Gtk para permitir testes sem GTK instalado.
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        from hefesto_dualsense4unix.profiles.schema import Profile

        window = self._get("main_window")

        chooser = Gtk.FileChooserDialog(
            title="Importar Perfil",
            parent=window,
            action=Gtk.FileChooserAction.OPEN,
        )
        chooser.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        chooser.add_button("Abrir", Gtk.ResponseType.OK)
        chooser.set_default_response(Gtk.ResponseType.OK)

        filtro = Gtk.FileFilter()
        filtro.set_name("Perfis JSON (*.json)")
        filtro.add_pattern("*.json")
        chooser.add_filter(filtro)

        # DIÁLOGO-QUE-MATA-A-JANELA-01 (06/08/2026): o seletor de arquivo é
        # modal e bloqueante como os avisos — e um seletor que nasce invisível
        # mata a janela do mesmo jeito. Passa pelo envelope da casa.
        response = gui_dialogs.executar_dialogo(
            chooser, nome="importar_perfil_escolher_arquivo"
        )
        filename = chooser.get_filename()
        chooser.destroy()

        if response != Gtk.ResponseType.OK or not filename:
            return

        # PERF-FOOTER-ASYNC-IO-01: o FileChooser tem que rodar na thread GTK, mas
        # ler/validar o arquivo e listar os perfis existentes (p/ checar conflito)
        # é I/O de disco — vai para um worker. A checagem de conflito é feita no
        # disco (não no cache) e o diálogo de conflito decide no callback GTK.
        def _read() -> tuple[Profile, list[Profile]]:
            raw = json.loads(Path(filename).read_text(encoding="utf-8"))
            profile = Profile.model_validate(raw)
            existentes = list(load_all_profiles())
            return profile, existentes

        def _on_read(payload: tuple[Profile, list[Profile]]) -> bool:
            profile, existentes = payload
            # I-1 (06/08/2026): este gate comparava NOME CRU (`nome in
            # existentes`) enquanto os DOIS botões de salvar já perguntam por
            # SLUG (`on_save_profile` e `on_profile_save`) — o importar era o
            # último que ainda comparava outra coisa. Medido: importar um
            # `Navegacao.json` destruía a "Navegação" dela sem uma palavra na
            # tela, porque o arquivo de destino é o mesmo `navegacao.json` e o
            # diálogo de conflito nunca abria. Vale igual para "AÇÃO" → "Ação"
            # e "fps" → "FPS". Quem responde "quem eu apago?" é `find_by_slug`,
            # e o diálogo cita o perfil REALMENTE afetado (`alvo.name`), não o
            # nome que veio no arquivo.
            alvo = find_by_slug(profile.name, existentes)
            if alvo is not None:
                escolha = gui_dialogs.prompt_import_conflict(
                    parent=window, name=alvo.name
                )
                if escolha is None:
                    self._footer_toast(_("Importação cancelada."))
                    return False
                if escolha == "renomear":
                    novo_nome = gui_dialogs.prompt_profile_name(
                        parent=window, default_name=profile.name
                    )
                    if not novo_nome:
                        self._footer_toast(_("Importação cancelada."))
                        return False
                    # E o nome NOVO responde à mesma pergunta: renomear
                    # "Navegacao" para "AÇÃO" cairia em cima de `acao.json`
                    # pela porta dos fundos.
                    if find_by_slug(novo_nome, existentes) is not None:
                        self._footer_toast(
                            _(
                                "'{nome}' ocupa o mesmo arquivo de um perfil que "
                                "já existe — escolha outro nome."
                            ).format(nome=novo_nome)
                        )
                        return False
                    dados = profile.model_dump(mode="python")
                    dados["name"] = novo_nome
                    try:
                        profile = Profile.model_validate(dados)
                    except Exception as exc:
                        self._footer_toast(_("Nome inválido: {erro}").format(erro=exc))
                        return False
            self._import_save_async(profile)
            return False

        def _on_read_err(exc: Exception) -> bool:
            self._footer_toast(_("Arquivo inválido: {erro}").format(erro=exc))
            logger.warning("footer_import_invalido", arquivo=filename, erro=str(exc))
            return False

        ipc_bridge.run_in_thread(_read, on_success=_on_read, on_failure=_on_read_err)

    def _import_save_async(self, profile: Any) -> None:
        """Grava o perfil importado pelo funil único (GRAVA-POR-UM-FUNIL-01).

        ``adotar_como_ativo=False``: importar um arquivo NÃO é dizer "passei a
        editar este perfil" — as abas continuam com o que estava aberto, e
        roubar o rascunho aqui deixaria a janela mostrando uma configuração e
        o nome de outra.

        O funil ainda reaponta o rascunho quando o arquivo importado é o do
        perfil ATIVO (mesmo slug): nesse caso o disco mudou debaixo dele, e
        manter a fotografia velha reabriria o mesmo defeito por outra porta —
        o "Salvar Perfil" seguinte gravaria ``MatchAny()`` por cima da regra
        que acabou de ser importada.
        """
        self._gravar_perfil_async(
            lambda: profile,
            adotar_como_ativo=False,
            mensagem_ok=lambda perfil, caminho: _(
                "Perfil importado: {nome} -> {caminho}"
            ).format(nome=perfil.name, caminho=caminho),
            mensagem_erro=lambda exc: _("Falha ao importar: {erro}").format(erro=exc),
            evento="footer_import",
        )

    # ------------------------------------------------------------------
    # Handler: Restaurar Default
    # ------------------------------------------------------------------

    def on_restore_default(self, _btn: Any = None) -> None:
        """Restaura o perfil padrão ao estado do asset original.

        Confirma com usuária, copia asset -> profiles_dir/freestyle.json,
        recarrega DraftConfig e dispara refresh de todas as abas.
        """
        from hefesto_dualsense4unix.app.draft_config import DraftConfig

        window = self._get("main_window")

        asset = _meu_perfil_asset()
        if asset is None:
            self._footer_toast(frase_do_preset_ausente())
            logger.warning("footer_restore_default_asset_ausente")
            return

        if not gui_dialogs.confirm_restore_default(parent=window):
            self._footer_toast(_("Restauração cancelada."))
            return

        # PERF-FOOTER-ASYNC-IO-01: a confirmação roda na thread GTK, mas ler o
        # asset, gravar o perfil e recarregar o DraftConfig é I/O de disco — vai
        # para um worker; o resultado é aplicado no callback (GLib.idle_add).
        # GRAVA-POR-UM-FUNIL-01: quem grava é o funil; aqui ficam só as duas
        # partes que são DESTE botão — ler o asset e recarregar o rascunho.
        def _construir() -> Profile:
            raw = json.loads(asset.read_text(encoding="utf-8"))
            # PERFIL-PADRAO-PERSONALIZADO-01: a IDENTIDADE é decidida aqui, não
            # pelo arquivo achado. O asset pode ser o de hoje («Freestyle»)
            # ou o de uma versão anterior no `/usr/share` («Personalizado»),
            # e o segundo faria o botão GRAVAR de volta o nome que ela mandou
            # aposentar — e num arquivo à parte, criando o segundo catch-all
            # que a migração existe para evitar.
            raw["name"] = NOME_DO_PADRAO
            return Profile.model_validate(raw)

        def _rascunho_restaurado(profile: Profile) -> Any:
            """Rascunho inteiro relido do disco — roda no WORKER, pós-gravação."""
            try:
                return DraftConfig.from_profile(load_profile(_MEU_PERFIL_NOME))
            except Exception as exc:
                logger.warning("footer_restore_default_draft_falhou", erro=str(exc))
                # O perfil que acabou de ser gravado é a melhor verdade
                # disponível. Devolver ``None`` aqui (o que este caminho fazia)
                # deixava o rascunho com a IDENTIDADE do meu_perfil — o funil
                # já a reaponta — e o CONTEÚDO antigo: o "Salvar Perfil"
                # seguinte desfaria a restauração em silêncio.
                return DraftConfig.from_profile(profile)

        def _aplicar_rascunho(
            _profile: Profile, _caminho: Path, novo_draft: Any
        ) -> None:
            if novo_draft is not None:
                # R-08/C9: draft e NOME trocam como unidade — o nome é
                # responsabilidade do funil (`adotar_como_ativo=True`), o
                # CONTEÚDO é deste botão. Sem os dois, o "Salvar Perfil" ao
                # lado (mesmo rodapé) vinha pré-preenchido com o perfil
                # ANTERIOR e gravava o conteúdo inteiro de meu_perfil por cima
                # dele — destruindo o perfil ativo sem que nada tivesse dito
                # "você trocou de perfil".
                self.draft = novo_draft
                self._draft_baseline = novo_draft
                logger.info(
                    "footer_restore_default_draft_recarregado",
                    perfil_ativo_agora=_MEU_PERFIL_NOME,
                )
            _refresh_all_tabs(self)

        self._gravar_perfil_async(
            _construir,
            adotar_como_ativo=True,
            mensagem_ok=lambda _perfil, caminho: frase_do_restauro(caminho),
            mensagem_erro=lambda exc: _("Falha ao restaurar: {erro}").format(erro=exc),
            evento="footer_restore_default",
            depois_no_worker=_rascunho_restaurado,
            depois_na_janela=_aplicar_rascunho,
        )

    # ------------------------------------------------------------------
    # Instalação
    # ------------------------------------------------------------------
    # Os handlers do rodapé são registrados pelo builder.connect_signals()
    # em HefestoApp.__init__ (via _signal_handlers), como todos os demais.
    # Havia aqui um `install_footer_actions` que era só `pass` e se dizia
    # "referência canônica e ponto para testes que injetam botões" — nenhum
    # teste o chamava e nenhum call site existia. Um stub vazio que se
    # apresenta como ponto de extensão é pior que nada: quem procura onde
    # ligar um botão novo do rodapé para aqui em vez de ir ao Glade.


# ------------------------------------------------------------------
# Helpers de módulo
# ------------------------------------------------------------------
#
# O-SALVAR-TAMBEM-APLICA-01 (11/08/2026): as três funções abaixo são de MÓDULO,
# e não métodos do mixin, pela armadilha que esta base já pagou duas vezes —
# **chamada entre partes quebra dublê PARCIAL de teste**. O `_RodapeStub` de
# `test_mode_transition_um_dono.py` copia UM handler avulso do mixin
# (`_aplicar_escolha_pendente`) para medir a paridade de IPC entre a Início e a
# Emulação; um `self._transicao_de_modo(...)` ali dentro viraria `AttributeError`
# e mataria a medição. Função de módulo atravessa o dublê intacta — é o mesmo
# desenho, e o mesmo motivo, de `home_actions.registrar_modo_no_rascunho`.


def _rotulo_do_modo(escolha: dict[str, str]) -> str:
    """"Jogar pelo Hefesto (Xbox 360)" a partir de ``{"modo","mascara"}``.

    Uma fonte só para o nome do modo nos toasts do rodapé: as quatro frases do
    Salvar falam do MESMO alvo, e escrever o rótulo em cada uma seria quatro
    lugares para divergir. O léxico é o da tela (`_mode_label`/`_flavor_label`,
    os mesmos da aba Início e da linha do pendente) — LEIGO-02: ela lê "Jogar
    pelo Hefesto" no botão, e um toast dizendo "gamepad" falaria de uma coisa
    que não está escrita em lugar nenhum.
    """
    from hefesto_dualsense4unix.app.actions.home_actions import (
        _flavor_label,
        _mode_label,
    )

    alvo = _mode_label(escolha.get("modo"))
    mascara = escolha.get("mascara")
    if mascara:
        alvo = f"{alvo} ({_flavor_label(mascara)})"
    return alvo


def _esquecer_a_pendencia(janela: Any) -> None:
    """Apaga a escolha pendente E a linha "vai mudar para:" da aba Início.

    As duas coisas juntas, sempre, e é por isso que existe: `_escolha_pendente`
    é o modelo e a linha é a tela, e quem apagasse só um dos dois deixaria a
    janela prometendo uma mudança que já aconteceu (ou escondendo uma que não
    aconteceu). Os dois botões do rodapé limpam pelo MESMO gesto.
    """
    from hefesto_dualsense4unix.app.actions.home_actions import render_pendente

    janela._escolha_pendente = None
    render_pendente(janela)


def _transicao_de_modo(
    janela: Any,
    *,
    modo: str,
    mascara: str | None,
    ao_aplicar: Callable[[Any], None],
    ao_falhar: Callable[[Exception], None],
    ao_nao_relancar: Callable[[str], None],
) -> None:
    """A sequência que leva a MÁQUINA ao modo escolhido. Os dois botões usam.

    O-SALVAR-TAMBEM-APLICA-01 (11/08/2026). Este é o caminho CERTO do modo, e
    ele já existia — era o corpo do "Aplicar" (`_aplicar_escolha_pendente`). Ele
    virou função para o "Salvar Perfil" poder percorrê-lo inteiro em vez de
    inventar um segundo caminho; a docstring de `on_apply_draft` diz por que o
    caminho ERRADO (juntar o modo ao `apply_draft`) produz "ERRO ao aplicar" com
    o modo JÁ aplicado.

    O que ela faz, nesta ordem e para os dois botões:

    1. **relê o sinal de jogo na hora** (`_ha_jogo_aberto_agora`) — sem isto o
       Salvar decidiria com o `_jogo_aberto` que a aba Início deixou, que é
       `False` por omissão a partir de qualquer outra aba;
    2. **pergunta, quando há jogo aberto** — modo e máscara mexem no que o jogo
       em curso já leu, e recriar o vpad ao vivo é o caminho do "Jogador 3"
       fantasma (DEPOIS-QUE-APLICAVA-AGORA-01). O Salvar herda a pergunta de
       graça, e tinha de herdar: sem ela o botão de gravar seria mais perigoso
       que o verde;
    3. **dispara `apply_mode`**, com o `MODE_IPC_TIMEOUT_S` de 2,0 s por chamada
       — nunca o 1,5 s do `apply_draft` — e **sem congelar a janela**. Os até
       3 x 2,0 s correm no worker do `ipc_bridge`; quem chama recebe o desfecho
       no `ao_aplicar`/`ao_falhar` e escreve o toast que sabe contar.

    O import de `apply_mode` é TARDIO de propósito, e não só pelo ciclo: é o que
    deixa o `monkeypatch.setattr(mode_transition, "apply_mode", ...)` alcançar
    esta chamada — a armadilha com que as duas suítes provam que a transição
    saiu (ou que não saiu).

    A MÁSCARA que chega aqui é a **escolha explícita** dela, ou `None`. Ecoar de
    volta a máscara vigente do daemon recria o "segundo dono do valor" que a
    AUTO-01.3 enterrou: sem o campo, o daemon preserva a que já está lá.

    ``ao_aplicar`` RECEBE O RESULTADO — I1 da INÍCIO NÃO MENTE-01 (25/08/2026)
    ------------------------------------------------------------------------

    NOTA DATADA. Até aqui a assinatura era ``Callable[[], None]`` e o
    ``_done(_resultado)`` abaixo **descartava a resposta do daemon**. Não era
    detalhe: ``set_gamepad_emulation`` devolve o MESMO ``True`` para três
    desfechos diferentes — apliquei / já estava / **recusei pelo gate R-04** — e
    o handler traduz os três em ``status: "ok"``. Com o jogo aberto, o daemon
    RECUSAVA a troca de máscara e o rodapé anunciava *"O jogo agora vê: Xbox
    360"*, com o journal registrando ``vpad_recriacao_bloqueada_por_jogo`` sete
    milissegundos antes (medido na noite de 18→19/08/2026).

    A cura já estava escrita e nunca ligada: ``home_actions.desfecho_da_troca``
    e ``home_actions.toast_da_troca_de_mascara`` existiam desde 19/08 sem um
    único chamador de produção — o defeito-mãe desta casa. O que faltava era
    esta assinatura. Quem lê o desfecho são os dois chamadores; aqui só se
    entrega o que o daemon respondeu.
    """
    from hefesto_dualsense4unix.app.actions.home_actions import (
        _flavor_label,
        _mode_label,
    )
    from hefesto_dualsense4unix.app.actions.mode_transition import apply_mode

    # JOGO-ABERTO-SO-NA-INICIO-01 (09/08/2026): confere ANTES de decidir.
    janela._ha_jogo_aberto_agora()

    def _done(resultado: Any) -> bool:
        ao_aplicar(resultado)
        return False  # GLib.idle_add não repete

    def _fail(exc: Exception) -> bool:
        ao_falhar(exc)
        return False

    def _aplicar() -> None:
        apply_mode(modo, flavor=mascara, on_done=_done, on_fail=_fail)

    if mascara:
        mudanca, valor = "mascara", _flavor_label(mascara)
    else:
        mudanca, valor = "modo", _mode_label(modo)

    if janela._perguntar_antes_de_relancar(
        mudanca=mudanca,
        valor=valor,
        aplicar=_aplicar,
        ao_nao_relancar=ao_nao_relancar,
    ):
        return
    _aplicar()


def _lista_de_secoes(secoes: Any) -> str:
    """Nomes legíveis das seções, curtos o bastante para a statusbar.

    Aceita o mapa ``{seção: motivo}`` do daemon (APLICAR-VERDADE-01) e também
    uma lista crua de nomes. Seção desconhecida (daemon mais novo que a GUI)
    aparece com o nome técnico mesmo — melhor um termo estranho do que omitir
    que algo ficou de fora.
    """
    if isinstance(secoes, dict):
        chaves: list[Any] = list(secoes)
    elif isinstance(secoes, list):
        chaves = list(secoes)
    else:
        return ""
    nomes = [_(_NOMES_DE_SECAO.get(str(s), str(s))) for s in chaves]
    if not nomes:
        return ""
    if len(nomes) > _MAX_SECOES_NO_TEXTO:
        return _("{primeiras} e mais {resto}").format(
            primeiras=", ".join(nomes[:_MAX_SECOES_NO_TEXTO]),
            resto=len(nomes) - _MAX_SECOES_NO_TEXTO,
        )
    return ", ".join(nomes)


def _algo_foi_aplicado(result: Any) -> bool:
    """Alguma seção entrou de fato no controle? (APLICAR-VERDADE-02).

    Lê o ``applied`` do ``profile.apply_draft`` — o ``status`` não serve, é
    fixo em ``"ok"`` por contrato do daemon (a resposta é "recebi", não
    "apliquei"). Resposta SEM ``applied`` (daemon antigo, ou o ``True`` cru do
    bridge) conta como aplicada: sem informação não há do que desconfiar, a
    mesma regra que ``_mensagem_de_aplicacao`` já usa para o texto — as duas
    não podem divergir.
    """
    if not isinstance(result, dict):
        return True
    aplicadas = result.get("applied")
    if not isinstance(aplicadas, list):
        return True
    return bool(aplicadas)


def _secao_aplicada(result: Any, secao: str) -> bool:
    """A seção ``secao`` está no ``applied`` da resposta? (APLICAR-VERDADE-02).

    Mesma regra de ausência de informação de ``_algo_foi_aplicado``: sem
    ``applied`` no payload, assume-se que entrou.
    """
    if not isinstance(result, dict):
        return True
    aplicadas = result.get("applied")
    if not isinstance(aplicadas, list):
        return True
    return secao in aplicadas


def _mensagem_de_aplicacao(result: Any) -> str:
    """Texto do rodapé para uma resposta ACEITA de ``profile.apply_draft``.

    APLICAR-VERDADE-01: o ``status`` da resposta é sempre ``"ok"``, inclusive
    quando nenhuma seção entrou — decidir por ele fazia o rodapé anunciar
    "Perfil aplicado ao controle." depois de nada ter chegado no controle.
    Quem conta a verdade são ``applied`` (o que entrou) e ``failed`` (o que
    não entrou).

    Resposta sem esses campos — daemon antigo, ou o ``True`` cru do bridge —
    mantém a mensagem de sucesso: sem informação não há do que desconfiar.
    """
    if not isinstance(result, dict):
        return _("Perfil aplicado ao controle.")
    aplicadas = result.get("applied")
    if isinstance(aplicadas, list) and not aplicadas:
        return _("Nada foi aplicado ao controle.")
    nao_entraram = _lista_de_secoes(result.get("failed"))
    if nao_entraram:
        return _("Aplicado, menos: {secoes}.").format(secoes=nao_entraram)
    return _("Perfil aplicado ao controle.")


def _refresh_all_tabs(mixin: Any) -> None:
    """Dispara refresh das abas que têm método _refresh_*_from_draft."""
    for method_name in (
        "_refresh_lightbar_from_draft",
        "_refresh_triggers_from_draft",
        "_refresh_rumble_from_draft",
        # BUG-MOUSE-RESTORE-DEFAULT-LIES-01: usa _refresh_mouse_TAB (draft +
        # sync com o estado vivo do daemon), não _refresh_mouse_from_draft — se
        # não, após "Restaurar Default" com a emulação viva (ligada por CLI/
        # applet) a aba mostra toggle OFF enquanto o cursor continua andando.
        "_refresh_mouse_tab",
        # BUG-KEYBOARD-TAB-NO-REFRESH-01: faltava a aba Teclado -> Restaurar
        # Default (e qualquer recarga via _refresh_all_tabs) deixava os bindings
        # stale, podendo reverter o restore ao editar.
        "_refresh_key_bindings_from_draft",
        # BUG-RESTORE-DEFAULT-DEIXA-INICIO-E-EMULACAO-STALE-01: as abas Início e
        # Emulação ficavam de fora desta lista, então após "Restaurar Default"
        # elas só voltavam à verdade quando o poller passasse ou quando a
        # usuária trocasse de aba — até lá, mostravam o modo/máscara antigos.
        # Ambos os agregadores são idempotentes e read-only (IPC state_full).
        "_refresh_home_tab",
        "_refresh_emulation_tab",
    ):
        fn = getattr(mixin, method_name, None)
        if fn is not None:
            try:
                fn()
            except Exception as exc:
                logger.warning(
                    "footer_refresh_aba_falhou",
                    metodo=method_name,
                    erro=str(exc),
                )

    reload_fn = getattr(mixin, "_reload_profiles_store", None)
    if reload_fn is not None:
        try:
            reload_fn()
        except Exception as exc:
            logger.warning("footer_refresh_perfis_falhou", erro=str(exc))


__all__ = [
    "FROZEN_WIDGET_IDS",
    "FooterActionsMixin",
]
